// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu;

import static org.junit.jupiter.api.Assertions.assertAll;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.awt.Color;
import java.awt.Graphics2D;
import java.awt.RenderingHints;
import java.awt.image.BufferedImage;
import java.util.ArrayList;
import java.util.List;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.function.Executable;
import sh3dgpu.exporter.ExportConfig;

/**
 * The edge-alignment measure of AC-05-2 (docs/requirements/review.md: edge maps, 95th-percentile edge distance), on
 * drawn images of flat-coloured shapes: an image against itself, and against copies of itself shifted by whole
 * pixels, sharp or blurred (thick edges, as a GPU render's). The edge fraction is {@code alignment.edgeFraction} of
 * config/tunables.json. Plain AWT images, so this runs headless in WSL.
 */
class EdgeAlignmentTest {
  private static final int WIDTH = 240;
  private static final int HEIGHT = 200;
  private static final double P95 = 95;
  private static final int BACKGROUND = 0x808080;

  private final double fraction = ExportConfig.load().tunable("alignment.edgeFraction");

  /**
   * Flat-coloured shapes on a flat background, drawn without antialiasing, every one at least 10 px inside the
   * border: two rectangles, a disc and a triangle, so the edges run in every direction.
   */
  private static BufferedImage shapes() {
    return shapes(WIDTH, HEIGHT);
  }

  /** The same shapes, at the same places, on a background of the given size (at least WIDTH x HEIGHT). */
  private static BufferedImage shapes(int width, int height) {
    BufferedImage image = new BufferedImage(width, height, BufferedImage.TYPE_INT_RGB);
    Graphics2D g = image.createGraphics();
    g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_OFF);
    g.setColor(new Color(BACKGROUND));
    g.fillRect(0, 0, width, height);
    g.setColor(new Color(0xC03030));
    g.fillRect(30, 30, 70, 50);
    g.setColor(new Color(0x3050B0));
    g.fillRect(130, 40, 70, 80);
    g.setColor(new Color(0xF0C020));
    g.fillOval(40, 100, 60, 60);
    g.setColor(new Color(0x20C0C0));
    g.fillPolygon(new int[] {120, 200, 160}, new int[] {185, 185, 135}, 3);
    g.dispose();
    return image;
  }

  /** A copy of {@code image} moved by {@code (dx, dy)} pixels; the border pixels fill what moved in. */
  private static BufferedImage shifted(BufferedImage image, int dx, int dy) {
    BufferedImage copy = new BufferedImage(image.getWidth(), image.getHeight(), BufferedImage.TYPE_INT_RGB);
    for (int y = 0; y < image.getHeight(); y++) {
      for (int x = 0; x < image.getWidth(); x++) {
        int fromX = Math.min(image.getWidth() - 1, Math.max(0, x - dx));
        int fromY = Math.min(image.getHeight() - 1, Math.max(0, y - dy));
        copy.setRGB(x, y, image.getRGB(fromX, fromY));
      }
    }
    return copy;
  }

  /**
   * {@code image} blurred by a 3 x 3 box, each channel rounded, the border pixels repeated: a sharp step becomes a
   * ramp whose Sobel response is 4 px wide, as an antialiased render's edges are.
   */
  private static BufferedImage blurred(BufferedImage image) {
    BufferedImage copy = new BufferedImage(image.getWidth(), image.getHeight(), BufferedImage.TYPE_INT_RGB);
    for (int y = 0; y < image.getHeight(); y++) {
      for (int x = 0; x < image.getWidth(); x++) {
        int[] sum = new int[3];
        for (int dy = -1; dy <= 1; dy++) {
          for (int dx = -1; dx <= 1; dx++) {
            int rgb = image.getRGB(Math.min(image.getWidth() - 1, Math.max(0, x + dx)),
                Math.min(image.getHeight() - 1, Math.max(0, y + dy)));
            for (int channel = 0; channel < 3; channel++) {
              sum[channel] += (rgb >> (16 - 8 * channel)) & 0xFF;
            }
          }
        }
        copy.setRGB(x, y, Math.round(sum[0] / 9f) << 16 | Math.round(sum[1] / 9f) << 8 | Math.round(sum[2] / 9f));
      }
    }
    return copy;
  }

  private double p95(BufferedImage reference, BufferedImage candidate) {
    return EdgeAlignment.percentileDistance(EdgeAlignment.edges(reference, fraction),
        EdgeAlignment.edges(candidate, fraction), reference.getWidth(), reference.getHeight(), P95);
  }

  // ---- the measure (the brief's three cases) ----

  @Test
  void identicalImagesAreZeroPixelsApart() {
    BufferedImage image = shapes();
    assertEquals(0.0, p95(image, shapes()), 0.0);
  }

  @Test
  void aCopyShiftedByOnePixelIsWithinOnePixel() {
    BufferedImage image = shapes();
    double right = p95(image, shifted(image, 1, 0));
    double down = p95(image, shifted(image, 0, 1));
    assertTrue(right <= 1.0, "shifted right: p95 " + right);
    assertTrue(down <= 1.0, "shifted down: p95 " + down);
    assertTrue(right > 0 && down > 0, "a shift is seen: " + right + ", " + down);
  }

  @Test
  void aCopyShiftedByThreePixelsIsAtLeast2Point9PixelsOff() {
    BufferedImage image = shapes();
    double right = p95(image, shifted(image, 3, 0));
    double down = p95(image, shifted(image, 0, 3));
    assertTrue(right >= 2.9, "shifted right: p95 " + right);
    assertTrue(down >= 2.9, "shifted down: p95 " + down);
  }

  /**
   * Ruling R-T8a: a shifted copy blurred so its edges are thick bands, as the GPU image's are, reads its shift within
   * half a pixel. The canvas is twice as wide and high, so the whole of each band is among the strongest
   * {@code fraction} of the pixels, as on the GPU image of AlignmentWinTest. The bands are thinned along the gradient
   * before the distances are taken; unthinned, a band's near side lies a pixel closer than its middle and the shift
   * reads short (3 px read as 2).
   */
  @Test
  void aBlurredShiftedCopyReadsItsShiftWithinHalfAPixel() {
    BufferedImage image = shapes(2 * WIDTH, 2 * HEIGHT);
    List<Executable> checks = new ArrayList<Executable>();
    for (int shift : new int[] {1, 3}) {
      double right = p95(image, blurred(shifted(image, shift, 0)));
      double down = p95(image, blurred(shifted(image, 0, shift)));
      checks.add(() -> assertEquals(shift, right, 0.5, "shifted right by " + shift + " px and blurred: p95 " + right));
      checks.add(() -> assertEquals(shift, down, 0.5, "shifted down by " + shift + " px and blurred: p95 " + down));
    }
    assertAll(checks);
  }

  // ---- edges ----

  @Test
  void aFlatImageHasNoEdges() {
    BufferedImage flat = new BufferedImage(WIDTH, HEIGHT, BufferedImage.TYPE_INT_RGB);
    for (boolean edge : EdgeAlignment.edges(flat, fraction)) {
      assertFalse(edge);
    }
  }

  /**
   * A staircase of vertical steps, each higher than the one before: each step makes the two columns beside it equally
   * strong, so the edges are the columns of the fewest strongest steps that hold the strongest {@code fraction} of the
   * pixels, and nothing else.
   */
  @Test
  void theEdgesAreTheStrongestFractionOfThePixelsWithTiesKept() {
    int steps = 11;
    int spacing = WIDTH / (steps + 1);
    BufferedImage staircase = new BufferedImage(WIDTH, HEIGHT, BufferedImage.TYPE_INT_RGB);
    for (int x = 0; x < WIDTH; x++) {
      int level = 40;
      for (int step = 1; step <= steps; step++) {
        level += x >= step * spacing ? 2 * step : 0;   // step k rises 2k levels at column k * spacing
      }
      for (int y = 0; y < HEIGHT; y++) {
        staircase.setRGB(x, y, level * 0x010101);
      }
    }
    int perStep = 2 * (HEIGHT - 2);   // two columns, the border rows left out
    int kept = (int) Math.ceil(Math.ceil(fraction * WIDTH * HEIGHT) / perStep);
    assertTrue(kept >= 1 && kept < steps, "the test needs some steps kept and some not: " + kept);

    boolean[] edges = EdgeAlignment.edges(staircase, fraction);
    for (int x = 0; x < WIDTH; x++) {
      int step = (x + 1) % spacing == 0 ? (x + 1) / spacing : x % spacing == 0 ? x / spacing : 0;
      boolean edge = step <= steps && step > steps - kept;   // the last column is beside no step
      for (int y = 1; y < HEIGHT - 1; y++) {
        assertEquals(edge, edges[y * WIDTH + x], "(" + x + ", " + y + "), step " + step);
      }
      assertFalse(edges[x] || edges[(HEIGHT - 1) * WIDTH + x], "the border rows are never edges");
    }
  }

  // ---- distances ----

  @Test
  void theDistanceIsEuclideanAndExact() {
    boolean[] reference = new boolean[WIDTH * HEIGHT];
    boolean[] candidate = new boolean[WIDTH * HEIGHT];
    candidate[10 * WIDTH + 10] = true;
    reference[14 * WIDTH + 13] = true;   // 3 across, 4 down: 5 px
    assertEquals(5.0, EdgeAlignment.percentileDistance(reference, candidate, WIDTH, HEIGHT, P95), 1e-12);
  }

  @Test
  void thePercentileIsTheNearestRankOverTheReferencePixels() {
    boolean[] reference = new boolean[WIDTH * HEIGHT];
    boolean[] candidate = new boolean[WIDTH * HEIGHT];
    for (int y = 0; y < HEIGHT; y++) {
      candidate[y * WIDTH] = true;   // column 0
    }
    for (int x = 0; x < 100; x++) {
      reference[50 * WIDTH + x] = true;   // distances 0 to 99
    }
    assertEquals(94.0, EdgeAlignment.percentileDistance(reference, candidate, WIDTH, HEIGHT, P95), 0.0);
    assertEquals(99.0, EdgeAlignment.percentileDistance(reference, candidate, WIDTH, HEIGHT, 100), 0.0);
    assertEquals(49.0, EdgeAlignment.percentileDistance(reference, candidate, WIDTH, HEIGHT, 50), 0.0);
  }

  @Test
  void noCandidateEdgeIsInfinitelyFarAndNoReferenceEdgeIsRefused() {
    boolean[] none = new boolean[WIDTH * HEIGHT];
    boolean[] one = new boolean[WIDTH * HEIGHT];
    one[WIDTH + 1] = true;
    assertEquals(Double.POSITIVE_INFINITY, EdgeAlignment.percentileDistance(one, none, WIDTH, HEIGHT, P95));
    assertThrows(IllegalArgumentException.class,
        () -> EdgeAlignment.percentileDistance(none, one, WIDTH, HEIGHT, P95));
    assertThrows(IllegalArgumentException.class,
        () -> EdgeAlignment.percentileDistance(one, one, WIDTH, HEIGHT + 1, P95));
    assertThrows(IllegalArgumentException.class,
        () -> EdgeAlignment.percentileDistance(one, one, WIDTH, HEIGHT, 0));
  }
}
