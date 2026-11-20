// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assertions.fail;

import com.eteks.sweethome3d.io.HomeFileRecorder;
import com.eteks.sweethome3d.model.Home;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import java.awt.EventQueue;
import java.lang.management.ManagementFactory;
import java.lang.management.MemoryPoolMXBean;
import java.lang.management.MemoryType;
import java.lang.reflect.InvocationTargetException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.FloatBuffer;
import java.nio.IntBuffer;
import java.nio.MappedByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.StandardOpenOption;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.MethodSource;

/**
 * Milestone M2 on the golden homes (AC-10-1, AC-10-2; Review Focus 4). Every scene that {@code golden/scenes.json}
 * marks {@code required} is read with SH3D's own {@link HomeFileRecorder}, snapshotted on the Swing event thread and
 * exported off it at 1024 x 768, preset {@code draft}, into {@code sunroom.out/golden/<id>/}, as Export Render
 * Scene... does. tools/m2_check.py then runs the glTF validator and the schema on those packages and renders them on
 * the GPU; here the files are checked against the geometry rules: metres and Z-up, the ground (G3), opaque walls,
 * rooms and ground (G4), the counters of G5-G8, no duplicate triangle in a primitive (G6), unit normals and sane UVs
 * (G8).
 *
 * <p>Each export logs its time and the heap it reached: the run uses SH3D's own {@code -Xmx2048m}
 * (tools/windows_test.sh), and the largest golden home must export within it (Review Focus 4). The heap peak is the
 * sum of the heap pools' peaks while {@link SceneExporter#export} ran, an upper bound that includes garbage not yet
 * collected. The figures also go to {@code export-metrics.json} next to the package, for m2_check.py.
 */
class GoldenExportWinTest {
  private static final Path GOLDEN = Paths.get(System.getProperty("sunroom.golden"));
  private static final Path OUT = Paths.get(System.getProperty("sunroom.out"), "golden");
  /** golden/scenes.json, which tools/windows_test.sh stages next to the scene files. */
  private static final String SCENE_LIST = "scenes.json";
  private static final String METRICS = "export-metrics.json";
  private static final int WIDTH = 1024;
  private static final int HEIGHT = 768;
  private static final String PRESET = "draft";

  /** Non-ground geometry must lie within this distance of the origin on every axis, metres (plan, Task 8). */
  private static final double MAX_COORDINATE_M = 1000;
  /** Non-ground geometry must be less tall than this, metres (plan, Task 8): a home in centimetres would not be. */
  private static final double MAX_HEIGHT_M = 100;
  /** G3 in metres: half the ground's side (1E7 cm, PR:259) and its top face (lowered 0.1 cm, PR:261). */
  private static final double GROUND_HALF_SIDE_M = GroundBuilder.GROUND_SIDE / 2 / 100;
  private static final double GROUND_TOP_M = -GroundBuilder.GROUND_LOWERING / 100;
  /** Float precision at the ground's corners (5E4 m: one ulp is 0.004 m) and at its top face. */
  private static final double GROUND_SIDE_TOLERANCE_M = 0.01;
  private static final double GROUND_TOP_TOLERANCE_M = 1e-6;
  /** A normal is unit length within this (float rounding of a normalised vector). */
  private static final double UNIT_TOLERANCE = 1e-5;
  /** G8: SH3D drops an array's UVs when one exceeds this (PR:1244). */
  private static final double MAX_UV = 1E9;
  private static final List<String> OPAQUE_TYPES = Arrays.asList("wall", "room", "ground");
  private static final List<String> GEOMETRY_RULES = Arrays.asList("G5", "G6", "G7", "G8");
  private static final String TRANSMISSION = "KHR_materials_transmission";

  private static final ObjectMapper JSON = new ObjectMapper();
  /** The exports done so far in this run, by scene id: both tests check the same package. */
  private static final Map<String, ScenePackage> EXPORTS = new LinkedHashMap<String, ScenePackage>();

  // ---- the scenes ----

  /** The ids of the required scenes, in the order of golden/scenes.json. */
  static List<String> requiredScenes() throws Exception {
    List<String> ids = new ArrayList<String>();
    for (JsonNode scene : sceneList().get("scenes")) {
      if (scene.path("required").asBoolean(false)) {
        ids.add(scene.get("id").asText());
      }
    }
    assertFalse(ids.isEmpty(), "golden/scenes.json marks no scene required");
    return ids;
  }

  private static JsonNode sceneList() throws Exception {
    Path list = GOLDEN.resolve(SCENE_LIST);
    assertTrue(Files.isRegularFile(list), list + " is missing: tools/windows_test.sh stages golden/scenes.json");
    return JSON.readTree(list.toFile());
  }

  private static Path sceneFile(String id) throws Exception {
    for (JsonNode scene : sceneList().get("scenes")) {
      if (id.equals(scene.get("id").asText())) {
        Path file = GOLDEN.resolve(scene.get("file").asText());
        assertTrue(Files.isRegularFile(file), file + " is missing: run python3 golden/fetch.py");
        return file;
      }
    }
    throw new AssertionError("no scene " + id + " in golden/scenes.json");
  }

  // ---- export ----

  /**
   * The scene's package, exported on first use: read as SH3D reads a home (SweetHome3D.java:200 prefers the XML
   * entry), snapshot on the event thread, export from this (test) thread.
   */
  private static synchronized ScenePackage exported(String id) throws Exception {
    ScenePackage exported = EXPORTS.get(id);
    if (exported != null) {
      return exported;
    }
    Path file = sceneFile(id);
    long start = System.nanoTime();
    Home home = new HomeFileRecorder(0, false, null, false, true).readHome(file.toString());
    double readSeconds = seconds(start);
    start = System.nanoTime();
    HomeSnapshot snapshot = snapshot(home);
    double snapshotSeconds = seconds(start);
    boolean ceilingLights = snapshot.home().getEnvironment().getCeillingLightColor() > 0;   // as Export Render Scene…
    ExportOptions options = new ExportOptions(WIDTH, HEIGHT, PRESET, "auto", true, 0, ceilingLights, "7.6.1", "0.1.0",
        Instant.now(), snapshot.homeName());
    Path folder = OUT.resolve(id);

    List<MemoryPoolMXBean> heap = heapPools();
    System.gc();
    for (MemoryPoolMXBean pool : heap) {
      pool.resetPeakUsage();
    }
    start = System.nanoTime();
    exported = SceneExporter.export(snapshot, options, folder);
    double exportSeconds = seconds(start);
    long heapPeak = 0;
    for (MemoryPoolMXBean pool : heap) {
      heapPeak += pool.getPeakUsage().getUsed();
    }
    EXPORTS.put(id, exported);

    JsonNode gltf = readGlbJson(exported.glb());
    JsonNode render = PackageCheck.readJson(folder);
    ObjectNode metrics = JSON.createObjectNode();
    metrics.put("id", id);
    metrics.put("file", file.getFileName().toString());
    metrics.put("read_s", round(readSeconds));
    metrics.put("snapshot_s", round(snapshotSeconds));
    metrics.put("export_s", round(exportSeconds));
    metrics.put("heapPeakMB", heapPeak >> 20);
    metrics.put("heapMaxMB", Runtime.getRuntime().maxMemory() >> 20);
    metrics.put("glbMB", round(Files.size(exported.glb()) / (double) (1 << 20)));
    metrics.put("items", snapshot.items().size());
    metrics.put("meshes", gltf.path("meshes").size());
    metrics.put("primitives", count(gltf, "primitives"));
    metrics.put("triangles", triangles(gltf));
    metrics.put("materials", gltf.path("materials").size());
    metrics.put("images", gltf.path("images").size());
    metrics.put("pointLights", render.path("lights").path("point").size());
    metrics.set("exportReport", render.path("exportReport"));
    Files.write(folder.resolve(METRICS), JSON.writerWithDefaultPrettyPrinter().writeValueAsBytes(metrics));
    System.out.println("golden " + id + ": " + JSON.writeValueAsString(metrics));
    return exported;
  }

  private static HomeSnapshot snapshot(final Home home) throws Exception {
    final HomeSnapshot[] snapshot = new HomeSnapshot[1];
    try {
      EventQueue.invokeAndWait(new Runnable() {
        @Override
        public void run() {
          snapshot[0] = HomeSnapshot.take(home);
        }
      });
    } catch (InvocationTargetException e) {
      throw (Exception) e.getCause();
    }
    return snapshot[0];
  }

  private static List<MemoryPoolMXBean> heapPools() {
    List<MemoryPoolMXBean> heap = new ArrayList<MemoryPoolMXBean>();
    for (MemoryPoolMXBean pool : ManagementFactory.getMemoryPoolMXBeans()) {
      if (pool.getType() == MemoryType.HEAP) {
        heap.add(pool);
      }
    }
    return heap;
  }

  private static double seconds(long startNanos) {
    return (System.nanoTime() - startNanos) / 1e9;
  }

  private static double round(double value) {
    return Math.round(value * 100) / 100.0;
  }

  private static int count(JsonNode gltf, String field) {
    int count = 0;
    for (JsonNode mesh : gltf.path("meshes")) {
      count += mesh.path(field).size();
    }
    return count;
  }

  private static long triangles(JsonNode gltf) {
    long triangles = 0;
    for (JsonNode mesh : gltf.path("meshes")) {
      for (JsonNode primitive : mesh.path("primitives")) {
        triangles += gltf.get("accessors").get(primitive.get("indices").asInt()).get("count").asLong() / 3;
      }
    }
    return triangles;
  }

  // ---- reading the .glb ----

  /** A {@code .glb} mapped from disk, not read onto the heap: its JSON chunk and where its BIN chunk starts. */
  private static final class MappedGlb {
    final JsonNode json;
    final MappedByteBuffer bytes;
    final int binStart;

    MappedGlb(Path file) throws Exception {
      try (FileChannel channel = FileChannel.open(file, StandardOpenOption.READ)) {
        bytes = channel.map(FileChannel.MapMode.READ_ONLY, 0, channel.size());
      }
      bytes.order(ByteOrder.LITTLE_ENDIAN);
      assertEquals(Glb.MAGIC_GLTF, bytes.getInt(0), file + " is not a .glb");
      int jsonLength = bytes.getInt(12);
      byte[] text = new byte[jsonLength];
      ((ByteBuffer) bytes.duplicate().position(20)).get(text);
      json = JSON.readTree(text);
      binStart = 20 + jsonLength + 8;
    }

    /** The accessor's data, tightly packed (the writer never interleaves). */
    private ByteBuffer data(int accessor, int bytesPerElement) {
      JsonNode a = json.get("accessors").get(accessor);
      JsonNode view = json.get("bufferViews").get(a.get("bufferView").asInt());
      assertFalse(view.has("byteStride") && view.get("byteStride").asInt() != bytesPerElement,
          "accessor " + accessor + " is interleaved");
      int start = binStart + view.path("byteOffset").asInt(0) + a.path("byteOffset").asInt(0);
      ByteBuffer data = bytes.duplicate();
      data.position(start).limit(start + a.get("count").asInt() * bytesPerElement);
      return data.slice().order(ByteOrder.LITTLE_ENDIAN);
    }

    FloatBuffer floats(int accessor, int components) {
      return data(accessor, components * 4).asFloatBuffer();
    }

    IntBuffer ints(int accessor) {
      return data(accessor, 4).asIntBuffer();
    }
  }

  private static JsonNode readGlbJson(Path glb) throws Exception {
    return new MappedGlb(glb).json;
  }

  // ---- AC-10-1 ----

  @ParameterizedTest(name = "{0}")
  @MethodSource("requiredScenes")
  @Tag("AC-10-1")
  void AC_10_1_goldenHomeExportsAPackageWhoseNodesMatchItsObjects(String id) throws Exception {
    ScenePackage exported = exported(id);

    Path folder = OUT.resolve(id);
    assertEquals(folder.resolve(PackageCheck.GLB_NAME), exported.glb());
    assertEquals(folder.resolve(PackageCheck.JSON_NAME), exported.json());
    assertEquals(Collections.emptyList(), PackageCheck.problems(folder), id);
    JsonNode render = PackageCheck.readJson(folder);
    assertEquals(exported.sha256(), render.get("gltf").get("sha256").asText());
    assertEquals(WIDTH, render.get("image").get("width").asInt(), "pinhole and normal lenses keep the size asked");
    assertEquals(PRESET, render.get("quality").get("preset").asText());
    assertTrue(render.get("objects").size() > 1, "the ground and the home's items");
  }

  // ---- AC-10-2 ----

  @ParameterizedTest(name = "{0}")
  @MethodSource("requiredScenes")
  @Tag("AC-10-2")
  void AC_10_2_goldenHomeHoldsTheGeometryRulesInMetresZUp(String id) throws Exception {
    ScenePackage exported = exported(id);
    MappedGlb glb = new MappedGlb(exported.glb());
    JsonNode gltf = glb.json;
    JsonNode nodes = gltf.get("nodes");
    assertEquals("[-0.70710678,0.0,0.0,0.70710678]", nodes.get(0).get("rotation").toString(),
        "SH3D_world turns the Z-up contract frame into glTF's Y-up");

    double[] extent = {Double.MAX_VALUE, -Double.MAX_VALUE};   // non-ground Z, metres
    double[] groundMin = {Double.MAX_VALUE, Double.MAX_VALUE, Double.MAX_VALUE};
    double[] groundMax = {-Double.MAX_VALUE, -Double.MAX_VALUE, -Double.MAX_VALUE};
    List<String> problems = new ArrayList<String>();
    for (JsonNode child : nodes.get(0).get("children")) {
      JsonNode node = nodes.get(child.asInt());
      if (!node.has("mesh")) {
        continue;
      }
      String type = node.path("extras").path("sh3d").path("type").asText();
      String where = id + " node " + child.asInt() + " (" + node.path("name").asText() + ", " + type + ")";
      boolean ground = child.asInt() == SceneExporter.GROUND_NODE;
      assertEquals(ground, "ground".equals(type), where + ": the ground is node 2, and only it");
      for (JsonNode primitive : gltf.get("meshes").get(node.get("mesh").asInt()).get("primitives")) {
        JsonNode attributes = primitive.get("attributes");
        FloatBuffer positions = glb.floats(attributes.get("POSITION").asInt(), 3);
        if (ground) {
          widen(positions, groundMin, groundMax);
        } else {
          checkMetres(where, positions, extent, problems);
        }
        checkNoDuplicateTriangle(where, positions, glb.ints(primitive.get("indices").asInt()), problems);
        if (attributes.has("NORMAL")) {
          checkUnitNormals(where, glb.floats(attributes.get("NORMAL").asInt(), 3), problems);
        }
        if (attributes.has("TEXCOORD_0")) {
          checkUvs(where, glb.floats(attributes.get("TEXCOORD_0").asInt(), 2), problems);
        }
        if (OPAQUE_TYPES.contains(type)) {
          JsonNode material = gltf.get("materials").get(primitive.get("material").asInt());
          if (!"OPAQUE".equals(material.path("alphaMode").asText("OPAQUE"))
              || material.path("extensions").has(TRANSMISSION)) {
            problems.add(where + ": G4 wants an opaque material, not " + material);
          }
        }
        if (problems.size() > 20) {
          fail(String.join("\n", problems));
        }
      }
    }
    assertEquals(Collections.emptyList(), problems);
    assertTrue(extent[1] - extent[0] < MAX_HEIGHT_M,
        id + ": the home is " + (extent[1] - extent[0]) + " m tall: not metres?");
    // G3: Ground3D splits the ground into several geometries, an outer part and the area around the home
    // (vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/Ground3D.java:370-391), so the square is the
    // bounds of the whole mesh: side 1E5 m centred on the origin, the top face at Z = -0.001 m (underground levels
    // lie lower).
    for (int axis = 0; axis < 2; axis++) {
      assertEquals(-GROUND_HALF_SIDE_M, groundMin[axis], GROUND_SIDE_TOLERANCE_M, id + " G3 ground side, axis " + axis);
      assertEquals(GROUND_HALF_SIDE_M, groundMax[axis], GROUND_SIDE_TOLERANCE_M, id + " G3 ground side, axis " + axis);
    }
    assertEquals(GROUND_TOP_M, groundMax[2], GROUND_TOP_TOLERANCE_M, id + " G3 ground top face");

    JsonNode report = PackageCheck.readJson(exported.json().getParent()).get("exportReport");
    for (String rule : GEOMETRY_RULES) {
      assertTrue(report.has(rule), id + ": exportReport has no " + rule + " counters: " + report);
    }
  }

  /** Widens the bounds {@code min}, {@code max} to hold {@code positions}. */
  private static void widen(FloatBuffer positions, double[] min, double[] max) {
    for (int i = 0; i < positions.limit(); i++) {
      int axis = i % 3;
      min[axis] = Math.min(min[axis], positions.get(i));
      max[axis] = Math.max(max[axis], positions.get(i));
    }
  }

  /** Every coordinate within {@link #MAX_COORDINATE_M}; widens the Z extent. */
  private static void checkMetres(String where, FloatBuffer positions, double[] zExtent, List<String> problems) {
    for (int i = 0; i < positions.limit(); i++) {
      float value = positions.get(i);
      if (!(Math.abs(value) <= MAX_COORDINATE_M)) {
        problems.add(where + ": coordinate " + value + " is not within " + MAX_COORDINATE_M + " m");
        return;
      }
      if (i % 3 == 2) {
        zExtent[0] = Math.min(zExtent[0], value);
        zExtent[1] = Math.max(zExtent[1], value);
      }
    }
  }

  /**
   * G6 as SH3D tests it (APR:483-504): no triangle repeats an earlier one's corners in the same order, or in any
   * rotation of the reversed order, coordinate for coordinate.
   */
  private static void checkNoDuplicateTriangle(String where, FloatBuffer positions, IntBuffer indices,
                                               List<String> problems) {
    Set<Corners> seen = new HashSet<Corners>(indices.limit() / 3 * 4 / 3 + 1);
    for (int i = 0; i < indices.limit(); i += 3) {
      int a = indices.get(i);
      int b = indices.get(i + 1);
      int c = indices.get(i + 2);
      Corners triangle = new Corners(positions, a, b, c);
      if (seen.contains(triangle) || seen.contains(new Corners(positions, c, b, a))
          || seen.contains(new Corners(positions, b, a, c)) || seen.contains(new Corners(positions, a, c, b))) {
        problems.add(where + ": G6 triangle " + i / 3 + " repeats an earlier one");
        return;
      }
      seen.add(triangle);
    }
  }

  /** Three corners by their coordinates' bits, in order. */
  private static final class Corners {
    private final int[] bits = new int[9];

    Corners(FloatBuffer positions, int a, int b, int c) {
      int[] vertices = {a, b, c};
      for (int corner = 0; corner < 3; corner++) {
        for (int axis = 0; axis < 3; axis++) {
          bits[corner * 3 + axis] = Float.floatToIntBits(positions.get(vertices[corner] * 3 + axis));
        }
      }
    }

    @Override
    public boolean equals(Object other) {
      return other instanceof Corners && Arrays.equals(bits, ((Corners) other).bits);
    }

    @Override
    public int hashCode() {
      return Arrays.hashCode(bits);
    }
  }

  /** G8: every normal finite and of unit length. */
  private static void checkUnitNormals(String where, FloatBuffer normals, List<String> problems) {
    for (int i = 0; i < normals.limit(); i += 3) {
      double x = normals.get(i);
      double y = normals.get(i + 1);
      double z = normals.get(i + 2);
      double length = Math.sqrt(x * x + y * y + z * z);
      if (!(Math.abs(length - 1) <= UNIT_TOLERANCE)) {
        problems.add(where + ": G8 normal " + i / 3 + " (" + x + ", " + y + ", " + z + ") is not a unit vector");
        return;
      }
    }
  }

  /** G8: every UV finite and at most 1E9 in magnitude. */
  private static void checkUvs(String where, FloatBuffer uvs, List<String> problems) {
    for (int i = 0; i < uvs.limit(); i++) {
      if (!(Math.abs(uvs.get(i)) <= MAX_UV)) {
        problems.add(where + ": G8 UV value " + uvs.get(i) + " at " + i);
        return;
      }
    }
  }
}
