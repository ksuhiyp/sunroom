// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.compare;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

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
import sh3dgpu.compare.ComparisonCases.Case;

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

  private static Case find(List<Case> cases, String id) {
    for (Case comparison : cases) {
      if (comparison.id().equals(id)) {
        return comparison;
      }
    }
    throw new AssertionError("no comparison case " + id + " among " + cases);
  }
}
