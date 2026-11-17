// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.awt.image.BufferedImage;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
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
import javax.imageio.IIOImage;
import javax.imageio.ImageIO;
import javax.imageio.ImageReader;
import javax.imageio.ImageWriteParam;
import javax.imageio.ImageWriter;
import javax.imageio.metadata.IIOMetadata;
import javax.imageio.metadata.IIOMetadataNode;
import javax.imageio.stream.ImageInputStream;
import javax.imageio.stream.ImageOutputStream;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.w3c.dom.Node;
import sh3dgpu.exporter.ExportConfig;

/**
 * Save... writes the rendered image as PNG or JPEG at full resolution (AC-08-1), through a temporary file in the
 * target's folder that is moved over the target. Writing and reading go through ImageIO, which works headless.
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
}
