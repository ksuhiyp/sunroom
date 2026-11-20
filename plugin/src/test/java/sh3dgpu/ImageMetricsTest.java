// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu;

import static org.junit.jupiter.api.Assertions.assertEquals;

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

  /** A grey 128 image of the given size. */
  private static BufferedImage greyImage(int width, int height) {
    BufferedImage image = new BufferedImage(width, height, BufferedImage.TYPE_INT_RGB);
    fill(image, GREY);
    return image;
  }

  /**
   * Where the dots of {@link #addDots} go in each 16 x 16 tile: (row, column) inside the tile's 14 x 14 interior, one
   * per 4 x 4 block of the tile, none beside another.
   */
  private static final int[][] DOT_PLACES = {{2, 2}, {6, 10}, {10, 6}, {13, 13}};

  /**
   * Adds {@code perTile} (at most 4) bright dots, each {@code step} levels above the pixel's grey, to every full tile
   * of the grey image. A dot is step x 8/9 above the mean of its 3 x 3 box.
   */
  private static BufferedImage addDots(BufferedImage image, int perTile, int step) {
    for (int y = 0; y + 16 <= image.getHeight(); y += 16) {
      for (int x = 0; x + 16 <= image.getWidth(); x += 16) {
        for (int i = 0; i < perTile; i++) {
          int dotX = x + DOT_PLACES[i][1];
          int dotY = y + DOT_PLACES[i][0];
          image.setRGB(dotX, dotY, grey((image.getRGB(dotX, dotY) & 0xFF) + step));
        }
      }
    }
    return image;
  }

  @Test
  @Tag("UC-20")
  void UC_20_grainOfAFlatGreyIsZero() {
    assertEquals(0.0, ImageMetrics.grain(greyImage(128, 96)), 0.0);
  }

  /**
   * Isolated dots 60 levels above a grey (53.3 above their box mean, over the 32 of the definition) at a known density:
   * {@code perTile} in each of the 48 tiles, each tile still flat, and each tile's 14 x 14 interior (196 pixels) the
   * pixels counted, so the grain is perTile / 196.
   */
  @ParameterizedTest(name = "UC-20: {0} dot(s) per tile is a grain of {0} / 196")
  @CsvSource({"1", "2", "4"})
  @Tag("UC-20")
  void UC_20_grainIsTheShareOfFlatPixelsThatAreBrightDots(int perTile) {
    assertEquals(perTile / 196.0, ImageMetrics.grain(addDots(greyImage(128, 96), perTile, 60)), 1e-12);
  }

  /**
   * The dot level of the definition, pinned as exact integers: a dot D above a flat grey is 8 D / 9 above its box mean,
   * so 35 gives 31.1 (no dot) and 36 gives exactly 32 (a dot: at least 32, in both languages). One dot in a 32 x 32
   * image of four flat tiles.
   */
  @ParameterizedTest(name = "UC-20: a dot {0} above its grey is {1} dot(s)")
  @CsvSource({"35, 0", "36, 1"})
  @Tag("UC-20")
  void UC_20_aDotCountsFrom32LevelsAboveTheMeanOfItsBox(int step, int dots) {
    BufferedImage image = greyImage(32, 32);
    image.setRGB(5, 5, grey(128 + step));
    assertEquals(dots / (4 * 196.0), ImageMetrics.grain(image), 1e-12);
  }

  /**
   * Grey 128 plus seeded Gaussian noise of deviation 4 (the same in the three channels): its tiles are flat (the block
   * means vary by about 1) and its residual deviation is 3.8, nowhere near 32, so the grain is 0. One dot of 60 in
   * every tile of the same noise still stands out: 1 / 196.
   */
  @Test
  @Tag("UC-20")
  void UC_20_noiseIsNotGrainButDotsInNoiseAre() {
    BufferedImage image = new BufferedImage(128, 96, BufferedImage.TYPE_INT_RGB);
    Random random = new Random(20);
    for (int y = 0; y < 96; y++) {
      for (int x = 0; x < 128; x++) {
        image.setRGB(x, y, grey((int) Math.max(0, Math.min(255, Math.round(128 + 4 * random.nextGaussian())))));
      }
    }
    assertEquals(0.0, ImageMetrics.grain(image), 0.0);
    assertEquals(1 / 196.0, ImageMetrics.grain(addDots(image, 1, 60)), 1e-12);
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
   * A checker of 32 px squares on the tile grid: every tile is flat and beside an edge, and the pixels next to an edge
   * are 85 levels off their box mean. They lie on the tile's outer ring, which is not counted (the box of every counted
   * pixel stays inside the tile), so the grain is 0.
   */
  @Test
  @Tag("UC-20")
  void UC_20_anEdgeBesideAFlatTileIsNotGrainEither() {
    BufferedImage image = new BufferedImage(128, 96, BufferedImage.TYPE_INT_RGB);
    for (int y = 0; y < 96; y++) {
      for (int x = 0; x < 128; x++) {
        image.setRGB(x, y, (x / 32 + y / 32) % 2 == 0 ? 0x000000 : WHITE);
      }
    }
    assertEquals(0.0, ImageMetrics.grain(image), 0.0);
  }

  /**
   * A 40 x 40 grey with dots only in the last 8 columns and rows: those partial tiles are dropped, so the grain is 0,
   * while the same dot inside a full tile counts.
   */
  @Test
  @Tag("UC-20")
  void UC_20_partialTilesAtTheRightAndBottomEdgesAreDropped() {
    BufferedImage image = greyImage(40, 40);
    image.setRGB(37, 5, grey(188));
    image.setRGB(5, 37, grey(188));
    assertEquals(0.0, ImageMetrics.grain(image), 0.0);
    image.setRGB(5, 5, grey(188));
    assertEquals(1 / (4 * 196.0), ImageMetrics.grain(image), 1e-12);
  }

  @Test
  @Tag("UC-20")
  void UC_20_anImageSmallerThanATileHasNoGrain() {
    assertEquals(0.0, ImageMetrics.grain(greyImage(40, 15)), 0.0);
    assertEquals(0.0, ImageMetrics.grain(greyImage(15, 40)), 0.0);
  }

  /**
   * The one value both languages give for {@link #pinnedImage()}: 18 dots in the interiors of its 8 flat tiles (the 4
   * stripe tiles are not flat, and one more has too many dots), 18 / (8 x 196). Worked out once by a plain-loop
   * reference of the definition in floats (no arrays, not the integer arithmetic used here); test_clean_check.py's
   * PINNED_GRAIN is the same number.
   */
  private static final double PINNED_GRAIN = 0.011479591836734694;

  /**
   * The same 64 x 48 image test_clean_check.py's pinned_image builds: grey 132 where x + y is even and 124 where it is
   * odd (a 1-px checker of +-4 levels); the last tile column (x from 48) in 8 px vertical stripes of black and white,
   * which is not flat; and one coloured dot (255, 200, 100) wherever (31 x + 17 y) mod 83 is 0.
   */
  private static BufferedImage pinnedImage() {
    BufferedImage image = new BufferedImage(64, 48, BufferedImage.TYPE_INT_RGB);
    for (int y = 0; y < 48; y++) {
      for (int x = 0; x < 64; x++) {
        int rgb;
        if (x >= 48) {
          rgb = (x / 8) % 2 == 0 ? 0x000000 : WHITE;
        } else if ((31 * x + 17 * y) % 83 == 0) {
          rgb = 0xFFC864;
        } else {
          rgb = grey((x + y) % 2 == 0 ? 132 : 124);
        }
        image.setRGB(x, y, rgb);
      }
    }
    return image;
  }

  /**
   * Both languages pin the same value for the same image, so the two implementations of the one definition cannot drift
   * apart. The definition is exact integer arithmetic (the luma times 10000), so the pin is exact.
   */
  @Test
  @Tag("UC-20")
  void UC_20_javaAndNumpyAgree() {
    assertEquals(PINNED_GRAIN, ImageMetrics.grain(pinnedImage()), 1e-12);
  }

  private static void fill(BufferedImage image, int rgb) {
    for (int y = 0; y < image.getHeight(); y++) {
      for (int x = 0; x < image.getWidth(); x++) {
        image.setRGB(x, y, rgb);
      }
    }
  }
}
