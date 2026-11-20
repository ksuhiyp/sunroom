// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.eteks.sweethome3d.model.CatalogPieceOfFurniture;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.HomePieceOfFurniture;
import com.eteks.sweethome3d.model.PieceOfFurniture;
import com.eteks.sweethome3d.model.Room;
import com.eteks.sweethome3d.model.Wall;
import com.eteks.sweethome3d.tools.URLContent;
import java.net.URL;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import javax.media.j3d.Appearance;
import javax.media.j3d.BranchGroup;
import javax.media.j3d.GeometryArray;
import javax.media.j3d.Material;
import javax.media.j3d.Node;
import javax.media.j3d.Shape3D;
import javax.media.j3d.TriangleArray;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

/**
 * AC-10-2 on homes built in the test: SH3D's photo scene graph (PhotoObjectFactory, GroundBuilder) walked
 * into contract-frame primitives (metres, Z up). Runs on Windows in SH3D's own Java (Java 3D refuses headless).
 * Furniture models load synchronously ({@code createObject3D(home, item, true)}), so nothing here races a loader.
 */
class SceneGraphWalkerWinTest {
  /** Float rounding allowed on a coordinate in metres. */
  private static final double EPSILON = 1e-5;

  @Test
  @Tag("AC-10-2")
  void AC_10_2_wallLiesWithinItsPlanExtentInMetresZUp() {
    Home home = new Home();
    Wall wall = new Wall(0, 0, 500, 0, 10, 250);   // 500 cm long, 10 cm thick, 250 cm high
    home.addWall(wall);

    List<ExtractedPrimitive> primitives = walk(new PhotoObjectFactory(false).createObject3D(home, wall, true),
        "wall", true, new ExportReport());

    double[] bounds = bounds(primitives);   // min X, Y, Z, max X, Y, Z
    assertEquals(0, bounds[0], EPSILON, "wall start X");
    assertEquals(5, bounds[3], EPSILON, "wall end X: 500 cm = 5 m");
    assertEquals(-0.05, bounds[1], EPSILON, "half the 10 cm thickness on each side of the wall's axis");
    assertEquals(0.05, bounds[4], EPSILON, "half the 10 cm thickness on each side of the wall's axis");
    assertEquals(0, bounds[2], EPSILON, "wall bottom Z");
    assertEquals(2.5, bounds[5], EPSILON, "wall top Z: 250 cm = 2.5 m, Z up");
    for (ExtractedPrimitive primitive : primitives) {
      assertEquals("wall", primitive.material().itemKind());
    }
  }

  @Test
  @Tag("AC-10-2")
  void AC_10_2_roomHasAFloorAtZeroAndACeilingOnlyForTheObserverCamera() {
    Home home = new Home();
    Room room = new Room(new float[][] {{0, 0}, {400, 0}, {400, 400}, {0, 400}});
    home.addRoom(room);
    float ceiling = home.getWallHeight() / 100;

    List<ExtractedPrimitive> observer = walk(new PhotoObjectFactory(false).createObject3D(home, room, true),
        "room", true, new ExportReport());
    List<ExtractedPrimitive> aerial = walk(new PhotoObjectFactory(true).createObject3D(home, room, true),
        "room", true, new ExportReport());

    assertEquals(1, countAtHeight(observer, 0), "observer camera: one floor at Z = 0");
    assertEquals(1, countAtHeight(observer, ceiling), "observer camera: one ceiling at Z = " + ceiling);
    assertEquals(2, observer.size(), "observer camera: floor and ceiling only");
    assertEquals(1, countAtHeight(aerial, 0), "aerial camera: one floor at Z = 0");
    assertEquals(1, aerial.size(), "aerial camera: no ceiling (G2)");
    double[] floor = bounds(aerial);
    assertArrayEquals(new double[] {0, -4, 0, 4, 0, 0}, floor, EPSILON, "4 x 4 m floor; plan y down is C's -Y");
  }

  @Test
  @Tag("AC-10-2")
  void AC_10_2_groundIsA100KilometreSquareWithItsTopOneMillimetreBelowZero() {
    ExportReport report = new ExportReport();

    List<ExtractedPrimitive> primitives = walk(GroundBuilder.build(new Home()), "ground", true, report);

    double[] bounds = bounds(primitives);
    double groundTolerance = 0.01;   // float spacing at 5E6 cm is 0.5 cm
    assertEquals(-50000, bounds[0], groundTolerance, "ground min X (G3)");
    assertEquals(-50000, bounds[1], groundTolerance, "ground min Y (G3)");
    assertEquals(50000, bounds[3], groundTolerance, "ground max X (G3)");
    assertEquals(50000, bounds[4], groundTolerance, "ground max Y (G3)");
    assertEquals(-0.001, bounds[5], 1e-7, "ground top Z: lowered 0.1 cm (G3)");
    assertEquals(-0.001, bounds[2], 1e-7, "the ground is flat");
    assertEquals(1, report.get("G5", "invisibleShapes"),
        "Ground3D's background-image shape is hidden when there is no image (G5)");
  }

  @Test
  @Tag("AC-10-2")
  void AC_10_2_boxAndMirroredBoxFaceOutwardsWithUnitNormals() {
    for (boolean mirrored : new boolean[] {false, true}) {
      String which = mirrored ? "mirrored box: " : "box: ";
      Home home = new Home();
      HomePieceOfFurniture box = piece("box.obj", 200, 50, 100);
      box.setX(300);
      box.setY(-150);
      box.setModelMirrored(mirrored);
      home.addPieceOfFurniture(box);
      ExportReport report = new ExportReport();

      List<ExtractedPrimitive> primitives = walk(new PhotoObjectFactory(false).createObject3D(home, box, true),
          "furniture", false, report);

      assertEquals(1, primitives.size(), which + "one shape, one geometry array");
      ExtractedPrimitive primitive = primitives.get(0);
      assertArrayEquals(new float[] {0.8f, 0.4f, 0.2f}, primitive.material().diffuseColor(), 1e-6f,
          which + "box.mtl's Kd, so the model loaded (not SH3D's fallback box)");
      assertEquals(12, primitive.indices().length / 3, which + "6 quads, 12 triangles");
      double[] bounds = bounds(primitives);
      assertArrayEquals(new double[] {2, 1.25, 0, 4, 1.75, 1}, bounds, EPSILON,
          which + "200 x 50 x 100 cm centred on plan x 300, y -150 cm (C: Y = -plan y)");
      double[] centre = {(bounds[0] + bounds[3]) / 2, (bounds[1] + bounds[4]) / 2, (bounds[2] + bounds[5]) / 2};
      assertTrianglesFaceAwayFrom(centre, primitive, which);
      assertNormalsAreUnitAndFaceAwayFrom(centre, primitive, which);
      assertEquals(mirrored ? 1 : 0, report.get("G7", "reversedGeometries"),
          which + "a mirrored piece is CULL_FRONT, so its winding is reversed (G7)");
      assertFalse(primitive.doubleSided(), which + "CULL_BACK or CULL_FRONT, no duplicate: single-sided");
    }
  }

  @Test
  @Tag("AC-10-2")
  void AC_10_2_fullyTransparentMaterialExportsNothing() {
    Home home = new Home();
    HomePieceOfFurniture piece = piece("hidden.obj", 100, 100, 100);
    home.addPieceOfFurniture(piece);
    ExportReport report = new ExportReport();

    List<ExtractedPrimitive> primitives = walk(new PhotoObjectFactory(false).createObject3D(home, piece, true),
        "furniture", false, report);

    assertTrue(primitives.isEmpty(), "a shape with transparency 1 is not exported (G5)");
    assertEquals(1, report.get("G5", "transparentShapes"));
  }

  @Test
  @Tag("AC-11-2")
  void AC_11_2_lightSourceShapesAreFlaggedAndAFullyTransparentOneIsKeptAsAnInvisibleEmitter() {
    Home home = new Home();
    HomePieceOfFurniture lamp = piece("emitters.obj", 100, 100, 100);
    home.addPieceOfFurniture(lamp);
    Node node = (Node) new PhotoObjectFactory(false).createObject3D(home, lamp, true);
    ExportReport report = new ExportReport();

    List<ExtractedPrimitive> primitives = walk(node, "furniture", false, new String[] {"bulb", "glow"}, report);

    assertEquals(3, primitives.size(), "base, bulb and glow: the transparent light-source shape is not skipped");
    int lightSources = 0;
    int transparentLightSources = 0;
    for (ExtractedPrimitive primitive : primitives) {
      float[] diffuse = primitive.material().diffuseColor();
      boolean base = diffuse[0] < 0.5f;   // emitters.mtl: base 0.2, bulb and glow 1
      assertEquals(!base, primitive.lightSource(), "only the shapes of the named materials are light sources");
      if (primitive.lightSource()) {
        lightSources++;
        if (primitive.material().transparency() == 1) {
          transparentLightSources++;
          assertArrayEquals(new float[] {1f, 0.6f, 0.3f}, diffuse, 1e-6f, "glow, emitters.mtl's d 0 material");
        }
      }
    }
    assertEquals(2, lightSources);
    assertEquals(1, transparentLightSources, "glow: transparency 1, still exported (PR:757-758)");
    assertEquals(2, report.get("G10", "lightSourceShapes"));
    assertEquals(1, report.get("G10", "invisibleEmitters"));
    assertEquals(0, report.get("G5", "transparentShapes"), "a transparent light source is no hidden shape");
  }

  @Test
  @Tag("AC-11-1")
  void AC_11_1_withoutLightSourceNamesNothingIsALightSourceAndTheTransparentShapeIsSkipped() {
    Home home = new Home();
    HomePieceOfFurniture lamp = piece("emitters.obj", 100, 100, 100);
    home.addPieceOfFurniture(lamp);
    ExportReport report = new ExportReport();

    List<ExtractedPrimitive> primitives = walk(new PhotoObjectFactory(false).createObject3D(home, lamp, true),
        "furniture", false, report);

    assertEquals(2, primitives.size(), "base and bulb; glow is fully transparent (G5)");
    for (ExtractedPrimitive primitive : primitives) {
      assertFalse(primitive.lightSource(), "no names (a lamp at power 0 or no lamp): no light source");
    }
    assertEquals(1, report.get("G5", "transparentShapes"));
    assertEquals(0, report.get("G10", "lightSourceShapes"));
    assertEquals(0, report.get("G10", "invisibleEmitters"));
  }

  @Test
  @Tag("AC-10-2")
  void AC_10_2_mirrorShapeIsMarkedMirror() {
    Home home = new Home();
    HomePieceOfFurniture piece = piece("mirror.obj", 100, 5, 100);
    home.addPieceOfFurniture(piece);

    List<ExtractedPrimitive> primitives = walk(new PhotoObjectFactory(false).createObject3D(home, piece, true),
        "furniture", false, new ExportReport());

    assertEquals(2, primitives.size(), "frame and mirror pane");
    int mirrors = 0;
    for (ExtractedPrimitive primitive : primitives) {
      if (primitive.material().mirror()) {
        mirrors++;
        assertArrayEquals(new float[] {0.9f, 0.9f, 0.9f}, primitive.material().diffuseColor(), 1e-6f,
            "the mirror is the pane named sweethome3d_window_mirror (material glass)");
      }
    }
    assertEquals(1, mirrors, "only the shape named with ModelManager.MIRROR_SHAPE_PREFIX is a mirror (G9)");
  }

  @Test
  @Tag("AC-10-2")
  void AC_10_2_nanNormalDropsTheWholeArraysNormals() {
    TriangleArray triangle = new TriangleArray(3, GeometryArray.COORDINATES | GeometryArray.NORMALS);
    triangle.setCoordinates(0, new float[] {0, 0, 0, 100, 0, 0, 0, 0, -100});
    triangle.setNormals(0, new float[] {0, 1, 0, Float.NaN, 1, 0, 0, 1, 0});
    Appearance appearance = new Appearance();
    appearance.setMaterial(new Material());
    BranchGroup root = new BranchGroup();
    root.addChild(new Shape3D(triangle, appearance));
    ExportReport report = new ExportReport();

    List<ExtractedPrimitive> primitives = walk(root, "furniture", false, report);

    assertEquals(1, primitives.size(), "the triangle is still exported");
    assertNull(primitives.get(0).normals(), "one NaN normal drops all the array's normals (G8)");
    assertEquals(9, primitives.get(0).positions().length);
    assertEquals(1, report.get("G8", "droppedNormalArrays"));
  }

  private static List<ExtractedPrimitive> walk(Object node, String itemKind, boolean ignoreTransparency,
                                               ExportReport report) {
    return walk(node, itemKind, ignoreTransparency, null, report);
  }

  private static List<ExtractedPrimitive> walk(Object node, String itemKind, boolean ignoreTransparency,
                                               String[] lightSourceMaterialNames, ExportReport report) {
    assertNotNull(node, "no 3D node");
    List<ExtractedPrimitive> primitives = new ArrayList<ExtractedPrimitive>();
    SceneGraphWalker.walk((Node)node, itemKind, ignoreTransparency, lightSourceMaterialNames, primitives::add, report);
    return primitives;
  }

  /** A piece of furniture whose model is a windowsTest resource under models/, at the given size in cm. */
  private static HomePieceOfFurniture piece(String model, float width, float depth, float height) {
    URL url = SceneGraphWalkerWinTest.class.getResource("/models/" + model);
    assertNotNull(url, "test resource models/" + model);
    return new HomePieceOfFurniture(new CatalogPieceOfFurniture(null, model, null, null, new URLContent(url),
        width, depth, height, 0, true, PieceOfFurniture.IDENTITY_ROTATION, null, true, null, null));
  }

  /** Min X, Y, Z then max X, Y, Z of every position of the primitives (C, metres); fails if there are none. */
  private static double[] bounds(List<ExtractedPrimitive> primitives) {
    assertFalse(primitives.isEmpty(), "no primitive exported");
    double[] bounds = {Double.MAX_VALUE, Double.MAX_VALUE, Double.MAX_VALUE,
                       -Double.MAX_VALUE, -Double.MAX_VALUE, -Double.MAX_VALUE};
    for (ExtractedPrimitive primitive : primitives) {
      float[] positions = primitive.positions();
      for (int i = 0; i < positions.length; i++) {
        bounds[i % 3] = Math.min(bounds[i % 3], positions[i]);
        bounds[3 + i % 3] = Math.max(bounds[3 + i % 3], positions[i]);
      }
    }
    return bounds;
  }

  /** The number of primitives whose positions all lie at height {@code z} (C, metres). */
  private static int countAtHeight(List<ExtractedPrimitive> primitives, double z) {
    int count = 0;
    for (ExtractedPrimitive primitive : primitives) {
      double[] bounds = bounds(Collections.singletonList(primitive));
      if (Math.abs(bounds[2] - z) < EPSILON && Math.abs(bounds[5] - z) < EPSILON) {
        count++;
      }
    }
    return count;
  }

  /** Every triangle's winding normal (b - a) x (c - a) points away from {@code centre}. */
  private static void assertTrianglesFaceAwayFrom(double[] centre, ExtractedPrimitive primitive, String which) {
    float[] p = primitive.positions();
    int[] indices = primitive.indices();
    for (int i = 0; i < indices.length; i += 3) {
      int a = indices[i] * 3;
      int b = indices[i + 1] * 3;
      int c = indices[i + 2] * 3;
      double[] ab = {p[b] - p[a], p[b + 1] - p[a + 1], p[b + 2] - p[a + 2]};
      double[] ac = {p[c] - p[a], p[c + 1] - p[a + 1], p[c + 2] - p[a + 2]};
      double[] winding = {ab[1] * ac[2] - ab[2] * ac[1], ab[2] * ac[0] - ab[0] * ac[2], ab[0] * ac[1] - ab[1] * ac[0]};
      double[] outward = {(p[a] + p[b] + p[c]) / 3 - centre[0], (p[a + 1] + p[b + 1] + p[c + 1]) / 3 - centre[1],
                          (p[a + 2] + p[b + 2] + p[c + 2]) / 3 - centre[2]};
      assertTrue(dot(winding, outward) > 0, which + "triangle " + i / 3 + " is wound inwards");
    }
  }

  /** Every vertex normal has length 1 and points away from {@code centre}. */
  private static void assertNormalsAreUnitAndFaceAwayFrom(double[] centre, ExtractedPrimitive primitive,
                                                          String which) {
    float[] p = primitive.positions();
    float[] n = primitive.normals();
    assertNotNull(n, which + "box.obj has normals");
    assertEquals(p.length, n.length, which + "one normal per vertex");
    for (int i = 0; i < n.length; i += 3) {
      double[] normal = {n[i], n[i + 1], n[i + 2]};
      assertEquals(1, Math.sqrt(dot(normal, normal)), 1e-6, which + "normal " + i / 3 + " length");
      double[] outward = {p[i] - centre[0], p[i + 1] - centre[1], p[i + 2] - centre[2]};
      assertTrue(dot(normal, outward) > 0, which + "normal " + i / 3 + " points inwards");
    }
  }

  private static double dot(double[] u, double[] v) {
    return u[0] * v[0] + u[1] * v[1] + u[2] * v[2];
  }
}
