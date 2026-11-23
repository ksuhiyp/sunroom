// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static sh3dgpu.WinTestKit.CONFIG;
import static sh3dgpu.WinTestKit.HEIGHT;
import static sh3dgpu.WinTestKit.JOB_LIMIT_S;
import static sh3dgpu.WinTestKit.METRICS;
import static sh3dgpu.WinTestKit.STAGE;
import static sh3dgpu.WinTestKit.WIDTH;
import static sh3dgpu.WinTestKit.alive;
import static sh3dgpu.WinTestKit.assertGone;
import static sh3dgpu.WinTestKit.hello;
import static sh3dgpu.WinTestKit.newClient;
import static sh3dgpu.WinTestKit.pid;
import static sh3dgpu.WinTestKit.render;
import static sh3dgpu.WinTestKit.request;
import static sh3dgpu.WinTestKit.round3;
import static sh3dgpu.WinTestKit.seconds;
import static sh3dgpu.WinTestKit.threshold;
import static sh3dgpu.WinTestKit.vramUsedMB;
import static sh3dgpu.WinTestKit.writeMetrics;

import com.eteks.sweethome3d.model.Home;
import java.awt.image.BufferedImage;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.OptionalLong;
import java.util.concurrent.TimeUnit;
import javax.imageio.ImageIO;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import sh3dgpu.WinTestKit;
import sh3dgpu.WinTestKit.JobRecorder;
import sh3dgpu.WinTestKit.VramSampler;
import sh3dgpu.exporter.ScenePackage;
import sh3dgpu.sidecar.RendererMessages.Device;
import sh3dgpu.sidecar.RendererMessages.Done;
import sh3dgpu.sidecar.RendererMessages.Frame;
import sh3dgpu.sidecar.RendererMessages.Hello;
import sh3dgpu.sidecar.RendererMessages.Status;

/**
 * The renderer client against the installed renderer, timed, in SH3D's own Java on Windows (milestone M3: AC-04-1,
 * AC-06-1, AC-07-1, AC-09-1; Review Focus 4 and 5). Each test has a client of its own ({@link WinTestKit#newClient()}),
 * closed afterwards, and no renderer process it saw may be left ({@code tasklist}). Example7 is exported once, at
 * 1024 x 768, as GPU Photo exports it; its renders take 5 s or so to load. Every measurement goes to
 * {@code sunroom.out/m3/<test>.json} for tools/m3_check.py, written before the assertions.
 */
class RendererClientWinTest {
  private static final Path EXAMPLE7_FOLDER = STAGE.resolve("m3-example7");
  /** Review Focus 4: a jobs root with a space and a non-ASCII character. */
  private static final Path NON_ASCII_ROOT = STAGE.resolve("m3 jöb Ω");
  private static final String OWNER = "RendererClientWinTest";
  private static final String MAISON = "Maison d'été";
  /** After hello, before the VRAM baseline is read (as render-core/tools/win_e2e.py waits). */
  private static final long SETTLE_MS = 1000;
  /** AC-07-1: stop after this frame. */
  private static final int STOP_AFTER_FRAME = 3;
  /** Slack on TH-05 for close(): bye, the renderer's done and exit, and the client's own bookkeeping. */
  private static final double CLOSE_SLACK_S = 1.0;
  /** AC-07-1 stop during loading: stop this long after {@code status loading}; Example7 loads for several seconds. */
  private static final long STOP_DURING_LOADING_MS = 200;

  private static ScenePackage example7;

  private RendererClient client;
  /** Every renderer process the test saw: none may be left. */
  private final List<Long> pids = new ArrayList<Long>();

  @BeforeAll
  static void exportExample7() throws Exception {
    WinTestKit.deleteQuietly(EXAMPLE7_FOLDER);
    long start = System.nanoTime();
    example7 = WinTestKit.export(WinTestKit.readGolden("example7"), EXAMPLE7_FOLDER, WIDTH, HEIGHT, "draft");
    System.out.printf("Example7 read and exported in %.2f s%n", seconds(start));
  }

  @AfterAll
  static void deleteTheExports() {
    WinTestKit.deleteQuietly(EXAMPLE7_FOLDER);
    WinTestKit.deleteQuietly(NON_ASCII_ROOT);
  }

  @AfterEach
  void closeTheRenderer() throws Exception {
    if (client != null) {
      OptionalLong running = client.pid();
      if (running.isPresent()) {
        pids.add(running.getAsLong());
      }
      client.close();
    }
    for (long pid : pids) {
      assertGone(pid, threshold("TH-05") + CLOSE_SLACK_S);
    }
  }

  // ---- AC-04-1 ----

  @Test
  @Tag("AC-04-1")
  void AC_04_1_helloWithinTH02Warm() throws Exception {
    RendererClient first = newClient();
    long started = System.nanoTime();
    try {
      hello(first);
      double firstStart = seconds(started);
      pids.add(pid(first));
      System.out.printf("first start of the renderer: hello after %.3f s%n", firstStart);
    } finally {
      first.close();
    }

    client = newClient();   // the second start: the warm case
    started = System.nanoTime();
    Hello hello = hello(client);
    double took = seconds(started);
    pids.add(pid(client));

    Device gpu = hello.devices().get(0);
    Map<String, Object> metrics = new LinkedHashMap<String, Object>();
    metrics.put("warmHello_s", round3(took));
    metrics.put("TH-02", threshold("TH-02"));
    metrics.put("gpu", gpu.name());
    metrics.put("vramMB", gpu.vramMB());
    metrics.put("driver", gpu.driver());
    metrics.put("luxcore", hello.luxcore());
    metrics.put("renderer", hello.renderer());
    metrics.put("optix", hello.optix());
    metrics.put("notes", hello.notes());
    writeMetrics("AC-04-1-hello", metrics);

    assertTrue(took <= threshold("TH-02"), "hello after " + took + " s, TH-02 is " + threshold("TH-02") + " s");
    assertFalse(gpu.name().trim().isEmpty(), "the GPU's name");
    assertTrue(gpu.vramMB() > 0, "the GPU's memory");
    assertNotNull(gpu.driver(), "the driver's version");
    assertFalse(hello.luxcore().trim().isEmpty(), "LuxCore's version");
  }

  // ---- AC-06-1 ----

  @Test
  @Tag("AC-06-1")
  void AC_06_1_framesArriveWithinTH04AfterTheFirst() throws Exception {
    client = newClient();
    hello(client);
    JobRecorder job = render(client, request(example7, "standard"), OWNER);
    Done done = assertDone(job.awaitFinished(JOB_LIMIT_S), false);

    List<Frame> frames = new ArrayList<Frame>(job.frames);
    List<Double> gaps = new ArrayList<Double>();
    double largest = 0;
    for (int i = 1; i < job.frameNanos.size(); i++) {
      double gap = seconds(job.frameNanos.get(i - 1), job.frameNanos.get(i));
      gaps.add(round3(gap));
      largest = Math.max(largest, gap);
    }
    Map<String, Object> metrics = new LinkedHashMap<String, Object>();
    metrics.put("preset", "standard");
    metrics.put("frames", frames.size());
    metrics.put("firstFrame_s", frames.isEmpty() ? null : round3(seconds(job.sentNanos, job.frameNanos.get(0))));
    metrics.put("largestFrameGap_s", round3(largest));
    metrics.put("TH-04", threshold("TH-04"));
    metrics.put("gaps_s", gaps);
    metrics.put("phases", job.phases());
    metrics.put("samples", done.samples());
    metrics.put("load_s", done.loadS());
    metrics.put("firstSample_s", done.firstSampleS());
    metrics.put("render_s", done.renderS());
    metrics.put("denoise_s", done.denoiseS());
    metrics.put("vramPeakMB", done.vramPeakMB());
    metrics.put("total_s", round3(seconds(job.sentNanos, job.finishedNanos)));
    writeMetrics("AC-06-1-frames", metrics);

    assertTrue(frames.size() >= 2, "frames: " + frames.size());
    for (int i = 0; i < frames.size(); i++) {
      Frame frame = frames.get(i);
      assertEquals(i + 1, frame.seq(), "frames come in order");
      assertTrue(frame.progress() >= 0 && frame.progress() <= 100, "frame " + frame.seq() + " progress "
          + frame.progress());
      assertTrue(frame.elapsedS() > 0, "frame " + frame.seq() + " elapsed " + frame.elapsedS());
      assertTrue(frame.samples() >= 1, "frame " + frame.seq() + " samples " + frame.samples());
    }
    assertTrue(largest <= threshold("TH-04"), "largest gap between frames " + largest + " s, TH-04 is "
        + threshold("TH-04") + " s: " + gaps);
  }

  // ---- AC-07-1 ----

  @Test
  @Tag("AC-07-1")
  void AC_07_1_stopEndsTheJobWithinTH05AndVramReturns() throws Exception {
    double tolerance = CONFIG.tunable("checks.vramReturnToleranceMB");
    double after = CONFIG.tunable("checks.vramReturnAfter_s");
    client = newClient();
    hello(client);
    Thread.sleep(SETTLE_MS);
    int afterHello = vramUsedMB();
    JobRecorder job;
    long stopped;
    int afterStop;
    Integer peak;
    try (VramSampler sampler = new VramSampler()) {
      job = render(client, request(example7, "standard"), OWNER);
      job.awaitFrames(STOP_AFTER_FRAME, JOB_LIMIT_S);
      stopped = System.nanoTime();
      job.handle.stop();
      job.awaitFinished(JOB_LIMIT_S);
      long readAt = stopped + TimeUnit.MILLISECONDS.toNanos(Math.round(after * 1000));
      Thread.sleep(Math.max(0, TimeUnit.NANOSECONDS.toMillis(readAt - System.nanoTime())));
      afterStop = vramUsedMB();
      peak = sampler.peak();
    }
    double stopToFinished = seconds(stopped, job.finishedNanos);
    JobOutcome outcome = job.outcome.get();

    Map<String, Object> metrics = new LinkedHashMap<String, Object>();
    metrics.put("outcome", outcome.toString());
    metrics.put("framesBeforeStop", STOP_AFTER_FRAME);
    metrics.put("stopToFinished_s", round3(stopToFinished));
    metrics.put("TH-05", threshold("TH-05"));
    metrics.put("vramAfterHelloMB", afterHello);
    metrics.put("vramPeakMB", peak);
    metrics.put("rendererVramPeakMB", outcome.done() != null ? outcome.done().vramPeakMB() : null);
    metrics.put("vramAfterStopMB", afterStop);
    metrics.put("vramReadAfterStop_s", after);
    metrics.put("vramReturnDeltaMB", afterStop - afterHello);
    metrics.put("vramReturnToleranceMB", tolerance);
    writeMetrics("AC-07-1-stop", metrics);

    assertDone(outcome, true);
    assertTrue(stopToFinished <= threshold("TH-05"), "stop to finished " + stopToFinished + " s, TH-05 is "
        + threshold("TH-05") + " s");
    assertTrue(Math.abs(afterStop - afterHello) <= tolerance, "VRAM " + after + " s after stop " + afterStop
        + " MB, after hello " + afterHello + " MB: more than " + tolerance + " MB apart (ruling R5)");
  }

  /**
   * A stop while the scene loads (protocol section 6): the renderer sees it between two primitives, so the job ends
   * {@code done} stopped within TH-05 (no kill, no STOP_TIMEOUT), the renderer process lives on with its GPU memory at
   * the idle level, and the next render in it starts with {@code loading} (the half-built scene was dropped, nothing
   * is kept) and ends {@code done}.
   */
  @Test
  @Tag("AC-07-1")
  void AC_07_1_aStopDuringLoadingEndsTheJobStoppedWithinTH05() throws Exception {
    double tolerance = CONFIG.tunable("checks.vramReturnToleranceMB");
    double after = CONFIG.tunable("checks.vramReturnAfter_s");
    client = newClient();
    hello(client);
    Thread.sleep(SETTLE_MS);
    int afterHello = vramUsedMB();
    long rendererPid = pid(client);
    pids.add(rendererPid);
    JobRecorder job = render(client, request(example7, "standard"), OWNER);
    WinTestKit.waitUntil("status loading", JOB_LIMIT_S, () -> !job.statuses.isEmpty() || job.outcome.isDone());
    assertFalse(job.statuses.isEmpty(), "the job ended before its first status: " + job.outcome.getNow(null));
    double loadingAt = seconds(job.sentNanos, job.statusNanos.get(0));
    Thread.sleep(STOP_DURING_LOADING_MS);
    List<String> phasesAtStop = job.phases();
    long stopped = System.nanoTime();
    job.handle.stop();
    JobOutcome outcome = job.awaitFinished(JOB_LIMIT_S);
    double stopToFinished = seconds(stopped, job.finishedNanos);
    boolean stillAlive = alive(rendererPid);
    long readAt = stopped + TimeUnit.MILLISECONDS.toNanos(Math.round(after * 1000));
    Thread.sleep(Math.max(0, TimeUnit.NANOSECONDS.toMillis(readAt - System.nanoTime())));
    int afterStop = vramUsedMB();

    JobRecorder next = render(client, request(example7, "draft"), OWNER);   // the same renderer: nothing was kept
    JobOutcome nextOutcome = next.awaitFinished(JOB_LIMIT_S);
    long nextPid = pid(client);

    Map<String, Object> metrics = new LinkedHashMap<String, Object>();
    metrics.put("outcome", outcome.toString());
    metrics.put("loadingStatus_s", round3(loadingAt));
    metrics.put("stopAfterLoading_s", STOP_DURING_LOADING_MS / 1000.0);
    metrics.put("phasesAtStop", phasesAtStop);
    metrics.put("phases", job.phases());
    metrics.put("frames", job.frames.size());
    metrics.put("stopToFinished_s", round3(stopToFinished));
    metrics.put("TH-05", threshold("TH-05"));
    metrics.put("pid", rendererPid);
    metrics.put("rendererAliveAfterStop", stillAlive);
    metrics.put("vramAfterHelloMB", afterHello);
    metrics.put("vramAfterStopMB", afterStop);
    metrics.put("vramReadAfterStop_s", after);
    metrics.put("vramReturnDeltaMB", afterStop - afterHello);
    metrics.put("vramReturnToleranceMB", tolerance);
    metrics.put("nextRender", nextOutcome.toString());
    metrics.put("nextRenderPhases", next.phases());
    metrics.put("nextRender_s", round3(seconds(next.sentNanos, next.finishedNanos)));
    metrics.put("nextRenderLoad_s", nextOutcome.done() != null ? nextOutcome.done().loadS() : null);
    metrics.put("samePid", nextPid == rendererPid);
    writeMetrics("AC-07-1-stop-loading", metrics);

    assertEquals(Collections.singletonList(Status.LOADING), phasesAtStop, "the stop came while the scene loaded");
    assertEquals(Collections.singletonList(Status.LOADING), job.phases(), "the job ended while it loaded");
    assertDone(outcome, true);
    assertTrue(stopToFinished <= threshold("TH-05"), "stop to finished " + stopToFinished + " s, TH-05 is "
        + threshold("TH-05") + " s");
    assertTrue(stillAlive, "the renderer " + rendererPid + " lives on: a stop during loading is not a kill");
    assertTrue(Math.abs(afterStop - afterHello) <= tolerance, "VRAM " + after + " s after stop " + afterStop
        + " MB, after hello " + afterHello + " MB: more than " + tolerance + " MB apart (ruling R5)");
    assertDone(nextOutcome, false);
    assertFalse(next.phases().isEmpty(), "the next render sent a status");
    assertEquals(Status.LOADING, next.phases().get(0), "the next render builds the scene again: " + next.phases());
    assertEquals(rendererPid, nextPid, "the next render runs in the same renderer process");
  }

  // ---- AC-09-1 ----

  @Test
  @Tag("AC-09-1")
  void AC_09_1_aKilledRendererIsReportedWithinTH06() throws Exception {
    client = newClient();
    hello(client);
    JobRecorder job = render(client, request(example7, "standard"), OWNER);
    job.awaitFrames(1, JOB_LIMIT_S);
    long killedPid = pid(client);
    pids.add(killedPid);
    long killing = System.nanoTime();
    String killed = WinTestKit.taskkill(killedPid);
    double taskkill = seconds(killing);
    JobOutcome outcome = job.awaitFinished(JOB_LIMIT_S);
    double detected = seconds(killing, job.finishedNanos);
    // Windows lists a killed process until it has torn it down (GPU context): gone within TH-06 of the kill
    boolean gone = WinTestKit.awaitGone(killedPid, threshold("TH-06") - seconds(killing));
    double goneAfter = seconds(killing);

    JobRecorder next = render(client, request(example7, "draft"), OWNER);   // the client starts a new renderer
    JobOutcome nextOutcome = next.awaitFinished(JOB_LIMIT_S);
    long nextPid = pid(client);
    pids.add(nextPid);

    Map<String, Object> metrics = new LinkedHashMap<String, Object>();
    metrics.put("outcome", outcome.toString());
    metrics.put("crashDetection_s", round3(detected));
    metrics.put("taskkill_s", round3(taskkill));
    metrics.put("TH-06", threshold("TH-06"));
    metrics.put("killedProcessGone", gone);
    metrics.put("killedProcessGone_s", round3(goneAfter));
    metrics.put("nextRender", nextOutcome.toString());
    metrics.put("nextRender_s", round3(seconds(next.sentNanos, next.finishedNanos)));
    metrics.put("newProcess", nextPid != killedPid);
    writeMetrics("AC-09-1-crash", metrics);

    assertTrue(killed.contains(String.valueOf(killedPid)), "taskkill: " + killed);
    assertEquals(JobOutcome.Kind.CRASHED, outcome.kind(), outcome.toString());
    assertTrue(detected <= threshold("TH-06"), "crash reported " + detected + " s after taskkill started, TH-06 is "
        + threshold("TH-06") + " s");
    assertTrue(gone, "the killed renderer is gone (tasklist)");
    assertDone(nextOutcome, false);
    assertNotEquals(killedPid, nextPid, "the next render runs in a new renderer process");
  }

  // ---- Review Focus 4 ----

  /**
   * A home named {@code Maison d'été} renders in a job folder under a root with a space and {@code Ω}: the renderer
   * receives the path intact (its {@code done} names {@code final.png} in that folder) and writes its images there.
   */
  @Test
  void reviewFocus4_aNonAsciiHomeRendersInAJobFolderWithASpaceAndOmega() throws Exception {
    Home home = WinTestKit.smallHome(MAISON);
    JobFolders jobs = new JobFolders(NON_ASCII_ROOT.resolve("jobs"), (int) CONFIG.tunable("client.keepJobs"));
    Path folder = jobs.create(WinTestKit.snapshot(home).homeName(), LocalDateTime.now()).toAbsolutePath();
    ScenePackage exported = WinTestKit.export(home, folder, WIDTH, HEIGHT, "draft");
    client = newClient();
    hello(client);
    JobRecorder job = render(client, request(exported, "draft"), MAISON);
    JobOutcome outcome = job.awaitFinished(JOB_LIMIT_S);

    Map<String, Object> metrics = new LinkedHashMap<String, Object>();
    metrics.put("jobFolder", folder.toString());
    metrics.put("outcome", outcome.toString());
    metrics.put("png", outcome.done() != null ? outcome.done().png().toString() : null);
    metrics.put("render_s", round3(seconds(job.sentNanos, job.finishedNanos)));
    writeMetrics("RF-4-non-ascii", metrics);

    Done done = assertDone(outcome, false);
    assertTrue(folder.getFileName().toString().startsWith(MAISON + "-"), folder.toString());
    assertEquals(folder.resolve("final.png"), done.png(), "the renderer got the job folder's path intact");
    assertEquals(folder.resolve("final.exr"), done.exr());
    BufferedImage image = ImageIO.read(done.png().toFile());
    assertNotNull(image, "final.png is an image");
    assertEquals(WIDTH, image.getWidth());
    assertEquals(HEIGHT, image.getHeight());
    Files.copy(done.png(), METRICS.resolve("RF-4-maison-d-ete.png"), StandardCopyOption.REPLACE_EXISTING);
  }

  // ---- Review Focus 5 ----

  /** SH3D quitting while a render runs: close() sends bye, and the renderer is gone within TH-05 + 1 s. */
  @Test
  void reviewFocus5_closeWhileRenderingLeavesNoRendererProcess() throws Exception {
    client = newClient();
    hello(client);
    JobRecorder job = render(client, request(example7, "standard"), OWNER);
    job.awaitFrames(1, JOB_LIMIT_S);
    long renderer = pid(client);
    pids.add(renderer);
    long closing = System.nanoTime();
    client.close();
    double closed = seconds(closing);
    boolean gone = !alive(renderer);
    JobOutcome outcome = job.awaitFinished(threshold("TH-06"));

    Map<String, Object> metrics = new LinkedHashMap<String, Object>();
    metrics.put("close_s", round3(closed));
    metrics.put("limit_s", threshold("TH-05") + CLOSE_SLACK_S);
    metrics.put("processGone", gone);
    metrics.put("outcome", outcome.toString());
    writeMetrics("RF-5-close", metrics);

    assertTrue(gone, "renderer " + renderer + " is gone once close() returns (tasklist)");
    assertTrue(closed <= threshold("TH-05") + CLOSE_SLACK_S, "close() took " + closed + " s, limit TH-05 + "
        + CLOSE_SLACK_S + " s");
    assertTrue(outcome.kind() == JobOutcome.Kind.STOP_TIMEOUT
        || outcome.kind() == JobOutcome.Kind.DONE && outcome.done().stopped(), "the job ended stopped: " + outcome);
    assertThrows(RendererUnavailableException.class, () -> client.render(request(example7, "draft"), OWNER,
        new JobRecorder(OWNER, null, null)), "a closed client starts nothing");
  }

  // ---- helpers ----

  /** The outcome's done, after checking it ran on the GPU and was (not) stopped. */
  private static Done assertDone(JobOutcome outcome, boolean stopped) {
    assertEquals(JobOutcome.Kind.DONE, outcome.kind(), outcome.toString());
    Done done = outcome.done();
    assertEquals(stopped, done.stopped(), outcome.toString());
    assertEquals("gpu", done.device(), "rendered on the GPU: " + done.notes());
    return done;
  }
}
