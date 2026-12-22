// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import java.io.File;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.regex.Pattern;

/**
 * The file names of a batch's images, one per point of view, as SH3D's "Create photos at points of view" names them,
 * made safe for Windows (design §5.3).
 */
final class ViewFiles {
  /** The characters of a name kept before {@code " (n)"} and the extension; Windows allows 255 in all. */
  static final int MAX_BASE = 200;

  /** SH3D's ({@code swing/PhotosPanel.java:583}) and those Windows refuses; control characters are tested apart. */
  private static final String FORBIDDEN =
      "/\\:;*?\"<>|" + File.pathSeparatorChar + File.separatorChar;

  private static final Pattern DEVICE_NAME =
      Pattern.compile("CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]", Pattern.CASE_INSENSITIVE);

  private ViewFiles() {
  }

  /**
   * One file name per view, in order: {@code <home> - <view>.<format>}, or {@code <view>.<format>} when homeName is
   * null. No two are equal ignoring case.
   *
   * @param format "png" or "jpg"
   */
  static List<String> names(String homeName, List<String> viewNames, String format) {
    List<String> names = new ArrayList<String>(viewNames.size());
    Set<String> taken = new HashSet<String>();
    for (String given : viewNames) {
      String viewName = given == null ? "" : given;   // the callers name a nameless view; never "null" if one does not
      String base = safeBase(homeName == null ? viewName : homeName + " - " + viewName);
      String unique = base;
      for (int n = 2; !taken.add(unique.toLowerCase(Locale.ROOT)); n++) {
        unique = base + " (" + n + ")";
      }
      names.add(unique + "." + format);
    }
    return names;
  }

  /** The names of {@code names} that exist as files in {@code folder}, in order. */
  static List<String> existing(Path folder, List<String> names) {
    List<String> existing = new ArrayList<String>();
    for (String name : names) {
      if (Files.isRegularFile(folder.resolve(name))) {
        existing.add(name);
      }
    }
    return existing;
  }

  /** Whether a file can be made in {@code folder}: a probe file is created there and deleted again. */
  static boolean canWrite(Path folder) {
    try {
      Files.delete(Files.createFile(folder.resolve(".sunroom-write-test-" + System.nanoTime())));
      return true;
    } catch (IOException | SecurityException refused) {
      return false;
    }
  }

  private static String safeBase(String name) {
    StringBuilder base = new StringBuilder(name.length());
    for (int i = 0; i < name.length(); i++) {
      char c = name.charAt(i);
      base.append(c < ' ' || c == '\u007f' || FORBIDDEN.indexOf(c) >= 0 ? '-' : c);
    }
    // Windows also reserves a device name before an extension, spaces before the dot or not.
    int end = base.indexOf(".");
    if (end < 0) {
      end = base.length();
    }
    while (end > 0 && base.charAt(end - 1) == ' ') {
      end--;
    }
    if (DEVICE_NAME.matcher(base.substring(0, end)).matches()) {
      base.insert(end, '-');
    }
    if (base.length() > MAX_BASE) {
      // Never half of a surrogate pair.
      base.setLength(Character.isHighSurrogate(base.charAt(MAX_BASE - 1)) ? MAX_BASE - 1 : MAX_BASE);
    }
    return base.toString();
  }
}
