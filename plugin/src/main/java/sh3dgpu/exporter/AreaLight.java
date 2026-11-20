// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

/**
 * One ceiling light of an export (T3; docs/scene-contract.md section 8): one closed outline of a room with a visible
 * ceiling, 1 cm under that ceiling, as one {@code lights.area[]} entry of the JSON ({@link CeilingLights}). The JSON
 * adds what every ceiling light has: kind {@code ceilingLight}, normal {@code [0, 0, -1]}, one-sided, invisible to the
 * camera.
 *
 * <p>Plain data, no Java 3D. Immutable. The arrays are not copied; nobody changes them.
 */
public final class AreaLight {
  private final String roomId;
  private final double[][] polygon;
  private final double power_W;
  private final float[] color;

  /**
   * @param roomId the SH3D id of the room ({@code HomeObject.getId()})
   * @param polygon the outline in the contract frame C, metres, counter-clockwise seen from below (the side it
   *     lights), its first point not repeated
   * @param power_W the outline's share of the room's power ({@link LightUnits#ceilingPower_W})
   * @param color the linear colour ({@link LightUnits#ceilingColor})
   * @throws IllegalArgumentException for a value the schema cannot hold: fewer than 3 points, a point that is not 3
   *     finite coordinates, a power that is not a positive finite number, a colour that is not three channels of 0 or
   *     more
   */
  public AreaLight(String roomId, double[][] polygon, double power_W, float[] color) {
    if (polygon.length < 3) {
      throw new IllegalArgumentException("Ceiling light of " + roomId + ": " + polygon.length + " points, 3 or more");
    }
    for (double[] point : polygon) {
      if (point.length != 3 || !Double.isFinite(point[0]) || !Double.isFinite(point[1])
          || !Double.isFinite(point[2])) {
        throw new IllegalArgumentException("Ceiling light of " + roomId + ": a point must be 3 finite coordinates");
      }
    }
    if (!(power_W > 0) || Double.isInfinite(power_W)) {
      throw new IllegalArgumentException("Ceiling light of " + roomId + ": power " + power_W
          + " W must be positive and finite");
    }
    if (color.length != 3 || !(color[0] >= 0) || !(color[1] >= 0) || !(color[2] >= 0)) {
      throw new IllegalArgumentException("Ceiling light of " + roomId + ": colour must be three channels of 0 or more");
    }
    this.roomId = roomId;
    this.polygon = polygon;
    this.power_W = power_W;
    this.color = color;
  }

  /** The SH3D id of the room. */
  public String roomId() {
    return roomId;
  }

  /** The outline in C, metres, counter-clockwise seen from below, first point not repeated. Not a copy. */
  public double[][] polygon() {
    return polygon;
  }

  /** The power in watts of an equivalent incandescent bulb: the outline's share of the room's. */
  public double power_W() {
    return power_W;
  }

  /** The linear colour, 1 = white at SH3D's default colours ({@link LightUnits#ceilingColor}). Not a copy. */
  public float[] color() {
    return color;
  }
}
