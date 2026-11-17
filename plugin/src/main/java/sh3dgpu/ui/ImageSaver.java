// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import java.awt.Graphics2D;
import java.awt.image.BufferedImage;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;
import java.util.Locale;
import java.util.Objects;
import java.util.UUID;
import javax.imageio.IIOImage;
import javax.imageio.ImageIO;
import javax.imageio.ImageWriteParam;
import javax.imageio.ImageWriter;
import javax.imageio.stream.ImageOutputStream;
import sh3dgpu.exporter.ExportConfig;

/**
 * Save... in the GPU Photo dialog: writes the rendered image as PNG or JPEG at its full resolution (AC-08-1).
 * Blocking file I/O: call it off the event thread. The file is written next to the target under a temporary name
 * and then moved over the target, so a failed save never leaves a half-written image or a stray temporary file.
 */
public final class ImageSaver {
  private ImageSaver() {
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
    Objects.requireNonNull(image, "image");
    Objects.requireNonNull(config, "config");
    String name = target.getFileName().toString();
    String lowerName = name.toLowerCase(Locale.ROOT);
    boolean png = lowerName.endsWith(".png");
    boolean jpeg = lowerName.endsWith(".jpg") || lowerName.endsWith(".jpeg");
    if (!png && !jpeg) {
      throw new IllegalArgumentException("Cannot save " + name + ": the file name must end in .png, .jpg or .jpeg");
    }

    // A fresh name in the target's folder (same file system, so the move is a rename); CREATE_NEW, not
    // Files.createTempFile, so the saved file gets the folder's normal permissions and not owner-only ones.
    Path temporary = target.toAbsolutePath().resolveSibling(".sunroom-save-" + UUID.randomUUID() + ".tmp");
    try {
      try (OutputStream out = Files.newOutputStream(temporary, StandardOpenOption.CREATE_NEW)) {
        if (png) {
          writePng(image, out);
        } else {
          writeJpeg(image, out, (float) config.tunable("client.jpegQuality"));
        }
      }
      Files.move(temporary, target, StandardCopyOption.REPLACE_EXISTING);
    } catch (IOException | RuntimeException | Error e) {
      deleteQuietly(temporary, e);
      throw e;
    }
  }

  private static void writePng(BufferedImage image, OutputStream out) throws IOException {
    if (!ImageIO.write(image, "png", out)) {
      throw new IOException("This Java has no PNG writer");
    }
  }

  /** Baseline JPEG of the image drawn onto an opaque RGB image, since JPEG has no alpha. */
  private static void writeJpeg(BufferedImage image, OutputStream out, float quality) throws IOException {
    BufferedImage rgb = new BufferedImage(image.getWidth(), image.getHeight(), BufferedImage.TYPE_INT_RGB);
    Graphics2D graphics = rgb.createGraphics();
    try {
      graphics.drawImage(image, 0, 0, null);
    } finally {
      graphics.dispose();
    }

    ImageWriter writer = ImageIO.getImageWritersByFormatName("jpeg").next();
    try {
      ImageWriteParam param = writer.getDefaultWriteParam();
      param.setProgressiveMode(ImageWriteParam.MODE_DISABLED);   // baseline
      param.setCompressionMode(ImageWriteParam.MODE_EXPLICIT);
      param.setCompressionQuality(quality);
      try (ImageOutputStream imageOut = ImageIO.createImageOutputStream(out)) {
        writer.setOutput(imageOut);
        writer.write(null, new IIOImage(rgb, null, null), param);
      }
    } finally {
      writer.dispose();
    }
  }

  private static void deleteQuietly(Path temporary, Throwable failure) {
    try {
      Files.deleteIfExists(temporary);
    } catch (IOException | RuntimeException e) {
      failure.addSuppressed(e);
    }
  }
}
