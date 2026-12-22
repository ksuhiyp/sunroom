// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

/**
 * The renderer's job slot, kept by one owner for a series of jobs ({@link Renderer#hold}): a batch of views renders
 * one job after another through it, and no other job can take the slot between two of them (design P3-2 section
 * 5.5). Its jobs run as {@link Renderer#render}'s do, with this owner; the slot stays taken from the hold to its
 * {@link #release()}, whatever its jobs do, a crash included.
 */
public interface RendererHold {
  /** Who holds the slot: {@link Renderer#busyOwner()} meanwhile. */
  String owner();

  /**
   * As Renderer.render, in the held slot: refused (busy, naming this owner) while this hold's previous job runs.
   * A renderer that crashed or was killed is started again here, as by {@link Renderer#render}; a job that cannot
   * start leaves the slot held.
   *
   * @throws RendererBusyException if this hold's previous job still runs; it names {@link #owner()}
   * @throws RendererUnavailableException if there is no usable renderer (see {@link Renderer#hello()})
   * @throws IllegalStateException if this hold was released
   */
  RenderHandle render(RenderRequest request, JobListener listener)
      throws RendererBusyException, RendererUnavailableException;

  /** Frees the slot, at once or, while a job of this hold runs, when it ends. Idempotent; never throws. */
  void release();
}
