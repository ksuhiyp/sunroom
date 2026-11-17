// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

/** A job that {@link Renderer#render} started. */
public interface RenderHandle {
  /**
   * Asks the renderer to stop the job; it then ends with a stopped {@code done}, or, if no {@code done} comes within
   * TH-05, the renderer is killed and the job ends with {@link JobOutcome.Kind#STOP_TIMEOUT}. Never blocks; does
   * nothing once the job is over or a stop was already sent.
   */
  void stop();
}
