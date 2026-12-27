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
import static sh3dgpu.WinTestKit.LABELS;
import static sh3dgpu.WinTestKit.OUT;
import static sh3dgpu.WinTestKit.STAGE;
import static sh3dgpu.WinTestKit.WIDTH;
import static sh3dgpu.WinTestKit.WORKER;
import static sh3dgpu.WinTestKit.assertGone;
import static sh3dgpu.WinTestKit.onEdt;
import static sh3dgpu.WinTestKit.round3;
import static sh3dgpu.WinTestKit.seconds;
import static sh3dgpu.WinTestKit.text;
import static sh3dgpu.WinTestKit.threshold;
import static sh3dgpu.WinTestKit.waitUntil;

import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.Home;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.awt.EventQueue;
import java.awt.image.BufferedImage;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.OptionalLong;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.TimeUnit;
import java.util.stream.Collectors;
import java.util.stream.Stream;
import javax.imageio.ImageIO;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import sh3dgpu.PanoramaTags;
import sh3dgpu.WinTestKit;
import sh3dgpu.WinTestKit.JobRecorder;
import sh3dgpu.WinTestKit.SpyRenderer;
import sh3dgpu.exporter.HomeSnapshot;
import sh3dgpu.exporter.SceneExporter;
import sh3dgpu.sidecar.JobFolders;
import sh3dgpu.sidecar.JobOutcome;
import sh3dgpu.sidecar.RendererClient;
import sh3dgpu.sidecar.RendererMessages.Done;

/**
 * P3-2's batch on the GPU (AC-38-1, AC-38-2): Example7 with four saved views set in code from its own camera, rendered
 * through {@link PointsOfViewController} with the real renderer client, exporter and {@link ImageSaver}, as
 * GPU photos at points of view renders them: Draft, 1024 x 768, PNG, into {@code sunroom.out/points-of-view/}. The
 * views: {@code A} and {@code B} (the Default lens, the home's camera's time, two directions), {@code C} (the Default
 * lens, three hours later) and {@code D} (Spherical, C's time).
 *
 * <p>Asserted: four files named as {@link ViewFiles} names them, each of the lens's size (D 2:1) and not black; D's
 * PNG carries the GPano tags and no other does; every job ran to its halt on the GPU, and its {@code done.sceneReused}
 * is false, true, false, true (B differs from A, and D from C, only in the camera and lens); B's and D's start to
 * first preview is within {@code checks.reRenderFirstPreviewMax_s}; the open home is as it was.
 *
 * <p>A view's start is when the controller first shows it ("View N of 4"), which for A is the click on Render; its
 * export time runs from there to the render message, its first preview to the first state that shows its samples and
 * an image of its own, its total to the next view's start (or the batch's end), the write of its image included. Load
 * and render are the renderer's own {@code done.times}. The figures are written to
 * {@code sunroom.out/points-of-view.json} before any assertion about them.
 */
@Tag("slow")
class PointsOfViewWinTest {
  private static final Path JOBS = STAGE.resolve("p3-2-points-of-view-jobs");
  private static final Path IMAGES = OUT.resolve("points-of-view");
  private static final Path FIGURES = OUT.resolve("points-of-view.json");
  private static final String PRESET = "draft";
  private static final List<String> VIEWS = Arrays.asList("A", "B", "C", "D");
  /** B looks this far to one side of A, radians. */
  private static final float TURN = (float) (Math.PI / 4);
  /** C's and D's time after A's: the home's camera stands at noon, so this is an afternoon sun. */
  private static final long LATER_MS = TimeUnit.HOURS.toMillis(3);
  /** Slack on TH-05 for the client's bookkeeping when the renderer is closed (as GpuPhotoWinTest). */
  private static final double STOP_SLACK_S = 1.0;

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

  @Test
  @Tag("AC-38-1")
  @Tag("AC-38-2")
  void AC_38_1_AC_38_2_fourViewsAreSavedAndTheSceneIsReusedWhereItIsTheSame() throws Exception {
    double reRenderMax = CONFIG.tunable("checks.reRenderFirstPreviewMax_s");
    Home home = WinTestKit.readGolden("example7");
    List<Camera> views = onEdt(() -> storeViews(home));
    List<String> files = ViewFiles.names(HomeSnapshot.displayName(home.getName()), VIEWS, "png");
    emptyImages();
    boolean modified = onEdt(home::isModified);
    String before = onEdt(() -> describe(home));
    Camera camera = onEdt(home::getCamera);
    // GPU Photo's Ceiling lights box starts from the home's setting, and so does the batch window's
    boolean ceilingLights = onEdt(() -> home.getEnvironment().getCeillingLightColor() > 0);

    Recorder view = new Recorder();
    JobFolders jobs = new JobFolders(JOBS, (int) CONFIG.tunable("client.keepJobs"));
    PointsOfViewController controller = onEdt(() -> {
      PointsOfViewController made = new PointsOfViewController(home, "7.6.1", "wintest", renderer,
          WinTestKit.setup(renderer), SceneExporter::export, jobs, EventQueue::invokeLater, WORKER, System::nanoTime,
          CONFIG, LABELS, (png, target, panorama) -> ImageSaver.saveFile(png, target, CONFIG, panorama), view);
      made.open();
      return made;
    });
    try {
      WinTestKit.hello(renderer);
      waitUntil("Render is offered", JOB_LIMIT_S, () -> view.last() != null && view.last().renderEnabled());
      int statesBefore = view.states.size();
      long clicked = System.nanoTime();
      onEdt(() -> {
        controller.render(new BatchSettings(views, WIDTH, HEIGHT, PRESET, 0, ceilingLights, 0, "png"), IMAGES);
        return null;
      });
      assertTrue(view.states.size() > statesBefore, "Render showed something");
      Throwable unended = null;
      try {
        waitUntil("the batch ends", VIEWS.size() * JOB_LIMIT_S, () -> !view.last().running());
      } catch (Exception | AssertionError failure) {
        unended = failure;   // thrown below, once the figures collected so far are written
      }
      BatchState end = view.last();

      List<Map<String, Object>> figures = new ArrayList<Map<String, Object>>();
      List<Double> firstPreviews = new ArrayList<Double>();
      for (int i = 0; i < VIEWS.size(); i++) {
        Map<String, Object> measured = new LinkedHashMap<String, Object>();
        figures.add(measured);
        String name = VIEWS.get(i);
        Camera stored = views.get(i);
        measured.put("name", name);
        measured.put("lens", stored.getLens().name());
        measured.put("time", stored.getTime());
        int shown = view.firstOf(statesBefore, i);
        Long started = shown < 0 ? null : view.nanos.get(shown);
        JobRecorder job = i < renderer.jobs.size() ? renderer.jobs.get(i) : null;
        Done done = job == null || !job.outcome.isDone() ? null : job.outcome.get().done();
        Double firstPreview = view.firstPreview(shown, i);
        firstPreviews.add(firstPreview);
        int next = i + 1 < VIEWS.size() ? view.firstOf(statesBefore, i + 1) : view.states.size() - 1;
        measured.put("export_s",
            started == null || job == null ? null : round3(seconds(started, job.sentNanos)));
        measured.put("load_s", done == null ? null : done.loadS());
        measured.put("firstPreview_s", firstPreview);
        measured.put("render_s", done == null ? null : done.renderS());
        measured.put("total_s",
            started == null || next < 0 ? null : round3(seconds(started, view.nanos.get(next))));
        measured.put("samples", done == null ? null : done.samples());
        measured.put("sceneReused", done == null ? null : done.sceneReused());
        measured.put("notes", done == null ? null : done.notes());
        Path file = IMAGES.resolve(files.get(i));
        BufferedImage image = Files.isRegularFile(file) ? ImageIO.read(file.toFile()) : null;
        measured.put("file", files.get(i));
        measured.put("size", image == null ? null : image.getWidth() + "x" + image.getHeight());
        measured.put("bytes", Files.isRegularFile(file) ? Files.size(file) : null);
        // information only: no source gives a floor for it
        measured.put("meanLuma", image == null ? null : round3(GoldenRenderWinTest.brightness(image)[1]));
      }
      Map<String, Object> report = new LinkedHashMap<String, Object>();
      report.put("scene", "example7");
      report.put("preset", PRESET);
      report.put("asked", WIDTH + "x" + HEIGHT);
      report.put("ceilingLights", ceilingLights);
      report.put("batch_s", round3(seconds(clicked, view.nanos.get(view.nanos.size() - 1))));
      report.put("statusLine", end.statusLine());
      report.put("message", end.message());
      report.put("views", figures);
      if (unended != null) {
        report.put("timedOut", true);
      }
      write(report);
      if (unended != null) {
        throw new AssertionError(unended.getMessage() + "; last status line: " + end.statusLine() + " / "
            + end.message(), unended);
      }

      assertFalse(end.error(), "no error: " + end.message());
      assertTrue(end.statusLine().startsWith(text("GPU_PHOTO.done", "")), "the batch ran to its end: "
          + end.statusLine() + " / " + end.message());
      assertEquals(VIEWS.size(), renderer.jobs.size(), "one job per view");
      assertNull(renderer.busyOwner(), "the renderer is released");
      List<String> sortedFiles = new ArrayList<String>(files);
      sortedFiles.sort(null);
      assertEquals(sortedFiles, saved(), "the folder holds the four images and nothing else");

      boolean[] reused = {false, true, false, true};
      for (int i = 0; i < VIEWS.size(); i++) {
        String name = "view " + VIEWS.get(i);
        JobRecorder job = renderer.jobs.get(i);
        JobOutcome outcome = job.outcome.get();
        assertEquals(JobOutcome.Kind.DONE, outcome.kind(), name + " ended with done: " + outcome);
        Done done = outcome.done();
        assertFalse(done.stopped(), name + " ran to its halt");
        assertEquals("gpu", done.device(), name + " rendered on the GPU: " + done.notes());
        assertTrue(done.samples() > 0, name + " took samples");
        assertEquals(reused[i], done.sceneReused(), "done.sceneReused of " + name + ": " + job.phases());

        Path file = IMAGES.resolve(files.get(i));
        BufferedImage image = ImageIO.read(file.toFile());
        assertNotNull(image, file + " is an image");
        boolean panorama = views.get(i).getLens() == Camera.Lens.SPHERICAL;
        // Ruling R1: the controller asks 1024 x 768 for every view and the exporter gives the lens its shape
        assertEquals(1024, image.getWidth(), name + ": the width");
        assertEquals(panorama ? 512 : 768, image.getHeight(), name + ": the height");
        assertTrue(GoldenRenderWinTest.brightness(image)[0] > 0, name + ": the image is not black");
        assertEquals(panorama ? ImageSaver.gpanoXmp(1024, 512) : null, PanoramaTags.xmp(file),
            name + ": the GPano tags, on a panorama only");
      }
      for (int i : new int[] {1, 3}) {
        Double firstPreview = firstPreviews.get(i);
        assertNotNull(firstPreview, "view " + VIEWS.get(i) + " showed a preview");
        assertTrue(firstPreview <= reRenderMax, "the start of view " + VIEWS.get(i) + " to its first preview took "
            + firstPreview + " s, the bar is " + reRenderMax + " s (checks.reRenderFirstPreviewMax_s, AC-38-2)");
      }

      assertEquals(modified, (boolean) onEdt(home::isModified), "the home's modified flag");
      assertTrue(camera == onEdt(home::getCamera), "the home's camera is the same object");
      List<Camera> storedAfter = onEdt(() -> new ArrayList<Camera>(home.getStoredCameras()));
      assertEquals(views.size(), storedAfter.size(), "the home's saved views");
      for (int i = 0; i < views.size(); i++) {
        assertTrue(views.get(i) == storedAfter.get(i), "saved view " + VIEWS.get(i) + " is the same object");
      }
      assertEquals(before, onEdt(() -> describe(home)), "the home's camera, saved views and photo size");
    } finally {
      onEdt(() -> {
        controller.close();
        return null;
      });
    }
  }

  /** Replaces the home's saved views with A to D, each a copy of its own camera. Event thread. */
  private static List<Camera> storeViews(Home home) {
    Camera own = home.getCamera();
    Camera a = named(own, "A");
    a.setLens(Camera.Lens.PINHOLE);
    Camera b = named(a, "B");
    b.setYaw(a.getYaw() + TURN);
    Camera c = named(a, "C");
    c.setTime(a.getTime() + LATER_MS);
    Camera d = named(c, "D");
    d.setLens(Camera.Lens.SPHERICAL);
    home.setStoredCameras(Arrays.asList(a, b, c, d));
    return new ArrayList<Camera>(home.getStoredCameras());
  }

  private static Camera named(Camera camera, String name) {
    Camera copy = camera.clone();
    copy.setName(name);
    return copy;
  }

  /** The home's camera, saved views and photo size as text, to see that nothing changed them. Event thread. */
  private static String describe(Home home) {
    StringBuilder text = new StringBuilder(describe(home.getCamera()));
    for (Camera camera : home.getStoredCameras()) {
      text.append('\n').append(describe(camera));
    }
    return text.append('\n').append(home.getEnvironment().getPhotoWidth()).append('x')
        .append(home.getEnvironment().getPhotoHeight()).append(' ')
        .append(home.getEnvironment().getPhotoAspectRatio()).toString();
  }

  private static String describe(Camera camera) {
    return camera.getName() + " " + camera.getX() + " " + camera.getY() + " " + camera.getZ() + " " + camera.getYaw()
        + " " + camera.getPitch() + " " + camera.getFieldOfView() + " " + camera.getTime() + " " + camera.getLens();
  }

  /** Leaves {@link #IMAGES} an existing folder with no file in it. */
  private static void emptyImages() throws IOException {
    Files.createDirectories(IMAGES);
    for (String name : saved()) {
      Files.delete(IMAGES.resolve(name));
    }
  }

  /** The names of the files in {@link #IMAGES}, sorted. */
  private static List<String> saved() throws IOException {
    try (Stream<Path> files = Files.list(IMAGES)) {
      return files.map(file -> file.getFileName().toString()).sorted().collect(Collectors.toList());
    }
  }

  private static void write(Map<String, Object> report) throws IOException {
    ObjectMapper json = new ObjectMapper();
    Files.write(FIGURES, json.writerWithDefaultPrettyPrinter().writeValueAsBytes(report));
    System.out.println("points of view: " + json.writeValueAsString(report));
  }

  /** Keeps every state the batch controller shows, with its time. */
  private static final class Recorder implements PointsOfViewView {
    final List<BatchState> states = new CopyOnWriteArrayList<BatchState>();
    final List<Long> nanos = new CopyOnWriteArrayList<Long>();

    @Override
    public void show(BatchState state) {
      nanos.add(System.nanoTime());
      states.add(state);
    }

    BatchState last() {
      return states.isEmpty() ? null : states.get(states.size() - 1);
    }

    /** The first state from {@code from} on that names view {@code index} (from 0); -1 if none does. */
    int firstOf(int from, int index) {
      for (int i = from; i < states.size(); i++) {
        if (states.get(i).statusLine().startsWith(prefix(index))) {
          return i;
        }
      }
      return -1;
    }

    /**
     * Seconds from the view's first state to the first of its states that shows its samples and an image other than
     * the one shown when it started (the previous view's stays until then); null if none does.
     */
    Double firstPreview(int started, int index) {
      if (started < 0) {
        return null;
      }
      BufferedImage previous = states.get(started).image();
      for (int i = started + 1; i < states.size() && states.get(i).statusLine().startsWith(prefix(index)); i++) {
        BatchState state = states.get(i);
        if (!state.samples().isEmpty() && state.image() != null && state.image() != previous) {
          return round3(seconds(nanos.get(started), nanos.get(i)));
        }
      }
      return null;
    }

    /** How view {@code index}'s status line starts: "View 2 of 4: B" and its separator, before the phase. */
    private static String prefix(int index) {
      return text("POINTS_OF_VIEW.view", String.valueOf(index + 1), String.valueOf(VIEWS.size()), VIEWS.get(index),
          "");
    }
  }
}
