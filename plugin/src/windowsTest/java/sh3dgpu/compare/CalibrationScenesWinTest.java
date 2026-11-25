// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.compare;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static sh3dgpu.exporter.CatalogLamps.catalogLamp;

import com.eteks.sweethome3d.io.DefaultFurnitureCatalog;
import com.eteks.sweethome3d.io.HomeFileRecorder;
import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.HomeLight;
import com.eteks.sweethome3d.model.HomePieceOfFurniture;
import com.eteks.sweethome3d.model.ObserverCamera;
import com.eteks.sweethome3d.model.Room;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.attribute.FileTime;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import sh3dgpu.WinTestKit;
import sh3dgpu.compare.CalibrationScenes.CalibrationCase;
import sh3dgpu.exporter.PackageCheck;

/**
 * The calibration homes of contract §8 ({@link CalibrationScenes}): the lamps the rule names, every home's lights, its
 * patches in view, and a home written again only when its recipe changes. Needs SH3D's catalog (lib/Furniture.jar),
 * so it runs on Windows ({@code tools/windows_test.sh --select CalibrationScenesWinTest}); it renders nothing.
 */
class CalibrationScenesWinTest {
  private static final Path GOLDEN = Paths.get(System.getProperty("sunroom.golden"));
  private static final int WIDTH = ComparisonCases.WIDTH;
  private static final int HEIGHT = ComparisonCases.HEIGHT;
  /** A camera's angles are floats: a thousandth of a pixel. */
  private static final double PIXEL_TOLERANCE = 1e-3;
  private static final Pattern ENTRY = Pattern.compile("^(id|lightSourceX|lightSourceMaterialName)#(\\d+)=(.*)$");

  @Test
  @Tag("AC-11-3")
  void AC_11_3_theCalibrationLampsAreTheCatalogsFirstLightsOfTheirKind() throws IOException {
    // The catalog's own list, in its order (the menu sorts by name, which changes with the language)
    Map<Integer, String> ids = new TreeMap<Integer, String>();
    Map<Integer, Integer> sources = new TreeMap<Integer, Integer>();
    Set<Integer> withMaterials = new HashSet<Integer>();
    try (InputStream in = DefaultFurnitureCatalog.class.getResourceAsStream("DefaultFurnitureCatalog.properties")) {
      assertNotNull(in, "DefaultFurnitureCatalog.properties on the class path (lib/Furniture.jar)");
      BufferedReader reader = new BufferedReader(new InputStreamReader(in, StandardCharsets.ISO_8859_1));
      for (String line = reader.readLine(); line != null; line = reader.readLine()) {
        Matcher entry = ENTRY.matcher(line.trim());
        if (entry.matches()) {
          int index = Integer.parseInt(entry.group(2));
          if ("id".equals(entry.group(1))) {
            ids.put(index, entry.group(3).trim());
          } else if ("lightSourceX".equals(entry.group(1))) {
            sources.put(index, entry.group(3).trim().split("\\s+").length);
          } else {
            withMaterials.add(index);
          }
        }
      }
    }
    String firstPoint = null;
    String firstMesh = null;
    for (Map.Entry<Integer, String> id : ids.entrySet()) {
      int index = id.getKey();
      if (firstPoint == null && sources.getOrDefault(index, 0) == 1 && !withMaterials.contains(index)) {
        firstPoint = id.getValue();
      }
      if (firstMesh == null && withMaterials.contains(index)) {
        firstMesh = id.getValue();
      }
    }

    assertEquals(CalibrationScenes.POINT_LAMP, firstPoint, "the first light with one source and no materials");
    assertEquals(CalibrationScenes.MESH_LAMP, firstMesh, "the first light with light-source materials");
    HomeLight point = catalogLamp(CalibrationScenes.POINT_LAMP);
    assertEquals(1, point.getLightSources().length);
    assertTrue(point.getLightSourceMaterialNames() == null || point.getLightSourceMaterialNames().length == 0);
    HomeLight mesh = catalogLamp(CalibrationScenes.MESH_LAMP);
    assertArrayEquals(new String[] {"Lamp"}, mesh.getLightSourceMaterialNames());
  }

  /**
   * The lights of SH3D's default catalog, in the order of its own list: {@code DefaultFurnitureCatalog.properties}
   * entries with light sources or light-source materials, index to id.
   */
  private static Map<Integer, String> catalogLights() throws IOException {
    Map<Integer, String> ids = new TreeMap<Integer, String>();
    Set<Integer> lights = new HashSet<Integer>();
    try (InputStream in = DefaultFurnitureCatalog.class.getResourceAsStream("DefaultFurnitureCatalog.properties")) {
      assertNotNull(in, "DefaultFurnitureCatalog.properties on the class path (lib/Furniture.jar)");
      BufferedReader reader = new BufferedReader(new InputStreamReader(in, StandardCharsets.ISO_8859_1));
      for (String line = reader.readLine(); line != null; line = reader.readLine()) {
        Matcher entry = ENTRY.matcher(line.trim());
        if (entry.matches()) {
          int index = Integer.parseInt(entry.group(2));
          if ("id".equals(entry.group(1))) {
            ids.put(index, entry.group(3).trim());
          } else {
            lights.add(index);
          }
        }
      }
    }
    ids.keySet().retainAll(lights);
    return ids;
  }

  /**
   * Exports every light of the default catalog alone in the calibration room (at its centre, at its own elevation) into
   * {@code sunroom.out/lamp-probe/<n>/}, <em>n</em> being the light's entry in {@code DefaultFurnitureCatalog.properties},
   * and writes {@code lamp-probe/index.json}: per light its id, name, point sources, mesh lights and the triangles of its
   * object. {@code lamp_views.py} and {@code lamps.plan_lamps} then classify each package (Plan 4, Task 11: which light is
   * the first of each class). Tagged slow: it exports every light.
   */
  @Test
  @Tag("slow")
  @Tag("AC-11-4")
  void AC_11_4_exportsEachCatalogLightForClassification() throws Exception {
    Path probe = WinTestKit.OUT.resolve("lamp-probe");
    Files.createDirectories(probe);
    List<Map<String, Object>> index = new ArrayList<Map<String, Object>>();
    for (Map.Entry<Integer, String> light : catalogLights().entrySet()) {
      HomeLight lamp = catalogLamp(light.getValue());
      CalibrationCase alone = CalibrationScenes.lampHome("probe-" + light.getKey(), lamp, light.getValue(), "probe",
          "floor");
      Path folder = probe.resolve(Integer.toString(light.getKey()));
      WinTestKit.deleteQuietly(folder);
      WinTestKit.export(alone.home(), folder, WIDTH, HEIGHT, "standard");
      assertEquals(new ArrayList<String>(), PackageCheck.problems(folder), light.getValue());
      JsonNode render = PackageCheck.readJson(folder);
      Map<String, Object> row = new TreeMap<String, Object>();
      row.put("n", light.getKey());
      row.put("id", light.getValue());
      row.put("name", lamp.getName());
      row.put("sources", lamp.getLightSources().length);
      row.put("materials", lamp.getLightSourceMaterialNames().length);
      row.put("power", lamp.getPower());
      row.put("elevation_cm", lamp.getElevation());
      row.put("size_cm", new float[] {lamp.getWidth(), lamp.getDepth(), lamp.getHeight()});
      row.put("point", render.path("lights").path("point").size());
      row.put("mesh", render.path("lights").path("mesh").size());
      row.put("triangles", CalibrationScenes.lampTriangles(folder, render, lamp.getId()));
      index.add(row);
    }
    Files.write(probe.resolve("index.json"), new ObjectMapper().writerWithDefaultPrettyPrinter()
        .writeValueAsBytes(index));

    // The lamps the homes take from the catalog exist, export a point source and carry triangles (a lamp with no body
    // has nothing to glow): if SH3D's catalog changes, this says which home to look at again.
    for (String chosen : new String[] {CalibrationScenes.LAMP_GLASS_OPAQUE, CalibrationScenes.LAMP_SHADE}) {
      Map<String, Object> row = null;
      for (Map<String, Object> candidate : index) {
        row = chosen.equals(candidate.get("id")) ? candidate : row;
      }
      assertNotNull(row, "the probe found the catalog light " + chosen);
      assertTrue((Integer) row.get("point") > 0, chosen + " exports a point source: " + row);
      assertTrue((Integer) row.get("triangles") > 0, chosen + "'s object carries triangles: " + row);
    }
  }

  @Test
  @Tag("AC-11-3")
  @Tag("AC-19-1")
  void AC_11_3_AC_19_1_everyCalibrationHomeHasItsLightsAndItsPatchesInView() throws IOException {
    List<CalibrationCase> cases = CalibrationScenes.build(GOLDEN);
    List<String> ids = new ArrayList<String>();
    for (CalibrationCase calibration : cases) {
      ids.add(calibration.id());
    }
    assertEquals(20, cases.size(), "9 point, 3 mesh, 3 ceiling, the mixed home and 4 lamp homes: " + ids);
    assertEquals(20, new HashSet<String>(ids).size(), "unique ids: " + ids);
    assertTrue(ids.contains("calib-point-0.25-white") && ids.contains("calib-point-1-warm")
        && ids.contains("calib-mesh-0.5") && ids.contains("calib-ceiling-36") && ids.contains("calib-mixed"), "" + ids);

    for (CalibrationCase calibration : cases) {
      Home home = calibration.home();
      String id = calibration.id();
      Camera camera = home.getCamera();
      assertTrue(camera instanceof ObserverCamera, id + ": the virtual visitor's view");
      assertArrayEquals(new float[] {50, 50, 170}, new float[] {camera.getX(), camera.getY(), camera.getZ()}, id);

      Map<String, Object> json = CalibrationScenes.patchesJson(calibration, camera, WIDTH, HEIGHT);  // throws if out
      assertEquals(calibration.patches().size(), ((List<?>) json.get("patches")).size(), id);
      assertTrue(calibration.patches().containsKey("wall"), id + ": a wall patch");

      int lamps = 0;
      for (HomePieceOfFurniture piece : home.getFurniture()) {
        lamps += piece instanceof HomeLight ? 1 : 0;
      }
      boolean ceiling = id.startsWith("calib-ceiling-");
      assertEquals(ceiling, home.getEnvironment().getCeillingLightColor() > 0, id + ": ceiling light");
      assertEquals(ceiling ? 0 : id.equals("calib-mixed") ? 2 : 1, lamps, id + ": lamps");
      assertEquals(calibration.lights().size(), Math.max(lamps, 1), id + ": lights listed");
      if (ceiling) {
        Room room = home.getRooms().get(0);
        assertEquals(Double.parseDouble(id.substring("calib-ceiling-".length())), room.getArea() / 10000, 1e-9, id);
      }
    }
  }

  /** What a lamp home is made of, by id: its lamp, the lamp's class and the patches besides the wall's. */
  private static final class Expected {
    final String lampId;
    final String lampClass;
    final List<String> surfaces;

    Expected(String lampId, String lampClass, String... surfaces) {
      this.lampId = lampId;
      this.lampClass = lampClass;
      this.surfaces = Arrays.asList(surfaces);
    }
  }

  @Test
  @Tag("AC-11-4")
  @Tag("TH-50")
  void AC_11_4_theLampHomesHoldOneLampOfEachClassWithLitPatches(@TempDir Path dir) throws Exception {
    Map<String, Expected> expected = new LinkedHashMap<String, Expected>();
    expected.put("calib-lamp-glass", new Expected(CalibrationScenes.ALPS_PREFIX + CalibrationScenes.ALPS_GLASS_LAMP,
        CalibrationScenes.CLASS_INSIDE_GLASS, "floor"));
    expected.put("calib-lamp-glass-opaque", new Expected(CalibrationScenes.LAMP_GLASS_OPAQUE,
        CalibrationScenes.CLASS_GLASS_PLUS_OPAQUE, "ceiling"));
    expected.put("calib-lamp-shade", new Expected(CalibrationScenes.LAMP_SHADE, CalibrationScenes.CLASS_OPEN_SHADE,
        "ceiling"));
    expected.put("calib-lamp-bare", new Expected(CalibrationScenes.ALPS_PREFIX + CalibrationScenes.ALPS_BARE_LAMP,
        CalibrationScenes.CLASS_BARE, "ceiling"));

    Map<String, CalibrationCase> homes = new LinkedHashMap<String, CalibrationCase>();
    for (CalibrationCase calibration : CalibrationScenes.build(GOLDEN)) {
      if (calibration.id().startsWith(CalibrationScenes.LAMP_HOME_PREFIX)) {
        homes.put(calibration.id(), calibration);
      }
    }
    assertEquals(new ArrayList<String>(expected.keySet()), new ArrayList<String>(homes.keySet()),
        "the four lamp homes, in order, after the others");

    double centre = CalibrationScenes.ROOM_SIDE_CM / 2.0;
    for (Map.Entry<String, CalibrationCase> entry : homes.entrySet()) {
      String id = entry.getKey();
      CalibrationCase calibration = entry.getValue();
      Expected want = expected.get(id);

      // One lamp, alone, at the room's centre, at the elevation it was made with
      Home home = calibration.home();
      assertEquals(1, home.getFurniture().size(), id + ": one piece of furniture");
      assertTrue(home.getFurniture().get(0) instanceof HomeLight, id + ": a lamp");
      HomeLight lamp = (HomeLight) home.getFurniture().get(0);
      assertEquals(centre, lamp.getX(), 1e-3, id + ": at the room's centre");
      assertEquals(centre, lamp.getY(), 1e-3, id + ": at the room's centre");
      if (want.lampId.startsWith(CalibrationScenes.ALPS_PREFIX)) {
        assertTrue(lamp.getElevation() > 0, id + ": the elevation it has in Alps Hotel, not the floor");
      } else {
        assertEquals(catalogLamp(want.lampId).getElevation(), lamp.getElevation(), 1e-6, id + ": default elevation");
        assertEquals(want.lampId, lamp.getCatalogId(), id + ": the catalog's lamp");
      }
      assertEquals(0, lamp.getLightSourceMaterialNames().length, id + ": point sources, not a mesh light");

      // Its lights() entry, which patches.json carries to tools/compare.py
      assertEquals(1, calibration.lights().size(), id);
      Map<String, Object> light = calibration.lights().get(0);
      assertEquals("lamp", light.get("kind"), id);
      assertEquals(want.lampId, light.get("catalogId"), id);
      assertEquals(want.lampClass, light.get("class"), id);
      assertEquals(lamp.getLightSources().length, ((List<?>) light.get("colours")).size(), id + ": a colour per source");
      assertTrue(!light.containsKey("type"), id + ": no calibration 'type': the lamp homes are no point or mesh home");

      // Two patches, the lamp lights directly in both renders, inside the image, the wall's among them
      List<String> patches = new ArrayList<String>(calibration.patches().keySet());
      List<String> wantPatches = new ArrayList<String>(want.surfaces);
      wantPatches.add("wall");
      assertEquals(wantPatches, patches, id + ": its patches");
      assertEquals(2, patches.size(), id + ": two patches");
      if (patches.contains("floor")) {
        assertTrue(lamp.getElevation() > 0, id + ": a lamp standing on the floor hides the patch under it");
      }
      if (patches.contains("ceiling")) {
        assertTrue(lamp.getElevation() + lamp.getHeight() < CalibrationScenes.HEIGHT_CM,
            id + ": a lamp reaching the ceiling hides the patch above it");
      }
      Map<String, Object> json = CalibrationScenes.patchesJson(calibration, home.getCamera(), WIDTH, HEIGHT);
      for (Object patch : (List<?>) json.get("patches")) {
        assertEquals(Boolean.TRUE, ((Map<?, ?>) patch).get("lamp"), id + ": a lamp patch, kept apart by tools/compare.py");
      }
      assertEquals(centre, calibration.patches().get("wall")[0], 1e-9, id + ": the far wall, half way along");
      assertEquals(CalibrationScenes.WALL_PATCH_ELEVATION_CM, calibration.patches().get("wall")[2], 1e-9, id);

      // The package: one point source per source of the lamp, watts and colour as SH3D has them, a body
      Path folder = WinTestKit.OUT.resolve("lamp-homes").resolve(id);
      WinTestKit.deleteQuietly(folder);
      WinTestKit.export(home, folder, WIDTH, HEIGHT, "standard");
      assertEquals(new ArrayList<String>(), PackageCheck.problems(folder), id);
      JsonNode render = PackageCheck.readJson(folder);
      ComparisonWinTest.assertCalibrationLights(calibration, folder, render);
      assertEquals(lamp.getLightSources().length, render.path("lights").path("point").size(), id + ": a source each");
      assertEquals(0, render.path("lights").path("mesh").size() + render.path("lights").path("ceiling").size(), id);
    }

    // The home file is written once, and again only when the recipe changes; the copied lamp survives the round trip
    CalibrationCase bare = homes.get("calib-lamp-bare");
    Path file = CalibrationScenes.save(bare, dir);
    FileTime written = Files.getLastModifiedTime(file);
    assertEquals(file, CalibrationScenes.save(bare, dir));
    assertEquals(written, Files.getLastModifiedTime(file), "the same recipe: not written again");
    Files.write(dir.resolve(bare.id() + ".recipe"), "another recipe".getBytes(StandardCharsets.UTF_8));
    CalibrationScenes.save(bare, dir);
    assertEquals(bare.recipe(), new String(Files.readAllBytes(dir.resolve(bare.id() + ".recipe")),
        StandardCharsets.UTF_8), "a changed recipe: written again");
    Home read = new HomeFileRecorder(0, false, null, false, true).readHome(file.toString());
    assertEquals(1, read.getFurniture().size());
    HomeLight candle = (HomeLight) read.getFurniture().get(0);
    assertEquals(3, candle.getLightSources().length, "the candlestick keeps its three sources");
    try (InputStream model = candle.getModel().openStream()) {
      assertTrue(model.read() >= 0, "the lamp's model was copied into the new home's file");
    }
  }

  @Test
  void theLookedAtPointProjectsToTheImageCentre() {
    ObserverCamera camera = new ObserverCamera(50, 50, 170, CalibrationScenes.YAW, 0.4f,
        CalibrationScenes.FIELD_OF_VIEW);
    double[] ahead = {50 - Math.sin(camera.getYaw()) * Math.cos(0.4) * 300, 50 + Math.cos(camera.getYaw())
        * Math.cos(0.4) * 300, 170 - Math.sin(0.4) * 300};
    assertArrayEquals(new double[] {WIDTH / 2.0, HEIGHT / 2.0}, CalibrationScenes.project(camera, ahead, WIDTH, HEIGHT),
        PIXEL_TOLERANCE);
    // The far corner's floor point, seen at 45 degrees and pitched down: centred, below the middle
    double[] corner = CalibrationScenes.project(camera, new double[] {400, 400, 0}, WIDTH, HEIGHT);
    assertEquals(WIDTH / 2.0, corner[0], PIXEL_TOLERANCE);
    // The room's right-hand corner (0, 400) lands right of the centre, (400, 0) left of it
    assertTrue(CalibrationScenes.project(camera, new double[] {0, 400, 170}, WIDTH, HEIGHT)[0] > WIDTH / 2.0);
    assertTrue(CalibrationScenes.project(camera, new double[] {400, 0, 170}, WIDTH, HEIGHT)[0] < WIDTH / 2.0);
  }

  @Test
  void aHomeIsWrittenAgainOnlyWhenItsRecipeChanges(@TempDir Path dir) throws Exception {
    CalibrationCase calibration = CalibrationScenes.build(GOLDEN).get(0);
    Path file = CalibrationScenes.save(calibration, dir);
    FileTime written = Files.getLastModifiedTime(file);
    String sha256 = PackageCheck.sha256(file);

    assertEquals(file, CalibrationScenes.save(calibration, dir));
    assertEquals(written, Files.getLastModifiedTime(file), "the same recipe: not written again");
    assertEquals(sha256, PackageCheck.sha256(file));

    Files.write(dir.resolve(calibration.id() + ".recipe"), "another recipe".getBytes(StandardCharsets.UTF_8));
    CalibrationScenes.save(calibration, dir);
    assertEquals(calibration.recipe(), new String(Files.readAllBytes(dir.resolve(calibration.id() + ".recipe")),
        StandardCharsets.UTF_8), "a changed recipe: written again");
    Home read = new HomeFileRecorder(0, false, null, false, true).readHome(file.toString());
    assertEquals(4, read.getWalls().size());
    assertEquals(1, read.getFurniture().size());
    assertEquals(0.25f, ((HomeLight) read.getFurniture().get(0)).getPower(), 1e-6);
  }
}
