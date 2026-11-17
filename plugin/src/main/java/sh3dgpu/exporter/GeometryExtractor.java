// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
// Derived from Sweet Home 3D (c) Space Mushrooms, GPL-2.0-or-later; see the citations below.
package sh3dgpu.exporter;

import java.util.Arrays;
import javax.media.j3d.GeometryArray;
import javax.media.j3d.GeometryStripArray;
import javax.media.j3d.IndexedGeometryArray;
import javax.media.j3d.IndexedGeometryStripArray;
import javax.media.j3d.IndexedLineArray;
import javax.media.j3d.IndexedLineStripArray;
import javax.media.j3d.IndexedQuadArray;
import javax.media.j3d.IndexedTriangleArray;
import javax.media.j3d.IndexedTriangleFanArray;
import javax.media.j3d.IndexedTriangleStripArray;
import javax.media.j3d.LineArray;
import javax.media.j3d.LineStripArray;
import javax.media.j3d.PolygonAttributes;
import javax.media.j3d.QuadArray;
import javax.media.j3d.TexCoordGeneration;
import javax.media.j3d.Transform3D;
import javax.media.j3d.TriangleArray;
import javax.media.j3d.TriangleFanArray;
import javax.media.j3d.TriangleStripArray;
import javax.vecmath.Point3f;
import javax.vecmath.TexCoord2f;
import javax.vecmath.Vector4f;

/**
 * Turns one Java 3D geometry array into one {@link ExtractedPrimitive} in the contract frame C, as SH3D's photo
 * renderer turns it into a SunFlow triangle mesh ({@code exportNodeGeometry},
 * vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/PhotoRenderer.java:830-1260; {@code PR:} and
 * {@code APR:} below abbreviate PhotoRenderer.java and AbstractPhotoRenderer.java in that folder).
 *
 * <p>The steps, in SH3D's order:
 * <ol>
 *   <li>Triangles of every array class: indexed and plain triangle, quad, strip and fan arrays (PR:840-880,
 *       1036-1084, 1130-1178). Line arrays give no primitive and are counted under D1 (PR:883-886).</li>
 *   <li>Vertex data, from each of Java 3D's access modes (PR:919-1019): positions through the accumulated transform
 *       (APR:323-331), normals by {@link MeshMath#transformNormals} with the back-face flip (G7), UVs generated from
 *       the untransformed vertices or read from the array, then the texture transform baked in (G14, PR:897-917).</li>
 *   <li>An indexed array whose normal or UV indices differ from its coordinate indices gets one vertex per triangle
 *       corner, since a glTF primitive has one index per vertex (PR:1087-1122).</li>
 *   <li>Guards (G8, PR:1227-1251, see {@link GeometryGuards}): unusable normals or UVs are dropped for the whole
 *       array; a primitive without UVs loses its texture, which it could not map.</li>
 *   <li>{@code CULL_FRONT} reverses the winding (G7, APR:389-394, 439-444).</li>
 *   <li>Positions to C ({@link AxisConvention}), then identical and reversed triangles are removed (G6, PR:891-895),
 *       comparing the positions in C, as the file holds them; normals to C, and glTF's {@code v = 1 - t}
 *       ({@link MeshMath#toGltfV}).</li>
 * </ol>
 *
 * <p>Counters added to the {@link ExportReport}: {@code D1.lineGeometries}, {@code G7.reversedGeometries},
 * {@code G6.removedTriangles} (identical and reversed), {@code G6.doubleSidedPrimitives} (a reversed duplicate was
 * removed), {@code G8.droppedNormalArrays}, {@code G8.droppedUvArrays}; each only when it is not zero.
 *
 * <p>Deliberate differences from the original, each where the original would fail or give wrong values:
 * <ul>
 *   <li>Indexed strip and fan arrays are read as {@code IndexedGeometryStripArray}; PR:854 casts every one to
 *       {@code IndexedTriangleStripArray}, which throws for an indexed fan.</li>
 *   <li>Generated UVs of an indexed array use the coordinate index, as Java 3D generates them from the vertex
 *       coordinate; APR:410-414 reads the texture-coordinate index, which may be absent or point elsewhere.</li>
 *   <li>A {@code TexCoordGeneration} that is disabled or not {@code OBJECT_LINEAR} leaves the array's own texture
 *       coordinates in use, as in Java 3D; PR:938, 970 and 1002 leave the UVs at zero.</li>
 *   <li>An array with {@code USE_COORD_INDEX_ONLY} uses its coordinate indices for normals and UVs (the flag's
 *       meaning); the original would read index arrays that Java 3D does not allocate.</li>
 *   <li>Normals by the inverse transpose and unit length, and the extended guards: see {@link MeshMath} and
 *       {@link GeometryGuards}.</li>
 *   <li>G6 compares positions in metres (C), not in Java 3D centimetres as PR:891-895 does, so it also removes a
 *       copy whose corners differ by a float's last bit in centimetres and are the same float in metres.</li>
 * </ul>
 */
public final class GeometryExtractor {
  private GeometryExtractor() {
  }

  /**
   * Extracts one geometry array of a shape.
   *
   * @param array the geometry array; never changed
   * @param transform the accumulated transform from the array's coordinates to Java 3D world space
   * @param state the shape's cull face, normal flip, UV generation, texture transform and material
   * @param report receives the counters listed in the class comment
   * @return the primitive, or null for a line array (counted under D1) or an array with no triangle
   */
  public static ExtractedPrimitive extract(GeometryArray array, Transform3D transform, ShapeState state,
                                           ExportReport report) {
    if (isLine(array)) {
      report.add("D1", "lineGeometries", 1);
      return null;
    }
    int[] slots = triangleSlots(array);
    if (slots == null || slots.length == 0) {
      return null;
    }

    Mesh mesh = readVertices(array, transform, state);
    indexCorners(mesh, array, slots, isUvGenerated(state.texCoordGeneration()));
    MaterialInput material = state.material();
    if (mesh.normals != null) {
      requireOnePerVertex(mesh.normals, 3, mesh, "normals");
      if (!GeometryGuards.normalsUsable(mesh.normals)) {
        mesh.normals = null;
        report.add("G8", "droppedNormalArrays", 1);
      }
    }
    if (mesh.uvs != null) {
      requireOnePerVertex(mesh.uvs, 2, mesh, "UVs");
      if (!GeometryGuards.uvsUsable(mesh.uvs)) {
        mesh.uvs = null;
        report.add("G8", "droppedUvArrays", 1);
      }
    }
    if (mesh.uvs == null && material.texture() != null) {
      material = material.withoutTexture();
    }

    if (state.cullFace() == PolygonAttributes.CULL_FRONT) {
      MeshMath.reverseWinding(mesh.indices);
      report.add("G7", "reversedGeometries", 1);
    }
    // G6 compares the positions as the file holds them, in metres: two corners one float apart in centimetres can
    // be the same float in metres (golden homes: Porch light, Wall spotlight), and the file must not hold both faces.
    toContract(mesh.positions, false);
    TriangleDeduplicator.Result kept = TriangleDeduplicator.dedupe(mesh.positions, mesh.indices);
    int removed = kept.removedIdentical() + kept.removedReversed();
    if (removed > 0) {
      report.add("G6", "removedTriangles", removed);
    }
    if (kept.doubleSided()) {
      report.add("G6", "doubleSidedPrimitives", 1);
    }

    if (mesh.normals != null) {
      toContract(mesh.normals, true);
    }
    if (mesh.uvs != null) {
      MeshMath.toGltfV(mesh.uvs);
    }
    boolean doubleSided = state.cullFace() == PolygonAttributes.CULL_NONE || kept.doubleSided();
    return new ExtractedPrimitive(mesh.positions, mesh.normals, mesh.uvs, kept.indices(), doubleSided, material);
  }

  /** The line arrays, which SH3D renders as hair and the export skips (D1, PR:883-886). */
  private static boolean isLine(GeometryArray array) {
    return array instanceof IndexedLineArray
        || array instanceof IndexedLineStripArray
        || array instanceof LineArray
        || array instanceof LineStripArray;
  }

  /** True if the appearance generates UVs from the vertices: {@code OBJECT_LINEAR} and enabled (PR:900-908). */
  private static boolean isUvGenerated(TexCoordGeneration generation) {
    return generation != null
        && generation.getGenMode() == TexCoordGeneration.OBJECT_LINEAR
        && generation.getEnable();
  }

  /**
   * The triangles of a non-line array, three slots per triangle in the order SH3D exports them: a slot is a vertex
   * index in a plain array and a position in the index array of an indexed one. Null for an array of another kind
   * (points). Sources: the loops of PR:1036-1084 (indexed) and 1130-1178 (plain), sized as PR:846-880 with
   * {@code getTriangleCount} (APR:312-318). The quads split as there: (i, i+1, i+2) then (i, i+2, i+3) when indexed
   * (PR:1045-1048), (i+2, i+3, i) when not (PR:1139-1142); odd strip triangles are reversed (PR:1064-1070).
   */
  private static int[] triangleSlots(GeometryArray array) {
    boolean indexed = array instanceof IndexedGeometryArray;
    int count = indexed ? ((IndexedGeometryArray)array).getIndexCount() : array.getVertexCount();
    if (array instanceof TriangleArray || array instanceof IndexedTriangleArray) {
      Triangles triangles = new Triangles(count / 3);
      for (int i = 0; i + 2 < count; i += 3) {
        triangles.add(i, i + 1, i + 2);
      }
      return triangles.slots;
    } else if (array instanceof QuadArray || array instanceof IndexedQuadArray) {
      Triangles triangles = new Triangles(count / 4 * 2);
      for (int i = 0; i + 3 < count; i += 4) {
        triangles.add(i, i + 1, i + 2);
        if (indexed) {
          triangles.add(i, i + 2, i + 3);
        } else {
          triangles.add(i + 2, i + 3, i);
        }
      }
      return triangles.slots;
    } else if (array instanceof TriangleStripArray || array instanceof IndexedTriangleStripArray) {
      int[] stripCounts = stripCounts(array);
      Triangles triangles = new Triangles(triangleCount(stripCounts));
      int first = 0;
      for (int stripCount : stripCounts) {
        for (int i = first, j = 0; i < first + stripCount - 2; i++, j++) {
          if (j % 2 == 0) {
            triangles.add(i, i + 1, i + 2);
          } else {
            triangles.add(i, i + 2, i + 1);
          }
        }
        first += stripCount;
      }
      return triangles.slots;
    } else if (array instanceof TriangleFanArray || array instanceof IndexedTriangleFanArray) {
      int[] stripCounts = stripCounts(array);
      Triangles triangles = new Triangles(triangleCount(stripCounts));
      int first = 0;
      for (int stripCount : stripCounts) {
        for (int i = first; i < first + stripCount - 2; i++) {
          triangles.add(first, i + 1, i + 2);
        }
        first += stripCount;
      }
      return triangles.slots;
    }
    return null;
  }

  /** The vertex (or index) count of each strip of a strip or fan array (PR:853-856, 870-873). */
  private static int[] stripCounts(GeometryArray array) {
    if (array instanceof IndexedGeometryStripArray) {
      IndexedGeometryStripArray stripArray = (IndexedGeometryStripArray)array;
      int[] counts = new int[stripArray.getNumStrips()];
      stripArray.getStripIndexCounts(counts);
      return counts;
    } else {
      GeometryStripArray stripArray = (GeometryStripArray)array;
      int[] counts = new int[stripArray.getNumStrips()];
      stripArray.getStripVertexCounts(counts);
      return counts;
    }
  }

  /**
   * Source: {@code getTriangleCount},
   * vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/AbstractPhotoRenderer.java:312-318.
   */
  private static int triangleCount(int[] stripCounts) {
    int triangleCount = 0;
    for (int stripCount : stripCounts) {
      triangleCount += stripCount - 2;
    }
    return triangleCount;
  }

  /**
   * The array's vertices, one entry per vertex: positions transformed to Java 3D world space, normals transformed
   * (or null if the format has none), UVs generated or read and texture-transformed (or null). Copies: the array's
   * own data, which models share, is never changed.
   *
   * <p>Source: PR:887-1019, which reads the same data from a by-reference interleaved array (921-953), a by-reference
   * array (956-984) or a copying array (988-1018, here with the bulk getters). Interleaved data hold, per vertex,
   * texture coordinates first and the normal and position last, as at PR:924, 931 and 948.
   */
  private static Mesh readVertices(GeometryArray array, Transform3D transform, ShapeState state) {
    int vertexCount = array.getVertexCount();
    int format = array.getVertexFormat();
    TexCoordGeneration generation = state.texCoordGeneration();
    boolean uvsGenerated = isUvGenerated(generation);
    float[] coordinates = new float[vertexCount * 3];
    float[] normals = (format & GeometryArray.NORMALS) != 0 ? new float[vertexCount * 3] : null;
    float[] texCoords = !uvsGenerated && (format & GeometryArray.TEXTURE_COORDINATE_2) != 0
        ? new float[vertexCount * 2] : null;

    if ((format & GeometryArray.BY_REFERENCE) != 0 && (format & GeometryArray.INTERLEAVED) != 0) {
      float[] data = byReference(array.getInterleavedVertices(), "interleaved vertices", array);
      int stride = vertexCount > 0 ? data.length / vertexCount : 0;
      for (int vertex = 0, i = 0; vertex < vertexCount; vertex++, i += stride) {
        System.arraycopy(data, i + stride - 3, coordinates, vertex * 3, 3);
        if (normals != null) {
          System.arraycopy(data, i + stride - 6, normals, vertex * 3, 3);
        }
        if (texCoords != null) {
          System.arraycopy(data, i, texCoords, vertex * 2, 2);
        }
      }
    } else if ((format & GeometryArray.BY_REFERENCE) != 0) {
      System.arraycopy(byReference(array.getCoordRefFloat(), "coordinates", array), 0,
          coordinates, 0, coordinates.length);
      if (normals != null) {
        System.arraycopy(byReference(array.getNormalRefFloat(), "normals", array), 0, normals, 0, normals.length);
      }
      if (texCoords != null) {
        System.arraycopy(byReference(array.getTexCoordRefFloat(0), "texture coordinates", array), 0,
            texCoords, 0, texCoords.length);
      }
    } else {
      array.getCoordinates(0, coordinates);
      if (normals != null) {
        array.getNormals(0, normals);
      }
      if (texCoords != null) {
        array.getTextureCoordinates(0, 0, texCoords);
      }
    }

    Mesh mesh = new Mesh();
    mesh.positions = transformedPositions(coordinates, transform);
    if (normals != null) {
      MeshMath.transformNormals(transform, normals, state.backFaceNormalFlip());
      mesh.normals = normals;
    }
    mesh.uvs = uvsGenerated ? generatedUvs(coordinates, generation) : texCoords;
    if (mesh.uvs != null) {
      MeshMath.textureTransform(state.textureTransform(), mesh.uvs);
    }
    return mesh;
  }

  private static float[] byReference(float[] data, String what, GeometryArray array) {
    if (data == null) {
      throw new IllegalStateException(array.getClass().getSimpleName() + " holds its " + what
          + " by reference but not as a float array; SH3D's photo renderer reads only float arrays (PR:919-984)");
    }
    return data;
  }

  /** The coordinates through {@code transform}, as {@code exportVertex} (APR:323-331) with a float point. */
  private static float[] transformedPositions(float[] coordinates, Transform3D transform) {
    float[] positions = new float[coordinates.length];
    Point3f point = new Point3f();
    for (int i = 0; i < coordinates.length; i += 3) {
      point.set(coordinates[i], coordinates[i + 1], coordinates[i + 2]);
      transform.transform(point);
      positions[i] = point.x;
      positions[i + 1] = point.y;
      positions[i + 2] = point.z;
    }
    return positions;
  }

  /** UVs from the untransformed vertex coordinates and the generation's planes S and T (G14, PR:938-946). */
  private static float[] generatedUvs(float[] coordinates, TexCoordGeneration generation) {
    Vector4f planeS = new Vector4f();
    Vector4f planeT = new Vector4f();
    generation.getPlaneS(planeS);
    generation.getPlaneT(planeT);
    float[] uvs = new float[coordinates.length / 3 * 2];
    for (int vertex = 0; vertex < uvs.length / 2; vertex++) {
      TexCoord2f uv = MeshMath.generatedUv(coordinates[vertex * 3], coordinates[vertex * 3 + 1],
          coordinates[vertex * 3 + 2], planeS, planeT);
      uvs[vertex * 2] = uv.x;
      uvs[vertex * 2 + 1] = uv.y;
    }
    return uvs;
  }

  /**
   * Sets {@code mesh.indices} from the triangle slots. A plain array's slots are its vertex indices. An indexed
   * array's slots give coordinate, normal and UV indices (APR:396-414); when the normal or UV indices differ from the
   * coordinate indices, the mesh gets one vertex per corner and indices 0, 1, 2, ... (PR:1087-1122).
   */
  private static void indexCorners(Mesh mesh, GeometryArray array, int[] slots, boolean uvsGenerated) {
    if (!(array instanceof IndexedGeometryArray)) {
      mesh.indices = slots;
      return;
    }
    IndexedGeometryArray indexed = (IndexedGeometryArray)array;
    boolean coordinateIndexOnly = (array.getVertexFormat() & GeometryArray.USE_COORD_INDEX_ONLY) != 0;
    int[] coordinateIndices = new int[slots.length];
    int[] normalIndices = mesh.normals != null ? new int[slots.length] : null;
    int[] uvIndices = mesh.uvs != null ? new int[slots.length] : null;
    for (int corner = 0; corner < slots.length; corner++) {
      int slot = slots[corner];
      coordinateIndices[corner] = indexed.getCoordinateIndex(slot);
      if (normalIndices != null) {
        normalIndices[corner] = coordinateIndexOnly ? coordinateIndices[corner] : indexed.getNormalIndex(slot);
      }
      if (uvIndices != null) {
        uvIndices[corner] = coordinateIndexOnly || uvsGenerated
            ? coordinateIndices[corner]
            : indexed.getTextureCoordinateIndex(0, slot);
      }
    }
    if (normalIndices != null && !Arrays.equals(coordinateIndices, normalIndices)
        || uvIndices != null && !Arrays.equals(coordinateIndices, uvIndices)) {
      mesh.positions = perCorner(mesh.positions, coordinateIndices, 3);
      mesh.normals = normalIndices != null ? perCorner(mesh.normals, normalIndices, 3) : null;
      mesh.uvs = uvIndices != null ? perCorner(mesh.uvs, uvIndices, 2) : null;
      mesh.indices = new int[slots.length];
      for (int corner = 0; corner < slots.length; corner++) {
        mesh.indices[corner] = corner;
      }
    } else {
      mesh.indices = coordinateIndices;
    }
  }

  /** The {@code size}-float values of each corner, in corner order. */
  private static float[] perCorner(float[] values, int[] indices, int size) {
    float[] corners = new float[indices.length * size];
    for (int corner = 0; corner < indices.length; corner++) {
      System.arraycopy(values, indices[corner] * size, corners, corner * size, size);
    }
    return corners;
  }

  /**
   * Fails loudly if a per-vertex array does not match the positions: that would be this class's own bug, which must
   * not pass for a G8 data drop ({@link GeometryGuards} answers false for a ragged array).
   */
  private static void requireOnePerVertex(float[] values, int size, Mesh mesh, String what) {
    if (values.length != mesh.positions.length / 3 * size) {
      throw new IllegalStateException(what + ": " + values.length + " floats for " + mesh.positions.length / 3
          + " vertices, not " + size + " per vertex");
    }
  }

  /** Java 3D points (cm) or directions to C, in place (docs/scene-contract.md §3). */
  private static void toContract(float[] xyz, boolean direction) {
    for (int i = 0; i < xyz.length; i += 3) {
      double[] c = direction
          ? AxisConvention.directionToContract(xyz[i], xyz[i + 1], xyz[i + 2])
          : AxisConvention.toContract(xyz[i], xyz[i + 1], xyz[i + 2]);
      xyz[i] = (float)c[0];
      xyz[i + 1] = (float)c[1];
      xyz[i + 2] = (float)c[2];
    }
  }

  /** The working arrays of one geometry array. */
  private static final class Mesh {
    float[] positions;
    float[] normals;
    float[] uvs;
    int[] indices;
  }

  /** A fixed-size list of triangle slots. */
  private static final class Triangles {
    final int[] slots;
    private int length;

    Triangles(int triangleCount) {
      slots = new int[triangleCount * 3];
    }

    void add(int a, int b, int c) {
      slots[length++] = a;
      slots[length++] = b;
      slots[length++] = c;
    }
  }
}
