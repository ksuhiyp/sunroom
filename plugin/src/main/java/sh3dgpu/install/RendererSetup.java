// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.install;

import java.io.IOException;
import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Collections;
import java.util.List;
import java.util.Properties;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import sh3dgpu.sidecar.GpuCheck;
import sh3dgpu.sidecar.Platform;
import sh3dgpu.sidecar.PluginLog;
import sh3dgpu.sidecar.Renderer;
import sh3dgpu.sidecar.RendererClient;
import sh3dgpu.sidecar.SunroomFolders;

/**
 * What GPU Photo's windows share about installing the renderer (P3-5 design §5.4, §5.5): this SH3D's renderer, the
 * pin, the install root, the GPU check and the one installer. Change listeners run when an install starts and when
 * it ends, on the threads {@link RendererInstaller} says.
 */
public final class RendererSetup {
  private static RendererSetup session;

  private final Renderer renderer;
  private final RendererPin pin;
  private final Platform platform;
  private final Path installRoot;
  private final GpuCheck gpuCheck;
  private final RendererInstaller installer;
  private final String pluginVersion;
  private final List<Runnable> changeListeners = new CopyOnWriteArrayList<Runnable>();

  public RendererSetup(Renderer renderer, RendererPin pin, Platform platform, Path installRoot, GpuCheck gpuCheck,
      RendererInstaller installer, String pluginVersion) {
    this.renderer = renderer;
    this.pin = pin;
    this.platform = platform;
    this.installRoot = installRoot;
    this.gpuCheck = gpuCheck;
    this.installer = installer;
    this.pluginVersion = pluginVersion;
    installer.addRunningListener(this::changed);
  }

  /** The one SH3D's homes share, made on first call. */
  public static synchronized RendererSetup session() {
    if (session == null) {
      Properties properties = System.getProperties();
      Renderer renderer = RendererClient.session();
      RendererPin pin = RendererPin.load();
      Platform platform = Platform.current();
      Path installRoot = SunroomFolders.installRoot(System.getenv(), properties.getProperty("user.home"),
          properties.getProperty(SunroomFolders.INSTALL_PROPERTY));
      String version = packedVersion();
      ExecutorService background = Executors.newSingleThreadExecutor(task -> {
        Thread thread = new Thread(task, "sunroom-install");
        thread.setDaemon(true);
        return thread;
      });
      RendererInstaller installer = new RendererInstaller(new RealInstallSteps(installRoot, pin, platform, renderer,
          version, System.getenv(), properties, Collections.<String, String>emptyMap()), background);
      session = new RendererSetup(renderer, pin, platform, installRoot, GpuCheck.system(), installer, version);
    }
    return session;
  }

  /** The plugin's version, from the {@code ApplicationPlugin.properties} SH3D reads it from; "0" when not there. */
  static String packedVersion() {
    Properties packed = new Properties();
    try (InputStream in = RendererSetup.class.getResourceAsStream("/ApplicationPlugin.properties")) {
      if (in != null) {
        packed.load(in);
      }
    } catch (IOException unreadable) {
      PluginLog.session().failure("cannot read ApplicationPlugin.properties", unreadable);
    }
    String version = packed.getProperty("version", "").trim();
    return version.isEmpty() || version.startsWith("$") ? "0" : version;
  }

  public Renderer renderer() {
    return renderer;
  }

  public RendererPin pin() {
    return pin;
  }

  /** Null on a system no renderer is built for. */
  public Platform platform() {
    return platform;
  }

  public Path installRoot() {
    return installRoot;
  }

  public GpuCheck gpuCheck() {
    return gpuCheck;
  }

  public RendererInstaller installer() {
    return installer;
  }

  public String pluginVersion() {
    return pluginVersion;
  }

  /**
   * Before looking at the renderer: moves a lone {@code renderer.old} back, unless an install runs here or in another
   * process, then looks for the renderer again. It reads and writes the disk: call it off the event thread. Never
   * throws.
   */
  public void prepare() {
    try {
      if (!installer.running() && Files.isDirectory(installRoot)) {
        try (InstallSteps.InstallLock lock = RealInstallSteps.tryInstallLock(installRoot)) {
          if (lock != null) {
            RendererSwap.system().restoreLoneOld(installRoot);
          }
        }
      }
    } catch (IOException | RuntimeException failure) {
      PluginLog.session().failure("could not restore the previous renderer in " + installRoot, failure);
    }
    try {
      renderer.refresh();
    } catch (RuntimeException failure) {
      PluginLog.session().failure("could not look for the renderer", failure);
    }
  }

  /** {@code nvidia-smi} against the pin's oldest driver; slow, call it off the event thread. */
  public GpuCheck.Result checkGpu() {
    return gpuCheck.check(pin.minDriver(platform));
  }

  public boolean installing() {
    return installer.running();
  }

  public void addChangeListener(Runnable listener) {
    changeListeners.add(listener);
  }

  public void removeChangeListener(Runnable listener) {
    changeListeners.remove(listener);
  }

  private void changed() {
    for (Runnable listener : changeListeners) {
      try {
        listener.run();
      } catch (RuntimeException failure) {
        PluginLog.session().failure("a change listener failed", failure);
      }
    }
  }
}
