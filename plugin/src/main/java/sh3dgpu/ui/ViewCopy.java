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
  /**
   * The most characters of the home's name a copy's name keeps: the job folder's path already holds the whole name, and
   * Windows' viewers cannot open a path longer than 260 characters.
   */
  private static final int HOME_NAME_MAX = 40;

  private ViewCopy() {
  }

  /**
   * Copies the PNG {@code shown} into its folder as {@code view N - <homeName>.png}, or {@code view N.png} when
   * {@code homeName} is null, made safe for Windows by {@link ViewFiles#names}; of a long {@code homeName} only the
   * first {@value #HOME_NAME_MAX} characters are used (one fewer rather than split a surrogate pair). N is the first
   * number from 1 whose file does not exist, so an earlier copy stays. A
   * {@code panorama}'s copy carries the GPano tags, as {@link ImageSaver#saveFile} writes them. Blocking file I/O: call
   * it off the event thread.
   *
   * @return the copy
   * @throws IOException if {@code shown} cannot be read or is not a PNG, or the copy cannot be written; no copy is left
   */
  static Path write(Path shown, String homeName, ExportConfig config, boolean panorama) throws IOException {
    Path folder = shown.toAbsolutePath().getParent();
    String name = homeName;
    if (name != null && name.length() > HOME_NAME_MAX) {
      boolean splits = Character.isLowSurrogate(name.charAt(HOME_NAME_MAX));
      name = name.substring(0, splits ? HOME_NAME_MAX - 1 : HOME_NAME_MAX);
    }
    Path copy;
    int n = 1;
    do {
      String view = name == null ? "view " + n : "view " + n + " - " + name;
      copy = folder.resolve(ViewFiles.names(null, Collections.singletonList(view), "png").get(0));
      n++;
    } while (Files.exists(copy));
    ImageSaver.saveFile(shown, copy, config, panorama);
    return copy;
  }
}
