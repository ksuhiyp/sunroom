// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

/** G8: an array whose normals or UVs would break a renderer is dropped whole. */
class GeometryGuardsTest {
  @Test
  @Tag("AC-10-2")
  void AC_10_2_unitNormalsAreUsable() {
    assertTrue(GeometryGuards.normalsUsable(new float[] {0, 0, 1, 0, -1, 0, 0.6f, 0.8f, 0}));
  }

  @Test
  @Tag("AC-10-2")
  void AC_10_2_oneNaNNormalMakesTheWholeArrayUnusable() {
    float[] normals = {0, 0, 1, 0, 1, 0, 1, Float.NaN, 0};
    assertFalse(GeometryGuards.normalsUsable(normals));
  }

  @Test
  @Tag("AC-10-2")
  void AC_10_2_aZeroLengthNormalMakesTheWholeArrayUnusable() {
    float[] normals = {0, 0, 1, 0, 0, 0, 1, 0, 0};
    assertFalse(GeometryGuards.normalsUsable(normals));
  }

  @Test
  @Tag("AC-10-2")
  void AC_10_2_aTinyButNonZeroNormalIsUsable() {
    // Its squared length underflows in float; the guard measures in double so it is not "zero".
    assertTrue(GeometryGuards.normalsUsable(new float[] {1e-30f, 0, 0}));
  }

  @Test
  void anInfiniteNormalComponentIsUnusable() {
    assertFalse(GeometryGuards.normalsUsable(new float[] {Float.POSITIVE_INFINITY, 0, 0}));
    assertFalse(GeometryGuards.normalsUsable(new float[] {0, Float.NEGATIVE_INFINITY, 1}));
  }

  @Test
  void aTrailingPartialVectorIsUnusable() {
    assertFalse(GeometryGuards.normalsUsable(new float[] {0, 0, 1, 0}));
  }

  @Test
  @Tag("AC-10-2")
  void AC_10_2_aUvJustOverOneBillionMakesTheWholeArrayUnusable() {
    assertFalse(GeometryGuards.uvsUsable(new float[] {0, 0, 1.0000001E9f, 0}));
    assertFalse(GeometryGuards.uvsUsable(new float[] {0, 0, 0, -1.0000001E9f}));
  }

  @Test
  @Tag("AC-10-2")
  void AC_10_2_aUvOfExactlyOneBillionIsUsable() {
    assertTrue(GeometryGuards.uvsUsable(new float[] {1E9f, -1E9f, 0.5f, 0.25f}));
  }

  @Test
  void aNaNOrInfiniteUvIsUnusable() {
    assertFalse(GeometryGuards.uvsUsable(new float[] {0, Float.NaN}));
    assertFalse(GeometryGuards.uvsUsable(new float[] {Float.POSITIVE_INFINITY, 0}));
  }
}
