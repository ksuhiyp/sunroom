// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static sh3dgpu.exporter.CatalogLamps.catalogLamp;

import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.CatalogDoorOrWindow;
import com.eteks.sweethome3d.model.CatalogLight;
import com.eteks.sweethome3d.model.CatalogPieceOfFurniture;
import com.eteks.sweethome3d.model.CatalogTexture;
import com.eteks.sweethome3d.model.Compass;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.HomeDoorOrWindow;
import com.eteks.sweethome3d.model.HomeFurnitureGroup;
import com.eteks.sweethome3d.model.HomeLight;
import com.eteks.sweethome3d.model.HomePieceOfFurniture;
import com.eteks.sweethome3d.model.HomeTexture;
import com.eteks.sweethome3d.model.Label;
import com.eteks.sweethome3d.model.Level;
import com.eteks.sweethome3d.model.LightSource;
import com.eteks.sweethome3d.model.ObserverCamera;
import com.eteks.sweethome3d.model.PieceOfFurniture;
import com.eteks.sweethome3d.model.Room;
import com.eteks.sweethome3d.model.Sash;
import com.eteks.sweethome3d.model.Wall;
import com.eteks.sweethome3d.tools.URLContent;
import com.fasterxml.jackson.databind.JsonNode;
import java.awt.EventQueue;
import java.awt.image.BufferedImage;
import java.io.ByteArrayInputStream;
import java.io.InputStream;
import java.lang.reflect.InvocationTargetException;
import java.net.URL;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Calendar;
import java.util.Collections;
import java.util.GregorianCalendar;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.TimeZone;
import javax.imageio.ImageIO;
import javax.media.j3d.Node;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import sh3dgpu.WinTestKit;

/**
 * Whole exports (AC-10-1, AC-10-2, AC-11-1, AC-11-2, AC-12-3; Review Focus 1, 3 and 5 of Phase 1 Plan 2, and 4 of
 * Phase 2 Plan 2): a home built in the test, snapshotted on the Swing event thread and exported off it by
 * {@link SceneExporter}, as Export Render Scene… does. Builds Java 3D nodes,
 * so it runs on Windows in SH3D's own Java. Each package is written to {@code sunroom.out/packages/<name>};
 * tools/windows_test.sh copies those folders into build/test-packages, where {@code ./gradlew validateTestPackages}
 * runs the glTF validator, the schema and the hash check on them. Here, {@link PackageCheck} cross-checks every node
 * index of the JSON against the {@code .glb}.
 */
class SceneExporterWinTest {
  private static final Path PACKAGES = Paths.get(System.getProperty("sunroom.out"), "packages");
  private static final String TIME_ZONE = "Asia/Amman";
  private static final double TIGHT = 1e-6;
  /**
   * SH3D's default catalog "Outdoor light", 74.4 x 27.8 x 402.2 cm: its model's material {@code Lamp} is the light's
   * light-source material ({@code lightSourceMaterialName}), {@code Base} is not.
   */
  private static final String OUTDOOR_LIGHT = "SpaceMushrooms#uYwtvpcB9QyNjZnYsdCc";
  /** emitters.obj's light-source squares as a 100 cm piece: bulb 0.5 x 0.5 m, glow (transparency 1) 1 x 0.5 m. */
  private static final double BULB_AREA_M2 = 0.25;
  private static final double GLOW_AREA_M2 = 0.5;

  // ---- homes ----

  /** A model under the windowsTest resources' models/ folder. */
  private static URLContent model(String name) {
    URL url = SceneExporterWinTest.class.getResource("/models/" + name);
    assertNotNull(url, "test resource models/" + name);
    return new URLContent(url);
  }

  private static HomePieceOfFurniture box(float x, float y, float size) {
    return box("box.obj", x, y, size);
  }

  /** A cube of the model {@code modelName} of the windowsTest resources. */
  private static HomePieceOfFurniture box(String modelName, float x, float y, float size) {
    HomePieceOfFurniture box = new HomePieceOfFurniture(new CatalogPieceOfFurniture(null, "box", null, null,
        model(modelName), size, size, size, 0, true, PieceOfFurniture.IDENTITY_ROTATION, null, true, null, null));
    box.setX(x);
    box.setY(y);
    return box;
  }

  /** A 30 x 30 x 150 cm lamp (box model) with two sources near its top, at power 0.5. */
  private static HomeLight lamp(float x, float y) {
    LightSource[] sources = {new LightSource(0.25f, 0.5f, 0.9f, 0xFFFFFF), new LightSource(0.75f, 0.5f, 0.9f, 0xFFE0C0)};
    CatalogLight catalog = new CatalogLight("lamp", "lamp", null, model("box.obj"), model("box.obj"), 30, 30, 150, 0,
        true, sources, PieceOfFurniture.IDENTITY_ROTATION, null, true, null, null);
    HomeLight lamp = new HomeLight(catalog);
    lamp.setX(x);
    lamp.setY(y);
    lamp.setPower(0.5f);
    return lamp;
  }

  /**
   * A 100 x 100 x 100 cm lamp of emitters.obj whose light-source materials are {@code bulb} and {@code glow} (glow
   * fully transparent), with one source, which it does not use (G16).
   */
  private static HomeLight emittersLamp(float power) {
    LightSource[] sources = {new LightSource(0.5f, 0.5f, 0.9f, 0xFFFFFF)};
    CatalogLight catalog = new CatalogLight("emitters", "emitters", null, model("emitters.obj"), model("emitters.obj"),
        100, 100, 100, 0, true, sources, PieceOfFurniture.IDENTITY_ROTATION, null, true, null, null);
    HomeLight lamp = new HomeLight(catalog);
    lamp.setLightSourceMaterialNames(new String[] {"bulb", "glow"});
    lamp.setX(200);
    lamp.setY(200);
    lamp.setPower(power);
    return lamp;
  }

  /** A 100 x 10 x 120 cm window (frame and glass pane) in the wall at y = 400, 80 cm above the floor. */
  private static HomeDoorOrWindow window(float x) {
    HomeDoorOrWindow window = new HomeDoorOrWindow(new CatalogDoorOrWindow("window", "window", null, null,
        model("window.obj"), 100, 10, 120, 80, true, 1, 0, new Sash[0], PieceOfFurniture.IDENTITY_ROTATION, null,
        true, null, null));
    window.setX(x);
    window.setY(400);
    return window;
  }

  /** Four walls around 800 x 400 cm, one between two 400 x 400 rooms; walls and rooms on {@code level}. */
  private static void addTwoRooms(Home home, Level level) {
    float[][] corners = {{0, 0}, {800, 0}, {800, 400}, {0, 400}};
    for (int i = 0; i < 4; i++) {
      float[] a = corners[i];
      float[] b = corners[(i + 1) % 4];
      addWall(home, level, new Wall(a[0], a[1], b[0], b[1], 10, 250));
    }
    addWall(home, level, new Wall(400, 0, 400, 400, 10, 250));
    Room textured = new Room(new float[][] {{0, 0}, {400, 0}, {400, 400}, {0, 400}});
    textured.setName("séjour");
    textured.setFloorTexture(new HomeTexture(new CatalogTexture("floor", model("texture.jpg"), 50, 50)));
    Room plain = new Room(new float[][] {{400, 0}, {800, 0}, {800, 400}, {400, 400}});
    for (Room room : new Room[] {textured, plain}) {
      home.addRoom(room);
      if (level != null) {
        room.setLevel(level);   // after adding: Home.add* puts an item on the selected level
      }
    }
  }

  private static void addWall(Home home, Level level, Wall wall) {
    home.addWall(wall);
    if (level != null) {
      wall.setLevel(level);   // after adding: Home.add* puts an item on the selected level
    }
  }

  /**
   * The two-room home: walls, a textured floor, a glass window, a box and a lit lamp, seen by the virtual visitor (a
   * new home shows the aerial view), so the rooms have ceilings.
   */
  private static Home twoRoomHome() {
    Home home = new Home();
    home.setCamera(home.getObserverCamera());
    addTwoRooms(home, null);
    home.addPieceOfFurniture(window(200));
    home.addPieceOfFurniture(box(600, 200, 60));
    home.addPieceOfFurniture(lamp(200, 200));
    return home;
  }

  /** SH3D keeps the wall-clock time of the compass's zone as if it were UTC (Camera.convertTimeToTimeZone). */
  private static long localTime(int year, int month, int day, int hour, int minute) {
    Calendar calendar = new GregorianCalendar(TimeZone.getTimeZone("UTC"));
    calendar.clear();
    calendar.set(year, month - 1, day, hour, minute, 0);
    return calendar.getTimeInMillis();
  }

  // ---- export ----

  private static HomeSnapshot snapshot(final Home home) throws Exception {
    final HomeSnapshot[] snapshot = new HomeSnapshot[1];
    try {
      EventQueue.invokeAndWait(new Runnable() {
        @Override
        public void run() {
          snapshot[0] = HomeSnapshot.take(home);
        }
      });
    } catch (InvocationTargetException e) {
      throw (Exception) e.getCause();
    }
    return snapshot[0];
  }

  /**
   * Snapshots {@code home} on the event thread and exports it from this (test) thread into packages/{@code name}, its
   * ceiling lights on when the home's ceiling-light colour is above 0, as Export Render Scene… exports it.
   */
  private static ScenePackage export(Home home, String name) throws Exception {
    HomeSnapshot snapshot = snapshot(home);
    return export(snapshot, name, snapshot.home().getEnvironment().getCeillingLightColor() > 0);
  }

  /** Exports {@code snapshot} into packages/{@code name}, with or without ceiling lights, and checks its nodes. */
  private static ScenePackage export(HomeSnapshot snapshot, String name, boolean ceilingLights) throws Exception {
    ExportOptions options = new ExportOptions(800, 600, "standard", "auto", true, 0, ceilingLights, "7.6.1", "0.1.0",
        Instant.now(), snapshot.homeName());
    Path folder = PACKAGES.resolve(name);
    ScenePackage exported = SceneExporter.export(snapshot, options, folder);
    assertEquals(Collections.emptyList(), PackageCheck.problems(folder), name);
    return exported;
  }

  private static JsonNode gltf(ScenePackage exported) throws Exception {
    return new Glb(exported.glb()).json;
  }

  private static JsonNode objectWithId(JsonNode render, String id) {
    for (JsonNode object : render.get("objects")) {
      if (id.equals(object.get("id").asText())) {
        return object;
      }
    }
    return null;
  }

  private static Set<String> materialExtensions(JsonNode gltf) {
    Set<String> names = new HashSet<String>();
    for (JsonNode material : gltf.path("materials")) {
      material.path("extensions").fieldNames().forEachRemaining(names::add);
    }
    return names;
  }

  /** The sum of the triangle areas of {@code indices} over {@code positions} (x, y, z per vertex). */
  private static double triangleArea(float[] p, int[] indices) {
    double area = 0;
    for (int i = 0; i < indices.length; i += 3) {
      int a = indices[i] * 3;
      int b = indices[i + 1] * 3;
      int c = indices[i + 2] * 3;
      double[] ab = {p[b] - p[a], p[b + 1] - p[a + 1], p[b + 2] - p[a + 2]};
      double[] ac = {p[c] - p[a], p[c + 1] - p[a + 1], p[c + 2] - p[a + 2]};
      double x = ab[1] * ac[2] - ab[2] * ac[1];
      double y = ab[2] * ac[0] - ab[0] * ac[2];
      double z = ab[0] * ac[1] - ab[1] * ac[0];
      area += Math.sqrt(x * x + y * y + z * z) / 2;
    }
    return area;
  }

  /** The triangle area of a glTF primitive, read back from the {@code .glb}: what the renderer will see. */
  private static double area(Glb glb, JsonNode primitive) {
    return triangleArea(glb.floats(primitive.get("attributes").get("POSITION").asInt()),
        glb.ints(primitive.get("indices").asInt()));
  }

  /** The primitives of the mesh of glTF node {@code node}. */
  private static JsonNode primitivesOfNode(JsonNode gltf, int node) {
    return gltf.get("meshes").get(gltf.get("nodes").get(node).get("mesh").asInt()).get("primitives");
  }

  /** The only glTF node of the item with SH3D id {@code id}. */
  private static int onlyNodeOf(JsonNode render, String id) {
    JsonNode nodes = objectWithId(render, id).get("nodes");
    assertEquals(1, nodes.size(), id + ": one mesh node, no point-light node");
    return nodes.get(0).asInt();
  }

  private static double[] doubles(JsonNode array) {
    double[] values = new double[array.size()];
    for (int i = 0; i < values.length; i++) {
      values[i] = array.get(i).asDouble();
    }
    return values;
  }

  private static double[] doubles(float[] array) {
    double[] values = new double[array.length];
    for (int i = 0; i < values.length; i++) {
      values[i] = array[i];
    }
    return values;
  }

  /** The mesh-light colour of a primitive's material under the home light colour (contract section 8). */
  private static float[] meshColor(MaterialInput material, int homeLightColor) {
    float[] diffuse = material.diffuseColor();
    return LightUnits.meshColor(new float[] {AxisConvention.lin(diffuse[0]), AxisConvention.lin(diffuse[1]),
        AxisConvention.lin(diffuse[2])}, homeLightColor);
  }

  private static List<JsonNode> nodesWithPointLights(JsonNode gltf) {
    List<JsonNode> nodes = new ArrayList<JsonNode>();
    for (JsonNode node : gltf.get("nodes")) {
      if (node.path("extensions").has("KHR_lights_punctual")) {
        nodes.add(node);
      }
    }
    return nodes;
  }

  // ---- the two-room home ----

  @Test
  @Tag("AC-10-1")
  void AC_10_1_twoRoomHomeIsAPackageWhoseHashAndNodesMatchItsObjects() throws Exception {
    Home home = twoRoomHome();
    Label label = new Label("salle à manger", 600, 300);
    label.setPitch(0f);   // shown in 3D, so skipped and counted (D1)
    home.addLabel(label);

    ScenePackage exported = export(home, "two-rooms");

    assertEquals(PACKAGES.resolve("two-rooms").resolve("scene.glb"), exported.glb());
    assertEquals(PACKAGES.resolve("two-rooms").resolve("scene.sh3d_render.json"), exported.json());
    assertEquals(PackageCheck.sha256(exported.glb()), exported.sha256(), "the hash is the file's");
    JsonNode render = PackageCheck.readJson(exported.json().getParent());
    assertEquals(exported.sha256(), render.get("gltf").get("sha256").asText());
    List<String> ids = new ArrayList<String>();
    for (JsonNode object : render.get("objects")) {
      ids.add(object.get("id").asText());
      assertFalse(object.get("nodes").size() == 0, object.get("id") + " exported no node");
    }
    List<String> expected = new ArrayList<String>(Collections.singletonList("sh3d:ground"));
    for (Wall wall : home.getWalls()) {
      expected.add(wall.getId());
    }
    for (Room room : home.getRooms()) {
      expected.add(room.getId());
    }
    for (HomePieceOfFurniture piece : home.getFurniture()) {
      expected.add(piece.getId());
    }
    assertEquals(expected, ids, "the ground, then every item in the snapshot's order, by SH3D id");
    assertEquals("light", objectWithId(render, home.getFurniture().get(2).getId()).get("type").asText());
    assertEquals("furniture", objectWithId(render, home.getFurniture().get(0).getId()).get("type").asText(),
        "a window is furniture");
    assertEquals("séjour", objectWithId(render, home.getRooms().get(0).getId()).get("name").asText());
    assertEquals(1, render.get("exportReport").get("D1").get("skippedItems").asInt(), "the 3D label");
    assertEquals(render.get("exportReport").toString(),
        new com.fasterxml.jackson.databind.ObjectMapper().valueToTree(exported.report()).toString(),
        "the package's report is the JSON's");
  }

  /** The glTF materials of the glass primitives of the item with SH3D id {@code id}, by index. */
  private static Set<Integer> glassMaterialsOf(JsonNode gltf, JsonNode render, String id) {
    Set<Integer> glass = new LinkedHashSet<Integer>();
    for (JsonNode primitive : primitivesOfNode(gltf, onlyNodeOf(render, id))) {
      int index = primitive.get("material").asInt();
      if ("glass".equals(gltf.get("materials").get(index).path("extras").path("sh3d").path("kind").asText())) {
        glass.add(index);
      }
    }
    return glass;
  }

  /**
   * EX2 (Plan 9, D1): the glass of a door or window carries {@code extras.sh3d.windowGlass}, per node, on its own copy
   * of the glass material, also inside a furniture group (Review Focus 2); a glass table with the same glass values
   * keeps the unflagged material.
   */
  @Test
  void windowGlassIsFlaggedPerNode() throws Exception {
    Home home = twoRoomHome();
    HomeDoorOrWindow window = (HomeDoorOrWindow) home.getFurniture().get(0);
    HomePieceOfFurniture table = box("window.obj", 600, 100, 60);   // the window's model: the same glass values
    home.addPieceOfFurniture(table);
    HomeDoorOrWindow groupedWindow = window(600);
    HomePieceOfFurniture groupedBox = box(500, 300, 30);
    home.addPieceOfFurniture(new HomeFurnitureGroup(
        new ArrayList<HomePieceOfFurniture>(Arrays.asList(groupedWindow, groupedBox)), "grouped window"));

    ScenePackage exported = export(home, "window-glass");

    JsonNode gltf = gltf(exported);
    JsonNode render = PackageCheck.readJson(exported.json().getParent());
    Set<Integer> windowGlass = glassMaterialsOf(gltf, render, window.getId());
    Set<Integer> groupedGlass = glassMaterialsOf(gltf, render, groupedWindow.getId());
    Set<Integer> tableGlass = glassMaterialsOf(gltf, render, table.getId());
    assertEquals(1, windowGlass.size(), "the window has one glass material");
    assertEquals(windowGlass, groupedGlass, "the grouped window's glass is the same flagged material");
    assertEquals(1, tableGlass.size(), "the table has one glass material");
    int flagged = windowGlass.iterator().next();
    int plain = tableGlass.iterator().next();
    assertNotEquals(flagged, plain, "the window's glass and the table's are apart");
    JsonNode flaggedMaterial = gltf.get("materials").get(flagged);
    JsonNode plainMaterial = gltf.get("materials").get(plain);
    assertTrue(flaggedMaterial.path("extras").path("sh3d").path("windowGlass").asBoolean(false), "window flagged");
    assertFalse(plainMaterial.path("extras").path("sh3d").has("windowGlass"), "the table is not flagged");
    JsonNode unflagged = flaggedMaterial.deepCopy();
    ((com.fasterxml.jackson.databind.node.ObjectNode) unflagged.get("extras").get("sh3d")).remove("windowGlass");
    assertEquals(plainMaterial, unflagged, "the two materials are equal apart from the flag");
    int flaggedCount = 0;
    for (JsonNode material : gltf.get("materials")) {
      if (material.path("extras").path("sh3d").has("windowGlass")) {
        flaggedCount++;
        assertEquals("glass", material.path("extras").path("sh3d").path("kind").asText(), "only glass is flagged");
      }
    }
    assertEquals(1, flaggedCount, "one flagged material: the window frames and the box are not flagged");
  }

  @Test
  @Tag("AC-10-2")
  void AC_10_2_twoRoomHomeHasTheRootTheTexturedFloorTheGlassAndOpaqueWalls() throws Exception {
    Home home = twoRoomHome();

    ScenePackage exported = export(home, "two-rooms-materials");

    JsonNode gltf = gltf(exported);
    JsonNode render = PackageCheck.readJson(exported.json().getParent());
    JsonNode root = gltf.get("nodes").get(0);
    assertEquals("SH3D_world", root.get("name").asText());
    assertEquals("[-0.70710678,0.0,0.0,0.70710678]", root.get("rotation").toString());
    assertTrue(materialExtensions(gltf).contains("KHR_materials_transmission"), "the window's pane is glass (T9)");
    assertEquals(1, gltf.get("images").size(), "one image for the floor's one texture");
    assertEquals("image/jpeg", gltf.get("images").get(0).get("mimeType").asText(), "the JPEG's own bytes");
    JsonNode floorNode = gltf.get("nodes").get(objectWithId(render, home.getRooms().get(0).getId())
        .get("nodes").get(0).asInt());
    boolean texturedFloor = false;
    for (JsonNode primitive : gltf.get("meshes").get(floorNode.get("mesh").asInt()).get("primitives")) {
      JsonNode material = gltf.get("materials").get(primitive.get("material").asInt());
      texturedFloor |= material.path("pbrMetallicRoughness").has("baseColorTexture")
          && primitive.get("attributes").has("TEXCOORD_0");
    }
    assertTrue(texturedFloor, "the first room's floor carries its texture");
    for (Wall wall : home.getWalls()) {
      JsonNode wallNode = gltf.get("nodes").get(objectWithId(render, wall.getId()).get("nodes").get(0).asInt());
      for (JsonNode primitive : gltf.get("meshes").get(wallNode.get("mesh").asInt()).get("primitives")) {
        JsonNode material = gltf.get("materials").get(primitive.get("material").asInt());
        assertEquals("OPAQUE", material.get("alphaMode").asText(), "G4: walls are opaque");
        assertFalse(material.has("extensions"), "G4: walls are never transmissive");
      }
    }
    assertEquals(0, render.get("exportReport").path("G8").path("texturesNotEmbedded").asInt(), "every texture embedded");
  }

  @Test
  @Tag("AC-11-1")
  void AC_11_1_theLampsSourcesAreThePointLights() throws Exception {
    Home home = twoRoomHome();
    HomeLight lamp = (HomeLight) home.getFurniture().get(2);

    ScenePackage exported = export(home, "two-rooms-lights");

    JsonNode gltf = gltf(exported);
    JsonNode points = PackageCheck.readJson(exported.json().getParent()).get("lights").get("point");
    assertEquals(2, points.size(), "one entry per source of the lamp");
    assertEquals(2, nodesWithPointLights(gltf).size());
    JsonNode lights = gltf.get("extensions").get("KHR_lights_punctual").get("lights");
    // Source 0 at normalised (0.25, 0.5, 0.9): Java 3D offset (x - 0.5, z - 0.5, 0.5 - y) * size = (-7.5, 60, 0) cm
    // from the lamp's centre (200, 75, 200), so C = (192.5, -200, 135) / 100.
    double[][] expected = {{1.925, -2.0, 1.35}, {2.075, -2.0, 1.35}};
    for (int i = 0; i < 2; i++) {
      JsonNode point = points.get(i);
      assertEquals(lamp.getId(), point.get("objectId").asText());
      assertEquals(i, point.get("sourceIndex").asInt());
      double[] position = {point.get("position").get(0).asDouble(), point.get("position").get(1).asDouble(),
                           point.get("position").get(2).asDouble()};
      assertArrayEquals(expected[i], position, 1e-5, "G19 source " + i);
      JsonNode node = gltf.get("nodes").get(point.get("node").asInt());
      for (int axis = 0; axis < 3; axis++) {
        assertEquals(position[axis], node.get("translation").get(axis).asDouble(), TIGHT, "node at the source");
      }
      JsonNode light = lights.get(node.get("extensions").get("KHR_lights_punctual").get("light").asInt());
      double max = 0;
      for (JsonNode channel : point.get("color")) {
        max = Math.max(max, channel.asDouble());
      }
      for (int c = 0; c < 3; c++) {
        assertEquals(point.get("color").get(c).asDouble() / max, light.get("color").get(c).asDouble(), TIGHT,
            "glTF colour = colour / max channel");
      }
      assertEquals(LightUnits.pointIntensity_cd(point.get("power_W").asDouble(), max),
          light.get("intensity").asDouble(), 1e-9, "candela per LightUnits");
    }
  }

  @Test
  @Tag("AC-11-1")
  void AC_11_1_aLampAtPowerZeroExportsNoPointLight() throws Exception {
    Home home = twoRoomHome();
    HomeLight lamp = (HomeLight) home.getFurniture().get(2);
    lamp.setPower(0);

    ScenePackage exported = export(home, "lamp-off");

    JsonNode gltf = gltf(exported);
    JsonNode render = PackageCheck.readJson(exported.json().getParent());
    assertEquals(0, render.get("lights").get("point").size(), "no contribution at power 0");
    assertTrue(nodesWithPointLights(gltf).isEmpty(), "no KHR_lights_punctual node");
    assertFalse(gltf.has("extensions"), "no KHR_lights_punctual lights at all");
    assertFalse(gltf.get("extensionsUsed").toString().contains("KHR_lights_punctual"));
    assertEquals(1, objectWithId(render, lamp.getId()).get("nodes").size(), "the lamp's own mesh is still there");
  }

  // ---- mesh lights (G10, T2) ----

  @Test
  @Tag("AC-11-2")
  void AC_11_2_onlyTheListedLightSourceMaterialsEmit() throws Exception {
    Home home = new Home();
    HomeLight lamp = catalogLamp(OUTDOOR_LIGHT);
    lamp.setX(200);
    lamp.setY(200);
    home.addPieceOfFurniture(lamp);
    float power = lamp.getPower();
    assertEquals("[Lamp]", Arrays.toString(lamp.getLightSourceMaterialNames()), "the catalog's light-source material");
    assertTrue(power > 0 && power <= 1, "the catalog lamp is on: " + power);
    // The oracle: the lamp's own photo scene graph, walked with its light-source names, areas summed here.
    List<ExtractedPrimitive> walked = new ArrayList<ExtractedPrimitive>();
    SceneGraphWalker.walk((Node) new PhotoObjectFactory(false).createObject3D(home, lamp, true), "furniture", false,
        lamp.getLightSourceMaterialNames(), walked::add, new ExportReport());
    int listed = 0;
    double listedArea = 0;
    float[] listedColor = null;
    for (ExtractedPrimitive primitive : walked) {
      if (primitive.lightSource()) {
        listed++;
        listedArea += triangleArea(primitive.positions(), primitive.indices());
        listedColor = meshColor(primitive.material(), home.getEnvironment().getLightColor());
      }
    }
    assertTrue(listed > 0 && listed < walked.size(), "the lamp has shapes of its Lamp material and others: " + listed
        + " of " + walked.size());

    ScenePackage exported = export(home, "mesh-lamp");

    JsonNode render = PackageCheck.readJson(exported.json().getParent());
    JsonNode mesh = render.get("lights").get("mesh");
    int lampNode = onlyNodeOf(render, lamp.getId());
    assertEquals(0, render.get("lights").get("point").size(), "no point light: the lamp emits from its shapes (G16)");
    assertEquals(1, render.get("exportReport").get("G16").get("lightsWithoutPointSources").asInt());
    assertEquals(listed, render.get("exportReport").get("G10").get("lightSourceShapes").asInt());
    assertTrue(mesh.size() > 0, "the lamp's Lamp shapes are mesh lights");
    Glb glb = new Glb(exported.glb());
    assertTrue(nodesWithPointLights(glb.json).isEmpty());
    Set<Integer> emitterMaterials = new HashSet<Integer>();
    double area = 0;
    double watts = 0;
    for (JsonNode entry : mesh) {
      assertEquals(lamp.getId(), entry.get("objectId").asText());
      assertEquals(lampNode, entry.get("node").asInt(), "the glTF node that carries the lamp's mesh");
      assertTrue(entry.get("visibleToCamera").asBoolean(), "the Lamp material is opaque");
      assertEquals(power, entry.get("sh3dPower").asDouble(), 0);
      assertEquals(LightUnits.meshPower_W(power, entry.get("area_m2").asDouble()), entry.get("power_W").asDouble(),
          1e-9, "K_POINT * P^2 * area / A_REF");
      assertArrayEquals(doubles(listedColor), doubles(entry.get("color")), TIGHT,
          "lin(Lamp's diffuse) * home light colour (contract section 8)");
      assertTrue(emitterMaterials.add(entry.get("material").asInt()), "one entry per (node, material)");
      area += entry.get("area_m2").asDouble();
      watts += entry.get("power_W").asDouble();
    }
    int emitting = 0;
    double emittingArea = 0;
    for (JsonNode primitive : primitivesOfNode(glb.json, lampNode)) {
      int material = primitive.get("material").asInt();
      boolean emissive = glb.json.get("materials").get(material).has("emissiveFactor");
      assertEquals(emitterMaterials.contains(material), emissive,
          "a primitive emits (emissive material) exactly when an entry names its material");
      if (emissive) {
        emitting++;
        emittingArea += area(glb, primitive);
      }
    }
    assertEquals(listed, emitting, "every primitive of the listed shapes emits, and nothing else");
    assertEquals(listedArea, area, 1e-6 * listedArea, "the lamp's area is the sum of its listed shapes' areas");
    assertEquals(emittingArea, area, 1e-6 * area, "and the sum of the areas of the primitives the renderer matches");
    assertEquals(LightUnits.meshPower_W(power, listedArea), watts, 1e-6 * watts, "the lamp's whole power");
  }

  @Test
  @Tag("AC-11-1")
  void AC_11_1_aLampAtPowerZeroHasNoMeshLight() throws Exception {
    Home home = new Home();
    HomeLight lamp = catalogLamp(OUTDOOR_LIGHT);
    home.addPieceOfFurniture(lamp);
    lamp.setPower(0);
    HomeLight emitters = emittersLamp(0);
    home.addPieceOfFurniture(emitters);

    ScenePackage exported = export(home, "mesh-lamp-off");

    JsonNode render = PackageCheck.readJson(exported.json().getParent());
    assertEquals(0, render.get("lights").get("mesh").size(), "no contribution at power 0");
    assertEquals(0, render.get("lights").get("point").size());
    JsonNode gltf = gltf(exported);
    for (JsonNode material : gltf.get("materials")) {
      assertFalse(material.has("emissiveFactor"), "light-source shapes export as ordinary materials: " + material);
    }
    JsonNode report = render.get("exportReport");
    assertFalse(report.has("G10"), "no light-source shape at power 0: " + report);
    assertEquals(1, report.get("G5").get("transparentShapes").asInt(),
        "emitters.obj's fully transparent glow is a hidden shape again (PR:776, 791)");
    assertTrue(primitivesOfNode(gltf, onlyNodeOf(render, lamp.getId())).size() > 0, "the lamp's own mesh is there");
    assertEquals(2, primitivesOfNode(gltf, onlyNodeOf(render, emitters.getId())).size(), "base and bulb, no glow");
  }

  @Test
  @Tag("AC-11-2")
  void aTransparentLightSourceShapeIsAnInvisibleEmitter() throws Exception {
    Home home = new Home();
    float power = 0.8f;
    HomeLight lamp = emittersLamp(power);
    home.addPieceOfFurniture(lamp);

    ScenePackage exported = export(home, "invisible-emitter");

    JsonNode render = PackageCheck.readJson(exported.json().getParent());
    JsonNode mesh = render.get("lights").get("mesh");
    int lampNode = onlyNodeOf(render, lamp.getId());
    assertEquals(2, mesh.size(), "bulb and glow, two materials");
    JsonNode bulb = mesh.get(0).get("visibleToCamera").asBoolean() ? mesh.get(0) : mesh.get(1);
    JsonNode glow = mesh.get(0).get("visibleToCamera").asBoolean() ? mesh.get(1) : mesh.get(0);
    assertTrue(bulb.get("visibleToCamera").asBoolean());
    assertFalse(glow.get("visibleToCamera").asBoolean(),
        "transparency 1: it lights the room, the camera sees through it");
    assertEquals(BULB_AREA_M2, bulb.get("area_m2").asDouble(), 1e-6);
    assertEquals(GLOW_AREA_M2, glow.get("area_m2").asDouble(), 1e-6);
    double watts = 0;
    for (JsonNode entry : mesh) {
      assertEquals(lamp.getId(), entry.get("objectId").asText());
      assertEquals(lampNode, entry.get("node").asInt());
      assertEquals(power, entry.get("sh3dPower").asDouble(), 0);
      watts += entry.get("power_W").asDouble();
    }
    assertEquals(LightUnits.meshPower_W(power, BULB_AREA_M2 + GLOW_AREA_M2), watts, 1e-6 * watts,
        "the lamp's whole power, spread over both shapes by area");
    assertEquals(2, glow.get("power_W").asDouble() / bulb.get("power_W").asDouble(), 1e-5, "glow has twice the area");
    int homeLight = home.getEnvironment().getLightColor();
    assertArrayEquals(doubles(LightUnits.meshColor(new float[] {1, AxisConvention.lin(0.9f), AxisConvention.lin(0.8f)},
        homeLight)), doubles(bulb.get("color")), TIGHT, "emitters.mtl's bulb Kd 1 0.9 0.8");
    assertArrayEquals(doubles(LightUnits.meshColor(new float[] {1, AxisConvention.lin(0.6f), AxisConvention.lin(0.3f)},
        homeLight)), doubles(glow.get("color")), TIGHT, "emitters.mtl's glow Kd 1 0.6 0.3");
    assertTrue(bulb.get("material").asInt() != glow.get("material").asInt());
    JsonNode gltf = gltf(exported);
    assertEquals(3, primitivesOfNode(gltf, lampNode).size(), "base, bulb and glow");
    JsonNode report = render.get("exportReport");
    assertEquals(2, report.get("G10").get("lightSourceShapes").asInt());
    assertEquals(1, report.get("G10").get("invisibleEmitters").asInt());
    assertEquals(0, report.get("G5").get("transparentShapes").asInt());
    assertEquals(0, render.get("lights").get("point").size(), "G16: no point light for its source");
  }

  @Test
  @Tag("AC-11-3")
  void AC_11_3_aMeshLampAbovePowerOneIsCappedAndCountedOnce() throws Exception {
    Home home = new Home();
    home.addPieceOfFurniture(emittersLamp(1.5f));

    ScenePackage exported = export(home, "mesh-lamp-capped");

    JsonNode render = PackageCheck.readJson(exported.json().getParent());
    JsonNode mesh = render.get("lights").get("mesh");
    assertEquals(2, mesh.size());
    for (JsonNode entry : mesh) {
      assertEquals(1, entry.get("sh3dPower").asDouble(), 0, "SH3D's 100 %");
      assertEquals(LightUnits.meshPower_W(1f, entry.get("area_m2").asDouble()), entry.get("power_W").asDouble(), 1e-9);
    }
    assertEquals(1, render.get("exportReport").get("T1").get("clampedPowers").asInt(), "once per lamp, not per shape");
  }

  // ---- Review Focus 1, 3, 5 ----

  @Test
  @Tag("AC-10-1")
  void AC_10_1_aHomeWithANonAsciiNameExportsIntoANonAsciiFolder() throws Exception {
    Home home = twoRoomHome();
    home.setName("C:\\Users\\Suhayb\\Documents\\Maison d'été.sh3d");

    ScenePackage exported = export(home, "jöb Ω 1");

    assertTrue(Files.isRegularFile(PACKAGES.resolve("jöb Ω 1").resolve("scene.glb")));
    assertTrue(Files.isRegularFile(PACKAGES.resolve("jöb Ω 1").resolve("scene.sh3d_render.json")));
    JsonNode render = PackageCheck.readJson(exported.json().getParent());   // strict UTF-8, not Cp1252
    assertEquals("Maison d'été", render.get("source").get("homeName").asText());
    assertEquals("scene.glb", render.get("gltf").get("uri").asText());
    String text = new String(Files.readAllBytes(exported.json()), java.nio.charset.StandardCharsets.UTF_8);
    assertTrue(text.contains("Maison d'été") && text.contains("séjour"), "the names as UTF-8 bytes, not escapes");
  }

  @Test
  @Tag("AC-18-1")
  void AC_18_1_aHiddenLevelExportsNoObjectsAndNoPointLights() throws Exception {
    Home home = new Home();
    Level ground = new Level("rez-de-chaussée", 0, 12, 250);
    Level hidden = new Level("étage", 262, 12, 250);
    home.addLevel(ground);
    home.addLevel(hidden);
    home.setSelectedLevel(ground);
    addWall(home, ground, new Wall(0, 0, 800, 0, 10, 250));
    addTwoRooms(home, hidden);
    HomePieceOfFurniture sofa = box(600, 200, 80);
    HomeLight hiddenLamp = lamp(200, 200);
    for (HomePieceOfFurniture piece : new HomePieceOfFurniture[] {sofa, hiddenLamp}) {
      home.addPieceOfFurniture(piece);
      piece.setLevel(hidden);
    }
    hidden.setViewable(false);

    ScenePackage exported = export(home, "hidden-level");

    JsonNode render = PackageCheck.readJson(exported.json().getParent());
    List<String> ids = new ArrayList<String>();
    for (JsonNode object : render.get("objects")) {
      ids.add(object.get("id").asText());
    }
    assertEquals(Arrays.asList("sh3d:ground", home.getWalls().iterator().next().getId()), ids,
        "only the ground and the wall of the shown level");
    assertEquals(0, render.get("lights").get("point").size(), "no point light from the hidden lamp (G15)");
    JsonNode gltf = gltf(exported);
    assertTrue(nodesWithPointLights(gltf).isEmpty());
    for (JsonNode node : gltf.get("nodes")) {
      String id = node.path("extras").path("sh3d").path("id").asText("");
      assertFalse(id.equals(sofa.getId()) || id.equals(hiddenLamp.getId()), "a node of the hidden level: " + id);
    }
  }

  @Test
  @Tag("AC-10-1")
  void AC_10_1_anEmptyHomeAtNightFromTheAerialCameraIsTheGroundOnly() throws Exception {
    Home home = new Home();
    Compass compass = home.getCompass();
    compass.setLatitude((float) Math.toRadians(31.95));
    compass.setLongitude((float) Math.toRadians(35.93));
    compass.setTimeZone(TIME_ZONE);
    home.setCamera(home.getTopCamera());
    home.getCamera().setTime(localTime(2026, 12, 21, 0, 0));

    ScenePackage exported = export(home, "empty-night");

    JsonNode render = PackageCheck.readJson(exported.json().getParent());
    assertEquals("top", render.get("camera").get("kind").asText());
    assertFalse(render.get("environment").get("sun").get("enabled").asBoolean(), "midnight: no sun (G12)");
    assertEquals("none", render.get("environment").get("sky").get("mode").asText());
    assertEquals(1, render.get("objects").size());
    assertEquals("sh3d:ground", render.get("objects").get(0).get("id").asText());
    assertEquals(0, render.get("lights").get("point").size());
    JsonNode gltf = gltf(exported);
    assertEquals(3, gltf.get("nodes").size(), "root, camera, ground");
    assertEquals(1, gltf.get("meshes").size(), "the ground's mesh only");
  }

  @Test
  @Tag("AC-10-2")
  void AC_10_2_theReportHoldsEveryCounterOfG5ToG8EvenWhenItIsZero() throws Exception {
    ScenePackage exported = export(new Home(), "empty-report");

    JsonNode report = PackageCheck.readJson(exported.json().getParent()).get("exportReport");
    String[][] counters = {{"G5", "invisibleShapes"}, {"G5", "transparentShapes"}, {"G6", "removedTriangles"},
        {"G6", "doubleSidedPrimitives"}, {"G7", "reversedGeometries"}, {"G8", "droppedNormalArrays"},
        {"G8", "droppedUvArrays"}, {"G8", "texturesNotEmbedded"}};
    for (String[] counter : counters) {
      assertTrue(report.path(counter[0]).path(counter[1]).isNumber(), counter[0] + "." + counter[1] + " in " + report);
    }
    assertEquals(0, report.get("G8").get("droppedNormalArrays").asInt(), "an empty home has nothing to drop");
  }

  // ---- threading ----

  @Test
  void exportingOnTheEventThreadFails() throws Exception {
    final HomeSnapshot snapshot = snapshot(new Home());
    final ExportOptions options = new ExportOptions(10, 10, "standard", "auto", true, 0, false, "7.6.1", "0.1.0",
        Instant.now(), null);
    final Throwable[] thrown = new Throwable[1];
    EventQueue.invokeAndWait(new Runnable() {
      @Override
      public void run() {
        thrown[0] = assertThrows(IllegalStateException.class,
            () -> SceneExporter.export(snapshot, options, PACKAGES.resolve("never")));
      }
    });
    assertNotNull(thrown[0]);
    assertFalse(Files.exists(PACKAGES.resolve("never")), "nothing written");
  }

  @Test
  void theCameraIsNodeOneWithTheSnapshotsObserverCamera() throws Exception {
    Home home = twoRoomHome();
    home.getCamera().setLens(Camera.Lens.NORMAL);

    ScenePackage exported = export(home, "two-rooms-camera");

    JsonNode gltf = gltf(exported);
    JsonNode camera = PackageCheck.readJson(exported.json().getParent()).get("camera");
    JsonNode node = gltf.get("nodes").get(1);
    assertEquals(1, camera.get("node").asInt());
    assertEquals("observer", camera.get("kind").asText());
    assertEquals("normal", camera.get("lens").asText());
    JsonNode perspective = gltf.get("cameras").get(node.get("camera").asInt()).get("perspective");
    assertEquals(800.0 / 600, perspective.get("aspectRatio").asDouble(), TIGHT);
    for (int axis = 0; axis < 3; axis++) {
      assertEquals(camera.get("position").get(axis).asDouble(), node.get("translation").get(axis).asDouble(), TIGHT);
    }
  }

  // ---- the ceiling-light option (T3) ----

  /**
   * The golden Modern Flat with GPU Photo's Ceiling lights box on (AC-19-1, T3): one {@code lights.ceiling} entry per
   * room with a visible ceiling on a viewable and visible level (PR:305-308), each naming one of the home's rooms,
   * which is a room of {@code objects[]}: SunFlow's sphere, at the room's centre ({@code getXCenter}, {@code
   * getYCenter}, PR:352), 25 cm under the ceiling height of PR:309-345, of radius 20 cm, of power {@code K_CEILING *
   * sqrt(floor area)}, invisible to the camera, in the home's ceiling light colour (SH3D's default 0xD0D0D0 when the
   * home's is 0, as SH3D's photo panel sets it, PhotoPanel:449) under its light colour; {@code lights.area} is empty.
   * The package goes to packages/modern-flat-ceiling, where validateTestPackages checks it against the schema
   * (AC-10-1). With the box off: no entry.
   */
  @Test
  @Tag("AC-19-1")
  void AC_19_1_modernFlatExportsOneCeilingSpherePerRoomWithACeiling() throws Exception {
    Home home = WinTestKit.readGolden("modern-flat");
    Map<String, Room> lit = new LinkedHashMap<String, Room>();
    for (Room room : home.getRooms()) {
      Level level = room.getLevel();
      if (room.isCeilingVisible() && (level == null || level.isViewableAndVisible())) {
        lit.put(room.getId(), room);
      }
    }
    int ceilingColor = home.getEnvironment().getCeillingLightColor();
    float[] color = LightUnits.ceilingColor(ceilingColor > 0 ? ceilingColor : 0xD0D0D0,
        home.getEnvironment().getLightColor());
    assertFalse(lit.isEmpty(), "Modern Flat has rooms with ceilings");
    double radius = ExportConfig.load().tunable("ceilingLight.radius_m");
    double below = ExportConfig.load().tunable("ceilingLight.belowCeiling_m");

    ScenePackage on = export(snapshot(home), "modern-flat-ceiling", true);

    JsonNode render = PackageCheck.readJson(on.json().getParent());
    JsonNode ceiling = render.get("lights").get("ceiling");
    assertEquals("[]", render.get("lights").get("area").toString(), "no polygon any more");
    Set<String> seen = new LinkedHashSet<String>();
    StringBuilder rooms = new StringBuilder();
    for (JsonNode entry : ceiling) {
      String roomId = entry.get("roomId").asText();
      Room room = lit.get(roomId);
      assertTrue(room != null, "a room with a visible ceiling on a visible level: " + roomId);
      assertTrue(seen.add(roomId), roomId + ": one sphere per room");
      assertEquals("room", objectWithId(render, roomId).get("type").asText(), roomId + " is a room of objects[]");
      assertEquals("ceilingLight", entry.get("kind").asText());
      assertFalse(entry.get("visibleToCamera").asBoolean());
      assertEquals(radius, entry.get("radius_m").asDouble(), 0, roomId + ": SunFlow's 20 cm");
      assertArrayEquals(doubles(color), doubles(entry.get("color")), 1e-6, roomId);
      JsonNode position = entry.get("position");
      assertEquals(room.getXCenter() / 100.0, position.get(0).asDouble(), 1e-6, roomId + ": the room's centre, x");
      assertEquals(-room.getYCenter() / 100.0, position.get(1).asDouble(), 1e-6, roomId + ": the room's centre, y");
      double z = position.get(2).asDouble();
      assertEquals(CeilingLights.ceilingHeight(home, room) / 100.0 - below, z, 1e-6,
          roomId + ": 25 cm under the ceiling height of PR:309-345");
      Level level = room.getLevel();
      double floor = level == null ? 0 : level.getElevation() / 100.0;
      assertTrue(z > floor && z < floor + 10, roomId + " at " + z + " m, its floor at " + floor + " m");
      double floorArea = room.getArea() / 10_000;
      assertEquals(LightUnits.ceilingPower_W(floorArea), entry.get("power_W").asDouble(),
          1e-3 * entry.get("power_W").asDouble(), roomId + ": K_CEILING * sqrt(floor area)");
      rooms.append(String.format(Locale.ROOT, "%n  %s \"%s\": (%.2f, %.2f, %.2f) m, %.2f m2, %.1f W", roomId,
          room.getName(), position.get(0).asDouble(), position.get(1).asDouble(), z, floorArea,
          entry.get("power_W").asDouble()));
    }
    assertEquals(lit.keySet(), seen, "every room with a visible ceiling has its light");
    System.out.printf("AC-19-1 Modern Flat: %d ceiling spheres for %d of %d rooms (ceiling light colour %06X)%s%n",
        ceiling.size(), lit.size(), home.getRooms().size(), ceilingColor, rooms);

    Path offFolder = Paths.get(System.getProperty("sunroom.out"), "modern-flat-ceiling-off");
    HomeSnapshot offSnapshot = snapshot(home);
    ScenePackage off = SceneExporter.export(offSnapshot, new ExportOptions(800, 600, "standard", "auto", true, 0,
        false, "7.6.1", "0.1.0", Instant.now(), offSnapshot.homeName()), offFolder);
    JsonNode offLights = PackageCheck.readJson(off.json().getParent()).get("lights");
    assertEquals("[]", offLights.get("ceiling").toString(), "the box off: no ceiling light");
    assertEquals("[]", offLights.get("area").toString());
    assertEquals(ceilingColor, home.getEnvironment().getCeillingLightColor(), "the home keeps its setting");
  }

  /**
   * GPU Photo's box ticked on a home whose ceiling light colour is 0 (SH3D's option off): the two rooms get their
   * ceiling lights in SH3D's default colour 0xD0D0D0 (what SH3D's photo panel would write, PhotoPanel:449) under the
   * home's light colour, and nothing is written: the home and its snapshot still read 0, and the home is not modified
   * (AC-19-1). The package goes to packages/two-rooms-ceiling-default for validateTestPackages.
   */
  @Test
  @Tag("AC-19-1")
  void AC_19_1_theBoxOnAHomeWhoseColourIsZeroGivesDefaultLightsAndWritesNothing() throws Exception {
    Home home = twoRoomHome();
    home.getEnvironment().setCeillingLightColor(0);
    home.getEnvironment().setLightColor(0xC0D0FF);
    boolean modified = home.isModified();
    HomeSnapshot snapshot = snapshot(home);

    ScenePackage exported = export(snapshot, "two-rooms-ceiling-default", true);

    JsonNode ceiling = PackageCheck.readJson(exported.json().getParent()).get("lights").get("ceiling");
    assertEquals(2, ceiling.size(), "one light per room");
    List<String> rooms = new ArrayList<String>();
    for (JsonNode entry : ceiling) {
      rooms.add(entry.get("roomId").asText());
      assertArrayEquals(doubles(LightUnits.ceilingColor(0xD0D0D0, 0xC0D0FF)), doubles(entry.get("color")), 1e-6,
          "SH3D's default ceiling light colour under the home's light colour");
      assertEquals(LightUnits.ceilingPower_W(16), entry.get("power_W").asDouble(), 1e-4, "a 4 x 4 m room");
    }
    assertEquals(Arrays.asList(home.getRooms().get(0).getId(), home.getRooms().get(1).getId()), rooms);
    assertEquals(0, home.getEnvironment().getCeillingLightColor(), "the home still reads 0");
    assertEquals(0, snapshot.home().getEnvironment().getCeillingLightColor(), "and so does its snapshot");
    assertEquals(modified, home.isModified(), "the home is not modified");
  }

  // ---- the sky texture (G11) ----

  /**
   * The golden Tiny Flat, seen by its virtual visitor under its sky texture (G11, AC-12-3): the sky mode is
   * {@code texture}, and {@code sky.texture.image} is a PNG of the {@code .glb} as wide as the sky texture's image and
   * twice as high, its bottom half the mirror of its top (the map of {@link SkyTexture}); the X offset is the home's,
   * the gain {@code sky.textureGain}. The package goes to packages/tiny-flat-sky-texture, where validateTestPackages
   * checks it (AC-10-1).
   */
  @Test
  @Tag("AC-12-3")
  void AC_12_3_tinyFlatExportsItsSkyTexture() throws Exception {
    Home home = WinTestKit.readGolden("tiny-flat-35m2");
    HomeTexture sky = home.getEnvironment().getSkyTexture();
    assertNotNull(sky, "Tiny Flat has a sky texture");
    assertTrue(home.getCamera() instanceof ObserverCamera, "Tiny Flat is seen by its virtual visitor");
    BufferedImage skyImage;
    try (InputStream in = sky.getImage().openStream()) {
      skyImage = ImageIO.read(in);
    }

    ScenePackage exported = export(home, "tiny-flat-sky-texture");

    JsonNode skyJson = PackageCheck.readJson(exported.json().getParent()).get("environment").get("sky");
    assertEquals("texture", skyJson.get("mode").asText());
    JsonNode texture = skyJson.get("texture");
    assertEquals(sky.getXOffset(), texture.get("xOffset").asDouble(), 1e-7, "the home's X offset");
    assertTrue(texture.get("mirroredBelowHorizon").asBoolean());
    assertEquals(ExportConfig.load().tunable("sky.textureGain"), texture.get("gain").asDouble(), 0);
    Glb glb = new Glb(exported.glb());
    JsonNode image = glb.json.get("images").get(texture.get("image").asInt());
    assertEquals("image/png", image.get("mimeType").asText());
    JsonNode view = glb.json.get("bufferViews").get(image.get("bufferView").asInt());
    BufferedImage map = ImageIO.read(new ByteArrayInputStream(glb.bytes,
        glb.binStart + view.path("byteOffset").asInt(0), view.get("byteLength").asInt()));
    assertEquals(skyImage.getWidth(), map.getWidth(), "as wide as the sky texture");
    assertEquals(2 * skyImage.getHeight(), map.getHeight(), "twice the sky texture's height");
    for (int y = 0; y < skyImage.getHeight(); y += 7) {
      for (int x = 0; x < map.getWidth(); x += 13) {
        assertEquals(map.getRGB(x, y), map.getRGB(x, map.getHeight() - 1 - y), "pixel " + x + ", " + y + " mirrored");
      }
    }
    System.out.printf("AC-12-3 Tiny Flat: sky texture %s %d x %d, X offset %.3f -> map %d x %d (%d bytes)%n",
        sky.getName(), skyImage.getWidth(), skyImage.getHeight(), sky.getXOffset(), map.getWidth(), map.getHeight(),
        view.get("byteLength").asInt());
  }

  /**
   * T8 on real Java 3D materials. SH3D sets a piece's own shininess s' (0..1) as the material's specular colour (s', s',
   * s') and its Java 3D shininess 128 s' (j3d/HomePieceOfFurniture3D.java:993-994): a piece at 0.5 (s = 64) exports
   * {@code KHR_materials_specular} at the linearised colour and SunFlow's roughness, a piece at 0 (s = 0) none. A model
   * whose MTL has no {@code Ks} and {@code Ns} keeps Java 3D's defaults, specular white and shininess 64, which SunFlow
   * draws as {@code uber} too (box.obj); one with {@code Ks 0 0 0} and {@code Ns 50} (blackspec.obj) has a shininess above 1
   * but no specular colour, so no layer, and SunFlow's roughness all the same. The package goes to packages/ for the
   * Khronos validator, which must accept the extension.
   */
  @Test
  @Tag("T8")
  void T8_aShinyPieceExportsItsSpecularColourAndAMatteOneDoesNot() throws Exception {
    Home home = new Home();
    home.setCamera(home.getObserverCamera());
    HomePieceOfFurniture shiny = box(200, 200, 60);
    shiny.setShininess(0.5f);
    HomePieceOfFurniture byDefault = box(400, 200, 60);
    HomePieceOfFurniture matte = box(600, 200, 60);
    matte.setShininess(0f);
    HomePieceOfFurniture blackSpecular = box("blackspec.obj", 800, 200, 60);
    HomePieceOfFurniture[] pieces = {shiny, byDefault, matte, blackSpecular};
    for (HomePieceOfFurniture piece : pieces) {
      home.addPieceOfFurniture(piece);
    }

    ScenePackage exported = export(home, "shiny-materials");

    JsonNode gltf = gltf(exported);
    JsonNode render = PackageCheck.readJson(exported.json().getParent());
    JsonNode[] materials = new JsonNode[pieces.length];
    for (int i = 0; i < pieces.length; i++) {
      JsonNode primitives = primitivesOfNode(gltf, onlyNodeOf(render, pieces[i].getId()));
      assertEquals(1, primitives.size(), pieces[i].getId() + ": the box is one primitive");
      materials[i] = gltf.get("materials").get(primitives.get(0).get("material").asInt());
    }
    double floor = ExportConfig.load().tunable("roughnessFloor");
    double[] expectedRoughness = {sunflowRoughness(64, floor), sunflowRoughness(64, floor), 1, sunflowRoughness(50, floor)};
    double[] expectedSpecular = {0.5, 1, Double.NaN, Double.NaN};   // sRGB; NaN: none
    for (int i = 0; i < pieces.length; i++) {
      assertEquals(expectedRoughness[i], materials[i].get("pbrMetallicRoughness").get("roughnessFactor").asDouble(), 1e-6,
          "roughness of box " + i);
      JsonNode factor = materials[i].path("extensions").path("KHR_materials_specular").path("specularColorFactor");
      if (Double.isNaN(expectedSpecular[i])) {
        assertFalse(materials[i].has("extensions"), "box " + i + " has no specular layer (black specular or s <= 1)");
      } else {
        assertEquals(3, factor.size(), "box " + i + " has the specular layer");
        for (int c = 0; c < 3; c++) {
          assertEquals(AxisConvention.lin((float) expectedSpecular[i]), factor.get(c).asDouble(), 1e-6,
              "box " + i + ": linearised specular colour, channel " + c);
        }
      }
    }
    assertTrue(gltf.get("extensionsUsed").toString().contains("KHR_materials_specular"), "listed in extensionsUsed");
    System.out.printf("T8 shiny box: %s roughness %.4f; by default: %s; matte: %s; black specular: %s roughness %.4f%n",
        materials[0].path("extensions"), materials[0].get("pbrMetallicRoughness").get("roughnessFactor").asDouble(),
        materials[1].path("extensions"), materials[2].path("extensions"), materials[3].path("extensions"),
        materials[3].get("pbrMetallicRoughness").get("roughnessFactor").asDouble());
  }

  /** SunFlow's roughness (MaterialMapper.roughness), written out again here: glossiness, Phong exponent, Beckmann width. */
  private static double sunflowRoughness(double shininess, double floor) {
    double glossiness = Math.pow(10, -Math.log(shininess) / Math.log(5));
    double alpha = Math.sqrt(2 / (1 / glossiness + 2));
    return Math.max(floor, Math.min(1, Math.sqrt(alpha)));
  }
}
