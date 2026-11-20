// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
// What is read, and how, is derived from Sweet Home 3D (c) Space Mushrooms, GPL-2.0-or-later; see the citations below.
package sh3dgpu.exporter;

import com.eteks.sweethome3d.j3d.ModelManager;
import com.eteks.sweethome3d.j3d.OBJMaterial;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import javax.media.j3d.Appearance;
import javax.media.j3d.ColoringAttributes;
import javax.media.j3d.Material;
import javax.media.j3d.Texture;
import javax.media.j3d.TransparencyAttributes;
import javax.vecmath.Color3f;

/**
 * What the material mapping needs to know about one shape's appearance, read the way SH3D's photo renderer reads
 * it. Data only: the mapping to a glTF material is MaterialMapper's job. Immutable; colours are copied in and out.
 *
 * <p>Sources ({@code PR:} = vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/PhotoRenderer.java):
 * the mirror test at PR:797-800 and {@code exportAppearance} at PR:1265-1404, which reads the material's diffuse
 * colour (1274-1276, 1341-1343), shininess (1316-1318, 1371) and specular colour (1322, 1374), lighting switch
 * (1369), the transparency unless {@code ignoreTransparency} (1281-1289, 1345-1348), an OBJ material's optical
 * density (1349-1351), the coloring attributes' colour when there is no material (1392-1401) and the texture (1270).
 */
public final class MaterialInput {
  /** The item kinds of the export: what SH3D item the shape belongs to. */
  public static final List<String> ITEM_KINDS =
      Collections.unmodifiableList(Arrays.asList("wall", "room", "ground", "furniture"));

  private final String itemKind;
  private final boolean mirror;
  private final boolean hasMaterial;
  private final boolean lightingEnabled;
  private final float[] diffuseColor;
  private final float shininess;
  private final float[] specularColor;
  private final float transparency;
  private final float[] coloringColor;
  private final Float opticalDensity;
  private final Texture texture;
  private final boolean textured;

  /**
   * @param itemKind one of {@link #ITEM_KINDS}
   * @param mirror the shape's name starts with {@code ModelManager.MIRROR_SHAPE_PREFIX} (G9)
   * @param hasMaterial the appearance has a Java 3D {@code Material}
   * @param lightingEnabled the material's lighting switch; false without a material
   * @param diffuseColor the material's diffuse colour, red, green, blue in 0..1 as SH3D stores them (sRGB);
   *     null without a material
   * @param shininess the material's shininess, Java 3D's 1..128 scale; 1 without a material
   * @param transparency 0 (opaque) .. 1; 0 when the walk ignores transparency (G4)
   * @param coloringColor the {@code ColoringAttributes} colour (0..1), or null if the appearance has none
   * @param opticalDensity an OBJ material's optical density ({@code Ni}) when set, else null
   * @param texture the appearance's texture, or null; the shape is {@link #textured()} if it has one
   * @throws IllegalArgumentException if {@code itemKind} is not one of {@link #ITEM_KINDS}, or a colour is not
   *     three values
   */
  public MaterialInput(String itemKind, boolean mirror, boolean hasMaterial, boolean lightingEnabled,
                       float[] diffuseColor, float shininess, float transparency, float[] coloringColor,
                       Float opticalDensity, Texture texture) {
    this(itemKind, mirror, hasMaterial, lightingEnabled, diffuseColor, shininess, transparency, coloringColor,
        opticalDensity, texture, texture != null);
  }

  /**
   * The same, with {@code textured} given: true with a null {@code texture} for a shape SH3D draws textured whose
   * texture this primitive cannot map ({@link #withoutTexture()}; tests).
   *
   * @throws IllegalArgumentException also if {@code texture} is not null and {@code textured} is false
   */
  MaterialInput(String itemKind, boolean mirror, boolean hasMaterial, boolean lightingEnabled, float[] diffuseColor,
                float shininess, float transparency, float[] coloringColor, Float opticalDensity, Texture texture,
                boolean textured) {
    this(itemKind, mirror, hasMaterial, lightingEnabled, diffuseColor, shininess, null, transparency, coloringColor,
        opticalDensity, texture, textured);
  }

  /**
   * The same, with the material's {@code specularColor} given (T8): red, green, blue as Java 3D stores them (0..1,
   * sRGB), or null for a material whose specular colour is unknown, which the mapping treats as black.
   *
   * @throws IllegalArgumentException also if {@code specularColor} is not three values
   */
  MaterialInput(String itemKind, boolean mirror, boolean hasMaterial, boolean lightingEnabled, float[] diffuseColor,
                float shininess, float[] specularColor, float transparency, float[] coloringColor,
                Float opticalDensity, Texture texture, boolean textured) {
    if (texture != null && !textured) {
      throw new IllegalArgumentException("A shape with a texture is textured");
    }
    this.itemKind = requireItemKind(itemKind);
    this.mirror = mirror;
    this.hasMaterial = hasMaterial;
    this.lightingEnabled = lightingEnabled;
    this.diffuseColor = copyColor(diffuseColor, "diffuseColor");
    this.shininess = shininess;
    this.specularColor = copyColor(specularColor, "specularColor");
    this.transparency = transparency;
    this.coloringColor = copyColor(coloringColor, "coloringColor");
    this.opticalDensity = opticalDensity;
    this.texture = texture;
    this.textured = textured;
  }

  /**
   * Reads the material input of a shape.
   *
   * @param appearance the shape's appearance; null reads as no material, no colour, no texture
   * @param shapeName the shape's name (its user data in SH3D's models), or null
   * @param itemKind one of {@link #ITEM_KINDS}
   * @param ignoreTransparency true for walls, rooms and the ground (G4, PR:252, 264)
   */
  static MaterialInput read(Appearance appearance, String shapeName, String itemKind, boolean ignoreTransparency) {
    boolean mirror = shapeName != null && shapeName.startsWith(ModelManager.MIRROR_SHAPE_PREFIX);
    Material material = appearance != null ? appearance.getMaterial() : null;
    float[] diffuseColor = null;
    float shininess = 1;
    float[] specularColor = null;
    Float opticalDensity = null;
    if (material != null) {
      Color3f color = new Color3f();
      material.getDiffuseColor(color);
      diffuseColor = new float[] {color.x, color.y, color.z};
      shininess = material.getShininess();
      material.getSpecularColor(color);   // PR:1322, 1374
      specularColor = new float[] {color.x, color.y, color.z};
      if (material instanceof OBJMaterial && ((OBJMaterial)material).isOpticalDensitySet()) {
        opticalDensity = ((OBJMaterial)material).getOpticalDensity();
      }
    }
    float transparency = 0;
    TransparencyAttributes transparencyAttributes = appearance != null ? appearance.getTransparencyAttributes() : null;
    if (transparencyAttributes != null && !ignoreTransparency) {
      transparency = transparencyAttributes.getTransparency();
    }
    float[] coloringColor = null;
    ColoringAttributes coloringAttributes = appearance != null ? appearance.getColoringAttributes() : null;
    if (coloringAttributes != null) {
      Color3f color = new Color3f();
      coloringAttributes.getColor(color);
      coloringColor = new float[] {color.x, color.y, color.z};
    }
    return new MaterialInput(itemKind, mirror, material != null, material != null && material.getLightingEnable(),
        diffuseColor, shininess, specularColor, transparency, coloringColor, opticalDensity,
        appearance != null ? appearance.getTexture() : null, appearance != null && appearance.getTexture() != null);
  }

  /**
   * This input without its texture: for a primitive that has no usable UVs (G8), since a texture cannot be mapped
   * without them. It stays {@link #textured()}: SH3D still draws the shape textured.
   */
  MaterialInput withoutTexture() {
    return new MaterialInput(itemKind, mirror, hasMaterial, lightingEnabled, diffuseColor, shininess, specularColor,
        transparency, coloringColor, opticalDensity, null, textured);
  }

  /** {@code wall}, {@code room}, {@code ground} or {@code furniture}. */
  public String itemKind() {
    return itemKind;
  }

  /** True if the shape is a mirror (G9). */
  public boolean mirror() {
    return mirror;
  }

  /** True if the appearance has a Java 3D {@code Material}. */
  public boolean hasMaterial() {
    return hasMaterial;
  }

  /** The material's lighting switch; false without a material (an unlit shape, T11). */
  public boolean lightingEnabled() {
    return lightingEnabled;
  }

  /** The material's diffuse colour (0..1, sRGB as stored), a copy; null without a material. */
  public float[] diffuseColor() {
    return diffuseColor == null ? null : diffuseColor.clone();
  }

  /** The material's shininess, 1..128; 1 without a material. */
  public float shininess() {
    return shininess;
  }

  /**
   * The material's specular colour (0..1, sRGB as stored), a copy; null without a material, or when the constructor
   * that gave none was used (the public one: the mapping then writes no specular layer). In SH3D's models it is the OBJ
   * material's {@code Ks} (black when the MTL's illumination model is below 2, j3d/OBJLoader.java:1687-1698), Java 3D's
   * default (white, shininess 64) when the MTL gives no {@code Ks} and no {@code Ns}, and (shininess, shininess,
   * shininess) for a piece with a shininess of its own (j3d/HomePieceOfFurniture3D.java:993).
   */
  public float[] specularColor() {
    return specularColor == null ? null : specularColor.clone();
  }

  /** 0 (opaque) .. 1; 0 when the walk ignores transparency. */
  public float transparency() {
    return transparency;
  }

  /** The coloring attributes' colour (0..1), a copy, or null. */
  public float[] coloringColor() {
    return coloringColor == null ? null : coloringColor.clone();
  }

  /** An OBJ material's optical density when set, else null. */
  public Float opticalDensity() {
    return opticalDensity;
  }

  /** The texture, or null. */
  public Texture texture() {
    return texture;
  }

  /**
   * True if SH3D draws the shape textured: its appearance has a texture (PR:1270, 1279), even when this primitive
   * cannot map it ({@link #withoutTexture()}).
   */
  public boolean textured() {
    return textured;
  }

  /**
   * Returns {@code itemKind}.
   *
   * @throws IllegalArgumentException if it is not one of {@link #ITEM_KINDS}
   */
  static String requireItemKind(String itemKind) {
    if (!ITEM_KINDS.contains(itemKind)) {
      throw new IllegalArgumentException("Item kind '" + itemKind + "' is not one of " + ITEM_KINDS);
    }
    return itemKind;
  }

  private static float[] copyColor(float[] color, String name) {
    if (color == null) {
      return null;
    } else if (color.length != 3) {
      throw new IllegalArgumentException(name + " has " + color.length + " values, not 3");
    }
    return color.clone();
  }
}
