// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu;

import static org.junit.jupiter.api.Assertions.assertEquals;

import java.awt.image.BufferedImage;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

/**
 * The speckle count of UC-20 (design section 6.5), {@link ImageMetrics#isolatedBrightPixels}, on drawn images: plain
 * AWT, so this runs headless in WSL.
 */
class ImageMetricsTest {
  private static final int WIDTH = 40;
  private static final int HEIGHT = 30;
  private static final int GREY = 0x808080;
  private static final int WHITE = 0xFFFFFF;

  private static BufferedImage grey() {
    BufferedImage image = new BufferedImage(WIDTH, HEIGHT, BufferedImage.TYPE_INT_RGB);
    for (int y = 0; y < HEIGHT; y++) {
      for (int x = 0; x < WIDTH; x++) {
        image.setRGB(x, y, GREY);
      }
    }
    return image;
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
}
