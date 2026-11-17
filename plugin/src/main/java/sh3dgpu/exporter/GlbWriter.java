// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import java.io.BufferedOutputStream;
import java.io.ByteArrayOutputStream;
import java.io.Closeable;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.io.OutputStreamWriter;
import java.io.StringWriter;
import java.io.UncheckedIOException;
import java.io.Writer;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.FloatBuffer;
import java.nio.IntBuffer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.DigestOutputStream;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeSet;

/**
 * Builds one glTF 2.0 binary ({@code .glb}) and streams it to disk.
 *
 * <p>Binary data (vertex arrays, indices, images) is appended to a temporary file the moment it is
 * added, so the writer never holds the scene's geometry in memory beyond the array the caller just
 * passed: a large home must export under SH3D's 2 GB heap. Only the JSON side (a few hundred bytes
 * per mesh, node and material) stays in memory. {@link #write} streams the header, the JSON chunk and
 * the BIN chunk (copied from the temporary file) to the target through a SHA-256 digest, then deletes
 * the temporary file, also when it fails. {@link #close} deletes it when {@code write} is never
 * reached, so use try-with-resources.
 *
 * <p>The first node added is the scene root ({@code SH3D_world}): {@code scene} is 0 and
 * {@code scenes} is {@code [{nodes: [0]}]}. Node, camera and mesh-primitive maps are kept by
 * reference and serialised by {@link #write}, so a caller may still change them until then (the root's
 * {@code children}, for one); material maps must not change after {@link #addMaterial}. The methods
 * that add data throw {@link UncheckedIOException} for I/O errors, so they can be called from a
 * {@code Consumer}.
 *
 * <p>Layout rules the glTF validator enforces and this class keeps: every bufferView starts on a 4-byte
 * boundary; vertex-attribute views carry {@code target} 34962, index views 34963, image views none;
 * {@code POSITION} accessors carry exact {@code min} and {@code max}; floats are {@code FLOAT} (5126),
 * indices {@code UNSIGNED_INT} (5125); all values are little-endian.
 */
public final class GlbWriter implements Closeable {
  private static final int GLB_MAGIC = 0x46546C67;   // "glTF"
  private static final int GLB_VERSION = 2;
  private static final int CHUNK_JSON = 0x4E4F534A;   // "JSON"
  private static final int CHUNK_BIN = 0x004E4942;    // "BIN\0"
  private static final int ARRAY_BUFFER = 34962;
  private static final int ELEMENT_ARRAY_BUFFER = 34963;
  private static final int NO_TARGET = 0;
  private static final int COMPONENT_FLOAT = 5126;
  private static final int COMPONENT_UNSIGNED_INT = 5125;
  private static final long MAX_GLB_LENGTH = 0xFFFFFFFFL;   // the header's length is an unsigned 32-bit value
  private static final int BUFFER_BYTES = 64 * 1024;
  private static final String LIGHTS_EXTENSION = "KHR_lights_punctual";
  private static final List<String> IMAGE_MIME_TYPES = Arrays.asList("image/png", "image/jpeg");

  private final Path binFile;
  private OutputStream bin;
  private long binLength;
  private boolean spent;

  // One reusable staging area for float and int arrays, so adding a mesh allocates nothing big.
  private final byte[] stage = new byte[BUFFER_BYTES];
  private final FloatBuffer stagedFloats = ByteBuffer.wrap(stage).order(ByteOrder.LITTLE_ENDIAN).asFloatBuffer();
  private final IntBuffer stagedInts = ByteBuffer.wrap(stage).order(ByteOrder.LITTLE_ENDIAN).asIntBuffer();

  private final List<Map<String, Object>> bufferViews = new ArrayList<Map<String, Object>>();
  private final List<Map<String, Object>> accessors = new ArrayList<Map<String, Object>>();
  private final List<Map<String, Object>> images = new ArrayList<Map<String, Object>>();
  private final List<Map<String, Object>> textures = new ArrayList<Map<String, Object>>();
  private final List<Map<String, Object>> materials = new ArrayList<Map<String, Object>>();
  private final Map<String, Integer> materialIndexByJson = new HashMap<String, Integer>();
  private final List<Map<String, Object>> meshes = new ArrayList<Map<String, Object>>();
  private final List<Map<String, Object>> nodes = new ArrayList<Map<String, Object>>();
  private final List<Map<String, Object>> cameras = new ArrayList<Map<String, Object>>();
  private final List<Map<String, Object>> lights = new ArrayList<Map<String, Object>>();

  /** Creates the temporary file for the binary data in {@code tempDir}, which must exist. */
  public GlbWriter(Path tempDir) throws IOException {
    binFile = Files.createTempFile(tempDir, "sunroom-glb-", ".bin");
    try {
      bin = new BufferedOutputStream(Files.newOutputStream(binFile), BUFFER_BYTES);
    } catch (IOException e) {
      release();
      throw e;
    } catch (RuntimeException e) {
      release();
      throw e;
    }
  }

  // ---- binary data ----

  /** Adds a {@code POSITION} accessor (VEC3, FLOAT) with exact {@code min} and {@code max}; {@code xyz} holds x, y, z per vertex. */
  public int positions(float[] xyz) {
    checkOpen();
    requireFloats(xyz, 3, "positions");
    float[] min = {Float.POSITIVE_INFINITY, Float.POSITIVE_INFINITY, Float.POSITIVE_INFINITY};
    float[] max = {Float.NEGATIVE_INFINITY, Float.NEGATIVE_INFINITY, Float.NEGATIVE_INFINITY};
    for (int i = 0; i < xyz.length; i++) {
      int axis = i % 3;
      min[axis] = Math.min(min[axis], xyz[i]);
      max[axis] = Math.max(max[axis], xyz[i]);
    }
    int view = addBufferView(xyz.length * 4L, ARRAY_BUFFER, floatPayload(xyz));
    Map<String, Object> accessor = accessor(view, COMPONENT_FLOAT, xyz.length / 3, "VEC3");
    // Doubles, not floats: the double widened from the float is exactly what a validator computes
    // from the data, while Float.toString's short form ("0.1") reads back as a different double.
    accessor.put("min", asDoubles(min));
    accessor.put("max", asDoubles(max));
    return addAccessor(accessor);
  }

  /** Adds a {@code NORMAL} accessor (VEC3, FLOAT); the caller guarantees unit length. */
  public int normals(float[] xyz) {
    checkOpen();
    requireFloats(xyz, 3, "normals");
    int view = addBufferView(xyz.length * 4L, ARRAY_BUFFER, floatPayload(xyz));
    return addAccessor(accessor(view, COMPONENT_FLOAT, xyz.length / 3, "VEC3"));
  }

  /** Adds a {@code TEXCOORD_0} accessor (VEC2, FLOAT); {@code uv} holds u, v per vertex, v running down (glTF). */
  public int uvs(float[] uv) {
    checkOpen();
    requireFloats(uv, 2, "uvs");
    int view = addBufferView(uv.length * 4L, ARRAY_BUFFER, floatPayload(uv));
    return addAccessor(accessor(view, COMPONENT_FLOAT, uv.length / 2, "VEC2"));
  }

  /** Adds an index accessor (SCALAR, UNSIGNED_INT) for {@code TRIANGLES}: three indices per triangle. */
  public int indices(final int[] triangles) {
    checkOpen();
    if (triangles.length == 0 || triangles.length % 3 != 0) {
      throw new IllegalArgumentException("indices: " + triangles.length + " values, expected a positive multiple of 3");
    }
    for (int index : triangles) {
      if (index < 0) {
        throw new IllegalArgumentException("indices: negative index " + index);
      }
    }
    int view = addBufferView(triangles.length * 4L, ELEMENT_ARRAY_BUFFER, new Payload() {
      @Override
      public void writeTo(OutputStream out) throws IOException {
        int capacity = stage.length / 4;
        for (int offset = 0; offset < triangles.length; offset += capacity) {
          int n = Math.min(capacity, triangles.length - offset);
          stagedInts.clear();
          stagedInts.put(triangles, offset, n);
          out.write(stage, 0, n * 4);
        }
      }
    });
    return addAccessor(accessor(view, COMPONENT_UNSIGNED_INT, triangles.length, "SCALAR"));
  }

  /** Embeds an encoded PNG or JPEG as an image (a bufferView without target) and returns its image index. */
  public int addImage(final byte[] encoded, String mimeType) {
    checkOpen();
    if (encoded.length == 0) {
      throw new IllegalArgumentException("image: no bytes");
    }
    if (!IMAGE_MIME_TYPES.contains(mimeType)) {
      throw new IllegalArgumentException("image: mimeType must be one of " + IMAGE_MIME_TYPES + ", not " + mimeType);
    }
    int view = addBufferView(encoded.length, NO_TARGET, new Payload() {
      @Override
      public void writeTo(OutputStream out) throws IOException {
        out.write(encoded);
      }
    });
    images.add(map("bufferView", view, "mimeType", mimeType));
    return images.size() - 1;
  }

  // ---- JSON-side objects ----

  /** Adds a texture that samples {@code image} with glTF's default sampler (repeat, auto filtering). */
  public int addTexture(int image) {
    checkOpen();
    if (image < 0 || image >= images.size()) {
      throw new IllegalArgumentException("texture: no image " + image + " (" + images.size() + " added)");
    }
    textures.add(map("source", image));
    return textures.size() - 1;
  }

  /**
   * Adds a material, or returns the index of an earlier one that writes the same JSON. The map is
   * kept by reference and must not change afterwards.
   */
  public int addMaterial(Map<String, Object> material) {
    checkOpen();
    String json = jsonText(material);   // also rejects NaN and unsupported values now, not at write()
    Integer existing = materialIndexByJson.get(json);
    if (existing != null) {
      return existing;
    }
    materials.add(material);
    materialIndexByJson.put(json, materials.size() - 1);
    return materials.size() - 1;
  }

  /** Adds a mesh made of the given primitive maps (each with {@code attributes}, {@code indices}, {@code material}). */
  public int addMesh(List<Map<String, Object>> primitives) {
    checkOpen();
    if (primitives.isEmpty()) {
      throw new IllegalArgumentException("mesh: no primitives");
    }
    meshes.add(map("primitives", new ArrayList<Map<String, Object>>(primitives)));
    return meshes.size() - 1;
  }

  /** Adds a node, kept by reference until {@link #write}. The first node added is the scene root. */
  public int addNode(Map<String, Object> node) {
    checkOpen();
    nodes.add(node);
    return nodes.size() - 1;
  }

  /** Adds a camera (a glTF camera map, for example {@code type: "perspective"}). */
  public int addCamera(Map<String, Object> camera) {
    checkOpen();
    cameras.add(camera);
    return cameras.size() - 1;
  }

  /**
   * Adds a {@code KHR_lights_punctual} point light (its map gets {@code type: "point"}; the map is
   * copied) and returns the light index a node points at with
   * {@code extensions.KHR_lights_punctual.light}.
   */
  public int addPointLight(Map<String, Object> light) {
    checkOpen();
    Object type = light.get("type");
    if (type != null && !"point".equals(type)) {
      throw new IllegalArgumentException("point light: type is " + type);
    }
    Map<String, Object> copy = new LinkedHashMap<String, Object>();
    copy.put("type", "point");
    copy.putAll(light);
    lights.add(copy);
    return lights.size() - 1;
  }

  // ---- output ----

  /**
   * Streams the {@code .glb} to {@code glbFile} (the folder must exist), deletes the temporary file
   * (also when this fails) and returns the file's SHA-256 as lowercase hex. The writer is spent
   * afterwards. A failed write removes the partly written target.
   */
  public String write(Path glbFile) throws IOException {
    checkOpen();
    boolean started = false;
    boolean ok = false;
    try {
      if (nodes.isEmpty()) {
        throw new IllegalStateException("A .glb needs at least its root node");
      }
      bin.close();   // flushes the BIN data to the temporary file
      bin = null;
      byte[] json = jsonChunk();
      long binPadded = paddedTo4(binLength);
      long total = 12 + 8 + json.length + (binLength > 0 ? 8 + binPadded : 0);
      if (total > MAX_GLB_LENGTH) {
        throw new IllegalStateException("The scene needs " + total + " bytes, more than a .glb can hold (4 GB)");
      }
      started = true;
      String hash = stream(glbFile, json, binPadded, (int) total);
      ok = true;
      return hash;
    } finally {
      release();
      if (started && !ok) {
        try {
          Files.deleteIfExists(glbFile);
        } catch (IOException ignored) {
          // The original failure is the one to report.
        }
      }
    }
  }

  /** Deletes the temporary file if {@link #write} has not already. Safe to call more than once. */
  @Override
  public void close() {
    release();
  }

  // ---- internals ----

  private interface Payload {
    void writeTo(OutputStream out) throws IOException;
  }

  private void checkOpen() {
    if (spent) {
      throw new IllegalStateException("This GlbWriter is spent: write() or close() was already called");
    }
  }

  /** Closes and deletes the temporary file; never throws, so it cannot mask a failure in flight. */
  private void release() {
    spent = true;
    if (bin != null) {
      try {
        bin.close();
      } catch (IOException ignored) {
        // Only being closed to delete the file.
      }
      bin = null;
    }
    try {
      Files.deleteIfExists(binFile);
    } catch (IOException e) {
      binFile.toFile().deleteOnExit();   // last resort: not leaked beyond the JVM's life
    }
  }

  private static void requireFloats(float[] data, int components, String what) {
    if (data.length == 0 || data.length % components != 0) {
      throw new IllegalArgumentException(what + ": " + data.length + " values, expected a positive multiple of " + components);
    }
    for (int i = 0; i < data.length; i++) {
      if (Float.isNaN(data[i]) || Float.isInfinite(data[i])) {
        throw new IllegalArgumentException(what + ": value " + data[i] + " at " + i + " is not finite");
      }
    }
  }

  private Payload floatPayload(final float[] data) {
    return new Payload() {
      @Override
      public void writeTo(OutputStream out) throws IOException {
        int capacity = stage.length / 4;
        for (int offset = 0; offset < data.length; offset += capacity) {
          int n = Math.min(capacity, data.length - offset);
          stagedFloats.clear();
          stagedFloats.put(data, offset, n);
          out.write(stage, 0, n * 4);
        }
      }
    };
  }

  /** Appends one bufferView, starting on a 4-byte boundary, to the temporary file and returns its index. */
  private int addBufferView(long byteLength, int target, Payload payload) {
    long offset;
    try {
      long aligned = paddedTo4(binLength);
      for (long i = binLength; i < aligned; i++) {
        bin.write(0);
      }
      binLength = aligned;
      offset = binLength;
      payload.writeTo(bin);
      binLength += byteLength;
    } catch (IOException e) {
      throw new UncheckedIOException("Cannot write binary data to " + binFile, e);
    }
    Map<String, Object> view = map("buffer", 0, "byteOffset", offset, "byteLength", byteLength);
    if (target != NO_TARGET) {
      view.put("target", target);
    }
    bufferViews.add(view);
    return bufferViews.size() - 1;
  }

  private static Map<String, Object> accessor(int bufferView, int componentType, int count, String type) {
    return map("bufferView", bufferView, "componentType", componentType, "count", count, "type", type);
  }

  private int addAccessor(Map<String, Object> accessor) {
    accessors.add(accessor);
    return accessors.size() - 1;
  }

  private static List<Double> asDoubles(float[] values) {
    List<Double> result = new ArrayList<Double>(values.length);
    for (float value : values) {
      result.add((double) value);
    }
    return result;
  }

  private static long paddedTo4(long length) {
    return (length + 3) & ~3L;
  }

  private static Map<String, Object> map(Object... keyValues) {
    Map<String, Object> result = new LinkedHashMap<String, Object>();
    for (int i = 0; i < keyValues.length; i += 2) {
      result.put((String) keyValues[i], keyValues[i + 1]);
    }
    return result;
  }

  private static String jsonText(Object tree) {
    StringWriter text = new StringWriter();
    try {
      JsonWriter.write(tree, text);
    } catch (IOException e) {
      throw new UncheckedIOException(e);   // a StringWriter does not fail
    }
    return text.toString();
  }

  /** The extensions named in the {@code extensions} of the materials and nodes added, plus the lights one. */
  private Set<String> extensionsUsed() {
    Set<String> used = new TreeSet<String>();
    List<Map<String, Object>> carriers = new ArrayList<Map<String, Object>>(materials);
    carriers.addAll(nodes);
    for (Map<String, Object> carrier : carriers) {
      Object extensions = carrier.get("extensions");
      if (extensions instanceof Map) {
        for (Object name : ((Map<?, ?>) extensions).keySet()) {
          used.add(String.valueOf(name));
        }
      }
    }
    if (!lights.isEmpty()) {
      used.add(LIGHTS_EXTENSION);
    }
    return used;
  }

  private static void putIfAny(Map<String, Object> root, String name, List<Map<String, Object>> items) {
    if (!items.isEmpty()) {
      root.put(name, items);   // glTF forbids empty arrays
    }
  }

  /** The JSON chunk's data: the glTF document in UTF-8, padded with spaces to a multiple of 4. */
  private byte[] jsonChunk() throws IOException {
    Map<String, Object> root = new LinkedHashMap<String, Object>();
    root.put("asset", map("version", "2.0", "generator", "Sunroom"));
    Set<String> used = extensionsUsed();
    if (!used.isEmpty()) {
      root.put("extensionsUsed", new ArrayList<String>(used));
    }
    root.put("scene", 0);
    root.put("scenes", Collections.singletonList(map("nodes", Collections.singletonList(0))));
    putIfAny(root, "nodes", nodes);
    putIfAny(root, "meshes", meshes);
    putIfAny(root, "materials", materials);
    putIfAny(root, "textures", textures);
    putIfAny(root, "images", images);
    putIfAny(root, "cameras", cameras);
    putIfAny(root, "accessors", accessors);
    putIfAny(root, "bufferViews", bufferViews);
    if (binLength > 0) {
      root.put("buffers", Collections.singletonList(map("byteLength", binLength)));
    }
    if (!lights.isEmpty()) {
      root.put("extensions", map(LIGHTS_EXTENSION, map("lights", lights)));
    }
    ByteArrayOutputStream bytes = new ByteArrayOutputStream();
    Writer writer = new OutputStreamWriter(bytes, StandardCharsets.UTF_8);
    JsonWriter.write(root, writer);
    writer.flush();
    while (bytes.size() % 4 != 0) {
      bytes.write(0x20);
    }
    return bytes.toByteArray();
  }

  private String stream(Path glbFile, byte[] json, long binPadded, int total) throws IOException {
    MessageDigest digest;
    try {
      digest = MessageDigest.getInstance("SHA-256");
    } catch (NoSuchAlgorithmException e) {
      throw new IllegalStateException("Every Java runtime has SHA-256", e);
    }
    try (OutputStream out = new DigestOutputStream(
        new BufferedOutputStream(Files.newOutputStream(glbFile), BUFFER_BYTES), digest)) {
      ByteBuffer header = ByteBuffer.allocate(20).order(ByteOrder.LITTLE_ENDIAN);
      header.putInt(GLB_MAGIC).putInt(GLB_VERSION).putInt(total).putInt(json.length).putInt(CHUNK_JSON);
      out.write(header.array());
      out.write(json);
      if (binLength > 0) {
        ByteBuffer binHeader = ByteBuffer.allocate(8).order(ByteOrder.LITTLE_ENDIAN);
        binHeader.putInt((int) binPadded).putInt(CHUNK_BIN);
        out.write(binHeader.array());
        long copied = 0;
        try (InputStream in = Files.newInputStream(binFile)) {
          int read;
          while ((read = in.read(stage)) > 0) {
            out.write(stage, 0, read);
            copied += read;
          }
        }
        if (copied != binLength) {
          throw new IOException("The temporary file " + binFile + " holds " + copied + " bytes, expected " + binLength);
        }
        for (long pad = binPadded - binLength; pad > 0; pad--) {
          out.write(0);
        }
      }
    }
    return hex(digest.digest());
  }

  private static String hex(byte[] bytes) {
    char[] digits = "0123456789abcdef".toCharArray();
    char[] text = new char[bytes.length * 2];
    for (int i = 0; i < bytes.length; i++) {
      text[2 * i] = digits[(bytes[i] >> 4) & 0xF];
      text[2 * i + 1] = digits[bytes[i] & 0xF];
    }
    return new String(text);
  }
}
