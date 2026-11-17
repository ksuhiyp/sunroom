// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.Home;
import java.io.IOException;
import java.io.Writer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * Writes {@code scene.sh3d_render.json}, the {@code SH3D_render} document of schema/sh3d_render.schema.json
 * (docs/scene-contract.md): everything the {@code .glb} cannot say, keyed in the schema's order. The file is UTF-8
 * whatever the platform's default (ruling R6, Review Focus 1).
 *
 * <p>Phase 1 writes {@code lights.mesh} and {@code lights.area} empty (plan ruling: light-source shapes export as
 * ordinary materials, the ceiling light option is Phase 2), and no sky texture (G11 is Phase 2).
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

  private static final String APPLICATION = "Sweet Home 3D";
  private static final String PLUGIN_NAME = "Sunroom";
  /**
   * G3: the ground's top in metres, the 0.1 cm SH3D lowers it by
   * (vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/PhotoRenderer.java:261, {@link GroundBuilder}); the
   * schema's constant.
   */
  private static final double GROUND_TOP_ELEVATION_M = -0.001;
  private static final String PHYSICAL_SKY = "physical";

  private RenderJsonWriter() {
  }

  /**
   * Writes the document.
   *
   * @param options the image size asked for, the quality and where the export comes from
   * @param camera the camera's pose, computed for the image of {@link CameraExporter#imageShape}
   * @param sunSky the compass, sun and sky
   * @param points the point sources, each carrying its glTF node ({@link PointSource#withNode})
   * @param objects the exported items, ground included
   * @param groundNode the ground's glTF node
   * @param groundTextured whether the ground has a texture
   * @param groundColor the ground colour, 0xRRGGBB
   * @param glbSha256 the SHA-256 of {@link #GLB_NAME}, lowercase hex
   * @param report the export report
   * @param config for the image shape (TH-25) and the preset's stops
   * @param jsonFile where to write
   * @throws IllegalArgumentException if a point source has no glTF node
   */
  public static void write(ExportOptions options, CameraPose camera, SunSkyInfo sunSky, List<PointSource> points,
                           List<ObjectEntry> objects, int groundNode, boolean groundTextured, int groundColor,
                           String glbSha256, ExportReport report, ExportConfig config, Path jsonFile)
      throws IOException {
    Map<String, Object> document = new LinkedHashMap<String, Object>();
    document.put("contractVersion", CONTRACT_VERSION);
    document.put("units", map("length", "m", "up", "+Z", "handedness", "right"));
    document.put("gltf", map("uri", GLB_NAME, "sha256", glbSha256, "rootNode", ROOT_NODE));
    document.put("source", source(options));
    document.put("image", image(options, camera, config));
    document.put("camera", camera(camera));
    document.put("environment", environment(sunSky, groundNode, groundTextured, groundColor));
    document.put("lights", lights(points));
    document.put("objects", objects(objects));
    document.put("quality", quality(options, config));
    document.put("imagePipeline", map("tonemap", "auto", "exposure_EV", 0, "output", "sRGB"));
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

  /** The image to render: the size asked for, shaped for a fisheye or spherical lens (G13, TH-25). */
  private static Map<String, Object> image(ExportOptions options, CameraPose camera, ExportConfig config) {
    Camera.Lens lens = Camera.Lens.valueOf(camera.lens().toUpperCase(Locale.ROOT));
    int[] shape = CameraExporter.imageShape(lens, options.width(), options.height(), config);
    return map("width", shape[0], "height", shape[1]);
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
                                                 int groundColor) {
    Map<String, Object> sky = map("mode", sunSky.skyMode());
    if (PHYSICAL_SKY.equals(sunSky.skyMode())) {
      sky.put("groundAlbedo", list(sunSky.groundAlbedo()));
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

  /** docs/scene-contract.md section 8; Phase 1 has point lights only. */
  private static Map<String, Object> lights(List<PointSource> points) {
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
    return map("calibration", LightUnits.calibration(), "point", point,
        "mesh", Collections.emptyList(), "area", Collections.emptyList());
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

  /** docs/scene-contract.md section 9: the preset's stops from config/tunables.json. */
  private static Map<String, Object> quality(ExportOptions options, ExportConfig config) {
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
