// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.CatalogTexture;
import com.eteks.sweethome3d.model.Compass;
import com.eteks.sweethome3d.model.HomeTexture;
import com.eteks.sweethome3d.model.ObserverCamera;
import com.eteks.sweethome3d.tools.URLContent;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.File;
import java.io.IOException;
import java.net.URL;
import java.util.Calendar;
import java.util.Collections;
import java.util.GregorianCalendar;
import java.util.TimeZone;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

/**
 * Sun and sky of docs/scene-contract.md section 7 (G11, G12, T4, T5): the compass block, the sun direction in the
 * contract frame, the night threshold TH-11 and the sky mode. The compass is the example home's (latitude and time
 * zone of schema/examples/example-home.sh3d_render.json). Compass, cameras and textures are model classes, so this runs
 * headless in WSL.
 */
class SunSkyTest {
  private static final ObjectMapper JSON = new ObjectMapper();
  private static final double LATITUDE_DEG = 31.95;
  private static final double LONGITUDE_DEG = 35.93;
  private static final String TIME_ZONE = "Asia/Amman";
  private static final int DEFAULT_LIGHT_COLOR = 0xD0D0D0;
  private static final int GROUND_COLOR = 0x808080;
  private static final double TIGHT = 1e-6;

  private final ExportConfig config = ExportConfig.load();

  // ---- helpers ----

  private static double threshold(String id) throws IOException {
    return JSON.readTree(new File(System.getProperty("sunroom.configDir"), "thresholds.json"))
        .get("thresholds").get(id).get("value").asDouble();
  }

  private static double tunable(String group, String name) throws IOException {
    return JSON.readTree(new File(System.getProperty("sunroom.configDir"), "tunables.json"))
        .get(group).get(name).asDouble();
  }

  /** The aerial (top) camera at this camera time. */
  private static Camera topCamera(long time) {
    Camera camera = new Camera(0, 0, 1000, 0, (float) Math.PI / 4, (float) Math.toRadians(63));
    camera.setTime(time);
    return camera;
  }

  /** The virtual visitor at this camera time. */
  private static Camera observerCamera(long time) {
    Camera camera = new ObserverCamera(0, 0, 170, 0, 0, (float) Math.toRadians(63));
    camera.setTime(time);
    return camera;
  }

  /** A sky texture as SH3D's 3D view dialog makes it, with this X offset; its image is never read here. */
  private static HomeTexture skyTexture(float xOffset) throws IOException {
    CatalogTexture cloudy = new CatalogTexture("Cloudy", new URLContent(new URL("file:/cloudy.jpg")), 100, 27.6f);
    return new HomeTexture(cloudy, xOffset, 0, 0, 1, true);
  }

  private static Compass compass(double latitudeDeg, double longitudeDeg, float northDirection) {
    Compass compass = new Compass(0, 0, 100);
    compass.setLatitude((float) Math.toRadians(latitudeDeg));
    compass.setLongitude((float) Math.toRadians(longitudeDeg));
    compass.setTimeZone(TIME_ZONE);
    compass.setNorthDirection(northDirection);
    return compass;
  }

  private static Compass exampleCompass() {
    return compass(LATITUDE_DEG, LONGITUDE_DEG, 0);
  }

  /**
   * A camera time: SH3D stores the wall-clock time of the compass's time zone as if it were UTC
   * (Camera.convertTimeToTimeZone, Camera:291-306), so the fields below are the local date and time.
   */
  private static long localTime(int year, int month, int day, int hour, int minute) {
    Calendar calendar = new GregorianCalendar(TimeZone.getTimeZone("UTC"));
    calendar.clear();
    calendar.set(year, month - 1, day, hour, minute, 0);
    return calendar.getTimeInMillis();
  }

  private static double length(double[] v) {
    return Math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
  }

  /** sRGB to linear, written out here so the test does not lean on AxisConvention. */
  private static double lin(double c) {
    return c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
  }

  /** The sun and sky of the top camera at {@code time}, the home without a sky texture. */
  private SunSkyInfo at(Compass compass, long time) {
    return SunSky.compute(compass, topCamera(time), null, DEFAULT_LIGHT_COLOR, GROUND_COLOR, config);
  }

  // ---- day and night ----

  @Test
  @Tag("AC-12-2")
  void AC_12_2_midnightInDecemberDisablesTheSunAndTheSky() {
    SunSkyInfo midnight = at(exampleCompass(), localTime(2026, 12, 21, 0, 0));

    assertFalse(midnight.sunEnabled(), "the sun is far below the horizon");
    assertEquals("none", midnight.skyMode());
    assertTrue(midnight.elevationDeg() < -30, "elevation " + midnight.elevationDeg());
  }

  @Test
  @Tag("AC-12-2")
  void AC_12_2_noonInJuneEnablesTheSunAndAPhysicalSky() {
    SunSkyInfo noon = at(exampleCompass(), localTime(2026, 6, 21, 12, 0));

    assertTrue(noon.sunEnabled());
    assertEquals("physical", noon.skyMode());
    assertEquals(1, length(noon.direction()), 1e-4, "unit length (schema: within 1e-4)");
    assertTrue(noon.direction()[2] > 0, "the sun is above the horizon, Z up: " + noon.direction()[2]);
    assertTrue(noon.elevationDeg() > 70 && noon.elevationDeg() <= 90, "elevation " + noon.elevationDeg());
    assertEquals(Math.sin(Math.toRadians(noon.elevationDeg())), noon.direction()[2], 1e-5,
        "Z of the direction is sin(elevation)");
  }

  @Test
  @Tag("AC-12-2")
  void AC_12_2_theSunSwitchesOffWhenSineOfElevationFallsBelowTh11NotAtTheHorizon() throws IOException {
    double th11 = threshold("TH-11");
    Compass compass = exampleCompass();
    int twilight = 0;
    int dark = 0;

    for (int minutes = 0; minutes < 24 * 60; minutes += 10) {
      long time = localTime(2026, 6, 21, minutes / 60, minutes % 60);
      float elevation = compass.getSunElevation(toCompassTime(time, compass));
      SunSkyInfo info = at(compass, time);

      assertEquals(Math.sin(elevation) > th11, info.sunEnabled(),
          "at minute " + minutes + ", sin(el) " + Math.sin(elevation));
      assertEquals(info.sunEnabled() ? "physical" : "none", info.skyMode(), "sky mode at minute " + minutes);
      if (info.sunEnabled() && elevation < 0) {
        twilight++;   // below the horizon, still on: SunFlow keeps the sun until sin(el) = TH-11 (PR:525)
      }
      if (!info.sunEnabled()) {
        dark++;
      }
    }
    assertTrue(twilight > 0, "the scan found no twilight step: the threshold is not what keeps the sun on");
    assertTrue(dark > 0, "the scan found no night step");
  }

  private static long toCompassTime(long time, Compass compass) {
    return com.eteks.sweethome3d.model.Camera.convertTimeToTimeZone(time, compass.getTimeZone());
  }

  // ---- the sky texture (G11) ----

  @Test
  @Tag("AC-12-3")
  void AC_12_3_theObserverCameraWithASkyTextureHasTheTextureSkyByDayAndAtNight() throws IOException {
    Compass compass = exampleCompass();
    HomeTexture texture = skyTexture(0.4f);

    SunSkyInfo noon = SunSky.compute(compass, observerCamera(localTime(2026, 6, 21, 12, 0)), texture,
        DEFAULT_LIGHT_COLOR, GROUND_COLOR, config);
    SunSkyInfo midnight = SunSky.compute(compass, observerCamera(localTime(2026, 12, 21, 0, 0)), texture,
        DEFAULT_LIGHT_COLOR, GROUND_COLOR, config);

    assertEquals("texture", noon.skyMode(), "PR:218, 268: the observer camera with a sky texture");
    assertTrue(noon.sunEnabled(), "the sun is kept with the texture");
    assertEquals("texture", midnight.skyMode(), "SunFlow shows the sky texture at night too");
    assertFalse(midnight.sunEnabled());
    for (SunSkyInfo info : new SunSkyInfo[] {noon, midnight}) {
      assertEquals(0.4, info.skyTextureXOffset(), 1e-7, "SH3D's X offset");
      assertEquals(tunable("sky", "textureGain"), info.skyTextureGain(), 0, "sky.textureGain of the tunables");
    }
  }

  @Test
  @Tag("AC-12-3")
  void AC_12_3_theTopCameraKeepsThePhysicalSkyWhateverTheTexture() throws IOException {
    Compass compass = exampleCompass();
    long noon = localTime(2026, 6, 21, 12, 0);

    SunSkyInfo top = SunSky.compute(compass, topCamera(noon), skyTexture(0.4f), DEFAULT_LIGHT_COLOR, GROUND_COLOR,
        config);
    SunSkyInfo observerWithoutTexture = SunSky.compute(compass, observerCamera(noon), null, DEFAULT_LIGHT_COLOR,
        GROUND_COLOR, config);
    SunSkyInfo topAtNight = SunSky.compute(compass, topCamera(localTime(2026, 12, 21, 0, 0)), skyTexture(0.4f),
        DEFAULT_LIGHT_COLOR, GROUND_COLOR, config);

    assertEquals("physical", top.skyMode(), "PR:218, 268: the top camera uses the sun and sky");
    assertEquals("physical", observerWithoutTexture.skyMode(), "no texture to use");
    assertEquals("none", topAtNight.skyMode());
  }

  // ---- direction ----

  @Test
  @Tag("AC-12-1")
  void AC_12_1_sunStandsInTheSouthAtSolarNoonForANorthUpPlan() {
    // Solar noon at 35.93 E in a UTC+3 zone is about 12:36 local.
    SunSkyInfo noon = at(exampleCompass(), localTime(2026, 6, 21, 12, 36));

    double[] direction = noon.direction();
    assertEquals(0, direction[0], 0.05, "no east-west component at solar noon");
    assertTrue(direction[1] < 0, "south is C's -Y when north points up the plan: " + direction[1]);
  }

  @Test
  @Tag("AC-12-1")
  void AC_12_1_northDirectionTurnsTheSunWithThePlan() {
    // North turned a quarter turn clockwise (north points to plan +x): the southern sun is at plan -x.
    SunSkyInfo noon = at(compass(LATITUDE_DEG, LONGITUDE_DEG, (float) (Math.PI / 2)), localTime(2026, 6, 21, 12, 36));

    double[] direction = noon.direction();
    assertTrue(direction[0] < -0.1, "south is C's -X when north points to +X: " + direction[0]);
    assertEquals(0, direction[1], 0.05, "no north-south component");
    assertEquals(90, noon.northDirectionDeg(), 1e-4);
  }

  @Test
  @Tag("AC-12-1")
  void AC_12_1_directionIsSh3dsGetSunDirectionRotatedIntoTheContractFrame() {
    Compass compass = compass(LATITUDE_DEG, LONGITUDE_DEG, 0.7f);
    long time = localTime(2026, 3, 5, 16, 20);
    float elevation = compass.getSunElevation(toCompassTime(time, compass));
    float azimuth = compass.getSunAzimuth(toCompassTime(time, compass));

    SunSkyInfo info = at(compass, time);

    // APR:278-285 in Java 3D axes, then (d0, d1, d2) to C = (d0, -d2, d1).
    double a = azimuth + compass.getNorthDirection() - Math.PI / 2;
    double[] j3d = {Math.cos(a) * Math.cos(elevation), Math.sin(elevation), Math.sin(a) * Math.cos(elevation)};
    assertArrayEquals(new double[] {j3d[0], -j3d[2], j3d[1]}, info.direction(), TIGHT);
    assertEquals(Math.toDegrees(elevation), info.elevationDeg(), TIGHT);
    assertEquals(Math.toDegrees(azimuth), info.azimuthDeg(), TIGHT, "SH3D's own azimuth, before the north direction");
  }

  // ---- compass block ----

  @Test
  @Tag("AC-12-1")
  void AC_12_1_compassBlockHoldsLatitudeLongitudeNorthZoneAndLocalTime() {
    SunSkyInfo info = at(compass(LATITUDE_DEG, LONGITUDE_DEG, (float) (-Math.PI / 2)), localTime(2026, 6, 21, 14, 5));

    assertEquals(LATITUDE_DEG, info.latitudeDeg(), 1e-4);
    assertEquals(LONGITUDE_DEG, info.longitudeDeg(), 1e-4);
    assertEquals(270, info.northDirectionDeg(), 1e-4, "-90 degrees is 270: northDirection_deg is in [0, 360)");
    assertEquals(TIME_ZONE, info.timeZone());
    assertEquals("2026-06-21T14:05:00", info.localDateTime());
  }

  @Test
  void northDirectionIsAlwaysInZeroToThreeSixty() {
    for (double radians : new double[] {0, 0.5, Math.PI * 2, Math.PI * 4 + 1, -1e-9, -0.1, -7}) {
      double degrees = at(compass(LATITUDE_DEG, LONGITUDE_DEG, (float) radians), localTime(2026, 6, 21, 12, 0))
          .northDirectionDeg();
      assertTrue(degrees >= 0 && degrees < 360, radians + " rad gave " + degrees);
    }
  }

  @Test
  void localDateTimeMatchesThePatternOfTheSchema() {
    String text = at(exampleCompass(), localTime(2026, 1, 2, 3, 4)).localDateTime();

    assertTrue(text.matches("^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}(:[0-9]{2}(\\.[0-9]+)?)?$"), text);
    assertEquals("2026-01-02T03:04:00", text);
  }

  @Test
  void latitudeAtThePoleStaysWithinTheSchemasRange() {
    // A float of pi/2 is a little above it: 90.0000043 degrees.
    SunSkyInfo pole = at(compass(90, 180, 0), localTime(2026, 6, 21, 12, 0));

    assertEquals(90, pole.latitudeDeg(), 0, "clamped to the schema's maximum");
    assertEquals(180, pole.longitudeDeg(), 0);
    for (double component : pole.direction()) {
      assertTrue(!Double.isNaN(component) && !Double.isInfinite(component), "direction is finite at the pole");
    }
    assertEquals(1, length(pole.direction()), 1e-4);
  }

  // ---- colours and constants ----

  @Test
  @Tag("AC-12-1")
  void AC_12_1_tintIsOneAtShDefaultLightColorAndScalesWithTheHomeLightColor() {
    Camera noon = topCamera(localTime(2026, 6, 21, 12, 0));
    SunSkyInfo normal = SunSky.compute(exampleCompass(), noon, null, 0xD0D0D0, GROUND_COLOR, config);
    SunSkyInfo bright = SunSky.compute(exampleCompass(), noon, null, 0xFFFFFF, GROUND_COLOR, config);
    SunSkyInfo red = SunSky.compute(exampleCompass(), noon, null, 0xD0A040, GROUND_COLOR, config);

    assertArrayEquals(new double[] {1, 1, 1}, toDouble(normal.tint()), TIGHT, "lin(0xD0D0D0) / lin(0xD0)");
    double brightChannel = lin(1) / lin(0xD0 / 255.0);
    assertArrayEquals(new double[] {brightChannel, brightChannel, brightChannel}, toDouble(bright.tint()), TIGHT);
    assertArrayEquals(new double[] {1, lin(0xA0 / 255.0) / lin(0xD0 / 255.0), lin(0x40 / 255.0) / lin(0xD0 / 255.0)},
        toDouble(red.tint()), TIGHT, "per channel");
    assertArrayEquals(red.tint(), red.homeLightColor(), 0f, "homeLightColor is the same number (contract section 7)");
  }

  @Test
  @Tag("AC-12-1")
  void AC_12_1_groundAlbedoIsTheLinearGroundColor() {
    SunSkyInfo info = SunSky.compute(exampleCompass(), topCamera(localTime(2026, 6, 21, 12, 0)), null,
        DEFAULT_LIGHT_COLOR, 0x804020, config);

    double[] expected = {lin(0x80 / 255.0), lin(0x40 / 255.0), lin(0x20 / 255.0)};
    assertArrayEquals(expected, toDouble(info.groundAlbedo()), TIGHT);
  }

  @Test
  @Tag("AC-17-1")
  void AC_17_1_gainIsOne() {
    SunSkyInfo info = at(exampleCompass(), localTime(2026, 6, 21, 12, 0));

    assertEquals(1, info.gain(), 0);
  }

  /**
   * BL-165, step L2': the sun's turbidity is {@code sky.sunTurbidity} of config/tunables.json, the cited clear sky's,
   * not SunFlow's 6 (PR:531). Day or night, whatever the sky mode: the package carries it either way.
   */
  @Test
  @Tag("AC-17-1")
  void turbidityComesFromTheConfig() throws IOException {
    double configured = tunable("sky", "sunTurbidity");
    long noon = localTime(2026, 6, 21, 12, 0);

    assertEquals(configured, at(exampleCompass(), noon).turbidity(), 0, "by day, the physical sky");
    assertEquals(configured, SunSky.compute(exampleCompass(), observerCamera(noon), skyTexture(0), DEFAULT_LIGHT_COLOR,
        GROUND_COLOR, config).turbidity(), 0, "by day, a sky texture");
    assertEquals(configured, at(exampleCompass(), localTime(2026, 6, 21, 23, 0)).turbidity(), 0, "at night");

    double other = configured + 1.5;
    ExportConfig changed = config.withOverrides(Collections.singletonMap("sky.sunTurbidity", Double.toString(other)));
    assertEquals(other, SunSky.compute(exampleCompass(), topCamera(noon), null, DEFAULT_LIGHT_COLOR, GROUND_COLOR,
        changed).turbidity(), 0, "read from the config, not a constant that happens to match");
  }

  private static double[] toDouble(float[] values) {
    double[] converted = new double[values.length];
    for (int i = 0; i < values.length; i++) {
      converted[i] = values[i];
    }
    return converted;
  }
}
