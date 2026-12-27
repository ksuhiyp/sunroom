// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import java.awt.image.BufferedImage;

/**
 * Everything the GPU Photo dialog shows that {@link GpuPhotoController} decides (spec section 6.1), at one moment.
 * Immutable; the image is never drawn into once it is in a state. Texts are ready to show; none is null except
 * {@link #message()} and {@link #busyElsewhere()}.
 */
public final class ViewState {
  private final String deviceLine;
  private final boolean gpu;
  private final String renderLabel;
  private final String statusLine;
  private final int progress;
  private final String elapsed;
  private final String samples;
  private final BufferedImage image;
  private final String message;
  private final boolean error;
  private final boolean renderEnabled;
  private final boolean stopEnabled;
  private final boolean saveEnabled;
  private final String busyElsewhere;
  private final double exposureEv;
  private final boolean exposureEnabled;
  private final RendererReadiness.Offer offer;

  ViewState(String deviceLine, boolean gpu, String renderLabel, String statusLine, int progress, String elapsed,
            String samples, BufferedImage image, String message, boolean error, boolean renderEnabled,
            boolean stopEnabled, boolean saveEnabled, String busyElsewhere, double exposureEv,
            boolean exposureEnabled, RendererReadiness.Offer offer) {
    this.deviceLine = deviceLine;
    this.gpu = gpu;
    this.renderLabel = renderLabel;
    this.statusLine = statusLine;
    this.progress = progress;
    this.elapsed = elapsed;
    this.samples = samples;
    this.image = image;
    this.message = message;
    this.error = error;
    this.renderEnabled = renderEnabled;
    this.stopEnabled = stopEnabled;
    this.saveEnabled = saveEnabled;
    this.busyElsewhere = busyElsewhere;
    this.exposureEv = exposureEv;
    this.exposureEnabled = exposureEnabled;
    this.offer = offer;
  }

  /**
   * The device line: {@code NVIDIA GeForce RTX 3070 Ti · 8 GB · driver 621.01 · LuxCore 2.10.1 · OptiX}; without a
   * usable GPU renderer, that there is none; while the GPU and the renderer are checked, or a renderer is installed,
   * that.
   */
  public String deviceLine() {
    return deviceLine;
  }

  /** Whether the renderer found a CUDA GPU. */
  public boolean gpu() {
    return gpu;
  }

  /** The Render button's text: always {@code Render} (GPU only, BL-232). */
  public String renderLabel() {
    return renderLabel;
  }

  /**
   * What is happening: exporting, loading or using the loaded home, "Preparing GPU… m:ss", rendering, stopping, how
   * the last job ended, or "Rendering <i>other home</i>…"; empty when there is nothing to say.
   */
  public String statusLine() {
    return statusLine;
  }

  /**
   * The progress bar, 0 to 100; -1 for an indeterminate bar (exporting, loading, using the loaded home, preparing the
   * GPU).
   */
  public int progress() {
    return progress;
  }

  /** Time since Render was clicked, {@code m:ss}; frozen when the job ends; empty before the first job. */
  public String elapsed() {
    return elapsed;
  }

  /** Samples per pixel, {@code 30/64}, or {@code 30} when the job has no sample halt; empty before a preview. */
  public String samples() {
    return samples;
  }

  /** The latest preview, or the final image; null when there is none. */
  public BufferedImage image() {
    return image;
  }

  /** A sentence for the user (renderer notes, why something failed), or null. */
  public String message() {
    return message;
  }

  /** Whether {@link #message()} reports a failure. */
  public boolean error() {
    return error;
  }

  public boolean renderEnabled() {
    return renderEnabled;
  }

  public boolean stopEnabled() {
    return stopEnabled;
  }

  public boolean saveEnabled() {
    return saveEnabled;
  }

  /** The name of the home whose job holds the renderer, when it is another home's; else null. */
  public String busyElsewhere() {
    return busyElsewhere;
  }

  /**
   * The brightness: the offset on the automatic exposure, EV, in thirds from -3 to 3 (0 is Auto). The running job's
   * previews and the shown finished image follow it; the next render of the home starts with it.
   */
  public double exposureEv() {
    return exposureEv;
  }

  /** Whether the brightness can be changed: a job runs, or a finished job's image is shown and can be re-toned. */
  public boolean exposureEnabled() {
    return exposureEnabled;
  }

  /**
   * What the window offers to do about the renderer (P3-5): Install renderer… when there is none or an older one,
   * Reinstall renderer… when the one there will not start; {@link RendererReadiness.Offer#NONE} otherwise. Never null.
   */
  public RendererReadiness.Offer offer() {
    return offer;
  }

  @Override
  public String toString() {
    return "ViewState[device=" + deviceLine + ", gpu=" + gpu + ", render=" + renderLabel + ", status=" + statusLine
        + ", progress=" + progress + ", elapsed=" + elapsed + ", samples=" + samples
        + ", image=" + (image != null ? image.getWidth() + "x" + image.getHeight() : "none")
        + ", message=" + message + ", error=" + error + ", renderEnabled=" + renderEnabled
        + ", stopEnabled=" + stopEnabled + ", saveEnabled=" + saveEnabled + ", busyElsewhere=" + busyElsewhere
        + ", exposureEv=" + exposureEv + ", exposureEnabled=" + exposureEnabled + ", offer=" + offer + "]";
  }
}
