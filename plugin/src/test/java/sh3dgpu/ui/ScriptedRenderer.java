// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.Consumer;
import sh3dgpu.sidecar.JobListener;
import sh3dgpu.sidecar.JobOutcome;
import sh3dgpu.sidecar.RenderHandle;
import sh3dgpu.sidecar.RenderRequest;
import sh3dgpu.sidecar.Renderer;
import sh3dgpu.sidecar.RendererBusyException;
import sh3dgpu.sidecar.RendererCommand;
import sh3dgpu.sidecar.RendererHold;
import sh3dgpu.sidecar.RendererMessages.Done;
import sh3dgpu.sidecar.RendererMessages.Frame;
import sh3dgpu.sidecar.RendererMessages.Hello;
import sh3dgpu.sidecar.RendererMessages.Status;
import sh3dgpu.sidecar.RendererMessages.TexturesReduced;
import sh3dgpu.sidecar.RendererMessages.Toned;
import sh3dgpu.sidecar.RendererUnavailableException;

/**
 * A {@link Renderer} in memory that the test drives: it completes the {@code hello}, emits a job's messages and ends
 * it, takes or frees the slot for another home, and answers re-tones. The thread that calls those methods plays the
 * renderer's events thread, as {@code RendererClient} would. Like the client, a job's end frees the slot before
 * {@code finished} is delivered, and the busy listeners run after it. A tone of the running job is recorded on its
 * {@link Sent}, a re-tone of a finished job in {@link #retones}. A {@link Hold} keeps the slot from its taking to its
 * release, as the client's does: its jobs neither take nor free it, and one released while its job runs frees it when
 * the test finishes that job.
 */
final class ScriptedRenderer implements Renderer {
  /**
   * What {@link #hello()} answers; the test completes it, or puts a new one in place for the next hello (a renderer
   * started again, BL-032).
   */
  volatile CompletableFuture<Hello> hello = new CompletableFuture<Hello>();
  final List<Runnable> busyListeners = new CopyOnWriteArrayList<Runnable>();
  final List<Sent> renders = Collections.synchronizedList(new ArrayList<Sent>());
  /** Every re-tone of a finished job asked for, in order; the test completes each {@link Retone#answer}. */
  final List<Retone> retones = new CopyOnWriteArrayList<Retone>();
  /** Every hold taken, in order. */
  final List<Hold> holds = new CopyOnWriteArrayList<Hold>();
  /** When set, {@link #render} and {@link Hold#render} throw it (the slot stays free, or held). */
  volatile RendererUnavailableException unavailableOnRender;
  /** When set, runs inside {@link #render} before it returns: a {@code status} can precede the handle. */
  volatile Consumer<JobListener> duringRender;
  /** What {@link #command()} answers. */
  volatile RendererCommand command = RendererCommand.of(Collections.singletonList("scripted renderer"));
  private final AtomicInteger refreshes = new AtomicInteger();
  private final AtomicInteger hellos = new AtomicInteger();
  private String owner;

  /** A job the controller sent, and what it asked of it. */
  static final class Sent implements RenderHandle {
    final RenderRequest request;
    final String owner;
    final JobListener listener;
    /** The hold it went through, or null. */
    final Hold hold;
    volatile int stops;
    /** The exposures sent to the running job, in order. */
    final List<Double> tones = new CopyOnWriteArrayList<Double>();

    Sent(RenderRequest request, String owner, JobListener listener, Hold hold) {
      this.request = request;
      this.owner = owner;
      this.listener = listener;
      this.hold = hold;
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

  /** A hold the controller took. */
  final class Hold implements RendererHold {
    final String owner;
    /** {@link #release()} was called. */
    volatile boolean released;
    /** Guarded by the renderer: a job of this hold was sent and not finished yet. */
    private boolean jobRunning;

    Hold(String owner) {
      this.owner = owner;
    }

    @Override
    public String owner() {
      return owner;
    }

    @Override
    public RenderHandle render(RenderRequest request, JobListener listener) throws RendererBusyException {
      synchronized (ScriptedRenderer.this) {
        if (released) {
          throw new IllegalStateException("The hold for " + owner + " was released");
        }
        if (jobRunning) {
          throw new RendererBusyException(owner);
        }
        if (unavailableOnRender != null) {
          throw unavailableOnRender;
        }
        jobRunning = true;
      }
      return send(new Sent(request, owner, listener, this));
    }

    @Override
    public void release() {
      synchronized (ScriptedRenderer.this) {
        if (released) {
          return;
        }
        released = true;
        if (jobRunning) {
          return;   // freed when the test finishes that job
        }
        ScriptedRenderer.this.owner = null;
      }
      fireBusy();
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
    hellos.incrementAndGet();
    return hello;
  }

  /** How many times {@link #hello()} was called. */
  int helloCount() {
    return hellos.get();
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
    return send(new Sent(request, owner, listener, null));
  }

  private Sent send(Sent sent) {
    renders.add(sent);
    Consumer<JobListener> early = duringRender;
    if (early != null) {
      early.accept(sent.listener);
    }
    return sent;
  }

  @Override
  public RendererHold hold(String owner) throws RendererBusyException {
    Hold taken = new Hold(owner);
    synchronized (this) {
      if (this.owner != null) {
        throw new RendererBusyException(this.owner);
      }
      this.owner = owner;
    }
    holds.add(taken);
    fireBusy();
    return taken;
  }

  @Override
  public CompletableFuture<Toned> tone(Path job, double exposureEv) {
    Retone retone = new Retone(job, exposureEv);
    retones.add(retone);
    return retone.answer;
  }

  @Override
  public RendererCommand command() {
    return command;
  }

  @Override
  public void refresh() {
    refreshes.incrementAndGet();
  }

  /** How many times {@link #refresh()} was called. */
  public int refreshCount() {
    return refreshes.get();
  }

  @Override
  public synchronized boolean endRenderer() {
    return owner == null;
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

  /**
   * Ends the last job: the slot is freed, then {@code finished}, then the busy listeners. A held job leaves the slot
   * to its hold, unless the hold was released meanwhile.
   */
  void finish(JobOutcome outcome) {
    Sent ended = last();
    boolean freed;
    synchronized (this) {
      if (ended.hold != null) {
        ended.hold.jobRunning = false;
        freed = ended.hold.released;
      } else {
        freed = true;
      }
      if (freed) {
        owner = null;
      }
    }
    ended.listener.finished(outcome);
    if (freed) {
      fireBusy();
    }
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

  /** A {@code done} of a renderer 0.15.0 whose job shrank textures. */
  static Done done(Path png, boolean stopped, int samples, List<String> notes, TexturesReduced reduced) {
    return new Done(png, png.resolveSibling("final.exr"), stopped, "gpu", "NVIDIA GeForce RTX 3070 Ti", samples,
        samples > 0 ? 0.3 : null, 0.1, 1.0, stopped ? 0.0 : 0.06, 2957, notes, false, 0.2, 0.0, reduced);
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
