// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import com.eteks.sweethome3d.model.HomeLight;
import com.eteks.sweethome3d.model.LightSource;
import javax.media.j3d.Transform3D;

/**
 * Where a light source of a light stands in the scene. The real implementation, {@link ModelLightTransforms}, loads
 * the light's 3D model; this interface lets {@link LightExporter} be tested without Java 3D scene-graph nodes, which
 * a headless JVM refuses to build.
 */
public interface LightTransformSource {
  /**
   * The transformation from the light's normalised model space to the Java 3D world (centimetres, Y up), for one
   * source: apply it to {@link LightExporter#normalizedLocation} of the source to get the source's place.
   *
   * @return the transformation, or null if the light cannot be placed (its model failed to load), in which case SH3D
   *     ignores the light
   */
  Transform3D sourceTransform(HomeLight light, LightSource source);
}
