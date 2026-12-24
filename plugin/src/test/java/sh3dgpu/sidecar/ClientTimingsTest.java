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
  private static final long MIB = 1L << 20;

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
  void theStopDeadlinesAreTheClientFiguresOfTunablesJson() throws IOException {
    JsonNode client = readConfig("tunables.json").get("client");
    double margin = client.get("slowPcMargin").doubleValue();
    double startBase = client.get("startStopBase_s").doubleValue();
    double perMB = client.get("startStopPerMB_s").doubleValue();
    double startPerMP = client.get("startStopPerMP_s").doubleValue();
    double finishBase = client.get("finishBase_s").doubleValue();
    double finishPerMP = client.get("finishPerMP_s").doubleValue();

    ClientTimings timings = ClientTimings.from(ExportConfig.load());

    long bytes = 170 * MIB;
    long pixels = 4096L * 3072;
    assertEquals(Math.round(margin * (startBase + perMB * 170 + startPerMP * pixels / 1e6) * 1000),
        timings.startStopMs(bytes, pixels));
    assertEquals(Math.round(margin * (finishBase + finishPerMP * pixels / 1e6) * 1000), timings.finishMs(pixels));
    assertEquals(Math.round(margin * 2.5 * 1000), timings.stopWithinMs(2.5), "margin x the renderer's stopWithin_s");
  }

  /** P3-3 D5: the start-stop deadline grows with the package's MiB and the megapixels, the finish deadline with MP. */
  @Test
  void deadlinesGrowWithPackageAndPixels() {
    ClientTimings timings = new ClientTimings(60_000, 2_000, 2_000, 1.5, 0.01, 0.25, 0.25, 1.0, 4);

    assertEquals(6_000, timings.startStopMs(0, 0), "4 x 1.5 s");
    assertEquals(10_000, timings.startStopMs(50 * MIB, 2_000_000), "4 x (1.5 + 0.01 x 50 MiB + 0.25 x 2 MP)");
    assertEquals(1_000, timings.finishMs(0), "4 x 0.25 s");
    assertEquals(9_000, timings.finishMs(2_000_000), "4 x (0.25 + 1.0 x 2 MP)");
    assertEquals(6_000, timings.stopWithinMs(1.5), "4 x 1.5 s");

    // The figures of 24 Dec 2026 (tunables.json client, margin 4) at 4096 x 3072 and a 100 MiB package.
    ClientTimings spike = new ClientTimings(60_000, 2_000, 2_000, 1.412, 0.0111, 0.3137, 0.225, 1.0773, 4);
    assertEquals(5_648, spike.startStopMs(0, 0));
    assertEquals(25_877, spike.startStopMs(100 * MIB, 4096L * 3072));
    assertEquals(55_122, spike.finishMs(4096L * 3072));
  }

  @Test
  void theShortConstructorGivesEveryStopDeadlineTheStopGrace() {
    ClientTimings timings = new ClientTimings(10_000, 700, 500);

    assertEquals(700, timings.startStopMs(0, 0));
    assertEquals(700, timings.startStopMs(500 * MIB, 40_000_000), "no per-MB or per-MP figure");
    assertEquals(700, timings.finishMs(40_000_000));
    assertEquals(2_500, timings.stopWithinMs(2.5), "margin 1");
  }

  @Test
  void everyTimingMustBePositive() {
    assertThrows(IllegalArgumentException.class, () -> new ClientTimings(0, 1, 1));
    assertThrows(IllegalArgumentException.class, () -> new ClientTimings(1, -1, 1));
    assertThrows(IllegalArgumentException.class, () -> new ClientTimings(1, 1, 0));
  }

  @Test
  void theStopFiguresMustBeUsable() {
    assertThrows(IllegalArgumentException.class, () -> new ClientTimings(1, 1, 1, 0, 0, 0, 1, 0, 1), "no base");
    assertThrows(IllegalArgumentException.class, () -> new ClientTimings(1, 1, 1, 1, -0.1, 0, 1, 0, 1));
    assertThrows(IllegalArgumentException.class, () -> new ClientTimings(1, 1, 1, 1, 0, -0.1, 1, 0, 1));
    assertThrows(IllegalArgumentException.class, () -> new ClientTimings(1, 1, 1, 1, 0, 0, 0, 0, 1), "no base");
    assertThrows(IllegalArgumentException.class, () -> new ClientTimings(1, 1, 1, 1, 0, 0, 1, -1, 1));
    assertThrows(IllegalArgumentException.class, () -> new ClientTimings(1, 1, 1, 1, 0, 0, 1, 0, 0), "no margin");
    assertThrows(IllegalArgumentException.class, () -> new ClientTimings(1, 1, 1, Double.NaN, 0, 0, 1, 0, 1));
    assertThrows(IllegalArgumentException.class,
        () -> new ClientTimings(1, 1, 1, 1, 0, 0, 1, 0, Double.POSITIVE_INFINITY));
    ClientTimings timings = new ClientTimings(1, 1, 1);
    assertThrows(IllegalArgumentException.class, () -> timings.startStopMs(-1, 0));
    assertThrows(IllegalArgumentException.class, () -> timings.startStopMs(0, -1));
    assertThrows(IllegalArgumentException.class, () -> timings.finishMs(-1));
    assertThrows(IllegalArgumentException.class, () -> timings.stopWithinMs(0));
    assertThrows(IllegalArgumentException.class, () -> timings.stopWithinMs(Double.NaN));
  }
}
