// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import java.text.DateFormat;
import java.text.SimpleDateFormat;
import java.util.Arrays;
import java.util.Calendar;
import java.util.Collections;
import java.util.Date;
import java.util.GregorianCalendar;
import java.util.List;
import java.util.Locale;
import java.util.TimeZone;

/**
 * The date and time patterns of Create photo's spinners and the reading of what they hold, for the GPU Photo dialog
 * (BL-080): pure functions with no Swing, so that a machine's locale and a zone can be tested headless. The rules are
 * those of {@code vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/swing/PhotoPanel.java} ("PhotoPanel:LINE").
 */
final class PhotoDateTime {
  /**
   * Where English is read with a 12-hour clock: Create photo's list, sorted for a binary search
   * (PhotoPanel:312-330).
   */
  static final List<String> TWELVE_HOUR_COUNTRIES = Collections.unmodifiableList(Arrays.asList("AU", "BD", "CA", "CO",
      "EG", "HN", "JO", "MX", "MY", "NI", "NZ", "PH", "PK", "SA", "SV", "US", "VE"));

  private PhotoDateTime() {
  }

  /** Create photo's date pattern: the {@code locale}'s short date with a four-digit year (PhotoPanel:300-303). */
  static String datePattern(Locale locale) {
    String pattern = ((SimpleDateFormat) DateFormat.getDateInstance(DateFormat.SHORT, locale)).toPattern();
    return pattern.indexOf("yyyy") == -1 ? pattern.replace("yy", "yyyy") : pattern;
  }

  /**
   * Create photo's time pattern: the {@code locale}'s short time, except that English takes the United States' 12-hour
   * clock in {@link #TWELVE_HOUR_COUNTRIES} and the United Kingdom's 24-hour clock elsewhere (PhotoPanel:331-341).
   */
  static String timePattern(Locale locale) {
    DateFormat format = !"en".equals(locale.getLanguage()) ? DateFormat.getTimeInstance(DateFormat.SHORT, locale)
        : DateFormat.getTimeInstance(DateFormat.SHORT,
            Collections.binarySearch(TWELVE_HOUR_COUNTRIES, locale.getCountry()) >= 0 ? Locale.US : Locale.UK);
    return ((SimpleDateFormat) format).toPattern();
  }

  /** Whether a time pattern shows the seconds. */
  static boolean showsSeconds(String timePattern) {
    return timePattern.indexOf('s') >= 0;
  }

  /**
   * The date and time the spinners hold, in {@code zone} as Create photo reads them (PhotoPanel:357-367): {year,
   * month 1-12, day} of {@code date}, {hour, minute, second} of {@code time}.
   */
  static int[] fields(Date date, Date time, TimeZone zone) {
    Calendar day = new GregorianCalendar(zone);
    day.setTime(date);
    Calendar clock = new GregorianCalendar(zone);
    clock.setTime(time);
    return new int[] {day.get(Calendar.YEAR), day.get(Calendar.MONTH) + 1, day.get(Calendar.DAY_OF_MONTH),
        clock.get(Calendar.HOUR_OF_DAY), clock.get(Calendar.MINUTE), clock.get(Calendar.SECOND)};
  }

  /**
   * Whether two {@link #fields} values agree on every field the spinners show: the first five, and the seconds when
   * {@code secondsShown}. A field the user cannot see does not make an edit.
   */
  static boolean sameShownFields(int[] one, int[] other, boolean secondsShown) {
    int shown = secondsShown ? 6 : 5;
    return Arrays.equals(Arrays.copyOf(one, shown), Arrays.copyOf(other, shown));
  }
}
