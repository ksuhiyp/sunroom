// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import static org.junit.jupiter.api.Assertions.assertEquals;

import java.io.File;
import java.time.LocalDateTime;
import org.junit.jupiter.api.Test;

/** The rules of the support window's file chooser that need no window (the window itself: SupportWindowWinTest). */
class SupportWindowTest {
  @Test
  void theSuggestedNameIsSunroomSupportAndTheTimeInTwoDigitFields() {
    assertEquals("sunroom-support-20261222-093005.zip",
        SupportWindow.defaultFileName(LocalDateTime.of(2026, 12, 22, 9, 30, 5)));
  }

  @Test
  void aNameTypedWithoutZipGetsItAndAZipNameStaysAsItIs() {
    assertEquals(new File("folder", "report.zip"), SupportWindow.withZipExtension(new File("folder", "report")));
    assertEquals(new File("folder", "report.v2.zip"), SupportWindow.withZipExtension(new File("folder", "report.v2")));
    assertEquals(new File("folder", "report.zip"), SupportWindow.withZipExtension(new File("folder", "report.zip")));
    assertEquals(new File("folder", "REPORT.ZIP"), SupportWindow.withZipExtension(new File("folder", "REPORT.ZIP")));
  }
}
