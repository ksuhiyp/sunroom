// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static sh3dgpu.WinTestKit.HEIGHT;
import static sh3dgpu.WinTestKit.JOB_LIMIT_S;
import static sh3dgpu.WinTestKit.OUT;
import static sh3dgpu.WinTestKit.STAGE;
import static sh3dgpu.WinTestKit.WIDTH;
import static sh3dgpu.WinTestKit.assertGone;
import static sh3dgpu.WinTestKit.onEdt;
import static sh3dgpu.WinTestKit.round3;
import static sh3dgpu.WinTestKit.threshold;
import static sh3dgpu.WinTestKit.writeMetrics;

import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.CatalogPieceOfFurniture;
import com.eteks.sweethome3d.model.Compass;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.HomePieceOfFurniture;
import com.eteks.sweethome3d.model.PieceOfFurniture;
import com.fasterxml.jackson.databind.JsonNode;
import java.awt.image.BufferedImage;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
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
import sh3dgpu.WinTestKit;
import sh3dgpu.WinTestKit.JobRecorder;
import sh3dgpu.exporter.PackageCheck;
import sh3dgpu.exporter.ScenePackage;
import sh3dgpu.sidecar.JobOutcome;
import sh3dgpu.sidecar.RendererClient;
import sh3dgpu.sidecar.RendererMessages.Done;

/**
 * AC-12-1: a pole's sun shadow points away from the sun, within TH-10. The home is ground only (SH3D's ground, no room
 * and no wall) and a 10 x 10 x 200 cm box at the origin, under the compass of Amman (latitude 31.95, longitude 35.93,
 * north turned 30 degrees) at 13:30 UTC on 21 June 2026 (the sun about 38 degrees high, in the west), seen by the top
 * camera straight down (pitch pi/2) 8 m above the box, so the ground is a plane square to the optical axis and the
 * image is the ground turned and scaled, with the pole's base at the middle of the image.
 *
 * <p>The GPU image is the installed renderer's {@code final.png} at preset {@code standard}. The shadow is the ground
 * pixels darker than half the image's median luma (Rec. 709 luminance of the sRGB-decoded values, not of the encoded
 * ones: the sky-lit shadow is about a third of the sun-lit ground in light but 0.5 to 0.6 of it in encoded value; the
 * shadow is under 1 % of the image, so the median is the ground's), taken as the largest 8-connected region of them;
 * its direction is the principal axis of those pixels, turned to point away from the pole's base. The image's axes
 * become the contract frame C (metres, Z up, right-handed) with the camera's {@code right = forward x up}, read, like
 * the sun, from the exported {@code scene.sh3d_render.json}. The expected direction is the horizontal part of
 * {@code -sun.direction} (the unit vector from the scene to the sun), which is also checked against the compass: the
 * sun's azimuth plus the north direction, clockwise from the plan's up, which is {@code (sin t, cos t)} in C
 * (docs/scene-contract.md section 7).
 *
 * <p>Outputs, written before the assertion: {@code sunroom.out/sun-shadow/shadow-gpu.png} and {@code shadow-mask.png}
 * (the shadow pixels red over the image, the measured axis from the base in green, the expected one in yellow); both
 * angles and the sun's in {@code sunroom.out/m3/AC-12-1-sun-shadow.json}.
 */
class SunShadowWinTest {
  private static final Path EXPORTS = STAGE.resolve("m4-sun-shadow");
  private static final Path IMAGES = OUT.resolve("sun-shadow");
  private static final String OWNER = "SunShadowWinTest";
  private static final String PRESET = "standard";
  private static final int GREEN = 0x00FF00;
  private static final int YELLOW = 0xFFFF00;
  private static final int RED = 0xFF0000;
  /** Slack on TH-05 for close(): bye, the renderer's exit and the client's bookkeeping (as AlignmentWinTest). */
  private static final double CLOSE_SLACK_S = 1.0;

  // ---- the test home, centimetres ----

  private static final float POLE_SIDE = 10;
  private static final float POLE_HEIGHT = 200;
  private static final int POLE_COLOUR = 0xE0E0E0;
  private static final float CAMERA_HEIGHT = 800;
  private static final float CAMERA_YAW = 4.4f;   // a turn, so the shadow is not along an axis of the image
  private static final float CAMERA_FIELD_OF_VIEW = (float) Math.toRadians(63);
  private static final double LATITUDE_DEG = 31.95;
  private static final double LONGITUDE_DEG = 35.93;
  private static final double NORTH_DEG = 30;
  private static final String TIME_ZONE = "UTC";
  /** The scene asks for a sun 30 to 50 degrees high: shadows 1.2 to 1.7 times the pole, in view from 8 m. */
  private static final double MIN_ELEVATION_DEG = 30;
  private static final double MAX_ELEVATION_DEG = 50;
  /** Rec. 709 luminance weights of linear red, green and blue. */
  private static final double LUMA_R = 0.2126;
  private static final double LUMA_G = 0.7152;
  private static final double LUMA_B = 0.0722;
  /** The shadow is a line, not a blob: its principal axis is this many times longer than the other. */
  private static final double MIN_ELONGATION = 5;
  /** The compass's own direction and the exported one are both floats of one formula: they agree to far below this. */
  private static final double COMPASS_AGREEMENT_DEG = 0.01;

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

  // ---- AC-12-1 ----

  @Test
  @Tag("AC-12-1")
  void AC_12_1_theShadowPointsAwayFromTheSunWithinTH10() throws Exception {
    client = WinTestKit.newClient();
    WinTestKit.hello(client);
    WinTestKit.deleteQuietly(EXPORTS.resolve("pole"));
    ScenePackage exported = WinTestKit.export(poleHome(), EXPORTS.resolve("pole"), WIDTH, HEIGHT, PRESET);
    JsonNode json = PackageCheck.readJson(exported.json().getParent());

    JsonNode sun = json.get("environment").get("sun");
    double elevation = sun.get("elevation_deg").asDouble();
    assertTrue(elevation >= MIN_ELEVATION_DEG && elevation <= MAX_ELEVATION_DEG,
        "the test scene wants a sun " + MIN_ELEVATION_DEG + " to " + MAX_ELEVATION_DEG + " degrees high, it is "
            + elevation);
    double[] toSun = vector(sun.get("direction"));
    double expected = Math.toDegrees(Math.atan2(-toSun[1], -toSun[0]));   // the shadow, away from the sun
    double theta = Math.toRadians(sun.get("azimuth_deg").asDouble()
        + json.get("environment").get("compass").get("northDirection_deg").asDouble());
    double fromCompass = Math.toDegrees(Math.atan2(-Math.cos(theta), -Math.sin(theta)));
    assertEquals(0, angleBetween(expected, fromCompass), COMPASS_AGREEMENT_DEG,
        "the exported sun.direction, " + expected + ", against the compass's azimuth and north, " + fromCompass);

    JsonNode camera = json.get("camera");
    double[] forward = vector(camera.get("forward"));
    double[] up = vector(camera.get("up"));
    assertTrue(forward[2] < -0.9999, "the camera looks straight down: forward " + Arrays.toString(forward));
    double[] right = cross(forward, up);

    JobRecorder job = WinTestKit.render(client, WinTestKit.request(exported, PRESET), OWNER);
    JobOutcome outcome = job.awaitFinished(JOB_LIMIT_S);
    assertEquals(JobOutcome.Kind.DONE, outcome.kind(), outcome.toString());
    Done done = outcome.done();
    assertFalse(done.stopped(), outcome.toString());
    BufferedImage gpu = ImageIO.read(done.png().toFile());
    assertNotNull(gpu, "final.png is an image");
    assertEquals(WIDTH, gpu.getWidth(), "the GPU image's width");
    assertEquals(HEIGHT, gpu.getHeight(), "the GPU image's height");

    Shadow shadow = Shadow.find(gpu);
    double[] along = {shadow.axisX, shadow.axisY};   // image axes: x right, y down
    double[] inC = {along[0] * right[0] - along[1] * up[0], along[0] * right[1] - along[1] * up[1]};
    double measured = Math.toDegrees(Math.atan2(inC[1], inC[0]));
    double difference = angleBetween(measured, expected);

    Files.createDirectories(IMAGES);
    ImageIO.write(gpu, "png", IMAGES.resolve("shadow-gpu.png").toFile());
    ImageIO.write(marked(gpu, shadow, right, up, expected), "png", IMAGES.resolve("shadow-mask.png").toFile());
    Map<String, Object> metrics = new LinkedHashMap<String, Object>();
    metrics.put("size", WIDTH + "x" + HEIGHT);
    metrics.put("preset", PRESET);
    metrics.put("TH-10_deg", threshold("TH-10"));
    metrics.put("sunElevation_deg", round3(elevation));
    metrics.put("sunAzimuth_deg", round3(sun.get("azimuth_deg").asDouble()));
    metrics.put("northDirection_deg", round3(json.get("environment").get("compass").get("northDirection_deg")
        .asDouble()));
    metrics.put("expectedShadowAngle_deg", round3(expected));
    metrics.put("compassShadowAngle_deg", round3(fromCompass));
    metrics.put("measuredShadowAngle_deg", round3(measured));
    metrics.put("difference_deg", round3(difference));
    metrics.put("angleFrame", "C: degrees counter-clockwise from +X, seen from above (+Z)");
    metrics.put("groundMedianLinearLuma", round3(shadow.median));
    metrics.put("shadowPixels", shadow.pixels);
    metrics.put("darkPixels", shadow.dark);
    metrics.put("elongation", round3(shadow.elongation));
    metrics.put("device", done.device());
    metrics.put("samples", done.samples());
    metrics.put("render_s", done.renderS());
    writeMetrics("AC-12-1-sun-shadow", metrics);

    assertTrue(shadow.elongation >= MIN_ELONGATION, "the shadow is a line (elongation " + shadow.elongation
        + "); see " + IMAGES.resolve("shadow-mask.png"));
    assertTrue(difference <= threshold("TH-10"), "the shadow points " + round3(measured)
        + " degrees, away from the sun " + round3(expected) + ": " + round3(difference) + " degrees apart, TH-10 is "
        + threshold("TH-10") + "; see " + IMAGES.resolve("shadow-mask.png"));
  }

  // ---- the shadow ----

  /** The shadow of an image: its pixels, and the direction of their principal axis, away from the image's middle. */
  private static final class Shadow {
    final boolean[] mask;
    final int pixels;
    final int dark;
    final double median;
    final double axisX;
    final double axisY;
    final double elongation;

    private Shadow(boolean[] mask, int pixels, int dark, double median, double axisX, double axisY, double elongation) {
      this.mask = mask;
      this.pixels = pixels;
      this.dark = dark;
      this.median = median;
      this.axisX = axisX;
      this.axisY = axisY;
      this.elongation = elongation;
    }

    /**
     * The shadow of {@code image}: the pixels whose linear luma is below half the image's median, the largest
     * 8-connected region of them, and the unit vector along its principal axis (the eigenvector of the larger
     * eigenvalue of the pixels' covariance, image axes, x right, y down) pointing from the image's middle, where the
     * pole's base is, towards the region.
     */
    static Shadow find(BufferedImage image) {
      int width = image.getWidth();
      int height = image.getHeight();
      int[] rgb = image.getRGB(0, 0, width, height, null, 0, width);
      double[] linear = new double[256];   // the sRGB decode (IEC 61966-2-1) of each 8-bit level
      for (int level = 0; level < linear.length; level++) {
        double encoded = level / 255.0;
        linear[level] = encoded <= 0.04045 ? encoded / 12.92 : Math.pow((encoded + 0.055) / 1.055, 2.4);
      }
      double[] luma = new double[rgb.length];
      for (int i = 0; i < rgb.length; i++) {
        luma[i] = LUMA_R * linear[(rgb[i] >> 16) & 0xFF] + LUMA_G * linear[(rgb[i] >> 8) & 0xFF]
            + LUMA_B * linear[rgb[i] & 0xFF];
      }
      double[] sorted = luma.clone();
      Arrays.sort(sorted);
      double median = sorted[sorted.length / 2];
      boolean[] dark = new boolean[luma.length];
      int darkCount = 0;
      for (int i = 0; i < luma.length; i++) {
        dark[i] = luma[i] < median / 2;
        darkCount += dark[i] ? 1 : 0;
      }
      boolean[] mask = largestRegion(dark, width, height);

      double count = 0;
      double sumX = 0;
      double sumY = 0;
      for (int i = 0; i < mask.length; i++) {
        if (mask[i]) {
          count++;
          sumX += i % width;
          sumY += i / width;
        }
      }
      if (count == 0) {
        throw new AssertionError("no pixel of the image is darker than half its median luma: there is no shadow");
      }
      double meanX = sumX / count;
      double meanY = sumY / count;
      double sxx = 0;
      double syy = 0;
      double sxy = 0;
      for (int i = 0; i < mask.length; i++) {
        if (mask[i]) {
          double dx = i % width - meanX;
          double dy = i / width - meanY;
          sxx += dx * dx;
          syy += dy * dy;
          sxy += dx * dy;
        }
      }
      sxx /= count;
      syy /= count;
      sxy /= count;
      double angle = 0.5 * Math.atan2(2 * sxy, sxx - syy);
      double axisX = Math.cos(angle);
      double axisY = Math.sin(angle);
      double middleX = (width - 1) / 2.0;
      double middleY = (height - 1) / 2.0;
      if ((meanX - middleX) * axisX + (meanY - middleY) * axisY < 0) {
        axisX = -axisX;
        axisY = -axisY;
      }
      double spread = Math.sqrt((sxx - syy) * (sxx - syy) / 4 + sxy * sxy);
      double longer = (sxx + syy) / 2 + spread;
      double shorter = (sxx + syy) / 2 - spread;
      double elongation = shorter > 0 ? Math.sqrt(longer / shorter) : Double.POSITIVE_INFINITY;
      return new Shadow(mask, (int) count, darkCount, median, axisX, axisY, elongation);
    }

    /** The largest 8-connected region of the set flags of {@code flags} (row by row), as flags. */
    private static boolean[] largestRegion(boolean[] flags, int width, int height) {
      int[] label = new int[flags.length];
      int[] stack = new int[flags.length];
      int best = 0;
      int bestSize = 0;
      int next = 0;
      for (int start = 0; start < flags.length; start++) {
        if (!flags[start] || label[start] != 0) {
          continue;
        }
        next++;
        int size = 0;
        int top = 0;
        stack[top++] = start;
        label[start] = next;
        while (top > 0) {
          int i = stack[--top];
          size++;
          int x = i % width;
          int y = i / width;
          for (int dy = -1; dy <= 1; dy++) {
            for (int dx = -1; dx <= 1; dx++) {
              int nx = x + dx;
              int ny = y + dy;
              if (nx >= 0 && nx < width && ny >= 0 && ny < height) {
                int n = ny * width + nx;
                if (flags[n] && label[n] == 0) {
                  label[n] = next;
                  stack[top++] = n;
                }
              }
            }
          }
        }
        if (size > bestSize) {
          best = next;
          bestSize = size;
        }
      }
      boolean[] region = new boolean[flags.length];
      for (int i = 0; i < flags.length; i++) {
        region[i] = best != 0 && label[i] == best;
      }
      return region;
    }
  }

  /**
   * The image with the shadow's pixels painted red, the measured axis drawn from the middle of the image in green and
   * the expected direction (an angle in C) in yellow.
   */
  private static BufferedImage marked(BufferedImage gpu, Shadow shadow, double[] right, double[] up, double expected) {
    BufferedImage image = new BufferedImage(WIDTH, HEIGHT, BufferedImage.TYPE_INT_RGB);
    for (int y = 0; y < HEIGHT; y++) {
      for (int x = 0; x < WIDTH; x++) {
        image.setRGB(x, y, shadow.mask[y * WIDTH + x] ? RED : gpu.getRGB(x, y));
      }
    }
    double ex = Math.cos(Math.toRadians(expected));
    double ey = Math.sin(Math.toRadians(expected));
    // the expected direction in image axes: the components along right and up of the horizontal vector (ex, ey)
    double imageX = ex * right[0] + ey * right[1];
    double imageY = -(ex * up[0] + ey * up[1]);
    line(image, shadow.axisX, shadow.axisY, GREEN);
    line(image, imageX, imageY, YELLOW);
    return image;
  }

  /** A line from the middle of the image along (dx, dy), as long as the image's height allows. */
  private static void line(BufferedImage image, double dx, double dy, int colour) {
    for (int step = 0; step < HEIGHT / 2; step++) {
      int x = (int) Math.round((WIDTH - 1) / 2.0 + dx * step);
      int y = (int) Math.round((HEIGHT - 1) / 2.0 + dy * step);
      if (x >= 0 && x < WIDTH && y >= 0 && y < HEIGHT) {
        image.setRGB(x, y, colour);
      }
    }
  }

  // ---- vectors and angles ----

  private static double[] vector(JsonNode array) {
    return new double[] {array.get(0).asDouble(), array.get(1).asDouble(), array.get(2).asDouble()};
  }

  private static double[] cross(double[] a, double[] b) {
    return new double[] {a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]};
  }

  /** The angle between two directions given in degrees, 0 to 180. */
  private static double angleBetween(double a, double b) {
    double difference = Math.abs(a - b) % 360;
    return difference > 180 ? 360 - difference : difference;
  }

  // ---- the test home ----

  /** Ground only (no room, no wall) and the pole, under the compass of Amman, seen from above. */
  private static Home poleHome() throws Exception {
    return onEdt(() -> {
      Home home = new Home();
      HomePieceOfFurniture pole = new HomePieceOfFurniture(new CatalogPieceOfFurniture(null, "pole", null, null,
          WinTestKit.model("box.obj"), POLE_SIDE, POLE_SIDE, POLE_HEIGHT, 0, true, PieceOfFurniture.IDENTITY_ROTATION,
          null, true, null, null));
      pole.setX(0);
      pole.setY(0);
      pole.setColor(POLE_COLOUR);
      home.addPieceOfFurniture(pole);

      Compass compass = home.getCompass();
      compass.setLatitude((float) Math.toRadians(LATITUDE_DEG));
      compass.setLongitude((float) Math.toRadians(LONGITUDE_DEG));
      compass.setNorthDirection((float) Math.toRadians(NORTH_DEG));
      compass.setTimeZone(TIME_ZONE);
      Camera camera = home.getTopCamera();
      camera.setX(0);
      camera.setY(0);
      camera.setZ(CAMERA_HEIGHT);
      camera.setYaw(CAMERA_YAW);
      camera.setPitch((float) (Math.PI / 2));
      camera.setFieldOfView(CAMERA_FIELD_OF_VIEW);
      camera.setLens(Camera.Lens.PINHOLE);
      camera.setTime(halfPastOneOn21June());
      home.setCamera(camera);
      return home;
    });
  }

  /**
   * 13:30 on 21 June 2026 as {@code Camera.getTime()} holds it: milliseconds that read, in UTC, as the wall clock of
   * the compass's time zone (sh3dgpu.exporter.SunSky). At longitude 35.93 the sun crosses the meridian at 09:36 UTC; at
   * 13:30 it is 38 degrees high, 276 degrees clockwise from north, so with the north 30 degrees round the shadow
   * points about 36 degrees clockwise of C's +X, along no axis of the plan.
   */
  private static long halfPastOneOn21June() {
    Calendar calendar = new GregorianCalendar(TimeZone.getTimeZone("UTC"));
    calendar.clear();
    calendar.set(2026, Calendar.JUNE, 21, 13, 30, 0);
    return calendar.getTimeInMillis();
  }
}
