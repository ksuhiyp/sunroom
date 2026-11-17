// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import java.util.concurrent.CompletableFuture;
import sh3dgpu.sidecar.RendererMessages.Hello;

/**
 * The renderer as the GPU Photo controller sees it: one renderer, shared by every open home, running one job at a
 * time. {@link RendererClient} implements it over protocol v1; tests may script it in memory. Every callback (the
 * {@link JobListener}, busy listeners, the {@code hello} future's dependents) runs on a thread of the renderer, never
 * on the caller's thread or the Swing event thread.
 */
public interface Renderer {
  /**
   * The renderer's {@code hello}, starting the renderer when none runs; the same hello while the process lives.
   * Never blocks. Completes exceptionally with {@link RendererUnavailableException} when there is no usable renderer:
   * not installed, the start failed, an {@code error} came instead of {@code hello}, another protocol version, or
   * no {@code hello} in time.
   */
  CompletableFuture<Hello> hello();

  /**
   * Starts a job. The job slot is reserved at once; then, if the renderer must be (re)started, this waits on the
   * calling thread for its {@code hello} (up to the hello timeout), so call it off the Swing event thread. Then
   * {@code listener} gets the job's {@code status} and {@code frame} messages and exactly one {@code finished}. The
   * {@code render} message is sent before this returns, so the first {@code status} (or even the end of the job) can
   * reach {@code listener} before the caller holds the {@link RenderHandle}: a listener must not rely on it. A
   * listener must not block on this renderer (for example {@code hello().get()}): {@link RendererClient} runs its
   * callbacks one after another on one thread, so it would wait for itself.
   *
   * @param owner who renders, shown to the others while the job runs (the home's name)
   * @throws RendererBusyException if a job runs; it names that job's owner
   * @throws RendererUnavailableException if there is no usable renderer (see {@link #hello()}); the slot is free
   *     again
   */
  RenderHandle render(RenderRequest request, String owner, JobListener listener)
      throws RendererBusyException, RendererUnavailableException;

  /** The owner of the job that holds the slot, or null when it is free. */
  String busyOwner();

  /** {@code listener} runs on a renderer thread each time the slot is taken and each time it is freed. */
  void addBusyListener(Runnable listener);

  void removeBusyListener(Runnable listener);
}
