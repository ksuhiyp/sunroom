// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.install;

import java.nio.file.Path;
import java.util.List;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.Executor;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.function.BooleanSupplier;
import sh3dgpu.sidecar.PluginLog;

/**
 * The install (P3-5 design §5.4): space, download (or a file the user picked), check, unpack, smoke test, swap,
 * pre-warm, done. One at a time. A failure or a Stop before the swap ends it and leaves {@code renderer} as it was;
 * one in the pre-warm leaves the new renderer installed.
 *
 * <p><b>Threads.</b> {@link Listener} calls and the running listeners' call at the end come on the background
 * executor's thread; the running listeners' call at the start comes on the caller's. A window moves them to its own.
 * {@link #install}, {@link #installFromFile}, {@link #stop} and {@link #running} may be called from any thread.
 */
public final class RendererInstaller {
  /** The steps in order; {@code DOWNLOAD} is not run for a picked file. */
  public enum Step {
    SPACE, DOWNLOAD, CHECK, UNPACK, TEST, SWAP, PREWARM, DONE
  }

  /** How an install that put the renderer in place ended. */
  public enum Outcome {
    INSTALLED, INSTALLED_NOT_PREWARMED, INSTALLED_NO_USABLE_GPU
  }

  /** What an install tells; each ends with one of {@link #failed}, {@link #stopped} and {@link #finished}. */
  public interface Listener {
    /** Before each step. */
    void step(Step step);

    /** Bytes of the download or the unpack. */
    void progress(long done, long total);

    /** A line of the pre-warm; {@code step} and {@code count} are null unless it has them. */
    void prewarm(String phase, Integer step, Integer count);

    void failed(Step step, InstallFailure failure);

    void stopped(Step step);

    /** The renderer is installed; {@code detail} says why it was not pre-warmed, else null. */
    void finished(Outcome outcome, String detail);
  }

  private final InstallSteps steps;
  private final Executor background;
  private final List<Runnable> runningListeners = new CopyOnWriteArrayList<Runnable>();
  private final AtomicBoolean running = new AtomicBoolean();
  private volatile boolean stopRequested;

  public RendererInstaller(InstallSteps steps, Executor background) {
    this.steps = steps;
    this.background = background;
  }

  /**
   * Downloads and installs the pinned renderer.
   *
   * @throws IllegalStateException if an install runs
   */
  public void install(Listener listener) {
    start(null, listener);
  }

  /**
   * Installs from a zip the user picked, which must be the pinned one; it is not deleted.
   *
   * @throws IllegalStateException if an install runs
   */
  public void installFromFile(Path zip, Listener listener) {
    if (zip == null) {
      throw new NullPointerException("zip");
    }
    start(zip, listener);
  }

  /** The user's Stop: the running step ends as soon as it can. */
  public void stop() {
    stopRequested = true;
  }

  public boolean running() {
    return running.get();
  }

  /** {@code listener} runs when an install starts and when it ends. */
  public void addRunningListener(Runnable listener) {
    runningListeners.add(listener);
  }

  public void removeRunningListener(Runnable listener) {
    runningListeners.remove(listener);
  }

  private void start(Path picked, Listener listener) {
    if (listener == null) {
      throw new NullPointerException("listener");
    }
    if (!running.compareAndSet(false, true)) {
      throw new IllegalStateException("An install is running");
    }
    stopRequested = false;
    boolean started = false;
    try {
      notifyRunning();
      background.execute(() -> run(picked, new Guarded(listener)));
      started = true;
    } finally {
      if (!started) {
        ended();
      }
    }
  }

  private void ended() {
    running.set(false);
    notifyRunning();
  }

  private void notifyRunning() {
    for (Runnable listener : runningListeners) {
      try {
        listener.run();
      } catch (RuntimeException failure) {
        PluginLog.session().failure("an install listener failed", failure);
      }
    }
  }

  private void run(Path picked, Listener listener) {
    try {
      InstallSteps.InstallLock lock;
      try {
        lock = steps.lock();
      } catch (InstallFailure failure) {
        listener.failed(Step.SPACE, failure);
        return;
      } catch (RuntimeException | Error bug) {
        listener.failed(Step.SPACE, unexpected(Step.SPACE, bug));
        return;
      }
      if (lock == null) {
        listener.failed(Step.SPACE, new InstallFailure(InstallFailure.Kind.INSTALLING_ELSEWHERE, null));
        return;
      }
      try {
        locked(picked, listener);
      } finally {
        lock.close();
      }
    } finally {
      ended();
    }
  }

  /** The machine, with {@code install.lock} held. */
  private void locked(Path picked, Listener listener) {
    BooleanSupplier stopped = () -> stopRequested;
    Step step = Step.SPACE;
    try {
      listener.step(step);
      steps.checkSpace(picked != null);
      checkStop();
      Path zip = picked;
      if (zip == null) {
        step = Step.DOWNLOAD;
        listener.step(step);
        zip = steps.download(listener::progress, stopped);
        checkStop();
      }
      step = Step.CHECK;
      listener.step(step);
      steps.checkFile(zip);
      checkStop();
      step = Step.UNPACK;
      listener.step(step);
      steps.unpack(zip, listener::progress, stopped);
      checkStop();
      step = Step.TEST;
      listener.step(step);
      steps.smokeTest(stopped);
      checkStop();
      step = Step.SWAP;
      listener.step(step);
      steps.swap();
    } catch (InstallStopped stop) {
      steps.cleanUp(false);
      listener.stopped(step);
      return;
    } catch (InstallFailure failure) {
      PluginLog.session().failure("the install failed at " + step, failure);
      steps.cleanUp(false);
      listener.failed(step, failure);
      return;
    } catch (RuntimeException | Error bug) {
      InstallFailure failure = unexpected(step, bug);
      steps.cleanUp(false);
      listener.failed(step, failure);
      return;
    }
    prewarmed(listener, stopped);
  }

  private void prewarmed(Listener listener, BooleanSupplier stopped) {
    listener.step(Step.PREWARM);
    Outcome outcome = Outcome.INSTALLED_NOT_PREWARMED;
    String detail = null;
    try {
      checkStop();
      outcome = steps.prewarm(listener, stopped);
    } catch (InstallStopped stop) {
      detail = "stopped";
    } catch (InstallFailure failure) {
      PluginLog.session().failure("the pre-warm failed", failure);
      Object[] arguments = failure.arguments();
      detail = arguments.length > 0 ? String.valueOf(arguments[0]) : failure.kind().name();
    } catch (RuntimeException | Error bug) {
      PluginLog.session().failure("the pre-warm failed", bug);
      detail = bug.toString();
    }
    steps.cleanUp(true);
    listener.step(Step.DONE);
    listener.finished(outcome, detail);
  }

  private void checkStop() throws InstallStopped {
    if (stopRequested) {
      throw new InstallStopped();
    }
  }

  private static InstallFailure unexpected(Step step, Throwable bug) {
    PluginLog.session().failure("the install failed at " + step, bug);
    return new InstallFailure(InstallFailure.Kind.IO, bug, bug.toString());
  }

  /** A listener that throws is logged, and the install goes on. */
  private static final class Guarded implements Listener {
    private final Listener listener;

    Guarded(Listener listener) {
      this.listener = listener;
    }

    private static void call(Runnable call) {
      try {
        call.run();
      } catch (RuntimeException failure) {
        PluginLog.session().failure("an install listener failed", failure);
      }
    }

    @Override
    public void step(Step step) {
      call(() -> listener.step(step));
    }

    @Override
    public void progress(long done, long total) {
      call(() -> listener.progress(done, total));
    }

    @Override
    public void prewarm(String phase, Integer step, Integer count) {
      call(() -> listener.prewarm(phase, step, count));
    }

    @Override
    public void failed(Step step, InstallFailure failure) {
      call(() -> listener.failed(step, failure));
    }

    @Override
    public void stopped(Step step) {
      call(() -> listener.stopped(step));
    }

    @Override
    public void finished(Outcome outcome, String detail) {
      call(() -> listener.finished(outcome, detail));
    }
  }
}
