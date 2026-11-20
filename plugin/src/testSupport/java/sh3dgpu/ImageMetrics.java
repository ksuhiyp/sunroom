// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu;

import java.awt.image.BufferedImage;
import java.util.Arrays;

/**
 * Measures of a rendered image's cleanliness (UC-20, design section 6.5): the speckles and the grain. Plain Java and
 * AWT, shared by the WSL tests and the Windows tests (source set {@code testSupport}); render-core/tools/clean_check.py
 * measures the same in NumPy.
 */
public final class ImageMetrics {
  /** Rec. 709 luma weights, times 10000, so the luma is an exact integer (as {@link EdgeAlignment} has it). */
  private static final long LUMA_R = 2126;
  private static final long LUMA_G = 7152;
  private static final long LUMA_B = 722;
  private static final long LUMA_SCALE = 10000;
  /** How far above its brightest neighbour a pixel stands to be a speckle: 96 of 255, the metric's definition. */
  private static final long STEP = 96;
  /** The side of the square tiles {@link #grain} cuts an image into. */
  private static final int TILE = 16;
  /** A tile is judged flat on the means of its BLOCK x BLOCK blocks (4 x 4 of them in a tile). */
  private static final int BLOCK = 4;
  /** A tile is flat when its block means have a standard deviation below this, in luma levels. */
  private static final double FLAT = 2.0;
  /** The percentile of the flat tiles' residual deviations that {@link #grain} reports. */
  private static final double PERCENTILE = 0.9;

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

  /**
   * The fine grain of the flat areas of an image, in luma levels (UC-20, design section 6.1): what a viewer sees as
   * noise on a wall or a ceiling, which {@link #isolatedBrightPixels} (isolated pixels far above their neighbours) does
   * not count. The definition, which render-core/tools/clean_check.py's {@code grain} implements the same way (the two
   * agree to floating-point noise; the tests pin one value):
   *
   * <ol>
   * <li>luma Y = 0.2126 R + 0.7152 G + 0.0722 B of the 8-bit sRGB components (the encoded values; Rec. 709, 0 to 255);
   * <li>the image is cut into 16 x 16 tiles from (0, 0); partial tiles at the right and bottom edges are dropped (an
   * image smaller than a tile has none);
   * <li>a tile is flat when the population standard deviation of the means of its 16 non-overlapping 4 x 4 blocks is
   * below 2.0; edges and gradients are not flat, so they are not grain;
   * <li>the residual of a pixel is its Y minus the mean of the 3 x 3 box around it, over the whole image with the border
   * pixels replicated outward; a flat tile's value is the population standard deviation of the residual over its 256
   * pixels;
   * <li>the grain is the 90th percentile of the flat tiles' values, interpolating linearly between the two nearest
   * ranks as NumPy's default {@code np.percentile} does, and 0.0 when no tile is flat.
   * </ol>
   *
   * The constants are this measure's definition, not pass bars. White noise of deviation s in a flat area gives a grain
   * of about s x sqrt(8/9).
   */
  public static double grain(BufferedImage image) {
    int width = image.getWidth();
    int height = image.getHeight();
    int rows = height / TILE;
    int columns = width / TILE;
    if (rows == 0 || columns == 0) {
      return 0.0;
    }
    int[] rgb = image.getRGB(0, 0, width, height, null, 0, width);
    double[] luma = new double[rgb.length];
    for (int i = 0; i < rgb.length; i++) {
      luma[i] = (double) (LUMA_R * ((rgb[i] >> 16) & 0xFF) + LUMA_G * ((rgb[i] >> 8) & 0xFF) + LUMA_B * (rgb[i] & 0xFF))
          / LUMA_SCALE;
    }
    double[] values = new double[rows * columns];
    int flatTiles = 0;
    for (int tileRow = 0; tileRow < rows; tileRow++) {
      for (int tileColumn = 0; tileColumn < columns; tileColumn++) {
        int x0 = tileColumn * TILE;
        int y0 = tileRow * TILE;
        if (blockMeansDeviation(luma, width, x0, y0) < FLAT) {
          values[flatTiles++] = residualDeviation(luma, width, height, x0, y0);
        }
      }
    }
    if (flatTiles == 0) {
      return 0.0;
    }
    double[] sorted = Arrays.copyOf(values, flatTiles);
    Arrays.sort(sorted);
    double position = PERCENTILE * (flatTiles - 1);
    int lower = (int) Math.floor(position);
    int upper = Math.min(lower + 1, flatTiles - 1);
    return sorted[lower] + (sorted[upper] - sorted[lower]) * (position - lower);
  }

  /** The population standard deviation of the means of the 4 x 4 blocks of the tile at (x0, y0). */
  private static double blockMeansDeviation(double[] luma, int width, int x0, int y0) {
    int perSide = TILE / BLOCK;
    double[] means = new double[perSide * perSide];
    for (int by = 0; by < perSide; by++) {
      for (int bx = 0; bx < perSide; bx++) {
        double sum = 0;
        for (int dy = 0; dy < BLOCK; dy++) {
          for (int dx = 0; dx < BLOCK; dx++) {
            sum += luma[(y0 + by * BLOCK + dy) * width + x0 + bx * BLOCK + dx];
          }
        }
        means[by * perSide + bx] = sum / (BLOCK * BLOCK);
      }
    }
    return populationDeviation(means);
  }

  /** The population standard deviation of (luma minus its 3 x 3 box mean, borders replicated) over the tile at (x0, y0). */
  private static double residualDeviation(double[] luma, int width, int height, int x0, int y0) {
    double[] residual = new double[TILE * TILE];
    for (int dy = 0; dy < TILE; dy++) {
      for (int dx = 0; dx < TILE; dx++) {
        int x = x0 + dx;
        int y = y0 + dy;
        double sum = 0;
        for (int ny = -1; ny <= 1; ny++) {
          for (int nx = -1; nx <= 1; nx++) {
            sum += luma[Math.min(Math.max(y + ny, 0), height - 1) * width + Math.min(Math.max(x + nx, 0), width - 1)];
          }
        }
        residual[dy * TILE + dx] = luma[y * width + x] - sum / 9;
      }
    }
    return populationDeviation(residual);
  }

  private static double populationDeviation(double[] values) {
    double mean = 0;
    for (double value : values) {
      mean += value;
    }
    mean /= values.length;
    double squares = 0;
    for (double value : values) {
      squares += (value - mean) * (value - mean);
    }
    return Math.sqrt(squares / values.length);
  }
}
