// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

/** What {@link GpuPhotoController} drives: the GPU Photo dialog in SH3D, a recorder in tests. */
public interface GpuPhotoView {
  /**
   * Shows {@code state} in full, replacing what was shown. Called on the controller's {@code ui} executor (the Swing
   * event thread), never after the controller is closed.
   */
  void show(ViewState state);
}
