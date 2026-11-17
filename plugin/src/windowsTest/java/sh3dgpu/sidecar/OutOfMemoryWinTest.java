// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assertions.fail;
import static sh3dgpu.WinTestKit.HEIGHT;
import static sh3dgpu.WinTestKit.JOB_LIMIT_S;
import static sh3dgpu.WinTestKit.METRICS;
import static sh3dgpu.WinTestKit.STAGE;
import static sh3dgpu.WinTestKit.WIDTH;
import static sh3dgpu.WinTestKit.assertGone;
import static sh3dgpu.WinTestKit.onEdt;
import static sh3dgpu.WinTestKit.round3;
import static sh3dgpu.WinTestKit.seconds;
import static sh3dgpu.WinTestKit.text;
import static sh3dgpu.WinTestKit.threshold;
import static sh3dgpu.WinTestKit.waitUntil;
import static sh3dgpu.WinTestKit.writeMetrics;

import com.eteks.sweethome3d.model.Home;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.awt.image.BufferedImage;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.StandardCopyOption;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;
import java.util.OptionalLong;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import sh3dgpu.WinTestKit;
import sh3dgpu.WinTestKit.JobRecorder;
import sh3dgpu.WinTestKit.RecordingView;
import sh3dgpu.WinTestKit.SpyRenderer;
import sh3dgpu.WinTestKit.VramSampler;
import sh3dgpu.exporter.SceneExporter;
import sh3dgpu.exporter.ScenePackage;
import sh3dgpu.ui.GpuPhotoController;
import sh3dgpu.ui.SceneExport;
import sh3dgpu.ui.ViewState;

/**
 * AC-09-2 in SH3D's own Java on Windows: a scene whose textures need more VRAM than the GPU has (plan ruling: the
 * package of render-core/tools/make_vram_hog.py, 1.5 x TH-24 counted at 4 bytes per texel), rendered through GPU
 * Photo's controller with the real renderer client. The pass (plan ruling "AC-09-2"): the job ends with
 * {@code error out-of-memory}, whose message the controller shows and which names memory, or with a detected
 * renderer exit (CRASHED); then a Draft render of the small test room works. The package's folder comes from the
 * system property {@value #HOG_PROPERTY} (tools/m3_check.py passes {@code %LOCALAPPDATA%\Sunroom\jobs\ac-09-2});
 * the controller's export step copies it into the job folder. Slow: the renderer decodes about 9 GiB of textures.
 * The outcome, the messages and the times go to {@code sunroom.out/m3/AC-09-2-out-of-memory.json} before any
 * assertion, with LuxCore's log of the job next to it.
 */
@Tag("slow")
class OutOfMemoryWinTest {
  static final String HOG_PROPERTY = "sunroom.vramHog";
  private static final String JSON_NAME = "scene.sh3d_render.json";
  private static final String GLB_NAME = "scene.glb";
  private static final Path JOBS = STAGE.resolve("m3-out-of-memory-jobs");
  /** The test's own limit on the hog's job: loading 48 textures of 8192 x 8192 takes a minute or so. */
  private static final long HOG_LIMIT_S = 900;
  private static final double STOP_SLACK_S = 1.0;

  @AfterAll
  static void deleteTheJobs() {
    WinTestKit.deleteQuietly(JOBS);
  }

  @Test
  @Tag("AC-09-2")
  void AC_09_2_aSceneLargerThanVramEndsWithAMemoryMessageAndTheNextRenderWorks() throws Exception {
    String property = System.getProperty(HOG_PROPERTY);
    assertNotNull(property, "-D" + HOG_PROPERTY + "=<folder of the package> is not set: run tools/m3_check.py, "
        + "or windows_test.sh --select OutOfMemoryWinTest -D" + HOG_PROPERTY + "=...");
    Path hog = Paths.get(property);
    assertTrue(Files.isRegularFile(hog.resolve(JSON_NAME)) && Files.isRegularFile(hog.resolve(GLB_NAME)),
        hog + " holds no package: render-core/tools/make_vram_hog.py writes it");

    RendererClient client = WinTestKit.newClient();
    long renderer = -1;
    try {
      SpyRenderer spy = new SpyRenderer(client);
      WinTestKit.hello(spy);
      renderer = WinTestKit.pid(client);
      Home home = WinTestKit.smallHome("ac-09-2");
      RecordingView view = new RecordingView();
      GpuPhotoController controller = WinTestKit.openController(home, spy, copyOf(hog), JOBS, view);
      waitUntil("Render is offered", JOB_LIMIT_S, () -> view.last() != null && view.last().renderEnabled());
      boolean modified = onEdt(home::isModified);

      JobRecorder job;
      Integer vramPeak;
      try (VramSampler sampler = new VramSampler()) {
        onEdt(() -> {
          controller.render(WIDTH, HEIGHT, "draft");
          return null;
        });
        waitUntil("the hog's job starts", JOB_LIMIT_S, () -> !spy.jobs.isEmpty());
        job = spy.lastJob();
        job.awaitFinished(HOG_LIMIT_S);
        waitUntil("the controller shows the end", JOB_LIMIT_S, () -> view.last().renderEnabled());
        vramPeak = sampler.peak();
      }
      JobOutcome outcome = job.outcome.get();
      ViewState shown = view.last();
      OptionalLong after = client.pid();
      Path log = job.request.job().resolve("renderer.log");
      if (Files.isRegularFile(log)) {
        Files.copy(log, METRICS.resolve("AC-09-2-renderer.log"), StandardCopyOption.REPLACE_EXISTING);
      }

      Map<String, Object> metrics = new LinkedHashMap<String, Object>();
      metrics.put("hog", hog.toString());
      metrics.put("outcome", outcome.kind().toString());
      metrics.put("errorCode", outcome.error() != null ? outcome.error().code() : null);
      metrics.put("rendererMessage", outcome.error() != null ? outcome.error().message() : null);
      metrics.put("doneDevice", outcome.done() != null ? outcome.done().device() : null);
      metrics.put("doneSamples", outcome.done() != null ? outcome.done().samples() : null);
      metrics.put("doneVramPeakMB", outcome.done() != null ? outcome.done().vramPeakMB() : null);
      metrics.put("controllerMessage", shown.message());
      metrics.put("controllerStatus", shown.statusLine());
      metrics.put("controllerError", shown.error());
      metrics.put("phases", job.phases());
      metrics.put("frames", job.frames.size());
      metrics.put("toEnd_s", round3(seconds(job.sentNanos, job.finishedNanos)));
      metrics.put("vramPeakMB", vramPeak);
      metrics.put("rendererProcessSurvived", after.isPresent() && after.getAsLong() == renderer);
      metrics.put("homeModifiedBefore", modified);
      metrics.put("homeModifiedAfter", onEdt(home::isModified));

      // Then GPU Photo renders again: a Draft render of the small test room, exported for real.
      RecordingView nextView = new RecordingView();
      GpuPhotoController next = WinTestKit.openController(WinTestKit.smallHome("after ac-09-2"), spy,
          SceneExporter::export, JOBS, nextView);
      waitUntil("Render is offered again", JOB_LIMIT_S, () -> nextView.last() != null
          && nextView.last().renderEnabled());
      int jobsBefore = spy.jobs.size();
      long clicked = System.nanoTime();
      onEdt(() -> {
        next.render(WIDTH, HEIGHT, "draft");
        return null;
      });
      waitUntil("the next render ends", JOB_LIMIT_S, () -> spy.jobs.size() > jobsBefore
          && spy.lastJob().outcome.isDone() && nextView.last().renderEnabled());
      JobOutcome nextOutcome = spy.lastJob().outcome.get();
      BufferedImage nextImage = onEdt(next::image);
      metrics.put("nextRender", nextOutcome.toString());
      metrics.put("nextRender_s", round3(seconds(clicked)));
      metrics.put("nextImage", nextImage != null ? nextImage.getWidth() + "x" + nextImage.getHeight() : null);
      writeMetrics("AC-09-2-out-of-memory", metrics);
      onEdt(() -> {
        controller.close();
        next.close();
        return null;
      });

      // The pass of plan ruling "AC-09-2".
      switch (outcome.kind()) {
        case ERROR:
          assertEquals("out-of-memory", outcome.error().code(), outcome.toString());
          assertEquals(text("GPU_PHOTO.outOfMemory"), shown.message(), "the controller's message");
          assertTrue(shown.message().toLowerCase(Locale.ROOT).contains("memory"), "it names memory: "
              + shown.message());
          assertTrue(shown.error(), "shown as a failure");
          break;
        case CRASHED:
          assertEquals(text("GPU_PHOTO.crashed"), shown.message(), "the controller's message");
          break;
        default:
          fail("AC-09-2 wants error out-of-memory or a detected renderer exit, not " + outcome + " ("
              + job.phases() + ", " + job.frames.size() + " frames, VRAM peak " + vramPeak + " MB; message: "
              + shown.message() + ")");
      }
      assertEquals(modified, (boolean) onEdt(home::isModified), "the home is unchanged");
      assertEquals(JobOutcome.Kind.DONE, nextOutcome.kind(), "the next render works: " + nextOutcome);
      assertTrue(!nextOutcome.done().stopped() && "gpu".equals(nextOutcome.done().device()), nextOutcome.toString());
      assertNotNull(nextImage, "the next render's image");
    } finally {
      OptionalLong running = client.pid();
      client.close();
      for (long pid : new long[] {renderer, running.isPresent() ? running.getAsLong() : -1}) {
        if (pid > 0) {
          assertGone(pid, threshold("TH-05") + STOP_SLACK_S);
        }
      }
    }
  }

  /** GPU Photo's export step for the hog: its two files copied into the job folder (the snapshot is not used). */
  private static SceneExport copyOf(Path hog) {
    return (snapshot, options, folder) -> {
      Path json = Files.copy(hog.resolve(JSON_NAME), folder.resolve(JSON_NAME));
      Path glb = Files.copy(hog.resolve(GLB_NAME), folder.resolve(GLB_NAME));
      String sha256 = new ObjectMapper().readTree(json.toFile()).get("gltf").get("sha256").asText();
      return new ScenePackage(glb, json, sha256, Collections.<String, Object>emptyMap());
    };
  }
}
