// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import java.awt.image.BufferedImage;
import java.nio.file.Path;

/** Everything the points-of-view window shows at one moment, from {@link PointsOfViewController}. Immutable. */
public final class BatchState {
  private final String deviceLine;
  private final boolean renderEnabled;
  private final boolean stopEnabled;
  private final boolean running;
  private final String statusLine;
  private final int progress;
  private final String elapsed;
  private final String samples;
  private final BufferedImage image;
  private final String message;
  private final boolean error;
  private final Path folder;
  private final RendererReadiness.Offer offer;

  BatchState(String deviceLine, boolean renderEnabled, boolean stopEnabled, boolean running, String statusLine,
             int progress, String elapsed, String samples, BufferedImage image, String message, boolean error,
             Path folder, RendererReadiness.Offer offer) {
    this.deviceLine = deviceLine;
    this.renderEnabled = renderEnabled;
    this.stopEnabled = stopEnabled;
    this.running = running;
    this.statusLine = statusLine;
    this.progress = progress;
    this.elapsed = elapsed;
    this.samples = samples;
    this.image = image;
    this.message = message;
    this.error = error;
    this.folder = folder;
    this.offer = offer;
  }

  /** The GPU, its memory, the driver and LuxCore, or that there is no GPU renderer, as GPU Photo's. */
  public String deviceLine() {
    return deviceLine;
  }

  /** Render… can start a batch: a usable renderer, no batch running, the renderer free. */
  public boolean renderEnabled() {
    return renderEnabled;
  }

  /** Stop can stop the running batch. */
  public boolean stopEnabled() {
    return stopEnabled;
  }

  /** A batch runs, from Render… to its end: the window's settings are locked meanwhile. */
  public boolean running() {
    return running;
  }

  /**
   * While a batch runs: the view ("View 2 of 3: Kitchen") and its job's phase; after it, how it ended; while another
   * home's job holds the renderer, the line naming it.
   */
  public String statusLine() {
    return statusLine;
  }

  /** The running view's progress, 0 to 100; -1 while its first preview has not come (an indeterminate bar). */
  public int progress() {
    return progress;
  }

  /** {@code m:ss} since Render… was clicked; after a batch, its length. Empty before the first batch. */
  public String elapsed() {
    return elapsed;
  }

  /** The running view's samples, {@code 30/64}; empty before its first preview. */
  public String samples() {
    return samples;
  }

  /** The latest preview, or the image last saved; null when there is none. */
  public BufferedImage image() {
    return image;
  }

  /** What the user should know: the end of a batch (what was saved, what failed and why), or the renderer's state. */
  public String message() {
    return message;
  }

  /** Whether {@link #message} tells of a failure. */
  public boolean error() {
    return error;
  }

  /** The folder of the last batch, for Open folder; null before the first batch. */
  public Path folder() {
    return folder;
  }

  /** What the window offers to do about the renderer, as GPU Photo's ({@link ViewState#offer()}). Never null. */
  public RendererReadiness.Offer offer() {
    return offer;
  }
}
