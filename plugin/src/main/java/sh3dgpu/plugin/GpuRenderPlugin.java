// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.plugin;

import com.eteks.sweethome3d.plugin.Plugin;
import com.eteks.sweethome3d.plugin.PluginAction;
import java.awt.EventQueue;
import sh3dgpu.sidecar.PluginLog;

/**
 * Entry point named in ApplicationPlugin.properties. SH3D creates one instance per open
 * home and adds the returned actions to its menus: GPU Photo…, GPU photos at points of view… and Export Render
 * Scene…. The first two are also put in the 3D view's right-click menu, above Export to OBJ format…
 * ({@link ViewPopupEntry}, BL-079, BL-082).
 * When the home closes, SH3D calls {@link #destroy()}, which closes the home's two windows
 * (a running job or batch is stopped, Review Focus 1).
 */
public class GpuRenderPlugin extends Plugin {
  /** Made by the first {@link #getActions()}: SH3D sets the class loader they need after construction. */
  private volatile GpuPhotoAction gpuPhoto;
  private volatile PointsOfViewAction pointsOfView;
  private volatile PluginAction[] actions;

  @Override
  public PluginAction[] getActions() {
    if (actions == null) {
      gpuPhoto = new GpuPhotoAction(this);
      pointsOfView = new PointsOfViewAction(this);
      actions = new PluginAction[] {gpuPhoto, pointsOfView, new ExportSceneAction(this)};
      ViewPopupEntry.installLater(getHomeController(), gpuPhoto, pointsOfView);
    }
    return actions.clone();
  }

  /** The home is closing (SH3D 7.6.1 PluginManager:359-368): closes its two windows on the event thread. */
  @Override
  public void destroy() {
    if (actions == null) {
      return;
    }
    Runnable close = () -> closeBoth(gpuPhoto::closeDialog, pointsOfView::destroy);
    if (EventQueue.isDispatchThread()) {
      close.run();
    } else {
      EventQueue.invokeLater(close);
    }
  }

  /** Runs both, so that a window that fails to close never keeps the other open and its batch running. */
  static void closeBoth(Runnable first, Runnable second) {
    for (Runnable close : new Runnable[] {first, second}) {
      try {
        close.run();
      } catch (RuntimeException | Error failure) {
        PluginLog.session().failure("A Sunroom window could not be closed with its home", failure);
      }
    }
  }
}
