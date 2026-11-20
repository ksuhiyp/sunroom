// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import java.math.BigInteger;
import java.util.regex.Pattern;

/** The renderer's version ({@code hello.renderer}) against the one a feature needs. */
public final class RendererVersion {
  /** Dotted numbers, ASCII digits only: {@code 0.2.0}, {@code 1}, {@code 0.10}. */
  private static final Pattern DOTTED = Pattern.compile("[0-9]+(\\.[0-9]+)*");

  private RendererVersion() {
  }

  /**
   * Whether {@code have} is {@code need} or later: the numbers compared one by one from the left, as numbers
   * ({@code 0.10.0} is later than {@code 0.9.1}), a missing part counting as 0 ({@code 0.2} is {@code 0.2.0}).
   *
   * @param have the renderer's version. One that is not dotted ASCII numbers ({@code 0.3.0.dev1}, {@code v0.2.0},
   *     empty, null) counts as older than any: a renderer that cannot say which version it is cannot be trusted with
   *     what a version brings
   * @param need the version needed, dotted numbers
   * @throws IllegalArgumentException if {@code need} is not dotted numbers
   */
  public static boolean atLeast(String have, String need) {
    if (need == null || !DOTTED.matcher(need).matches()) {
      throw new IllegalArgumentException("The version needed must be dotted numbers, not '" + need + "'");
    }
    if (have == null || !DOTTED.matcher(have).matches()) {
      return false;
    }
    String[] got = have.split("\\.");
    String[] needed = need.split("\\.");
    for (int i = 0; i < Math.max(got.length, needed.length); i++) {
      int order = part(got, i).compareTo(part(needed, i));
      if (order != 0) {
        return order > 0;
      }
    }
    return true;
  }

  private static BigInteger part(String[] parts, int index) {
    return index < parts.length ? new BigInteger(parts[index]) : BigInteger.ZERO;
  }
}
