// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import java.io.IOException;
import java.nio.file.Path;

/**
 * How the points-of-view batch ({@link PointsOfViewController}) saves each view's image: {@link ImageSaver#saveFile}
 * in SH3D, with the plugin's configuration bound (the JPEG quality); a fake in tests. Called on the controller's
 * worker, never on the Swing event thread.
 */
public interface ImageWriter {
  /**
   * Writes the renderer's {@code finalPng} to {@code target} at its full size, in the format the target's extension
   * names ({@code .png}: the file's bytes; {@code .jpg}: decoded and encoded), never from an image held in memory
   * (BL-030).
   *
   * @param panorama whether the image is a 360-degree panorama (a Spherical view): its file then carries the GPano
   *     tags
   * @throws IOException if {@code finalPng} cannot be read or the file cannot be written; Sweet Home 3D's memory
   *     running out while a JPEG is made is one {@link ImageSaver#outOfMemory} recognises
   */
  void write(Path finalPng, Path target, boolean panorama) throws IOException;
}
