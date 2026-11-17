// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.ObserverCamera;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.File;
import java.io.IOException;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

/**
 * The camera of docs/scene-contract.md section 6 (G13, G20): pose, field of view, depth of field and the image
 * shape of each lens. The reference pose is the camera of schema/examples/example-home.sh3d_render.json; TH-25 is
 * read from config/thresholds.json. Camera is a model class, so this runs headless in WSL.
 */
class CameraExporterTest {
  private static final ObjectMapper JSON = new ObjectMapper();
  /** The example file spells its vectors with six digits. */
  private static final double EXAMPLE_TOLERANCE = 1e-5;
  private static final double TIGHT = 1e-9;

  private final ExportConfig config = ExportConfig.load();

  // ---- helpers ----

  private static JsonNode exampleCamera() throws IOException {
    File example = new File(System.getProperty("sunroom.repoRoot"), "schema/examples/example-home.sh3d_render.json");
    return JSON.readTree(example).get("camera");
  }

  /** The example's camera built from its raw SH3D values: an observer camera with the example's lens. */
  private static ObserverCamera exampleObserver(JsonNode example) {
    JsonNode raw = example.get("sh3d");
    ObserverCamera camera = new ObserverCamera(raw.get("x_cm").floatValue(), raw.get("y_cm").floatValue(),
        raw.get("z_cm").floatValue(), raw.get("yaw_rad").floatValue(), raw.get("pitch_rad").floatValue(),
        raw.get("fieldOfView_rad").floatValue());
    camera.setLens(Camera.Lens.valueOf(example.get("lens").asText().toUpperCase()));
    return camera;
  }

  private static double[] vector(JsonNode array) {
    double[] vector = new double[array.size()];
    for (int i = 0; i < vector.length; i++) {
      vector[i] = array.get(i).asDouble();
    }
    return vector;
  }

  /** The quaternion (x, y, z, w) applied to v. */
  private static double[] rotate(double[] q, double[] v) {
    double x = q[0];
    double y = q[1];
    double z = q[2];
    double w = q[3];
    // v' = v + 2w (u x v) + 2 u x (u x v), u = (x, y, z)
    double[] t = {2 * (y * v[2] - z * v[1]), 2 * (z * v[0] - x * v[2]), 2 * (x * v[1] - y * v[0])};
    return new double[] {
      v[0] + w * t[0] + (y * t[2] - z * t[1]),
      v[1] + w * t[1] + (z * t[0] - x * t[2]),
      v[2] + w * t[2] + (x * t[1] - y * t[0])
    };
  }

  /** The Euclidean length of a vector or quaternion, over all its components. */
  private static double length(double[] v) {
    double sum = 0;
    for (double component : v) {
      sum += component * component;
    }
    return Math.sqrt(sum);
  }

  private static double dot(double[] u, double[] v) {
    return u[0] * v[0] + u[1] * v[1] + u[2] * v[2];
  }

  /** The TH-25 text "1:1 / 2:1" as {fisheye width, fisheye height, spherical width, spherical height}. */
  private int[] th25Ratios() throws IOException {
    JsonNode value = JSON.readTree(new File(System.getProperty("sunroom.configDir"), "thresholds.json"))
        .get("thresholds").get("TH-25").get("value");
    String[] kinds = value.asText().split("/");
    int[] ratios = new int[4];
    for (int kind = 0; kind < 2; kind++) {
      String[] sides = kinds[kind].trim().split(":");
      ratios[2 * kind] = Integer.parseInt(sides[0].trim());
      ratios[2 * kind + 1] = Integer.parseInt(sides[1].trim());
    }
    return ratios;
  }

  // ---- pose ----

  @Test
  @Tag("AC-05-2")
  void AC_05_2_exampleCameraGivesTheExampleFilesPositionForwardAndUp() throws IOException {
    JsonNode example = exampleCamera();

    CameraPose pose = CameraExporter.compute(exampleObserver(example), 1024, 768);

    assertArrayEquals(vector(example.get("position")), pose.position(), EXAMPLE_TOLERANCE, "position");
    assertArrayEquals(vector(example.get("forward")), pose.forward(), EXAMPLE_TOLERANCE, "forward");
    assertArrayEquals(vector(example.get("up")), pose.up(), EXAMPLE_TOLERANCE, "up");
    assertEquals(Math.toRadians(example.get("horizontalFov_deg").asDouble()), pose.horizontalFovRad(),
        EXAMPLE_TOLERANCE, "horizontal field of view");
    assertEquals(example.get("lens").asText(), pose.lens());
    assertEquals(example.get("kind").asText(), pose.kind());
  }

  @Test
  @Tag("AC-05-2")
  void AC_05_2_rawSh3dValuesAreTheCamerasOwn() throws IOException {
    JsonNode example = exampleCamera();
    JsonNode raw = example.get("sh3d");

    CameraPose pose = CameraExporter.compute(exampleObserver(example), 1024, 768);

    assertEquals(raw.get("x_cm").asDouble(), pose.xCm(), EXAMPLE_TOLERANCE);
    assertEquals(raw.get("y_cm").asDouble(), pose.yCm(), EXAMPLE_TOLERANCE);
    assertEquals(raw.get("z_cm").asDouble(), pose.zCm(), EXAMPLE_TOLERANCE);
    assertEquals(raw.get("yaw_rad").asDouble(), pose.yawRad(), EXAMPLE_TOLERANCE);
    assertEquals(raw.get("pitch_rad").asDouble(), pose.pitchRad(), EXAMPLE_TOLERANCE);
    assertEquals(raw.get("fieldOfView_rad").asDouble(), pose.fieldOfViewRad(), EXAMPLE_TOLERANCE);
  }

  @Test
  @Tag("AC-05-2")
  void AC_05_2_rightUpAndForwardAreOrthonormalAndRotationMapsTheCameraAxes() throws IOException {
    CameraPose pose = CameraExporter.compute(exampleObserver(exampleCamera()), 1024, 768);

    for (double[] unit : new double[][] {pose.forward(), pose.right(), pose.up(), pose.rotation()}) {
      assertEquals(1, length(unit), 1e-6, "unit length");
    }
    assertEquals(0, dot(pose.forward(), pose.right()), TIGHT, "forward . right");
    assertEquals(0, dot(pose.forward(), pose.up()), TIGHT, "forward . up");
    assertEquals(0, dot(pose.right(), pose.up()), TIGHT, "right . up");
    // glTF camera: looks down local -Z, up is +Y, right is +X.
    assertArrayEquals(pose.forward(), rotate(pose.rotation(), new double[] {0, 0, -1}), 1e-6, "rotation of -Z");
    assertArrayEquals(pose.up(), rotate(pose.rotation(), new double[] {0, 1, 0}), 1e-6, "rotation of +Y");
    assertArrayEquals(pose.right(), rotate(pose.rotation(), new double[] {1, 0, 0}), 1e-6, "rotation of +X");
  }

  @Test
  @Tag("AC-05-2")
  void AC_05_2_cameraLookingStraightDownKeepsAWellDefinedFrame() {
    // yaw 0, pitch 90 degrees (float cos(pi/2) is not exactly 0): SH3D's special matrix, PR:619-624.
    Camera camera = new Camera(0, 0, 300, 0, (float) (Math.PI / 2), 1);

    CameraPose pose = CameraExporter.compute(camera, 100, 100);

    assertArrayEquals(new double[] {0, 0, -1}, pose.forward(), 1e-6, "looks straight down");
    assertArrayEquals(new double[] {-1, 0, 0}, pose.right(), 1e-6, "right at yaw 0");
    assertArrayEquals(new double[] {0, -1, 0}, pose.up(), 1e-6, "image top points along the yaw heading");
    assertArrayEquals(pose.forward(), rotate(pose.rotation(), new double[] {0, 0, -1}), 1e-6);
    assertEquals(1, length(pose.rotation()), 1e-6, "unit quaternion");
  }

  @Test
  @Tag("AC-05-2")
  void AC_05_2_yawAndPitchTurnTheCameraTheWaySh3dDoes() {
    // At yaw 0 SH3D looks toward plan +y (target z = y + cos(yaw), PR:613-617), which is C's -Y.
    CameraPose atYawZero = CameraExporter.compute(new Camera(100, 200, 150, 0, 0, 1), 100, 100);
    assertArrayEquals(new double[] {0, -1, 0}, atYawZero.forward(), TIGHT, "yaw 0 looks toward plan +y");
    assertArrayEquals(new double[] {1, -2, 1.5}, atYawZero.position(), TIGHT, "(x/100, -y/100, z/100)");
    // A positive yaw of 90 degrees turns toward plan -x (target x = x - sin(yaw)).
    CameraPose atQuarterTurn = CameraExporter.compute(new Camera(0, 0, 0, (float) (Math.PI / 2), 0, 1), 100, 100);
    assertArrayEquals(new double[] {-1, 0, 0}, atQuarterTurn.forward(), 1e-6, "yaw 90 degrees looks toward plan -x");
    // A positive pitch looks down (target y = z - sin(pitch)).
    CameraPose pitched = CameraExporter.compute(new Camera(0, 0, 0, 0, (float) (Math.PI / 6), 1), 100, 100);
    assertEquals(-0.5, pitched.forward()[2], 1e-6, "pitch 30 degrees looks down");
  }

  // ---- field of view and aspect ----

  @Test
  @Tag("AC-05-2")
  void AC_05_2_zeroFieldOfViewMeansSixtyThreeDegrees() {
    Camera camera = new Camera(0, 0, 150, 0, 0, 0);

    CameraPose pose = CameraExporter.compute(camera, 1024, 768);

    assertEquals(63, Math.toDegrees(pose.horizontalFovRad()), 1e-9, "default (HomeComponent3D:1192-1196)");
    assertEquals(0, pose.fieldOfViewRad(), 0, "the raw value stays 0");
  }

  @Test
  @Tag("AC-05-2")
  void AC_05_2_verticalFieldOfViewFollowsTheImageAspect() {
    Camera camera = new Camera(0, 0, 150, 0, 0, 1.2f);

    CameraPose pose = CameraExporter.compute(camera, 1024, 768);

    double horizontal = 1.2f;
    assertEquals(2 * Math.atan(Math.tan(horizontal / 2) * 768 / 1024), pose.yfovRad(), TIGHT, "yfov");
    assertEquals(1024.0 / 768, pose.aspectRatio(), TIGHT);
    assertEquals(1024, pose.imageWidth(), "the image the projection is for: what SH3D_render.image says");
    assertEquals(768, pose.imageHeight());
    CameraPose square = CameraExporter.compute(camera, 500, 500);
    assertEquals(horizontal, square.yfovRad(), TIGHT, "a square image: both field of views are equal");
  }

  @Test
  void anImageOrFieldOfViewThatCannotBeProjectedIsRejected() {
    Camera camera = new Camera(0, 0, 150, 0, 0, 1);

    assertThrows(IllegalArgumentException.class, () -> CameraExporter.compute(camera, 0, 768));
    assertThrows(IllegalArgumentException.class, () -> CameraExporter.compute(camera, 1024, -1));
    assertThrows(IllegalArgumentException.class,
        () -> CameraExporter.compute(new Camera(0, 0, 150, 0, 0, (float) Math.PI), 1024, 768));
    assertThrows(IllegalArgumentException.class,
        () -> CameraExporter.compute(new Camera(0, 0, 150, 0, 0, -0.5f), 1024, 768));
  }

  // ---- lenses ----

  @Test
  @Tag("AC-05-1")
  void AC_05_1_sphericalLensForcesPitchZeroButKeepsTheRawPitch() {
    Camera camera = new Camera(0, 0, 150, 0, 0.4f, 1);
    camera.setLens(Camera.Lens.SPHERICAL);

    CameraPose pose = CameraExporter.compute(camera, 1024, 512);

    assertEquals(0, pose.forward()[2], TIGHT, "horizon level (PR:605-609)");
    assertArrayEquals(new double[] {0, 0, 1}, pose.up(), TIGHT, "up is straight up at pitch 0");
    assertEquals(0.4f, pose.pitchRad(), 0, "the raw SH3D pitch is kept for traceability");
    assertEquals("spherical", pose.lens());
  }

  @Test
  void otherLensesKeepTheirPitch() {
    for (Camera.Lens lens : new Camera.Lens[] {Camera.Lens.PINHOLE, Camera.Lens.NORMAL, Camera.Lens.FISHEYE}) {
      Camera camera = new Camera(0, 0, 150, 0, 0.4f, 1);
      camera.setLens(lens);

      CameraPose pose = CameraExporter.compute(camera, 1024, 768);

      assertEquals(-Math.sin(0.4f), pose.forward()[2], 1e-6, lens + " looks down by the pitch");
    }
  }

  @Test
  @Tag("AC-05-1")
  void AC_05_1_imageShapeFollowsTheLensAndTh25() throws IOException {
    int[] ratios = th25Ratios();

    int[] fisheye = CameraExporter.imageShape(Camera.Lens.FISHEYE, 1024, 768, config);
    int[] spherical = CameraExporter.imageShape(Camera.Lens.SPHERICAL, 1024, 768, config);

    assertArrayEquals(new int[] {1024, 1024 * ratios[1] / ratios[0]}, fisheye, "fisheye: TH-25's first ratio");
    assertArrayEquals(new int[] {1024, 1024 * ratios[3] / ratios[2]}, spherical, "spherical: TH-25's second ratio");
    assertArrayEquals(new int[] {1024, 1024}, fisheye, "fisheye 1024 x 768 is 1024 x 1024");
    assertArrayEquals(new int[] {1024, 512}, spherical, "spherical 1024 x 768 is 1024 x 512");
  }

  @Test
  @Tag("AC-05-1")
  void AC_05_1_pinholeAndNormalLensesKeepTheRequestedImage() {
    assertArrayEquals(new int[] {1024, 768}, CameraExporter.imageShape(Camera.Lens.PINHOLE, 1024, 768, config));
    assertArrayEquals(new int[] {1024, 768}, CameraExporter.imageShape(Camera.Lens.NORMAL, 1024, 768, config));
  }

  @Test
  @Tag("AC-05-1")
  void AC_05_1_anOddWidthRoundsTheSphericalHeightDownAsSh3dDoes() {
    // PhotoPanel:829-835 divides the integer width by 2.
    assertArrayEquals(new int[] {1025, 512}, CameraExporter.imageShape(Camera.Lens.SPHERICAL, 1025, 600, config));
  }

  // ---- depth of field and kind ----

  @Test
  @Tag("AC-16-1")
  void AC_16_1_normalLensHasTheThinLensDepthOfFieldOthersHaveNone() throws IOException {
    JsonNode example = exampleCamera();
    CameraPose normal = CameraExporter.compute(exampleObserver(example), 1024, 768);

    assertEquals(example.get("dof").get("focusDistance_m").asDouble(), normal.dofFocusDistance_m(), 1e-12);
    assertEquals(example.get("dof").get("lensRadius_m").asDouble(), normal.dofLensRadius_m(), 1e-12);
    for (Camera.Lens lens : new Camera.Lens[] {Camera.Lens.PINHOLE, Camera.Lens.FISHEYE, Camera.Lens.SPHERICAL}) {
      Camera camera = new Camera(0, 0, 150, 0, 0, 1);
      camera.setLens(lens);
      assertFalse(CameraExporter.compute(camera, 1024, 768).hasDof(), lens + " has no dof block");
    }
    assertTrue(normal.hasDof());
  }

  @Test
  void anObserverCameraIsObserverAndAnyOtherCameraIsTop() {
    assertEquals("observer", CameraExporter.compute(new ObserverCamera(0, 0, 150, 0, 0, 1), 100, 100).kind());
    assertEquals("top", CameraExporter.compute(new Camera(0, 0, 1500, 0, 0.7f, 1), 100, 100).kind());
  }
}
