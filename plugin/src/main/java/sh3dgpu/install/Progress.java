// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.install;

/** Bytes done so far of a step's total (P3-5 design §5.4). Called off the event thread. */
public interface Progress {
  void bytes(long have, long total);
}
