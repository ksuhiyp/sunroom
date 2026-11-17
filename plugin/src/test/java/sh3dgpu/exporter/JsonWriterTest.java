// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.io.StringWriter;
import java.math.BigDecimal;
import java.math.BigInteger;
import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;
import org.junit.jupiter.api.Test;

class JsonWriterTest {
  private static final ObjectMapper JSON = new ObjectMapper();

  private static String write(Object tree) throws IOException {
    StringWriter out = new StringWriter();
    JsonWriter.write(tree, out);
    return out.toString();
  }

  @Test
  void escapesQuoteBackslashAndControlCharacters() throws IOException {
    assertEquals("\"a\\\"b\\\\c\"", write("a\"b\\c"));
    assertEquals("\"\\n\\r\\t\\b\\f\"", write("\n\r\t\b\f"));
    assertEquals("\"\\u0000\\u0001\\u001f\"", write("\u0000\u0001\u001f"));
  }

  @Test
  void writesNonAsciiTextAsItIs() throws IOException {
    assertEquals("\"é Ω\"", write("é Ω"));
  }

  @Test
  void roundTripsEveryEscapeThroughAnotherParser() throws IOException {
    String tricky = "q\" b\\ nl\n tab\t nul\u0000 esc\u001b é Ω / </script>";
    Map<String, Object> tree = new LinkedHashMap<String, Object>();
    tree.put("name \"quoted\"", tricky);
    assertEquals(tricky, JSON.readTree(write(tree)).get("name \"quoted\"").textValue());
  }

  @Test
  void mapsKeepInsertionOrder() throws IOException {
    Map<String, Object> tree = new LinkedHashMap<String, Object>();
    tree.put("z", 1);
    tree.put("a", 2);
    tree.put("m", 3);
    assertEquals("{\"z\":1,\"a\":2,\"m\":3}", write(tree));
  }

  @Test
  void writesNestedListsMapsBooleansAndNull() throws IOException {
    Map<String, Object> inner = new LinkedHashMap<String, Object>();
    inner.put("on", true);
    inner.put("off", Boolean.FALSE);
    inner.put("none", null);
    Map<String, Object> tree = new LinkedHashMap<String, Object>();
    tree.put("list", Arrays.<Object>asList(1, "two", inner, Collections.emptyList()));
    tree.put("empty", new LinkedHashMap<String, Object>());
    assertEquals("{\"list\":[1,\"two\",{\"on\":true,\"off\":false,\"none\":null},[]],\"empty\":{}}", write(tree));
  }

  @Test
  void writesIntegersExactly() throws IOException {
    assertEquals("[7,-3,9223372036854775807,12345678901234567890,1.5]", write(Arrays.<Object>asList(
        (byte) 7, (short) -3, Long.MAX_VALUE, new BigInteger("12345678901234567890"), new BigDecimal("1.5"))));
  }

  @Test
  void floatsUseTheShortestFormThatReadsBackToTheSameFloat() throws IOException {
    assertEquals("0.1", write(0.1f));
    for (float value : new float[] {0.1f, 1f / 3f, 123456.79f, 1e-7f, 3.4028235e38f, -0f, 0.2158605f}) {
      assertEquals(value, Float.parseFloat(write(value)), 0f, "float " + value);
    }
  }

  @Test
  void doublesRoundTrip() throws IOException {
    for (double value : new double[] {0.1, 1.0 / 3, 1e-9, 1e300, -2.5, 0.70710678}) {
      assertEquals(value, Double.parseDouble(write(value)), 0.0, "double " + value);
    }
  }

  @Test
  void numbersAreValidJson() throws IOException {
    JsonNode parsed = JSON.readTree(write(Arrays.<Object>asList(1e10f, 1e-7f, 1e20, -0.0)));
    assertEquals(4, parsed.size());
    assertEquals(1e10, parsed.get(0).doubleValue(), 0.0);
  }

  @Test
  void nanAndInfiniteNumbersThrow() {
    for (Object bad : new Object[] {Float.NaN, Double.NaN, Float.POSITIVE_INFINITY, Double.NEGATIVE_INFINITY}) {
      assertThrows(IllegalArgumentException.class, () -> write(bad), String.valueOf(bad));
      assertThrows(IllegalArgumentException.class, () -> write(Arrays.asList(1, bad)), "nested " + bad);
    }
  }

  @Test
  void unsupportedValuesAndNonStringKeysThrow() {
    assertThrows(IllegalArgumentException.class, () -> write(new Object()));
    assertThrows(IllegalArgumentException.class, () -> write(new float[] {1f}));
    Map<Object, Object> badKey = new LinkedHashMap<Object, Object>();
    badKey.put(1, "x");
    assertThrows(IllegalArgumentException.class, () -> write(badKey));
    Map<Object, Object> nullKey = new LinkedHashMap<Object, Object>();
    nullKey.put(null, "x");
    assertThrows(IllegalArgumentException.class, () -> write(nullKey));
  }
}
