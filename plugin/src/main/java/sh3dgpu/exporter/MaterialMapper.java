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
 * <li><b>glass</b> (T9, PR:1340-1368): an untextured shape with a Material and {@code t > 0};</li>
 * <li><b>lit</b> (T8, PR:1369-1387): {@code roughness} from the shininess;</li>
 * <li><b>unlit</b> (T11, PR:1388-1401): lighting disabled, or no Material.</li>
 * </ol>
 * Walls, rooms and the ground ignore transparency (G4, PR:252, 264) and are never blended: they stay
 * {@code OPAQUE}, even with a texture that has alpha, because SH3D's SunFlow shaders draw their textures opaque.
 *
 * <p>Whether a material is textured is decided by {@code texture != null}, the image the caller embedded; the
 * {@link MaterialInput}'s own Java 3D texture is not read. A shape whose texture could not be embedded (or is
 * unusable, G8) passes null and is mapped as untextured. Not mapped here: {@code doubleSided} (the caller adds it,
 * ruling R4) and the light-source emission of G10.
 *
 * <p>Colours are written linear ({@link AxisConvention#lin(float)}); image textures stay sRGB (glTF's rule).
 */
public final class MaterialMapper {
  private static final String KIND_MIRROR = "mirror";
  private static final String KIND_GLASS = "glass";
  private static final String KIND_UNLIT = "unlit";

  /** Item kinds whose transparency SH3D ignores in the photo renderer (G4, PR:252, 264). */
  private static final List<String> OPAQUE_ITEM_KINDS = Collections.unmodifiableList(Arrays.asList("wall", "room", "ground"));

  /**
   * Java 3D's largest shininess: SH3D's 0..1 value times 128 (j3d/HomePieceOfFurniture3D.java:994), an OBJ {@code Ns} clamped
   * to 1..128 (j3d/OBJLoader.java:1708). The roughness mapping reaches its floor here (docs/scene-contract.md section 5).
   */
  private static final double MAX_SHININESS = 128;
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
   * @param texture the embedded image of the shape's texture, or null if the shape has none (or it did not embed)
   * @param textureIndex the glTF texture index {@code GlbWriter.addTexture} gave {@code texture}; unused when
   *     {@code texture} is null
   * @param config for TH-12 (default glass IOR) and {@code roughnessFloor}
   * @throws IllegalArgumentException if the case needs the Material's diffuse colour and {@code input} has none
   */
  public static Map<String, Object> map(MaterialInput input, TextureRef texture, int textureIndex, ExportConfig config) {
    boolean opaqueOnly = OPAQUE_ITEM_KINDS.contains(input.itemKind());   // G4
    float transparency = opaqueOnly ? 0 : Math.min(1f, input.transparency());
    if (input.mirror()) {
      return mirror(input);
    } else if (texture != null) {
      return textured(input, texture, textureIndex, transparency, opaqueOnly, config);
    } else if (transparency > 0 && input.hasMaterial()) {
      return glass(input, transparency, config);
    } else if (input.hasMaterial() && input.lightingEnabled()) {
      return lit(input, config);
    }
    return unlit(input);
  }

  /** The roughness of Java 3D shininess {@code s}: {@code clamp(1 - ln(s) / ln(128), floor, 1)}, 1 for s <= 1. */
  static double roughness(float shininess, double floor) {
    if (!(shininess > 1)) {   // also NaN: matte
      return 1;
    }
    return Math.max(floor, Math.min(1, 1 - Math.log(shininess) / Math.log(MAX_SHININESS)));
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
   * white, j3d/ModelManager.java:1470-1483, and SunFlow's textured shaders ignore it), the shininess the roughness (PR:1316-1318).
   */
  private static Map<String, Object> textured(MaterialInput input, TextureRef texture, int textureIndex,
                                              float transparency, boolean opaqueOnly, ExportConfig config) {
    boolean blend = !opaqueOnly && (transparency > 0 || texture.hasAlpha());
    return material(rgba(1, 1, 1, 1 - transparency), Integer.valueOf(textureIndex), 0,
        roughness(input.hasMaterial() ? input.shininess() : 1, config.tunable(ROUGHNESS_FLOOR)),
        blend ? "BLEND" : "OPAQUE", null, null);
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

  /** PR:1369-1387 (T8). */
  private static Map<String, Object> lit(MaterialInput input, ExportConfig config) {
    float[] diffuse = requireDiffuse(input);
    return material(rgba(AxisConvention.lin(diffuse[0]), AxisConvention.lin(diffuse[1]), AxisConvention.lin(diffuse[2]), 1),
        null, 0, roughness(input.shininess(), config.tunable(ROUGHNESS_FLOOR)), "OPAQUE", null, null);
  }

  /**
   * PR:1388-1401 (T11). With a Material and lighting disabled the colour is its diffuse colour (PR:1389); with no
   * Material it is the ColoringAttributes colour (PR:1393-1397), black if there is none (PR:1398-1400).
   */
  private static Map<String, Object> unlit(MaterialInput input) {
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
    return material(rgba(AxisConvention.lin(color[0]), AxisConvention.lin(color[1]), AxisConvention.lin(color[2]), 1),
        null, 0, 1, "OPAQUE", extensions, KIND_UNLIT);
  }

  // ---- building the map ----

  private static float[] requireDiffuse(MaterialInput input) {
    float[] diffuse = input.diffuseColor();
    if (diffuse == null) {
      throw new IllegalArgumentException("The appearance has a Material but no diffuse colour");
    }
    return diffuse;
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
