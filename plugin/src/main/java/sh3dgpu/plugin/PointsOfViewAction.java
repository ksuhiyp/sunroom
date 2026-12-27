// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.plugin;

import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.plugin.Plugin;
import com.eteks.sweethome3d.plugin.PluginAction;
import com.eteks.sweethome3d.viewcontroller.HomeController;
import java.awt.EventQueue;
import java.beans.PropertyChangeListener;
import java.text.MessageFormat;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.ResourceBundle;
import javax.swing.JOptionPane;
import sh3dgpu.exporter.ExportConfig;
import sh3dgpu.exporter.HomeSnapshot;
import sh3dgpu.exporter.SceneExporter;
import sh3dgpu.install.RendererSetup;
import sh3dgpu.sidecar.PluginLog;
import sh3dgpu.ui.ImageSaver;
import sh3dgpu.ui.PointsOfViewController;
import sh3dgpu.ui.PointsOfViewDialog;

/**
 * "GPU photos at points of view\u2026" in the Tools menu and the 3D view's right-click menu (BL-082, design section
 * 5.1): opens the home's window, or brings it to the front, one per home. It is enabled exactly while the home has
 * saved points of view, as SH3D's own action is
 * (vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/viewcontroller/HomeController.java:1237-1244). Each opening
 * builds a new window and a new {@link PointsOfViewController}, wired as {@link GpuPhotoAction} wires GPU Photo: the
 * same renderer, worker, job folders and remembered quality. {@link GpuRenderPlugin#destroy()} calls
 * {@link #destroy()} when the home closes.
 */
final class PointsOfViewAction extends PluginAction {
  private static final String BUNDLE = "sh3dgpu.plugin.package";
  private static final String PREFIX = "POINTS_OF_VIEW";
  private static final String TITLE = PREFIX + ".title";
  private static final String OPEN_FAILED = PREFIX + ".openFailed";
  private static final String UNSAVED_HOME = "GPU_PHOTO.unsavedHome";
  /** The labels this action reads itself, beside the menu properties {@code PluginAction} reads (see its test). */
  static final List<String> LABEL_KEYS =
      Collections.unmodifiableList(Arrays.asList(TITLE, OPEN_FAILED, UNSAVED_HOME));

  private final Plugin plugin;
  private final PropertyChangeListener viewsListener;
  /** This home's open window, or null. Event thread only. */
  private PointsOfViewDialog window;

  /** Called on the Swing event thread, where the home's saved views are read. */
  PointsOfViewAction(Plugin plugin) {
    super(BUNDLE, PREFIX, plugin.getPluginClassLoader(), !plugin.getHome().getStoredCameras().isEmpty());
    this.plugin = plugin;
    Home home = plugin.getHome();
    viewsListener = event -> setEnabled(!home.getStoredCameras().isEmpty());
    home.addPropertyChangeListener(Home.Property.STORED_CAMERAS, viewsListener);
  }

  /** Called by SH3D on the Swing event thread. */
  @Override
  public void execute() {
    if (window != null && window.isDisplayable()) {
      window.setVisible(true);
      window.toFront();
      return;
    }
    window = null;
    ResourceBundle labels = ResourceBundle.getBundle(BUNDLE, Locale.getDefault(), plugin.getPluginClassLoader());
    try {
      window = open(labels);
    } catch (Throwable failure) {   // out of memory included: it must reach the user, and SH3D must keep running
      PluginLog.session().failure("GPU photos at points of view could not open", failure);
      String name = HomeSnapshot.displayName(plugin.getHome().getName());
      JOptionPane.showMessageDialog(GpuPhotoAction.homeWindow(plugin),
          MessageFormat.format(labels.getString(OPEN_FAILED), PluginLog.describe(failure)),
          MessageFormat.format(labels.getString(TITLE), name != null ? name : labels.getString(UNSAVED_HOME)),
          JOptionPane.ERROR_MESSAGE);
    }
  }

  /** Closes this home's window, if open: its controller stops a running batch. Event thread. */
  void closeWindow() {
    if (window != null) {
      window.close();
      window = null;
    }
  }

  /** The home is closing: stops following its saved views and closes its window. Event thread. */
  void destroy() {
    plugin.getHome().removePropertyChangeListener(Home.Property.STORED_CAMERAS, viewsListener);
    closeWindow();
  }

  /** Builds the window and its controller, opens the controller (it asks for the renderer's hello), shows it. */
  private PointsOfViewDialog open(ResourceBundle labels) {
    Home home = plugin.getHome();
    HomeController homeController = plugin.getHomeController();
    ExportConfig config = ExportConfig.load();
    String version = plugin.getVersion() != null ? plugin.getVersion() : "";
    PointsOfViewDialog opened = new PointsOfViewDialog(GpuPhotoAction.homeWindow(plugin), home, homeController,
        config, labels, GpuPhotoAction.qualityMemory());
    try {
      RendererSetup setup = RendererSetup.session();
      PointsOfViewController controller = new PointsOfViewController(home, homeController.getVersion(), version,
          setup.renderer(), setup, SceneExporter::export, GpuPhotoAction.jobFolders(config), EventQueue::invokeLater,
          GpuPhotoAction.Worker.INSTANCE, System::nanoTime, config, labels,
          (png, target, panorama) -> ImageSaver.saveFile(png, target, config, panorama), opened);
      opened.attach(controller);
      controller.open();
      opened.setVisible(true);
      return opened;
    } catch (RuntimeException | Error failure) {
      opened.close();
      throw failure;
    }
  }
}
