// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

/**
 * One mesh light of an export (G10, T2; docs/scene-contract.md section 8): the light-source shapes of one lamp that
 * share one glTF material, as one {@code lights.mesh[]} entry of the JSON. The renderer finds its primitives by
 * {@code node} (the glTF node that carries the lamp's mesh) and {@code material} (the glTF material index), the pair
 * its glTF reader gives every primitive, and spreads {@code power_W} over them by area.
 *
 * <p>Plain data, no Java 3D. Immutable. The colour array is not copied; nobody changes it.
 */
public final class MeshLight {
  private final String objectId;
  private final int node;
  private final int material;
  private final double area_m2;
  private final double power_W;
  private final float[] color;
  private final boolean visibleToCamera;
  private final double sh3dPower;

  /**
   * @param objectId the SH3D id of the lamp ({@code HomeObject.getId()})
   * @param node the glTF node that carries the lamp's mesh
   * @param material the glTF material of the light-source primitives
   * @param area_m2 the sum of their triangle areas in the contract frame, square metres
   * @param power_W their power ({@link LightUnits#meshPower_W})
   * @param color their linear colour ({@link LightUnits#meshColor})
   * @param visibleToCamera false if the shapes are fully transparent: they light the room, the camera does not see them
   * @param sh3dPower the lamp's SH3D power, above 0 and at most 1
   * @throws IllegalArgumentException for a value the schema cannot hold: an index below 0, an area or power that is
   *     not a positive finite number, a colour that is not three channels of 0 or more, a power outside (0, 1]
   */
  public MeshLight(String objectId, int node, int material, double area_m2, double power_W, float[] color,
                   boolean visibleToCamera, double sh3dPower) {
    if (node < 0 || material < 0) {
      throw new IllegalArgumentException("Mesh light of " + objectId + ": node " + node + ", material " + material);
    }
    if (!(area_m2 > 0) || Double.isInfinite(area_m2) || !(power_W > 0) || Double.isInfinite(power_W)) {
      throw new IllegalArgumentException("Mesh light of " + objectId + ": area " + area_m2 + " m2, power " + power_W
          + " W; both must be positive and finite");
    }
    if (color.length != 3 || !(color[0] >= 0) || !(color[1] >= 0) || !(color[2] >= 0)) {
      throw new IllegalArgumentException("Mesh light of " + objectId + ": colour must be three channels of 0 or more");
    }
    if (!(sh3dPower > 0) || sh3dPower > 1) {
      throw new IllegalArgumentException("Mesh light of " + objectId + ": SH3D power " + sh3dPower
          + " is not in (0, 1]");
    }
    this.objectId = objectId;
    this.node = node;
    this.material = material;
    this.area_m2 = area_m2;
    this.power_W = power_W;
    this.color = color;
    this.visibleToCamera = visibleToCamera;
    this.sh3dPower = sh3dPower;
  }

  /** The SH3D id of the lamp. */
  public String objectId() {
    return objectId;
  }

  /** The glTF node that carries the lamp's mesh. */
  public int node() {
    return node;
  }

  /** The glTF material of the light-source primitives. */
  public int material() {
    return material;
  }

  /** The sum of the triangle areas of the light-source primitives, square metres. */
  public double area_m2() {
    return area_m2;
  }

  /** The power in watts of an equivalent incandescent bulb ({@link LightUnits#meshPower_W}). */
  public double power_W() {
    return power_W;
  }

  /** The linear colour, 1 = white under the default home light colour ({@link LightUnits#meshColor}). Not a copy. */
  public float[] color() {
    return color;
  }

  /** False for fully transparent light-source shapes, which SH3D renders as invisible mesh lights. */
  public boolean visibleToCamera() {
    return visibleToCamera;
  }

  /** SH3D's power of the lamp, 0 to 1 (a power above 1 is taken as 1). */
  public double sh3dPower() {
    return sh3dPower;
  }
}
