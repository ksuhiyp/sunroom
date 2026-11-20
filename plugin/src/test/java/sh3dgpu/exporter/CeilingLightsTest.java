// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.Level;
import com.eteks.sweethome3d.model.Room;
import com.eteks.sweethome3d.model.Wall;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.File;
import java.io.IOException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

/**
 * The ceiling-light option (T3, AC-19-1; docs/scene-contract.md section 8): one sphere light per room with a visible
 * ceiling on a visible level, SunFlow's own (vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/
 * PhotoRenderer.java:313-356): 20 cm in radius, at the room's centre, 25 cm under the ceiling height computed there.
 * Plain model objects (rooms, levels and walls of a {@link Home}), no Java 3D. Areas and heights below are worked out
 * by hand, in centimetres on SH3D's plan, then converted to the contract frame C (metres, {@code Y = -plan y}). The
 * radius and the distance under the ceiling are read from config/tunables.json.
 */
class CeilingLightsTest {
  private static final double TIGHT = 1e-9;
  /** Float coordinates of the room points: an area in m^2 is good to about this much (the power follows its root). */
  private static final double AREA_TOLERANCE_M2 = 1e-5;
  private static final double CM2_PER_M2 = 10_000;
  private static final ObjectMapper JSON = new ObjectMapper();

  // ---- helpers ----

  private static Room room(float[]... points) {
    return new Room(points);
  }

  /** A rectangle room on the plan, from (x0, y0) to (x1, y1) cm. */
  private static Room rectangle(float x0, float y0, float x1, float y1) {
    return room(new float[] {x0, y0}, new float[] {x1, y0}, new float[] {x1, y1}, new float[] {x0, y1});
  }

  /** Adds rooms to the home; a room added while a level is selected lands on it, so it is set afterwards. */
  private static void add(Home home, Level level, Room... rooms) {
    for (Room room : rooms) {
      home.addRoom(room);
      room.setLevel(level);
    }
  }

  private static List<CeilingSphere> spheres(Home home) {
    return CeilingLights.spheres(home, home.getRooms(), home.getEnvironment().getCeillingLightColor());
  }

  private static JsonNode tunables() throws IOException {
    return JSON.readTree(new File(System.getProperty("sunroom.configDir"), "tunables.json"));
  }

  /** {@code ceilingLight.belowCeiling_m} of config/tunables.json, in metres. */
  private static double below() throws IOException {
    return tunables().get("ceilingLight").get("belowCeiling_m").asDouble();
  }

  /** {@code ceilingLight.radius_m} of config/tunables.json, in metres. */
  private static double radius() throws IOException {
    return tunables().get("ceilingLight").get("radius_m").asDouble();
  }

  /** What the power of a sphere is for a room of {@code area_m2}: {@code kCeilingFactor * kPoint_W * sqrt(area)}. */
  private static double powerFromConfig(double area_m2) throws IOException {
    JsonNode units = tunables().get("lightUnits");
    return units.get("kCeilingFactor").asDouble() * units.get("kPoint_W").asDouble() * Math.sqrt(area_m2);
  }

  /** The sphere's height in C: the ceiling's, in metres, less the distance the config gives. */
  private static void assertAt(CeilingSphere sphere, double xCm, double yCm, double ceiling_m) throws IOException {
    assertEquals(3, sphere.position().length);
    assertEquals(xCm / 100, sphere.position()[0], 1e-6, "X of C is the plan's x");
    assertEquals(-yCm / 100, sphere.position()[1], 1e-6, "Y of C is minus the plan's y");
    assertEquals(ceiling_m - below(), sphere.position()[2], 1e-6, "Z of C is the ceiling less the config's distance");
  }

  private static double[] toDouble(float[] values) {
    double[] converted = new double[values.length];
    for (int i = 0; i < values.length; i++) {
      converted[i] = values[i];
    }
    return converted;
  }

  // ---- which rooms ----

  @Test
  @Tag("AC-19-1")
  void AC_19_1_oneSpherePerRoomWithAVisibleCeiling() throws IOException {
    Home home = new Home();   // ceiling light colour 0xD0D0D0, light colour 0xD0D0D0, wall height 250 cm
    Room living = rectangle(0, 0, 400, 400);
    Room kitchen = rectangle(400, 0, 700, 300);
    Room terrace = rectangle(0, 400, 400, 600);
    terrace.setCeilingVisible(false);
    add(home, null, living, kitchen, terrace);

    List<CeilingSphere> spheres = spheres(home);

    assertEquals(2, spheres.size(), "one per room with a ceiling; the terrace has none");
    assertEquals(living.getId(), spheres.get(0).roomId());
    assertEquals(kitchen.getId(), spheres.get(1).roomId());
    assertAt(spheres.get(0), 200, 200, 2.5);
    assertAt(spheres.get(1), 550, 150, 2.5);
    assertEquals(powerFromConfig(16), spheres.get(0).power_W(), 1e-6, "K_CEILING * sqrt(area)");
    assertEquals(powerFromConfig(9), spheres.get(1).power_W(), 1e-6);
    assertArrayEquals(toDouble(LightUnits.ceilingColor(0xD0D0D0, 0xD0D0D0)), toDouble(spheres.get(0).color()), 0);
    assertArrayEquals(new double[] {1, 1, 1}, toDouble(spheres.get(0).color()), 1e-6,
        "white at SH3D's default colours (contract section 8)");
  }

  @Test
  @Tag("AC-19-1")
  void theColourIsTheHomesCeilingLightColourUnderItsLightColour() {
    Home home = new Home();
    home.getEnvironment().setCeillingLightColor(0xFFE0C0);
    home.getEnvironment().setLightColor(0xC0D0FF);
    add(home, null, rectangle(0, 0, 300, 300));

    assertArrayEquals(toDouble(LightUnits.ceilingColor(0xFFE0C0, 0xC0D0FF)), toDouble(spheres(home).get(0).color()), 0);
  }

  @Test
  @Tag("AC-19-1")
  void noLightWhenTheBoxIsOff() {
    Home home = new Home();
    home.getEnvironment().setCeillingLightColor(0);
    add(home, null, rectangle(0, 0, 400, 400));

    assertEquals(0, spheres(home).size(), "SH3D's ceiling light option is off (PR:302-303)");
    assertEquals(0, CeilingLights.spheres(home, home.getRooms(), 0).size());
    assertEquals(0, CeilingLights.spheres(home, home.getRooms(), -1).size(), "not above 0");
  }

  @Test
  @Tag("AC-19-1")
  void theHomeIsNeverWritten() {
    Home home = new Home();
    home.getEnvironment().setCeillingLightColor(0);
    home.getEnvironment().setLightColor(0xC0D0FF);
    Room first = rectangle(0, 0, 400, 400);
    Room second = rectangle(400, 0, 700, 300);
    Room noCeiling = rectangle(0, 400, 400, 600);
    noCeiling.setCeilingVisible(false);
    add(home, null, first, second, noCeiling);
    boolean modified = home.isModified();

    int color = CeilingLights.colorWithTheOptionOn(home.getEnvironment().getCeillingLightColor());
    List<CeilingSphere> spheres = CeilingLights.spheres(home, home.getRooms(), color);

    assertEquals(0xD0D0D0, color, "what SH3D's photo panel sets when its box is ticked (PhotoPanel:449)");
    assertEquals(2, spheres.size(), "one sphere per room with a visible ceiling");
    assertEquals(first.getId(), spheres.get(0).roomId());
    assertEquals(second.getId(), spheres.get(1).roomId());
    for (CeilingSphere sphere : spheres) {
      assertArrayEquals(toDouble(LightUnits.ceilingColor(0xD0D0D0, 0xC0D0FF)), toDouble(sphere.color()), 0,
          "SH3D's default ceiling light colour under the home's light colour");
    }
    assertEquals(0, home.getEnvironment().getCeillingLightColor(), "the home still reads 0");
    assertEquals(0xC0D0FF, home.getEnvironment().getLightColor());
    assertEquals(modified, home.isModified());
    assertEquals(3, home.getRooms().size(), "the rooms are the home's, none added or removed");
    assertFalse(noCeiling.isCeilingVisible(), "no room changed");
    assertTrue(first.isCeilingVisible() && second.isCeilingVisible(), "no room changed");
    assertEquals(0, home.getWalls().size());
  }

  @Test
  void theOptionKeepsTheHomesOwnColourWhenItHasOne() {
    assertEquals(0xFFE0C0, CeilingLights.colorWithTheOptionOn(0xFFE0C0));
    assertEquals(CeilingLights.DEFAULT_COLOR, CeilingLights.colorWithTheOptionOn(0));
    assertEquals(CeilingLights.DEFAULT_COLOR, CeilingLights.colorWithTheOptionOn(0xFF000000),
        "not above 0, as PR:303 reads it");
  }

  @Test
  @Tag("AC-19-1")
  void aRoomOnAHiddenLevelOrWithoutCeilingGetsNone() {
    Home home = new Home();
    Level shown = new Level("shown", 0, 12, 250);
    Level hidden = new Level("hidden", 0, 12, 250);
    Level notViewable = new Level("not viewable", 0, 12, 250);
    for (Level level : new Level[] {shown, hidden, notViewable}) {
      home.addLevel(level);
    }
    hidden.setVisible(false);
    notViewable.setViewable(false);
    Room lit = rectangle(0, 0, 400, 400);
    Room noCeiling = rectangle(400, 0, 800, 400);
    noCeiling.setCeilingVisible(false);
    add(home, shown, lit, noCeiling);
    add(home, hidden, rectangle(0, 400, 400, 800));
    add(home, notViewable, rectangle(400, 400, 800, 800));

    List<CeilingSphere> spheres = spheres(home);

    assertEquals(1, spheres.size(), "only the room with a ceiling on the level that is viewable and visible");
    assertEquals(lit.getId(), spheres.get(0).roomId());
  }

  @Test
  void onlyTheRoomsPassedAreLit() {
    Home home = new Home();
    Room first = rectangle(0, 0, 400, 400);
    Room second = rectangle(400, 0, 800, 400);
    add(home, null, first, second);

    List<CeilingSphere> spheres = CeilingLights.spheres(home, Arrays.asList(second), CeilingLights.DEFAULT_COLOR);

    assertEquals(1, spheres.size());
    assertEquals(second.getId(), spheres.get(0).roomId());
  }

  // ---- where, and how big ----

  @Test
  @Tag("AC-19-1")
  void AC_19_1_theSphereSitsAtSunflowsPlace() throws IOException {
    Home home = new Home();   // wall height 250 cm
    add(home, null, rectangle(0, 0, 400, 400));

    CeilingSphere sphere = spheres(home).get(0);

    assertAt(sphere, 200, 200, 2.5);   // the centre of a 4 x 4 m room, 25 cm under the 2.5 m ceiling
    assertEquals(radius(), sphere.radius_m(), TIGHT, "ceilingLight.radius_m");
    assertEquals(2.0, sphere.position()[0], 1e-6);
    assertEquals(-2.0, sphere.position()[1], 1e-6);
    assertEquals(2.25, sphere.position()[2], 1e-6, "2.50 m - 0.25 m, as PR:354 (roomHeight - 25 cm)");
  }

  @Test
  @Tag("AC-19-1")
  void theConfigHoldsSunflowsRadiusAndDistance() throws IOException {
    assertEquals(0.20, radius(), 0, "PR:355: radius 20 cm");
    assertEquals(0.25, below(), 0, "PR:354: 25 cm under the ceiling height");
  }

  @Test
  @Tag("AC-19-1")
  void AC_19_1_anLShapedRoomTakesSunflowsCentre() throws IOException {
    // Review Focus 3. An L with 2 m arms: its bounding box is 9 x 9 m, so SunFlow's centre (Room.getXCenter,
    // getYCenter: the middle of the points' bounds) is (450, 450), in the notch, where the room has no floor. The sphere
    // goes there all the same, at the ceiling height PR works out there: the home has one wall, 3 m high, near it.
    Home home = new Home();
    Room l = room(new float[] {0, 0}, new float[] {900, 0}, new float[] {900, 200}, new float[] {200, 200},
        new float[] {200, 900}, new float[] {0, 900});
    add(home, null, l);
    Wall wall = new Wall(440, 440, 460, 440, 10, 300);
    home.addWall(wall);

    List<CeilingSphere> spheres = spheres(home);

    assertEquals(1, spheres.size(), "one sphere, whatever the outline");
    assertFalse(l.containsPoint(450, 450, 0), "the centre is outside the floor");
    assertAt(spheres.get(0), 450, 450, 3.0);   // the wall's height, as PR:319-345
    assertEquals(l.getXCenter(), spheres.get(0).position()[0] * 100, 1e-4);
    assertEquals(l.getYCenter(), -spheres.get(0).position()[1] * 100, 1e-4);
    assertEquals(powerFromConfig(32), spheres.get(0).power_W(), 1e-6, "the L's 32 m^2: 9 x 2 + 2 x 7");
  }

  @Test
  @Tag("AC-19-1")
  void theSphereSits25cmUnderTheCeilingOfItsLevel() throws IOException {
    Home home = new Home();
    Level ground = new Level("ground", 0, 12, 250);
    Level upstairs = new Level("upstairs", 262, 12, 300);
    home.addLevel(ground);
    home.addLevel(upstairs);
    Room downstairs = rectangle(0, 0, 400, 400);
    Room attic = rectangle(0, 0, 400, 400);
    Room loft = rectangle(1000, 0, 1200, 400);
    add(home, ground, downstairs);
    add(home, upstairs, attic, loft);
    // On the last level the height is the wall point's closest to the room's centre (PR:319-345): a trapezoidal wall,
    // 280 cm at its start (1000, 0) and 320 cm at its end (1400, 0). The loft's centre (1100, 200) is closer to the
    // start, the last room's (1325, 200) to the end.
    Wall wall = new Wall(1000, 0, 1400, 0, 10, 280);
    wall.setHeightAtEnd(320f);
    home.addWall(wall);
    wall.setLevel(upstairs);
    Room nearTheEnd = rectangle(1250, 0, 1400, 400);
    add(home, upstairs, nearTheEnd);

    List<CeilingSphere> spheres = spheres(home);

    assertEquals(4, spheres.size());
    assertAt(spheres.get(0), 200, 200, 2.5);   // a level below the last: its elevation + its height, 0 + 250
    // The attic is on the last level too: the wall's start is its closest wall point as well, 262 + 280
    assertAt(spheres.get(1), 200, 200, (262 + 280) / 100.0);
    assertAt(spheres.get(2), 1100, 200, (262 + 280) / 100.0);
    assertAt(spheres.get(3), 1325, 200, (262 + 320) / 100.0);
  }

  @Test
  @Tag("AC-19-1")
  void aRoomOfTheLastLevelWithoutWallsTakesItsLevelsHeight() throws IOException {
    Home home = new Home(999);   // the home's wall height is for a home without levels
    Level ground = new Level("ground", 0, 12, 250);
    Level upstairs = new Level("upstairs", 262, 12, 300);
    home.addLevel(ground);
    home.addLevel(upstairs);
    add(home, upstairs, rectangle(0, 0, 400, 400));

    assertAt(spheres(home).get(0), 200, 200, (262 + 300) / 100.0);
  }

  @Test
  @Tag("AC-19-1")
  void aRoomOfAHomeWithoutLevelsTakesTheHomesWallHeight() throws IOException {
    Home home = new Home(270);
    add(home, null, rectangle(0, 0, 400, 400));

    assertAt(spheres(home).get(0), 200, 200, 2.7);
  }

  // ---- the power: K_CEILING * sqrt(area) ----

  @Test
  @Tag("AC-19-1")
  void AC_19_1_powerIsKCeilingTimesRootArea() throws IOException {
    Home home = new Home();
    add(home, null, rectangle(0, 0, 300, 300), rectangle(1000, 0, 1600, 600));

    List<CeilingSphere> spheres = spheres(home);

    assertEquals(powerFromConfig(9), spheres.get(0).power_W(), 1e-6, "3 x 3 m");
    assertEquals(powerFromConfig(36), spheres.get(1).power_W(), 1e-6, "6 x 6 m");
    assertEquals(LightUnits.ceilingPower_W(9), spheres.get(0).power_W(), TIGHT, "LightUnits does it, in one place");
    assertEquals(2, spheres.get(1).power_W() / spheres.get(0).power_W(), 1e-9, "twice the side, root: twice the watts");
  }

  @Test
  @Tag("AC-19-1")
  void aSelfCrossingOutlineIsOneSphereOfItsRegionsArea() {
    Home home = new Home();
    // A bow tie: the outline crosses itself at (200, 200); a triangle of 4 m^2 on its left, one on its right
    Room bowTie = room(new float[] {0, 0}, new float[] {400, 400}, new float[] {400, 0}, new float[] {0, 400});
    add(home, null, bowTie);

    List<CeilingSphere> spheres = spheres(home);

    assertEquals(1, spheres.size(), "one per room, whatever its outline (SunFlow's rule)");
    assertEquals(LightUnits.ceilingPower_W(8), spheres.get(0).power_W(), 1e-6, "its two triangles, 8 m^2");
    assertEquals(bowTie.getArea() / CM2_PER_M2, 8, AREA_TOLERANCE_M2, "as Room.getArea() has it");
  }

  @Test
  @Tag("AC-19-1")
  void whereAnOutlineCrossesOverItselfTheAreaIsNotDoubled() {
    // A pentagram drawn with SH3D's room tool: its outline goes over the central pentagon twice. Room.getArea() counts
    // that pentagon twice (Room.java:700-702: a singular area takes the outline's signed area); the sphere's power
    // takes the star's area, covered once, as the exporter has done since Plan 2.
    double radius = 300;
    float[][] points = new float[5][];
    for (int i = 0; i < 5; i++) {
      double angle = Math.toRadians(90 + 144 * i);
      points[i] = new float[] {(float) (500 + radius * Math.cos(angle)), (float) (500 - radius * Math.sin(angle))};
    }
    Home home = new Home();
    Room star = room(points);
    add(home, null, star);
    double inner = radius * Math.cos(Math.toRadians(72)) / Math.cos(Math.toRadians(36));
    double starArea = 5 * radius * inner * Math.sin(Math.toRadians(36)) / CM2_PER_M2;
    double pentagonArea = 2.5 * inner * inner * Math.sin(Math.toRadians(72)) / CM2_PER_M2;

    List<CeilingSphere> spheres = spheres(home);

    assertEquals(1, spheres.size());
    assertEquals(starArea + pentagonArea, star.getArea() / CM2_PER_M2, 1e-4, "SH3D's own area counts it twice");
    assertEquals(LightUnits.ceilingPower_W(starArea), spheres.get(0).power_W(), 1e-4, "the star, its centre once");
  }

  @Test
  @Tag("AC-19-1")
  void aRoomAroundAHoleTakesTheFloorsArea() {
    // An outline that runs into the room and around a 4 x 4 m hole and back out: the floor has the hole (the area
    // SH3D's 3D view draws), 100 - 16 m^2.
    Home home = new Home();
    Room ring = room(new float[] {0, 0}, new float[] {1000, 0}, new float[] {1000, 1000}, new float[] {0, 1000},
        new float[] {0, 500}, new float[] {300, 500}, new float[] {300, 700}, new float[] {700, 700},
        new float[] {700, 300}, new float[] {300, 300}, new float[] {300, 500}, new float[] {0, 500});
    add(home, null, ring);

    List<CeilingSphere> spheres = spheres(home);

    assertEquals(1, spheres.size());
    assertEquals(ring.getArea() / CM2_PER_M2, 84, AREA_TOLERANCE_M2, "the room's floor area");
    assertEquals(LightUnits.ceilingPower_W(84), spheres.get(0).power_W(), 1e-6);
  }

  @Test
  void aRoomWithoutAreaGetsNone() {
    Home home = new Home();
    add(home, null, room(new float[] {0, 0}, new float[] {400, 0}, new float[] {800, 0}));

    assertEquals(new ArrayList<CeilingSphere>(), spheres(home), "three points on a line: no floor, no light");
  }
}
