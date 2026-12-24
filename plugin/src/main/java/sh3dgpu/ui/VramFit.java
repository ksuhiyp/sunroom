// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import sh3dgpu.exporter.ExportConfig;

/**
 * Whether a photo size can fit in the GPU's memory at all (AC-09-3; design P3-3 section 5.4): the renderer's memory
 * model ({@code memory} of config/tunables.json, packed into the plugin) for an empty home, that is the base, the
 * film of a denoised job and the reserve, against the GPU's total memory. A home adds geometry and textures and other
 * programs take their share, which the renderer checks itself ({@code too-large}); this only stops a size that no
 * home could be rendered at. {@code render-core/sunroom_render/vram_check.py} is the renderer's side. "MB" is MiB
 * (2^20 bytes). No Swing.
 */
final class VramFit {
  private static final double MIB = 1 << 20;
  /** Both windows always denoise, so the film holds the denoiser's outputs too. */
  private static final boolean DENOISE = true;

  private final double baseMB;
  private final double bytesPerPixel;
  private final double reserveMB;
  private final int vramMB;

  private VramFit(double baseMB, double bytesPerPixel, double reserveMB, int vramMB) {
    this.baseMB = baseMB;
    this.bytesPerPixel = bytesPerPixel;
    this.reserveMB = reserveMB;
    this.vramMB = vramMB;
  }

  /** @param vramMB the GPU's total memory, MiB, as the renderer's hello gives it */
  static VramFit of(ExportConfig config, int vramMB) {
    double bytesPerPixel = config.tunable("memory.filmBytesPerPixel.plain")
        + (DENOISE ? config.tunable("memory.filmBytesPerPixel.denoise") : 0);
    double reserveMB = config.tunable("memory.reserveMB") + config.tunable("memory.reserveShare") * vramMB;
    return new VramFit(config.tunable("memory.baseMB"), bytesPerPixel, reserveMB, vramMB);
  }

  /** The GPU memory an empty home at this size needs, the reserve included, MiB. */
  double needMB(int width, int height) {
    return baseMB + bytesPerPixel * width * height / MIB + reserveMB;
  }

  boolean fits(int width, int height) {
    return needMB(width, height) <= vramMB;
  }

  /** The largest size of these proportions that fits, {width, height}; null when none does. */
  int[] largestFitting(int width, int height) {
    return largestFitting(width, height, baseMB, bytesPerPixel, vramMB - reserveMB);
  }

  /**
   * The renderer's {@code largest_fitting}: the largest size of {@code width} x {@code height}'s proportions, at most
   * that size, with {@code fixedMB + bytesPerPixel x pixels} within {@code budgetMB}; its width is a multiple of 8 (of
   * 1 below 64 pixels wide). Null when none fits.
   */
  static int[] largestFitting(int width, int height, double fixedMB, double bytesPerPixel, double budgetMB) {
    if (fits(width, height, fixedMB, bytesPerPixel, budgetMB)) {
      return new int[] {width, height};
    }
    if (budgetMB <= fixedMB) {
      return null;
    }
    double scale = Math.sqrt((budgetMB - fixedMB) * MIB / bytesPerPixel / ((double) width * height));
    int step = width >= 64 ? 8 : 1;
    for (long w = (long) Math.floor(width * scale / step) * step; w > 0; w -= step) {
      long h = w * height / width;
      if (h >= 1 && fits(w, h, fixedMB, bytesPerPixel, budgetMB)) {
        return new int[] {(int) w, (int) h};
      }
    }
    return null;
  }

  private static boolean fits(long width, long height, double fixedMB, double bytesPerPixel, double budgetMB) {
    return fixedMB + bytesPerPixel * width * height / MIB <= budgetMB;
  }
}
