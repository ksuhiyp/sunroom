// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
// Derived from Sweet Home 3D (c) Space Mushrooms, GPL-2.0-or-later; see the citations below.
package sh3dgpu.exporter;

import com.eteks.sweethome3d.j3d.ModelManager;
import com.eteks.sweethome3d.model.HomeLight;
import com.eteks.sweethome3d.model.HomePieceOfFurniture;
import com.eteks.sweethome3d.model.LightSource;
import com.eteks.sweethome3d.model.Transformation;
import java.util.Enumeration;
import java.util.IdentityHashMap;
import java.util.Map;
import javax.media.j3d.BoundingBox;
import javax.media.j3d.BoundingSphere;
import javax.media.j3d.BranchGroup;
import javax.media.j3d.Bounds;
import javax.media.j3d.Group;
import javax.media.j3d.Node;
import javax.media.j3d.Transform3D;
import javax.media.j3d.TransformGroup;
import javax.vecmath.Matrix4f;
import javax.vecmath.Point3d;
import javax.vecmath.Point3f;
import javax.vecmath.Vector3d;
import javax.vecmath.Vector3f;

/**
 * Where the light sources of a light stand in the Java 3D world (G17): the placement of a light in the photo scene
 * graph, including a light that is pitched or rolled and one whose model is deformed (an adjustable lamp), so each
 * source follows the part of the model it sits in.
 *
 * <p>Sources ({@code PR:} is vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/PhotoRenderer.java,
 * {@code APR:} is .../j3d/AbstractPhotoRenderer.java, {@code MM:} is .../j3d/ModelManager.java, all under
 * vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/):
 * <ul>
 *   <li>PR:361-438: a light that is horizontally rotated or has model transformations needs its model, loaded
 *       synchronously (the export runs off the Swing thread); the light is ignored if the model fails to load
 *       (PR:427-429). Otherwise its transformation needs no model (PR:431-435). With transformations, a source inside
 *       a transformed part of the model is placed through that part's deformation (PR:396-420), any other as the
 *       light itself is (PR:418-419, 423);</li>
 *   <li>APR:191-272, copied here because they are package-private: {@code updateModelTransformations},
 *       {@code intersectsDeformedNode} and {@code getDeformation};</li>
 *   <li>MM:656-718, {@code getPieceOfFurnitureNormalizedModelTransformation}, copied for the same reason.</li>
 * </ul>
 * One instance serves one export: it keeps what it loaded for each light, so the sources of a light share one load.
 * Not thread-safe. Needs Java 3D (a desktop JVM).
 */
public final class ModelLightTransforms implements LightTransformSource {
  /** MM:215: the smallest size of a model in a dimension, centimetres. */
  private static final float MINIMUM_SIZE = 0.001f;

  /** The loaded and deformed model of a light, or only its transformation for a light that needs no model. */
  private static final class LightFrame {
    final Transform3D lightTransform;
    /** Non-null only for a light with model transformations. */
    final Transformation[] transformations;
    final Transform3D normalization;
    final Transform3D undeformedModelInvertedNormalization;
    final Node undeformedModel;
    final Node modelRoot;

    LightFrame(Transform3D lightTransform, Transformation[] transformations, Transform3D normalization,
               Transform3D undeformedModelInvertedNormalization, Node undeformedModel, Node modelRoot) {
      this.lightTransform = lightTransform;
      this.transformations = transformations;
      this.normalization = normalization;
      this.undeformedModelInvertedNormalization = undeformedModelInvertedNormalization;
      this.undeformedModel = undeformedModel;
      this.modelRoot = modelRoot;
    }
  }

  /** A light maps to its frame; a light that could not be loaded maps to null, so it is not loaded again. */
  private final Map<HomeLight, LightFrame> frames = new IdentityHashMap<HomeLight, LightFrame>();

  @Override
  public Transform3D sourceTransform(HomeLight light, LightSource lightSource) {
    LightFrame frame;
    if (frames.containsKey(light)) {
      frame = frames.get(light);
    } else {
      frame = loadFrame(light);
      frames.put(light, frame);
    }
    if (frame == null) {
      return null;
    }
    if (frame.transformations != null) {
      for (Transformation transformation : frame.transformations) {
        // The source's location in the undeformed model space (PR:401-404)
        Point3f lightSourceLocation = LightExporter.normalizedLocation(lightSource);
        frame.undeformedModelInvertedNormalization.transform(lightSourceLocation);
        BoundingSphere lightSphere = new BoundingSphere(new Point3d(lightSourceLocation),
            LightExporter.radiusCm(light, lightSource));
        String transformUserData = transformation.getName() + ModelManager.DEFORMABLE_TRANSFORM_GROUP_SUFFIX;
        if (intersectsDeformedNode(frame.undeformedModel, lightSphere, transformUserData)) {
          // The transformation of the source in the deformed model (PR:406-413)
          Transform3D deformation = getDeformation(frame.modelRoot, new Transform3D(), transformUserData);
          if (deformation != null) {   // PR does not test; the node was found in the identical undeformed clone
            Transform3D deformedLightSourceTransform = new Transform3D(frame.lightTransform);
            deformedLightSourceTransform.mul(frame.normalization);
            deformedLightSourceTransform.mul(deformation);
            deformedLightSourceTransform.mul(frame.undeformedModelInvertedNormalization);
            return deformedLightSourceTransform;
          }
        }
      }
    }
    // A source outside the deformed parts, or a model without deformation (PR:418-419, 423, 431-435)
    return new Transform3D(frame.lightTransform);
  }

  /** The frame of a light, or null if its model failed to load. Source: PR:361-438. */
  private static LightFrame loadFrame(final HomeLight light) {
    if (light.isHorizontallyRotated() || light.getModelTransformations() != null) {
      // Retrieve the 3D model of the light to get the transformation with horizontal rotation
      final LightFrame[] frame = new LightFrame[1];
      ModelManager.getInstance().loadModel(light.getModel(), true, new ModelManager.ModelObserver() {
        public void modelUpdated(BranchGroup modelRoot) {
          frame[0] = frameOfModel(light, modelRoot);
        }

        public void modelError(Exception ex) {
          // In case of problem, ignore light
        }
      });
      return frame[0];
    } else {
      // Compute the light transformation without horizontal rotation
      Transform3D lightTransform = getPieceOfFurnitureNormalizedModelTransformation(light, null);
      return new LightFrame(lightTransform, null, null, null, null, null);
    }
  }

  /** Source: PR:373-394, the body of {@code modelUpdated}. */
  private static LightFrame frameOfModel(HomeLight light, BranchGroup modelRoot) {
    ModelManager modelManager = ModelManager.getInstance();
    float[][] modelRotation = light.getModelRotation();

    Transformation[] transformations = light.getModelTransformations();
    Transform3D undeformedModelInvertedNormalization = null;
    Node undeformedModel = null;
    if (transformations != null) {
      undeformedModel = modelManager.cloneNode(modelRoot);
      undeformedModelInvertedNormalization = modelManager.
          getNormalizedTransform(modelRoot, modelRotation, 1, light.isModelCenteredAtOrigin());
      undeformedModelInvertedNormalization.invert();
      updateModelTransformations(modelRoot, transformations);
    }

    // Compute normalization of the light
    Transform3D normalization = modelManager.
        getNormalizedTransform(modelRoot, modelRotation, 1, light.isModelCenteredAtOrigin());
    TransformGroup normalizedModel = new TransformGroup(normalization);
    normalizedModel.addChild(modelRoot);
    // Get the transformation applied to the light model
    Transform3D lightTransform = getPieceOfFurnitureNormalizedModelTransformation(light, normalizedModel);
    return new LightFrame(lightTransform, transformations, normalization, undeformedModelInvertedNormalization,
        undeformedModel, modelRoot);
  }

  /**
   * Returns a transformation able to place in the scene the normalized model of the given <code>piece</code>.
   * Source: {@code getPieceOfFurnitureNormalizedModelTransformation},
   * vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/ModelManager.java:656-718 (package-private there).
   *
   * @param normalizedModelNode the node matching the normalized model of the piece; required only if the piece is
   *     rotated horizontally
   */
  private static Transform3D getPieceOfFurnitureNormalizedModelTransformation(HomePieceOfFurniture piece,
                                                                              Node normalizedModelNode) {
    // Set piece size
    Transform3D scale = new Transform3D();
    float pieceWidth = piece.getWidth();
    // If piece model is mirrored, inverse its width
    if (piece.isModelMirrored()) {
      pieceWidth *= -1;
    }
    scale.setScale(new Vector3d(pieceWidth, piece.getHeight(), piece.getDepth()));

    Transform3D modelTransform;
    float height;
    if (piece.isHorizontallyRotated() && normalizedModelNode != null) {
      Transform3D horizontalRotationAndScale = new Transform3D();
      // Change its angles around horizontal axes
      if (piece.getPitch() != 0) {
        horizontalRotationAndScale.rotX(-piece.getPitch());
      }
      if (piece.getRoll() != 0) {
        Transform3D rollRotation = new Transform3D();
        rollRotation.rotZ(-piece.getRoll());
        horizontalRotationAndScale.mul(rollRotation, horizontalRotationAndScale);
      }
      horizontalRotationAndScale.mul(scale);

      // Compute center location when the piece is rotated around horizontal axes
      BoundingBox rotatedModelBounds = ModelManager.getInstance().
          getBounds(normalizedModelNode, horizontalRotationAndScale);
      Point3d lower = new Point3d();
      rotatedModelBounds.getLower(lower);
      Point3d upper = new Point3d();
      rotatedModelBounds.getUpper(upper);
      modelTransform = new Transform3D();
      modelTransform.setTranslation(new Vector3d(
          -lower.x - (upper.x - lower.x) / 2,
          -lower.y - (upper.y - lower.y) / 2,
          -lower.z - (upper.z - lower.z) / 2));
      modelTransform.mul(horizontalRotationAndScale);
      height = (float) Math.max(MINIMUM_SIZE, upper.y - lower.y);
    } else {
      modelTransform = scale;
      height = piece.getHeight();
    }

    // Change its angle around vertical axis
    Transform3D verticalRotation = new Transform3D();
    verticalRotation.rotY(-piece.getAngle());
    verticalRotation.mul(modelTransform);

    // Translate it to its location
    Transform3D pieceTransform = new Transform3D();
    float levelElevation;
    if (piece.getLevel() != null) {
      levelElevation = piece.getLevel().getElevation();
    } else {
      levelElevation = 0;
    }
    pieceTransform.setTranslation(new Vector3f(
        piece.getX(),
        piece.getElevation() + height / 2 + levelElevation,
        piece.getY()));
    pieceTransform.mul(verticalRotation);
    return pieceTransform;
  }

  /**
   * Sets the transformations applied to <code>node</code> children. Source: {@code updateModelTransformations},
   * vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/AbstractPhotoRenderer.java:191-196.
   */
  private static void updateModelTransformations(Node node, Transformation[] transformations) {
    for (Transformation transformation : transformations) {
      String transformUserData = transformation.getName() + ModelManager.DEFORMABLE_TRANSFORM_GROUP_SUFFIX;
      updateTransformation(node, transformUserData, transformation.getMatrix());
    }
  }

  /**
   * Sets the transformation matrix of the children which user data is equal to <code>transformGroupUserData</code>.
   * Source: {@code updateTransformation},
   * vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/AbstractPhotoRenderer.java:201-219.
   */
  private static void updateTransformation(Node node, String transformGroupUserData, float[][] matrix) {
    if (node instanceof Group) {
      if (node instanceof TransformGroup
          && transformGroupUserData.equals(node.getUserData())) {
        Matrix4f transformMatrix = new Matrix4f();
        transformMatrix.setRow(0, matrix[0]);
        transformMatrix.setRow(1, matrix[1]);
        transformMatrix.setRow(2, matrix[2]);
        transformMatrix.setRow(3, new float[] {0, 0, 0, 1});
        ((TransformGroup) node).setTransform(new Transform3D(transformMatrix));
      } else {
        Enumeration<?> enumeration = ((Group) node).getAllChildren();
        while (enumeration.hasMoreElements()) {
          updateTransformation((Node) enumeration.nextElement(), transformGroupUserData, matrix);
        }
      }
    }
    // No Link parsing
  }

  /**
   * Returns <code>true</code> if the <code>node<code> or its children with a user data equal to
   * <code>transformGroupUserData</code> intersects with <code>lightBounds</code>. Source:
   * {@code intersectsDeformedNode},
   * vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/AbstractPhotoRenderer.java:225-243.
   */
  private static boolean intersectsDeformedNode(Node node, Bounds lightBounds, String transformGroupUserData) {
    if (node instanceof Group) {
      if (node instanceof TransformGroup) {
        if (transformGroupUserData.equals(node.getUserData())
            && ModelManager.getInstance().getBounds(node).intersect(lightBounds)) {
          return true;
        }
      }
      Enumeration<?> enumeration = ((Group) node).getAllChildren();
      while (enumeration.hasMoreElements()) {
        if (intersectsDeformedNode((Node) enumeration.nextElement(), lightBounds, transformGroupUserData)) {
          return true;
        }
      }
    }
    // No Link parsing
    return false;
  }

  /**
   * Returns the transformation applied from <code>node<code> to its child which user data is equal to
   * <code>transformGroupUserData</code>. Source: {@code getDeformation},
   * vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/AbstractPhotoRenderer.java:249-272.
   */
  private static Transform3D getDeformation(Node node, Transform3D parentTransformation,
                                            String transformGroupUserData) {
    if (node instanceof Group) {
      if (node instanceof TransformGroup) {
        parentTransformation = new Transform3D(parentTransformation);
        Transform3D transform = new Transform3D();
        ((TransformGroup) node).getTransform(transform);
        parentTransformation.mul(transform);
        if (transformGroupUserData.equals(node.getUserData())) {
          return parentTransformation;
        }
      }
      Enumeration<?> enumeration = ((Group) node).getAllChildren();
      while (enumeration.hasMoreElements()) {
        Transform3D transform = getDeformation((Node) enumeration.nextElement(), parentTransformation,
            transformGroupUserData);
        if (transform != null) {
          return transform;
        }
      }
    }
    // No Link parsing
    return null;
  }
}
