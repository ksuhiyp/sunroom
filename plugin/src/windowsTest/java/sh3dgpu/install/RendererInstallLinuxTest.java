// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.install;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.awt.image.BufferedImage;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.attribute.PosixFilePermissions;
import java.util.Collections;
import java.util.EnumMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.stream.Stream;
import javax.imageio.ImageIO;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import sh3dgpu.exporter.ExportConfig;
import sh3dgpu.sidecar.ClientTimings;
import sh3dgpu.sidecar.GpuCheck;
import sh3dgpu.sidecar.JobListener;
import sh3dgpu.sidecar.JobOutcome;
import sh3dgpu.sidecar.Platform;
import sh3dgpu.sidecar.RenderRequest;
import sh3dgpu.sidecar.RendererClient;
import sh3dgpu.sidecar.RendererCommand;
import sh3dgpu.sidecar.RendererMessages.Frame;
import sh3dgpu.sidecar.RendererMessages.Hello;
import sh3dgpu.sidecar.RendererMessages.Status;
import sh3dgpu.sidecar.SunroomFolders;

/**
 * The install on Linux in the Linux SH3D bundle's own Java, in WSL (P3-5, BL-242): the pinned Linux zip downloaded from
 * a local server, unpacked with its executables, smoke-tested, swapped in and pre-warmed, then one Draft render of
 * the fixture room on the GPU. Run by {@code plugin/tools/linux_test.sh} only, which sets the renderer's HOME to a
 * test folder, deletes it afterwards and checks that the user's own folders did not change. Needs
 * {@code -Dsunroom.rendererZips}, {@code -Dsunroom.installRoot}, {@code -Dsunroom.fixturePackage} and
 * {@code -Dsunroom.out}. Figures in {@code sunroom.out/install-linux.json}.
 */
@Tag("linux")
class RendererInstallLinuxTest {
  private static final long INSTALL_LIMIT_S = 900;
  private static final long RENDER_LIMIT_S = 300;
  private static final int WIDTH = 640;
  private static final int HEIGHT = 480;
  private static final ObjectMapper JSON = new ObjectMapper();

  @Test
  void installAndRender() throws Exception {
    Path zips = property("sunroom.rendererZips");
    Path root = property(SunroomFolders.INSTALL_PROPERTY);
    Path scene = property("sunroom.fixturePackage");
    Path out = property("sunroom.out");
    assertEquals(Platform.LINUX_X86_64, Platform.current());
    ExportConfig config = ExportConfig.load();
    RendererPin pin = RendererPin.load();
    checkManifest(zips, pin, pin.zip(Platform.LINUX_X86_64));
    RendererCommand start = RendererCommand.locate(System.getenv(), System.getProperties());
    assertEquals(RendererCommand.Origin.INSTALL_FOLDER, start.origin(),
        "neither SUNROOM_RENDERER nor sunroom.renderer may be set for this test");
    assertFalse(start.installed(), "the root starts empty");

    Map<String, Object> metrics = new LinkedHashMap<String, Object>();
    metrics.put("java", System.getProperty("java.version"));
    GpuCheck.Result gpu = GpuCheck.system().check(pin.minDriver(Platform.LINUX_X86_64));
    metrics.put("gpuCheck", gpu.kind() + ", " + gpu.detail());
    assertEquals(GpuCheck.Kind.OK, gpu.kind(), gpu.detail());

    ExecutorService background = Executors.newSingleThreadExecutor(task -> {
      Thread thread = new Thread(task, "test install");
      thread.setDaemon(true);
      return thread;
    });
    try {
      RendererClient client = new RendererClient(
          () -> RendererCommand.locate(System.getenv(), System.getProperties()), ClientTimings.from(config),
          out.resolve("renderer-stderr.log"));
      try (ZipServer server = new ZipServer(zips)) {
        System.setProperty(DownloadAddress.PROPERTY, server.address());
        RendererInstaller installer = new RendererInstaller(new RealInstallSteps(root, pin, Platform.LINUX_X86_64,
            client, "linuxtest", System.getenv(), System.getProperties(), Collections.<String, String>emptyMap()),
            background);
        install(installer, metrics);

        Path renderer = root.resolve("renderer");
        for (String executable : new String[] {"python/bin/python3", "sunroom-render"}) {
          assertEquals("rwxr-xr-x",
              PosixFilePermissions.toString(Files.getPosixFilePermissions(renderer.resolve(executable))), executable);
        }
        Path kernels = Paths.get(System.getenv("HOME"), ".config", "luxcorerender.org");
        try (Stream<Path> files = Files.walk(kernels)) {
          assertTrue(files.anyMatch(Files::isRegularFile), "the kernels are under the test HOME: " + kernels);
        }

        long asked = System.nanoTime();
        Hello hello = client.hello().get((long) config.tunable("client.helloTimeout_s"), TimeUnit.SECONDS);
        metrics.put("hello_s", seconds(asked, System.nanoTime()));
        metrics.put("renderer", hello.renderer());
        assertEquals(pin.renderer(), hello.renderer());
        assertTrue(hello.gpuAvailable(), "a GPU: " + hello.notes());
        metrics.put("device", hello.devices().get(0).name() + ", " + hello.devices().get(0).vramMB() + " MB, driver "
            + hello.driver());
        metrics.put("optix", hello.optix());

        render(client, scene, metrics);
      } finally {
        System.clearProperty(DownloadAddress.PROPERTY);
        client.close();
      }
    } finally {
      background.shutdownNow();
      JSON.writerWithDefaultPrettyPrinter().writeValue(out.resolve("install-linux.json").toFile(), metrics);
    }
  }

  private static Path property(String name) {
    String value = System.getProperty(name);
    assertNotNull(value, "pass -D" + name + " (plugin/tools/linux_test.sh does)");
    return Paths.get(value).toAbsolutePath();
  }

  private static void checkManifest(Path zips, RendererPin pin, PinnedZip zip) throws IOException {
    Path manifest = zips.resolve("sunroom-renderer-" + pin.renderer() + "-manifest.json");
    assertTrue(Files.isRegularFile(manifest), manifest + " is missing: build the pinned renderer's zips (CLAUDE.md, "
        + "Build renderer zips)");
    for (JsonNode entry : JSON.readTree(manifest.toFile()).get("zips")) {
      if ("linux-x86_64".equals(entry.get("platform").asText())) {
        assertEquals(zip.sha256(), entry.get("sha256").asText(), "the plugin's pin is not the zip in " + zips);
        return;
      }
    }
    throw new AssertionError("no linux-x86_64 zip in " + manifest);
  }

  /** One install, waited for at most {@link #INSTALL_LIMIT_S}; its steps' seconds go into {@code metrics}. */
  private static void install(RendererInstaller installer, Map<String, Object> metrics) throws Exception {
    Recorder recorder = new Recorder();
    try {
      installer.install(recorder);
      recorder.ended.get(INSTALL_LIMIT_S, TimeUnit.SECONDS);
    } finally {
      for (Map.Entry<RendererInstaller.Step, Long> step : recorder.began.entrySet()) {
        if (step.getKey() != RendererInstaller.Step.DONE && recorder.ended.isDone()) {
          metrics.put(step.getKey().name().toLowerCase(java.util.Locale.ROOT) + "_s",
              recorder.seconds(step.getKey()));
        }
      }
      if (!recorder.ended.isDone()) {
        installer.stop();
        recorder.ended.get(60, TimeUnit.SECONDS);
      }
    }
    assertNull(recorder.failure, "the install: " + recorder);
    // INSTALLED: prewarm ended prewarmed with gpu true.
    assertEquals(RendererInstaller.Outcome.INSTALLED, recorder.outcome, recorder.toString());
    metrics.put("prewarmPhases", recorder.phases);
    assertTrue(recorder.phases.contains("compiling"), "the pre-warm compiled into the empty HOME: " + recorder.phases);
  }

  /** One Draft render of the fixture package through the client. */
  private static void render(RendererClient client, Path scene, Map<String, Object> metrics) throws Exception {
    Path job = scene.getParent();
    long bytes = Files.size(scene) + Files.size(job.resolve("room.glb"));
    RenderRequest request = new RenderRequest(job, scene.getFileName().toString(), "draft", "gpu", true)
        .withSize(bytes, (long) WIDTH * HEIGHT);
    List<String> phases = new CopyOnWriteArrayList<String>();
    List<Long> frames = new CopyOnWriteArrayList<Long>();
    CompletableFuture<JobOutcome> finished = new CompletableFuture<JobOutcome>();
    long asked = System.nanoTime();
    client.render(request, "RendererInstallLinuxTest", new JobListener() {
      @Override
      public void status(Status status) {
        phases.add(status.phase());
      }

      @Override
      public void frame(Frame frame) {
        frames.add(System.nanoTime());
      }

      @Override
      public void finished(JobOutcome outcome) {
        finished.complete(outcome);
      }
    });
    JobOutcome outcome = finished.get(RENDER_LIMIT_S, TimeUnit.SECONDS);
    long done = System.nanoTime();
    metrics.put("renderPhases", phases);
    metrics.put("frames", frames.size());
    if (!frames.isEmpty()) {
      metrics.put("firstFrame_s", seconds(asked, frames.get(0)));
    }
    metrics.put("done_s", seconds(asked, done));
    assertEquals(JobOutcome.Kind.DONE, outcome.kind(), outcome.toString());
    assertFalse(outcome.done().stopped(), "not stopped");
    metrics.put("jobDevice", outcome.done().device() + ", " + outcome.done().deviceName());
    metrics.put("samples", outcome.done().samples());
    assertEquals("gpu", outcome.done().device(), "rendered on the GPU");
    BufferedImage image = ImageIO.read(job.resolve("final.png").toFile());
    assertNotNull(image, "final.png");
    assertEquals(WIDTH, image.getWidth());
    assertEquals(HEIGHT, image.getHeight());
    int brightest = 0;
    for (int rgb : image.getRGB(0, 0, WIDTH, HEIGHT, null, 0, WIDTH)) {
      brightest = Math.max(brightest, Math.max((rgb >> 16) & 0xFF, Math.max((rgb >> 8) & 0xFF, rgb & 0xFF)));
    }
    metrics.put("brightestCode", brightest);
    assertTrue(brightest > 0, "final.png is black");
  }

  private static double seconds(long from, long to) {
    return Math.round((to - from) / 1e6) / 1e3;
  }

  /** What the install told, with when each step began. */
  private static final class Recorder implements RendererInstaller.Listener {
    final Map<RendererInstaller.Step, Long> began =
        Collections.synchronizedMap(new EnumMap<RendererInstaller.Step, Long>(RendererInstaller.Step.class));
    final List<String> phases = new CopyOnWriteArrayList<String>();
    final CompletableFuture<Void> ended = new CompletableFuture<Void>();
    volatile RendererInstaller.Step failedStep;
    volatile InstallFailure failure;
    volatile RendererInstaller.Outcome outcome;
    volatile String detail;
    volatile long endedNanos;

    @Override
    public void step(RendererInstaller.Step step) {
      began.put(step, System.nanoTime());
    }

    @Override
    public void progress(long done, long total) {
    }

    @Override
    public void prewarm(String phase, Integer step, Integer count) {
      phases.add(phase);
    }

    @Override
    public void failed(RendererInstaller.Step step, InstallFailure why) {
      failedStep = step;
      failure = why;
      end();
    }

    @Override
    public void stopped(RendererInstaller.Step step) {
      failedStep = step;
      detail = "stopped";
      end();
    }

    @Override
    public void finished(RendererInstaller.Outcome how, String why) {
      outcome = how;
      detail = why;
      end();
    }

    private void end() {
      endedNanos = System.nanoTime();
      ended.complete(null);
    }

    /** How long {@code step} ran: to the next step's start, or to the end. Only after the end. */
    double seconds(RendererInstaller.Step step) {
      long start = began.get(step);
      long end = endedNanos;
      synchronized (began) {
        for (Long other : began.values()) {
          if (other > start && other < end) {
            end = other;
          }
        }
      }
      return RendererInstallLinuxTest.seconds(start, end);
    }

    @Override
    public String toString() {
      return "outcome " + outcome + ", detail " + detail + ", failed at " + failedStep + ": " + failure;
    }
  }
}
