// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotSame;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.eteks.sweethome3d.model.CatalogLight;
import com.eteks.sweethome3d.model.CatalogPieceOfFurniture;
import com.eteks.sweethome3d.model.DimensionLine;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.HomeFurnitureGroup;
import com.eteks.sweethome3d.model.HomeLight;
import com.eteks.sweethome3d.model.HomePieceOfFurniture;
import com.eteks.sweethome3d.model.Label;
import com.eteks.sweethome3d.model.Level;
import com.eteks.sweethome3d.model.LightSource;
import com.eteks.sweethome3d.model.PieceOfFurniture;
import com.eteks.sweethome3d.model.Polyline;
import com.eteks.sweethome3d.model.Room;
import com.eteks.sweethome3d.model.Selectable;
import com.eteks.sweethome3d.model.Wall;
import com.eteks.sweethome3d.tools.URLContent;
import java.awt.EventQueue;
import java.lang.reflect.InvocationTargetException;
import java.net.MalformedURLException;
import java.net.URL;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

/**
 * The snapshot an export works on (G1, G15, G18; AC-05-3, the exporter's half): a clone of the home taken on the
 * Swing event thread, so the user can go on editing while the export runs. Model classes only, so it runs headless
 * in WSL; the event thread is the headless AWT event queue.
 */
class HomeSnapshotTest {
  // ---- helpers ----

  private static HomeSnapshot takeOnTheEventThread(final Home home) throws Exception {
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

  /** A 50 cm piece whose model is never loaded: nothing here builds 3D objects. */
  private static HomePieceOfFurniture piece(String name) {
    return new HomePieceOfFurniture(new CatalogPieceOfFurniture(null, name, null, null, unusedModel(), 50, 50, 50, 0,
        true, PieceOfFurniture.IDENTITY_ROTATION, null, true, null, null));
  }

  private static HomeLight light(String name) {
    CatalogLight catalog = new CatalogLight(name, name, null, unusedModel(), unusedModel(), 40, 40, 40, 0, true,
        new LightSource[] {new LightSource(0.5f, 0.5f, 0.5f, 0xFFFFFF)}, PieceOfFurniture.IDENTITY_ROTATION, null,
        true, null, null);
    return new HomeLight(catalog);
  }

  private static URLContent unusedModel() {
    try {
      return new URLContent(new URL("file:/nowhere.obj"));
    } catch (MalformedURLException e) {
      throw new AssertionError(e);
    }
  }

  private static List<String> idsOf(List<Selectable> items) {
    List<String> ids = new ArrayList<String>();
    for (Selectable item : items) {
      ids.add(((com.eteks.sweethome3d.model.HomeObject) item).getId());
    }
    return ids;
  }

  // ---- the clone ----

  @Test
  @Tag("AC-05-3")
  void AC_05_3_movingAWallInTheOriginalLeavesTheSnapshotsWallUnchanged() throws Exception {
    Home home = new Home();
    Wall wall = new Wall(0, 0, 500, 0, 10, 250);
    home.addWall(wall);

    HomeSnapshot snapshot = takeOnTheEventThread(home);
    wall.setXStart(100);
    wall.setXEnd(900);
    wall.setHeight(300f);

    Wall copy = snapshot.home().getWalls().iterator().next();
    assertNotSame(wall, copy, "the snapshot holds a clone, not the user's wall");
    assertEquals(wall.getId(), copy.getId(), "a clone keeps the SH3D id (objects[].id)");
    assertEquals(0, copy.getXStart(), 0f);
    assertEquals(500, copy.getXEnd(), 0f);
    assertEquals(250, copy.getHeight(), 0f);
    assertSame(copy, snapshot.items().get(0), "the items are the clone's");
  }

  @Test
  @Tag("AC-05-3")
  void AC_05_3_theSnapshotHasAnEmptySelectionAndNoSubpartsWhileTheOriginalKeepsBoth() throws Exception {
    Home home = new Home();
    Wall wall = new Wall(0, 0, 500, 0, 10, 250);
    home.addWall(wall);
    home.setSelectedItems(Arrays.<Selectable>asList(wall));
    home.getEnvironment().setSubpartSizeUnderLight(50);

    HomeSnapshot snapshot = takeOnTheEventThread(home);

    assertTrue(snapshot.home().getSelectedItems().isEmpty(), "G18: nothing selected in the snapshot");
    assertEquals(0, snapshot.home().getEnvironment().getSubpartSizeUnderLight(), 0f, "G1: no subdivision");
    assertEquals(Arrays.<Selectable>asList(wall), home.getSelectedItems(), "the user's selection is untouched");
    assertEquals(50, home.getEnvironment().getSubpartSizeUnderLight(), 0f, "the user's setting is untouched");
  }

  @Test
  @Tag("AC-05-3")
  void AC_05_3_takingASnapshotOffTheEventThreadFails() {
    assertFalse(EventQueue.isDispatchThread());
    assertThrows(IllegalStateException.class, () -> HomeSnapshot.take(new Home()));
  }

  // ---- the items ----

  @Test
  void aGroupOfThreePiecesGivesThreeItems() throws Exception {
    Home home = new Home();
    HomeFurnitureGroup group = new HomeFurnitureGroup(
        Arrays.<HomePieceOfFurniture>asList(piece("chair"), piece("table"), light("lamp")), "dining");
    home.addPieceOfFurniture(group);

    List<Selectable> items = takeOnTheEventThread(home).items();

    assertEquals(3, items.size(), "the group is flattened into its pieces (PR:227-235)");
    for (Selectable item : items) {
      assertFalse(item instanceof HomeFurnitureGroup);
    }
    assertTrue(items.get(2) instanceof HomeLight, "the lamp in the group stays a light");
  }

  @Test
  void nestedGroupsAreFlattenedToTheirPieces() throws Exception {
    Home home = new Home();
    HomeFurnitureGroup inner = new HomeFurnitureGroup(Arrays.asList(piece("a"), piece("b")), "inner");
    HomeFurnitureGroup outer = new HomeFurnitureGroup(Arrays.<HomePieceOfFurniture>asList(inner, piece("c")), "outer");
    home.addPieceOfFurniture(outer);

    assertEquals(3, takeOnTheEventThread(home).items().size());
  }

  @Test
  void aHiddenLampInAGroupIsNoItemSoItEmitsNoLight() throws Exception {
    Home home = new Home();
    HomeLight lamp = light("lamp");
    HomeFurnitureGroup group = new HomeFurnitureGroup(Arrays.<HomePieceOfFurniture>asList(piece("table"), lamp), "g");
    home.addPieceOfFurniture(group);
    lamp.setVisible(false);

    List<Selectable> items = takeOnTheEventThread(home).items();

    assertEquals(1, items.size(), "only the visible table");
    assertFalse(items.get(0) instanceof HomeLight);
  }

  @Test
  @Tag("AC-18-1")
  void AC_18_1_itemsOfAHiddenLevelAndHiddenPiecesAreNotItems() throws Exception {
    Home home = new Home();
    Level shown = new Level("ground floor", 0, 12, 250);
    Level hidden = new Level("attic", 250, 12, 250);
    home.addLevel(shown);
    home.addLevel(hidden);
    hidden.setViewable(false);
    // Home.add* puts an item on the selected level, so the level is set after adding.
    Wall shownWall = new Wall(0, 0, 500, 0, 10, 250);
    home.addWall(shownWall);
    shownWall.setLevel(shown);
    Wall hiddenWall = new Wall(0, 0, 500, 0, 10, 250);
    home.addWall(hiddenWall);
    hiddenWall.setLevel(hidden);
    HomeLight hiddenLamp = light("lamp");
    home.addPieceOfFurniture(hiddenLamp);
    hiddenLamp.setLevel(hidden);
    Room hiddenRoom = new Room(new float[][] {{0, 0}, {100, 0}, {100, 100}});
    home.addRoom(hiddenRoom);
    hiddenRoom.setLevel(hidden);
    HomePieceOfFurniture invisible = piece("ghost");
    invisible.setVisible(false);
    home.addPieceOfFurniture(invisible);

    List<Selectable> items = takeOnTheEventThread(home).items();

    assertEquals(Collections.singletonList(shownWall.getId()), idsOf(items), "G15: viewable items only");
  }

  @Test
  void labelsAndPolylinesShownIn3DAreSkippedAndCounted() throws Exception {
    Home home = new Home();
    Label label3D = new Label("3D", 0, 0);
    label3D.setPitch(0f);
    home.addLabel(label3D);
    home.addLabel(new Label("plan only", 0, 0));
    Polyline polyline3D = new Polyline(new float[][] {{0, 0}, {100, 0}});
    polyline3D.setVisibleIn3D(true);
    home.addPolyline(polyline3D);
    home.addPolyline(new Polyline(new float[][] {{0, 0}, {0, 100}}));
    home.addDimensionLine(new DimensionLine(0, 0, 100, 0, 10));
    home.addWall(new Wall(0, 0, 500, 0, 10, 250));

    HomeSnapshot snapshot = takeOnTheEventThread(home);

    assertEquals(2, snapshot.skippedItems(), "D1: the 3D label and the 3D polyline");
    assertEquals(1, snapshot.items().size(), "only the wall: no labels, polylines, dimension lines or compass");
    assertTrue(snapshot.items().get(0) instanceof Wall);
  }

  // ---- the name ----

  @Test
  void theHomeNameIsTheFileNameWithoutFolderOrExtension() throws Exception {
    Home saved = new Home();
    saved.setName("C:\\Users\\me\\Documents\\Maison d'été.sh3d");
    Home linux = new Home();
    linux.setName("/home/me/Maison d'été.SH3D");

    assertEquals("Maison d'été", takeOnTheEventThread(saved).homeName());
    assertEquals("Maison d'été", takeOnTheEventThread(linux).homeName());
    assertNull(takeOnTheEventThread(new Home()).homeName(), "a home never saved has no name");
  }

  @Test
  void theDisplayNameOfAPathIsTheSameWithoutASnapshot() {
    assertEquals("Villa", HomeSnapshot.displayName("C:\\homes\\Villa.sh3d"));
    assertNull(HomeSnapshot.displayName(null));
  }
}
