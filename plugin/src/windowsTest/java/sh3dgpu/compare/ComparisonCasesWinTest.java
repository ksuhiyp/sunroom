// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.compare;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.eteks.sweethome3d.io.HomeFileRecorder;
import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.Compass;
import com.eteks.sweethome3d.model.Home;
import java.io.IOException;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Calendar;
import java.util.GregorianCalendar;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.TimeZone;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import sh3dgpu.WinTestKit;
import sh3dgpu.compare.ComparisonCases.Case;
import sh3dgpu.compare.ComparisonCases.View;
import sh3dgpu.exporter.PackageCheck;

/**
 * The comparison cases of {@link ComparisonCases#all} (UC-31): the night pair that judges the ceiling light (design
 * §6.4: Modern Flat at night with its ceiling light on, as saved, and off). It reads only the staged
 * {@code scenes.json} lists and renders nothing; it lives with the windowsTest classes because ComparisonCases does,
 * so run it as {@code tools/windows_test.sh --select ComparisonCasesWinTest}.
 */
class ComparisonCasesWinTest {
  private static final Path GOLDEN = Paths.get(System.getProperty("sunroom.golden"));

  @Test
  @Tag("AC-19-1")
  void AC_19_1_modernFlatAtNightWithItsCeilingLightOffIsACaseBesideModernFlatAtNight() throws IOException {
    List<Case> cases = ComparisonCases.all(GOLDEN);
    Case modernFlat = find(cases, "modern-flat");
    Case on = find(cases, "modern-flat-night");
    Case off = find(cases, "modern-flat-night-ceiling-off");

    assertTrue(off.isNight(), "the new case is a night case");
    assertEquals(Boolean.FALSE, off.ceilingLights(), "its ceiling light is off");
    assertEquals("off", off.ceiling());
    assertNull(on.ceilingLights(), "modern-flat-night keeps the home's own setting (on)");
    assertEquals(modernFlat.homeFile(), off.homeFile(), "the same home as Modern Flat");
    assertEquals(modernFlat.sha256(), off.sha256());
    assertFalse(on.referenceName(ComparisonCases.WIDTH, ComparisonCases.HEIGHT)
        .equals(off.referenceName(ComparisonCases.WIDTH, ComparisonCases.HEIGHT)), "its own SunFlow reference");
    assertTrue(off.referenceName(ComparisonCases.WIDTH, ComparisonCases.HEIGHT).endsWith("-night-off"));
  }

  @Test
  @Tag("AC-19-1")
  void AC_19_1_theNewCaseSetsTheCloneToNightWithTheCeilingLightOff() throws IOException {
    Case off = find(ComparisonCases.all(GOLDEN), "modern-flat-night-ceiling-off");
    Home clone = new Home();
    clone.getEnvironment().setCeillingLightColor(ComparisonCases.CEILING_LIGHT_ON);

    off.applyTo(clone);

    assertEquals(0, clone.getEnvironment().getCeillingLightColor(), "the ceiling light off");
    Calendar wallClock = new GregorianCalendar(TimeZone.getTimeZone("UTC"));
    wallClock.setTimeInMillis(clone.getCamera().getTime());
    assertEquals(ComparisonCases.NIGHT_HOUR, wallClock.get(Calendar.HOUR_OF_DAY), "23:00 on the camera's own date");
  }

  /**
   * Plan 3's two cases, the riskiest for white balance (spec §5.6): golden-hour warmth, and mixed light at dusk, and
   * Plan 6's third, {@code example7-twilight} (spec §6.8), right after dusk. They were the last cases until Plan 4 put
   * its three lamp cases after them, so they are found by id, not at the end.
   */
  @Test
  @Tag("UC-41")
  void UC_41_lowSunAndDuskAreExample7VariantsAfterTheOthers() throws IOException {
    List<Case> cases = ComparisonCases.all(GOLDEN);
    int last = indexOf(cases, "example7-twilight");
    assertEquals("modern-flat-night-ceiling-off", cases.get(last - 3).id());
    assertEquals("example7-low-sun", cases.get(last - 2).id());
    assertEquals("example7-dusk", cases.get(last - 1).id());
    assertEquals("example7-twilight", cases.get(last).id());
    Case example7 = find(cases, "example7");
    for (Case variant : cases.subList(last - 2, last + 1)) {
      assertEquals(example7.homeFile(), variant.homeFile(), variant.id() + ": Example7's home");
      assertEquals(example7.sha256(), variant.sha256());
      assertFalse(variant.isNight(), variant.id() + ": the sun is up");
    }
    assertEquals(ComparisonCases.LOW_SUN, cases.get(last - 2).variant());
    assertEquals(ComparisonCases.DUSK, cases.get(last - 1).variant());
    assertEquals(ComparisonCases.TWILIGHT, cases.get(last).variant());
    assertNull(cases.get(last - 2).ceilingLights(), "the low sun keeps the home's lights as saved");
    assertEquals(Boolean.TRUE, cases.get(last).ceilingLights(), "the twilight case has the ceiling light on, as dusk");
    assertTrue(cases.get(last - 2).referenceName(ComparisonCases.WIDTH, ComparisonCases.HEIGHT)
        .endsWith("-" + ComparisonCases.LOW_SUN + "-home"), "its own reference, named by its variant word");
    assertTrue(cases.get(last - 1).referenceName(ComparisonCases.WIDTH, ComparisonCases.HEIGHT)
        .endsWith("-" + ComparisonCases.DUSK + "-on"));
    assertTrue(cases.get(last).referenceName(ComparisonCases.WIDTH, ComparisonCases.HEIGHT)
        .endsWith("-" + ComparisonCases.TWILIGHT + "-on"), "its own reference: -twilight-on");
  }

  @Test
  @Tag("UC-41")
  void UC_41_theLowSunCaseSetsTheSunTo15Degrees() throws Exception {
    Case lowSun = find(ComparisonCases.all(GOLDEN), "example7-low-sun");
    String before = PackageCheck.sha256(lowSun.homeFile());
    Home clone = example7Clone(lowSun);
    WinTestKit.onEdt(() -> {
      lowSun.applyTo(clone);
      return null;
    });
    assertEquals(ComparisonCases.LOW_SUN_ELEVATION_DEG, sunElevationDeg(clone), ELEVATION_TOLERANCE_DEG);
    assertEquals(before, PackageCheck.sha256(lowSun.homeFile()), "the home file is untouched");
  }

  @Test
  @Tag("UC-41")
  void UC_41_theDuskCaseSetsTheSunTo4DegreesWithTheCeilingLightOn() throws Exception {
    Case dusk = find(ComparisonCases.all(GOLDEN), "example7-dusk");
    Home clone = example7Clone(dusk);
    clone.getEnvironment().setCeillingLightColor(0);
    WinTestKit.onEdt(() -> {
      dusk.applyTo(clone);
      return null;
    });
    double elevation = sunElevationDeg(clone);
    assertEquals(ComparisonCases.DUSK_ELEVATION_DEG, elevation, ELEVATION_TOLERANCE_DEG);
    assertTrue(Math.sin(Math.toRadians(elevation)) > WinTestKit.threshold("TH-11"),
        "the sun is still on (TH-11): " + elevation + " degrees");
    assertEquals(ComparisonCases.CEILING_LIGHT_ON, clone.getEnvironment().getCeillingLightColor(), "ceiling light on");
  }

  /**
   * Plan 6 spec §6.8: the sun 2 degrees below the horizon is still on (sin(-2 deg) = -0.035 is above TH-11, -0.075), so
   * the lamps are judged in a sky that is dusk's, not a night's; the ceiling light is on as for dusk, and the home's
   * file is not touched.
   */
  @Test
  @Tag("UC-41")
  @Tag("AC-12-3")
  void UC_41_theTwilightCaseSetsTheSunTo2DegreesBelowTheHorizonWithTheCeilingLightOn() throws Exception {
    Case twilight = find(ComparisonCases.all(GOLDEN), "example7-twilight");
    String before = PackageCheck.sha256(twilight.homeFile());
    Home clone = example7Clone(twilight);
    clone.getEnvironment().setCeillingLightColor(0);
    WinTestKit.onEdt(() -> {
      twilight.applyTo(clone);
      return null;
    });
    double elevation = sunElevationDeg(clone);
    assertEquals(ComparisonCases.TWILIGHT_ELEVATION_DEG, elevation, ELEVATION_TOLERANCE_DEG);
    assertTrue(elevation < 0, "the sun is below the horizon: " + elevation + " degrees");
    assertTrue(Math.sin(Math.toRadians(elevation)) > WinTestKit.threshold("TH-11"),
        "the sun stays on (TH-11): " + elevation + " degrees");
    assertEquals(ComparisonCases.CEILING_LIGHT_ON, clone.getEnvironment().getCeillingLightColor(), "ceiling light on");
    assertEquals(before, PackageCheck.sha256(twilight.homeFile()), "the home file is untouched");
  }


  private static final List<String> LAMP_CASES = Arrays.asList("example7-lamps-night", "example7-lamps-day",
      "alps-hotel-lamps-night");

  /**
   * Plan 4's three lamp cases (spec §5.7) come right after Plan 3's dusk and Plan 6's twilight, in this order, each with
   * its view; Example7's two share one view and differ in the time of day, and a view that moves moves the SunFlow
   * reference's name with it (the name has no other trace of where the camera stands), while the name of a case with no
   * view is Plan 2's.
   * {@code modern-flat-lamps-night}, the fourth of the spec, is not in the run (see the next test).
   */
  @Test
  @Tag("UC-41")
  @Tag("AC-11-4")
  void UC_41_theLampCasesComeAfterTwilightWithTheirViews() throws IOException {
    List<Case> cases = ComparisonCases.all(GOLDEN);
    int twilight = indexOf(cases, "example7-twilight");
    List<String> after = new ArrayList<String>();
    for (Case comparison : cases.subList(twilight + 1, cases.size())) {
      after.add(comparison.id());
    }
    assertEquals(LAMP_CASES, after, "the lamp cases, and nothing else, follow twilight");

    Case example7 = find(cases, "example7");
    Case modernFlat = find(cases, "modern-flat");
    Case alpsHotel = find(cases, "alps-hotel");
    Case night = find(cases, "example7-lamps-night");
    Case day = find(cases, "example7-lamps-day");
    assertEquals(ComparisonCases.NIGHT, night.variant());
    assertEquals(ComparisonCases.DAY, day.variant());
    assertEquals(night.view(), day.view(), "the same view by night and by day");
    assertEquals(ComparisonCases.NIGHT, find(cases, "alps-hotel-lamps-night").variant());
    for (String id : LAMP_CASES) {
      Case lamps = find(cases, id);
      assertNotNull(lamps.view(), id + ": has a view");
      assertNull(lamps.ceilingLights(), id + ": keeps the home's ceiling setting");
      Case home = id.startsWith("example7") ? example7 : id.startsWith("modern-flat") ? modernFlat : alpsHotel;
      assertEquals(home.homeFile(), lamps.homeFile(), id + ": the home's own file");
      assertEquals(home.sha256(), lamps.sha256());
      assertTrue(lamps.view().fieldOfView() > 0 && lamps.view().fieldOfView() < Math.PI, id + ": a field of view");
    }

    Set<String> names = new HashSet<String>();
    for (Case comparison : cases) {
      assertTrue(names.add(comparison.referenceName(ComparisonCases.WIDTH, ComparisonCases.HEIGHT)),
          comparison.id() + ": its own reference name");
      if (comparison.view() == null) {
        assertFalse(comparison.referenceName(ComparisonCases.WIDTH, ComparisonCases.HEIGHT).contains("-v"
            + night.view().digest()), comparison.id() + ": no view, so Plan 2's name");
      }
    }
    assertTrue(night.referenceName(ComparisonCases.WIDTH, ComparisonCases.HEIGHT).endsWith("-night-home-v"
        + night.view().digest()));
    View moved = new View(night.view().xCm() + 10, night.view().yCm(), night.view().zCm(), night.view().yaw(),
        night.view().pitch(), night.view().fieldOfView());
    Case movedCase = new Case(night.id(), night.homeFile(), night.sha256(), night.variant(), night.ceilingLights(), moved);
    assertNotEquals(night.referenceName(ComparisonCases.WIDTH, ComparisonCases.HEIGHT),
        movedCase.referenceName(ComparisonCases.WIDTH, ComparisonCases.HEIGHT), "a moved view finds no old reference");
  }

  /**
   * Suhayb, 25 Nov 2026: {@code modern-flat-lamps-night} is left out of Plan 4, because SunFlow's reference was stopped
   * three times by its time caps and never finished. A run with the case in {@code all()} would wait on that reference
   * until the timeout killed the JVM, and the case after it ({@code alps-hotel-lamps-night}) would never be exported. Its
   * view stays defined, for the backlog's lamp-coverage item.
   */
  @Test
  @Tag("UC-41")
  @Tag("AC-11-4")
  void UC_41_modernFlatLampsNightIsLeftOutOfTheRunButItsViewStaysDefined() throws IOException {
    for (Case comparison : ComparisonCases.all(GOLDEN)) {
      assertNotEquals("modern-flat-lamps-night", comparison.id(), "a case whose SunFlow reference cannot finish");
    }
    View bedroom = ComparisonCases.MODERN_FLAT_LAMPS;
    assertTrue(bedroom.fieldOfView() > 0 && bedroom.fieldOfView() < Math.PI, "its view is kept: a field of view");
  }

  /**
   * A lamp case puts the clone's observer camera at its view and makes it the home's camera, before the variant sets the
   * time: Alps Hotel is saved from its top camera, whose time the observer camera does not share, so the night hour must
   * land on the date of the camera the home was saved with. The open home, its cameras and its file are never touched.
   */
  @Test
  @Tag("UC-41")
  @Tag("AC-11-4")
  void UC_41_aLampCaseSetsTheObserverCameraOnTheCloneOnly() throws Exception {
    List<Case> cases = ComparisonCases.all(GOLDEN);
    for (String id : LAMP_CASES) {
      Case lamps = find(cases, id);
      View view = lamps.view();
      String sha256 = PackageCheck.sha256(lamps.homeFile());
      Home home = new HomeFileRecorder(0, false, null, false, true).readHome(lamps.homeFile().toString());
      Camera savedWith = home.getCamera();
      long savedTime = savedWith.getTime();
      float[] observerBefore = pose(home.getObserverCamera());
      float[] savedWithBefore = pose(savedWith);
      Home clone = WinTestKit.snapshot(home).home();
      long cloneTime = clone.getCamera().getTime();
      assertEquals(savedTime, cloneTime, id + ": the clone's saved camera has the home's time");

      WinTestKit.onEdt(() -> {
        lamps.applyTo(clone);
        return null;
      });

      Camera applied = clone.getCamera();
      assertSame(clone.getObserverCamera(), applied, id + ": the observer camera is the clone's camera");
      assertEquals(view.xCm(), applied.getX(), 1e-3, id + ": x");
      assertEquals(view.yCm(), applied.getY(), 1e-3, id + ": y");
      assertEquals(view.zCm(), applied.getZ(), 1e-3, id + ": z");
      assertEquals(view.yaw(), applied.getYaw(), 0f, id + ": yaw");
      assertEquals(view.pitch(), applied.getPitch(), 0f, id + ": pitch");
      assertEquals(view.fieldOfView(), applied.getFieldOfView(), 0f, id + ": field of view");
      assertEquals(Camera.Lens.PINHOLE, applied.getLens(), id + ": a pinhole, as lamp_views.py measures");
      Calendar wallClock = new GregorianCalendar(TimeZone.getTimeZone("UTC"));
      wallClock.setTimeInMillis(applied.getTime());
      if (lamps.isNight()) {
        assertEquals(ComparisonCases.NIGHT_HOUR, wallClock.get(Calendar.HOUR_OF_DAY), id + ": 23:00");
        Calendar savedClock = new GregorianCalendar(TimeZone.getTimeZone("UTC"));
        savedClock.setTimeInMillis(savedTime);
        assertEquals(savedClock.get(Calendar.YEAR) * 1000 + savedClock.get(Calendar.DAY_OF_YEAR),
            wallClock.get(Calendar.YEAR) * 1000 + wallClock.get(Calendar.DAY_OF_YEAR),
            id + ": on the date of the camera the home was saved with");
        assertTrue(Math.toRadians(sunElevationDeg(clone)) < WinTestKit.threshold("TH-11"),
            id + ": the sun is below TH-11 at night: " + sunElevationDeg(clone) + " degrees");
      } else {
        assertEquals(savedTime, applied.getTime(), id + ": by day the saved time is kept");
      }

      assertSame(savedWith, home.getCamera(), id + ": the open home keeps its camera");
      assertArrayEquals(savedWithBefore, pose(savedWith), 0f, id + ": and that camera's pose");
      assertArrayEquals(observerBefore, pose(home.getObserverCamera()), 0f, id + ": the open home's observer camera");
      assertEquals(savedTime, savedWith.getTime(), id + ": and its time");
      assertEquals(sha256, PackageCheck.sha256(lamps.homeFile()), id + ": the home file is untouched");
    }
  }

  /** x, y, z, yaw, pitch and field of view of a camera. */
  private static float[] pose(Camera camera) {
    return new float[] {camera.getX(), camera.getY(), camera.getZ(), camera.getYaw(), camera.getPitch(),
        camera.getFieldOfView()};
  }

  private static int indexOf(List<Case> cases, String id) {
    for (int i = 0; i < cases.size(); i++) {
      if (cases.get(i).id().equals(id)) {
        return i;
      }
    }
    throw new AssertionError("no comparison case " + id + " among " + cases);
  }

  private static final double ELEVATION_TOLERANCE_DEG = 1;

  private static Home example7Clone(Case comparison) throws Exception {
    Home home = new HomeFileRecorder(0, false, null, false, true).readHome(comparison.homeFile().toString());
    return WinTestKit.snapshot(home).home();
  }

  /** The sun's elevation as SunFlow and the exporter see it: the camera time read in the compass's zone (PR:523). */
  private static double sunElevationDeg(Home clone) {
    Compass compass = clone.getCompass();
    long time = Camera.convertTimeToTimeZone(clone.getCamera().getTime(), compass.getTimeZone());
    return Math.toDegrees(compass.getSunElevation(time));
  }

  private static Case find(List<Case> cases, String id) {
    for (Case comparison : cases) {
      if (comparison.id().equals(id)) {
        return comparison;
      }
    }
    throw new AssertionError("no comparison case " + id + " among " + cases);
  }
}
