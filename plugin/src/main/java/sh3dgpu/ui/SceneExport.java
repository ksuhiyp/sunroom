// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import java.io.IOException;
import java.nio.file.Path;
import sh3dgpu.exporter.ExportOptions;
import sh3dgpu.exporter.HomeSnapshot;
import sh3dgpu.exporter.ScenePackage;

/**
 * How {@link GpuPhotoController} turns a snapshot into a scene package: {@code SceneExporter::export} in SH3D (ruling
 * R-P2), a fake in tests. Called on the controller's worker, never on the Swing event thread.
 */
public interface SceneExport {
  /**
   * Writes the package of {@code snapshot} into {@code folder}.
   *
   * @throws IOException if a file cannot be written
   */
  ScenePackage export(HomeSnapshot snapshot, ExportOptions options, Path folder) throws IOException;
}
