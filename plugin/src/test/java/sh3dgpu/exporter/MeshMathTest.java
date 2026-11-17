// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.Arrays;
import javax.media.j3d.Transform3D;
import javax.vecmath.Point3f;
import javax.vecmath.TexCoord2f;
import javax.vecmath.Vector3d;
import javax.vecmath.Vector3f;
import javax.vecmath.Vector4f;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

/** G7 (winding, normals) and G14 (generated UVs, baked texture transform), in Java 3D space. */
class MeshMathTest {
  private static final float EPS = 1e-6f;

  private static Transform3D scale(double x, double y, double z) {
    Transform3D transform = new Transform3D();
    transform.setScale(new Vector3d(x, y, z));
    return transform;
  }

  private static double length(float[] normals, int vector) {
    int i = vector * 3;
    return Math.sqrt((double) normals[i] * normals[i] + (double) normals[i + 1] * normals[i + 1]
        + (double) normals[i + 2] * normals[i + 2]);
  }

  /** True if {@code triangle} is a cyclic rotation of {@code expected}. */
  private static boolean isRotationOf(int[] expected, int[] triangle) {
    for (int shift = 0; shift < 3; shift++) {
      if (triangle[0] == expected[shift] && triangle[1] == expected[(shift + 1) % 3]
          && triangle[2] == expected[(shift + 2) % 3]) {
        return true;
      }
    }
    return false;
  }

  /** Unnormalised (b - a) x (c - a): the side of the triangle the winding makes the front. */
  private static double[] faceNormal(float[] p, int a, int b, int c) {
    double[] u = {p[b * 3] - p[a * 3], p[b * 3 + 1] - p[a * 3 + 1], p[b * 3 + 2] - p[a * 3 + 2]};
    double[] v = {p[c * 3] - p[a * 3], p[c * 3 + 1] - p[a * 3 + 1], p[c * 3 + 2] - p[a * 3 + 2]};
    return new double[] {u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]};
  }

  private static double dot(double[] a, float[] normals, int vector) {
    return a[0] * normals[vector * 3] + a[1] * normals[vector * 3 + 1] + a[2] * normals[vector * 3 + 2];
  }

  // ---- normals ----

  @Test
  @Tag("AC-10-2")
  void AC_10_2_nonUniformScaleUsesTheInverseTransposeNotThePositionTransform() {
    // Scale (2, 1, 0.5): normals go by diag(0.5, 1, 2), not diag(2, 1, 0.5) as SH3D's exportNormal does.
    float c = (float) (1 / Math.sqrt(3));
    float[] normals = {c, c, c};

    MeshMath.transformNormals(scale(2, 1, 0.5), normals, false);

    double norm = Math.sqrt(0.5 * 0.5 + 1 + 2 * 2);
    assertArrayEquals(new float[] {(float) (0.5 / norm), (float) (1 / norm), (float) (2 / norm)}, normals, EPS);
    assertEquals(1.0, length(normals, 0), 1e-6);
  }

  @Test
  @Tag("AC-10-2")
  void AC_10_2_backFaceNormalFlipNegatesBeforeTheTransform() {
    float[] flipped = {0, 0, 1};
    MeshMath.transformNormals(new Transform3D(), flipped, true);
    assertArrayEquals(new float[] {0, 0, -1}, flipped, EPS);

    // With a scale the flipped normal must still come out unit and exactly opposite.
    float[] plain = {1, 1, 0};
    float[] flippedScaled = {1, 1, 0};
    MeshMath.transformNormals(scale(2, 1, 1), plain, false);
    MeshMath.transformNormals(scale(2, 1, 1), flippedScaled, true);
    assertArrayEquals(new float[] {-plain[0], -plain[1], -plain[2]}, flippedScaled, EPS);
  }

  @Test
  void aRotationTurnsNormalsAndTranslationIsIgnored() {
    Transform3D transform = new Transform3D();
    transform.rotY(Math.PI / 2);
    transform.setTranslation(new Vector3d(100, 200, 300));
    float[] normals = {1, 0, 0, 0, 1, 0};

    MeshMath.transformNormals(transform, normals, false);

    // rotY(90 degrees) maps +x to -z and leaves +y alone.
    assertArrayEquals(new float[] {0, 0, -1, 0, 1, 0}, normals, EPS);
  }

  @Test
  void everyNormalIsTransformedOnItsOwnAndLeftUnitLength() {
    float[] normals = {3, 0, 0, 0, 0, -5, 1, 1, 1};

    MeshMath.transformNormals(scale(4, 4, 4), normals, false);

    assertArrayEquals(new float[] {1, 0, 0, 0, 0, -1}, Arrays.copyOf(normals, 6), EPS);
    assertEquals(1.0, length(normals, 2), 1e-6);
  }

  @Test
  @Tag("AC-10-2")
  void AC_10_2_mirroredTransformKeepsNormalOutwardWithReversedWinding() {
    // SH3D mirrors a model with a negative scale and compensates with CULL_FRONT, which G7 turns into
    // reversed winding. The exported normal (inverse transpose) and that reversed winding must agree.
    Transform3D mirror = scale(-1, 1, 1);
    float[] positions = {0, 0, 0, 1, 0, 0, 0, 1, 0}; // faces +z, normal (0, 0, 1)
    float[] mirrored = new float[9];
    for (int i = 0; i < 3; i++) {
      Point3f p = new Point3f(positions[i * 3], positions[i * 3 + 1], positions[i * 3 + 2]);
      mirror.transform(p);
      mirrored[i * 3] = p.x;
      mirrored[i * 3 + 1] = p.y;
      mirrored[i * 3 + 2] = p.z;
    }
    float[] normals = {0, 0, 1, 0, 0, 1, 0, 0, 1};
    MeshMath.transformNormals(mirror, normals, false);
    int[] indices = {0, 1, 2};

    double[] before = faceNormal(mirrored, indices[0], indices[1], indices[2]);
    assertTrue(dot(before, normals, 0) < 0, "mirroring alone flips the face away from its normal");

    MeshMath.reverseWinding(indices);

    double[] after = faceNormal(mirrored, indices[0], indices[1], indices[2]);
    assertTrue(dot(after, normals, 0) > 0, "reversed winding faces along the normal again");
    assertEquals(1.0, length(normals, 0), 1e-6);
  }

  @Test
  void aMirrorFlipsAnObliqueNormalLikeAPositionDoes() {
    // Mirror in x: the outward normal of a face on the mirrored side must point to -x.
    float[] normals = {1, 1, 0};

    MeshMath.transformNormals(scale(-1, 1, 1), normals, false);

    float s = (float) Math.sqrt(0.5);
    assertArrayEquals(new float[] {-s, s, 0}, normals, EPS);
  }

  @Test
  void aZeroLengthOrNaNNormalDoesNotThrowAndStaysDegenerate() {
    float[] zero = {0, 0, 0};
    float[] nan = {Float.NaN, 1, 0};
    float[] infinite = {Float.POSITIVE_INFINITY, 0, 0};

    MeshMath.transformNormals(scale(2, 1, 0.5), zero, false);
    MeshMath.transformNormals(scale(2, 1, 0.5), nan, true);
    MeshMath.transformNormals(scale(2, 1, 0.5), infinite, false);

    assertArrayEquals(new float[] {0, 0, 0}, zero, 0);
    assertFalse(GeometryGuards.normalsUsable(zero));
    assertFalse(GeometryGuards.normalsUsable(nan));
    assertFalse(GeometryGuards.normalsUsable(infinite));
  }

  @Test
  void aSingularTransformFallsBackToTransformingLikePositionsThenNormalising() {
    // Scale (1, 0, 1) flattens y; the inverse transpose does not exist. Fallback is SH3D's own
    // exportNormal (APR:343) followed by normalisation.
    float[] normals = {3, 5, 4, 0, 1, 0};

    MeshMath.transformNormals(scale(1, 0, 1), normals, false);

    assertArrayEquals(new float[] {0.6f, 0, 0.8f}, Arrays.copyOf(normals, 3), EPS);
    // (0, 1, 0) is flattened to the zero vector: it stays degenerate, GeometryGuards will drop the array.
    assertArrayEquals(new float[] {0, 0, 0}, Arrays.copyOfRange(normals, 3, 6), 0);
    assertFalse(GeometryGuards.normalsUsable(normals));
  }

  @Test
  void aRotatedSingularTransformStillTakesTheFallbackDespiteRoundingNoise() {
    // R1 * scale(0, 1, 1) * R2 is singular, but for most angles its computed determinant is rounding
    // noise (about 1e-17), not exactly 0; the fallback must not depend on an exact zero.
    for (int step = 1; step <= 25; step++) {
      Transform3D singular = new Transform3D();
      singular.rotY(0.11 * step);
      Transform3D part = new Transform3D();
      part.rotZ(0.37 * step);
      singular.mul(part);
      singular.mul(scale(0, 1, 1));
      part.rotX(0.23 * step);
      singular.mul(part);
      part.rotY(0.51 * step);
      singular.mul(part);
      float[] normals = {1, 2, 3};
      Vector3f like = new Vector3f(1, 2, 3);
      singular.transform(like);
      like.normalize();

      MeshMath.transformNormals(singular, normals, false);

      assertArrayEquals(new float[] {like.x, like.y, like.z}, normals, 1e-5f, "step " + step);
    }
  }

  @Test
  void anAllZeroScaleDoesNotThrow() {
    float[] normals = {0, 1, 0, 1, 0, 0};

    MeshMath.transformNormals(scale(0, 0, 0), normals, false);

    assertArrayEquals(new float[] {0, 0, 0, 0, 0, 0}, normals, 0);
  }

  @Test
  void normalsThatAreNotWholeVectorsAreRejected() {
    assertThrows(IllegalArgumentException.class,
        () -> MeshMath.transformNormals(new Transform3D(), new float[] {0, 1, 0, 0}, false));
  }

  // ---- winding ----

  @Test
  @Tag("AC-10-2")
  void AC_10_2_reverseWindingReversesEachTriangleInPlace() {
    int[] indices = {0, 1, 2, 3, 4, 5};

    MeshMath.reverseWinding(indices);

    assertEquals(6, indices.length);
    assertTrue(isRotationOf(new int[] {0, 2, 1}, new int[] {indices[0], indices[1], indices[2]}),
        "first triangle reversed: " + Arrays.toString(indices));
    assertTrue(isRotationOf(new int[] {3, 5, 4}, new int[] {indices[3], indices[4], indices[5]}),
        "second triangle reversed: " + Arrays.toString(indices));
    // SH3D swaps vertices 1 and 3 (APR:389-394): the exact result is (2, 1, 0).
    assertArrayEquals(new int[] {2, 1, 0, 5, 4, 3}, indices);
  }

  @Test
  void reversingTwiceRestoresTheOriginalOrder() {
    int[] indices = {7, 8, 9, 1, 2, 3};
    MeshMath.reverseWinding(indices);
    MeshMath.reverseWinding(indices);
    assertArrayEquals(new int[] {7, 8, 9, 1, 2, 3}, indices);
  }

  @Test
  void reverseWindingRejectsIndicesThatAreNotWholeTriangles() {
    assertThrows(IllegalArgumentException.class, () -> MeshMath.reverseWinding(new int[] {0, 1, 2, 3}));
  }

  // ---- UVs ----

  @Test
  void generatedUvEvaluatesTheTwoObjectLinearPlanes() {
    Vector4f planeS = new Vector4f(0.01f, 0, 0, 0.5f);
    Vector4f planeT = new Vector4f(0, 0.02f, 0.03f, 0.25f);

    TexCoord2f uv = MeshMath.generatedUv(100, 50, 10, planeS, planeT);

    assertEquals(100 * 0.01f + 0.5f, uv.x, EPS);
    assertEquals(50 * 0.02f + 10 * 0.03f + 0.25f, uv.y, EPS);
  }

  @Test
  void textureTransformLeavesUvsAloneForTheIdentity() {
    float[] uvs = {0.25f, 0.5f, 3, 4};
    MeshMath.textureTransform(new Transform3D(), uvs);
    assertArrayEquals(new float[] {0.25f, 0.5f, 3, 4}, uvs, 0);
  }

  @Test
  void textureTransformAppliesScaleAndTranslationToEveryUvPairInPlace() {
    Transform3D transform = scale(2, 2, 1);
    transform.setTranslation(new Vector3d(1, -1, 0));
    float[] uvs = {0.25f, 0.5f, 1, 0};

    MeshMath.textureTransform(transform, uvs);

    assertArrayEquals(new float[] {1.5f, 0f, 3, -1}, uvs, EPS);
  }

  @Test
  void textureTransformAppliesARotation() {
    Transform3D transform = new Transform3D();
    transform.rotZ(Math.PI / 2);
    float[] uvs = {1, 0};

    MeshMath.textureTransform(transform, uvs);

    assertArrayEquals(new float[] {0, 1}, uvs, EPS);
  }

  @Test
  void textureTransformRejectsAnOddNumberOfValues() {
    assertThrows(IllegalArgumentException.class, () -> MeshMath.textureTransform(new Transform3D(), new float[3]));
  }

  @Test
  @Tag("AC-10-2")
  void AC_10_2_toGltfVMapsTheJava3DTUpsideDown() {
    float[] uvs = {0.5f, 0.25f, 2f, 1f, -1f, 0f};

    MeshMath.toGltfV(uvs);

    // v = 1 - t; u is untouched.
    assertArrayEquals(new float[] {0.5f, 0.75f, 2f, 0f, -1f, 1f}, uvs, 0);
  }

  @Test
  void toGltfVRejectsAnOddNumberOfValues() {
    assertThrows(IllegalArgumentException.class, () -> MeshMath.toGltfV(new float[3]));
  }
}
