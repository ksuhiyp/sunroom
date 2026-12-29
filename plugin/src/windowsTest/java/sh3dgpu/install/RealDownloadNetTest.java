// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.install;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;

import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.net.URI;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.LinkedHashMap;
import java.util.Map;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.Timeout;
import sh3dgpu.sidecar.Platform;

/**
 * The pinned renderer zip of this system, downloaded from the real release by the plugin's own code in SH3D's Java
 * (P3-6, BL-243): through GitHub's redirect to its file host, with that Java's certificates, then deleted. It needs the
 * network and a published release, so it runs only when asked for: {@code windows_test.sh --select
 * RealDownloadNetTest}, or {@code linux_test.sh --real-download}. No test address is read. Figures in
 * {@code sunroom.out/p3-6/real-download.json}.
 */
@Tag("network")
@Timeout(1200)
class RealDownloadNetTest {
  @Test
  void thePinnedZipDownloadsAndVerifies() throws Exception {
    Platform platform = Platform.current();
    assertNotNull(platform, "no renderer zip for this system");
    PinnedZip zip = RendererPin.load().zip(platform);
    Path out = Paths.get(System.getProperty("sunroom.out"));
    Path folder = Files.createTempDirectory("sunroom-real-download");
    Map<String, Object> metrics = new LinkedHashMap<String, Object>();
    try {
      long start = System.nanoTime();
      Path file = new Download(URI.create(zip.url()), false, "Sunroom/realdownload")
          .fetch(folder, zip, (have, total) -> { }, () -> false);
      double seconds = Math.round((System.nanoTime() - start) / 1e6) / 1e3;

      assertEquals(zip.size(), Files.size(file));
      assertEquals(zip.sha256(), Download.sha256(file, () -> false));
      metrics.put("platform", platform.zipKey());
      metrics.put("java.version", System.getProperty("java.version"));
      metrics.put("bytes", Files.size(file));
      metrics.put("seconds", seconds);
    } finally {
      delete(folder);
    }
    Path report = out.resolve("p3-6").resolve("real-download.json");
    Files.createDirectories(report.getParent());
    new ObjectMapper().writerWithDefaultPrettyPrinter().writeValue(report.toFile(), metrics);
  }

  private static void delete(Path folder) throws IOException {
    try (java.util.stream.Stream<Path> files = Files.list(folder)) {
      for (Path file : files.toArray(Path[]::new)) {
        Files.delete(file);
      }
    }
    Files.delete(folder);
  }
}
