// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static sh3dgpu.WinTestKit.CONFIG;
import static sh3dgpu.WinTestKit.JOB_LIMIT_S;
import static sh3dgpu.WinTestKit.LABELS;
import static sh3dgpu.WinTestKit.METRICS_P33;
import static sh3dgpu.WinTestKit.STAGE;
import static sh3dgpu.WinTestKit.WORKER;
import static sh3dgpu.WinTestKit.assertGone;
import static sh3dgpu.WinTestKit.jobEnded;
import static sh3dgpu.WinTestKit.onEdt;
import static sh3dgpu.WinTestKit.smallHome;
import static sh3dgpu.WinTestKit.threshold;
import static sh3dgpu.WinTestKit.waitUntil;
import static sh3dgpu.WinTestKit.writeMetrics;

import com.eteks.sweethome3d.io.DefaultUserPreferences;
import com.eteks.sweethome3d.model.AspectRatio;
import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.swing.SwingViewFactory;
import com.eteks.sweethome3d.viewcontroller.HomeController;
import java.awt.Component;
import java.awt.Container;
import java.awt.EventQueue;
import java.awt.image.BufferedImage;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.OptionalLong;
import javax.swing.JTextArea;
import javax.swing.RootPaneContainer;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import sh3dgpu.WinTestKit;
import sh3dgpu.WinTestKit.JobRecorder;
import sh3dgpu.WinTestKit.RecordingView;
import sh3dgpu.WinTestKit.SpyRenderer;
import sh3dgpu.exporter.SceneExporter;
import sh3dgpu.sidecar.JobFolders;
import sh3dgpu.sidecar.JobOutcome;
import sh3dgpu.sidecar.RendererClient;
import sh3dgpu.sidecar.RendererMessages.Device;
import sh3dgpu.sidecar.RendererMessages.Hello;
import sh3dgpu.sidecar.RendererMessages.RendererError;

/**
 * What does not fit (P3-3 Task 13; AC-09-2, AC-09-3, design section 5.4) in SH3D's own Java on Windows.
 *
 * <p>The renderer's refusal (slow, GPU): Example7 at 4096 x 3072 through GPU Photo's controller against the installed
 * renderer, told by its test switch {@code SUNROOM_TEST_VRAM_IN_USE_MB} (protocol section 9) that other programs use
 * so much GPU memory that only an empty home of that size would fit. The job ends {@code too-large} before any status,
 * the controller shows its sentence, the renderer and SH3D carry on, Render is offered again, and a renderer without
 * the switch renders the same size to the end.
 *
 * <p>The plugin's refusal (no GPU): in each window, a size that cannot fit a small GPU (the renderer's hello scripted,
 * no process started) turns Render off and shows the line under the size row; a fitting size turns it on again and
 * hides the line.
 */
class TooLargeWinTest {
  private static final String EXAMPLE7 = "example7";
  private static final Path JOBS = STAGE.resolve("p3-3-too-large-jobs");
  private static final double STOP_SLACK_S = 1.0;
  /** The small GPU of the windows' tests: 4096 x 3072 cannot fit it even for an empty home, 1024 x 768 can. */
  private static final int SMALL_GPU_MB = 2048;
  private static final long LARGE_LIMIT_S = 900;

  private RendererClient client;
  private GpuPhotoController controller;
  private GpuPhotoDialog gpuDialog;
  private PointsOfViewDialog viewsDialog;

  @AfterAll
  static void deleteTheJobs() {
    WinTestKit.deleteQuietly(JOBS);
  }

  @AfterEach
  void closeEverything() throws Exception {
    onEdt(() -> {
      if (controller != null) {
        controller.close();
      }
      if (gpuDialog != null) {
        gpuDialog.closeButton().doClick();
      }
      if (viewsDialog != null) {
        viewsDialog.close();
      }
      return null;
    });
    closeClient();
  }

  // ---- the renderer's refusal ----

  @Test
  @Tag("slow")
  @Tag("AC-09-2")
  @Tag("AC-09-3")
  void AC_09_2_aJobTheFreeGpuMemoryCannotHoldIsRefusedInASentenceAndTheNextRenderWorks() throws Exception {
    // The switch takes so much from the free memory that what is left is an empty home's need at this size: Example7,
    // with its sky, glass and textures, cannot fit, and a smaller image can.
    int freeBefore = WinTestKit.vramFreeMB();
    double target = VramFit.of(CONFIG, WinTestKit.vramTotalMB()).needMB(4096, 3072);
    long inUse = Math.max(0, Math.round(freeBefore - target));
    Map<String, String> switches = Collections.singletonMap("SUNROOM_TEST_VRAM_IN_USE_MB", String.valueOf(inUse));

    client = WinTestKit.newClient(switches);
    SpyRenderer spy = new SpyRenderer(client);
    Home home = WinTestKit.readGolden(EXAMPLE7);
    RecordingView view = new RecordingView();
    controller = WinTestKit.openController(home, spy, SceneExporter::export, JOBS, view);
    WinTestKit.hello(spy);
    waitUntil("Render is offered", JOB_LIMIT_S, () -> view.last() != null && view.last().renderEnabled());
    long pid = WinTestKit.pid(client);
    boolean modified = onEdt(home::isModified);
    assertNull(onEdt(() -> controller.sizeProblem(4096, 3072)), "the plugin's own check lets 4096 x 3072 through");

    onEdt(() -> {
      controller.render(4096, 3072, "draft", false);
      return null;
    });
    waitUntil("the refused job ends", LARGE_LIMIT_S, () -> jobEnded(spy, view, 0));
    JobRecorder job = spy.lastJob();
    JobOutcome outcome = job.outcome.get();
    ViewState shown = view.last();
    RendererError error = outcome.error();
    Path log = job.request.job().resolve("renderer.log");
    if (Files.isRegularFile(log)) {
      Files.createDirectories(METRICS_P33);
      Files.copy(log, METRICS_P33.resolve("P33-AC-09-2-too-large-renderer.log"), StandardCopyOption.REPLACE_EXISTING);
    }
    Map<String, Object> metrics = new LinkedHashMap<String, Object>();
    metrics.put("freeBeforeMB", freeBefore);
    metrics.put("switchInUseMB", inUse);
    metrics.put("outcome", outcome.toString());
    metrics.put("phases", job.phases());
    metrics.put("needMB", error == null ? null : error.needMB());
    metrics.put("freeMB", error == null ? null : error.freeMB());
    metrics.put("othersMB", error == null ? null : error.othersMB());
    metrics.put("fits", error == null || error.fits() == null ? null : error.fits()[0] + "x" + error.fits()[1]);
    metrics.put("part", error == null ? null : error.part());
    metrics.put("message", shown.message());
    metrics.put("renderEnabled", shown.renderEnabled());
    writeMetrics(METRICS_P33, "P33-AC-09-2-too-large", metrics);   // kept if the second render fails

    assertNotNull(error, "the job is refused: " + outcome);
    assertEquals(RendererError.TOO_LARGE, error.code(), "refused as too-large: " + outcome);
    assertNotNull(error.fits(), "a smaller image fits: " + error.message());
    assertEquals("image", error.part(), error.message());
    assertTrue(job.phases().isEmpty(), "refused before any status, so nothing was loaded: " + job.phases());
    String expected = new RenderTexts(LABELS).rendererError(error);
    assertEquals(expected, shown.message(), "the tooLarge.image sentence");
    String prefix = LABELS.getString("GPU_PHOTO.tooLarge.image").split("\\{")[0];
    assertTrue(shown.message().startsWith(prefix), "it starts \"" + prefix + "\": " + shown.message());
    assertTrue(shown.message().contains(error.fits()[0] + " \u00d7 " + error.fits()[1]),
        "it names the size that fits: " + shown.message());
    assertTrue(shown.error(), "shown as a failure");
    assertTrue(shown.renderEnabled(), "Render is offered again");
    assertTrue(client.pid().isPresent() && client.pid().getAsLong() == pid, "the renderer survives the refusal");
    assertEquals(modified, (boolean) onEdt(home::isModified), "the home is unchanged");

    // The switch off: the same size renders to the end, so the switch was the cause.
    onEdt(() -> {
      controller.close();
      return null;
    });
    closeClient();
    client = WinTestKit.newClient();
    SpyRenderer freeSpy = new SpyRenderer(client);
    RecordingView freeView = new RecordingView();
    controller = WinTestKit.openController(home, freeSpy, SceneExporter::export, JOBS, freeView);
    WinTestKit.hello(freeSpy);
    waitUntil("Render is offered", JOB_LIMIT_S, () -> freeView.last() != null && freeView.last().renderEnabled());
    onEdt(() -> {
      controller.render(4096, 3072, "draft", false);
      return null;
    });
    waitUntil("the next render ends", LARGE_LIMIT_S, () -> jobEnded(freeSpy, freeView, 0));
    JobOutcome next = freeSpy.lastJob().outcome.get();
    BufferedImage image = onEdt(controller::image);
    metrics.put("nextOutcome", next.toString());
    metrics.put("nextMessage", freeView.last().message());
    metrics.put("nextTexturesReduced", WinTestKit.reduced(next.done()));
    writeMetrics(METRICS_P33, "P33-AC-09-2-too-large", metrics);
    assertEquals(JobOutcome.Kind.DONE, next.kind(), "without the switch the render is done: " + next);
    assertTrue(!next.done().stopped() && "gpu".equals(next.done().device()), next.toString());
    assertNotNull(image, "the image is shown");
  }

  // ---- AC-09-3 in both windows ----

  @Test
  @Tag("AC-09-3")
  void AC_09_3_gpuPhotoTurnsRenderOffForASizeThatCannotFit() throws Exception {
    client = WinTestKit.newClient();
    SpyRenderer spy = smallGpu();
    Home home = smallHome("ac-09-3 dialog");
    JobFolders jobs = new JobFolders(JOBS, (int) CONFIG.tunable("client.keepJobs"));
    gpuDialog = onEdt(() -> {
      HomeController homeController = new HomeController(home, new DefaultUserPreferences(), new SwingViewFactory());
      GpuPhotoDialog built = new GpuPhotoDialog(null, home, homeController, CONFIG, LABELS);
      GpuPhotoController made = new GpuPhotoController(home, homeController.getVersion(), "wintest", spy,
          WinTestKit.setup(spy), SceneExporter::export, jobs, EventQueue::invokeLater, WORKER, System::nanoTime,
          CONFIG, LABELS, built::show);
      built.attach(made);
      made.open();
      built.setVisible(true);
      return built;
    });
    waitUntil("Render is offered", JOB_LIMIT_S, () -> onEdt(() -> gpuDialog.renderButton().isEnabled()));

    onEdt(() -> {
      gpuDialog.proportionsList().setSelectedItem(AspectRatio.RATIO_4_3);
      gpuDialog.widthSpinner().setValue(4096);
      return null;
    });
    assertEquals(3072, (int) onEdt(() -> gpuDialog.heightSpinner().getValue()), "4:3 gives 4096 its 3072");
    JTextArea line = onEdt(() -> problemLine(gpuDialog));
    assertNotNull(line, "the size row shows a line that starts Too large for this GPU");
    assertTrue(onEdt(line::isVisible), "the line is shown");
    assertEquals(onEdt(() -> gpuDialog.controller().sizeProblem(4096, 3072)), onEdt(line::getText),
        "the line is the controller's reason");
    assertFalse(onEdt(() -> gpuDialog.renderButton().isEnabled()), "Render is off");

    onEdt(() -> {
      gpuDialog.widthSpinner().setValue(1024);
      return null;
    });
    assertEquals(768, (int) onEdt(() -> gpuDialog.heightSpinner().getValue()), "4:3 gives 1024 its 768");
    assertFalse(onEdt(line::isVisible), "a size that fits hides the line");
    assertTrue(onEdt(() -> gpuDialog.renderButton().isEnabled()), "Render is on again");
    assertTrue(spy.jobs.isEmpty(), "nothing was rendered");
    assertFalse(client.pid().isPresent(), "no renderer was started");
  }

  @Test
  @Tag("AC-09-3")
  void AC_09_3_thePointsOfViewWindowTurnsRenderOffForASizeThatCannotFit() throws Exception {
    client = WinTestKit.newClient();
    SpyRenderer spy = smallGpu();
    Home home = smallHome("ac-09-3 views");
    // A long name: the line wraps to three lines, and the packed window must give it their height.
    String name = "The kitchen seen from the far corner by the pantry door, early on a bright summer morning";
    onEdt(() -> {
      Camera camera = (Camera) home.getObserverCamera().duplicate();
      camera.setName(name);
      camera.setLens(Camera.Lens.PINHOLE);
      home.setStoredCameras(Arrays.asList(camera));
      return null;
    });
    JobFolders jobs = new JobFolders(JOBS, (int) CONFIG.tunable("client.keepJobs"));
    viewsDialog = onEdt(() -> {
      HomeController homeController = new HomeController(home, new DefaultUserPreferences(), new SwingViewFactory());
      homeController.getView();
      PointsOfViewDialog built = new PointsOfViewDialog(null, home, homeController, CONFIG, LABELS,
          QualityMemory.inMemory());
      PointsOfViewController made = new PointsOfViewController(home, homeController.getVersion(), "wintest", spy,
          WinTestKit.setup(spy), SceneExporter::export, jobs, EventQueue::invokeLater, WORKER, System::nanoTime,
          CONFIG, LABELS, (png, target, panorama) -> ImageSaver.saveFile(png, target, CONFIG, panorama), built);
      built.attach(made);
      made.open();
      built.setVisible(true);
      return built;
    });
    waitUntil("Render… is offered", JOB_LIMIT_S, () -> onEdt(() -> viewsDialog.renderButton().isEnabled()));

    onEdt(() -> {
      viewsDialog.proportionsList().setSelectedItem(AspectRatio.RATIO_4_3);
      viewsDialog.widthSpinner().setValue(4096);
      return null;
    });
    assertEquals(3072, (int) onEdt(() -> viewsDialog.heightSpinner().getValue()), "4:3 gives 4096 its 3072");
    JTextArea line = onEdt(() -> problemLine(viewsDialog));
    assertNotNull(line, "the size row shows a line naming the view that does not fit");
    assertTrue(onEdt(line::isVisible), "the line is shown");
    assertEquals(onEdt(() -> viewsDialog.controller().sizeProblem(4096, 3072, viewsDialog.tickedViews())),
        onEdt(line::getText), "the line is the controller's reason");
    assertTrue(onEdt(line::getText).startsWith(name + ":"), "it names the view: " + onEdt(line::getText));
    assertFalse(onEdt(() -> viewsDialog.renderButton().isEnabled()), "Render… is off");
    waitUntil("the wrapped line has its height (" + onEdt(() -> line.getHeight() + " px for "
        + line.getPreferredSize().height + " px of text") + " at first)", 10,
        () -> onEdt(() -> line.getHeight() > 0 && line.getHeight() >= line.getPreferredSize().height));

    Map<String, Object> metrics = new LinkedHashMap<String, Object>();
    metrics.put("line", onEdt(line::getText));
    metrics.put("lineHeight_px", onEdt(line::getHeight));
    metrics.put("linePreferredHeight_px", onEdt(() -> line.getPreferredSize().height));
    metrics.put("lineWidth_px", onEdt(line::getWidth));
    metrics.put("lines", onEdt(() -> line.getPreferredSize().height
        / line.getFontMetrics(line.getFont()).getHeight()));
    writeMetrics(METRICS_P33, "P33-AC-09-3-views-line", metrics);

    onEdt(() -> {
      viewsDialog.widthSpinner().setValue(1024);
      return null;
    });
    assertFalse(onEdt(line::isVisible), "a size that fits hides the line");
    assertTrue(onEdt(() -> viewsDialog.renderButton().isEnabled()), "Render… is on again");
    assertTrue(spy.jobs.isEmpty(), "nothing was rendered");
    assertFalse(client.pid().isPresent(), "no renderer was started");
  }

  // ---- helpers ----

  /** The renderer as the windows see it: a scripted hello of a {@value #SMALL_GPU_MB} MB GPU, nothing started. */
  private SpyRenderer smallGpu() {
    VramFit fit = VramFit.of(CONFIG, SMALL_GPU_MB);
    assertTrue(!fit.fits(4096, 3072) && fit.fits(1024, 768),
        "the premise: with config's memory figures " + SMALL_GPU_MB + " MB holds 1024 x 768 and not 4096 x 3072");
    SpyRenderer spy = new SpyRenderer(client);
    spy.scriptedHello = new Hello(1, GpuPhotoController.MIN_RENDERER, "2.10.1",
        Collections.singletonList(new Device("NVIDIA GeForce (test)", SMALL_GPU_MB, "621.47")), true,
        Collections.<String>emptyList());
    return spy;
  }

  /** The window's line under the size row: the text area saying the size is too large for this GPU; null if none. */
  private static JTextArea problemLine(RootPaneContainer window) {
    return find(window.getContentPane(), "oo large for this GPU");   // the batch names the view first
  }

  private static JTextArea find(Container container, String said) {
    for (Component component : container.getComponents()) {
      if (component instanceof JTextArea && ((JTextArea) component).getText().contains(said)) {
        return (JTextArea) component;
      }
      if (component instanceof Container) {
        JTextArea found = find((Container) component, said);
        if (found != null) {
          return found;
        }
      }
    }
    return null;
  }

  private void closeClient() throws Exception {
    if (client == null) {
      return;
    }
    OptionalLong running = client.pid();
    client.close();
    if (running.isPresent()) {
      assertGone(running.getAsLong(), threshold("TH-05") + STOP_SLACK_S);
    }
  }
}
