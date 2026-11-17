// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

/**
 * One point light of an export: a light source of a SH3D light, as {@code lights.point[]} of the JSON and a
 * {@code KHR_lights_punctual} point light in the glTF (docs/scene-contract.md section 8). Made by
 * {@link LightExporter}; the glTF node that carries it is only known once the scene exporter writes the node, which
 * then makes a copy with {@link #withNode}.
 *
 * <p>Plain data, no Java 3D. Immutable. The arrays are not copied; nobody changes them.
 */
public final class PointSource {
  /** The value of {@link #node()} before the glTF node exists. */
  public static final int NO_NODE = -1;

  private final String objectId;
  private final int sourceIndex;
  private final double[] position;
  private final double radius_m;
  private final double power_W;
  private final float[] color;
  private final double sh3dPower;
  private final int node;

  /** A point source that has no glTF node yet. */
  public PointSource(String objectId, int sourceIndex, double[] position, double radius_m, double power_W,
                     float[] color, double sh3dPower) {
    this(objectId, sourceIndex, position, radius_m, power_W, color, sh3dPower, NO_NODE);
  }

  private PointSource(String objectId, int sourceIndex, double[] position, double radius_m, double power_W,
                      float[] color, double sh3dPower, int node) {
    this.objectId = objectId;
    this.sourceIndex = sourceIndex;
    this.position = position;
    this.radius_m = radius_m;
    this.power_W = power_W;
    this.color = color;
    this.sh3dPower = sh3dPower;
    this.node = node;
  }

  /** The SH3D id of the light ({@code HomeObject.getId()}). */
  public String objectId() {
    return objectId;
  }

  /** The index of the source in the light's own source array, also when other sources of it were not exported. */
  public int sourceIndex() {
    return sourceIndex;
  }

  /** The centre of the source in the contract frame C, metres: x, y, z. Not a copy. */
  public double[] position() {
    return position;
  }

  /** The radius of the source's soft-shadow sphere in metres. */
  public double radius_m() {
    return radius_m;
  }

  /** The power in watts of an equivalent incandescent bulb ({@link LightUnits#pointPower_W}). */
  public double power_W() {
    return power_W;
  }

  /** The linear colour, 1 = white under the default home light colour ({@link LightUnits#pointColor}). Not a copy. */
  public float[] color() {
    return color;
  }

  /** SH3D's power of the light, 0 to 1, as the user set it. */
  public double sh3dPower() {
    return sh3dPower;
  }

  /** The glTF node carrying the light, or {@link #NO_NODE} until the exporter has written it. */
  public int node() {
    return node;
  }

  /** A copy of this point source that is carried by glTF node {@code gltfNode}. */
  public PointSource withNode(int gltfNode) {
    return new PointSource(objectId, sourceIndex, position, radius_m, power_W, color, sh3dPower, gltfNode);
  }
}
