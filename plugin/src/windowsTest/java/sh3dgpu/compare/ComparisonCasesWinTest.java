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
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assumptions.assumeTrue;

import com.eteks.sweethome3d.io.HomeFileRecorder;
import com.eteks.sweethome3d.j3d.AbstractPhotoRenderer;
import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.CatalogDoorOrWindow;
import com.eteks.sweethome3d.model.CatalogPieceOfFurniture;
import com.eteks.sweethome3d.model.Compass;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.HomeDoorOrWindow;
import com.eteks.sweethome3d.model.HomePieceOfFurniture;
import com.eteks.sweethome3d.model.Level;
import com.eteks.sweethome3d.model.ObserverCamera;
import com.eteks.sweethome3d.model.PieceOfFurniture;
import com.eteks.sweethome3d.model.Room;
import com.eteks.sweethome3d.model.Sash;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Calendar;
import java.util.Collections;
import java.util.GregorianCalendar;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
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


  /** Plan 4's three lamp cases and Plan 7's kitchen pendant by day, which joins them: each has a view, a pinhole one. */
  private static final List<String> LAMP_CASES = Arrays.asList("example7-lamps-night", "example7-lamps-day",
      "alps-hotel-lamps-night", "example7-pendant-day");
  /** Plan 7's two lens cases, the last cases of the run (AC-16-1, AC-16-2). */
  private static final List<String> LENS_CASES = Arrays.asList("example7-dof", "example7-panorama");

  /**
   * Plan 4's three lamp cases (spec §5.7) come right after Plan 3's dusk and Plan 6's twilight, in this order, each with
   * its view, and Plan 7's {@code example7-pendant-day} with them; then, last, Plan 7's two lens cases. Example7's two
   * lamp cases share one view and differ in the time of day, and a view that moves moves the SunFlow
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
    List<String> expected = new ArrayList<String>(LAMP_CASES);
    expected.addAll(LENS_CASES);
    assertEquals(expected, after, "the four lamp cases, then the two lens cases, and nothing else, follow twilight");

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
      assertEquals(Camera.Lens.PINHOLE, lamps.view().lens(), id + ": a pinhole view, as lamp_views.py measures");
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
   * Plan 7 (BL-001): the kitchen pendant of the Plan 6 log, by day, is a case of its own: Example7's file and hash, the
   * day variant (the sun by the home's own time), the home's own ceiling setting, and the view of the {@code PENDANT}
   * package of the 27 Nov run, (6.0, -4.6, 1.75) m looking at (6.87, -2.08, 1.9) m with a 45 degree field of view. Its
   * SunFlow reference is named by that view, as a lamp case's is.
   */
  @Test
  @Tag("UC-41")
  @Tag("BL-001")
  void UC_41_BL_001_thePendantCaseIsTheKitchenPendantViewByDay() throws IOException {
    List<Case> cases = ComparisonCases.all(GOLDEN);
    Case example7 = find(cases, "example7");
    Case pendant = find(cases, "example7-pendant-day");

    assertEquals(example7.homeFile(), pendant.homeFile(), "Example7's own file");
    assertEquals(example7.sha256(), pendant.sha256(), "and hash");
    assertEquals(ComparisonCases.DAY, pendant.variant());
    assertFalse(pendant.isNight(), "the sun is up");
    assertNull(pendant.ceilingLights(), "the home's ceiling setting");
    assertEquals("home", pendant.ceiling());
    View view = pendant.view();
    assertSame(ComparisonCases.EXAMPLE7_PENDANT, view, "its view is the pendant's");
    assertEquals(Camera.Lens.PINHOLE, view.lens(), "a pinhole view");
    assertEquals(600, view.xCm(), 0);
    assertEquals(460, view.yCm(), 0);
    assertEquals(175, view.zCm(), 0);
    assertEquals(Math.toRadians(45), view.fieldOfView(), 1e-6);
    double[] position = view.position();
    double[] toPendant = {6.87 - position[0], -2.08 - position[1], 1.9 - position[2]};
    double length = Math.sqrt(toPendant[0] * toPendant[0] + toPendant[1] * toPendant[1] + toPendant[2] * toPendant[2]);
    double[] forward = view.forward();
    double dot = (forward[0] * toPendant[0] + forward[1] * toPendant[1] + forward[2] * toPendant[2]) / length;
    assertTrue(Math.toDegrees(Math.acos(Math.min(1, dot))) < 0.1, "it looks at (6.87, -2.08, 1.9) m");
    assertTrue(pendant.referenceName(ComparisonCases.WIDTH, ComparisonCases.HEIGHT)
        .endsWith("-day-home-v" + view.digest()), "its reference name ends -day-home-v<digest>: "
        + pendant.referenceName(ComparisonCases.WIDTH, ComparisonCases.HEIGHT));
  }

  /**
   * Plan 7 (AC-16-1, AC-16-2): the Depth of field lens ({@code NORMAL}) and the Spherical one come last, in this order,
   * both Example7 by day with the home's own ceiling setting. A view carries its lens: the six-argument constructor is
   * the pinhole, and a pinhole view's digest is what it was before lenses, so every cached SunFlow reference keeps its
   * name (the two lamp views' digests are those in the names of the files cached on 25 Nov 2026), while another lens puts
   * its name into the digest, so the same camera by two lenses is two references. A Spherical view looks level whatever
   * its pitch: SH3D draws a panorama with pitch 0 (PhotoRenderer:605-609), as the exporter writes it.
   */
  @Test
  @Tag("UC-41")
  @Tag("AC-16-1")
  @Tag("AC-16-2")
  void UC_41_AC_16_1_AC_16_2_theLensCasesComeLastWithTheirLenses() throws IOException {
    List<Case> cases = ComparisonCases.all(GOLDEN);
    Case example7 = find(cases, "example7");
    Case dof = cases.get(cases.size() - 2);
    Case panorama = cases.get(cases.size() - 1);
    assertEquals("example7-dof", dof.id(), "the second to last case");
    assertEquals("example7-panorama", panorama.id(), "the last case");
    for (Case lens : Arrays.asList(dof, panorama)) {
      assertEquals(example7.homeFile(), lens.homeFile(), lens.id() + ": Example7's own file");
      assertEquals(example7.sha256(), lens.sha256());
      assertEquals(ComparisonCases.DAY, lens.variant(), lens.id() + ": by day");
      assertNull(lens.ceilingLights(), lens.id() + ": the home's ceiling setting");
      assertNotNull(lens.view(), lens.id() + ": has a view");
    }
    assertEquals(Camera.Lens.NORMAL, dof.view().lens(), "Depth of field is SH3D's NORMAL lens");
    assertSame(ComparisonCases.EXAMPLE7_DOF, dof.view());
    assertEquals(Camera.Lens.SPHERICAL, panorama.view().lens());
    assertSame(ComparisonCases.EXAMPLE7_PANORAMA, panorama.view());
    View observer = panorama.view();
    assertEquals(86.18587, observer.xCm(), 1e-5, "Example7's observer camera");
    assertEquals(631.01831, observer.yCm(), 1e-5);
    assertEquals(164.0, observer.zCm(), 0);
    assertEquals(47.876831f, observer.yaw(), 0f);
    assertEquals(0f, observer.pitch(), 0f, "the panorama's pitch is 0");
    assertEquals(1.0995574f, observer.fieldOfView(), 0f);

    // a Spherical view looks level whatever the pitch it is given; the other lenses follow it
    View tilted = new View(100, 200, 150, 1f, 0.5f, 1f, Camera.Lens.SPHERICAL);
    assertEquals(0, tilted.forward()[2], 0, "a panorama looks level");
    assertArrayEquals(new View(100, 200, 150, 1f, 0f, 1f).forward(), tilted.forward(), 1e-12, "as a level pinhole does");
    assertEquals(-Math.sin(0.5), new View(100, 200, 150, 1f, 0.5f, 1f).forward()[2], 1e-12, "a pinhole pitches");
    assertEquals(-Math.sin(0.5), new View(100, 200, 150, 1f, 0.5f, 1f, Camera.Lens.NORMAL).forward()[2], 1e-12,
        "so does Depth of field");

    // digests: a pinhole view's is what it was, so cached references keep their names
    assertEquals("a342ac77", ComparisonCases.EXAMPLE7_LAMPS.digest(), "-v<digest> of the cached example7-lamps-* files");
    assertEquals("ad3c0623", ComparisonCases.ALPS_HOTEL_LAMPS.digest(), "of the cached alps-hotel-lamps-night files");
    for (Case comparison : cases) {
      View view = comparison.view();
      if (view != null && view.lens() == Camera.Lens.PINHOLE) {
        assertEquals(new View(view.xCm(), view.yCm(), view.zCm(), view.yaw(), view.pitch(), view.fieldOfView()).digest(),
            view.digest(), comparison.id() + ": a pinhole view's digest is the six-argument one's");
      }
    }
    View pinhole = new View(100, 200, 150, 1f, 0.5f, 1f);
    View sameCameraNormal = new View(100, 200, 150, 1f, 0.5f, 1f, Camera.Lens.NORMAL);
    View sameCameraSpherical = new View(100, 200, 150, 1f, 0.5f, 1f, Camera.Lens.SPHERICAL);
    assertEquals(pinhole.digest(), new View(100, 200, 150, 1f, 0.5f, 1f, Camera.Lens.PINHOLE).digest(),
        "the seven-argument constructor with the pinhole is the six-argument one");
    assertNotEquals(pinhole.digest(), sameCameraNormal.digest(), "a lens changes the digest");
    assertNotEquals(pinhole.digest(), sameCameraSpherical.digest());
    assertNotEquals(sameCameraNormal.digest(), sameCameraSpherical.digest(), "each lens its own");
    assertNotEquals(pinhole, sameCameraNormal, "the same camera by another lens is another view");
    assertEquals(sameCameraNormal, new View(100, 200, 150, 1f, 0.5f, 1f, Camera.Lens.NORMAL));

    Set<String> names = new HashSet<String>();
    for (Case comparison : cases) {
      assertTrue(names.add(comparison.referenceName(ComparisonCases.WIDTH, ComparisonCases.HEIGHT)),
          comparison.id() + ": its own reference name");
    }
    assertTrue(dof.referenceName(ComparisonCases.WIDTH, ComparisonCases.HEIGHT)
        .endsWith("-day-home-v" + dof.view().digest()));
    // Depth of field and the panorama share Example7's day and the observer camera's position, not its view or its lens
    assertNotEquals(dof.view().digest(), panorama.view().digest());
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
   * A case with a view puts the clone's observer camera at its view, with its lens, and makes it the home's camera, before
   * the variant sets the time: Alps Hotel is saved from its top camera, whose time the observer camera does not share, so
   * the night hour must land on the date of the camera the home was saved with. The open home, its cameras and its file are
   * never touched. The lamp cases and the kitchen pendant have the Default lens (lamp_views.py measures a pinhole), the two
   * lens cases theirs.
   */
  @Test
  @Tag("UC-41")
  @Tag("AC-11-4")
  @Tag("AC-16-1")
  @Tag("AC-16-2")
  void UC_41_aCaseWithAViewSetsTheObserverCameraAndItsLensOnTheCloneOnly() throws Exception {
    List<Case> cases = ComparisonCases.all(GOLDEN);
    List<String> viewCases = new ArrayList<String>(LAMP_CASES);
    viewCases.addAll(LENS_CASES);
    for (String id : viewCases) {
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
      assertEquals(view.lens(), applied.getLens(), id + ": the view's lens");
      assertEquals(LENS_CASES.contains(id) ? lensOf(id) : Camera.Lens.PINHOLE, applied.getLens(),
          id + ": the lens its case is named for");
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

  // ---- the review homes and their second view (BL-135, spec §5.3) ----

  /** The stored camera's field of view in the hand-made homes: not the 63 degrees a new camera has. */
  private static final float STORED_FOV = 1.2f;
  private static final String NO_HASH = "0000000000000000000000000000000000000000000000000000000000000000";
  private static final float STORED_X = 200;
  private static final float STORED_Y = 150;

  /**
   * A rectangle as a room, its points in order from (x0, y0) along +x first; {@code reversed} walks the other way
   * round, so the rule's inward normal must not depend on the winding.
   */
  private static Room room(float x0, float y0, float x1, float y1, boolean reversed) {
    float[][] points = reversed
        ? new float[][] {{x0, y0}, {x0, y1}, {x1, y1}, {x1, y0}}
        : new float[][] {{x0, y0}, {x1, y0}, {x1, y1}, {x0, y1}};
    return new Room(points);
  }

  /** A home whose stored camera is the observer camera at (200, 150), 170 cm up, with {@link #STORED_FOV}. */
  private static Home homeWithStoredCamera() {
    Home home = new Home();
    ObserverCamera observer = home.getObserverCamera();
    observer.setX(STORED_X);
    observer.setY(STORED_Y);
    observer.setZ(170);
    observer.setFieldOfView(STORED_FOV);
    home.setCamera(observer);
    return home;
  }

  /** Room A (0,0)-(400,300) holding the stored camera, room B (400,0)-(1000,500) beside it. */
  private static Home twoRooms(boolean reversed) {
    Home home = homeWithStoredCamera();
    home.addRoom(room(0, 0, 400, 300, reversed));
    home.addRoom(room(400, 0, 1000, 500, reversed));
    return home;
  }

  /** A window of 120 x 20 x 120 cm centred at (x, y), 80 cm above the floor. */
  private static HomeDoorOrWindow window(float x, float y) {
    HomeDoorOrWindow window = new HomeDoorOrWindow(new CatalogDoorOrWindow("window", "window", null, null,
        WinTestKit.model("window.obj"), 120, 20, 120, 80, true, 1, 0, new Sash[0], PieceOfFurniture.IDENTITY_ROTATION,
        null, true, null, null));
    window.setX(x);
    window.setY(y);
    return window;
  }

  /** A box of the given footprint (width along x, depth along y), height and elevation, centred at (x, y). */
  private static HomePieceOfFurniture box(float x, float y, float width, float depth, float height, float elevation) {
    HomePieceOfFurniture box = new HomePieceOfFurniture(new CatalogPieceOfFurniture(null, "box", null, null,
        WinTestKit.model("box.obj"), width, depth, height, elevation, true, PieceOfFurniture.IDENTITY_ROTATION, null,
        true, null, null));
    box.setX(x);
    box.setY(y);
    return box;
  }

  /** The direction a yaw looks along in the plan: SH3D moves the observer by (-sin yaw, +cos yaw) (HomeController3D:1432-1433). */
  private static double[] planDirection(float yaw) {
    return new double[] {-Math.sin(yaw), Math.cos(yaw)};
  }

  private static void assertCamera(Camera camera, double x, double y, double z, double lookX, double lookY, float fov) {
    assertEquals(x, camera.getX(), 1e-3, "x");
    assertEquals(y, camera.getY(), 1e-3, "y");
    assertEquals(z, camera.getZ(), 1e-3, "z");
    assertEquals(0, camera.getPitch(), 0f, "level");
    assertEquals(fov, camera.getFieldOfView(), 0f, "the stored camera's field of view");
    double[] direction = planDirection(camera.getYaw());
    assertEquals(lookX, direction[0], 1e-6, "looks along x");
    assertEquals(lookY, direction[1], 1e-6, "looks along y");
  }

  /**
   * The rule's own example (spec §5.3): room A holds the stored camera, room B is the largest other room, its south side
   * has the window, so the camera stands at 0.85 of the room's depth from that side (500 cm: 425 cm, y = 75), 160 cm up,
   * and looks along +y in the plan (yaw 0 in SH3D's convention) with the stored camera's field of view. The winding of
   * the polygon makes no difference.
   */
  @Test
  @Tag("BL-135")
  void BL_135_review_view_rule() throws Exception {
    for (boolean reversed : new boolean[] {false, true}) {
      Camera camera = WinTestKit.onEdt(() -> {
        Home home = twoRooms(reversed);
        home.addPieceOfFurniture(window(700, 500));
        return ReviewView.camera(home);
      });
      assertCamera(camera, 700, 75, 160, 0, 1, STORED_FOV);
      assertEquals(0, camera.getYaw(), 1e-6, "yaw 0 looks toward +y");
      assertTrue(camera instanceof ObserverCamera, "an observer camera");
    }
  }

  /**
   * A window counts on the side it is within half its depth plus 20 cm of, with its whole width: two windows on the south
   * side (240 cm) beat one on the north side (120 cm); a window 60 cm in from a side counts on none; a room under 4 m2
   * is never a candidate.
   */
  @Test
  @Tag("BL-135")
  void BL_135_review_view_rule_side_with_the_most_window_width() throws Exception {
    Camera south = WinTestKit.onEdt(() -> {
      Home home = twoRooms(false);
      home.addRoom(room(1000, 0, 1150, 150, false));    // 2.25 m2: under the 4 m2 floor
      home.addPieceOfFurniture(window(700, 0));         // north side of room B: 120 cm
      home.addPieceOfFurniture(window(500, 495));       // south side, 5 cm off its line ...
      home.addPieceOfFurniture(window(850, 505));       // ... and another: 240 cm
      return ReviewView.camera(home);
    });
    assertCamera(south, 700, 75, 160, 0, 1, STORED_FOV);

    Camera north = WinTestKit.onEdt(() -> {
      Home home = twoRooms(false);
      home.addPieceOfFurniture(window(700, 0));
      return ReviewView.camera(home);
    });
    assertCamera(north, 700, 425, 160, 0, -1, STORED_FOV);

    // a window 60 cm in from the north side (its depth 20: the reach is 30 cm) counts for no side: with the south
    // window alone the south side wins; counted for the north it would tie at 120 cm and the first longest side, the
    // north one, would win
    Camera farWindow = WinTestKit.onEdt(() -> {
      Home home = twoRooms(false);
      home.addPieceOfFurniture(window(700, 500));
      home.addPieceOfFurniture(window(700, 60));
      return ReviewView.camera(home);
    });
    assertCamera(farWindow, 700, 75, 160, 0, 1, STORED_FOV);
  }

  /** No window, or windows of equal width: the longest side, then the first in point order. */
  @Test
  @Tag("BL-135")
  void BL_135_review_view_rule_without_a_window_takes_the_longest_side() throws Exception {
    // B's sides are 600 (north), 500, 600 (south), 500: the first of the two longest is the north side
    Camera none = WinTestKit.onEdt(() -> ReviewView.camera(twoRooms(false)));
    assertCamera(none, 700, 425, 160, 0, -1, STORED_FOV);
    // equal windows on the east and west sides, 500 cm each: a tie on width and on length, so the first in point order
    // is the east side
    Camera tie = WinTestKit.onEdt(() -> {
      Home home = twoRooms(false);
      home.addPieceOfFurniture(window(1000, 250));    // east side
      home.addPieceOfFurniture(window(400, 250));     // west side (it is also room A's east side)
      return ReviewView.camera(home);
    });
    // east: midpoint (1000,250), inward normal -x, depth 600, camera at x = 1000 - 510 = 490, looking +x
    assertCamera(tie, 490, 250, 160, 1, 0, STORED_FOV);
  }

  /** Only one room (the stored camera's), or only a small other one: the camera's own room is used. */
  @Test
  @Tag("BL-135")
  void BL_135_review_view_rule_with_one_room_uses_the_stored_cameras_own() throws Exception {
    Camera camera = WinTestKit.onEdt(() -> {
      Home home = homeWithStoredCamera();
      home.addRoom(room(0, 0, 400, 300, false));
      home.addRoom(room(1000, 0, 1150, 150, false));    // 2.25 m2: not a candidate
      return ReviewView.camera(home);
    });
    // no window: the longest of A's sides, the first in point order: the north one, 300 deep, 255 cm in
    assertCamera(camera, 200, 255, 160, 0, -1, STORED_FOV);
    assertThrows(IllegalStateException.class, () -> WinTestKit.onEdt(() -> {
      Home home = homeWithStoredCamera();
      home.addRoom(room(0, 0, 150, 150, false));
      return ReviewView.camera(home);
    }), "no room of 4 m2 or more on the level: the rule has nothing to stand in");
  }

  /**
   * The depth is to the nearest boundary of the room along the ray, so the camera stays inside a room that is not convex:
   * an L-shaped room (a 600 x 200 arm and a 200 x 400 arm), whose north side is the longest; the ray from its midpoint
   * (300, 0) meets the notch at y = 200, so the camera stands 0.85 of 200 cm in, not 0.85 of the room's 600 cm.
   */
  @Test
  @Tag("BL-135")
  void BL_135_review_view_rule_in_a_room_that_is_not_convex() throws Exception {
    Camera camera = WinTestKit.onEdt(() -> {
      Home home = homeWithStoredCamera();
      home.addRoom(new Room(new float[][] {{0, 0}, {600, 0}, {600, 200}, {200, 200}, {200, 600}, {0, 600}}));
      return ReviewView.camera(home);
    });
    assertCamera(camera, 300, 170, 160, 0, -1, STORED_FOV);   // facing the north side, so toward -y
  }

  /**
   * A visible piece spanning 160 cm that holds the camera's point moves the camera toward the side in 10 cm steps until
   * it is clear (a wardrobe 60 x 200 cm, 200 cm tall, over (700, 75): its footprint reaches y = 175, a point on its edge
   * is still on it, so the first clear step is 185). A low piece, a high shelf and a hidden piece do not.
   */
  @Test
  @Tag("BL-135")
  void BL_135_review_view_rule_steps_off_a_piece_that_spans_160_cm() throws Exception {
    Camera blocked = WinTestKit.onEdt(() -> {
      Home home = twoRooms(false);
      home.addPieceOfFurniture(window(700, 500));
      home.addPieceOfFurniture(box(700, 75, 60, 200, 200, 0));
      return ReviewView.camera(home);
    });
    assertCamera(blocked, 700, 185, 160, 0, 1, STORED_FOV);

    Camera clear = WinTestKit.onEdt(() -> {
      Home home = twoRooms(false);
      home.addPieceOfFurniture(window(700, 500));
      home.addPieceOfFurniture(box(700, 75, 60, 200, 150, 0));      // 150 cm tall: the eye is above it
      home.addPieceOfFurniture(box(700, 75, 60, 200, 40, 170));     // a shelf from 170 cm: the eye is under it
      HomePieceOfFurniture hidden = box(700, 75, 60, 200, 200, 0);
      hidden.setVisible(false);
      home.addPieceOfFurniture(hidden);
      return ReviewView.camera(home);
    });
    assertCamera(clear, 700, 75, 160, 0, 1, STORED_FOV);
  }

  /**
   * Rooms and the eye height are those of the stored camera's level: an observer camera is on the highest level at or
   * below its height, a top camera is on the selected level; the camera stands 160 cm above that level's elevation, and
   * the bigger room of the other level is not a candidate.
   */
  @Test
  @Tag("BL-135")
  void BL_135_review_view_rule_stays_on_the_stored_cameras_level() throws Exception {
    for (boolean top : new boolean[] {false, true}) {
      Camera camera = WinTestKit.onEdt(() -> {
        Home home = homeWithStoredCamera();
        Level ground = new Level("ground", 0, 12, 250);
        Level first = new Level("first", 260, 12, 250);
        home.addLevel(ground);
        home.addLevel(first);
        Room big = room(0, 0, 1500, 1000, false);     // 150 m2 on the ground level: not on the camera's level
        Room here = room(0, 0, 400, 300, false);
        Room beside = room(400, 0, 800, 300, false);
        for (Room room : new Room[] {big, here, beside}) {
          home.addRoom(room);
        }
        big.setLevel(ground);
        here.setLevel(first);
        beside.setLevel(first);
        home.getObserverCamera().setZ(260 + 170);
        if (top) {
          home.getTopCamera().setX(STORED_X);
          home.getTopCamera().setY(STORED_Y);
          home.getTopCamera().setFieldOfView(0.9f);
          home.setCamera(home.getTopCamera());
          home.setSelectedLevel(first);
        }
        return ReviewView.camera(home);
      });
      // beside: no window, the longest side is the north one (400), 300 deep: camera 255 cm in, 260 + 160 up
      assertCamera(camera, 600, 255, 420, 0, -1, top ? 0.9f : STORED_FOV);
    }
  }

  /**
   * A second-view case puts the observer camera at the rule's camera on the clone, as a lamp case's view does, and says
   * which room and where ({@code view.room()}): the view {@code applyTo} returns is what the package must show.
   */
  @Test
  @Tag("BL-135")
  void BL_135_review_view_case_puts_the_observer_camera_on_the_clone() throws Exception {
    Case second = Case.withSecondView("x-view2", Paths.get("x.sh3d"), NO_HASH, ComparisonCases.DAY, null);
    assertTrue(second.isSecondView());
    assertNull(second.view(), "its view is found on the clone, not fixed");
    Object[] result = WinTestKit.onEdt(() -> {
      Home clone = twoRooms(false);
      clone.addPieceOfFurniture(window(700, 500));
      View view = second.applyTo(clone);
      Camera camera = clone.getCamera();
      return new Object[] {view, camera == clone.getObserverCamera(), pose(camera), camera.getLens()};
    });
    View applied = (View) result[0];
    assertEquals(Boolean.TRUE, result[1], "the observer camera is the home's camera");
    assertArrayEquals(new float[] {(float) applied.xCm(), (float) applied.yCm(), (float) applied.zCm(), applied.yaw(),
        applied.pitch(), applied.fieldOfView()}, (float[]) result[2], 1e-3f, "the camera is at the view it returned");
    assertEquals(STORED_FOV, applied.fieldOfView(), 0f);
    assertEquals(Camera.Lens.PINHOLE, result[3]);
    assertEquals(700, applied.xCm(), 1e-3);
    assertEquals(75, applied.yCm(), 1e-3);
    assertEquals(160, applied.zCm(), 1e-3);
    assertEquals("room 2", applied.room(), "the second room of the home, which has no name");
  }

  /**
   * {@code review()} is the three off-pack homes of golden/scenes.json (bedroom, factory-house, modern-office) by day and
   * by night from their own cameras, then by day and by night from the second view, then every {@code "review": true}
   * entry of the git-ignored local list the same way; none of them is in {@code all()}, which stays the gate's pack.
   */
  @Test
  @Tag("BL-135")
  void BL_135_review_cases() throws Exception {
    List<String> homes = new ArrayList<String>(Arrays.asList("bedroom", "factory-house", "modern-office"));
    List<String> expected = new ArrayList<String>();
    for (String home : homes) {
      expected.add(home);
      expected.add(home + "-night");
    }
    for (String home : homes) {
      expected.add(home + "-view2");
      expected.add(home + "-view2-night");
    }
    List<String> reviewLocal = new ArrayList<String>();
    int plainLocal = 0;
    Path local = GOLDEN.resolve(ComparisonCases.LOCAL_LIST);
    if (Files.isRegularFile(local)) {
      for (JsonNode entry : new ObjectMapper().readTree(local.toFile()).path("scenes")) {
        if (entry.path("review").asBoolean(false)) {
          String id = entry.path("id").asText();
          reviewLocal.add(id);
          expected.addAll(Arrays.asList(id, id + "-night", id + "-view2", id + "-view2-night"));
        } else {
          plainLocal++;
        }
      }
    }

    List<Case> review = ComparisonCases.review(GOLDEN);
    List<String> ids = new ArrayList<String>();
    for (Case comparison : review) {
      ids.add(comparison.id());
    }
    assertEquals(expected, ids, "the review cases, in order");

    Map<String, String> sha = new HashMap<String, String>();
    for (JsonNode entry : new ObjectMapper().readTree(GOLDEN.resolve(ComparisonCases.SCENE_LIST).toFile()).path("scenes")) {
      sha.put(entry.path("id").asText(), entry.path("sha256").asText());
    }
    for (Case comparison : review) {
      String home = comparison.id().replaceAll("(-view2)?(-night)?$", "");
      if (homes.contains(home)) {
        assertEquals(sha.get(home), comparison.sha256(), comparison.id() + ": the SHA-256 of golden/scenes.json");
      }
      boolean night = comparison.id().endsWith("-night");
      assertEquals(night ? ComparisonCases.NIGHT : ComparisonCases.DAY, comparison.variant(), comparison.id());
      assertNull(comparison.ceilingLights(), comparison.id() + ": the home's own ceiling setting, as example7-night");
      assertEquals(comparison.id().contains("-view2"), comparison.isSecondView(), comparison.id());
      assertNull(comparison.view(), comparison.id() + ": no fixed view");
      assertNull(comparison.calibration());
    }

    List<Case> pack = ComparisonCases.all(GOLDEN);
    Set<String> packIds = new HashSet<String>();
    for (Case comparison : pack) {
      packIds.add(comparison.id());
    }
    for (String id : ids) {
      assertFalse(packIds.contains(id), id + " is a review case, not a case of the gate's pack");
    }
    for (String id : reviewLocal) {
      assertFalse(packIds.contains(id), id + ": a local review home is out of all()");
    }
    // the required golden homes, the local homes that are not review homes, and the thirteen variants
    assertEquals(4 + plainLocal + 13, pack.size(), "all() is unchanged: eighteen cases with rent-A9");
    Set<String> names = new HashSet<String>();
    for (Case comparison : review) {
      assertTrue(names.add(comparison.referenceName(ComparisonCases.WIDTH, ComparisonCases.HEIGHT)),
          comparison.id() + ": its own reference name");
    }
  }

  /**
   * {@code readme()} is the README comparison's four homes, in order, each by day ({@link ComparisonCases#DAYLIGHT}, the
   * home's own ceiling setting) and by night (the ceiling light on), at 1920 x 1080 with the package at High, from the
   * saved camera of {@code README_CAMERAS}; none of them is in {@code all()}.
   */
  @Test
  void readme_cases_are_four_homes_by_day_and_by_night_at_1920_x_1080() throws Exception {
    List<String> homes = Arrays.asList("factory-house", "georgia", "modern-flat", "modern-office");
    assertEquals(homes, new ArrayList<String>(ComparisonCases.README_CAMERAS.keySet()), "the README's homes, in order");
    List<String> expected = new ArrayList<String>();
    for (String home : homes) {
      expected.add("readme-" + home + "-day");
      expected.add("readme-" + home + "-night");
    }
    List<Case> readme = ComparisonCases.readme(GOLDEN);
    List<String> ids = new ArrayList<String>();
    for (Case comparison : readme) {
      ids.add(comparison.id());
    }
    assertEquals(expected, ids, "the README cases, in order");

    Map<String, String> sha = new HashMap<String, String>();
    for (JsonNode entry : new ObjectMapper().readTree(GOLDEN.resolve(ComparisonCases.SCENE_LIST).toFile()).path("scenes")) {
      sha.put(entry.path("id").asText(), entry.path("sha256").asText());
    }
    Set<String> packIds = new HashSet<String>();
    for (Case comparison : ComparisonCases.all(GOLDEN)) {
      packIds.add(comparison.id());
    }
    for (Case comparison : readme) {
      String home = comparison.id().replaceAll("^readme-|-(day|night)$", "");
      boolean night = comparison.id().endsWith("-night");
      assertEquals(sha.get(home), comparison.sha256(), comparison.id() + ": the SHA-256 of golden/scenes.json");
      assertEquals(night ? ComparisonCases.NIGHT : ComparisonCases.DAYLIGHT, comparison.variant(), comparison.id());
      assertEquals(night ? Boolean.TRUE : null, comparison.ceilingLights(),
          comparison.id() + ": the ceiling light on at night, the home's own setting by day");
      assertArrayEquals(new int[] {1920, 1080}, comparison.size(), comparison.id());
      assertEquals("high", comparison.preset(), comparison.id());
      assertEquals(AbstractPhotoRenderer.Quality.HIGH, comparison.referenceQuality(), comparison.id());
      assertNotNull(comparison.savedCamera(), comparison.id());
      assertEquals(ComparisonCases.README_CAMERAS.get(home), comparison.savedCamera().label(), comparison.id());
      assertNull(comparison.view(), comparison.id());
      assertFalse(comparison.isSecondView(), comparison.id());
      assertFalse(packIds.contains(comparison.id()), comparison.id() + " is not a case of the gate's pack");
    }
    for (Case comparison : ComparisonCases.all(GOLDEN)) {
      assertNull(comparison.size(), comparison.id() + ": the pack keeps its lens's shape");
      assertEquals("standard", comparison.preset(), comparison.id() + ": the pack keeps preset standard");
      assertNull(comparison.savedCamera(), comparison.id());
    }
  }

  /** The quick pass has the same ids, the package at Draft, YafaRay at LOW and reference names of its own. */
  @Test
  void readme_low_cases_are_draft_and_low_with_their_own_reference_names() throws Exception {
    List<Case> high = ComparisonCases.readme(GOLDEN);
    List<Case> low = ComparisonCases.readme(GOLDEN, true);
    assertEquals(high.size(), low.size());
    for (int i = 0; i < low.size(); i++) {
      Case quick = low.get(i);
      Case full = high.get(i);
      assertEquals(full.id(), quick.id());
      assertEquals("draft", quick.preset(), quick.id());
      assertEquals(AbstractPhotoRenderer.Quality.LOW, quick.referenceQuality(), quick.id());
      assertArrayEquals(full.size(), quick.size(), quick.id());
      assertEquals(full.referenceName(1920, 1080) + "-qlow", quick.referenceName(1920, 1080), quick.id());
    }
  }

  /** {@code -Dsunroom.compare.readme.quality}: high by default, low, and nothing else. */
  @Test
  void readme_quality_is_high_or_low_and_refuses_another_value() {
    assertFalse(ComparisonWinTest.readmeLow(null));
    assertFalse(ComparisonWinTest.readmeLow("high"));
    assertTrue(ComparisonWinTest.readmeLow("low"));
    String message = assertThrows(IllegalArgumentException.class, () -> ComparisonWinTest.readmeLow("medium"))
        .getMessage();
    assertTrue(message.contains("sunroom.compare.readme.quality") && message.contains("high") && message.contains("low"),
        message);
  }

  /** YafaRay's configured samples go by the lens: the Depth of field lens has its own. SunFlow has none recorded. */
  @Test
  void reference_samples_per_pixel_follow_the_quality_and_the_lens() {
    assertEquals(Integer.valueOf(8), ComparisonWinTest.samplesPerPixel(ReferenceRenderer.Engine.YAFARAY,
        AbstractPhotoRenderer.Quality.HIGH, Camera.Lens.PINHOLE));
    assertEquals(Integer.valueOf(0), ComparisonWinTest.samplesPerPixel(ReferenceRenderer.Engine.YAFARAY,
        AbstractPhotoRenderer.Quality.LOW, Camera.Lens.PINHOLE));
    assertEquals(Integer.valueOf(16), ComparisonWinTest.samplesPerPixel(ReferenceRenderer.Engine.YAFARAY,
        AbstractPhotoRenderer.Quality.HIGH, Camera.Lens.NORMAL));
    assertEquals(Integer.valueOf(2), ComparisonWinTest.samplesPerPixel(ReferenceRenderer.Engine.YAFARAY,
        AbstractPhotoRenderer.Quality.LOW, Camera.Lens.NORMAL));
    assertNull(ComparisonWinTest.samplesPerPixel(ReferenceRenderer.Engine.SUNFLOW,
        AbstractPhotoRenderer.Quality.HIGH, Camera.Lens.PINHOLE));
  }

  /** A README case of a home with no camera chosen fails when applied, naming the table and the home's points of view. */
  @Test
  void readme_case_without_a_chosen_camera_fails_saying_so() throws Exception {
    Case unchosen = Case.atSavedCamera("readme-x-day", Paths.get("x.sh3d"), NO_HASH, ComparisonCases.DAYLIGHT, null,
        new ComparisonCases.SavedCamera(null), 1280, 720, "high");
    String message = assertThrows(IllegalStateException.class, () -> WinTestKit.onEdt(() -> {
      Home clone = homeWithPointsOfView();
      return unchosen.applyTo(clone);
    })).getMessage();
    assertTrue(message.contains("readme-x-day") && message.contains("README_CAMERAS") && message.contains("Kitchen")
        && message.contains("Garden"), message);
  }

  /**
   * A saved camera goes to the stored point of view of its name as SH3D's Go to point of view does: a stored observer
   * view moves the observer camera, with its time and lens, and makes it the home's camera; a stored top view the top
   * camera. {@code daylight} keeps the camera's time when the sun is at least 15 degrees high then, else sets 14:00 on its
   * date; night sets 23:00 on it, and the README's night has the ceiling light on.
   */
  @Test
  void readme_saved_camera_goes_to_the_point_of_view_and_sets_the_readme_day_or_night() throws Exception {
    Object[] kitchen = applySaved("Kitchen", ComparisonCases.DAYLIGHT, null);
    assertEquals(Boolean.TRUE, kitchen[0], "the observer camera is the home's camera");
    assertArrayEquals(new float[] {300, 120, 160, 1.0f, 0.1f, 1.1f}, (float[]) kitchen[1], 1e-5f, "at the view");
    assertEquals(Camera.Lens.NORMAL, kitchen[2], "with the view's lens");
    assertEquals(wallClock(2026, Calendar.JUNE, 21, 12, 30), ((Long) kitchen[3]).longValue(),
        "the sun is high at the view's own time: kept");

    Object[] garden = applySaved("Garden", ComparisonCases.DAYLIGHT, null);
    assertEquals(Boolean.TRUE, garden[0]);
    assertEquals(wallClock(2026, Calendar.JUNE, 21, 14, 0), ((Long) garden[3]).longValue(),
        "the sun is below 15 degrees at the view's own time (03:10): 14:00 on its date");

    Object[] night = applySaved("Kitchen", ComparisonCases.NIGHT, Boolean.TRUE);
    assertEquals(wallClock(2026, Calendar.JUNE, 21, 23, 0), ((Long) night[3]).longValue(), "night: 23:00 on its date");
    assertEquals(ComparisonCases.CEILING_LIGHT_ON, ((Integer) night[4]).intValue(), "the ceiling light on");

    Object[] aerial = applySaved("Aerial", ComparisonCases.DAYLIGHT, null);
    assertEquals(Boolean.FALSE, aerial[0], "a stored top view makes the top camera the home's camera");
    assertArrayEquals(new float[] {500, 900, 800, 3.0f, 0.7f, 1.0f}, (float[]) aerial[1], 1e-5f);

    Object[] home = applySaved(ComparisonCases.SavedCamera.HOME_CAMERA, ComparisonCases.DAYLIGHT, null);
    assertEquals(Boolean.TRUE, home[0], "the home camera is the home's camera as saved, its observer camera");
    float[] observer = WinTestKit.onEdt(() -> pose(homeWithPointsOfView().getObserverCamera()));
    assertArrayEquals(observer, (float[]) home[1], 1e-5f, "where the home's observer camera was saved");

    String unknown = assertThrows(IllegalStateException.class, () -> applySaved("Cellar", ComparisonCases.DAYLIGHT,
        null)).getMessage();
    assertTrue(unknown.contains("Cellar") && unknown.contains("Kitchen"), unknown);
  }

  /**
   * The saved camera's label is part of a README case's reference name; the reference names of every other case are
   * as before (Plan 2's, and a view's {@code -v<digest>}).
   */
  @Test
  void readme_reference_name_carries_the_saved_camera() throws IOException {
    Case kitchen = Case.atSavedCamera("readme-x-day", Paths.get("x.sh3d"), NO_HASH, ComparisonCases.DAYLIGHT, null,
        new ComparisonCases.SavedCamera("Kitchen"), 1280, 720, "high");
    Case garden = Case.atSavedCamera("readme-x-day", Paths.get("x.sh3d"), NO_HASH, ComparisonCases.DAYLIGHT, null,
        new ComparisonCases.SavedCamera("Garden"), 1280, 720, "high");
    assertTrue(kitchen.referenceName(1280, 720).startsWith("readme-x-day-000000000000-1280x720-daylight-home-c"),
        kitchen.referenceName(1280, 720));
    assertNotEquals(kitchen.referenceName(1280, 720), garden.referenceName(1280, 720));
    Case plain = new Case("x", Paths.get("x.sh3d"), NO_HASH, ComparisonCases.DAY, null);
    assertEquals("x-000000000000-1024x768-day-home", plain.referenceName(1024, 768), "Plan 2's names are unchanged");
  }

  /**
   * {@code candidates()} has, for each README home in order, one case per camera its file saves: its own camera, its
   * observer camera when it was saved from its top camera, then its stored points of view; {@code cand-<home>-<n>} by
   * the README's day, the home's own ceiling setting, at 640 x 360 with the package at Draft.
   */
  @Test
  void readme_candidates_are_every_camera_each_home_saves() throws Exception {
    for (Case readme : ComparisonCases.readme(GOLDEN)) {
      // modern-flat is a required golden home; the other three are optional, and a fresh checkout has none of them
      if (!readme.id().startsWith("readme-modern-flat-")) {
        assumeTrue(Files.isRegularFile(readme.homeFile()),
            readme.homeFile().getFileName() + " is missing: run golden/fetch.py --all");
      }
    }
    List<Case> candidates = ComparisonCases.candidates(GOLDEN);
    List<String> expected = new ArrayList<String>();
    List<String> labels = new ArrayList<String>();
    for (Case readme : ComparisonCases.readme(GOLDEN)) {
      if (readme.isNight()) {
        continue;
      }
      String home = readme.id().replaceAll("^readme-|-day$", "");
      Home read = new HomeFileRecorder(0, false, null, false, true).readHome(readme.homeFile().toString());
      List<String> saved = ComparisonCases.savedCameraLabels(read);
      assertEquals(ComparisonCases.SavedCamera.HOME_CAMERA, saved.get(0), home + ": its own camera first");
      assertEquals(read.getCamera() != read.getObserverCamera(),
          saved.contains(ComparisonCases.SavedCamera.OBSERVER_CAMERA),
          home + ": its observer camera when saved from the top");
      assertEquals(read.getStoredCameras().size(), saved.size() - (saved.contains("observer camera") ? 2 : 1),
          home + ": every stored point of view");
      for (int n = 1; n <= saved.size(); n++) {
        expected.add("cand-" + home + "-" + n);
      }
      labels.addAll(saved);
    }
    List<String> ids = new ArrayList<String>();
    List<String> found = new ArrayList<String>();
    for (Case candidate : candidates) {
      ids.add(candidate.id());
      found.add(candidate.savedCamera().label());
      assertEquals(ComparisonCases.DAYLIGHT, candidate.variant(), candidate.id());
      assertNull(candidate.ceilingLights(), candidate.id());
      assertArrayEquals(new int[] {640, 360}, candidate.size(), candidate.id());
      assertEquals("draft", candidate.preset(), candidate.id());
    }
    assertEquals(expected, ids, "the candidates, in order");
    assertEquals(labels, found, "each candidate's camera");
  }

  /** The labels of a home's saved cameras: its own, its observer camera when saved from the top, its stored views. */
  @Test
  void readme_saved_camera_labels_in_order() throws Exception {
    List<String> observer = WinTestKit.onEdt(() -> ComparisonCases.savedCameraLabels(homeWithPointsOfView()));
    assertEquals(Arrays.asList("home camera", "Kitchen", "Garden", "Aerial"), observer);
    List<String> top = WinTestKit.onEdt(() -> {
      Home home = homeWithPointsOfView();
      home.setCamera(home.getTopCamera());
      return ComparisonCases.savedCameraLabels(home);
    });
    assertEquals(Arrays.asList("home camera", "observer camera", "Kitchen", "Garden", "Aerial"), top);
  }

  /** {@link #homeWithPointsOfView}'s clone with the stored camera {@code label} applied by a README-style case. */
  private static Object[] applySaved(String label, String variant, Boolean ceiling) throws Exception {
    Case saved = Case.atSavedCamera("readme-x-" + variant, Paths.get("x.sh3d"), NO_HASH, variant, ceiling,
        new ComparisonCases.SavedCamera(label), 1280, 720, "high");
    return WinTestKit.onEdt(() -> {
      Home clone = homeWithPointsOfView();
      saved.applyTo(clone);
      Camera camera = clone.getCamera();
      return new Object[] {camera == clone.getObserverCamera(), pose(camera), camera.getLens(), camera.getTime(),
          clone.getEnvironment().getCeillingLightColor()};
    });
  }

  /**
   * {@link #homeWithStoredCamera} in Paris, its camera at noon on 21 June 2026, with three stored points of view:
   * {@code Kitchen} (an observer view through the Depth of field lens at 12:30), {@code Garden} (an observer view at
   * 03:10, the sun below the horizon) and {@code Aerial} (a top view).
   */
  private static Home homeWithPointsOfView() {
    Home home = homeWithStoredCamera();
    Compass compass = home.getCompass();
    compass.setLatitude((float) Math.toRadians(48.8667));
    compass.setLongitude((float) Math.toRadians(2.3333));
    compass.setTimeZone("Europe/Paris");
    home.getObserverCamera().setTime(wallClock(2026, Calendar.JUNE, 21, 12, 0));
    ObserverCamera kitchen = new ObserverCamera(300, 120, 160, 1.0f, 0.1f, 1.1f);
    kitchen.setTime(wallClock(2026, Calendar.JUNE, 21, 12, 30));
    kitchen.setLens(Camera.Lens.NORMAL);
    kitchen.setName("Kitchen");
    ObserverCamera garden = new ObserverCamera(100, 900, 170, 2.0f, 0f, 1.2f);
    garden.setTime(wallClock(2026, Calendar.JUNE, 21, 3, 10));
    garden.setName("Garden");
    Camera aerial = new Camera(500, 900, 800, 3.0f, 0.7f, 1.0f);
    aerial.setTime(wallClock(2026, Calendar.JUNE, 21, 12, 0));
    aerial.setName("Aerial");
    home.setStoredCameras(Arrays.asList(kitchen, garden, aerial));
    return home;
  }

  /** A camera time as SH3D stores it: the compass zone's wall clock read in a UTC calendar (Camera:291-303). */
  private static long wallClock(int year, int month, int day, int hour, int minute) {
    Calendar calendar = new GregorianCalendar(TimeZone.getTimeZone("UTC"));
    calendar.clear();
    calendar.set(year, month, day, hour, minute, 0);
    return calendar.getTimeInMillis();
  }

  /** The lens of one of {@link #LENS_CASES}: Depth of field is SH3D's NORMAL lens. */
  private static Camera.Lens lensOf(String id) {
    return "example7-dof".equals(id) ? Camera.Lens.NORMAL : Camera.Lens.SPHERICAL;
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

  /**
   * {@code -Dsunroom.compare.exportOverrides} (ruling R9): the pairs read in order, spaces ignored, an empty spec naming
   * none, and {@code case.json}'s block holds each value as a number.
   */
  @Test
  @Tag("BL-135")
  void BL_135_export_overrides_are_read_in_order() {
    assertEquals(Collections.emptyMap(), ComparisonWinTest.exportOverrides(""));
    Map<String, String> read = ComparisonWinTest.exportOverrides(" roughnessFloor = 0 , sky.textureGain=1 ");
    assertEquals(Arrays.asList("roughnessFloor", "sky.textureGain"), new ArrayList<String>(read.keySet()));
    assertEquals("0", read.get("roughnessFloor"));
    Map<String, Object> block = ComparisonWinTest.exportOverridesBlock(read);
    assertEquals(0.0, ((Double) block.get("roughnessFloor")).doubleValue(), 0);
    assertEquals(1.0, ((Double) block.get("sky.textureGain")).doubleValue(), 0);
  }

  /** An unknown key, a value that is no number, a pair that is no KEY=VALUE and a key named twice fail, key named. */
  @Test
  @Tag("BL-135")
  void BL_135_export_overrides_fail_naming_the_key() {
    String unknown = assertThrows(IllegalStateException.class,
        () -> ComparisonWinTest.exportOverrides("roughnessFloo=0")).getMessage();
    assertTrue(unknown.contains("roughnessFloo"), unknown);
    String notANumber = assertThrows(IllegalStateException.class,
        () -> ComparisonWinTest.exportOverrides("roughnessFloor=low")).getMessage();
    assertTrue(notANumber.contains("roughnessFloor") && notANumber.contains("low"), notANumber);
    String noValue = assertThrows(IllegalArgumentException.class,
        () -> ComparisonWinTest.exportOverrides("roughnessFloor=")).getMessage();
    assertTrue(noValue.contains("roughnessFloor="), noValue);
    String twice = assertThrows(IllegalArgumentException.class,
        () -> ComparisonWinTest.exportOverrides("roughnessFloor=0,roughnessFloor=1")).getMessage();
    assertTrue(twice.contains("roughnessFloor") && twice.contains("twice"), twice);
  }

  /** A tunable that static code reads is refused: an overridden config would not reach it. */
  @Test
  @Tag("BL-135")
  void BL_135_export_overrides_refuse_the_tunables_static_code_reads() {
    for (String key : new String[] {"lightUnits.kPoint_W", "ceilingLight.radius_m"}) {
      String message = assertThrows(IllegalArgumentException.class,
          () -> ComparisonWinTest.exportOverrides(key + "=1")).getMessage();
      assertTrue(message.contains(key) && message.contains("static"), message);
    }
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
