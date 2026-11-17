// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
// Derived from Sweet Home 3D (c) Space Mushrooms, GPL-2.0-or-later; see the citations below.
package sh3dgpu.exporter;

import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.ObserverCamera;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * The camera of an export (G13, G20; docs/scene-contract.md section 6): the image size a lens needs, and the camera's
 * pose, projection and depth of field in the contract frame C.
 *
 * <p>Sources ({@code PR:} is vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/PhotoRenderer.java):
 * <ul>
 *   <li>Eye {@code (x, z, y)} in Java 3D, the target from yaw and pitch, and the special case of a camera looking
 *       straight up or down (PR:600-624). Spherical forces the pitch to 0 (PR:605-609). In C, with {@code z} the eye
 *       elevation: {@code forward = (-sin(yaw) cos(pitch), -cos(yaw) cos(pitch), -sin(pitch))} and
 *       {@code right = (-cos(yaw), sin(yaw), 0)}. That {@code right} is also correct straight up or down, so one
 *       formula replaces PR's two matrices. {@code up = right x forward}.</li>
 *   <li>SunFlow's {@code fov} is the horizontal angle of {@code Camera.getFieldOfView()} and its aspect is
 *       width / height (PR:626-627); glTF wants the vertical angle, so it is converted here.</li>
 *   <li>A field of view of 0 means 63 degrees: vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/swing/HomeComponent3D.java:1192-1196.</li>
 *   <li>The image of a fisheye lens is square and a spherical one twice as wide as high:
 *       vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/swing/PhotoPanel.java:829-835, here from TH-25.</li>
 *   <li>The normal lens is a thin lens (PR:582-590) with focus distance 250 cm and lens radius 1
 *       (vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/PhotoRenderer.properties:47, 50, 62-63).</li>
 * </ul>
 */
public final class CameraExporter {
  /** HomeComponent3D.java:1192-1196: the field of view of a camera that has none, 63 degrees. */
  private static final double DEFAULT_FIELD_OF_VIEW_RAD = Math.toRadians(63);
  /** PhotoRenderer.properties:47, 62 (lowQuality and highQuality), centimetres. */
  private static final double NORMAL_LENS_FOCUS_DISTANCE_CM = 250;
  /** PhotoRenderer.properties:50, 63 (lowQuality and highQuality), in the scene's centimetres. */
  private static final double NORMAL_LENS_RADIUS_CM = 1;
  private static final double CM_PER_M = 100;
  /** TH-25's text: the fisheye aspect, a slash, the spherical aspect, each as width:height. */
  private static final Pattern TH_25 = Pattern.compile("\\s*(\\d+)\\s*:\\s*(\\d+)\\s*/\\s*(\\d+)\\s*:\\s*(\\d+)\\s*");

  private CameraExporter() {
  }

  /**
   * The image size to render for {@code lens}: the requested size, except that a fisheye lens needs the aspect of
   * TH-25's first ratio (square) and a spherical lens that of its second (2:1), keeping the requested width.
   * Height is rounded down, as SH3D does ({@code imageWidth / 2}, PhotoPanel:829-835).
   *
   * @return {width, height}
   * @throws IllegalStateException if TH-25 is not "w:h / w:h"
   */
  public static int[] imageShape(Camera.Lens lens, int width, int height, ExportConfig config) {
    if (lens != Camera.Lens.FISHEYE && lens != Camera.Lens.SPHERICAL) {
      return new int[] {width, height};
    }
    String text = config.thresholdText("TH-25");
    Matcher ratios = TH_25.matcher(text);
    if (!ratios.matches()) {
      throw new IllegalStateException("TH-25 is not \"w:h / w:h\": " + text);
    }
    int offset = lens == Camera.Lens.FISHEYE ? 1 : 3;
    long ratioWidth = Long.parseLong(ratios.group(offset));
    long ratioHeight = Long.parseLong(ratios.group(offset + 1));
    if (ratioWidth == 0 || ratioHeight == 0) {
      throw new IllegalStateException("TH-25 has a zero side: " + text);
    }
    return new int[] {width, (int) Math.max(1, width * ratioHeight / ratioWidth)};
  }

  /**
   * The camera's pose and projection in C for an image of the given size (use {@link #imageShape} first).
   *
   * @throws IllegalArgumentException if {@code width} or {@code height} is not positive, or the field of view is
   *     negative or not below 180 degrees
   */
  public static CameraPose compute(Camera camera, int width, int height) {
    if (width <= 0 || height <= 0) {
      throw new IllegalArgumentException("Image size " + width + " x " + height + " must be positive");
    }
    double fieldOfView = camera.getFieldOfView();
    double horizontalFov = fieldOfView == 0 ? DEFAULT_FIELD_OF_VIEW_RAD : fieldOfView;
    if (!(horizontalFov > 0 && horizontalFov < Math.PI)) {
      throw new IllegalArgumentException("Camera field of view " + fieldOfView + " rad is outside [0, pi)");
    }
    Camera.Lens lens = camera.getLens();
    double yaw = camera.getYaw();
    double pitch = lens == Camera.Lens.SPHERICAL ? 0 : camera.getPitch();   // PR:605-609
    double sinYaw = Math.sin(yaw);
    double cosYaw = Math.cos(yaw);
    double sinPitch = Math.sin(pitch);
    double cosPitch = Math.cos(pitch);

    double[] forward = {-sinYaw * cosPitch, -cosYaw * cosPitch, -sinPitch};
    double[] right = {-cosYaw, sinYaw, 0};
    double[] up = cross(right, forward);
    double[] position = AxisConvention.toContract(camera.getX(), camera.getZ(), camera.getY());
    double[] rotation = quaternionOfColumns(right, up, new double[] {-forward[0], -forward[1], -forward[2]});
    double yfov = 2 * Math.atan(Math.tan(horizontalFov / 2) * height / width);
    boolean dof = lens == Camera.Lens.NORMAL;

    return new CameraPose(position, forward, right, up, rotation, horizontalFov, yfov, (double) width / height,
        width, height, lens.name().toLowerCase(Locale.ROOT), camera instanceof ObserverCamera ? "observer" : "top",
        dof, NORMAL_LENS_FOCUS_DISTANCE_CM / CM_PER_M, NORMAL_LENS_RADIUS_CM / CM_PER_M,
        camera.getX(), camera.getY(), camera.getZ(), camera.getYaw(), camera.getPitch(), camera.getFieldOfView());
  }

  private static double[] cross(double[] u, double[] v) {
    return new double[] {u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]};
  }

  /**
   * The unit quaternion (x, y, z, w, with w not negative) of the rotation matrix with the given orthonormal,
   * right-handed columns.
   */
  private static double[] quaternionOfColumns(double[] column0, double[] column1, double[] column2) {
    double m00 = column0[0];
    double m10 = column0[1];
    double m20 = column0[2];
    double m01 = column1[0];
    double m11 = column1[1];
    double m21 = column1[2];
    double m02 = column2[0];
    double m12 = column2[1];
    double m22 = column2[2];
    double x;
    double y;
    double z;
    double w;
    double trace = m00 + m11 + m22;
    if (trace > 0) {
      double s = Math.sqrt(trace + 1) * 2;
      w = s / 4;
      x = (m21 - m12) / s;
      y = (m02 - m20) / s;
      z = (m10 - m01) / s;
    } else if (m00 > m11 && m00 > m22) {
      double s = Math.sqrt(1 + m00 - m11 - m22) * 2;
      w = (m21 - m12) / s;
      x = s / 4;
      y = (m01 + m10) / s;
      z = (m02 + m20) / s;
    } else if (m11 > m22) {
      double s = Math.sqrt(1 + m11 - m00 - m22) * 2;
      w = (m02 - m20) / s;
      x = (m01 + m10) / s;
      y = s / 4;
      z = (m12 + m21) / s;
    } else {
      double s = Math.sqrt(1 + m22 - m00 - m11) * 2;
      w = (m10 - m01) / s;
      x = (m02 + m20) / s;
      y = (m12 + m21) / s;
      z = s / 4;
    }
    double length = Math.sqrt(x * x + y * y + z * z + w * w);
    double sign = w < 0 ? -1 : 1;
    return new double[] {sign * x / length, sign * y / length, sign * z / length, sign * w / length};
  }
}
