// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.plugin;

import com.eteks.sweethome3d.plugin.PluginAction;
import com.eteks.sweethome3d.viewcontroller.HomeController;
import com.eteks.sweethome3d.viewcontroller.HomeView;
import java.awt.Component;
import java.awt.event.ActionEvent;
import java.util.Arrays;
import java.util.EnumSet;
import java.util.List;
import javax.swing.AbstractAction;
import javax.swing.Action;
import javax.swing.JComponent;
import javax.swing.JMenuItem;
import javax.swing.JPopupMenu;
import javax.swing.Timer;
import sh3dgpu.sidecar.PluginLog;

/**
 * "GPU Photo…" and "GPU photos at points of view…" in the 3D view's right-click menu (BL-079, BL-082), as their own
 * group directly above "Export to OBJ format…", with SH3D untouched. SH3D builds that menu in HomePane's constructor
 * and gives it no plug-in hook, so the plug-in reaches into it: it finds the menu on the 3D view component and inserts
 * its items.
 *
 * <p>SH3D's menu (vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/swing/HomePane.java:3544-3550) ends with a
 * separator, Create photo…, Create photos at points of view…, Create video…, a separator, Export to OBJ format…, and
 * then {@code SwingTools.hideDisabledMenuItems}, a listener that hides each disabled item and each separator with
 * nothing visible between it and the one before when the popup opens. Each new item follows its plug-in action's {@code
 * ENABLED}, so a disabled action's item is hidden (the points-of-view item of a home with no saved views), and with
 * both disabled so is the separator after them, leaving the menu as it was. The popup is set on the 3D view component
 * after the items are added (HomePane.java:3555), and the plug-in is asked for its actions before or while HomePane is
 * built, so {@link #installLater} tries until the menu is there.
 */
final class ViewPopupEntry {
  /**
   * The client property of each item this class adds, holding the item's own plug-in action: how a second install
   * finds them.
   */
  static final String CLIENT_PROPERTY = "sunroom.action";
  /** How often, and how many times, {@link #installLater} looks for the menu: 40 tries 250 ms apart, 10 s. */
  private static final int TRIES = 40;
  private static final int INTERVAL_MS = 250;
  /** The key {@link #wraps} puts on an action and takes off again. */
  private static final String PROBE_KEY = "sunroom.probe";

  /** How an item of SH3D's menu can be told to be Export to OBJ. */
  enum Match {
    /** The item's action is the action of the view's action map. */
    IDENTITY,
    /** The item's action is a decorator around it (SH3D's {@code ResourceAction.PopupMenuItemAction}). */
    WRAPPER,
    /** The item's text is the action's {@code Action.NAME}. */
    NAME
  }

  private ViewPopupEntry() {
  }

  /**
   * Looks for the 3D view's popup menu every 250 ms, at most 40 times, and installs the two items when it is there; no
   * menu in the end is no error and no item. On the event thread (the timer's).
   */
  static void installLater(HomeController homeController, PluginAction gpuPhoto, PluginAction pointsOfView) {
    installLater(homeController, Arrays.asList(gpuPhoto, pointsOfView), TRIES, INTERVAL_MS);
  }

  /**
   * As {@link #installLater(HomeController, PluginAction, PluginAction)}, with the items' actions in order, the tries
   * and their interval given; the timer.
   */
  static Timer installLater(HomeController homeController, List<PluginAction> actions, int tries, int intervalMs) {
    if (homeController == null) {   // a plug-in loaded with no home controller (the integration test's)
      return null;
    }
    int[] left = {tries};
    Timer timer = new Timer(intervalMs, null);
    timer.addActionListener(ev -> {
      boolean done;
      try {
        done = installNow(homeController, actions);
      } catch (RuntimeException failure) {   // a missing menu entry must never disturb SH3D
        PluginLog.session().failure("GPU Photo could not add its entries to the 3D view's menu", failure);
        done = true;
      }
      if (done || --left[0] <= 0) {
        timer.stop();
      }
    });
    timer.start();
    return timer;
  }

  /** One try: installs the items when the 3D view is a component with a popup menu; returns whether it did. */
  static boolean installNow(HomeController homeController, List<PluginAction> actions) {
    if (homeController == null) {
      return false;
    }
    Object view3D = homeController.getHomeController3D().getView();
    if (!(view3D instanceof JComponent)) {
      return false;
    }
    JPopupMenu menu = ((JComponent) view3D).getComponentPopupMenu();
    return menu != null && install(menu, exportToObj(homeController), actions);
  }

  /**
   * Puts an item for each of {@code actions}, in order, then one separator, directly above the Export to OBJ item of
   * {@code menu} (the item of {@code exportToObj}), or a separator and the items at its end when no item is Export to
   * OBJ. Does nothing when the items are there already. Returns whether they are in the menu.
   */
  static boolean install(JPopupMenu menu, Action exportToObj, List<PluginAction> actions) {
    if (!hasItem(menu)) {
      int exportIndex = indexOfExportToObj(menu, exportToObj);
      if (exportIndex < 0) {
        menu.addSeparator();
      }
      int at = exportIndex >= 0 ? exportIndex : menu.getComponentCount();
      for (PluginAction action : actions) {
        JMenuItem item = new JMenuItem(new PluginActionAdapter(action));
        item.putClientProperty(CLIENT_PROPERTY, action);
        menu.insert(item, at++);
      }
      if (exportIndex >= 0) {
        menu.insert(new JPopupMenu.Separator(), at);
      }
    }
    return hasItem(menu);
  }

  /** How {@code item} is Export to OBJ, none of the ways when it is not (or when {@code exportToObj} is null). */
  static EnumSet<Match> matches(JMenuItem item, Action exportToObj) {
    EnumSet<Match> matches = EnumSet.noneOf(Match.class);
    if (exportToObj == null) {
      return matches;
    }
    Action itemAction = item.getAction();
    if (itemAction == exportToObj) {
      matches.add(Match.IDENTITY);
    } else if (itemAction != null && wraps(itemAction, exportToObj)) {
      matches.add(Match.WRAPPER);
    }
    Object name = exportToObj.getValue(Action.NAME);
    if (name != null && name.equals(item.getText())) {
      matches.add(Match.NAME);
    }
    return matches;
  }

  /**
   * Whether {@code outer} passes its values through to {@code inner}, as SH3D's menu item decorators do for every key
   * but a few (ResourceAction.java:243-352): a key put on {@code inner} reads back on {@code outer}. The decorator's
   * field is private, so this asks the action instead of the class; the key is taken off again.
   */
  private static boolean wraps(Action outer, Action inner) {
    Object before = inner.getValue(PROBE_KEY);
    Object probe = new Object();
    inner.putValue(PROBE_KEY, probe);
    try {
      return outer.getValue(PROBE_KEY) == probe;
    } finally {
      inner.putValue(PROBE_KEY, before);
    }
  }

  private static int indexOfExportToObj(JPopupMenu menu, Action exportToObj) {
    for (int i = 0; i < menu.getComponentCount(); i++) {
      if (menu.getComponent(i) instanceof JMenuItem
          && !matches((JMenuItem) menu.getComponent(i), exportToObj).isEmpty()) {
        return i;
      }
    }
    return -1;
  }

  private static boolean hasItem(JPopupMenu menu) {
    for (Component component : menu.getComponents()) {
      if (component instanceof JComponent && ((JComponent) component).getClientProperty(CLIENT_PROPERTY) != null) {
        return true;
      }
    }
    return false;
  }

  /** The Export to OBJ action of the home view's action map (HomePane.java:558), or null. */
  private static Action exportToObj(HomeController homeController) {
    Object view = homeController.getView();
    return view instanceof JComponent
        ? ((JComponent) view).getActionMap().get(HomeView.ActionType.EXPORT_TO_OBJ)
        : null;
  }

  /** A Swing action for the plug-in action: its name and enabled state follow the plug-in action's, it runs it. */
  private static final class PluginActionAdapter extends AbstractAction {
    private final PluginAction action;

    PluginActionAdapter(PluginAction action) {
      super((String) action.getPropertyValue(PluginAction.Property.NAME));
      this.action = action;
      setEnabled(action.isEnabled());
      action.addPropertyChangeListener(ev -> {
        if (PluginAction.Property.ENABLED.name().equals(ev.getPropertyName())) {
          setEnabled(action.isEnabled());
        } else if (PluginAction.Property.NAME.name().equals(ev.getPropertyName())) {
          putValue(Action.NAME, action.getPropertyValue(PluginAction.Property.NAME));
        }
      });
    }

    @Override
    public void actionPerformed(ActionEvent ev) {
      action.execute();
    }
  }
}
