// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.install;

/** The user's Stop ended an install step; what a later run can resume is kept (P3-5 design §5.4). */
public final class InstallStopped extends Exception {
  private static final long serialVersionUID = 1L;

  public InstallStopped() {
    super("Stopped");
  }
}
