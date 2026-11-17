// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
// Derived from Sweet Home 3D (c) Space Mushrooms, GPL-2.0-or-later; see the citations below.
package sh3dgpu.exporter;

import javax.media.j3d.Transform3D;
import javax.vecmath.Matrix4d;
import javax.vecmath.Point3f;
import javax.vecmath.TexCoord2f;
import javax.vecmath.Vector4f;

/**
 * The pure per-vertex rules of one geometry array: normals (G7), winding (G7), generated UVs and the
 * baked texture transform (G14), and the glTF {@code v} flip. Everything works in Java 3D space (centimetres,
 * Y up) on whatever space the given transform maps into; converting to the contract frame is
 * {@link AxisConvention}'s job and happens after these helpers. Arrays are changed in place.
 *
 * <p>Each copied method cites its source as {@code vendor/...:LINES} (GPL attribution); {@code APR:} and
 * {@code PR:} in the text abbreviate AbstractPhotoRenderer.java and PhotoRenderer.java in that folder.
 */
public final class MeshMath {
  /** A 3x3 whose determinant is below this fraction of the product of its row lengths is singular. */
  private static final double SINGULAR_RATIO = 1e-12;

  private MeshMath() {
  }

  /**
   * Transforms the normals of one geometry array into the space {@code transform} maps into, and
   * normalises them, in place. Three floats (x, y, z) per normal.
   *
   * <p>Source: {@code exportNormal} in
   * vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/AbstractPhotoRenderer.java:336-348. The
   * back-face flip is copied from lines 340-342; the transform at line 343 is replaced, as follows.
   *
   * <p>Order: negate each normal first if {@code backFaceNormalFlip} (APR:340-342). SH3D then multiplies
   * the normal by the matrix like a position (APR:343), which bends it under a non-uniform scale and
   * leaves it non-unit; glTF needs unit normals that stay perpendicular to the surface. So here the
   * normal is multiplied by the inverse transpose of the upper 3x3 of {@code transform} (translation does
   * not apply to a direction) and then normalised. The sign of the determinant is kept, so under a
   * mirror (negative determinant, {@code modelMirrored}) the normal mirrors like the surface does and
   * stays outward. Winding is a separate step ({@link #reverseWinding}): SH3D compensates a mirror with
   * {@code CULL_FRONT}.
   *
   * <p>Degenerate input never throws. A zero-length, NaN or infinite normal stays degenerate (a zero
   * vector stays zero, a NaN or infinite component stays non-finite); {@link GeometryGuards#normalsUsable}
   * then drops the whole array's normals. A <em>singular</em> 3x3 (a zero scale, or a determinant
   * below 1e-12 of the product of its row lengths, which also covers rounding noise) has no inverse
   * transpose, so the fallback is SH3D's own behaviour: transform like a position (APR:343), then
   * normalise. A normal the matrix flattens to zero stays zero.
   *
   * @throws IllegalArgumentException if {@code normals.length} is not a multiple of 3
   */
  public static void transformNormals(Transform3D transform, float[] normals, boolean backFaceNormalFlip) {
    if (normals.length % 3 != 0) {
      throw new IllegalArgumentException("normals.length " + normals.length + " is not a multiple of 3");
    }
    Matrix4d matrix = new Matrix4d();
    transform.get(matrix);
    double[] m = {
      matrix.m00, matrix.m01, matrix.m02,
      matrix.m10, matrix.m11, matrix.m12,
      matrix.m20, matrix.m21, matrix.m22
    };
    // Cofactor matrix: the inverse transpose is cofactor / det, so its direction is sign(det) * cofactor.
    double[] cofactor = {
      m[4] * m[8] - m[5] * m[7], m[5] * m[6] - m[3] * m[8], m[3] * m[7] - m[4] * m[6],
      m[2] * m[7] - m[1] * m[8], m[0] * m[8] - m[2] * m[6], m[1] * m[6] - m[0] * m[7],
      m[1] * m[5] - m[2] * m[4], m[2] * m[3] - m[0] * m[5], m[0] * m[4] - m[1] * m[3]
    };
    double determinant = m[0] * cofactor[0] + m[1] * cofactor[1] + m[2] * cofactor[2];
    double rowLengths = rowLength(m, 0) * rowLength(m, 3) * rowLength(m, 6);
    // Written so that NaN entries also take the fallback.
    boolean regular = Math.abs(determinant) > SINGULAR_RATIO * rowLengths && rowLengths > 0;
    double[] applied = regular ? cofactor : m;
    double sign = regular && determinant < 0 ? -1 : 1;

    for (int i = 0; i < normals.length; i += 3) {
      double x = normals[i];
      double y = normals[i + 1];
      double z = normals[i + 2];
      if (backFaceNormalFlip) {
        x = -x;
        y = -y;
        z = -z;
      }
      double tx = sign * (applied[0] * x + applied[1] * y + applied[2] * z);
      double ty = sign * (applied[3] * x + applied[4] * y + applied[5] * z);
      double tz = sign * (applied[6] * x + applied[7] * y + applied[8] * z);
      double length = Math.sqrt(tx * tx + ty * ty + tz * tz);
      if (length > 0 && !Double.isInfinite(length)) {
        tx /= length;
        ty /= length;
        tz /= length;
      }
      normals[i] = (float) tx;
      normals[i + 1] = (float) ty;
      normals[i + 2] = (float) tz;
    }
  }

  private static double rowLength(double[] m, int row) {
    return Math.sqrt(m[row] * m[row] + m[row + 1] * m[row + 1] + m[row + 2] * m[row + 2]);
  }

  /**
   * Reverses the winding of every triangle in place, as SH3D does for {@code CULL_FRONT} geometry (G7).
   *
   * <p>Source: the {@code CULL_FRONT} swap in
   * vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/AbstractPhotoRenderer.java:389-394
   * ({@code exportIndexedTriangle}) and :439-444 ({@code exportTriangle}). The first and third vertex of
   * each triple swap, so (a, b, c) becomes (c, b, a). Normal and UV indices follow the vertex indices in
   * SH3D; here positions, normals and UVs share one index, so this is the whole step. Call it before
   * {@link TriangleDeduplicator#dedupe}, as SH3D reverses before its duplicate test.
   *
   * @throws IllegalArgumentException if {@code indices.length} is not a multiple of 3
   */
  public static void reverseWinding(int[] indices) {
    if (indices.length % 3 != 0) {
      throw new IllegalArgumentException("indices.length " + indices.length + " is not a multiple of 3");
    }
    for (int i = 0; i < indices.length; i += 3) {
      int tmp = indices[i];
      indices[i] = indices[i + 2];
      indices[i + 2] = tmp;
    }
  }

  /**
   * The texture coordinates generated for the vertex (x, y, z) from the planes S and T of an
   * {@code OBJECT_LINEAR} {@code TexCoordGeneration} (G14), as described in its javadoc: u = plane S
   * evaluated at the point, v = plane T.
   *
   * <p>Source: {@code generateTextureCoordinates} in
   * vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/AbstractPhotoRenderer.java:291-296. The vertex
   * is the untransformed vertex coordinate of the geometry array, as at PhotoRenderer.java:938-946 and
   * 970-977.
   */
  public static TexCoord2f generatedUv(float x, float y, float z, Vector4f planeS, Vector4f planeT) {
    return new TexCoord2f(x * planeS.x + y * planeS.y + z * planeS.z + planeS.w,
        x * planeT.x + y * planeT.y + z * planeT.z + planeT.w);
  }

  /**
   * Bakes the appearance's texture transform into the UVs, in place (G14): each (u, v) pair becomes the
   * x and y of {@code transform} applied to the point (u, v, 0), translation included. An identity
   * transform leaves the UVs alone.
   *
   * <p>Source: {@code exportTextureCoordinates} in
   * vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/AbstractPhotoRenderer.java:353-366 (the
   * identity test is at line 357); here for a whole array of UVs instead of one vertex.
   *
   * @param uvs two floats (u, v) per vertex, in Java 3D's convention (t up)
   * @throws IllegalArgumentException if {@code uvs.length} is odd
   */
  public static void textureTransform(Transform3D transform, float[] uvs) {
    requirePairs(uvs);
    if (transform.getBestType() == Transform3D.IDENTITY) {
      return;
    }
    Point3f point = new Point3f();
    for (int i = 0; i < uvs.length; i += 2) {
      point.set(uvs[i], uvs[i + 1], 0);
      transform.transform(point);
      uvs[i] = point.x;
      uvs[i + 1] = point.y;
    }
  }

  /**
   * Converts Java 3D texture coordinates to glTF's, in place: Java 3D's {@code t} runs up the image and
   * glTF's {@code v} runs down, so {@code v = 1 - t}; {@code u} is unchanged. Apply it after
   * {@link #generatedUv} and {@link #textureTransform}, as the last UV step.
   *
   * @param uvs two floats (u, t) per vertex
   * @throws IllegalArgumentException if {@code uvs.length} is odd
   */
  public static void toGltfV(float[] uvs) {
    requirePairs(uvs);
    for (int i = 1; i < uvs.length; i += 2) {
      uvs[i] = 1f - uvs[i];
    }
  }

  private static void requirePairs(float[] uvs) {
    if (uvs.length % 2 != 0) {
      throw new IllegalArgumentException("uvs.length " + uvs.length + " is not a multiple of 2");
    }
  }
}
