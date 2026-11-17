// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.LinkedHashMap;
import java.util.Map;
import javax.media.j3d.GeometryArray;
import javax.media.j3d.IndexedGeometryArray;
import javax.media.j3d.IndexedLineArray;
import javax.media.j3d.IndexedLineStripArray;
import javax.media.j3d.IndexedQuadArray;
import javax.media.j3d.IndexedTriangleArray;
import javax.media.j3d.IndexedTriangleFanArray;
import javax.media.j3d.IndexedTriangleStripArray;
import javax.media.j3d.LineArray;
import javax.media.j3d.LineStripArray;
import javax.media.j3d.PolygonAttributes;
import javax.media.j3d.QuadArray;
import javax.media.j3d.TexCoordGeneration;
import javax.media.j3d.Texture;
import javax.media.j3d.Texture2D;
import javax.media.j3d.Transform3D;
import javax.media.j3d.TriangleArray;
import javax.media.j3d.TriangleFanArray;
import javax.media.j3d.TriangleStripArray;
import javax.vecmath.Vector3d;
import javax.vecmath.Vector4f;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

/**
 * AC-10-2 on hand-built Java 3D geometry arrays: every array class of PhotoRenderer.java:840-1180, winding (G7),
 * de-duplication (G6), the data guards (G8), generated UVs (G14) and the counters each one reports. Runs on Windows
 * (Java 3D refuses headless). Points are Java 3D centimetres, Y up; results are in C (metres, Z up).
 */
class GeometryExtractorWinTest {
  // Two 1 m squares side by side on the floor (Java 3D y = 0), each wound counter-clockwise seen from above:
  // A B C D at x 0..100 and E F G H at x 100..200, z 0..-100 (C: Y 0..1).
  private static final float[] A = {0, 0, 0};
  private static final float[] B = {100, 0, 0};
  private static final float[] C = {100, 0, -100};
  private static final float[] D = {0, 0, -100};
  private static final float[] E = {100, 0, 0};
  private static final float[] F = {200, 0, 0};
  private static final float[] G = {200, 0, -100};
  private static final float[] H = {100, 0, -100};
  private static final MaterialInput MATERIAL =
      new MaterialInput("furniture", false, true, true, new float[] {1, 1, 1}, 1, 0, null, null, null);

  @Test
  @Tag("AC-10-2")
  void AC_10_2_everyTriangleArrayClassGivesTheSameUpwardTriangles() {
    int c = GeometryArray.COORDINATES;
    Map<String, GeometryArray> arrays = new LinkedHashMap<String, GeometryArray>();
    arrays.put("TriangleArray", coordinates(new TriangleArray(12, c), A, B, C, A, C, D, E, F, G, E, G, H));
    arrays.put("QuadArray", coordinates(new QuadArray(8, c), A, B, C, D, E, F, G, H));
    arrays.put("TriangleStripArray", coordinates(new TriangleStripArray(8, c, new int[] {4, 4}),
        A, B, D, C, E, F, H, G));
    arrays.put("TriangleFanArray", coordinates(new TriangleFanArray(8, c, new int[] {4, 4}),
        A, B, C, D, E, F, G, H));
    arrays.put("IndexedTriangleArray", indexed(new IndexedTriangleArray(8, c, 12), 0, 1, 2, 0, 2, 3, 4, 5, 6, 4, 6, 7));
    arrays.put("IndexedQuadArray", indexed(new IndexedQuadArray(8, c, 8), 0, 1, 2, 3, 4, 5, 6, 7));
    arrays.put("IndexedTriangleStripArray", indexed(new IndexedTriangleStripArray(8, c, 8, new int[] {4, 4}),
        0, 1, 3, 2, 4, 5, 7, 6));
    arrays.put("IndexedTriangleFanArray", indexed(new IndexedTriangleFanArray(8, c, 8, new int[] {4, 4}),
        0, 1, 2, 3, 4, 5, 6, 7));

    for (Map.Entry<String, GeometryArray> entry : arrays.entrySet()) {
      String name = entry.getKey() + ": ";
      ExportReport report = new ExportReport();

      ExtractedPrimitive primitive = extract(entry.getValue(), PolygonAttributes.CULL_BACK, report);

      assertNotNull(primitive, name + "no primitive");
      assertEquals(12, primitive.indices().length, name + "two squares, four triangles");
      for (int t = 0; t < 4; t++) {
        assertArrayEquals(new double[] {0, 0, 1}, winding(primitive, t), 1e-6,
            name + "triangle " + t + ": area 0.5 m2, wound counter-clockwise seen from +Z (C)");
      }
      assertNull(primitive.normals(), name + "no NORMALS in the format");
      assertNull(primitive.uvs(), name + "no texture coordinates in the format");
      assertFalse(primitive.doubleSided(), name + "CULL_BACK without duplicates");
      assertEquals(0, report.get("G6", "removedTriangles"), name + "nothing to de-duplicate");
    }
  }

  @Test
  @Tag("AC-10-2")
  void AC_10_2_lineArraysGiveNoPrimitiveAndAreCounted() {
    int c = GeometryArray.COORDINATES;
    GeometryArray[] lines = {
      coordinates(new LineArray(2, c), A, B),
      coordinates(new LineStripArray(3, c, new int[] {3}), A, B, C),
      indexed(new IndexedLineArray(8, c, 2), 0, 1),
      indexed(new IndexedLineStripArray(8, c, 3, new int[] {3}), 0, 1, 2)
    };
    ExportReport report = new ExportReport();

    for (GeometryArray line : lines) {
      assertNull(extract(line, PolygonAttributes.CULL_BACK, report), line.getClass().getSimpleName());
    }

    assertEquals(4, report.get("D1", "lineGeometries"), "line geometry is skipped and counted (D1)");
  }

  @Test
  @Tag("AC-10-2")
  void AC_10_2_cullFrontReversesWindingAndCullNoneIsDoubleSided() {
    ExportReport report = new ExportReport();

    ExtractedPrimitive front = extract(square(), PolygonAttributes.CULL_FRONT, report);
    ExtractedPrimitive none = extract(square(), PolygonAttributes.CULL_NONE, report);
    ExtractedPrimitive back = extract(square(), PolygonAttributes.CULL_BACK, report);

    assertArrayEquals(new double[] {0, 0, -1}, winding(front, 0), 1e-6, "CULL_FRONT: winding reversed (G7)");
    assertArrayEquals(new double[] {0, 0, 1}, winding(none, 0), 1e-6, "CULL_NONE keeps the winding");
    assertArrayEquals(new double[] {0, 0, 1}, winding(back, 0), 1e-6, "CULL_BACK keeps the winding");
    assertEquals(1, report.get("G7", "reversedGeometries"), "one CULL_FRONT array");
    assertFalse(front.doubleSided());
    assertTrue(none.doubleSided(), "CULL_NONE: seen from both sides");
    assertFalse(back.doubleSided());
  }

  @Test
  @Tag("AC-10-2")
  void AC_10_2_reversedDuplicateIsRemovedAndMakesThePrimitiveDoubleSided() {
    GeometryArray array = coordinates(new TriangleArray(9, GeometryArray.COORDINATES), A, B, C, C, B, A, A, B, C);
    ExportReport report = new ExportReport();

    ExtractedPrimitive primitive = extract(array, PolygonAttributes.CULL_BACK, report);

    assertEquals(3, primitive.indices().length, "one triangle left");
    assertArrayEquals(new double[] {0, 0, 1}, winding(primitive, 0), 1e-6, "the first copy is kept");
    assertTrue(primitive.doubleSided(), "a reversed duplicate was removed (G6)");
    assertEquals(2, report.get("G6", "removedTriangles"), "one reversed and one identical copy");
    assertEquals(1, report.get("G6", "doubleSidedPrimitives"));
  }

  @Test
  @Tag("AC-10-2")
  void AC_10_2_aReversedCopyThatMetresMakeIdenticalIsRemoved() {
    // Golden homes (Porch light, Wall spotlight) hold copies of a face whose model vertices differ in the sixth
    // decimal: one float apart in Java 3D centimetres, the same float once in metres. The file must not hold both.
    float x = 949.2215f;
    float next = Math.nextUp(x);
    assertEquals((float) (x / 100.0), (float) (next / 100.0), "the premise: two centimetre floats, one metre float");
    float[] corner = {x, 0, 0};
    float[] nearCorner = {next, 0, 0};
    float[] b = {x + 100, 0, 0};
    float[] c = {x + 100, 0, -100};
    GeometryArray array = coordinates(new TriangleArray(6, GeometryArray.COORDINATES), corner, b, c, c, b, nearCorner);
    ExportReport report = new ExportReport();

    ExtractedPrimitive primitive = extract(array, PolygonAttributes.CULL_BACK, report);

    assertEquals(3, primitive.indices().length, "one triangle left: the reversed copy is the same in the file");
    assertTrue(primitive.doubleSided(), "a reversed duplicate was removed (G6)");
    assertEquals(1, report.get("G6", "removedTriangles"));
  }

  @Test
  @Tag("AC-10-2")
  void AC_10_2_normalsAndUvsWithTheirOwnIndicesAreDeIndexedUnderAScaledTransform() {
    IndexedTriangleArray array = new IndexedTriangleArray(4,
        GeometryArray.COORDINATES | GeometryArray.NORMALS | GeometryArray.TEXTURE_COORDINATE_2, 6);
    array.setCoordinates(0, concat(A, B, C, D));
    array.setCoordinateIndices(0, new int[] {0, 1, 2, 0, 2, 3});
    // One up normal used by every corner; the other three are zero and unreferenced, so they must not drop it.
    array.setNormals(0, new float[] {0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0});
    array.setNormalIndices(0, new int[] {0, 0, 0, 0, 0, 0});
    float[] texCoords = {0, 0, 1, 0, 1, 1, 0, 1};
    int[] texCoordIndices = {3, 2, 1, 3, 1, 0};
    array.setTextureCoordinates(0, 0, texCoords);
    array.setTextureCoordinateIndices(0, 0, texCoordIndices);
    Transform3D transform = new Transform3D();
    transform.setScale(new Vector3d(2, 1, 3));
    transform.setTranslation(new Vector3d(10, 20, 30));
    ExportReport report = new ExportReport();

    ExtractedPrimitive primitive = GeometryExtractor.extract(array, transform,
        new ShapeState(PolygonAttributes.CULL_BACK, false, null, new Transform3D(), MATERIAL), report);

    int[] coordinateIndices = {0, 1, 2, 0, 2, 3};
    float[][] corners = {A, B, C, D};
    assertArrayEquals(new int[] {0, 1, 2, 3, 4, 5}, primitive.indices(), "one vertex per corner (PR:1087-1122)");
    for (int k = 0; k < 6; k++) {
      float[] j3d = corners[coordinateIndices[k]];
      double x = 2 * j3d[0] + 10;
      double y = j3d[1] + 20;
      double z = 3 * j3d[2] + 30;
      assertArrayEquals(new float[] {(float)(x / 100), (float)(-z / 100), (float)(y / 100)},
          slice(primitive.positions(), k, 3), 1e-6f, "corner " + k + " position in C");
      assertArrayEquals(new float[] {0, 0, 1}, slice(primitive.normals(), k, 3), 1e-6f,
          "corner " + k + " normal: still up, unit length, in C");
      assertArrayEquals(new float[] {texCoords[2 * texCoordIndices[k]], 1 - texCoords[2 * texCoordIndices[k] + 1]},
          slice(primitive.uvs(), k, 2), 1e-6f, "corner " + k + " UV by its own index, v = 1 - t");
    }
    assertEquals(0, report.get("G8", "droppedNormalArrays"));
  }

  @Test
  @Tag("AC-10-2")
  void AC_10_2_generatedUvsComeFromUntransformedVerticesThenTheTextureTransformThenTheVFlip() {
    GeometryArray array = coordinates(new TriangleArray(3, GeometryArray.COORDINATES), A, B, C);
    TexCoordGeneration generation = new TexCoordGeneration(TexCoordGeneration.OBJECT_LINEAR,
        TexCoordGeneration.TEXTURE_COORDINATE_2, new Vector4f(0.01f, 0, 0, 0), new Vector4f(0, 0, -0.01f, 0));
    Transform3D textureTransform = new Transform3D();
    textureTransform.setScale(2);
    Transform3D placement = new Transform3D();
    placement.setTranslation(new Vector3d(500, 0, 0));

    ExtractedPrimitive primitive = GeometryExtractor.extract(array, placement,
        new ShapeState(PolygonAttributes.CULL_BACK, false, generation, textureTransform, MATERIAL), new ExportReport());

    // A (0, 0) -> (0, 0) -> (0, 1); B (1, 0) -> (2, 0) -> (2, 1); C (1, 1) -> (2, 2) -> (2, -1)  (G14)
    assertArrayEquals(new float[] {0, 1, 2, 1, 2, -1}, primitive.uvs(), 1e-6f);
    assertEquals(5, primitive.positions()[0], 1e-6, "the placement moved the vertices, not the UVs");
  }

  @Test
  @Tag("AC-10-2")
  void AC_10_2_hugeUvsAreDroppedWithTheTexture() {
    Texture texture = new Texture2D();
    MaterialInput textured = new MaterialInput("furniture", false, true, true, new float[] {1, 1, 1}, 1, 0, null,
        null, texture);
    ShapeState state = new ShapeState(PolygonAttributes.CULL_BACK, false, null, new Transform3D(), textured);
    int format = GeometryArray.COORDINATES | GeometryArray.TEXTURE_COORDINATE_2;
    GeometryArray huge = coordinates(new TriangleArray(3, format), A, B, C);
    huge.setTextureCoordinates(0, 0, new float[] {0, 0, 2E9f, 0, 1, 1});
    GeometryArray sane = coordinates(new TriangleArray(3, format), A, B, C);
    sane.setTextureCoordinates(0, 0, new float[] {0, 0, 1, 0, 1, 1});
    ExportReport report = new ExportReport();

    ExtractedPrimitive dropped = GeometryExtractor.extract(huge, new Transform3D(), state, report);
    ExtractedPrimitive kept = GeometryExtractor.extract(sane, new Transform3D(), state, report);

    assertNull(dropped.uvs(), "a UV above 1E9 drops the array's UVs (G8)");
    assertNull(dropped.material().texture(), "... and the texture they would map");
    assertTrue(dropped.material().textured(), "SH3D still draws the shape textured, so it never maps to glass");
    assertEquals(3, dropped.indices().length, "the triangle stays");
    assertSame(texture, kept.material().texture(), "sane UVs keep the texture");
    assertArrayEquals(new float[] {0, 1, 1, 1, 1, 0}, kept.uvs(), 1e-6f);
    assertEquals(1, report.get("G8", "droppedUvArrays"));
  }

  private static ExtractedPrimitive extract(GeometryArray array, int cullFace, ExportReport report) {
    return GeometryExtractor.extract(array, new Transform3D(),
        new ShapeState(cullFace, false, null, new Transform3D(), MATERIAL), report);
  }

  /** The first square (A B C, A C D) as a TriangleArray. */
  private static GeometryArray square() {
    return coordinates(new TriangleArray(6, GeometryArray.COORDINATES), A, B, C, A, C, D);
  }

  private static GeometryArray coordinates(GeometryArray array, float[]... points) {
    array.setCoordinates(0, concat(points));
    return array;
  }

  /** {@code array} over the eight points A to H, with the given coordinate indices. */
  private static GeometryArray indexed(IndexedGeometryArray array, int... indices) {
    array.setCoordinates(0, concat(A, B, C, D, E, F, G, H));
    array.setCoordinateIndices(0, indices);
    return array;
  }

  private static float[] concat(float[]... points) {
    float[] all = new float[points.length * 3];
    for (int i = 0; i < points.length; i++) {
      System.arraycopy(points[i], 0, all, i * 3, 3);
    }
    return all;
  }

  private static float[] slice(float[] values, int vertex, int size) {
    float[] slice = new float[size];
    System.arraycopy(values, vertex * size, slice, 0, size);
    return slice;
  }

  /** The winding normal (b - a) x (c - a) of triangle {@code t}; its length is twice the triangle's area. */
  private static double[] winding(ExtractedPrimitive primitive, int t) {
    float[] p = primitive.positions();
    int a = primitive.indices()[3 * t] * 3;
    int b = primitive.indices()[3 * t + 1] * 3;
    int c = primitive.indices()[3 * t + 2] * 3;
    double[] ab = {p[b] - p[a], p[b + 1] - p[a + 1], p[b + 2] - p[a + 2]};
    double[] ac = {p[c] - p[a], p[c + 1] - p[a + 1], p[c + 2] - p[a + 2]};
    return new double[] {ab[1] * ac[2] - ab[2] * ac[1], ab[2] * ac[0] - ab[0] * ac[2], ab[0] * ac[1] - ab[1] * ac[0]};
  }
}
