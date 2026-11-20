// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotEquals;

import java.awt.image.BufferedImage;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

/**
 * The equirectangular map of G11 (AC-12-3): SH3D's sky image in the top half, shifted right by its X offset with
 * wrap-around (vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/PhotoRenderer.java:283-285), and the top
 * half's vertical mirror below it, wrapped the same way (ruling: no black strip). Plain AWT images, so it runs headless
 * in WSL.
 */
class SkyTextureTest {
  private static final int SKY = 0xFF6496C8;
  private static final int RED = 0xFFFF0000;
  private static final int WIDTH = 8;
  private static final int HEIGHT = 4;

  /** An 8 x 4 sky of one colour with one red column at x = 2. */
  private static BufferedImage skyWithARedColumn() {
    BufferedImage sky = new BufferedImage(WIDTH, HEIGHT, BufferedImage.TYPE_INT_RGB);
    for (int y = 0; y < HEIGHT; y++) {
      for (int x = 0; x < WIDTH; x++) {
        sky.setRGB(x, y, x == 2 ? RED : SKY);
      }
    }
    return sky;
  }

  /** The columns of {@code row} that are red. */
  private static String redColumns(BufferedImage image, int row) {
    StringBuilder columns = new StringBuilder();
    for (int x = 0; x < image.getWidth(); x++) {
      if (image.getRGB(x, row) == RED) {
        columns.append(columns.length() == 0 ? "" : ",").append(x);
      }
    }
    return columns.toString();
  }

  private static void assertBottomMirrorsTop(BufferedImage map) {
    int height = map.getHeight();
    for (int y = 0; y < height / 2; y++) {
      for (int x = 0; x < map.getWidth(); x++) {
        assertEquals(map.getRGB(x, y), map.getRGB(x, height - 1 - y), "pixel " + x + ", " + y + " and its mirror");
      }
    }
  }

  private static void assertNoBlackPixel(BufferedImage map) {
    for (int y = 0; y < map.getHeight(); y++) {
      for (int x = 0; x < map.getWidth(); x++) {
        assertNotEquals(0xFF000000, map.getRGB(x, y), "pixel " + x + ", " + y + " is black");
      }
    }
  }

  @Test
  @Tag("AC-12-3")
  void AC_12_3_theSkyIsShiftedRightByItsOffsetAndMirroredBelow() {
    BufferedImage map = SkyTexture.equirect(skyWithARedColumn(), 0.25f);

    assertEquals(WIDTH, map.getWidth());
    assertEquals(2 * HEIGHT, map.getHeight(), "twice the sky's height");
    for (int y = 0; y < map.getHeight(); y++) {
      assertEquals("4", redColumns(map, y), "row " + y + ": 2 + 0.25 x 8");
    }
    assertBottomMirrorsTop(map);
    assertNoBlackPixel(map);
  }

  @Test
  @Tag("AC-12-3")
  void AC_12_3_anOffsetPastTheRightEdgeWrapsInBothHalves() {
    BufferedImage map = SkyTexture.equirect(skyWithARedColumn(), 0.75f);

    for (int y = 0; y < map.getHeight(); y++) {
      assertEquals("0", redColumns(map, y), "row " + y + ": 2 + 0.75 x 8 = 8 wraps to 0");
    }
    assertBottomMirrorsTop(map);
    assertNoBlackPixel(map);
  }

  @Test
  @Tag("AC-12-3")
  void AC_12_3_anOffsetBetweenTwoPixelsLeavesNoBlackColumn() {
    BufferedImage map = SkyTexture.equirect(skyWithARedColumn(), 0.3f);

    assertEquals(1, redColumns(map, 0).split(",").length, "one red column: " + redColumns(map, 0));
    assertBottomMirrorsTop(map);
    assertNoBlackPixel(map);
  }

  @Test
  void theTopHalfIsTheSkyRowForRow() {
    BufferedImage sky = new BufferedImage(WIDTH, HEIGHT, BufferedImage.TYPE_INT_RGB);
    for (int y = 0; y < HEIGHT; y++) {
      for (int x = 0; x < WIDTH; x++) {
        sky.setRGB(x, y, 0xFF000000 | (40 * (y + 1)) << 8 | 30 * (x + 1));
      }
    }

    BufferedImage map = SkyTexture.equirect(sky, 0);

    for (int y = 0; y < HEIGHT; y++) {
      for (int x = 0; x < WIDTH; x++) {
        assertEquals(sky.getRGB(x, y), map.getRGB(x, y), "pixel " + x + ", " + y + " at offset 0");
      }
    }
    assertBottomMirrorsTop(map);
  }
}
