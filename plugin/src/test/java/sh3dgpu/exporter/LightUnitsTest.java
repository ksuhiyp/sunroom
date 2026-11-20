// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.File;
import java.io.IOException;
import java.io.StringWriter;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

/**
 * The one place SH3D's unit-less light power becomes watts (CLAUDE.md rule 6, docs/scene-contract.md section 8, T1 to
 * T3).
 * Constants are read from config/tunables.json, never written here. The calibration block is checked against the
 * schema's own list of required keys.
 */
class LightUnitsTest {
  private static final ObjectMapper JSON = new ObjectMapper();
  private static final double TIGHT = 1e-6;

  // ---- helpers ----

  private static double tunable(String group, String key) throws IOException {
    return JSON.readTree(new File(System.getProperty("sunroom.configDir"), "tunables.json"))
        .get(group).get(key).asDouble();
  }

  /** sRGB to linear, written out here so the test does not lean on AxisConvention. */
  private static double lin(double c) {
    return c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
  }

  private static double[] toDouble(float[] values) {
    double[] converted = new double[values.length];
    for (int i = 0; i < values.length; i++) {
      converted[i] = values[i];
    }
    return converted;
  }

  // ---- power ----

  @Test
  @Tag("AC-11-3")
  void AC_11_3_pointPowerIsKPointTimesThePowerSquared() throws IOException {
    double kPoint = tunable("lightUnits", "kPoint_W");

    assertEquals(kPoint * 0.25, LightUnits.pointPower_W(0.5f), TIGHT, "P 0.5, SH3D's default");
    assertEquals(kPoint, LightUnits.pointPower_W(1f), TIGHT);
    assertEquals(0, LightUnits.pointPower_W(0f), 0);
    assertEquals(4, LightUnits.pointPower_W(1f) / LightUnits.pointPower_W(0.5f), TIGHT,
        "the P squared law of SunFlow's 5 P^2 / r^2 (PR:1423)");
  }

  @Test
  @Tag("AC-11-3")
  void AC_11_3_meshPowerIsKPointPSquaredTimesAreaOverARef() throws IOException {
    double kPoint = tunable("lightUnits", "kPoint_W");
    double aRef = tunable("lightUnits", "aRef_m2");

    assertEquals(kPoint * 0.25, LightUnits.meshPower_W(0.5f, aRef), TIGHT,
        "P 0.5 over A_REF: one point source of the same P (60 W at kPoint_W 240)");
    assertEquals(LightUnits.pointPower_W(0.5f), LightUnits.meshPower_W(0.5f, aRef), TIGHT,
        "A_REF is the area at which a white mesh light equals a white point source (contract section 8)");
    assertEquals(2 * kPoint * 0.25, LightUnits.meshPower_W(0.5f, 2 * aRef), TIGHT,
        "twice the area, twice the watts (120 W at kPoint_W 240)");
    assertEquals(4, LightUnits.meshPower_W(1f, aRef) / LightUnits.meshPower_W(0.5f, aRef), TIGHT,
        "the P squared law of SunFlow's 32 P^2 (PR:788-790)");
    assertEquals(0, LightUnits.meshPower_W(0f, aRef), 0);
    assertEquals(0, LightUnits.meshPower_W(0.5f, 0), 0);
  }

  @Test
  @Tag("AC-19-1")
  void AC_19_1_ceilingPowerIsKCeilingTimesRootArea() throws IOException {
    double kCeiling = tunable("lightUnits", "kCeilingFactor") * tunable("lightUnits", "kPoint_W");

    assertEquals(3 * kCeiling, LightUnits.ceilingPower_W(9), TIGHT, "9 m2: 29.5 W at today's config");
    assertEquals(4 * kCeiling, LightUnits.ceilingPower_W(16), TIGHT, "16 m2: 39.4 W");
    assertEquals(6 * kCeiling, LightUnits.ceilingPower_W(36), TIGHT, "36 m2: 59.1 W");
    assertEquals(2, LightUnits.ceilingPower_W(36) / LightUnits.ceilingPower_W(9), TIGHT,
        "four times the area, twice the watts: SunFlow's sqrt(area) / 3 (PR:347)");
    assertEquals(0, LightUnits.ceilingPower_W(0), 0);
  }

  // ---- colour ----

  @Test
  @Tag("AC-19-1")
  void AC_19_1_ceilingColourIsItsColourAndTheHomeLightColourEachOverTheDefault() {
    int ceiling = 0xFFE0C0;
    int home = 0xC0D0FF;

    float[] color = LightUnits.ceilingColor(ceiling, home);

    int[] ceilingBytes = {(ceiling >> 16) & 0xFF, (ceiling >> 8) & 0xFF, ceiling & 0xFF};
    int[] homeBytes = {(home >> 16) & 0xFF, (home >> 8) & 0xFF, home & 0xFF};
    double[] expected = new double[3];
    for (int i = 0; i < 3; i++) {
      expected[i] = lin(ceilingBytes[i] / 255.0) / lin(0xD0 / 255.0) * lin(homeBytes[i] / 255.0) / lin(0xD0 / 255.0);
    }
    assertArrayEquals(expected, toDouble(color), TIGHT,
        "lin(ceiling) / lin(0xD0) * lin(home) / lin(0xD0), per channel (PR:349-351)");
    assertArrayEquals(new double[] {1, 1, 1}, toDouble(LightUnits.ceilingColor(0xD0D0D0, 0xD0D0D0)), TIGHT,
        "SH3D's default ceiling light under its default light colour is exactly white");
  }

  @Test
  @Tag("AC-11-3")
  void AC_11_3_meshColourIsDiffuseTimesHomeLightColour() {
    float[] diffuseLinear = {0.8f, 0.5f, 0.2f};
    int home = 0xFFE0C0;

    float[] color = LightUnits.meshColor(diffuseLinear, home);

    int[] homeBytes = {(home >> 16) & 0xFF, (home >> 8) & 0xFF, home & 0xFF};
    double[] expected = new double[3];
    for (int i = 0; i < 3; i++) {
      expected[i] = diffuseLinear[i] * lin(homeBytes[i] / 255.0) / lin(0xD0 / 255.0);
    }
    assertArrayEquals(expected, toDouble(color), TIGHT, "lin(d) * lin(home) / lin(0xD0), per channel");
    assertArrayEquals(new double[] {1, 1, 1}, toDouble(LightUnits.meshColor(new float[] {1, 1, 1}, 0xD0D0D0)), TIGHT,
        "a white emitter under the default home light colour is exactly white");
    assertArrayEquals(toDouble(new float[] {0.8f, 0.5f, 0.2f}), toDouble(diffuseLinear), 0,
        "the diffuse colour is not changed");
  }

  @Test
  @Tag("AC-11-3")
  void AC_11_3_whiteSourceUnderTheDefaultHomeLightColorIsExactlyWhite() {
    float[] color = LightUnits.pointColor(0xFFFFFF, 0xD0D0D0);

    assertArrayEquals(new double[] {1, 1, 1}, toDouble(color), TIGHT);
  }

  @Test
  @Tag("AC-11-3")
  void AC_11_3_pointColorIsSourceTimesHomeLightColorOverTheDefault() {
    int source = 0xAA9770;
    int home = 0xFFE0C0;

    float[] color = LightUnits.pointColor(source, home);

    double[] expected = new double[3];
    int[] sourceBytes = {(source >> 16) & 0xFF, (source >> 8) & 0xFF, source & 0xFF};
    int[] homeBytes = {(home >> 16) & 0xFF, (home >> 8) & 0xFF, home & 0xFF};
    for (int i = 0; i < 3; i++) {
      expected[i] = lin(sourceBytes[i] / 255.0) * lin(homeBytes[i] / 255.0) / lin(0xD0 / 255.0);
    }
    assertArrayEquals(expected, toDouble(color), TIGHT, "lin(source) * lin(home) / lin(0xD0), per channel");
  }

  @Test
  @Tag("AC-11-3")
  void AC_11_3_aBrighterHomeLightColorMayPushAColourAboveOne() {
    float[] color = LightUnits.pointColor(0xFFFFFF, 0xFFFFFF);

    assertEquals(1 / lin(0xD0 / 255.0), color[0], TIGHT);
    assertTrue(color[0] > 1, "the schema allows colours above 1");
  }

  @Test
  void homeLightColorIsOneAtTheDefaultAndIgnoresTheHighByte() {
    assertArrayEquals(new double[] {1, 1, 1}, toDouble(LightUnits.homeLightColor(0xD0D0D0)), TIGHT);
    assertArrayEquals(toDouble(LightUnits.homeLightColor(0x336699)),
        toDouble(LightUnits.homeLightColor(0xFF336699)), 0, "alpha byte of an ARGB int");
  }

  // ---- intensity ----

  @Test
  @Tag("AC-11-3")
  void AC_11_3_intensityIsPowerTimesEfficacyTimesMaxChannelOverFourPi() throws IOException {
    double efficacy = tunable("lightUnits", "luminousEfficacy_lm_per_W");

    assertEquals(60 * efficacy / (4 * Math.PI), LightUnits.pointIntensity_cd(60, 1), TIGHT, "60 W white bulb");
    assertEquals(60 * efficacy * 1.7 / (4 * Math.PI), LightUnits.pointIntensity_cd(60, 1.7), TIGHT,
        "scales with the largest colour channel");
    assertEquals(0, LightUnits.pointIntensity_cd(0, 1), 0);
  }

  // ---- calibration ----

  @Test
  void calibrationHoldsTheConstantsOfThisExportUnderTheSchemasKeys() throws IOException {
    Map<String, Object> calibration = LightUnits.calibration();

    assertEquals("sunflow-parity-v1", calibration.get("model"));
    assertEquals(tunable("lightUnits", "kPoint_W"), (Double) calibration.get("kPoint_W"), 0);
    assertEquals(tunable("lightUnits", "aRef_m2"), (Double) calibration.get("aRef_m2"), 0);
    assertEquals(tunable("lightUnits", "kCeilingFactor") * tunable("lightUnits", "kPoint_W"),
        (Double) calibration.get("kCeiling_W_per_m"), TIGHT, "K_CEILING = kCeilingFactor * K_POINT");
    assertEquals(tunable("lightUnits", "luminousEfficacy_lm_per_W"),
        (Double) calibration.get("luminousEfficacy_lm_per_W"), 0);
  }

  @Test
  void calibrationHasExactlyTheKeysTheSchemaRequires() throws IOException {
    File schemaFile = new File(System.getProperty("sunroom.repoRoot"), "schema/sh3d_render.schema.json");
    JsonNode schema = JSON.readTree(schemaFile).get("properties").get("lights").get("properties").get("calibration");
    List<String> required = new ArrayList<String>();
    for (JsonNode key : schema.get("required")) {
      required.add(key.asText());
    }

    StringWriter text = new StringWriter();
    JsonWriter.write(LightUnits.calibration(), text);
    JsonNode written = JSON.readTree(text.toString());

    List<String> writtenKeys = new ArrayList<String>();
    written.fieldNames().forEachRemaining(writtenKeys::add);
    assertEquals(required, writtenKeys, "same keys, same order, nothing else (additionalProperties: false)");
  }
}
