// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.file.Files;
import java.nio.file.Path;

/**
 * A {@code .glb} taken apart for tests: the header, the JSON chunk as a tree and where the BIN chunk lies. The parser
 * is deliberately independent of {@link GlbWriter}. Shared by the WSL tests and the Windows tests (source set
 * {@code testSupport}).
 */
public final class Glb {
  public static final int MAGIC_GLTF = 0x46546C67;
  public static final int CHUNK_JSON = 0x4E4F534A;
  public static final int CHUNK_BIN = 0x004E4942;

  private static final ObjectMapper JSON = new ObjectMapper();

  public final byte[] bytes;
  public final int version;
  public final long declaredLength;
  public final int jsonType;
  public final int jsonLength;
  public final int binType;
  public final int binLength;
  public final int binStart;
  public final JsonNode json;

  /** @throws IllegalArgumentException if the file does not start with the glTF magic */
  public Glb(Path file) throws IOException {
    bytes = Files.readAllBytes(file);
    ByteBuffer in = ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN);
    if (bytes.length < 20 || in.getInt(0) != MAGIC_GLTF) {
      throw new IllegalArgumentException(file + " is not a .glb: no glTF magic");
    }
    version = in.getInt(4);
    declaredLength = in.getInt(8) & 0xFFFFFFFFL;
    jsonLength = in.getInt(12);
    jsonType = in.getInt(16);
    json = JSON.readTree(bytes, 20, jsonLength);
    int binHeader = 20 + jsonLength;
    if (binHeader < bytes.length) {
      binLength = in.getInt(binHeader);
      binType = in.getInt(binHeader + 4);
      binStart = binHeader + 8;
    } else {
      binLength = 0;
      binType = 0;
      binStart = binHeader;
    }
  }

  /** Index of the last JSON byte that is not a space, plus one (the end of the JSON text itself). */
  public int jsonTextEnd() {
    int end = 20 + jsonLength;
    while (bytes[end - 1] == 0x20) {
      end--;
    }
    return end;
  }
}
