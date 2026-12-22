// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import com.eteks.sweethome3d.model.Camera;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.Objects;

/**
 * What the points-of-view window asks of one batch ({@link PointsOfViewController#render}): the ticked views and the
 * settings every view is rendered with. Immutable. The size, quality and brightness are checked when the batch
 * starts, as {@link sh3dgpu.exporter.ExportOptions} checks them.
 */
public final class BatchSettings {
  /** The two image formats: PNG and JPEG, by their file extensions. */
  static final List<String> FORMATS = Collections.unmodifiableList(Arrays.asList("png", "jpg"));

  private final List<Camera> views;
  private final int width;
  private final int height;
  private final String preset;
  private final int customMinutes;
  private final boolean ceilingLights;
  private final double exposureEv;
  private final String format;

  /**
   * @param views the ticked views, in the list's order: the open home's own cameras
   *     ({@code Home.getStoredCameras()}), matched to the batch's copy of the home when the batch starts
   * @param width the image width asked for, as GPU Photo's size row gives it
   * @param height the image height asked for; a Fisheye or Spherical view's image takes its lens's shape
   * @param preset one of {@link sh3dgpu.exporter.ExportOptions#PRESETS}, or
   *     {@link sh3dgpu.exporter.ExportOptions#CUSTOM}
   * @param customMinutes Custom's time budget per view; read only when {@code preset} is Custom
   * @param ceilingLights the Ceiling lights box (the export only, never the home)
   * @param exposureEv the brightness, EV: the offset on the automatic exposure
   * @param format {@code png} or {@code jpg}
   * @throws IllegalArgumentException if {@code format} is neither
   */
  public BatchSettings(List<Camera> views, int width, int height, String preset, int customMinutes,
                       boolean ceilingLights, double exposureEv, String format) {
    this.views = Collections.unmodifiableList(new ArrayList<Camera>(Objects.requireNonNull(views, "views")));
    this.width = width;
    this.height = height;
    this.preset = Objects.requireNonNull(preset, "preset");
    this.customMinutes = customMinutes;
    this.ceilingLights = ceilingLights;
    this.exposureEv = exposureEv;
    if (!FORMATS.contains(format)) {
      throw new IllegalArgumentException("Format '" + format + "' is not one of " + FORMATS);
    }
    this.format = format;
  }

  /** The ticked views, in order; unmodifiable. */
  public List<Camera> views() {
    return views;
  }

  public int width() {
    return width;
  }

  public int height() {
    return height;
  }

  public String preset() {
    return preset;
  }

  public int customMinutes() {
    return customMinutes;
  }

  public boolean ceilingLights() {
    return ceilingLights;
  }

  public double exposureEv() {
    return exposureEv;
  }

  /** {@code png} or {@code jpg}: the images' file extension. */
  public String format() {
    return format;
  }
}
