// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertInstanceOf;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.IOException;
import java.io.StringWriter;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;
import sh3dgpu.exporter.JsonWriter;

class JsonReaderTest {
  private static String repeat(String text, int times) {
    StringBuilder out = new StringBuilder();
    for (int i = 0; i < times; i++) {
      out.append(text);
    }
    return out.toString();
  }

  /** Asserts that {@code text} is refused with an IllegalArgumentException whose message ends "at offset N". */
  private static void assertRefusedAt(int offset, String text) {
    IllegalArgumentException e = assertThrows(IllegalArgumentException.class, () -> JsonReader.parse(text),
        "should refuse: " + text);
    assertTrue(e.getMessage().endsWith("at offset " + offset),
        "message '" + e.getMessage() + "' should end with 'at offset " + offset + "' for: " + text);
  }

  @Test
  void readsTheLiterals() {
    assertEquals(Boolean.TRUE, JsonReader.parse("true"));
    assertEquals(Boolean.FALSE, JsonReader.parse("false"));
    assertNull(JsonReader.parse("null"));
    assertEquals("text", JsonReader.parse("\"text\""));
    assertEquals("", JsonReader.parse("\"\""));
  }

  @Test
  void integersAreLongAndEverythingElseDouble() {
    assertEquals(Long.valueOf(0), JsonReader.parse("0"));
    assertEquals(Long.valueOf(-7), JsonReader.parse("-7"));
    assertEquals(Long.valueOf(0), JsonReader.parse("-0"));
    assertEquals(Long.valueOf(Long.MAX_VALUE), JsonReader.parse("9223372036854775807"));
    assertEquals(Long.valueOf(Long.MIN_VALUE), JsonReader.parse("-9223372036854775808"));
    assertEquals(Double.valueOf(1.0), JsonReader.parse("1.0"));
    assertEquals(Double.valueOf(-0.5), JsonReader.parse("-0.5"));
    assertEquals(Double.valueOf(100.0), JsonReader.parse("1e2"));
    assertEquals(Double.valueOf(0.015), JsonReader.parse("1.5E-2"));
    assertEquals(Double.valueOf(0.268), JsonReader.parse("0.268"));
    // An integer beyond a long is still a number; it cannot be a Long.
    assertEquals(Double.valueOf(9.223372036854775808E18), JsonReader.parse("9223372036854775808"));
  }

  @Test
  void readsObjectsInKeyOrderAndNestedContainers() {
    Object tree = JsonReader.parse(" { \"z\" : 1 , \"a\" : [ true , null , { \"k\" : \"v\" } , [ ] ] , \"m\" : { } } ");
    Map<?, ?> map = assertInstanceOf(LinkedHashMap.class, tree);
    assertEquals(Arrays.asList("z", "a", "m"), new ArrayList<Object>(map.keySet()));
    assertEquals(Long.valueOf(1), map.get("z"));
    List<?> list = assertInstanceOf(ArrayList.class, map.get("a"));
    assertEquals(4, list.size());
    assertEquals(Boolean.TRUE, list.get(0));
    assertNull(list.get(1));
    assertEquals("v", ((Map<?, ?>) list.get(2)).get("k"));
    assertTrue(((List<?>) list.get(3)).isEmpty());
    assertTrue(((Map<?, ?>) map.get("m")).isEmpty());
  }

  @Test
  void aKeyThatRepeatsKeepsItsLastValue() {
    Map<?, ?> map = (Map<?, ?>) JsonReader.parse("{\"a\":1,\"b\":2,\"a\":3}");
    assertEquals(Long.valueOf(3), map.get("a"));
    assertEquals(2, map.size());
  }

  @Test
  void decodesEveryEscape() {
    assertEquals("\" \\ / \b \f \n \r \t", JsonReader.parse("\"\\\" \\\\ \\/ \\b \\f \\n \\r \\t\""));
    assertEquals("\u0000\u001f", JsonReader.parse("\"\\u0000\\u001F\""));
    // The renderer writes only ASCII: a path such as "j\u00f6b \u03a9 1" arrives escaped (protocol-v1.md section 1).
    assertEquals("j\u00f6b \u03a9 1", JsonReader.parse("\"j\\u00f6b \\u03a9 1\""));
    // A character outside the BMP arrives as a surrogate pair and comes out as one code point.
    String grin = (String) JsonReader.parse("\"\\ud83d\\ude00\"");
    assertEquals(1, grin.codePointCount(0, grin.length()));
    assertEquals(0x1F600, grin.codePointAt(0));
    // Text that is not escaped is kept as it is.
    assertEquals("j\u00f6b \u03a9 1", JsonReader.parse("\"j\u00f6b \u03a9 1\""));
  }

  @Test
  void readsWhatJsonWriterWrites() throws IOException {
    Map<String, Object> inner = new LinkedHashMap<String, Object>();
    inner.put("on", Boolean.TRUE);
    inner.put("none", null);
    inner.put("ratio", Double.valueOf(0.1));
    Map<String, Object> tree = new LinkedHashMap<String, Object>();
    tree.put("tricky \"key\"", "q\" b\\ nl\n tab\t nul\u0000 esc\u001b \u00e9 \u03a9 / </script>");
    tree.put("list", Arrays.<Object>asList(Long.valueOf(1), "two", inner, Collections.emptyList()));
    tree.put("big", Long.valueOf(Long.MAX_VALUE));
    StringWriter out = new StringWriter();
    JsonWriter.write(tree, out);
    assertEquals(tree, JsonReader.parse(out.toString()));
  }

  @Test
  void aMalformedTextIsRefusedAtTheOffsetOfTheFault() {
    assertRefusedAt(0, "");
    assertRefusedAt(3, "   ");
    assertRefusedAt(6, "{\"a\":1");
    assertRefusedAt(3, "[1,]");
    assertRefusedAt(5, "{\"a\" 1}");
    assertRefusedAt(7, "{\"a\":1,}");
    assertRefusedAt(1, "{a:1}");
    assertRefusedAt(1, "{'a':1}");
    assertRefusedAt(3, "[1 2]");
    assertRefusedAt(4, "\"abc");
    assertRefusedAt(2, "\"a\\qb\"");
    assertRefusedAt(1, "\"\\u12\"");
    assertRefusedAt(1, "\"\\u12G4\"");
    assertRefusedAt(2, "\"a\tb\"");
    assertRefusedAt(1, "01");
    assertRefusedAt(2, "1.");
    assertRefusedAt(1, "-");
    assertRefusedAt(2, "1e");
    assertRefusedAt(0, "+1");
    assertRefusedAt(0, ".5");
    assertRefusedAt(0, "tru");
    assertRefusedAt(0, "nul");
    assertRefusedAt(0, "True");
    assertRefusedAt(0, "1e999");
    assertRefusedAt(3, "{} x");
    assertRefusedAt(7, "{\"a\":1}{\"b\":2}");
  }

  @Test
  void everyTruncationOfAMessageIsRefused() {
    String full = "{\"type\":\"done\",\"images\":{\"png\":\"C:\\\\a\\\\final.png\"},\"stopped\":false}";
    for (int cut = 0; cut < full.length(); cut++) {
      String truncated = full.substring(0, cut);
      assertThrows(IllegalArgumentException.class, () -> JsonReader.parse(truncated), "cut at " + cut);
    }
    // A line cut one character short names the end of the input.
    assertRefusedAt(full.length() - 1, full.substring(0, full.length() - 1));
  }

  @Test
  void nestingIsLimitedSoAHostileLineCannotOverflowTheStack() {
    int max = JsonReader.MAX_DEPTH;
    assertInstanceOf(List.class, JsonReader.parse(repeat("[", max) + repeat("]", max)));
    assertRefusedAt(max, repeat("[", max + 1) + repeat("]", max + 1));
    assertRefusedAt(max * 5, repeat("{\"a\":", max + 1) + "1" + repeat("}", max + 1));
    assertThrows(IllegalArgumentException.class, () -> JsonReader.parse(repeat("[", 100000)));
  }

  @Test
  void nullInputIsRefusedLikeAnyOtherBadInput() {
    assertThrows(IllegalArgumentException.class, () -> JsonReader.parse(null));
  }
}
