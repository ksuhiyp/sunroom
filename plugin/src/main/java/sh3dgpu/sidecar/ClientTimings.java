// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import sh3dgpu.exporter.ExportConfig;

/** How long the renderer client waits, in milliseconds; immutable. Production values come from {@link #from}. */
public final class ClientTimings {
  private final long helloTimeoutMs;
  private final long stopGraceMs;
  private final long crashDetectMs;

  /**
   * @param helloTimeoutMs how long a started renderer has to send {@code hello}
   * @param stopGraceMs how long a renderer has to end its job after {@code stop}, or to exit after {@code bye},
   *     before it is killed (TH-05)
   * @param crashDetectMs the bound on reporting a renderer that died (TH-06); also how long the client waits for a
   *     process it killed to be gone
   * @throws IllegalArgumentException if a value is not positive
   */
  public ClientTimings(long helloTimeoutMs, long stopGraceMs, long crashDetectMs) {
    if (helloTimeoutMs <= 0 || stopGraceMs <= 0 || crashDetectMs <= 0) {
      throw new IllegalArgumentException("Timings must be positive: " + helloTimeoutMs + ", " + stopGraceMs + ", "
          + crashDetectMs);
    }
    this.helloTimeoutMs = helloTimeoutMs;
    this.stopGraceMs = stopGraceMs;
    this.crashDetectMs = crashDetectMs;
  }

  /** {@code client.helloTimeout_s} of tunables.json, TH-05 and TH-06 of thresholds.json (all in seconds). */
  public static ClientTimings from(ExportConfig config) {
    return new ClientTimings(millis(config.tunable("client.helloTimeout_s")), millis(config.threshold("TH-05")),
        millis(config.threshold("TH-06")));
  }

  private static long millis(double seconds) {
    return Math.round(seconds * 1000);
  }

  public long helloTimeoutMs() {
    return helloTimeoutMs;
  }

  public long stopGraceMs() {
    return stopGraceMs;
  }

  public long crashDetectMs() {
    return crashDetectMs;
  }

  @Override
  public String toString() {
    return "ClientTimings[hello " + helloTimeoutMs + " ms, stop grace " + stopGraceMs + " ms, crash detect "
        + crashDetectMs + " ms]";
  }
}
