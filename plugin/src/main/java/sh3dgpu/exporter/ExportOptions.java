// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

import java.time.Instant;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;

/**
 * What the caller of an export decides, as opposed to what the home says: the image size asked for, the quality
 * preset and device, the exposure (GPU Photo's brightness), whether the ceiling lights are on (GPU Photo's Ceiling
 * lights box), and where the export comes from ({@code SH3D_render.source}). Plain data, immutable; the constructor
 * refuses what the contract cannot hold.
 */
public final class ExportOptions {
  /** The presets whose stops config/tunables.json holds. {@code custom} needs stops these options do not carry. */
  public static final List<String> PRESETS = Collections.unmodifiableList(Arrays.asList("draft", "standard", "high"));
  /** The schema's {@code quality.device}. */
  public static final List<String> DEVICES = Collections.unmodifiableList(Arrays.asList("auto", "gpu", "cpu"));
  /** The schema's largest image side. */
  public static final int MAX_IMAGE_SIDE = 16384;
  /** The schema's range of {@code imagePipeline.exposure_EV}, EV. */
  public static final double MIN_EXPOSURE_EV = -20;
  public static final double MAX_EXPOSURE_EV = 20;

  private final int width;
  private final int height;
  private final String preset;
  private final String device;
  private final boolean denoise;
  private final double exposureEv;
  private final boolean ceilingLights;
  private final String applicationVersion;
  private final String pluginVersion;
  private final Instant exportedAt;
  private final String homeName;

  /**
   * @param width the image width asked for, 1 to {@link #MAX_IMAGE_SIDE}
   * @param height the image height asked for, 1 to {@link #MAX_IMAGE_SIDE}; a fisheye or spherical lens changes it
   *     (TH-25)
   * @param preset one of {@link #PRESETS}
   * @param device one of {@link #DEVICES}
   * @param denoise whether the renderer denoises
   * @param exposureEv the image's exposure, EV, {@link #MIN_EXPOSURE_EV} to {@link #MAX_EXPOSURE_EV}: the offset on
   *     the automatic exposure ({@code imagePipeline.exposure_EV}; 0 for the automatic exposure itself)
   * @param ceilingLights whether SH3D's ceiling-light option is on for this export (T3): one sphere light per room with a
   *     visible ceiling ({@code lights.ceiling}, {@link CeilingLights}); off, none
   * @param applicationVersion SH3D's version as it reports it ({@code HomeController.getVersion()})
   * @param pluginVersion Sunroom's version
   * @param exportedAt when the export was asked for
   * @param homeName the home's name, or null for a home never saved
   * @throws IllegalArgumentException if a value is outside those ranges, or a required one is null
   */
  public ExportOptions(int width, int height, String preset, String device, boolean denoise, double exposureEv,
                       boolean ceilingLights, String applicationVersion, String pluginVersion, Instant exportedAt,
                       String homeName) {
    requireSide("width", width);
    requireSide("height", height);
    if (!PRESETS.contains(preset)) {
      throw new IllegalArgumentException("Preset '" + preset + "' is not one of " + PRESETS);
    }
    if (!DEVICES.contains(device)) {
      throw new IllegalArgumentException("Device '" + device + "' is not one of " + DEVICES);
    }
    if (!(exposureEv >= MIN_EXPOSURE_EV && exposureEv <= MAX_EXPOSURE_EV)) {   // NaN fails both
      throw new IllegalArgumentException("Exposure " + exposureEv + " EV is outside " + MIN_EXPOSURE_EV + ".."
          + MAX_EXPOSURE_EV);
    }
    if (applicationVersion == null || pluginVersion == null || exportedAt == null) {
      throw new IllegalArgumentException("applicationVersion, pluginVersion and exportedAt are required");
    }
    this.width = width;
    this.height = height;
    this.preset = preset;
    this.device = device;
    this.denoise = denoise;
    this.exposureEv = exposureEv;
    this.ceilingLights = ceilingLights;
    this.applicationVersion = applicationVersion;
    this.pluginVersion = pluginVersion;
    this.exportedAt = exportedAt;
    this.homeName = homeName;
  }

  private static void requireSide(String name, int side) {
    if (side < 1 || side > MAX_IMAGE_SIDE) {
      throw new IllegalArgumentException("Image " + name + " " + side + " is outside 1.." + MAX_IMAGE_SIDE);
    }
  }

  /** The image width asked for, in pixels. */
  public int width() {
    return width;
  }

  /** The image height asked for, in pixels (a fisheye or spherical lens replaces it, TH-25). */
  public int height() {
    return height;
  }

  /** {@code draft}, {@code standard} or {@code high}. */
  public String preset() {
    return preset;
  }

  /** {@code auto}, {@code gpu} or {@code cpu}. */
  public String device() {
    return device;
  }

  /** Whether the renderer denoises. */
  public boolean denoise() {
    return denoise;
  }

  /** The image's exposure, EV: the offset on the automatic exposure, 0 for the automatic exposure itself. */
  public double exposureEv() {
    return exposureEv;
  }

  /** Whether SH3D's ceiling-light option is on for this export: one soft light per room with a visible ceiling. */
  public boolean ceilingLights() {
    return ceilingLights;
  }

  /** SH3D's version as it reports it. */
  public String applicationVersion() {
    return applicationVersion;
  }

  /** Sunroom's version. */
  public String pluginVersion() {
    return pluginVersion;
  }

  /** When the export was asked for. */
  public Instant exportedAt() {
    return exportedAt;
  }

  /** The home's name, or null for a home never saved. */
  public String homeName() {
    return homeName;
  }
}
