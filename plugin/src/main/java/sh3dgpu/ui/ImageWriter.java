// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import java.awt.image.BufferedImage;
import java.io.IOException;
import java.nio.file.Path;

/**
 * How the points-of-view batch ({@link PointsOfViewController}) saves each view's image: {@link ImageSaver#save} in
 * SH3D, with the plugin's configuration bound (the JPEG quality); a fake in tests. Called on the controller's worker,
 * never on the Swing event thread.
 */
public interface ImageWriter {
  /**
   * Writes {@code image} to {@code target}, in the format its extension names ({@code .png} or {@code .jpg}).
   *
   * @param panorama whether the image is a 360-degree panorama (a Spherical view): its file then carries the GPano
   *     tags
   * @throws IOException if the file cannot be written
   */
  void write(BufferedImage image, Path target, boolean panorama) throws IOException;
}
