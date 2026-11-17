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
import static sh3dgpu.WinTestKit.onEdt;
import static sh3dgpu.WinTestKit.round3;
import static sh3dgpu.WinTestKit.seconds;
import static sh3dgpu.WinTestKit.threshold;
import static sh3dgpu.WinTestKit.writeMetrics;

import com.eteks.sweethome3d.io.DefaultUserPreferences;
import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.CatalogPieceOfFurniture;
import com.eteks.sweethome3d.model.Compass;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.HomePieceOfFurniture;
import com.eteks.sweethome3d.model.ObserverCamera;
import com.eteks.sweethome3d.model.PieceOfFurniture;
import com.eteks.sweethome3d.model.Room;
import com.eteks.sweethome3d.model.Wall;
import com.eteks.sweethome3d.swing.HomeComponent3D;
import java.awt.image.BufferedImage;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Calendar;
import java.util.GregorianCalendar;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.OptionalLong;
import java.util.TimeZone;
import javax.imageio.ImageIO;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import sh3dgpu.EdgeAlignment;
import sh3dgpu.WinTestKit;
import sh3dgpu.WinTestKit.JobRecorder;
import sh3dgpu.exporter.ScenePackage;
import sh3dgpu.sidecar.JobOutcome;
import sh3dgpu.sidecar.RendererClient;
import sh3dgpu.sidecar.RendererMessages.Done;

/**
 * AC-05-2: the GPU image lines up with SH3D's 3D view, measured as docs/requirements/review.md proposes: pinhole
 * lens, the edge maps of the GPU image and of SH3D's off-screen 3D view at 1024 x 768, and the 95th percentile of
 * the distance from each edge pixel of the 3D view to the nearest edge pixel of the GPU image, at most TH-09
 * ({@link EdgeAlignment}; the edges are the strongest {@code alignment.edgeFraction} of each image's pixels, thinned
 * along the gradient so the GPU image's antialiased bands do not read a shift short, ruling R-T8a).
 *
 * <p>Plan ruling: the criterion is measured on a test home of flat, distinctly coloured walls and boxes (textures and
 * shadows make edges that have no counterpart in the 3D view); Example7 is measured the same way and logged, not
 * asserted. The 3D view is {@code HomeComponent3D.getOffScreenImage} with no shadow on the floor, as SH3D's own photo
 * at its lowest quality makes it (vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/swing/PhotoPanel.java:852-858,
 * on a clone of the home, PhotoPanel:797-798). The GPU image is the installed renderer's {@code final.png} at preset
 * {@code standard}, through a renderer client of the test's own.
 *
 * <p>Outputs, written before the assertion: {@code sunroom.out/alignment/<home>-3d-view.png}, {@code -gpu.png},
 * {@code -overlay.png} (the 3D view's edges in red over the GPU image) and {@code -edges.png} (the 3D view's edges
 * red, the GPU image's green, both yellow); the distances in {@code sunroom.out/m3/AC-05-2-<home>.json}.
 */
class AlignmentWinTest {
  private static final Path EXPORTS = STAGE.resolve("m4-alignment");
  private static final Path IMAGES = OUT.resolve("alignment");
  private static final String OWNER = "AlignmentWinTest";
  private static final String PRESET = "standard";
  private static final double P95 = 95;
  private static final double[] LOGGED_PERCENTILES = {50, 90, 95, 99, 100};
  private static final int RED = 0xFF0000;
  private static final int GREEN = 0x00FF00;
  private static final int YELLOW = 0xFFFF00;
  /** Slack on TH-05 for close(): bye, the renderer's exit and the client's bookkeeping (as RendererClientWinTest). */
  private static final double CLOSE_SLACK_S = 1.0;

  // ---- the test home, centimetres ----

  private static final float ROOM_WIDTH = 400;
  private static final float ROOM_DEPTH = 500;
  private static final float WALL_THICKNESS = 10;
  private static final float WALL_HEIGHT = 250;
  /** The walls from (0, 0) clockwise in the plan: far (seen face on), right, near (behind the camera), left. */
  private static final int[] WALL_COLOURS = {0x1C2850, 0xB0E8F8, 0x808080, 0xF8F0B0};
  private static final int FLOOR_COLOUR = 0x908878;
  /** Each box: x, y (its centre), width, depth, height, colour. */
  private static final int[][] BOXES = {
      {110, 170, 80, 80, 80, 0xC03838},
      {290, 120, 60, 60, 150, 0x8030C0},
      {240, 190, 100, 50, 45, 0x103040}};
  /** The visitor near the middle of the near wall, eyes at 170 cm, looking at the far wall a little to the right. */
  private static final float CAMERA_X = 200;
  private static final float CAMERA_Y = 470;
  private static final float CAMERA_Z = 170;
  private static final float CAMERA_YAW = (float) (Math.PI + 0.1);
  private static final float CAMERA_PITCH = (float) (Math.PI / 16);
  private static final float CAMERA_FIELD_OF_VIEW = (float) Math.toRadians(63);
  /**
   * The compass: on the Tropic of Cancer at longitude 0, in UTC, so that at 12:00 on 21 June the sun stands nearly
   * overhead and shadows are a few centimetres long.
   */
  private static final double LATITUDE_DEG = 23.44;
  private static final String TIME_ZONE = "UTC";

  private RendererClient client;

  @AfterAll
  static void deleteTheExports() {
    WinTestKit.deleteQuietly(EXPORTS);
  }

  @AfterEach
  void closeTheRenderer() throws Exception {
    if (client != null) {
      OptionalLong running = client.pid();
      client.close();
      if (running.isPresent()) {
        assertGone(running.getAsLong(), threshold("TH-05") + CLOSE_SLACK_S);
      }
    }
  }

  // ---- AC-05-2 ----

  @Test
  @Tag("AC-05-2")
  void AC_05_2_gpuEdgesLieWithinTH09OfThe3DView() throws Exception {
    Map<String, Object> metrics = measure(testHome(), "test-home");

    double p95 = (Double) metrics.get("p95_px");
    assertTrue(p95 <= threshold("TH-09"), "95th-percentile edge distance " + p95 + " px, TH-09 is "
        + threshold("TH-09") + " px; see " + IMAGES.resolve("test-home-overlay.png"));
  }

  /** Example7 with its own camera, made a pinhole: measured and logged, not asserted (plan ruling). */
  @Test
  void example7IsMeasuredAndLogged() throws Exception {
    Home home = WinTestKit.readGolden("example7");
    onEdt(() -> {
      home.getCamera().setLens(Camera.Lens.PINHOLE);
      return null;
    });
    measure(home, "example7");
  }

  // ---- the measurement ----

  /**
   * Renders {@code home} both ways, writes the images, and writes and returns the distances from the 3D view's edges
   * to the GPU image's.
   */
  private Map<String, Object> measure(Home home, String name) throws Exception {
    client = WinTestKit.newClient();
    WinTestKit.hello(client);
    WinTestKit.deleteQuietly(EXPORTS.resolve(name));
    ScenePackage exported = WinTestKit.export(home, EXPORTS.resolve(name), WIDTH, HEIGHT, PRESET);
    JobRecorder job = WinTestKit.render(client, WinTestKit.request(exported, PRESET), OWNER);

    Home clone = onEdt(home::clone);
    long started = System.nanoTime();
    BufferedImage view3d = new HomeComponent3D(clone, new DefaultUserPreferences(), false)
        .getOffScreenImage(WIDTH, HEIGHT);
    double view3dSeconds = seconds(started);
    assertNotNull(view3d, "SH3D's off-screen 3D view");

    JobOutcome outcome = job.awaitFinished(JOB_LIMIT_S);
    assertEquals(JobOutcome.Kind.DONE, outcome.kind(), outcome.toString());
    Done done = outcome.done();
    assertFalse(done.stopped(), outcome.toString());
    BufferedImage gpu = ImageIO.read(done.png().toFile());
    assertNotNull(gpu, "final.png is an image");

    Files.createDirectories(IMAGES);
    ImageIO.write(view3d, "png", IMAGES.resolve(name + "-3d-view.png").toFile());
    ImageIO.write(gpu, "png", IMAGES.resolve(name + "-gpu.png").toFile());
    assertEquals(WIDTH, view3d.getWidth(), "the 3D view's width");
    assertEquals(HEIGHT, view3d.getHeight(), "the 3D view's height");
    assertEquals(WIDTH, gpu.getWidth(), "the GPU image's width");
    assertEquals(HEIGHT, gpu.getHeight(), "the GPU image's height");

    double fraction = CONFIG.tunable("alignment.edgeFraction");
    boolean[] viewEdges = EdgeAlignment.edges(view3d, fraction);
    boolean[] gpuEdges = EdgeAlignment.edges(gpu, fraction);
    ImageIO.write(overlay(gpu, viewEdges), "png", IMAGES.resolve(name + "-overlay.png").toFile());
    ImageIO.write(edgeMaps(viewEdges, gpuEdges), "png", IMAGES.resolve(name + "-edges.png").toFile());

    Map<String, Object> metrics = new LinkedHashMap<String, Object>();
    metrics.put("home", name);
    metrics.put("size", WIDTH + "x" + HEIGHT);
    metrics.put("preset", PRESET);
    metrics.put("edgeFraction", fraction);
    metrics.put("TH-09_px", threshold("TH-09"));
    for (double percentile : LOGGED_PERCENTILES) {
      metrics.put("p" + (int) percentile + "_px",
          round3(EdgeAlignment.percentileDistance(viewEdges, gpuEdges, WIDTH, HEIGHT, percentile)));
    }
    metrics.put("reverseP95_px", round3(EdgeAlignment.percentileDistance(gpuEdges, viewEdges, WIDTH, HEIGHT, P95)));
    metrics.put("edgePixels3dView", count(viewEdges));
    metrics.put("edgePixelsGpu", count(gpuEdges));
    metrics.put("device", done.device());
    metrics.put("samples", done.samples());
    metrics.put("render_s", done.renderS());
    metrics.put("view3d_s", round3(view3dSeconds));
    metrics.put("camera", onEdt(() -> describe(home.getCamera())));
    writeMetrics("AC-05-2-" + name, metrics);
    return metrics;
  }

  /** The GPU image with the 3D view's edge pixels painted red. */
  private static BufferedImage overlay(BufferedImage gpu, boolean[] viewEdges) {
    BufferedImage image = new BufferedImage(WIDTH, HEIGHT, BufferedImage.TYPE_INT_RGB);
    for (int y = 0; y < HEIGHT; y++) {
      for (int x = 0; x < WIDTH; x++) {
        image.setRGB(x, y, viewEdges[y * WIDTH + x] ? RED : gpu.getRGB(x, y));
      }
    }
    return image;
  }

  /** Both edge maps on black: the 3D view's red, the GPU image's green, pixels in both yellow. */
  private static BufferedImage edgeMaps(boolean[] viewEdges, boolean[] gpuEdges) {
    BufferedImage image = new BufferedImage(WIDTH, HEIGHT, BufferedImage.TYPE_INT_RGB);
    for (int y = 0; y < HEIGHT; y++) {
      for (int x = 0; x < WIDTH; x++) {
        int i = y * WIDTH + x;
        image.setRGB(x, y, viewEdges[i] && gpuEdges[i] ? YELLOW : viewEdges[i] ? RED : gpuEdges[i] ? GREEN : 0);
      }
    }
    return image;
  }

  private static int count(boolean[] pixels) {
    int count = 0;
    for (boolean pixel : pixels) {
      count += pixel ? 1 : 0;
    }
    return count;
  }

  private static String describe(Camera camera) {
    return String.format("%s %s x %.1f y %.1f z %.1f yaw %.4f pitch %.4f fov %.4f", camera.getClass().getSimpleName(),
        camera.getLens(), camera.getX(), camera.getY(), camera.getZ(), camera.getYaw(), camera.getPitch(),
        camera.getFieldOfView());
  }

  // ---- the test home ----

  /**
   * Four joined walls 250 cm high around a 400 x 500 cm floor with no ceiling, three boxes, each surface a flat colour
   * of its own, seen by the virtual visitor through a pinhole lens from a fixed place, at 12:00 on 21 June.
   */
  private static Home testHome() throws Exception {
    return onEdt(() -> {
      Home home = new Home();
      float[][] corners = {{0, 0}, {ROOM_WIDTH, 0}, {ROOM_WIDTH, ROOM_DEPTH}, {0, ROOM_DEPTH}};
      Wall[] walls = new Wall[corners.length];
      for (int i = 0; i < walls.length; i++) {
        float[] start = corners[i];
        float[] end = corners[(i + 1) % corners.length];
        walls[i] = new Wall(start[0], start[1], end[0], end[1], WALL_THICKNESS, WALL_HEIGHT);
        walls[i].setLeftSideColor(WALL_COLOURS[i]);
        walls[i].setRightSideColor(WALL_COLOURS[i]);
        home.addWall(walls[i]);
      }
      for (int i = 0; i < walls.length; i++) {
        Wall next = walls[(i + 1) % walls.length];
        walls[i].setWallAtEnd(next);
        next.setWallAtStart(walls[i]);
      }
      Room floor = new Room(corners);
      floor.setFloorColor(FLOOR_COLOUR);
      floor.setCeilingVisible(false);
      home.addRoom(floor);
      for (int[] box : BOXES) {
        HomePieceOfFurniture piece = new HomePieceOfFurniture(new CatalogPieceOfFurniture(null, "box", null, null,
            WinTestKit.model("box.obj"), box[2], box[3], box[4], 0, true, PieceOfFurniture.IDENTITY_ROTATION, null,
            true, null, null));
        piece.setX(box[0]);
        piece.setY(box[1]);
        piece.setColor(box[5]);
        home.addPieceOfFurniture(piece);
      }

      Compass compass = home.getCompass();
      compass.setLatitude((float) Math.toRadians(LATITUDE_DEG));
      compass.setLongitude(0);
      compass.setTimeZone(TIME_ZONE);
      ObserverCamera camera = home.getObserverCamera();
      camera.setX(CAMERA_X);
      camera.setY(CAMERA_Y);
      camera.setZ(CAMERA_Z);
      camera.setYaw(CAMERA_YAW);
      camera.setPitch(CAMERA_PITCH);
      camera.setFieldOfView(CAMERA_FIELD_OF_VIEW);
      camera.setLens(Camera.Lens.PINHOLE);
      camera.setTime(noonOn21June());
      home.setCamera(camera);
      return home;
    });
  }

  /**
   * 12:00 on 21 June 2026 as {@code Camera.getTime()} holds it: milliseconds that read, in UTC, as the wall clock of
   * the compass's time zone (sh3dgpu.exporter.SunSky).
   */
  private static long noonOn21June() {
    Calendar calendar = new GregorianCalendar(TimeZone.getTimeZone("UTC"));
    calendar.clear();
    calendar.set(2026, Calendar.JUNE, 21, 12, 0, 0);
    return calendar.getTimeInMillis();
  }
}
