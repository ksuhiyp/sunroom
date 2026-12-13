// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
// The case order and the colours follow Sweet Home 3D's PhotoRenderer (c) Space Mushrooms, GPL-2.0-or-later; see the
// citations below.
package sh3dgpu.exporter;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Maps one shape's appearance ({@link MaterialInput}) to a glTF material, the cases of docs/scene-contract.md
 * section 5 in its order. Where SH3D's photo renderer picks a SunFlow shader the cases are the same and the
 * shader is replaced by a metallic-roughness material. Citations are under
 * vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/, {@code PR:} = {@code j3d/PhotoRenderer.java}:
 * <ol>
 * <li><b>mirror</b> (G9, PR:1271-1278): {@code metallic 1}, {@code roughness 0}, base colour = diffuse colour;
 *     tested first, so a textured or transparent mirror shape is still a mirror;</li>
 * <li><b>textured</b> (T10, PR:1279-1337): {@code baseColorTexture}; blended with alpha {@code 1 - t} when the shape
 *     is transparent (PR:1283-1286) or the image has alpha;</li>
 * <li><b>glass</b> (T9, PR:1340-1368): a shape with no texture, with a Material and {@code t > 0};</li>
 * <li><b>lit</b> (T8, PR:1369-1387): {@code roughness} from the shininess, and for a material with a specular colour
 *     that is not black a {@code KHR_materials_specular} extension;</li>
 * <li><b>unlit</b> (T11, PR:1388-1401): lighting disabled, or no Material.</li>
 * </ol>
 * Walls, rooms and the ground ignore transparency (G4, PR:252, 264) and are never blended: they stay
 * {@code OPAQUE}, even with a texture that has alpha, because SH3D's SunFlow shaders draw their textures opaque.
 *
 * <p>Whether a material is textured is decided by the texture index the caller passes, that of the image it
 * embedded; the {@link MaterialInput}'s own Java 3D texture is not read. A shape whose texture could not be embedded
 * (or is unusable, G8) passes {@link #NO_TEXTURE} and is mapped by the lit or unlit case, but never as glass: SH3D
 * still draws it textured (T10; glass is for shapes without a texture, T9), so when transparent it keeps the textured
 * case's opacity, {@code BLEND} with alpha {@code 1 - t} ({@link MaterialInput#textured()}). Not mapped here:
 * {@code doubleSided} (the caller adds it, ruling R4). A light-source shape (G10) is mapped by its case like any
 * other, then {@link #emissive} adds its emission.
 *
 * <p>Shininess (T8): for a lit or textured material whose Java 3D shininess is above 1 and whose specular colour is not
 * black, SunFlow's best-quality shader for observer views is {@code uber}: the diffuse colour (or texture) plus a glossy
 * layer of colour {@code sqrt(specular) / 2} and glossiness {@code 10^(-ln s / ln 5)} (PR:1316-1328, 1369-1380; PR:676-684
 * for when it applies). The specular colour travels as {@code KHR_materials_specular}'s {@code specularColorFactor} (the
 * Java 3D colour, linearised like every contract colour); the renderer takes the square root and halves it
 * ({@code render-core/sunroom_render/materials.py}). The roughness is {@link #roughness} for any shininess above 1,
 * specular colour or not. A mirror, glass and an unlit material never have the layer.
 *
 * <p>Colours are written linear ({@link AxisConvention#lin(float)}); image textures stay sRGB (glTF's rule).
 */
public final class MaterialMapper {
  /** The texture index of a shape with no embedded image. */
  public static final int NO_TEXTURE = -1;

  private static final String KIND_MIRROR = "mirror";
  private static final String KIND_GLASS = "glass";
  private static final String KIND_UNLIT = "unlit";

  /** Item kinds whose transparency SH3D ignores in the photo renderer (G4, PR:252, 264). */
  private static final List<String> OPAQUE_ITEM_KINDS = Collections.unmodifiableList(Arrays.asList("wall", "room", "ground"));

  private static final String SPECULAR_EXTENSION = "KHR_materials_specular";
  private static final String GLASS_IOR_THRESHOLD = "TH-12";
  private static final String ROUGHNESS_FLOOR = "roughnessFloor";

  private MaterialMapper() {
  }

  /**
   * Returns the glTF material for {@code input}, a new map (with new nested lists and maps) on every call, so a
   * caller may add to it. Numbers are {@code Float}, {@code Double} or {@code Integer}, lists are {@code List}s:
   * what {@link JsonWriter} accepts.
   *
   * @param input the shape's appearance
   * @param textureIndex the glTF texture index ({@code GlbWriter.addTexture}) of the embedded image of the shape's
   *     texture, or {@link #NO_TEXTURE} if the shape has none (or it did not embed)
   * @param textureHasAlpha the embedded image has a pixel with alpha below 255 ({@link TextureRef#hasAlpha()});
   *     unused with {@link #NO_TEXTURE}
   * @param config for TH-12 (default glass IOR) and {@code roughnessFloor}
   * @throws IllegalArgumentException if the case needs the Material's diffuse colour and {@code input} has none
   */
  public static Map<String, Object> map(MaterialInput input, int textureIndex, boolean textureHasAlpha,
                                        ExportConfig config) {
    boolean opaqueOnly = OPAQUE_ITEM_KINDS.contains(input.itemKind());   // G4
    float transparency = opaqueOnly ? 0 : Math.min(1f, input.transparency());
    if (input.mirror()) {
      return mirror(input);
    } else if (textureIndex != NO_TEXTURE) {
      return textured(input, textureIndex, textureHasAlpha, transparency, opaqueOnly, config);
    } else if (transparency > 0 && input.hasMaterial() && !input.textured()) {
      return glass(input, transparency, config);
    }
    // A textured shape whose image is missing keeps the textured case's opacity (PR:1281-1289); G4's kinds have
    // transparency 0 here, so they stay opaque.
    float alpha = input.textured() ? 1 - transparency : 1;
    if (input.hasMaterial() && input.lightingEnabled()) {
      return lit(input, alpha, config);
    }
    return unlit(input, alpha);
  }

  /**
   * Makes {@code material} (a result of {@link #map}) the material of a light-source shape (G10): adds
   * {@code emissiveFactor} = the light's colour divided by {@code max(1, largest channel)}, since glTF's factor stops
   * at 1. Visual only: the light's power and true colour are in {@code lights.mesh}, which the renderer reads. The
   * material keeps its case; an ordinary material never has the key, so {@code GlbWriter} never merges an emitter
   * with a shape that does not emit.
   *
   * @param material a map from {@link #map}; changed in place
   * @param lightColor the mesh light's linear colour ({@link LightUnits#meshColor}), channels 0 or more
   * @return {@code material}
   */
  public static Map<String, Object> emissive(Map<String, Object> material, float[] lightColor) {
    float scale = Math.max(1f, Math.max(lightColor[0], Math.max(lightColor[1], lightColor[2])));
    material.put("emissiveFactor", new ArrayList<Object>(
        Arrays.<Object>asList(lightColor[0] / scale, lightColor[1] / scale, lightColor[2] / scale)));
    return material;
  }

  /**
   * The roughness of Java 3D shininess {@code s}, from SunFlow's glossiness: {@code g = 10^(-ln s / ln 5)} (PR:1326, 1378),
   * the Phong exponent {@code n = 1 / g}, the Beckmann width {@code alpha = sqrt(2 / (n + 2))} and the glTF
   * {@code roughnessFactor = sqrt(alpha)}, which the renderer squares back to {@code alpha}; clamped to
   * {@code [floor, 1]}. 1 (matte) for s <= 1, where SunFlow draws no specular layer. s = 2, 16 and 128 give 0.808, 0.437
   * and 0.2096 (docs/scene-contract.md section 5).
   */
  static double roughness(float shininess, double floor) {
    if (!(shininess > 1)) {   // also NaN: matte
      return 1;
    }
    double glossiness = Math.pow(10, -Math.log(shininess) / Math.log(5));
    double exponent = 1 / glossiness;
    double alpha = Math.sqrt(2 / (exponent + 2));
    return Math.max(floor, Math.min(1, Math.sqrt(alpha)));
  }

  /**
   * The {@code extensions} of a lit or textured material for SunFlow's {@code uber} layer (T8), or null when it has
   * none: needs a Material, a shininess above 1 and a specular colour that is not black. The colour is linearised; a
   * negative channel (an MTL file may give one) is written as 0, glTF's minimum for {@code specularColorFactor} (AC-10-1).
   */
  private static Map<String, Object> specularExtensions(MaterialInput input) {
    float[] specular = input.specularColor();
    if (!input.hasMaterial() || !(input.shininess() > 1) || specular == null
        || !(Math.max(specular[0], Math.max(specular[1], specular[2])) > 0)) {
      return null;
    }
    Map<String, Object> layer = map("specularColorFactor", new ArrayList<Object>(Arrays.<Object>asList(
        AxisConvention.lin(Math.max(0f, specular[0])), AxisConvention.lin(Math.max(0f, specular[1])),
        AxisConvention.lin(Math.max(0f, specular[2])))));
    return map(SPECULAR_EXTENSION, layer);
  }

  // ---- the cases ----

  /** PR:1271-1278: the tint is the diffuse colour; with no Material SunFlow's mirror keeps its default, white. */
  private static Map<String, Object> mirror(MaterialInput input) {
    float[] diffuse = input.diffuseColor();
    List<Object> color = diffuse == null
        ? rgba(1, 1, 1, 1)
        : rgba(AxisConvention.lin(diffuse[0]), AxisConvention.lin(diffuse[1]), AxisConvention.lin(diffuse[2]), 1);
    return material(color, null, 1, 0, "OPAQUE", null, KIND_MIRROR);
  }

  /**
   * PR:1279-1337. The image supplies the colour (a white factor: SH3D resets a textured shape's diffuse colour to
   * white, j3d/ModelManager.java:1470-1483, and SunFlow's textured shaders ignore it), the shininess the roughness and
   * the specular colour the specular layer (PR:1316-1322).
   */
  private static Map<String, Object> textured(MaterialInput input, int textureIndex, boolean textureHasAlpha,
                                              float transparency, boolean opaqueOnly, ExportConfig config) {
    boolean blend = !opaqueOnly && (transparency > 0 || textureHasAlpha);
    return material(rgba(1, 1, 1, 1 - transparency), Integer.valueOf(textureIndex), 0,
        roughness(input.hasMaterial() ? input.shininess() : 1, config.tunable(ROUGHNESS_FLOOR)),
        blend ? "BLEND" : "OPAQUE", specularExtensions(input), null);
  }

  /**
   * PR:1345-1368. SunFlow's glass colour is {@code (1 - k) + k d} with {@code k = 1 - t}; the diffuse colour {@code d}
   * is linearised here. The IOR is the OBJ material's optical density when above 1, else TH-12 (PR:1349-1358). Thin
   * glass, no volume (contract section 2).
   */
  private static Map<String, Object> glass(MaterialInput input, float transparency, ExportConfig config) {
    float[] diffuse = requireDiffuse(input);
    List<Object> tint = rgba(tint(transparency, diffuse[0]), tint(transparency, diffuse[1]), tint(transparency, diffuse[2]), 1);
    Float density = input.opticalDensity();
    double ior = density != null && density > 1
        ? Double.parseDouble(density.toString())   // the float's own digits: 1.7f is 1.7, not 1.7000000476837158
        : config.threshold(GLASS_IOR_THRESHOLD);
    Map<String, Object> extensions = new LinkedHashMap<String, Object>();
    extensions.put("KHR_materials_transmission", map("transmissionFactor", 1));
    extensions.put("KHR_materials_ior", map("ior", ior));
    return material(tint, null, 0, 0, "OPAQUE", extensions, KIND_GLASS);
  }

  private static float tint(float transparency, float diffuseChannel) {
    return transparency + (1 - transparency) * AxisConvention.lin(diffuseChannel);
  }

  /** PR:1369-1387 (T8): roughness from the shininess, the specular layer from the specular colour; blended when {@code alpha < 1}. */
  private static Map<String, Object> lit(MaterialInput input, float alpha, ExportConfig config) {
    float[] diffuse = requireDiffuse(input);
    return material(
        rgba(AxisConvention.lin(diffuse[0]), AxisConvention.lin(diffuse[1]), AxisConvention.lin(diffuse[2]), alpha),
        null, 0, roughness(input.shininess(), config.tunable(ROUGHNESS_FLOOR)), alphaMode(alpha),
        specularExtensions(input), null);
  }

  /**
   * PR:1388-1401 (T11). With a Material and lighting disabled the colour is its diffuse colour (PR:1389); with no
   * Material it is the ColoringAttributes colour (PR:1393-1397), black if there is none (PR:1398-1400). Blended when
   * {@code alpha < 1}.
   */
  private static Map<String, Object> unlit(MaterialInput input, float alpha) {
    float[] color;
    if (input.hasMaterial()) {
      color = requireDiffuse(input);
    } else {
      color = input.coloringColor();
      if (color == null) {
        color = new float[] {0, 0, 0};
      }
    }
    Map<String, Object> extensions = new LinkedHashMap<String, Object>();
    extensions.put("KHR_materials_unlit", new LinkedHashMap<String, Object>());
    return material(
        rgba(AxisConvention.lin(color[0]), AxisConvention.lin(color[1]), AxisConvention.lin(color[2]), alpha),
        null, 0, 1, alphaMode(alpha), extensions, KIND_UNLIT);
  }

  /**
   * EX2 (Plan 9, decision D1; docs/scene-contract.md sections 2 and 5): marks {@code material}, the glass of a door or
   * window, with {@code extras.sh3d.windowGlass: true}. Does nothing to a material whose {@code extras.sh3d.kind} is not
   * {@code "glass"}. The caller passes a map of its own ({@link #map} returns a new one per call), so the same glass on
   * another piece keeps its unflagged map, and the .glb writer keeps the two apart.
   */
  @SuppressWarnings("unchecked")
  public static void markWindowGlass(Map<String, Object> material) {
    Object extras = material.get("extras");
    if (!(extras instanceof Map)) {
      return;
    }
    Object sh3d = ((Map<String, Object>) extras).get("sh3d");
    if (sh3d instanceof Map && KIND_GLASS.equals(((Map<String, Object>) sh3d).get("kind"))) {
      ((Map<String, Object>) sh3d).put("windowGlass", true);
    }
  }

  // ---- building the map ----

  private static float[] requireDiffuse(MaterialInput input) {
    float[] diffuse = input.diffuseColor();
    if (diffuse == null) {
      throw new IllegalArgumentException("The appearance has a Material but no diffuse colour");
    }
    return diffuse;
  }

  private static String alphaMode(float alpha) {
    return alpha < 1 ? "BLEND" : "OPAQUE";
  }

  private static List<Object> rgba(float red, float green, float blue, float alpha) {
    return new ArrayList<Object>(Arrays.<Object>asList(red, green, blue, alpha));
  }

  /** A glTF material: {@code pbrMetallicRoughness}, {@code alphaMode}, then {@code extensions} and {@code extras.sh3d.kind} if given. */
  private static Map<String, Object> material(List<Object> baseColorFactor, Integer textureIndex, double metallic,
                                              double roughness, String alphaMode, Map<String, Object> extensions,
                                              String kind) {
    Map<String, Object> pbr = new LinkedHashMap<String, Object>();
    pbr.put("baseColorFactor", baseColorFactor);
    if (textureIndex != null) {
      pbr.put("baseColorTexture", map("index", textureIndex));
    }
    pbr.put("metallicFactor", metallic);
    pbr.put("roughnessFactor", roughness);
    Map<String, Object> material = new LinkedHashMap<String, Object>();
    material.put("pbrMetallicRoughness", pbr);
    material.put("alphaMode", alphaMode);
    if (extensions != null) {
      material.put("extensions", extensions);
    }
    if (kind != null) {
      material.put("extras", map("sh3d", map("kind", kind)));
    }
    return material;
  }

  private static Map<String, Object> map(String key, Object value) {
    Map<String, Object> map = new LinkedHashMap<String, Object>();
    map.put(key, value);
    return map;
  }
}
