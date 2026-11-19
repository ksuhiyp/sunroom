// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.compare;

import com.eteks.sweethome3d.j3d.AbstractPhotoRenderer;
import com.eteks.sweethome3d.model.Home;
import java.awt.image.BufferedImage;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import javax.imageio.ImageIO;

/**
 * A SunFlow reference image, rendered as SH3D's photo panel renders at its best quality
 * (vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/swing/PhotoPanel.java:820-844): SH3D's own
 * {@code PhotoRenderer}, created through the public {@code AbstractPhotoRenderer.createInstance}, quality
 * {@code HIGH}, the home's camera. A test may use SH3D's {@code j3d} classes; the plugin's own {@code j3d} use stays in
 * {@code sh3dgpu.exporter}.
 */
public final class SunflowReference {
  /** SH3D's SunFlow renderer, by name as the photo panel names it. */
  static final String RENDERER = "com.eteks.sweethome3d.j3d.PhotoRenderer";

  private SunflowReference() {
  }

  /**
   * Renders {@code clone} from its own camera into a {@code width} x {@code height} PNG at {@code png}. A new renderer
   * for each image: SunFlow's {@code init()} runs at a renderer's first image only and fixes the scene, the sky and
   * the ceiling light for every later one (j3d/PhotoRenderer.java:212-458, 483-485), so a renderer is never reused.
   * The PNG is written to a temporary file beside {@code png} and moved into place, so {@code png} is never half
   * written.
   *
   * @param clone the snapshot clone, with the case's settings applied; never the open home
   * @throws IllegalStateException if SH3D fell back to another renderer class
   * @throws IOException if the PNG cannot be written
   */
  public static void render(Home clone, int width, int height, Path png) throws IOException {
    AbstractPhotoRenderer renderer = AbstractPhotoRenderer.createInstance(RENDERER, clone, null,
        AbstractPhotoRenderer.Quality.HIGH);
    BufferedImage image;
    try {
      if (!RENDERER.equals(renderer.getClass().getName())) {
        throw new IllegalStateException("SunFlow is unavailable: SH3D fell back to " + renderer.getClass().getName());
      }
      image = new BufferedImage(width, height, BufferedImage.TYPE_INT_RGB);
      renderer.render(image, clone.getCamera(), null);
    } finally {
      renderer.dispose();
    }
    Path temporary = Files.createTempFile(png.getParent(), png.getFileName().toString(), ".tmp");
    try {
      if (!ImageIO.write(image, "png", temporary.toFile())) {
        throw new IOException("No PNG writer for " + png);
      }
      Files.move(temporary, png, StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
    } finally {
      Files.deleteIfExists(temporary);
    }
  }
}
