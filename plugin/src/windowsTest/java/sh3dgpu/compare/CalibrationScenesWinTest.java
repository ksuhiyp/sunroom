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
import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.attribute.FileTime;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import sh3dgpu.compare.CalibrationScenes.CalibrationCase;
import sh3dgpu.exporter.PackageCheck;

/**
 * The calibration homes of contract §8 ({@link CalibrationScenes}): the lamps the rule names, every home's lights, its
 * patches in view, and a home written again only when its recipe changes. Needs SH3D's catalog (lib/Furniture.jar),
 * so it runs on Windows ({@code tools/windows_test.sh --select CalibrationScenesWinTest}); it renders nothing.
 */
class CalibrationScenesWinTest {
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

  @Test
  @Tag("AC-11-3")
  @Tag("AC-19-1")
  void AC_11_3_AC_19_1_everyCalibrationHomeHasItsLightsAndItsPatchesInView() {
    List<CalibrationCase> cases = CalibrationScenes.build();
    List<String> ids = new ArrayList<String>();
    for (CalibrationCase calibration : cases) {
      ids.add(calibration.id());
    }
    assertEquals(16, cases.size(), "9 point, 3 mesh, 3 ceiling and the mixed home: " + ids);
    assertEquals(16, new HashSet<String>(ids).size(), "unique ids: " + ids);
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
    CalibrationCase calibration = CalibrationScenes.build().get(0);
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
