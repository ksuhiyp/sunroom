// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import sh3dgpu.sidecar.RendererMessages.Frame;
import sh3dgpu.sidecar.RendererMessages.Status;

/**
 * What a job reports, in the order the renderer sent it. The methods are called one at a time on a renderer thread
 * (for {@link RendererClient}, its events thread; never the caller's thread or the Swing event thread): zero or more
 * {@link #status} and {@link #frame} calls, then exactly one {@link #finished}, after which nothing more comes. They
 * should return quickly (post to the event thread); an exception they throw is logged and ignored.
 */
public interface JobListener {
  /**
   * The job moved to a new phase. The first status is {@code loading} (the scene is built) or {@code reusing} (the
   * kept scene serves), and comes once the renderer has read the package; a job stopped or failing before that gets
   * no status at all, its {@link #finished} is the first call.
   */
  void status(Status status);

  /** A new preview is in {@code preview.png}; read it briefly and close it. */
  void frame(Frame frame);

  /** The job is over. */
  void finished(JobOutcome outcome);
}
