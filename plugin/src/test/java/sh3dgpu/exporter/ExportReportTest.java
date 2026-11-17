// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

import java.io.IOException;
import java.io.StringWriter;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Map;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

/** The {@code exportReport} counters of the schema: rule key {@code ^[GTD][0-9]+$}, numeric counters. */
class ExportReportTest {
  @Test
  @Tag("AC-10-2")
  void AC_10_2_aRuleKeyThatIsNotGTOrDFollowedByDigitsIsRejected() {
    ExportReport report = new ExportReport();
    for (String bad : new String[] {"X1", "G", "g6", "G6x", "6G", "G-1", " G6", "G6\n", "", "GG1"}) {
      assertThrows(IllegalArgumentException.class, () -> report.add(bad, "n", 1), "key '" + bad + "'");
    }
    assertThrows(IllegalArgumentException.class, () -> report.add(null, "n", 1));
    assertEquals(0, report.toMap().size(), "nothing was recorded");
  }

  @Test
  @Tag("AC-10-2")
  void AC_10_2_theThreeRuleLettersAreAccepted() {
    ExportReport report = new ExportReport();
    report.add("G6", "removedTriangles", 1);
    report.add("T12", "x", 2);
    report.add("D1", "skippedLabels", 3);
    assertEquals(1, report.get("G6", "removedTriangles"));
    assertEquals(2, report.get("T12", "x"));
    assertEquals(3, report.get("D1", "skippedLabels"));
  }

  @Test
  @Tag("AC-10-2")
  void AC_10_2_repeatedAddsOfTheSameCounterAreSummed() {
    ExportReport report = new ExportReport();
    report.add("G6", "removedTriangles", 120);
    report.add("G6", "removedTriangles", 5);
    report.add("G6", "arrays", 1);
    report.add("G6", "removedTriangles", 0);
    assertEquals(125, report.get("G6", "removedTriangles"));
    assertEquals(1, report.get("G6", "arrays"));
  }

  @Test
  void aCounterNeverAddedIsZero() {
    ExportReport report = new ExportReport();
    report.add("G6", "removedTriangles", 1);
    assertEquals(0, report.get("G6", "other"));
    assertEquals(0, report.get("G7", "removedTriangles"));
  }

  @Test
  void aNegativeCountOrAnEmptyCounterNameIsRejected() {
    ExportReport report = new ExportReport();
    assertThrows(IllegalArgumentException.class, () -> report.add("G6", "n", -1));
    assertThrows(IllegalArgumentException.class, () -> report.add("G6", "", 1));
    assertThrows(IllegalArgumentException.class, () -> report.add("G6", null, 1));
  }

  @Test
  void toMapIsInsertionOrderedAndJsonWriterWritesItAsExportReport() throws IOException {
    ExportReport report = new ExportReport();
    report.add("G8", "droppedNormals", 2);
    report.add("G6", "removedIdentical", 4);
    report.add("G8", "droppedUvs", 1);
    report.add("G6", "removedIdentical", 3);

    Map<String, Map<String, Number>> map = report.toMap();

    assertEquals(Arrays.asList("G8", "G6"), new ArrayList<String>(map.keySet()));
    assertEquals(Arrays.asList("droppedNormals", "droppedUvs"), new ArrayList<String>(map.get("G8").keySet()));
    StringWriter json = new StringWriter();
    JsonWriter.write(map, json);
    assertEquals("{\"G8\":{\"droppedNormals\":2,\"droppedUvs\":1},\"G6\":{\"removedIdentical\":7}}", json.toString());
  }

  @Test
  void toMapIsASnapshotThatLaterAddsDoNotChange() {
    ExportReport report = new ExportReport();
    report.add("G6", "n", 1);
    Map<String, Map<String, Number>> before = report.toMap();
    report.add("G6", "n", 1);
    assertEquals(1L, before.get("G6").get("n").longValue());
  }
}
