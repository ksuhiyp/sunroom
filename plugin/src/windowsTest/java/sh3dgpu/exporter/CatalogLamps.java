// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import static org.junit.jupiter.api.Assertions.fail;

import com.eteks.sweethome3d.io.DefaultFurnitureCatalog;
import com.eteks.sweethome3d.model.CatalogLight;
import com.eteks.sweethome3d.model.CatalogPieceOfFurniture;
import com.eteks.sweethome3d.model.FurnitureCategory;
import com.eteks.sweethome3d.model.HomeLight;

/**
 * Lights of SH3D's default furniture catalog (lib/Furniture.jar, on the Windows launcher's class path), for the Windows
 * tests that need a real catalog lamp (ModelLightTransformsWinTest, SceneExporterWinTest, and the calibration homes of
 * sh3dgpu.compare.CalibrationScenes). Catalog ids, not names: names change with the user's language.
 */
public final class CatalogLamps {
  private CatalogLamps() {
  }

  /** A new home light of the catalog light with this id; fails the test if the catalog has none. */
  public static HomeLight catalogLamp(String id) {
    for (FurnitureCategory category : new DefaultFurnitureCatalog().getCategories()) {
      for (CatalogPieceOfFurniture piece : category.getFurniture()) {
        if (piece instanceof CatalogLight && id.equals(piece.getId())) {
          return new HomeLight((CatalogLight) piece);
        }
      }
    }
    fail("SH3D's default catalog has no light with id " + id + " (is lib/Furniture.jar on the class path?)");
    return null;
  }
}
