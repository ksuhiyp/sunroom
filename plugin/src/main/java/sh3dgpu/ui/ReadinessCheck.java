// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import java.util.Objects;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.Executor;
import java.util.function.Consumer;
import sh3dgpu.install.RendererSetup;
import sh3dgpu.sidecar.Renderer;
import sh3dgpu.sidecar.RendererCommand;
import sh3dgpu.sidecar.RendererMessages.Hello;

/**
 * How a window learns whether the renderer is ready (P3-5 design section 5.2), once when it opens and again when an
 * install begins or ends (BL-032: the new renderer in the same window, no restart): {@link RendererReadiness#checking()}
 * at once, then on the worker {@link RendererSetup#prepare()}, the command ({@link RendererReadiness#ofCommand}),
 * then the GPU check when the plugin's own folder holds no renderer ({@link RendererReadiness#ofGpuCheck}), or the
 * renderer's hello when one is there ({@link RendererReadiness#ofHello}, {@link RendererReadiness#ofFailure}). While
 * an install runs the window is {@link RendererReadiness#installing()}, and nothing is looked at. No polling. Every
 * decision is handed to the window on the ui executor, and only the latest check's; none after {@link #close()}.
 * {@link #start()}, {@link #check()} and {@link #close()} are called on the ui executor's thread.
 */
final class ReadinessCheck {
  private final Renderer renderer;
  private final RendererSetup setup;
  private final Executor ui;
  private final Executor worker;
  private final Consumer<RendererReadiness> decided;
  /** Told by the setup when an install begins or ends, on the installing thread: only posts. */
  private final Runnable installChanged = this::installChanged;
  /** Which check a decision belongs to: a decision of an older check is dropped. Ui thread only. */
  private int generation;
  private boolean started;
  private volatile boolean closed;

  /**
   * @param decided the window, told each decision on the ui executor
   * @throws IllegalArgumentException when {@code setup} is not over {@code renderer}: the install would replace
   *     another renderer than the one the window renders with
   */
  ReadinessCheck(Renderer renderer, RendererSetup setup, Executor ui, Executor worker,
                 Consumer<RendererReadiness> decided) {
    this.renderer = Objects.requireNonNull(renderer, "renderer");
    this.setup = Objects.requireNonNull(setup, "setup");
    this.ui = Objects.requireNonNull(ui, "ui");
    this.worker = Objects.requireNonNull(worker, "worker");
    this.decided = Objects.requireNonNull(decided, "decided");
    if (setup.renderer() != renderer) {
      throw new IllegalArgumentException("The setup is over another renderer than the window's");
    }
  }

  /** Follows installs from now on and checks the renderer; a second call does nothing. */
  void start() {
    if (started || closed) {
      return;
    }
    started = true;
    setup.addChangeListener(installChanged);
    check();
  }

  /** Checks again: what an older check finds is dropped. */
  void check() {
    if (closed) {
      return;
    }
    int asked = ++generation;
    if (setup.installing()) {
      decided.accept(RendererReadiness.installing());
      return;
    }
    decided.accept(RendererReadiness.checking());
    try {
      worker.execute(() -> look(asked));
    } catch (RuntimeException refused) {   // a shut-down worker: the window must still say something
      decided.accept(RendererReadiness.ofFailure(refused, null));
    }
  }

  /** Follows installs no more, and drops what a running check finds. */
  void close() {
    closed = true;
    generation++;
    setup.removeChangeListener(installChanged);
  }

  /** On the worker: the slow part, the disk, {@code nvidia-smi} or the renderer's start. */
  private void look(int asked) {
    RendererCommand command = null;
    try {
      setup.prepare();
      command = renderer.command();
      RendererReadiness readiness = RendererReadiness.ofCommand(command, setup.platform(), setup.pin());
      if (readiness != null) {
        post(asked, readiness);
      } else if (!command.installed()) {
        post(asked, RendererReadiness.ofGpuCheck(setup.checkGpu(), command, setup.pin(), setup.platform()));
      } else {
        RendererCommand asking = command;
        CompletableFuture<Hello> answer = renderer.hello();
        // Runs on a renderer thread, or here if the hello is already known: either way, only posts.
        answer.whenComplete((hello, failure) -> post(asked, hello == null || failure != null
            ? RendererReadiness.ofFailure(failure, asking)
            : RendererReadiness.ofHello(hello, asking, setup.pin(), setup.platform(), setup.pluginVersion())));
      }
    } catch (RuntimeException failure) {
      post(asked, RendererReadiness.ofFailure(failure, command));
    }
  }

  private void post(int asked, RendererReadiness readiness) {
    try {
      ui.execute(() -> {
        if (!closed && asked == generation) {
          decided.accept(readiness);
        }
      });
    } catch (RuntimeException refused) {
      // the ui executor is gone with its window
    }
  }

  private void installChanged() {
    if (closed) {
      return;
    }
    try {
      ui.execute(this::check);
    } catch (RuntimeException refused) {
      // the ui executor is gone with its window
    }
  }
}
