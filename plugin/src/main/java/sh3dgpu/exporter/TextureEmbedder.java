// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
// Where SH3D keeps a texture's source, and the choice between it and the decoded image, follow Sweet Home 3D
// (c) Space Mushrooms, GPL-2.0-or-later; see the citations below.
package sh3dgpu.exporter;

import java.awt.Graphics2D;
import java.awt.image.BufferedImage;
import java.awt.image.ColorModel;
import java.awt.image.RenderedImage;
import java.awt.image.WritableRaster;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.URL;
import java.net.URLConnection;
import javax.imageio.ImageIO;
import javax.media.j3d.ImageComponent;
import javax.media.j3d.ImageComponent2D;
import javax.media.j3d.Texture;

/**
 * Turns a Java 3D texture into the PNG or JPEG bytes the {@code .glb} embeds.
 *
 * <p>Citations are under vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/. SH3D keeps the URL of a texture's
 * image file in the texture's user data when it loaded the file unrotated ({@code j3d/TextureManager.java:275-279};
 * {@code j3d/OBJLoader.java:1834-1838} for a model's {@code map_Kd}), and PhotoRenderer hands SunFlow that file as
 * is when the texture is used unchanged ({@code j3d/PhotoRenderer.java:1294-1295}). The same choice here: when the
 * user data is a URL whose bytes start with the PNG or JPEG signature, those original bytes are embedded (no
 * re-encoding, so the {@code .glb} stays small and the pixels exact). Otherwise (a rotated texture, an image that
 * came from memory, another file format, a file that can no longer be read) the decoded image,
 * {@code ImageComponent2D.getRenderedImage()} as PhotoRenderer reads it ({@code j3d/PhotoRenderer.java:1297-1298}),
 * is encoded as PNG. A texture with neither gives null.
 *
 * <p>{@link TextureRef#hasAlpha()} is true only when some pixel of the embedded image has alpha below 255. SH3D's own
 * test calls every RGBA image transparent ({@code j3d/TextureManager.java:365-372}), but an opaque PNG saved with an
 * alpha channel must not turn its material into a blended one. A JPEG has no alpha.
 *
 * <p>Needs Java 3D classes, so it runs with SH3D's Java 3D (it is tested on Windows). Stateless: one glTF image
 * per Java 3D {@code Texture} is the caller's job (key a cache by the texture object).
 */
public final class TextureEmbedder {
  private static final byte[] PNG_SIGNATURE = {(byte)0x89, 'P', 'N', 'G', 0x0D, 0x0A, 0x1A, 0x0A};
  private static final byte[] JPEG_SIGNATURE = {(byte)0xFF, (byte)0xD8, (byte)0xFF};
  private static final String PNG = "image/png";
  private static final String JPEG = "image/jpeg";
  private static final int OPAQUE = 255;

  private TextureEmbedder() {
  }

  /**
   * Returns the texture's image as embeddable bytes, or null if the texture holds no image.
   *
   * @param texture a Java 3D texture as SH3D builds them (TextureLoader), with its image readable
   */
  public static TextureRef embed(Texture texture) {
    RenderedImage decoded = decodedImage(texture);
    TextureRef original = originalFile(texture);
    if (original != null) {
      return original;
    }
    return decoded != null ? encodePng(decoded) : null;
  }

  /** The file the user data points at, if it is a readable PNG or JPEG; else null. */
  private static TextureRef originalFile(Texture texture) {
    if (!(texture.getUserData() instanceof URL)) {
      return null;
    }
    byte[] bytes;
    try {
      bytes = readAll((URL)texture.getUserData());
    } catch (IOException e) {
      return null;   // the decoded image is still there to encode
    }
    if (startsWith(bytes, JPEG_SIGNATURE)) {
      return new TextureRef(bytes, JPEG, false);
    } else if (startsWith(bytes, PNG_SIGNATURE)) {
      // Alpha is read from the file itself: Java 3D's copy of the image is rescaled to power-of-two sizes.
      RenderedImage image = decode(bytes);
      return image != null ? new TextureRef(bytes, PNG, hasAlpha(image)) : null;
    }
    return null;
  }

  private static RenderedImage decodedImage(Texture texture) {
    ImageComponent image = texture.getImage(0);
    return image instanceof ImageComponent2D ? ((ImageComponent2D)image).getRenderedImage() : null;
  }

  private static RenderedImage decode(byte[] bytes) {
    try {
      return ImageIO.read(new ByteArrayInputStream(bytes));
    } catch (IOException e) {
      return null;
    }
  }

  private static TextureRef encodePng(RenderedImage image) {
    boolean alpha = hasAlpha(image);
    try {
      ByteArrayOutputStream out = new ByteArrayOutputStream();
      if (!ImageIO.write(image, "png", out)) {
        // No PNG writer takes this pixel layout: draw the image into a standard one.
        BufferedImage argb = new BufferedImage(image.getWidth(), image.getHeight(), BufferedImage.TYPE_INT_ARGB);
        Graphics2D graphics = argb.createGraphics();
        try {
          graphics.drawRenderedImage(image, null);
        } finally {
          graphics.dispose();
        }
        out.reset();
        if (!ImageIO.write(argb, "png", out)) {
          return null;
        }
      }
      return new TextureRef(out.toByteArray(), PNG, alpha);
    } catch (IOException e) {
      throw new IllegalStateException("Cannot encode a texture image as PNG in memory", e);
    }
  }

  /** True if some pixel's alpha is below 255. */
  static boolean hasAlpha(RenderedImage image) {
    ColorModel colorModel = image.getColorModel();
    if (colorModel != null && !colorModel.hasAlpha()) {
      return false;
    }
    BufferedImage buffered = image instanceof BufferedImage ? (BufferedImage)image : copyToBufferedImage(image);
    int width = buffered.getWidth();
    int[] row = new int[width];
    for (int y = 0; y < buffered.getHeight(); y++) {
      buffered.getRGB(0, y, width, 1, row, 0, width);
      for (int argb : row) {
        if ((argb >>> 24) != OPAQUE) {
          return true;
        }
      }
    }
    return false;
  }

  private static BufferedImage copyToBufferedImage(RenderedImage image) {
    ColorModel colorModel = image.getColorModel();
    WritableRaster raster = image.copyData(null).createWritableTranslatedChild(0, 0);
    return new BufferedImage(colorModel, raster, colorModel.isAlphaPremultiplied(), null);
  }

  private static byte[] readAll(URL url) throws IOException {
    URLConnection connection = url.openConnection();
    connection.setUseCaches(false);   // as URLContent does for files it may need to delete (tools/URLContent.java:60-80)
    ByteArrayOutputStream bytes = new ByteArrayOutputStream();
    try (InputStream in = connection.getInputStream()) {
      byte[] buffer = new byte[16384];
      for (int read; (read = in.read(buffer)) != -1; ) {
        bytes.write(buffer, 0, read);
      }
    }
    return bytes.toByteArray();
  }

  private static boolean startsWith(byte[] bytes, byte[] signature) {
    if (bytes.length < signature.length) {
      return false;
    }
    for (int i = 0; i < signature.length; i++) {
      if (bytes[i] != signature[i]) {
        return false;
      }
    }
    return true;
  }
}
