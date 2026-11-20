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
import java.awt.geom.Rectangle2D;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.List;

/**
 * The ceiling-light option (T3, AC-19-1; docs/scene-contract.md section 8). SH3D's photo renderer puts a 20 cm sphere
 * light 25 cm under the ceiling of each room
 * (vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/PhotoRenderer.java:301-358, {@code PR:} below); the
 * contract puts one soft light over the room's outline instead, 1 cm under its ceiling, facing down. Plain model
 * objects and {@code java.awt.geom}, no Java 3D. Sources under vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/:
 * <ul>
 *   <li>none when the ceiling light colour is not above 0 (the home's {@code getCeillingLightColor}, PR:302-303, or
 *       the colour the caller passes: {@link #colorWithTheOptionOn} for GPU Photo's ticked box);</li>
 *   <li>a room is lit when its ceiling is visible and its level is null or viewable and visible (PR:305-308);</li>
 *   <li>the ceiling's height is PR's, the top of the room's level, or on the last level the height of the wall point
 *       closest to the room's centre ({@link #ceilingHeight}, PR:309-345, copied);</li>
 *   <li>the outline is the area the room's points enclose, {@code new Area(the room's shape)}, as
 *       {@code model/Room.java:698-700} and the 3D view ({@code j3d/Room3D.java:326}) take it: each closed sub-path of
 *       it is one polygon. An outline that crosses itself gives one polygon per region (a bow tie gives two triangles),
 *       and a region it goes round twice is covered once (the non-zero rule of the shape), so no light is doubled. The
 *       sub-paths that run the other way are holes ({@code j3d/Object3DBranch.java:411-417}), which a polygon of the
 *       contract cannot hold: the area is cut through each hole, along the plan's y axis, until no piece has one;</li>
 *   <li>the power is {@link LightUnits#ceilingPower_W} of the polygons' area, shared among them by area. That area is
 *       {@code Room.getArea()} (PR:347) for every room but one whose outline goes round a region twice, which
 *       {@code getArea} counts twice ({@code model/Room.java:701-702});</li>
 *   <li>the colour is {@link LightUnits#ceilingColor} of the ceiling light colour and the home's light colour
 *       (PR:348-351).</li>
 * </ul>
 * Each polygon is in the contract frame C ({@link AxisConvention#toContract}), its points counter-clockwise seen from
 * below, the side it lights.
 */
public final class CeilingLights {
  /**
   * The ceiling light colour of a new home ({@code model/HomeEnvironment.java:139}), and what SH3D's photo panel sets
   * when its ceiling light box is ticked ({@code swing/PhotoPanel.java:449}).
   */
  public static final int DEFAULT_COLOR = 0xD0D0D0;
  /** How far under its ceiling the light sits, centimetres (docs/scene-contract.md section 8: 0.01 m). */
  private static final float UNDER_THE_CEILING_CM = 1;
  private static final double CM2_PER_M2 = 10_000;
  /** As SH3D's 3D view flattens a room's area ({@code j3d/Room3D.java:337}); a room's shape has no curve anyway. */
  private static final double FLATNESS_CM = 1;
  /** A cut opens one hole at least; past this many for one room, the holes left are lit over. */
  private static final int MAX_CUTS = 64;

  private CeilingLights() {
  }

  /**
   * The ceiling lights of {@code rooms} in the home's own ceiling light colour:
   * {@link #areaLights(Home, List, int) areaLights(home, rooms, the home's getCeillingLightColor())}.
   *
   * @param home the home the rooms belong to: its ceiling light colour, light colour, levels, walls and wall height
   * @param rooms the rooms to light ({@code home.getRooms()}, as PR:305)
   */
  public static List<AreaLight> areaLights(Home home, List<Room> rooms) {
    return areaLights(home, rooms, home.getEnvironment().getCeillingLightColor());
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
   * The ceiling lights of {@code rooms}, in their order, each room's outlines in the order of its area's sub-paths, in
   * the given ceiling light colour. The home is only read.
   *
   * @param home the home the rooms belong to: its light colour, levels, walls and wall height
   * @param rooms the rooms to light ({@code home.getRooms()}, as PR:305)
   * @param ceilingLightColor the ceiling light colour, 0xRRGGBB; none when it is not above 0 (PR:302-303)
   */
  public static List<AreaLight> areaLights(Home home, List<Room> rooms, int ceilingLightColor) {
    List<AreaLight> lights = new ArrayList<AreaLight>();
    if (ceilingLightColor <= 0) {   // PR:302-303
      return lights;
    }
    float[] color = LightUnits.ceilingColor(ceilingLightColor, home.getEnvironment().getLightColor());
    for (Room room : rooms) {
      Level roomLevel = room.getLevel();
      if (room.isCeilingVisible() && (roomLevel == null || roomLevel.isViewableAndVisible())) {   // PR:307-308
        addRoom(lights, room, ceilingHeight(home, room) - UNDER_THE_CEILING_CM, color);
      }
    }
    return lights;
  }

  /** One light per outline of {@code room} at {@code heightCm}, sharing the room's power by area. */
  private static void addRoom(List<AreaLight> lights, Room room, float heightCm, float[] color) {
    List<double[][]> outlines = outlines(new Area(shape(room.getPoints())));
    double[] areas = new double[outlines.size()];
    double total = 0;
    for (int i = 0; i < areas.length; i++) {
      areas[i] = Math.abs(signedArea(outlines.get(i))) / CM2_PER_M2;
      total += areas[i];
    }
    if (!(total > 0)) {
      return;   // points on a line: no floor, no light
    }
    double power = LightUnits.ceilingPower_W(total);
    for (int i = 0; i < areas.length; i++) {
      lights.add(new AreaLight(room.getId(), toContract(outlines.get(i), heightCm), power * areas[i] / total, color));
    }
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
   * The outlines of {@code area} without holes, as plan points in centimetres, each closed (the first point not
   * repeated). A piece with a hole is cut in two along a line {@code x = } the middle of the hole's bounds, which runs
   * through the hole and so opens it in both halves; the halves are cut again until no piece has a hole.
   */
  private static List<double[][]> outlines(Area area) {
    List<double[][]> outlines = new ArrayList<double[][]>();
    Deque<Area> pieces = new ArrayDeque<Area>();
    pieces.push(area);
    int cuts = 0;
    while (!pieces.isEmpty()) {
      Area piece = pieces.pop();
      List<double[][]> outer = new ArrayList<double[][]>();
      List<double[][]> holes = new ArrayList<double[][]>();
      subPaths(piece, outer, holes);
      if (holes.isEmpty() || cuts >= MAX_CUTS) {
        outlines.addAll(outer);
        continue;
      }
      cuts++;
      double[][] hole = holes.get(0);
      double minX = Double.POSITIVE_INFINITY;
      double maxX = Double.NEGATIVE_INFINITY;
      for (double[] point : hole) {
        minX = Math.min(minX, point[0]);
        maxX = Math.max(maxX, point[0]);
      }
      double x = (minX + maxX) / 2;
      Rectangle2D bounds = piece.getBounds2D();
      double top = bounds.getMinY() - 1;
      double height = bounds.getHeight() + 2;
      Area left = new Area(new Rectangle2D.Double(bounds.getMinX() - 1, top, x - bounds.getMinX() + 1, height));
      Area right = new Area(new Rectangle2D.Double(x, top, bounds.getMaxX() + 1 - x, height));
      left.intersect(piece);
      right.intersect(piece);
      pieces.push(right);
      pieces.push(left);   // the left half first
    }
    return outlines;
  }

  /**
   * The closed sub-paths of {@code area} with an area, sorted into outer outlines and holes. {@code Area} gives its
   * outer outlines one way round and its holes the other: a hole's points are clockwise in SH3D's sense
   * ({@code Room.isClockwise}, model/Room.java:731-749), which is a positive {@link #signedArea}
   * (j3d/Object3DBranch.java:411-417). A point equal to the one before it, and the first point repeated at the end,
   * are dropped (j3d/Object3DBranch.java:396-408).
   */
  private static void subPaths(Area area, List<double[][]> outer, List<double[][]> holes) {
    List<double[]> points = new ArrayList<double[]>();
    for (PathIterator it = area.getPathIterator(null, FLATNESS_CM); !it.isDone(); it.next()) {
      double[] point = new double[6];
      switch (it.currentSegment(point)) {
        case PathIterator.SEG_MOVETO:
          points.clear();
          points.add(point);
          break;
        case PathIterator.SEG_LINETO:
          if (!points.isEmpty() && !samePoint(point, points.get(points.size() - 1))) {
            points.add(point);
          }
          break;
        case PathIterator.SEG_CLOSE:
          if (points.size() > 1 && samePoint(points.get(0), points.get(points.size() - 1))) {
            points.remove(points.size() - 1);
          }
          if (points.size() >= 3) {
            double[][] outline = new double[points.size()][];
            for (int i = 0; i < outline.length; i++) {
              outline[i] = new double[] {points.get(i)[0], points.get(i)[1]};
            }
            double signed = signedArea(outline);
            if (signed < 0) {
              outer.add(outline);
            } else if (signed > 0) {
              holes.add(outline);
            }
          }
          points.clear();
          break;
        default:
          throw new IllegalStateException("A flattened path has no curve segment");
      }
    }
  }

  private static boolean samePoint(double[] a, double[] b) {
    return a[0] == b[0] && a[1] == b[1];
  }

  /** The shoelace area of plan points, cm^2: negative for an outer outline of an {@code Area}, positive for a hole. */
  private static double signedArea(double[][] points) {
    double twice = 0;
    for (int i = 0; i < points.length; i++) {
      double[] a = points[i];
      double[] b = points[(i + 1) % points.length];
      twice += a[0] * b[1] - b[0] * a[1];
    }
    return twice / 2;
  }

  /**
   * An outline of plan points at {@code heightCm} in C, counter-clockwise seen from below: clockwise seen from above,
   * a negative shoelace area in C's X and Y.
   */
  private static double[][] toContract(double[][] outline, float heightCm) {
    double[][] polygon = new double[outline.length][];
    double twice = 0;
    for (int i = 0; i < outline.length; i++) {
      polygon[i] = AxisConvention.toContract(outline[i][0], heightCm, outline[i][1]);   // Java 3D: (x, elevation, y)
    }
    for (int i = 0; i < polygon.length; i++) {
      double[] a = polygon[i];
      double[] b = polygon[(i + 1) % polygon.length];
      twice += a[0] * b[1] - b[0] * a[1];
    }
    if (twice > 0) {
      for (int i = 0, j = polygon.length - 1; i < j; i++, j--) {
        double[] swap = polygon[i];
        polygon[i] = polygon[j];
        polygon[j] = swap;
      }
    }
    return polygon;
  }
}
