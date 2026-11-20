// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu;

import java.awt.image.BufferedImage;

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
  private static final long FLAT = 2;
  /** A pixel is a dot when its luma is at least this many levels above its 3 x 3 box mean. */
  private static final long DOT = 32;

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
   * The fine grain of the flat areas of an image: the share of the pixels in flat areas that are bright dots (UC-20,
   * design section 6.1). It counts what the eye sees as white dots on a wall or a ceiling, which
   * {@link #isolatedBrightPixels} (isolated pixels more than 96 levels above their neighbours) is too coarse for and
   * the deviation of the luma noise averages away. render-core/tools/clean_check.py's {@code grain} is the same number,
   * exactly: it is worked out in integers (the luma times 10000), so no pixel can fall on either side of a limit by
   * rounding, and the tests pin one value. The definition:
   *
   * <ol>
   * <li>luma Y = 0.2126 R + 0.7152 G + 0.0722 B of the 8-bit sRGB components (the encoded values; Rec. 709, 0 to 255);
   * <li>the image is cut into 16 x 16 tiles from (0, 0); partial tiles at the right and bottom edges are dropped (an
   * image smaller than a tile has none);
   * <li>a tile is flat when the population standard deviation of the means of its 16 non-overlapping 4 x 4 blocks is
   * below 2 levels; edges and gradients are not flat, so no edge is counted;
   * <li>in a flat tile, a pixel of the tile's 14 x 14 interior is a dot when its Y minus the mean of the 3 x 3 box
   * around it (the pixel included) is at least 32 levels; the box of an interior pixel lies inside the tile, so an edge
   * in the next tile never makes a dot;
   * <li>the grain is the dots over the interior pixels of all flat tiles, a share between 0 and 1, and 0.0 when no tile
   * is flat.
   * </ol>
   *
   * The constants are this measure's definition, not pass bars. A tile with more than a few very bright dots stops
   * being flat (two white dots on grey already make the block means vary by 2.6 levels), so a tile that is all dots is
   * left out.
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
    long[] luma = new long[rgb.length];
    for (int i = 0; i < rgb.length; i++) {
      luma[i] = LUMA_R * ((rgb[i] >> 16) & 0xFF) + LUMA_G * ((rgb[i] >> 8) & 0xFF) + LUMA_B * (rgb[i] & 0xFF);
    }
    long flatTiles = 0;
    long dots = 0;
    for (int tileRow = 0; tileRow < rows; tileRow++) {
      for (int tileColumn = 0; tileColumn < columns; tileColumn++) {
        int x0 = tileColumn * TILE;
        int y0 = tileRow * TILE;
        if (isFlat(luma, width, x0, y0)) {
          flatTiles++;
          dots += dotsInInterior(luma, width, x0, y0);
        }
      }
    }
    return flatTiles == 0 ? 0.0 : (double) dots / (flatTiles * (TILE - 2) * (TILE - 2));
  }

  /**
   * Whether the standard deviation of the means of the tile's blocks, from (x0, y0), is below FLAT levels, in integers:
   * with s the sum of the luma of a block (times 10000, so a level is BLOCK x BLOCK x 10000 of s) and n blocks, the
   * variance of the block means is (n x sum(s^2) - sum(s)^2) / (n x one block's pixels x 10000)^2.
   */
  private static boolean isFlat(long[] luma, int width, int x0, int y0) {
    int perSide = TILE / BLOCK;
    long blocks = (long) perSide * perSide;
    long sumOfSums = 0;
    long sumOfSquares = 0;
    for (int by = 0; by < perSide; by++) {
      for (int bx = 0; bx < perSide; bx++) {
        long sum = 0;
        for (int dy = 0; dy < BLOCK; dy++) {
          for (int dx = 0; dx < BLOCK; dx++) {
            sum += luma[(y0 + by * BLOCK + dy) * width + x0 + bx * BLOCK + dx];
          }
        }
        sumOfSums += sum;
        sumOfSquares += sum * sum;
      }
    }
    long unit = blocks * BLOCK * BLOCK * LUMA_SCALE;
    return blocks * sumOfSquares - sumOfSums * sumOfSums < FLAT * FLAT * unit * unit;
  }

  /** The pixels of the 14 x 14 interior of the tile at (x0, y0) at least DOT levels above their 3 x 3 box mean. */
  private static int dotsInInterior(long[] luma, int width, int x0, int y0) {
    int count = 0;
    for (int y = y0 + 1; y < y0 + TILE - 1; y++) {
      for (int x = x0 + 1; x < x0 + TILE - 1; x++) {
        long around = 0;
        for (int dy = -1; dy <= 1; dy++) {
          for (int dx = -1; dx <= 1; dx++) {
            around += luma[(y + dy) * width + x + dx];
          }
        }
        if (9 * luma[y * width + x] - around >= 9 * DOT * LUMA_SCALE) {
          count++;
        }
      }
    }
    return count;
  }
}
