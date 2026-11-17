// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import java.util.LinkedHashMap;
import java.util.Map;
import java.util.regex.Pattern;

/**
 * Per-rule counters that become {@code exportReport} in {@code scene.sh3d_render.json}, so tests (AC-10-2)
 * can see what the exporter removed, dropped or skipped, for example {@code {"G6": {"removedReversed": 120}}}.
 *
 * <p>A rule key is a rule id of the audit table (docs/audit/sunflow-tuning.md) and must match the
 * schema's {@code ^[GTD][0-9]+$}; anything else throws, so a typo cannot reach the JSON. Counters are
 * sums of non-negative counts. Not thread-safe: one report belongs to one export.
 */
public final class ExportReport {
  private static final Pattern RULE_KEY = Pattern.compile("[GTD][0-9]+");

  private final Map<String, Map<String, Long>> counters = new LinkedHashMap<String, Map<String, Long>>();

  /**
   * Adds {@code n} to the counter {@code counter} of rule {@code rule}; the counter appears in the report
   * even if {@code n} is 0.
   *
   * @throws IllegalArgumentException if {@code rule} does not match {@code ^[GTD][0-9]+$}, {@code counter}
   *     is null or empty, or {@code n} is negative
   */
  public void add(String rule, String counter, long n) {
    if (rule == null || !RULE_KEY.matcher(rule).matches()) {
      throw new IllegalArgumentException("Rule key '" + rule + "' does not match ^[GTD][0-9]+$");
    }
    if (counter == null || counter.isEmpty()) {
      throw new IllegalArgumentException("Counter name of rule " + rule + " must not be empty");
    }
    if (n < 0) {
      throw new IllegalArgumentException("Counter " + rule + "." + counter + ": " + n + " is negative");
    }
    Map<String, Long> ofRule = counters.get(rule);
    if (ofRule == null) {
      ofRule = new LinkedHashMap<String, Long>();
      counters.put(rule, ofRule);
    }
    Long sum = ofRule.get(counter);
    ofRule.put(counter, sum == null ? n : sum + n);
  }

  /** The counter's sum; 0 if it was never added. */
  public long get(String rule, String counter) {
    Map<String, Long> ofRule = counters.get(rule);
    Long sum = ofRule == null ? null : ofRule.get(counter);
    return sum == null ? 0 : sum;
  }

  /**
   * A snapshot as the {@code exportReport} object: rule to counter to number, both levels in the order
   * first added, ready for {@link JsonWriter}. Later {@code add} calls do not change it.
   */
  public Map<String, Map<String, Number>> toMap() {
    Map<String, Map<String, Number>> map = new LinkedHashMap<String, Map<String, Number>>();
    for (Map.Entry<String, Map<String, Long>> rule : counters.entrySet()) {
      map.put(rule.getKey(), new LinkedHashMap<String, Number>(rule.getValue()));
    }
    return map;
  }
}
