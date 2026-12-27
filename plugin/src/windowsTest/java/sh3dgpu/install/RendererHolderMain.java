// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.install;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Properties;
import java.util.concurrent.TimeUnit;
import sh3dgpu.exporter.ExportConfig;
import sh3dgpu.sidecar.ClientTimings;
import sh3dgpu.sidecar.RendererClient;
import sh3dgpu.sidecar.RendererCommand;
import sh3dgpu.sidecar.SunroomFolders;

/**
 * Another Sweet Home 3D, for {@link RendererInstallWinTest}: starts the renderer of the test root, says
 * {@code ready <pid>} once its hello came, and closes it when stdin closes. It reads the test root and the file of the
 * renderer's stderr from the first two lines of stdin, in UTF-8: a command line would mangle the root's name.
 */
public final class RendererHolderMain {
  private RendererHolderMain() {
  }

  /** The variables of every renderer process of the test: its caches and temp folder, under {@code root}. */
  static Map<String, String> cacheEnvironment(Path root) {
    Map<String, String> variables = new LinkedHashMap<String, String>();
    variables.put("SUNROOM_KERNEL_CACHE", root.resolve("cache").resolve("luxcore").toString());
    variables.put("OPTIX_CACHE_PATH", root.resolve("cache").resolve("optix").toString());
    variables.put("CUDA_CACHE_PATH", root.resolve("cache").resolve("cuda").toString());
    variables.put("TEMP", root.resolve("tmp").toString());
    variables.put("TMP", root.resolve("tmp").toString());
    return variables;
  }

  /** This JVM's system properties, with the test root as the install root. */
  static Properties properties(Path root) {
    Properties properties = new Properties();
    properties.putAll(System.getProperties());
    properties.setProperty(SunroomFolders.INSTALL_PROPERTY, root.toString());
    return properties;
  }

  /** The renderer of the test root, as a client looks for it. */
  static RendererCommand command(Path root) {
    return RendererCommand.locate(System.getenv(), properties(root)).withEnvironment(cacheEnvironment(root));
  }

  public static void main(String[] args) throws Exception {
    BufferedReader in = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
    Path root = Paths.get(in.readLine());
    Path log = Paths.get(in.readLine());
    ExportConfig config = ExportConfig.load();
    RendererClient client = new RendererClient(() -> command(root), ClientTimings.from(config), log);
    try {
      client.hello().get((long) config.tunable("client.helloTimeout_s"), TimeUnit.SECONDS);
      System.out.println("ready " + client.pid().getAsLong());
      System.out.flush();
      while (in.readLine() != null) {
        // until stdin closes
      }
    } finally {
      client.close();
    }
    System.exit(0);
  }
}
