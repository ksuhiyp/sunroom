// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.compare;

import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.HomeDoorOrWindow;
import com.eteks.sweethome3d.model.HomeFurnitureGroup;
import com.eteks.sweethome3d.model.HomePieceOfFurniture;
import com.eteks.sweethome3d.model.Level;
import com.eteks.sweethome3d.model.ObserverCamera;
import com.eteks.sweethome3d.model.Room;
import java.awt.geom.Line2D;
import java.util.ArrayList;
import java.util.List;
import sh3dgpu.compare.ComparisonCases.View;

/**
 * The review homes' second camera (Phase 2 Plan 9, BL-135; spec §5.3, "The second view", Suhayb, 6 Dec 2026): a camera set
 * by a rule fixed before anything is rendered, never picked by looking at images, so that a setting cannot be fitted to
 * one view of a home. Deterministic; model classes only (no Java 3D); to be called on the Swing event thread, where
 * SH3D's model objects live.
 *
 * <p>The rule, on the home as saved ({@code home.getCamera()} is the stored camera):
 * <ol>
 *   <li><b>Level.</b> The stored camera's: an observer camera is on the highest level whose elevation is at or below its
 *       height, a top camera is on the selected level (the lowest level when none is selected); a home without levels
 *       has one level, {@code null}.</li>
 *   <li><b>Room.</b> Of the rooms on that level with a floor area of at least {@value #MIN_AREA_M2} m2, the largest
 *       (the first in the home's order on a tie) that does not contain the stored camera's (x, y); when every one does,
 *       the largest of them (the stored camera's own room). None at all is an error: the rule has nothing to stand
 *       in.</li>
 *   <li><b>Side.</b> The room's polygon side with the most window width: each {@link HomeDoorOrWindow} on the level
 *       whose centre lies within half its depth plus {@value #WINDOW_REACH_CM} cm of the side counts its width (doors
 *       count as SH3D's class does: a glass door lets light in). Among sides of equal width (none has a window: all
 *       are equal) the longest, then the first in point order.</li>
 *   <li><b>Position.</b> From that side's midpoint along the inward normal to the nearest boundary of the room (distance
 *       L), at {@value #DEPTH_FRACTION} of L, {@value #EYE_HEIGHT_CM} cm above the level's elevation. The inward normal
 *       comes from the polygon's signed area, so the order of its points makes no difference. If that point is inside the
 *       footprint (the edge included) of a visible piece of furniture whose vertical extent holds the eye, it moves toward the
 *       side in {@value #STEP_CM} cm steps until clear (an error if it reaches the side first).</li>
 *   <li><b>Direction.</b> Toward the side's midpoint, level (pitch 0), with the stored camera's field of view, through the
 *       Default lens.</li>
 * </ol>
 *
 * <p>Yaw is SH3D's: the camera moves by (-sin yaw, +cos yaw) in the plan (the plan's y axis points south), so yaw 0 looks
 * toward +y ({@code vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/viewcontroller/HomeController3D.java:1432-1433},
 * the observer camera's {@code moveCamera}), and a plan direction (dx, dy) is yaw {@code atan2(-dx, dy)}.
 */
public final class ReviewView {
  /** The rule's name in {@code case.json}'s {@code view} block. */
  public static final String RULE = "review-view2";
  /** A room under this floor area is not a candidate (spec §5.3). */
  static final int MIN_AREA_M2 = 4;
  /** The eye's height above the level's elevation (spec §5.3). */
  static final int EYE_HEIGHT_CM = 160;
  /** How far into the room's depth from the chosen side the camera stands (spec §5.3). */
  static final double DEPTH_FRACTION = 0.85;
  /** A window counts for a side when its centre is within half its depth plus this of it (Suhayb's rule, 6 Dec). */
  static final int WINDOW_REACH_CM = 20;
  /** The camera's step toward the side while a piece holds its point. */
  static final int STEP_CM = 10;
  private static final double CM2_IN_M2 = 10_000;
  /** Lengths and distances equal within this are equal: a thousandth of a millimetre. */
  private static final double EPSILON_CM = 1e-4;
  /** The point on a footprint's edge counts as on the piece: a hundredth of a millimetre. */
  private static final double EDGE_CM = 1e-3;
  /** A boundary closer than this to a side's midpoint along the ray is that side's own end. */
  private static final double MIN_RAY_CM = 0.01;

  private ReviewView() {
  }

  /** The second view as an observer camera: position, yaw, pitch 0 and the stored camera's field of view. */
  public static Camera camera(Home home) {
    View view = view(home);
    return new ObserverCamera((float) view.xCm(), (float) view.yCm(), (float) view.zCm(), view.yaw(), view.pitch(),
        view.fieldOfView());
  }

  /**
   * The second view, with the room it stands in as {@link View#room()} (the room's name and its 1-based place among
   * the home's rooms, or just the place for a room with no name).
   *
   * @throws IllegalStateException if no room of the stored camera's level has {@value #MIN_AREA_M2} m2, if a piece
   *     holds the whole way to the side, or if the camera ends outside its room (a bug of the rule)
   */
  public static View view(Home home) {
    Camera stored = home.getCamera();
    Level level = storedLevel(home, stored);
    Room room = room(home, level, stored.getX(), stored.getY());
    float[][] points = room.getPoints();
    List<HomePieceOfFurniture> pieces = leafPieces(home);
    int side = side(points, pieces, level);
    float[] end = points[(side + 1) % points.length];
    double[] from = {points[side][0], points[side][1]};
    double[] to = {end[0], end[1]};
    double[] middle = {(from[0] + to[0]) / 2, (from[1] + to[1]) / 2};
    double length = Math.hypot(to[0] - from[0], to[1] - from[1]);
    // inward: the left of the side when the polygon runs counterclockwise in (x, y), the right when it runs clockwise
    double turn = signedArea(points) > 0 ? 1 : -1;
    double[] inward = {-(to[1] - from[1]) / length * turn, (to[0] - from[0]) / length * turn};
    double depth = depth(points, side, middle, inward);

    float elevation = level == null ? 0 : level.getElevation();
    double eye = elevation + EYE_HEIGHT_CM;
    double distance = DEPTH_FRACTION * depth;
    double x = middle[0] + inward[0] * distance;
    double y = middle[1] + inward[1] * distance;
    while (holds(pieces, eye, x, y)) {
      distance -= STEP_CM;
      if (distance <= 0) {
        throw new IllegalStateException("A piece of furniture holds every point from " + DEPTH_FRACTION + " of the depth to the"
            + " side in " + describe(home, room) + ": the rule has no place for the camera");
      }
      x = middle[0] + inward[0] * distance;
      y = middle[1] + inward[1] * distance;
    }
    if (!room.containsPoint((float) x, (float) y, 0)) {
      throw new IllegalStateException("The second view (" + x + ", " + y + ") is outside " + describe(home, room)
          + ": the rule has a bug");
    }
    // facing the side's midpoint: the direction -inward; SH3D's yaw for a plan direction (dx, dy) is atan2(-dx, dy)
    float yaw = (float) Math.atan2(inward[0], -inward[1]);
    return new View(x, y, eye, yaw, 0f, stored.getFieldOfView(), Camera.Lens.PINHOLE, describe(home, room));
  }

  /** The stored camera's level (spec §5.3, "on the stored camera's level"); null when the home has no levels. */
  private static Level storedLevel(Home home, Camera stored) {
    List<Level> levels = home.getLevels();
    if (levels.isEmpty()) {
      return null;
    }
    if (stored instanceof ObserverCamera) {
      Level highest = null;
      for (Level level : levels) {   // sorted by elevation, then elevation index
        if (level.getElevation() <= stored.getZ()) {
          highest = level;
        }
      }
      return highest != null ? highest : levels.get(0);
    }
    Level selected = home.getSelectedLevel();
    return selected != null ? selected : levels.get(0);
  }

  private static Room room(Home home, Level level, float cameraX, float cameraY) {
    Room largestOther = null;
    Room largestHere = null;
    for (Room room : home.getRooms()) {
      if (room.getLevel() != level || room.getArea() < MIN_AREA_M2 * CM2_IN_M2) {
        continue;
      }
      if (room.containsPoint(cameraX, cameraY, 0)) {
        if (largestHere == null || room.getArea() > largestHere.getArea()) {
          largestHere = room;
        }
      } else if (largestOther == null || room.getArea() > largestOther.getArea()) {
        largestOther = room;
      }
    }
    Room room = largestOther != null ? largestOther : largestHere;
    if (room == null) {
      throw new IllegalStateException("No room of " + MIN_AREA_M2 + " m2 or more on the stored camera's level ("
          + (level == null ? "no levels" : level.getName()) + "): the rule has nothing to stand in");
    }
    return room;
  }

  /** The index of the side (from point i to point i + 1) with the most window width, then the longest, then the first. */
  private static int side(float[][] points, List<HomePieceOfFurniture> pieces, Level level) {
    int best = -1;
    double bestWidth = -1;
    double bestLength = -1;
    for (int i = 0; i < points.length; i++) {
      float[] a = points[i];
      float[] b = points[(i + 1) % points.length];
      double length = Math.hypot(b[0] - a[0], b[1] - a[1]);
      if (length < EPSILON_CM) {
        continue;
      }
      double width = 0;
      for (HomePieceOfFurniture piece : pieces) {
        if (piece instanceof HomeDoorOrWindow && piece.isVisible() && piece.isAtLevel(level)
            && Line2D.ptSegDist(a[0], a[1], b[0], b[1], piece.getX(), piece.getY())
                <= piece.getDepth() / 2 + WINDOW_REACH_CM) {
          width += piece.getWidth();
        }
      }
      boolean wider = width > bestWidth + EPSILON_CM;
      boolean longer = Math.abs(width - bestWidth) <= EPSILON_CM && length > bestLength + EPSILON_CM;
      if (wider || longer) {
        best = i;
        bestWidth = width;
        bestLength = length;
      }
    }
    if (best < 0) {
      throw new IllegalStateException("A room whose sides are all shorter than " + EPSILON_CM + " cm");
    }
    return best;
  }

  /** The distance from {@code origin} along {@code direction} to the nearest boundary of the polygon, other than its own side. */
  private static double depth(float[][] points, int side, double[] origin, double[] direction) {
    double nearest = Double.POSITIVE_INFINITY;
    for (int i = 0; i < points.length; i++) {
      if (i == side) {
        continue;
      }
      double ax = points[i][0];
      double ay = points[i][1];
      double ex = points[(i + 1) % points.length][0] - ax;
      double ey = points[(i + 1) % points.length][1] - ay;
      double denominator = direction[0] * ey - direction[1] * ex;
      if (Math.abs(denominator) < 1e-12) {
        continue;   // parallel to the ray
      }
      double dx = ax - origin[0];
      double dy = ay - origin[1];
      double t = (dx * ey - dy * ex) / denominator;
      double u = (dx * direction[1] - dy * direction[0]) / denominator;
      if (t > MIN_RAY_CM && u >= -1e-9 && u <= 1 + 1e-9) {
        nearest = Math.min(nearest, t);
      }
    }
    if (Double.isInfinite(nearest)) {
      throw new IllegalStateException("The ray from the side's midpoint meets no boundary: the room is not closed");
    }
    return nearest;
  }

  /** Whether a visible piece whose vertical extent holds {@code eye} has (x, y) in its footprint, its edge included. */
  private static boolean holds(List<HomePieceOfFurniture> pieces, double eye, double x, double y) {
    for (HomePieceOfFurniture piece : pieces) {
      float bottom = piece.getGroundElevation();
      if (piece.isVisible() && (piece.getLevel() == null || piece.getLevel().isViewable())
          && bottom <= eye && eye <= bottom + piece.getHeightInPlan() && inside(piece.getPoints(), x, y)) {
        return true;
      }
    }
    return false;
  }

  /** The pieces of the home, the groups opened into their pieces (a group is not a piece: its box covers its gaps). */
  private static List<HomePieceOfFurniture> leafPieces(Home home) {
    List<HomePieceOfFurniture> pieces = new ArrayList<HomePieceOfFurniture>();
    for (HomePieceOfFurniture piece : home.getFurniture()) {
      if (piece instanceof HomeFurnitureGroup) {
        for (HomePieceOfFurniture inGroup : ((HomeFurnitureGroup) piece).getAllFurniture()) {
          if (!(inGroup instanceof HomeFurnitureGroup)) {
            pieces.add(inGroup);
          }
        }
      } else {
        pieces.add(piece);
      }
    }
    return pieces;
  }

  /** Point in polygon by ray casting, a point within {@link #EDGE_CM} of an edge counting as inside. */
  private static boolean inside(float[][] polygon, double x, double y) {
    boolean in = false;
    for (int i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
      double xi = polygon[i][0];
      double yi = polygon[i][1];
      double xj = polygon[j][0];
      double yj = polygon[j][1];
      if (Line2D.ptSegDist(xi, yi, xj, yj, x, y) <= EDGE_CM) {
        return true;
      }
      if ((yi > y) != (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) {
        in = !in;
      }
    }
    return in;
  }

  private static double signedArea(float[][] points) {
    double sum = 0;
    for (int i = 0; i < points.length; i++) {
      float[] a = points[i];
      float[] b = points[(i + 1) % points.length];
      sum += (double) a[0] * b[1] - (double) b[0] * a[1];
    }
    return sum / 2;
  }

  /** The room's name and 1-based place among the home's rooms ({@code Szoba (room 7)}), or {@code room 7}. */
  private static String describe(Home home, Room room) {
    String place = "room " + (home.getRooms().indexOf(room) + 1);
    String name = room.getName() == null ? "" : room.getName().trim();
    return name.isEmpty() ? place : name + " (" + place + ")";
  }
}
