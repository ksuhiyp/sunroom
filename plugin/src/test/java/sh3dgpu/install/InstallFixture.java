// SPDX-License-Identifier: GPL-2.0-or-later
package sh3dgpu.install;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Properties;
import sh3dgpu.exporter.ExportConfig;
import sh3dgpu.sidecar.ClientTimings;
import sh3dgpu.sidecar.RendererClient;
import sh3dgpu.sidecar.RendererCommand;

/** What the installer tests share: a root with a space and a non-ASCII name, a client of it, and recorded events. */
final class InstallFixture {
  static final String VERSION = "0.15.0";
  static final String PLUGIN = "0.8.0";

  private InstallFixture() {
  }

  static Path root(Path temp) throws IOException {
    return Files.createDirectories(temp.resolve("Sünroom Ω"));
  }

  /** The system properties of a JVM whose renderer is installed under {@code root}. */
  static Properties properties(Path root) {
    Properties properties = new Properties();
    properties.setProperty("user.home", root.resolve("home").toString());
    properties.setProperty("os.name", System.getProperty("os.name"));
    properties.setProperty("java.home", System.getProperty("java.home"));
    properties.setProperty("sunroom.installRoot", root.toString());
    return properties;
  }

  /** A client that looks for its renderer under {@code root} only; it starts nothing until used. */
  static RendererClient client(Path root) {
    Properties properties = properties(root);
    return new RendererClient(() -> RendererCommand.locate(Collections.<String, String>emptyMap(), properties),
        ClientTimings.from(ExportConfig.load()), root.resolve("test-logs").resolve("renderer-stderr.log"));
  }

  /** The events as strings, and the failure. */
  static final class Events implements RendererInstaller.Listener {
    final List<String> lines = Collections.synchronizedList(new ArrayList<String>());
    InstallFailure failure;
    String detail;
    /** Run after each step and pre-warm line is recorded, with that line. */
    java.util.function.Consumer<String> then = line -> { };

    private void record(String line) {
      lines.add(line);
      then.accept(line);
    }

    @Override
    public void step(RendererInstaller.Step step) {
      record("step " + step);
    }

    @Override
    public void progress(long done, long total) {
    }

    @Override
    public void prewarm(String phase, Integer step, Integer count) {
      record("prewarm " + phase + " " + step + " " + count);
    }

    @Override
    public void failed(RendererInstaller.Step step, InstallFailure f) {
      failure = f;
      lines.add("failed " + step + " " + f.kind());
    }

    @Override
    public void stopped(RendererInstaller.Step step) {
      lines.add("stopped " + step);
    }

    @Override
    public void finished(RendererInstaller.Outcome outcome, String why) {
      detail = why;
      lines.add("finished " + outcome);
    }

    /** The last event. */
    String last() {
      return lines.get(lines.size() - 1);
    }

    /** How many events end an install. */
    long ends() {
      return lines.stream().filter(l -> l.startsWith("failed ") || l.startsWith("stopped ")
          || l.startsWith("finished ")).count();
    }
  }
}
