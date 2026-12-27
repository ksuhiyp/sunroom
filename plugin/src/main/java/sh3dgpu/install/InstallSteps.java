// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.install;

import java.nio.file.Path;
import java.util.function.BooleanSupplier;

/**
 * The work of each install step (P3-5 design §5.4), which {@link RendererInstaller} runs in order; the product's are
 * {@link RealInstallSteps}. Every method blocks and is called on the installer's background thread.
 */
public interface InstallSteps {
  /** A hold of {@code install.lock}; {@link #close()} releases it. */
  interface InstallLock extends AutoCloseable {
    @Override
    void close();
  }

  /**
   * Takes {@code install.lock}, held for the whole install; never blocks. Returns null when another install holds it,
   * which then owns {@code renderer.new}.
   */
  InstallLock lock() throws InstallFailure;

  /** {@code NO_SPACE} when the drive cannot take the install; {@code fromFile} needs no download. */
  void checkSpace(boolean fromFile) throws InstallFailure;

  /** The verified zip; one already in {@code downloads} is returned at once. */
  Path download(Progress progress, BooleanSupplier stopped) throws InstallFailure, InstallStopped;

  /** {@code NOT_PINNED} unless {@code zip} has the pinned size and SHA-256. */
  void checkFile(Path zip) throws InstallFailure;

  /** Unpacks {@code zip} into {@code renderer.new}. */
  void unpack(Path zip, Progress progress, BooleanSupplier stopped) throws InstallFailure, InstallStopped;

  /** Starts {@code renderer.new} and reads its {@code hello}; no process is left when it returns or throws. */
  void smokeTest(BooleanSupplier stopped) throws InstallFailure, InstallStopped;

  /** Puts {@code renderer.new} in the place of {@code renderer}. */
  void swap() throws InstallFailure;

  /**
   * Runs the installed renderer's {@code prewarm}. A failure or a Stop here leaves the renderer installed: it throws,
   * the failure's first argument saying why.
   */
  RendererInstaller.Outcome prewarm(RendererInstaller.Listener listener, BooleanSupplier stopped)
      throws InstallFailure, InstallStopped;

  /** Deletes {@code renderer.new}; once installed, also the zip in {@code downloads} and stale parts. Never throws. */
  void cleanUp(boolean installed);
}
