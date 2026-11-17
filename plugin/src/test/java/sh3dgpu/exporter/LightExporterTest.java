// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.eteks.sweethome3d.model.CatalogLight;
import com.eteks.sweethome3d.model.HomeLight;
import com.eteks.sweethome3d.model.Level;
import com.eteks.sweethome3d.model.LightSource;
import com.eteks.sweethome3d.model.PieceOfFurniture;
import com.eteks.sweethome3d.tools.URLContent;
import java.net.MalformedURLException;
import java.net.URL;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import javax.media.j3d.Transform3D;
import javax.vecmath.Vector3f;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

/**
 * Point lights in watts (T1, G15, G16, G19): which lights are exported, where each source sits and what power,
 * colour and radius it gets. Lights are model objects and the transform source is a fake (identity plus the light's
 * translation), because the real one loads models through Java 3D (ModelLightTransformsWinTest, on Windows).
 */
class LightExporterTest {
  private static final int HOME_LIGHT_COLOR = 0xD0D0D0;
  private static final double TIGHT = 1e-9;
  private static final LightSource CENTRE_SOURCE = new LightSource(0.5f, 0.5f, 0.5f, 0xFFFFFF);

  /**
   * Identity plus the light's translation: a source at the light's normalised centre (0, 0, 0) lands on the light's
   * centre, (x, ground elevation + height / 2, y) in Java 3D axes.
   */
  private static final LightTransformSource FAKE_TRANSFORMS = new LightTransformSource() {
    @Override
    public Transform3D sourceTransform(HomeLight light, LightSource source) {
      Transform3D transform = new Transform3D();
      transform.setTranslation(
          new Vector3f(light.getX(), light.getGroundElevation() + light.getHeight() / 2, light.getY()));
      return transform;
    }
  };

  // ---- helpers ----

  /** A 40 cm cube light at plan (100, 200), standing on the floor, on no level, with the given sources and power. */
  private static HomeLight light(String id, float power, LightSource... sources) {
    try {
      URLContent unused = new URLContent(new URL("file:/nowhere.obj"));   // never loaded: nothing here reads the model
      CatalogLight catalog = new CatalogLight(id, "lamp", null, unused, unused, 40, 40, 40, 0, true,
          new LightSource[0], PieceOfFurniture.IDENTITY_ROTATION, null, true, null, null);
      HomeLight light = new HomeLight(id, catalog);
      light.setX(100);
      light.setY(200);
      light.setPower(power);
      light.setLightSources(sources);
      return light;
    } catch (MalformedURLException e) {
      throw new AssertionError(e);
    }
  }

  private static List<PointSource> export(ExportReport report, HomeLight... lights) {
    return LightExporter.export(Arrays.asList(lights), HOME_LIGHT_COLOR, FAKE_TRANSFORMS, report);
  }

  // ---- which lights ----

  @Test
  @Tag("AC-11-1")
  void AC_11_1_offLightIsNotExported() {
    ExportReport report = new ExportReport();

    List<PointSource> points = export(report, light("off", 0f, CENTRE_SOURCE));

    assertTrue(points.isEmpty(), "power 0 is no contribution (AC-11-1)");
  }

  @Test
  @Tag("AC-11-1")
  void AC_11_1_aLightWithPositivePowerIsExported() {
    List<PointSource> points = export(new ExportReport(), light("on", 0.5f, CENTRE_SOURCE));

    assertEquals(1, points.size());
  }

  @Test
  @Tag("AC-18-1")
  void AC_18_1_lampOnALevelThatIsNotViewableAndVisibleIsSkippedAndCounted() {
    // PR:366-367 tests Level.isViewableAndVisible(): either flag off hides the level's lights (G15).
    for (boolean[] flags : new boolean[][] {{true, false}, {false, true}, {false, false}}) {
      Level level = new Level("upstairs", 250, 12, 250);
      level.setViewable(flags[0]);
      level.setVisible(flags[1]);
      HomeLight lamp = light("hidden", 0.5f, CENTRE_SOURCE);
      lamp.setLevel(level);
      ExportReport report = new ExportReport();

      List<PointSource> points = export(report, lamp);

      String which = "viewable " + flags[0] + ", visible " + flags[1];
      assertTrue(points.isEmpty(), which + ": no light is exported");
      assertEquals(1, report.get("G15", "skippedLights"), which);
    }
  }

  @Test
  @Tag("AC-18-1")
  void AC_18_1_lampOnAViewableVisibleLevelIsExportedAtTheLevelsElevation() {
    Level level = new Level("upstairs", 250, 12, 250);
    HomeLight lamp = light("upstairs", 0.5f, CENTRE_SOURCE);
    lamp.setLevel(level);
    ExportReport report = new ExportReport();

    List<PointSource> points = export(report, lamp);

    assertEquals(1, points.size());
    assertEquals(0, report.get("G15", "skippedLights"));
    assertEquals((250 + 20) / 100.0, points.get(0).position()[2], TIGHT, "level elevation + height / 2, in metres");
  }

  @Test
  @Tag("AC-18-1")
  void AC_18_1_hiddenLevelCountsOnlyLightsThatWouldHaveBeenExported() {
    Level hidden = new Level("upstairs", 250, 12, 250);
    hidden.setVisible(false);
    HomeLight off = light("off", 0f, CENTRE_SOURCE);
    off.setLevel(hidden);
    ExportReport report = new ExportReport();

    export(report, off);

    assertEquals(0, report.get("G15", "skippedLights"), "a light that is off anyway is not a skipped light");
  }

  @Test
  @Tag("AC-11-2")
  void AC_11_2_lightsWithLightSourceMaterialNamesExportNoPointSourcesAndAreCounted() {
    HomeLight shapeLamp = light("shape", 0.5f, CENTRE_SOURCE);
    shapeLamp.setLightSourceMaterialNames(new String[] {"bulb"});
    ExportReport report = new ExportReport();

    List<PointSource> points = export(report, shapeLamp);

    assertTrue(points.isEmpty(), "point and mesh emission are exclusive (G16)");
    assertEquals(1, report.get("G16", "lightsWithoutPointSources"));
  }

  @Test
  void skippedAndExportedLightsAreCountedSeparatelyInOneCall() {
    HomeLight hiddenLamp = light("hidden", 0.5f, CENTRE_SOURCE);
    Level hidden = new Level("upstairs", 250, 12, 250);
    hidden.setVisible(false);
    hiddenLamp.setLevel(hidden);
    HomeLight shapeLamp = light("shape", 0.5f, CENTRE_SOURCE);
    shapeLamp.setLightSourceMaterialNames(new String[] {"bulb"});
    ExportReport report = new ExportReport();

    List<PointSource> points = export(report, light("a", 0.5f, CENTRE_SOURCE), hiddenLamp, shapeLamp,
        light("b", 1f, CENTRE_SOURCE), light("off", 0f, CENTRE_SOURCE));

    assertEquals(Arrays.asList("a", "b"), Arrays.asList(points.get(0).objectId(), points.get(1).objectId()),
        "input order");
    assertEquals(2, points.size());
    assertEquals(1, report.get("G15", "skippedLights"));
    assertEquals(1, report.get("G16", "lightsWithoutPointSources"));
  }

  @Test
  void noLightsExportNothing() {
    assertTrue(LightExporter.export(Collections.<HomeLight>emptyList(), HOME_LIGHT_COLOR, FAKE_TRANSFORMS,
        new ExportReport()).isEmpty());
  }

  // ---- radius ----

  @Test
  void aSourceWithoutADiameterGetsSh3dsDefaultRadiusOfThreePointTwoFiveCentimetres() {
    List<PointSource> points = export(new ExportReport(), light("default", 0.5f, CENTRE_SOURCE));

    assertEquals(0.0325, points.get(0).radius_m(), 1e-12, "PR:1440-1444: 3.25 cm");
  }

  @Test
  void aSourceWithADiameterGetsDiameterTimesWidthOverTwo() {
    // Diameter is a fraction of the light's width: 0.5 * 40 cm / 2 = 10 cm.
    List<PointSource> points = export(new ExportReport(),
        light("sized", 0.5f, new LightSource(0.5f, 0.5f, 0.5f, 0xFFFFFF, 0.5f)));

    assertEquals(0.1, points.get(0).radius_m(), 1e-7, "PR:1440-1444: diameter * width / 2, in metres");
  }

  @Test
  void aSourceWithAZeroDiameterGetsTheDefaultRadiusAndIsCounted() {
    ExportReport report = new ExportReport();

    List<PointSource> points = export(report, light("flat", 0.5f, new LightSource(0.5f, 0.5f, 0.5f, 0xFFFFFF, 0f)),
        light("fine", 0.5f, CENTRE_SOURCE));

    assertEquals(0.0325, points.get(0).radius_m(), 1e-12, "the contract wants radius_m > 0: SH3D's default instead");
    assertEquals(1, report.get("T1", "defaultedRadii"), "only the source with no size");
  }

  // ---- power above SH3D's range ----

  @Test
  void aPowerAboveOneIsClampedToOneAndCounted() {
    ExportReport report = new ExportReport();

    List<PointSource> points = export(report, light("over", 1.5f, CENTRE_SOURCE, CENTRE_SOURCE),
        light("full", 1f, CENTRE_SOURCE));

    assertEquals(3, points.size());
    for (PointSource point : points) {
      assertEquals(1, point.sh3dPower(), 0, "the contract's sh3dPower is at most 1 (SH3D's dialog stops at 100 %)");
      assertEquals(LightUnits.pointPower_W(1f), point.power_W(), 0);
    }
    assertEquals(1, report.get("T1", "clampedPowers"), "one light, counted once");
  }

  // ---- position (G19) ----

  @Test
  void sourceAtTheNormalisedCentreSitsAtTheLightsCentre() {
    HomeLight lamp = light("centre", 0.5f, CENTRE_SOURCE);
    lamp.setElevation(30);

    List<PointSource> points = export(new ExportReport(), lamp);

    // Plan (100, 200) cm, centre 30 + 20 = 50 cm up: C = (x, -y, z) / 100 (G19: (0.5, 0.5, 0.5) is the middle).
    assertArrayEquals(new double[] {1.0, -2.0, 0.5}, points.get(0).position(), TIGHT);
  }

  @Test
  void sourceLocationIsNormalisedAsXMinusHalfZMinusHalfHalfMinusY() {
    // Normalised (x, y, z) = (1, 0, 0.5): Java 3D offset (x - 0.5, z - 0.5, 0.5 - y) = (0.5, 0, 0.5) cm from the
    // fake's translation, so C moves by (+0.5, -0.5, 0) / 100 from the light's centre (PR:1446-1448).
    HomeLight lamp = light("offset", 0.5f, new LightSource(1f, 0f, 0.5f, 0xFFFFFF));

    List<PointSource> points = export(new ExportReport(), lamp);

    assertArrayEquals(new double[] {1.0 + 0.005, -2.0 - 0.005, 0.2}, points.get(0).position(), 1e-7);
  }

  // ---- power, colour, identity ----

  @Test
  @Tag("AC-11-3")
  void AC_11_3_everySourceOfALampGetsTheFullPowerOfTheLamp() {
    HomeLight lamp = light("three", 0.5f, CENTRE_SOURCE, CENTRE_SOURCE, CENTRE_SOURCE);

    List<PointSource> points = export(new ExportReport(), lamp);

    assertEquals(3, points.size());
    for (int i = 0; i < 3; i++) {
      assertEquals(LightUnits.pointPower_W(0.5f), points.get(i).power_W(), 0, "each source, as in PR:1410-1413");
      assertEquals(i, points.get(i).sourceIndex(), "index in the light's source array");
      assertEquals("three", points.get(i).objectId());
      assertEquals(0.5, points.get(i).sh3dPower(), 0);
    }
  }

  @Test
  void sourceIndexIsThePositionInTheLightsOwnArray() {
    HomeLight lamp = light("mixed", 0.5f, CENTRE_SOURCE, new LightSource(0.1f, 0.1f, 0.1f, 0x112233), CENTRE_SOURCE);

    List<PointSource> points = export(new ExportReport(), lamp);

    assertEquals(Arrays.asList(0, 1, 2), Arrays.asList(points.get(0).sourceIndex(), points.get(1).sourceIndex(),
        points.get(2).sourceIndex()));
  }

  @Test
  @Tag("AC-11-3")
  void AC_11_3_powerAndColourComeFromLightUnitsAndTheHomeLightColor() {
    int sourceColor = 0xAA9770;
    HomeLight lamp = light("warm", 0.8f, new LightSource(0.5f, 0.5f, 0.5f, sourceColor));

    List<PointSource> points = LightExporter.export(Collections.singletonList(lamp), 0xFFFFFF, FAKE_TRANSFORMS,
        new ExportReport());

    PointSource point = points.get(0);
    assertEquals(LightUnits.pointPower_W(0.8f), point.power_W(), 0);
    assertArrayEquals(LightUnits.pointColor(sourceColor, 0xFFFFFF), point.color(), 0f);
    assertEquals(0.8f, point.sh3dPower(), 0);
  }

  // ---- a transform source that cannot place a light ----

  @Test
  void aSourceTheTransformSourceCannotPlaceIsSkippedAndCounted() {
    LightTransformSource noModel = new LightTransformSource() {
      @Override
      public Transform3D sourceTransform(HomeLight light, LightSource source) {
        return null;   // the model failed to load: SH3D ignores the light (PR:427-429)
      }
    };
    ExportReport report = new ExportReport();

    List<PointSource> points = LightExporter.export(Collections.singletonList(light("lost", 0.5f, CENTRE_SOURCE,
        CENTRE_SOURCE)), HOME_LIGHT_COLOR, noModel, report);

    assertTrue(points.isEmpty());
    assertEquals(2, report.get("G17", "unplacedSources"));
  }

  // ---- PointSource ----

  @Test
  void withNodeReturnsACopyCarryingTheGltfNodeIndex() {
    PointSource point = export(new ExportReport(), light("p", 0.5f, CENTRE_SOURCE)).get(0);

    PointSource placed = point.withNode(7);

    assertEquals(-1, point.node(), "not placed until the exporter writes the node");
    assertEquals(7, placed.node());
    assertEquals(point.objectId(), placed.objectId());
    assertArrayEquals(point.position(), placed.position(), 0);
    assertEquals(point.power_W(), placed.power_W(), 0);
    assertArrayEquals(point.color(), placed.color(), 0f);
  }
}
