// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.CatalogTexture;
import com.eteks.sweethome3d.model.Compass;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.HomeTexture;
import com.eteks.sweethome3d.model.ObserverCamera;
import com.eteks.sweethome3d.tools.URLContent;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.awt.image.BufferedImage;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Calendar;
import java.util.Collections;
import java.util.GregorianCalendar;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.TimeZone;
import javax.imageio.ImageIO;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

/**
 * The {@code SH3D_render} document (AC-10-1): a writer fed fixed inputs writes JSON that the schema accepts, next to a
 * tiny {@code .glb} whose nodes it names. The package lands in build/test-packages/json-only, which
 * {@code ./gradlew validateTestPackages} checks with tools/validate_package.py (glTF validator, schema, hash).
 * Expected config values are read from config/*.json, never written here as literals.
 */
class RenderJsonWriterTest {
  private static final ObjectMapper JSON = new ObjectMapper();
  private static final int GROUND_COLOR = 0x808080;
  private static final int HOME_LIGHT_COLOR = 0xD0D0D0;
  private static final Instant EXPORTED_AT = Instant.parse("2026-11-17T10:00:00Z");
  /** GPU Photo's brightness for the package: a third of an EV, as the slider gives it. */
  private static final double EXPOSURE_EV = -2 / 3.0;
  /** The glTF materials of lamp-2's two emitters in {@link #writeGlb}'s file. */
  private static final int VISIBLE_EMITTER = 1;
  private static final int INVISIBLE_EMITTER = 2;
  /** The glTF image of the sky map in {@link #writeGlb}'s file, when it has one. */
  private static final int SKY_IMAGE = 0;

  @TempDir
  Path tempDir;

  private final ExportConfig config = ExportConfig.load();

  // ---- fixed inputs ----

  private static ExportOptions options(int width, int height) {
    return new ExportOptions(width, height, "standard", "auto", true, EXPOSURE_EV, true, "7.6.1", "0.1.0",
        EXPORTED_AT, "Maison d'été");
  }

  /** Options at 64 x 48 for {@code preset}, with {@code customMinutes} when it is Custom. */
  private static ExportOptions options(String preset, int customMinutes) {
    return new ExportOptions(64, 48, preset, customMinutes, "auto", true, 0, false, "7.6.1", "0.5.0", EXPORTED_AT,
        null);
  }

  /** The example JSON's camera (normal lens). */
  private static CameraPose normalLensCamera(int width, int height) {
    ObserverCamera camera = new ObserverCamera(500, 1500, 170, 0.523599f, 0.174533f, 1.099557f);
    camera.setLens(Camera.Lens.NORMAL);
    return CameraExporter.compute(camera, width, height);
  }

  private SunSkyInfo noonInJune() {
    return noonInJune(null);
  }

  /** The example home's sun and sky at noon in June, seen by the visitor, under {@code skyTexture} (may be null). */
  private SunSkyInfo noonInJune(HomeTexture skyTexture) {
    Compass compass = new Compass(0, 0, 100);
    compass.setLatitude((float) Math.toRadians(31.95));
    compass.setLongitude((float) Math.toRadians(35.93));
    compass.setTimeZone("Asia/Amman");
    Calendar calendar = new GregorianCalendar(TimeZone.getTimeZone("UTC"));
    calendar.clear();
    calendar.set(2026, Calendar.JUNE, 21, 12, 0, 0);
    ObserverCamera visitor = new ObserverCamera(500, 1500, 170, 0.523599f, 0.174533f, 1.099557f);
    visitor.setTime(calendar.getTimeInMillis());
    return SunSky.compute(compass, visitor, skyTexture, HOME_LIGHT_COLOR, GROUND_COLOR, config);
  }

  /** A sky texture with this X offset, as SH3D's 3D view dialog makes it; its image is never read here. */
  private static HomeTexture skyTexture(float xOffset) throws Exception {
    CatalogTexture cloudy = new CatalogTexture("Cloudy", new URLContent(new URL("file:/cloudy.jpg")), 100, 27.6f);
    return new HomeTexture(cloudy, xOffset, 0, 0, 1, true);
  }

  /** A 4 x 2 PNG, the stand-in for a sky map in {@link #writeGlb}'s file. */
  private static byte[] png() throws Exception {
    ByteArrayOutputStream out = new ByteArrayOutputStream();
    ImageIO.write(new BufferedImage(4, 2, BufferedImage.TYPE_INT_RGB), "png", out);
    return out.toByteArray();
  }

  private static Map<String, Object> map(Object... keyValues) {
    Map<String, Object> result = new LinkedHashMap<String, Object>();
    for (int i = 0; i < keyValues.length; i += 2) {
      result.put((String) keyValues[i], keyValues[i + 1]);
    }
    return result;
  }

  private static Map<String, Object> sh3d(String id, String type) {
    return map("sh3d", map("id", id, "type", type));
  }

  /**
   * A .glb with the node layout of an export: 0 root, 1 camera, 2 ground, 3 a wall, 4 a lamp, 5 the lamp's point light,
   * 6 a lamp with light-source shapes, whose mesh has a primitive of material {@link #VISIBLE_EMITTER} and one of
   * {@link #INVISIBLE_EMITTER} (materials with {@code emissiveFactor}, as SceneExporter writes them). With
   * {@code skyImage}, image 0 is a PNG no texture uses, as SceneExporter embeds the sky map. Returns its SHA-256.
   */
  private static String writeGlb(Path folder, CameraPose camera, boolean skyImage) throws Exception {
    try (GlbWriter glb = new GlbWriter(folder)) {
      if (skyImage) {
        assertEquals(SKY_IMAGE, glb.addImage(png(), "image/png"));
      }
      List<Object> children = new ArrayList<Object>();
      glb.addNode(map("name", "SH3D_world", "rotation", AxisConvention.ROOT_ROTATION, "children", children));
      int cameraIndex = glb.addCamera(map("type", "perspective",
          "perspective", map("aspectRatio", camera.aspectRatio(), "yfov", camera.yfovRad(), "znear", 0.01)));
      children.add(glb.addNode(map("name", "camera", "camera", cameraIndex)));
      int material = glb.addMaterial(map("pbrMetallicRoughness", map("baseColorFactor", Arrays.asList(1, 1, 1, 1))));
      int mesh = glb.addMesh(Collections.singletonList(map(
          "attributes", map("POSITION", glb.positions(new float[] {0, 0, 0, 1, 0, 0, 0, 1, 0})),
          "indices", glb.indices(new int[] {0, 1, 2}), "material", material)));
      children.add(glb.addNode(map("name", "sh3d:ground", "mesh", mesh, "extras", sh3d("sh3d:ground", "ground"))));
      children.add(glb.addNode(map("name", "wall-1", "mesh", mesh, "extras", sh3d("wall-1", "wall"))));
      children.add(glb.addNode(map("name", "lamp-1", "mesh", mesh, "extras", sh3d("lamp-1", "light"))));
      int light = glb.addPointLight(map("color", Arrays.asList(1, 1, 1), "intensity", 63.5));
      children.add(glb.addNode(map("name", "lamp-1 source 0", "translation", Arrays.asList(1.0, -2.0, 1.5),
          "extensions", map("KHR_lights_punctual", map("light", light)), "extras", sh3d("lamp-1", "light"))));
      int visible = glb.addMaterial(map("pbrMetallicRoughness", map("baseColorFactor", Arrays.asList(1, 1, 1, 1)),
          "emissiveFactor", Arrays.asList(1, 1, 1)));
      int invisible = glb.addMaterial(map("pbrMetallicRoughness", map("baseColorFactor", Arrays.asList(1, 1, 1, 0)),
          "alphaMode", "BLEND", "emissiveFactor", Arrays.asList(1, 1, 1)));
      assertEquals(VISIBLE_EMITTER, visible);
      assertEquals(INVISIBLE_EMITTER, invisible);
      int emitters = glb.addMesh(Arrays.asList(
          map("attributes", map("POSITION", glb.positions(new float[] {0, 0, 2, 0, 0.2f, 2, 0.15f, 0, 2})),
              "indices", glb.indices(new int[] {0, 1, 2}), "material", visible),
          map("attributes", map("POSITION", glb.positions(new float[] {0, 0, 1, 0, 0.2f, 1, 0.3f, 0, 1})),
              "indices", glb.indices(new int[] {0, 1, 2}), "material", invisible)));
      children.add(glb.addNode(map("name", "lamp-2", "mesh", emitters, "extras", sh3d("lamp-2", "light"))));
      return glb.write(folder.resolve(PackageCheck.GLB_NAME));
    }
  }

  private static List<ObjectEntry> objects() {
    return Arrays.asList(
        new ObjectEntry("sh3d:ground", "ground", null, null, new int[] {2}),
        new ObjectEntry("wall-1", "wall", null, null, new int[] {3}),
        new ObjectEntry("lamp-1", "light", "level-1", "Lampe d'été", new int[] {4, 5}),
        new ObjectEntry("lamp-2", "light", "level-1", "Plafonnier", new int[] {6}));
  }

  private static List<PointSource> points() {
    return Collections.singletonList(new PointSource("lamp-1", 0, new double[] {1, -2, 1.5}, 0.0325,
        LightUnits.pointPower_W(0.5f), LightUnits.pointColor(0xFFFFFF, HOME_LIGHT_COLOR), 0.5f).withNode(5));
  }

  /**
   * lamp-2's two emitters at P 0.5: a visible one of 0.015 m^2 and a fully transparent one of 0.03 m^2 (the triangles
   * of {@link #writeGlb}), one entry per (node, material).
   */
  private static List<MeshLight> meshLights() {
    float[] warm = LightUnits.meshColor(new float[] {1f, 0.75f, 0.5f}, HOME_LIGHT_COLOR);
    return Arrays.asList(
        new MeshLight("lamp-2", 6, VISIBLE_EMITTER, 0.015, LightUnits.meshPower_W(0.5f, 0.015), warm, true, 0.5f),
        new MeshLight("lamp-2", 6, INVISIBLE_EMITTER, 0.03, LightUnits.meshPower_W(0.5f, 0.03), warm, false, 0.5f));
  }

  /**
   * Two ceiling spheres (T3): a 27 m^2 room's, and a 4 x 4 m room's, SunFlow's 20 cm sphere 25 cm under a 2.5 m
   * ceiling at the room's centre, in C.
   */
  private static List<CeilingSphere> ceilingSpheres() {
    float[] white = LightUnits.ceilingColor(0xD0D0D0, HOME_LIGHT_COLOR);
    return Arrays.asList(
        new CeilingSphere("room-1", new double[] {3, -3, 2.25}, 0.20, LightUnits.ceilingPower_W(27), white),
        new CeilingSphere("room-2", new double[] {7, -2, 2.25}, 0.20, LightUnits.ceilingPower_W(16), white));
  }

  /** Writes the JSON of the fixed inputs into {@code folder}, next to {@link #writeGlb}'s file, and returns it parsed. */
  private JsonNode writePackage(Path folder) throws Exception {
    return writePackage(folder, null);
  }

  /**
   * {@link #writePackage(Path)} under {@code skyTexture}: when it is not null, the {@code .glb} holds a sky map, image
   * {@link #SKY_IMAGE}, and the JSON names it.
   */
  private JsonNode writePackage(Path folder, HomeTexture skyTexture) throws Exception {
    return writePackage(folder, skyTexture, options(1024, 768));
  }

  /** {@link #writePackage(Path, HomeTexture)} under {@code options}. */
  private JsonNode writePackage(Path folder, HomeTexture skyTexture, ExportOptions options) throws Exception {
    Files.createDirectories(folder);
    CameraPose camera = normalLensCamera(1024, 768);
    String hash = writeGlb(folder, camera, skyTexture != null);
    ExportReport report = new ExportReport();
    report.add("G6", "removedTriangles", 12);
    RenderJsonWriter.write(options, camera, noonInJune(skyTexture), points(), meshLights(), ceilingSpheres(),
        objects(), 2, false, GROUND_COLOR, skyTexture != null ? SKY_IMAGE : RenderJsonWriter.NO_SKY_IMAGE, hash,
        report, config, folder.resolve(PackageCheck.JSON_NAME));
    return PackageCheck.readJson(folder);
  }

  private static JsonNode tunables() throws Exception {
    return JSON.readTree(new File(System.getProperty("sunroom.configDir"), "tunables.json"));
  }

  private static double lin(double c) {
    return c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
  }

  // ---- the package ----

  @Test
  @Tag("AC-10-1")
  void AC_10_1_jsonOnlyPackageNamesItsGlbAndEveryNodeItHolds() throws Exception {
    Path folder = new File(System.getProperty("sunroom.testPackages"), "json-only").toPath();

    JsonNode render = writePackage(folder);

    assertEquals(Collections.emptyList(), PackageCheck.problems(folder));
    assertEquals("0.1.0", render.get("contractVersion").asText());
    assertEquals("{\"length\":\"m\",\"up\":\"+Z\",\"handedness\":\"right\"}", render.get("units").toString());
    assertEquals("scene.glb", render.get("gltf").get("uri").asText());
    assertEquals(0, render.get("gltf").get("rootNode").asInt());
    assertEquals(1, render.get("camera").get("node").asInt());
    assertEquals(2, render.get("environment").get("ground").get("node").asInt());
  }

  @Test
  @Tag("AC-10-1")
  void AC_10_1_theJsonIsUtf8WithTheHomeNameAsWritten() throws Exception {
    writePackage(tempDir);

    String text = new String(Files.readAllBytes(tempDir.resolve(PackageCheck.JSON_NAME)), StandardCharsets.UTF_8);
    assertTrue(text.contains("\"homeName\":\"Maison d'été\""), "raw UTF-8, not escaped or Cp1252: " + text);
    assertTrue(text.contains("Lampe d'été"));
  }

  @Test
  @Tag("AC-10-1")
  void AC_10_1_sourceNamesSweetHome3DTheRunningVersionsAndSunroom() throws Exception {
    JsonNode source = writePackage(tempDir).get("source");

    assertEquals("Sweet Home 3D", source.get("application").asText());
    assertEquals("7.6.1", source.get("applicationVersion").asText());
    assertEquals(Home.CURRENT_VERSION, source.get("homeVersion").asLong());
    assertEquals("{\"name\":\"Sunroom\",\"version\":\"0.1.0\"}", source.get("plugin").toString());
    assertEquals("2026-11-17T10:00:00Z", source.get("exportedAt").asText());
    assertEquals("Maison d'été", source.get("homeName").asText());
  }

  @Test
  @Tag("AC-10-1")
  void AC_10_1_qualityIsThePresetsStopsFromTheTunables() throws Exception {
    JsonNode render = writePackage(tempDir);
    JsonNode quality = render.get("quality");
    JsonNode standard = tunables().get("presets").get("standard");

    assertEquals("standard", quality.get("preset").asText());
    assertTrue(quality.get("haltSamples").isIntegralNumber(), "the schema wants an integer");
    assertEquals(standard.get("haltSamples").asInt(), quality.get("haltSamples").asInt());
    assertEquals(standard.get("haltTime_s").asDouble(), quality.get("haltTime_s").asDouble(), 0);
    assertTrue(quality.get("maxPathDepth").isIntegralNumber(), "the schema wants an integer");
    assertEquals(standard.get("maxPathDepth").asInt(), quality.get("maxPathDepth").asInt());
    assertEquals("auto", quality.get("device").asText());
    assertTrue(quality.get("denoise").asBoolean());
  }

  @Test
  @Tag("AC-21-1")
  void customQualityIsATimeBudgetAtHighsDepth() throws Exception {
    ExportOptions custom = options(ExportOptions.CUSTOM, 20);

    JsonNode quality = writePackage(tempDir, null, custom).get("quality");

    assertEquals("custom", quality.get("preset").asText());
    assertTrue(quality.has("haltSamples"), "written as JSON null: the schema needs the key");
    assertTrue(quality.get("haltSamples").isNull());
    assertTrue(quality.get("haltTime_s").isNumber());
    assertEquals(1200.0, quality.get("haltTime_s").asDouble(), 0);
    assertTrue(quality.get("maxPathDepth").isIntegralNumber(), "the schema wants an integer");
    assertEquals(tunables().get("presets").get("high").get("maxPathDepth").asInt(),
        quality.get("maxPathDepth").asInt());
    assertEquals("auto", quality.get("device").asText());
    assertTrue(quality.get("denoise").asBoolean());
    assertNull(custom.requestPreset());
  }

  @Test
  @Tag("AC-21-1")
  void aCustomPackageIsSchemaValid() throws Exception {
    Path folder = new File(System.getProperty("sunroom.testPackages"), "custom-quality").toPath();

    JsonNode render = writePackage(folder, null, options(ExportOptions.CUSTOM, 20));

    assertEquals(Collections.emptyList(), PackageCheck.problems(folder));
    assertEquals("custom", render.get("quality").get("preset").asText());
  }

  @Test
  void customMinutesOutsideOneTo120OrOnAPresetAreRefused() {
    assertThrows(IllegalArgumentException.class, () -> options(ExportOptions.CUSTOM, 0));
    assertThrows(IllegalArgumentException.class, () -> options(ExportOptions.CUSTOM, 121));
    assertThrows(IllegalArgumentException.class, () -> options("standard", 5));
    assertEquals(1, options(ExportOptions.CUSTOM, 1).customMinutes());
    assertEquals(120, options(ExportOptions.CUSTOM, 120).customMinutes());
    assertEquals(0, options("high", 0).customMinutes());
    assertEquals("high", options("high", 0).requestPreset());
    assertEquals(1, ExportOptions.MIN_CUSTOM_MINUTES);
    assertEquals(120, ExportOptions.MAX_CUSTOM_MINUTES);
  }

  @Test
  @Tag("AC-31-2")
  void AC_31_2_theImagePipelineCarriesTheBrightnessOfTheOptions() throws Exception {
    JsonNode pipeline = writePackage(tempDir).get("imagePipeline");

    assertEquals("{\"tonemap\":\"auto\",\"exposure_EV\":" + EXPOSURE_EV + ",\"output\":\"sRGB\"}",
        pipeline.toString());
    assertEquals(EXPOSURE_EV, pipeline.get("exposure_EV").doubleValue(), 0.0, "the value as it is, not rounded");
  }

  @Test
  @Tag("AC-10-1")
  void AC_10_1_cameraIsNodeOneWithTheNormalLensDepthOfField() throws Exception {
    JsonNode render = writePackage(tempDir);
    JsonNode camera = render.get("camera");

    assertEquals("{\"width\":1024,\"height\":768}", render.get("image").toString());
    assertEquals("observer", camera.get("kind").asText());
    assertEquals("normal", camera.get("lens").asText());
    assertEquals(63, camera.get("horizontalFov_deg").asDouble(), 0.01);
    assertEquals(2.5, camera.get("dof").get("focusDistance_m").asDouble(), 1e-12);
    assertEquals(0.01, camera.get("dof").get("lensRadius_m").asDouble(), 1e-12);
    assertEquals(500, camera.get("sh3d").get("x_cm").asDouble(), 1e-3);
    assertEquals(3, camera.get("position").size());
  }

  @Test
  void aFisheyeImageHasTheShapeOfTh25AndNoDepthOfField() throws Exception {
    ObserverCamera fisheye = new ObserverCamera(0, 0, 170, 0, 0, 1);
    fisheye.setLens(Camera.Lens.FISHEYE);
    int[] shape = CameraExporter.imageShape(Camera.Lens.FISHEYE, 1024, 768, config);
    CameraPose pose = CameraExporter.compute(fisheye, shape[0], shape[1]);

    RenderJsonWriter.write(options(1024, 768), pose, noonInJune(), Collections.<PointSource>emptyList(),
        Collections.<MeshLight>emptyList(), Collections.<CeilingSphere>emptyList(),
        Collections.<ObjectEntry>emptyList(), 2, false, GROUND_COLOR, RenderJsonWriter.NO_SKY_IMAGE, zeros(),
        new ExportReport(), config, tempDir.resolve(PackageCheck.JSON_NAME));

    JsonNode render = PackageCheck.readJson(tempDir);
    assertEquals(shape[0], render.get("image").get("width").asInt(), "the requested width");
    assertEquals(shape[1], render.get("image").get("height").asInt(), "TH-25's fisheye height, not the requested 768");
    assertFalse(render.get("camera").has("dof"), "only the normal lens has depth of field");
  }

  @Test
  void theImageIsTheSizeTheCameraWasComputedFor() throws Exception {
    CameraPose pose = normalLensCamera(640, 480);

    RenderJsonWriter.write(options(1024, 768), pose, noonInJune(), Collections.<PointSource>emptyList(),
        Collections.<MeshLight>emptyList(), Collections.<CeilingSphere>emptyList(),
        Collections.<ObjectEntry>emptyList(), 2, false, GROUND_COLOR, RenderJsonWriter.NO_SKY_IMAGE, zeros(),
        new ExportReport(), config, tempDir.resolve(PackageCheck.JSON_NAME));

    assertEquals("{\"width\":640,\"height\":480}", PackageCheck.readJson(tempDir).get("image").toString(),
        "the image and the camera's field of view come from one size; the writer does not recompute it");
  }

  private static String zeros() {
    return "0000000000000000000000000000000000000000000000000000000000000000";
  }

  @Test
  @Tag("AC-10-1")
  void AC_10_1_environmentHasTheGroundTheSunAndThePhysicalSkyByDay() throws Exception {
    JsonNode environment = writePackage(tempDir).get("environment");
    JsonNode ground = environment.get("ground");
    double grey = lin(0x80 / 255.0);

    assertEquals(grey, ground.get("color").get(0).asDouble(), 1e-6);
    assertEquals(grey, ground.get("color").get(2).asDouble(), 1e-6);
    assertFalse(ground.get("textured").asBoolean());
    assertEquals(-0.001, ground.get("topElevation_m").asDouble(), 0, "G3, the schema's const");
    assertTrue(environment.get("sun").get("enabled").asBoolean());
    assertEquals("physical", environment.get("sky").get("mode").asText());
    assertFalse(environment.get("sky").has("texture"), "no sky texture");
    assertEquals("Asia/Amman", environment.get("compass").get("timeZone").asText());
    assertEquals("[1.0,1.0,1.0]", environment.get("homeLightColor").toString());
  }

  @Test
  @Tag("AC-12-3")
  @Tag("AC-10-1")
  void AC_12_3_aTexturedSkyNamesItsMapItsOffsetAndTheTextureGain() throws Exception {
    Path folder = new File(System.getProperty("sunroom.testPackages"), "json-sky-texture").toPath();

    JsonNode render = writePackage(folder, skyTexture(0.25f));

    assertEquals(Collections.emptyList(), PackageCheck.problems(folder));
    JsonNode environment = render.get("environment");
    JsonNode sky = environment.get("sky");
    assertEquals("texture", sky.get("mode").asText());
    assertFalse(sky.has("groundAlbedo"), "only the physical sky has a ground albedo");
    JsonNode texture = sky.get("texture");
    assertEquals(SKY_IMAGE, texture.get("image").asInt(), "the glTF image of the sky map");
    assertEquals(0.25, texture.get("xOffset").asDouble(), 1e-7, "SH3D's X offset");
    assertTrue(texture.get("mirroredBelowHorizon").asBoolean());
    assertEquals(tunables().get("sky").get("textureGain").asDouble(), texture.get("gain").asDouble(), 0,
        "sky.textureGain of the tunables");
    assertTrue(environment.get("sun").get("enabled").asBoolean(), "the sun is kept");
  }

  @Test
  void aTexturedSkyWithoutItsMapIsRefused() throws Exception {
    CameraPose pose = normalLensCamera(10, 10);

    assertThrows(IllegalArgumentException.class, () -> RenderJsonWriter.write(options(10, 10), pose,
        noonInJune(skyTexture(0)), Collections.<PointSource>emptyList(), Collections.<MeshLight>emptyList(),
        Collections.<CeilingSphere>emptyList(), Collections.<ObjectEntry>emptyList(), 2, false, GROUND_COLOR,
        RenderJsonWriter.NO_SKY_IMAGE, zeros(), new ExportReport(), config, tempDir.resolve(PackageCheck.JSON_NAME)));
  }

  @Test
  @Tag("AC-10-1")
  void AC_10_1_lightsHoldTheCalibrationAndThePointSources() throws Exception {
    JsonNode lights = writePackage(tempDir).get("lights");
    JsonNode units = tunables().get("lightUnits");
    JsonNode point = lights.get("point").get(0);

    assertEquals("sunflow-parity-v1", lights.get("calibration").get("model").asText());
    assertEquals(units.get("kPoint_W").asDouble(), lights.get("calibration").get("kPoint_W").asDouble(), 0);
    assertEquals(1, lights.get("point").size());
    assertEquals("lamp-1", point.get("objectId").asText());
    assertEquals(0, point.get("sourceIndex").asInt());
    assertEquals(5, point.get("node").asInt());
    assertEquals(0.0325, point.get("radius_m").asDouble(), 0);
    assertEquals(units.get("kPoint_W").asDouble() * 0.25, point.get("power_W").asDouble(), 1e-9);
    assertEquals(0.5, point.get("sh3dPower").asDouble(), 0);
  }

  @Test
  @Tag("AC-10-1")
  void AC_10_1_meshLightsAreWrittenPerTheSchema() throws Exception {
    JsonNode mesh = writePackage(tempDir).get("lights").get("mesh");
    JsonNode units = tunables().get("lightUnits");
    File schemaFile = new File(System.getProperty("sunroom.repoRoot"), "schema/sh3d_render.schema.json");
    JsonNode required = JSON.readTree(schemaFile).get("properties").get("lights").get("properties").get("mesh")
        .get("items").get("required");

    assertEquals(2, mesh.size(), "one entry per (node, material)");
    for (JsonNode entry : mesh) {
      List<String> keys = new ArrayList<String>();
      entry.fieldNames().forEachRemaining(keys::add);
      assertEquals(required.toString(), JSON.valueToTree(keys).toString(),
          "the schema's keys in the schema's order, nothing else (additionalProperties: false)");
    }
    JsonNode visible = mesh.get(0);
    JsonNode invisible = mesh.get(1);
    assertEquals("lamp-2", visible.get("objectId").asText());
    assertEquals(6, visible.get("node").asInt(), "the glTF node that carries the lamp's mesh");
    assertEquals(VISIBLE_EMITTER, visible.get("material").asInt(), "the glTF material of its primitives");
    assertEquals(0.015, visible.get("area_m2").asDouble(), 0);
    assertEquals(units.get("kPoint_W").asDouble() * 0.25 * 0.015 / units.get("aRef_m2").asDouble(),
        visible.get("power_W").asDouble(), 1e-9, "K_POINT * P^2 * area / A_REF");
    assertTrue(visible.get("visibleToCamera").asBoolean());
    assertEquals(0.5, visible.get("sh3dPower").asDouble(), 0);
    assertEquals(1, visible.get("color").get(0).asDouble(), 1e-6, "lin(d) * lin(home) / lin(0xD0)");
    assertEquals(0.5, visible.get("color").get(2).asDouble(), 1e-6);
    assertEquals(INVISIBLE_EMITTER, invisible.get("material").asInt());
    assertFalse(invisible.get("visibleToCamera").asBoolean(), "the fully transparent emitter");
    assertEquals(2 * visible.get("power_W").asDouble(), invisible.get("power_W").asDouble(), 1e-9,
        "twice the area, twice the watts");
  }

  @Test
  @Tag("AC-10-1")
  @Tag("AC-19-1")
  void AC_10_1_ceilingSpheresAreWrittenPerTheSchema() throws Exception {
    JsonNode lights = writePackage(tempDir).get("lights");
    JsonNode ceiling = lights.get("ceiling");
    JsonNode units = tunables().get("lightUnits");
    File schemaFile = new File(System.getProperty("sunroom.repoRoot"), "schema/sh3d_render.schema.json");
    JsonNode schema = JSON.readTree(schemaFile).get("properties").get("lights");
    JsonNode required = schema.get("properties").get("ceiling").get("items").get("required");

    assertEquals("[]", lights.get("area").toString(), "no polygon any more: Plan 2's array stays in the schema, empty");
    assertFalse(schema.get("required").toString().contains("ceiling"),
        "optional in the schema: a Plan 2 package has no lights.ceiling");
    assertEquals(2, ceiling.size(), "one entry per room");
    for (JsonNode entry : ceiling) {
      List<String> keys = new ArrayList<String>();
      entry.fieldNames().forEachRemaining(keys::add);
      assertEquals(required.toString(), JSON.valueToTree(keys).toString(),
          "the schema's keys in the schema's order, nothing else (additionalProperties: false)");
      assertEquals("ceilingLight", entry.get("kind").asText());
      assertEquals(0.20, entry.get("radius_m").asDouble(), 0, "SunFlow's 20 cm");
      assertFalse(entry.get("visibleToCamera").asBoolean(), "SunFlow's sphere has no body: no camera sees it");
      assertEquals("[1.0,1.0,1.0]", entry.get("color").toString(), "white at SH3D's default colours");
    }
    JsonNode first = ceiling.get(0);
    assertEquals("room-1", first.get("roomId").asText());
    assertEquals("[3.0,-3.0,2.25]", first.get("position").toString(), "the position as given, in C");
    double kCeiling = units.get("kCeilingFactor").asDouble() * units.get("kPoint_W").asDouble();
    assertEquals(kCeiling * Math.sqrt(27), first.get("power_W").asDouble(), 1e-9, "K_CEILING * sqrt(area)");
    assertEquals("room-2", ceiling.get(1).get("roomId").asText());
    assertEquals(kCeiling * Math.sqrt(16), ceiling.get(1).get("power_W").asDouble(), 1e-9);
  }

  @Test
  void aCeilingSphereTheSchemaCannotHoldIsRefused() {
    float[] white = {1, 1, 1};
    double[] at = {0, 0, 2.25};
    assertThrows(IllegalArgumentException.class, () -> new CeilingSphere("room", new double[] {0, 0}, 0.2, 1, white),
        "3 coordinates");
    assertThrows(IllegalArgumentException.class,
        () -> new CeilingSphere("room", new double[] {0, Double.NaN, 2}, 0.2, 1, white), "finite coordinates");
    assertThrows(IllegalArgumentException.class, () -> new CeilingSphere("room", at, 0, 1, white),
        "radius_m must be above 0");
    assertThrows(IllegalArgumentException.class, () -> new CeilingSphere("room", at, Double.POSITIVE_INFINITY, 1,
        white), "radius_m finite");
    assertThrows(IllegalArgumentException.class, () -> new CeilingSphere("room", at, 0.2, 0, white),
        "power_W must be above 0");
    assertThrows(IllegalArgumentException.class, () -> new CeilingSphere("room", at, 0.2, Double.POSITIVE_INFINITY,
        white), "power_W finite");
    assertThrows(IllegalArgumentException.class, () -> new CeilingSphere("room", at, 0.2, 1, new float[] {1, 1}),
        "three channels");
    assertThrows(IllegalArgumentException.class,
        () -> new CeilingSphere("room", at, 0.2, 1, new float[] {1, -0.1f, 1}), "no negative channel");
  }

  @Test
  void exportOptionsCarryTheCeilingLightOption() {
    assertTrue(new ExportOptions(10, 10, "standard", "auto", true, 0, true, "7.6.1", "0.1.0", EXPORTED_AT, null)
        .ceilingLights());
    assertFalse(new ExportOptions(10, 10, "standard", "auto", true, 0, false, "7.6.1", "0.1.0", EXPORTED_AT, null)
        .ceilingLights());
  }

  @Test
  void aMeshLightTheSchemaCannotHoldIsRefused() {
    float[] white = {1, 1, 1};
    assertThrows(IllegalArgumentException.class, () -> new MeshLight("lamp", 6, 1, 0, 1, white, true, 0.5),
        "area_m2 must be above 0");
    assertThrows(IllegalArgumentException.class, () -> new MeshLight("lamp", 6, 1, 0.1, 0, white, true, 0.5),
        "power_W must be above 0");
    assertThrows(IllegalArgumentException.class,
        () -> new MeshLight("lamp", 6, 1, Double.NaN, 1, white, true, 0.5), "area_m2 NaN");
    assertThrows(IllegalArgumentException.class,
        () -> new MeshLight("lamp", 6, 1, 0.1, Double.POSITIVE_INFINITY, white, true, 0.5), "power_W infinite");
    assertThrows(IllegalArgumentException.class, () -> new MeshLight("lamp", -1, 1, 0.1, 1, white, true, 0.5),
        "a glTF node index");
    assertThrows(IllegalArgumentException.class, () -> new MeshLight("lamp", 6, -1, 0.1, 1, white, true, 0.5),
        "a glTF material index");
    assertThrows(IllegalArgumentException.class, () -> new MeshLight("lamp", 6, 1, 0.1, 1, white, true, 1.5),
        "sh3dPower stops at 1");
    assertThrows(IllegalArgumentException.class, () -> new MeshLight("lamp", 6, 1, 0.1, 1, white, true, 0),
        "a lamp at power 0 has no mesh light (AC-11-1)");
    assertThrows(IllegalArgumentException.class,
        () -> new MeshLight("lamp", 6, 1, 0.1, 1, new float[] {1, 1}, true, 0.5), "three channels");
    assertThrows(IllegalArgumentException.class,
        () -> new MeshLight("lamp", 6, 1, 0.1, 1, new float[] {1, -0.1f, 1}, true, 0.5), "no negative channel");
  }

  @Test
  @Tag("AC-10-1")
  void AC_10_1_objectsListIdTypeLevelNameAndNodes() throws Exception {
    JsonNode objects = writePackage(tempDir).get("objects");

    assertEquals("{\"id\":\"sh3d:ground\",\"type\":\"ground\",\"nodes\":[2],\"levelId\":null,\"name\":null}",
        objects.get(0).toString());
    assertEquals("{\"id\":\"lamp-1\",\"type\":\"light\",\"nodes\":[4,5],\"levelId\":\"level-1\",\"name\":\"Lampe d'été\"}",
        objects.get(2).toString());
  }

  @Test
  @Tag("AC-10-1")
  void AC_10_1_theExportReportIsWrittenAsCounted() throws Exception {
    assertEquals("{\"G6\":{\"removedTriangles\":12}}", writePackage(tempDir).get("exportReport").toString());
  }

  // ---- bad input ----

  @Test
  void aPointSourceWithoutItsNodeIsRefused() throws Exception {
    PointSource unplaced = new PointSource("lamp-1", 0, new double[] {0, 0, 0}, 0.0325, 60, new float[] {1, 1, 1}, 0.5);

    assertThrows(IllegalArgumentException.class, () -> RenderJsonWriter.write(options(10, 10),
        normalLensCamera(10, 10), noonInJune(), Collections.singletonList(unplaced),
        Collections.<MeshLight>emptyList(), Collections.<CeilingSphere>emptyList(),
        Collections.<ObjectEntry>emptyList(), 2, false, GROUND_COLOR, RenderJsonWriter.NO_SKY_IMAGE, zeros(),
        new ExportReport(), config, tempDir.resolve(PackageCheck.JSON_NAME)));
  }

  @Test
  void exportOptionsRefuseWhatTheContractCannotHold() {
    assertThrows(IllegalArgumentException.class, () -> new ExportOptions(0, 10, "standard", "auto", true, 0, false,
        "7.6.1", "0.1.0", EXPORTED_AT, null), "width 0");
    assertThrows(IllegalArgumentException.class, () -> new ExportOptions(16385, 10, "standard", "auto", true, 0,
        false, "7.6.1", "0.1.0", EXPORTED_AT, null), "wider than the schema allows");
    assertThrows(IllegalArgumentException.class, () -> new ExportOptions(10, 10, "custom", "auto", true, 0, false,
        "7.6.1", "0.1.0", EXPORTED_AT, null), "custom needs its minutes, which this form has none of");
    assertThrows(IllegalArgumentException.class, () -> new ExportOptions(10, 10, "standard", "tpu", true, 0, false,
        "7.6.1", "0.1.0", EXPORTED_AT, null), "device");
    for (double exposure : new double[] {20.001, -20.001, Double.NaN, Double.NEGATIVE_INFINITY}) {
      assertThrows(IllegalArgumentException.class, () -> new ExportOptions(10, 10, "standard", "auto", true,
          exposure, false, "7.6.1", "0.1.0", EXPORTED_AT, null), "the schema's exposure_EV range: " + exposure);
    }
    assertEquals(20, new ExportOptions(10, 10, "standard", "auto", true, 20, false, "7.6.1", "0.1.0", EXPORTED_AT,
        null).exposureEv(), 0.0);
  }

  @Test
  void objectEntriesRefuseAnUnknownType() {
    assertThrows(IllegalArgumentException.class, () -> new ObjectEntry("x", "label", null, null, new int[0]));
    assertThrows(IllegalArgumentException.class, () -> new ObjectEntry("", "wall", null, null, new int[0]));
  }
}
