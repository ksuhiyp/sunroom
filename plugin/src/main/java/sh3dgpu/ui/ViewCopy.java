// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Collections;
import sh3dgpu.exporter.ExportConfig;

/**
 * The copy of the shown image that "Open in viewer" opens (BL-154): a PNG beside it in the job folder, under a name of
 * its own, so that a viewer holding the file never gets in the way of the renderer's next write. The job folder is
 * temporary; the user keeps an image with Save... .
 */
final class ViewCopy {
  private ViewCopy() {
  }

  /**
   * Copies the PNG {@code shown} into its folder as {@code view N - <homeName>.png}, or {@code view N.png} when
   * {@code homeName} is null, made safe for Windows by {@link ViewFiles#names}; N is the first number from 1 whose
   * file does not exist, so an earlier copy stays. The number comes first because a long name is cut at its end. A
   * {@code panorama}'s copy carries the GPano tags, as {@link ImageSaver#saveFile} writes them. Blocking file I/O: call
   * it off the event thread.
   *
   * @return the copy
   * @throws IOException if {@code shown} cannot be read or is not a PNG, or the copy cannot be written; no copy is left
   */
  static Path write(Path shown, String homeName, ExportConfig config, boolean panorama) throws IOException {
    Path folder = shown.toAbsolutePath().getParent();
    Path copy;
    int n = 1;
    do {
      String view = homeName == null ? "view " + n : "view " + n + " - " + homeName;
      copy = folder.resolve(ViewFiles.names(null, Collections.singletonList(view), "png").get(0));
      n++;
    } while (Files.exists(copy));
    ImageSaver.saveFile(shown, copy, config, panorama);
    return copy;
  }
}
