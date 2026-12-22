// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.plugin;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static sh3dgpu.WinTestKit.LABELS;
import static sh3dgpu.WinTestKit.onEdt;
import static sh3dgpu.WinTestKit.pluginFile;
import static sh3dgpu.WinTestKit.smallHome;
import static sh3dgpu.WinTestKit.waitUntil;

import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.plugin.HomePluginController;
import com.eteks.sweethome3d.plugin.Plugin;
import com.eteks.sweethome3d.plugin.PluginAction;
import com.eteks.sweethome3d.plugin.PluginManager;
import com.eteks.sweethome3d.swing.SwingViewFactory;
import com.eteks.sweethome3d.viewcontroller.HomeView;
import java.awt.Component;
import java.awt.Window;
import java.net.URL;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Collections;
import java.util.EnumSet;
import java.util.List;
import javax.swing.Action;
import javax.swing.JComponent;
import javax.swing.JMenuItem;
import javax.swing.JPopupMenu;
import javax.swing.event.PopupMenuEvent;
import javax.swing.event.PopupMenuListener;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import sh3dgpu.WinTestKit.TestApplication;
import sh3dgpu.plugin.ViewPopupEntry.Match;
import sh3dgpu.sidecar.SunroomFolders;
import sh3dgpu.ui.GpuPhotoDialog;

/**
 * GPU Photo… and GPU photos at points of view… in the 3D view's right-click menu of SH3D's real HomePane (BL-079,
 * BL-082), built through the plug-in machinery
 * as SH3D builds it: {@code PluginManager}, {@code HomePluginController}, {@code SwingViewFactory}. The plug-in's
 * first {@code getActions()} starts the timer that finds the menu; the home's view is built after it, so the first
 * tries find no menu. Opening the dialog writes no job folder, remembered quality or {@code plugin.log} into the
 * user's own Sunroom folder: {@code tools/windows_test.sh} sets {@code sunroom.jobs} and {@code sunroom.settings} to
 * the stage folder, and the test asserts it. A click does not render, so no job folder is written at all. It is not
 * all of the folder: the dialog's renderer client appends to the user's real {@code renderer-stderr.log} and a Support
 * file window would read the real {@code logs} folder (BL-201: no property points those at the stage yet).
 */
class ViewPopupEntryWinTest {
  /** The wait for the menu: the plug-in's own tries last 10 s. */
  private static final double MENU_LIMIT_S = 15;

  @Test
  @Tag("BL-079")
  void theThreeDViewsMenuOpensGpuPhoto() throws Exception {
    assertTheTestsOwnFolders();
    PluginManager manager = new PluginManager(new URL[] {pluginFile()});
    Home home = smallHome(null);
    TestApplication application = onEdt(TestApplication::new);
    HomePluginController controller = onEdt(() -> {
      application.addHome(home);
      return new HomePluginController(home, application, new SwingViewFactory(), null, manager);
    });
    GpuPhotoDialog dialog = null;
    try {
      PluginAction gpuPhoto = onEdt(() -> {
        List<Plugin> plugins = controller.getPlugins();
        assertEquals(1, plugins.size(), "the plugin SH3D loads");
        for (PluginAction action : plugins.get(0).getActions()) {   // the first call starts the menu timer
          if (LABELS.getString("GPU_PHOTO.NAME").equals(action.getPropertyValue(PluginAction.Property.NAME))) {
            return action;
          }
        }
        throw new AssertionError("no GPU Photo action");
      });
      Thread.sleep(600);   // two tries find no home view, so no menu, and give no error
      JComponent homePane = (JComponent) onEdt(controller::getView);   // HomePane builds the 3D view's popup menu
      JComponent view3D = (JComponent) onEdt(() -> controller.getHomeController3D().getView());
      Action exportToObj = homePane.getActionMap().get(HomeView.ActionType.EXPORT_TO_OBJ);
      assertNotNull(exportToObj, "HomePane's Export to OBJ action");

      waitUntil("GPU Photo... in the 3D view's popup menu", MENU_LIMIT_S, () -> onEdt(() -> {
        JPopupMenu popup = view3D.getComponentPopupMenu();
        return popup != null && indexOfGpuPhoto(popup) >= 0;
      }));

      JPopupMenu popup = onEdt(view3D::getComponentPopupMenu);
      JMenuItem item = onEdt(() -> {
        JMenuItem found = (JMenuItem) popup.getComponent(indexOfGpuPhoto(popup));
        int at = popup.getComponentIndex(found);
        assertTrue(popup.getComponent(at - 1) instanceof JPopupMenu.Separator, "a separator above the item");
        assertTrue(popup.getComponent(at - 2) instanceof JMenuItem, "Create video... above that separator");
        assertEquals(LABELS.getString("POINTS_OF_VIEW.NAME"), ((JMenuItem) popup.getComponent(at + 1)).getText(),
            "GPU photos at points of view... under GPU Photo...");
        assertTrue(popup.getComponent(at + 2) instanceof JPopupMenu.Separator, "a separator below the two items");
        assertTrue(popup.getComponent(at + 3) instanceof JMenuItem, "Export to OBJ format... below it");
        return found;
      });
      assertEquals(LABELS.getString("GPU_PHOTO.NAME"), onEdt(item::getText));
      JMenuItem export = (JMenuItem) onEdt(() -> popup.getComponent(popup.getComponentIndex(item) + 3));
      EnumSet<Match> matches = onEdt(() -> ViewPopupEntry.matches(export, exportToObj));
      System.out.printf("Export to OBJ format... in SH3D 7.6.1's 3D view menu is found by %s (item text \"%s\", "
          + "its action is a %s, the action map's is a %s)%n", matches, onEdt(export::getText),
          onEdt(() -> export.getAction().getClass().getName()), exportToObj.getClass().getName());
      assertEquals(EnumSet.of(Match.WRAPPER, Match.NAME), matches,
          "SH3D wraps the action map's action in a PopupMenuItemAction, which has the action's text");

      assertSh3dsListenerKeepsTheItemWhenEnabledAndHidesItWhenNot(popup, item, gpuPhoto);

      onEdt(() -> {
        item.doClick(0);   // as the user's click on the menu item
        return null;
      });
      dialog = onEdt(ViewPopupEntryWinTest::theOpenDialog);
      assertNotNull(dialog, "one GPU Photo dialog opened");
    } finally {
      GpuPhotoDialog opened = dialog;
      onEdt(() -> {
        if (opened != null) {
          opened.close();
        }
        application.deleteHome(home);   // what SH3D does when the home is closed: the plug-in is destroyed
        return null;
      });
    }
  }

  /** The item of the saved views is in the menu from the start and shown only while the home has one (design §5.1). */
  @Test
  @Tag("BL-082")
  void thePointsOfViewItemShowsOnceAViewIsStored() throws Exception {
    assertTheTestsOwnFolders();
    PluginManager manager = new PluginManager(new URL[] {pluginFile()});
    Home home = smallHome(null);
    TestApplication application = onEdt(TestApplication::new);
    HomePluginController controller = onEdt(() -> {
      application.addHome(home);
      return new HomePluginController(home, application, new SwingViewFactory(), null, manager);
    });
    try {
      onEdt(() -> controller.getPlugins().get(0).getActions());   // the first call starts the menu timer
      onEdt(controller::getView);
      JComponent view3D = (JComponent) onEdt(() -> controller.getHomeController3D().getView());
      waitUntil("GPU Photo... in the 3D view's popup menu", MENU_LIMIT_S, () -> onEdt(() -> {
        JPopupMenu popup = view3D.getComponentPopupMenu();
        return popup != null && indexOfGpuPhoto(popup) >= 0;
      }));

      onEdt(() -> {
        JPopupMenu popup = view3D.getComponentPopupMenu();
        JMenuItem item = (JMenuItem) popup.getComponent(indexOfGpuPhoto(popup) + 1);
        assertEquals(LABELS.getString("POINTS_OF_VIEW.NAME"), item.getText());
        willBecomeVisible(popup);
        assertFalse(item.isVisible(), "hidden on a home with no saved views");
        Camera view = home.getObserverCamera().clone();
        view.setName("Kitchen");
        home.setStoredCameras(Collections.singletonList(view));
        willBecomeVisible(popup);
        assertTrue(item.isVisible(), "shown once a view is stored");
        home.setStoredCameras(Collections.<Camera>emptyList());
        willBecomeVisible(popup);
        assertFalse(item.isVisible(), "hidden again when the last view is deleted");
        return null;
      });
    } finally {
      onEdt(() -> {
        application.deleteHome(home);
        return null;
      });
    }
  }

  /** SH3D's own listener (HomePane.java:3550) runs when the popup opens: the new item is shown only when enabled. */
  private static void assertSh3dsListenerKeepsTheItemWhenEnabledAndHidesItWhenNot(JPopupMenu popup, JMenuItem item,
                                                                                   PluginAction gpuPhoto)
      throws Exception {
    onEdt(() -> {
      assertTrue(gpuPhoto.isEnabled());
      willBecomeVisible(popup);
      assertTrue(item.isVisible(), "an enabled GPU Photo... is shown");
      int at = popup.getComponentIndex(item);
      assertFalse(popup.getComponent(at + 1).isVisible(), "the home has no saved views");
      assertTrue(popup.getComponent(at + 2).isVisible(), "and the separator below is shown");
      gpuPhoto.setEnabled(false);
      willBecomeVisible(popup);
      assertFalse(item.isVisible(), "a disabled GPU Photo... is hidden");
      assertFalse(popup.getComponent(at + 2).isVisible(), "and so is the separator below it");
      gpuPhoto.setEnabled(true);
      willBecomeVisible(popup);
      assertTrue(item.isVisible(), "an enabled GPU Photo... is shown again");
      return null;
    });
  }

  private static void willBecomeVisible(JPopupMenu popup) {
    for (PopupMenuListener listener : popup.getPopupMenuListeners()) {
      listener.popupMenuWillBecomeVisible(new PopupMenuEvent(popup));
    }
  }

  /** The index of the first item {@link ViewPopupEntry} added in {@code popup}, GPU Photo…, or -1. */
  private static int indexOfGpuPhoto(JPopupMenu popup) {
    for (int i = 0; i < popup.getComponentCount(); i++) {
      Component component = popup.getComponent(i);
      if (component instanceof JComponent
          && ((JComponent) component).getClientProperty(ViewPopupEntry.CLIENT_PROPERTY) != null) {
        return i;
      }
    }
    return -1;
  }

  /** The one GPU Photo dialog that is open (displayable); fails if there is none or more than one. */
  private static GpuPhotoDialog theOpenDialog() {
    List<GpuPhotoDialog> open = new ArrayList<GpuPhotoDialog>();
    for (Window window : Window.getWindows()) {
      if (window instanceof GpuPhotoDialog && window.isDisplayable()) {
        open.add((GpuPhotoDialog) window);
      }
    }
    assertEquals(1, open.size(), "open GPU Photo dialogs");
    return open.get(0);
  }

  /** GPU Photo writes into the stage folder only: never into the user's own Sunroom folder. */
  private static void assertTheTestsOwnFolders() {
    Path userRoot = SunroomFolders.root(System.getenv(), System.getProperty("user.home")).toAbsolutePath();
    for (String property : new String[] {SunroomFolders.JOBS_PROPERTY, SunroomFolders.SETTINGS_PROPERTY}) {
      String value = System.getProperty(property);
      assertNotNull(value, "tools/windows_test.sh sets -D" + property);
      assertFalse(Paths.get(value).toAbsolutePath().startsWith(userRoot),
          value + " is not in the user's Sunroom folder " + userRoot);
    }
  }
}
