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
    double haltBase = client.get("stopHaltBase_s").doubleValue();
    double haltPerMP = client.get("stopHaltPerMP_s").doubleValue();
    double nvidiaSmi = client.get("nvidiaSmiTimeout_s").doubleValue();
    double th05 = readConfig("thresholds.json").get("thresholds").get("TH-05").get("value").doubleValue();

    ClientTimings timings = ClientTimings.from(ExportConfig.load());

    long bytes = 170 * MIB;
    long pixels = 4096L * 3072;
    assertEquals(Math.round((margin * (startBase + perMB * 170 + startPerMP * pixels / 1e6) + nvidiaSmi) * 1000),
        timings.startStopMs(bytes, pixels), "margin x the fit, plus the memory check's nvidia-smi wait (ruling R35)");
    assertEquals(Math.round(Math.max(th05, margin * (haltBase + haltPerMP * pixels / 1e6)) * 1000),
        timings.stopHaltMs(pixels), "ruling R34: the later of TH-05 and margin x the halt fit");
    assertEquals(Math.round(margin * (finishBase + finishPerMP * pixels / 1e6) * 1000), timings.finishMs(pixels));
    assertEquals(Math.round(margin * 2.5 * 1000), timings.stopWithinMs(2.5), "margin x the renderer's stopWithin_s");
  }

  /**
   * P3-3 D5: the start-stop deadline grows with the package's MiB and the megapixels, plus the nvidia-smi wait (ruling
   * R35); the halt deadline (ruling R34) and the finish deadline with MP.
   */
  @Test
  void deadlinesGrowWithPackageAndPixels() {
    ClientTimings timings = new ClientTimings(60_000, 2_000, 2_000, 1.5, 0.01, 0.25, 3, 0.5, 0.1, 0.25, 1.0, 4);

    assertEquals(9_000, timings.startStopMs(0, 0), "4 x 1.5 s + 3 s");
    assertEquals(13_000, timings.startStopMs(50 * MIB, 2_000_000), "4 x (1.5 + 0.01 x 50 MiB + 0.25 x 2 MP) + 3 s");
    assertEquals(2_000, timings.stopHaltMs(0), "TH-05: 4 x 0.5 s is no longer");
    assertEquals(2_800, timings.stopHaltMs(2_000_000), "4 x (0.5 + 0.1 x 2 MP), longer than TH-05");
    assertEquals(1_000, timings.finishMs(0), "4 x 0.25 s");
    assertEquals(9_000, timings.finishMs(2_000_000), "4 x (0.25 + 1.0 x 2 MP)");
    assertEquals(6_000, timings.stopWithinMs(1.5), "4 x 1.5 s");

    // The figures of 24 Dec 2026 (tunables.json client, margin 4) at 4096 x 3072 and a 100 MiB package; the halt
    // figures of the refit of ruling R44 (R34's fit with R38's and R43's measured stops, 25 Dec) at 1, 12.6, 20.7, 24.9, 33.9
    // and 40 MP: at 22.2 MP 4.0 times the slowest stop measured there, 3.353 s (R41's figures gave 11.26 s, 3.4 times).
    ClientTimings spike = new ClientTimings(60_000, 2_000, 2_000, 1.412, 0.0111, 0.3137, 10, 2.761, 0.0267, 0.225,
        1.0773, 4);
    assertEquals(15_648, spike.startStopMs(0, 0));
    assertEquals(35_877, spike.startStopMs(100 * MIB, 4096L * 3072));
    assertEquals(55_122, spike.finishMs(4096L * 3072));
    assertEquals(11_151, spike.stopHaltMs(1_000_000));
    assertEquals(12_388, spike.stopHaltMs(4096L * 3072));
    assertEquals(13_250, spike.stopHaltMs(5248L * 3936));
    assertEquals(13_702, spike.stopHaltMs(5760L * 4320));
    assertEquals(14_661, spike.stopHaltMs(6720L * 5040));
    assertEquals(15_316, spike.stopHaltMs(40_000_000));
  }

  @Test
  void theShortConstructorGivesEveryStopDeadlineTheStopGrace() {
    ClientTimings timings = new ClientTimings(10_000, 700, 500);

    assertEquals(700, timings.startStopMs(0, 0));
    assertEquals(700, timings.startStopMs(500 * MIB, 40_000_000), "no per-MB or per-MP figure");
    assertEquals(700, timings.finishMs(40_000_000));
    assertEquals(700, timings.stopHaltMs(40_000_000));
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
    assertThrows(IllegalArgumentException.class, () -> new ClientTimings(1, 1, 1, 0, 0, 0, 0, 1, 0, 1, 0, 1),
        "no base");
    assertThrows(IllegalArgumentException.class, () -> new ClientTimings(1, 1, 1, 1, -0.1, 0, 0, 1, 0, 1, 0, 1));
    assertThrows(IllegalArgumentException.class, () -> new ClientTimings(1, 1, 1, 1, 0, -0.1, 0, 1, 0, 1, 0, 1));
    assertThrows(IllegalArgumentException.class, () -> new ClientTimings(1, 1, 1, 1, 0, 0, -1, 1, 0, 1, 0, 1),
        "a negative nvidia-smi wait");
    assertThrows(IllegalArgumentException.class,
        () -> new ClientTimings(1, 1, 1, 1, 0, 0, Double.NaN, 1, 0, 1, 0, 1));
    assertThrows(IllegalArgumentException.class, () -> new ClientTimings(1, 1, 1, 1, 0, 0, 0, 0, 0, 1, 0, 1),
        "no halt base");
    assertThrows(IllegalArgumentException.class, () -> new ClientTimings(1, 1, 1, 1, 0, 0, 0, 1, -0.1, 1, 0, 1));
    assertThrows(IllegalArgumentException.class, () -> new ClientTimings(1, 1, 1, 1, 0, 0, 0, 1, 0, 0, 0, 1),
        "no base");
    assertThrows(IllegalArgumentException.class, () -> new ClientTimings(1, 1, 1, 1, 0, 0, 0, 1, 0, 1, -1, 1));
    assertThrows(IllegalArgumentException.class, () -> new ClientTimings(1, 1, 1, 1, 0, 0, 0, 1, 0, 1, 0, 0),
        "no margin");
    assertThrows(IllegalArgumentException.class,
        () -> new ClientTimings(1, 1, 1, Double.NaN, 0, 0, 0, 1, 0, 1, 0, 1));
    assertThrows(IllegalArgumentException.class,
        () -> new ClientTimings(1, 1, 1, 1, 0, 0, 0, 1, 0, 1, 0, Double.POSITIVE_INFINITY));
    ClientTimings timings = new ClientTimings(1, 1, 1);
    assertThrows(IllegalArgumentException.class, () -> timings.startStopMs(-1, 0));
    assertThrows(IllegalArgumentException.class, () -> timings.startStopMs(0, -1));
    assertThrows(IllegalArgumentException.class, () -> timings.stopHaltMs(-1));
    assertThrows(IllegalArgumentException.class, () -> timings.finishMs(-1));
    assertThrows(IllegalArgumentException.class, () -> timings.stopWithinMs(0));
    assertThrows(IllegalArgumentException.class, () -> timings.stopWithinMs(Double.NaN));
  }
}
