// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.File;
import java.io.IOException;
import java.util.Collections;
import java.util.Map;
import java.util.TreeMap;
import org.junit.jupiter.api.Test;

/**
 * The packed config must hold exactly the values of config/thresholds.json and
 * config/tunables.json (CLAUDE.md: a value lives in one place; tests read it from the same file).
 */
class ExportConfigTest {
  private static final ObjectMapper JSON = new ObjectMapper();

  private static JsonNode readConfig(String fileName) throws IOException {
    return JSON.readTree(new File(System.getProperty("sunroom.configDir"), fileName));
  }

  /** The leaves of a JSON object, keyed by their dotted path. */
  private static void collectLeaves(String path, JsonNode node, Map<String, JsonNode> leaves) {
    if (node.isObject()) {
      for (Map.Entry<String, JsonNode> field : node.properties()) {
        collectLeaves(path.isEmpty() ? field.getKey() : path + "." + field.getKey(), field.getValue(), leaves);
      }
    } else {
      leaves.put(path, node);
    }
  }

  @Test
  void everyThresholdInThresholdsJsonIsPackedWithItsValue() throws IOException {
    ExportConfig config = ExportConfig.load();
    JsonNode thresholds = readConfig("thresholds.json").get("thresholds");
    assertTrue(thresholds.size() > 0, "thresholds.json has no thresholds");

    for (Map.Entry<String, JsonNode> entry : thresholds.properties()) {
      String id = entry.getKey();
      JsonNode value = entry.getValue().get("value");
      if (value.isNumber()) {
        assertEquals(value.doubleValue(), config.threshold(id), 0.0, id);
        assertEquals(value.doubleValue(), Double.parseDouble(config.thresholdText(id)), 0.0, id + " as text");
      } else {
        assertEquals(value.asText(), config.thresholdText(id), id);
      }
    }
  }

  @Test
  void nonNumericThresholdsAreOnlyAvailableAsText() throws IOException {
    ExportConfig config = ExportConfig.load();
    JsonNode thresholds = readConfig("thresholds.json").get("thresholds");
    int textThresholds = 0;

    for (Map.Entry<String, JsonNode> entry : thresholds.properties()) {
      if (!entry.getValue().get("value").isNumber()) {
        textThresholds++;
        IllegalStateException e = assertThrows(IllegalStateException.class, () -> config.threshold(entry.getKey()));
        assertTrue(e.getMessage().contains(entry.getKey()), "message names the id: " + e.getMessage());
      }
    }
    assertTrue(textThresholds > 0, "expected thresholds with text values (TH-01, TH-25)");
  }

  @Test
  void everyTunableLeafInTunablesJsonIsPackedWithItsValue() throws IOException {
    ExportConfig config = ExportConfig.load();
    Map<String, JsonNode> leaves = new TreeMap<>();
    collectLeaves("", readConfig("tunables.json"), leaves);
    assertFalse(leaves.isEmpty(), "tunables.json has no values");

    for (Map.Entry<String, JsonNode> leaf : leaves.entrySet()) {
      assertTrue(leaf.getValue().isNumber(), leaf.getKey() + " is not a number");
      assertEquals(leaf.getValue().doubleValue(), config.tunable(leaf.getKey()), 0.0, leaf.getKey());
    }
  }

  /**
   * BL-165, step L2': the sun's turbidity is the cited clear sky's, so it lies in the source's range
   * (render-core/tools/daylight_source.json, {@code turbidity.range}), and in the schema's (1 to 20).
   */
  @Test
  void sunTurbidityIsInTheCitedSourcesRange() throws IOException {
    JsonNode range = JSON.readTree(new File(System.getProperty("sunroom.repoRoot"),
        "render-core/tools/daylight_source.json")).get("turbidity").get("range");
    JsonNode schema = JSON.readTree(new File(System.getProperty("sunroom.repoRoot"), "schema/sh3d_render.schema.json"))
        .at("/properties/environment/properties/sun/properties/turbidity");
    double turbidity = ExportConfig.load().tunable("sky.sunTurbidity");

    assertTrue(turbidity >= range.get(0).asDouble() && turbidity <= range.get(1).asDouble(),
        "sky.sunTurbidity " + turbidity + " is outside the source's range " + range);
    assertTrue(turbidity >= schema.get("minimum").asDouble() && turbidity <= schema.get("maximum").asDouble(),
        "sky.sunTurbidity " + turbidity + " is outside the schema's range " + schema);
  }

  @Test
  void anUnknownKeyThrowsAndNamesTheKey() {
    ExportConfig config = ExportConfig.load();

    assertTrue(assertThrows(IllegalStateException.class, () -> config.tunable("lightUnits.noSuchValue"))
        .getMessage().contains("lightUnits.noSuchValue"));
    assertTrue(assertThrows(IllegalStateException.class, () -> config.threshold("TH-99"))
        .getMessage().contains("TH-99"));
    assertTrue(assertThrows(IllegalStateException.class, () -> config.thresholdText("TH-99"))
        .getMessage().contains("TH-99"));
  }

  @Test
  void BL_135_withOverridesReplacesTheNamedTunablesInACopyAndLeavesTheRestAndTheOriginal() {
    ExportConfig config = ExportConfig.load();
    double floor = config.tunable("roughnessFloor");
    double gain = config.tunable("sky.textureGain");
    double fitted = 0.05;   // the floor before the settings review dropped it to 0 (BL-135)

    ExportConfig copy = config.withOverrides(Collections.singletonMap("roughnessFloor", "0.05"));

    assertEquals(fitted, copy.tunable("roughnessFloor"), 0.0, "the override");
    assertEquals(gain, copy.tunable("sky.textureGain"), 0.0, "an unnamed tunable is as packed");
    assertEquals(config.threshold("TH-11"), copy.threshold("TH-11"), 0.0, "the thresholds are as packed");
    assertEquals(floor, config.tunable("roughnessFloor"), 0.0, "the original is not changed");
    assertTrue(floor != fitted, "the override changes the packed floor, which is " + floor);
    assertEquals(floor, config.withOverrides(Collections.emptyMap()).tunable("roughnessFloor"), 0.0, "no override: a plain copy");
  }

  @Test
  void BL_135_withOverridesRefusesAnUnknownKeyAThresholdIdAndANonNumber() {
    ExportConfig config = ExportConfig.load();

    assertTrue(assertThrows(IllegalStateException.class,
        () -> config.withOverrides(Collections.singletonMap("roughnessFloo", "0"))).getMessage().contains("roughnessFloo"));
    assertTrue(assertThrows(IllegalStateException.class,
        () -> config.withOverrides(Collections.singletonMap("TH-11", "0"))).getMessage().contains("TH-11"));
    IllegalStateException notANumber = assertThrows(IllegalStateException.class,
        () -> config.withOverrides(Collections.singletonMap("roughnessFloor", "low")));
    assertTrue(notANumber.getMessage().contains("roughnessFloor") && notANumber.getMessage().contains("low"),
        notANumber.getMessage());
  }

  @Test
  void thresholdsAndTunablesStayInTheirOwnNamespaces() {
    ExportConfig config = ExportConfig.load();

    assertThrows(IllegalStateException.class, () -> config.threshold("roughnessFloor"));
    assertThrows(IllegalStateException.class, () -> config.tunable("TH-11"));
  }
}
