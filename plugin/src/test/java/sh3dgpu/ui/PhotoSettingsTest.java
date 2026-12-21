// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.eteks.sweethome3d.model.AspectRatio;
import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.HomeEnvironment;
import java.awt.Dimension;
import java.beans.PropertyChangeListener;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Calendar;
import java.util.Date;
import java.util.GregorianCalendar;
import java.util.List;
import java.util.TimeZone;
import org.junit.jupiter.api.Test;

/**
 * Create photo's proportions, size and time rules that GPU Photo writes into the home (BL-080, BL-081): the height
 * and width a ratio gives, which lenses lock the proportions, the date and time fields Create photo shows, and that
 * only a changed value is written. SH3D's model classes only, so this runs headless in WSL.
 */
class PhotoSettingsTest {
  private static final Dimension VIEW_3D = new Dimension(1000, 500);

  // ---- the ratio choices and the size they give ----

  @Test
  void theChoicesAreCreatePhotosInItsOrder() {
    assertEquals(Arrays.asList(AspectRatio.VIEW_3D_RATIO, AspectRatio.SQUARE_RATIO, AspectRatio.RATIO_4_3,
        AspectRatio.RATIO_3_2, AspectRatio.RATIO_16_9, AspectRatio.RATIO_2_1, AspectRatio.RATIO_24_10,
        AspectRatio.FREE_RATIO), PhotoSettings.CHOICES);
  }

  @Test
  void eachFixedRatioGivesCreatePhotosHeight() {
    assertEquals(1024, PhotoSettings.heightFor(AspectRatio.SQUARE_RATIO, 1024, 700, VIEW_3D));
    assertEquals(768, PhotoSettings.heightFor(AspectRatio.RATIO_4_3, 1024, 700, VIEW_3D));
    assertEquals(683, PhotoSettings.heightFor(AspectRatio.RATIO_3_2, 1024, 700, VIEW_3D));
    assertEquals(576, PhotoSettings.heightFor(AspectRatio.RATIO_16_9, 1024, 700, VIEW_3D));
    assertEquals(512, PhotoSettings.heightFor(AspectRatio.RATIO_2_1, 1024, 700, VIEW_3D));
    assertEquals(427, PhotoSettings.heightFor(AspectRatio.RATIO_24_10, 1024, 700, VIEW_3D));
  }

  @Test
  void aFixedRatioGivesCreatePhotosWidth() {
    assertEquals(1024, PhotoSettings.widthFor(AspectRatio.RATIO_16_9, 700, 576, VIEW_3D));
    assertEquals(768, PhotoSettings.widthFor(AspectRatio.RATIO_4_3, 700, 576, VIEW_3D));
    assertEquals(864, PhotoSettings.widthFor(AspectRatio.RATIO_3_2, 700, 576, VIEW_3D));
    assertEquals(576, PhotoSettings.widthFor(AspectRatio.SQUARE_RATIO, 700, 576, VIEW_3D));
    assertEquals(1152, PhotoSettings.widthFor(AspectRatio.RATIO_2_1, 700, 576, VIEW_3D));
    assertEquals(1382, PhotoSettings.widthFor(AspectRatio.RATIO_24_10, 700, 576, VIEW_3D));
  }

  @Test
  void aSizeNeverRoundsBelowOnePixel() {
    assertEquals(1, PhotoSettings.heightFor(AspectRatio.RATIO_24_10, 1, 700, VIEW_3D));
    assertEquals(1, PhotoSettings.heightFor(AspectRatio.VIEW_3D_RATIO, 1, 700, new Dimension(1000, 1)));
    assertEquals(1, PhotoSettings.widthFor(AspectRatio.VIEW_3D_RATIO, 700, 1, new Dimension(1, 1000)));
  }

  @Test
  void theViewRatioFollowsThe3DView() {
    assertEquals(512, PhotoSettings.heightFor(AspectRatio.VIEW_3D_RATIO, 1024, 700, VIEW_3D));
    assertEquals(600, PhotoSettings.widthFor(AspectRatio.VIEW_3D_RATIO, 700, 300, VIEW_3D));
    // the view's ratio is a float, as in PhotoPanel:478: 800 / 600 is 1.3333334f, and 1000 / 1.3333334f = 749.99994
    assertEquals(750, PhotoSettings.heightFor(AspectRatio.VIEW_3D_RATIO, 1000, 700, new Dimension(800, 600)));
    assertEquals(PhotoSize.heightFor(1000, new Dimension(800, 600)),
        PhotoSettings.heightFor(AspectRatio.VIEW_3D_RATIO, 1000, 700, new Dimension(800, 600)));
  }

  @Test
  void aViewWithNoAreaKeepsTheStoredSide() {
    for (Dimension noArea : new Dimension[] {null, new Dimension(0, 0), new Dimension(0, 500),
        new Dimension(1000, 0)}) {
      assertEquals(700, PhotoSettings.heightFor(AspectRatio.VIEW_3D_RATIO, 1024, 700, noArea));
      assertEquals(1024, PhotoSettings.widthFor(AspectRatio.VIEW_3D_RATIO, 1024, 700, noArea));
    }
    // a fixed ratio does not read the view at all
    assertEquals(768, PhotoSettings.heightFor(AspectRatio.RATIO_4_3, 1024, 700, null));
    assertEquals(1024, PhotoSettings.widthFor(AspectRatio.RATIO_4_3, 1024, 768, new Dimension(0, 0)));
  }

  @Test
  void freeKeepsBothSides() {
    assertEquals(700, PhotoSettings.heightFor(AspectRatio.FREE_RATIO, 1024, 700, VIEW_3D));
    assertEquals(1024, PhotoSettings.widthFor(AspectRatio.FREE_RATIO, 1024, 700, VIEW_3D));
  }

  @Test
  void onlyFisheyeAndSphericalLockTheProportions() {
    assertTrue(PhotoSettings.proportionsLocked(Camera.Lens.FISHEYE));
    assertTrue(PhotoSettings.proportionsLocked(Camera.Lens.SPHERICAL));
    assertFalse(PhotoSettings.proportionsLocked(Camera.Lens.PINHOLE));
    assertFalse(PhotoSettings.proportionsLocked(Camera.Lens.NORMAL));
  }

  // ---- date and time ----

  @Test
  void dateAndTimeFieldsRoundTrip() {
    long time = PhotoSettings.cameraTime(2027, 6, 21, 14, 0, 0);

    assertArrayEquals(new int[] {2027, 6, 21, 14, 0, 0}, PhotoSettings.dateTimeFields(time));
    assertEquals(time, PhotoSettings.cameraTime(2027, 6, 21, 14, 0, 0));
    long late = PhotoSettings.cameraTime(2026, 12, 31, 23, 59, 58);
    assertArrayEquals(new int[] {2026, 12, 31, 23, 59, 58}, PhotoSettings.dateTimeFields(late));
  }

  @Test
  void aCameraTimeIsInUtcWithNoMilliseconds() {
    assertEquals(1813586400000L, PhotoSettings.cameraTime(2027, 6, 21, 14, 0, 0)); // 2027-06-21T14:00:00Z
    assertEquals(0L, PhotoSettings.cameraTime(1970, 1, 1, 0, 0, 0));
    assertEquals(7000L,
        PhotoSettings.cameraTime(2027, 6, 21, 14, 0, 7) - PhotoSettings.cameraTime(2027, 6, 21, 14, 0, 0));
  }

  @Test
  void theFieldsAreWhatCreatePhotoShowsInAnotherZone() {
    TimeZone saved = TimeZone.getDefault();
    try {
      for (String zone : new String[] {"Asia/Amman", "America/Los_Angeles", "Pacific/Auckland", "UTC"}) {
        TimeZone.setDefault(TimeZone.getTimeZone(zone));
        long time = PhotoSettings.cameraTime(2027, 6, 21, 14, 30, 15);
        // PhotoPanel:295: the date and time spinners show this Date in the default zone
        Date shown = new Date(Camera.convertTimeToTimeZone(time, TimeZone.getDefault().getID()));
        Calendar local = new GregorianCalendar(TimeZone.getDefault());
        local.setTime(shown);
        int[] fields = {local.get(Calendar.YEAR), local.get(Calendar.MONTH) + 1, local.get(Calendar.DAY_OF_MONTH),
            local.get(Calendar.HOUR_OF_DAY), local.get(Calendar.MINUTE), local.get(Calendar.SECOND)};

        assertArrayEquals(fields, PhotoSettings.dateTimeFields(time), zone);
        assertArrayEquals(new int[] {2027, 6, 21, 14, 30, 15}, fields, zone);
      }
    } finally {
      TimeZone.setDefault(saved);
    }
  }

  // ---- writing only what changed ----

  private static final class Events {
    final List<String> names = new ArrayList<>();
    final PropertyChangeListener listener = event -> names.add(event.getPropertyName());

    int count(Enum<?> property) {
      int count = 0;
      for (String name : names) {
        if (name.equals(property.name())) {
          count++;
        }
      }
      return count;
    }
  }

  @Test
  void writesOnlyWhatChanged() {
    Home home = new Home();
    HomeEnvironment environment = home.getEnvironment();
    Camera camera = home.getCamera();
    environment.setPhotoWidth(1024);
    environment.setPhotoHeight(768);
    environment.setPhotoAspectRatio(AspectRatio.RATIO_4_3);
    camera.setTime(PhotoSettings.cameraTime(2027, 6, 21, 14, 0, 0));
    Events events = new Events();
    environment.addPropertyChangeListener(events.listener);
    camera.addPropertyChangeListener(events.listener);

    // the home's own values: nothing is written
    PhotoSettings.writeSize(environment, 1024, 768);
    PhotoSettings.writeProportions(environment, AspectRatio.RATIO_4_3);
    PhotoSettings.writeTime(home, camera.getTime());
    assertEquals(new ArrayList<String>(), events.names);

    // a new width fires PHOTO_WIDTH once and leaves the height alone
    PhotoSettings.writeSize(environment, 1280, 768);
    assertEquals(1, events.count(HomeEnvironment.Property.PHOTO_WIDTH));
    assertEquals(0, events.count(HomeEnvironment.Property.PHOTO_HEIGHT));
    assertEquals(1280, environment.getPhotoWidth());
    assertEquals(768, environment.getPhotoHeight());

    // a new height fires PHOTO_HEIGHT once
    PhotoSettings.writeSize(environment, 1280, 720);
    assertEquals(1, events.count(HomeEnvironment.Property.PHOTO_WIDTH));
    assertEquals(1, events.count(HomeEnvironment.Property.PHOTO_HEIGHT));
    assertEquals(720, environment.getPhotoHeight());

    // new proportions fire PHOTO_ASPECT_RATIO once
    PhotoSettings.writeProportions(environment, AspectRatio.RATIO_16_9);
    assertEquals(1, events.count(HomeEnvironment.Property.PHOTO_ASPECT_RATIO));
    assertEquals(AspectRatio.RATIO_16_9, environment.getPhotoAspectRatio());

    // a new time fires the camera's TIME once, on the home's current camera
    long evening = PhotoSettings.cameraTime(2027, 6, 21, 21, 15, 0);
    PhotoSettings.writeTime(home, evening);
    assertEquals(1, events.count(Camera.Property.TIME));
    assertEquals(evening, camera.getTime());
    assertEquals(evening, home.getCamera().getTime());

    // writing the same values again changes nothing more
    int total = events.names.size();
    PhotoSettings.writeSize(environment, 1280, 720);
    PhotoSettings.writeProportions(environment, AspectRatio.RATIO_16_9);
    PhotoSettings.writeTime(home, evening);
    assertEquals(total, events.names.size());
  }

  @Test
  void theTimeIsWrittenToTheCurrentCameraOnly() {
    Home home = new Home();
    long before = home.getTopCamera().getTime();
    home.setCamera(home.getObserverCamera());
    long observerBefore = home.getObserverCamera().getTime();
    long time = PhotoSettings.cameraTime(2027, 12, 1, 8, 0, 0);

    PhotoSettings.writeTime(home, time);

    assertEquals(time, home.getObserverCamera().getTime());
    assertEquals(before, home.getTopCamera().getTime());
    assertFalse(observerBefore == time);
  }
}
