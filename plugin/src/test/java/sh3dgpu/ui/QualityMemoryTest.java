// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import sh3dgpu.sidecar.PluginLog;

/**
 * GPU Photo's quality choice, kept in {@code gpu-photo.properties} so the dialog opens on the last one (BL-031,
 * AC-21-1): Standard and 20 minutes for a new user, and the defaults again for a file that is missing or wrong.
 */
@Tag("AC-21-1")
class QualityMemoryTest {
  @TempDir
  Path folder;

  @Test
  void withNoFileItIsStandardAnd20Minutes() {
    QualityMemory memory = new QualityMemory(folder.resolve(QualityMemory.FILE_NAME));

    assertEquals("standard", memory.preset());
    assertEquals(20, memory.minutes());
    assertEquals(QualityMemory.DEFAULT_PRESET, memory.preset());
    assertEquals(QualityMemory.DEFAULT_MINUTES, memory.minutes());
  }

  @Test
  void rememberWritesAndANewInstanceReadsIt() {
    Path file = folder.resolve("settings").resolve(QualityMemory.FILE_NAME);
    QualityMemory memory = new QualityMemory(file);

    memory.remember("custom", 45);

    assertEquals("custom", memory.preset(), "the instance itself changes");
    assertEquals(45, memory.minutes());
    assertTrue(Files.isRegularFile(file), "the missing folder was made");
    QualityMemory next = new QualityMemory(file);
    assertEquals("custom", next.preset());
    assertEquals(45, next.minutes());
  }

  @Test
  void aPresetAndTheMinutesAreKeptApart() {
    Path file = folder.resolve(QualityMemory.FILE_NAME);

    new QualityMemory(file).remember("high", 7);

    QualityMemory next = new QualityMemory(file);
    assertEquals("high", next.preset());
    assertEquals(7, next.minutes(), "the minutes are kept while another quality is chosen");
  }

  @Test
  void aCorruptFileGivesTheDefaults() throws IOException {
    assertValues("quality=ultra", "standard", 20);
    assertValues("quality=", "standard", 20);
    assertValues("customMinutes=abc", "standard", 20);
    assertValues("customMinutes=0", "standard", 20);
    assertValues("customMinutes=999", "standard", 20);
    assertValues("customMinutes=-3", "standard", 20);
    assertValues("", "standard", 20);
    assertValues("quality=high\ncustomMinutes=abc", "high", 20);
    assertValues("quality=ultra\ncustomMinutes=30", "standard", 30);
    assertValues("quality=custom\ncustomMinutes=120", "custom", 120);
    assertValues("quality=draft\ncustomMinutes=1", "draft", 1);
  }

  @Test
  void aFileThatIsNotTextGivesTheDefaults() throws IOException {
    Path file = folder.resolve(QualityMemory.FILE_NAME);
    Files.write(file, new byte[] {(byte) 0xff, (byte) 0xfe, 0, 0x5c, 0x75, 0x00, 0x01});

    QualityMemory memory = new QualityMemory(file, new PluginLog(folder.resolve("logs").resolve(PluginLog.FILE_NAME)));

    assertEquals("standard", memory.preset());
    assertEquals(20, memory.minutes());
  }

  /** Spec 5.2: a file that exists and cannot be used gives the defaults with a line in the log; no file is no word. */
  @Test
  void aFileThatExistsAndCannotBeReadOrHoldsAWrongValueIsLoggedAndAMissingOneIsNot() throws IOException {
    Path missing = folder.resolve("first-run").resolve(QualityMemory.FILE_NAME);
    Path log = folder.resolve("logs").resolve(PluginLog.FILE_NAME);
    new QualityMemory(missing, new PluginLog(log));
    assertFalse(Files.exists(log), "a first run, with no file, says nothing");

    Path text = folder.resolve("good.properties");
    Files.write(text, "quality=high\ncustomMinutes=30".getBytes(StandardCharsets.ISO_8859_1));
    new QualityMemory(text, new PluginLog(log));
    Files.write(text, "".getBytes(StandardCharsets.ISO_8859_1));
    new QualityMemory(text, new PluginLog(log));
    assertFalse(Files.exists(log), "a good file, or one with no key, says nothing");

    Path notText = folder.resolve("bad-escape.properties");
    Files.write(notText, new byte[] {(byte) 0xff, (byte) 0xfe, 0, 0x5c, 0x75, 0x00, 0x01});
    new QualityMemory(notText, new PluginLog(log));
    String unreadable = read(log);
    assertTrue(unreadable.contains("GPU Photo could not read the quality in " + notText), unreadable);
    assertTrue(unreadable.contains("standard and 20 minutes"), "names the defaults: " + unreadable);

    Path wrong = folder.resolve("wrong.properties");
    Files.write(wrong, "quality=ultra\ncustomMinutes=999".getBytes(StandardCharsets.ISO_8859_1));
    new QualityMemory(wrong, new PluginLog(log));
    String logged = read(log);
    assertTrue(logged.contains("GPU Photo ignored a wrong value in " + wrong), logged);
    assertTrue(logged.contains("quality=ultra") && logged.contains("customMinutes=999"), logged);
  }

  @Test
  void aFileThatCannotBeWrittenIsNotAnError() throws IOException {
    Path directory = Files.createDirectory(folder.resolve(QualityMemory.FILE_NAME));   // a folder where the file goes
    Path logFile = folder.resolve("logs").resolve(PluginLog.FILE_NAME);
    QualityMemory memory = new QualityMemory(directory, new PluginLog(logFile));

    assertDoesNotThrow(() -> memory.remember("custom", 45));
    assertEquals("custom", memory.preset(), "the choice still holds for this session");
    assertEquals(45, memory.minutes());
    assertTrue(read(logFile).contains("GPU Photo could not keep the quality in " + directory), read(logFile));
  }

  /** The batch window's image format (design P3-2 section 5.2): kept with the quality, in the same file. */
  @Test
  void theFormatIsRememberedAcrossInstances() {
    Path file = folder.resolve("settings").resolve(QualityMemory.FILE_NAME);
    QualityMemory memory = new QualityMemory(file);

    memory.rememberFormat("jpg");

    assertEquals("jpg", memory.format(), "the instance itself changes");
    assertEquals("jpg", new QualityMemory(file).format());
    memory.remember("high", 7);
    QualityMemory next = new QualityMemory(file);
    assertEquals("jpg", next.format(), "keeping the quality keeps the format");
    assertEquals("high", next.preset());
    assertEquals(7, next.minutes());
    next.rememberFormat("png");
    QualityMemory last = new QualityMemory(file);
    assertEquals("png", last.format());
    assertEquals("high", last.preset(), "keeping the format keeps the quality");
    assertEquals(7, last.minutes());
  }

  /**
   * GPU Photo and the batch window each read the file when they open: a quality kept by one must not put back the
   * format the other has kept since, nor a format the quality.
   */
  @Test
  void eachWindowWritesOnlyWhatItKeeps() {
    Path file = folder.resolve(QualityMemory.FILE_NAME);
    QualityMemory gpuPhoto = new QualityMemory(file);
    QualityMemory batch = new QualityMemory(file);

    batch.rememberFormat("jpg");
    gpuPhoto.remember("draft", 5);
    batch.rememberFormat("jpg");

    QualityMemory next = new QualityMemory(file);
    assertEquals("jpg", next.format(), "GPU Photo's quality kept the batch's format");
    assertEquals("draft", next.preset(), "the batch's format kept GPU Photo's quality");
    assertEquals(5, next.minutes());
  }

  @Test
  void aBadFormatLeavesTheOldOne() throws IOException {
    Path file = folder.resolve(QualityMemory.FILE_NAME);
    QualityMemory memory = new QualityMemory(file);
    memory.rememberFormat("jpg");

    assertDoesNotThrow(() -> memory.rememberFormat("gif"));
    assertDoesNotThrow(() -> memory.rememberFormat(null));

    assertEquals("jpg", memory.format());
    assertEquals("jpg", new QualityMemory(file).format());
    Files.write(file, "quality=high\nformat=gif".getBytes(StandardCharsets.ISO_8859_1));
    Path log = folder.resolve("logs").resolve(PluginLog.FILE_NAME);
    QualityMemory read = new QualityMemory(file, new PluginLog(log));
    assertEquals("png", read.format(), "a wrong format in the file gives the default");
    assertEquals("high", read.preset(), "and leaves the quality alone");
    assertTrue(read(log).contains("format=gif"), "the wrong value is logged: " + read(log));
  }

  @Test
  void aFileWithoutTheFormatGivesPng() throws IOException {
    Path file = folder.resolve(QualityMemory.FILE_NAME);
    Files.write(file, "quality=custom\ncustomMinutes=45".getBytes(StandardCharsets.ISO_8859_1));

    QualityMemory memory = new QualityMemory(file);

    assertEquals("png", memory.format());
    assertEquals(QualityMemory.DEFAULT_FORMAT, memory.format());
    assertEquals("custom", memory.preset());
    assertEquals(45, memory.minutes());
    assertEquals("png", QualityMemory.inMemory().format(), "a new user's format is PNG");
  }

  @Test
  void anInMemoryMemoryKeepsTheChoiceWithoutAFile() {
    QualityMemory memory = QualityMemory.inMemory();

    assertEquals("standard", memory.preset());
    assertEquals(20, memory.minutes());
    memory.remember("custom", 5);
    assertEquals("custom", memory.preset());
    assertEquals(5, memory.minutes());
  }

  private static String read(Path file) throws IOException {
    return new String(Files.readAllBytes(file), StandardCharsets.UTF_8);
  }

  private void assertValues(String content, String preset, int minutes) throws IOException {
    Path file = folder.resolve(QualityMemory.FILE_NAME);
    Files.write(file, content.getBytes(StandardCharsets.ISO_8859_1));

    QualityMemory memory = new QualityMemory(file, new PluginLog(folder.resolve("logs").resolve(PluginLog.FILE_NAME)));

    assertEquals(preset, memory.preset(), content);
    assertEquals(minutes, memory.minutes(), content);
  }
}
