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

  /**
   * Sets the job's exposure (protocol section 5.4, renderer 0.2.0): its next previews and its {@code final.png} are
   * toned with it, and nothing answers. Fire and forget: never blocks, does nothing once the job is over. A tone that
   * reaches the renderer after it toned {@code final.png} is not in it ({@link RendererMessages.Done#exposureEv()}
   * says which value is); re-tone the finished job then ({@link Renderer#tone}).
   *
   * @param exposureEv the exposure, EV, within the schema's range (-20 to 20)
   * @throws IllegalArgumentException if {@code exposureEv} is not a number in that range
   */
  void tone(double exposureEv);
}
