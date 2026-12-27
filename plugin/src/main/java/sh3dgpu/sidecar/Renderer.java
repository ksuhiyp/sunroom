// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import java.nio.file.Path;
import java.util.concurrent.CompletableFuture;
import sh3dgpu.sidecar.RendererMessages.Hello;
import sh3dgpu.sidecar.RendererMessages.Toned;

/**
 * The renderer as the GPU Photo controller sees it: one renderer, shared by every open home, running one job at a
 * time. {@link RendererClient} implements it over protocol v1; tests may script it in memory. Every callback (the
 * {@link JobListener}, busy listeners, the dependents of the {@code hello} and {@code tone} futures) runs on a thread
 * of the renderer, never on the caller's thread or the Swing event thread.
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
   * @throws RendererBusyException if a job runs or a {@link #hold} exists; it names that job's or hold's owner
   * @throws RendererUnavailableException if there is no usable renderer (see {@link #hello()}); the slot is free
   *     again
   */
  RenderHandle render(RenderRequest request, String owner, JobListener listener)
      throws RendererBusyException, RendererUnavailableException;

  /**
   * Reserves the job slot for a series of jobs of one owner until released; busyOwner() is owner meanwhile.
   * Meanwhile {@link #render} and {@code hold} are refused, naming {@code owner}, and the jobs go through
   * {@link RendererHold#render}. Starts nothing: a renderer is started, when none runs, by the hold's first job. The
   * busy listeners run when the hold is taken and when it is freed, not for each of its jobs (the slot stays taken
   * between them).
   *
   * @param owner who renders, shown to the others while the hold lasts
   * @throws RendererBusyException if a job runs or another hold exists; it names that job's or hold's owner
   */
  RendererHold hold(String owner) throws RendererBusyException;

  /**
   * Re-tones a finished job's image without rendering (protocol section 5.4, renderer 0.2.0): its
   * {@code final.npz} is toned with {@code exposureEv} into its {@code final.png}. Never blocks and never takes the
   * job slot: a re-tone can go while any job runs, and the renderer is started when none runs (a re-tone works for a
   * job of an earlier renderer process). The future completes with a {@code toned} whose {@code job} equals
   * {@code job}: the first with {@code exposureEv} too, else the first for the job, so several re-tones can wait at
   * once and a {@code toned} nobody asked for does not take another value's place; its {@code image} is null, with a
   * {@code message}, when the job could not be re-toned (its folder is gone, or {@code final.png} is held open by
   * another program for a moment). It fails with
   * {@link RendererUnavailableException} when there is no usable renderer or it exits before answering. A
   * {@code toned} nobody waits for is logged and dropped. Not for the running job's folder: the renderer takes that
   * as the running job's exposure and sends no answer; use {@link RenderHandle#tone}.
   *
   * @param job the finished job's folder, an absolute path
   * @param exposureEv the exposure, EV (the offset on the automatic exposure for tonemap {@code auto})
   * @throws IllegalArgumentException if {@code job} is null or relative, or {@code exposureEv} is not a number in the
   *     schema's range (-20 to 20)
   */
  CompletableFuture<Toned> tone(Path job, double exposureEv);

  /** What the next renderer process is started with: what was found, or why there is none. */
  RendererCommand command();

  /**
   * Looks for the renderer again, so that one installed or replaced since is used; does nothing while a renderer
   * process runs. Reads the file system; call it off the Swing event thread.
   */
  void refresh();

  /**
   * Ends the renderer process, so that its folder can be replaced: sends {@code bye}, waits up to TH-05 and kills it
   * otherwise. The renderer stays usable: the next use starts another process. Blocks; call it off the Swing event
   * thread.
   *
   * @return true once no process runs; false, with nothing sent, when a job or a {@link #hold} has the slot
   */
  boolean endRenderer();

  /** The owner of the hold or the job that has the slot, or null when it is free. */
  String busyOwner();

  /** {@code listener} runs on a renderer thread each time the slot is taken and each time it is freed. */
  void addBusyListener(Runnable listener);

  void removeBusyListener(Runnable listener);
}
