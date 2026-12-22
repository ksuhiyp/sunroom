// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
// What is copied and collected follows Sweet Home 3D (c) Space Mushrooms, GPL-2.0-or-later; see the citations below.
package sh3dgpu.exporter;

import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.HomeFurnitureGroup;
import com.eteks.sweethome3d.model.HomePieceOfFurniture;
import com.eteks.sweethome3d.model.Label;
import com.eteks.sweethome3d.model.Polyline;
import com.eteks.sweethome3d.model.Room;
import com.eteks.sweethome3d.model.Selectable;
import com.eteks.sweethome3d.model.Wall;
import java.awt.EventQueue;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;

/**
 * The home an export works on: a clone taken on the Swing event thread, so the user may go on editing while the
 * export runs off it (CLAUDE.md rule 4; G18, AC-05-3). Nobody else holds the clone, so the exporter may read it from
 * any one thread. Citations are under vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/:
 * <ul>
 *   <li>the clone with an empty selection, as the photo panel does before rendering
 *       ({@code swing/PhotoPanel.java:797-800});</li>
 *   <li>{@code subpartSizeUnderLight} set to 0 on the clone (G1): SH3D's photo renderer sets it while it builds walls
 *       and rooms ({@code j3d/PhotoRenderer.java:221-223, 265}), because dividing their surfaces into subparts is
 *       useless; on a clone it can simply stay 0;</li>
 *   <li>the items are {@code Home.getSelectableViewableItems()} with furniture groups flattened into their pieces
 *       ({@code j3d/PhotoRenderer.java:227-235}): walls, rooms and furniture of viewable levels (G15). Dimension lines
 *       and the compass have no 3D object in a photo ({@code j3d/AbstractPhotoRenderer.java:540-549},
 *       {@code j3d/Object3DBranchFactory.java:75-91}); 3D labels and polylines are skipped and counted, because the
 *       contract's object types have no slot for them (plan ruling, D1).</li>
 * </ul>
 * One difference from the photo renderer: a hidden piece inside a group is not an item. SH3D builds its 3D object,
 * which shows nothing ({@code j3d/HomePieceOfFurniture3D.java:1088-1093}), but still turns a hidden light's sources
 * into lights ({@code j3d/PhotoRenderer.java:232-235, 361-367}); a hidden lamp must not light the scene.
 */
public final class HomeSnapshot {
  private static final String HOME_EXTENSION = ".sh3d";

  private final Home home;
  private final List<Selectable> items;
  private final int skippedItems;
  private final String homeName;

  private HomeSnapshot(Home home, List<Selectable> items, int skippedItems, String homeName) {
    this.home = home;
    this.items = Collections.unmodifiableList(items);
    this.skippedItems = skippedItems;
    this.homeName = homeName;
  }

  /**
   * Clones {@code home} and collects the items to export.
   *
   * @throws IllegalStateException if not called on the Swing event thread, where SH3D's model objects live
   */
  public static HomeSnapshot take(Home home) {
    if (!EventQueue.isDispatchThread()) {
      throw new IllegalStateException("HomeSnapshot.take reads the home: call it on the Swing event thread");
    }
    Home clone = home.clone();
    clone.setSelectedItems(Collections.<Selectable>emptyList());
    clone.getEnvironment().setSubpartSizeUnderLight(0);

    List<Selectable> items = new ArrayList<Selectable>();
    int skippedItems = 0;
    for (Selectable item : clone.getSelectableViewableItems()) {
      if (item instanceof HomeFurnitureGroup) {
        for (HomePieceOfFurniture piece : ((HomeFurnitureGroup) item).getAllFurniture()) {
          if (!(piece instanceof HomeFurnitureGroup) && piece.isVisible()) {
            items.add(piece);
          }
        }
      } else if (item instanceof Wall || item instanceof Room || item instanceof HomePieceOfFurniture) {
        items.add(item);
      } else if (item instanceof Label && ((Label) item).getPitch() != null
          || item instanceof Polyline && ((Polyline) item).isVisibleIn3D()) {
        skippedItems++;
      }
    }
    return new HomeSnapshot(clone, items, skippedItems, displayName(clone.getName()));
  }

  /**
   * The home's file name without its folder and {@code .sh3d} extension, or null.
   * The batch of photos at points of view names its files from it.
   */
  public static String displayName(String path) {
    if (path == null) {
      return null;
    }
    String name = path.substring(Math.max(path.lastIndexOf('/'), path.lastIndexOf('\\')) + 1);
    if (name.toLowerCase(Locale.ROOT).endsWith(HOME_EXTENSION) && name.length() > HOME_EXTENSION.length()) {
      name = name.substring(0, name.length() - HOME_EXTENSION.length());
    }
    return name;
  }

  /** The clone: only the export reads it. */
  public Home home() {
    return home;
  }

  /** The clone's walls, rooms and pieces of furniture to export, in SH3D's order; unmodifiable. */
  public List<Selectable> items() {
    return items;
  }

  /** The 3D labels and polylines left out (D1). */
  public int skippedItems() {
    return skippedItems;
  }

  /** The home's name (its file name without folder or extension), or null for a home never saved. */
  public String homeName() {
    return homeName;
  }
}
