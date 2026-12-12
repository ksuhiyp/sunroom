// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.exporter;

/**
 * The compass, sun and sky of an export (docs/scene-contract.md section 7), computed by {@link SunSky#compute}:
 * what {@code SH3D_render.environment} is written from, apart from the ground node, which only the scene exporter
 * knows. Directions are in the contract frame C; colours are linear.
 *
 * <p>Plain data, no Java 3D. The arrays are not copied; nobody changes them after the info is computed.
 */
public final class SunSkyInfo {
  private final double latitudeDeg;
  private final double longitudeDeg;
  private final double northDirectionDeg;
  private final String timeZone;
  private final String localDateTime;
  private final boolean sunEnabled;
  private final double[] direction;
  private final double elevationDeg;
  private final double azimuthDeg;
  private final double turbidity;
  private final double gain;
  private final float[] tint;
  private final String skyMode;
  private final float[] groundAlbedo;
  private final double skyTextureXOffset;
  private final double skyTextureGain;

  /** Built by {@link SunSky} only. */
  SunSkyInfo(double latitudeDeg, double longitudeDeg, double northDirectionDeg, String timeZone, String localDateTime,
             boolean sunEnabled, double[] direction, double elevationDeg, double azimuthDeg, double turbidity,
             double gain, float[] tint, String skyMode, float[] groundAlbedo, double skyTextureXOffset,
             double skyTextureGain) {
    this.latitudeDeg = latitudeDeg;
    this.longitudeDeg = longitudeDeg;
    this.northDirectionDeg = northDirectionDeg;
    this.timeZone = timeZone;
    this.localDateTime = localDateTime;
    this.sunEnabled = sunEnabled;
    this.direction = direction;
    this.elevationDeg = elevationDeg;
    this.azimuthDeg = azimuthDeg;
    this.turbidity = turbidity;
    this.gain = gain;
    this.tint = tint;
    this.skyMode = skyMode;
    this.groundAlbedo = groundAlbedo;
    this.skyTextureXOffset = skyTextureXOffset;
    this.skyTextureGain = skyTextureGain;
  }

  /** The compass's latitude in degrees, within -90 to 90. */
  public double latitudeDeg() {
    return latitudeDeg;
  }

  /** The compass's longitude in degrees, within -180 to 180. */
  public double longitudeDeg() {
    return longitudeDeg;
  }

  /** The compass's north direction in degrees, in [0, 360). */
  public double northDirectionDeg() {
    return northDirectionDeg;
  }

  /** The compass's time zone id, for example {@code Asia/Amman}. */
  public String timeZone() {
    return timeZone;
  }

  /** The camera's date and time as the compass's time zone's wall clock, {@code YYYY-MM-DDTHH:MM:SS}. */
  public String localDateTime() {
    return localDateTime;
  }

  /** True if the sun lights the scene: {@code sin(elevation) > TH-11} (G12). */
  public boolean sunEnabled() {
    return sunEnabled;
  }

  /** The unit vector from the scene towards the sun, in C: x, y, z. Not a copy. */
  public double[] direction() {
    return direction;
  }

  /** The sun's elevation above the horizon in degrees, as SH3D's compass computes it. */
  public double elevationDeg() {
    return elevationDeg;
  }

  /**
   * The sun's azimuth in degrees as SH3D's compass computes it: clockwise from true north, before the compass's
   * north direction turns it into the plan's frame (the {@link #direction} has it applied).
   */
  public double azimuthDeg() {
    return azimuthDeg;
  }

  /** The sun's and sky's turbidity: {@code sky.sunTurbidity} of config/tunables.json, the cited clear sky's 2.8. */
  public double turbidity() {
    return turbidity;
  }

  /** The sun's gain: 1, the physical sun at full strength. */
  public double gain() {
    return gain;
  }

  /** The sun's linear colour tint, {@code lin(home light colour) / lin(0xD0)}: 1 at SH3D's default. Not a copy. */
  public float[] tint() {
    return tint;
  }

  /** The home light colour as the contract's {@code homeLightColor}: the same number as {@link #tint}. Not a copy. */
  public float[] homeLightColor() {
    return tint;
  }

  /**
   * {@code texture} for the observer camera when the home has a sky texture (G11), by day and at night; else
   * {@code physical} by day, {@code none} at night.
   */
  public String skyMode() {
    return skyMode;
  }

  /** The ground's linear colour, which the physical sky uses as its ground albedo. Not a copy. */
  public float[] groundAlbedo() {
    return groundAlbedo;
  }

  /** The sky texture's X offset, a fraction of its width, with the {@code texture} sky mode; else 0. */
  public double skyTextureXOffset() {
    return skyTextureXOffset;
  }

  /** {@code sky.textureGain} of config/tunables.json: the sky texture's light, what the JSON's texture gain is. */
  public double skyTextureGain() {
    return skyTextureGain;
  }
}
