// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import static sh3dgpu.WinTestKit.STAGE;
import static sh3dgpu.WinTestKit.onEdt;

import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.function.BooleanSupplier;
import sh3dgpu.install.InstallFailure;
import sh3dgpu.install.InstallSteps;
import sh3dgpu.install.InstallStopped;
import sh3dgpu.install.Progress;
import sh3dgpu.install.RendererInstaller;
import sh3dgpu.install.RendererPin;
import sh3dgpu.install.RendererSetup;
import sh3dgpu.sidecar.GpuCheck;
import sh3dgpu.sidecar.JobListener;
import sh3dgpu.sidecar.Platform;
import sh3dgpu.sidecar.Reason;
import sh3dgpu.sidecar.RenderHandle;
import sh3dgpu.sidecar.RenderRequest;
import sh3dgpu.sidecar.Renderer;
import sh3dgpu.sidecar.RendererCommand;
import sh3dgpu.sidecar.RendererHold;
import sh3dgpu.sidecar.RendererMessages.Device;
import sh3dgpu.sidecar.RendererMessages.Hello;
import sh3dgpu.sidecar.RendererMessages.Toned;
import sh3dgpu.sidecar.RendererUnavailableException;

/**
 * What the dialog tests script for the install states (P3-5 design sections 5.2 to 5.4): the GPU check's answer, a
 * renderer of the plugin's own folder that is missing or older until the fake install puts the pinned one there, and
 * install steps that finish, fail or wait on cue. Nothing is started and nothing is written.
 */
final class InstallFakes {
  static final String GPU = "NVIDIA GeForce RTX 3070 Ti";

  private InstallFakes() {
  }

  /** {@code nvidia-smi} that finds the test GPU, or no device. */
  static GpuCheck gpu(boolean present) {
    return new GpuCheck((argv, timeoutMs) -> present
        ? new GpuCheck.Output(0, GPU + ", 621.47, 8192\n") : new GpuCheck.Output(6, "No devices were found\n"),
        Platform.WINDOWS_X64, Collections.<String, String>emptyMap(), Paths.get("nowhere"));
  }

  /** The setup over {@code renderer} with that GPU and those steps, on an install root that is not there. */
  static RendererSetup setup(Scripted renderer, GpuCheck gpu, Steps steps) {
    ExecutorService background = Executors.newSingleThreadExecutor(task -> {
      Thread thread = new Thread(task, "fake install");
      thread.setDaemon(true);
      return thread;
    });
    return new RendererSetup(renderer, RendererPin.load(), Platform.WINDOWS_X64, STAGE.resolve("no-install-root"),
        gpu, new RendererInstaller(steps, background), "wintest");
  }

  /** Closes the session's install window, whatever it was doing; an install it left running is stopped. */
  static void closeInstallWindow(Steps steps) throws Exception {
    if (steps != null) {
      steps.hold = false;
    }
    sh3dgpu.WinTestKit.waitUntil("the install window is closed", 30, () -> onEdt(() -> {
      InstallWindow window = InstallWindow.current();
      if (window == null) {
        return true;
      }
      if (window.closeButton().isEnabled()) {
        window.closeButton().doClick();
      }
      return InstallWindow.current() == null;
    }));
  }

  /** The plugin's own renderer: missing, or a version of it; it only says hello. */
  static final class Scripted implements Renderer {
    private static final Path FOLDER = STAGE.resolve("no-install-root").resolve("renderer");
    /** The installed renderer's version; null when there is none. */
    private volatile String version;

    /** @param version the renderer in place, or null for none */
    Scripted(String version) {
      this.version = version;
    }

    void install(String installed) {
      version = installed;
    }

    @Override
    public CompletableFuture<Hello> hello() {
      return CompletableFuture.completedFuture(new Hello(1, version, "2.10.1",
          Collections.singletonList(new Device(GPU, 8191, "621.47")), true, Collections.<String>emptyList()));
    }

    @Override
    public RendererCommand command() {
      return version != null
          ? RendererCommand.of(RendererCommand.Origin.INSTALL_FOLDER, FOLDER, Collections.singletonList("no program"))
          : RendererCommand.missing(RendererCommand.Origin.INSTALL_FOLDER, FOLDER,
              Reason.of("notInstalled", "No renderer found", FOLDER.toString(), "the install folder"));
    }

    @Override
    public RenderHandle render(RenderRequest request, String owner, JobListener listener)
        throws RendererUnavailableException {
      throw new RendererUnavailableException(Reason.of("clientClosed", "These tests render nothing"));
    }

    @Override
    public RendererHold hold(String owner) {
      throw new UnsupportedOperationException("These tests render nothing");
    }

    @Override
    public CompletableFuture<Toned> tone(Path job, double exposureEv) {
      throw new UnsupportedOperationException("These tests re-tone nothing");
    }

    @Override
    public void refresh() {
    }

    @Override
    public boolean endRenderer() {
      return true;
    }

    @Override
    public String busyOwner() {
      return null;
    }

    @Override
    public void addBusyListener(Runnable listener) {
    }

    @Override
    public void removeBusyListener(Runnable listener) {
    }
  }

  /** Install steps that touch nothing; the swap puts the pinned renderer in {@code renderer}'s place. */
  static final class Steps implements InstallSteps {
    private final Scripted renderer;
    /** The download waits while this holds, until Stop. */
    volatile boolean hold;
    /** The next download fails as a network failure does. */
    volatile boolean failNextDownload;
    /** The steps run, in order: "download", "check <file>", "unpack <file>", "swap". */
    final List<String> calls = new CopyOnWriteArrayList<String>();

    Steps(Scripted renderer) {
      this.renderer = renderer;
    }

    @Override
    public InstallLock lock() {
      return () -> { };
    }

    @Override
    public void checkSpace(boolean fromFile) {
    }

    @Override
    public Path download(Progress progress, BooleanSupplier stopped) throws InstallFailure, InstallStopped {
      calls.add("download");
      if (failNextDownload) {
        failNextDownload = false;
        throw new InstallFailure(InstallFailure.Kind.NETWORK, null, "no network");
      }
      while (hold) {
        if (stopped.getAsBoolean()) {
          throw new InstallStopped();
        }
        try {
          Thread.sleep(20);
        } catch (InterruptedException interrupted) {
          throw new InstallStopped();
        }
      }
      return Paths.get("downloaded.zip");
    }

    @Override
    public void checkFile(Path zip) {
      calls.add("check " + zip.getFileName());
    }

    @Override
    public void unpack(Path zip, Progress progress, BooleanSupplier stopped) {
      calls.add("unpack " + zip.getFileName());
    }

    @Override
    public void smokeTest(BooleanSupplier stopped) {
    }

    @Override
    public void swap() {
      calls.add("swap");
      renderer.install(RendererPin.load().renderer());
    }

    @Override
    public RendererInstaller.Outcome prewarm(RendererInstaller.Listener listener, BooleanSupplier stopped) {
      return RendererInstaller.Outcome.INSTALLED;
    }

    @Override
    public void cleanUp(boolean installed) {
    }
  }
}
