// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import java.util.Arrays;
import java.util.Collections;
import java.util.List;

/**
 * A texture image ready to embed in the {@code .glb}: PNG or JPEG bytes, the media type, and whether any pixel is
 * not fully opaque. What {@link TextureEmbedder#embed} returns; the exporter writes the bytes into the {@code .glb}
 * at once and keeps only {@link #hasAlpha()}, for {@link MaterialMapper#map}.
 *
 * <p>Plain data, no Java 3D. The byte array is not copied (textures can be megabytes and the heap is 2 GB): it is
 * never modified here, and callers must not modify it.
 */
public final class TextureRef {
  /** The media types a glTF image may have in this contract (GlbWriter.addImage accepts the same two). */
  private static final List<String> MIME_TYPES = Collections.unmodifiableList(Arrays.asList("image/png", "image/jpeg"));

  private final byte[] bytes;
  private final String mimeType;
  private final boolean hasAlpha;

  /**
   * @param bytes the encoded image, not empty
   * @param mimeType {@code image/png} or {@code image/jpeg}
   * @param hasAlpha some pixel has alpha below 255
   * @throws IllegalArgumentException if {@code bytes} is empty or {@code mimeType} is neither
   */
  public TextureRef(byte[] bytes, String mimeType, boolean hasAlpha) {
    if (bytes.length == 0) {
      throw new IllegalArgumentException("A texture image has no bytes");
    } else if (!MIME_TYPES.contains(mimeType)) {
      throw new IllegalArgumentException("Texture mimeType must be one of " + MIME_TYPES + ", not " + mimeType);
    }
    this.bytes = bytes;
    this.mimeType = mimeType;
    this.hasAlpha = hasAlpha;
  }

  /** The encoded image, shared (see the class comment): do not modify. */
  public byte[] bytes() {
    return bytes;
  }

  /** {@code image/png} or {@code image/jpeg}. */
  public String mimeType() {
    return mimeType;
  }

  /** True if some pixel has alpha below 255. */
  public boolean hasAlpha() {
    return hasAlpha;
  }
}
