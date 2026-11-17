// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.File;
import java.io.IOException;
import org.junit.jupiter.api.Test;
import sh3dgpu.exporter.ExportConfig;

/** The client's timings come from config/tunables.json (block {@code client}) and config/thresholds.json only. */
class ClientTimingsTest {
  private static JsonNode readConfig(String fileName) throws IOException {
    return new ObjectMapper().readTree(new File(System.getProperty("sunroom.configDir"), fileName));
  }

  @Test
  void theTimingsAreTheValuesOfTheJsonFiles() throws IOException {
    JsonNode tunables = readConfig("tunables.json");
    JsonNode thresholds = readConfig("thresholds.json").get("thresholds");

    ClientTimings timings = ClientTimings.from(ExportConfig.load());

    assertEquals(Math.round(tunables.get("client").get("helloTimeout_s").doubleValue() * 1000),
        timings.helloTimeoutMs());
    assertEquals("s", thresholds.get("TH-05").get("unit").asText());
    assertEquals(Math.round(thresholds.get("TH-05").get("value").doubleValue() * 1000), timings.stopGraceMs());
    assertEquals("s", thresholds.get("TH-06").get("unit").asText());
    assertEquals(Math.round(thresholds.get("TH-06").get("value").doubleValue() * 1000), timings.crashDetectMs());
  }

  @Test
  void everyTimingMustBePositive() {
    assertThrows(IllegalArgumentException.class, () -> new ClientTimings(0, 1, 1));
    assertThrows(IllegalArgumentException.class, () -> new ClientTimings(1, -1, 1));
    assertThrows(IllegalArgumentException.class, () -> new ClientTimings(1, 1, 0));
  }
}
