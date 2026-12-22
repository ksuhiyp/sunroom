// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

/**
 * There is no usable renderer: not installed, it could not start, it speaks another protocol, it sent no
 * {@code hello} in time, or the client is closed. Unchecked (ruling R-T2b). The {@link #why() reason} is a keyed
 * sentence for the dialog and, as {@link #reason()}, plain English for the logs, without a stack trace.
 */
public final class RendererUnavailableException extends RuntimeException {
  private static final long serialVersionUID = 1L;

  private final transient Reason why;

  public RendererUnavailableException(Reason why) {
    super(why.english());
    this.why = why;
  }

  /** Why, as a keyed sentence the dialog translates: the key and the arguments of its text. */
  public Reason why() {
    return why;
  }

  /** Why, in English, naming the cause (the path looked at, the renderer's message, the protocol, the time). */
  public String reason() {
    return getMessage();
  }
}
