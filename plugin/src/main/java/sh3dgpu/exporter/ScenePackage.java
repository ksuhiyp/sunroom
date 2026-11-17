// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import java.nio.file.Path;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * What {@link SceneExporter#export} wrote: the two files of the package, the {@code .glb}'s SHA-256 (also in the
 * JSON) and the export report (the JSON's {@code exportReport}: rule to counter to count). Immutable.
 */
public final class ScenePackage {
  private final Path glb;
  private final Path json;
  private final String sha256;
  private final Map<String, Object> report;

  public ScenePackage(Path glb, Path json, String sha256, Map<String, Object> report) {
    this.glb = glb;
    this.json = json;
    this.sha256 = sha256;
    this.report = Collections.unmodifiableMap(new LinkedHashMap<String, Object>(report));
  }

  /** {@code scene.glb}. */
  public Path glb() {
    return glb;
  }

  /** {@code scene.sh3d_render.json}. */
  public Path json() {
    return json;
  }

  /** The SHA-256 of {@link #glb()}, lowercase hex. */
  public String sha256() {
    return sha256;
  }

  /** The export report, rule to counter to count, in the order counted; unmodifiable. */
  public Map<String, Object> report() {
    return report;
  }
}
