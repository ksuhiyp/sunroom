// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
// Derived from Sweet Home 3D (c) Space Mushrooms, GPL-2.0-or-later; see the citation below.
package sh3dgpu.exporter;

import javax.media.j3d.Appearance;
import javax.media.j3d.PolygonAttributes;
import javax.media.j3d.TexCoordGeneration;
import javax.media.j3d.TextureAttributes;
import javax.media.j3d.Transform3D;

/**
 * What {@link GeometryExtractor} needs from a shape's appearance to extract each of the shape's geometry arrays:
 * cull face and back-face normal flip (G7), texture-coordinate generation and texture transform (G14), and the
 * shape's {@link MaterialInput}.
 */
public final class ShapeState {
  private final int cullFace;
  private final boolean backFaceNormalFlip;
  private final TexCoordGeneration texCoordGeneration;
  private final Transform3D textureTransform;
  private final MaterialInput material;

  /**
   * @param cullFace {@code PolygonAttributes.CULL_BACK}, {@code CULL_FRONT} or {@code CULL_NONE}
   * @param backFaceNormalFlip the polygon attributes' back-face normal flip
   * @param texCoordGeneration the appearance's texture-coordinate generation, or null
   * @param textureTransform the texture attributes' transform (identity if none); copied
   * @param material the shape's material input
   */
  public ShapeState(int cullFace, boolean backFaceNormalFlip, TexCoordGeneration texCoordGeneration,
                    Transform3D textureTransform, MaterialInput material) {
    this.cullFace = cullFace;
    this.backFaceNormalFlip = backFaceNormalFlip;
    this.texCoordGeneration = texCoordGeneration;
    this.textureTransform = new Transform3D(textureTransform);
    this.material = material;
  }

  /**
   * Reads the state of a shape from its appearance.
   *
   * <p>Source: vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/PhotoRenderer.java:763-796. Defaults
   * {@code CULL_BACK}, no flip, no generation and an identity texture transform, as there, when the appearance or
   * the attributes are missing. The light-source branch (PR:776-790) is not copied: a light-source shape, fully
   * transparent or not, exports its own material with the emission added ({@link MaterialMapper#emissive}) rather
   * than SunFlow's bare light, so the generation and the texture transform are always read (PR:791-796).
   */
  static ShapeState read(Appearance appearance, MaterialInput material) {
    int cullFace = PolygonAttributes.CULL_BACK;
    boolean backFaceNormalFlip = false;
    TexCoordGeneration texCoordGeneration = null;
    Transform3D textureTransform = new Transform3D();
    if (appearance != null) {
      PolygonAttributes polygonAttributes = appearance.getPolygonAttributes();
      if (polygonAttributes != null) {
        cullFace = polygonAttributes.getCullFace();
        backFaceNormalFlip = polygonAttributes.getBackFaceNormalFlip();
      }
      texCoordGeneration = appearance.getTexCoordGeneration();
      TextureAttributes textureAttributes = appearance.getTextureAttributes();
      if (textureAttributes != null) {
        textureAttributes.getTextureTransform(textureTransform);
      }
    }
    return new ShapeState(cullFace, backFaceNormalFlip, texCoordGeneration, textureTransform, material);
  }

  /** {@code PolygonAttributes.CULL_BACK}, {@code CULL_FRONT} or {@code CULL_NONE}. */
  public int cullFace() {
    return cullFace;
  }

  /** The polygon attributes' back-face normal flip. */
  public boolean backFaceNormalFlip() {
    return backFaceNormalFlip;
  }

  /** The texture-coordinate generation, or null. */
  public TexCoordGeneration texCoordGeneration() {
    return texCoordGeneration;
  }

  /** The texture transform (identity if none), a copy. */
  public Transform3D textureTransform() {
    return new Transform3D(textureTransform);
  }

  /** The shape's material input. */
  public MaterialInput material() {
    return material;
  }
}
