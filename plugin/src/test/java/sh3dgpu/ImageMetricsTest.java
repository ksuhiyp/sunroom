// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.awt.image.BufferedImage;
import java.util.Random;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;

/**
 * The speckle count and the grain of UC-20 (design section 6.5), {@link ImageMetrics#isolatedBrightPixels} and
 * {@link ImageMetrics#grain}, on drawn images: plain AWT, so this runs headless in WSL. The grain's cases are the
 * ones render-core/tests/test_clean_check.py runs on the NumPy side.
 */
class ImageMetricsTest {
  private static final int WIDTH = 40;
  private static final int HEIGHT = 30;
  private static final int GREY = 0x808080;
  private static final int WHITE = 0xFFFFFF;

  private static BufferedImage grey() {
    return filled(GREY & 0xFF);
  }

  /** An image of the grey whose components are all {@code value}. */
  private static BufferedImage filled(int value) {
    BufferedImage image = new BufferedImage(WIDTH, HEIGHT, BufferedImage.TYPE_INT_RGB);
    for (int y = 0; y < HEIGHT; y++) {
      for (int x = 0; x < WIDTH; x++) {
        image.setRGB(x, y, grey(value));
      }
    }
    return image;
  }

  /** The RGB of the grey whose components are all {@code value} (0 to 255). */
  private static int grey(int value) {
    return (value << 16) | (value << 8) | value;
  }

  @Test
  @Tag("UC-20")
  void UC_20_threeWhitePixelsOnGreyAreThreeSpeckles() {
    BufferedImage image = grey();
    image.setRGB(5, 5, WHITE);
    image.setRGB(20, 12, WHITE);
    image.setRGB(33, 24, WHITE);
    assertEquals(3, ImageMetrics.isolatedBrightPixels(image));
  }

  /**
   * The 96 of the metric's definition, pinned: a grey pixel exactly 96 of 255 above the brightest of its 8 neighbours
   * is no speckle, 97 above is one (the luma of a grey is exact). clean_check.py's test pins the same.
   */
  @ParameterizedTest(name = "UC-20: {0} above the brightest neighbour is {1} speckle(s)")
  @CsvSource({"96, 0", "97, 1"})
  @Tag("UC-20")
  void UC_20_theStepIsMoreThan96AboveTheBrightestNeighbour(int above, int count) {
    BufferedImage image = filled(100);
    image.setRGB(21, 12, grey(110)); // the brightest of the pixel's neighbours; the other seven are 100
    image.setRGB(20, 12, grey(110 + above));
    assertEquals(count, ImageMetrics.isolatedBrightPixels(image));
  }

  /** The border rows and columns have no full neighbourhood and are never counted. */
  @Test
  @Tag("UC-20")
  void UC_20_aWhitePixelOnTheBorderIsNoSpeckle() {
    BufferedImage image = grey();
    image.setRGB(5, 0, WHITE);
    image.setRGB(17, HEIGHT - 1, WHITE);
    image.setRGB(0, 13, WHITE);
    image.setRGB(WIDTH - 1, 8, WHITE);
    image.setRGB(0, 0, WHITE);
    assertEquals(0, ImageMetrics.isolatedBrightPixels(image));
  }

  @Test
  @Tag("UC-20")
  void UC_20_aWhiteTwoByTwoBlockIsNoSpeckle() {
    BufferedImage image = grey();
    for (int y = 10; y < 12; y++) {
      for (int x = 10; x < 12; x++) {
        image.setRGB(x, y, WHITE);
      }
    }
    assertEquals(0, ImageMetrics.isolatedBrightPixels(image));
  }

  @Test
  @Tag("UC-20")
  void UC_20_grainOfAFlatGreyIsZero() {
    BufferedImage image = new BufferedImage(128, 96, BufferedImage.TYPE_INT_RGB);
    fill(image, GREY);
    assertEquals(0.0, ImageMetrics.grain(image), 0.0);
  }

  /**
   * Grey 128 plus seeded Gaussian noise of deviation sigma, the same in all three channels: the residual of a pixel
   * from its 3 x 3 mean has deviation sigma x sqrt(8/9), so the grain is a little under sigma (rounding to 8 bits adds
   * a little back).
   */
  @ParameterizedTest(name = "UC-20: noise of sigma {0} has a grain between {1} and {2}")
  @CsvSource({"4, 3.0, 4.5", "2, 1.5, 2.3"})
  @Tag("UC-20")
  void UC_20_grainOfGaussianNoiseFollowsSigma(double sigma, double low, double high) {
    BufferedImage image = new BufferedImage(128, 96, BufferedImage.TYPE_INT_RGB);
    Random random = new Random(20);
    for (int y = 0; y < 96; y++) {
      for (int x = 0; x < 128; x++) {
        image.setRGB(x, y, grey((int) Math.max(0, Math.min(255, Math.round(128 + sigma * random.nextGaussian())))));
      }
    }
    double grain = ImageMetrics.grain(image);
    assertTrue(grain >= low && grain <= high, "grain " + grain + " not within " + low + " to " + high);
  }

  /**
   * A black and white checker of 16 px squares (period 32 px) offset by 8 px in both directions: every 16 x 16 tile
   * straddles an edge in x and in y, so its 4 x 4 block means differ by 255 and no tile is flat. The grain is 0, not
   * the edges' large residual.
   */
  @Test
  @Tag("UC-20")
  void UC_20_edgesAreNotGrain() {
    BufferedImage image = new BufferedImage(128, 96, BufferedImage.TYPE_INT_RGB);
    for (int y = 0; y < 96; y++) {
      for (int x = 0; x < 128; x++) {
        image.setRGB(x, y, ((x + 8) / 16 + (y + 8) / 16) % 2 == 0 ? 0x000000 : WHITE);
      }
    }
    assertEquals(0.0, ImageMetrics.grain(image), 0.0);
  }

  /**
   * A 40 x 40 grey whose only noise lies in the last 6 columns and rows, more than a pixel beyond the two full tiles
   * each way (0 to 32): those partial tiles are dropped, so the grain is 0.
   */
  @Test
  @Tag("UC-20")
  void UC_20_partialTilesAtTheRightAndBottomEdgesAreDropped() {
    BufferedImage image = new BufferedImage(40, 40, BufferedImage.TYPE_INT_RGB);
    fill(image, GREY);
    Random random = new Random(3);
    for (int y = 0; y < 40; y++) {
      for (int x = 0; x < 40; x++) {
        if (x >= 34 || y >= 34) {
          image.setRGB(x, y, grey(100 + random.nextInt(56)));
        }
      }
    }
    assertEquals(0.0, ImageMetrics.grain(image), 0.0);
  }

  @Test
  @Tag("UC-20")
  void UC_20_anImageSmallerThanATileHasNoGrain() {
    BufferedImage image = new BufferedImage(40, 15, BufferedImage.TYPE_INT_RGB);
    fill(image, GREY);
    assertEquals(0.0, ImageMetrics.grain(image), 0.0);
    image = new BufferedImage(15, 40, BufferedImage.TYPE_INT_RGB);
    fill(image, GREY);
    assertEquals(0.0, ImageMetrics.grain(image), 0.0);
  }

  /**
   * The one value both languages give for the 64 x 48 image of grey 128 with a 1-px checker of +-4 levels (132 where
   * x + y is even, 124 where odd), worked out once by a plain-loop reference of the definition. test_clean_check.py's
   * PINNED_CHECKER_GRAIN is the same number. (Away from the border the residual of every pixel is 32/9; the tiles on
   * the border see replicated edge pixels, which is why the 90th percentile is higher.)
   */
  private static final double PINNED_CHECKER_GRAIN = 3.6708664395026194;

  @Test
  @Tag("UC-20")
  void UC_20_javaAndNumpyAgree() {
    BufferedImage image = new BufferedImage(64, 48, BufferedImage.TYPE_INT_RGB);
    for (int y = 0; y < 48; y++) {
      for (int x = 0; x < 64; x++) {
        image.setRGB(x, y, grey((x + y) % 2 == 0 ? 132 : 124));
      }
    }
    assertEquals(PINNED_CHECKER_GRAIN, ImageMetrics.grain(image), 1e-9);
  }

  private static void fill(BufferedImage image, int rgb) {
    for (int y = 0; y < image.getHeight(); y++) {
      for (int x = 0; x < image.getWidth(); x++) {
        image.setRGB(x, y, rgb);
      }
    }
  }
}
