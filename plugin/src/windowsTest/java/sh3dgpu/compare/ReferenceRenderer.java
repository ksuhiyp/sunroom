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
 * A reference image of one of SH3D's own photo engines, rendered as SH3D's photo panel renders
 * (vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/swing/PhotoPanel.java:820-844): the engine's renderer,
 * created through the public {@code AbstractPhotoRenderer.createInstance}, the home's camera, at the photo panel's best
 * quality ({@code HIGH}) unless a caller asks for another (the README's quick pass asks for {@code LOW}).
 * SunFlow ({@code PhotoRenderer}) and YafaRay ({@code YafarayRenderer}) are both bundled with SH3D 7.6.1; YafaRay
 * loads its native library and plugins from {@code java.library.path} (j3d/YafarayRenderer.java:160-171, so
 * tools/windows_test.sh adds {@code <SH3D>\lib\yafaray}). Comparison only: neither is the look reference (spec §5.5).
 * A test may use SH3D's {@code j3d} classes; the plugin's own {@code j3d} use stays in {@code sh3dgpu.exporter}.
 */
public final class ReferenceRenderer {
  /** SH3D's photo engines, by the class names the photo panel uses, with the cache folder of each. */
  public enum Engine {
    SUNFLOW("com.eteks.sweethome3d.j3d.PhotoRenderer", "sunflow", "SunFlow"),
    YAFARAY("com.eteks.sweethome3d.j3d.YafarayRenderer", "yafaray", "YafaRay");

    final String rendererClass;
    /** The folder of {@code sunroom.compare} its references are cached in (SunFlow's is unchanged since Plan 2). */
    final String folder;
    final String displayName;

    Engine(String rendererClass, String folder, String displayName) {
      this.rendererClass = rendererClass;
      this.folder = folder;
      this.displayName = displayName;
    }
  }

  private ReferenceRenderer() {
  }

  /**
   * Renders {@code clone} from its own camera with {@code engine} into a {@code width} x {@code height} PNG at
   * {@code png}. A new renderer for each image: SunFlow's {@code init()} runs at a renderer's first image only and
   * fixes the scene, the sky and the ceiling light for every later one (j3d/PhotoRenderer.java:212-458, 483-485), so
   * a renderer is never reused. The PNG is written to a temporary file beside {@code png} and moved into place, so
   * {@code png} is never half written.
   *
   * @param clone the snapshot clone, with the case's settings applied; never the open home
   * @throws IllegalStateException if SH3D fell back to another renderer class (bench/BenchRender.java:57-60)
   * @throws IOException if the PNG cannot be written
   */
  public static void render(Engine engine, Home clone, int width, int height, Path png) throws IOException {
    render(engine, clone, width, height, png, AbstractPhotoRenderer.Quality.HIGH);
  }

  /** {@link #render(Engine, Home, int, int, Path)} at {@code quality}. */
  public static void render(Engine engine, Home clone, int width, int height, Path png,
      AbstractPhotoRenderer.Quality quality) throws IOException {
    render(engine.rendererClass, engine.displayName, clone, width, height, png, quality);
  }

  /**
   * {@link #render}, or why not: null when the PNG was written, else the failure's class and message. For YafaRay,
   * whose failure never fails a comparison case (spec §5.5): a missing native library, an engine that fell back to
   * SunFlow, a crash in its plugins or an out-of-memory error all become a note.
   */
  public static String renderOrSayWhyNot(Engine engine, Home clone, int width, int height, Path png) {
    return renderOrSayWhyNot(engine, clone, width, height, png, AbstractPhotoRenderer.Quality.HIGH);
  }

  /** {@link #renderOrSayWhyNot(Engine, Home, int, int, Path)} at {@code quality}. */
  public static String renderOrSayWhyNot(Engine engine, Home clone, int width, int height, Path png,
      AbstractPhotoRenderer.Quality quality) {
    try {
      render(engine, clone, width, height, png, quality);
      return null;
    } catch (Exception | LinkageError | OutOfMemoryError error) {
      return note(error);
    }
  }

  /** The note for a failed reference: the exception's simple class name and its message. */
  static String note(Throwable error) {
    return error.getClass().getSimpleName() + ": " + error.getMessage();
  }

  /** {@link #render} by renderer class name: the fallback check works for any name (tested with one SH3D lacks). */
  static void render(String rendererClass, String displayName, Home clone, int width, int height, Path png)
      throws IOException {
    render(rendererClass, displayName, clone, width, height, png, AbstractPhotoRenderer.Quality.HIGH);
  }

  private static void render(String rendererClass, String displayName, Home clone, int width, int height, Path png,
      AbstractPhotoRenderer.Quality quality) throws IOException {
    AbstractPhotoRenderer renderer = AbstractPhotoRenderer.createInstance(rendererClass, clone, null, quality);
    BufferedImage image;
    try {
      if (!rendererClass.equals(renderer.getClass().getName())) {
        throw new IllegalStateException(displayName + " is unavailable: SH3D fell back to "
            + renderer.getClass().getName());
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
