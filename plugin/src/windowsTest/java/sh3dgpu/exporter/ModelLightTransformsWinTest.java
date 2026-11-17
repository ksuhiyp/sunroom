// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assertions.fail;

import com.eteks.sweethome3d.io.DefaultFurnitureCatalog;
import com.eteks.sweethome3d.model.CatalogLight;
import com.eteks.sweethome3d.model.CatalogPieceOfFurniture;
import com.eteks.sweethome3d.model.FurnitureCategory;
import com.eteks.sweethome3d.model.HomeLight;
import com.eteks.sweethome3d.model.LightSource;
import com.eteks.sweethome3d.model.PieceOfFurniture;
import com.eteks.sweethome3d.model.Transformation;
import com.eteks.sweethome3d.tools.URLContent;
import java.net.MalformedURLException;
import java.net.URL;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import javax.media.j3d.Transform3D;
import javax.vecmath.Point3f;
import org.junit.jupiter.api.Test;

/**
 * G17 with the real {@link ModelLightTransforms}: where each light source of a light lands in Java 3D world
 * coordinates (centimetres, Y up) once the light is pitched, or its model is deformed, as SH3D's own photo renderer
 * places it. Loading models needs Java 3D, which refuses headless mode, so this runs on Windows in SH3D's own Java.
 * The catalog lights come from SH3D's default catalog (lib/Furniture.jar, on the launcher's class path); the
 * adjustable lamp is a model in the windowsTest resources.
 */
class ModelLightTransformsWinTest {
  /** Catalog ids, not names: names change with the user's language. */
  /** 24.7 x 24.7 x 120.4 cm, one source near the top. */
  private static final String BLACK_FLOOR_LAMP = "SpaceMushrooms#yl0n2rJvX6Oh9YDjlL4G";
  /** 66 x 16.9 x 43.8 cm, three sources side by side. */
  private static final String GRAY_NIGHT_LAMP = "SpaceMushrooms#wf2iuwlx7etdGefqx8Ey";
  /** A tenth of a millimetre of float and model-bounds rounding. */
  private static final double TOLERANCE_CM = 0.01;

  private final ModelLightTransforms transforms = new ModelLightTransforms();

  // ---- helpers ----

  private static HomeLight catalogLamp(String id) {
    for (FurnitureCategory category : new DefaultFurnitureCatalog().getCategories()) {
      for (CatalogPieceOfFurniture piece : category.getFurniture()) {
        if (piece instanceof CatalogLight && id.equals(piece.getId())) {
          return new HomeLight((CatalogLight) piece);
        }
      }
    }
    fail("SH3D's default catalog has no light with id " + id + " (is lib/Furniture.jar on the class path?)");
    return null;
  }

  /** A 100 x 100 x 200 cm adjustable lamp (resource model), a source in the arm and one in the base. */
  private static HomeLight adjustableLamp() {
    URL model = ModelLightTransformsWinTest.class.getResource("/models/adjustable.obj");
    assertNotNull(model, "test resource models/adjustable.obj");
    URLContent content = new URLContent(model);
    CatalogLight catalog = new CatalogLight("adjustable", "adjustable lamp", null, content, content, 100, 100, 200, 0,
        true, new LightSource[] {armSource(), baseSource()}, PieceOfFurniture.IDENTITY_ROTATION, null, true, null,
        null);
    return new HomeLight("adjustable", catalog);
  }

  /** In the arm cube (y 100..200 of the model): normalised location (0, 0.25, 0). */
  private static LightSource armSource() {
    return new LightSource(0.5f, 0.5f, 0.75f, 0xFFFFFF);
  }

  /** In the base cube (y 0..100 of the model): normalised location (0, -0.25, 0). */
  private static LightSource baseSource() {
    return new LightSource(0.5f, 0.5f, 0.25f, 0xFFFFFF);
  }

  /** Where {@code source} lands in Java 3D world coordinates, centimetres: x, elevation, plan y. */
  private double[] place(HomeLight light, LightSource source) {
    Transform3D transform = transforms.sourceTransform(light, source);
    assertNotNull(transform, "the model of the light failed to load");
    Point3f location = LightExporter.normalizedLocation(source);
    transform.transform(location);
    return new double[] {location.x, location.y, location.z};
  }

  /** The point at (dx, dz) cm from the light's plan position, turned by the light's angle, at elevation y. */
  private static double[] turned(HomeLight light, double dx, double y, double dz) {
    double angle = light.getAngle();
    return new double[] {
      light.getX() + Math.cos(angle) * dx - Math.sin(angle) * dz,
      y,
      light.getY() + Math.sin(angle) * dx + Math.cos(angle) * dz
    };
  }

  /** True if (x, y) lies in the convex quadrilateral {@code corners}, give or take {@code toleranceCm}. */
  private static boolean insideQuadrilateral(float[][] corners, double x, double y, double toleranceCm) {
    boolean allLeft = true;
    boolean allRight = true;
    for (int i = 0; i < corners.length; i++) {
      float[] from = corners[i];
      float[] to = corners[(i + 1) % corners.length];
      double edgeX = to[0] - from[0];
      double edgeY = to[1] - from[1];
      double distance = (edgeX * (y - from[1]) - edgeY * (x - from[0])) / Math.hypot(edgeX, edgeY);
      allLeft &= distance >= -toleranceCm;
      allRight &= distance <= toleranceCm;
    }
    return allLeft || allRight;
  }

  private static boolean insideRotatedLight(HomeLight light, double[] world) {
    boolean inPlan = insideQuadrilateral(light.getPoints(), world[0], world[2], TOLERANCE_CM);
    boolean inElevation = world[1] >= light.getGroundElevation() - TOLERANCE_CM
        && world[1] <= light.getGroundElevation() + light.getHeightInPlan() + TOLERANCE_CM;
    return inPlan && inElevation;
  }

  /**
   * Pitches {@code lamp} a quarter turn about its lateral axis and sets its size in the plan as SH3D's plan does for
   * such a piece: the depth and the height swap.
   */
  private static void pitchAQuarterTurn(HomeLight lamp) {
    assertTrue(lamp.isHorizontallyRotatable(), "this catalog light cannot be pitched");
    float depth = lamp.getDepth();
    float height = lamp.getHeight();
    lamp.setPitch((float) (Math.PI / 2));
    lamp.setDepthInPlan(height);
    lamp.setHeightInPlan(depth);
  }

  // ---- G17: horizontally rotated lights ----

  @Test
  void G17_pitchedCatalogLightPlacesEverySourceInsideTheRotatedLightsBounds() {
    for (String id : new String[] {BLACK_FLOOR_LAMP, GRAY_NIGHT_LAMP}) {
      HomeLight lamp = catalogLamp(id);
      lamp.setX(500);
      lamp.setY(300);
      lamp.setAngle(0.6f);
      lamp.setElevation(10);
      pitchAQuarterTurn(lamp);
      assertTrue(lamp.getLightSources().length > 0, id + " has light sources");

      for (LightSource source : lamp.getLightSources()) {
        double[] world = place(lamp, source);

        assertTrue(insideRotatedLight(lamp, world), id + ": source at " + Arrays.toString(world)
            + " is outside the pitched light (plan " + Arrays.deepToString(lamp.getPoints()) + ", elevation "
            + lamp.getGroundElevation() + " to " + (lamp.getGroundElevation() + lamp.getHeightInPlan()) + ")");
      }
    }
  }

  @Test
  void G17_theSameSourcesPlacedAsForAnUprightLightWouldBeOutsideThePitchedLight() {
    HomeLight lamp = catalogLamp(BLACK_FLOOR_LAMP);   // its source is near the top of a 120 cm lamp
    lamp.setX(500);
    lamp.setY(300);
    lamp.setElevation(10);
    HomeLight upright = lamp.clone();
    pitchAQuarterTurn(lamp);

    double[] where = place(upright, upright.getLightSources()[0]);

    assertFalse(insideRotatedLight(lamp, where), "the test would pass for a transform that ignores the pitch");
  }

  @Test
  void G17_pitchedLightPlacesSourcesWhereTheRotatedScaledModelPutsThem() {
    HomeLight lamp = catalogLamp(GRAY_NIGHT_LAMP);
    lamp.setX(500);
    lamp.setY(300);
    lamp.setAngle(0.6f);
    lamp.setElevation(10);
    pitchAQuarterTurn(lamp);
    float width = lamp.getWidth();
    float height = lamp.getHeight();
    float depth = lamp.getDepth();

    for (LightSource source : lamp.getLightSources()) {
      // Normalised model offset (a, b, c), scaled to (width a, height b, depth c); a quarter turn about x sends
      // y to z and z to -y, so the lamp's depth stands up: its centre is depth / 2 above the elevation.
      double a = source.getX() - 0.5;
      double b = source.getZ() - 0.5;
      double c = 0.5 - source.getY();
      double[] expected = turned(lamp, width * a, lamp.getGroundElevation() + depth / 2 + depth * c, -height * b);

      assertArrayEquals(expected, place(lamp, source), TOLERANCE_CM);
    }
  }

  // ---- unrotated lights ----

  @Test
  void unrotatedLightOfUnitSizeMatchesTheWslFakeIdentityPlusTranslation() throws MalformedURLException {
    // A 1 cm cube with no pitch or roll needs no model: its transform is the translation to its centre, which is
    // what LightExporterTest's fake transform source returns (x, ground elevation + height / 2, y).
    URLContent unused = new URLContent(new URL("file:/nowhere.obj"));
    CatalogLight catalog = new CatalogLight("unit", "unit", null, unused, unused, 1, 1, 1, 0, true, new LightSource[0],
        PieceOfFurniture.IDENTITY_ROTATION, null, true, null, null);
    HomeLight lamp = new HomeLight("unit", catalog);
    lamp.setX(120);
    lamp.setY(-40);
    lamp.setElevation(30);
    LightSource atNormalisedCentre = new LightSource(0.5f, 0.5f, 0.5f, 0xFFFFFF);

    double[] world = place(lamp, atNormalisedCentre);

    assertArrayEquals(new double[] {120, 30 + 0.5, -40}, world, 1e-5);
  }

  @Test
  void unrotatedLightScalesAndTurnsItsNormalisedSources() throws MalformedURLException {
    URLContent unused = new URLContent(new URL("file:/nowhere.obj"));
    CatalogLight catalog = new CatalogLight("box", "box", null, unused, unused, 60, 20, 40, 0, true,
        new LightSource[0], PieceOfFurniture.IDENTITY_ROTATION, null, true, null, null);
    HomeLight lamp = new HomeLight("box", catalog);
    lamp.setX(500);
    lamp.setY(300);
    lamp.setElevation(10);
    lamp.setAngle(0.9f);
    LightSource source = new LightSource(0.25f, 0.8f, 0.9f, 0xFFFFFF);

    double a = 0.25 - 0.5;
    double b = 0.9 - 0.5;
    double c = 0.5 - 0.8;
    double[] expected = turned(lamp, 60 * a, 10 + 40 / 2.0 + 40 * b, 20 * c);
    assertArrayEquals(expected, place(lamp, source), 1e-3);
  }

  // ---- unreadable model ----

  @Test
  void aLightWhoseModelCannotBeLoadedHasNoTransform() throws MalformedURLException {
    URLContent missing = new URLContent(new URL("file:/definitely/not/here.obj"));
    CatalogLight catalog = new CatalogLight("lost", "lost", null, missing, missing, 40, 40, 40, 0, true,
        new LightSource[0], PieceOfFurniture.IDENTITY_ROTATION, null, true, null, null);
    HomeLight lamp = new HomeLight("lost", catalog);
    lamp.setPitch((float) (Math.PI / 2));   // pitched, so the model is needed (PR:368-369)

    assertNull(transforms.sourceTransform(lamp, new LightSource(0.5f, 0.5f, 0.5f, 0xFFFFFF)),
        "SH3D ignores a light whose model fails to load (PR:427-429)");
  }

  // ---- G17: deformed models ----

  @Test
  void G17_aSourceInAMovedPartFollowsItAndOneInAFixedPartStays() {
    HomeLight still = adjustableLamp();
    HomeLight bent = adjustableLamp();
    for (HomeLight lamp : new HomeLight[] {still, bent}) {
      lamp.setX(500);
      lamp.setY(300);
      lamp.setAngle(0.5f);
    }
    // The arm is shifted by one model width (100 cm) along x.
    bent.setModelTransformations(new Transformation[] {new Transformation("sweethome3d_ball_1",
        new float[][] {{1, 0, 0, 100}, {0, 1, 0, 0}, {0, 0, 1, 0}})});

    // Undeformed: the arm's source is a quarter of the height above the lamp's centre, in the middle of the plan.
    assertArrayEquals(turned(still, 0, 100 + 50, 0), place(still, armSource()), 1e-3, "arm source, not bent");
    assertArrayEquals(turned(still, 0, 100 - 50, 0), place(still, baseSource()), 1e-3, "base source, not bent");
    // Bent: the model is now 200 cm wide and is scaled back into the lamp's 100 cm. The arm's centre moved from
    // x 50 to 150 of the model, which is a quarter of the new width right of the new centre (x 100): +25 cm.
    assertArrayEquals(turned(bent, 25, 100 + 50, 0), place(bent, armSource()), 1e-3,
        "the arm's source follows the arm");
    // The base has not moved: its source keeps its place in the lamp's box (PR:418-419 exports it with the light's own
    // transformation).
    assertArrayEquals(turned(bent, 0, 100 - 50, 0), place(bent, baseSource()), 1e-3, "the base's source stays");
  }

  // ---- LightExporter with the real transforms ----

  @Test
  void lightExporterPlacesTheThreeSourcesOfACatalogLampSideBySide() {
    HomeLight lamp = catalogLamp(GRAY_NIGHT_LAMP);
    lamp.setX(500);
    lamp.setY(300);
    lamp.setElevation(10);

    List<PointSource> points = LightExporter.export(Collections.singletonList(lamp), 0xD0D0D0, transforms,
        new ExportReport());

    assertEquals(3, points.size());
    double spacing = (lamp.getLightSources()[1].getX() - lamp.getLightSources()[0].getX()) * lamp.getWidth() / 100;
    assertEquals(spacing, points.get(1).position()[0] - points.get(0).position()[0], 1e-4, "metres apart along x");
    assertEquals(points.get(0).position()[1], points.get(2).position()[1], 1e-6, "same plan y");
    assertEquals(points.get(0).position()[2], points.get(2).position()[2], 1e-6, "same height");
    double radius = lamp.getLightSources()[0].getDiameter() * lamp.getWidth() / 2 / 100;
    assertEquals(radius, points.get(0).radius_m(), 1e-6, "diameter * width / 2");
  }
}
