// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import sh3dgpu.sidecar.RendererMessages.Done;
import sh3dgpu.sidecar.RendererMessages.RendererError;

/** How a job ended; immutable. */
public final class JobOutcome {
  /** The five ways a job ends. */
  public enum Kind {
    /** The renderer sent {@code done}: the job ran to its halt, or was stopped ({@link Done#stopped()}). */
    DONE,
    /**
     * The renderer sent an {@code error} that ends the job (protocol section 4), or any {@code error} before the job's
     * first {@code status}.
     */
    ERROR,
    /** The renderer exited, closed its output or broke the protocol; it is gone and the next job starts a new one. */
    CRASHED,
    /**
     * No {@code done} came within the stop deadline after {@code stop} (the halt deadline while rendering, TH-05 or
     * longer; TH-05 while preparing the GPU; the start-stop deadline before rendering), or within TH-05 of
     * {@code bye}: the renderer was killed. The job counts as stopped;
     * its last preview stands.
     */
    STOP_TIMEOUT,
    /**
     * The renderer acted on a {@code stop} ({@code status stopping} came) but sent no {@code done} within the finish
     * deadline ({@link ClientTimings#finishMs}): the renderer was killed while it wrote the stopped image. The job
     * counts as stopped; its last preview stands.
     */
    FINISH_TIMEOUT
  }

  private final Kind kind;
  private final Done done;
  private final RendererError error;
  private final Integer exitCode;

  private JobOutcome(Kind kind, Done done, RendererError error, Integer exitCode) {
    this.kind = kind;
    this.done = done;
    this.error = error;
    this.exitCode = exitCode;
  }

  /** {@link Kind#DONE}. */
  public static JobOutcome ofDone(Done done) {
    if (done == null) {
      throw new NullPointerException("done");
    }
    return new JobOutcome(Kind.DONE, done, null, null);
  }

  /** {@link Kind#ERROR}. */
  public static JobOutcome ofError(RendererError error) {
    if (error == null) {
      throw new NullPointerException("error");
    }
    return new JobOutcome(Kind.ERROR, null, error, null);
  }

  /** {@link Kind#CRASHED}; {@code exitCode} null when the process's exit code is not known. */
  public static JobOutcome crashed(Integer exitCode) {
    return new JobOutcome(Kind.CRASHED, null, null, exitCode);
  }

  /** {@link Kind#STOP_TIMEOUT}; {@code exitCode} is the killed process's, null when not known. */
  public static JobOutcome stopTimeout(Integer exitCode) {
    return new JobOutcome(Kind.STOP_TIMEOUT, null, null, exitCode);
  }

  /** {@link Kind#FINISH_TIMEOUT}; {@code exitCode} is the killed process's, null when not known. */
  public static JobOutcome finishTimeout(Integer exitCode) {
    return new JobOutcome(Kind.FINISH_TIMEOUT, null, null, exitCode);
  }

  public Kind kind() {
    return kind;
  }

  /** The {@code done} message for {@link Kind#DONE}, else null. */
  public Done done() {
    return done;
  }

  /** The {@code error} message for {@link Kind#ERROR}, else null. */
  public RendererError error() {
    return error;
  }

  /**
   * The renderer process's exit code for {@link Kind#CRASHED}, {@link Kind#STOP_TIMEOUT} and
   * {@link Kind#FINISH_TIMEOUT}, when it is known; null otherwise (and always for {@link Kind#DONE} and
   * {@link Kind#ERROR}, whose process lives on).
   */
  public Integer exitCode() {
    return exitCode;
  }

  @Override
  public String toString() {
    switch (kind) {
      case DONE:
        return "DONE" + (done.stopped() ? " (stopped)" : "");
      case ERROR:
        return "ERROR " + error.rawCode() + ": " + error.message();
      default:
        return kind + (exitCode != null ? " (exit code " + exitCode + ")" : "");
    }
  }
}
