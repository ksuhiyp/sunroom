// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.Reader;
import java.nio.charset.StandardCharsets;
import java.util.Properties;
import java.util.regex.Pattern;

/**
 * The thresholds of config/thresholds.json and the tuning values of config/tunables.json, as the
 * build packed them into the plugin (resource {@code /sh3dgpu/exporter/config.properties}, written
 * by the {@code generateExportConfig} task in plugin/build.gradle.kts). Nothing here is a literal:
 * a value changes in the JSON file and the next build carries it (CLAUDE.md, Requirements).
 *
 * <p>Thresholds are keyed by id ({@code TH-11}); tunables by their dotted JSON path
 * ({@code lightUnits.kPoint_W}, {@code presets.draft.haltSamples}). The two never mix.
 */
public final class ExportConfig {
  static final String RESOURCE = "/sh3dgpu/exporter/config.properties";
  /** Marks a threshold whose JSON value is a string (TH-01 "7.4", TH-25 "1:1 / 2:1"), not a number. */
  static final String TEXT_MARKER_SUFFIX = ".text";

  private static final Pattern THRESHOLD_ID = Pattern.compile("TH-\\d+");
  private static final String THRESHOLD_PREFIX = "TH-";

  private final Properties values;

  private ExportConfig(Properties values) {
    this.values = values;
  }

  /** Reads the packed config from the class path; fails if the build did not pack it. */
  public static ExportConfig load() {
    try (InputStream in = ExportConfig.class.getResourceAsStream(RESOURCE)) {
      if (in == null) {
        throw new IllegalStateException(RESOURCE + " is missing: the build packs it from config/*.json");
      }
      Properties values = new Properties();
      try (Reader reader = new InputStreamReader(in, StandardCharsets.UTF_8)) {
        values.load(reader);
      }
      return new ExportConfig(values);
    } catch (IOException e) {
      throw new IllegalStateException("Cannot read " + RESOURCE, e);
    }
  }

  /** A numeric threshold. A threshold whose value is text (TH-01, TH-25) throws: use {@link #thresholdText}. */
  public double threshold(String id) {
    String text = thresholdText(id);
    if (values.containsKey(id + TEXT_MARKER_SUFFIX)) {
      throw new IllegalStateException("Threshold " + id + " is text (" + text + "), not a number: use thresholdText()");
    }
    return parse(id, text);
  }

  /** Any threshold's value as text, exactly as thresholds.json spells it. */
  public String thresholdText(String id) {
    String text = THRESHOLD_ID.matcher(id).matches() ? values.getProperty(id) : null;
    if (text == null) {
      throw new IllegalStateException("Unknown threshold " + id + " (not in config/thresholds.json)");
    }
    return text;
  }

  /** A tuning value by its dotted path in tunables.json. */
  public double tunable(String key) {
    String text = key.startsWith(THRESHOLD_PREFIX) ? null : values.getProperty(key);
    if (text == null) {
      throw new IllegalStateException("Unknown tunable " + key + " (not in config/tunables.json)");
    }
    return parse(key, text);
  }

  private static double parse(String key, String text) {
    try {
      return Double.parseDouble(text);
    } catch (NumberFormatException e) {
      throw new IllegalStateException("Config value " + key + " is not a number: " + text, e);
    }
  }
}
