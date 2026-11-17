// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

/** The renderer runs another job (one at a time, shared by every open home). */
public final class RendererBusyException extends Exception {
  private static final long serialVersionUID = 1L;

  private final String owner;

  /** @param owner the owner of the job that holds the renderer */
  public RendererBusyException(String owner) {
    super("The renderer is busy with a job for " + owner);
    this.owner = owner;
  }

  /** The owner of the running job (its home's name). */
  public String owner() {
    return owner;
  }
}
