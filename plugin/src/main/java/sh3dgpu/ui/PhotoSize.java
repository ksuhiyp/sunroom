// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import com.eteks.sweethome3d.model.Camera;
import java.awt.Dimension;
import sh3dgpu.exporter.CameraExporter;
import sh3dgpu.exporter.ExportConfig;

/**
 * The photo size in the GPU Photo dialog: the height the 3D view's shape gives a width (SH3D's "3D view" proportions,
 * the one choice that depends on a window), and the size the lens makes the rendered image (AC-05-1). No Swing;
 * {@link Dimension} is only a pair of ints.
 *
 * <p>SH3D's rule is in {@code vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/viewcontroller/
 * AbstractPhotoController.java} ("AbstractPhotoController:LINE" below) and {@code vendor/SweetHome3D-7.6.1-src/src/
 * com/eteks/sweethome3d/swing/PhotoPanel.java} ("PhotoPanel:LINE").
 */
public final class PhotoSize {
  private PhotoSize() {
  }

  /**
   * The photo height SH3D gives {@code width} under the "3D view" proportions: {@code width / ratio} with the
   * 3D view's ratio kept as a {@code float} and rounded with {@code Math.round}, never below one pixel.
   *
   * @throws IllegalArgumentException if the 3D view has no area, see {@link #hasProportions}
   */
  public static int heightFor(int width, Dimension view3D) {
    if (!hasProportions(view3D)) {
      throw new IllegalArgumentException("The 3D view has no proportions: " + view3D);
    }
    // PhotoPanel:478 takes the ratio as a float:
    float view3DAspectRatio = (float) view3D.width / view3D.height;
    // AbstractPhotoController:182 and :286: int / float, then Math.round(float)
    return Math.max(1, Math.round(width / view3DAspectRatio));
  }

  /**
   * Whether a 3D view of this size has proportions to keep: both sides above zero. SH3D itself only skips the update
   * when the ratio is {@code +Infinity}, a view of no height (AbstractPhotoController:181, :213 and :285 compare with
   * {@code Float.POSITIVE_INFINITY} and nothing else); a view of no width would give a height of
   * {@code Integer.MAX_VALUE} (the ratio 0), and one of neither side a height of 0 (the ratio NaN). Here a null view
   * or one with a zero side has no proportions, and the callers keep the height (or width) they have, which is what
   * SH3D does in the one case it does guard.
   */
  public static boolean hasProportions(Dimension view3D) {
    return view3D != null && view3D.width > 0 && view3D.height > 0;
  }

  /**
   * The size of the image the lens makes from the size asked for, shown next to the size fields: a fisheye image
   * is square and a spherical one 2:1 (TH-25, G13), the width as asked; any other lens is unchanged.
   * Delegates to {@link CameraExporter#imageShape}.
   *
   * @return {width, height}
   */
  public static int[] rendered(Camera.Lens lens, int width, int height, ExportConfig config) {
    return CameraExporter.imageShape(lens, width, height, config);
  }

  /**
   * Whether GPU Photo renders a view seen through {@code lens} with the Default lens (the pinhole) instead: true for
   * {@link Camera.Lens#FISHEYE} only. Renderer 0.8.0 draws Depth of field ({@link Camera.Lens#NORMAL}) as a thin lens
   * and Spherical as a panorama; the Fisheye still gets no projection of its own, and the dialog says so (BL-009).
   */
  public static boolean rendersAsDefault(Camera.Lens lens) {
    return lens == Camera.Lens.FISHEYE;
  }
}
