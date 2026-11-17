// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * A minimal JSON reader, hand-written because the plugin carries no runtime dependencies (P-001); the reading
 * counterpart of {@code sh3dgpu.exporter.JsonWriter}. {@link #parse} returns a tree of {@link LinkedHashMap}
 * (keys in the order they were read; a repeated key keeps its last value), {@link ArrayList}, {@link String},
 * {@link Long} for a number written without a fraction or exponent, {@link Double} for any other number,
 * {@link Boolean} and {@code null}. An integer too large for a {@code long} comes back as a {@code Double}.
 *
 * <p>The grammar is RFC 8259's and nothing looser: no comments, no trailing commas, no leading zeros, no
 * single quotes, no unescaped control characters in a string, nothing after the value but white space. A
 * number that does not fit a {@code double} is refused. Nesting deeper than {@link #MAX_DEPTH} is refused, so
 * a hostile line cannot overflow the stack. A {@code \}{@code u} escape becomes one UTF-16 char, so a
 * surrogate pair joins into one code point; a lone surrogate is kept as it is.
 *
 * <p>Every fault throws {@link IllegalArgumentException} whose message ends {@code at offset N}, N being the
 * index into the text where reading failed (the text's length when it ended too soon; the backslash for a bad
 * escape; the first character of an out-of-range number).
 */
public final class JsonReader {
  /** The deepest nesting of arrays and objects accepted; the protocol's messages nest 4 deep at most. */
  public static final int MAX_DEPTH = 64;

  private final String text;
  private int pos;

  private JsonReader(String text) {
    this.text = text;
  }

  /**
   * Reads one JSON value from {@code text}, surrounding white space allowed.
   *
   * @throws IllegalArgumentException if {@code text} is null, empty or not exactly one JSON value
   */
  public static Object parse(String text) {
    if (text == null) {
      throw new IllegalArgumentException("Malformed JSON: no text at offset 0");
    }
    JsonReader reader = new JsonReader(text);
    reader.skipWhitespace();
    Object value = reader.readValue(0);
    reader.skipWhitespace();
    if (reader.pos < text.length()) {
      throw reader.fail("unexpected text after the value");
    }
    return value;
  }

  private IllegalArgumentException fail(String what) {
    return failAt(pos, what);
  }

  private static IllegalArgumentException failAt(int offset, String what) {
    return new IllegalArgumentException("Malformed JSON: " + what + " at offset " + offset);
  }

  private static String describe(char c) {
    return c >= 0x20 && c < 0x7f ? "'" + c + "'" : String.format("U+%04X", (int) c);
  }

  private void skipWhitespace() {
    while (pos < text.length()) {
      char c = text.charAt(pos);
      if (c != ' ' && c != '\t' && c != '\n' && c != '\r') {
        return;
      }
      pos++;
    }
  }

  /** Reads the value that starts at {@code pos}; {@code depth} counts the arrays and objects around it. */
  private Object readValue(int depth) {
    if (pos >= text.length()) {
      throw fail("unexpected end of input");
    }
    char c = text.charAt(pos);
    switch (c) {
      case '{':
        return readObject(depth + 1);
      case '[':
        return readArray(depth + 1);
      case '"':
        return readString();
      case 't':
        return readLiteral("true", Boolean.TRUE);
      case 'f':
        return readLiteral("false", Boolean.FALSE);
      case 'n':
        return readLiteral("null", null);
      default:
        if (c == '-' || (c >= '0' && c <= '9')) {
          return readNumber();
        }
        throw fail("unexpected character " + describe(c));
    }
  }

  private Object readLiteral(String word, Object value) {
    if (!text.startsWith(word, pos)) {
      throw fail("invalid literal, expected " + word);
    }
    pos += word.length();
    return value;
  }

  private Map<String, Object> readObject(int depth) {
    if (depth > MAX_DEPTH) {
      throw fail("nesting deeper than " + MAX_DEPTH);
    }
    pos++; // {
    Map<String, Object> map = new LinkedHashMap<String, Object>();
    skipWhitespace();
    if (pos < text.length() && text.charAt(pos) == '}') {
      pos++;
      return map;
    }
    while (true) {
      skipWhitespace();
      if (pos >= text.length()) {
        throw fail("unexpected end of input");
      }
      if (text.charAt(pos) != '"') {
        throw fail("expected a string key, found " + describe(text.charAt(pos)));
      }
      String key = readString();
      skipWhitespace();
      if (pos >= text.length()) {
        throw fail("unexpected end of input");
      }
      if (text.charAt(pos) != ':') {
        throw fail("expected ':', found " + describe(text.charAt(pos)));
      }
      pos++;
      skipWhitespace();
      map.put(key, readValue(depth));
      skipWhitespace();
      if (pos >= text.length()) {
        throw fail("unexpected end of input");
      }
      char c = text.charAt(pos);
      pos++;
      if (c == '}') {
        return map;
      }
      if (c != ',') {
        throw failAt(pos - 1, "expected ',' or '}', found " + describe(c));
      }
    }
  }

  private List<Object> readArray(int depth) {
    if (depth > MAX_DEPTH) {
      throw fail("nesting deeper than " + MAX_DEPTH);
    }
    pos++; // [
    List<Object> list = new ArrayList<Object>();
    skipWhitespace();
    if (pos < text.length() && text.charAt(pos) == ']') {
      pos++;
      return list;
    }
    while (true) {
      skipWhitespace();
      list.add(readValue(depth));
      skipWhitespace();
      if (pos >= text.length()) {
        throw fail("unexpected end of input");
      }
      char c = text.charAt(pos);
      pos++;
      if (c == ']') {
        return list;
      }
      if (c != ',') {
        throw failAt(pos - 1, "expected ',' or ']', found " + describe(c));
      }
    }
  }

  private String readString() {
    pos++; // opening quote
    StringBuilder out = new StringBuilder();
    while (true) {
      if (pos >= text.length()) {
        throw fail("unterminated string");
      }
      char c = text.charAt(pos);
      if (c == '"') {
        pos++;
        return out.toString();
      }
      if (c < 0x20) {
        throw fail("unescaped control character " + describe(c) + " in a string");
      }
      if (c != '\\') {
        out.append(c);
        pos++;
        continue;
      }
      int escape = pos;
      pos++;
      if (pos >= text.length()) {
        throw fail("unterminated string");
      }
      char e = text.charAt(pos);
      pos++;
      switch (e) {
        case '"':
        case '\\':
        case '/':
          out.append(e);
          break;
        case 'b':
          out.append('\b');
          break;
        case 'f':
          out.append('\f');
          break;
        case 'n':
          out.append('\n');
          break;
        case 'r':
          out.append('\r');
          break;
        case 't':
          out.append('\t');
          break;
        case 'u':
          out.append(readUnicodeEscape(escape));
          break;
        default:
          throw failAt(escape, "invalid escape \\" + e);
      }
    }
  }

  /** Reads the four hex digits at {@code pos}, after a backslash-u that began at {@code escape}. */
  private char readUnicodeEscape(int escape) {
    if (pos + 4 > text.length()) {
      throw failAt(escape, "incomplete \\u escape");
    }
    int code = 0;
    for (int i = 0; i < 4; i++) {
      int digit = Character.digit(text.charAt(pos + i), 16);
      // Character.digit also accepts full-width and other non-ASCII digits; JSON does not.
      if (digit < 0 || text.charAt(pos + i) > 'f') {
        throw failAt(escape, "invalid \\u escape");
      }
      code = code * 16 + digit;
    }
    pos += 4;
    return (char) code;
  }

  private Object readNumber() {
    int start = pos;
    if (text.charAt(pos) == '-') {
      pos++;
    }
    requireDigit();
    if (text.charAt(pos) == '0') {
      pos++; // a leading zero ends the integer part: "01" is "0" followed by stray text
    } else {
      skipDigits();
    }
    boolean integer = true;
    if (pos < text.length() && text.charAt(pos) == '.') {
      integer = false;
      pos++;
      requireDigit();
      skipDigits();
    }
    if (pos < text.length() && (text.charAt(pos) == 'e' || text.charAt(pos) == 'E')) {
      integer = false;
      pos++;
      if (pos < text.length() && (text.charAt(pos) == '+' || text.charAt(pos) == '-')) {
        pos++;
      }
      requireDigit();
      skipDigits();
    }
    String token = text.substring(start, pos);
    if (integer) {
      try {
        return Long.valueOf(token);
      } catch (NumberFormatException tooLarge) {
        // still a JSON number: falls through to a double
      }
    }
    double value = Double.parseDouble(token);
    if (Double.isInfinite(value)) {
      throw failAt(start, "number out of range");
    }
    return Double.valueOf(value);
  }

  private void requireDigit() {
    if (pos >= text.length() || !isDigit(text.charAt(pos))) {
      throw fail(pos >= text.length() ? "unexpected end of input, expected a digit"
          : "expected a digit, found " + describe(text.charAt(pos)));
    }
  }

  private void skipDigits() {
    while (pos < text.length() && isDigit(text.charAt(pos))) {
      pos++;
    }
  }

  private static boolean isDigit(char c) {
    return c >= '0' && c <= '9';
  }
}
