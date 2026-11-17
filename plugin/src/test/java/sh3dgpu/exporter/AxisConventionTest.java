// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;

import java.util.Arrays;
import java.util.List;
import org.junit.jupiter.api.Test;

/** The contract frame C (docs/scene-contract.md §3) and the colour rule {@code lin()}. */
class AxisConventionTest {
  private static double dot(double[] a, double[] b) {
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  }

  private static double[] cross(double[] a, double[] b) {
    return new double[] {
      a[1] * b[2] - a[2] * b[1],
      a[2] * b[0] - a[0] * b[2],
      a[0] * b[1] - a[1] * b[0]
    };
  }

  /** v' = q v q*, with q = (x, y, z, w) a unit quaternion. */
  private static double[] rotate(List<Double> q, double[] v) {
    double[] u = {q.get(0), q.get(1), q.get(2)};
    double w = q.get(3);
    double[] t = cross(u, v);
    for (int i = 0; i < 3; i++) {
      t[i] *= 2;
    }
    double[] ut = cross(u, t);
    return new double[] {v[0] + w * t[0] + ut[0], v[1] + w * t[1] + ut[1], v[2] + w * t[2] + ut[2]};
  }

  @Test
  void toContractConvertsCentimetresYUpToMetresZUp() {
    // J3D (100, 250, -300) cm: plan x 100, elevation 250, plan y -300.
    assertArrayEquals(new double[] {1, 3, 2.5}, AxisConvention.toContract(100, 250, -300), 1e-12);
  }

  @Test
  void directionToContractRotatesWithoutScaling() {
    assertArrayEquals(new double[] {1, -3, 2}, AxisConvention.directionToContract(1, 2, 3), 1e-12);
    assertArrayEquals(new double[] {0, 0, 1}, AxisConvention.directionToContract(0, 1, 0), 1e-12);
  }

  @Test
  void aRightHandedBasisStaysRightHanded() {
    double[] ex = AxisConvention.directionToContract(1, 0, 0);
    double[] ey = AxisConvention.directionToContract(0, 1, 0);
    double[] ez = AxisConvention.directionToContract(0, 0, 1);
    // J3D is right-handed (ex x ey = ez); the mapped basis must satisfy the same relation.
    assertArrayEquals(ez, cross(ex, ey), 1e-12);
    assertEquals(1.0, dot(ex, cross(ey, ez)), 1e-12, "determinant of the mapped basis");
  }

  @Test
  void linOfMidGreyIsTheSrgbDecodedValue() {
    assertEquals(0.2158605f, AxisConvention.lin(0x80 / 255f), 1e-6f);
  }

  @Test
  void linUsesTheLinearSegmentBelowTheThreshold() {
    assertEquals(0.04f / 12.92f, AxisConvention.lin(0.04f), 1e-9f);
    assertEquals(0f, AxisConvention.lin(0f), 0f);
    assertEquals(1f, AxisConvention.lin(1f), 1e-7f);
  }

  @Test
  void linOfAnRgbIntegerConvertsEachChannel() {
    assertArrayEquals(new float[] {1f, 1f, 1f}, AxisConvention.lin(0xFFFFFF), 1e-7f);
    assertArrayEquals(new float[] {0f, 0f, 0f}, AxisConvention.lin(0x000000), 0f);
    float[] c = AxisConvention.lin(0xFF8000);
    assertEquals(1f, c[0], 1e-7f);
    assertEquals(0.2158605f, c[1], 1e-6f);
    assertEquals(0f, c[2], 0f);
  }

  @Test
  void rootRotationTurnsContractUpIntoGltfUp() {
    assertArrayEquals(new double[] {0, 1, 0}, rotate(AxisConvention.ROOT_ROTATION, new double[] {0, 0, 1}), 1e-7);
  }

  @Test
  void rootRotationIsExactlyTheContractQuaternion() {
    assertEquals(Arrays.asList(-0.70710678, 0.0, 0.0, 0.70710678), AxisConvention.ROOT_ROTATION);
  }

  @Test
  void contractFrameUnderTheRootIsJava3dOverOneHundred() {
    // docs/scene-contract.md §3: glTF world = J3D / 100.
    double[] c = AxisConvention.toContract(100, 250, -300);
    assertArrayEquals(new double[] {1, 2.5, -3}, rotate(AxisConvention.ROOT_ROTATION, c), 1e-7);
  }
}
