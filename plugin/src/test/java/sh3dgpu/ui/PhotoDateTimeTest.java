// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.ArrayList;
import java.util.Collections;
import java.util.Date;
import java.util.GregorianCalendar;
import java.util.List;
import java.util.Locale;
import java.util.TimeZone;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

/** The patterns and the reading of Create photo's date and time spinners, as the dialog uses them (BL-080). */
@Tag("BL-080")
class PhotoDateTimeTest {
  private static final TimeZone UTC = TimeZone.getTimeZone("UTC");
  private static final TimeZone TOKYO = TimeZone.getTimeZone("Asia/Tokyo");

  @Test
  void theDatePatternHasAFourDigitYear() {
    assertEquals("M/d/yyyy", PhotoDateTime.datePattern(Locale.US), "the short date of the United States, year in full");
    for (Locale locale : new Locale[] {Locale.US, Locale.UK, Locale.FRANCE, Locale.GERMANY, Locale.JAPAN}) {
      String pattern = PhotoDateTime.datePattern(locale);
      assertFalse(pattern.matches(".*(?<!y)yy(?!y).*"), locale + ": no two-digit year in " + pattern);
    }
  }

  @Test
  void englishIsTwelveHoursWhereCreatePhotoSaysSoAndTwentyFourElsewhere() {
    for (String country : PhotoDateTime.TWELVE_HOUR_COUNTRIES) {
      assertTrue(PhotoDateTime.timePattern(new Locale("en", country)).contains("a"),
          "en-" + country + " reads a 12-hour clock (a sorted list: the binary search finds every entry)");
    }
    assertEquals("h:mm a", PhotoDateTime.timePattern(Locale.US));
    for (Locale locale : new Locale[] {Locale.UK, new Locale("en", "IE"), new Locale("en", "ZA"), new Locale("en")}) {
      String pattern = PhotoDateTime.timePattern(locale);
      assertTrue(pattern.contains("H") && !pattern.contains("a"), locale + " reads the 24-hour clock: " + pattern);
    }
  }

  @Test
  void theListOfTwelveHourCountriesIsSortedForTheBinarySearch() {
    List<String> sorted = new ArrayList<String>(PhotoDateTime.TWELVE_HOUR_COUNTRIES);
    Collections.sort(sorted);
    assertEquals(sorted, PhotoDateTime.TWELVE_HOUR_COUNTRIES);
  }

  @Test
  void anotherLanguageTakesItsOwnShortTime() {
    String french = PhotoDateTime.timePattern(Locale.FRANCE);
    assertTrue(french.contains("H") && !french.contains("a"), french);
  }

  @Test
  void secondsAreShownOnlyWhenThePatternHasThem() {
    assertFalse(PhotoDateTime.showsSeconds("h:mm a"));
    assertFalse(PhotoDateTime.showsSeconds("HH:mm"));
    assertTrue(PhotoDateTime.showsSeconds("HH:mm:ss"));
  }

  @Test
  void theFieldsAreTheDateOfOneSpinnerAndTheTimeOfTheOtherInTheZone() {
    Date date = new GregorianCalendar(2027, 5, 21, 3, 0, 0).getTime();   // June (months count from 0); time ignored
    Date time = new GregorianCalendar(1999, 0, 1, 14, 5, 37).getTime();   // the date is ignored

    assertArrayEquals(new int[] {2027, 6, 21, 14, 5, 37},
        PhotoDateTime.fields(date, time, TimeZone.getDefault()));
  }

  @Test
  void theSameInstantReadsAsAnotherDayInAnotherZone() {
    Date instant = new Date(1_800_000_000_000L);   // 2027-01-15 08:00:00 UTC

    assertArrayEquals(new int[] {2027, 1, 15, 8, 0, 0}, PhotoDateTime.fields(instant, instant, UTC));
    assertArrayEquals(new int[] {2027, 1, 15, 17, 0, 0}, PhotoDateTime.fields(instant, instant, TOKYO));
  }

  @Test
  void aFieldTheUserCannotSeeIsNoEdit() {
    int[] shown = {2027, 6, 21, 14, 0, 37};

    assertTrue(PhotoDateTime.sameShownFields(shown, new int[] {2027, 6, 21, 14, 0, 0}, false), "seconds not shown");
    assertFalse(PhotoDateTime.sameShownFields(shown, new int[] {2027, 6, 21, 14, 0, 0}, true), "seconds shown");
    assertFalse(PhotoDateTime.sameShownFields(shown, new int[] {2027, 6, 21, 14, 1, 37}, false), "a minute");
    assertFalse(PhotoDateTime.sameShownFields(shown, new int[] {2027, 6, 22, 14, 0, 37}, false), "a day");
    assertTrue(PhotoDateTime.sameShownFields(shown, shown.clone(), true));
  }
}
