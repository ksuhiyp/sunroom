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
import sh3dgpu.WinTestKit;
import sh3dgpu.WinTestKit.JobRecorder;
import sh3dgpu.WinTestKit.RecordingView;
import sh3dgpu.WinTestKit.SpyRenderer;
import sh3dgpu.exporter.SceneExporter;
import sh3dgpu.sidecar.JobOutcome;
import sh3dgpu.sidecar.RendererClient;
import sh3dgpu.sidecar.RendererMessages.Done;

/**
 * Milestone M5, the Phase 1 gate pack: every golden home that {@code golden/scenes.json} marks {@code required}, read
 * with SH3D's own {@code HomeFileRecorder} and rendered through GPU Photo's controller with the real renderer client
 * and the real exporter, as Tools &gt; GPU Photo... renders it: 1024 x 768, Standard, the home's own camera, device
 * {@code auto}, denoising on. One renderer process serves the four homes, as one serves an SH3D session.
 *
 * <p>Per home, written to {@code sunroom.out/m3/M5-golden-<id>.json} before any assertion (tools/m3_check.py
 * --golden reads them): the read, export, load, first-frame, render, denoise and total times, the samples, the VRAM
 * peak and the renderer's notes. Export runs from Render to the render message (the snapshot on the event thread,
 * then the export on the worker); first frame (the first preview the dialog shows) and total (until it shows "Done")
 * count from Render, as the user waits; load, first sample, render and denoise are the renderer's own
 * {@code done.times}, and the VRAM peak is its {@code done.vramPeakMB} (the whole GPU). The job's {@code final.png}
 * and {@code renderer.log} are copied to {@code sunroom.out/gate/<id>/} (plugin/build/windows-out/gate/<id>/).
 *
 * <p>Asserted: the job ran to its halt on the GPU (not stopped) and took samples; the image has the size GPU Photo
 * asks for ({@link PhotoSize#rendered} for the camera's lens) and is not black; the controller shows "Done" with no
 * error; the home is unchanged. The look is Suhayb's to judge (docs/phase1-gate.md). Slow: the four homes take
 * several minutes, Alps Hotel alone loads for about 50 s.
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
  void aGoldenHomeRendersThroughGpuPhotoToTheEnd(String id) throws Exception {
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

      int jobsBefore = renderer.jobs.size();
      int statesBefore = view.states.size();
      long clicked = System.nanoTime();
      onEdt(() -> {
        controller.render(WIDTH, HEIGHT, PRESET);
        return null;
      });
      waitUntil(id + "'s render ends", JOB_LIMIT_S, () -> jobEnded(renderer, view, jobsBefore)
          || view.states.size() > statesBefore && view.last().error() && view.last().renderEnabled());
      assertTrue(renderer.jobs.size() > jobsBefore, "a render was sent: " + view.last());
      JobRecorder job = renderer.lastJob();
      JobOutcome outcome = job.outcome.get();
      Done done = outcome.done();
      ViewState shown = view.last();
      BufferedImage image = onEdt(controller::image);
      double[] brightness = image == null ? new double[] {0, 0} : brightness(image);

      Path gate = GATE.resolve(id);
      Files.createDirectories(gate);
      for (String name : KEPT_FILES) {
        Path file = job.request.job().resolve(name);
        if (Files.isRegularFile(file)) {
          Files.copy(file, gate.resolve(name), StandardCopyOption.REPLACE_EXISTING);
        }
      }

      Map<String, Object> metrics = new LinkedHashMap<String, Object>();
      metrics.put("scene", id);
      metrics.put("camera", camera);
      metrics.put("lens", lens.name());
      metrics.put("preset", PRESET);
      metrics.put("expectedImage", expected[0] + "x" + expected[1]);
      metrics.put("image", image == null ? null : image.getWidth() + "x" + image.getHeight());
      metrics.put("outcome", outcome.toString());
      metrics.put("read_s", round3(readSeconds));
      metrics.put("export_s", round3(seconds(clicked, job.sentNanos)));
      metrics.put("load_s", done == null ? null : done.loadS());
      metrics.put("firstSample_s", done == null ? null : done.firstSampleS());
      metrics.put("firstFrame_s", firstPreview(view, statesBefore, clicked));
      metrics.put("render_s", done == null ? null : done.renderS());
      metrics.put("denoise_s", done == null ? null : done.denoiseS());
      metrics.put("total_s", shownDone(view, statesBefore, clicked));
      metrics.put("frames", job.frames.size());
      metrics.put("largestFrameGap_s", largestGap(job.frameNanos));
      metrics.put("samples", done == null ? null : done.samples());
      metrics.put("target", job.frames.isEmpty() ? null : job.frames.get(0).target());
      metrics.put("device", done == null ? null : done.device());
      metrics.put("deviceName", done == null ? null : done.deviceName());
      metrics.put("stopped", done == null ? null : done.stopped());
      metrics.put("vramPeakMB", done == null ? null : done.vramPeakMB());
      metrics.put("notes", done == null ? null : done.notes());
      metrics.put("phases", job.phases());
      metrics.put("statusLine", shown.statusLine());
      metrics.put("message", shown.message());
      metrics.put("brightest", (int) brightness[0]);
      metrics.put("meanLuma", round3(brightness[1]));
      metrics.put("homeModifiedBefore", modified);
      metrics.put("homeModifiedAfter", onEdt(home::isModified));
      metrics.put("kept", "gate/" + id);
      writeMetrics(METRICS_PREFIX + id, metrics);

      assertEquals(JobOutcome.Kind.DONE, outcome.kind(), "the job ended with done: " + outcome);
      assertFalse(done.stopped(), "the job ran to its halt");
      assertEquals("gpu", done.device(), "rendered on the GPU: " + done.notes());
      assertTrue(done.samples() > 0, "samples were taken");
      assertJobDone(view);
      assertNotNull(image, "the controller holds the final image");
      assertEquals(expected[0], image.getWidth(), "the width GPU Photo asked for");
      assertEquals(expected[1], image.getHeight(), "the height GPU Photo asked for (lens " + lens + ")");
      assertTrue(brightness[0] > 0, "the image is not black");
      assertTrue(Files.isRegularFile(gate.resolve("final.png")), "final.png kept in " + gate);
      assertEquals(modified, (boolean) onEdt(home::isModified), "the home is unchanged");
    } finally {
      onEdt(() -> {
        controller.close();
        return null;
      });
    }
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
  private static double[] brightness(BufferedImage image) {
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
