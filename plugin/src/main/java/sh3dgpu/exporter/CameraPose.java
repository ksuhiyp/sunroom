// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

/**
 * The camera of an export in the contract frame C (metres, Z up; docs/scene-contract.md section 6), computed by
 * {@link CameraExporter#compute}: the pose, the projection, the image size it was computed for, the lens and the raw
 * SH3D values a test can recompute the pose from (AC-05-2). What the glTF camera node, {@code SH3D_render.camera} and
 * {@code SH3D_render.image} are written from, so the field of view and the image size cannot disagree.
 *
 * <p>Plain data, no Java 3D. The vector arrays are not copied; nobody changes them after the pose is computed.
 */
public final class CameraPose {
  private final double[] position;
  private final double[] forward;
  private final double[] right;
  private final double[] up;
  private final double[] rotation;
  private final double horizontalFovRad;
  private final double yfovRad;
  private final double aspectRatio;
  private final int imageWidth;
  private final int imageHeight;
  private final String lens;
  private final String kind;
  private final boolean hasDof;
  private final double dofFocusDistance_m;
  private final double dofLensRadius_m;
  private final double xCm;
  private final double yCm;
  private final double zCm;
  private final double yawRad;
  private final double pitchRad;
  private final double fieldOfViewRad;

  /** Built by {@link CameraExporter} only. */
  CameraPose(double[] position, double[] forward, double[] right, double[] up, double[] rotation,
             double horizontalFovRad, double yfovRad, double aspectRatio, int imageWidth, int imageHeight,
             String lens, String kind,
             boolean hasDof, double dofFocusDistance_m, double dofLensRadius_m,
             double xCm, double yCm, double zCm, double yawRad, double pitchRad, double fieldOfViewRad) {
    this.position = position;
    this.forward = forward;
    this.right = right;
    this.up = up;
    this.rotation = rotation;
    this.horizontalFovRad = horizontalFovRad;
    this.yfovRad = yfovRad;
    this.aspectRatio = aspectRatio;
    this.imageWidth = imageWidth;
    this.imageHeight = imageHeight;
    this.lens = lens;
    this.kind = kind;
    this.hasDof = hasDof;
    this.dofFocusDistance_m = dofFocusDistance_m;
    this.dofLensRadius_m = dofLensRadius_m;
    this.xCm = xCm;
    this.yCm = yCm;
    this.zCm = zCm;
    this.yawRad = yawRad;
    this.pitchRad = pitchRad;
    this.fieldOfViewRad = fieldOfViewRad;
  }

  /** The eye in C, metres: x, y, z. Not a copy. */
  public double[] position() {
    return position;
  }

  /** The unit viewing direction in C (pitch already forced to 0 for the spherical lens). Not a copy. */
  public double[] forward() {
    return forward;
  }

  /** The unit direction of the image's right side in C. Not a copy. */
  public double[] right() {
    return right;
  }

  /** The unit direction of the image's top in C, {@code right x forward}. Not a copy. */
  public double[] up() {
    return up;
  }

  /**
   * The unit quaternion (x, y, z, w) of the rotation matrix whose columns are {@code right}, {@code up} and
   * {@code -forward}: the rotation of the glTF camera node under {@code SH3D_world}, which looks down its local -Z.
   * Not a copy.
   */
  public double[] rotation() {
    return rotation;
  }

  /** The horizontal field of view in radians: SH3D's, or 63 degrees when the camera has none (0). */
  public double horizontalFovRad() {
    return horizontalFovRad;
  }

  /** The vertical field of view in radians for the image's aspect: {@code 2 atan(tan(h / 2) * height / width)}. */
  public double yfovRad() {
    return yfovRad;
  }

  /** Image width over height, as the glTF camera's {@code aspectRatio}. */
  public double aspectRatio() {
    return aspectRatio;
  }

  /** The width in pixels of the image the projection was computed for. */
  public int imageWidth() {
    return imageWidth;
  }

  /** The height in pixels of the image the projection was computed for. */
  public int imageHeight() {
    return imageHeight;
  }

  /** {@code pinhole}, {@code normal}, {@code fisheye} or {@code spherical}. */
  public String lens() {
    return lens;
  }

  /** {@code observer} for the virtual visitor's camera, {@code top} for the aerial one (G2). */
  public String kind() {
    return kind;
  }

  /** True for the normal lens, the only one with depth of field. */
  public boolean hasDof() {
    return hasDof;
  }

  /**
   * The focus distance in metres.
   *
   * @throws IllegalStateException if the lens has no depth of field
   */
  public double dofFocusDistance_m() {
    requireDof();
    return dofFocusDistance_m;
  }

  /**
   * The lens radius in metres.
   *
   * @throws IllegalStateException if the lens has no depth of field
   */
  public double dofLensRadius_m() {
    requireDof();
    return dofLensRadius_m;
  }

  private void requireDof() {
    if (!hasDof) {
      throw new IllegalStateException("The " + lens + " lens has no depth of field");
    }
  }

  /** SH3D's camera x in centimetres, as stored. */
  public double xCm() {
    return xCm;
  }

  /** SH3D's camera y (plan y, down the screen) in centimetres, as stored. */
  public double yCm() {
    return yCm;
  }

  /** SH3D's camera z (the eye elevation) in centimetres, as stored. */
  public double zCm() {
    return zCm;
  }

  /** SH3D's yaw in radians, as stored. */
  public double yawRad() {
    return yawRad;
  }

  /** SH3D's pitch in radians, as stored: not forced to 0 for the spherical lens. */
  public double pitchRad() {
    return pitchRad;
  }

  /** SH3D's field of view in radians, as stored: 0 means the default. */
  public double fieldOfViewRad() {
    return fieldOfViewRad;
  }
}
