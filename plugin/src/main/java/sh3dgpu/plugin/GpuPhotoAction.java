// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.plugin;

import com.eteks.sweethome3d.plugin.Plugin;
import com.eteks.sweethome3d.plugin.PluginAction;
import com.eteks.sweethome3d.viewcontroller.HomeController;
import java.awt.Component;
import java.text.MessageFormat;
import java.util.Locale;
import java.util.ResourceBundle;
import javax.swing.JOptionPane;

/**
 * "GPU Photo…" in the Tools menu (AC-03-1). Phase 0 skeleton: it only confirms the plugin
 * is installed and shows the Java runtime SH3D is using. The render dialog comes in Phase 1.
 */
final class GpuPhotoAction extends PluginAction {
  private static final String BUNDLE = "sh3dgpu.plugin.package";
  private static final String PREFIX = "GPU_PHOTO";

  private final Plugin plugin;

  GpuPhotoAction(Plugin plugin) {
    super(BUNDLE, PREFIX, plugin.getPluginClassLoader(), true);
    this.plugin = plugin;
  }

  /** Called by SH3D on the Swing event thread. */
  @Override
  public void execute() {
    ResourceBundle labels = ResourceBundle.getBundle(BUNDLE, Locale.getDefault(), this.plugin.getPluginClassLoader());
    String message = MessageFormat.format(labels.getString(PREFIX + ".notReadyMessage"),
        this.plugin.getVersion(),
        System.getProperty("java.version"), System.getProperty("java.vendor"),
        System.getProperty("os.name"), System.getProperty("os.arch"));
    JOptionPane.showMessageDialog(parentComponent(), message,
        labels.getString(PREFIX + ".notReadyTitle"), JOptionPane.INFORMATION_MESSAGE);
  }

  private Component parentComponent() {
    HomeController controller = this.plugin.getHomeController();
    Object view = controller != null ? controller.getView() : null;
    return view instanceof Component ? (Component)view : null;
  }
}
