// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.plugin;

import com.eteks.sweethome3d.plugin.Plugin;
import com.eteks.sweethome3d.plugin.PluginAction;
import java.awt.EventQueue;

/**
 * Entry point named in ApplicationPlugin.properties. SH3D creates one instance per open
 * home and adds the returned actions to its menus: GPU Photo… and Export Render Scene…. GPU Photo… is also put in the
 * 3D view's right-click menu, above Export to OBJ format… ({@link ViewPopupEntry}, BL-079).
 * When the home closes, SH3D calls {@link #destroy()}, which closes the home's GPU Photo dialog
 * (a running job is stopped, Review Focus 1).
 */
public class GpuRenderPlugin extends Plugin {
  /** Made by the first {@link #getActions()}: SH3D sets the class loader they need after construction. */
  private volatile GpuPhotoAction gpuPhoto;
  private volatile PluginAction[] actions;

  @Override
  public PluginAction[] getActions() {
    if (actions == null) {
      gpuPhoto = new GpuPhotoAction(this);
      actions = new PluginAction[] {gpuPhoto, new ExportSceneAction(this)};
      ViewPopupEntry.installLater(getHomeController(), gpuPhoto);
    }
    return actions.clone();
  }

  /** The home is closing (SH3D 7.6.1 PluginManager:359-368): closes its GPU Photo dialog on the event thread. */
  @Override
  public void destroy() {
    GpuPhotoAction action = gpuPhoto;
    if (action == null) {
      return;
    }
    if (EventQueue.isDispatchThread()) {
      action.closeDialog();
    } else {
      EventQueue.invokeLater(action::closeDialog);
    }
  }
}
