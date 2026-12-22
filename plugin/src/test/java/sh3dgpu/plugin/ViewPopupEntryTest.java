// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.plugin;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.eteks.sweethome3d.io.DefaultUserPreferences;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.plugin.PluginAction;
import com.eteks.sweethome3d.swing.ResourceAction;
import com.eteks.sweethome3d.swing.SwingTools;
import com.eteks.sweethome3d.viewcontroller.HomeController;
import com.eteks.sweethome3d.viewcontroller.HomeView;
import com.eteks.sweethome3d.viewcontroller.View;
import com.eteks.sweethome3d.viewcontroller.ViewFactory;
import java.awt.Component;
import java.awt.event.ActionEvent;
import java.lang.reflect.Proxy;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.EnumSet;
import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;
import javax.swing.AbstractAction;
import javax.swing.Action;
import javax.swing.JMenuItem;
import javax.swing.JPanel;
import javax.swing.JPopupMenu;
import javax.swing.SwingUtilities;
import javax.swing.Timer;
import javax.swing.event.PopupMenuEvent;
import javax.swing.event.PopupMenuListener;
import org.junit.jupiter.api.Test;
import sh3dgpu.plugin.ViewPopupEntry.Match;

/**
 * GPU Photo… and GPU photos at points of view… in the 3D view's right-click menu (BL-079, BL-082). The menus here are built the way HomePane builds the 3D
 * view's (vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/swing/HomePane.java:3544-3550: a separator, Create
 * photo…, Create photos at points of view…, Create video…, a separator, Export to OBJ format…, then
 * SwingTools.hideDisabledMenuItems), each item wrapping its action in SH3D's own ResourceAction.PopupMenuItemAction
 * (HomePane.addActionToPopupMenu, :1462-1470). Menus are built, never shown, so this runs headless.
 */
class ViewPopupEntryTest {
  private static final String EXPORT_TO_OBJ = "Export to OBJ format\u2026";
  private static final String GPU_PHOTO = "GPU Photo\u2026";
  private static final String POINTS_OF_VIEW = "GPU photos at points of view\u2026";
  private static final String SEPARATOR = "-";

  /** HomePane:3544-3550 on top of a first item: Create photo… to Create video…, a separator, Export to OBJ… */
  private static JPopupMenu sh3dsPopup(Action exportToObj) {
    JPopupMenu menu = new JPopupMenu();
    menu.add(new JMenuItem("Modify 3D view\u2026"));
    menu.addSeparator();
    menu.add(new ResourceAction.PopupMenuItemAction(namedAction("Create photo\u2026")));
    menu.add(new ResourceAction.PopupMenuItemAction(namedAction("Create photos at points of view\u2026")));
    menu.add(new ResourceAction.PopupMenuItemAction(namedAction("Create video\u2026")));
    menu.addSeparator();
    if (exportToObj != null) {
      menu.add(new ResourceAction.PopupMenuItemAction(exportToObj));
    }
    SwingTools.hideDisabledMenuItems(menu);
    return menu;
  }

  private static Action namedAction(String name) {
    return new AbstractAction(name) {
      @Override
      public void actionPerformed(ActionEvent ev) {
      }
    };
  }

  private static PluginAction gpuPhoto(AtomicInteger executions) {
    return pluginAction(GPU_PHOTO, executions);
  }

  private static PluginAction pointsOfView(AtomicInteger executions) {
    return pluginAction(POINTS_OF_VIEW, executions);
  }

  /** The two items as the plug-in gives them: GPU Photo…, then GPU photos at points of view…. */
  private static List<PluginAction> both() {
    return Arrays.asList(gpuPhoto(new AtomicInteger()), pointsOfView(new AtomicInteger()));
  }

  private static PluginAction pluginAction(String name, AtomicInteger executions) {
    PluginAction action = new PluginAction() {
      @Override
      public void execute() {
        executions.incrementAndGet();
      }
    };
    action.putPropertyValue(PluginAction.Property.NAME, name);
    action.setEnabled(true);
    return action;
  }

  /** What the user reads down the menu: each item's text, a separator as "-". */
  private static List<String> labels(JPopupMenu menu) {
    List<String> labels = new ArrayList<String>();
    for (Component component : menu.getComponents()) {
      labels.add(component instanceof JMenuItem ? ((JMenuItem) component).getText() : SEPARATOR);
    }
    return labels;
  }

  /** What the user sees down the menu once SH3D's visibility listener has run, as it does when the popup opens. */
  private static List<String> visibleLabels(JPopupMenu menu) {
    for (PopupMenuListener listener : menu.getPopupMenuListeners()) {
      listener.popupMenuWillBecomeVisible(new PopupMenuEvent(menu));
    }
    List<String> labels = new ArrayList<String>();
    for (Component component : menu.getComponents()) {
      if (component.isVisible()) {
        labels.add(component instanceof JMenuItem ? ((JMenuItem) component).getText() : SEPARATOR);
      }
    }
    return labels;
  }

  /** The item that was added for {@code action}, found by its own client property value. */
  private static JMenuItem itemOf(JPopupMenu menu, PluginAction action) {
    for (Component component : menu.getComponents()) {
      if (component instanceof JMenuItem
          && ((JMenuItem) component).getClientProperty(ViewPopupEntry.CLIENT_PROPERTY) == action) {
        return (JMenuItem) component;
      }
    }
    return null;
  }

  @Test
  void bothItemsGoAboveExportToObjInOrder() {
    Action exportToObj = namedAction(EXPORT_TO_OBJ);
    JPopupMenu menu = sh3dsPopup(exportToObj);
    AtomicInteger photos = new AtomicInteger();
    AtomicInteger batches = new AtomicInteger();
    PluginAction gpuPhoto = gpuPhoto(photos);
    PluginAction pointsOfView = pointsOfView(batches);

    assertTrue(ViewPopupEntry.install(menu, exportToObj, Arrays.asList(gpuPhoto, pointsOfView)));

    assertEquals(Arrays.asList("Modify 3D view\u2026", SEPARATOR, "Create photo\u2026",
        "Create photos at points of view\u2026", "Create video\u2026", SEPARATOR, GPU_PHOTO, POINTS_OF_VIEW, SEPARATOR,
        EXPORT_TO_OBJ), labels(menu));
    itemOf(menu, gpuPhoto).doClick(0);
    assertEquals(1, photos.get(), "the item runs its plug-in action");
    assertEquals(0, batches.get());
    itemOf(menu, pointsOfView).doClick(0);
    assertEquals(1, batches.get(), "the item runs its plug-in action");
    assertEquals(1, photos.get());
  }

  @Test
  void aSecondInstallAddsNothing() {
    Action exportToObj = namedAction(EXPORT_TO_OBJ);
    JPopupMenu menu = sh3dsPopup(exportToObj);
    List<PluginAction> actions = both();

    assertTrue(ViewPopupEntry.install(menu, exportToObj, actions));
    List<String> once = labels(menu);
    assertTrue(ViewPopupEntry.install(menu, exportToObj, actions));

    assertEquals(once, labels(menu));
  }

  /** Review Focus 5: an SH3D whose menu has no Export to OBJ item (a later version, or another build). */
  @Test
  void appendsAtTheEndWhenExportToObjIsMissing() {
    JPopupMenu menu = sh3dsPopup(null);

    assertTrue(ViewPopupEntry.install(menu, namedAction(EXPORT_TO_OBJ), both()));

    assertEquals(Arrays.asList("Modify 3D view\u2026", SEPARATOR, "Create photo\u2026",
        "Create photos at points of view\u2026", "Create video\u2026", SEPARATOR, SEPARATOR, GPU_PHOTO,
        POINTS_OF_VIEW), labels(menu));
    assertEquals(Arrays.asList("Modify 3D view\u2026", SEPARATOR, "Create photo\u2026",
        "Create photos at points of view\u2026", "Create video\u2026", SEPARATOR, GPU_PHOTO, POINTS_OF_VIEW),
        visibleLabels(menu), "SH3D's visibility listener hides the doubled separator");
  }

  @Test
  void appendsAtTheEndWhenTheViewHasNoExportToObjAction() {
    JPopupMenu menu = sh3dsPopup(null);

    assertTrue(ViewPopupEntry.install(menu, null, both()));

    assertEquals(Arrays.asList(GPU_PHOTO, POINTS_OF_VIEW),
        labels(menu).subList(labels(menu).size() - 2, labels(menu).size()));
  }

  /**
   * How an item is told to be Export to OBJ: by its action (never, in SH3D's own menu: the item holds a decorator),
   * by being the decorator that wraps it, or by its text.
   */
  @Test
  void anItemIsExportToObjByItsActionByTheWrapperAroundItOrByItsText() {
    Action exportToObj = namedAction(EXPORT_TO_OBJ);

    JMenuItem plain = new JMenuItem(exportToObj);
    JMenuItem wrapped = new JMenuItem(new ResourceAction.PopupMenuItemAction(exportToObj));
    JMenuItem renamedCopy = new JMenuItem(namedAction(EXPORT_TO_OBJ));
    JMenuItem other = new JMenuItem(namedAction("Create video\u2026"));
    JMenuItem wrapperOfAnother = new JMenuItem(new ResourceAction.PopupMenuItemAction(namedAction("Create video\u2026")));

    assertEquals(EnumSet.of(Match.IDENTITY, Match.NAME), ViewPopupEntry.matches(plain, exportToObj));
    assertEquals(EnumSet.of(Match.WRAPPER, Match.NAME), ViewPopupEntry.matches(wrapped, exportToObj));
    assertEquals(EnumSet.of(Match.NAME), ViewPopupEntry.matches(renamedCopy, exportToObj));
    assertEquals(EnumSet.noneOf(Match.class), ViewPopupEntry.matches(other, exportToObj));
    assertEquals(EnumSet.noneOf(Match.class), ViewPopupEntry.matches(wrapperOfAnother, exportToObj));
    assertEquals(EnumSet.noneOf(Match.class), ViewPopupEntry.matches(wrapped, null));
    assertNull(exportToObj.getValue("sunroom.probe"), "the probe leaves the action as it found it");
  }

  @Test
  void eachItemFollowsItsActionsEnabledState() {
    Action exportToObj = namedAction(EXPORT_TO_OBJ);
    JPopupMenu menu = sh3dsPopup(exportToObj);
    PluginAction gpuPhoto = gpuPhoto(new AtomicInteger());
    PluginAction pointsOfView = pointsOfView(new AtomicInteger());
    pointsOfView.setEnabled(false);   // a home with no saved points of view
    ViewPopupEntry.install(menu, exportToObj, Arrays.asList(gpuPhoto, pointsOfView));
    JMenuItem item = itemOf(menu, gpuPhoto);
    assertTrue(item.isEnabled());
    assertFalse(itemOf(menu, pointsOfView).isEnabled());
    assertEquals(shown(GPU_PHOTO, SEPARATOR), visibleLabels(menu));

    pointsOfView.setEnabled(true);
    assertEquals(shown(GPU_PHOTO, POINTS_OF_VIEW, SEPARATOR), visibleLabels(menu));

    gpuPhoto.setEnabled(false);
    assertFalse(item.isEnabled());
    assertEquals(shown(POINTS_OF_VIEW, SEPARATOR), visibleLabels(menu));

    pointsOfView.setEnabled(false);
    assertEquals(shown(), visibleLabels(menu),
        "both disabled, SH3D hides the items and their separator, and the menu reads as before");

    gpuPhoto.setEnabled(true);
    gpuPhoto.putPropertyValue(PluginAction.Property.NAME, "GPU Photo (renamed)");
    assertTrue(item.isEnabled());
    assertEquals("GPU Photo (renamed)", item.getText(), "the item's name follows the action's NAME");
    assertEquals(shown("GPU Photo (renamed)", SEPARATOR), visibleLabels(menu));
  }

  /** SH3D's popup as seen, with {@code added} between its last separator and Export to OBJ. */
  private static List<String> shown(String... added) {
    List<String> labels = new ArrayList<String>(Arrays.asList("Modify 3D view\u2026", SEPARATOR, "Create photo\u2026",
        "Create photos at points of view\u2026", "Create video\u2026", SEPARATOR));
    labels.addAll(Arrays.asList(added));
    labels.add(EXPORT_TO_OBJ);
    return labels;
  }

  /** The 3D view the controller holds is a component with no popup menu (as when SH3D did not build one). */
  @Test
  void aViewWithoutAPopupMenuIsNotAnError() throws Exception {
    View3D view3D = new View3D();
    HomeController controller = controllerOf(view3D);
    List<PluginAction> actions = both();

    assertFalse(ViewPopupEntry.installNow(controller, actions), "nothing to install into, and no exception");
    Timer timer = ViewPopupEntry.installLater(controller, actions, 3, 5);
    waitUntilStopped(timer);

    assertNull(view3D.getComponentPopupMenu(), "no popup menu was made for a view that has none");
    assertFalse(timer.isRunning(), "the timer gave up after its tries");
  }

  @Test
  void aControllerWithoutAViewOfTheThreeDViewIsNotAnError() throws Exception {
    HomeController controller = controllerOf(null);

    assertFalse(ViewPopupEntry.installNow(controller, both()));
    waitUntilStopped(ViewPopupEntry.installLater(controller, both(), 3, 5));
  }

  @Test
  void noHomeControllerIsNotAnError() {
    // PluginLoadingIT loads the plug-in with none
    ViewPopupEntry.installLater(null, gpuPhoto(new AtomicInteger()), pointsOfView(new AtomicInteger()));
    assertFalse(ViewPopupEntry.installNow(null, both()));
  }

  /** SH3D builds the popup in HomePane's constructor, which may come after the plug-in's first try. */
  @Test
  void installsOnceThePopupAppears() throws Exception {
    View3D view3D = new View3D();
    HomeController controller = controllerOf(view3D);
    Timer timer = ViewPopupEntry.installLater(controller, both(), 200, 5);

    Thread.sleep(40);   // some tries find no popup
    JPopupMenu menu = sh3dsPopup(null);
    SwingUtilities.invokeAndWait(() -> view3D.setComponentPopupMenu(menu));
    waitUntilStopped(timer);

    assertSame(menu, view3D.getComponentPopupMenu());
    assertEquals(POINTS_OF_VIEW, labels(menu).get(labels(menu).size() - 1), "installed, and no more tries after it");
    assertEquals(1, labels(menu).stream().filter(GPU_PHOTO::equals).count());
  }

  // ---- fakes: a HomeController whose 3D view is a plain component ----

  /** A 3D view that is a component, as SH3D's HomeComponent3D is. */
  private static final class View3D extends JPanel implements View {
  }

  /**
   * A controller whose ViewFactory makes {@code view3D} for the 3D view and, for the home view, one that is not a
   * component (so it has no action map: the view has no Export to OBJ action); no other view is made (a home with
   * no plan view, as SH3D allows).
   */
  private static HomeController controllerOf(View view3D) {
    HomeView homeView = (HomeView) Proxy.newProxyInstance(HomeView.class.getClassLoader(),
        new Class<?>[] {HomeView.class}, (proxy, method, arguments) -> defaultValue(method.getReturnType()));
    ViewFactory factory = (ViewFactory) Proxy.newProxyInstance(ViewFactory.class.getClassLoader(),
        new Class<?>[] {ViewFactory.class}, (proxy, method, arguments) -> {
          if (method.getName().equals("createView3D")) {
            return view3D;
          }
          if (method.getName().equals("createHomeView")) {
            return homeView;
          }
          return defaultValue(method.getReturnType());   // the plan view and the others: none, as with no plan
        });
    return new HomeController(new Home(), new DefaultUserPreferences(), factory);
  }

  private static Object defaultValue(Class<?> type) {
    if (type == boolean.class) {
      return false;
    }
    if (type == int.class) {
      return 0;
    }
    if (type == long.class) {
      return 0L;
    }
    if (type == float.class) {
      return 0f;
    }
    if (type == double.class) {
      return 0d;
    }
    return null;
  }

  private static void waitUntilStopped(Timer timer) throws InterruptedException {
    long limit = System.nanoTime() + 5_000_000_000L;
    while (timer.isRunning()) {
      assertTrue(System.nanoTime() < limit, "the timer gives up after its tries");
      Thread.sleep(5);
    }
  }
}
