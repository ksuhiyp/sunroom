// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.eteks.sweethome3d.model.AspectRatio;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.HomeEnvironment;
import java.awt.EventQueue;
import java.lang.reflect.InvocationTargetException;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.ResourceBundle;
import java.util.concurrent.Callable;
import javax.swing.JPanel;
import org.junit.jupiter.api.Test;

/**
 * The size row GPU Photo and the batch window share ({@link PhotoSizeRow}, BL-080, BL-082), headless, on the event
 * thread: what it shows of the home's photo size and proportions, what the user's changes write into the home, and
 * that the home's own changes and the 3D view's resizing write nothing. Ported from the Task 6 reviewer's scratch
 * checks; the dialogs' Windows tests check the same through the real windows.
 */
class PhotoSizeRowTest {
  private static final ResourceBundle LABELS = ResourceBundle.getBundle("sh3dgpu.plugin.package");

  @Test
  void openingAndShowingTheHomeWriteNothing() throws Exception {
    onEdt(() -> {
      Home home = home(AspectRatio.RATIO_16_9);
      List<String> events = record(home);

      PhotoSizeRow row = new PhotoSizeRow(home, null, LABELS);

      assertEquals(Collections.emptyList(), events, "opening writes nothing");
      assertEquals(1024, row.width());
      assertEquals(576, row.height(), "16:9 gives the width its height, not the stored 700");
      assertSame(AspectRatio.RATIO_16_9, row.proportions());
      row.showHomeSettings();
      assertEquals(Collections.emptyList(), events, "showing the home's settings again writes nothing");
      row.close();
      return null;
    });
  }

  @Test
  void aTypedWidthIsWrittenWithItsHeight() throws Exception {
    onEdt(() -> {
      Home home = home(AspectRatio.RATIO_16_9);
      PhotoSizeRow row = new PhotoSizeRow(home, null, LABELS);

      row.widthSpinner().setValue(1280);

      assertEquals(1280, home.getEnvironment().getPhotoWidth());
      assertEquals(720, home.getEnvironment().getPhotoHeight(), "the height that follows is written with it");
      assertEquals(720, row.height(), "and shown");
      row.close();
      return null;
    });
  }

  @Test
  void theHomesChangeIsShownAndNothingIsWrittenBack() throws Exception {
    onEdt(() -> {
      Home home = home(AspectRatio.RATIO_16_9);
      PhotoSizeRow row = new PhotoSizeRow(home, null, LABELS);
      row.widthSpinner().setValue(1280);
      int[] changes = {0};
      row.onChange(() -> changes[0]++);
      List<String> events = record(home);

      home.getEnvironment().setPhotoAspectRatio(AspectRatio.SQUARE_RATIO);   // as an open Create photo would

      assertSame(AspectRatio.SQUARE_RATIO, row.proportions(), "the home's Square is shown");
      assertEquals(1280, row.height(), "with the height Square gives the width");
      assertEquals(720, home.getEnvironment().getPhotoHeight(), "nothing is written back");
      assertEquals(Collections.singletonList(HomeEnvironment.Property.PHOTO_ASPECT_RATIO.name()), events,
          "the home's own change is the only one");
      assertTrue(changes[0] > 0, "onChange runs on the home's change too");
      row.close();
      return null;
    });
  }

  @Test
  void pickedProportionsAreWrittenWithTheirHeight() throws Exception {
    onEdt(() -> {
      Home home = home(AspectRatio.RATIO_16_9);
      PhotoSizeRow row = new PhotoSizeRow(home, null, LABELS);

      row.proportionsList().setSelectedItem(AspectRatio.RATIO_4_3);

      assertSame(AspectRatio.RATIO_4_3, home.getEnvironment().getPhotoAspectRatio());
      assertEquals(768, home.getEnvironment().getPhotoHeight(), "the height 4:3 gives 1024 is written with them");
      assertEquals(768, row.height());
      row.close();
      return null;
    });
  }

  @Test
  void turningTheRowOnKeepsALensLockedListOff() throws Exception {
    onEdt(() -> {
      PhotoSizeRow row = new PhotoSizeRow(home(AspectRatio.RATIO_16_9), null, LABELS);

      row.setProportionsEnabled(false);
      row.setEnabled(false);
      assertFalse(row.widthSpinner().isEnabled(), "a running batch locks the width");
      assertFalse(row.heightSpinner().isEnabled(), "and the height");
      row.setEnabled(true);

      assertTrue(row.widthSpinner().isEnabled());
      assertFalse(row.proportionsList().isEnabled(), "setEnabled(true) keeps a lens-locked list off");
      row.setProportionsEnabled(true);
      assertTrue(row.proportionsList().isEnabled(), "the list is back on with the lens");
      row.setEnabled(false);
      row.setProportionsEnabled(true);
      assertFalse(row.proportionsList().isEnabled(), "the lens cannot turn on the list of a locked row");
      row.close();
      return null;
    });
  }

  @Test
  void aClosedRowNeitherFollowsTheHomeNorWrites() throws Exception {
    onEdt(() -> {
      Home home = home(AspectRatio.RATIO_4_3);
      PhotoSizeRow row = new PhotoSizeRow(home, null, LABELS);

      row.close();
      row.close();
      home.getEnvironment().setPhotoAspectRatio(AspectRatio.RATIO_2_1);
      assertSame(AspectRatio.RATIO_4_3, row.proportions(), "a closed row no longer follows the home");
      row.widthSpinner().setValue(640);

      assertEquals(1024, home.getEnvironment().getPhotoWidth(), "a closed row writes nothing on a spinner change");
      return null;
    });
  }

  /**
   * The "3D view" proportions follow the 3D view's shape; its resizing moves the height and writes nothing. The
   * resize event is posted on the event queue, so each step is its own event-thread task, run after it.
   */
  @Test
  void theHeightOf3DViewFollowsTheViewAndWritesNothing() throws Exception {
    JPanel view = new JPanel();
    Home home = onEdt(() -> {
      view.setSize(800, 400);
      return home(AspectRatio.VIEW_3D_RATIO);
    });
    List<String> events = onEdt(() -> record(home));
    PhotoSizeRow row = onEdt(() -> new PhotoSizeRow(home, view, LABELS));
    assertEquals(512, (int) onEdt(row::height), "a 2:1 view gives 1024 its height of 512 on opening");

    onEdt(() -> {
      view.setSize(600, 600);
      return null;
    });
    assertEquals(1024, (int) onEdt(row::height), "the height follows the view's new shape");
    assertEquals(Collections.emptyList(), onEdt(() -> new ArrayList<String>(events)), "the resize writes nothing");

    onEdt(() -> {
      row.close();
      row.close();
      view.setSize(400, 800);
      return null;
    });
    assertEquals(1024, (int) onEdt(row::height), "a closed row no longer follows the view");
    assertEquals(1024, (int) onEdt(() -> home.getEnvironment().getPhotoWidth()));
  }

  @Test
  void showProblemShowsAndHidesTheLine() throws Exception {
    onEdt(() -> {
      PhotoSizeRow row = new PhotoSizeRow(home(AspectRatio.RATIO_16_9), null, LABELS);
      assertFalse(row.problemLine().isVisible(), "hidden until there is a problem");

      row.showProblem("Too large for this GPU");
      assertTrue(row.problemLine().isVisible());
      assertEquals("Too large for this GPU", row.problemLine().getText());

      row.showProblem(null);
      assertFalse(row.problemLine().isVisible());
      row.close();
      return null;
    });
  }

  /** A home whose stored photo is 1024 x 700 with these proportions. */
  private static Home home(AspectRatio proportions) {
    Home home = new Home();
    HomeEnvironment environment = home.getEnvironment();
    environment.setPhotoWidth(1024);
    environment.setPhotoHeight(700);
    environment.setPhotoAspectRatio(proportions);
    return home;
  }

  /** The names of the home's photo properties changed from now on, in order. */
  private static List<String> record(Home home) {
    List<String> events = new ArrayList<String>();
    home.getEnvironment().addPropertyChangeListener(event -> events.add(event.getPropertyName()));
    return events;
  }

  private static <T> T onEdt(Callable<T> task) throws Exception {
    Object[] result = new Object[1];
    try {
      EventQueue.invokeAndWait(() -> {
        try {
          result[0] = task.call();
        } catch (Exception failure) {
          throw new IllegalStateException(failure);
        }
      });
    } catch (InvocationTargetException thrown) {
      Throwable cause = thrown.getCause();
      if (cause instanceof IllegalStateException && cause.getCause() instanceof Exception) {
        throw (Exception) cause.getCause();
      }
      if (cause instanceof Error) {
        throw (Error) cause;
      }
      throw (RuntimeException) cause;
    }
    @SuppressWarnings("unchecked")
    T value = (T) result[0];
    return value;
  }
}
