// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import java.awt.Color;
import java.awt.Dimension;
import java.awt.Graphics;
import java.awt.Graphics2D;
import java.awt.GraphicsConfiguration;
import java.awt.Insets;
import java.awt.RenderingHints;
import java.awt.event.ComponentAdapter;
import java.awt.event.ComponentEvent;
import java.awt.image.BufferedImage;
import java.util.function.Consumer;
import javax.swing.BorderFactory;
import javax.swing.JComponent;

/**
 * The preview of GPU Photo's dialog and of the points-of-view window: the latest preview or the final image, scaled
 * to fit the panel with its proportions kept and centred on a neutral background. The image comes decoded at about
 * the panel's size ({@link #onDisplaySize}, BL-030); the panel keeps it scaled to the size it is drawn at and draws
 * that on each repaint, scaling again only when the image or the panel's size changes. Swing event thread only.
 */
final class PreviewPanel extends JComponent {
  private static final long serialVersionUID = 1L;
  private static final Color BACKGROUND = new Color(0x40, 0x40, 0x40);

  private transient BufferedImage image;
  /**
   * {@link #image} at the size it was last drawn at, in the screen's pixels (the image itself when it needed no
   * scaling); null before it is drawn, and with no image.
   */
  private transient BufferedImage scaled;
  /** How many times an image was scaled: for the test. */
  private int scalings;

  PreviewPanel(Dimension preferredSize) {
    setPreferredSize(preferredSize);
    setMinimumSize(new Dimension(preferredSize.width / 4, preferredSize.height / 4));
    setOpaque(true);
    setBorder(BorderFactory.createLineBorder(BACKGROUND.darker()));
  }

  /** Shows {@code shown}, or nothing when null; images are never drawn into, so the same one is not repainted. */
  void setImage(BufferedImage shown) {
    if (shown != image) {
      image = shown;
      scaled = null;
      repaint();
    }
  }

  /** The image shown, or null. */
  BufferedImage image() {
    return image;
  }

  /**
   * Gives {@code listener} the size images are shown at ({@link #displaySize}) now, and again each time the panel is
   * resized, so the window's controller decodes the next images for it (BL-030).
   */
  void onDisplaySize(Consumer<Dimension> listener) {
    listener.accept(displaySize());
    addComponentListener(new ComponentAdapter() {
      @Override
      public void componentResized(ComponentEvent event) {
        listener.accept(displaySize());
      }
    });
  }

  /**
   * The area inside the border, in the screen's pixels (the panel's size times the screen's scale, 1 on Java 8); the
   * preferred size's while the panel has not been laid out.
   */
  Dimension displaySize() {
    int width = getWidth();
    int height = getHeight();
    if (width <= 0 || height <= 0) {
      Dimension preferred = getPreferredSize();
      width = preferred.width;
      height = preferred.height;
    }
    Insets insets = getInsets();
    GraphicsConfiguration screen = getGraphicsConfiguration();
    double scale = screen != null ? Math.max(1, screen.getDefaultTransform().getScaleX()) : 1;
    return new Dimension(Math.max(0, (int) Math.ceil((width - insets.left - insets.right) * scale)),
        Math.max(0, (int) Math.ceil((height - insets.top - insets.bottom) * scale)));
  }

  @Override
  protected void paintComponent(Graphics g) {
    Insets insets = getInsets();
    int width = getWidth() - insets.left - insets.right;
    int height = getHeight() - insets.top - insets.bottom;
    Graphics2D graphics = (Graphics2D) g.create();
    try {
      graphics.setColor(BACKGROUND);
      graphics.fillRect(insets.left, insets.top, width, height);
      if (image == null || width <= 0 || height <= 0) {
        return;
      }
      double fit = Math.min((double) width / image.getWidth(), (double) height / image.getHeight());
      int shownWidth = Math.max(1, (int) Math.round(image.getWidth() * fit));
      int shownHeight = Math.max(1, (int) Math.round(image.getHeight() * fit));
      double screenScale = Math.max(1, graphics.getTransform().getScaleX());   // 1 on Java 8
      BufferedImage drawn = scaledTo(Math.max(1, (int) Math.round(shownWidth * screenScale)),
          Math.max(1, (int) Math.round(shownHeight * screenScale)));
      // One image pixel per screen pixel: no scaling here.
      graphics.drawImage(drawn, insets.left + (width - shownWidth) / 2, insets.top + (height - shownHeight) / 2,
          shownWidth, shownHeight, null);
    } finally {
      graphics.dispose();
    }
  }

  /** {@link #image} at {@code width} x {@code height}: the kept one when it has that size, else scaled and kept. */
  private BufferedImage scaledTo(int width, int height) {
    if (scaled != null && scaled.getWidth() == width && scaled.getHeight() == height) {
      return scaled;
    }
    if (image.getWidth() == width && image.getHeight() == height) {
      scaled = image;
      return scaled;
    }
    BufferedImage made = new BufferedImage(width, height,
        image.getColorModel().hasAlpha() ? BufferedImage.TYPE_INT_ARGB : BufferedImage.TYPE_INT_RGB);
    Graphics2D graphics = made.createGraphics();
    try {
      graphics.setRenderingHint(RenderingHints.KEY_INTERPOLATION, RenderingHints.VALUE_INTERPOLATION_BILINEAR);
      graphics.setRenderingHint(RenderingHints.KEY_RENDERING, RenderingHints.VALUE_RENDER_QUALITY);
      graphics.drawImage(image, 0, 0, width, height, null);
    } finally {
      graphics.dispose();
    }
    scaled = made;
    scalings++;
    return scaled;
  }

  // ---- for the tests (same package) ----

  /** How many times an image was scaled for drawing. */
  int scalings() {
    return scalings;
  }

  /** The image as last drawn, or null. */
  BufferedImage scaledImage() {
    return scaled;
  }
}
