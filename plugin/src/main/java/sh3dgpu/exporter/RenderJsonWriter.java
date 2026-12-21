// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import com.eteks.sweethome3d.model.Home;
import java.io.IOException;
import java.io.Writer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Writes {@code scene.sh3d_render.json}, the {@code SH3D_render} document of schema/sh3d_render.schema.json
 * (docs/scene-contract.md): everything the {@code .glb} cannot say, keyed in the schema's order. The file is UTF-8
 * whatever the platform's default (ruling R6, Review Focus 1).
 *
 * <p>{@code lights.ceiling} holds the ceiling lights it is given (T3): each a {@code ceilingLight}, SunFlow's sphere
 * light of a room, invisible to the camera (docs/scene-contract.md section 8). {@code lights.area}, where exporter 0.2.0
 * wrote a soft light over each room's outline, stays in the schema and is written empty.
 *
 * <p>With the {@code texture} sky (G11), {@code sky.texture} names the glTF image of the sky map ({@link SkyTexture}),
 * SH3D's X offset (already applied to the map; kept for traceability), {@code mirroredBelowHorizon} and the texture's
 * gain, {@code sky.textureGain} of config/tunables.json.
 */
public final class RenderJsonWriter {
  /** The contract version this writer follows. */
  public static final String CONTRACT_VERSION = "0.1.0";
  /** The package's file names; the JSON names the {@code .glb} by {@code gltf.uri} (plan ruling, Review Focus 1). */
  public static final String GLB_NAME = "scene.glb";
  public static final String JSON_NAME = "scene.sh3d_render.json";
  /** Node 0 is the root {@code SH3D_world}, node 1 the camera (plan, Global Constraints). */
  public static final int ROOT_NODE = 0;
  public static final int CAMERA_NODE = 1;
  /** The {@code skyImage} of a package without a sky texture. */
  public static final int NO_SKY_IMAGE = -1;

  private static final String APPLICATION = "Sweet Home 3D";
  private static final String PLUGIN_NAME = "Sunroom";
  /**
   * G3: the ground's top in metres, the 0.1 cm SH3D lowers it by
   * (vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/PhotoRenderer.java:261, {@link GroundBuilder}); the
   * schema's constant.
   */
  private static final double GROUND_TOP_ELEVATION_M = -0.001;
  private static final String PHYSICAL_SKY = "physical";
  /** The schema's {@code lights.ceiling[].kind}. */
  private static final String CEILING_LIGHT = "ceilingLight";

  private RenderJsonWriter() {
  }

  /**
   * Writes the document.
   *
   * @param options the quality, the exposure ({@code imagePipeline.exposure_EV}) and where the export comes from
   * @param camera the camera's pose, computed for the image of {@link CameraExporter#imageShape}: its image size is
   *     the document's {@code image}
   * @param sunSky the compass, sun and sky
   * @param points the point sources, each carrying its glTF node ({@link PointSource#withNode})
   * @param meshLights the mesh lights, one per (lamp node, glTF material) of light-source shapes (G10, T2)
   * @param ceilingSpheres the ceiling lights, one per room with a visible ceiling (T3); empty when the ceiling-light
   *     option is off
   * @param objects the exported items, ground included
   * @param groundNode the ground's glTF node
   * @param groundTextured whether the ground has a texture
   * @param groundColor the ground colour, 0xRRGGBB
   * @param skyImage the glTF image of the sky map with the {@code texture} sky mode, else {@link #NO_SKY_IMAGE}
   * @param glbSha256 the SHA-256 of {@link #GLB_NAME}, lowercase hex
   * @param report the export report
   * @param config for the preset's stops
   * @param jsonFile where to write
   * @throws IllegalArgumentException if a point source has no glTF node, or the {@code texture} sky has no image
   */
  public static void write(ExportOptions options, CameraPose camera, SunSkyInfo sunSky, List<PointSource> points,
                           List<MeshLight> meshLights, List<CeilingSphere> ceilingSpheres, List<ObjectEntry> objects,
                           int groundNode, boolean groundTextured, int groundColor, int skyImage, String glbSha256,
                           ExportReport report, ExportConfig config, Path jsonFile)
      throws IOException {
    Map<String, Object> document = new LinkedHashMap<String, Object>();
    document.put("contractVersion", CONTRACT_VERSION);
    document.put("units", map("length", "m", "up", "+Z", "handedness", "right"));
    document.put("gltf", map("uri", GLB_NAME, "sha256", glbSha256, "rootNode", ROOT_NODE));
    document.put("source", source(options));
    document.put("image", map("width", camera.imageWidth(), "height", camera.imageHeight()));   // G13, TH-25
    document.put("camera", camera(camera));
    document.put("environment", environment(sunSky, groundNode, groundTextured, groundColor, skyImage));
    document.put("lights", lights(points, meshLights, ceilingSpheres));
    document.put("objects", objects(objects));
    document.put("quality", quality(options, config));
    document.put("imagePipeline", map("tonemap", "auto", "exposure_EV", options.exposureEv(), "output", "sRGB"));
    document.put("exportReport", report.toMap());
    try (Writer out = Files.newBufferedWriter(jsonFile, StandardCharsets.UTF_8)) {
      JsonWriter.write(document, out);
      out.write('\n');
    }
  }

  private static Map<String, Object> source(ExportOptions options) {
    return map("application", APPLICATION,
        "applicationVersion", options.applicationVersion(),
        "homeVersion", Home.CURRENT_VERSION,
        "plugin", map("name", PLUGIN_NAME, "version", options.pluginVersion()),
        "exportedAt", options.exportedAt().toString(),
        "homeName", options.homeName());
  }

  /** docs/scene-contract.md section 6. */
  private static Map<String, Object> camera(CameraPose camera) {
    Map<String, Object> json = map("kind", camera.kind(), "lens", camera.lens(), "node", CAMERA_NODE,
        "position", list(camera.position()),
        "forward", list(camera.forward()),
        "up", list(camera.up()),
        "horizontalFov_deg", Math.toDegrees(camera.horizontalFovRad()));
    if (camera.hasDof()) {
      json.put("dof", map("focusDistance_m", camera.dofFocusDistance_m(), "lensRadius_m", camera.dofLensRadius_m()));
    }
    json.put("sh3d", map("x_cm", camera.xCm(), "y_cm", camera.yCm(), "z_cm", camera.zCm(),
        "yaw_rad", camera.yawRad(), "pitch_rad", camera.pitchRad(), "fieldOfView_rad", camera.fieldOfViewRad()));
    return json;
  }

  /** docs/scene-contract.md section 7. */
  private static Map<String, Object> environment(SunSkyInfo sunSky, int groundNode, boolean groundTextured,
                                                 int groundColor, int skyImage) {
    Map<String, Object> sky = map("mode", sunSky.skyMode());
    if (PHYSICAL_SKY.equals(sunSky.skyMode())) {
      sky.put("groundAlbedo", list(sunSky.groundAlbedo()));
    } else if (SunSky.TEXTURE_SKY.equals(sunSky.skyMode())) {
      if (skyImage == NO_SKY_IMAGE) {
        throw new IllegalArgumentException("The texture sky has no glTF image");
      }
      sky.put("texture", map("image", skyImage, "xOffset", sunSky.skyTextureXOffset(), "mirroredBelowHorizon", true,
          "gain", sunSky.skyTextureGain()));
    }
    return map(
        "compass", map("latitude_deg", sunSky.latitudeDeg(), "longitude_deg", sunSky.longitudeDeg(),
            "northDirection_deg", sunSky.northDirectionDeg(), "timeZone", sunSky.timeZone(),
            "localDateTime", sunSky.localDateTime()),
        "sun", map("enabled", sunSky.sunEnabled(), "direction", list(sunSky.direction()),
            "elevation_deg", sunSky.elevationDeg(), "azimuth_deg", sunSky.azimuthDeg(),
            "turbidity", sunSky.turbidity(), "gain", sunSky.gain(), "tint", list(sunSky.tint())),
        "sky", sky,
        "ground", map("node", groundNode, "color", list(AxisConvention.lin(groundColor)), "textured", groundTextured,
            "topElevation_m", GROUND_TOP_ELEVATION_M),
        "homeLightColor", list(sunSky.homeLightColor()));
  }

  /** docs/scene-contract.md section 8: point, mesh and ceiling lights. */
  private static Map<String, Object> lights(List<PointSource> points, List<MeshLight> meshLights,
                                            List<CeilingSphere> ceilingSpheres) {
    List<Object> point = new ArrayList<Object>();
    for (PointSource source : points) {
      if (source.node() == PointSource.NO_NODE) {
        throw new IllegalArgumentException("Point source " + source.sourceIndex() + " of " + source.objectId()
            + " has no glTF node");
      }
      point.add(map("objectId", source.objectId(), "sourceIndex", source.sourceIndex(), "node", source.node(),
          "position", list(source.position()), "radius_m", source.radius_m(), "power_W", source.power_W(),
          "color", list(source.color()), "sh3dPower", source.sh3dPower()));
    }
    List<Object> mesh = new ArrayList<Object>();
    for (MeshLight light : meshLights) {
      mesh.add(map("objectId", light.objectId(), "node", light.node(), "material", light.material(),
          "area_m2", light.area_m2(), "power_W", light.power_W(), "color", list(light.color()),
          "visibleToCamera", light.visibleToCamera(), "sh3dPower", light.sh3dPower()));
    }
    List<Object> ceiling = new ArrayList<Object>();
    for (CeilingSphere sphere : ceilingSpheres) {
      ceiling.add(map("kind", CEILING_LIGHT, "roomId", sphere.roomId(), "position", list(sphere.position()),
          "radius_m", sphere.radius_m(), "power_W", sphere.power_W(), "color", list(sphere.color()),
          "visibleToCamera", false));
    }
    return map("calibration", LightUnits.calibration(), "point", point, "mesh", mesh,
        "area", new ArrayList<Object>(), "ceiling", ceiling);
  }

  /** docs/scene-contract.md section 10. */
  private static List<Object> objects(List<ObjectEntry> objects) {
    List<Object> json = new ArrayList<Object>();
    for (ObjectEntry object : objects) {
      List<Object> nodes = new ArrayList<Object>();
      for (int node : object.nodes()) {
        nodes.add(node);
      }
      json.add(map("id", object.id(), "type", object.type(), "nodes", nodes, "levelId", object.levelId(),
          "name", object.name()));
    }
    return json;
  }

  /**
   * docs/scene-contract.md section 9: the preset's stops from config/tunables.json; for Custom, no sample halt (written
   * as null, the schema needs the key), the time budget in seconds and High's path depth.
   */
  private static Map<String, Object> quality(ExportOptions options, ExportConfig config) {
    if (ExportOptions.CUSTOM.equals(options.preset())) {
      return map("preset", options.preset(),
          "haltSamples", null,
          "haltTime_s", options.customMinutes() * 60.0,
          "maxPathDepth", (int) Math.round(config.tunable("presets.high.maxPathDepth")),
          "denoise", options.denoise(),
          "device", options.device());
    }
    String preset = "presets." + options.preset() + ".";
    return map("preset", options.preset(),
        "haltSamples", (int) Math.round(config.tunable(preset + "haltSamples")),
        "haltTime_s", config.tunable(preset + "haltTime_s"),
        "maxPathDepth", (int) Math.round(config.tunable(preset + "maxPathDepth")),
        "denoise", options.denoise(),
        "device", options.device());
  }

  // ---- building the tree ----

  private static Map<String, Object> map(Object... keyValues) {
    Map<String, Object> result = new LinkedHashMap<String, Object>();
    for (int i = 0; i < keyValues.length; i += 2) {
      result.put((String) keyValues[i], keyValues[i + 1]);
    }
    return result;
  }

  private static List<Object> list(double[] values) {
    List<Object> list = new ArrayList<Object>(values.length);
    for (double value : values) {
      list.add(value);
    }
    return list;
  }

  private static List<Object> list(float[] values) {
    List<Object> list = new ArrayList<Object>(values.length);
    for (float value : values) {
      list.add(value);
    }
    return list;
  }
}
