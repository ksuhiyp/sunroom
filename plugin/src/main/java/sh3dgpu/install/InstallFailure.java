// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.install;

import java.util.Arrays;

/**
 * Why an install step failed (P3-5 design §5.4), with the values its sentence names. Each {@link Kind} gives
 * its {@link #arguments()} in this order:
 *
 * <ul>
 * <li>{@code NO_SPACE}: the bytes needed ({@code Long}), the folder ({@code String}).</li>
 * <li>{@code NETWORK}: the exception's message ({@code String}, may be null).</li>
 * <li>{@code HTTP_STATUS}: the status code ({@code Integer}).</li>
 * <li>{@code REDIRECT_REFUSED}: the refused address ({@code String}).</li>
 * <li>{@code TOO_MANY_REDIRECTS}: the limit ({@code Integer}).</li>
 * <li>{@code WRONG_SIZE}: the expected size and the bytes received ({@code Long}, {@code Long}).</li>
 * <li>{@code WRONG_HASH}: the file name ({@code String}).</li>
 * <li>{@code NOT_PINNED}: the plugin's version and the file name it needs ({@code String}, {@code String}).</li>
 * <li>{@code BAD_ZIP}: the reason ({@code String}).</li>
 * <li>{@code SMOKE_FAILED}: the reason ({@code String}).</li>
 * <li>{@code IN_USE_OTHER_SH3D}, {@code IN_USE_FOLDER}, {@code SWAP_FAILED}, {@code INSTALLING_ELSEWHERE},
 * {@code IO}: a reason or a path ({@code String}), where there is one.</li>
 * </ul>
 */
public final class InstallFailure extends Exception {
  private static final long serialVersionUID = 1L;

  /** The download's kinds are {@code NETWORK} to {@code WRONG_HASH}, together and in this order. */
  public enum Kind {
    NO_SPACE, NETWORK, HTTP_STATUS, REDIRECT_REFUSED, TOO_MANY_REDIRECTS, WRONG_SIZE, WRONG_HASH, NOT_PINNED,
    BAD_ZIP, SMOKE_FAILED, IN_USE_OTHER_SH3D, IN_USE_FOLDER, SWAP_FAILED, INSTALLING_ELSEWHERE, IO
  }

  private final Kind kind;
  private final transient Object[] arguments;

  /** {@code cause} may be null; {@code arguments} as the class says for {@code kind}. */
  public InstallFailure(Kind kind, Throwable cause, Object... arguments) {
    super(kind + " " + Arrays.toString(arguments), cause);
    this.kind = kind;
    this.arguments = arguments.clone();
  }

  public Kind kind() {
    return kind;
  }

  public Object[] arguments() {
    return arguments.clone();
  }

  /** Whether the user can get past it by downloading the zip in a browser and choosing Install from a file… */
  public boolean manualRoute() {
    return kind.compareTo(Kind.NETWORK) >= 0 && kind.compareTo(Kind.WRONG_HASH) <= 0;
  }
}
