// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.plugin;

import com.eteks.sweethome3d.plugin.Plugin;
import com.eteks.sweethome3d.plugin.PluginAction;

/**
 * Entry point named in ApplicationPlugin.properties. SH3D creates one instance per open
 * home and adds the returned actions to its menus: GPU Photo… and Export Render Scene….
 */
public class GpuRenderPlugin extends Plugin {
  @Override
  public PluginAction[] getActions() {
    return new PluginAction[] {new GpuPhotoAction(this), new ExportSceneAction(this)};
  }
}
