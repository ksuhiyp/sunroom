// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu;

import java.awt.image.BufferedImage;

/**
 * Measures of a rendered image's cleanliness (UC-20, design section 6.5). Plain Java and AWT, shared by the WSL tests
 * and the Windows tests (source set {@code testSupport}); render-core/tools/clean_check.py counts the same in NumPy.
 */
public final class ImageMetrics {
  /** Rec. 709 luma weights, times 10000, so the luma is an exact integer (as {@link EdgeAlignment} has it). */
  private static final long LUMA_R = 2126;
  private static final long LUMA_G = 7152;
  private static final long LUMA_B = 722;
  private static final long LUMA_SCALE = 10000;
  /** How far above its brightest neighbour a pixel stands to be a speckle: 96 of 255, the metric's definition. */
  private static final long STEP = 96;

  private ImageMetrics() {
  }

  /**
   * Speckles: the isolated bright pixels (design section 6.5), those whose luma exceeds the brightest of their 3 x 3
   * neighbours (the 8 around them) by more than 96 of 255. The luma is the Rec. 709 weighting of the 8-bit sRGB
   * components (the encoded values); the border rows and columns, with no full neighbourhood, are never counted. The 96
   * is the metric's definition (a white pixel on mid grey counts, grain does not), not a pass bar. Only a pixel that
   * stands alone counts: two adjacent fireflies are not counted, nor is any bright patch, line or corner of two pixels
   * or more. GoldenRenderWinTest logs it for each golden render; render-core/tools/clean_check.py counts the same.
   */
  public static int isolatedBrightPixels(BufferedImage image) {
    int width = image.getWidth();
    int height = image.getHeight();
    if (width < 3 || height < 3) {
      return 0;
    }
    int[] rgb = image.getRGB(0, 0, width, height, null, 0, width);
    long[] luma = new long[rgb.length];
    for (int i = 0; i < rgb.length; i++) {
      luma[i] = LUMA_R * ((rgb[i] >> 16) & 0xFF) + LUMA_G * ((rgb[i] >> 8) & 0xFF) + LUMA_B * (rgb[i] & 0xFF);
    }
    int count = 0;
    for (int y = 1; y < height - 1; y++) {
      for (int x = 1; x < width - 1; x++) {
        int i = y * width + x;
        long brightest = Long.MIN_VALUE;
        for (int dy = -1; dy <= 1; dy++) {
          for (int dx = -1; dx <= 1; dx++) {
            if (dx != 0 || dy != 0) {
              brightest = Math.max(brightest, luma[i + dy * width + dx]);
            }
          }
        }
        if (luma[i] - brightest > STEP * LUMA_SCALE) {
          count++;
        }
      }
    }
    return count;
  }
}
