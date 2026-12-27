// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static sh3dgpu.WinTestKit.CONFIG;
import static sh3dgpu.WinTestKit.HEIGHT;
import static sh3dgpu.WinTestKit.JOB_LIMIT_S;
import static sh3dgpu.WinTestKit.OUT;
import static sh3dgpu.WinTestKit.STAGE;
import static sh3dgpu.WinTestKit.WIDTH;
import static sh3dgpu.WinTestKit.alive;
import static sh3dgpu.WinTestKit.assertGone;
import static sh3dgpu.WinTestKit.assertJobDone;
import static sh3dgpu.WinTestKit.glbJson;
import static sh3dgpu.WinTestKit.jobEnded;
import static sh3dgpu.WinTestKit.onEdt;
import static sh3dgpu.WinTestKit.pid;
import static sh3dgpu.WinTestKit.round3;
import static sh3dgpu.WinTestKit.seconds;
import static sh3dgpu.WinTestKit.text;
import static sh3dgpu.WinTestKit.threshold;
import static sh3dgpu.WinTestKit.waitUntil;
import static sh3dgpu.WinTestKit.writeMetrics;

import com.eteks.sweethome3d.io.DefaultUserPreferences;
import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.Wall;
import com.eteks.sweethome3d.swing.SwingViewFactory;
import com.eteks.sweethome3d.viewcontroller.HomeController;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.awt.EventQueue;
import java.awt.image.BufferedImage;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.OptionalLong;
import java.util.concurrent.TimeUnit;
import javax.imageio.ImageIO;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import sh3dgpu.PanoramaTags;
import sh3dgpu.WinTestKit;
import sh3dgpu.WinTestKit.RecordingView;
import sh3dgpu.WinTestKit.SpyRenderer;
import sh3dgpu.exporter.SceneExporter;
import sh3dgpu.install.RendererPin;
import sh3dgpu.sidecar.ClientTimings;
import sh3dgpu.sidecar.JobFolders;
import sh3dgpu.sidecar.JobOutcome;
import sh3dgpu.sidecar.RendererClient;
import sh3dgpu.sidecar.RendererMessages.Device;
import sh3dgpu.sidecar.RendererMessages.Hello;
import sh3dgpu.sidecar.RendererMessages.Toned;

/**
 * GPU Photo's controller with the real renderer client and the real exporter, in SH3D's own Java on Windows
 * (milestone M3: AC-04-1, AC-05-1, AC-05-3, AC-09-1; Review Focus 1 and 2; Phase 2 Plan 2: AC-31-2, the re-tone, and
 * the refusal of a renderer older than {@link GpuPhotoController#MIN_RENDERER}). Wired as GPU Photo… wires it
 * ({@code EventQueue::invokeLater}, one single-thread worker, {@code System::nanoTime}, {@code SceneExporter::export});
 * the renderer is a client of the test's own, seen through {@link SpyRenderer} so the test knows each job's request
 * and outcome, and the view records what the controller shows. Homes are Example7, read afresh by each test, and the
 * small test room. Job folders go to a folder of their own in the stage folder, deleted after the class.
 */
class GpuPhotoWinTest {
  private static final Path JOBS = STAGE.resolve("m3-gpu-photo-jobs");
  private static final String EXAMPLE7 = "example7";
  /** AC-05-3: how far the wall moves while the render runs, cm (10 m: no export rounding could hide it). */
  private static final float WALL_MOVE_CM = 1000;
  /** AC-05-3: the slack on a wall's extent in the package, metres. */
  private static final double EXTENT_SLACK_M = 0.01;
  private static final double CM_PER_M = 100;
  /** Slack on TH-05 for the client's bookkeeping after the renderer's done (as GpuPhotoDialogWinTest). */
  private static final double STOP_SLACK_S = 1.0;
  private static final ObjectMapper JSON = new ObjectMapper();

  private RendererClient client;
  private SpyRenderer renderer;
  private final List<GpuPhotoController> controllers = new ArrayList<GpuPhotoController>();
  private final List<GpuPhotoDialog> dialogs = new ArrayList<GpuPhotoDialog>();
  private final List<Long> pids = new ArrayList<Long>();

  @AfterAll
  static void deleteTheJobs() {
    WinTestKit.deleteQuietly(JOBS);
  }

  @AfterEach
  void closeEverything() throws Exception {
    onEdt(() -> {
      for (GpuPhotoDialog dialog : dialogs) {
        dialog.closeButton().doClick();   // stops the dialog's one-second tick and closes its controller
      }
      for (GpuPhotoController controller : controllers) {
        controller.close();
      }
      return null;
    });
    if (client != null) {
      OptionalLong running = client.pid();
      if (running.isPresent()) {
        pids.add(running.getAsLong());
      }
      client.close();
    }
    for (long pid : pids) {
      assertGone(pid, threshold("TH-05") + STOP_SLACK_S);
    }
  }

  // ---- AC-04-1 ----

  /**
   * GPU Photo opening as the first dialog of a session: the renderer is started, and the device line names the GPU,
   * its memory, the driver and LuxCore within TH-02 of open().
   */
  @Test
  @Tag("AC-04-1")
  void AC_04_1_theDeviceLineIsShownWithinTH02() throws Exception {
    startRenderer();
    RecordingView view = new RecordingView();
    long opening = System.nanoTime();
    controllers.add(WinTestKit.openController(WinTestKit.smallHome("device line"), renderer, SceneExporter::export,
        JOBS, view));
    waitUntil("the device line", 2 * threshold("TH-02"), () -> view.last() != null && view.last().gpu());
    int first = 0;
    while (!view.states.get(first).gpu()) {
      first++;
    }
    double took = seconds(opening, view.stateNanos.get(first));
    ViewState shown = view.states.get(first);
    Hello hello = renderer.hello().get();
    pids.add(pid(client));
    Device gpu = hello.devices().get(0);

    Map<String, Object> metrics = new LinkedHashMap<String, Object>();
    metrics.put("deviceLine_s", round3(took));
    metrics.put("TH-02", threshold("TH-02"));
    metrics.put("rendererStarted", true);
    metrics.put("deviceLine", shown.deviceLine());
    writeMetrics("AC-04-1-device-line", metrics);

    assertTrue(shown.deviceLine().contains(gpu.name()), shown.deviceLine());
    assertTrue(shown.deviceLine().contains(text("GPU_PHOTO.deviceMemory", Math.round(gpu.vramMB() / 1024.0))),
        shown.deviceLine());
    assertTrue(shown.deviceLine().contains(gpu.driver()), shown.deviceLine());
    assertTrue(shown.deviceLine().contains(hello.luxcore()), shown.deviceLine());
    assertTrue(shown.renderEnabled(), "Render is offered");
    assertTrue(took <= threshold("TH-02"), "device line after " + took + " s, TH-02 is " + threshold("TH-02") + " s");
  }

  // ---- AC-05-1 ----

  @Test
  @Tag("AC-05-1")
  void AC_05_1_theImageHasTheRequestedSizeAndAFisheyeIsSquare() throws Exception {
    startRenderer();
    Home home = WinTestKit.readGolden(EXAMPLE7);
    RecordingView view = new RecordingView();
    GpuPhotoController controller = open(home, view);

    double pinholeSeconds = renderToTheEnd(controller, view, WIDTH, HEIGHT, "draft");
    BufferedImage pinhole = onEdt(controller::image);
    onEdt(() -> {
      home.getCamera().setLens(Camera.Lens.FISHEYE);
      return null;
    });
    double fisheyeSeconds = renderToTheEnd(controller, view, WIDTH, HEIGHT, "draft");
    BufferedImage fisheye = onEdt(controller::image);
    int[] expected = PhotoSize.rendered(Camera.Lens.FISHEYE, WIDTH, HEIGHT, CONFIG);

    Map<String, Object> metrics = new LinkedHashMap<String, Object>();
    metrics.put("requested", WIDTH + "x" + HEIGHT);
    metrics.put("pinhole", pinhole.getWidth() + "x" + pinhole.getHeight());
    metrics.put("pinhole_s", round3(pinholeSeconds));
    metrics.put("fisheye", fisheye.getWidth() + "x" + fisheye.getHeight());
    metrics.put("fisheyeExpected", expected[0] + "x" + expected[1]);
    metrics.put("fisheye_s", round3(fisheyeSeconds));
    writeMetrics("AC-05-1-size", metrics);

    assertEquals(WIDTH, pinhole.getWidth(), "the requested width");
    assertEquals(HEIGHT, pinhole.getHeight(), "the requested height");
    assertEquals(expected[0], fisheye.getWidth(), "TH-25: a fisheye keeps the width");
    assertEquals(expected[1], fisheye.getHeight(), "TH-25: a fisheye image is square");
    assertEquals(fisheye.getWidth(), fisheye.getHeight(), "square");
  }

  // ---- AC-05-1, AC-16-2 ----

  /**
   * Example7 seen through the Spherical lens at 1024 wide, Standard: the image is 2:1 as {@link PhotoSize#rendered}
   * says, the controller calls it a panorama, and Save… writes the GPano tags into its PNG and its JPEG. The files are
   * saved through the dialog's own {@code saveTo} (the dialog is the controller's second view, built as GPU Photo…
   * builds it), so a dialog that dropped the panorama flag would write no tags. The two files stay in
   * {@code sunroom.out/panorama/} (copied to {@code plugin/build/windows-out/panorama/}) for the viewer page and the
   * look verdict.
   */
  @Test
  @Tag("slow")
  @Tag("AC-05-1")
  @Tag("AC-16-2")
  void AC_05_1_AC_16_2_aSphericalRenderIs2To1AndItsSavedFilesCarryThePanoramaTags() throws Exception {
    startRenderer();
    Home home = WinTestKit.readGolden(EXAMPLE7);
    RecordingView view = new RecordingView();
    GpuPhotoDialog dialog = openDialog(home, view);
    GpuPhotoController controller = dialog.controller();
    onEdt(() -> {
      home.getCamera().setLens(Camera.Lens.SPHERICAL);
      return null;
    });

    double renderSeconds = renderToTheEnd(controller, view, WIDTH, HEIGHT, "standard");
    BufferedImage image = onEdt(controller::image);
    boolean panorama = onEdt(controller::imageIsPanorama);
    int[] expected = PhotoSize.rendered(Camera.Lens.SPHERICAL, WIDTH, HEIGHT, CONFIG);
    Path folder = OUT.resolve("panorama");
    Files.createDirectories(folder);
    Path png = folder.resolve("example7-panorama.png");
    Path jpg = folder.resolve("example7-panorama.jpg");
    boolean saveOffered = onEdt(() -> dialog.saveButton().isEnabled());
    for (Path target : new Path[] {png, jpg}) {
      Files.deleteIfExists(target);
      onEdt(() -> dialog.saveTo(target)).get(30, TimeUnit.SECONDS);   // what Save… does after the file is chosen
    }
    String packet = ImageSaver.gpanoXmp(expected[0], expected[1]);
    BufferedImage pngBack = ImageIO.read(png.toFile());
    BufferedImage jpgBack = ImageIO.read(jpg.toFile());

    Map<String, Object> metrics = new LinkedHashMap<String, Object>();
    metrics.put("requested", WIDTH + "x" + HEIGHT);
    metrics.put("expected", expected[0] + "x" + expected[1]);
    metrics.put("image", image.getWidth() + "x" + image.getHeight());
    metrics.put("render_s", round3(renderSeconds));
    metrics.put("imageIsPanorama", panorama);
    metrics.put("saveOffered", saveOffered);
    metrics.put("png", pngBack == null ? null : pngBack.getWidth() + "x" + pngBack.getHeight());
    metrics.put("jpg", jpgBack == null ? null : jpgBack.getWidth() + "x" + jpgBack.getHeight());
    metrics.put("pngTagsEqual", packet.equals(PanoramaTags.xmp(png)));
    metrics.put("jpgTagsEqual", packet.equals(PanoramaTags.xmp(jpg)));
    writeMetrics("AC-05-1-AC-16-2-panorama", metrics);

    assertEquals(1024, expected[0], "rendered at the width asked");
    assertEquals(512, expected[1], "a Spherical image is 2:1");
    assertEquals(expected[0], image.getWidth(), "the image has the lens's width");
    assertEquals(expected[1], image.getHeight(), "the image is 2:1");
    assertTrue(panorama, "the image of a Spherical job is a panorama");
    assertTrue(saveOffered, "Save is offered");
    assertEquals(expected[0], pngBack.getWidth(), "the saved PNG is at full size");
    assertEquals(expected[1], pngBack.getHeight());
    assertEquals(expected[0], jpgBack.getWidth(), "the saved JPEG is at full size");
    assertEquals(expected[1], jpgBack.getHeight());
    assertEquals(packet, PanoramaTags.xmp(png), "the PNG carries the GPano tags");
    assertEquals(packet, PanoramaTags.xmp(jpg), "the JPEG carries the GPano tags");
  }

  // ---- AC-05-3 ----

  /**
   * A wall moved right after Render, before the worker has even exported, is where it was in the job's package:
   * the render uses the snapshot taken on the event thread. The event thread's round trips while the job runs are
   * logged (the window stays responsive).
   */
  @Test
  @Tag("AC-05-3")
  void AC_05_3_aWallMovedDuringTheRenderIsNotInItsPackage() throws Exception {
    startRenderer();
    Home home = WinTestKit.readGolden(EXAMPLE7);
    RecordingView view = new RecordingView();
    GpuPhotoController controller = open(home, view);
    Wall wall = onEdt(() -> straightVisibleWall(home));
    float xStart = wall.getXStart();
    float xEnd = wall.getXEnd();
    double margin = wall.getThickness() / CM_PER_M + EXTENT_SLACK_M;
    double originalMin = Math.min(xStart, xEnd) / CM_PER_M - margin;
    double originalMax = Math.max(xStart, xEnd) / CM_PER_M + margin;

    int jobsBefore = renderer.jobs.size();
    onEdt(() -> {
      controller.render(WIDTH, HEIGHT, "draft", false);
      wall.setXStart(xStart + WALL_MOVE_CM);   // the same event: the export has not started yet
      wall.setXEnd(xEnd + WALL_MOVE_CM);
      return null;
    });
    double slowestEdt = 0;
    long limit = System.nanoTime() + JOB_LIMIT_S * 1_000_000_000L;
    while (!jobEnded(renderer, view, jobsBefore)) {
      assertTrue(System.nanoTime() < limit, "the render ends within " + JOB_LIMIT_S + " s");
      long asked = System.nanoTime();
      onEdt(() -> null);
      slowestEdt = Math.max(slowestEdt, seconds(asked));
      Thread.sleep(10);
    }
    assertJobDone(view);
    Path job = renderer.lastJob().request.job();
    double[] extent = extentX(job, wall.getId());

    Map<String, Object> metrics = new LinkedHashMap<String, Object>();
    metrics.put("wall", wall.getId());
    metrics.put("originalX_m", new double[] {round3(originalMin), round3(originalMax)});
    metrics.put("movedBy_m", WALL_MOVE_CM / CM_PER_M);
    metrics.put("packageX_m", new double[] {round3(extent[0]), round3(extent[1])});
    metrics.put("slowestEventThreadRoundTrip_s", round3(slowestEdt));
    writeMetrics("AC-05-3-snapshot", metrics);

    assertEquals(xStart + WALL_MOVE_CM, onEdt(wall::getXStart), 0.001f, "the home has the moved wall");
    assertTrue(extent[0] >= originalMin && extent[1] <= originalMax, "the wall in the package spans "
        + extent[0] + " to " + extent[1] + " m, where it was at Render: " + originalMin + " to " + originalMax);
  }

  // ---- AC-09-1 ----

  @Test
  @Tag("AC-09-1")
  void AC_09_1_aCrashIsShownWithinTH06AndTheHomeIsUnchanged() throws Exception {
    startRenderer();
    Home home = WinTestKit.readGolden(EXAMPLE7);
    RecordingView view = new RecordingView();
    GpuPhotoController controller = open(home, view);
    boolean modified = onEdt(home::isModified);
    onEdt(() -> {
      controller.render(WIDTH, HEIGHT, "standard", false);
      return null;
    });
    waitUntil("the first preview", JOB_LIMIT_S, () -> view.last().image() != null && view.last().stopEnabled());
    long killedPid = pid(client);
    pids.add(killedPid);
    String crashed = text("GPU_PHOTO.crashed");
    int shownBefore = view.states.size();
    long killing = System.nanoTime();
    WinTestKit.taskkill(killedPid);
    waitUntil("the crash message", 2 * threshold("TH-06"), () -> crashed.equals(view.last().message()));
    long shownAt = 0;
    for (int i = shownBefore; i < view.states.size(); i++) {
      if (crashed.equals(view.states.get(i).message())) {
        shownAt = view.stateNanos.get(i);
        break;
      }
    }
    double took = seconds(killing, shownAt);
    ViewState shown = view.last();

    // TerminateProcess returns before Windows has torn the process down (its GPU context included), so the pid
    // may still be listed when the pipe's close has already shown the crash (BL-125).
    boolean gone = !alive(killedPid);
    while (!gone && seconds(shownAt, System.nanoTime()) < threshold("TH-06")) {
      Thread.sleep(100);
      gone = !alive(killedPid);
    }
    long checked = System.nanoTime();
    double waited = seconds(shownAt, checked);

    Map<String, Object> metrics = new LinkedHashMap<String, Object>();
    metrics.put("crashShown_s", round3(took));
    metrics.put("TH-06", threshold("TH-06"));
    metrics.put("outcome", renderer.lastJob().outcome.getNow(null) + "");
    metrics.put("message", shown.message());
    metrics.put("homeModifiedBefore", modified);
    metrics.put("homeModifiedAfter", onEdt(home::isModified));
    metrics.put("killedGone_s", gone ? round3(seconds(killing, checked)) : null);
    writeMetrics("AC-09-1-controller", metrics);

    assertEquals(JobOutcome.Kind.CRASHED, renderer.lastJob().outcome.get().kind());
    assertTrue(took <= threshold("TH-06"), "crash shown " + took + " s after taskkill started, TH-06 is "
        + threshold("TH-06") + " s");
    assertTrue(shown.error(), "shown as a failure");
    assertTrue(shown.renderEnabled(), "Render is offered again");
    assertEquals(modified, (boolean) onEdt(home::isModified), "the home is unchanged");
    assertFalse(alive(killedPid), "the killed renderer is gone; waited " + round3(waited) + " s after the crash message, TH-06 is "
        + threshold("TH-06") + " s");
  }

  // ---- AC-31-2 ----

  /**
   * Example7 at 1024 x 768 Draft, then the brightness to +1 EV: the finished image is re-toned by the installed
   * renderer, without rendering, within {@code checks.retoneMax_s} (TH-35) from the {@code tone} to its {@code toned}
   * on the client; the new {@code final.png} differs from the one before, is brighter, and replaces the shown image.
   */
  @Test
  @Tag("AC-31-2")
  void AC_31_2_aRetoneAt1024x768EndsWithinTH35() throws Exception {
    startRenderer();
    Home home = WinTestKit.readGolden(EXAMPLE7);
    RecordingView view = new RecordingView();
    GpuPhotoController controller = open(home, view);
    double renderSeconds = renderToTheEnd(controller, view, WIDTH, HEIGHT, "draft");
    WinTestKit.JobRecorder job = renderer.lastJob();
    Double doneEv = job.outcome.get().done().exposureEv();
    Path png = job.request.job().resolve("final.png");
    byte[] before = Files.readAllBytes(png);
    BufferedImage shownBefore = view.last().image();
    double meanBefore = meanGrey(shownBefore);
    int jobsBefore = renderer.jobs.size();
    double retoneMax = CONFIG.tunable("checks.retoneMax_s");

    long moved = System.nanoTime();
    onEdt(() -> {
      controller.setExposure(1.0);
      return null;
    });
    waitUntil("the re-toned image is shown", JOB_LIMIT_S, () -> view.last().image() != shownBefore);
    double shownSeconds = seconds(moved);
    assertEquals(1, renderer.retones.size(), "one re-tone");
    WinTestKit.RetoneRecord retone = renderer.retones.get(0);
    Toned toned = retone.answer.get();
    double retoneSeconds = seconds(retone.askedNanos, retone.answeredNanos);
    byte[] after = Files.readAllBytes(png);
    ViewState shown = view.last();
    double meanAfter = meanGrey(shown.image());

    Map<String, Object> metrics = new LinkedHashMap<String, Object>();
    metrics.put("size", WIDTH + "x" + HEIGHT);
    metrics.put("preset", "draft");
    metrics.put("render_s", round3(renderSeconds));
    metrics.put("doneExposure_EV", doneEv);
    metrics.put("toned_EV", toned.exposureEv());
    metrics.put("retone_s", round3(retoneSeconds));
    metrics.put("retoneMax_s", retoneMax);
    metrics.put("shown_s", round3(shownSeconds));
    metrics.put("pngBytesBefore", before.length);
    metrics.put("pngBytesAfter", after.length);
    metrics.put("meanGreyBefore", round3(meanBefore));
    metrics.put("meanGreyAfter", round3(meanAfter));
    metrics.put("message", toned.message());
    writeMetrics("AC-31-2-retone", metrics);

    assertEquals(Double.valueOf(0.0), doneEv, "the job's final.png has the automatic exposure");
    assertEquals(job.request.job(), toned.job());
    assertEquals(png, toned.image(), "toned with an image: " + toned.message());
    assertEquals(1.0, toned.exposureEv(), 0.0);
    assertTrue(retoneSeconds <= retoneMax, "re-toned in " + retoneSeconds + " s; checks.retoneMax_s is "
        + retoneMax + " s");
    assertFalse(Arrays.equals(before, after), "final.png was re-toned");
    assertTrue(meanAfter > meanBefore, "+1 EV is brighter: mean grey " + meanBefore + " -> " + meanAfter);
    assertEquals(jobsBefore, renderer.jobs.size(), "nothing was rendered again");
    assertEquals(1.0, shown.exposureEv(), 0.0);
    assertTrue(shown.exposureEnabled());
    assertTrue(shown.saveEnabled(), "Save writes the image shown");
    assertFalse(shown.error(), "no error: " + shown.message());
    assertEquals(1.0, ExposureMemory.get(home), 0.0, "kept for the home's next render");
  }

  /**
   * A renderer 0.7.0 (the hello scripted, nothing started) is refused, Render off: the plugin's own renderer is offered
   * the install (P3-5, AC-23-2), a developer's ({@code -Dsunroom.renderer}) is told to update.
   */
  @Test
  @Tag("BL-009")
  @Tag("AC-23-2")
  void BL_009_aRenderer070IsRefused() throws Exception {
    startRenderer();
    renderer.scriptedHello = new Hello(1, "0.7.0", "2.10.1",
        Collections.singletonList(new Device("NVIDIA GeForce RTX 3070 Ti", 8191, "621.01")), true,
        Collections.<String>emptyList());
    RecordingView view = new RecordingView();
    GpuPhotoController controller = WinTestKit.openController(WinTestKit.smallHome("old renderer"), renderer,
        SceneExporter::export, JOBS, view);
    controllers.add(controller);
    boolean own = client.command().replaceable();
    String expected = own
        ? text("RENDERER_SETUP.olderRenderer", "wintest", RendererPin.load().renderer(), "0.7.0")
        : text("GPU_PHOTO.rendererTooOld", "0.7.0", GpuPhotoController.MIN_RENDERER);
    waitUntil("the update message", JOB_LIMIT_S,
        () -> view.last() != null && view.last().message() != null && view.last().message().startsWith(expected));
    onEdt(() -> {
      controller.render(WIDTH, HEIGHT, "draft", false);
      return null;
    });
    Thread.sleep(500);
    ViewState shown = view.last();

    Map<String, Object> metrics = new LinkedHashMap<String, Object>();
    metrics.put("message", shown.message());
    metrics.put("renderEnabled", shown.renderEnabled());
    metrics.put("deviceLine", shown.deviceLine());
    metrics.put("offer", shown.offer().name());
    writeMetrics("renderer-0.7.0-refused", metrics);

    assertEquals(own ? RendererReadiness.Offer.INSTALL : RendererReadiness.Offer.NONE, shown.offer(),
        "the plugin's own renderer is offered the install, a developer's never");
    assertEquals(!own, shown.error(), "an older renderer of the plugin's own is no failure: " + shown.message());
    assertFalse(shown.renderEnabled(), "Render is off");
    assertFalse(shown.exposureEnabled());
    assertTrue(renderer.jobs.isEmpty(), "nothing was rendered");
    assertFalse(client.pid().isPresent(), "no renderer was started");
  }

  // ---- Review Focus 2 ----

  @Test
  void reviewFocus2_whileOneHomeRendersTheOtherWaitsAndThenRenderIsOffered() throws Exception {
    startRenderer();
    RecordingView viewA = new RecordingView();
    RecordingView viewB = new RecordingView();
    GpuPhotoController a = open(WinTestKit.readGolden(EXAMPLE7), viewA);
    open(WinTestKit.smallHome("Home B"), viewB);
    onEdt(() -> {
      a.render(WIDTH, HEIGHT, "draft", false);
      return null;
    });
    waitUntil("A's job holds the renderer", JOB_LIMIT_S, () -> !renderer.jobs.isEmpty());
    String owner = renderer.lastJob().owner;
    String busy = text("GPU_PHOTO.busyElsewhere", owner);
    waitUntil("B shows that A renders", JOB_LIMIT_S, () -> owner.equals(viewB.last().busyElsewhere()));
    ViewState waiting = viewB.last();
    waitUntil("A's render ends", JOB_LIMIT_S, () -> jobEnded(renderer, viewA, 0));
    assertJobDone(viewA);
    long ended = System.nanoTime();
    waitUntil("B offers Render", JOB_LIMIT_S, () -> viewB.last().renderEnabled());
    double offered = seconds(ended);
    ViewState free = viewB.last();

    Map<String, Object> metrics = new LinkedHashMap<String, Object>();
    metrics.put("ownerA", owner);
    metrics.put("statusB", waiting.statusLine());
    metrics.put("renderEnabledBWhileABusy", waiting.renderEnabled());
    metrics.put("renderOfferedToB_s", round3(offered));
    writeMetrics("RF-2-two-homes", metrics);

    assertEquals(busy, waiting.statusLine(), "B's status names A");
    assertFalse(waiting.renderEnabled(), "B cannot render while A does");
    assertNull(free.busyElsewhere(), "B no longer names A");
    assertEquals("", free.statusLine(), "B has nothing to say");
  }

  // ---- Review Focus 1 ----

  /** Closing GPU Photo while it renders stops the job; the renderer is idle and the next dialog renders. */
  @Test
  void reviewFocus1_closingWhileRenderingLeavesTheRendererIdle() throws Exception {
    startRenderer();
    RecordingView view = new RecordingView();
    GpuPhotoController controller = open(WinTestKit.readGolden(EXAMPLE7), view);
    onEdt(() -> {
      controller.render(WIDTH, HEIGHT, "standard", false);
      return null;
    });
    waitUntil("the first preview", JOB_LIMIT_S, () -> view.last().image() != null && view.last().stopEnabled());
    long renderingPid = pid(client);
    long closing = System.nanoTime();
    onEdt(() -> {
      controller.close();
      return null;
    });
    // The client kills a rendering job at its halt deadline (ClientTimings.stopHaltMs, from the packed config).
    double limit = ClientTimings.from(CONFIG).stopHaltMs((long) WIDTH * HEIGHT) / 1000.0 + STOP_SLACK_S;
    waitUntil("the renderer is idle", limit, () -> renderer.busyOwner() == null);
    double idle = seconds(closing);
    JobOutcome outcome = renderer.lastJob().outcome.get();

    RecordingView next = new RecordingView();
    GpuPhotoController again = open(WinTestKit.smallHome("next dialog"), next);
    double nextSeconds = renderToTheEnd(again, next, WIDTH, HEIGHT, "draft");

    Map<String, Object> metrics = new LinkedHashMap<String, Object>();
    metrics.put("idleAfterClose_s", round3(idle));
    metrics.put("limit_s", limit);
    metrics.put("outcome", outcome.toString());
    metrics.put("sameProcess", client.pid().isPresent() && client.pid().getAsLong() == renderingPid);
    metrics.put("nextRender_s", round3(nextSeconds));
    writeMetrics("RF-1-close", metrics);

    assertTrue(outcome.kind() == JobOutcome.Kind.DONE && outcome.done().stopped()
        || outcome.kind() == JobOutcome.Kind.STOP_TIMEOUT, "the job ended stopped: " + outcome);
  }

  // ---- helpers ----

  private void startRenderer() {
    client = WinTestKit.newClient();
    renderer = new SpyRenderer(client);
  }

  /**
   * GPU Photo… as it builds itself (the dialog, then its controller, which shows to it), not shown; the controller's
   * states also go to {@code view}. Opened, with Render offered.
   */
  private GpuPhotoDialog openDialog(Home home, RecordingView view) throws Exception {
    JobFolders jobs = new JobFolders(JOBS, (int) CONFIG.tunable("client.keepJobs"));
    GpuPhotoDialog dialog = onEdt(() -> {
      HomeController homeController = new HomeController(home, new DefaultUserPreferences(), new SwingViewFactory());
      GpuPhotoDialog built = new GpuPhotoDialog(null, home, homeController, CONFIG, WinTestKit.LABELS);
      GpuPhotoController controller = new GpuPhotoController(home, homeController.getVersion(), "wintest", renderer,
          WinTestKit.setup(renderer), SceneExporter::export, jobs, EventQueue::invokeLater, WinTestKit.WORKER,
          System::nanoTime, CONFIG, WinTestKit.LABELS, state -> {
            view.show(state);
            built.show(state);
          });
      built.attach(controller);
      controller.open();
      return built;
    });
    dialogs.add(dialog);
    controllers.add(dialog.controller());
    WinTestKit.hello(renderer);
    waitUntil("Render is offered", JOB_LIMIT_S, () -> view.last() != null && view.last().renderEnabled());
    return dialog;
  }

  /** A controller for {@code home}, opened, with Render offered. */
  private GpuPhotoController open(Home home, RecordingView view) throws Exception {
    GpuPhotoController controller = WinTestKit.openController(home, renderer, SceneExporter::export, JOBS, view);
    controllers.add(controller);
    WinTestKit.hello(renderer);
    waitUntil("Render is offered", JOB_LIMIT_S, () -> view.last() != null && view.last().renderEnabled());
    return controller;
  }

  /** Renders and waits for the job's end, which must be Done with no error; returns the seconds it took. */
  private double renderToTheEnd(GpuPhotoController controller, RecordingView view, int width, int height,
                                String preset) throws Exception {
    int jobsBefore = renderer.jobs.size();
    long clicked = System.nanoTime();
    onEdt(() -> {
      controller.render(width, height, preset, false);
      return null;
    });
    try {
      waitUntil("the render ends", JOB_LIMIT_S, () -> jobEnded(renderer, view, jobsBefore));
    } catch (AssertionError late) {
      throw new AssertionError(late.getMessage() + "; shown: " + view.last(), late);
    }
    assertJobDone(view);
    return seconds(clicked);
  }

  /** The mean of an image's red, green and blue, 0 to 255. */
  private static double meanGrey(BufferedImage image) {
    long sum = 0;
    for (int y = 0; y < image.getHeight(); y++) {
      for (int x = 0; x < image.getWidth(); x++) {
        int rgb = image.getRGB(x, y);
        sum += (rgb >> 16 & 0xFF) + (rgb >> 8 & 0xFF) + (rgb & 0xFF);
      }
    }
    return sum / (3.0 * image.getWidth() * image.getHeight());
  }

  /** A straight wall on the home's selected level (shown in 3D whatever the other levels show), or with no level. */
  private static Wall straightVisibleWall(Home home) {
    for (Wall wall : home.getWalls()) {
      if (wall.getArcExtent() == null && wall.getLevel() == home.getSelectedLevel()
          && (wall.getLevel() == null || wall.getLevel().isViewableAndVisible())) {
        return wall;
      }
    }
    throw new AssertionError("no straight wall on the selected level");
  }

  /** The X extent, metres, of the object {@code id}'s geometry in the job's package (POSITION min and max). */
  private static double[] extentX(Path job, String id) throws Exception {
    JsonNode render = JSON.readTree(job.resolve("scene.sh3d_render.json").toFile());
    JsonNode gltf = glbJson(job.resolve(render.get("gltf").get("uri").asText()));
    double min = Double.MAX_VALUE;
    double max = -Double.MAX_VALUE;
    for (JsonNode object : render.get("objects")) {
      if (!id.equals(object.get("id").asText())) {
        continue;
      }
      assertTrue(object.get("nodes").size() > 0, "wall " + id + " has nodes in the package");
      for (JsonNode node : object.get("nodes")) {
        JsonNode mesh = gltf.get("meshes").get(gltf.get("nodes").get(node.asInt()).get("mesh").asInt());
        for (JsonNode primitive : mesh.get("primitives")) {
          JsonNode accessor = gltf.get("accessors").get(primitive.get("attributes").get("POSITION").asInt());
          min = Math.min(min, accessor.get("min").get(0).asDouble());
          max = Math.max(max, accessor.get("max").get(0).asDouble());
        }
      }
      return new double[] {min, max};
    }
    throw new AssertionError("no object " + id + " in " + job);
  }
}
