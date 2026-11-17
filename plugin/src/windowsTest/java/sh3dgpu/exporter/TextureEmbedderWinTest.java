// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.eteks.sweethome3d.model.CatalogPieceOfFurniture;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.HomePieceOfFurniture;
import com.eteks.sweethome3d.model.PieceOfFurniture;
import com.eteks.sweethome3d.tools.URLContent;
import com.sun.j3d.utils.image.TextureLoader;
import java.awt.image.BufferedImage;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.URL;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import javax.imageio.ImageIO;
import javax.media.j3d.Node;
import javax.media.j3d.Texture;
import javax.media.j3d.Texture2D;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

/**
 * Textures embedded as the original file bytes when SH3D kept the file's URL on the Java 3D texture, else as a PNG
 * of the decoded image (docs/scene-contract.md, textures sRGB PNG or JPEG). Runs on Windows in SH3D's own Java
 * (Java 3D refuses headless). The textures come from SH3D's own loaders (OBJLoader, {@code TextureLoader}), not
 * from hand-made Java 3D objects.
 */
class TextureEmbedderWinTest {
  private static final byte[] PNG_MAGIC = {(byte)0x89, 'P', 'N', 'G', 0x0D, 0x0A, 0x1A, 0x0A};

  @TempDir
  Path tempDir;

  // ---- the original bytes ----

  @Test
  void aJpegTexturedBoxKeepsItsJpegBytes() throws IOException {
    Texture texture = texturedBoxTexture();
    byte[] file = resourceBytes("/models/texture.jpg");

    TextureRef ref = TextureEmbedder.embed(texture);

    assertNotNull(ref, "the box's texture embeds");
    assertEquals("image/jpeg", ref.mimeType());
    assertArrayEquals(file, ref.bytes(), "the JPEG file's own bytes, not a re-encoding");
    assertFalse(ref.hasAlpha(), "a JPEG has no alpha");
  }

  @Test
  @Tag("AC-13-3")
  void AC_13_3_aPngFileWithATranslucentPixelKeepsItsPngBytesAndHasAlpha() throws IOException {
    BufferedImage image = argbImage(6, 5, 255);
    image.setRGB(1, 1, 0x80FF0000);   // alpha 128
    Path file = tempDir.resolve("leaf.png");
    ImageIO.write(image, "png", file.toFile());
    Texture texture = textureWithUserData(image, file.toUri().toURL());

    TextureRef ref = TextureEmbedder.embed(texture);

    assertNotNull(ref);
    assertEquals("image/png", ref.mimeType());
    assertArrayEquals(Files.readAllBytes(file), ref.bytes(), "the PNG file's own bytes");
    assertTrue(ref.hasAlpha(), "one pixel has alpha 128");
    BufferedImage embedded = ImageIO.read(new ByteArrayInputStream(ref.bytes()));
    assertEquals(6, embedded.getWidth(), "the file's own size, not Java 3D's power-of-two copy");
    assertEquals(5, embedded.getHeight());
  }

  @Test
  void aPngFileWithOnlyOpaquePixelsHasNoAlphaEvenIfItsFormatCarriesAnAlphaChannel() throws IOException {
    BufferedImage image = argbImage(6, 5, 255);
    Path file = tempDir.resolve("flat.png");
    ImageIO.write(image, "png", file.toFile());

    TextureRef ref = TextureEmbedder.embed(textureWithUserData(image, file.toUri().toURL()));

    assertNotNull(ref);
    assertEquals("image/png", ref.mimeType());
    assertFalse(ref.hasAlpha(), "every alpha is 255");
  }

  // ---- the decoded image as PNG ----

  @Test
  @Tag("AC-13-3")
  void AC_13_3_anImageBuiltInMemoryWithOneTranslucentPixelBecomesAPngWithAlpha() throws IOException {
    BufferedImage image = argbImage(8, 8, 255);
    image.setRGB(2, 3, 0x80102030);   // alpha 128

    TextureRef ref = TextureEmbedder.embed(new TextureLoader(image).getTexture());

    assertNotNull(ref);
    assertEquals("image/png", ref.mimeType());
    assertPng(ref.bytes());
    assertTrue(ref.hasAlpha(), "one pixel has alpha 128");
    BufferedImage decoded = ImageIO.read(new ByteArrayInputStream(ref.bytes()));
    assertEquals(image.getWidth(), decoded.getWidth());
    assertEquals(image.getHeight(), decoded.getHeight());
    assertEquals(0x80102030, decoded.getRGB(2, 3), "the translucent pixel survives the PNG round trip");
    assertEquals(0xFF336699, decoded.getRGB(0, 0), "an opaque pixel too");
  }

  @Test
  @Tag("AC-13-3")
  void AC_13_3_anOpaqueArgbImageBecomesAPngWithoutAlpha() throws IOException {
    TextureRef ref = TextureEmbedder.embed(new TextureLoader(argbImage(8, 8, 255)).getTexture());

    assertNotNull(ref);
    assertEquals("image/png", ref.mimeType());
    assertPng(ref.bytes());
    assertFalse(ref.hasAlpha(), "an ARGB image whose pixels are all opaque has no alpha");
  }

  @Test
  void anOpaqueRgbImageBecomesAPngWithoutAlpha() throws IOException {
    BufferedImage image = new BufferedImage(4, 4, BufferedImage.TYPE_INT_RGB);
    image.setRGB(0, 0, 0xABCDEF);

    TextureRef ref = TextureEmbedder.embed(new TextureLoader(image).getTexture());

    assertNotNull(ref);
    assertPng(ref.bytes());
    assertFalse(ref.hasAlpha());
    assertEquals(0xFFABCDEF, ImageIO.read(new ByteArrayInputStream(ref.bytes())).getRGB(0, 0));
  }

  @Test
  void aUserDataUrlThatIsNotPngOrJpegFallsBackToThePngOfTheDecodedImage() throws IOException {
    BufferedImage image = argbImage(8, 8, 255);
    Path file = tempDir.resolve("picture.gif");
    assertTrue(ImageIO.write(image, "gif", file.toFile()), "this JRE writes GIF");

    TextureRef ref = TextureEmbedder.embed(textureWithUserData(image, file.toUri().toURL()));

    assertNotNull(ref);
    assertEquals("image/png", ref.mimeType(), "a GIF is neither PNG nor JPEG, so it is re-encoded");
    assertPng(ref.bytes());
  }

  @Test
  void aUserDataUrlThatCannotBeReadFallsBackToThePngOfTheDecodedImage() throws IOException {
    BufferedImage image = argbImage(8, 8, 255);
    URL missing = tempDir.resolve("gone.jpg").toUri().toURL();

    TextureRef ref = TextureEmbedder.embed(textureWithUserData(image, missing));

    assertNotNull(ref, "the decoded image is still there");
    assertEquals("image/png", ref.mimeType());
    assertPng(ref.bytes());
  }

  @Test
  void aTextureWithNoImageGivesNull() {
    assertNull(TextureEmbedder.embed(new Texture2D()), "no user data and no image component");
  }

  // ---- helpers ----

  /** The texture SH3D's OBJ loader gives the shape of textured.obj (a box whose material has map_Kd texture.jpg). */
  private static Texture texturedBoxTexture() {
    URL model = TextureEmbedderWinTest.class.getResource("/models/textured.obj");
    assertNotNull(model, "test resource models/textured.obj");
    HomePieceOfFurniture box = new HomePieceOfFurniture(new CatalogPieceOfFurniture(null, "textured", null, null,
        new URLContent(model), 100, 100, 100, 0, true, PieceOfFurniture.IDENTITY_ROTATION, null, true, null, null));
    Home home = new Home();
    home.addPieceOfFurniture(box);
    List<ExtractedPrimitive> primitives = new ArrayList<ExtractedPrimitive>();
    Object node = new PhotoObjectFactory(false).createObject3D(home, box, true);
    SceneGraphWalker.walk((Node)node, "furniture", false, null, primitives::add, new ExportReport());
    assertEquals(1, primitives.size(), "one shape");
    Texture texture = primitives.get(0).material().texture();
    assertNotNull(texture, "textured.mtl's map_Kd loaded: SH3D gave the shape a texture");
    return texture;
  }

  /** A texture decoded from {@code image} by Java 3D's TextureLoader, as SH3D does, with {@code url} as user data. */
  private static Texture textureWithUserData(BufferedImage image, URL url) {
    Texture texture = new TextureLoader(image).getTexture();
    texture.setUserData(url);   // what OBJLoader.readTexture and TextureManager.loadTexture keep
    return texture;
  }

  /**
   * A width x height image of the colour 0x336699 with the given alpha everywhere. Java 3D's TextureLoader rescales
   * an image whose sides are not powers of two (6 x 5 comes out 8 x 8), so a test that compares pixels of the
   * decoded image uses 8 x 8.
   */
  private static BufferedImage argbImage(int width, int height, int alpha) {
    BufferedImage image = new BufferedImage(width, height, BufferedImage.TYPE_INT_ARGB);
    for (int y = 0; y < image.getHeight(); y++) {
      for (int x = 0; x < image.getWidth(); x++) {
        image.setRGB(x, y, (alpha << 24) | 0x336699);
      }
    }
    return image;
  }

  private static byte[] resourceBytes(String name) throws IOException {
    URL url = TextureEmbedderWinTest.class.getResource(name);
    assertNotNull(url, "test resource " + name);
    ByteArrayOutputStream bytes = new ByteArrayOutputStream();
    try (InputStream in = url.openStream()) {
      byte[] buffer = new byte[4096];
      for (int read; (read = in.read(buffer)) != -1; ) {
        bytes.write(buffer, 0, read);
      }
    }
    return bytes.toByteArray();
  }

  private static void assertPng(byte[] bytes) {
    assertTrue(bytes.length > PNG_MAGIC.length, "PNG bytes");
    for (int i = 0; i < PNG_MAGIC.length; i++) {
      assertEquals(PNG_MAGIC[i], bytes[i], "PNG signature byte " + i);
    }
  }
}
