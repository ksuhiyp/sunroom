// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import java.awt.image.BufferedImage;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.stream.Stream;
import javax.imageio.ImageIO;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class GlbWriterTest {
  private static final ObjectMapper JSON = new ObjectMapper();

  private static final int MAGIC_GLTF = 0x46546C67;
  private static final int CHUNK_JSON = 0x4E4F534A;
  private static final int CHUNK_BIN = 0x004E4942;

  // The triangle lies in the XY plane of the contract frame C (Z up), counter-clockwise seen from +Z.
  // 0.1 and friends are not exact floats, so the min/max assertions mean something.
  private static final float[] TRIANGLE_POSITIONS = {-1.5f, 0.1f, 0f, 2.25f, -0.7f, 0f, 0.3f, 1.9f, 0f};
  private static final float[] TRIANGLE_NORMALS = {0f, 0f, 1f, 0f, 0f, 1f, 0f, 0f, 1f};
  private static final float[] TRIANGLE_UVS = {0f, 0f, 1f, 0f, 0.5f, 1f};
  private static final int[] TRIANGLE_INDICES = {0, 1, 2};

  @TempDir
  Path tempDir;

  // ---- helpers ----

  private static Map<String, Object> map(Object... keyValues) {
    Map<String, Object> result = new LinkedHashMap<String, Object>();
    for (int i = 0; i < keyValues.length; i += 2) {
      result.put((String) keyValues[i], keyValues[i + 1]);
    }
    return result;
  }

  private static byte[] png() throws IOException {
    BufferedImage image = new BufferedImage(2, 2, BufferedImage.TYPE_INT_RGB);
    image.setRGB(0, 0, 0xFF0000);
    image.setRGB(1, 0, 0x00FF00);
    image.setRGB(0, 1, 0x0000FF);
    image.setRGB(1, 1, 0xFFFFFF);
    ByteArrayOutputStream out = new ByteArrayOutputStream();
    assertTrue(ImageIO.write(image, "png", out), "no PNG writer");
    return out.toByteArray();
  }

  private static String sha256(Path file) throws IOException, NoSuchAlgorithmException {
    StringBuilder hex = new StringBuilder();
    for (byte b : MessageDigest.getInstance("SHA-256").digest(Files.readAllBytes(file))) {
      hex.append(String.format("%02x", b));
    }
    return hex.toString();
  }

  private static long fileCount(Path dir) throws IOException {
    try (Stream<Path> files = Files.list(dir)) {
      return files.count();
    }
  }

  /** A .glb taken apart; the parser is deliberately independent of GlbWriter. */
  private static final class Glb {
    final byte[] bytes;
    final int version;
    final long declaredLength;
    final int jsonType;
    final int jsonLength;
    final int binType;
    final int binLength;
    final int binStart;
    final JsonNode json;

    Glb(Path file) throws IOException {
      bytes = Files.readAllBytes(file);
      ByteBuffer in = ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN);
      assertEquals(MAGIC_GLTF, in.getInt(0), "magic");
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
    int jsonTextEnd() {
      int end = 20 + jsonLength;
      while (bytes[end - 1] == 0x20) {
        end--;
      }
      return end;
    }
  }

  private static void assertWellFormed(Glb glb, boolean hasBin) {
    assertEquals(2, glb.version);
    assertEquals(glb.bytes.length, glb.declaredLength, "total length in the header");
    assertEquals(CHUNK_JSON, glb.jsonType);
    assertEquals(0, glb.jsonLength % 4, "JSON chunk length");
    for (int i = glb.jsonTextEnd(); i < 20 + glb.jsonLength; i++) {
      assertEquals(0x20, glb.bytes[i], "JSON padding byte " + i);
    }
    if (hasBin) {
      assertEquals(CHUNK_BIN, glb.binType);
      assertEquals(0, glb.binLength % 4, "BIN chunk length");
      assertEquals(glb.bytes.length, glb.binStart + glb.binLength, "BIN chunk ends the file");
      long bufferLength = glb.json.get("buffers").get(0).get("byteLength").asLong();
      assertTrue(glb.binLength - bufferLength >= 0 && glb.binLength - bufferLength <= 3,
          "BIN chunk is at most 3 bytes longer than buffers[0].byteLength");
      for (long i = bufferLength; i < glb.binLength; i++) {
        assertEquals(0x00, glb.bytes[(int) (glb.binStart + i)], "BIN padding byte " + i);
      }
    } else {
      assertEquals(glb.bytes.length, 20 + glb.jsonLength, "no BIN chunk, so the JSON chunk ends the file");
    }
  }

  /** What buildTriangle returns: the indices a test wants to look at. */
  private static final class Triangle {
    int positions;
    int material;
    int materialAgain;
    int mesh;
  }

  /** One textured triangle, a camera and a point light under the SH3D_world root. */
  private static Triangle buildTriangle(GlbWriter glb) throws IOException {
    Triangle t = new Triangle();
    List<Object> rootChildren = new ArrayList<Object>();
    Map<String, Object> root = map("name", "SH3D_world", "rotation", AxisConvention.ROOT_ROTATION,
        "children", rootChildren);
    assertEquals(0, glb.addNode(root), "the first node is the scene root");

    int image = glb.addImage(png(), "image/png");
    int texture = glb.addTexture(image);
    Map<String, Object> material = map("name", "textured",
        "pbrMetallicRoughness", map("baseColorTexture", map("index", texture),
            "metallicFactor", 0, "roughnessFactor", 1));
    t.material = glb.addMaterial(material);
    t.materialAgain = glb.addMaterial(map("name", "textured",
        "pbrMetallicRoughness", map("baseColorTexture", map("index", texture),
            "metallicFactor", 0, "roughnessFactor", 1)));

    t.positions = glb.positions(TRIANGLE_POSITIONS);
    int normals = glb.normals(TRIANGLE_NORMALS);
    int uvs = glb.uvs(TRIANGLE_UVS);
    int indices = glb.indices(TRIANGLE_INDICES);
    t.mesh = glb.addMesh(Arrays.asList(map(
        "attributes", map("POSITION", t.positions, "NORMAL", normals, "TEXCOORD_0", uvs),
        "indices", indices, "material", t.material)));

    int camera = glb.addCamera(map("type", "perspective",
        "perspective", map("yfov", 0.8, "aspectRatio", 1.3333334, "znear", 0.01)));
    // Looks along +Y of C from (0, -5, 1): rotation +90 degrees about X (right, up, -forward as columns).
    rootChildren.add(glb.addNode(map("name", "camera", "camera", camera,
        "translation", Arrays.asList(0.0, -5.0, 1.0),
        "rotation", Arrays.asList(0.70710678, 0.0, 0.0, 0.70710678))));
    rootChildren.add(glb.addNode(map("name", "triangle", "mesh", t.mesh,
        "extras", map("sh3d", map("id", "triangle")))));
    int light = glb.addPointLight(map("color", Arrays.asList(1.0, 0.95, 0.85), "intensity", 120.0));
    rootChildren.add(glb.addNode(map("name", "lamp", "translation", Arrays.asList(0.0, 0.0, 2.0),
        "extensions", map("KHR_lights_punctual", map("light", light)))));
    return t;
  }

  /** The package the validator tool checks: scene.glb plus the schema example with its gltf block filled in. */
  private static String writeTrianglePackage(Path packageDir) throws Exception {
    Files.createDirectories(packageDir);
    String hash;
    try (GlbWriter glb = new GlbWriter(packageDir)) {
      buildTriangle(glb);
      hash = glb.write(packageDir.resolve("scene.glb"));
    }
    File example = new File(System.getProperty("sunroom.repoRoot"), "schema/examples/example-home.sh3d_render.json");
    ObjectNode render = (ObjectNode) JSON.readTree(example);
    render.remove("$schema");   // points at ../sh3d_render.schema.json, which is not next to the package
    ObjectNode gltf = JSON.createObjectNode();
    gltf.put("uri", "scene.glb");
    gltf.put("sha256", hash);
    gltf.put("rootNode", 0);
    render.set("gltf", gltf);
    JSON.writerWithDefaultPrettyPrinter().writeValue(packageDir.resolve("scene.sh3d_render.json").toFile(), render);
    return hash;
  }

  // ---- tests ----

  @Test
  @Tag("AC-10-1")
  void AC_10_1_trianglePackageIsAWellFormedGlbWithItsJson() throws Exception {
    Path packageDir = new File(System.getProperty("sunroom.testPackages"), "triangle").toPath();
    String hash = writeTrianglePackage(packageDir);
    Path glbFile = packageDir.resolve("scene.glb");

    Glb glb = new Glb(glbFile);
    assertWellFormed(glb, true);
    assertEquals(sha256(glbFile), hash, "returned hash is the SHA-256 of the file bytes");
    assertTrue(hash.matches("[0-9a-f]{64}"), hash);

    JsonNode json = glb.json;
    assertEquals("2.0", json.get("asset").get("version").textValue());
    assertEquals("Sunroom", json.get("asset").get("generator").textValue());
    assertEquals(0, json.get("scene").intValue());
    assertEquals("[{\"nodes\":[0]}]", json.get("scenes").toString());
    assertEquals("SH3D_world", json.get("nodes").get(0).get("name").textValue());
    assertEquals("[1,2,3]", json.get("nodes").get(0).get("children").toString());
    assertEquals(1, json.get("materials").size(), "identical materials are deduplicated");
    assertEquals(1, json.get("images").size());
    assertEquals("image/png", json.get("images").get(0).get("mimeType").textValue());
    assertEquals(1, json.get("cameras").size());
    assertEquals("[\"KHR_lights_punctual\"]", json.get("extensionsUsed").toString());
    assertFalse(json.has("extensionsRequired"));

    JsonNode written = JSON.readTree(packageDir.resolve("scene.sh3d_render.json").toFile());
    assertEquals("scene.glb", written.get("gltf").get("uri").textValue());
    assertEquals(hash, written.get("gltf").get("sha256").textValue());
  }

  @Test
  @Tag("AC-10-1")
  void AC_10_1_positionAccessorHasExactMinAndMax() throws Exception {
    Path glbFile = tempDir.resolve("t.glb");
    Triangle triangle;
    try (GlbWriter writer = new GlbWriter(tempDir)) {
      triangle = buildTriangle(writer);
      writer.write(glbFile);
    }
    JsonNode accessor = new Glb(glbFile).json.get("accessors").get(triangle.positions);
    assertEquals(5126, accessor.get("componentType").intValue());
    assertEquals("VEC3", accessor.get("type").textValue());
    assertEquals(3, accessor.get("count").intValue());
    float[] min = {Float.POSITIVE_INFINITY, Float.POSITIVE_INFINITY, Float.POSITIVE_INFINITY};
    float[] max = {Float.NEGATIVE_INFINITY, Float.NEGATIVE_INFINITY, Float.NEGATIVE_INFINITY};
    for (int i = 0; i < TRIANGLE_POSITIONS.length; i++) {
      min[i % 3] = Math.min(min[i % 3], TRIANGLE_POSITIONS[i]);
      max[i % 3] = Math.max(max[i % 3], TRIANGLE_POSITIONS[i]);
    }
    for (int axis = 0; axis < 3; axis++) {
      // Exact: the double the validator reads back from the file is the float it computes from the data.
      assertEquals((double) min[axis], accessor.get("min").get(axis).doubleValue(), 0.0, "min " + axis);
      assertEquals((double) max[axis], accessor.get("max").get(axis).doubleValue(), 0.0, "max " + axis);
    }
  }

  @Test
  @Tag("AC-10-1")
  void AC_10_1_binaryDataRoundTripsAndBufferViewsAreAlignedAndTargeted() throws Exception {
    Path glbFile = tempDir.resolve("t.glb");
    try (GlbWriter writer = new GlbWriter(tempDir)) {
      buildTriangle(writer);
      writer.write(glbFile);
    }
    Glb glb = new Glb(glbFile);
    JsonNode views = glb.json.get("bufferViews");
    JsonNode accessors = glb.json.get("accessors");
    assertEquals(5, views.size(), "image, positions, normals, uvs, indices");
    for (JsonNode view : views) {
      assertEquals(0, view.get("buffer").intValue());
      assertEquals(0, view.get("byteOffset").longValue() % 4, "bufferView offset aligned");
    }
    // Order of calls in buildTriangle: image, positions, normals, uvs, indices.
    assertFalse(views.get(0).has("target"), "image bufferViews take no target");
    assertEquals(34962, views.get(1).get("target").intValue());
    assertEquals(34962, views.get(2).get("target").intValue());
    assertEquals(34962, views.get(3).get("target").intValue());
    assertEquals(34963, views.get(4).get("target").intValue());
    assertEquals(5126, accessors.get(1).get("componentType").intValue());
    assertEquals("VEC3", accessors.get(1).get("type").textValue());
    assertEquals("VEC2", accessors.get(2).get("type").textValue());
    assertEquals(5125, accessors.get(3).get("componentType").intValue());
    assertEquals("SCALAR", accessors.get(3).get("type").textValue());
    assertFalse(accessors.get(1).has("byteOffset"), "accessors start at their bufferView");

    ByteBuffer bin = ByteBuffer.wrap(glb.bytes, glb.binStart, glb.binLength).slice().order(ByteOrder.LITTLE_ENDIAN);
    assertArrayEquals(png(), Arrays.copyOfRange(glb.bytes, glb.binStart + views.get(0).get("byteOffset").intValue(),
        glb.binStart + views.get(0).get("byteOffset").intValue() + views.get(0).get("byteLength").intValue()));
    assertEquals(TRIANGLE_POSITIONS.length * 4, views.get(1).get("byteLength").intValue());
    for (int i = 0; i < TRIANGLE_POSITIONS.length; i++) {
      assertEquals(TRIANGLE_POSITIONS[i], bin.getFloat(views.get(1).get("byteOffset").intValue() + 4 * i), 0f);
    }
    for (int i = 0; i < TRIANGLE_NORMALS.length; i++) {
      assertEquals(TRIANGLE_NORMALS[i], bin.getFloat(views.get(2).get("byteOffset").intValue() + 4 * i), 0f);
    }
    for (int i = 0; i < TRIANGLE_UVS.length; i++) {
      assertEquals(TRIANGLE_UVS[i], bin.getFloat(views.get(3).get("byteOffset").intValue() + 4 * i), 0f);
    }
    for (int i = 0; i < TRIANGLE_INDICES.length; i++) {
      assertEquals(TRIANGLE_INDICES[i], bin.getInt(views.get(4).get("byteOffset").intValue() + 4 * i));
    }
  }

  @Test
  @Tag("AC-10-1")
  void AC_10_1_bothChunksArePaddedToFourBytesWithTheRightFill() throws Exception {
    // The image length (1..4 bytes) walks the BIN padding through 3, 2, 1, 0 bytes; the node name length
    // (0..3 characters) walks the JSON padding through every residue.
    boolean binPadded = false;
    boolean jsonPadded = false;
    for (int i = 0; i < 4; i++) {
      Path glbFile = tempDir.resolve("pad" + i + ".glb");
      try (GlbWriter writer = new GlbWriter(tempDir)) {
        writer.addNode(map("name", "xxx".substring(0, i)));
        writer.addImage(new byte[1 + i], "image/jpeg");
        writer.write(glbFile);
      }
      Glb glb = new Glb(glbFile);
      assertWellFormed(glb, true);
      binPadded |= glb.binLength > glb.json.get("buffers").get(0).get("byteLength").intValue();
      jsonPadded |= glb.jsonTextEnd() < 20 + glb.jsonLength;
    }
    assertTrue(binPadded, "no case exercised BIN padding");
    assertTrue(jsonPadded, "no case exercised JSON padding");
  }

  @Test
  @Tag("AC-10-1")
  void AC_10_1_identicalMaterialsShareOneIndexAndDifferentOnesDoNot() throws Exception {
    Triangle t;
    try (GlbWriter writer = new GlbWriter(tempDir)) {
      t = buildTriangle(writer);
      assertEquals(t.material, t.materialAgain);
      int red = writer.addMaterial(map("pbrMetallicRoughness", map("baseColorFactor", Arrays.asList(1.0, 0.0, 0.0, 1.0))));
      int redAgain = writer.addMaterial(map("pbrMetallicRoughness", map("baseColorFactor", Arrays.asList(1.0, 0.0, 0.0, 1.0))));
      int doubleSidedRed = writer.addMaterial(map("pbrMetallicRoughness",
          map("baseColorFactor", Arrays.asList(1.0, 0.0, 0.0, 1.0)), "doubleSided", true));
      assertEquals(red, redAgain);
      assertNotEquals(red, doubleSidedRed, "a doubleSided variant is a different material");
      assertNotEquals(t.material, red);
      // Floats and doubles that print the same are the same material.
      int floatRed = writer.addMaterial(map("pbrMetallicRoughness", map("baseColorFactor", Arrays.asList(1f, 0f, 0f, 1f))));
      assertEquals(red, floatRed);
    }
  }

  @Test
  @Tag("AC-10-1")
  void AC_10_1_extensionsUsedIsBuiltFromMaterialsNodesAndLights() throws Exception {
    Path none = tempDir.resolve("none.glb");
    try (GlbWriter writer = new GlbWriter(tempDir)) {
      writer.addNode(map("name", "SH3D_world"));
      writer.addMaterial(map("name", "plain"));
      writer.write(none);
    }
    JsonNode plain = new Glb(none).json;
    assertFalse(plain.has("extensionsUsed"), "no extensions, no extensionsUsed");
    assertFalse(plain.has("extensionsRequired"));
    assertFalse(plain.has("extensions"));

    Path some = tempDir.resolve("some.glb");
    try (GlbWriter writer = new GlbWriter(tempDir)) {
      writer.addNode(map("name", "SH3D_world"));
      writer.addMaterial(map("name", "glass", "extensions", map("KHR_materials_transmission", map("transmissionFactor", 1),
          "KHR_materials_ior", map("ior", 1.5))));
      writer.addMaterial(map("name", "emitter", "extensions", map("KHR_materials_transmission", map("transmissionFactor", 1))));
      writer.addNode(map("name", "n", "extensions", map("KHR_lights_punctual", map("light", 0))));
      writer.addPointLight(map("intensity", 1));
      writer.write(some);
    }
    JsonNode json = new Glb(some).json;
    assertEquals("[\"KHR_lights_punctual\",\"KHR_materials_ior\",\"KHR_materials_transmission\"]",
        json.get("extensionsUsed").toString());
    assertFalse(json.has("extensionsRequired"));
  }

  @Test
  @Tag("AC-10-1")
  void AC_10_1_pointLightsLiveUnderTheRootExtension() throws Exception {
    Path glbFile = tempDir.resolve("light.glb");
    try (GlbWriter writer = new GlbWriter(tempDir)) {
      writer.addNode(map("name", "SH3D_world"));
      assertEquals(0, writer.addPointLight(map("color", Arrays.asList(1, 1, 1), "intensity", 3)));
      assertEquals(1, writer.addPointLight(map("color", Arrays.asList(1, 0, 0), "intensity", 4)));
      writer.write(glbFile);
    }
    JsonNode lights = new Glb(glbFile).json.get("extensions").get("KHR_lights_punctual").get("lights");
    assertEquals(2, lights.size());
    assertEquals("point", lights.get(0).get("type").textValue());
    assertEquals("point", lights.get(1).get("type").textValue());
    assertEquals(4, lights.get(1).get("intensity").intValue());
    try (GlbWriter writer = new GlbWriter(tempDir)) {
      assertThrows(IllegalArgumentException.class, () -> writer.addPointLight(map("type", "spot")));
    }
  }

  @Test
  @Tag("AC-10-1")
  void AC_10_1_nodeMapsAreSerialisedWhenWrittenSoTheRootCanGetChildrenLast() throws Exception {
    Path glbFile = tempDir.resolve("late.glb");
    try (GlbWriter writer = new GlbWriter(tempDir)) {
      Map<String, Object> root = map("name", "SH3D_world");
      assertEquals(0, writer.addNode(root));
      int child = writer.addNode(map("name", "child"));
      root.put("children", Arrays.asList(child));
      writer.write(glbFile);
    }
    JsonNode json = new Glb(glbFile).json;
    assertEquals("[1]", json.get("nodes").get(0).get("children").toString());
    assertEquals("[{\"nodes\":[0]}]", json.get("scenes").toString());
    assertEquals(0, json.get("scene").intValue());
  }

  @Test
  void aWriterWithoutBinaryDataWritesNoBinChunk() throws Exception {
    Path glbFile = tempDir.resolve("nobin.glb");
    try (GlbWriter writer = new GlbWriter(tempDir)) {
      writer.addNode(map("name", "SH3D_world"));
      writer.write(glbFile);
    }
    Glb glb = new Glb(glbFile);
    assertWellFormed(glb, false);
    assertFalse(glb.json.has("buffers"));
    assertFalse(glb.json.has("bufferViews"));
  }

  @Test
  @Tag("AC-10-1")
  void AC_10_1_stringsAreWrittenAsUtf8() throws Exception {
    Path glbFile = tempDir.resolve("utf8.glb");
    try (GlbWriter writer = new GlbWriter(tempDir)) {
      writer.addNode(map("name", "Maison d'été Ω"));
      writer.write(glbFile);
    }
    Glb glb = new Glb(glbFile);
    assertWellFormed(glb, false);
    assertEquals("Maison d'été Ω", glb.json.get("nodes").get(0).get("name").textValue());
    assertTrue(new String(glb.bytes, java.nio.charset.StandardCharsets.UTF_8).contains("Maison d'été Ω"));
  }

  // ---- streaming and cleanup (Review Focus 4) ----

  @Test
  void binaryDataReachesTheTempFileAsItIsAdded() throws Exception {
    float[] big = new float[1_000_000 * 3];   // 12 MB, far above any write buffer
    for (int i = 0; i < big.length; i++) {
      big[i] = (i % 1000) * 0.5f;
    }
    try (GlbWriter writer = new GlbWriter(tempDir)) {
      writer.positions(big);
      assertEquals(1, fileCount(tempDir), "one temp file");
      Path temp;
      try (Stream<Path> files = Files.list(tempDir)) {
        temp = files.iterator().next();
      }
      assertTrue(Files.size(temp) >= big.length * 4L - 1_000_000, "the data is on disk, not in a buffer: " + Files.size(temp));
    }
  }

  @Test
  @Tag("AC-10-1")
  void AC_10_1_noTempFileSurvivesWrite() throws Exception {
    Path out = tempDir.resolve("out");
    Files.createDirectory(out);
    Path scratch = tempDir.resolve("scratch");
    Files.createDirectory(scratch);
    try (GlbWriter writer = new GlbWriter(scratch)) {
      buildTriangle(writer);
      assertEquals(1, fileCount(scratch));
      writer.write(out.resolve("scene.glb"));
      assertEquals(0, fileCount(scratch), "temp file deleted by write()");
    }
    assertEquals(0, fileCount(scratch));
    assertEquals(1, fileCount(out), "only the .glb");
  }

  @Test
  @Tag("AC-10-1")
  void AC_10_1_noTempFileSurvivesAFailedWrite() throws Exception {
    Path scratch = tempDir.resolve("scratch");
    Files.createDirectory(scratch);
    GlbWriter writer = new GlbWriter(scratch);
    buildTriangle(writer);
    assertThrows(IOException.class, () -> writer.write(tempDir.resolve("missing-folder").resolve("scene.glb")));
    assertEquals(0, fileCount(scratch), "temp file deleted after a failed write()");
    writer.close();   // closing again is harmless
  }

  @Test
  @Tag("AC-10-1")
  void AC_10_1_closeWithoutWriteDeletesTheTempFile() throws Exception {
    Path scratch = tempDir.resolve("scratch");
    Files.createDirectory(scratch);
    GlbWriter writer = new GlbWriter(scratch);
    writer.positions(TRIANGLE_POSITIONS);
    assertEquals(1, fileCount(scratch));
    writer.close();
    assertEquals(0, fileCount(scratch));
    writer.close();
  }

  @Test
  void aWriterIsSpentAfterWriteOrClose() throws Exception {
    GlbWriter writer = new GlbWriter(tempDir);
    writer.addNode(map("name", "SH3D_world"));
    writer.write(tempDir.resolve("a.glb"));
    assertThrows(IllegalStateException.class, () -> writer.positions(TRIANGLE_POSITIONS));
    assertThrows(IllegalStateException.class, () -> writer.addNode(map()));
    assertThrows(IllegalStateException.class, () -> writer.write(tempDir.resolve("b.glb")));
  }

  // ---- input checks ----

  @Test
  void badArraysAndArgumentsAreRejected() throws Exception {
    try (GlbWriter writer = new GlbWriter(tempDir)) {
      assertThrows(IllegalArgumentException.class, () -> writer.positions(new float[0]));
      assertThrows(IllegalArgumentException.class, () -> writer.positions(new float[] {1f, 2f}));
      assertThrows(IllegalArgumentException.class, () -> writer.positions(new float[] {1f, Float.NaN, 3f}));
      assertThrows(IllegalArgumentException.class, () -> writer.positions(new float[] {1f, 2f, Float.POSITIVE_INFINITY}));
      assertThrows(IllegalArgumentException.class, () -> writer.normals(new float[] {0f, 1f}));
      assertThrows(IllegalArgumentException.class, () -> writer.uvs(new float[] {0f, 1f, 2f}));
      assertThrows(IllegalArgumentException.class, () -> writer.indices(new int[] {0, 1}));
      assertThrows(IllegalArgumentException.class, () -> writer.indices(new int[] {0, 1, -1}));
      assertThrows(IllegalArgumentException.class, () -> writer.addImage(new byte[0], "image/png"));
      assertThrows(IllegalArgumentException.class, () -> writer.addImage(new byte[3], "image/gif"));
      assertThrows(IllegalArgumentException.class, () -> writer.addTexture(0));
      assertThrows(IllegalArgumentException.class, () -> writer.addMesh(new ArrayList<Map<String, Object>>()));
      assertThrows(IllegalArgumentException.class, () -> writer.addMaterial(map("x", Float.NaN)));
    }
  }

  @Test
  void writingWithoutANodeFails() throws Exception {
    Path scratch = tempDir.resolve("scratch");
    Files.createDirectory(scratch);
    try (GlbWriter writer = new GlbWriter(scratch)) {
      assertThrows(IllegalStateException.class, () -> writer.write(tempDir.resolve("empty.glb")));
      assertEquals(0, fileCount(scratch), "a failed write still removes the temp file");
    }
    assertFalse(Files.exists(tempDir.resolve("empty.glb")));
  }
}
