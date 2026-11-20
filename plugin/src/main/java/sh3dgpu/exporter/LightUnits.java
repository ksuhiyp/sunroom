// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
// Derived from Sweet Home 3D (c) Space Mushrooms, GPL-2.0-or-later; see the citation below.
package sh3dgpu.exporter;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * The one place SH3D's unit-less light power becomes watts, and the one place a light colour is normalised to the
 * default home light colour (CLAUDE.md rule 6; docs/scene-contract.md section 8, "Lights and power conversion").
 * The unit is watts of an equivalent incandescent bulb at a fixed luminous efficacy (60 W is 798 lm); the renderer
 * derives lumens and candela from it, never the other way round.
 *
 * <p>The scale constants come from config/tunables.json through {@link ExportConfig} ({@code lightUnits.*}); the
 * class loads them once. SunFlow's own formulas are the model (v1 keeps SunFlow's relative brightness):
 * a point source has radiance {@code 5 P^2 / r^2 * colour * home light colour}
 * (vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/PhotoRenderer.java:1420-1428, {@code PR:} below),
 * which emits {@code 20 pi^2 P^2 c h} whatever its radius, so the contract gives every source {@code kPoint_W * P^2}.
 * A mesh light (T2) is a one-sided triangle mesh of radiance {@code 32 P^2 * diffuse * home light colour}
 * (PR:788-790, 1216-1222), which emits {@code 32 pi P^2 d h A}: in proportion to its area, so the contract gives it
 * {@code kPoint_W * P^2 * A / aRef_m2}, {@code aRef_m2} being the area at which a white mesh light equals a white point
 * source. SH3D's ceiling light (T3) is a 20 cm sphere per room of radiance
 * {@code sqrt(area) / 3 * ceiling light colour / 0xD0 * home light colour / 255} (PR:347-353), which emits in
 * proportion to the square root of the room's area: the contract gives each room
 * {@code kCeilingFactor * kPoint_W * sqrt(area)}, as one soft light over its outline.
 */
public final class LightUnits {
  /**
   * One channel of SH3D's default home light colour, {@code 0xD0D0D0}
   * (vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/model/HomeEnvironment.java:99): the colour at which the
   * contract's light colours and the sun tint are 1.
   */
  private static final int DEFAULT_LIGHT_CHANNEL = 0xD0;
  /** The contract's name for the model of this class; the schema requires exactly this constant. */
  private static final String CALIBRATION_MODEL = "sunflow-parity-v1";

  private static final float DEFAULT_LIGHT_CHANNEL_LINEAR = AxisConvention.lin(DEFAULT_LIGHT_CHANNEL / 255f);

  /** Loaded on first use, so a missing config fails where the constants are needed. */
  private static final class Constants {
    static final ExportConfig CONFIG = ExportConfig.load();
    static final double K_POINT_W = CONFIG.tunable("lightUnits.kPoint_W");
    static final double A_REF_M2 = CONFIG.tunable("lightUnits.aRef_m2");
    static final double K_CEILING_W_PER_M = CONFIG.tunable("lightUnits.kCeilingFactor") * K_POINT_W;
    static final double EFFICACY_LM_PER_W = CONFIG.tunable("lightUnits.luminousEfficacy_lm_per_W");
  }

  private LightUnits() {
  }

  /** The power in watts of one point source of a light of SH3D power {@code power} (0 to 1): {@code kPoint_W * P^2}. */
  public static double pointPower_W(float power) {
    return Constants.K_POINT_W * power * power;
  }

  /**
   * The power in watts of the light-source shapes of a light of SH3D power {@code power} (0 to 1) that emit over
   * {@code area_m2} square metres (T2): {@code kPoint_W * P^2 * area / aRef_m2}. Proportional to the area, so a lamp's
   * power is the same whether its emitting area is one mesh light or several.
   */
  public static double meshPower_W(float power, double area_m2) {
    return Constants.K_POINT_W * power * power * area_m2 / Constants.A_REF_M2;
  }

  /**
   * The power in watts of the ceiling light of a room of {@code area_m2} square metres (T3):
   * {@code K_CEILING * sqrt(area)}, {@code K_CEILING = kCeilingFactor * kPoint_W} (SunFlow's {@code sqrt(area) / 3},
   * PR:347). A room of several outlines shares it among them by area.
   */
  public static double ceilingPower_W(double area_m2) {
    return Constants.K_CEILING_W_PER_M * Math.sqrt(area_m2);
  }

  /**
   * A ceiling light's linear colour, 1 = white at SH3D's default colours:
   * {@code lin(ceiling light colour) / lin(0xD0) * lin(home light colour) / lin(0xD0)} per channel (T3; PR:349-351
   * divides the ceiling light colour by 0xD0 too). May exceed 1.
   *
   * @param ceilingLightColor the home's ceiling light colour, 0xRRGGBB ({@code HomeEnvironment.getCeillingLightColor})
   * @param homeLightColor the home's light colour, 0xRRGGBB
   */
  public static float[] ceilingColor(int ceilingLightColor, int homeLightColor) {
    float[] ceiling = homeLightColor(ceilingLightColor);   // lin(c) / lin(0xD0), the same normalisation
    float[] home = homeLightColor(homeLightColor);
    return new float[] {ceiling[0] * home[0], ceiling[1] * home[1], ceiling[2] * home[2]};
  }

  /**
   * A mesh light's linear colour, 1 = white under the default home light colour:
   * {@code lin(d) * lin(home light colour) / lin(0xD0)} per channel (T2). May exceed 1.
   *
   * @param diffuseLinear the light-source shape's diffuse colour (PR:778-787), already linear; not changed
   * @param homeLightColor the home's light colour, 0xRRGGBB
   */
  public static float[] meshColor(float[] diffuseLinear, int homeLightColor) {
    float[] home = homeLightColor(homeLightColor);
    return new float[] {diffuseLinear[0] * home[0], diffuseLinear[1] * home[1], diffuseLinear[2] * home[2]};
  }

  /**
   * A point source's linear colour, 1 = white under the default home light colour:
   * {@code lin(source) * lin(home light colour) / lin(0xD0)} per channel (T1). May exceed 1.
   *
   * @param sourceColor the light source's colour, 0xRRGGBB
   * @param homeLightColor the home's light colour, 0xRRGGBB
   */
  public static float[] pointColor(int sourceColor, int homeLightColor) {
    float[] source = AxisConvention.lin(sourceColor);
    float[] home = homeLightColor(homeLightColor);
    return new float[] {source[0] * home[0], source[1] * home[1], source[2] * home[2]};
  }

  /**
   * The home light colour as the contract's {@code homeLightColor} and the sun's tint: {@code lin(c) / lin(0xD0)} per
   * channel, so SH3D's default 0xD0D0D0 is (1, 1, 1).
   */
  public static float[] homeLightColor(int lightColor) {
    float[] linear = AxisConvention.lin(lightColor);
    return new float[] {
      linear[0] / DEFAULT_LIGHT_CHANNEL_LINEAR,
      linear[1] / DEFAULT_LIGHT_CHANNEL_LINEAR,
      linear[2] / DEFAULT_LIGHT_CHANNEL_LINEAR
    };
  }

  /**
   * The candela of a glTF {@code KHR_lights_punctual} point light of a source with the given power: the source's
   * lumens ({@code power_W * efficacy}) spread over a sphere, {@code power_W * efficacy * m / 4 pi}, where
   * {@code m} is the largest channel of the colour (the glTF colour is the colour divided by {@code m}).
   *
   * @param power_W the source's power from {@link #pointPower_W}
   * @param maxChannel the largest channel of {@link #pointColor}
   */
  public static double pointIntensity_cd(double power_W, double maxChannel) {
    return power_W * Constants.EFFICACY_LM_PER_W * maxChannel / (4 * Math.PI);
  }

  /**
   * The {@code lights.calibration} block of the JSON: the constants of this export, under the schema's keys in the
   * schema's order. {@code kCeiling_W_per_m} is {@code kCeilingFactor * kPoint_W}.
   */
  public static Map<String, Object> calibration() {
    Map<String, Object> calibration = new LinkedHashMap<String, Object>();
    calibration.put("model", CALIBRATION_MODEL);
    calibration.put("kPoint_W", Constants.K_POINT_W);
    calibration.put("aRef_m2", Constants.A_REF_M2);
    calibration.put("kCeiling_W_per_m", Constants.K_CEILING_W_PER_M);
    calibration.put("luminousEfficacy_lm_per_W", Constants.EFFICACY_LM_PER_W);
    return calibration;
  }
}
