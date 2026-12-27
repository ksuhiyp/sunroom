// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.install;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static sh3dgpu.WinTestKit.CONFIG;
import static sh3dgpu.WinTestKit.LABELS;
import static sh3dgpu.WinTestKit.OUT;
import static sh3dgpu.WinTestKit.STAGE;
import static sh3dgpu.WinTestKit.WORKER;
import static sh3dgpu.WinTestKit.assertGone;
import static sh3dgpu.WinTestKit.jobEnded;
import static sh3dgpu.WinTestKit.onEdt;
import static sh3dgpu.WinTestKit.waitUntil;

import com.eteks.sweethome3d.model.Home;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.awt.EventQueue;
import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.io.Writer;
import java.nio.charset.StandardCharsets;
import java.nio.file.FileVisitResult;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.SimpleFileVisitor;
import java.nio.file.attribute.BasicFileAttributes;
import java.util.ArrayList;
import java.util.EnumMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Properties;
import java.util.TreeMap;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import sh3dgpu.WinTestKit.JobRecorder;
import sh3dgpu.WinTestKit.RecordingView;
import sh3dgpu.WinTestKit.SpyRenderer;
import sh3dgpu.exporter.SceneExporter;
import sh3dgpu.sidecar.ClientTimings;
import sh3dgpu.sidecar.GpuCheck;
import sh3dgpu.sidecar.JobFolders;
import sh3dgpu.sidecar.JobOutcome;
import sh3dgpu.sidecar.Platform;
import sh3dgpu.sidecar.RendererClient;
import sh3dgpu.sidecar.RendererCommand;
import sh3dgpu.ui.GpuPhotoController;

/**
 * The install on Windows in SH3D's own Java (P3-5): the pinned renderer zip downloaded from a local server, cut and
 * resumed, unpacked, smoke-tested, swapped in and pre-warmed into empty caches, one Draft render on the GPU, then a
 * reinstall refused while another SH3D's renderer runs and done from the kept zip once it has ended. Everything is
 * under {@code %TEMP%\sunroom-wintest\jöb Ω install}; the user's renderer and caches are listed before and after, and
 * a change fails the test. Needs {@code -Dsunroom.rendererZips=<render-core\dist\<version>>}. Figures in
 * {@code sunroom.out/p3-5/install.json}.
 */
@Tag("slow")
class RendererInstallWinTest {
  private static final Path ROOT = STAGE.resolve("j\u00f6b \u03a9 install");
  private static final Path METRICS = OUT.resolve("p3-5");
  private static final long CUT_BYTES = 50_000_000L;
  private static final long INSTALL_LIMIT_S = 900;
  private static final long HOLDER_LIMIT_S = 120;
  private static final String PLUGIN_VERSION = "wintest";
  private static final ObjectMapper JSON = new ObjectMapper();

  @Test
  void installRenderAndReinstall() throws Exception {
    String zipsProperty = System.getProperty("sunroom.rendererZips");
    assertNotNull(zipsProperty, "pass -Dsunroom.rendererZips=\"$(wslpath -w render-core/dist/<version>)\"");
    Path zips = Paths.get(zipsProperty);
    RendererPin pin = RendererPin.load();
    PinnedZip zip = pin.zip(Platform.WINDOWS_X64);
    checkManifest(zips, pin, zip);

    Map<String, Object> metrics = new LinkedHashMap<String, Object>();
    Map<String, String> before = userFolders();
    Files.createDirectories(METRICS);
    deleteRoot();
    for (String folder : RendererHolderMain.cacheEnvironment(ROOT).values()) {
      Files.createDirectories(Paths.get(folder));
    }
    assertEquals(RendererCommand.Origin.INSTALL_FOLDER, RendererHolderMain.command(ROOT).origin(),
        "neither SUNROOM_RENDERER nor sunroom.renderer may be set for this test");
    assertFalse(RendererHolderMain.command(ROOT).installed(), "the root starts empty");

    ExecutorService background = Executors.newSingleThreadExecutor(task -> {
      Thread thread = new Thread(task, "test install");
      thread.setDaemon(true);
      return thread;
    });
    RendererClient client = new RendererClient(() -> RendererHolderMain.command(ROOT), ClientTimings.from(CONFIG),
        METRICS.resolve("renderer-stderr.log"));
    Process holder = null;
    GpuPhotoController controller = null;
    Throwable failure = null;
    try (ZipServer server = new ZipServer(zips)) {
      SpyRenderer renderer = new SpyRenderer(client);
      Properties installProperties = RendererHolderMain.properties(ROOT);
      installProperties.setProperty(DownloadAddress.PROPERTY, server.address());
      RendererInstaller installer = new RendererInstaller(new RealInstallSteps(ROOT, pin, Platform.WINDOWS_X64,
          renderer, PLUGIN_VERSION, System.getenv(), installProperties, RendererHolderMain.cacheEnvironment(ROOT)), background);
      Path downloads = ROOT.resolve("downloads");
      Path part = downloads.resolve(zip.file() + ".part");
      Path kept = downloads.resolve(zip.file());

      // 1. The download is cut at 50 MB.
      server.cutNextBodyAfter(CUT_BYTES);
      Recorder cut = install(installer);
      assertEquals(RendererInstaller.Step.DOWNLOAD, cut.failedStep, "where it failed: " + cut);
      assertEquals(InstallFailure.Kind.NETWORK, cut.failure.kind(), cut.toString());
      assertEquals(CUT_BYTES, Files.size(part), "the part is kept");
      metrics.put("cutDownload_s", cut.seconds(RendererInstaller.Step.DOWNLOAD));

      // 2. Resumed, unpacked, tested, swapped in and pre-warmed into empty caches.
      Recorder first = install(installer);
      assertNull(first.failure, "the install: " + first);
      assertEquals(RendererInstaller.Outcome.INSTALLED, first.outcome, first.toString());
      assertEquals(2, server.ranges().size(), "one request each: " + server.ranges());
      assertEquals("bytes=" + CUT_BYTES + "-", server.ranges().get(1), "the resume's request");
      metrics.put("resumedDownload_s", first.seconds(RendererInstaller.Step.DOWNLOAD));
      metrics.put("check_s", first.seconds(RendererInstaller.Step.CHECK));
      metrics.put("unpack_s", first.seconds(RendererInstaller.Step.UNPACK));
      metrics.put("smokeTest_s", first.seconds(RendererInstaller.Step.TEST));
      metrics.put("swap_s", first.seconds(RendererInstaller.Step.SWAP));
      metrics.put("prewarm_s", first.seconds(RendererInstaller.Step.PREWARM));
      boolean cold = first.phases.contains("compiling");
      metrics.put("prewarmCold", cold);
      // The install does not pass prewarmed's line on; a cold fill is never a forced one (prewarm.py).
      metrics.put("forced", cold ? Boolean.FALSE : null);
      assertTrue(cold, "the pre-warm compiled: " + first.phases);
      assertTrue(renderer.command().installed(), "the renderer is in place: " + renderer.command());
      assertFalse(Files.exists(ROOT.resolve("renderer.new")));
      assertFalse(Files.exists(kept), "the zip is deleted once installed");
      assertFalse(Files.exists(part));
      try (java.util.stream.Stream<Path> files = Files.walk(ROOT.resolve("cache").resolve("luxcore"))) {
        assertTrue(files.anyMatch(Files::isRegularFile), "the kernels are in the test's cache");
      }
      metrics.put("prewarmAgain", prewarm(renderer.command()));

      // 3. One Draft render of Example7 through GPU Photo's controller.
      Home home = sh3dgpu.WinTestKit.readGolden("example7");
      RendererSetup setup = new RendererSetup(renderer, pin, Platform.WINDOWS_X64, ROOT, GpuCheck.system(),
          installer, PLUGIN_VERSION);
      RecordingView view = new RecordingView();
      JobFolders jobs = new JobFolders(ROOT.resolve("jobs"), (int) CONFIG.tunable("client.keepJobs"));
      controller = onEdt(() -> {
        GpuPhotoController opened = new GpuPhotoController(home, "7.6.1", PLUGIN_VERSION, renderer, setup,
            SceneExporter::export, jobs, EventQueue::invokeLater, WORKER, System::nanoTime, CONFIG, LABELS, view);
        opened.open();
        return opened;
      });
      GpuPhotoController opened = controller;
      waitUntil("Render is offered", CONFIG.tunable("client.helloTimeout_s"),
          () -> view.last() != null && view.last().renderEnabled());
      long clicked = System.nanoTime();
      onEdt(() -> {
        opened.render(640, 480, "draft", home.getEnvironment().getCeillingLightColor() > 0);
        return null;
      });
      waitUntil("the render ends", sh3dgpu.WinTestKit.JOB_LIMIT_S, () -> jobEnded(renderer, view, 0));
      JobRecorder job = renderer.lastJob();
      JobOutcome outcome = job.awaitFinished(1);
      assertEquals(JobOutcome.Kind.DONE, outcome.kind(), outcome + " / " + view.last().message());
      assertEquals("gpu", outcome.done().device(), "rendered on the GPU");
      assertFalse(job.frames.isEmpty(), "a preview came");
      metrics.put("firstFrame_s", (job.frameNanos.get(0) - clicked) / 1e9);
      metrics.put("render_s", (job.finishedNanos - clicked) / 1e9);
      metrics.put("samples", outcome.done().samples());
      Files.copy(job.request.job().resolve("renderer.log"), METRICS.resolve("renderer.log"),
          java.nio.file.StandardCopyOption.REPLACE_EXISTING);
      onEdt(() -> {
        opened.close();
        return null;
      });

      // 4. A reinstall while another SH3D's renderer runs.
      holder = startHolder();
      long held = awaitReady(holder);
      int requests = server.ranges().size();
      Recorder refused = install(installer);
      assertNotNull(refused.failure, "the swap is refused: " + refused);
      assertEquals(InstallFailure.Kind.IN_USE_OTHER_SH3D, refused.failure.kind(), refused.toString());
      assertEquals(RendererInstaller.Step.SWAP, refused.failedStep);
      assertEquals(requests + 1, server.ranges().size(), "the zip was downloaded again");
      assertEquals(zip.size(), Files.size(kept), "the zip is kept");
      assertTrue(renderer.command().installed(), "the renderer in place stays");

      // 5. Once it has ended: from the kept zip, without a request.
      endHolder(holder);
      assertGone(held, 30);
      Recorder again = install(installer);
      assertNull(again.failure, "the reinstall: " + again);
      assertEquals(RendererInstaller.Outcome.INSTALLED, again.outcome, again.toString());
      assertEquals(requests + 1, server.ranges().size(), "no request: " + server.ranges());
      assertFalse(Files.exists(kept), "the zip is deleted once installed");
      metrics.put("reinstall_unpack_s", again.seconds(RendererInstaller.Step.UNPACK));
      metrics.put("reinstall_smokeTest_s", again.seconds(RendererInstaller.Step.TEST));
      metrics.put("reinstall_swap_s", again.seconds(RendererInstaller.Step.SWAP));
      metrics.put("reinstall_prewarm_s", again.seconds(RendererInstaller.Step.PREWARM));
      metrics.put("requestRanges", server.ranges());
    } catch (Throwable thrown) {
      failure = thrown;
    }
    Process held = holder;
    GpuPhotoController open = controller;
    cleanUp(failure,
        () -> {
          JSON.writerWithDefaultPrettyPrinter().writeValue(METRICS.resolve("install.json").toFile(), metrics);
          System.out.println("P3-5 install: " + metrics);
        },
        () -> {
          if (held != null) {
            endHolder(held);
          }
        },
        () -> {
          if (open != null) {
            onEdt(() -> {
              open.close();
              return null;
            });
          }
        },
        client::close,
        background::shutdownNow,
        () -> Thread.sleep(2000),   // the renderer's exit, then its files are free
        RendererInstallWinTest::deleteRoot,
        () -> assertSameFolders(before, userFolders()));
    assertFalse(Files.exists(ROOT), "the test root is deleted");
  }

  private interface CleanUpStep {
    void run() throws Exception;
  }

  /**
   * Runs every step, whatever the test or an earlier step threw, then throws the first of those with the others
   * suppressed: the guard of the user's folders always runs and never hides why the test failed.
   */
  private static void cleanUp(Throwable failure, CleanUpStep... steps) throws Exception {
    Throwable first = failure;
    for (CleanUpStep step : steps) {
      try {
        step.run();
      } catch (Throwable thrown) {
        if (first == null) {
          first = thrown;
        } else if (thrown != first) {
          first.addSuppressed(thrown);
        }
      }
    }
    if (first instanceof Error) {
      throw (Error) first;
    }
    if (first != null) {
      throw (Exception) first;
    }
  }

  private static void checkManifest(Path zips, RendererPin pin, PinnedZip zip) throws IOException {
    Path manifest = zips.resolve("sunroom-renderer-" + pin.renderer() + "-manifest.json");
    assertTrue(Files.isRegularFile(manifest), manifest + " is missing: build the pinned renderer's zips (CLAUDE.md, "
        + "Build renderer zips)");
    for (JsonNode entry : JSON.readTree(manifest.toFile()).get("zips")) {
      if ("windows-x64".equals(entry.get("platform").asText())) {
        assertEquals(zip.sha256(), entry.get("sha256").asText(), "the plugin's pin is not the zip in " + zips
            + ": check out the commit the manifest names, or re-pin (render-core/tools/pin_renderer.py)");
        return;
      }
    }
    throw new AssertionError("no windows-x64 zip in " + manifest);
  }

  private static void deleteRoot() throws Exception {
    delete(ROOT);
    // NVIDIA's CUDA cache takes CUDA_CACHE_PATH through Windows's ANSI code page, which writes Ω as O.
    delete(STAGE.resolve("j\u00f6b O install"));
  }

  private static void delete(Path folder) throws Exception {
    for (int attempt = 0; ; attempt++) {
      try {
        RendererSwap.deleteTree(folder);
        return;
      } catch (IOException held) {
        if (attempt == 20) {
          System.out.println("could not delete " + folder + ": " + held);
          return;
        }
        Thread.sleep(500);
      }
    }
  }

  // ---- the user's folders ----

  /** Every file and folder of the user's renderer, Sunroom cache and LuxCore temp folder: size and time. */
  private static Map<String, String> userFolders() throws IOException {
    Path sunroom = Paths.get(System.getenv("LOCALAPPDATA"), "Sunroom");
    Map<String, String> listed = new TreeMap<String, String>();
    for (Path folder : new Path[] {sunroom.resolve("renderer"), sunroom.resolve("cache"),
        Paths.get(System.getenv("TEMP"), "luxcorerender.org")}) {
      if (!Files.exists(folder, LinkOption.NOFOLLOW_LINKS)) {
        listed.put(folder.toString(), "absent");
        continue;
      }
      Files.walkFileTree(folder, new SimpleFileVisitor<Path>() {
        @Override
        public FileVisitResult preVisitDirectory(Path directory, BasicFileAttributes attributes) {
          listed.put(directory.toString(), "folder " + attributes.lastModifiedTime());
          return FileVisitResult.CONTINUE;
        }

        @Override
        public FileVisitResult visitFile(Path file, BasicFileAttributes attributes) {
          listed.put(file.toString(), attributes.size() + " " + attributes.lastModifiedTime());
          return FileVisitResult.CONTINUE;
        }
      });
    }
    return listed;
  }

  private static void assertSameFolders(Map<String, String> before, Map<String, String> after) {
    System.out.println("the user's renderer and caches: " + before.size() + " entries before, " + after.size()
        + " after");
    List<String> changed = new ArrayList<String>();
    for (Map.Entry<String, String> entry : after.entrySet()) {
      if (!entry.getValue().equals(before.get(entry.getKey()))) {
        changed.add((before.containsKey(entry.getKey()) ? "changed " : "new ") + entry.getKey());
      }
    }
    for (String path : before.keySet()) {
      if (!after.containsKey(path)) {
        changed.add("gone " + path);
      }
    }
    assertTrue(changed.isEmpty(), "the user's folders changed: " + changed);
  }

  // ---- the install ----

  /** What one install told, with when each step began. */
  private static final class Recorder implements RendererInstaller.Listener {
    final Map<RendererInstaller.Step, Long> began =
        new EnumMap<RendererInstaller.Step, Long>(RendererInstaller.Step.class);
    final List<String> phases = new CopyOnWriteArrayList<String>();
    final CompletableFuture<Void> ended = new CompletableFuture<Void>();
    volatile RendererInstaller.Step failedStep;
    volatile InstallFailure failure;
    volatile RendererInstaller.Outcome outcome;
    volatile String detail;
    volatile long endedNanos;

    @Override
    public synchronized void step(RendererInstaller.Step step) {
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

    /** How long {@code step} ran: to the next step's start, or to the end. */
    synchronized double seconds(RendererInstaller.Step step) {
      long start = began.get(step);
      long end = endedNanos;
      for (Long other : began.values()) {
        if (other > start && other < end) {
          end = other;
        }
      }
      return Math.round((end - start) / 1e6) / 1e3;
    }

    @Override
    public String toString() {
      return "outcome " + outcome + ", detail " + detail + ", failed at " + failedStep + ": " + failure;
    }
  }

  private static Recorder install(RendererInstaller installer) throws Exception {
    Recorder recorder = new Recorder();
    installer.install(recorder);
    recorder.ended.get(INSTALL_LIMIT_S, TimeUnit.SECONDS);
    waitUntil("the installer has ended", 30, () -> !installer.running());
    return recorder;
  }

  /** Runs {@code prewarm} once more, the kernels now cached; its {@code prewarmed} line. */
  private static Map<?, ?> prewarm(RendererCommand command) throws Exception {
    ProcessBuilder builder = new ProcessBuilder(command.prewarmArgv());
    builder.environment().putAll(command.environment());
    builder.redirectError(METRICS.resolve("prewarm-again-stderr.log").toFile());
    Process process = builder.start();
    try {
      process.getOutputStream().close();
      Map<?, ?> prewarmed = null;
      try (BufferedReader out = new BufferedReader(
          new InputStreamReader(process.getInputStream(), StandardCharsets.UTF_8))) {
        for (String line = out.readLine(); line != null; line = out.readLine()) {
          Map<?, ?> message = JSON.readValue(line, Map.class);
          if ("prewarmed".equals(message.get("type"))) {
            prewarmed = message;
          }
        }
      }
      assertTrue(process.waitFor(60, TimeUnit.SECONDS), "prewarm ends");
      assertNotNull(prewarmed, "a prewarmed line");
      assertEquals(Boolean.FALSE, prewarmed.get("cold"), "the kernels are cached: " + prewarmed);
      assertEquals(Boolean.FALSE, prewarmed.get("forced"), "the driver is recorded: " + prewarmed);
      return prewarmed;
    } finally {
      process.destroy();
    }
  }

  // ---- the other SH3D ----

  private static Process startHolder() throws IOException {
    ProcessBuilder builder = new ProcessBuilder(Paths.get(System.getProperty("java.home"), "bin", "javaw.exe")
        .toString(), "-Xmx256m", "-Dsunroom.settings=" + STAGE.resolve("p3-5-holder-settings"), "-cp",
        System.getProperty("java.class.path"), RendererHolderMain.class.getName());
    builder.redirectError(METRICS.resolve("holder.log").toFile());
    Process holder = builder.start();
    @SuppressWarnings("resource")   // stdin stays open while the holder is to live
    Writer in = new OutputStreamWriter(holder.getOutputStream(), StandardCharsets.UTF_8);
    in.write(ROOT + "\n" + METRICS.resolve("holder-renderer-stderr.log") + "\n");
    in.flush();
    return holder;
  }

  /** Waits for the holder's {@code ready <pid>}; the renderer's process id. */
  private static long awaitReady(Process holder) throws Exception {
    BufferedReader out = new BufferedReader(new InputStreamReader(holder.getInputStream(), StandardCharsets.UTF_8));
    CompletableFuture<String> ready = new CompletableFuture<String>();
    Thread reader = new Thread(() -> {
      try {
        for (String line = out.readLine(); line != null; line = out.readLine()) {
          if (line.startsWith("ready ")) {
            ready.complete(line);
          }
        }
        ready.complete(null);
      } catch (IOException closed) {
        ready.completeExceptionally(closed);
      }
    }, "holder output");
    reader.setDaemon(true);
    reader.start();
    String line = ready.get(HOLDER_LIMIT_S, TimeUnit.SECONDS);
    assertNotNull(line, "the holder ended before it was ready: see p3-5/holder.log");
    return Long.parseLong(line.substring("ready ".length()));
  }

  /** Closes the holder's stdin and waits for it; destroys it when it does not end. */
  private static void endHolder(Process holder) throws Exception {
    try {
      holder.getOutputStream().close();
    } catch (IOException gone) {
      System.out.println("the holder's input: " + gone);
    }
    if (!holder.waitFor(60, TimeUnit.SECONDS)) {
      holder.destroy();
      if (!holder.waitFor(10, TimeUnit.SECONDS)) {
        holder.destroyForcibly().waitFor(10, TimeUnit.SECONDS);
      }
    }
  }
}
