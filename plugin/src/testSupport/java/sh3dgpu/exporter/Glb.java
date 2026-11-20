// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.channels.FileChannel;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;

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

  /**
   * The JSON chunk of a {@code .glb} as a tree, read without its BIN chunk, for packages too big to hold whole (a
   * large home's {@code .glb} is hundreds of MB).
   *
   * @throws IllegalArgumentException if the file does not start with the glTF magic or is shorter than its JSON chunk
   */
  public static JsonNode readJsonChunk(Path file) throws IOException {
    try (FileChannel channel = FileChannel.open(file, StandardOpenOption.READ)) {
      ByteBuffer header = ByteBuffer.allocate(20).order(ByteOrder.LITTLE_ENDIAN);
      readFully(channel, header, file);
      if (header.getInt(0) != MAGIC_GLTF) {
        throw new IllegalArgumentException(file + " is not a .glb: no glTF magic");
      }
      ByteBuffer text = ByteBuffer.allocate(header.getInt(12));
      readFully(channel, text, file);
      return JSON.readTree(text.array());
    }
  }

  private static void readFully(FileChannel channel, ByteBuffer buffer, Path file) throws IOException {
    while (buffer.hasRemaining()) {
      if (channel.read(buffer) < 0) {
        throw new IllegalArgumentException(file + " is not a .glb: it ends inside its header or JSON chunk");
      }
    }
  }

  /**
   * The values of a {@code FLOAT} accessor ({@code VEC3}, {@code VEC2} or {@code SCALAR}), tightly packed as
   * {@link GlbWriter} writes them.
   *
   * @throws IllegalArgumentException if the accessor is not {@code FLOAT} or its view is interleaved
   */
  public float[] floats(int accessor) {
    JsonNode a = json.get("accessors").get(accessor);
    requireComponentType(a, 5126, accessor);
    int components = components(a.get("type").asText());
    float[] values = new float[a.get("count").asInt() * components];
    data(a, 4 * components, accessor).asFloatBuffer().get(values);
    return values;
  }

  /**
   * The values of an {@code UNSIGNED_INT} {@code SCALAR} accessor (an index accessor).
   *
   * @throws IllegalArgumentException if the accessor is not {@code UNSIGNED_INT} or its view is interleaved
   */
  public int[] ints(int accessor) {
    JsonNode a = json.get("accessors").get(accessor);
    requireComponentType(a, 5125, accessor);
    int[] values = new int[a.get("count").asInt()];
    data(a, 4, accessor).asIntBuffer().get(values);
    return values;
  }

  private ByteBuffer data(JsonNode a, int bytesPerElement, int accessor) {
    JsonNode view = json.get("bufferViews").get(a.get("bufferView").asInt());
    if (view.has("byteStride") && view.get("byteStride").asInt() != bytesPerElement) {
      throw new IllegalArgumentException("accessor " + accessor + " is interleaved");
    }
    int start = binStart + view.path("byteOffset").asInt(0) + a.path("byteOffset").asInt(0);
    return ByteBuffer.wrap(bytes, start, a.get("count").asInt() * bytesPerElement).slice()
        .order(ByteOrder.LITTLE_ENDIAN);
  }

  private static void requireComponentType(JsonNode a, int componentType, int accessor) {
    if (a.get("componentType").asInt() != componentType) {
      throw new IllegalArgumentException("accessor " + accessor + " has componentType "
          + a.get("componentType").asInt() + ", not " + componentType);
    }
  }

  private static int components(String type) {
    switch (type) {
      case "SCALAR":
        return 1;
      case "VEC2":
        return 2;
      case "VEC3":
        return 3;
      case "VEC4":
        return 4;
      default:
        throw new IllegalArgumentException("accessor type " + type);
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
