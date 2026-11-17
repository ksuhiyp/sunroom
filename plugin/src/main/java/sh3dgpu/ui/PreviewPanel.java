// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import java.awt.Color;
import java.awt.Dimension;
import java.awt.Graphics;
import java.awt.Graphics2D;
import java.awt.Insets;
import java.awt.RenderingHints;
import java.awt.image.BufferedImage;
import javax.swing.BorderFactory;
import javax.swing.JComponent;

/**
 * The GPU Photo dialog's preview: the latest preview or the final image, scaled to fit the panel with its proportions
 * kept and centred on a neutral background. Swing event thread only.
 */
final class PreviewPanel extends JComponent {
  private static final long serialVersionUID = 1L;
  private static final Color BACKGROUND = new Color(0x40, 0x40, 0x40);

  private transient BufferedImage image;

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
      repaint();
    }
  }

  /** The image shown, or null. */
  BufferedImage image() {
    return image;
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
      double scale = Math.min((double) width / image.getWidth(), (double) height / image.getHeight());
      int shownWidth = Math.max(1, (int) Math.round(image.getWidth() * scale));
      int shownHeight = Math.max(1, (int) Math.round(image.getHeight() * scale));
      graphics.setRenderingHint(RenderingHints.KEY_INTERPOLATION, RenderingHints.VALUE_INTERPOLATION_BILINEAR);
      graphics.setRenderingHint(RenderingHints.KEY_RENDERING, RenderingHints.VALUE_RENDER_QUALITY);
      graphics.drawImage(image, insets.left + (width - shownWidth) / 2, insets.top + (height - shownHeight) / 2,
          shownWidth, shownHeight, null);
    } finally {
      graphics.dispose();
    }
  }
}
