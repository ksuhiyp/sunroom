// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
// The checks are derived from Sweet Home 3D (c) Space Mushrooms, GPL-2.0-or-later; see the citations below.
package sh3dgpu.exporter;

/**
 * G8: decides whether a geometry array's normals or UVs may be written.
 *
 * <p>SH3D's photo renderer skips <em>all</em> of an array's normals if any is NaN ("to avoid endless loop in
 * SunFlow"; {@link #normalsUsable}), and all of its UVs if any exceeds 1E9 in magnitude
 * ({@link #uvsUsable}). The exporter keeps both rules, because a NaN or a huge value is also fatal
 * downstream, and extends them as the plan rules (Plan 2, Normals): a zero-length normal is unusable
 * too, since glTF needs unit normals and a zero vector cannot be normalised, and a non-finite value
 * (NaN or infinity) in either array is unusable, because a glTF {@code FLOAT} accessor must hold finite
 * numbers (SH3D does not test UVs for NaN: {@code Math.abs(NaN) > 1E9} is false).
 *
 * <p>The caller drops the whole array's {@code NORMAL} (or {@code TEXCOORD_0}, and the texture) when a
 * guard answers false, and counts it in the {@link ExportReport} under G8.
 */
public final class GeometryGuards {
  /** UV magnitude above which SH3D drops the array's UVs (PR:1244, see {@link #uvsUsable}). */
  private static final double MAX_UV_MAGNITUDE = 1E9;

  private GeometryGuards() {
  }

  /**
   * True if every normal is finite and has a non-zero length. Normals are three floats per vector; a
   * trailing partial vector is not a normal, so an array whose length is not a multiple of 3 is unusable.
   * Lengths are measured in double, so a tiny but non-zero normal is usable.
   *
   * <p>Source: the NaN check in
   * vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/PhotoRenderer.java:1228-1235; the zero-length
   * and infinity checks are Sunroom's (see the class comment).
   */
  public static boolean normalsUsable(float[] normals) {
    if (normals.length % 3 != 0) {
      return false;
    }
    for (int i = 0; i < normals.length; i += 3) {
      double x = normals[i];
      double y = normals[i + 1];
      double z = normals[i + 2];
      if (!isFinite(x) || !isFinite(y) || !isFinite(z) || x * x + y * y + z * z == 0) {
        return false;
      }
    }
    return true;
  }

  /**
   * True if every UV value is finite and has a magnitude of at most 1E9.
   *
   * <p>Source: the huge-value check in
   * vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/PhotoRenderer.java:1241-1248 (the limit is
   * at line 1244); the NaN and infinity checks are Sunroom's (see the class comment).
   */
  public static boolean uvsUsable(float[] uvs) {
    for (float value : uvs) {
      if (!isFinite(value) || Math.abs(value) > MAX_UV_MAGNITUDE) {
        return false;
      }
    }
    return true;
  }

  private static boolean isFinite(double value) {
    return !Double.isNaN(value) && !Double.isInfinite(value);
  }
}
