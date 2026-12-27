// SPDX-License-Identifier: GPL-2.0-or-later
package sh3dgpu.install;

import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** What the install tests read and write of a folder. */
final class Trees {
  private Trees() {
  }

  static void write(Path file, String text) throws IOException {
    Files.createDirectories(file.getParent());
    Files.write(file, text.getBytes(StandardCharsets.UTF_8));
  }

  /** The names in {@code folder}, sorted. */
  static List<String> names(Path folder) {
    String[] names = folder.toFile().list();
    Arrays.sort(names);
    return new ArrayList<String>(Arrays.asList(names));
  }

  /** Everything under {@code folder}: each file's path with its text, each folder's path ending in "/". */
  static Map<String, String> listing(Path folder) throws IOException {
    Map<String, String> listing = new LinkedHashMap<String, String>();
    add(listing, folder, "");
    return listing;
  }

  private static void add(Map<String, String> listing, Path folder, String prefix) throws IOException {
    for (String name : names(folder)) {
      File file = new File(folder.toFile(), name);
      if (file.isDirectory()) {
        listing.put(prefix + name + "/", "");
        add(listing, file.toPath(), prefix + name + "/");
      } else {
        listing.put(prefix + name, new String(Files.readAllBytes(file.toPath()), StandardCharsets.UTF_8));
      }
    }
  }
}
