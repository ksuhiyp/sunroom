// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import java.awt.Desktop;
import java.io.IOException;
import java.net.URI;
import java.nio.file.Path;

/**
 * Opens a file or a web address in the system's own program for it: what the dialogs call, so that a test can record
 * the calls instead. Blocking calls: make them off the event thread.
 */
interface SystemOpener {
  /**
   * Opens {@code file} in the system's viewer for its type.
   *
   * @throws IOException if there is no program for the file or it cannot be started
   * @throws UnsupportedOperationException if this system cannot open files
   */
  void open(Path file) throws IOException;

  /**
   * Opens {@code address} in the system's browser.
   *
   * @throws IOException if the browser cannot be started
   * @throws UnsupportedOperationException if this system cannot browse
   */
  void browse(URI address) throws IOException;

  /** {@link Desktop}'s opening and browsing. */
  SystemOpener DESKTOP = new SystemOpener() {
    @Override
    public void open(Path file) throws IOException {
      desktop(Desktop.Action.OPEN).open(file.toFile());
    }

    @Override
    public void browse(URI address) throws IOException {
      desktop(Desktop.Action.BROWSE).browse(address);
    }

    private Desktop desktop(Desktop.Action action) {
      if (!Desktop.isDesktopSupported() || !Desktop.getDesktop().isSupported(action)) {
        throw new UnsupportedOperationException("This system cannot " + action + " from Java");
      }
      return Desktop.getDesktop();
    }
  };
}
