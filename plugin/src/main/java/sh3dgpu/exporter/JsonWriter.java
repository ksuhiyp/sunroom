// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import java.io.IOException;
import java.io.Writer;
import java.util.List;
import java.util.Map;

/**
 * A minimal JSON writer, hand-written because the plugin carries no runtime dependencies (P-001).
 * It writes compact JSON from a tree of {@link Map} (keys in iteration order, so use a
 * {@code LinkedHashMap}), {@link List}, {@link String}, {@link Number}, {@link Boolean} and
 * {@code null}. Anything else, a non-String key, a NaN or an infinite number throws
 * {@link IllegalArgumentException}: JSON has no spelling for them and a silent
 * {@code toString()} would hide a bug in the caller.
 *
 * <p>Characters above U+001F are written as they are, so the caller's {@code Writer} decides the
 * encoding and must be UTF-8 for a file (Windows' default is not): see {@code OutputStreamWriter}
 * with {@code StandardCharsets.UTF_8}. Wrap a file writer in a {@code BufferedWriter}.
 */
public final class JsonWriter {
  private static final char[] HEX = "0123456789abcdef".toCharArray();

  private JsonWriter() {
  }

  /** Writes {@code tree} to {@code out}; does not flush or close it. */
  public static void write(Object tree, Writer out) throws IOException {
    writeValue(tree, out);
  }

  private static void writeValue(Object value, Writer out) throws IOException {
    if (value == null) {
      out.write("null");
    } else if (value instanceof String) {
      writeString((String) value, out);
    } else if (value instanceof Boolean) {
      out.write(value.toString());
    } else if (value instanceof Number) {
      writeNumber((Number) value, out);
    } else if (value instanceof Map) {
      writeMap((Map<?, ?>) value, out);
    } else if (value instanceof List) {
      writeList((List<?>) value, out);
    } else {
      throw new IllegalArgumentException("Cannot write " + value.getClass().getName() + " as JSON");
    }
  }

  private static void writeNumber(Number number, Writer out) throws IOException {
    boolean finite = true;
    if (number instanceof Float) {
      float f = number.floatValue();
      finite = !Float.isNaN(f) && !Float.isInfinite(f);
    } else if (number instanceof Double) {
      double d = number.doubleValue();
      finite = !Double.isNaN(d) && !Double.isInfinite(d);
    }
    if (!finite) {
      throw new IllegalArgumentException("JSON cannot hold the number " + number);
    }
    // Float.toString and Double.toString give the shortest digits that read back to the same value
    // ("0.1", "1.0E10"); both spellings are valid JSON.
    out.write(number.toString());
  }

  private static void writeString(String text, Writer out) throws IOException {
    out.write('"');
    int runStart = 0;
    for (int i = 0; i < text.length(); i++) {
      char c = text.charAt(i);
      if (c >= 0x20 && c != '"' && c != '\\') {
        continue;
      }
      out.write(text, runStart, i - runStart);
      runStart = i + 1;
      switch (c) {
        case '"':
          out.write("\\\"");
          break;
        case '\\':
          out.write("\\\\");
          break;
        case '\n':
          out.write("\\n");
          break;
        case '\r':
          out.write("\\r");
          break;
        case '\t':
          out.write("\\t");
          break;
        case '\b':
          out.write("\\b");
          break;
        case '\f':
          out.write("\\f");
          break;
        default:
          out.write("\\u00");
          out.write(HEX[c >> 4]);
          out.write(HEX[c & 0xF]);
          break;
      }
    }
    out.write(text, runStart, text.length() - runStart);
    out.write('"');
  }

  private static void writeMap(Map<?, ?> map, Writer out) throws IOException {
    out.write('{');
    boolean first = true;
    for (Map.Entry<?, ?> entry : map.entrySet()) {
      Object key = entry.getKey();
      if (!(key instanceof String)) {
        throw new IllegalArgumentException("JSON object keys must be Strings, not "
            + (key == null ? "null" : key.getClass().getName()));
      }
      if (!first) {
        out.write(',');
      }
      first = false;
      writeString((String) key, out);
      out.write(':');
      writeValue(entry.getValue(), out);
    }
    out.write('}');
  }

  private static void writeList(List<?> list, Writer out) throws IOException {
    out.write('[');
    boolean first = true;
    for (Object element : list) {
      if (!first) {
        out.write(',');
      }
      first = false;
      writeValue(element, out);
    }
    out.write(']');
  }
}
