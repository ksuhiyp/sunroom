// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.awt.image.BufferedImage;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.StringReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.Collections;
import java.util.Iterator;
import java.util.List;
import java.util.Random;
import java.util.stream.Collectors;
import java.util.stream.Stream;
import java.util.zip.CRC32;
import javax.imageio.IIOImage;
import javax.imageio.ImageIO;
import javax.imageio.ImageReader;
import javax.imageio.ImageWriteParam;
import javax.imageio.ImageWriter;
import javax.imageio.metadata.IIOMetadata;
import javax.imageio.metadata.IIOMetadataNode;
import javax.imageio.stream.ImageInputStream;
import javax.imageio.stream.ImageOutputStream;
import javax.xml.parsers.DocumentBuilderFactory;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.w3c.dom.Document;
import org.w3c.dom.Element;
import org.w3c.dom.Node;
import org.xml.sax.InputSource;
import sh3dgpu.PanoramaTags;
import sh3dgpu.exporter.ExportConfig;

/**
 * Save... writes the rendered image as PNG or JPEG at full resolution (AC-08-1), through a temporary file in the
 * target's folder that is moved over the target. Writing and reading go through ImageIO, which works headless.
 * A Spherical render's file also carries the GPano 360-degree tags (AC-16-2), read back by {@link PanoramaTags}.
 * Since P3-3 (BL-030) Save... writes from the renderer's {@code final.png} ({@link ImageSaver#saveFile}): a PNG is its
 * bytes, a JPEG is decoded from it and encoded then.
 */
class ImageSaverTest {
  private static final int MID_GREY = 128;

  private final ExportConfig config = ExportConfig.load();

  @TempDir
  Path folder;

  /** An opaque ARGB image filled with mid grey: what the renderer's decoded final.png can look like. */
  private static BufferedImage greyArgb(int width, int height) {
    BufferedImage image = new BufferedImage(width, height, BufferedImage.TYPE_INT_ARGB);
    int grey = 0xFF000000 | (MID_GREY << 16) | (MID_GREY << 8) | MID_GREY;
    for (int y = 0; y < height; y++) {
      for (int x = 0; x < width; x++) {
        image.setRGB(x, y, grey);
      }
    }
    return image;
  }

  /** Seeded noise, which a JPEG cannot squeeze: its size follows the compression quality. */
  private static BufferedImage noise(int width, int height) {
    Random random = new Random(42);
    BufferedImage image = new BufferedImage(width, height, BufferedImage.TYPE_INT_RGB);
    for (int y = 0; y < height; y++) {
      for (int x = 0; x < width; x++) {
        image.setRGB(x, y, random.nextInt(0x1000000));
      }
    }
    return image;
  }

  private static List<String> names(Path directory) throws IOException {
    try (Stream<Path> children = Files.list(directory)) {
      return children.map(path -> path.getFileName().toString()).sorted().collect(Collectors.toList());
    }
  }

  private static int channel(int rgb, int shift) {
    return (rgb >> shift) & 0xFF;
  }

  /** The size of a reference JPEG of the image at the given quality, encoded here the plain way. */
  private static int referenceJpegSize(BufferedImage rgb, float quality) throws IOException {
    ImageWriter writer = ImageIO.getImageWritersByFormatName("jpeg").next();
    ImageWriteParam param = writer.getDefaultWriteParam();
    param.setCompressionMode(ImageWriteParam.MODE_EXPLICIT);
    param.setCompressionQuality(quality);
    ByteArrayOutputStream bytes = new ByteArrayOutputStream();
    try (ImageOutputStream output = ImageIO.createImageOutputStream(bytes)) {
      writer.setOutput(output);
      writer.write(null, new IIOImage(rgb, null, null), param);
    } finally {
      writer.dispose();
    }
    return bytes.size();
  }

  /** The "process" attribute of the JPEG's start-of-frame marker: 0 is baseline, 2 is progressive. */
  private static String jpegProcess(Path file) throws IOException {
    try (ImageInputStream input = ImageIO.createImageInputStream(file.toFile())) {
      Iterator<ImageReader> readers = ImageIO.getImageReaders(input);
      assertTrue(readers.hasNext(), "no ImageIO reader for " + file);
      ImageReader reader = readers.next();
      try {
        reader.setInput(input);
        IIOMetadata metadata = reader.getImageMetadata(0);
        Node root = metadata.getAsTree("javax_imageio_jpeg_image_1.0");
        Node markers = root.getFirstChild().getNextSibling();   // JPEGvariety, then markerSequence
        assertEquals("markerSequence", markers.getNodeName());
        for (Node marker = markers.getFirstChild(); marker != null; marker = marker.getNextSibling()) {
          if ("sof".equals(marker.getNodeName())) {
            return ((IIOMetadataNode) marker).getAttribute("process");
          }
        }
        throw new AssertionError("no sof marker in " + file);
      } finally {
        reader.dispose();
      }
    }
  }

  // ---- AC-08-1: full resolution, both formats ----

  @Tag("AC-08-1")
  @Test
  void AC_08_1_pngAndJpegKeepTheFullResolution() throws IOException {
    BufferedImage image = greyArgb(1600, 1200);
    Path png = folder.resolve("render.png");
    Path jpg = folder.resolve("render.jpg");

    ImageSaver.save(image, png, config);
    ImageSaver.save(image, jpg, config);

    BufferedImage pngBack = ImageIO.read(png.toFile());
    BufferedImage jpgBack = ImageIO.read(jpg.toFile());
    assertNotNull(pngBack, "PNG not readable");
    assertNotNull(jpgBack, "JPEG not readable");
    assertEquals(1600, pngBack.getWidth());
    assertEquals(1200, pngBack.getHeight());
    assertEquals(1600, jpgBack.getWidth());
    assertEquals(1200, jpgBack.getHeight());
    assertFalse(jpgBack.getColorModel().hasAlpha(), "a JPEG has no alpha");
    assertEquals(3, jpgBack.getRaster().getNumBands(), "a JPEG has three channels");

    for (int[] point : new int[][] {{0, 0}, {800, 600}, {1599, 1199}}) {
      int pngPixel = pngBack.getRGB(point[0], point[1]);
      int jpgPixel = jpgBack.getRGB(point[0], point[1]);
      for (int shift = 0; shift <= 16; shift += 8) {
        assertEquals(MID_GREY, channel(pngPixel, shift), "PNG at " + point[0] + "," + point[1]);
        assertTrue(Math.abs(MID_GREY - channel(jpgPixel, shift)) <= 3,
            "JPEG at " + point[0] + "," + point[1] + " is " + channel(jpgPixel, shift));
      }
    }
    assertEquals(Arrays.asList("render.jpg", "render.png"), names(folder), "no temporary file is left");
  }

  @Test
  void jpegIsBaselineAtTheConfiguredQuality() throws IOException {
    BufferedImage image = noise(256, 256);
    Path jpg = folder.resolve("noise.jpg");

    ImageSaver.save(image, jpg, config);

    assertEquals("0", jpegProcess(jpg), "baseline JPEG (SOF0)");
    float quality = (float) config.tunable("client.jpegQuality");
    long size = Files.size(jpg);
    // Noise makes the size follow the quality: the file sits between slightly lower and slightly higher settings
    // and so is neither at the ImageIO default (0.75) nor at maximum quality.
    assertTrue(size > referenceJpegSize(image, quality - 0.1f), "below the configured quality: " + size);
    assertTrue(size < referenceJpegSize(image, Math.min(1f, quality + 0.05f)),
        "above the configured quality: " + size);
  }

  @Test
  void pngKeepsTheAlphaOfTheImage() throws IOException {
    BufferedImage image = new BufferedImage(8, 8, BufferedImage.TYPE_INT_ARGB);
    image.setRGB(3, 3, 0x80FF0000);
    Path png = folder.resolve("alpha.png");

    ImageSaver.save(image, png, config);

    BufferedImage back = ImageIO.read(png.toFile());
    assertEquals(0x80FF0000, back.getRGB(3, 3));
  }

  @Test
  void extensionIsCheckedWithoutRegardToCase() throws IOException {
    BufferedImage image = greyArgb(32, 24);
    for (String name : new String[] {"a.PNG", "b.JPG", "c.JpEg", "d.jpeg", "e.Png"}) {
      Path target = folder.resolve(name);
      ImageSaver.save(image, target, config);
      BufferedImage back = ImageIO.read(target.toFile());
      assertNotNull(back, name);
      assertEquals(32, back.getWidth(), name);
      assertEquals(24, back.getHeight(), name);
    }
    // the format follows the extension, not its case: PNG signature or JPEG start-of-image
    assertEquals(0x89, Files.readAllBytes(folder.resolve("a.PNG"))[0] & 0xFF);
    assertEquals(0xFF, Files.readAllBytes(folder.resolve("b.JPG"))[0] & 0xFF);
    assertEquals(0xD8, Files.readAllBytes(folder.resolve("c.JpEg"))[1] & 0xFF);
  }

  @Test
  void anotherExtensionIsRefusedAndWritesNothing() throws IOException {
    BufferedImage image = greyArgb(8, 8);
    for (String name : new String[] {"a.bmp", "b.gif", "c.exr", "d", "e.png.txt", "f.pngx"}) {
      IllegalArgumentException e = assertThrows(IllegalArgumentException.class,
          () -> ImageSaver.save(image, folder.resolve(name), config), name);
      assertTrue(e.getMessage().contains(name), "the message names the file: " + e.getMessage());
    }
    assertEquals(Collections.emptyList(), names(folder), "nothing is written for a refused extension");
  }

  // ---- temporary file and move ----

  @Test
  void anExistingTargetIsReplaced() throws IOException {
    Path target = folder.resolve("render.png");
    Files.write(target, "old".getBytes(StandardCharsets.UTF_8));

    ImageSaver.save(greyArgb(40, 30), target, config);

    BufferedImage back = ImageIO.read(target.toFile());
    assertNotNull(back, "the old file is replaced by a PNG");
    assertEquals(40, back.getWidth());
    assertEquals(Collections.singletonList("render.png"), names(folder));
  }

  @Test
  void aFailedMoveLeavesNoTemporaryFile() throws IOException {
    // A non-empty directory in the target's place: the temporary file is written, the move fails.
    Path target = folder.resolve("render.png");
    Files.createDirectory(target);
    Files.write(target.resolve("keep.txt"), "x".getBytes(StandardCharsets.UTF_8));

    assertThrows(IOException.class, () -> ImageSaver.save(greyArgb(16, 16), target, config));

    assertEquals(Collections.singletonList("render.png"), names(folder), "only the target is in the folder");
    assertEquals(Collections.singletonList("keep.txt"), names(target));
  }

  @Test
  void aMissingFolderIsAnIoException() {
    Path target = folder.resolve("nowhere").resolve("render.jpg");

    assertThrows(IOException.class, () -> ImageSaver.save(greyArgb(16, 16), target, config));
  }

  @Test
  void aNullImageIsRefusedBeforeAnythingIsWritten() throws IOException {
    assertThrows(NullPointerException.class, () -> ImageSaver.save(null, folder.resolve("render.png"), config));
    assertEquals(Collections.emptyList(), names(folder));
  }

  // ---- BL-030: Save... from the renderer's final.png ----

  /**
   * The image as the renderer's {@code final.png} in a job folder of {@link #folder}: with an {@code sRGB} chunk after
   * the header, as Pillow writes the renderer's PNGs and Java's encoder does not, so a copy keeps it and a re-encode
   * would not.
   */
  private Path finalPng(BufferedImage image) throws IOException {
    ByteArrayOutputStream encoded = new ByteArrayOutputStream();
    assertTrue(ImageIO.write(image, "png", encoded));
    byte[] plain = encoded.toByteArray();
    int afterHeader = 8 + 12 + 13;   // the signature and the 13-byte IHDR chunk
    byte[] type = "sRGB".getBytes(StandardCharsets.US_ASCII);
    CRC32 crc = new CRC32();
    crc.update(type);
    crc.update(0);   // rendering intent: perceptual
    ByteArrayOutputStream withSrgb = new ByteArrayOutputStream();
    withSrgb.write(plain, 0, afterHeader);
    withSrgb.write(new byte[] {0, 0, 0, 1});   // the chunk's length
    withSrgb.write(type);
    withSrgb.write(0);
    int value = (int) crc.getValue();
    withSrgb.write(new byte[] {(byte) (value >>> 24), (byte) (value >>> 16), (byte) (value >>> 8), (byte) value});
    withSrgb.write(plain, afterHeader, plain.length - afterHeader);
    Path job = Files.createDirectories(folder.resolve("job"));
    return Files.write(job.resolve("final.png"), withSrgb.toByteArray());
  }

  @Tag("BL-030")
  @Test
  void BL_030_aPngIsSavedByteForByte() throws IOException {
    Path png = finalPng(noise(320, 240));
    Path target = folder.resolve("render.png");

    ImageSaver.saveFile(png, target, config, false);

    assertArrayEquals(Files.readAllBytes(png), Files.readAllBytes(target), "the renderer's file, not re-encoded");
    assertEquals(Arrays.asList("job", "render.png"), names(folder), "no temporary file is left");
    assertEquals(Collections.singletonList("final.png"), names(folder.resolve("job")), "the job folder untouched");
  }

  @Tag("BL-030")
  @Tag("AC-16-2")
  @Test
  void aPanoramaPngGainsItsTagsAndKeepsItsPixels() throws IOException {
    BufferedImage image = noise(512, 256);
    Path png = finalPng(image);
    Path target = folder.resolve("panorama.png");

    ImageSaver.saveFile(png, target, config, true);

    assertEquals(ImageSaver.gpanoXmp(512, 256), PanoramaTags.xmp(target), "the tags of the file's own size");
    assertSamePixels(image, ImageIO.read(target.toFile()));
    byte[] source = Files.readAllBytes(png);
    byte[] saved = Files.readAllBytes(target);
    int afterHeader = 8 + 12 + 13;   // the signature and the 13-byte IHDR chunk
    int chunk = 12 + ((saved[afterHeader] & 0xFF) << 24 | (saved[afterHeader + 1] & 0xFF) << 16
        | (saved[afterHeader + 2] & 0xFF) << 8 | (saved[afterHeader + 3] & 0xFF));
    assertEquals("iTXt", new String(saved, afterHeader + 4, 4, StandardCharsets.US_ASCII), "one chunk after IHDR");
    assertEquals(source.length + chunk, saved.length, "the source's bytes and that chunk, nothing else");
    assertArrayEquals(Arrays.copyOfRange(source, 0, afterHeader), Arrays.copyOfRange(saved, 0, afterHeader));
    assertArrayEquals(Arrays.copyOfRange(source, afterHeader, source.length),
        Arrays.copyOfRange(saved, afterHeader + chunk, saved.length), "the image data copied as it is");
    assertEquals(Arrays.asList("job", "panorama.png"), names(folder), "no temporary file is left");
  }

  @Tag("BL-030")
  @Test
  void aJpegIsEncodedFromTheFile() throws IOException {
    BufferedImage image = noise(256, 256);
    Path png = finalPng(image);
    Path jpg = folder.resolve("render.jpg");

    ImageSaver.saveFile(png, jpg, config, false);

    BufferedImage back = ImageIO.read(jpg.toFile());
    assertNotNull(back, "JPEG not readable");
    assertEquals(256, back.getWidth());
    assertEquals(256, back.getHeight());
    assertFalse(back.getColorModel().hasAlpha(), "a JPEG has no alpha");
    assertEquals("0", jpegProcess(jpg), "baseline JPEG (SOF0)");
    float quality = (float) config.tunable("client.jpegQuality");
    long size = Files.size(jpg);
    assertTrue(size > referenceJpegSize(image, quality - 0.1f), "below the configured quality: " + size);
    assertTrue(size < referenceJpegSize(image, Math.min(1f, quality + 0.05f)),
        "above the configured quality: " + size);
    assertNull(PanoramaTags.xmp(jpg), "not a panorama");

    Path panorama = folder.resolve("panorama.JPEG");
    ImageSaver.saveFile(png, panorama, config, true);
    assertEquals(ImageSaver.gpanoXmp(256, 256), PanoramaTags.xmp(panorama), "a panorama's JPEG carries its tags");
    assertEquals(Arrays.asList("job", "panorama.JPEG", "render.jpg"), names(folder), "no temporary file is left");
  }

  @Tag("BL-030")
  @Test
  void anOutOfMemoryWhileMakingAJpegIsAnIoExceptionThatSaysSaveAsPng() throws IOException {
    Path png = finalPng(noise(64, 48));
    OutOfMemoryError heap = new OutOfMemoryError("Java heap space");

    // Caught here, not by assertThrows: JUnit rethrows an OutOfMemoryError, which ends the whole test run.
    Throwable thrown = null;
    try {
      ImageSaver.saveFile(png, folder.resolve("r.jpg"), config, false, file -> {
        throw heap;
      });
    } catch (Throwable caught) {
      thrown = caught;
    }

    assertTrue(thrown instanceof IOException, "an IOException, not the error itself: " + thrown);
    IOException failure = (IOException) thrown;
    assertEquals(ImageSaver.SAVE_OUT_OF_MEMORY, failure.getMessage(), "the key of the sentence");
    assertEquals("GPU_PHOTO.saveOutOfMemory", ImageSaver.SAVE_OUT_OF_MEMORY);
    assertSame(heap, failure.getCause());
    assertTrue(ImageSaver.outOfMemory(failure));
    assertFalse(ImageSaver.outOfMemory(new IOException("There is not enough space on the disk")));
    assertFalse(ImageSaver.outOfMemory(heap), "only the save's own exception");
    assertEquals(Collections.singletonList("job"), names(folder), "no temporary file is left");
  }

  @Tag("BL-030")
  @Test
  void aSourceThatIsNotAPngIsRefusedAndWritesNothing() throws IOException {
    Path job = Files.createDirectories(folder.resolve("job"));
    Path notPng = Files.write(job.resolve("final.png"), "not a PNG at all, but long enough".getBytes(
        StandardCharsets.US_ASCII));

    for (String name : new String[] {"a.png", "b.png", "c.jpg"}) {
      boolean panorama = !"a.png".equals(name);
      assertThrows(IOException.class, () -> ImageSaver.saveFile(notPng, folder.resolve(name), config, panorama),
          name);
    }
    assertThrows(IOException.class,
        () -> ImageSaver.saveFile(job.resolve("missing.png"), folder.resolve("d.png"), config, false));
    assertEquals(Collections.singletonList("job"), names(folder), "nothing written, no temporary file left");
  }

  @Tag("BL-030")
  @Test
  void saveFileRefusesAnotherExtension() throws IOException {
    Path png = finalPng(noise(16, 16));

    IllegalArgumentException e = assertThrows(IllegalArgumentException.class,
        () -> ImageSaver.saveFile(png, folder.resolve("render.bmp"), config, false));

    assertTrue(e.getMessage().contains("render.bmp"), e.getMessage());
    assertEquals(Collections.singletonList("job"), names(folder));
  }

  // ---- AC-16-2: the panorama's 360-degree tags ----

  private static final String GPANO_NAMESPACE = "http://ns.google.com/photos/1.0/panorama/";
  private static final String RDF_NAMESPACE = "http://www.w3.org/1999/02/22-rdf-syntax-ns#";

  /** The rdf:Description of an XMP packet, parsed as XML with namespaces (the packet must be well-formed). */
  private static Element description(String xmp) throws Exception {
    DocumentBuilderFactory factory = DocumentBuilderFactory.newInstance();
    factory.setNamespaceAware(true);
    factory.setFeature("http://apache.org/xml/features/disallow-doctype-decl", true);
    Document document = factory.newDocumentBuilder().parse(new InputSource(new StringReader(xmp)));
    assertEquals("xmpmeta", document.getDocumentElement().getLocalName(), "the packet's root is x:xmpmeta");
    assertEquals("adobe:ns:meta/", document.getDocumentElement().getNamespaceURI());
    assertEquals(1, document.getElementsByTagNameNS(RDF_NAMESPACE, "Description").getLength());
    return (Element) document.getElementsByTagNameNS(RDF_NAMESPACE, "Description").item(0);
  }

  private static String gpano(Element description, String name) {
    assertTrue(description.hasAttributeNS(GPANO_NAMESPACE, name), "GPano:" + name + " is missing");
    return description.getAttributeNS(GPANO_NAMESPACE, name);
  }

  /** The two images have the same size and the same pixels (a PNG is lossless). */
  private static void assertSamePixels(BufferedImage expected, BufferedImage actual) {
    assertEquals(expected.getWidth(), actual.getWidth());
    assertEquals(expected.getHeight(), actual.getHeight());
    for (int y = 0; y < expected.getHeight(); y++) {
      for (int x = 0; x < expected.getWidth(); x++) {
        assertEquals(expected.getRGB(x, y), actual.getRGB(x, y), "pixel " + x + "," + y);
      }
    }
  }

  @Tag("AC-16-2")
  @Test
  void AC_16_2_aPanoramaPngCarriesTheGPanoXmpInAnITXtChunk() throws IOException {
    BufferedImage image = noise(512, 256);
    Path png = folder.resolve("panorama.png");

    ImageSaver.save(image, png, config, true);

    assertEquals(ImageSaver.gpanoXmp(512, 256), PanoramaTags.xmp(png));
    BufferedImage back = ImageIO.read(png.toFile());
    assertNotNull(back, "PNG not readable");
    assertSamePixels(image, back);
    assertEquals(Collections.singletonList("panorama.png"), names(folder), "no temporary file is left");

    // The chunk is where a reader looks (after IHDR), and its CRC is the one libpng and Pillow check, which ImageIO
    // does not: recomputed here over the type and the data, and a flipped byte of the packet is caught.
    byte[] bytes = Files.readAllBytes(png);
    int chunk = 8 + 12 + 13;   // the signature and the 13-byte IHDR chunk
    int length = ((bytes[chunk] & 0xFF) << 24) | ((bytes[chunk + 1] & 0xFF) << 16) | ((bytes[chunk + 2] & 0xFF) << 8)
        | (bytes[chunk + 3] & 0xFF);
    assertEquals("iTXt", new String(bytes, chunk + 4, 4, StandardCharsets.US_ASCII), "the iTXt chunk follows IHDR");
    CRC32 crc = new CRC32();
    crc.update(bytes, chunk + 4, 4 + length);
    int stored = ((bytes[chunk + 8 + length] & 0xFF) << 24) | ((bytes[chunk + 9 + length] & 0xFF) << 16)
        | ((bytes[chunk + 10 + length] & 0xFF) << 8) | (bytes[chunk + 11 + length] & 0xFF);
    assertEquals((int) crc.getValue(), stored, "the chunk's CRC covers its type and its data");
    bytes[chunk + 8 + length - 10] ^= 0x01;   // a byte of the packet's tail
    Path corrupt = folder.resolve("corrupt.png");
    Files.write(corrupt, bytes);
    IOException bad = assertThrows(IOException.class, () -> PanoramaTags.xmp(corrupt));
    assertTrue(bad.getMessage().contains("CRC"), bad.getMessage());
  }

  @Tag("AC-16-2")
  @Test
  void AC_16_2_aPanoramaJpegCarriesTheGPanoXmpInAnApp1Segment() throws IOException {
    BufferedImage image = noise(512, 256);
    Path jpg = folder.resolve("panorama.jpg");

    ImageSaver.save(image, jpg, config, true);

    byte[] bytes = Files.readAllBytes(jpg);
    assertEquals(0xFF, bytes[0] & 0xFF, "SOI");
    assertEquals(0xD8, bytes[1] & 0xFF, "SOI");
    assertEquals(0xFF, bytes[2] & 0xFF, "the JFIF APP0 follows SOI");
    assertEquals(0xE0, bytes[3] & 0xFF, "the JFIF APP0 follows SOI");
    assertEquals("JFIF", new String(bytes, 6, 4, StandardCharsets.US_ASCII));
    int app0Length = ((bytes[4] & 0xFF) << 8) | (bytes[5] & 0xFF);
    int app1 = 4 + app0Length;   // the marker, then the length (which counts itself)
    assertEquals(0xFF, bytes[app1] & 0xFF, "the XMP APP1 follows the APP0");
    assertEquals(0xE1, bytes[app1 + 1] & 0xFF, "the XMP APP1 follows the APP0");
    int app1Length = ((bytes[app1 + 2] & 0xFF) << 8) | (bytes[app1 + 3] & 0xFF);
    String header = "http://ns.adobe.com/xap/1.0/\0";
    assertEquals(header, new String(bytes, app1 + 4, header.length(), StandardCharsets.US_ASCII));
    assertEquals(app1Length - 2 - header.length(),
        ImageSaver.gpanoXmp(512, 256).getBytes(StandardCharsets.UTF_8).length, "the segment holds the whole packet");
    assertEquals(ImageSaver.gpanoXmp(512, 256), PanoramaTags.xmp(jpg));

    BufferedImage back = ImageIO.read(jpg.toFile());
    assertNotNull(back, "JPEG not readable");
    assertEquals(512, back.getWidth());
    assertEquals(256, back.getHeight());
    assertEquals("0", jpegProcess(jpg), "baseline JPEG (SOF0)");
    float quality = (float) config.tunable("client.jpegQuality");
    long size = Files.size(jpg) - (2 + app1Length);   // without the tags, as the other JPEG checks measure it
    assertTrue(size > referenceJpegSize(image, quality - 0.1f), "below the configured quality: " + size);
    assertTrue(size < referenceJpegSize(image, Math.min(1f, quality + 0.05f)),
        "above the configured quality: " + size);
    assertEquals(Collections.singletonList("panorama.jpg"), names(folder), "no temporary file is left");
  }

  @Tag("AC-16-2")
  @Test
  void AC_16_2_anImageThatIsNotAPanoramaGetsNoTags() throws IOException {
    BufferedImage image = noise(64, 32);
    for (String name : new String[] {"a.png", "b.jpg", "c.JPEG"}) {
      Path threeArguments = folder.resolve("three-" + name);
      Path notPanorama = folder.resolve("false-" + name);

      ImageSaver.save(image, threeArguments, config);
      ImageSaver.save(image, notPanorama, config, false);

      assertNull(PanoramaTags.xmp(threeArguments), "the three-argument save of " + name);
      assertNull(PanoramaTags.xmp(notPanorama), "panorama false for " + name);
      assertNotNull(ImageIO.read(threeArguments.toFile()), name);
    }
  }

  @Tag("AC-16-2")
  @Test
  void AC_16_2_theGPanoPacketNamesTheImagesOwnSize() throws Exception {
    Element description = description(ImageSaver.gpanoXmp(1024, 512));

    assertEquals("equirectangular", gpano(description, "ProjectionType"));
    assertEquals("True", gpano(description, "UsePanoramaViewer"));
    assertEquals("1024", gpano(description, "FullPanoWidthPixels"));
    assertEquals("512", gpano(description, "FullPanoHeightPixels"));
    assertEquals("1024", gpano(description, "CroppedAreaImageWidthPixels"));
    assertEquals("512", gpano(description, "CroppedAreaImageHeightPixels"));
    assertEquals("0", gpano(description, "CroppedAreaLeftPixels"));
    assertEquals("0", gpano(description, "CroppedAreaTopPixels"));

    Element other = description(ImageSaver.gpanoXmp(3000, 1500));
    assertEquals("3000", gpano(other, "FullPanoWidthPixels"));
    assertEquals("1500", gpano(other, "CroppedAreaImageHeightPixels"));
  }
}
