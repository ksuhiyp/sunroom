// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static sh3dgpu.WinTestKit.CONFIG;
import static sh3dgpu.WinTestKit.OUT;
import static sh3dgpu.WinTestKit.STAGE;
import static sh3dgpu.WinTestKit.assertGone;
import static sh3dgpu.WinTestKit.assertJobDone;
import static sh3dgpu.WinTestKit.jobEnded;
import static sh3dgpu.WinTestKit.onEdt;
import static sh3dgpu.WinTestKit.round3;
import static sh3dgpu.WinTestKit.seconds;
import static sh3dgpu.WinTestKit.text;
import static sh3dgpu.WinTestKit.threshold;
import static sh3dgpu.WinTestKit.waitUntil;

import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.Home;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.awt.image.BufferedImage;
import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.OptionalLong;
import java.util.Properties;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import sh3dgpu.WinTestKit;
import sh3dgpu.WinTestKit.JobRecorder;
import sh3dgpu.WinTestKit.RecordingView;
import sh3dgpu.WinTestKit.SpyRenderer;
import sh3dgpu.compare.ReferenceRenderer;
import sh3dgpu.compare.ReferenceRenderer.Engine;
import sh3dgpu.exporter.ExportOptions;
import sh3dgpu.exporter.SceneExporter;
import sh3dgpu.sidecar.JobOutcome;
import sh3dgpu.sidecar.RendererClient;
import sh3dgpu.sidecar.RendererMessages.Done;
import sh3dgpu.sidecar.RendererMessages.Hello;

/**
 * The presets timed through GPU Photo on the real GPU (AC-21-1), and High against SunFlow level 4 on the same machine
 * (AC-21-2, TH-07, TH-08): Phase 3 plan P3-1, Task 10. The times are reported and never asserted (Phase 3 design, R3);
 * only that every render ended well is.
 *
 * <p>Example7 (a golden home, its own camera and Ceiling lights setting) is rendered at 1024 x 768 and 1024 x 1024
 * with Draft, Standard and High, three times each. A {@code RendererClient} and a controller are new for every timed
 * run, so each is a first Render of a session: the scene is built, never reused. After the third run of a size and
 * preset, Render is clicked again on that run's renderer, with nothing changed: that render's total is the
 * {@code reused} figure. One Draft render at 320 x 240 on a throwaway renderer comes first and is not recorded, so no
 * timed run pays the first-ever compile of the GPU kernels.
 *
 * <p>SunFlow level 4 renders the home once at 1024 x 1024 on a snapshot clone, timed around
 * {@link ReferenceRenderer#render}, after the GPU runs so that its CPU load never overlaps one. It is timed fresh:
 * the comparison cache of {@code sunroom.compare} is neither read nor written. Its PNG goes to {@code sunroom.out}.
 * It needs about 2.7 GB of heap (docs/phase0-results.md), which tools/windows_test.sh gives this class.
 *
 * <p>Per run the figures are in seconds: {@code export_s} (Render to the render message sent: the snapshot and the
 * export), {@code load_s}, {@code render_s} and {@code denoise_s} (the renderer's own {@code done.times}) and
 * {@code total_s} (Render to the dialog showing "Done", as the user waits). {@code target} is the sample halt of the
 * preset, {@code endedBy} is {@code samples} when the render took at least that many and {@code time} otherwise.
 * Written to {@code sunroom.out/preset-timing.json} after every run, so a failure loses nothing:
 * <pre>
 * gpu, driver, renderer, plugin
 * runs     [{size, preset, run, export_s, load_s, render_s, denoise_s, total_s, samples, target, endedBy,
 *            sceneReused}]   run 1 to 3 are the timed ones, run 4 is the second Render on run 3's renderer
 * medians  {size: {preset: {export_s, load_s, render_s, denoise_s, total_s, samples}}}   of runs 1 to 3
 * reused   {size: {preset: total_s of run 4}}
 * sunflow  {total_s, png}
 * ac21_2   {highTotal_s, th08_s, speedUp, th07, withinTh08, meetsTh07}
 * </pre>
 * {@code -Dsunroom.presetTiming.quick=true} runs one size, Draft, one run and no SunFlow, to see the test work: it
 * writes {@code preset-timing-quick.json} and never the real file. Run the real one with
 * {@code plugin/tools/windows_test.sh --select PresetTimingWinTest --timeout 5400} (about 14 minutes: 847 s on the
 * RTX 3070 Ti), with nothing else using the GPU or the CPU.
 */
@Tag("slow")
class PresetTimingWinTest {
  private static final String HOME = "example7";
  private static final boolean QUICK = Boolean.getBoolean("sunroom.presetTiming.quick");
  private static final int[][] SIZES = QUICK ? new int[][] {{1024, 768}} : new int[][] {{1024, 768}, {1024, 1024}};
  private static final List<String> PRESETS = QUICK ? Collections.singletonList("draft") : ExportOptions.PRESETS;
  private static final int RUNS = QUICK ? 1 : 3;
  /** The reused render is the run after the last timed one. */
  private static final int REUSED_RUN = RUNS + 1;
  private static final int[] WARM_UP_SIZE = {320, 240};
  private static final String WARM_UP_PRESET = "draft";
  /** SunFlow's square image, the size of AC-21-2. */
  private static final int[] SUNFLOW_SIZE = {1024, 1024};
  private static final String RESULTS = QUICK ? "preset-timing-quick.json" : "preset-timing.json";
  private static final String SUNFLOW_PNG = "preset-timing-sunflow.png";
  /** A High render stops at its time cap of 600 s at the latest; the exports and the denoise come on top. */
  private static final long JOB_LIMIT_S = 900;
  /** Slack on TH-05 for the client's bookkeeping when the renderer is closed (as GoldenRenderWinTest). */
  private static final double STOP_SLACK_S = 1.0;
  private static final Path JOBS = STAGE.resolve("preset-timing-jobs");
  private static final ObjectMapper JSON = new ObjectMapper();

  /** The records of {@code runs}, in the order they were made. */
  private final List<Map<String, Object>> runs = new ArrayList<Map<String, Object>>();
  /** The file's header and every block that is known so far, in the order the file has them. */
  private final Map<String, Object> results = new LinkedHashMap<String, Object>();

  @AfterAll
  static void deleteTheJobFolders() {
    WinTestKit.deleteQuietly(JOBS);
  }

  @Test
  @Tag("AC-21-1")
  @Tag("AC-21-2")
  void theThreePresetsAreTimedAndHighIsTimedAgainstSunFlow() throws Exception {
    Home home = WinTestKit.readGolden(HOME);
    boolean modified = onEdt(home::isModified);
    // GPU Photo's Ceiling lights box starts from the home's setting (PhotoPanel:440); SunFlow reads the same setting
    boolean ceilingLights = onEdt(() -> home.getEnvironment().getCeillingLightColor() > 0);

    header(warmUp(home, ceilingLights));
    for (int[] size : SIZES) {
      for (String preset : PRESETS) {
        timedRuns(home, size, preset, ceilingLights);
      }
    }
    summarise();
    write();
    if (!QUICK) {
      sunflow(home);
      summarise();
      write();
    }
    assertEquals(modified, (boolean) onEdt(home::isModified), "the home is unchanged");
  }

  /**
   * One Draft render of the home on a renderer that is then closed; nothing of it is recorded but the renderer's
   * hello, which the file's header comes from.
   */
  private Hello warmUp(Home home, boolean ceilingLights) throws Exception {
    Session session = new Session(home);
    try {
      Hello hello = session.start();
      Measured warm = session.render(WARM_UP_SIZE, WARM_UP_PRESET, ceilingLights, "the warm-up render");
      System.out.println("preset timing: warm-up " + WARM_UP_SIZE[0] + "x" + WARM_UP_SIZE[1] + " "
          + WARM_UP_PRESET + " took " + warm.totalS + " s (not recorded)");
      return hello;
    } finally {
      session.close();
    }
  }

  /** {@link #RUNS} timed renders of one size and preset, each on a renderer of its own, then the reused one. */
  private void timedRuns(Home home, int[] size, String preset, boolean ceilingLights) throws Exception {
    for (int run = 1; run <= RUNS; run++) {
      Session session = new Session(home);
      try {
        session.start();
        String what = shape(size) + " " + preset + ", run " + run;
        Measured timed = session.render(size, preset, ceilingLights, what);
        assertFalse(timed.done.sceneReused(), what + " builds its scene: " + timed.job.phases());
        record(size, preset, run, timed);
        if (run == RUNS) {   // nothing changed since: the kept scene must serve
          String again = shape(size) + " " + preset + ", reused";
          Measured reused = session.render(size, preset, ceilingLights, again);
          assertTrue(reused.done.sceneReused(), again + " takes the kept scene: " + reused.job.phases());
          record(size, preset, REUSED_RUN, reused);
        }
      } finally {
        session.close();
      }
    }
  }

  private void record(int[] size, String preset, int run, Measured measured) throws Exception {
    Done done = measured.done;
    Map<String, Object> record = new LinkedHashMap<String, Object>();
    record.put("size", shape(size));
    record.put("preset", preset);
    record.put("run", run);
    record.put("export_s", measured.exportS);
    record.put("load_s", round3(done.loadS()));
    record.put("render_s", round3(done.renderS()));
    record.put("denoise_s", round3(done.denoiseS()));
    record.put("total_s", measured.totalS);
    record.put("samples", done.samples());
    record.put("target", measured.target);
    record.put("endedBy", measured.target > 0 && done.samples() >= measured.target ? "samples" : "time");
    record.put("sceneReused", done.sceneReused());
    runs.add(record);
    System.out.println("preset timing: " + JSON.writeValueAsString(record));
    write();
  }

  /** The file's first keys, from the hello of the warm-up's renderer, and the {@code runs} list that follows them. */
  private void header(Hello hello) throws Exception {
    results.put("gpu", hello.devices().get(0).name());
    results.put("driver", hello.devices().get(0).driver());
    results.put("renderer", hello.renderer());
    results.put("plugin", pluginVersion());
    results.put("runs", runs);
  }

  /** The medians of the timed runs, the reused figures and, with SunFlow's time, AC-21-2's figures. */
  private void summarise() {
    Map<String, Object> medians = new LinkedHashMap<String, Object>();
    Map<String, Object> reused = new LinkedHashMap<String, Object>();
    for (int[] size : SIZES) {
      Map<String, Object> mediansOfSize = new LinkedHashMap<String, Object>();
      Map<String, Object> reusedOfSize = new LinkedHashMap<String, Object>();
      for (String preset : PRESETS) {
        List<Map<String, Object>> timed = new ArrayList<Map<String, Object>>();
        for (Map<String, Object> run : runs) {
          if (shape(size).equals(run.get("size")) && preset.equals(run.get("preset"))) {
            if ((int) run.get("run") == REUSED_RUN) {
              reusedOfSize.put(preset, run.get("total_s"));
            } else {
              timed.add(run);
            }
          }
        }
        Map<String, Object> median = new LinkedHashMap<String, Object>();
        for (String figure : new String[] {"export_s", "load_s", "render_s", "denoise_s", "total_s", "samples"}) {
          median.put(figure, median(timed, figure));
        }
        mediansOfSize.put(preset, median);
      }
      medians.put(shape(size), mediansOfSize);
      reused.put(shape(size), reusedOfSize);
    }
    results.put("medians", medians);
    results.put("reused", reused);

    @SuppressWarnings("unchecked")
    Map<String, Object> sunflow = (Map<String, Object>) results.get("sunflow");
    if (sunflow != null) {
      @SuppressWarnings("unchecked")
      Map<String, Object> high = (Map<String, Object>) ((Map<String, Object>) medians.get(shape(SUNFLOW_SIZE)))
          .get("high");
      double highTotal = (double) high.get("total_s");
      double th08 = threshold("TH-08");
      double th07 = threshold("TH-07");
      double speedUp = round3((double) sunflow.get("total_s") / highTotal);
      Map<String, Object> ac = new LinkedHashMap<String, Object>();
      ac.put("highTotal_s", highTotal);
      ac.put("th08_s", th08);
      ac.put("speedUp", speedUp);
      ac.put("th07", th07);
      ac.put("withinTh08", highTotal <= th08);
      ac.put("meetsTh07", speedUp >= th07);
      results.put("ac21_2", ac);
    }
  }

  /** SunFlow level 4 on the home at 1024 x 1024, rendered once, fresh: no cache of {@code sunroom.compare}. */
  private void sunflow(Home home) throws Exception {
    Home clone = WinTestKit.snapshot(home).home();
    Path png = OUT.resolve(SUNFLOW_PNG);
    Files.deleteIfExists(png);
    long start = System.nanoTime();
    ReferenceRenderer.render(Engine.SUNFLOW, clone, SUNFLOW_SIZE[0], SUNFLOW_SIZE[1], png);
    double total = seconds(start);
    assertTrue(Files.size(png) > 0, "SunFlow wrote " + png);
    Map<String, Object> sunflow = new LinkedHashMap<String, Object>();
    sunflow.put("total_s", round3(total));
    sunflow.put("png", SUNFLOW_PNG);
    results.put("sunflow", sunflow);
    System.out.println("preset timing: SunFlow level 4 at " + shape(SUNFLOW_SIZE) + " took " + round3(total) + " s");
  }

  /** The median of a figure over the runs; the middle one of three, the mean of the middle two of an even number. */
  private static double median(List<Map<String, Object>> runs, String figure) {
    List<Double> values = new ArrayList<Double>();
    for (Map<String, Object> run : runs) {
      values.add(((Number) run.get(figure)).doubleValue());
    }
    Collections.sort(values);
    int n = values.size();
    return round3(n % 2 == 1 ? values.get(n / 2) : (values.get(n / 2 - 1) + values.get(n / 2)) / 2);
  }

  private void write() throws Exception {
    Files.createDirectories(OUT);
    Files.write(OUT.resolve(RESULTS), JSON.writerWithDefaultPrettyPrinter().writeValueAsBytes(results));
  }

  private static String shape(int[] size) {
    return size[0] + "x" + size[1];
  }

  /** The plugin's version, as the staged classes' ApplicationPlugin.properties has it. */
  private static String pluginVersion() throws Exception {
    Properties properties = new Properties();
    try (InputStream in = PresetTimingWinTest.class.getResourceAsStream("/ApplicationPlugin.properties")) {
      assertNotNull(in, "ApplicationPlugin.properties among the staged classes");
      properties.load(in);
    }
    return properties.getProperty("version");
  }

  /** One render's figures, as the test reads them from the job and from what the dialog showed. */
  private static final class Measured {
    final JobRecorder job;
    final Done done;
    final double exportS;
    final double totalS;
    final int target;

    Measured(JobRecorder job, Done done, double exportS, double totalS, int target) {
      this.job = job;
      this.done = done;
      this.exportS = exportS;
      this.totalS = totalS;
      this.target = target;
    }
  }

  /** A renderer of its own and a controller of its own: one SH3D session's first Render, and the ones after it. */
  private static final class Session implements AutoCloseable {
    private final Home home;
    private final RendererClient client = WinTestKit.newClient();
    private final SpyRenderer renderer = new SpyRenderer(client);
    private final RecordingView view = new RecordingView();
    private GpuPhotoController controller;

    Session(Home home) {
      this.home = home;
    }

    /** Opens the controller and waits for the renderer's hello and for Render to be offered. */
    Hello start() throws Exception {
      controller = WinTestKit.openController(home, renderer, SceneExporter::export, JOBS, view);
      Hello hello = WinTestKit.hello(renderer);
      waitUntil("Render is offered", JOB_LIMIT_S, () -> view.last() != null && view.last().renderEnabled());
      return hello;
    }

    /**
     * Clicks Render (on the event thread), waits until the job has ended, checks that it ran to its halt on the GPU
     * and shows an image of the size asked for, and returns its figures.
     */
    Measured render(int[] size, String preset, boolean ceilingLights, String what) throws Exception {
      int jobsBefore = renderer.jobs.size();
      int statesBefore = view.states.size();
      long clicked = System.nanoTime();
      onEdt(() -> {
        controller.render(size[0], size[1], preset, 0, ceilingLights);
        return null;
      });
      waitUntil(what + " ends", JOB_LIMIT_S, () -> jobEnded(renderer, view, jobsBefore)
          || view.states.size() > statesBefore && view.last().error() && view.last().renderEnabled());
      assertTrue(renderer.jobs.size() > jobsBefore, what + ": a render was sent: " + view.last());
      JobRecorder job = renderer.lastJob();
      JobOutcome outcome = job.awaitFinished(JOB_LIMIT_S);
      assertEquals(JobOutcome.Kind.DONE, outcome.kind(), what + " ended with done: " + outcome);
      Done done = outcome.done();
      assertFalse(done.stopped(), what + " ran to its halt");
      assertEquals("gpu", done.device(), what + " rendered on the GPU: " + done.notes());
      assertTrue(done.samples() > 0, what + " took samples");
      assertJobDone(view.last());
      BufferedImage image = onEdt(controller::image);
      Camera.Lens lens = onEdt(() -> home.getCamera().getLens());
      int[] expected = PhotoSize.rendered(lens, size[0], size[1], CONFIG);
      assertNotNull(image, what + ": the controller holds the final image");
      assertEquals(expected[0], image.getWidth(), what + ": the width GPU Photo asked for");
      assertEquals(expected[1], image.getHeight(), what + ": the height GPU Photo asked for");
      Double shown = shownDone(statesBefore, clicked);
      assertNotNull(shown, what + ": the dialog showed \"Done\"");
      double exportS = round3(seconds(clicked, job.sentNanos));
      int target = job.frames.isEmpty() ? (int) CONFIG.tunable("presets." + preset + ".haltSamples")
          : job.frames.get(0).target();
      return new Measured(job, done, exportS, shown, target);
    }

    /** Seconds from Render to the first state, after the click, that shows "Done in m:ss"; null if none did. */
    private Double shownDone(int statesBefore, long clicked) {
      String done = text("GPU_PHOTO.done", "");
      for (int i = statesBefore; i < view.states.size(); i++) {
        if (view.states.get(i).statusLine().startsWith(done)) {
          return round3(seconds(clicked, view.stateNanos.get(i)));
        }
      }
      return null;
    }

    /** Closes the controller and the renderer, and waits until the renderer process is gone. */
    @Override
    public void close() throws Exception {
      try {
        if (controller != null) {
          onEdt(() -> {
            controller.close();
            return null;
          });
        }
      } finally {
        OptionalLong running = client.pid();
        client.close();
        if (running.isPresent()) {
          assertGone(running.getAsLong(), threshold("TH-05") + STOP_SLACK_S);
        }
      }
    }
  }
}
