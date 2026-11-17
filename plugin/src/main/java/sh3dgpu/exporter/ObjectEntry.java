// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import java.util.Arrays;
import java.util.Collections;
import java.util.List;

/**
 * One entry of {@code SH3D_render.objects} (docs/scene-contract.md section 10): an exported SH3D item and the glTF
 * nodes it produced, each of which carries the same id in {@code extras.sh3d.id}. Plain data, immutable.
 */
public final class ObjectEntry {
  /** The schema's object types: a {@code HomeLight} is {@code light}, any other piece {@code furniture}. */
  public static final List<String> TYPES =
      Collections.unmodifiableList(Arrays.asList("wall", "room", "furniture", "light", "ground"));

  private final String id;
  private final String type;
  private final String levelId;
  private final String name;
  private final int[] nodes;

  /**
   * @param id the SH3D id ({@code HomeObject.getId()}), or {@code sh3d:ground}; not empty
   * @param type one of {@link #TYPES}
   * @param levelId the id of the item's level, or null
   * @param name the item's name, or null
   * @param nodes the glTF node indices, copied
   * @throws IllegalArgumentException if {@code id} is empty or {@code type} unknown
   */
  public ObjectEntry(String id, String type, String levelId, String name, int[] nodes) {
    if (id == null || id.isEmpty()) {
      throw new IllegalArgumentException("An object needs an id");
    }
    if (!TYPES.contains(type)) {
      throw new IllegalArgumentException("Object type '" + type + "' is not one of " + TYPES);
    }
    this.id = id;
    this.type = type;
    this.levelId = levelId;
    this.name = name;
    this.nodes = nodes.clone();
  }

  public String id() {
    return id;
  }

  public String type() {
    return type;
  }

  /** The id of the item's level, or null. */
  public String levelId() {
    return levelId;
  }

  /** The item's name, or null. */
  public String name() {
    return name;
  }

  /** The glTF node indices, a copy. */
  public int[] nodes() {
    return nodes.clone();
  }
}
