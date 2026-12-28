// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
// P3-6 spike S1 and S2: the plugin's own Download against a real GitHub release asset. Throwaway; see README.md.
// In the plugin's package because PinnedZip's constructor is package-private.
package sh3dgpu.install;

import java.io.PrintWriter;
import java.io.StringWriter;
import java.net.URI;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.StandardOpenOption;
import java.util.ArrayList;

/** {@code RealFetch URL SIZE SHA256 EMPTY_FOLDER REPORT}: exit 0 when the download was verified, else 1. */
public final class RealFetch {
  public static void main(String[] args) throws Exception {
    URI uri = URI.create(args[0]);
    long size = Long.parseLong(args[1]);
    Path folder = Paths.get(args[3]);
    String file = uri.getPath().substring(uri.getPath().lastIndexOf('/') + 1);
    PinnedZip zip = new PinnedZip(file, args[0], size, args[2], 0, 0, new ArrayList<String>());
    if (Files.exists(folder.resolve(file)) || Files.exists(folder.resolve(file + ".part"))) {
      throw new IllegalStateException("The folder must be empty, or nothing is downloaded");
    }
    StringBuilder report = new StringBuilder();
    report.append("java ").append(System.getProperty("java.version")).append(" (")
        .append(System.getProperty("java.vendor")).append(")\n");
    long[] last = new long[1];
    long start = System.nanoTime();
    int exit = 0;
    try {
      Path got = new Download(uri, false, "Sunroom/spike")
          .fetch(folder, zip, (have, total) -> last[0] = have, () -> false);
      report.append("verified yes\nbytes ").append(Files.size(got)).append('\n');
    } catch (Exception e) {
      exit = 1;
      StringWriter trace = new StringWriter();
      e.printStackTrace(new PrintWriter(trace));
      report.append("verified no\nbytes ").append(last[0]).append('\n').append(trace);
    }
    report.append(String.format("seconds %.2f%n", (System.nanoTime() - start) / 1e9));
    System.out.print(report);
    Files.write(Paths.get(args[4]), report.toString().getBytes("UTF-8"), StandardOpenOption.CREATE,
        StandardOpenOption.TRUNCATE_EXISTING);
    System.exit(exit);
  }
}
