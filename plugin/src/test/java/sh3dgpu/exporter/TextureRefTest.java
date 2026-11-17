// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Test;

class TextureRefTest {
  @Test
  void holdsWhatItWasGivenForPngAndJpeg() {
    byte[] png = {1, 2, 3};
    byte[] jpeg = {4};

    TextureRef pngRef = new TextureRef(png, "image/png", true);
    TextureRef jpegRef = new TextureRef(jpeg, "image/jpeg", false);

    assertArrayEquals(png, pngRef.bytes());
    assertEquals("image/png", pngRef.mimeType());
    assertTrue(pngRef.hasAlpha());
    assertArrayEquals(jpeg, jpegRef.bytes());
    assertEquals("image/jpeg", jpegRef.mimeType());
  }

  @Test
  void rejectsEmptyBytesAndOtherMediaTypes() {
    assertThrows(IllegalArgumentException.class, () -> new TextureRef(new byte[0], "image/png", false));
    IllegalArgumentException e =
        assertThrows(IllegalArgumentException.class, () -> new TextureRef(new byte[] {1}, "image/gif", false));
    assertTrue(e.getMessage().contains("image/gif"), "names the bad type: " + e.getMessage());
  }
}
