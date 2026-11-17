// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
// Derived from Sweet Home 3D (c) Space Mushrooms, GPL-2.0-or-later; see the citation below.
package sh3dgpu.exporter;

import com.eteks.sweethome3d.j3d.Object3DBranchFactory;
import com.eteks.sweethome3d.j3d.Room3D;
import com.eteks.sweethome3d.model.DimensionLine;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.Room;
import com.eteks.sweethome3d.model.Selectable;

/**
 * The 3D object factory of SH3D's photo renderer (G2): drawing mode off, rooms without ceilings for the aerial
 * camera, no dimension lines. Everything else is built by {@link Object3DBranchFactory}, as in SH3D's 3D view.
 *
 * <p>Source: {@code PhotoObject3DFactory},
 * vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/AbstractPhotoRenderer.java:534-549, which is
 * package-private there and so is copied (CLAUDE.md rule 3). The original reads the camera from the home
 * ({@code !(home.getCamera() instanceof ObserverCamera)}); here the caller passes it, so the export decides once.
 */
public final class PhotoObjectFactory extends Object3DBranchFactory {
  private final boolean aerial;

  /** @param aerial true for the aerial (top) camera, whose rooms are built without ceilings */
  public PhotoObjectFactory(boolean aerial) {
    this.aerial = aerial;
  }

  /** Off, so no outline shapes are built (APR:535-538). */
  @Override
  public boolean isDrawingModeEnabled() {
    return false;
  }

  /**
   * A {@link Room3D} with its ceiling ignored for the aerial camera, null for a dimension line, otherwise SH3D's own
   * 3D object (APR:540-549). The exporter passes {@code waitForLoading = true}, so models and textures are loaded when
   * this returns.
   */
  @Override
  public Object createObject3D(Home home, Selectable item, boolean waitForLoading) {
    if (item instanceof Room) {
      return new Room3D((Room)item, home, aerial, waitForLoading);
    } else if (item instanceof DimensionLine) {
      return null;
    } else {
      return super.createObject3D(home, item, waitForLoading);
    }
  }
}
