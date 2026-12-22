// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import com.eteks.sweethome3d.model.AspectRatio;
import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.HomeEnvironment;
import java.awt.Dimension;
import java.util.Arrays;
import java.util.Calendar;
import java.util.Collections;
import java.util.GregorianCalendar;
import java.util.List;
import java.util.TimeZone;

/**
 * SH3D's Create photo rules for the proportions, the size and the date and time, so that the GPU Photo dialog writes
 * them into the home exactly as Create photo does and Create photo shows them afterwards (BL-080, BL-081). No Swing;
 * {@link Dimension} is only a pair of ints.
 *
 * <p>The rules are in {@code vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/}: {@code viewcontroller/
 * AbstractPhotoController.java} ("AbstractPhotoController:LINE" below), {@code viewcontroller/PhotoController.java}
 * ("PhotoController:LINE"), {@code swing/PhotoPanel.java} ("PhotoPanel:LINE"), {@code swing/
 * PhotoSizeAndQualityPanel.java} ("PhotoSizeAndQualityPanel:LINE") and {@code model/Camera.java} ("Camera:LINE").
 * The model setters the write methods call fire a property change only for a value that differs
 * ({@code model/HomeEnvironment.java:440-446}, {@code :461-467}, {@code :482-489}; Camera:279-285), so writing a value
 * the home already has is silent.
 */
public final class PhotoSettings {
  private PhotoSettings() {
  }

  /**
   * The proportions Create photo offers, in its order: the 3D view's, then the fixed ratios
   * (PhotoSizeAndQualityPanel:147-154). {@link AspectRatio#FREE_RATIO} is last: Create photo has no entry for it,
   * it is the "Apply proportions" box unticked (PhotoSizeAndQualityPanel:140-146).
   */
  public static final List<AspectRatio> CHOICES = Collections.unmodifiableList(Arrays.asList(
      AspectRatio.VIEW_3D_RATIO, AspectRatio.SQUARE_RATIO, AspectRatio.RATIO_4_3, AspectRatio.RATIO_3_2,
      AspectRatio.RATIO_16_9, AspectRatio.RATIO_2_1, AspectRatio.RATIO_24_10, AspectRatio.FREE_RATIO));

  /**
   * The photo height Create photo gives {@code width} under {@code ratio} (AbstractPhotoController:179-187, and
   * :150-156 when the ratio is chosen): {@code width / ratio} rounded with {@code Math.round}, the ratio a
   * {@code float} ({@link AspectRatio#getValue}). The 3D view's ratio is kept as a {@code float} too
   * ({@link PhotoSize#heightFor}); when the view has no proportions ({@link PhotoSize#hasProportions}; SH3D guards
   * only a view of no height, AbstractPhotoController:181) the height is left alone. {@link AspectRatio#FREE_RATIO}
   * has no value and keeps {@code height}. A computed height is at least one pixel; a side that is kept is returned as
   * it is.
   */
  public static int heightFor(AspectRatio ratio, int width, int height, Dimension view3D) {
    if (ratio == AspectRatio.VIEW_3D_RATIO) {
      return PhotoSize.hasProportions(view3D) ? PhotoSize.heightFor(width, view3D) : height;
    }
    Float value = ratio.getValue();
    return value == null ? height : Math.max(1, Math.round(width / value));
  }

  /**
   * The photo width Create photo gives {@code height} under {@code ratio} (AbstractPhotoController:211-219):
   * {@code height * ratio} rounded with {@code Math.round}, the ratio a {@code float}; the 3D view's ratio is
   * {@code (float) width / height} of the view (PhotoPanel:478), and a view with no proportions leaves the width alone
   * ({@link PhotoSize#hasProportions}; SH3D guards only a view of no height, AbstractPhotoController:213).
   * {@link AspectRatio#FREE_RATIO} keeps {@code width}. A computed width is at least one pixel; a side that is kept is
   * returned as it is.
   */
  public static int widthFor(AspectRatio ratio, int width, int height, Dimension view3D) {
    if (ratio == AspectRatio.VIEW_3D_RATIO) {
      if (!PhotoSize.hasProportions(view3D)) {
        return width;
      }
      float view3DAspectRatio = (float) view3D.width / view3D.height;
      return Math.max(1, Math.round(height * view3DAspectRatio));
    }
    Float value = ratio.getValue();
    return value == null ? width : Math.max(1, Math.round(height * value));
  }

  /**
   * Whether the lens fixes the proportions, so that the choice is off: a fisheye image is square and a spherical one
   * 2:1 (PhotoPanel:668-673, TH-25). Create photo applies it only while its lens choice is shown.
   */
  public static boolean proportionsLocked(Camera.Lens lens) {
    return lens == Camera.Lens.FISHEYE || lens == Camera.Lens.SPHERICAL;
  }

  /**
   * The date and time fields Create photo shows for a camera time: {year, month 1-12, day, hour, minute, second}.
   * The camera's time is milliseconds since the Epoch "in UTC time zone" (Camera:274-278), and Create photo turns it
   * into the default zone with {@link Camera#convertTimeToTimeZone}, which copies these fields across zones
   * (Camera:291-303, PhotoPanel:295), so the fields shown are the UTC fields, whatever the zone. (A local time that
   * does not exist in the default zone, inside a daylight-saving gap, is shifted by that conversion; SH3D shows the
   * shifted time and this does not.)
   */
  public static int[] dateTimeFields(long cameraTime) {
    Calendar utc = new GregorianCalendar(TimeZone.getTimeZone("UTC"));
    utc.setTimeInMillis(cameraTime);
    return new int[] {utc.get(Calendar.YEAR), utc.get(Calendar.MONTH) + 1, utc.get(Calendar.DAY_OF_MONTH),
        utc.get(Calendar.HOUR_OF_DAY), utc.get(Calendar.MINUTE), utc.get(Calendar.SECOND)};
  }

  /**
   * The camera time for date and time fields as Create photo merges them: the fields in a UTC calendar
   * (PhotoPanel:356-368). The milliseconds are 0; Create photo's calendar keeps the clock's.
   *
   * @param month 1 to 12
   */
  public static long cameraTime(int year, int month, int day, int hour, int minute, int second) {
    Calendar utc = new GregorianCalendar(TimeZone.getTimeZone("UTC"));
    utc.clear();
    utc.set(year, month - 1, day, hour, minute, second);
    return utc.getTimeInMillis();
  }

  /** Writes the photo width and height into the home's environment, as AbstractPhotoController:188 and :220 do. */
  public static void writeSize(HomeEnvironment environment, int width, int height) {
    environment.setPhotoWidth(width);
    environment.setPhotoHeight(height);
  }

  /** Writes the proportions into the home's environment, as AbstractPhotoController:149 does. */
  public static void writeProportions(HomeEnvironment environment, AspectRatio ratio) {
    environment.setPhotoAspectRatio(ratio);
  }

  /**
   * Writes the time into the home's current camera, as PhotoController:172-175 does (the camera Create photo would
   * show: the top camera or the observer's, whichever the home looks through now).
   */
  public static void writeTime(Home home, long cameraTime) {
    home.getCamera().setTime(cameraTime);
  }
}
