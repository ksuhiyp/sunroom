// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
// Derived from Sweet Home 3D (c) Space Mushrooms, GPL-2.0-or-later; see the citations below.
package sh3dgpu.exporter;

import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.Compass;
import com.eteks.sweethome3d.model.HomeTexture;
import com.eteks.sweethome3d.model.ObserverCamera;
import java.util.Calendar;
import java.util.GregorianCalendar;
import java.util.Locale;
import java.util.TimeZone;

/**
 * The sun and the sky of an export (G11, G12, T4, T5; docs/scene-contract.md section 7): where the sun stands for the
 * camera's date and time, whether it is up, and the sky mode: the home's sky texture for the virtual visitor when the
 * home has one, by day and at night; else the physical sky by day and none at night.
 *
 * <p>Sources ({@code PR:} is vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/PhotoRenderer.java,
 * {@code APR:} is vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/AbstractPhotoRenderer.java):
 * <ul>
 *   <li>the sun is placed for the camera's time converted to the compass's time zone (PR:522-523);</li>
 *   <li>{@code getSunDirection}, copied below (APR:278-285, package-private there), gives the direction in Java 3D
 *       axes; the contract frame C is {@code (d0, -d2, d1)} ({@link AxisConvention#directionToContract});</li>
 *   <li>the sun is on when its direction's y, which is {@code sin(elevation)}, is above TH-11, -0.075 (PR:525), so
 *       the cut-off is a sine and the sun stays on a little below the horizon;</li>
 *   <li>turbidity 6 (PR:531). SunFlow's own sun power (10, 40) and ambient occlusion are dropped: the engine's sun and
 *       sky run at gain 1 (docs/scene-contract.md section 7);</li>
 *   <li>the sky texture is the environment when the camera is the observer camera and the home has one (PR:218, 268),
 *       whatever the time: SunFlow shows it at night too. The sun is kept with it (the renderer adds it when it is on).
 *       The texture's light is {@code sky.textureGain} of config/tunables.json, measured against the physical sky;
 *       {@link SkyTexture} builds its map.</li>
 * </ul>
 */
public final class SunSky {
  /** The sky mode of the sky texture (G11), {@link SunSkyInfo#skyMode}. */
  public static final String TEXTURE_SKY = "texture";
  /** PR:531: SunFlow's sunsky turbidity, kept until the golden review (T5). */
  private static final double TURBIDITY = 6;
  private static final double GAIN = 1;
  private static final double MAX_LATITUDE_DEG = 90;
  private static final double MAX_LONGITUDE_DEG = 180;
  private static final double FULL_TURN_DEG = 360;

  private SunSky() {
  }

  /**
   * The sun and sky for the camera's time.
   *
   * @param compass the home's compass
   * @param camera the home's camera; its {@code getTime()} is milliseconds that read, in UTC, as the wall clock of the
   *     compass's time zone ({@link Camera#convertTimeToTimeZone})
   * @param skyTexture the home's sky texture, or null
   * @param lightColor the home's light colour, 0xRRGGBB (the sun's tint)
   * @param groundColor the ground colour, 0xRRGGBB (the sky's ground albedo)
   * @param config for TH-11 and {@code sky.textureGain}
   */
  public static SunSkyInfo compute(Compass compass, Camera camera, HomeTexture skyTexture, int lightColor,
                                   int groundColor, ExportConfig config) {
    String timeZone = compass.getTimeZone();
    long time = Camera.convertTimeToTimeZone(camera.getTime(), timeZone);   // PR:523
    float[] sunDirection = getSunDirection(compass, time);
    boolean enabled = sunDirection[1] > config.threshold("TH-11");   // PR:525
    double[] direction = AxisConvention.directionToContract(sunDirection[0], sunDirection[1], sunDirection[2]);
    boolean textured = camera instanceof ObserverCamera && skyTexture != null;   // PR:218, 268

    return new SunSkyInfo(
        clamp(Math.toDegrees(compass.getLatitude()), MAX_LATITUDE_DEG),
        clamp(Math.toDegrees(compass.getLongitude()), MAX_LONGITUDE_DEG),
        turnsToZeroThreeSixty(Math.toDegrees(compass.getNorthDirection())),
        timeZone,
        localDateTime(time, timeZone),
        enabled,
        direction,
        Math.toDegrees(compass.getSunElevation(time)),
        Math.toDegrees(compass.getSunAzimuth(time)),
        TURBIDITY,
        GAIN,
        LightUnits.homeLightColor(lightColor),
        textured ? TEXTURE_SKY : enabled ? "physical" : "none",
        AxisConvention.lin(groundColor),
        textured ? skyTexture.getXOffset() : 0,
        config.tunable("sky.textureGain"));
  }

  /**
   * Returns sun direction at a given <code>time</code>, in Java 3D axes. Source: {@code getSunDirection},
   * vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/AbstractPhotoRenderer.java:278-285 (author of the
   * original: Frederic Mantegazza); copied because it is package-private (CLAUDE.md rule 3).
   */
  private static float[] getSunDirection(Compass compass, long time) {
    float elevation = compass.getSunElevation(time);
    float azimuth = compass.getSunAzimuth(time);
    azimuth += compass.getNorthDirection() - Math.PI / 2f;
    return new float[] {(float) (Math.cos(azimuth) * Math.cos(elevation)),
                        (float) Math.sin(elevation),
                        (float) (Math.sin(azimuth) * Math.cos(elevation))};
  }

  /** A latitude or longitude within the schema's range: a float of pi / 2 is 90.0000043 degrees. */
  private static double clamp(double degrees, double limit) {
    return Math.max(-limit, Math.min(limit, degrees));
  }

  /** An angle in degrees as the schema's {@code northDirection_deg}, in [0, 360). */
  private static double turnsToZeroThreeSixty(double degrees) {
    return ((degrees % FULL_TURN_DEG) + FULL_TURN_DEG) % FULL_TURN_DEG;
  }

  /**
   * {@code time} (already converted to the compass's zone) as {@code YYYY-MM-DDTHH:MM:SS} on that zone's wall clock,
   * the schema's {@code localDateTime}.
   */
  private static String localDateTime(long time, String timeZone) {
    Calendar calendar = new GregorianCalendar(TimeZone.getTimeZone(timeZone));
    calendar.setTimeInMillis(time);
    return String.format(Locale.ROOT, "%04d-%02d-%02dT%02d:%02d:%02d", calendar.get(Calendar.YEAR),
        calendar.get(Calendar.MONTH) + 1, calendar.get(Calendar.DAY_OF_MONTH), calendar.get(Calendar.HOUR_OF_DAY),
        calendar.get(Calendar.MINUTE), calendar.get(Calendar.SECOND));
  }
}
