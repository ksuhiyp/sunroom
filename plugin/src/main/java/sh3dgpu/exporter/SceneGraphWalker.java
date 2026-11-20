// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
// Derived from Sweet Home 3D (c) Space Mushrooms, GPL-2.0-or-later; see the citations below.
package sh3dgpu.exporter;

import java.util.Enumeration;
import java.util.function.Consumer;
import javax.media.j3d.Appearance;
import javax.media.j3d.Geometry;
import javax.media.j3d.GeometryArray;
import javax.media.j3d.Group;
import javax.media.j3d.Link;
import javax.media.j3d.Node;
import javax.media.j3d.RenderingAttributes;
import javax.media.j3d.Shape3D;
import javax.media.j3d.Transform3D;
import javax.media.j3d.TransformGroup;
import javax.media.j3d.TransparencyAttributes;

/**
 * Walks the Java 3D scene graph SH3D builds for one home item (the photo factory's node, or the ground) and hands
 * each geometry array of each exported shape to the consumer as an {@link ExtractedPrimitive} in the contract frame.
 *
 * <p>Source: {@code exportNode},
 * vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/PhotoRenderer.java:708-825 ({@code PR:} below): the
 * transforms of {@code TransformGroup}s accumulate down the tree (717-720), a {@code Link} continues into its shared
 * group (728-730), and each {@code Shape3D} is exported unless it is hidden (G5, 754-758):
 * <ul>
 *   <li>invisible ({@code RenderingAttributes.visible} false): skipped, {@code G5.invisibleShapes};</li>
 *   <li>transparency exactly 1 (738-739): skipped, {@code G5.transparentShapes}, unless a light-source shape;</li>
 *   <li>a light-source shape, its appearance named in {@code lightSourceMaterialNames} (741-752), is exported with
 *       {@link ExtractedPrimitive#lightSource()} set and counted, {@code G10.lightSourceShapes}: it emits (G10, T2).
 *       A fully transparent one is kept too (757-758) and also counted, {@code G10.invisibleEmitters}: in SH3D it is a
 *       mesh light the camera does not see ({@code invisible_triangle_mesh_light}, 1222).</li>
 * </ul>
 * The caller passes the names only for a lamp whose power is above 0, as SH3D emits only then (776): at power 0 the
 * shapes are ordinary, and a fully transparent one is skipped like any other.
 * The shape's name (its user data, 759) sets the mirror flag of its {@link MaterialInput}; its appearance gives the
 * {@link ShapeState} (763-796); every geometry array goes through {@link GeometryExtractor} (806-810), which also
 * counts lines (D1) and the G6, G7 and G8 rules. Differences from the original: an appearance-less shape is not
 * tested against the light-source names (744 would throw), and a user data that is not a string is no name (759
 * would throw).
 */
public final class SceneGraphWalker {
  private final String itemKind;
  private final boolean ignoreTransparency;
  private final String[] lightSourceMaterialNames;
  private final Consumer<ExtractedPrimitive> consumer;
  private final ExportReport report;

  private SceneGraphWalker(String itemKind, boolean ignoreTransparency, String[] lightSourceMaterialNames,
                           Consumer<ExtractedPrimitive> consumer, ExportReport report) {
    this.itemKind = itemKind;
    this.ignoreTransparency = ignoreTransparency;
    this.lightSourceMaterialNames = lightSourceMaterialNames;
    this.consumer = consumer;
    this.report = report;
  }

  /**
   * Walks {@code node} and its descendants.
   *
   * @param node the root of one item's scene graph, not live
   * @param itemKind {@code wall}, {@code room}, {@code ground} or {@code furniture} (see {@link MaterialInput})
   * @param ignoreTransparency true for walls, rooms and the ground (G4, PR:252, 264)
   * @param lightSourceMaterialNames the light's light-source material names when its power is above 0, or null for
   *     an item that is no light or a light that is off
   * @param consumer receives each primitive, in scene-graph order
   * @param report receives the counters
   * @throws IllegalArgumentException if {@code itemKind} is not one of {@link MaterialInput#ITEM_KINDS}
   */
  public static void walk(Node node, String itemKind, boolean ignoreTransparency, String[] lightSourceMaterialNames,
                          Consumer<ExtractedPrimitive> consumer, ExportReport report) {
    // Checked up front, so a typo fails even for an item with no shape.
    MaterialInput.requireItemKind(itemKind);
    new SceneGraphWalker(itemKind, ignoreTransparency, lightSourceMaterialNames, consumer, report)
        .walk(node, new Transform3D());
  }

  /** Source: PR:708-731. */
  private void walk(Node node, Transform3D parentTransformations) {
    if (node instanceof Group) {
      if (node instanceof TransformGroup) {
        parentTransformations = new Transform3D(parentTransformations);
        Transform3D transform = new Transform3D();
        ((TransformGroup)node).getTransform(transform);
        parentTransformations.mul(transform);
      }
      Enumeration<?> children = ((Group)node).getAllChildren();
      while (children.hasMoreElements()) {
        walk((Node)children.nextElement(), parentTransformations);
      }
    } else if (node instanceof Link) {
      walk(((Link)node).getSharedGroup(), parentTransformations);
    } else if (node instanceof Shape3D) {
      exportShape((Shape3D)node, parentTransformations);
    }
  }

  /** Source: PR:731-822 (see the class comment). */
  private void exportShape(Shape3D shape, Transform3D transform) {
    Appearance appearance = shape.getAppearance();
    RenderingAttributes renderingAttributes = appearance != null ? appearance.getRenderingAttributes() : null;
    TransparencyAttributes transparencyAttributes = appearance != null
        ? appearance.getTransparencyAttributes() : null;
    boolean transparent = transparencyAttributes != null && transparencyAttributes.getTransparency() == 1;
    boolean lightSourceShape = isLightSource(appearance);

    if (renderingAttributes != null && !renderingAttributes.getVisible()) {
      report.add("G5", "invisibleShapes", 1);
      return;
    }
    if (transparent && !lightSourceShape) {
      report.add("G5", "transparentShapes", 1);
      return;
    }
    if (lightSourceShape) {
      report.add("G10", "lightSourceShapes", 1);
      if (transparent) {
        report.add("G10", "invisibleEmitters", 1);
      }
    }

    String shapeName = shape.getUserData() instanceof String ? (String)shape.getUserData() : null;
    MaterialInput material = MaterialInput.read(appearance, shapeName, itemKind, ignoreTransparency);
    ShapeState state = ShapeState.read(appearance, material);
    for (int i = 0, n = shape.numGeometries(); i < n; i++) {
      Geometry geometry = shape.getGeometry(i);
      if (geometry instanceof GeometryArray) {
        ExtractedPrimitive primitive = GeometryExtractor.extract((GeometryArray)geometry, transform, state, report);
        if (primitive != null) {
          consumer.accept(lightSourceShape ? lightSource(primitive) : primitive);
        }
      }
    }
  }

  /** The same primitive, marked as a light source: the arrays are shared, as nobody changes them. */
  private static ExtractedPrimitive lightSource(ExtractedPrimitive primitive) {
    return new ExtractedPrimitive(primitive.positions(), primitive.normals(), primitive.uvs(), primitive.indices(),
        primitive.doubleSided(), primitive.material(), true);
  }

  /** True if the appearance's name is one of the light-source material names (PR:740-752). */
  private boolean isLightSource(Appearance appearance) {
    if (lightSourceMaterialNames != null && appearance != null) {
      for (String lightSourceMaterialName : lightSourceMaterialNames) {
        if (lightSourceMaterialName.equals(appearance.getName())) {
          return true;
        }
      }
    }
    return false;
  }
}
