// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.plugin;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.time.LocalDateTime;
import java.util.Collections;
import java.util.HashMap;
import java.util.Map;
import java.util.stream.Stream;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

/**
 * Where Export Render Scene… writes (plan ruling: {@code %LOCALAPPDATA%\Sunroom\exports\<home>-<yyyyMMdd-HHmmss>\}; Task 9:
 * the dialog picks the parent, every export gets a new folder of its own, UC-10). The dialog itself is Swing and is
 * tried by hand.
 */
class ExportSceneActionTest {
  private static final LocalDateTime NOW = LocalDateTime.of(2026, 11, 17, 9, 5, 3);

  @TempDir
  Path parent;

  @Test
  void theFolderIsCreatedInTheChosenParentNamedAfterTheHomeAndTheTime() throws IOException {
    Path folder = ExportSceneAction.createExportFolder(parent, "Maison d'été", NOW);

    assertEquals(parent.resolve("Maison d'été-20261117-090503"), folder);
    assertTrue(Files.isDirectory(folder));
    assertEquals(0, countEntries(folder), "a new, empty folder");
  }

  @Test
  void aHomeNeverSavedIsCalledHome() throws IOException {
    assertEquals(parent.resolve("home-20261117-090503"), ExportSceneAction.createExportFolder(parent, null, NOW));
    assertEquals(parent.resolve("home-20261117-090503-2"), ExportSceneAction.createExportFolder(parent, "", NOW));
  }

  @Test
  void charactersAWindowsFolderNameCannotHoldBecomeUnderscores() {
    assertEquals("a_b_c_d_e_f_g_h_i_-20261117-090503", ExportSceneAction.folderName("a<b>c:d\"e/f\\g|h?i*", NOW));
  }

  @Test
  void aFolderThatAlreadyExistsIsNeverWrittenInto() throws IOException {
    Path first = Files.createDirectory(parent.resolve("Maison d'été-20261117-090503"));
    Path kept = Files.createFile(first.resolve("scene.glb"));

    Path second = ExportSceneAction.createExportFolder(parent, "Maison d'été", NOW);
    Path third = ExportSceneAction.createExportFolder(parent, "Maison d'été", NOW);

    assertEquals(parent.resolve("Maison d'été-20261117-090503-2"), second);
    assertEquals(parent.resolve("Maison d'été-20261117-090503-3"), third);
    assertTrue(Files.isDirectory(second) && Files.isDirectory(third));
    assertEquals(1, countEntries(first), "the earlier package is untouched");
    assertTrue(Files.exists(kept));
  }

  @Test
  void aFileOfThatNameIsNotReplacedEither() throws IOException {
    Path file = Files.createFile(parent.resolve("home-20261117-090503"));

    assertEquals(parent.resolve("home-20261117-090503-2"), ExportSceneAction.createExportFolder(parent, null, NOW));
    assertTrue(Files.isRegularFile(file));
  }

  @Test
  void anotherSecondGetsItsOwnNameWithoutASuffix() throws IOException {
    ExportSceneAction.createExportFolder(parent, "Home", NOW);

    assertEquals(parent.resolve("Home-20261117-090504"),
        ExportSceneAction.createExportFolder(parent, "Home", NOW.plusSeconds(1)));
  }

  private static long countEntries(Path folder) throws IOException {
    try (Stream<Path> entries = Files.list(folder)) {
      return entries.count();
    }
  }

  @Test
  void exportsLiveInLocalAppDataOnWindows() {
    Map<String, String> environment = new HashMap<String, String>();
    environment.put("LOCALAPPDATA", "C:\\Users\\me\\AppData\\Local");

    assertEquals(Paths.get("C:\\Users\\me\\AppData\\Local", "Sunroom", "exports"),
        ExportSceneAction.exportsRoot(environment, "/home/me"));
  }

  @Test
  void elsewhereExportsLiveInTheUsersDataFolder() {
    Map<String, String> xdg = Collections.singletonMap("XDG_DATA_HOME", "/data/me");

    assertEquals(Paths.get("/data/me", "Sunroom", "exports"), ExportSceneAction.exportsRoot(xdg, "/home/me"));
    assertEquals(Paths.get("/home/me", ".local", "share", "Sunroom", "exports"),
        ExportSceneAction.exportsRoot(Collections.<String, String>emptyMap(), "/home/me"));
  }
}
