// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import sh3dgpu.exporter.ExportConfig;

/**
 * How long the renderer client waits, in milliseconds; immutable. Production values come from {@link #from}.
 *
 * <p>The stop deadlines (P3-3, design section 5.6, protocol section 6): a stop before the job's first status waits
 * {@link #startStopMs}, which grows with the package's size and the image's megapixels, plus the memory check's
 * nvidia-smi wait; after {@code loading} or {@code reusing}, {@link #stopWithinMs} of the renderer's
 * {@code stopWithin_s}; after {@code preparing-gpu}, TH-05; after {@code rendering}, {@link #stopHaltMs}, the later of
 * TH-05 and a figure that grows with the megapixels (ruling R34: TH-05 stays the bar for {@code stopping}, this is
 * when the client kills); after {@code stopping}, {@link #finishMs}, which grows with the megapixels. Each fitted
 * figure is multiplied by the margin. A MB is a MiB (2^20 bytes) and a megapixel 10^6 pixels, as the renderer counts
 * them ({@code vram_check.stop_within_s}).
 */
public final class ClientTimings {
  private static final double MIB = 1 << 20;
  private static final double MEGAPIXEL = 1e6;

  private final long helloTimeoutMs;
  private final long stopGraceMs;
  private final long crashDetectMs;
  private final double startStopBaseS;
  private final double startStopPerMBS;
  private final double startStopPerMPS;
  private final double nvidiaSmiTimeoutS;
  private final double stopHaltBaseS;
  private final double stopHaltPerMPS;
  private final double finishBaseS;
  private final double finishPerMPS;
  private final double slowPcMargin;

  /**
   * Timings whose stop deadlines all equal {@code stopGraceMs}, whatever the job's size: {@link #startStopMs},
   * {@link #stopHaltMs} and {@link #finishMs} are {@code stopGraceMs}, and {@link #stopWithinMs} is the renderer's
   * figure itself (margin 1).
   *
   * @param helloTimeoutMs how long a started renderer has to send {@code hello}
   * @param stopGraceMs how long a renderer has to end its job after {@code stop} while it renders, or to exit after
   *     {@code bye}, before it is killed (TH-05)
   * @param crashDetectMs the bound on reporting a renderer that died (TH-06); also how long the client waits for a
   *     process it killed to be gone
   * @throws IllegalArgumentException if a value is not positive
   */
  public ClientTimings(long helloTimeoutMs, long stopGraceMs, long crashDetectMs) {
    this(helloTimeoutMs, stopGraceMs, crashDetectMs, stopGraceMs / 1000.0, 0, 0, 0, stopGraceMs / 1000.0, 0,
        stopGraceMs / 1000.0, 0, 1);
  }

  /**
   * Timings with the stop deadlines of their own (seconds, as in {@code config/tunables.json}'s {@code client}).
   *
   * @param helloTimeoutMs how long a started renderer has to send {@code hello}
   * @param stopGraceMs TH-05: how long a renderer has to end its job after {@code stop} while it prepares the GPU,
   *     or to exit after {@code bye}, before it is killed; the least the halt deadline after {@code rendering} is
   * @param crashDetectMs TH-06, as in the short constructor
   * @param startStopBaseS {@code client.startStopBase_s}
   * @param startStopPerMBS {@code client.startStopPerMB_s}, per MiB of the package (its JSON and its {@code .glb})
   * @param startStopPerMPS {@code client.startStopPerMP_s}, per megapixel of the image
   * @param nvidiaSmiTimeoutS {@code client.nvidiaSmiTimeout_s}: how long the renderer's one nvidia-smi call before
   *     the first status may take; added, not multiplied, to the start-stop deadline
   * @param stopHaltBaseS {@code client.stopHaltBase_s}
   * @param stopHaltPerMPS {@code client.stopHaltPerMP_s}, per megapixel of the image
   * @param finishBaseS {@code client.finishBase_s}
   * @param finishPerMPS {@code client.finishPerMP_s}, per megapixel of the image
   * @param slowPcMargin {@code client.slowPcMargin}, which multiplies every fitted figure (not TH-05, not the
   *     nvidia-smi wait)
   * @throws IllegalArgumentException if a time is not positive, a base or the margin is not a positive finite
   *     number, or a per-unit figure or the nvidia-smi wait is negative or not finite
   */
  public ClientTimings(long helloTimeoutMs, long stopGraceMs, long crashDetectMs, double startStopBaseS,
                       double startStopPerMBS, double startStopPerMPS, double nvidiaSmiTimeoutS,
                       double stopHaltBaseS, double stopHaltPerMPS, double finishBaseS, double finishPerMPS,
                       double slowPcMargin) {
    if (helloTimeoutMs <= 0 || stopGraceMs <= 0 || crashDetectMs <= 0) {
      throw new IllegalArgumentException("Timings must be positive: " + helloTimeoutMs + ", " + stopGraceMs + ", "
          + crashDetectMs);
    }
    if (!positive(startStopBaseS) || !positive(stopHaltBaseS) || !positive(finishBaseS) || !positive(slowPcMargin)) {
      throw new IllegalArgumentException("The stop deadlines' bases and margin must be positive: " + startStopBaseS
          + ", " + stopHaltBaseS + ", " + finishBaseS + ", " + slowPcMargin);
    }
    if (!notNegative(startStopPerMBS) || !notNegative(startStopPerMPS) || !notNegative(nvidiaSmiTimeoutS)
        || !notNegative(stopHaltPerMPS) || !notNegative(finishPerMPS)) {
      throw new IllegalArgumentException("The stop deadlines' per-unit figures and nvidia-smi wait must not be "
          + "negative: " + startStopPerMBS + ", " + startStopPerMPS + ", " + nvidiaSmiTimeoutS + ", "
          + stopHaltPerMPS + ", " + finishPerMPS);
    }
    this.helloTimeoutMs = helloTimeoutMs;
    this.stopGraceMs = stopGraceMs;
    this.crashDetectMs = crashDetectMs;
    this.startStopBaseS = startStopBaseS;
    this.startStopPerMBS = startStopPerMBS;
    this.startStopPerMPS = startStopPerMPS;
    this.nvidiaSmiTimeoutS = nvidiaSmiTimeoutS;
    this.stopHaltBaseS = stopHaltBaseS;
    this.stopHaltPerMPS = stopHaltPerMPS;
    this.finishBaseS = finishBaseS;
    this.finishPerMPS = finishPerMPS;
    this.slowPcMargin = slowPcMargin;
  }

  /**
   * {@code client.helloTimeout_s} and the stop deadlines' {@code client.*} figures of tunables.json, TH-05 and TH-06
   * of thresholds.json (all in seconds).
   */
  public static ClientTimings from(ExportConfig config) {
    return new ClientTimings(millis(config.tunable("client.helloTimeout_s")), millis(config.threshold("TH-05")),
        millis(config.threshold("TH-06")), config.tunable("client.startStopBase_s"),
        config.tunable("client.startStopPerMB_s"), config.tunable("client.startStopPerMP_s"),
        config.tunable("client.nvidiaSmiTimeout_s"), config.tunable("client.stopHaltBase_s"),
        config.tunable("client.stopHaltPerMP_s"), config.tunable("client.finishBase_s"),
        config.tunable("client.finishPerMP_s"), config.tunable("client.slowPcMargin"));
  }

  private static long millis(double seconds) {
    return Math.round(seconds * 1000);
  }

  private static boolean positive(double value) {
    return value > 0 && !Double.isInfinite(value);   // NaN is not > 0
  }

  private static boolean notNegative(double value) {
    return value >= 0 && !Double.isInfinite(value);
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

  /**
   * How long a stop sent before the job's first status, or after a first status without {@code stopWithin_s}, may
   * wait for {@code done}: margin × ({@code startStopBase_s} + {@code startStopPerMB_s} × MiB +
   * {@code startStopPerMP_s} × megapixels) + {@code nvidiaSmiTimeout_s} (ruling R35: a GPU job's memory check calls
   * nvidia-smi once before its first status, which a hung one holds up to that timeout and a stop cannot interrupt).
   * No texture term: the renderer counts its textures in {@code stopWithin_s}.
   *
   * @param packageBytes the package's JSON and {@code .glb} on disk, bytes (0 when not known)
   * @param pixels the image's width × height (0 when not known)
   * @throws IllegalArgumentException if a size is negative
   */
  public long startStopMs(long packageBytes, long pixels) {
    if (packageBytes < 0 || pixels < 0) {
      throw new IllegalArgumentException("Sizes must not be negative: " + packageBytes + ", " + pixels);
    }
    return millis(slowPcMargin * (startStopBaseS + startStopPerMBS * packageBytes / MIB
        + startStopPerMPS * pixels / MEGAPIXEL) + nvidiaSmiTimeoutS);
  }

  /**
   * How long a stop sent once the job renders may wait for {@code stopping} (or {@code done}) before the renderer is
   * killed: the later of TH-05 and margin × ({@code stopHaltBase_s} + {@code stopHaltPerMP_s} × megapixels), the
   * stretch from the stop to LuxCore's halt (an output read or a poll in progress, then {@code Stop()}), which grows
   * with the image (ruling R34). TH-05 stays the bar the renderer's {@code stopping} is held to (AC-07-1); this is only
   * when the client gives up on it.
   *
   * @param pixels the image's width × height (0 when not known)
   * @throws IllegalArgumentException if {@code pixels} is negative
   */
  public long stopHaltMs(long pixels) {
    if (pixels < 0) {
      throw new IllegalArgumentException("Pixels must not be negative: " + pixels);
    }
    return Math.max(stopGraceMs, millis(slowPcMargin * (stopHaltBaseS + stopHaltPerMPS * pixels / MEGAPIXEL)));
  }

  /**
   * How long a stopped job may take from its {@code stopping} to its {@code done} (the stopped write): margin ×
   * ({@code finishBase_s} + {@code finishPerMP_s} × megapixels).
   *
   * @param pixels the image's width × height (0 when not known)
   * @throws IllegalArgumentException if {@code pixels} is negative
   */
  public long finishMs(long pixels) {
    if (pixels < 0) {
      throw new IllegalArgumentException("Pixels must not be negative: " + pixels);
    }
    return millis(slowPcMargin * (finishBaseS + finishPerMPS * pixels / MEGAPIXEL));
  }

  /**
   * How long a stop may wait after the renderer announced {@code stopWithin_s} on the job's first status: margin ×
   * that figure.
   *
   * @throws IllegalArgumentException if {@code stopWithinS} is not a positive finite number
   */
  public long stopWithinMs(double stopWithinS) {
    if (!positive(stopWithinS)) {
      throw new IllegalArgumentException("stopWithin_s must be a positive number: " + stopWithinS);
    }
    return millis(slowPcMargin * stopWithinS);
  }

  @Override
  public String toString() {
    return "ClientTimings[hello " + helloTimeoutMs + " ms, stop grace " + stopGraceMs + " ms, crash detect "
        + crashDetectMs + " ms, start-stop " + startStopBaseS + " s + " + startStopPerMBS + " s/MiB + "
        + startStopPerMPS + " s/MP (+ nvidia-smi " + nvidiaSmiTimeoutS + " s), halt " + stopHaltBaseS + " s + "
        + stopHaltPerMPS + " s/MP, finish " + finishBaseS + " s + " + finishPerMPS + " s/MP, margin " + slowPcMargin
        + "]";
  }
}
