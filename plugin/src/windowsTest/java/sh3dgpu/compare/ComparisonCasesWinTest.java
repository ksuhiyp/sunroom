// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.compare;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.eteks.sweethome3d.io.HomeFileRecorder;
import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.Compass;
import com.eteks.sweethome3d.model.Home;
import java.io.IOException;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.Calendar;
import java.util.GregorianCalendar;
import java.util.List;
import java.util.TimeZone;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import sh3dgpu.WinTestKit;
import sh3dgpu.compare.ComparisonCases.Case;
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

  /** Plan 3's two cases, the riskiest for white balance (spec §5.6): golden-hour warmth, and mixed light at dusk. */
  @Test
  @Tag("UC-41")
  void UC_41_lowSunAndDuskAreExample7VariantsAfterTheOthers() throws IOException {
    List<Case> cases = ComparisonCases.all(GOLDEN);
    int last = cases.size() - 1;
    assertEquals("modern-flat-night-ceiling-off", cases.get(last - 2).id());
    assertEquals("example7-low-sun", cases.get(last - 1).id());
    assertEquals("example7-dusk", cases.get(last).id());
    Case example7 = find(cases, "example7");
    for (Case variant : cases.subList(last - 1, last + 1)) {
      assertEquals(example7.homeFile(), variant.homeFile(), variant.id() + ": Example7's home");
      assertEquals(example7.sha256(), variant.sha256());
      assertFalse(variant.isNight(), variant.id() + ": the sun is up");
    }
    assertEquals(ComparisonCases.LOW_SUN, cases.get(last - 1).variant());
    assertEquals(ComparisonCases.DUSK, cases.get(last).variant());
    assertNull(cases.get(last - 1).ceilingLights(), "the low sun keeps the home's lights as saved");
    assertTrue(cases.get(last - 1).referenceName(ComparisonCases.WIDTH, ComparisonCases.HEIGHT)
        .endsWith("-" + ComparisonCases.LOW_SUN + "-home"), "its own reference, named by its variant word");
    assertTrue(cases.get(last).referenceName(ComparisonCases.WIDTH, ComparisonCases.HEIGHT)
        .endsWith("-" + ComparisonCases.DUSK + "-on"));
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
