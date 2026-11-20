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
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

/**
 * The ceiling-light option (T3, AC-19-1; docs/scene-contract.md section 8): one soft area light per closed outline of
 * each room with a visible ceiling on a visible level, 1 cm under its ceiling, facing down. Plain model objects (rooms,
 * levels and walls of a {@link Home}), no Java 3D. Areas and heights below are worked out by hand, in centimetres on
 * SH3D's plan, then converted to the contract frame C (metres, {@code Y = -plan y}).
 */
class CeilingLightsTest {
  private static final double TIGHT = 1e-9;
  /** Float coordinates of the room points: an area in m^2 is good to about this much. */
  private static final double AREA_TOLERANCE_M2 = 1e-5;
  private static final double CM2_PER_M2 = 10_000;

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

  private static List<AreaLight> lights(Home home) {
    return CeilingLights.areaLights(home, home.getRooms());
  }

  /** The signed area of a polygon in C seen from above (+Z): positive counter-clockwise, m^2. */
  private static double signedAreaSeenFromAbove(double[][] polygon) {
    double twice = 0;
    for (int i = 0; i < polygon.length; i++) {
      double[] a = polygon[i];
      double[] b = polygon[(i + 1) % polygon.length];
      twice += a[0] * b[1] - b[0] * a[1];
    }
    return twice / 2;
  }

  /** Every point at height z (m), and the outline counter-clockwise seen from below (the emitting side); its area. */
  private static double checkedArea(AreaLight light, double z) {
    for (double[] point : light.polygon()) {
      assertEquals(3, point.length);
      assertEquals(z, point[2], 1e-6, "every point 1 cm under the ceiling");
    }
    assertTrue(light.polygon().length >= 3, "a polygon has 3 points or more");
    double area = signedAreaSeenFromAbove(light.polygon());
    assertTrue(area < 0, "clockwise seen from above is counter-clockwise seen from below, facing down: " + area);
    double[] first = light.polygon()[0];
    double[] last = light.polygon()[light.polygon().length - 1];
    assertFalse(first[0] == last[0] && first[1] == last[1], "the first point is not repeated");
    return -area;
  }

  private static double totalPower(List<AreaLight> lights) {
    double power = 0;
    for (AreaLight light : lights) {
      power += light.power_W();
    }
    return power;
  }

  /** Whether the plan point (x, y) cm lies inside the polygon in C (even-odd test on X, Y). */
  private static boolean contains(double[][] polygon, double xCm, double yCm) {
    double x = xCm / 100;
    double y = -yCm / 100;
    boolean inside = false;
    for (int i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
      double[] a = polygon[i];
      double[] b = polygon[j];
      if ((a[1] > y) != (b[1] > y) && x < (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) + a[0]) {
        inside = !inside;
      }
    }
    return inside;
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
  void AC_19_1_eachRoomWithAVisibleCeilingGetsOneLight() {
    Home home = new Home();   // ceiling light colour 0xD0D0D0, light colour 0xD0D0D0, wall height 250 cm
    Room living = rectangle(0, 0, 400, 400);
    Room kitchen = rectangle(400, 0, 700, 300);
    Room terrace = rectangle(0, 400, 400, 600);
    terrace.setCeilingVisible(false);
    add(home, null, living, kitchen, terrace);

    List<AreaLight> lights = lights(home);

    assertEquals(2, lights.size(), "one per room with a ceiling; the terrace has none");
    assertEquals(living.getId(), lights.get(0).roomId());
    assertEquals(kitchen.getId(), lights.get(1).roomId());
    assertEquals(16, checkedArea(lights.get(0), 2.49), AREA_TOLERANCE_M2, "4 x 4 m at 250 - 1 cm");
    assertEquals(9, checkedArea(lights.get(1), 2.49), AREA_TOLERANCE_M2);
    assertEquals(LightUnits.ceilingPower_W(16), lights.get(0).power_W(), TIGHT, "K_CEILING * sqrt(area)");
    assertEquals(LightUnits.ceilingPower_W(9), lights.get(1).power_W(), TIGHT);
    assertArrayEquals(toDouble(LightUnits.ceilingColor(0xD0D0D0, 0xD0D0D0)), toDouble(lights.get(0).color()), 0);
    assertArrayEquals(new double[] {1, 1, 1}, toDouble(lights.get(0).color()), 1e-6,
        "white at SH3D's default colours (contract section 8)");
    assertTrue(contains(lights.get(1).polygon(), 550, 150), "the kitchen's light is over the kitchen, in C");
    assertFalse(contains(lights.get(1).polygon(), 200, 200));
  }

  @Test
  @Tag("AC-19-1")
  void theColourIsTheHomesCeilingLightColourUnderItsLightColour() {
    Home home = new Home();
    home.getEnvironment().setCeillingLightColor(0xFFE0C0);
    home.getEnvironment().setLightColor(0xC0D0FF);
    add(home, null, rectangle(0, 0, 300, 300));

    assertArrayEquals(toDouble(LightUnits.ceilingColor(0xFFE0C0, 0xC0D0FF)), toDouble(lights(home).get(0).color()), 0);
  }

  @Test
  @Tag("AC-19-1")
  void noLightWhenTheHomeCeilingColourIsZero() {
    Home home = new Home();
    home.getEnvironment().setCeillingLightColor(0);
    add(home, null, rectangle(0, 0, 400, 400));

    assertEquals(0, lights(home).size(), "SH3D's ceiling light option is off (PR:302-303)");
  }

  @Test
  @Tag("AC-19-1")
  void AC_19_1_theBoxTickedOnAHomeWhoseColourIsZeroLightsItInSh3dsDefaultAndWritesNothing() {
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
    List<AreaLight> lights = CeilingLights.areaLights(home, home.getRooms(), color);

    assertEquals(0xD0D0D0, color, "what SH3D's photo panel sets when its box is ticked (PhotoPanel:449)");
    assertEquals(2, lights.size(), "one light per room with a visible ceiling");
    assertEquals(first.getId(), lights.get(0).roomId());
    assertEquals(second.getId(), lights.get(1).roomId());
    for (AreaLight light : lights) {
      assertArrayEquals(toDouble(LightUnits.ceilingColor(0xD0D0D0, 0xC0D0FF)), toDouble(light.color()), 0,
          "SH3D's default ceiling light colour under the home's light colour");
    }
    assertEquals(LightUnits.ceilingPower_W(16), lights.get(0).power_W(), TIGHT);
    assertEquals(0, home.getEnvironment().getCeillingLightColor(), "the home still reads 0");
    assertEquals(modified, home.isModified());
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

    List<AreaLight> lights = lights(home);

    assertEquals(1, lights.size(), "only the room with a ceiling on the level that is viewable and visible");
    assertEquals(lit.getId(), lights.get(0).roomId());
  }

  // ---- where ----

  @Test
  @Tag("AC-19-1")
  void theLightSits1cmUnderTheCeilingOfItsLevel() {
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

    List<AreaLight> lights = lights(home);

    assertEquals(4, lights.size());
    checkedArea(lights.get(0), 2.49);   // a level below the last: its elevation + its height, 0 + 250
    // The attic is on the last level too: the wall's start is its closest wall point as well, 262 + 280
    checkedArea(lights.get(1), (262 + 280 - 1) / 100.0);
    checkedArea(lights.get(2), (262 + 280 - 1) / 100.0);
    checkedArea(lights.get(3), (262 + 320 - 1) / 100.0);
  }

  @Test
  @Tag("AC-19-1")
  void aRoomOfTheLastLevelWithoutWallsTakesItsLevelsHeight() {
    Home home = new Home(999);   // the home's wall height is for a home without levels
    Level ground = new Level("ground", 0, 12, 250);
    Level upstairs = new Level("upstairs", 262, 12, 300);
    home.addLevel(ground);
    home.addLevel(upstairs);
    add(home, upstairs, rectangle(0, 0, 400, 400));

    checkedArea(lights(home).get(0), (262 + 300 - 1) / 100.0);
  }

  @Test
  @Tag("AC-19-1")
  void aRoomOfAHomeWithoutLevelsTakesTheHomesWallHeight() {
    Home home = new Home(270);
    add(home, null, rectangle(0, 0, 400, 400));

    checkedArea(lights(home).get(0), 2.69);
  }

  // ---- Review Focus 5: outlines ----

  @Test
  @Tag("AC-19-1")
  void anLShapedRoomGivesOnePolygonOfItsArea() {
    Home home = new Home();
    Room l = room(new float[] {0, 0}, new float[] {600, 0}, new float[] {600, 300}, new float[] {300, 300},
        new float[] {300, 600}, new float[] {0, 600});
    add(home, null, l);

    List<AreaLight> lights = lights(home);

    assertEquals(1, lights.size());
    double area = checkedArea(lights.get(0), 2.49);
    assertEquals(27, area, AREA_TOLERANCE_M2, "6 x 6 m less the 3 x 3 m notch");
    assertEquals(l.getArea() / CM2_PER_M2, area, AREA_TOLERANCE_M2, "the room's floor area");
    assertEquals(6, lights.get(0).polygon().length, "the L's six corners");
    assertEquals(LightUnits.ceilingPower_W(27), lights.get(0).power_W(), 1e-6);
    assertTrue(contains(lights.get(0).polygon(), 150, 450), "over the L's arm");
    assertFalse(contains(lights.get(0).polygon(), 450, 450), "not over the notch");
  }

  @Test
  @Tag("AC-19-1")
  void aSelfCrossingOutlineGivesSeveralPolygonsWhosePowersAddUp() {
    Home home = new Home();
    // A bow tie: the outline crosses itself at (200, 200); a triangle of 4 m^2 on its left, one on its right
    Room bowTie = room(new float[] {0, 0}, new float[] {400, 400}, new float[] {400, 0}, new float[] {0, 400});
    add(home, null, bowTie);

    List<AreaLight> lights = lights(home);

    assertEquals(2, lights.size(), "one polygon per closed outline");
    double area = 0;
    for (AreaLight light : lights) {
      assertEquals(bowTie.getId(), light.roomId());
      double each = checkedArea(light, 2.49);
      assertEquals(4, each, AREA_TOLERANCE_M2);
      assertEquals(3, light.polygon().length, "a triangle, its crossing point once");
      area += each;
      assertEquals(LightUnits.ceilingPower_W(8) / 2, light.power_W(), 1e-6, "the power split by area");
    }
    assertEquals(bowTie.getArea() / CM2_PER_M2, area, AREA_TOLERANCE_M2);
    assertEquals(LightUnits.ceilingPower_W(8), totalPower(lights), 1e-6, "the room's power, once");
    assertTrue(contains(lights.get(0).polygon(), 100, 200) != contains(lights.get(1).polygon(), 100, 200),
        "the left triangle is lit, once");
    assertTrue(contains(lights.get(0).polygon(), 300, 200) != contains(lights.get(1).polygon(), 300, 200),
        "the right triangle is lit, once");
    assertFalse(contains(lights.get(0).polygon(), 200, 100) || contains(lights.get(1).polygon(), 200, 100),
        "the bow tie's open sides are not lit");
  }

  @Test
  @Tag("AC-19-1")
  void whereAnOutlineCrossesOverItselfTheLightIsNotDoubled() {
    // A pentagram drawn with SH3D's room tool: its outline goes over the central pentagon twice. Room.getArea() counts
    // that pentagon twice (Room.java:700-702: a singular area takes the outline's signed area); the light covers the
    // star once, with the power of the star's area.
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

    List<AreaLight> lights = lights(home);

    double area = 0;
    for (AreaLight light : lights) {
      area += checkedArea(light, 2.49);
    }
    assertEquals(starArea, area, 1e-4, "the star, its centre once");
    assertEquals(starArea + pentagonArea, star.getArea() / CM2_PER_M2, 1e-4, "SH3D's own area counts it twice");
    assertEquals(LightUnits.ceilingPower_W(starArea), totalPower(lights), 1e-4);
    int covering = 0;
    for (AreaLight light : lights) {
      covering += contains(light.polygon(), 500, 500) ? 1 : 0;
    }
    assertEquals(1, covering, "one light over the centre, not two");
  }

  @Test
  @Tag("AC-19-1")
  void aRoomAroundAHoleEmitsAroundItOnly() {
    // An outline that runs into the room and around a 4 x 4 m hole and back out: the floor has the hole (the area
    // SH3D's 3D view draws). The polygons have no holes (schema), so the outline is cut into pieces around it.
    Home home = new Home();
    Room ring = room(new float[] {0, 0}, new float[] {1000, 0}, new float[] {1000, 1000}, new float[] {0, 1000},
        new float[] {0, 500}, new float[] {300, 500}, new float[] {300, 700}, new float[] {700, 700},
        new float[] {700, 300}, new float[] {300, 300}, new float[] {300, 500}, new float[] {0, 500});
    add(home, null, ring);

    List<AreaLight> lights = lights(home);

    double area = 0;
    for (AreaLight light : lights) {
      area += checkedArea(light, 2.49);
      assertFalse(contains(light.polygon(), 500, 500), "nothing over the hole");
    }
    assertEquals(100 - 16, area, AREA_TOLERANCE_M2);
    assertEquals(ring.getArea() / CM2_PER_M2, area, AREA_TOLERANCE_M2, "the room's floor area");
    assertEquals(LightUnits.ceilingPower_W(84), totalPower(lights), 1e-6);
    int covering = 0;
    for (AreaLight light : lights) {
      covering += contains(light.polygon(), 100, 100) ? 1 : 0;
    }
    assertEquals(1, covering, "the ring is lit once");
  }

  @Test
  void aRoomWithoutAreaGetsNone() {
    Home home = new Home();
    add(home, null, room(new float[] {0, 0}, new float[] {400, 0}, new float[] {800, 0}));

    assertEquals(new ArrayList<AreaLight>(), lights(home), "three points on a line: no floor, no light");
  }

  @Test
  void onlyTheRoomsPassedAreLit() {
    Home home = new Home();
    Room first = rectangle(0, 0, 400, 400);
    Room second = rectangle(400, 0, 800, 400);
    add(home, null, first, second);

    List<AreaLight> lights = CeilingLights.areaLights(home, Arrays.asList(second));

    assertEquals(1, lights.size());
    assertEquals(second.getId(), lights.get(0).roomId());
  }
}
