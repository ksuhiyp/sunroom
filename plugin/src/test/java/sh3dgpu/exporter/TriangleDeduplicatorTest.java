// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

/** G6: identical and reversed triangles inside one Java 3D geometry array are written once. */
class TriangleDeduplicatorTest {
  // Three corners; position index i holds corner i (x, y, z at 3i, 3i+1, 3i+2).
  private static final float[] A = {0, 0, 0};
  private static final float[] B = {1, 0, 0};
  private static final float[] C = {0, 1, 0};
  private static final float[] D = {1, 1, 0};

  /** Positions of the given corners, one vertex per corner, in order. */
  private static float[] positions(float[]... corners) {
    float[] positions = new float[corners.length * 3];
    for (int i = 0; i < corners.length; i++) {
      System.arraycopy(corners[i], 0, positions, i * 3, 3);
    }
    return positions;
  }

  @Test
  @Tag("AC-10-2")
  void AC_10_2_identicalTriangleIsRemoved() {
    // Vertices 3..5 are separate vertices that hold the same coordinates as 0..2.
    float[] positions = positions(A, B, C, A, B, C);

    TriangleDeduplicator.Result result = TriangleDeduplicator.dedupe(positions, new int[] {0, 1, 2, 3, 4, 5});

    assertArrayEquals(new int[] {0, 1, 2}, result.indices());
    assertEquals(1, result.removedIdentical());
    assertEquals(0, result.removedReversed());
    assertFalse(result.doubleSided());
  }

  @Test
  @Tag("AC-10-2")
  void AC_10_2_reversedTriangleInEachRotationIsRemoved() {
    // The reverse of (A, B, C) is (A, C, B); its three rotations are (A, C, B), (C, B, A) and (B, A, C).
    float[][][] rotations = {{A, C, B}, {C, B, A}, {B, A, C}};
    for (float[][] rotation : rotations) {
      float[] positions = positions(A, B, C, rotation[0], rotation[1], rotation[2]);

      TriangleDeduplicator.Result result = TriangleDeduplicator.dedupe(positions, new int[] {0, 1, 2, 3, 4, 5});

      assertArrayEquals(new int[] {0, 1, 2}, result.indices());
      assertEquals(0, result.removedIdentical());
      assertEquals(1, result.removedReversed());
      assertTrue(result.doubleSided(), "a reversed duplicate marks the part double-sided");
    }
  }

  @Test
  @Tag("AC-10-2")
  void AC_10_2_sameWindingRotationIsKept() {
    // (B, C, A) and (C, A, B) face the same way as (A, B, C) but are not copies of it (APR:499-501).
    float[] positions = positions(A, B, C, B, C, A, C, A, B);

    TriangleDeduplicator.Result result = TriangleDeduplicator.dedupe(positions, new int[] {0, 1, 2, 3, 4, 5, 6, 7, 8});

    assertArrayEquals(new int[] {0, 1, 2, 3, 4, 5, 6, 7, 8}, result.indices());
    assertEquals(0, result.removedIdentical());
    assertEquals(0, result.removedReversed());
    assertFalse(result.doubleSided());
  }

  @Test
  @Tag("AC-10-2")
  void AC_10_2_aDuplicateAcrossTwoCallsIsKept() {
    // One call per Java 3D geometry array (PR:891-895): the set does not outlive the call.
    float[] positions = positions(A, B, C);
    int[] triangle = {0, 1, 2};

    TriangleDeduplicator.Result first = TriangleDeduplicator.dedupe(positions, triangle);
    TriangleDeduplicator.Result second = TriangleDeduplicator.dedupe(positions, triangle);

    assertArrayEquals(triangle, first.indices());
    assertArrayEquals(triangle, second.indices());
    assertEquals(0, second.removedIdentical() + second.removedReversed());
  }

  @Test
  @Tag("AC-10-2")
  void AC_10_2_equalityIsExactFloatMatchOnCoordinatesNotOnIndices() {
    float almostB = Math.nextUp(1f);
    // Vertex 3 is one ulp away from B, so triangle (A, almostB, C) is not a copy of (A, B, C).
    float[] positions = positions(A, B, C, A, new float[] {almostB, 0, 0}, C);

    TriangleDeduplicator.Result result = TriangleDeduplicator.dedupe(positions, new int[] {0, 1, 2, 3, 4, 5});

    assertArrayEquals(new int[] {0, 1, 2, 3, 4, 5}, result.indices());
    assertEquals(0, result.removedIdentical() + result.removedReversed());
  }

  @Test
  @Tag("AC-10-2")
  void AC_10_2_countsEachRemovalAndKeepsOtherTrianglesInOrder() {
    // Triangle 0 (A, B, C); 1 a different triangle sharing two corners; 2 and 3 copies of 0; 4 a reversed copy
    // of 1; 5 a third copy of 0.
    float[] positions = positions(A, B, C, D);
    int[] indices = {
      0, 1, 2,
      1, 3, 2,
      0, 1, 2,
      0, 1, 2,
      1, 2, 3,
      0, 1, 2
    };

    TriangleDeduplicator.Result result = TriangleDeduplicator.dedupe(positions, indices);

    assertArrayEquals(new int[] {0, 1, 2, 1, 3, 2}, result.indices());
    assertEquals(3, result.removedIdentical());
    assertEquals(1, result.removedReversed());
    assertTrue(result.doubleSided());
  }

  @Test
  void anEmptyIndexListGivesAnEmptyResult() {
    TriangleDeduplicator.Result result = TriangleDeduplicator.dedupe(new float[0], new int[0]);

    assertEquals(0, result.indices().length);
    assertEquals(0, result.removedIdentical());
    assertEquals(0, result.removedReversed());
    assertFalse(result.doubleSided());
  }

  @Test
  void indicesThatAreNotWholeTrianglesAreRejected() {
    assertThrows(IllegalArgumentException.class,
        () -> TriangleDeduplicator.dedupe(positions(A, B, C), new int[] {0, 1, 2, 0}));
  }

  @Test
  void theInputIndicesAreNotChanged() {
    int[] indices = {0, 1, 2, 3, 4, 5};
    TriangleDeduplicator.dedupe(positions(A, B, C, A, B, C), indices);
    assertArrayEquals(new int[] {0, 1, 2, 3, 4, 5}, indices);
  }
}
