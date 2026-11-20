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
import sh3dgpu.sidecar.RendererMessages.Toned;
import sh3dgpu.sidecar.RendererUnavailableException;

/**
 * A {@link Renderer} in memory that the test drives: it completes the {@code hello}, emits a job's messages and ends
 * it, takes or frees the slot for another home, and answers re-tones. The thread that calls those methods plays the
 * renderer's events thread, as {@code RendererClient} would. Like the client, a job's end frees the slot before
 * {@code finished} is delivered, and the busy listeners run after it. A tone of the running job is recorded on its
 * {@link Sent}, a re-tone of a finished job in {@link #retones}.
 */
final class ScriptedRenderer implements Renderer {
  final CompletableFuture<Hello> hello = new CompletableFuture<Hello>();
  final List<Runnable> busyListeners = new CopyOnWriteArrayList<Runnable>();
  final List<Sent> renders = Collections.synchronizedList(new ArrayList<Sent>());
  /** Every re-tone of a finished job asked for, in order; the test completes each {@link Retone#answer}. */
  final List<Retone> retones = new CopyOnWriteArrayList<Retone>();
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
    /** The exposures sent to the running job, in order. */
    final List<Double> tones = new CopyOnWriteArrayList<Double>();

    Sent(RenderRequest request, String owner, JobListener listener) {
      this.request = request;
      this.owner = owner;
      this.listener = listener;
    }

    @Override
    public void stop() {
      stops++;
    }

    @Override
    public void tone(double exposureEv) {
      tones.add(exposureEv);
    }
  }

  /** A re-tone the controller asked for. */
  static final class Retone {
    final Path job;
    final double exposureEv;
    final CompletableFuture<Toned> answer = new CompletableFuture<Toned>();

    Retone(Path job, double exposureEv) {
      this.job = job;
      this.exposureEv = exposureEv;
    }

    /** The renderer re-toned {@code final.png} in the job folder. */
    void answer(Path png) {
      answer.complete(new Toned(job, png, exposureEv, null));
    }

    /** The renderer could not re-tone it. */
    void fail(String message) {
      answer.complete(new Toned(job, null, exposureEv, message));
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
  public CompletableFuture<Toned> tone(Path job, double exposureEv) {
    Retone retone = new Retone(job, exposureEv);
    retones.add(retone);
    return retone.answer;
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

  /** A frame of a renderer 0.2.0: its preview was toned with {@code exposureEv}. */
  void frame(Path image, int seq, int samples, int target, int progress, double exposureEv) {
    last().listener.frame(new Frame(image, seq, samples, target, progress, 0.5 * seq, exposureEv));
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

  /** A {@code done} of a renderer 0.2.0: {@code final.png} was toned with {@code exposureEv}. */
  static Done done(Path png, boolean stopped, int samples, List<String> notes, double exposureEv) {
    return new Done(png, png.resolveSibling("final.exr"), stopped, "gpu", "NVIDIA GeForce RTX 3070 Ti", samples,
        samples > 0 ? 0.3 : null, 0.1, 1.0, stopped ? 0.0 : 0.06, 2957, notes, false, 0.2, exposureEv);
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
