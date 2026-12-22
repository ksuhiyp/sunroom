// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;
import java.util.stream.Stream;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

/**
 * The plugin's own log, {@code plugin.log}: where a failure's stack trace goes instead of SH3D's console, which a user
 * never sees. It never throws, and it keeps a bounded size.
 */
class PluginLogTest {
  @TempDir
  Path folder;

  @Test
  void aFailureIsAppendedWithItsContextAndTrace() throws IOException {
    Path file = folder.resolve("logs").resolve(PluginLog.FILE_NAME);
    PluginLog log = new PluginLog(file);

    log.failure("GPU Photo could not open", new IllegalStateException("the hello pipe broke"));
    log.failure("The second one", new IOException("disk full"));

    String text = read(file);
    assertTrue(text.matches("(?s)\\d{4}-\\d\\d-\\d\\d \\d\\d:\\d\\d:\\d\\d GPU Photo could not open\\R.*"), text);
    assertTrue(text.contains("java.lang.IllegalStateException: the hello pipe broke"), text);
    assertTrue(text.contains("at sh3dgpu.sidecar.PluginLogTest.aFailureIsAppendedWithItsContextAndTrace"),
        "the stack trace: " + text);
    int first = text.indexOf("GPU Photo could not open");
    int second = text.indexOf("The second one");
    assertTrue(first >= 0 && second > first, "appended in order: " + text);
    assertTrue(text.contains("java.io.IOException: disk full"), text);
  }

  @Test
  void aLineIsAppendedWithItsTime() throws IOException {
    Path file = folder.resolve(PluginLog.FILE_NAME);
    PluginLog log = new PluginLog(file);

    log.line("GPU Photo could not keep the quality in x");
    log.line("second");

    String[] lines = read(file).split("\\R");
    assertEquals(2, lines.length);
    assertTrue(lines[0].matches("\\d{4}-\\d\\d-\\d\\d \\d\\d:\\d\\d:\\d\\d GPU Photo could not keep the quality in x"),
        lines[0]);
    assertTrue(lines[1].endsWith(" second"), lines[1]);
  }

  @Test
  void aFailureWithNoMessageNamesItsClass() throws IOException {
    Path file = folder.resolve(PluginLog.FILE_NAME);

    new PluginLog(file).failure("context", new IllegalArgumentException());

    assertTrue(read(file).contains("java.lang.IllegalArgumentException"), read(file));
  }

  @Test
  void overTheLimitTheOldLogMovesAside() throws IOException {
    Path file = folder.resolve(PluginLog.FILE_NAME);
    Path old = folder.resolve("plugin.log.old");
    PluginLog log = new PluginLog(file, 100);

    log.failure("first", new IOException("one"));   // a trace is well over 100 bytes
    assertFalse(Files.exists(old), "nothing is over the limit before the first write");
    log.failure("second", new IOException("two"));

    assertTrue(Files.isRegularFile(old), "the first log moved to plugin.log.old");
    assertTrue(read(old).contains("first"), read(old));
    assertTrue(read(file).contains("second") && !read(file).contains("first"), "a new plugin.log: " + read(file));

    log.failure("third", new IOException("three"));

    assertTrue(read(old).contains("second") && !read(old).contains("first"), "the old one is replaced: " + read(old));
    assertTrue(read(file).contains("third"), read(file));
  }

  @Test
  void anUnwritablePlaceIsNotAnError() throws IOException {
    Path directory = Files.createDirectory(folder.resolve(PluginLog.FILE_NAME));   // a folder where the file goes
    PluginLog log = new PluginLog(directory);

    assertDoesNotThrow(() -> log.failure("context", new IOException("x")));
    assertDoesNotThrow(() -> log.line("a line"));
    assertDoesNotThrow(() -> log.failure(null, null));
    assertDoesNotThrow(() -> log.line(null));
  }

  @Test
  void aFolderThatCannotBeMadeIsNotAnError() throws IOException {
    Path inTheWay = Files.createFile(folder.resolve("not-a-folder"));
    PluginLog log = new PluginLog(inTheWay.resolve(PluginLog.FILE_NAME));

    assertDoesNotThrow(() -> log.failure("context", new IOException("x")));
  }

  /** The log is called from catch blocks that must still reach the user: a failure's text cannot throw (m32). */
  @Test
  void aFailureWhoseTextCannotBeBuiltIsLoggedWithoutItsTraceAndNeverThrows() throws IOException {
    Path file = folder.resolve(PluginLog.FILE_NAME);
    PluginLog log = new PluginLog(file);
    assertDoesNotThrow(() -> log.failure("the context", new HostileMessage()));
    assertDoesNotThrow(() -> log.failure("an error while formatting", new Error() {
      private static final long serialVersionUID = 1L;

      @Override
      public String toString() {
        throw new OutOfMemoryError("toString throws");
      }
    }));
    log.line("after");

    String text = read(file);
    assertTrue(text.contains("the context"), "the context is kept: " + text);
    assertTrue(text.contains("an error while formatting"), text);
    assertTrue(text.contains("trace could not be written"), "and says why there is no trace: " + text);
    assertTrue(text.trim().endsWith("after"), "the log goes on: " + text);
  }

  @Test
  void describingAFailureWhoseMessageThrowsNamesItsClass() {
    assertEquals("HostileMessage", PluginLog.describe(new HostileMessage()));
  }

  /** The move to plugin.log.old fails (a program holds the old file): the entry is still written, and later ones. */
  @Test
  void aFailedRotationKeepsAppendingToTheCurrentLog() throws IOException {
    Path file = folder.resolve(PluginLog.FILE_NAME);
    Path old = Files.createDirectory(folder.resolve("plugin.log.old"));   // a folder with a file in it: no move onto it
    Files.write(old.resolve("held"), new byte[] {1});
    PluginLog log = new PluginLog(file, 100);

    log.failure("first", new IOException("one"));   // over the limit from now on
    log.failure("second", new IOException("two"));
    log.line("third");

    String text = read(file);
    assertTrue(text.contains("first") && text.contains("second") && text.trim().endsWith("third"),
        "every entry is in the current log: " + text);
    assertTrue(Files.isDirectory(old), "the old log place was not touched");
  }

  @Test
  void theLogIsInTheSettingsFolderWhenThePropertyNamesOneElseInTheLogsFolder() {
    Map<String, String> windows = new HashMap<String, String>();
    windows.put("LOCALAPPDATA", "C:\\Users\\a\\AppData\\Local");
    String home = "/home/a";

    assertEquals(Paths.get("/tmp/stage/settings").toAbsolutePath().resolve("plugin.log"),
        PluginLog.fileFor(windows, home, "/tmp/stage/settings"));
    assertEquals(Paths.get("C:\\Users\\a\\AppData\\Local", "Sunroom", "logs", "plugin.log"),
        PluginLog.fileFor(windows, home, null));
    assertEquals(Paths.get("C:\\Users\\a\\AppData\\Local", "Sunroom", "logs", "plugin.log"),
        PluginLog.fileFor(windows, home, ""), "an empty property is no property");
    assertEquals(Paths.get("/home/a", ".local", "share", "Sunroom", "logs", "plugin.log"),
        PluginLog.fileFor(Collections.<String, String>emptyMap(), home, null));
  }

  @Test
  void theSessionLogFollowsThePropertyWhenItIsCalledNotWhenTheClassLoads() throws IOException {
    String before = System.getProperty(SunroomFolders.SETTINGS_PROPERTY);
    try {
      System.setProperty(SunroomFolders.SETTINGS_PROPERTY, folder.resolve("settings-a").toString());
      PluginLog.session().line("one");
      System.setProperty(SunroomFolders.SETTINGS_PROPERTY, folder.resolve("settings-b").toString());
      PluginLog.session().line("two");
    } finally {
      restore(before);
    }

    assertTrue(read(folder.resolve("settings-a").resolve(PluginLog.FILE_NAME)).trim().endsWith(" one"));
    assertTrue(read(folder.resolve("settings-b").resolve(PluginLog.FILE_NAME)).trim().endsWith(" two"));
  }

  @Test
  void aFailureIsDescribedByItsMessageOrItsClass() {
    assertEquals("There is not enough space on the disk",
        PluginLog.describe(new IOException("There is not enough space on the disk")));
    assertEquals("IllegalStateException", PluginLog.describe(new IllegalStateException()));
    assertEquals("IllegalStateException", PluginLog.describe(new IllegalStateException("  ")));
  }

  /**
   * No main source prints a trace to the console, which a user never sees (m36): {@link PluginLog#trace} is the one
   * place that formats a stack trace, into a string for a log file. The client's own log reuses it.
   */
  @Test
  void noMainSourceCallsPrintStackTraceButPluginLog() throws IOException {
    Path sources = Paths.get("src", "main", "java");
    assertTrue(Files.isDirectory(sources), "runs in plugin/, next to src/main/java: " + sources.toAbsolutePath());
    List<String> found = new ArrayList<String>();
    try (Stream<Path> files = Files.walk(sources)) {
      for (Path source : files.filter(f -> f.toString().endsWith(".java")).collect(Collectors.toList())) {
        if (source.getFileName().toString().equals("PluginLog.java")) {
          continue;
        }
        for (String line : Files.readAllLines(source, StandardCharsets.UTF_8)) {
          String code = line.trim();
          if (!code.startsWith("*") && !code.startsWith("//") && !code.startsWith("/*")
              && code.contains("printStackTrace")) {
            found.add(sources.relativize(source) + ": " + code);
          }
        }
      }
    }
    assertEquals(Collections.emptyList(), found, "use PluginLog.session().failure(...), or PluginLog.trace");
  }

  /** A failure whose message cannot be read: a bug in a library's exception, or a closed resource, can look so. */
  private static final class HostileMessage extends IllegalArgumentException {
    private static final long serialVersionUID = 1L;

    @Override
    public String getMessage() {
      throw new IllegalStateException("getMessage throws");
    }
  }

  private static void restore(String before) {
    if (before == null) {
      System.clearProperty(SunroomFolders.SETTINGS_PROPERTY);
    } else {
      System.setProperty(SunroomFolders.SETTINGS_PROPERTY, before);
    }
  }

  private static String read(Path file) throws IOException {
    return new String(Files.readAllBytes(file), StandardCharsets.UTF_8);
  }
}
