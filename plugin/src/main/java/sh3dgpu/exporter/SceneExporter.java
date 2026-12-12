// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
// The order of the export follows Sweet Home 3D's PhotoRenderer (c) Space Mushrooms, GPL-2.0-or-later; see the
// citations below.
package sh3dgpu.exporter;

import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.Elevatable;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.HomeDoorOrWindow;
import com.eteks.sweethome3d.model.HomeEnvironment;
import com.eteks.sweethome3d.model.HomeLight;
import com.eteks.sweethome3d.model.HomeObject;
import com.eteks.sweethome3d.model.HomePieceOfFurniture;
import com.eteks.sweethome3d.model.Level;
import com.eteks.sweethome3d.model.ObserverCamera;
import com.eteks.sweethome3d.model.Room;
import com.eteks.sweethome3d.model.Selectable;
import com.eteks.sweethome3d.model.Wall;
import java.awt.EventQueue;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collections;
import java.util.IdentityHashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import javax.media.j3d.Node;
import javax.media.j3d.Texture;

/**
 * Exports a {@link HomeSnapshot} as a scene package, {@code scene.glb} and {@code scene.sh3d_render.json}
 * (docs/scene-contract.md): what Export Render Scene… and the GPU Photo dialog call, off the Swing event thread
 * (CLAUDE.md rule 4), because it builds Java 3D nodes and loads models.
 *
 * <p>As SH3D's photo renderer does
 * (vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/PhotoRenderer.java:225-264, {@code PR:} below), the
 * scene graph is built from the photo object factory one item at a time and walked at once ({@link SceneGraphWalker}),
 * walls and rooms ignoring transparency (G4, PR:252); the ground is built the same way (G3, PR:258-264). Only one
 * item's nodes are alive at a time, and each primitive's arrays go to the {@link GlbWriter}'s temporary file as they
 * are walked. The glTF nodes, all under the root (docs/scene-contract.md section 3):
 * <ol start="0">
 *   <li>{@code SH3D_world}, turned by {@link AxisConvention#ROOT_ROTATION};</li>
 *   <li>the camera ({@link CameraExporter});</li>
 *   <li>the ground, {@code extras.sh3d = {id: "sh3d:ground", type: "ground"}};</li>
 * </ol>
 * then one mesh node per item that has geometry, then one {@code KHR_lights_punctual} node per point source, each with
 * {@code extras.sh3d = {id, type}} of its item; {@code objects[]} lists the ground and every item with its nodes
 * (docs/scene-contract.md section 10).
 *
 * <p>Materials come from {@link MaterialMapper}, one per primitive (the GLB writer keeps one of each); a double-sided
 * primitive gets {@code doubleSided} on its material (ruling R4). A Java 3D texture becomes one glTF image and texture,
 * however many shapes use it; a texture that holds no image leaves its primitives untextured (never glass,
 * {@link MaterialMapper}) and is counted, {@code G8.texturesNotEmbedded}. The report always holds the counters of G5
 * to G8, 0 when a rule removed nothing.
 * The point lights are {@link LightExporter}'s, placed by {@link ModelLightTransforms}
 * on the snapshot's clone, for exactly the snapshot's lights (visible, viewable, groups flattened).
 *
 * <p>Mesh lights (G10, T2): a lamp whose power is above 0 passes its light-source material names to the walk
 * (PR:236, 250, 776; at power 0 its shapes are ordinary). Each light-source primitive's material gets its emission
 * ({@link MaterialMapper#emissive}), and the lamp gets one {@link MeshLight} per glTF material of its light-source
 * primitives, on the lamp's mesh node: the sum of their triangle areas in C, {@link LightUnits#meshPower_W} of that
 * area at the lamp's power (above 1 taken as 1, {@code T1.clampedPowers} once per lamp), the colour SH3D's radiance
 * takes (PR:778-790) through {@link LightUnits#meshColor}, and {@code visibleToCamera} false when every one of them is
 * fully transparent (PR:1222). Such a lamp has no point light (G16, {@link LightExporter}).
 *
 * <p>Ceiling lights (T3): with {@link ExportOptions#ceilingLights()} on, {@code lights.ceiling} holds the
 * {@link CeilingLights} spheres of the clone's rooms; off, it is empty ({@code lights.area} is always empty). Their colour is the home's ceiling light colour, or
 * SH3D's default when the home's is not above 0 (SH3D's option off), the colour SH3D's photo panel writes when its box
 * is ticked (vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/swing/PhotoPanel.java:449,
 * {@link CeilingLights#colorWithTheOptionOn}). It is passed to {@link CeilingLights}; no home is written, the clone
 * included. The ceiling lights add nothing to the {@code .glb}.
 *
 * <p>Sky texture (G11): with the {@code texture} sky mode ({@link SunSky}: the observer camera and a home with a sky
 * texture), the {@code .glb} holds the sky map of {@link SkyTexture} as a PNG image that no texture uses, and
 * {@code sky.texture.image} names it. A sky image Java cannot read fails the export, as it fails SH3D's photo
 * (PR:272-274).
 *
 * <p>The {@code .glb} is written first, then the JSON with its hash. When the export fails, neither file is left.
 */
public final class SceneExporter {
  /** The ground's glTF node (plan, Global Constraints). */
  public static final int GROUND_NODE = 2;
  /** The ground's id in {@code objects[]} and {@code extras.sh3d.id} (schema, {@code objects[].id}). */
  public static final String GROUND_ID = "sh3d:ground";
  /** docs/scene-contract.md section 6: the glTF camera's near plane, metres. */
  private static final double CAMERA_ZNEAR_M = 0.01;
  private static final String LIGHTS_EXTENSION = "KHR_lights_punctual";
  /**
   * The counters of the geometry rules G5-G8, always in the report: 0 says that the rule ran and removed nothing,
   * which an absent counter cannot say (AC-10-2). {@link SceneGraphWalker} counts G5, {@link GeometryExtractor} G6
   * to G8, this class {@code G8.texturesNotEmbedded}.
   */
  private static final String[][] GEOMETRY_RULE_COUNTERS = {
      {"G5", "invisibleShapes"}, {"G5", "transparentShapes"},
      {"G6", "removedTriangles"}, {"G6", "doubleSidedPrimitives"},
      {"G7", "reversedGeometries"},
      {"G8", "droppedNormalArrays"}, {"G8", "droppedUvArrays"}, {"G8", "texturesNotEmbedded"}};
  private static final int NO_MESH = -1;

  /**
   * A Java 3D texture embedded in the {@code .glb}: its glTF texture index and whether its image has alpha. The image
   * bytes are in the {@code .glb}'s temporary file from {@code addImage} on and are not kept (a texture can be
   * megabytes, and the cache lives until the export ends).
   */
  private static final class EmbeddedTexture {
    final int index;
    final boolean hasAlpha;

    EmbeddedTexture(int index, boolean hasAlpha) {
      this.index = index;
      this.hasAlpha = hasAlpha;
    }
  }

  private final HomeSnapshot snapshot;
  private final Home home;
  private final GlbWriter glb;
  private final ExportConfig config;
  private final ExportReport report = new ExportReport();
  private final List<Object> rootChildren = new ArrayList<Object>();
  /** One glTF texture per Java 3D texture object; null for a texture that holds no image. */
  private final Map<Texture, EmbeddedTexture> textures = new IdentityHashMap<Texture, EmbeddedTexture>();
  private final List<MeshLight> meshLights = new ArrayList<MeshLight>();

  /**
   * The light-source primitives of one glTF material of the lamp being walked (G10): the colour of the first, their
   * area so far, and whether one of them is not fully transparent.
   */
  private static final class Emitter {
    final float[] color;
    double area_m2;
    boolean visibleToCamera;

    Emitter(float[] color) {
      this.color = color;
    }
  }

  private SceneExporter(HomeSnapshot snapshot, GlbWriter glb, ExportConfig config) {
    this.config = config;
    this.snapshot = snapshot;
    this.home = snapshot.home();
    this.glb = glb;
  }

  /**
   * Writes the package into {@code folder}, which is created if needed; an existing package there is replaced.
   *
   * @param snapshot the home, taken on the event thread
   * @param options the image size asked for, the quality and where the export comes from
   * @param folder the package's folder
   * @return the files written, the {@code .glb}'s hash and the export report
   * @throws IllegalStateException if called on the Swing event thread
   * @throws IOException if a file cannot be written; then neither file is left
   */
  public static ScenePackage export(HomeSnapshot snapshot, ExportOptions options, Path folder) throws IOException {
    return export(snapshot, options, folder, ExportConfig.load());
  }

  /**
   * As {@link #export(HomeSnapshot, ExportOptions, Path)} with the given config in place of the packed one: a tool that
   * exports a package with a tunable at another value passes {@link ExportConfig#withOverrides}. Plugin code does not
   * call this; only the tunables the config object reaches change ({@link ExportConfig#withOverrides}).
   */
  public static ScenePackage export(HomeSnapshot snapshot, ExportOptions options, Path folder, ExportConfig config)
      throws IOException {
    if (EventQueue.isDispatchThread()) {
      throw new IllegalStateException("SceneExporter.export builds Java 3D nodes and loads models: "
          + "call it off the Swing event thread");
    }
    Files.createDirectories(folder);
    Path glbFile = folder.resolve(RenderJsonWriter.GLB_NAME);
    Path jsonFile = folder.resolve(RenderJsonWriter.JSON_NAME);
    boolean written = false;
    try (GlbWriter glb = new GlbWriter(folder)) {
      ScenePackage exported = new SceneExporter(snapshot, glb, config).write(options, glbFile, jsonFile);
      written = true;
      return exported;
    } finally {
      if (!written) {
        deleteQuietly(jsonFile);
        deleteQuietly(glbFile);
      }
    }
  }

  /** Deletes a file of a failed export; never throws, so it cannot hide the failure. */
  private static void deleteQuietly(Path file) {
    try {
      Files.deleteIfExists(file);
    } catch (IOException ignored) {
      // The export's own failure is the one to report.
    }
  }

  private ScenePackage write(ExportOptions options, Path glbFile, Path jsonFile) throws IOException {
    Camera camera = home.getCamera();
    HomeEnvironment environment = home.getEnvironment();
    int[] image = CameraExporter.imageShape(camera.getLens(), options.width(), options.height(), config);
    CameraPose pose = CameraExporter.compute(camera, image[0], image[1]);
    SunSkyInfo sunSky = SunSky.compute(home.getCompass(), camera, environment.getSkyTexture(),
        environment.getLightColor(), environment.getGroundColor(), config);
    for (String[] counter : GEOMETRY_RULE_COUNTERS) {
      report.add(counter[0], counter[1], 0);
    }
    if (snapshot.skippedItems() > 0) {
      report.add("D1", "skippedItems", snapshot.skippedItems());
    }

    requireNode(RenderJsonWriter.ROOT_NODE, glb.addNode(map("name", "SH3D_world",
        "rotation", AxisConvention.ROOT_ROTATION, "children", rootChildren)));
    requireNode(RenderJsonWriter.CAMERA_NODE, addChild(cameraNode(pose)));
    int groundMesh = mesh(GroundBuilder.build(home), "ground", true, null, null, false);
    requireNode(GROUND_NODE, addChild(itemNode(GROUND_ID, "ground", groundMesh)));

    List<Selectable> items = snapshot.items();
    List<List<Integer>> nodesOfItems = new ArrayList<List<Integer>>(items.size());
    PhotoObjectFactory factory = new PhotoObjectFactory(!(camera instanceof ObserverCamera));   // G2
    for (Selectable item : items) {
      nodesOfItems.add(exportItem(factory, item));
    }
    List<PointSource> points = exportLights(items, nodesOfItems, environment.getLightColor());
    List<CeilingSphere> ceilingSpheres = options.ceilingLights()
        ? CeilingLights.spheres(home, home.getRooms(),
            CeilingLights.colorWithTheOptionOn(environment.getCeillingLightColor()))
        : Collections.<CeilingSphere>emptyList();

    List<ObjectEntry> objects = new ArrayList<ObjectEntry>();
    objects.add(new ObjectEntry(GROUND_ID, "ground", null, null, new int[] {GROUND_NODE}));
    for (int i = 0; i < items.size(); i++) {
      objects.add(objectEntry(items.get(i), nodesOfItems.get(i)));
    }

    int skyImage = SunSky.TEXTURE_SKY.equals(sunSky.skyMode())
        ? glb.addImage(SkyTexture.equirectPng(environment.getSkyTexture()), "image/png")
        : RenderJsonWriter.NO_SKY_IMAGE;

    String sha256 = glb.write(glbFile);
    RenderJsonWriter.write(options, pose, sunSky, points, meshLights, ceilingSpheres, objects, GROUND_NODE,
        environment.getGroundTexture() != null, environment.getGroundColor(), skyImage, sha256, report, config,
        jsonFile);
    return new ScenePackage(glbFile, jsonFile, sha256, new LinkedHashMap<String, Object>(report.toMap()));
  }

  // ---- nodes ----

  private static void requireNode(int expected, int actual) {
    if (actual != expected) {
      throw new IllegalStateException("glTF node " + actual + " where the contract wants node " + expected);
    }
  }

  /** Adds a node under the root and returns its index. */
  private int addChild(Map<String, Object> node) {
    int index = glb.addNode(node);
    rootChildren.add(index);
    return index;
  }

  /** docs/scene-contract.md section 6: the camera's pose under the root, the projection glTF can hold. */
  private Map<String, Object> cameraNode(CameraPose pose) {
    int camera = glb.addCamera(map("type", "perspective", "perspective",
        map("aspectRatio", pose.aspectRatio(), "yfov", pose.yfovRad(), "znear", CAMERA_ZNEAR_M)));
    return map("name", "camera", "camera", camera, "translation", list(pose.position()),
        "rotation", list(pose.rotation()));
  }

  private static Map<String, Object> itemNode(String id, String type, int mesh) {
    Map<String, Object> node = map("name", id);
    if (mesh != NO_MESH) {
      node.put("mesh", mesh);
    }
    node.put("extras", map("sh3d", map("id", id, "type", type)));
    return node;
  }

  // ---- items ----

  /**
   * Builds, walks and writes one item (PR:240-252), and the mesh lights of a lamp that is on; returns its nodes: one,
   * or none if it has no geometry.
   */
  private List<Integer> exportItem(PhotoObjectFactory factory, Selectable item) {
    String type = objectType(item);
    boolean wallOrRoom = item instanceof Wall || item instanceof Room;
    HomeLight light = item instanceof HomeLight ? (HomeLight) item : null;
    // G10: only a lamp that is on emits from its light-source shapes (PR:776).
    String[] lightSourceMaterialNames = light != null && light.getPower() > 0
        && light.getLightSourceMaterialNames().length > 0 ? light.getLightSourceMaterialNames() : null;
    Map<Integer, Emitter> emitters = lightSourceMaterialNames != null ? new LinkedHashMap<Integer, Emitter>() : null;
    List<Integer> nodes = new ArrayList<Integer>();
    Object object3D = factory.createObject3D(home, item, true);
    if (object3D instanceof Node) {
      // EX2: the glass of a door or window is flagged; HomeSnapshot has flattened groups, so item is one piece.
      int mesh = mesh((Node) object3D, wallOrRoom ? type : "furniture", wallOrRoom, lightSourceMaterialNames,
          emitters, item instanceof HomeDoorOrWindow);
      if (mesh != NO_MESH) {
        int node = addChild(itemNode(((HomeObject) item).getId(), type, mesh));
        nodes.add(node);
        if (emitters != null && !emitters.isEmpty()) {
          addMeshLights(light, node, emitters);
        }
      }
    }
    return nodes;
  }

  /** {@code wall}, {@code room}, {@code light} (a {@code HomeLight}) or {@code furniture}. */
  private static String objectType(Selectable item) {
    if (item instanceof Wall) {
      return "wall";
    } else if (item instanceof Room) {
      return "room";
    } else if (item instanceof HomeLight) {
      return "light";
    } else if (item instanceof HomePieceOfFurniture) {
      return "furniture";
    }
    throw new IllegalArgumentException("Not an item an export holds: " + item);
  }

  private static ObjectEntry objectEntry(Selectable item, List<Integer> nodes) {
    Level level = ((Elevatable) item).getLevel();
    String name = item instanceof Room ? ((Room) item).getName()
        : item instanceof HomePieceOfFurniture ? ((HomePieceOfFurniture) item).getName() : null;
    int[] indices = new int[nodes.size()];
    for (int i = 0; i < indices.length; i++) {
      indices[i] = nodes.get(i);
    }
    return new ObjectEntry(((HomeObject) item).getId(), objectType(item), level != null ? level.getId() : null, name,
        indices);
  }

  // ---- meshes and materials ----

  /**
   * Walks {@code node} into one glTF mesh and returns its index, or {@link #NO_MESH} if no primitive came out.
   *
   * @param lightSourceMaterialNames the names of a lamp that is on, or null
   * @param emitters receives the light-source primitives by glTF material; not null when names are given
   * @param windowGlass whether the item is a door or window, whose glass is flagged (EX2)
   */
  private int mesh(Node node, String itemKind, boolean ignoreTransparency, String[] lightSourceMaterialNames,
                   Map<Integer, Emitter> emitters, boolean windowGlass) {
    final List<Map<String, Object>> primitives = new ArrayList<Map<String, Object>>();
    SceneGraphWalker.walk(node, itemKind, ignoreTransparency, lightSourceMaterialNames,
        primitive -> primitives.add(primitive(primitive, emitters, windowGlass)), report);
    return primitives.isEmpty() ? NO_MESH : glb.addMesh(primitives);
  }

  /**
   * One glTF primitive: its accessors, written now, and its material; a light-source primitive's material is emissive
   * and the primitive is added to {@code emitters} under its glTF material. The glass of a door or window
   * ({@code windowGlass}) is flagged on its own copy of the material (EX2, docs/scene-contract.md section 5).
   */
  private Map<String, Object> primitive(ExtractedPrimitive primitive, Map<Integer, Emitter> emitters,
                                        boolean windowGlass) {
    MaterialInput input = primitive.material();
    // A mirror's material has no texture, and a texture cannot be mapped without UVs (G8).
    EmbeddedTexture texture = input.texture() != null && primitive.uvs() != null && !input.mirror()
        ? embedded(input.texture()) : null;
    Map<String, Object> material = MaterialMapper.map(input,
        texture != null ? texture.index : MaterialMapper.NO_TEXTURE, texture != null && texture.hasAlpha, config);
    if (primitive.doubleSided()) {
      material.put("doubleSided", true);   // R4; map() returns a new map on every call
    }
    float[] lightColor = null;
    if (primitive.lightSource()) {
      lightColor = LightUnits.meshColor(emissionColor(input), home.getEnvironment().getLightColor());
      MaterialMapper.emissive(material, lightColor);
    }
    Map<String, Object> attributes = map("POSITION", glb.positions(primitive.positions()));
    if (primitive.normals() != null) {
      attributes.put("NORMAL", glb.normals(primitive.normals()));
    }
    if (texture != null) {
      attributes.put("TEXCOORD_0", glb.uvs(primitive.uvs()));
    }
    if (windowGlass) {
      MaterialMapper.markWindowGlass(material);
    }
    int materialIndex = glb.addMaterial(material);
    if (lightColor != null) {
      Emitter emitter = emitters.get(materialIndex);
      if (emitter == null) {
        emitter = new Emitter(lightColor);
        emitters.put(materialIndex, emitter);
      }
      emitter.area_m2 += area_m2(primitive.positions(), primitive.indices());
      emitter.visibleToCamera |= input.transparency() != 1;   // the walker's test of a fully transparent shape
    }
    return map("attributes", attributes, "indices", glb.indices(primitive.indices()), "material", materialIndex);
  }

  /**
   * The linear colour of a light-source shape's emission before the home light colour: its Material's diffuse colour,
   * else its ColoringAttributes colour, else black (PR:778-787).
   */
  private static float[] emissionColor(MaterialInput input) {
    float[] color = input.hasMaterial() ? input.diffuseColor() : input.coloringColor();
    if (color == null) {
      return new float[] {0, 0, 0};
    }
    return new float[] {AxisConvention.lin(color[0]), AxisConvention.lin(color[1]), AxisConvention.lin(color[2])};
  }

  /** The sum of the triangle areas of a primitive in C, square metres. */
  private static double area_m2(float[] positions, int[] indices) {
    double area = 0;
    for (int i = 0; i < indices.length; i += 3) {
      int a = indices[i] * 3;
      int b = indices[i + 1] * 3;
      int c = indices[i + 2] * 3;
      double abX = positions[b] - positions[a];
      double abY = positions[b + 1] - positions[a + 1];
      double abZ = positions[b + 2] - positions[a + 2];
      double acX = positions[c] - positions[a];
      double acY = positions[c + 1] - positions[a + 1];
      double acZ = positions[c + 2] - positions[a + 2];
      double x = abY * acZ - abZ * acY;
      double y = abZ * acX - abX * acZ;
      double z = abX * acY - abY * acX;
      area += Math.sqrt(x * x + y * y + z * z) / 2;
    }
    return area;
  }

  /** The texture embedded on first use (one glTF image per Java 3D texture); null if it holds no image. */
  private EmbeddedTexture embedded(Texture texture) {
    if (textures.containsKey(texture)) {
      return textures.get(texture);
    }
    TextureRef image = TextureEmbedder.embed(texture);
    EmbeddedTexture embedded = null;
    if (image == null) {
      report.add("G8", "texturesNotEmbedded", 1);
    } else {
      embedded = new EmbeddedTexture(glb.addTexture(glb.addImage(image.bytes(), image.mimeType())), image.hasAlpha());
    }
    textures.put(texture, embedded);
    return embedded;
  }

  // ---- lights ----

  /**
   * One mesh light per glTF material of the lamp's light-source primitives (G10, T2), on glTF node {@code node}. A
   * material whose triangles have no area emits nothing and is counted, {@code G10.emittersWithoutArea}.
   */
  private void addMeshLights(HomeLight light, int node, Map<Integer, Emitter> emitters) {
    float power = LightExporter.sh3dPower(light, report);
    for (Map.Entry<Integer, Emitter> entry : emitters.entrySet()) {
      Emitter emitter = entry.getValue();
      if (emitter.area_m2 > 0) {
        meshLights.add(new MeshLight(light.getId(), node, entry.getKey(), emitter.area_m2,
            LightUnits.meshPower_W(power, emitter.area_m2), emitter.color, emitter.visibleToCamera, power));
      } else {
        report.add("G10", "emittersWithoutArea", 1);
      }
    }
  }

  /**
   * The point sources of the snapshot's lights, each on its own node; the nodes are added to the light's own
   * {@code nodesOfItems} entry.
   */
  private List<PointSource> exportLights(List<Selectable> items, List<List<Integer>> nodesOfItems,
                                         int homeLightColor) {
    ModelLightTransforms transforms = new ModelLightTransforms();
    List<PointSource> points = new ArrayList<PointSource>();
    for (int i = 0; i < items.size(); i++) {
      if (items.get(i) instanceof HomeLight) {
        List<HomeLight> light = Collections.singletonList((HomeLight) items.get(i));
        for (PointSource source : LightExporter.export(light, homeLightColor, transforms, report)) {
          int node = addChild(pointLightNode(source));
          nodesOfItems.get(i).add(node);
          points.add(source.withNode(node));
        }
      }
    }
    return points;
  }

  /**
   * A {@code KHR_lights_punctual} point light at the source (docs/scene-contract.md section 8): glTF wants a colour
   * in 0..1, so the colour is divided by its largest channel {@code m}, which the intensity carries instead.
   */
  private Map<String, Object> pointLightNode(PointSource source) {
    float[] color = source.color();
    double max = Math.max(color[0], Math.max(color[1], color[2]));
    List<Object> unitColor = new ArrayList<Object>(3);
    for (float channel : color) {
      unitColor.add(max > 0 ? channel / max : 0.0);
    }
    int light = glb.addPointLight(map("color", unitColor,
        "intensity", LightUnits.pointIntensity_cd(source.power_W(), max)));
    return map("name", source.objectId() + " source " + source.sourceIndex(),
        "translation", list(source.position()),
        "extensions", map(LIGHTS_EXTENSION, map("light", light)),
        "extras", map("sh3d", map("id", source.objectId(), "type", "light")));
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
}
