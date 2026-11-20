// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

/**
 * One ceiling light of an export (T3, AC-19-1; docs/scene-contract.md section 8): SunFlow's sphere light of one room
 * with a visible ceiling, as one {@code lights.ceiling[]} entry of the JSON ({@link CeilingLights}). The JSON adds what
 * every ceiling light has: kind {@code ceilingLight}, invisible to the camera.
 *
 * <p>Plain data, no Java 3D. Immutable. The arrays are not copied; nobody changes them.
 */
public final class CeilingSphere {
  private final String roomId;
  private final double[] position;
  private final double radius_m;
  private final double power_W;
  private final float[] color;

  /**
   * @param roomId the SH3D id of the room ({@code HomeObject.getId()})
   * @param position the sphere's centre in the contract frame C, metres
   * @param radius_m the sphere's radius, metres ({@code ceilingLight.radius_m})
   * @param power_W the room's power ({@link LightUnits#ceilingPower_W})
   * @param color the linear colour ({@link LightUnits#ceilingColor})
   * @throws IllegalArgumentException for a value the schema cannot hold: a position that is not 3 finite coordinates, a
   *     radius or power that is not a positive finite number, a colour that is not three channels of 0 or more
   */
  public CeilingSphere(String roomId, double[] position, double radius_m, double power_W, float[] color) {
    if (position.length != 3 || !Double.isFinite(position[0]) || !Double.isFinite(position[1])
        || !Double.isFinite(position[2])) {
      throw new IllegalArgumentException("Ceiling light of " + roomId + ": a position must be 3 finite coordinates");
    }
    if (!(radius_m > 0) || Double.isInfinite(radius_m)) {
      throw new IllegalArgumentException("Ceiling light of " + roomId + ": radius " + radius_m
          + " m must be positive and finite");
    }
    if (!(power_W > 0) || Double.isInfinite(power_W)) {
      throw new IllegalArgumentException("Ceiling light of " + roomId + ": power " + power_W
          + " W must be positive and finite");
    }
    if (color.length != 3 || !(color[0] >= 0) || !(color[1] >= 0) || !(color[2] >= 0)) {
      throw new IllegalArgumentException("Ceiling light of " + roomId + ": colour must be three channels of 0 or more");
    }
    this.roomId = roomId;
    this.position = position;
    this.radius_m = radius_m;
    this.power_W = power_W;
    this.color = color;
  }

  /** The SH3D id of the room. */
  public String roomId() {
    return roomId;
  }

  /** The sphere's centre in C, metres. Not a copy. */
  public double[] position() {
    return position;
  }

  /** The sphere's radius, metres. */
  public double radius_m() {
    return radius_m;
  }

  /** The power in watts of an equivalent incandescent bulb: the room's. */
  public double power_W() {
    return power_W;
  }

  /** The linear colour, 1 = white at SH3D's default colours ({@link LightUnits#ceilingColor}). Not a copy. */
  public float[] color() {
    return color;
  }
}
