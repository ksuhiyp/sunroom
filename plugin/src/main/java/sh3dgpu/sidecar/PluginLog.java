// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import java.io.IOException;
import java.io.PrintWriter;
import java.io.StringWriter;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.Locale;
import java.util.Map;

/**
 * The plugin's own log, {@value #FILE_NAME}: where a failure's stack trace goes, instead of SH3D's console that a user
 * never sees and a support request cannot ask for. One line per event, {@code yyyy-MM-dd HH:mm:ss} and the text; a
 * failure adds its stack trace. The renderer client keeps its own log ({@code renderer-stderr.log}, with the
 * renderer's stderr); this one is for the plugin's Java.
 *
 * <p>Neither {@link #failure} nor {@link #line} ever throws (an {@link Error} such as running out of memory included,
 * while the entry is being built too): a log that cannot be written is not worth failing for, and these are called
 * from error paths that must go on to tell the user. A log over {@link #MAX_BYTES} moves to {@code plugin.log.old},
 * which it replaces, before the next write, so the two files together stay near twice the limit; when that move fails
 * (a program holds the old file) the entry is appended to the current log all the same, and the move is tried again at
 * the next. Lines are written in the order the calls come, whichever thread they come from.
 */
public final class PluginLog {
  /** The log's name; its folder is {@link #fileFor}'s. */
  public static final String FILE_NAME = "plugin.log";
  /** The size over which the log moves aside. */
  public static final long MAX_BYTES = 5L * 1024 * 1024;
  private static final String OLD_SUFFIX = ".old";
  private static final DateTimeFormatter TIME = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss", Locale.ROOT);
  /** One lock for every instance: {@link #session()} makes a new one for each call, and they share one file. */
  private static final Object WRITE_LOCK = new Object();

  private final Path file;
  private final long maxBytes;

  /** A log in {@code file} (its folders are made on the first write), moved aside over {@link #MAX_BYTES}. */
  public PluginLog(Path file) {
    this(file, MAX_BYTES);
  }

  PluginLog(Path file, long maxBytes) {
    this.file = file;
    this.maxBytes = maxBytes;
  }

  /**
   * The log of this session: {@link #fileFor} as the system and the property are now, resolved at each call (a test
   * sets the property after this class is loaded).
   */
  public static PluginLog session() {
    return new PluginLog(fileFor(System.getenv(), System.getProperty("user.home"),
        System.getProperty(SunroomFolders.SETTINGS_PROPERTY)));
  }

  /**
   * Where the log is: in the folder named by the system property {@value SunroomFolders#SETTINGS_PROPERTY} when it is
   * set and not empty (the Windows tests and the unit tests set it, so a test never writes the user's own log), else
   * in Sunroom's {@code logs} folder, with the renderer's.
   *
   * @param settingsProperty the property's value, or null
   */
  static Path fileFor(Map<String, String> environment, String userHome, String settingsProperty) {
    Path folder = settingsProperty != null && !settingsProperty.isEmpty()
        ? SunroomFolders.settingsRoot(environment, userHome, settingsProperty)
        : SunroomFolders.logsRoot(environment, userHome);
    return folder.resolve(FILE_NAME);
  }

  /**
   * A failure's message for the user, without a stack trace: its message, or its class's simple name when it has
   * none or cannot be read. What the dialogs show after {@code Details:}; the whole trace goes to {@link #failure}.
   */
  public static String describe(Throwable failure) {
    String text;
    try {
      text = failure.getMessage();
    } catch (Throwable unreadable) {   // an exception whose own message cannot be read is still a failure to tell
      text = null;
    }
    return text != null && !text.trim().isEmpty() ? text : failure.getClass().getSimpleName();
  }

  /**
   * Appends the time, {@code context} (what the plugin was doing, in English) and {@code failure}'s stack trace; when
   * the trace cannot be built (a failure whose message or {@code toString} throws, or no memory to format it) the
   * context goes in with a line saying so. Never throws.
   */
  public void failure(String context, Throwable failure) {
    try {
      StringBuilder text = new StringBuilder(String.valueOf(context));
      if (failure != null) {
        text.append(System.lineSeparator()).append(trace(failure));
      }
      line(text.toString());
    } catch (Throwable unloggable) {
      // out of memory while joining the text: the log is the last resort, and a caller must go on
    }
  }

  /** {@code failure}'s stack trace as text, no trailing line break; never throws. The one place that formats one. */
  static String trace(Throwable failure) {
    try {
      StringWriter trace = new StringWriter();
      failure.printStackTrace(new PrintWriter(trace));
      return trace.toString().trim();
    } catch (Throwable unbuildable) {
      return failure.getClass().getName() + " (its trace could not be written)";
    }
  }

  /** Appends the time and {@code text}, one line (a text of several lines is kept as it is). Never throws. */
  public void line(String text) {
    try {
      String entry = LocalDateTime.now().format(TIME) + " " + text + System.lineSeparator();
      synchronized (WRITE_LOCK) {
        append(entry);
      }
    } catch (Throwable unloggable) {
      // no memory to build the entry: the log is the last resort
    }
  }

  private void append(String entry) {
    try {
      Path folder = file.toAbsolutePath().getParent();
      if (folder != null) {
        Files.createDirectories(folder);
      }
      rotate();
      Files.write(file, entry.getBytes(StandardCharsets.UTF_8), StandardOpenOption.CREATE, StandardOpenOption.APPEND);
    } catch (IOException | RuntimeException unwritable) {
      // no place to say so: the log is the last resort
    }
  }

  /** Moves a log over the limit aside; a move that fails leaves it, to be appended to and moved at the next write. */
  private void rotate() {
    try {
      if (Files.isRegularFile(file) && Files.size(file) > maxBytes) {
        Files.move(file, file.resolveSibling(file.getFileName() + OLD_SUFFIX), StandardCopyOption.REPLACE_EXISTING);
      }
    } catch (IOException | RuntimeException unmovable) {
      // keep appending to the current file: losing a failure's entry is worse than a log a little over its limit
    }
  }
}
