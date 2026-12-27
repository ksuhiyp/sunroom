// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import java.util.Locale;

/** The platforms a renderer zip is built for: Windows and Linux on x86-64 (P3-5). */
public enum Platform {
  WINDOWS_X64("windows-x64", "windows"),
  LINUX_X86_64("linux-x86_64", "linux");

  private final String zipKey;
  private final String driverKey;

  Platform(String zipKey, String driverKey) {
    this.zipKey = zipKey;
    this.driverKey = driverKey;
  }

  /** The platform this Java runs on, from {@code os.name} and {@code os.arch}; null for any other one. */
  public static Platform current() {
    return of(System.getProperty("os.name", ""), System.getProperty("os.arch", ""));
  }

  static Platform of(String osName, String arch) {
    if (!arch.equals("amd64") && !arch.equals("x86_64")) {
      return null;
    }
    String name = osName.toLowerCase(Locale.ROOT);
    if (name.startsWith("windows")) {
      return WINDOWS_X64;
    }
    return name.startsWith("linux") ? LINUX_X86_64 : null;
  }

  /** This platform's key under {@code zips} of the renderer pin. */
  public String zipKey() {
    return zipKey;
  }

  /** This platform's key under {@code minDriver} of the renderer pin. */
  public String driverKey() {
    return driverKey;
  }
}
