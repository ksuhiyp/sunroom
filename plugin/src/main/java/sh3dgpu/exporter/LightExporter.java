// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
// Derived from Sweet Home 3D (c) Space Mushrooms, GPL-2.0-or-later; see the citations below.
package sh3dgpu.exporter;

import com.eteks.sweethome3d.model.HomeLight;
import com.eteks.sweethome3d.model.Level;
import com.eteks.sweethome3d.model.LightSource;
import java.util.ArrayList;
import java.util.List;
import javax.media.j3d.Transform3D;
import javax.vecmath.Point3f;

/**
 * The point lights of an export (T1, G15, G16, G19; docs/scene-contract.md section 8): one {@link PointSource} per
 * light source of each light that SH3D's photo renderer would turn into a SunFlow sphere light.
 *
 * <p>Sources ({@code PR:} is vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/PhotoRenderer.java):
 * <ul>
 *   <li>a light is exported only if its power is above 0 (PR:364; AC-11-1), it has no light-source material names
 *       (PR:365; those lights emit from their shapes, G16) and its level is viewable and visible
 *       (PR:366-367; G15);</li>
 *   <li>every source of a light gets the light's full power (PR:1410-1413), here {@link LightUnits#pointPower_W}
 *       in place of SunFlow's {@code 5 P^2 / r^2} radiance (PR:1420-1428);</li>
 *   <li>the source's radius is its diameter times the light's width over 2, else 3.25 cm (PR:1440-1444);</li>
 *   <li>the source's location in the light's normalised model space is {@code (x - 0.5, z - 0.5, 0.5 - y)}
 *       (PR:1446-1448; G19), placed in the world by a {@link LightTransformSource} (G17).</li>
 * </ul>
 * Two guards keep the values in the contract's ranges where SH3D's model allows more: a power above 1 (SH3D's dialog
 * stops at 100 %, a file or plugin may not) counts as 1, and a source whose radius is not positive (a diameter of 0)
 * gets the default radius; SunFlow's radiance {@code 5 P^2 / r^2} has no meaning at {@code r = 0}.
 */
public final class LightExporter {
  /**
   * PR:1442-1443: the radius in centimetres of a source without a diameter, "compatible with most lights available
   * before version 3.0".
   */
  private static final float DEFAULT_SOURCE_RADIUS_CM = 3.25f;
  /** The contract's largest {@code sh3dPower}: SH3D's 100 %. */
  private static final float MAX_POWER = 1f;
  private static final double CM_PER_M = 100;

  private LightExporter() {
  }

  /**
   * The point sources of {@code lights}, in the order of the lights and of their sources.
   *
   * <p>Counted in {@code report}: {@code G15.skippedLights}, a light of a level that is not viewable and visible;
   * {@code G16.lightsWithoutPointSources}, a light with light-source material names; {@code G17.unplacedSources}, a
   * source whose light the transform source could not place; {@code T1.clampedPowers}, a light whose power above 1
   * was taken as 1; {@code T1.defaultedRadii}, a source whose radius was not positive. A light that is off (power 0)
   * is not counted.
   *
   * @param lights the home's lights, including those in furniture groups
   * @param homeLightColor the home's light colour, 0xRRGGBB
   * @param transforms places each source in the world
   */
  public static List<PointSource> export(List<HomeLight> lights, int homeLightColor, LightTransformSource transforms,
                                         ExportReport report) {
    List<PointSource> points = new ArrayList<PointSource>();
    for (HomeLight light : lights) {
      if (!(light.getPower() > 0f)) {
        continue;
      }
      Level level = light.getLevel();
      if (level != null && !level.isViewableAndVisible()) {
        report.add("G15", "skippedLights", 1);
        continue;
      }
      if (light.getLightSourceMaterialNames().length > 0) {
        report.add("G16", "lightsWithoutPointSources", 1);
        continue;
      }
      float power = sh3dPower(light, report);
      LightSource[] sources = light.getLightSources();
      for (int i = 0; i < sources.length; i++) {
        PointSource point = export(light, power, i, sources[i], homeLightColor, transforms, report);
        if (point == null) {
          report.add("G17", "unplacedSources", 1);
        } else {
          points.add(point);
        }
      }
    }
    return points;
  }

  /**
   * The SH3D power an export gives a light that is on, point sources and mesh lights (T2) alike: its power, or 1 for a
   * power above 1, counted once per call, {@code T1.clampedPowers}.
   */
  static float sh3dPower(HomeLight light, ExportReport report) {
    float power = light.getPower();
    if (power > MAX_POWER) {
      report.add("T1", "clampedPowers", 1);
      power = MAX_POWER;
    }
    return power;
  }

  private static PointSource export(HomeLight light, float power, int sourceIndex, LightSource source,
                                    int homeLightColor, LightTransformSource transforms, ExportReport report) {
    Transform3D transform = transforms.sourceTransform(light, source);
    if (transform == null) {
      return null;
    }
    float radiusCm = radiusCm(light, source);
    if (!(radiusCm > 0) || Float.isInfinite(radiusCm)) {
      report.add("T1", "defaultedRadii", 1);
      radiusCm = DEFAULT_SOURCE_RADIUS_CM;
    }
    Point3f location = normalizedLocation(source);
    transform.transform(location);
    return new PointSource(light.getId(), sourceIndex,
        AxisConvention.toContract(location.x, location.y, location.z),
        radiusCm / CM_PER_M,
        LightUnits.pointPower_W(power),
        LightUnits.pointColor(source.getColor(), homeLightColor),
        power);
  }

  /**
   * The radius of a light source in centimetres. Source: {@code getLightSourceRadius},
   * vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/PhotoRenderer.java:1440-1444 (private there).
   */
  static float radiusCm(HomeLight light, LightSource lightSource) {
    return lightSource.getDiameter() != null
        ? lightSource.getDiameter() * light.getWidth() / 2
        : DEFAULT_SOURCE_RADIUS_CM;
  }

  /**
   * The location of a light source in the light's normalised model space: the unit box centred on the origin, in
   * Java 3D axes. Source: {@code getNormalizedLightSourceLocation},
   * vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/PhotoRenderer.java:1446-1448 (private there).
   */
  static Point3f normalizedLocation(LightSource lightSource) {
    return new Point3f(lightSource.getX() - 0.5f, lightSource.getZ() - 0.5f, 0.5f - lightSource.getY());
  }
}
