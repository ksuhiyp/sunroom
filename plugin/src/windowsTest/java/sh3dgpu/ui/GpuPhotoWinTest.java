// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static sh3dgpu.WinTestKit.CONFIG;
import static sh3dgpu.WinTestKit.HEIGHT;
import static sh3dgpu.WinTestKit.JOB_LIMIT_S;
import static sh3dgpu.WinTestKit.STAGE;
import static sh3dgpu.WinTestKit.WIDTH;
import static sh3dgpu.WinTestKit.alive;
import static sh3dgpu.WinTestKit.assertGone;
import static sh3dgpu.WinTestKit.glbJson;
import static sh3dgpu.WinTestKit.onEdt;
import static sh3dgpu.WinTestKit.pid;
import static sh3dgpu.WinTestKit.round3;
import static sh3dgpu.WinTestKit.seconds;
import static sh3dgpu.WinTestKit.text;
import static sh3dgpu.WinTestKit.threshold;
import static sh3dgpu.WinTestKit.waitUntil;
import static sh3dgpu.WinTestKit.writeMetrics;

import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.Wall;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.awt.image.BufferedImage;
import java.nio.file.Path;
import java.text.MessageFormat;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.OptionalLong;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import sh3dgpu.WinTestKit;
import sh3dgpu.WinTestKit.RecordingView;
import sh3dgpu.WinTestKit.SpyRenderer;
import sh3dgpu.exporter.SceneExporter;
import sh3dgpu.sidecar.JobOutcome;
import sh3dgpu.sidecar.RendererClient;
import sh3dgpu.sidecar.RendererMessages.Device;
import sh3dgpu.sidecar.RendererMessages.Hello;

/**
 * GPU Photo's controller with the real renderer client and the real exporter, in SH3D's own Java on Windows
 * (milestone M3: AC-04-1, AC-05-1, AC-05-3, AC-09-1; Review Focus 1 and 2). Wired as GPU Photo… wires it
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
  private final List<Long> pids = new ArrayList<Long>();

  @AfterAll
  static void deleteTheJobs() {
    WinTestKit.deleteQuietly(JOBS);
  }

  @AfterEach
  void closeEverything() throws Exception {
    onEdt(() -> {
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
      controller.render(WIDTH, HEIGHT, "draft");
      wall.setXStart(xStart + WALL_MOVE_CM);   // the same event: the export has not started yet
      wall.setXEnd(xEnd + WALL_MOVE_CM);
      return null;
    });
    double slowestEdt = 0;
    long limit = System.nanoTime() + JOB_LIMIT_S * 1_000_000_000L;
    while (!jobEnded(view, jobsBefore)) {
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
      controller.render(WIDTH, HEIGHT, "standard");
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

    Map<String, Object> metrics = new LinkedHashMap<String, Object>();
    metrics.put("crashShown_s", round3(took));
    metrics.put("TH-06", threshold("TH-06"));
    metrics.put("outcome", renderer.lastJob().outcome.getNow(null) + "");
    metrics.put("message", shown.message());
    metrics.put("homeModifiedBefore", modified);
    metrics.put("homeModifiedAfter", onEdt(home::isModified));
    writeMetrics("AC-09-1-controller", metrics);

    assertEquals(JobOutcome.Kind.CRASHED, renderer.lastJob().outcome.get().kind());
    assertTrue(took <= threshold("TH-06"), "crash shown " + took + " s after taskkill started, TH-06 is "
        + threshold("TH-06") + " s");
    assertTrue(shown.error(), "shown as a failure");
    assertTrue(shown.renderEnabled(), "Render is offered again");
    assertEquals(modified, (boolean) onEdt(home::isModified), "the home is unchanged");
    assertFalse(alive(killedPid), "the killed renderer is gone");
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
      a.render(WIDTH, HEIGHT, "draft");
      return null;
    });
    waitUntil("A's job holds the renderer", JOB_LIMIT_S, () -> !renderer.jobs.isEmpty());
    String owner = renderer.lastJob().owner;
    String busy = text("GPU_PHOTO.busyElsewhere", owner);
    waitUntil("B shows that A renders", JOB_LIMIT_S, () -> owner.equals(viewB.last().busyElsewhere()));
    ViewState waiting = viewB.last();
    waitUntil("A's render ends", JOB_LIMIT_S, () -> jobEnded(viewA, 0));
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
      controller.render(WIDTH, HEIGHT, "standard");
      return null;
    });
    waitUntil("the first preview", JOB_LIMIT_S, () -> view.last().image() != null && view.last().stopEnabled());
    long renderingPid = pid(client);
    long closing = System.nanoTime();
    onEdt(() -> {
      controller.close();
      return null;
    });
    double limit = threshold("TH-05") + STOP_SLACK_S;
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
      controller.render(width, height, preset);
      return null;
    });
    try {
      waitUntil("the render ends", JOB_LIMIT_S, () -> jobEnded(view, jobsBefore));
    } catch (AssertionError late) {
      throw new AssertionError(late.getMessage() + "; shown: " + view.last(), late);
    }
    assertJobDone(view);
    return seconds(clicked);
  }

  /** A job started after {@code jobsBefore} has ended and the view shows Render offered again. */
  private boolean jobEnded(RecordingView view, int jobsBefore) {
    if (renderer.jobs.size() <= jobsBefore || !renderer.lastJob().outcome.isDone()) {
      return false;
    }
    ViewState state = view.last();
    return state.renderEnabled() && !state.stopEnabled();
  }

  private static void assertJobDone(RecordingView view) {
    ViewState state = view.last();
    String done = MessageFormat.format(WinTestKit.LABELS.getString("GPU_PHOTO.done"), "");
    assertTrue(state.statusLine().startsWith(done), "the job ran to its end: " + state);
    assertFalse(state.error(), "no error: " + state.message());
    assertNotNull(state.image(), "the final image is shown");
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
