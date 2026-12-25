// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static sh3dgpu.WinTestKit.CONFIG;
import static sh3dgpu.WinTestKit.HEIGHT;
import static sh3dgpu.WinTestKit.JOB_LIMIT_S;
import static sh3dgpu.WinTestKit.OUT;
import static sh3dgpu.WinTestKit.STAGE;
import static sh3dgpu.WinTestKit.WIDTH;
import static sh3dgpu.WinTestKit.assertGone;
import static sh3dgpu.WinTestKit.assertJobDone;
import static sh3dgpu.WinTestKit.jobEnded;
import static sh3dgpu.WinTestKit.onEdt;
import static sh3dgpu.WinTestKit.round3;
import static sh3dgpu.WinTestKit.seconds;
import static sh3dgpu.WinTestKit.text;
import static sh3dgpu.WinTestKit.threshold;
import static sh3dgpu.WinTestKit.waitUntil;
import static sh3dgpu.WinTestKit.writeMetrics;

import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.Home;
import java.awt.image.BufferedImage;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.OptionalLong;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.MethodSource;
import sh3dgpu.ImageMetrics;
import sh3dgpu.WinTestKit;
import sh3dgpu.WinTestKit.JobRecorder;
import sh3dgpu.WinTestKit.RecordingView;
import sh3dgpu.WinTestKit.SpyRenderer;
import sh3dgpu.exporter.SceneExporter;
import sh3dgpu.sidecar.JobOutcome;
import sh3dgpu.sidecar.RendererClient;
import sh3dgpu.sidecar.RendererMessages.Done;
import sh3dgpu.sidecar.RendererMessages.Status;

/**
 * Milestone M5, the Phase 1 gate pack, and Phase 2 Plan 1's speed bars (AC-40-1, AC-40-2): every golden home that
 * {@code golden/scenes.json} marks {@code required}, read with SH3D's own {@code HomeFileRecorder} and rendered through
 * GPU Photo's controller with the real renderer client and the real exporter, as Tools &gt; GPU Photo... renders it:
 * 1024 x 768, Standard, the home's own camera, device {@code auto}, denoising on. One renderer process serves the four
 * homes, as one serves an SH3D session. Each home is rendered twice: the second time Render is clicked again with
 * nothing changed, and the renderer must reuse the scene it kept.
 *
 * <p>Per home, written to {@code sunroom.out/m3/M5-golden-<id>.json} before any assertion (tools/m3_check.py
 * --golden reads them): for the first render the read, export, load, start, first-frame, render, denoise and total
 * times, whether the scene was reused, the samples, the VRAM peak, the renderer's notes, {@code texturesReduced}
 * (null for a home that fits, AC-22-2) and {@code speckles}
 * ({@link ImageMetrics#isolatedBrightPixels} of the image, UC-20: logged, no bar yet, design section 6.5), beside
 * {@code grain} ({@link ImageMetrics#grain} of the same image, the share of the pixels in its flat areas that are
 * bright dots, between 0 and 1: logged, no bar yet); and a
 * {@code second} object for the second render (its status phases, {@code sceneReused}, the renderer's load and start
 * times, first frame and total from the click, and what is checked of it). The file and the first render's gate files
 * are written when the first render ends, and the file again with {@code second} when the second ends, so a second click that
 * fails loses nothing: its failure is recorded as {@code second: {"error": ...}} before it is rethrown. Export runs from Render to the render message (the
 * snapshot on the event thread, then the export on the worker); first frame (the first preview the dialog shows) and
 * total (until it shows "Done") count from Render, as the user waits; load, first sample, start, render and denoise are
 * the renderer's own {@code done.times}, and the VRAM peak is its {@code done.vramPeakMB} (the whole GPU). The first
 * render's {@code final.png} and {@code renderer.log} are copied to {@code sunroom.out/gate/<id>/}
 * (plugin/build/windows-out/gate/<id>/).
 *
 * <p>Asserted: the first render's {@code load_s} is within {@code checks.sceneLoadMax_s} and it built its scene (AC-40-1);
 * the second render's first status is {@code reusing}, {@code done.sceneReused} is true and its first preview shows within
 * {@code checks.reRenderFirstPreviewMax_s} of the click (AC-40-2); both jobs ran to their halt on the GPU (not stopped)
 * and took samples; each image has the size GPU Photo asks for ({@link PhotoSize#rendered} for the camera's lens) and
 * is not black; the controller shows "Done" with no error; the home is unchanged. The look is Suhayb's to judge
 * (docs/phase1-gate.md). Slow: the four homes take several minutes.
 */
@Tag("slow")
class GoldenRenderWinTest {
  private static final Path JOBS = STAGE.resolve("m5-golden-jobs");
  private static final Path GATE = OUT.resolve("gate");
  private static final String PRESET = "standard";
  private static final String METRICS_PREFIX = "M5-golden-";
  private static final String[] KEPT_FILES = {"final.png", "renderer.log"};
  /** Slack on TH-05 for the client's bookkeeping when the renderer is closed (as GpuPhotoWinTest). */
  private static final double STOP_SLACK_S = 1.0;
  /** Rec. 709 luma weights, for the mean brightness that is logged (information only). */
  private static final double[] LUMA = {0.2126, 0.7152, 0.0722};

  private static RendererClient client;
  private static SpyRenderer renderer;

  @BeforeAll
  static void startTheRenderer() {
    client = WinTestKit.newClient();
    renderer = new SpyRenderer(client);
  }

  @AfterAll
  static void closeTheRenderer() throws Exception {
    try {
      OptionalLong running = client.pid();
      client.close();
      if (running.isPresent()) {
        assertGone(running.getAsLong(), threshold("TH-05") + STOP_SLACK_S);
      }
    } finally {
      WinTestKit.deleteQuietly(JOBS);
    }
  }

  static List<String> requiredScenes() throws Exception {
    return WinTestKit.requiredGolden();
  }

  @ParameterizedTest(name = "{0}")
  @MethodSource("requiredScenes")
  @Tag("AC-40-1")
  @Tag("AC-40-2")
  void aGoldenHomeRendersThroughGpuPhotoToTheEndAndAgainFromTheKeptScene(String id) throws Exception {
    double loadMax = CONFIG.tunable("checks.sceneLoadMax_s");
    double reRenderMax = CONFIG.tunable("checks.reRenderFirstPreviewMax_s");
    long reading = System.nanoTime();
    Home home = WinTestKit.readGolden(id);
    double readSeconds = seconds(reading);
    RecordingView view = new RecordingView();
    GpuPhotoController controller = WinTestKit.openController(home, renderer, SceneExporter::export, JOBS, view);
    try {
      WinTestKit.hello(renderer);
      waitUntil("Render is offered", JOB_LIMIT_S, () -> view.last() != null && view.last().renderEnabled());
      boolean modified = onEdt(home::isModified);
      String camera = onEdt(() -> home.getCamera() == home.getTopCamera() ? "top" : "observer");
      Camera.Lens lens = onEdt(() -> home.getCamera().getLens());
      int[] expected = PhotoSize.rendered(lens, WIDTH, HEIGHT, CONFIG);
      // GPU Photo's Ceiling lights box starts from the home's setting (PhotoPanel:440), and the gate keeps it
      boolean ceilingLights = onEdt(() -> home.getEnvironment().getCeillingLightColor() > 0);

      Click first = click(id + "'s first render", controller, view, ceilingLights);

      // The first render's files and metrics are written before Render is clicked again, so a second click that
      // fails cannot lose them
      Path gate = GATE.resolve(id);
      Files.createDirectories(gate);
      for (String name : KEPT_FILES) {
        Path file = first.job.request.job().resolve(name);
        if (Files.isRegularFile(file)) {
          Files.copy(file, gate.resolve(name), StandardCopyOption.REPLACE_EXISTING);
        }
      }

      Done done = first.done;
      Map<String, Object> metrics = new LinkedHashMap<String, Object>();
      metrics.put("scene", id);
      metrics.put("camera", camera);
      metrics.put("lens", lens.name());
      metrics.put("preset", PRESET);
      metrics.put("ceilingLights", ceilingLights);
      metrics.put("expectedImage", expected[0] + "x" + expected[1]);
      metrics.put("image", size(first.image));
      metrics.put("outcome", first.outcome.toString());
      metrics.put("read_s", round3(readSeconds));
      metrics.put("export_s", first.exportS);
      metrics.put("load_s", done == null ? null : done.loadS());
      metrics.put("start_s", done == null ? null : done.startS());
      metrics.put("sceneReused", done == null ? null : done.sceneReused());
      metrics.put("firstSample_s", done == null ? null : done.firstSampleS());
      metrics.put("firstFrame_s", first.firstFrameS);
      metrics.put("render_s", done == null ? null : done.renderS());
      metrics.put("denoise_s", done == null ? null : done.denoiseS());
      metrics.put("total_s", first.totalS);
      metrics.put("frames", first.job.frames.size());
      metrics.put("largestFrameGap_s", largestGap(first.job.frameNanos));
      metrics.put("samples", done == null ? null : done.samples());
      metrics.put("target", first.job.frames.isEmpty() ? null : first.job.frames.get(0).target());
      metrics.put("device", done == null ? null : done.device());
      metrics.put("deviceName", done == null ? null : done.deviceName());
      metrics.put("stopped", done == null ? null : done.stopped());
      metrics.put("vramPeakMB", done == null ? null : done.vramPeakMB());
      metrics.put("notes", done == null ? null : done.notes());
      metrics.put("phases", first.job.phases());
      metrics.put("texturesReduced", WinTestKit.reduced(done));   // m3_check --golden fails one not null (AC-22-2)
      metrics.put("statusLine", first.shown.statusLine());
      metrics.put("message", first.shown.message());
      metrics.put("brightest", (int) first.brightness[0]);
      metrics.put("meanLuma", round3(first.brightness[1]));
      metrics.put("speckles", first.image == null ? null : ImageMetrics.isolatedBrightPixels(first.image));
      metrics.put("grain", first.image == null ? null : ImageMetrics.grain(first.image));
      metrics.put("second", null);   // rewritten below once Render was clicked again
      metrics.put("homeModifiedBefore", modified);
      metrics.put("homeModifiedAfter", onEdt(home::isModified));
      metrics.put("kept", "gate/" + id);
      writeMetrics(METRICS_PREFIX + id, metrics);

      Click second = null;
      if (first.outcome.kind() == JobOutcome.Kind.DONE) {   // nothing changed since: the kept scene must serve
        try {
          second = click(id + "'s second render", controller, view, ceilingLights);
        } catch (Throwable failure) {
          Map<String, Object> failed = new LinkedHashMap<String, Object>();
          failed.put("error", String.valueOf(failure));
          rewriteMetrics(id, metrics, failed, home, failure);
          throw failure;
        }
        rewriteMetrics(id, metrics, secondRender(second), home, null);
      }

      assertRendered(first, expected, lens, "the first render");
      assertTrue(first.done.loadS() <= loadMax, "the first load took " + first.done.loadS() + " s, the bar is "
          + loadMax + " s (checks.sceneLoadMax_s, AC-40-1)");
      assertFalse(first.done.sceneReused(), "the first render builds the scene: " + first.job.phases());
      assertTrue(Files.isRegularFile(gate.resolve("final.png")), "final.png kept in " + gate);

      assertNotNull(second, "the first render ended " + first.outcome + ", so Render was not clicked again");
      assertRendered(second, expected, lens, "the second render");
      assertEquals(Status.REUSING, firstPhase(second.job), "the second render starts with the kept scene: "
          + second.job.phases());
      assertTrue(second.done.sceneReused(), "done.sceneReused of the second render: " + second.job.phases());
      assertNotNull(second.firstFrameS, "the second render showed a preview");
      assertTrue(second.firstFrameS <= reRenderMax, "Render to the first preview of the second render took "
          + second.firstFrameS + " s, the bar is " + reRenderMax + " s (checks.reRenderFirstPreviewMax_s, AC-40-2)");
      assertEquals(modified, (boolean) onEdt(home::isModified), "the home is unchanged");
    } finally {
      onEdt(() -> {
        controller.close();
        return null;
      });
    }
  }

  /** One click on Render, waited out, and what the test reads from the job it started. */
  private static final class Click {
    final JobRecorder job;
    final JobOutcome outcome;
    final Done done;   // null when the job ended without one
    final ViewState shown;
    final BufferedImage image;
    final double[] brightness;
    final double exportS;
    final Double firstFrameS;
    final Double totalS;

    Click(JobRecorder job, JobOutcome outcome, ViewState shown, BufferedImage image, double exportS,
          Double firstFrameS, Double totalS) {
      this.job = job;
      this.outcome = outcome;
      this.done = outcome.done();
      this.shown = shown;
      this.image = image;
      this.brightness = image == null ? new double[] {0, 0} : brightness(image);
      this.exportS = exportS;
      this.firstFrameS = firstFrameS;
      this.totalS = totalS;
    }
  }

  /**
   * Clicks Render (on the event thread) with the Ceiling lights box as given, waits until the job it started has ended,
   * and collects what it showed.
   */
  private static Click click(String what, GpuPhotoController controller, RecordingView view, boolean ceilingLights)
      throws Exception {
    int jobsBefore = renderer.jobs.size();
    int statesBefore = view.states.size();
    long clicked = System.nanoTime();
    onEdt(() -> {
      controller.render(WIDTH, HEIGHT, PRESET, ceilingLights);
      return null;
    });
    waitUntil(what + " ends", JOB_LIMIT_S, () -> jobEnded(renderer, view, jobsBefore)
        || view.states.size() > statesBefore && view.last().error() && view.last().renderEnabled());
    assertTrue(renderer.jobs.size() > jobsBefore, "a render was sent: " + view.last());
    JobRecorder job = renderer.lastJob();
    JobOutcome outcome = job.awaitFinished(JOB_LIMIT_S);
    return new Click(job, outcome, view.last(), onEdt(controller::image), round3(seconds(clicked, job.sentNanos)),
        firstPreview(view, statesBefore, clicked), shownDone(view, statesBefore, clicked));
  }

  /**
   * Writes the home's metrics again with {@code second} (the second render's measurements, or {@code {"error": ...}}
   * when its click failed) and whether the home is modified now. With a {@code failure} to report, a failure to write
   * is added to it as suppressed, so the click's own failure is the one the test reports.
   */
  private static void rewriteMetrics(String id, Map<String, Object> metrics, Map<String, Object> second, Home home,
                                     Throwable failure) throws Exception {
    try {
      metrics.put("second", second);
      metrics.put("homeModifiedAfter", onEdt(home::isModified));
      writeMetrics(METRICS_PREFIX + id, metrics);
    } catch (Exception | Error writing) {
      if (failure == null) {
        throw writing;
      }
      failure.addSuppressed(writing);
    }
  }

  /** The measurements of the second render, as the metrics file holds them. */
  private static Map<String, Object> secondRender(Click second) {
    Done done = second.done;
    Map<String, Object> measured = new LinkedHashMap<String, Object>();
    measured.put("outcome", second.outcome.toString());
    measured.put("phases", second.job.phases());
    measured.put("sceneReused", done == null ? null : done.sceneReused());
    measured.put("export_s", second.exportS);
    measured.put("load_s", done == null ? null : done.loadS());
    measured.put("start_s", done == null ? null : done.startS());
    measured.put("firstSample_s", done == null ? null : done.firstSampleS());
    measured.put("firstFrame_s", second.firstFrameS);
    measured.put("render_s", done == null ? null : done.renderS());
    measured.put("denoise_s", done == null ? null : done.denoiseS());
    measured.put("total_s", second.totalS);
    measured.put("image", size(second.image));
    measured.put("samples", done == null ? null : done.samples());
    measured.put("device", done == null ? null : done.device());
    measured.put("stopped", done == null ? null : done.stopped());
    measured.put("vramPeakMB", done == null ? null : done.vramPeakMB());
    measured.put("notes", done == null ? null : done.notes());
    measured.put("texturesReduced", WinTestKit.reduced(done));
    measured.put("statusLine", second.shown.statusLine());
    measured.put("message", second.shown.message());
    measured.put("brightest", (int) second.brightness[0]);
    return measured;
  }

  /** A job ran to its halt on the GPU and the controller shows its image, of the size asked for, not black. */
  private static void assertRendered(Click click, int[] expected, Camera.Lens lens, String which) {
    assertEquals(JobOutcome.Kind.DONE, click.outcome.kind(), which + " ended with done: " + click.outcome);
    assertFalse(click.done.stopped(), which + " ran to its halt");
    assertEquals("gpu", click.done.device(), which + " rendered on the GPU: " + click.done.notes());
    assertTrue(click.done.samples() > 0, which + " took samples");
    assertJobDone(click.shown);
    assertNotNull(click.image, which + ": the controller holds the final image");
    assertEquals(expected[0], click.image.getWidth(), which + ": the width GPU Photo asked for");
    assertEquals(expected[1], click.image.getHeight(), which + ": the height GPU Photo asked for (lens " + lens + ")");
    assertTrue(click.brightness[0] > 0, which + ": the image is not black");
  }

  /** The phase of the job's first status; null when it had none. */
  private static String firstPhase(JobRecorder job) {
    List<String> phases = job.phases();
    return phases.isEmpty() ? null : phases.get(0);
  }

  /** The image's size as {@code WxH}; null when there is no image. */
  private static String size(BufferedImage image) {
    return image == null ? null : image.getWidth() + "x" + image.getHeight();
  }

  /** Seconds from Render to the first state, after the click, that shows a preview; null if none did. */
  private static Double firstPreview(RecordingView view, int statesBefore, long clicked) {
    for (int i = statesBefore; i < view.states.size(); i++) {
      if (view.states.get(i).image() != null) {
        return round3(seconds(clicked, view.stateNanos.get(i)));
      }
    }
    return null;
  }

  /** Seconds from Render to the first state, after the click, that shows "Done in m:ss"; null if none did. */
  private static Double shownDone(RecordingView view, int statesBefore, long clicked) {
    String done = text("GPU_PHOTO.done", "");
    for (int i = statesBefore; i < view.states.size(); i++) {
      if (view.states.get(i).statusLine().startsWith(done)) {
        return round3(seconds(clicked, view.stateNanos.get(i)));
      }
    }
    return null;
  }

  /** The largest gap between two frames, seconds; null with fewer than two. */
  private static Double largestGap(List<Long> frameNanos) {
    if (frameNanos.size() < 2) {
      return null;
    }
    double largest = 0;
    for (int i = 1; i < frameNanos.size(); i++) {
      largest = Math.max(largest, seconds(frameNanos.get(i - 1), frameNanos.get(i)));
    }
    return round3(largest);
  }

  /** The brightest channel value (0 to 255; 0 is a black image) and the mean luma of the image's 8-bit values. */
  static double[] brightness(BufferedImage image) {
    int brightest = 0;
    double sum = 0;
    for (int y = 0; y < image.getHeight(); y++) {
      for (int x = 0; x < image.getWidth(); x++) {
        int rgb = image.getRGB(x, y);
        int[] channels = {(rgb >> 16) & 0xFF, (rgb >> 8) & 0xFF, rgb & 0xFF};
        for (int c = 0; c < channels.length; c++) {
          brightest = Math.max(brightest, channels[c]);
          sum += LUMA[c] * channels[c];
        }
      }
    }
    return new double[] {brightest, sum / ((double) image.getWidth() * image.getHeight())};
  }
}
