// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * What tests check of a scene package beyond tools/validate_package.py (glTF validator, schema, hash): the JSON is
 * strict UTF-8 and names {@code scene.glb}, and every glTF node index the JSON holds exists in the {@code .glb},
 * hangs under the root and carries the right {@code extras.sh3d.id}. A {@code lights.mesh} entry also names a
 * (node, material) pair once, and the node's mesh has a primitive of that material, an emissive one: the pair the
 * renderer matches its primitives by. A textured sky's {@code sky.texture.image} is a PNG image of the {@code .glb}
 * (G11). Shared by the WSL tests and the Windows tests (source set {@code testSupport}).
 */
public final class PackageCheck {
  public static final String JSON_NAME = "scene.sh3d_render.json";
  public static final String GLB_NAME = "scene.glb";
  private static final String LIGHTS = "KHR_lights_punctual";

  private static final ObjectMapper JSON = new ObjectMapper();

  private PackageCheck() {
  }

  /**
   * The package's JSON, read as strict UTF-8: a byte sequence that is not UTF-8 (a file written in the platform's
   * Cp1252) throws.
   */
  public static JsonNode readJson(Path folder) throws IOException {
    byte[] bytes = Files.readAllBytes(folder.resolve(JSON_NAME));
    String text;
    try {
      text = StandardCharsets.UTF_8.newDecoder()
          .onMalformedInput(CodingErrorAction.REPORT)
          .onUnmappableCharacter(CodingErrorAction.REPORT)
          .decode(ByteBuffer.wrap(bytes)).toString();
    } catch (CharacterCodingException e) {
      throw new IOException(JSON_NAME + " is not UTF-8", e);
    }
    return JSON.readTree(text);
  }

  /**
   * The SHA-256 of a file, lowercase hex. Read in chunks: a package's {@code .glb} or a home may be hundreds of MB,
   * more than a test JVM's heap holds next to everything else.
   */
  public static String sha256(Path file) throws IOException {
    MessageDigest digest;
    try {
      digest = MessageDigest.getInstance("SHA-256");
    } catch (NoSuchAlgorithmException e) {
      throw new IllegalStateException(e);
    }
    byte[] buffer = new byte[1 << 20];
    try (InputStream in = Files.newInputStream(file)) {
      for (int read; (read = in.read(buffer)) != -1; ) {
        digest.update(buffer, 0, read);
      }
    }
    StringBuilder hex = new StringBuilder();
    for (byte b : digest.digest()) {
      hex.append(String.format("%02x", b));
    }
    return hex.toString();
  }

  /** Everything wrong with the package in {@code folder}; empty when it passes. */
  public static List<String> problems(Path folder) throws IOException {
    List<String> problems = new ArrayList<String>();
    JsonNode render = readJson(folder);
    JsonNode gltfBlock = render.path("gltf");
    if (!GLB_NAME.equals(gltfBlock.path("uri").asText(null))) {
      problems.add("gltf.uri is " + gltfBlock.path("uri") + ", not \"" + GLB_NAME + "\"");
    }
    Path glbFile = folder.resolve(GLB_NAME);
    if (!Files.isRegularFile(glbFile)) {
      problems.add(GLB_NAME + " does not exist");
      return problems;
    }
    if (!sha256(glbFile).equals(gltfBlock.path("sha256").asText())) {
      problems.add("gltf.sha256 is not the SHA-256 of " + GLB_NAME);
    }
    JsonNode gltf = Glb.readJsonChunk(glbFile);
    JsonNode nodes = gltf.path("nodes");
    int root = gltfBlock.path("rootNode").asInt(-1);
    if (root != 0 || !"SH3D_world".equals(nodes.path(0).path("name").asText())) {
      problems.add("gltf.rootNode " + root + " is not node 0 named SH3D_world");
    }
    Set<Integer> children = new HashSet<Integer>();
    for (JsonNode child : nodes.path(0).path("children")) {
      children.add(child.asInt());
    }

    int camera = render.path("camera").path("node").asInt(-1);
    if (checkNode(problems, "camera.node", camera, nodes, children) && !nodes.get(camera).has("camera")) {
      problems.add("camera.node " + camera + " has no glTF camera");
    }
    int ground = render.path("environment").path("ground").path("node").asInt(-1);
    if (checkNode(problems, "environment.ground.node", ground, nodes, children)) {
      checkId(problems, "environment.ground.node", ground, nodes, "sh3d:ground");
    }
    JsonNode skyTexture = render.path("environment").path("sky").path("texture");
    if (!skyTexture.isMissingNode()) {
      int image = skyTexture.path("image").asInt(-1);
      if (!"image/png".equals(gltf.path("images").path(image).path("mimeType").asText(null))) {
        problems.add("environment.sky.texture.image " + image + " is not a PNG image of the .glb");
      }
    }

    Map<String, Set<Integer>> nodesOfObject = new HashMap<String, Set<Integer>>();
    Set<Integer> claimed = new HashSet<Integer>();
    for (JsonNode object : render.path("objects")) {
      String id = object.path("id").asText();
      Set<Integer> own = new HashSet<Integer>();
      nodesOfObject.put(id, own);
      for (JsonNode index : object.path("nodes")) {
        int node = index.asInt();
        String where = "objects[" + id + "].nodes " + node;
        if (!claimed.add(node)) {
          problems.add(where + " is claimed by another object too");
        }
        own.add(node);
        if (checkNode(problems, where, node, nodes, children)) {
          checkId(problems, where, node, nodes, id);
        }
      }
    }

    int lightCount = gltf.path("extensions").path(LIGHTS).path("lights").size();
    int lightNodes = 0;
    for (JsonNode node : nodes) {
      if (node.path("extensions").has(LIGHTS)) {
        lightNodes++;
      }
    }
    JsonNode points = render.path("lights").path("point");
    if (lightNodes != points.size()) {
      problems.add(lightNodes + " glTF nodes carry a point light, lights.point has " + points.size());
    }
    for (JsonNode point : points) {
      String id = point.path("objectId").asText();
      int node = point.path("node").asInt(-1);
      String where = "lights.point[" + id + "#" + point.path("sourceIndex").asInt() + "].node " + node;
      if (checkNode(problems, where, node, nodes, children)) {
        checkId(problems, where, node, nodes, id);
        int light = nodes.get(node).path("extensions").path(LIGHTS).path("light").asInt(-1);
        if (light < 0 || light >= lightCount) {
          problems.add(where + " has no KHR_lights_punctual light (index " + light + ")");
        }
      }
      Set<Integer> own = nodesOfObject.get(id);
      if (own == null || !own.contains(node)) {
        problems.add(where + " is not among the nodes of objects[" + id + "]");
      }
    }

    Set<String> emitters = new HashSet<String>();
    for (JsonNode entry : render.path("lights").path("mesh")) {
      String id = entry.path("objectId").asText();
      int node = entry.path("node").asInt(-1);
      int material = entry.path("material").asInt(-1);
      String where = "lights.mesh[" + id + "] node " + node + " material " + material;
      if (!emitters.add(node + "/" + material)) {
        problems.add(where + " is listed twice");
      }
      if (checkNode(problems, where, node, nodes, children)) {
        checkId(problems, where, node, nodes, id);
        if (!meshHasMaterial(gltf, nodes.get(node).path("mesh").asInt(-1), material)) {
          problems.add(where + ": no primitive of the node's mesh has that material (the renderer matches both)");
        }
        if (!gltf.path("materials").path(material).has("emissiveFactor")) {
          problems.add(where + ": the material has no emissiveFactor (G10)");
        }
      }
      Set<Integer> own = nodesOfObject.get(id);
      if (own == null || !own.contains(node)) {
        problems.add(where + " is not among the nodes of objects[" + id + "]");
      }
    }
    return problems;
  }

  /** True if a primitive of glTF mesh {@code mesh} has material {@code material}. */
  private static boolean meshHasMaterial(JsonNode gltf, int mesh, int material) {
    for (JsonNode primitive : gltf.path("meshes").path(mesh).path("primitives")) {
      if (primitive.path("material").asInt(-1) == material) {
        return true;
      }
    }
    return false;
  }

  /** True if {@code node} exists and is a child of the root; else adds a problem. */
  private static boolean checkNode(List<String> problems, String where, int node, JsonNode nodes,
                                   Set<Integer> rootChildren) {
    if (node < 0 || node >= nodes.size()) {
      problems.add(where + " does not exist (" + nodes.size() + " nodes)");
      return false;
    }
    if (!rootChildren.contains(node)) {
      problems.add(where + " is not a child of the root node");
    }
    return true;
  }

  private static void checkId(List<String> problems, String where, int node, JsonNode nodes, String id) {
    String actual = nodes.get(node).path("extras").path("sh3d").path("id").asText(null);
    if (!id.equals(actual)) {
      problems.add(where + " carries extras.sh3d.id " + actual + ", not " + id);
    }
  }
}
