// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
// Derived from Sweet Home 3D (c) Space Mushrooms, GPL-2.0-or-later; see the citation below.
package sh3dgpu.exporter;

import com.eteks.sweethome3d.j3d.Ground3D;
import com.eteks.sweethome3d.model.Home;
import javax.media.j3d.Node;
import javax.media.j3d.Transform3D;
import javax.media.j3d.TransformGroup;
import javax.vecmath.Vector3f;

/**
 * The ground of SH3D's photo renderer (G3): a square large enough to meet the sky at the horizon, lowered a little
 * so that floors at elevation 0 never lie in the same plane as the ground.
 *
 * <p>Source: vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/PhotoRenderer.java:258-264.
 */
public final class GroundBuilder {
  /** Side of the ground square, cm (PR:259): 100 km. */
  static final float GROUND_SIDE = 1E7f;
  /** Its origin on both plan axes, cm (PR:259), so the square is centred on the origin. */
  static final float GROUND_ORIGIN = -1E7f / 2;
  /** How far the ground is lowered on Java 3D's Y axis, cm (PR:261). */
  static final float GROUND_LOWERING = 0.1f;

  private GroundBuilder() {
  }

  /**
   * The ground of {@code home}: a {@code Ground3D} (holes under rooms, ground colour or texture, waiting for the
   * texture) under a translation of -0.1 cm on Y. Builds Java 3D nodes, so it runs off the event thread.
   */
  public static Node build(Home home) {
    Ground3D ground = new Ground3D(home, GROUND_ORIGIN, GROUND_ORIGIN, GROUND_SIDE, GROUND_SIDE, true);
    Transform3D translation = new Transform3D();
    translation.setTranslation(new Vector3f(0, -GROUND_LOWERING, 0));
    TransformGroup groundTransformGroup = new TransformGroup(translation);
    groundTransformGroup.addChild(ground);
    return groundTransformGroup;
  }
}
