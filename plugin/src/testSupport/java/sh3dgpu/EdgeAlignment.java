// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu;

import java.awt.image.BufferedImage;
import java.util.Arrays;

/**
 * How well two images of the same view line up, as docs/requirements/review.md proposes for AC-05-2 and AC-15-1:
 * the edge map of each image, then a percentile of the distance from each edge pixel of the reference to the nearest
 * edge pixel of the candidate. Plain Java and AWT, shared by the WSL tests and the Windows tests (source set
 * {@code testSupport}).
 *
 * <ul>
 *   <li><b>Edges</b>: the Sobel gradient magnitude of the luma (Rec. 709 weights on the 8-bit sRGB components,
 *       computed in integers so equal steps tie exactly); the pixels kept are those at least as strong as the
 *       {@code ceil(fraction * pixels)}-th strongest, ties kept, and never a pixel with no gradient. The border rows
 *       and columns have no full 3 x 3 neighbourhood and are never edges.</li>
 *   <li><b>Thinning</b> (ruling R-T8a): of the pixels kept, the edges are those at least as strong as both
 *       neighbours along the gradient direction, quantised to 4 directions (0, 45, 90, 135 degrees), as Canny's
 *       non-maximum suppression keeps them. An antialiased or blurred edge (a GPU render's) has a Sobel response 3 to
 *       4 px wide where a sharp one (the 3D view's) has 2 px; unthinned, the near side of such a band lies a pixel
 *       closer than its middle, so a shift of 3 px read as 2 px and passed TH-09. Thinned, both images keep the ridge
 *       of each band; a sharp step's two equally strong columns both stay.</li>
 *   <li><b>Distances</b>: the exact Euclidean distance transform of the candidate's edges (P. F. Felzenszwalb and
 *       D. P. Huttenlocher, "Distance Transforms of Sampled Functions", Theory of Computing 8, 2012: the lower
 *       envelope of parabolas, one pass down the columns, one along the rows), read at the reference's edge pixels;
 *       the percentile is the nearest rank.</li>
 * </ul>
 */
public final class EdgeAlignment {
  /** Rec. 709 luma weights, times 10000, so the luma is an exact integer. */
  private static final long LUMA_R = 2126;
  private static final long LUMA_G = 7152;
  private static final long LUMA_B = 722;
  /** tan(22.5 degrees): the bound between a gradient's 4 quantised directions (Canny). */
  private static final double TAN_22_5 = Math.sqrt(2) - 1;
  /** "No edge here" in the distance transform: more than any squared distance within an image. */
  private static final double FAR = 1e20;
  private static final double PERCENT = 100;

  private EdgeAlignment() {
  }

  /**
   * The thinned edge map of {@code image}: {@code width * height} flags, row by row, true where the Sobel gradient of
   * the luma is among the strongest {@code fraction} of the pixels (ties kept) and not zero, and at least as strong as
   * both neighbours along its direction (non-maximum suppression; see the class comment for why).
   *
   * @throws IllegalArgumentException if {@code fraction} is not in (0, 1]
   */
  public static boolean[] edges(BufferedImage image, double fraction) {
    if (!(fraction > 0 && fraction <= 1)) {
      throw new IllegalArgumentException("The edge fraction " + fraction + " is not in (0, 1]");
    }
    int width = image.getWidth();
    int height = image.getHeight();
    int pixels = width * height;
    int[] rgb = image.getRGB(0, 0, width, height, null, 0, width);
    long[] luma = new long[pixels];
    for (int i = 0; i < pixels; i++) {
      luma[i] = LUMA_R * ((rgb[i] >> 16) & 0xFF) + LUMA_G * ((rgb[i] >> 8) & 0xFF) + LUMA_B * (rgb[i] & 0xFF);
    }
    long[] strength = new long[pixels];   // the squared gradient magnitude: same order, exact
    int[] across = new int[pixels];   // the index step to the neighbours along the gradient
    for (int y = 1; y < height - 1; y++) {
      for (int x = 1; x < width - 1; x++) {
        int i = y * width + x;
        long gx = luma[i - width + 1] + 2 * luma[i + 1] + luma[i + width + 1]
            - luma[i - width - 1] - 2 * luma[i - 1] - luma[i + width - 1];
        long gy = luma[i + width - 1] + 2 * luma[i + width] + luma[i + width + 1]
            - luma[i - width - 1] - 2 * luma[i - width] - luma[i - width + 1];
        strength[i] = gx * gx + gy * gy;
        across[i] = across(gx, gy, width);
      }
    }
    boolean[] edges = new boolean[pixels];
    if (pixels == 0) {
      return edges;
    }
    long[] sorted = strength.clone();
    Arrays.sort(sorted);
    int kept = (int) Math.min(pixels, Math.max(1, (long) Math.ceil(fraction * pixels)));
    long weakest = Math.max(1, sorted[pixels - kept]);
    for (int i = 0; i < pixels; i++) {
      edges[i] = strength[i] >= weakest   // a pixel this strong is not on the border, so both neighbours exist
          && strength[i] >= strength[i - across[i]] && strength[i] >= strength[i + across[i]];
    }
    return edges;
  }

  /**
   * The index step, in an image {@code width} pixels wide, from a pixel to its neighbour along the gradient
   * {@code (gx, gy)} (y down), quantised to 0, 45, 90 or 135 degrees.
   */
  private static int across(long gx, long gy, int width) {
    double ax = Math.abs((double) gx);
    double ay = Math.abs((double) gy);
    if (ay <= ax * TAN_22_5) {
      return 1;   // across a vertical edge: left and right
    }
    if (ax <= ay * TAN_22_5) {
      return width;   // across a horizontal edge: up and down
    }
    // across a diagonal edge: down-right and up-left, or down-left and up-right
    return Long.signum(gx) == Long.signum(gy) ? width + 1 : width - 1;
  }

  /**
   * The {@code percentile} of the distances, in pixels, from each pixel set in {@code reference} to the nearest pixel
   * set in {@code candidate} (nearest rank: the smallest distance that at least {@code percentile} percent of the
   * reference pixels do not exceed). Both maps are {@code width * height} flags, row by row.
   *
   * @return the distance, or {@link Double#POSITIVE_INFINITY} if {@code candidate} has no pixel set
   * @throws IllegalArgumentException if a map does not have {@code width * height} flags, {@code reference} has no
   *     pixel set, or {@code percentile} is not in (0, 100]
   */
  public static double percentileDistance(boolean[] reference, boolean[] candidate, int width, int height,
                                          double percentile) {
    int pixels = width * height;
    if (width < 1 || height < 1 || reference.length != pixels || candidate.length != pixels) {
      throw new IllegalArgumentException("Edge maps of " + reference.length + " and " + candidate.length
          + " flags for a " + width + " x " + height + " image");
    }
    if (!(percentile > 0 && percentile <= PERCENT)) {
      throw new IllegalArgumentException("The percentile " + percentile + " is not in (0, 100]");
    }
    int count = 0;
    for (boolean pixel : reference) {
      count += pixel ? 1 : 0;
    }
    if (count == 0) {
      throw new IllegalArgumentException("The reference has no edge pixel");
    }
    double[] squared = squaredDistances(candidate, width, height);
    if (squared == null) {
      return Double.POSITIVE_INFINITY;
    }
    double[] measured = new double[count];
    int next = 0;
    for (int i = 0; i < pixels; i++) {
      if (reference[i]) {
        measured[next++] = squared[i];
      }
    }
    Arrays.sort(measured);
    int rank = (int) Math.ceil(percentile * count / PERCENT);
    return Math.sqrt(measured[Math.min(count, Math.max(1, rank)) - 1]);
  }

  /**
   * The squared Euclidean distance from every pixel to the nearest pixel set in {@code map}, exact (integers held in
   * doubles); null if no pixel is set.
   */
  private static double[] squaredDistances(boolean[] map, int width, int height) {
    double[] grid = new double[width * height];
    boolean any = false;
    for (int i = 0; i < grid.length; i++) {
      grid[i] = map[i] ? 0 : FAR;
      any |= map[i];
    }
    if (!any) {
      return null;
    }
    int longest = Math.max(width, height);
    double[] f = new double[longest];
    double[] d = new double[longest];
    int[] v = new int[longest];
    double[] z = new double[longest + 1];
    for (int x = 0; x < width; x++) {
      for (int y = 0; y < height; y++) {
        f[y] = grid[y * width + x];
      }
      transform(f, height, d, v, z);
      for (int y = 0; y < height; y++) {
        grid[y * width + x] = d[y];
      }
    }
    for (int y = 0; y < height; y++) {
      System.arraycopy(grid, y * width, f, 0, width);
      transform(f, width, d, v, z);
      System.arraycopy(d, 0, grid, y * width, width);
    }
    return grid;
  }

  /**
   * The one-dimensional squared distance transform of the sampled function {@code f[0..n)} into {@code d}: the
   * lower envelope of the parabolas {@code (q - p)^2 + f[p]} (Felzenszwalb and Huttenlocher, algorithm DT).
   * {@code v} holds the envelope's parabolas, {@code z} the boundaries between them.
   */
  private static void transform(double[] f, int n, double[] d, int[] v, double[] z) {
    int k = 0;
    v[0] = 0;
    z[0] = Double.NEGATIVE_INFINITY;
    z[1] = Double.POSITIVE_INFINITY;
    for (int q = 1; q < n; q++) {
      double s = intersection(f, q, v[k]);
      while (s <= z[k]) {
        k--;
        s = intersection(f, q, v[k]);
      }
      k++;
      v[k] = q;
      z[k] = s;
      z[k + 1] = Double.POSITIVE_INFINITY;
    }
    k = 0;
    for (int q = 0; q < n; q++) {
      while (z[k + 1] < q) {
        k++;
      }
      double offset = q - v[k];
      d[q] = offset * offset + f[v[k]];
    }
  }

  /** Where the parabolas rooted at {@code q} and {@code p < q} cross. */
  private static double intersection(double[] f, int q, int p) {
    return ((f[q] + (double) q * q) - (f[p] + (double) p * p)) / (2.0 * q - 2.0 * p);
  }
}
