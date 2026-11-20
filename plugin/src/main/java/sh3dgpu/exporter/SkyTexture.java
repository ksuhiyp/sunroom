// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
// The map follows Sweet Home 3D's PhotoRenderer (c) Space Mushrooms, GPL-2.0-or-later; see the citations below.
package sh3dgpu.exporter;

import com.eteks.sweethome3d.model.HomeTexture;
import java.awt.Graphics2D;
import java.awt.geom.AffineTransform;
import java.awt.image.BufferedImage;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import javax.imageio.ImageIO;

/**
 * The equirectangular map of the home's sky texture (G11, docs/scene-contract.md section 7), which the renderer turns
 * into its environment light. As SH3D's photo renderer builds it
 * (vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/PhotoRenderer.java:267-299, {@code PR:} below):
 * <ul>
 *   <li>the map is as wide as the sky image and twice as high, RGB (PR:276-277);</li>
 *   <li>the top half is the sky image shifted right by {@code xOffset} times its width, drawn at
 *       {@code W * xOffset} and again at {@code W * (xOffset - 1)} so that it wraps around (PR:283-285);</li>
 *   <li>the bottom half is the top half's vertical mirror, so the horizon shows no line (PR:279-282). SH3D draws its
 *       mirror once, at {@code W * xOffset}, which leaves a black strip at the left when the offset is above 0; here
 *       the mirror is of the wrapped top half (plan ruling: no black strip).</li>
 * </ul>
 * The renderer maps the image's horizontal centre to -X of frame C and its top row to +Z, as SunFlow's {@code ibl}
 * light does with PR:294-295.
 *
 * <p>Plain AWT, no Java 3D.
 */
public final class SkyTexture {
  private SkyTexture() {
  }

  /**
   * The map of {@code sky} at this X offset.
   *
   * @param sky the sky texture's image
   * @param xOffset the sky texture's X offset, a fraction of its width ({@code HomeTexture.getXOffset()})
   * @return a new RGB image, {@code sky}'s width and twice its height
   */
  public static BufferedImage equirect(BufferedImage sky, float xOffset) {
    int width = sky.getWidth();
    int height = sky.getHeight();
    BufferedImage map = new BufferedImage(width, 2 * height, BufferedImage.TYPE_INT_RGB);   // PR:276-277
    Graphics2D graphics = map.createGraphics();
    try {
      graphics.drawRenderedImage(sky, AffineTransform.getTranslateInstance(width * xOffset, 0));   // PR:284
      graphics.drawRenderedImage(sky, AffineTransform.getTranslateInstance(width * (xOffset - 1), 0));   // PR:285
    } finally {
      graphics.dispose();
    }
    int[] row = new int[width];
    for (int y = 0; y < height; y++) {
      map.getRGB(0, y, width, 1, row, 0, width);
      map.setRGB(0, 2 * height - 1 - y, width, 1, row, 0, width);
    }
    return map;
  }

  /**
   * The map of the sky texture {@code sky} as PNG bytes, what the {@code .glb} embeds. The image is read as PR:272-274
   * reads it.
   *
   * @throws IOException if the texture's image cannot be read or decoded
   */
  public static byte[] equirectPng(HomeTexture sky) throws IOException {
    BufferedImage image;
    try (InputStream in = sky.getImage().openStream()) {
      image = ImageIO.read(in);
    }
    if (image == null) {
      throw new IOException("The sky texture's image " + sky.getName() + " is in no format Java can read");
    }
    ByteArrayOutputStream out = new ByteArrayOutputStream();
    if (!ImageIO.write(equirect(image, sky.getXOffset()), "png", out)) {
      throw new IllegalStateException("No PNG writer for an RGB image");
    }
    return out.toByteArray();
  }
}
