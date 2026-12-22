// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.file.Files;
import java.nio.file.NoSuchFileException;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Properties;
import sh3dgpu.exporter.ExportOptions;
import sh3dgpu.sidecar.PluginLog;

/**
 * The quality GPU Photo… opened on last time, kept in a small properties file ({@value #FILE_NAME} in Sunroom's
 * folder) with three keys: {@code quality} (one of {@link ExportOptions#PRESETS} or {@link ExportOptions#CUSTOM}),
 * {@code customMinutes} (the time budget of Custom, {@value ExportOptions#MIN_CUSTOM_MINUTES} to
 * {@value ExportOptions#MAX_CUSTOM_MINUTES}) and {@code format} (the image format of GPU photos at points of view,
 * {@code png} or {@code jpg}; design P3-2 section 5.2). The two windows share the quality and the minutes. A new user
 * gets {@value #DEFAULT_PRESET}, {@value #DEFAULT_MINUTES} minutes and {@value #DEFAULT_FORMAT}; a missing,
 * unreadable or wrong file gives the defaults too, key by key (a wrong value of one key never resets a good value of
 * another). A file that is there and cannot be read, or holds a wrong value, is logged in {@link PluginLog} (a missing
 * one, a first run, is not), and so is a file that cannot be written; never an error: the choice then holds while the
 * window stays open. The file is read when this is made; {@link #remember} writes the quality and the minutes and
 * {@link #rememberFormat} the format, each over what the file holds at that moment, so a window that opened earlier
 * never puts back a value another window kept since. Latin-1 as {@link Properties} are. Never the home: GPU Photo
 * writes these nowhere else.
 *
 * <p>Event thread only, as the dialog that uses it.
 */
public final class QualityMemory {
  /** The file's name in Sunroom's folder. */
  public static final String FILE_NAME = "gpu-photo.properties";
  public static final String DEFAULT_PRESET = "standard";
  public static final int DEFAULT_MINUTES = 20;
  /** The batch window's image format for a new user: PNG. */
  public static final String DEFAULT_FORMAT = "png";
  private static final String QUALITY_KEY = "quality";
  private static final String MINUTES_KEY = "customMinutes";
  private static final String FORMAT_KEY = "format";

  /** The file, or null for {@link #inMemory()}. */
  private final Path file;
  /** Where a file that cannot be written is said; null for {@link #inMemory()}. */
  private final PluginLog log;
  private String preset = DEFAULT_PRESET;
  private int minutes = DEFAULT_MINUTES;
  private String format = DEFAULT_FORMAT;

  /**
   * Reads {@code file} now; no file, or one that cannot be read or is wrong, gives the defaults (a file that is there
   * and cannot be used is said in the log).
   */
  public QualityMemory(Path file) {
    this(file, PluginLog.session());
  }

  /** As {@link #QualityMemory(Path)}, with the log its problems go to given: the test's own. */
  QualityMemory(Path file, PluginLog log) {
    this.file = file;
    this.log = log;
    Properties stored = new Properties();
    try (InputStream in = Files.newInputStream(file)) {
      stored.load(in);
    } catch (NoSuchFileException firstRun) {   // none yet: the defaults, and nothing to say
      return;
    } catch (IOException | IllegalArgumentException unreadable) {   // a folder, a locked file, not a properties file
      log.line("GPU Photo could not read the quality in " + file + " (" + PluginLog.describe(unreadable)
          + "); it opens on " + DEFAULT_PRESET + " and " + DEFAULT_MINUTES + " minutes, and " + DEFAULT_FORMAT);
      return;
    }
    List<String> wrong = new ArrayList<String>();
    String quality = stored.getProperty(QUALITY_KEY);
    if (quality != null) {
      preset = validPreset(quality, preset);
      if (!isPreset(quality)) {
        wrong.add(QUALITY_KEY + "=" + oneLine(quality));
      }
    }
    String budget = stored.getProperty(MINUTES_KEY);
    if (budget != null) {
      minutes = validMinutes(budget, minutes);
      if (validMinutes(budget, 0) == 0) {
        wrong.add(MINUTES_KEY + "=" + oneLine(budget));
      }
    }
    String kept = stored.getProperty(FORMAT_KEY);
    if (kept != null) {
      format = validFormat(kept, format);
      if (!isFormat(kept)) {
        wrong.add(FORMAT_KEY + "=" + oneLine(kept));
      }
    }
    if (!wrong.isEmpty()) {
      log.line("GPU Photo ignored a wrong value in " + file + ": " + String.join(", ", wrong)
          + " (the other value stands, and the wrong one is replaced by its default)");
    }
  }

  private QualityMemory() {
    this.file = null;
    this.log = null;
  }

  /** A memory that never touches the disk: the defaults, then what {@link #remember} is told. */
  public static QualityMemory inMemory() {
    return new QualityMemory();
  }

  /** One of {@link ExportOptions#PRESETS} or {@link ExportOptions#CUSTOM}. */
  public String preset() {
    return preset;
  }

  /** Custom's time budget, {@value ExportOptions#MIN_CUSTOM_MINUTES} to {@value ExportOptions#MAX_CUSTOM_MINUTES}. */
  public int minutes() {
    return minutes;
  }

  /** The batch window's image format: {@code png} or {@code jpg}. */
  public String format() {
    return format;
  }

  /**
   * Keeps this choice and writes it to the file (its folders are made), leaving the format the file holds; a failure
   * is logged and the choice still holds for this session. A value that is not a quality or a number of minutes in
   * range is left as it was. Never throws.
   */
  public void remember(String chosenPreset, int chosenMinutes) {
    preset = validPreset(chosenPreset, preset);
    minutes = validMinutes(String.valueOf(chosenMinutes), minutes);
    Map<String, String> kept = new LinkedHashMap<String, String>();
    kept.put(QUALITY_KEY, preset);
    kept.put(MINUTES_KEY, String.valueOf(minutes));
    write(kept);
  }

  /**
   * Keeps the batch window's image format and writes it to the file, leaving the quality and the minutes the file
   * holds, as {@link #remember} does. Anything but {@code png} or {@code jpg} (null included) leaves the format as it
   * was. Never throws.
   */
  public void rememberFormat(String chosenFormat) {
    format = validFormat(chosenFormat, format);
    write(Collections.singletonMap(FORMAT_KEY, format));
  }

  /**
   * Writes {@code kept} into the file over what it holds now (a file that is missing or cannot be read is written
   * anew); a failure is logged.
   */
  private void write(Map<String, String> kept) {
    if (file == null) {
      return;
    }
    Properties stored = new Properties();
    try (InputStream in = Files.newInputStream(file)) {
      stored.load(in);
    } catch (IOException | IllegalArgumentException noneOrUnreadable) {
      stored.clear();   // the first write, or a file that cannot be read: what this window keeps replaces it
    }
    for (Map.Entry<String, String> value : kept.entrySet()) {
      stored.setProperty(value.getKey(), value.getValue());
    }
    try {
      Path folder = file.toAbsolutePath().getParent();
      if (folder != null) {
        Files.createDirectories(folder);
      }
      try (OutputStream out = Files.newOutputStream(file)) {
        stored.store(out, "GPU Photo: the quality its windows open on, and the format of photos at points of view");
      }
    } catch (IOException | RuntimeException failure) {
      log.line("GPU Photo could not keep the quality in " + file + ": " + failure);
    }
  }

  private static boolean isPreset(String value) {
    String trimmed = value != null ? value.trim() : "";
    return ExportOptions.PRESETS.contains(trimmed) || ExportOptions.CUSTOM.equals(trimmed);
  }

  private static String validPreset(String value, String otherwise) {
    return isPreset(value) ? value.trim() : otherwise;
  }

  private static boolean isFormat(String value) {
    return value != null && BatchSettings.FORMATS.contains(value.trim());
  }

  private static String validFormat(String value, String otherwise) {
    return isFormat(value) ? value.trim() : otherwise;
  }

  /** A value from a file, on one line, for the log. */
  private static String oneLine(String value) {
    return value.trim().replaceAll("\\s+", " ");
  }

  private static int validMinutes(String value, int otherwise) {
    try {
      int parsed = Integer.parseInt(value != null ? value.trim() : "");
      return parsed >= ExportOptions.MIN_CUSTOM_MINUTES && parsed <= ExportOptions.MAX_CUSTOM_MINUTES ? parsed
          : otherwise;
    } catch (NumberFormatException notANumber) {
      return otherwise;
    }
  }
}
