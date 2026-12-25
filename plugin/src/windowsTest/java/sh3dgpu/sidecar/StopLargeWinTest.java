// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assertions.fail;
import static sh3dgpu.WinTestKit.CONFIG;
import static sh3dgpu.WinTestKit.HEIGHT;
import static sh3dgpu.WinTestKit.METRICS_P33;
import static sh3dgpu.WinTestKit.STAGE;
import static sh3dgpu.WinTestKit.WIDTH;
import static sh3dgpu.WinTestKit.assertGone;
import static sh3dgpu.WinTestKit.pngSize;
import static sh3dgpu.WinTestKit.round3;
import static sh3dgpu.WinTestKit.seconds;
import static sh3dgpu.WinTestKit.threshold;
import static sh3dgpu.WinTestKit.vramUsedMB;
import static sh3dgpu.WinTestKit.waitUntil;
import static sh3dgpu.WinTestKit.writeMetrics;

import com.eteks.sweethome3d.model.Home;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.OptionalLong;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import sh3dgpu.WinTestKit;
import sh3dgpu.WinTestKit.JobRecorder;
import sh3dgpu.WinTestKit.WorkingSetSampler;
import sh3dgpu.exporter.ScenePackage;
import sh3dgpu.sidecar.RendererMessages.Status;

/**
 * Stop and finish on large and slow jobs, through the real renderer client against the installed renderer (P3-3 Task
 * 13): AC-07-1 (a stop at 4096 x 3072, at the largest size that fits and during a preview's making), BL-025 (stops
 * during a big home's load and warm start never kill the renderer) and BL-028 ({@code finishing} before {@code done}).
 * "Never killed" means the job ends with {@code done} (a {@code STOP_TIMEOUT} or {@code FINISH_TIMEOUT} is the client
 * killing the renderer) and the same renderer process still runs. The requests carry the package's size as GPU Photo's
 * do ({@link WinTestKit#request}), so the client's deadlines are production's.
 *
 * <p>Each test writes {@code sunroom.out/p3-3/P33-*.json} before any assertion, with the renderer's log of each job
 * beside it. The job stopped at the fitting size renders at High: its first frame there is about 85 s, too close to
 * Standard's 120 s halt, where a preview still in flight would end the job {@code finishing} and not {@code stopping};
 * High halts at 600 s and the stop path is the same (ruling R30). The stop's times are the client's: from the call to {@code stop()} to its {@code status stopping}, and
 * from that to the job's end. AC-07-1 is read by size (Suhayb, 25 Dec 2026, docs/decisions.md): {@code stopping}
 * within TH-05 up to {@code checks.stopTh05MaxPixels} pixels (4096 x 3072); above it the stop is never killed, keeps
 * the image and comes within the client's halt deadline ({@link ClientTimings#stopHaltMs}), and its time is recorded
 * with the bar it was held to ({@code stoppingBar}, {@code stoppingBar_s}). The VRAM bar is {@code checks.vramReturnToleranceMB} against {@code nvidia-smi}'s reading
 * before the job, within {@code checks.vramReturnAfter_s} of {@code stopping}: other programs' use moves it too.
 * Slow: about 12 minutes on the RTX 3070 Ti.
 */
@Tag("slow")
class StopLargeWinTest {
  private static final String EXAMPLE7 = "example7";
  private static final String ALPS = "alps-hotel";
  private static final String OWNER = "p3-3 stop";
  private static final Path JOBS = STAGE.resolve("p3-3-stop-jobs");
  /** The test's own limit on a job's end or its first preview: a large render is minutes. */
  private static final long LARGE_LIMIT_S = 900;
  private static final double STOP_SLACK_S = 1.0;
  /** How long the test waits for {@code stopping} before it fails: well past TH-05, to report the real time. */
  private static final double STOPPING_WAIT_S = 120;

  private RendererClient client;
  private final List<Long> pids = new ArrayList<Long>();

  @AfterAll
  static void deleteTheJobs() {
    WinTestKit.deleteQuietly(JOBS);
  }

  @BeforeEach
  void startTheClient() {
    client = WinTestKit.newClient();
  }

  @AfterEach
  void closeTheClient() throws Exception {
    closeClient();
  }

  // ---- AC-07-1 ----

  /**
   * Example7 at 4096 x 3072, Standard: a stop after the first frame, then, on the same renderer, the kept home is
   * reused and a second stop is sent about TH-04 + 1 s after its first frame, when the next preview is being made on
   * the renderer's worker thread.
   */
  @Test
  @Tag("AC-07-1")
  void AC_07_1_aStopAt4096x3072EndsWithinTH05AndTheNextRenderReusesTheHome() throws Exception {
    long pid = startRenderer();
    ScenePackage exported = export(EXAMPLE7, "4096", 4096, 3072);

    int vramBefore = vramUsedMB();
    JobRecorder first = render(exported, "standard");
    first.awaitFrames(1, LARGE_LIMIT_S);
    Stop stopped = stop(first, pid, vramBefore);
    keepLog(first, "P33-AC-07-1-stop-4096-first-renderer.log");

    int vramBeforeSecond = vramUsedMB();
    JobRecorder second = render(exported, "standard");
    second.awaitFrames(1, LARGE_LIMIT_S);
    Thread.sleep(Math.round((threshold("TH-04") + 1) * 1000));
    boolean secondRunning = !second.outcome.isDone();
    int framesAtStop = second.frames.size();
    Stop midPreview = stop(second, pid, vramBeforeSecond);
    keepLog(second, "P33-AC-07-1-stop-4096-second-renderer.log");

    Map<String, Object> metrics = new LinkedHashMap<String, Object>();
    metrics.put("size", "4096x3072");
    metrics.put("preset", "standard");
    metrics.put("TH-05", threshold("TH-05"));
    metrics.put("first", stopped.metrics());
    metrics.put("secondRunningAtStop", secondRunning);
    metrics.put("secondFramesAtStop", framesAtStop);
    metrics.put("secondDuringAPreview", midPreview.metrics());
    writeMetrics(METRICS_P33, "P33-AC-07-1-stop-4096", metrics);

    stopped.assertStoppedInTime("the stop after the first frame", 4096, 3072);
    stopped.assertMemoryBack("the stop after the first frame");
    assertEquals(Status.REUSING, first(second), "the next render reuses the kept home: " + second.phases());
    assertTrue(secondRunning, "the second job still ran when the stop was sent: " + second.phases());
    midPreview.assertStoppedInTime("the stop during a preview", 4096, 3072);
  }

  /**
   * The same at the size a {@code too-large} for 16384 x 12288 says fits: the textures are halved to fit, the stopped
   * write is the biggest this GPU takes, and the next render of that package reuses the shrunk home. The bar for
   * {@code stopping} is the one of that size ({@link StoppingBar}).
   */
  @Test
  @Tag("AC-07-1")
  @Tag("AC-09-3")
  void AC_07_1_aStopAtTheLargestSizeThatFitsKeepsTheImageAndTheNextRenderReusesTheHome() throws Exception {
    long pid = startRenderer();
    ScenePackage huge = export(EXAMPLE7, "refused", 16384, 12288);
    JobRecorder refused = render(huge, "standard");
    JobOutcome refusal = refused.awaitFinished(LARGE_LIMIT_S);
    keepLog(refused, "P33-AC-07-1-stop-fits-refused-renderer.log");
    RendererMessages.RendererError error = refusal.error();
    Map<String, Object> metrics = new LinkedHashMap<String, Object>();
    metrics.put("refused", refusal.toString());
    metrics.put("refusedPhases", refused.phases());
    metrics.put("needMB", error == null ? null : error.needMB());
    metrics.put("freeMB", error == null ? null : error.freeMB());
    metrics.put("othersMB", error == null ? null : error.othersMB());
    int[] fits = error == null ? null : error.fits();
    metrics.put("fits", fits == null ? null : fits[0] + "x" + fits[1]);
    metrics.put("part", error == null ? null : error.part());
    writeMetrics(METRICS_P33, "P33-AC-07-1-stop-fits", metrics);   // kept if a later step fails
    assertNotNull(error, "16384 x 12288 is refused: " + refusal);
    assertEquals(RendererMessages.RendererError.TOO_LARGE, error.code(), "refused as too-large: " + refusal);
    assertNotNull(fits, "a smaller image fits: " + error.message());

    ScenePackage exported = export(EXAMPLE7, "fits", fits[0], fits[1]);
    int vramBefore = vramUsedMB();
    JobRecorder job = render(exported, "high");
    waitUntil("the fits job's first frame or end", LARGE_LIMIT_S,
        () -> !job.frames.isEmpty() || job.outcome.isDone());
    RendererMessages.RendererError again = job.outcome.isDone() ? job.outcome.get().error() : null;
    if (again != null && RendererMessages.RendererError.TOO_LARGE.equals(again.code())) {
      keepLog(job, "P33-AC-07-1-stop-fits-renderer.log");
      metrics.put("fitsJobRefused", job.outcome.get().toString());
      metrics.put("fitsJobFreeMB", again.freeMB());
      writeMetrics(METRICS_P33, "P33-AC-07-1-stop-fits", metrics);
      fail("the size the refusal named, " + fits[0] + " x " + fits[1] + ", was itself refused as too-large: free GPU "
          + "memory moved between the two jobs, from " + error.freeMB() + " MB at the refusal to " + again.freeMB()
          + " MB at this job. Run again with no other program using the GPU.");
    }
    job.awaitFrames(1, LARGE_LIMIT_S);
    Long peakBefore = WinTestKit.peakWorkingSetBytes(pid);
    Stop stopped;
    Long peakDuringWrite;
    try (WorkingSetSampler sampler = new WorkingSetSampler(pid)) {
      stopped = stop(job, pid, vramBefore);
      peakDuringWrite = sampler.peak();
    }
    Long peakAfter = WinTestKit.peakWorkingSetBytes(pid);
    keepLog(job, "P33-AC-07-1-stop-fits-renderer.log");

    JobRecorder next = render(exported, "draft");
    waitUntil("the next render's first status", LARGE_LIMIT_S,
        () -> !next.statuses.isEmpty() || next.outcome.isDone());
    next.handle.stop();
    JobOutcome nextOutcome = next.awaitFinished(LARGE_LIMIT_S);
    keepLog(next, "P33-AC-07-1-stop-fits-next-renderer.log");

    metrics.put("size", fits[0] + "x" + fits[1]);
    metrics.put("stop", stopped.metrics());
    StoppingBar bar = StoppingBar.of(fits[0], fits[1]);
    metrics.put("stoppingBar", bar.name);
    metrics.put("stoppingBar_s", bar.seconds);
    // The process's peak since it started, before the stop and after the job: a rise is the stopped write's own peak.
    metrics.put("rendererPeakWorkingSetBeforeStopBytes", peakBefore);
    metrics.put("rendererPeakWorkingSetAfterDoneBytes", peakAfter);
    metrics.put("rendererWorkingSetPeakSampledDuringWriteBytes", peakDuringWrite);
    metrics.put("nextPhases", next.phases());
    metrics.put("nextOutcome", nextOutcome.toString());
    metrics.put("nextSceneReused", nextOutcome.done() == null ? null : nextOutcome.done().sceneReused());
    writeMetrics(METRICS_P33, "P33-AC-07-1-stop-fits", metrics);

    stopped.assertStopped("the stop at the largest size that fits", fits[0], fits[1], bar);
    stopped.assertMemoryBack("the stop at the largest size that fits");
    assertEquals(Status.REUSING, first(next), "the next render reuses the kept home (a shrunk home is reused only for "
        + "an equal texture plan, so a change in free GPU memory between the two jobs loads it again): "
        + next.phases());
    assertEquals(JobOutcome.Kind.DONE, nextOutcome.kind(), "the next render is not killed: " + nextOutcome);
    assertTrue(nextOutcome.done().sceneReused(), "done.sceneReused of the next render: " + next.phases());
  }

  // ---- BL-025 ----

  /**
   * Alps Hotel, stops at 0.2, 1 and 3 s after a job's first status, during a load (on an empty renderer) and during a
   * warm start (the kept home): the renderer is never killed, and the render after a stop on the kept home reuses it.
   * Whether a load stopped part way kept the home depends on where it was (protocol section 7.1): recorded, not judged.
   */
  @Test
  @Tag("AC-07-1")
  @Tag("BL-025")
  void BL_025_stopsDuringABigHomesLoadAndWarmStartNeverKillTheRenderer() throws Exception {
    ScenePackage exported = export(ALPS, "alps", WIDTH, HEIGHT);
    for (double delay : new double[] {0.2, 1, 3}) {
      closeClient();
      client = WinTestKit.newClient();
      long pid = startRenderer();
      String label = "a stop " + delay + " s after the first status";
      String logs = "P33-BL-025-stop-" + Math.round(delay * 1000) + "ms-";

      JobRecorder loading = render(exported, "standard");
      Stop duringLoad = stopAfterFirstStatus(loading, pid, delay);
      keepLog(loading, logs + "load-renderer.log");
      JobRecorder warmUp = render(exported, "standard");
      warmUp.awaitFrames(1, LARGE_LIMIT_S);
      Stop afterWarmUp = stop(warmUp, pid, null);
      keepLog(warmUp, logs + "warm-up-renderer.log");
      JobRecorder warm = render(exported, "standard");
      Stop duringWarmStart = stopAfterFirstStatus(warm, pid, delay);
      keepLog(warm, logs + "warm-start-renderer.log");
      JobRecorder next = render(exported, "standard");
      Stop nextStop = stopAfterFirstStatus(next, pid, 0);
      keepLog(next, logs + "next-renderer.log");

      Map<String, Object> metrics = new LinkedHashMap<String, Object>();
      metrics.put("delay_s", delay);
      metrics.put("duringLoad", duringLoad.metrics());
      metrics.put("loadedHomeKeptByTheStoppedLoad", Status.REUSING.equals(first(warmUp)));
      metrics.put("warmUp", afterWarmUp.metrics());
      metrics.put("duringWarmStart", duringWarmStart.metrics());
      metrics.put("next", nextStop.metrics());
      writeMetrics(METRICS_P33, "P33-BL-025-stop-" + Math.round(delay * 1000) + "ms", metrics);

      assertEquals(Status.LOADING, first(loading), "the first job loads the home: " + loading.phases());
      duringLoad.assertNotKilled(label + " (loading)");
      afterWarmUp.assertNotKilled("the render after the stopped load");
      assertEquals(Status.REUSING, first(warm), "the home is kept: " + warm.phases());
      duringWarmStart.assertNotKilled(label + " (a warm start)");
      assertEquals(Status.REUSING, first(next), "the render after " + label + " reuses the home: " + next.phases());
      nextStop.assertNotKilled("the render after " + label);
    }
  }

  // ---- BL-028 ----

  /** Example7 at 4096 x 3072, Draft, run to its halt: {@code finishing} comes before the end, and no stop is sent. */
  @Test
  @Tag("AC-07-1")
  @Tag("BL-028")
  void BL_028_aDraftAt4096x3072SaysFinishingBeforeDoneAndIsNeverKilled() throws Exception {
    long pid = startRenderer();
    ScenePackage exported = export(EXAMPLE7, "draft4096", 4096, 3072);
    JobRecorder job = render(exported, "draft");
    JobOutcome outcome = job.awaitFinished(LARGE_LIMIT_S);
    keepLog(job, "P33-BL-028-finishing-renderer.log");
    int finishing = job.phases().indexOf(Status.FINISHING);

    Map<String, Object> metrics = new LinkedHashMap<String, Object>();
    metrics.put("phases", job.phases());
    metrics.put("frames", job.frames.size());
    metrics.put("outcome", outcome.toString());
    metrics.put("samples", outcome.done() == null ? null : outcome.done().samples());
    metrics.put("start_to_finishing_s", finishing < 0 ? null
        : round3(seconds(job.sentNanos, job.statusNanos.get(finishing))));
    metrics.put("finishing_to_done_s", finishing < 0 ? null
        : round3(seconds(job.statusNanos.get(finishing), job.finishedNanos)));
    writeMetrics(METRICS_P33, "P33-BL-028-finishing", metrics);

    assertTrue(finishing >= 0, "the renderer says finishing: " + job.phases());
    assertTrue(!job.phases().contains(Status.STOPPING), "no stop was sent: " + job.phases());
    assertTrue(job.statusNanos.get(finishing) < job.finishedNanos, "finishing comes before done");
    assertEquals(JobOutcome.Kind.DONE, outcome.kind(), "the finishing job is not killed: " + outcome);
    assertTrue(!outcome.done().stopped(), "ran to its halt: " + outcome);
    assertSameRenderer(pid, "a job that was finishing");
    assertArrayEquals(new int[] {4096, 3072}, pngSize(outcome.done().png()), "the size of final.png");
  }

  // ---- helpers ----

  /** The renderer's hello, then its process id. */
  private long startRenderer() throws Exception {
    WinTestKit.hello(client);
    long pid = WinTestKit.pid(client);
    pids.add(pid);
    return pid;
  }

  private void closeClient() throws Exception {
    OptionalLong running = client.pid();
    client.close();
    if (running.isPresent()) {
      pids.add(running.getAsLong());
    }
    for (long pid : pids) {
      assertGone(pid, threshold("TH-05") + STOP_SLACK_S);
    }
    pids.clear();
  }

  private static ScenePackage export(String golden, String folder, int width, int height) throws Exception {
    Home home = WinTestKit.readGolden(golden);
    Path into = JOBS.resolve(folder);
    Files.createDirectories(into);
    return WinTestKit.export(home, into, width, height, "standard");
  }

  private JobRecorder render(ScenePackage exported, String preset) throws Exception {
    return WinTestKit.render(client, WinTestKit.request(exported, preset), OWNER);
  }

  private static String first(JobRecorder job) {
    List<String> phases = job.phases();
    return phases.isEmpty() ? null : phases.get(0);
  }

  private static void keepLog(JobRecorder job, String name) throws Exception {
    Path log = job.request.job().resolve("renderer.log");
    if (Files.isRegularFile(log)) {
      Files.createDirectories(METRICS_P33);
      Files.copy(log, METRICS_P33.resolve(name), StandardCopyOption.REPLACE_EXISTING);
    }
  }

  private void assertSameRenderer(long pid, String after) throws Exception {
    OptionalLong running = client.pid();
    assertTrue(running.isPresent() && running.getAsLong() == pid && WinTestKit.alive(pid),
        "the renderer (process " + pid + ") still runs after " + after + ": it was not killed (now " + running + ")");
  }

  /** Waits for the job's first status, then {@code delay_s} from it, and stops the job; no VRAM figure. */
  private Stop stopAfterFirstStatus(JobRecorder job, long pid, double delayS) throws Exception {
    waitUntil("the job's first status", LARGE_LIMIT_S, () -> !job.statuses.isEmpty() || job.outcome.isDone());
    assertTrue(!job.statuses.isEmpty(), "the job sends a status before its end: " + job.outcome.getNow(null));
    long at = job.statusNanos.get(0) + Math.round(delayS * 1e9);
    while (System.nanoTime() < at) {
      Thread.sleep(10);
    }
    return stop(job, pid, null);
  }

  /**
   * Stops the job and waits for its end. With {@code vramBeforeMB}, also reads the GPU's memory until it is back
   * within the tolerance of that or {@code checks.vramReturnAfter_s} have passed since {@code stopping}.
   */
  private Stop stop(JobRecorder job, long pid, Integer vramBeforeMB) throws Exception {
    Stop stop = new Stop(job, pid);
    stop.vramBeforeMB = vramBeforeMB;
    stop.doneBeforeStop = job.outcome.isDone();
    long asked = System.nanoTime();
    job.handle.stop();
    waitUntil("stopping or the job's end", STOPPING_WAIT_S,
        () -> job.phases().contains(Status.STOPPING) || job.outcome.isDone());
    int at = job.phases().indexOf(Status.STOPPING);
    if (at >= 0) {
      long stopping = job.statusNanos.get(at);
      stop.stoppingS = round3(seconds(asked, stopping));
      if (vramBeforeMB != null) {
        double tolerance = CONFIG.tunable("checks.vramReturnToleranceMB");
        long until = stopping + Math.round(CONFIG.tunable("checks.vramReturnAfter_s") * 1e9);
        while (true) {
          stop.vramAfterMB = vramUsedMB();
          if (stop.vramAfterMB - vramBeforeMB <= tolerance) {
            stop.vramBackS = round3(seconds(stopping));
            break;
          }
          if (System.nanoTime() >= until) {
            break;
          }
          Thread.sleep(100);
        }
      }
      job.awaitFinished(LARGE_LIMIT_S);
      stop.stoppingToDoneS = round3(seconds(stopping, job.finishedNanos));
    }
    stop.outcome = job.awaitFinished(LARGE_LIMIT_S);
    // Now, before any other job renders into this folder and writes its own final.png.
    if (stop.outcome.done() != null && Files.isRegularFile(stop.outcome.done().png())) {
      stop.pngSize = pngSize(stop.outcome.done().png());
    }
    stop.stopToDoneS = round3(seconds(asked, job.finishedNanos));
    OptionalLong running = client.pid();
    stop.sameProcess = running.isPresent() && running.getAsLong() == pid && WinTestKit.alive(pid);
    return stop;
  }

  /** What {@code stopping} is held to at one image size (Suhayb, 25 Dec 2026, docs/decisions.md). */
  private static final class StoppingBar {
    final String name;
    final double seconds;

    private StoppingBar(String name, double seconds) {
      this.name = name;
      this.seconds = seconds;
    }

    static StoppingBar th05() {
      return new StoppingBar("TH-05", threshold("TH-05"));
    }

    /**
     * TH-05 up to {@code checks.stopTh05MaxPixels}; above it the deadline after which the client kills a renderer
     * that was asked to stop while it rendered.
     */
    static StoppingBar of(int width, int height) {
      long pixels = (long) width * height;
      return pixels <= CONFIG.tunable("checks.stopTh05MaxPixels") ? th05()
          : new StoppingBar("halt deadline", ClientTimings.from(CONFIG).stopHaltMs(pixels) / 1000.0);
    }
  }

  /** What one stop came to. */
  private static final class Stop {
    final JobRecorder job;
    final long pid;
    JobOutcome outcome;
    boolean doneBeforeStop;
    boolean sameProcess;
    Double stoppingS;
    Double stoppingToDoneS;
    double stopToDoneS;
    Integer vramBeforeMB;
    Integer vramAfterMB;
    Double vramBackS;
    /** The size of {@code final.png} as the stopped job left it; null when there was none. */
    int[] pngSize;

    Stop(JobRecorder job, long pid) {
      this.job = job;
      this.pid = pid;
    }

    Map<String, Object> metrics() {
      Map<String, Object> metrics = new LinkedHashMap<String, Object>();
      metrics.put("phases", job.phases());
      metrics.put("frames", job.frames.size());
      metrics.put("outcome", outcome.toString());
      metrics.put("doneBeforeStop", doneBeforeStop);
      metrics.put("stop_to_stopping_s", stoppingS);
      metrics.put("stopping_to_done_s", stoppingToDoneS);
      metrics.put("stop_to_done_s", stopToDoneS);
      metrics.put("vramBeforeMB", vramBeforeMB);
      metrics.put("vramAfterMB", vramAfterMB);
      metrics.put("vramBack_s", vramBackS);
      metrics.put("sameRendererProcess", sameProcess);
      metrics.put("finalPng", pngSize == null ? null : pngSize[0] + "x" + pngSize[1]);
      return metrics;
    }

    /** The job ended with a stopped {@code done} on the renderer that began it. */
    void assertNotKilled(String what) {
      assertEquals(JobOutcome.Kind.DONE, outcome.kind(), what + ": never killed, the job ends with done, not "
          + outcome + " (" + job.phases() + ", stop to the end " + stopToDoneS + " s)");
      assertTrue(outcome.done().stopped(), what + ": the job ended stopped, not at its halt: " + outcome + " "
          + job.phases());
      assertTrue(sameProcess, what + ": the renderer process " + pid + " still runs");
    }

    /** AC-07-1: {@code stopping} within TH-05 of the stop, no kill, and {@code final.png} at the size asked. */
    void assertStoppedInTime(String what, int width, int height) {
      assertStopped(what, width, height, StoppingBar.th05());
    }

    /** AC-07-1: {@code stopping} within {@code bar}, no kill, and {@code final.png} at the size asked. */
    void assertStopped(String what, int width, int height, StoppingBar bar) {
      assertNotNull(stoppingS, what + ": the renderer says stopping (done before the stop: " + doneBeforeStop
          + "; phases " + job.phases() + "; " + outcome + ")");
      assertTrue(stoppingS <= bar.seconds, what + ": stopping came " + stoppingS + " s after stop, the bar ("
          + bar.name + ") is " + bar.seconds + " s");
      assertNotKilled(what);
      assertArrayEquals(new int[] {width, height}, pngSize, what + ": the size of the stopped job's final.png");
    }

    void assertMemoryBack(String what) {
      assertNotNull(vramBackS, what + ": GPU memory back within " + CONFIG.tunable("checks.vramReturnToleranceMB")
          + " MB of " + vramBeforeMB + " MB by " + CONFIG.tunable("checks.vramReturnAfter_s")
          + " s after stopping, it was " + vramAfterMB + " MB (nvidia-smi counts other programs too)");
    }
  }
}
