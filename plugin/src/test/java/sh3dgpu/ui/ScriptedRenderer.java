// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.function.Consumer;
import sh3dgpu.sidecar.JobListener;
import sh3dgpu.sidecar.JobOutcome;
import sh3dgpu.sidecar.RenderHandle;
import sh3dgpu.sidecar.RenderRequest;
import sh3dgpu.sidecar.Renderer;
import sh3dgpu.sidecar.RendererBusyException;
import sh3dgpu.sidecar.RendererMessages.Done;
import sh3dgpu.sidecar.RendererMessages.Frame;
import sh3dgpu.sidecar.RendererMessages.Hello;
import sh3dgpu.sidecar.RendererMessages.Status;
import sh3dgpu.sidecar.RendererUnavailableException;

/**
 * A {@link Renderer} in memory that the test drives: it completes the {@code hello}, emits a job's messages and ends
 * it, and takes or frees the slot for another home. The thread that calls those methods plays the renderer's events
 * thread, as {@code RendererClient} would. Like the client, a job's end frees the slot before {@code finished} is
 * delivered, and the busy listeners run after it.
 */
final class ScriptedRenderer implements Renderer {
  final CompletableFuture<Hello> hello = new CompletableFuture<Hello>();
  final List<Runnable> busyListeners = new CopyOnWriteArrayList<Runnable>();
  final List<Sent> renders = Collections.synchronizedList(new ArrayList<Sent>());
  /** When set, {@link #render} throws it (the slot stays free). */
  volatile RendererUnavailableException unavailableOnRender;
  /** When set, runs inside {@link #render} before it returns: a {@code status} can precede the handle. */
  volatile Consumer<JobListener> duringRender;
  private String owner;

  /** A job the controller sent, and what it asked of it. */
  static final class Sent implements RenderHandle {
    final RenderRequest request;
    final String owner;
    final JobListener listener;
    volatile int stops;

    Sent(RenderRequest request, String owner, JobListener listener) {
      this.request = request;
      this.owner = owner;
      this.listener = listener;
    }

    @Override
    public void stop() {
      stops++;
    }
  }

  @Override
  public CompletableFuture<Hello> hello() {
    return hello;
  }

  @Override
  public RenderHandle render(RenderRequest request, String owner, JobListener listener)
      throws RendererBusyException {
    synchronized (this) {
      if (this.owner != null) {
        throw new RendererBusyException(this.owner);
      }
      if (unavailableOnRender != null) {
        throw unavailableOnRender;
      }
      this.owner = owner;
    }
    fireBusy();
    Sent sent = new Sent(request, owner, listener);
    renders.add(sent);
    Consumer<JobListener> early = duringRender;
    if (early != null) {
      early.accept(listener);
    }
    return sent;
  }

  @Override
  public synchronized String busyOwner() {
    return owner;
  }

  @Override
  public void addBusyListener(Runnable listener) {
    busyListeners.add(listener);
  }

  @Override
  public void removeBusyListener(Runnable listener) {
    busyListeners.remove(listener);
  }

  // ---- what the test drives ----

  /** The job sent last. */
  Sent last() {
    synchronized (renders) {
      if (renders.isEmpty()) {
        throw new AssertionError("no render was sent");
      }
      return renders.get(renders.size() - 1);
    }
  }

  void status(String phase) {
    last().listener.status(new Status(phase, 0.5));
  }

  void frame(Path image, int seq, int samples, int target, int progress) {
    last().listener.frame(new Frame(image, seq, samples, target, progress, 0.5 * seq));
  }

  /** Ends the last job: the slot is freed, then {@code finished}, then the busy listeners. */
  void finish(JobOutcome outcome) {
    synchronized (this) {
      owner = null;
    }
    last().listener.finished(outcome);
    fireBusy();
  }

  /** A {@code done}; {@code png} is {@code final.png} in the job folder. */
  static Done done(Path png, boolean stopped, int samples, List<String> notes) {
    return new Done(png, png.resolveSibling("final.exr"), stopped, "gpu", "NVIDIA GeForce RTX 3070 Ti", samples,
        samples > 0 ? 0.3 : null, 0.1, 1.0, stopped ? 0.0 : 0.06, 2957, notes);
  }

  /** Another home's job takes the slot. */
  void takeFor(String otherHome) {
    synchronized (this) {
      owner = otherHome;
    }
    fireBusy();
  }

  /** Another home's job takes the slot, and nobody is told yet (a render races with it). */
  synchronized void takeSilentlyFor(String otherHome) {
    owner = otherHome;
  }

  /** Another home's job ends. */
  void free() {
    synchronized (this) {
      owner = null;
    }
    fireBusy();
  }

  private void fireBusy() {
    for (Runnable listener : busyListeners) {
      listener.run();
    }
  }
}
