// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import java.util.Arrays;
import java.util.Collections;
import java.util.List;

/**
 * The contract frame C and the colour rule of docs/scene-contract.md §3.
 *
 * <p>Java 3D, which builds the scene graph the exporter walks, is centimetres, Y up, right-handed
 * (x = plan x, y = elevation, z = plan y). The contract frame C is metres, Z up, right-handed:
 * {@code X = x/100, Y = -z/100, Z = y/100}. That is a proper rotation (+90 degrees about X) plus a
 * scale, so winding and normals keep their meaning. glTF is Y up, so every {@code .glb} puts C
 * under one root node {@code SH3D_world} turned by {@link #ROOT_ROTATION}.
 */
public final class AxisConvention {
  /**
   * Rotation of the {@code SH3D_world} root node as a glTF quaternion (x, y, z, w): -90 degrees about X,
   * which turns C's +Z into glTF's +Y (docs/scene-contract.md §3). Unmodifiable, so a node map can
   * hold it directly.
   */
  public static final List<Double> ROOT_ROTATION =
      Collections.unmodifiableList(Arrays.asList(-0.70710678, 0.0, 0.0, 0.70710678));

  private static final double CM_PER_M = 100;
  private static final double SRGB_LINEAR_SEGMENT_END = 0.04045;

  private AxisConvention() {
  }

  /** A Java 3D point in centimetres to the contract frame C in metres. */
  public static double[] toContract(double x, double y, double z) {
    return new double[] {x / CM_PER_M, -z / CM_PER_M, y / CM_PER_M};
  }

  /** A Java 3D direction (or normal) to C: the same rotation as {@link #toContract}, no scale. */
  public static double[] directionToContract(double x, double y, double z) {
    return new double[] {x, -z, y};
  }

  /**
   * The sRGB electro-optical transfer function: an sRGB-encoded channel in 0..1 to a linear one
   * (docs/scene-contract.md §3, "Colours").
   */
  public static float lin(float c) {
    return (float) (c <= SRGB_LINEAR_SEGMENT_END ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4));
  }

  /** An SH3D colour (0xRRGGBB, the high byte is ignored) to linear red, green, blue. */
  public static float[] lin(int rgb) {
    return new float[] {
      lin(((rgb >> 16) & 0xFF) / 255f),
      lin(((rgb >> 8) & 0xFF) / 255f),
      lin((rgb & 0xFF) / 255f)
    };
  }
}
