// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotSame;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertSame;

import java.awt.Color;
import java.awt.Dimension;
import java.awt.Graphics2D;
import java.awt.image.BufferedImage;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

/**
 * The preview keeps the image scaled to the panel and draws that on each repaint, so a repaint never scales from the
 * held image again (BL-030); it scales again only when the image or the panel's size changes. Headless: the panel is
 * painted into an image's graphics, as Swing paints it.
 */
class PreviewPanelTest {
  private static final int RED = 0xFF0000;
  private static final int BLUE = 0x0000FF;
  private static final int BACKGROUND = 0x404040;

  @Test
  @Tag("BL-030")
  void thePanelScalesOncePerSize() {
    PreviewPanel panel = new PreviewPanel(new Dimension(480, 360));
    panel.setSize(482, 362);   // a one-pixel border all round: 480 x 360 inside
    BufferedImage image = solid(960, 720, RED);
    panel.setImage(image);

    paint(panel);
    paint(panel);
    BufferedImage drawn = paint(panel);

    assertEquals(1, panel.scalings(), "three repaints at one size scale once");
    BufferedImage scaled = panel.scaledImage();
    assertEquals(480, scaled.getWidth());
    assertEquals(360, scaled.getHeight());
    assertSame(image, panel.image(), "the image shown is the one given");
    assertEquals(RED, drawn.getRGB(241, 181) & 0xFFFFFF, "the scaled image is what is drawn");

    panel.setSize(242, 182);
    paint(panel);
    paint(panel);
    assertEquals(2, panel.scalings(), "a new size scales once more");
    assertEquals(240, panel.scaledImage().getWidth());
    assertEquals(180, panel.scaledImage().getHeight());

    BufferedImage other = solid(960, 720, BLUE);
    panel.setImage(other);
    BufferedImage drawnOther = paint(panel);
    assertEquals(3, panel.scalings(), "a new image is scaled once");
    assertNotSame(scaled, panel.scaledImage());
    assertEquals(BLUE, drawnOther.getRGB(121, 91) & 0xFFFFFF);
  }

  @Test
  @Tag("BL-030")
  void thePanelLetsGoOfTheScaledImageWithTheImage() {
    PreviewPanel panel = new PreviewPanel(new Dimension(480, 360));
    panel.setSize(482, 362);
    panel.setImage(solid(960, 720, RED));
    paint(panel);

    panel.setImage(null);
    BufferedImage drawn = paint(panel);

    assertNull(panel.image());
    assertNull(panel.scaledImage(), "no scaled copy is kept without an image");
    assertEquals(BACKGROUND, drawn.getRGB(241, 181) & 0xFFFFFF, "the neutral background only");
  }

  @Test
  @Tag("BL-030")
  void anImageOfThePanelsOwnSizeIsDrawnAsItIs() {
    PreviewPanel panel = new PreviewPanel(new Dimension(480, 360));
    panel.setSize(482, 362);
    BufferedImage image = solid(480, 360, RED);
    panel.setImage(image);

    paint(panel);

    assertEquals(0, panel.scalings(), "nothing to scale");
    assertSame(image, panel.scaledImage());
  }

  /** Paints the panel's content (what {@code paintComponent} draws) into an image of the panel's size. */
  private static BufferedImage paint(PreviewPanel panel) {
    BufferedImage target = new BufferedImage(panel.getWidth(), panel.getHeight(), BufferedImage.TYPE_INT_RGB);
    Graphics2D graphics = target.createGraphics();
    try {
      panel.paintComponent(graphics);
    } finally {
      graphics.dispose();
    }
    return target;
  }

  private static BufferedImage solid(int width, int height, int color) {
    BufferedImage image = new BufferedImage(width, height, BufferedImage.TYPE_INT_RGB);
    Graphics2D graphics = image.createGraphics();
    try {
      graphics.setColor(new Color(color));
      graphics.fillRect(0, 0, width, height);
    } finally {
      graphics.dispose();
    }
    return image;
  }
}
