// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotSame;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import java.io.File;
import java.io.IOException;
import java.io.StringWriter;
import java.util.Collections;
import java.util.Map;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

/**
 * The SH3D appearance to glTF material mapping of docs/scene-contract.md section 5 (G4, G9, T8-T11), on
 * MaterialInputs built directly: no Java 3D node is needed, so it runs headless in WSL. Config values are read
 * from config/*.json, never written here as literals. Materials are checked as the JSON they will be written as.
 */
class MaterialMapperTest {
  private static final ObjectMapper JSON = new ObjectMapper();
  /** Float rounding allowed on a colour or factor (the mapper works in float, the expected values in double). */
  private static final double EPSILON = 1e-6;
  private static final float[] DIFFUSE = {0.2f, 0.4f, 0.6f};
  /** Whether the embedded image has alpha: all the mapper knows of it besides its index (it reads no pixels). */
  private static final boolean OPAQUE_IMAGE = false;
  private static final boolean ALPHA_IMAGE = true;
  private static final int TEXTURE_INDEX = 3;

  /**
   * The roughness floor before the settings review dropped it to 0 (BL-135: the shipped default is no clamp); the clamp
   * stays in the mapper, so the tests of it pass this value in.
   */
  private static final String FITTED_FLOOR = "0.05";

  private final ExportConfig config = ExportConfig.load();
  private final ExportConfig floored = config.withOverrides(Collections.singletonMap("roughnessFloor", FITTED_FLOOR));

  // ---- helpers ----

  private static double readTunable(String key) throws IOException {
    return JSON.readTree(new File(System.getProperty("sunroom.configDir"), "tunables.json")).get(key).asDouble();
  }

  private static double readThreshold(String id) throws IOException {
    return JSON.readTree(new File(System.getProperty("sunroom.configDir"), "thresholds.json"))
        .get("thresholds").get(id).get("value").asDouble();
  }

  /** sRGB to linear, written out here so the test does not lean on AxisConvention. */
  private static double lin(double c) {
    return c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
  }

  /** A lit material: Material present, lighting on, the given shininess and transparency, no texture. */
  private static MaterialInput lit(String itemKind, float shininess, float transparency) {
    return new MaterialInput(itemKind, false, true, true, DIFFUSE, shininess, transparency, null, null, null);
  }

  /** A lit material with a specular colour (T8): lighting on, no texture, the given shininess and specular colour. */
  private static MaterialInput shiny(String itemKind, float shininess, float[] specular) {
    return new MaterialInput(itemKind, false, true, true, DIFFUSE, shininess, specular, 0f, null, null, null, false);
  }

  /**
   * SunFlow's shininess to roughness (PR:1326, 1378): glossiness g = 10^(-ln s / ln 5), Phong exponent n = 1 / g, Beckmann
   * alpha = sqrt(2 / (n + 2)), glTF roughness = sqrt(alpha) (the renderer squares it). Written out here step by step,
   * not by calling the mapper; the floor is applied by the caller.
   */
  private static double sunflowRoughness(double shininess) {
    double glossiness = Math.pow(10, -Math.log(shininess) / Math.log(5));
    double exponent = 1 / glossiness;
    double alpha = Math.sqrt(2 / (exponent + 2));
    return Math.sqrt(alpha);
  }

  /** The material as it is written to the .glb, so list and number types are what a reader sees. */
  private static JsonNode written(Map<String, Object> material) throws IOException {
    StringWriter text = new StringWriter();
    JsonWriter.write(material, text);
    return JSON.readTree(text.toString());
  }

  /** Mapped with an embedded image at {@link #TEXTURE_INDEX}. */
  private JsonNode map(MaterialInput input, boolean imageHasAlpha) throws IOException {
    return written(MaterialMapper.map(input, TEXTURE_INDEX, imageHasAlpha, config));
  }

  /** Mapped with no embedded image. */
  private JsonNode map(MaterialInput input) throws IOException {
    return written(MaterialMapper.map(input, MaterialMapper.NO_TEXTURE, false, config));
  }

  /** Mapped with no embedded image, under the roughness floor of {@link #FITTED_FLOOR}. */
  private JsonNode mapFloored(MaterialInput input) throws IOException {
    return written(MaterialMapper.map(input, MaterialMapper.NO_TEXTURE, false, floored));
  }

  private static void assertColor(double[] expectedRgb, double expectedAlpha, JsonNode material, String what) {
    JsonNode factor = material.get("pbrMetallicRoughness").get("baseColorFactor");
    assertEquals(4, factor.size(), what + ": baseColorFactor is r, g, b, a");
    for (int i = 0; i < 3; i++) {
      assertEquals(expectedRgb[i], factor.get(i).asDouble(), EPSILON, what + ": channel " + i);
    }
    assertEquals(expectedAlpha, factor.get(3).asDouble(), EPSILON, what + ": alpha");
  }

  private static double[] linear(float[] srgb) {
    return new double[] {lin(srgb[0]), lin(srgb[1]), lin(srgb[2])};
  }

  private static double roughness(JsonNode material) {
    return material.get("pbrMetallicRoughness").get("roughnessFactor").asDouble();
  }

  private static String kind(JsonNode material) {
    JsonNode kind = material.path("extras").path("sh3d").path("kind");
    return kind.isMissingNode() ? null : kind.asText();
  }

  private static JsonNode specularColorFactor(JsonNode material) {
    return material.path("extensions").path("KHR_materials_specular").path("specularColorFactor");
  }

  private static boolean hasExtension(JsonNode material, String name) {
    return material.has("extensions") && material.get("extensions").has(name);
  }

  // ---- T8: lit materials ----

  @Test
  @Tag("AC-15-2")
  void AC_15_2_roughnessFollowsSunflowsFormulaWithTheConfiguredFloor() throws IOException {
    double floor = readTunable("roughnessFloor");
    for (float shininess : new float[] {1.5f, 32f, 128f}) {
      JsonNode material = map(lit("furniture", shininess, 0f));

      double expected = Math.max(floor, Math.min(1, sunflowRoughness(shininess)));
      assertEquals(expected, roughness(material), EPSILON, "roughness at shininess " + shininess);
      assertEquals(0, material.get("pbrMetallicRoughness").get("metallicFactor").asDouble(), 0,
          "a lit material is dielectric at shininess " + shininess);
      assertColor(linear(DIFFUSE), 1, material, "lit base colour at shininess " + shininess);
      assertEquals("OPAQUE", material.get("alphaMode").asText());
      assertFalse(hasExtension(material, "KHR_materials_transmission"));
      assertFalse(hasExtension(material, "KHR_materials_unlit"));
    }
    assertEquals(1, roughness(map(lit("furniture", 1f, 0f))), 0, "matte (s = 1) is fully rough");
    assertTrue(roughness(map(lit("furniture", 32f, 0f))) < 1, "SH3D's shiny 0.25 (s = 32) is smoother than matte");
    assertTrue(roughness(map(lit("furniture", 128f, 0f))) < roughness(map(lit("furniture", 32f, 0f))),
        "a higher shininess is smoother");
  }

  @Test
  @Tag("AC-15-2")
  void AC_15_2_roughnessStaysInRangeForShininessOutsideOneTo128() throws IOException {
    double floor = readTunable("roughnessFloor");

    assertEquals(1, roughness(map(lit("furniture", 0.5f, 0f))), 0, "below 1 reads as matte");
    assertEquals(1, roughness(map(lit("furniture", 0f, 0f))), 0, "zero reads as matte, not infinity");
    assertEquals(1, roughness(map(lit("furniture", Float.NaN, 0f))), 0, "NaN reads as matte");
    assertEquals(sunflowRoughness(500), roughness(map(lit("furniture", 500f, 0f))), EPSILON,
        "above 128 goes on along the formula");
    assertEquals(sunflowRoughness(1e6f), roughness(map(lit("furniture", 1e6f, 0f))), EPSILON,
        "the shipped floor is " + floor + ": a huge shininess keeps the formula's roughness");
    assertEquals(0, floor, 0, "the reviewed default is no floor (BL-135)");
    assertEquals(Double.parseDouble(FITTED_FLOOR), roughness(mapFloored(lit("furniture", 1e6f, 0f))), 0,
        "a huge shininess stops at a floor that is set");
  }

  @Test
  @Tag("AC-15-2")
  void BL_135_theShippedConfigTakesTheUnclampedRoughnessAndAFloorOverrideClampsIt() throws IOException {
    float shininess = 1e6f;   // far above 128: the formula's own roughness is below the fitted floor
    double floor = Double.parseDouble(FITTED_FLOOR);

    double unclamped = roughness(written(MaterialMapper.map(lit("furniture", shininess, 0f), MaterialMapper.NO_TEXTURE,
        false, config)));
    double clamped = roughness(written(MaterialMapper.map(lit("furniture", shininess, 0f), MaterialMapper.NO_TEXTURE,
        false, floored)));

    assertEquals(floor, clamped, 0, "the overridden floor clamps");
    assertEquals(sunflowRoughness(shininess), unclamped, EPSILON, "the shipped config has no floor: the formula's roughness");
    assertTrue(unclamped < floor, "the override changes the exported roughness: " + unclamped + " < " + floor);
  }

  @Test
  @Tag("T8")
  void T8_roughnessFollowsSunflowsGlossiness() throws IOException {
    // Checked by hand from PR:1326 (g = 10^(-ln s / ln 5)): s 2 -> g 0.371, n 2.69, alpha 0.653, roughness 0.808;
    // s 16 -> g 0.0189, n 52.8, alpha 0.191, roughness 0.437; s 128 -> g 9.7e-4, n 1035, alpha 0.0439, roughness 0.2096.
    double[][] cases = {{2, 0.808}, {16, 0.437}, {128, 0.2096}};
    double floor = Double.parseDouble(FITTED_FLOOR);
    for (double[] c : cases) {
      float shininess = (float) c[0];

      assertEquals(c[1], sunflowRoughness(shininess), 5e-4, "the test's own formula at s " + shininess);
      assertEquals(sunflowRoughness(shininess), roughness(map(lit("furniture", shininess, 0f))), EPSILON,
          "lit roughness at s " + shininess);
      assertEquals(sunflowRoughness(shininess), roughness(map(lit("furniture", shininess, 0f), OPAQUE_IMAGE)), EPSILON,
          "textured roughness at s " + shininess);
      assertEquals(sunflowRoughness(shininess), MaterialMapper.roughness(shininess, floor), EPSILON,
          "the mapper's own function at s " + shininess);
      assertTrue(sunflowRoughness(shininess) > floor, "s " + shininess + " is above the floor, so the floor does not show");
    }
    assertEquals(1, MaterialMapper.roughness(1f, floor), 0, "s = 1 stays matte");
    assertEquals(floor, MaterialMapper.roughness(1e6f, floor), 0, "the floor still clamps from below");
  }

  @Test
  @Tag("T8")
  void T8_aShinyMaterialCarriesItsSpecularColour() throws IOException {
    float[] grey = {0.5f, 0.5f, 0.5f};
    float[] tinted = {0.5f, 0.25f, 1f};
    for (float[] specular : new float[][] {grey, tinted}) {
      JsonNode material = map(shiny("furniture", 64f, specular));

      JsonNode factor = specularColorFactor(material);
      assertEquals(3, factor.size(), "specularColorFactor is r, g, b");
      for (int i = 0; i < 3; i++) {
        assertEquals(lin(specular[i]), factor.get(i).asDouble(), EPSILON, "linearised like every contract colour, channel " + i);
      }
      assertEquals(1, material.get("extensions").size(), "the one extension; no specularFactor (its default 1 stands)");
      assertFalse(material.get("extensions").get("KHR_materials_specular").has("specularFactor"));
      assertEquals(sunflowRoughness(64), roughness(material), EPSILON, "its roughness is SunFlow's");
      assertColor(linear(DIFFUSE), 1, material, "the base colour is the diffuse colour as before");
      assertEquals(0, material.get("pbrMetallicRoughness").get("metallicFactor").asDouble(), 0);
      assertNull(kind(material));
    }
    // The textured case (PR:1316-1322): the image is the base colour, the specular layer the same.
    JsonNode textured = map(shiny("furniture", 64f, tinted), OPAQUE_IMAGE);
    assertEquals(lin(0.25), specularColorFactor(textured).get(1).asDouble(), EPSILON, "a textured shiny material too");
    assertEquals(TEXTURE_INDEX, textured.get("pbrMetallicRoughness").get("baseColorTexture").get("index").asInt());
    assertColor(new double[] {1, 1, 1}, 1, textured, "the image supplies the colour");
    // A blended lit material (a transparent shape whose texture could not be shown) keeps the layer.
    MaterialInput curtain = new MaterialInput("furniture", false, true, true, DIFFUSE, 64f, grey, 0.25f, null, null, null, true);
    JsonNode blended = map(curtain);
    assertEquals("BLEND", blended.get("alphaMode").asText());
    assertEquals(lin(0.5), specularColorFactor(blended).get(0).asDouble(), EPSILON);
    // The extension is a plain value that a caller may add to, like the rest of the map.
    Map<String, Object> first = MaterialMapper.map(shiny("furniture", 64f, grey), MaterialMapper.NO_TEXTURE, false, config);
    Map<String, Object> second = MaterialMapper.map(shiny("furniture", 64f, grey), MaterialMapper.NO_TEXTURE, false, config);
    assertNotSame(first.get("extensions"), second.get("extensions"));
  }

  @Test
  @Tag("T8")
  @Tag("AC-10-1")
  void T8_aNegativeSpecularChannelIsWrittenAsZero() throws IOException {
    // An MTL file may give a negative Ks channel; glTF's specularColorFactor has a minimum of 0, so the package stays
    // valid (AC-10-1) with that channel at 0 and the others as they are.
    JsonNode factor = specularColorFactor(map(shiny("furniture", 64f, new float[] {-0.2f, 0.5f, 1f})));
    assertEquals(0, factor.get(0).asDouble(), 0, "the negative channel");
    assertEquals(lin(0.5), factor.get(1).asDouble(), EPSILON);
    assertEquals(lin(1), factor.get(2).asDouble(), EPSILON);
  }

  @Test
  @Tag("T8")
  void T8_noSpecularForBlackSpecularOrLowShininess() throws IOException {
    float[] white = {1f, 1f, 1f};
    float[] black = {0f, 0f, 0f};
    // Review Focus 5: black specular, or shininess of 1 or less, gets no specular layer (no extension). A shiny material
    // with a black specular colour still takes SunFlow's roughness, for one formula for every s > 1; the renderer then
    // keeps Plan 2's mapping for it (glossy2, ks 0.04). A material with s <= 1 is matte (roughness 1) as before.
    JsonNode blackSpecular = map(shiny("furniture", 64f, black));
    assertFalse(hasExtension(blackSpecular, "KHR_materials_specular"), "black specular colour: no layer");
    assertFalse(blackSpecular.has("extensions"));
    assertEquals(sunflowRoughness(64), roughness(blackSpecular), EPSILON, "its roughness still follows s");
    assertFalse(hasExtension(map(shiny("furniture", 64f, black), OPAQUE_IMAGE), "KHR_materials_specular"));
    assertFalse(hasExtension(map(lit("furniture", 64f, 0f)), "KHR_materials_specular"), "no specular colour given: none");
    for (float shininess : new float[] {1f, 0.5f, 0f, Float.NaN}) {
      JsonNode matte = map(shiny("furniture", shininess, white));
      assertFalse(hasExtension(matte, "KHR_materials_specular"), "shininess " + shininess + " is matte");
      assertEquals(1, roughness(matte), 0, "shininess " + shininess);
      assertFalse(hasExtension(map(shiny("furniture", shininess, white), OPAQUE_IMAGE), "KHR_materials_specular"),
          "textured, shininess " + shininess);
    }
    // Never a mirror, glass or unlit material.
    MaterialInput mirror = new MaterialInput("furniture", true, true, true, DIFFUSE, 64f, white, 0f, null, null, null, false);
    assertFalse(hasExtension(map(mirror), "KHR_materials_specular"), "a mirror");
    assertFalse(hasExtension(map(mirror, ALPHA_IMAGE), "KHR_materials_specular"), "a textured mirror");
    MaterialInput glass = new MaterialInput("furniture", false, true, true, DIFFUSE, 64f, white, 0.6f, null, null, null, false);
    assertFalse(hasExtension(map(glass), "KHR_materials_specular"), "glass");
    assertTrue(hasExtension(map(glass), "KHR_materials_transmission"), "(still glass)");
    MaterialInput unlit = new MaterialInput("furniture", false, true, false, DIFFUSE, 64f, white, 0f, null, null, null, false);
    assertFalse(hasExtension(map(unlit), "KHR_materials_specular"), "unlit");
    assertTrue(hasExtension(map(unlit), "KHR_materials_unlit"), "(still unlit)");
    MaterialInput noMaterial = new MaterialInput("furniture", false, false, false, null, 64f, white, 0f,
        new float[] {0.5f, 0.5f, 0.5f}, null, null, false);
    assertFalse(hasExtension(map(noMaterial), "KHR_materials_specular"), "no Material at all");
    // Walls, rooms and the ground are lit materials like any other.
    for (String itemKind : new String[] {"wall", "room", "ground"}) {
      assertTrue(hasExtension(map(shiny(itemKind, 64f, white)), "KHR_materials_specular"), itemKind + " is lit");
    }
  }

  // ---- G4: walls, rooms and the ground are never transmissive or blended ----

  @Test
  @Tag("AC-13-2")
  void AC_13_2_wallRoomAndGroundWithTransparencyStayOpaque() throws IOException {
    for (String itemKind : new String[] {"wall", "room", "ground"}) {
      JsonNode material = map(lit(itemKind, 1f, 0.5f));

      assertEquals("OPAQUE", material.get("alphaMode").asText(), itemKind);
      assertFalse(hasExtension(material, "KHR_materials_transmission"), itemKind + " is never transmissive");
      assertFalse(hasExtension(material, "KHR_materials_ior"), itemKind);
      assertColor(linear(DIFFUSE), 1, material, itemKind + " keeps its own colour and full alpha");
      assertNull(kind(material), itemKind + " is an ordinary lit material, not glass");
    }
  }

  @Test
  @Tag("AC-13-2")
  void AC_13_2_texturedWallWithTransparencyOrAlphaStaysOpaque() throws IOException {
    MaterialInput wall = new MaterialInput("wall", false, true, true, DIFFUSE, 1f, 0.5f, null, null, null);

    for (boolean imageHasAlpha : new boolean[] {OPAQUE_IMAGE, ALPHA_IMAGE}) {
      JsonNode material = map(wall, imageHasAlpha);

      assertEquals("OPAQUE", material.get("alphaMode").asText(), "textured wall, image alpha " + imageHasAlpha);
      assertColor(new double[] {1, 1, 1}, 1, material, "textured wall");
      assertEquals(TEXTURE_INDEX, material.get("pbrMetallicRoughness").get("baseColorTexture").get("index").asInt());
    }
  }

  // ---- T9: glass ----

  @Test
  @Tag("AC-13-1")
  void AC_13_1_untexturedTransparentFurnitureIsGlassTintedByTransparencyAndDiffuse() throws IOException {
    float t = 0.6f;
    MaterialInput glass = new MaterialInput("furniture", false, true, true, DIFFUSE, 1f, t, null, null, null);

    JsonNode material = map(glass);

    double[] expected = new double[3];
    for (int i = 0; i < 3; i++) {
      expected[i] = t + (1 - t) * lin(DIFFUSE[i]);   // PR:1360-1363 with lin(d) for d
    }
    assertColor(expected, 1, material, "glass tint");
    assertEquals(1, material.get("extensions").get("KHR_materials_transmission").get("transmissionFactor").asDouble(), 0);
    assertEquals(0, roughness(material), 0, "glass is smooth");
    assertEquals("glass", kind(material));
    assertEquals("OPAQUE", material.get("alphaMode").asText(), "glass transmits, it does not blend");
    assertFalse(hasExtension(material, "KHR_materials_unlit"));
  }

  @Test
  @Tag("AC-13-1")
  void AC_13_1_glassIorIsTh12UnlessTheModelGivesADensityAboveOne() throws IOException {
    double th12 = readThreshold("TH-12");
    Float[] densities = {null, 1.0f, 0.9f, 1.7f};
    double[] expected = {th12, th12, th12, 1.7};   // SH3D's own rule: density <= 1 means no usable density (PR:1352-1354)
    for (int i = 0; i < densities.length; i++) {
      MaterialInput glass = new MaterialInput("furniture", false, true, true, DIFFUSE, 1f, 0.6f, null, densities[i], null);

      JsonNode material = map(glass);

      assertEquals(expected[i], material.get("extensions").get("KHR_materials_ior").get("ior").asDouble(), EPSILON,
          "ior for optical density " + densities[i]);
    }
  }

  @Test
  @Tag("AC-13-1")
  void AC_13_1_transparentShapeWithoutAMaterialIsNotGlass() throws IOException {
    // PR:1340 and 1392-1401: glass needs a Material (its diffuse colour); without one SH3D writes a constant colour.
    MaterialInput bare = new MaterialInput("furniture", false, false, false, null, 1f, 0.6f, null, null, null);

    JsonNode material = map(bare);

    assertEquals("unlit", kind(material));
    assertFalse(hasExtension(material, "KHR_materials_transmission"));
  }

  // ---- T10: textures ----

  @Test
  @Tag("AC-13-3")
  void AC_13_3_texturedFurnitureWithTransparencyBlendsWithAlphaOneMinusT() throws IOException {
    MaterialInput curtain = new MaterialInput("furniture", false, true, true, DIFFUSE, 1f, 0.25f, null, null, null);

    JsonNode material = map(curtain, OPAQUE_IMAGE);

    assertEquals("BLEND", material.get("alphaMode").asText());
    assertColor(new double[] {1, 1, 1}, 0.75, material, "the image supplies the colour; the factor only the alpha");
    assertEquals(TEXTURE_INDEX, material.get("pbrMetallicRoughness").get("baseColorTexture").get("index").asInt());
    assertFalse(hasExtension(material, "KHR_materials_transmission"), "a transparent texture is never glass (T9 / T10 split)");
    assertNull(kind(material));
  }

  @Test
  @Tag("AC-13-3")
  void AC_13_3_texturedFurnitureWithAnImageThatHasAlphaBlendsAtFullFactor() throws IOException {
    MaterialInput plant = new MaterialInput("furniture", false, true, true, DIFFUSE, 1f, 0f, null, null, null);

    JsonNode material = map(plant, ALPHA_IMAGE);

    assertEquals("BLEND", material.get("alphaMode").asText(), "plant leaves: alpha comes from the image");
    assertColor(new double[] {1, 1, 1}, 1, material, "no transparency, so the factor alpha is 1");
  }

  @Test
  @Tag("AC-13-3")
  void AC_13_3_texturedOpaqueFurnitureIsOpaqueAndKeepsTheRoughnessMapping() throws IOException {
    MaterialInput shiny = new MaterialInput("furniture", false, true, true, DIFFUSE, 32f, 0f, null, null, null);

    JsonNode material = map(shiny, OPAQUE_IMAGE);

    assertEquals("OPAQUE", material.get("alphaMode").asText());
    assertColor(new double[] {1, 1, 1}, 1, material, "textured");
    assertEquals(sunflowRoughness(32), roughness(material), EPSILON, "textured shiny (PR:1316-1318)");
    assertEquals(0, material.get("pbrMetallicRoughness").get("metallicFactor").asDouble(), 0);
  }

  @Test
  @Tag("AC-13-3")
  void AC_13_3_texturedWithoutAMaterialStillUsesTheImage() throws IOException {
    MaterialInput bare = new MaterialInput("furniture", false, false, false, null, 1f, 0f, null, null, null);

    JsonNode material = map(bare, OPAQUE_IMAGE);

    assertEquals(TEXTURE_INDEX, material.get("pbrMetallicRoughness").get("baseColorTexture").get("index").asInt());
    assertEquals(1, roughness(material), 0, "no Material means shininess 1: matte");
    assertFalse(hasExtension(material, "KHR_materials_unlit"), "PR:1279 handles a texture before it looks at lighting");
  }

  @Test
  @Tag("AC-13-3")
  void AC_13_3_transparentFurnitureWhoseTextureCannotBeShownBlendsAndIsNeverGlass() throws IOException {
    // SH3D draws the shape textured at opacity 1 - t (T10, PR:1279-1289); glass is for shapes without a texture (T9,
    // PR:1338-1368). Here the image is missing: its UVs were dropped (G8) or it did not embed.
    float t = 0.25f;
    MaterialInput curtain = new MaterialInput("furniture", false, true, true, DIFFUSE, 32f, t, null, null, null, true);

    JsonNode material = map(curtain);

    assertEquals("BLEND", material.get("alphaMode").asText());
    assertColor(linear(DIFFUSE), 1 - t, material, "its own colour at the textured opacity 1 - t");
    assertFalse(hasExtension(material, "KHR_materials_transmission"), "never glass (T9 / T10 split)");
    assertFalse(hasExtension(material, "KHR_materials_ior"));
    assertNull(kind(material), "an ordinary material");
    assertFalse(material.get("pbrMetallicRoughness").has("baseColorTexture"), "no image to sample");
    assertEquals(sunflowRoughness(32), roughness(material), EPSILON, "the lit case's roughness");
    MaterialInput constant = new MaterialInput("furniture", false, true, false, DIFFUSE, 1f, t, null, null, null, true);
    JsonNode unlit = map(constant);
    assertEquals("unlit", kind(unlit), "lighting off: the unlit case, still not glass");
    assertEquals("BLEND", unlit.get("alphaMode").asText());
    assertColor(linear(DIFFUSE), 1 - t, unlit, "unlit at the textured opacity 1 - t");
    for (String itemKind : new String[] {"wall", "room", "ground"}) {
      MaterialInput surface = new MaterialInput(itemKind, false, true, true, DIFFUSE, 1f, 0.5f, null, null, null, true);

      JsonNode opaque = map(surface);

      assertEquals("OPAQUE", opaque.get("alphaMode").asText(), itemKind + " stays opaque (G4, R10)");
      assertColor(linear(DIFFUSE), 1, opaque, itemKind);
    }
  }

  // ---- T11: unlit ----

  @Test
  @Tag("AC-15-3")
  void AC_15_3_lightingDisabledIsUnlitWithTheDiffuseColour() throws IOException {
    MaterialInput constant = new MaterialInput("furniture", false, true, false, DIFFUSE, 1f, 0f,
        new float[] {0.9f, 0.9f, 0.9f}, null, null);

    JsonNode material = map(constant);

    assertTrue(hasExtension(material, "KHR_materials_unlit"));
    assertEquals(0, material.get("extensions").get("KHR_materials_unlit").size(), "KHR_materials_unlit is an empty object");
    assertEquals("unlit", kind(material));
    assertColor(linear(DIFFUSE), 1, material, "PR:1389 uses the diffuse colour when there is a Material");
    assertEquals("OPAQUE", material.get("alphaMode").asText());
    assertFalse(hasExtension(material, "KHR_materials_transmission"));
  }

  @Test
  @Tag("AC-15-3")
  void AC_15_3_noMaterialIsUnlitWithTheColoringAttributesColour() throws IOException {
    float[] coloring = {0.5f, 0.25f, 1f};
    MaterialInput bare = new MaterialInput("furniture", false, false, false, null, 1f, 0f, coloring, null, null);

    JsonNode material = map(bare);

    assertTrue(hasExtension(material, "KHR_materials_unlit"));
    assertEquals("unlit", kind(material));
    assertColor(linear(coloring), 1, material, "PR:1394-1397");
  }

  @Test
  @Tag("AC-15-3")
  void AC_15_3_noMaterialAndNoColourIsBlackUnlit() throws IOException {
    MaterialInput bare = new MaterialInput("furniture", false, false, false, null, 1f, 0f, null, null, null);

    JsonNode material = map(bare);

    assertTrue(hasExtension(material, "KHR_materials_unlit"));
    assertEquals("unlit", kind(material));
    assertColor(new double[] {0, 0, 0}, 1, material, "PR:1398-1400 writes black");
  }

  // ---- G9: mirrors ----

  @Test
  @Tag("AC-14-1")
  void AC_14_1_mirrorWinsOverTextureTransparencyAndUnlit() throws IOException {
    MaterialInput[] mirrors = {
      new MaterialInput("furniture", true, true, true, DIFFUSE, 1f, 0f, null, null, null),
      new MaterialInput("furniture", true, true, true, DIFFUSE, 32f, 0.5f, null, 1.7f, null),
      new MaterialInput("furniture", true, true, false, DIFFUSE, 1f, 0f, null, null, null),
    };
    for (int i = 0; i < mirrors.length; i++) {
      for (boolean textured : new boolean[] {false, true}) {
        JsonNode material = textured ? map(mirrors[i], ALPHA_IMAGE) : map(mirrors[i]);
        String what = "mirror " + i + (textured ? " with a texture" : "");

        JsonNode pbr = material.get("pbrMetallicRoughness");
        assertEquals(1, pbr.get("metallicFactor").asDouble(), 0, what);
        assertEquals(0, pbr.get("roughnessFactor").asDouble(), 0, what);
        assertColor(linear(DIFFUSE), 1, material, what + ": tint is the diffuse colour (PR:1271-1278)");
        assertEquals("mirror", kind(material), what);
        assertFalse(pbr.has("baseColorTexture"), what + ": no texture");
        assertEquals("OPAQUE", material.get("alphaMode").asText(), what);
        assertFalse(hasExtension(material, "KHR_materials_transmission"), what);
        assertFalse(hasExtension(material, "KHR_materials_unlit"), what);
      }
    }
  }

  @Test
  @Tag("AC-14-1")
  void AC_14_1_mirrorWithoutAMaterialIsWhite() throws IOException {
    MaterialInput bare = new MaterialInput("furniture", true, false, false, null, 1f, 0f, null, null, null);

    JsonNode material = map(bare);

    assertEquals("mirror", kind(material));
    assertColor(new double[] {1, 1, 1}, 1, material, "SunFlow's mirror shader defaults to white when PR:1273 sets no colour");
  }

  // ---- light-source shapes (G10) ----

  @Test
  @Tag("AC-11-2")
  void AC_11_2_aLightSourceMaterialIsEmissive() throws IOException {
    MaterialInput input = lit("furniture", 32f, 0f);
    JsonNode plain = map(input);

    JsonNode emissive = written(MaterialMapper.emissive(
        MaterialMapper.map(input, MaterialMapper.NO_TEXTURE, false, config), new float[] {0.5f, 0.25f, 0.125f}));
    JsonNode bright = written(MaterialMapper.emissive(
        MaterialMapper.map(input, MaterialMapper.NO_TEXTURE, false, config), new float[] {2f, 1f, 0.5f}));

    assertEquals("[0.5,0.25,0.125]", emissive.get("emissiveFactor").toString(),
        "a colour within 0..1 is the emissive factor as it is");
    assertEquals("[1.0,0.5,0.25]", bright.get("emissiveFactor").toString(),
        "a colour above 1 is divided by its largest channel: glTF's factor stops at 1");
    ((com.fasterxml.jackson.databind.node.ObjectNode) emissive).remove("emissiveFactor");
    assertEquals(plain, emissive, "the emitter keeps the material of its case (here lit); only the emission is added");
    assertFalse(plain.has("emissiveFactor"), "an ordinary material has no emission, so GlbWriter never merges the two");
    JsonNode black = written(MaterialMapper.emissive(
        MaterialMapper.map(input, MaterialMapper.NO_TEXTURE, false, config), new float[] {0, 0, 0}));
    assertEquals("[0.0,0.0,0.0]", black.get("emissiveFactor").toString(),
        "a black emitter still says it is one");
  }

  // ---- shape of the result ----

  @Test
  void everyCaseReturnsAFreshMapThatJsonWriterAcceptsAndDedupsByContent() throws IOException {
    MaterialInput input = lit("furniture", 32f, 0f);

    Map<String, Object> first = MaterialMapper.map(input, MaterialMapper.NO_TEXTURE, false, config);
    Map<String, Object> second = MaterialMapper.map(input, MaterialMapper.NO_TEXTURE, false, config);

    assertNotSame(first, second);
    assertNotSame(first.get("pbrMetallicRoughness"), second.get("pbrMetallicRoughness"));
    assertEquals(written(first), written(second), "same input, same JSON (GlbWriter dedups on it)");
    first.put("doubleSided", true);   // what SceneExporter does to its copy for a double-sided primitive (R4)
    assertFalse(written(second).has("doubleSided"), "a caller's change to one result never reaches another");
    assertFalse(written(MaterialMapper.map(input, MaterialMapper.NO_TEXTURE, false, config)).has("doubleSided"));
  }

  @Test
  void aMaterialWithAMaterialFlagButNoDiffuseColourIsRejected() {
    MaterialInput broken = new MaterialInput("furniture", false, true, true, null, 1f, 0f, null, null, null);

    IllegalArgumentException e = assertThrows(IllegalArgumentException.class,
        () -> MaterialMapper.map(broken, MaterialMapper.NO_TEXTURE, false, config));

    assertTrue(e.getMessage().contains("diffuse"), e.getMessage());
  }
  // ---- EX2: the glass of a door or window is flagged (Plan 9, D1) ----

  @Test
  void markWindowGlassFlagsGlassOnly() throws IOException {
    MaterialInput glass = new MaterialInput("furniture", false, true, true, DIFFUSE, 1f, 0.6f, null, null, null);
    Map<String, Object> flagged = MaterialMapper.map(glass, MaterialMapper.NO_TEXTURE, false, config);
    MaterialMapper.markWindowGlass(flagged);
    JsonNode written = written(flagged);
    assertEquals("glass", kind(written));
    assertTrue(written.path("extras").path("sh3d").path("windowGlass").asBoolean(false), "glass gains the flag");
    assertEquals(2, written.path("extras").path("sh3d").size(), "kind and windowGlass only");
    assertEquals(((ObjectNode) map(glass)).without("extras"), ((ObjectNode) written).without("extras"),
        "the flag is all that changes");

    float[] white = {1f, 1f, 1f};
    MaterialInput[] others = {
      lit("furniture", 1f, 0f),
      new MaterialInput("furniture", false, true, false, DIFFUSE, 64f, white, 0f, null, null, null, false),
      new MaterialInput("furniture", true, true, true, DIFFUSE, 64f, white, 0f, null, null, null, false),
    };
    for (MaterialInput input : others) {
      Map<String, Object> material = MaterialMapper.map(input, MaterialMapper.NO_TEXTURE, false, config);
      JsonNode before = written(material);
      MaterialMapper.markWindowGlass(material);
      assertEquals(before, written(material), "unchanged: " + kind(before));
    }
  }
}
