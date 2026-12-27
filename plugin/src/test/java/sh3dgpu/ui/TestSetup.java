// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import java.awt.EventQueue;
import java.nio.file.Path;
import java.util.Collections;
import java.util.Queue;
import java.util.concurrent.ConcurrentLinkedQueue;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.BooleanSupplier;
import sh3dgpu.install.InstallFailure;
import sh3dgpu.install.InstallSteps;
import sh3dgpu.install.InstallStopped;
import sh3dgpu.install.Progress;
import sh3dgpu.install.RendererInstaller;
import sh3dgpu.install.RendererPin;
import sh3dgpu.install.RendererSetup;
import sh3dgpu.sidecar.GpuCheck;
import sh3dgpu.sidecar.Platform;
import sh3dgpu.sidecar.Renderer;

/**
 * A {@link RendererSetup} for the controllers' tests: a test pin (renderer 0.15.0, the committed pin's figures), the
 * plugin 0.8.0, an install root that does not exist (so {@link RendererSetup#prepare} only refreshes the renderer),
 * an {@code nvidia-smi} the test scripts ({@link #smi}), and an installer whose steps do nothing and whose background
 * work waits in a queue the test runs ({@link #finishInstall}). Each run of {@code nvidia-smi} is counted, and one run
 * on the Swing event thread is recorded.
 */
final class TestSetup {
  /** The committed pin's figures: 167 MB to download and 360 MB on disk on Windows, 231 and 561 on Linux. */
  static final String PIN_JSON = "{\"pin\": 1, \"renderer\": \"0.15.0\","
      + " \"minDriver\": {\"windows\": \"570.65\", \"linux\": \"570.26\"},"
      + " \"release\": \"https://example.invalid/releases/tag/v0.8.0\", \"zips\": {"
      + "\"windows-x64\": {\"file\": \"sunroom-renderer-0.15.0-windows-x64.zip\","
      + " \"url\": \"https://example.invalid/sunroom-renderer-0.15.0-windows-x64.zip\", \"size\": 167390485,"
      + " \"sha256\": \"" + zeros() + "\", \"unpackedSize\": 359532907, \"files\": 1314, \"executables\": []},"
      + "\"linux-x86_64\": {\"file\": \"sunroom-renderer-0.15.0-linux-x86_64.zip\","
      + " \"url\": \"https://example.invalid/sunroom-renderer-0.15.0-linux-x86_64.zip\", \"size\": 231269188,"
      + " \"sha256\": \"" + zeros() + "\", \"unpackedSize\": 561444304, \"files\": 3945,"
      + " \"executables\": [\"renderer/python/bin/python3\"]}}}";
  static final String PLUGIN = "0.8.0";
  /** What a GPU that passes prints. */
  static final String SMI_OK = "NVIDIA GeForce RTX 3070 Ti, 621.01, 8192";

  /** What the next run of {@code nvidia-smi} does; the test may replace it. */
  volatile GpuCheck.Runner smi = (argv, timeoutMs) -> new GpuCheck.Output(0, SMI_OK);
  final AtomicInteger smiRuns = new AtomicInteger();
  /** A run of {@code nvidia-smi} happened on the Swing event thread. */
  volatile boolean smiRanOnTheEventThread;
  final RendererPin pin = RendererPin.parse(PIN_JSON);
  final RendererInstaller installer;
  final RendererSetup setup;
  private final Queue<Runnable> background = new ConcurrentLinkedQueue<Runnable>();

  TestSetup(Renderer renderer, Path temp, Platform platform) {
    GpuCheck check = new GpuCheck((argv, timeoutMs) -> {
      smiRuns.incrementAndGet();
      if (EventQueue.isDispatchThread()) {
        smiRanOnTheEventThread = true;
      }
      return smi.run(argv, timeoutMs);
    }, platform, Collections.<String, String>emptyMap(), temp.resolve("no-proc-version"));
    installer = new RendererInstaller(new NothingToDo(), background::add);
    setup = new RendererSetup(renderer, pin, platform, temp.resolve("no-install-root"), check, installer, PLUGIN);
  }

  /** {@code nvidia-smi} answers {@code text} with {@code exitCode}. */
  void smiSays(int exitCode, String text) {
    smi = (argv, timeoutMs) -> new GpuCheck.Output(exitCode, text);
  }

  /** {@code nvidia-smi} does not end in time. */
  void smiTimesOut() {
    smi = (argv, timeoutMs) -> {
      throw new GpuCheck.Timeout("nvidia-smi did not finish within " + timeoutMs + " ms");
    };
  }

  /** Starts an install: the change listeners run on this thread, its work waits for {@link #finishInstall}. */
  void startInstall() {
    installer.install(new Quiet());
  }

  /** Runs the install's work: it ends, and the change listeners run on this thread. */
  void finishInstall() {
    Runnable task;
    while ((task = background.poll()) != null) {
      task.run();
    }
  }

  private static String zeros() {
    StringBuilder hash = new StringBuilder();
    for (int i = 0; i < 64; i++) {
      hash.append('0');
    }
    return hash.toString();
  }

  /** Steps that succeed at once, touching nothing. */
  private static final class NothingToDo implements InstallSteps {
    @Override
    public InstallLock lock() {
      return () -> { };
    }

    @Override
    public void checkSpace(boolean fromFile) {
    }

    @Override
    public Path download(Progress progress, BooleanSupplier stopped) throws InstallFailure, InstallStopped {
      return null;
    }

    @Override
    public void checkFile(Path zip) {
    }

    @Override
    public void unpack(Path zip, Progress progress, BooleanSupplier stopped) {
    }

    @Override
    public void smokeTest(BooleanSupplier stopped) {
    }

    @Override
    public void swap() {
    }

    @Override
    public RendererInstaller.Outcome prewarm(RendererInstaller.Listener listener, BooleanSupplier stopped) {
      return RendererInstaller.Outcome.INSTALLED;
    }

    @Override
    public void cleanUp(boolean installed) {
    }
  }

  /** An install listener that hears nothing. */
  private static final class Quiet implements RendererInstaller.Listener {
    @Override
    public void step(RendererInstaller.Step step) {
    }

    @Override
    public void progress(long done, long total) {
    }

    @Override
    public void prewarm(String phase, Integer step, Integer count) {
    }

    @Override
    public void failed(RendererInstaller.Step step, InstallFailure failure) {
      throw new AssertionError("the test install failed at " + step + ": " + failure);
    }

    @Override
    public void stopped(RendererInstaller.Step step) {
    }

    @Override
    public void finished(RendererInstaller.Outcome outcome, String detail) {
    }
  }
}
