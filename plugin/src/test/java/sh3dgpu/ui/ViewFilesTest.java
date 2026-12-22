// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.stream.Stream;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

/** The file names of a batch's images: SH3D's pattern, made safe for Windows (design §5.3). */
class ViewFilesTest {
  private static String repeat(String text, int times) {
    StringBuilder repeated = new StringBuilder();
    for (int i = 0; i < times; i++) {
      repeated.append(text);
    }
    return repeated.toString();
  }

  @Test
  void aWritableFolderPassesTheProbeAndKeepsNoFile(@TempDir Path folder) throws IOException {
    assertTrue(ViewFiles.canWrite(folder));
    try (Stream<Path> files = Files.list(folder)) {
      assertEquals(0, files.count());
    }
  }

  @Test
  void aMissingFolderOrAFileFailsTheProbe(@TempDir Path folder) throws IOException {
    assertFalse(ViewFiles.canWrite(folder.resolve("gone")));
    assertFalse(ViewFiles.canWrite(Files.createFile(folder.resolve("a-file"))));
  }

  @Test
  void namesFollowSh3dsPattern() {
    assertEquals(Arrays.asList("Villa - Kitchen.png"),
        ViewFiles.names("Villa", Arrays.asList("Kitchen"), "png"));
  }

  @Test
  void aHomeNeverSavedGivesTheViewNameAlone() {
    assertEquals(Arrays.asList("Kitchen.jpg"), ViewFiles.names(null, Arrays.asList("Kitchen"), "jpg"));
  }

  @Test
  void aNullViewNameIsAnEmptyOne() {
    assertEquals(Arrays.asList("Villa - .png"), ViewFiles.names("Villa", Arrays.asList((String) null), "png"));
    assertEquals(Arrays.asList(".png", " (2).png"), ViewFiles.names(null, Arrays.asList(null, ""), "png"));
  }

  @Test
  void eachForbiddenCharacterBecomesADash() {
    assertEquals(Arrays.asList("Villa - a-b-c-d-e-f-g-h-i-j-k-l.png"),
        ViewFiles.names("Villa", Arrays.asList("a/b\\c:d;e*f?g\"h<i>j|k\u0001l"), "png"));
    assertEquals(Arrays.asList("a-b-c.png"), ViewFiles.names(null, Arrays.asList("a\u007fb\u001fc"), "png"));
  }

  @Test
  void aReservedDeviceNameGetsADash() {
    assertEquals(Arrays.asList("con-.png", "Kitchen.png"),
        ViewFiles.names(null, Arrays.asList("con", "Kitchen"), "png"));
    assertEquals(Arrays.asList("Nul-.png", "COM1-.png", "lpt9-.png", "COM0.png"),
        ViewFiles.names(null, Arrays.asList("Nul", "COM1", "lpt9", "COM0"), "png"));
  }

  @Test
  void aDeviceNameBeforeADotGetsADash() {
    assertEquals(Arrays.asList("con-.old.png", "NUL-.1.png", "Kitchen.con.png"),
        ViewFiles.names(null, Arrays.asList("con.old", "NUL.1", "Kitchen.con"), "png"));
    // Windows ignores the spaces before the dot.
    assertEquals(Arrays.asList("CON- .txt.png"), ViewFiles.names(null, Arrays.asList("CON .txt"), "png"));
  }

  @Test
  void namesEqualIgnoringCaseGetNumbered() {
    assertEquals(Arrays.asList("Villa - Kitchen.png", "Villa - kitchen (2).png", "Villa - KITCHEN (3).png"),
        ViewFiles.names("Villa", Arrays.asList("Kitchen", "kitchen", "KITCHEN"), "png"));
    // A view already named like a numbered one is not overwritten.
    assertEquals(Arrays.asList("a (2).png", "a.png", "a (3).png"),
        ViewFiles.names(null, Arrays.asList("a (2)", "a", "a"), "png"));
  }

  @Test
  void aNameThatCleansToAnotherGetsNumbered() {
    assertEquals(Arrays.asList("Villa - a-b.png", "Villa - a-b (2).png"),
        ViewFiles.names("Villa", Arrays.asList("a/b", "a-b"), "png"));
  }

  @Test
  void aLongNameIsCut() {
    assertEquals(Arrays.asList(repeat("x", 200) + ".png"),
        ViewFiles.names(null, Arrays.asList(repeat("x", 300)), "png"));
    // A character of two chars at the cut is left out whole.
    assertEquals(Arrays.asList(repeat("x", 199) + ".png"),
        ViewFiles.names(null, Arrays.asList(repeat("x", 199) + "\ud83c\udfe0"), "png"));
  }

  @Test
  void existingListsOnlyFilesThatAreThere(@TempDir Path folder) throws IOException {
    Files.createFile(folder.resolve("b.png"));
    Files.createDirectory(folder.resolve("c.png"));

    assertEquals(Arrays.asList("b.png"), ViewFiles.existing(folder, Arrays.asList("a.png", "b.png", "c.png")));
  }
}
