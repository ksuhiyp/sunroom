// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

/**
 * One Java 3D geometry array as a glTF {@code TRIANGLES} primitive in the contract frame C (metres, Z up): what
 * {@link GeometryExtractor} produces and the GLB writer consumes. The arrays are not copied; nobody changes them
 * after extraction.
 *
 * <p>Invariants: {@code positions} holds three floats per vertex; {@code normals}, when present, three per vertex,
 * finite and unit length; {@code uvs}, when present, two per vertex in glTF's convention (v down); {@code indices}
 * holds three vertex indices per triangle, wound counter-clockwise seen from the front. A primitive without UVs has
 * no texture in its material. A light-source primitive belongs to a light-source shape of a lamp that is on (G10).
 */
public final class ExtractedPrimitive {
  private final float[] positions;
  private final float[] normals;
  private final float[] uvs;
  private final int[] indices;
  private final boolean doubleSided;
  private final MaterialInput material;
  private final boolean lightSource;

  /** A primitive that is not a light source. */
  public ExtractedPrimitive(float[] positions, float[] normals, float[] uvs, int[] indices, boolean doubleSided,
                            MaterialInput material) {
    this(positions, normals, uvs, indices, doubleSided, material, false);
  }

  /**
   * @param lightSource true if the primitive belongs to a light-source shape of a lamp whose power is above 0 (G10)
   */
  public ExtractedPrimitive(float[] positions, float[] normals, float[] uvs, int[] indices, boolean doubleSided,
                            MaterialInput material, boolean lightSource) {
    this.positions = positions;
    this.normals = normals;
    this.uvs = uvs;
    this.indices = indices;
    this.doubleSided = doubleSided;
    this.material = material;
    this.lightSource = lightSource;
  }

  /** Vertex positions in C, x, y, z per vertex. Not a copy. */
  public float[] positions() {
    return positions;
  }

  /** Unit vertex normals in C, x, y, z per vertex, or null (none in the geometry, or dropped by G8). Not a copy. */
  public float[] normals() {
    return normals;
  }

  /** Texture coordinates u, v per vertex (glTF: v down), or null. Not a copy. */
  public float[] uvs() {
    return uvs;
  }

  /** Triangles, three vertex indices each. Not a copy. */
  public int[] indices() {
    return indices;
  }

  /** True if both faces must render: the shape is {@code CULL_NONE}, or a reversed duplicate was removed (G6). */
  public boolean doubleSided() {
    return doubleSided;
  }

  /** The material input of the shape the array belongs to. */
  public MaterialInput material() {
    return material;
  }

  /**
   * True if the shape the array belongs to is a light-source shape (its appearance is named in the lamp's
   * light-source material names) of a lamp whose power is above 0: it emits (G10, T2).
   */
  public boolean lightSource() {
    return lightSource;
  }
}
