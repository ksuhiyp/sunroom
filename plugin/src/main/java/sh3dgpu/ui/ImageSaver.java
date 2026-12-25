// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import java.awt.Graphics2D;
import java.awt.image.BufferedImage;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;
import java.util.Arrays;
import java.util.Locale;
import java.util.Objects;
import java.util.UUID;
import java.util.zip.CRC32;
import javax.imageio.IIOImage;
import javax.imageio.ImageIO;
import javax.imageio.ImageWriteParam;
import javax.imageio.ImageWriter;
import javax.imageio.stream.ImageOutputStream;
import sh3dgpu.exporter.ExportConfig;

/**
 * Save... in the GPU Photo dialog and the points-of-view batch: writes the rendered image as PNG or JPEG at its full
 * resolution (AC-08-1). Since P3-3 (BL-030) both write from the renderer's {@code final.png} ({@link #saveFile}), never
 * from an image held in Sweet Home 3D's memory: a PNG is the file's bytes copied, so the saved PNG is exactly the
 * renderer's image; a JPEG is decoded and encoded only then, and Java's heap running out meanwhile is an
 * {@link IOException} that says to save as PNG ({@link #SAVE_OUT_OF_MEMORY}). Blocking file I/O: call it off the event
 * thread. The file is written next to the target under a temporary name and then moved over the target, so a failed
 * save never leaves a half-written image or a stray temporary file.
 *
 * <p>A panorama (a Spherical render, AC-16-2) is saved with Google's GPano XMP tags, which 360-degree viewers read: an
 * equirectangular image that covers the whole sphere. In a JPEG they are an APP1 segment right after the JFIF APP0, in
 * a PNG an uncompressed {@code iTXt} chunk with the keyword {@code XML:com.adobe.xmp} right after the header chunk.
 */
public final class ImageSaver {
  private static final String GPANO_NAMESPACE = "http://ns.google.com/photos/1.0/panorama/";
  /** The APP1 segment's identifier for XMP, with its terminating NUL (the XMP specification, part 3). */
  private static final byte[] JPEG_XMP_HEADER = "http://ns.adobe.com/xap/1.0/\0".getBytes(StandardCharsets.US_ASCII);
  private static final byte[] PNG_XMP_KEYWORD = "XML:com.adobe.xmp".getBytes(StandardCharsets.ISO_8859_1);
  private static final byte[] PNG_SIGNATURE = {(byte) 0x89, 'P', 'N', 'G', 0x0D, 0x0A, 0x1A, 0x0A};
  private static final byte[] PNG_HEADER_TYPE = "IHDR".getBytes(StandardCharsets.US_ASCII);
  private static final int PNG_SIGNATURE_LENGTH = 8;
  /** A chunk's length, type and CRC fields around its data. */
  private static final int PNG_CHUNK_OVERHEAD = 12;
  private static final int PNG_HEADER_DATA_LENGTH = 13;
  private static final int JPEG_MARKER = 0xFF;
  private static final int JPEG_SOI = 0xD8;
  /** The two bytes of SOI. */
  private static final int JPEG_SOI_LENGTH = 2;
  private static final int JPEG_APP0 = 0xE0;
  private static final int JPEG_APP1 = 0xE1;
  /** A segment's data, its length field included, cannot be longer than this. */
  private static final int JPEG_SEGMENT_MAX = 0xFFFF;
  /** Where the header chunk's width and height start: after the signature, the chunk's length and its type. */
  private static final int PNG_WIDTH_AT = PNG_SIGNATURE_LENGTH + 8;
  private static final int PNG_HEIGHT_AT = PNG_WIDTH_AT + 4;
  private static final int COPY_BUFFER = 64 * 1024;

  /**
   * The message of the {@link IOException} {@link #saveFile} throws when Java's heap runs out while it makes a JPEG:
   * the key of its sentence in package.properties ("Sweet Home 3D ran out of memory while saving this image as JPEG.
   * Save it as PNG instead."), which the windows show in place of the message ({@link #outOfMemory}).
   */
  public static final String SAVE_OUT_OF_MEMORY = "GPU_PHOTO.saveOutOfMemory";

  /** Decodes the renderer's PNG for a JPEG: ImageIO's reader; a test's can fail. */
  interface Decoder {
    BufferedImage read(Path png) throws IOException;
  }

  /** Writes a file's content into the temporary file's stream. */
  private interface Content {
    void write(OutputStream out) throws IOException;
  }

  private ImageSaver() {
  }

  /**
   * Saves the renderer's PNG {@code finalPng} to {@code target} at its full size (BL-030): {@code .png} as the file's
   * bytes, with, for a {@code panorama}, one {@code iTXt} chunk of the GPano tags ({@link #gpanoXmp} of the size its
   * header gives) after the header chunk; {@code .jpg} or {@code .jpeg} (any case) decoded and encoded as baseline JPEG
   * at the tunable {@code client.jpegQuality}, with the GPano tags for a panorama. An existing target is replaced;
   * {@code finalPng} is only read.
   *
   * @throws IllegalArgumentException for any other extension; nothing is written
   * @throws IOException if {@code finalPng} cannot be read or is not a PNG, or the file cannot be written or moved
   *     (the temporary file is deleted); Java's heap running out while a JPEG is made is one whose message is
   *     {@link #SAVE_OUT_OF_MEMORY} and whose cause is the {@link OutOfMemoryError}
   */
  public static void saveFile(Path finalPng, Path target, ExportConfig config, boolean panorama) throws IOException {
    saveFile(finalPng, target, config, panorama, ImageSaver::decode);
  }

  /** ImageIO's reading of the PNG, through NIO like {@link #copyPng} (on Windows the renderer can replace it). */
  private static BufferedImage decode(Path png) throws IOException {
    try (InputStream in = Files.newInputStream(png)) {
      return ImageIO.read(in);
    }
  }

  /** As {@link #saveFile(Path, Path, ExportConfig, boolean)}, a JPEG's source decoded by {@code decoder}. */
  static void saveFile(Path finalPng, Path target, ExportConfig config, boolean panorama, Decoder decoder)
      throws IOException {
    Objects.requireNonNull(finalPng, "finalPng");
    Objects.requireNonNull(config, "config");
    Objects.requireNonNull(decoder, "decoder");
    if (isPng(target)) {
      writeThroughTemporary(target, out -> copyPng(finalPng, out, panorama));
      return;
    }
    try {
      saveAsJpeg(finalPng, target, config, panorama, decoder);
    } catch (OutOfMemoryError heap) {   // the image is let go with saveAsJpeg's frame: there is room for the message
      throw new IOException(SAVE_OUT_OF_MEMORY, heap);
    }
  }

  /**
   * Whether {@code failure} is {@link #saveFile}'s out of memory while making a JPEG: an {@link IOException} whose
   * message is {@link #SAVE_OUT_OF_MEMORY} and whose cause is an {@link OutOfMemoryError}.
   */
  public static boolean outOfMemory(Throwable failure) {
    return failure instanceof IOException && SAVE_OUT_OF_MEMORY.equals(failure.getMessage())
        && failure.getCause() instanceof OutOfMemoryError;
  }

  /** The renderer's PNG decoded whole, then written as a JPEG; its decoded image is let go when this returns. */
  private static void saveAsJpeg(Path finalPng, Path target, ExportConfig config, boolean panorama, Decoder decoder)
      throws IOException {
    BufferedImage image = decoder.read(finalPng);
    if (image == null) {
      throw new IOException(finalPng + " is not an image Java can read");
    }
    save(image, target, config, panorama);
  }

  /**
   * Copies the PNG {@code finalPng} into {@code out}, checking its signature and header chunk; for a {@code panorama}
   * the GPano {@code iTXt} chunk goes in right after the header chunk. Read through NIO, which on Windows lets the
   * renderer replace the file meanwhile.
   */
  private static void copyPng(Path finalPng, OutputStream out, boolean panorama) throws IOException {
    try (InputStream in = Files.newInputStream(finalPng)) {
      byte[] header = new byte[PNG_SIGNATURE_LENGTH + PNG_CHUNK_OVERHEAD + PNG_HEADER_DATA_LENGTH];
      int read = 0;
      while (read < header.length) {
        int count = in.read(header, read, header.length - read);
        if (count < 0) {
          break;
        }
        read += count;
      }
      if (read < header.length || !Arrays.equals(Arrays.copyOf(header, PNG_SIGNATURE_LENGTH), PNG_SIGNATURE)
          || readInt(header, PNG_SIGNATURE_LENGTH) != PNG_HEADER_DATA_LENGTH
          || !Arrays.equals(Arrays.copyOfRange(header, PNG_SIGNATURE_LENGTH + 4, PNG_WIDTH_AT), PNG_HEADER_TYPE)) {
        throw new IOException(finalPng + " is not a PNG image");
      }
      out.write(header);
      if (panorama) {
        out.write(xmpChunk(gpanoXmp(readInt(header, PNG_WIDTH_AT), readInt(header, PNG_HEIGHT_AT))));
      }
      byte[] buffer = new byte[COPY_BUFFER];
      for (int count = in.read(buffer); count >= 0; count = in.read(buffer)) {
        out.write(buffer, 0, count);
      }
    }
  }

  /** The big-endian 32-bit integer at {@code at}. */
  private static int readInt(byte[] bytes, int at) {
    return (bytes[at] & 0xFF) << 24 | (bytes[at + 1] & 0xFF) << 16 | (bytes[at + 2] & 0xFF) << 8 | bytes[at + 3] & 0xFF;
  }

  /**
   * The XMP packet that says the image is a whole equirectangular panorama of the given size: one {@code x:xmpmeta}
   * whose {@code rdf:Description} carries the GPano properties {@code ProjectionType} (equirectangular),
   * {@code UsePanoramaViewer} (True), the full panorama's and the cropped area's size (both the image's own, as the
   * image shows the whole sphere) and the cropped area's corner (0, 0).
   */
  public static String gpanoXmp(int width, int height) {
    return "<?xpacket begin=\"\uFEFF\" id=\"W5M0MpCehiHzreSzNTczkc9d\"?>\n"
        + "<x:xmpmeta xmlns:x=\"adobe:ns:meta/\">\n"
        + " <rdf:RDF xmlns:rdf=\"http://www.w3.org/1999/02/22-rdf-syntax-ns#\">\n"
        + "  <rdf:Description rdf:about=\"\" xmlns:GPano=\"" + GPANO_NAMESPACE + "\"\n"
        + "   GPano:ProjectionType=\"equirectangular\"\n"
        + "   GPano:UsePanoramaViewer=\"True\"\n"
        + "   GPano:FullPanoWidthPixels=\"" + width + "\"\n"
        + "   GPano:FullPanoHeightPixels=\"" + height + "\"\n"
        + "   GPano:CroppedAreaImageWidthPixels=\"" + width + "\"\n"
        + "   GPano:CroppedAreaImageHeightPixels=\"" + height + "\"\n"
        + "   GPano:CroppedAreaLeftPixels=\"0\"\n"
        + "   GPano:CroppedAreaTopPixels=\"0\"/>\n"
        + " </rdf:RDF>\n"
        + "</x:xmpmeta>\n"
        + "<?xpacket end=\"w\"?>";
  }

  /**
   * Saves {@code image} to {@code target}: {@code .png} as PNG, {@code .jpg} or {@code .jpeg} (any case) as
   * baseline JPEG without alpha at the tunable {@code client.jpegQuality}. An existing target is replaced.
   *
   * @throws IllegalArgumentException for any other extension; nothing is written
   * @throws IOException if the folder cannot be written or the file cannot be written or moved; the temporary file
   *     is deleted
   */
  public static void save(BufferedImage image, Path target, ExportConfig config) throws IOException {
    save(image, target, config, false);
  }

  /**
   * As {@link #save(BufferedImage, Path, ExportConfig)}; with {@code panorama} the file also carries the GPano tags
   * ({@link #gpanoXmp}) of the image's own size (AC-16-2).
   */
  public static void save(BufferedImage image, Path target, ExportConfig config, boolean panorama)
      throws IOException {
    Objects.requireNonNull(image, "image");
    Objects.requireNonNull(config, "config");
    boolean png = isPng(target);
    String xmp = panorama ? gpanoXmp(image.getWidth(), image.getHeight()) : null;
    writeThroughTemporary(target, out -> {
      if (png) {
        writePng(image, out, xmp);
      } else {
        writeJpeg(image, out, (float) config.tunable("client.jpegQuality"), xmp);
      }
    });
  }

  /**
   * Whether {@code target} names a PNG ({@code .png}) rather than a JPEG ({@code .jpg} or {@code .jpeg}), in any case.
   *
   * @throws IllegalArgumentException for any other extension
   */
  private static boolean isPng(Path target) {
    String name = target.getFileName().toString();
    String lowerName = name.toLowerCase(Locale.ROOT);
    if (lowerName.endsWith(".png")) {
      return true;
    }
    if (lowerName.endsWith(".jpg") || lowerName.endsWith(".jpeg")) {
      return false;
    }
    throw new IllegalArgumentException("Cannot save " + name + ": the file name must end in .png, .jpg or .jpeg");
  }

  /**
   * Writes {@code content} into a fresh file beside {@code target}, then moves it over {@code target}; on any failure
   * the temporary file is deleted and the failure thrown as it is.
   */
  private static void writeThroughTemporary(Path target, Content content) throws IOException {
    // A fresh name in the target's folder (same file system, so the move is a rename); CREATE_NEW, not
    // Files.createTempFile, so the saved file gets the folder's normal permissions and not owner-only ones.
    Path temporary = target.toAbsolutePath().resolveSibling(".sunroom-save-" + UUID.randomUUID() + ".tmp");
    try {
      try (OutputStream out = Files.newOutputStream(temporary, StandardOpenOption.CREATE_NEW)) {
        content.write(out);
      }
      Files.move(temporary, target, StandardCopyOption.REPLACE_EXISTING);
    } catch (IOException | RuntimeException | Error e) {
      deleteQuietly(temporary, e);
      throw e;
    }
  }

  private static void writePng(BufferedImage image, OutputStream out, String xmp) throws IOException {
    if (xmp == null) {
      if (!ImageIO.write(image, "png", out)) {
        throw new IOException("This Java has no PNG writer");
      }
      return;
    }
    ByteArrayOutputStream encoded = new ByteArrayOutputStream();
    if (!ImageIO.write(image, "png", encoded)) {
      throw new IOException("This Java has no PNG writer");
    }
    byte[] png = encoded.toByteArray();
    int afterHeader = PNG_SIGNATURE_LENGTH + PNG_CHUNK_OVERHEAD + PNG_HEADER_DATA_LENGTH;   // the signature and IHDR
    if (png.length < afterHeader) {
      throw new IOException("The PNG writer made a file with no header chunk");
    }
    out.write(png, 0, afterHeader);
    out.write(xmpChunk(xmp));
    out.write(png, afterHeader, png.length - afterHeader);
  }

  /**
   * An uncompressed {@code iTXt} chunk holding {@code xmp} as UTF-8 under the keyword {@code XML:com.adobe.xmp}: the
   * keyword, a NUL, the compression flag and method (0, 0), an empty language tag and an empty translated keyword
   * (a NUL each), then the text; the CRC covers the type and the data.
   */
  private static byte[] xmpChunk(String xmp) throws IOException {
    byte[] text = xmp.getBytes(StandardCharsets.UTF_8);
    ByteArrayOutputStream data = new ByteArrayOutputStream();
    data.write(PNG_XMP_KEYWORD);
    data.write(0);   // the end of the keyword
    data.write(0);   // not compressed
    data.write(0);   // compression method
    data.write(0);   // no language tag
    data.write(0);   // no translated keyword
    data.write(text);
    byte[] body = data.toByteArray();
    byte[] type = "iTXt".getBytes(StandardCharsets.US_ASCII);
    CRC32 crc = new CRC32();
    crc.update(type);
    crc.update(body);
    ByteArrayOutputStream chunk = new ByteArrayOutputStream();
    writeInt(chunk, body.length);
    chunk.write(type);
    chunk.write(body);
    writeInt(chunk, (int) crc.getValue());
    return chunk.toByteArray();
  }

  private static void writeInt(OutputStream out, int value) throws IOException {
    out.write(value >>> 24);
    out.write(value >>> 16);
    out.write(value >>> 8);
    out.write(value);
  }

  /**
   * Baseline JPEG of the image, drawn onto an opaque RGB image first unless it is one already (as the renderer's
   * decoded PNG is: no second full-size copy), since JPEG has no alpha; with {@code xmp}, its APP1 segment follows the
   * JFIF APP0.
   */
  private static void writeJpeg(BufferedImage image, OutputStream out, float quality, String xmp)
      throws IOException {
    BufferedImage rgb;
    if (image.getType() == BufferedImage.TYPE_INT_RGB || image.getType() == BufferedImage.TYPE_3BYTE_BGR) {
      rgb = image;
    } else {
      rgb = new BufferedImage(image.getWidth(), image.getHeight(), BufferedImage.TYPE_INT_RGB);
      Graphics2D graphics = rgb.createGraphics();
      try {
        graphics.drawImage(image, 0, 0, null);
      } finally {
        graphics.dispose();
      }
    }

    ImageWriter writer = ImageIO.getImageWritersByFormatName("jpeg").next();
    try {
      ImageWriteParam param = writer.getDefaultWriteParam();
      param.setProgressiveMode(ImageWriteParam.MODE_DISABLED);   // baseline
      param.setCompressionMode(ImageWriteParam.MODE_EXPLICIT);
      param.setCompressionQuality(quality);
      if (xmp == null) {
        try (ImageOutputStream imageOut = ImageIO.createImageOutputStream(out)) {
          writer.setOutput(imageOut);
          writer.write(null, new IIOImage(rgb, null, null), param);
        }
        return;
      }
      ByteArrayOutputStream encoded = new ByteArrayOutputStream();
      try (ImageOutputStream imageOut = ImageIO.createImageOutputStream(encoded)) {
        writer.setOutput(imageOut);
        writer.write(null, new IIOImage(rgb, null, null), param);
      }
      byte[] jpeg = encoded.toByteArray();
      int afterApp0 = afterJfifApp0(jpeg);
      out.write(jpeg, 0, afterApp0);
      out.write(xmpSegment(xmp));
      out.write(jpeg, afterApp0, jpeg.length - afterApp0);
    } finally {
      writer.dispose();
    }
  }

  /** Where the segment after SOI and the JFIF APP0 starts (right after SOI when the writer made no APP0). */
  private static int afterJfifApp0(byte[] jpeg) throws IOException {
    int at = JPEG_SOI_LENGTH;
    if (jpeg.length < at + 4 || (jpeg[0] & 0xFF) != JPEG_MARKER || (jpeg[1] & 0xFF) != JPEG_SOI) {
      throw new IOException("The JPEG writer made a file that does not start with SOI");
    }
    if ((jpeg[at] & 0xFF) != JPEG_MARKER || (jpeg[at + 1] & 0xFF) != JPEG_APP0) {
      return at;
    }
    int end = at + 2 + (((jpeg[at + 2] & 0xFF) << 8) | (jpeg[at + 3] & 0xFF));
    if (end > jpeg.length) {
      throw new IOException("The JPEG writer made an APP0 segment that runs past the end of the file");
    }
    return end;
  }

  /** The APP1 segment of the XMP packet: the marker, the length (which counts itself), the identifier, the packet. */
  private static byte[] xmpSegment(String xmp) throws IOException {
    byte[] packet = xmp.getBytes(StandardCharsets.UTF_8);
    int length = 2 + JPEG_XMP_HEADER.length + packet.length;
    if (length > JPEG_SEGMENT_MAX) {
      throw new IOException("The panorama's tags do not fit one JPEG segment");
    }
    ByteArrayOutputStream segment = new ByteArrayOutputStream();
    segment.write(JPEG_MARKER);
    segment.write(JPEG_APP1);
    segment.write(length >>> 8);
    segment.write(length);
    segment.write(JPEG_XMP_HEADER);
    segment.write(packet);
    return segment.toByteArray();
  }

  private static void deleteQuietly(Path temporary, Throwable failure) {
    try {
      Files.deleteIfExists(temporary);
    } catch (IOException | RuntimeException e) {
      failure.addSuppressed(e);
    }
  }
}
