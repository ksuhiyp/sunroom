// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.File;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.time.format.FormatStyle;
import java.util.Locale;
import java.util.ResourceBundle;
import org.junit.jupiter.api.Test;
import sh3dgpu.support.SupportFile;

/** The rules of the support window's file chooser that need no window (the window itself: SupportWindowWinTest). */
class SupportWindowTest {
  private static final ResourceBundle LABELS = ResourceBundle.getBundle("sh3dgpu.plugin.package", Locale.ROOT);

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

  @Test
  void theLastJobLineNamesTheHomeAndTheTimeInTheLocalesOwnFormat() {
    SupportFile.LastJob last = new SupportFile.LastJob("Maison", LocalDateTime.of(2026, 12, 22, 10, 0));

    String us = SupportWindow.lastJobText(LABELS, last, Locale.US);
    String france = SupportWindow.lastJobText(LABELS, last, Locale.FRANCE);

    assertEquals("Last job: Maison, " + DateTimeFormatter.ofLocalizedDateTime(FormatStyle.MEDIUM, FormatStyle.SHORT)
        .withLocale(Locale.US).format(last.time()), us);
    assertEquals("Last job: Maison, " + DateTimeFormatter.ofLocalizedDateTime(FormatStyle.MEDIUM, FormatStyle.SHORT)
        .withLocale(Locale.FRANCE).format(last.time()), france);
    assertTrue(!us.equals(france), "the time follows the locale: " + us + " / " + france);
    assertTrue(!us.contains("20261222"), "no raw folder stamp: " + us);
  }

  @Test
  void aJobWhoseTimeCannotBeReadIsNamedByItsHomeAlone() {
    SupportFile.LastJob last = new SupportFile.LastJob("renamed by hand", null);

    assertEquals("Last job: renamed by hand", SupportWindow.lastJobText(LABELS, last, Locale.US));
  }

  @Test
  void withNoJobTheLineSaysSo() {
    assertEquals("No job yet", SupportWindow.lastJobText(LABELS, null, Locale.US));
  }
}
