// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
// Derived from Sweet Home 3D (c) Space Mushrooms, GPL-2.0-or-later; see the citations below.
package sh3dgpu.exporter;

import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.Level;
import com.eteks.sweethome3d.model.Room;
import com.eteks.sweethome3d.model.Wall;
import java.awt.geom.Area;
import java.awt.geom.GeneralPath;
import java.awt.geom.PathIterator;
import java.awt.geom.Point2D;
import java.util.ArrayList;
import java.util.List;

/**
 * The ceiling-light option (T3, AC-19-1; docs/scene-contract.md section 8): SunFlow's own light. SH3D's photo renderer
 * puts a sphere light of radius 20 cm at the centre of each room, 25 cm under the ceiling
 * (vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/PhotoRenderer.java:301-358, {@code PR:} below), and so
 * does this: {@link CeilingSphere}s, one per room, whatever its outline. Plain model objects and
 * {@code java.awt.geom}, no Java 3D. Sources under vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/:
 * <ul>
 *   <li>none when the ceiling light colour is not above 0 (the home's {@code getCeillingLightColor}, PR:302-303, or
 *       the colour the caller passes: {@link #colorWithTheOptionOn} for GPU Photo's ticked box);</li>
 *   <li>a room is lit when its ceiling is visible and its level is null or viewable and visible (PR:305-308);</li>
 *   <li>the sphere's centre is {@code room.getXCenter()}, {@code room.getYCenter()} (PR:309-310, 352): the middle of the
 *       bounds of the room's points, which for an L-shaped room can fall outside its floor, where the sphere goes all
 *       the same, at the height of the ceiling there;</li>
 *   <li>the ceiling's height is PR's, the top of the room's level, or on the last level the height of the wall point
 *       closest to the room's centre ({@link #ceilingHeight}, PR:309-345, copied), less {@code ceilingLight.
 *       belowCeiling_m} (25 cm, PR:352), and the radius is {@code ceilingLight.radius_m} (20 cm, PR:353), both from
 *       config/tunables.json;</li>
 *   <li>the power is {@link LightUnits#ceilingPower_W} of the room's area. That area is {@code Room.getArea()} (PR:347)
 *       for every room but one whose outline goes round a region twice, which {@code getArea} counts twice
 *       ({@code model/Room.java:701-702}) and here counts once: the area the room's points enclose, as
 *       {@code model/Room.java:698-700} and the 3D view ({@code j3d/Room3D.java:326}) take it, holes taken out;</li>
 *   <li>the colour is {@link LightUnits#ceilingColor} of the ceiling light colour and the home's light colour
 *       (PR:348-351).</li>
 * </ul>
 * Each sphere's position is in the contract frame C ({@link AxisConvention#toContract}).
 */
public final class CeilingLights {
  /**
   * The ceiling light colour of a new home ({@code model/HomeEnvironment.java:139}), and what SH3D's photo panel sets
   * when its ceiling light box is ticked ({@code swing/PhotoPanel.java:449}).
   */
  public static final int DEFAULT_COLOR = 0xD0D0D0;
  private static final double CM_PER_M = 100;
  private static final double CM2_PER_M2 = 10_000;
  /** As SH3D's 3D view flattens a room's area ({@code j3d/Room3D.java:337}); a room's shape has no curve anyway. */
  private static final double FLATNESS_CM = 1;

  /** Loaded on first use, so a missing config fails where the values are needed. */
  private static final class Constants {
    static final ExportConfig CONFIG = ExportConfig.load();
    static final double RADIUS_M = CONFIG.tunable("ceilingLight.radius_m");
    static final double BELOW_CEILING_CM = CONFIG.tunable("ceilingLight.belowCeiling_m") * CM_PER_M;
  }

  private CeilingLights() {
  }

  /**
   * The ceiling light colour of an export whose ceiling-light option is on (GPU Photo's box ticked): the home's own,
   * or SH3D's default when the home's is not above 0. SH3D's photo panel writes that default into the home when its
   * box is ticked (vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/swing/PhotoPanel.java:449); here it is only
   * passed on, and nothing is written.
   *
   * @param homeCeilingLightColor the home's {@code getCeillingLightColor()}
   */
  public static int colorWithTheOptionOn(int homeCeilingLightColor) {
    return homeCeilingLightColor > 0 ? homeCeilingLightColor : DEFAULT_COLOR;
  }

  /**
   * The ceiling spheres of {@code rooms}, in their order, in the given ceiling light colour. The home is only read.
   *
   * @param home the home the rooms belong to: its light colour, levels, walls and wall height
   * @param rooms the rooms to light ({@code home.getRooms()}, as PR:305)
   * @param ceilingLightColor the ceiling light colour, 0xRRGGBB; none when it is not above 0 (PR:302-303)
   */
  public static List<CeilingSphere> spheres(Home home, List<Room> rooms, int ceilingLightColor) {
    List<CeilingSphere> spheres = new ArrayList<CeilingSphere>();
    if (ceilingLightColor <= 0) {   // PR:302-303
      return spheres;
    }
    float[] color = LightUnits.ceilingColor(ceilingLightColor, home.getEnvironment().getLightColor());
    for (Room room : rooms) {
      Level roomLevel = room.getLevel();
      if (room.isCeilingVisible() && (roomLevel == null || roomLevel.isViewableAndVisible())) {   // PR:307-308
        double area_m2 = area_m2(room);
        if (!(area_m2 > 0)) {
          continue;   // points on a line: no floor, no light
        }
        double heightCm = ceilingHeight(home, room) - Constants.BELOW_CEILING_CM;   // PR:352
        spheres.add(new CeilingSphere(room.getId(),
            AxisConvention.toContract(room.getXCenter(), heightCm, room.getYCenter()),   // Java 3D: (x, elevation, y)
            Constants.RADIUS_M, LightUnits.ceilingPower_W(area_m2), color));
      }
    }
    return spheres;
  }

  /**
   * The height in centimetres of the ceiling of {@code room}: its level's elevation plus its level's height (the
   * home's wall height without levels), and on the last level, or without levels, the height of the point of a wall
   * closest to the room's centre. Source: vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/PhotoRenderer.java
   * :309-345 (inline there), copied.
   */
  static float ceilingHeight(Home home, Room room) {
    Level roomLevel = room.getLevel();
    float xCenter = room.getXCenter();
    float yCenter = room.getYCenter();

    double smallestDistance = Float.POSITIVE_INFINITY;
    float roomElevation = roomLevel != null
        ? roomLevel.getElevation()
        : 0;
    float roomHeight = roomElevation
        + (roomLevel == null ? home.getWallHeight() : roomLevel.getHeight());
    List<Level> levels = home.getLevels();
    if (roomLevel == null || levels.indexOf(roomLevel) == levels.size() - 1) {
      // Search the height of the wall closest to the point xCenter, yCenter
      for (Wall wall : home.getWalls()) {
        if ((wall.getLevel() == null || wall.getLevel().isViewable())
            && wall.isAtLevel(roomLevel)) {
          float wallElevation = wall.getLevel() == null ? 0 : wall.getLevel().getElevation();
          Float wallHeightAtStart = wall.getHeight();
          float[][] points = wall.getPoints();
          for (int i = 0; i < points.length; i++) {
            double distanceToWallPoint = Point2D.distanceSq(points[i][0], points[i][1], xCenter, yCenter);
            if (distanceToWallPoint < smallestDistance) {
              smallestDistance = distanceToWallPoint;
              if (i == 0 || i == points.length - 1) {   // Wall start
                roomHeight = wallHeightAtStart != null
                    ? wallHeightAtStart
                    : home.getWallHeight();
              } else {   // Wall end
                roomHeight = wall.isTrapezoidal()
                    ? wall.getHeightAtEnd()
                    : (wallHeightAtStart != null ? wallHeightAtStart : home.getWallHeight());
              }
              roomHeight += wallElevation;
            }
          }
        }
      }
    }
    return roomHeight;
  }

  /**
   * The shape of a room's points. Source: {@code getShape},
   * vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/model/Room.java:827-839 (private there).
   */
  private static GeneralPath shape(float[][] points) {
    GeneralPath roomShape = new GeneralPath();
    roomShape.moveTo(points[0][0], points[0][1]);
    for (int i = 1; i < points.length; i++) {
      roomShape.lineTo(points[i][0], points[i][1]);
    }
    roomShape.closePath();
    return roomShape;
  }

  /**
   * The area in square metres the room's points enclose, each part of it once, holes out: {@code Area} gives its outer
   * outlines one way round and its holes the other, so the signed areas of its closed sub-paths add up to minus the
   * region's area ({@code j3d/Object3DBranch.java:411-417} sorts them the same way).
   */
  private static double area_m2(Room room) {
    double twice = 0;
    double firstX = 0;
    double firstY = 0;
    double previousX = 0;
    double previousY = 0;
    double[] point = new double[6];
    for (PathIterator it = new Area(shape(room.getPoints())).getPathIterator(null, FLATNESS_CM); !it.isDone();
         it.next()) {
      switch (it.currentSegment(point)) {
        case PathIterator.SEG_MOVETO:
          firstX = previousX = point[0];
          firstY = previousY = point[1];
          break;
        case PathIterator.SEG_LINETO:
          twice += previousX * point[1] - point[0] * previousY;
          previousX = point[0];
          previousY = point[1];
          break;
        case PathIterator.SEG_CLOSE:
          twice += previousX * firstY - firstX * previousY;
          previousX = firstX;
          previousY = firstY;
          break;
        default:
          throw new IllegalStateException("A flattened path has no curve segment");
      }
    }
    return Math.abs(twice / 2) / CM2_PER_M2;
  }
}
