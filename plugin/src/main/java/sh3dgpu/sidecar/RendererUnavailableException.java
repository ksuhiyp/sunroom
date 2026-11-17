// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

/**
 * There is no usable renderer: not installed, it could not start, it speaks another protocol, it sent no
 * {@code hello} in time, or the client is closed. Unchecked (ruling R-T2b). The reason is plain English for the
 * dialog and the log, without a stack trace.
 */
public final class RendererUnavailableException extends RuntimeException {
  private static final long serialVersionUID = 1L;

  public RendererUnavailableException(String reason) {
    super(reason);
  }

  /** Why, in a sentence that names the cause (the path looked at, the renderer's message, the protocol, the time). */
  public String reason() {
    return getMessage();
  }
}
