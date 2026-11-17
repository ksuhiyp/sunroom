// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
// The equality rule is derived from Sweet Home 3D (c) Space Mushrooms, GPL-2.0-or-later; see the citations below.
package sh3dgpu.exporter;

import java.util.Arrays;
import java.util.HashMap;
import java.util.Map;

/**
 * G6: removes identical and opposite-facing triangles from one Java 3D geometry array.
 *
 * <p>SH3D's photo renderer does this because SunFlow renders a face and its opposite wrongly
 * (vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/PhotoRenderer.java:891-895). It keeps a
 * set of the triangles already written per geometry array, so the scope is <em>one call per Java 3D
 * geometry array</em>: a duplicate in a different array is kept. The Sunroom exporter keeps the
 * removal (audit G6) and reports whether an opposite face was removed, so the material can be marked
 * double-sided: a thin part whose two faces were both in the array must stay visible from both sides.
 *
 * <p>Equality copies {@code AbstractPhotoRenderer.Triangle}
 * (vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/AbstractPhotoRenderer.java:459-505, equality
 * at 483-504, hash at 472-481): two triangles are copies when their three corner <em>coordinates</em>
 * (not vertex indices) match exactly, float for float, in the same order or in any of the three
 * rotations of the reversed order. The same winding in a different rotation, such as (B, C, A) after
 * (A, B, C), is <em>not</em> a duplicate (APR:499-501 requires the same corner order). Differences from
 * the original: the original copies the three points into three arrays per triangle; this class
 * keeps the three vertex indices and reads the coordinates from {@code positions}, so a large array
 * costs one small object per triangle instead of four (Review Focus 4, SH3D's 2 GB heap). The first
 * of two equal triangles is kept, as in the original.
 *
 * <p>In SH3D the {@code CULL_FRONT} reversal happens before this test
 * (APR:389-394, 439-444), so the caller reverses the winding ({@link MeshMath#reverseWinding}) first and
 * then calls {@link #dedupe}.
 */
public final class TriangleDeduplicator {
  private TriangleDeduplicator() {
  }

  /** The triangles that remain, and what was removed. */
  public static final class Result {
    private final int[] indices;
    private final int removedIdentical;
    private final int removedReversed;

    Result(int[] indices, int removedIdentical, int removedReversed) {
      this.indices = indices;
      this.removedIdentical = removedIdentical;
      this.removedReversed = removedReversed;
    }

    /** The kept triangles, three vertex indices each, in their input order. Not a copy. */
    public int[] indices() {
      return indices;
    }

    /** Triangles removed because an earlier one had the same corners in the same order. */
    public int removedIdentical() {
      return removedIdentical;
    }

    /** Triangles removed because an earlier one had the same corners in reversed order. */
    public int removedReversed() {
      return removedReversed;
    }

    /** True if an opposite-facing triangle was removed: the material should be double-sided. */
    public boolean doubleSided() {
      return removedReversed > 0;
    }
  }

  /**
   * De-duplicates the triangles of one geometry array.
   *
   * @param positions vertex coordinates, three floats (x, y, z) per vertex
   * @param indices triangles as vertex indices into {@code positions}, three per triangle; not changed
   * @throws IllegalArgumentException if {@code indices.length} is not a multiple of 3
   */
  public static Result dedupe(float[] positions, int[] indices) {
    if (indices.length % 3 != 0) {
      throw new IllegalArgumentException("indices.length " + indices.length + " is not a multiple of 3");
    }
    int triangleCount = indices.length / 3;
    Map<Corners, Corners> seen = new HashMap<Corners, Corners>(Math.max(16, triangleCount * 4 / 3 + 1));
    int[] kept = new int[indices.length];
    int keptLength = 0;
    int removedIdentical = 0;
    int removedReversed = 0;
    for (int i = 0; i < indices.length; i += 3) {
      Corners triangle = new Corners(positions, indices[i], indices[i + 1], indices[i + 2]);
      Corners earlier = seen.get(triangle);
      if (earlier == null) {
        seen.put(triangle, triangle);
        kept[keptLength++] = indices[i];
        kept[keptLength++] = indices[i + 1];
        kept[keptLength++] = indices[i + 2];
      } else if (earlier.sameOrderAs(triangle)) {
        removedIdentical++;
      } else {
        removedReversed++;
      }
    }
    int[] result = keptLength == kept.length ? kept : Arrays.copyOf(kept, keptLength);
    return new Result(result, removedIdentical, removedReversed);
  }

  /** A triangle by the coordinates of its corners; equality as {@code AbstractPhotoRenderer.Triangle}. */
  private static final class Corners {
    private final float[] positions;
    private final int index1;
    private final int index2;
    private final int index3;

    Corners(float[] positions, int index1, int index2, int index3) {
      this.positions = positions;
      this.index1 = index1;
      this.index2 = index2;
      this.index3 = index3;
    }

    /** True if corner {@code a} of this triangle and corner {@code b} of {@code other} match exactly. */
    private boolean samePoint(int a, Corners other, int b) {
      int i = a * 3;
      int j = b * 3;
      // Float.floatToIntBits is what Arrays.equals(float[], float[]) compares in the original.
      return Float.floatToIntBits(positions[i]) == Float.floatToIntBits(other.positions[j])
          && Float.floatToIntBits(positions[i + 1]) == Float.floatToIntBits(other.positions[j + 1])
          && Float.floatToIntBits(positions[i + 2]) == Float.floatToIntBits(other.positions[j + 2]);
    }

    /** The identical corners in the identical order (APR:499-501). */
    boolean sameOrderAs(Corners t) {
      return samePoint(index1, t, t.index1) && samePoint(index2, t, t.index2) && samePoint(index3, t, t.index3);
    }

    /** {@code Arrays.hashCode(float[] {x, y, z})} of a corner (APR:475-477). */
    private int pointHash(int vertex) {
      int i = vertex * 3;
      int hash = 1;
      hash = 31 * hash + Float.floatToIntBits(positions[i]);
      hash = 31 * hash + Float.floatToIntBits(positions[i + 1]);
      hash = 31 * hash + Float.floatToIntBits(positions[i + 2]);
      return hash;
    }

    /** Independent of corner order, so a triangle and its reversed copies land in the same bucket. */
    @Override
    public int hashCode() {
      return 31 * pointHash(index1) + 31 * pointHash(index2) + 31 * pointHash(index3);
    }

    /** The identical triangle or any of the three rotations of the reversed one (APR:490-501). */
    @Override
    public boolean equals(Object obj) {
      if (this == obj) {
        return true;
      } else if (obj instanceof Corners) {
        Corners t = (Corners) obj;
        return samePoint(index1, t, t.index3) && samePoint(index2, t, t.index2) && samePoint(index3, t, t.index1)
            || samePoint(index1, t, t.index2) && samePoint(index2, t, t.index1) && samePoint(index3, t, t.index3)
            || samePoint(index1, t, t.index1) && samePoint(index2, t, t.index3) && samePoint(index3, t, t.index2)
            || sameOrderAs(t);
      }
      return false;
    }
  }
}
