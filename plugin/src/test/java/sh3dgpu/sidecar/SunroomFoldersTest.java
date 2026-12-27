// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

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
 * Where Sunroom keeps its files (plan: {@code %LOCALAPPDATA%\Sunroom}, {@code ~/.local/share/Sunroom} elsewhere) and
 * how a new export or job folder is named and created (Plan 2 Task 9: every export gets a new folder of its own,
 * UC-10). Taken over from {@code ExportSceneActionTest} with the behaviour unchanged.
 */
class SunroomFoldersTest {
  private static final LocalDateTime NOW = LocalDateTime.of(2026, 11, 17, 9, 5, 3);
  private static final String LOCAL_APP_DATA = "C:\\Users\\me\\AppData\\Local";

  @TempDir
  Path parent;

  @Test
  void theFolderIsCreatedInTheChosenParentNamedAfterTheHomeAndTheTime() throws IOException {
    Path folder = SunroomFolders.createUniqueFolder(parent, "Maison d'été", NOW);

    assertEquals(parent.resolve("Maison d'été-20261117-090503"), folder);
    assertTrue(Files.isDirectory(folder));
    assertEquals(0, countEntries(folder), "a new, empty folder");
  }

  @Test
  void aHomeNeverSavedIsCalledHome() throws IOException {
    assertEquals(parent.resolve("home-20261117-090503"), SunroomFolders.createUniqueFolder(parent, null, NOW));
    assertEquals(parent.resolve("home-20261117-090503-2"), SunroomFolders.createUniqueFolder(parent, "", NOW));
  }

  @Test
  void charactersAWindowsFolderNameCannotHoldBecomeUnderscores() {
    assertEquals("a_b_c_d_e_f_g_h_i_-20261117-090503", SunroomFolders.folderName("a<b>c:d\"e/f\\g|h?i*", NOW));
  }

  @Test
  void aFolderThatAlreadyExistsIsNeverWrittenInto() throws IOException {
    Path first = Files.createDirectory(parent.resolve("Maison d'été-20261117-090503"));
    Path kept = Files.createFile(first.resolve("scene.glb"));

    Path second = SunroomFolders.createUniqueFolder(parent, "Maison d'été", NOW);
    Path third = SunroomFolders.createUniqueFolder(parent, "Maison d'été", NOW);

    assertEquals(parent.resolve("Maison d'été-20261117-090503-2"), second);
    assertEquals(parent.resolve("Maison d'été-20261117-090503-3"), third);
    assertTrue(Files.isDirectory(second) && Files.isDirectory(third));
    assertEquals(1, countEntries(first), "the earlier package is untouched");
    assertTrue(Files.exists(kept));
  }

  @Test
  void aFileOfThatNameIsNotReplacedEither() throws IOException {
    Path file = Files.createFile(parent.resolve("home-20261117-090503"));

    assertEquals(parent.resolve("home-20261117-090503-2"), SunroomFolders.createUniqueFolder(parent, null, NOW));
    assertTrue(Files.isRegularFile(file));
  }

  @Test
  void anotherSecondGetsItsOwnNameWithoutASuffix() throws IOException {
    SunroomFolders.createUniqueFolder(parent, "Home", NOW);

    assertEquals(parent.resolve("Home-20261117-090504"),
        SunroomFolders.createUniqueFolder(parent, "Home", NOW.plusSeconds(1)));
  }

  private static long countEntries(Path folder) throws IOException {
    try (Stream<Path> entries = Files.list(folder)) {
      return entries.count();
    }
  }

  @Test
  void sunroomLivesInLocalAppDataOnWindows() {
    Map<String, String> environment = new HashMap<String, String>();
    environment.put("LOCALAPPDATA", LOCAL_APP_DATA);
    environment.put("XDG_DATA_HOME", "/data/me");

    assertEquals(Paths.get(LOCAL_APP_DATA, "Sunroom"), SunroomFolders.root(environment, "/home/me"));
    assertEquals(Paths.get(LOCAL_APP_DATA, "Sunroom", "exports"), SunroomFolders.exportsRoot(environment, "/home/me"));
    assertEquals(Paths.get(LOCAL_APP_DATA, "Sunroom", "jobs"), SunroomFolders.jobsRoot(environment, "/home/me"));
    assertEquals(Paths.get(LOCAL_APP_DATA, "Sunroom", "logs"), SunroomFolders.logsRoot(environment, "/home/me"));
    assertEquals(Paths.get(LOCAL_APP_DATA, "Sunroom", "renderer"),
        SunroomFolders.rendererRoot(environment, "/home/me"));
  }

  @Test
  void elsewhereSunroomLivesInTheUsersDataFolder() {
    Map<String, String> xdg = Collections.singletonMap("XDG_DATA_HOME", "/data/me");
    Map<String, String> none = Collections.<String, String>emptyMap();

    assertEquals(Paths.get("/data/me", "Sunroom", "exports"), SunroomFolders.exportsRoot(xdg, "/home/me"));
    assertEquals(Paths.get("/data/me", "Sunroom", "jobs"), SunroomFolders.jobsRoot(xdg, "/home/me"));
    assertEquals(Paths.get("/home/me", ".local", "share", "Sunroom", "exports"),
        SunroomFolders.exportsRoot(none, "/home/me"));
    assertEquals(Paths.get("/home/me", ".local", "share", "Sunroom", "logs"), SunroomFolders.logsRoot(none, "/home/me"));
    assertEquals(Paths.get("/home/me", ".local", "share", "Sunroom", "renderer"),
        SunroomFolders.rendererRoot(none, "/home/me"));
  }

  @Test
  void theInstallRootPropertyReplacesSunroomsFolderForTheRendererOnlyWhenSet() {
    Map<String, String> environment = Collections.singletonMap("LOCALAPPDATA", LOCAL_APP_DATA);
    Path other = parent.resolve("install").toAbsolutePath();
    Path root = Paths.get(LOCAL_APP_DATA, "Sunroom");

    assertEquals(root, SunroomFolders.installRoot(environment, "/home/me", null));
    assertEquals(root, SunroomFolders.installRoot(environment, "/home/me", ""));
    assertEquals(other, SunroomFolders.installRoot(environment, "/home/me", other.toString()));
    assertEquals(Paths.get("relative").toAbsolutePath(),
        SunroomFolders.installRoot(environment, "/home/me", "relative"));
    assertEquals(other.resolve("renderer"),
        SunroomFolders.rendererRoot(environment, "/home/me", other.toString()));
  }

  /**
   * The Windows tests set {@code -Dsunroom.jobs} to their own output folder (tools/windows_test.sh), so GPU Photo…
   * driven by a test never writes into, nor prunes, the user's {@code <Sunroom>/jobs} (Plan 1 backlog, 19 Nov).
   */
  @Test
  void theSunroomJobsPropertyReplacesTheJobsFolderOnlyWhenSet() {
    Map<String, String> environment = Collections.singletonMap("LOCALAPPDATA", LOCAL_APP_DATA);
    Path testJobs = parent.resolve("plugin-jobs").toAbsolutePath();
    Path userJobs = Paths.get(LOCAL_APP_DATA, "Sunroom", "jobs");

    assertEquals("sunroom.jobs", SunroomFolders.JOBS_PROPERTY);
    assertEquals(testJobs, SunroomFolders.jobsRoot(environment, "/home/me", testJobs.toString()));
    assertEquals(Paths.get("relative", "jobs").toAbsolutePath(),
        SunroomFolders.jobsRoot(environment, "/home/me", Paths.get("relative", "jobs").toString()),
        "made absolute, as -Dsunroom.renderer is");
    assertEquals(userJobs, SunroomFolders.jobsRoot(environment, "/home/me", null), "unset: the user's jobs folder");
    assertEquals(userJobs, SunroomFolders.jobsRoot(environment, "/home/me", ""), "empty counts as unset");
  }

  /**
   * The Windows tests set {@code -Dsunroom.settings} to their own output folder (tools/windows_test.sh), so GPU
   * Photo… driven by a test never reads, nor writes, the user's own {@code <Sunroom>/gpu-photo.properties}.
   */
  @Test
  void theSunroomSettingsPropertyReplacesTheSettingsFolderOnlyWhenSet() {
    Map<String, String> environment = Collections.singletonMap("LOCALAPPDATA", LOCAL_APP_DATA);
    Path testSettings = parent.resolve("settings").toAbsolutePath();
    Path userSettings = Paths.get(LOCAL_APP_DATA, "Sunroom");

    assertEquals("sunroom.settings", SunroomFolders.SETTINGS_PROPERTY);
    assertEquals(testSettings, SunroomFolders.settingsRoot(environment, "/home/me", testSettings.toString()));
    assertEquals(Paths.get("relative", "settings").toAbsolutePath(),
        SunroomFolders.settingsRoot(environment, "/home/me", Paths.get("relative", "settings").toString()),
        "made absolute, as -Dsunroom.jobs is");
    assertEquals(userSettings, SunroomFolders.settingsRoot(environment, "/home/me", null),
        "unset: Sunroom's own folder");
    assertEquals(userSettings, SunroomFolders.settingsRoot(environment, "/home/me", ""), "empty counts as unset");
  }

  @Test
  void anEmptyVariableCountsAsAbsent() {
    Map<String, String> environment = new HashMap<String, String>();
    environment.put("LOCALAPPDATA", "");
    environment.put("XDG_DATA_HOME", "");

    assertEquals(Paths.get("/home/me", ".local", "share", "Sunroom"), SunroomFolders.root(environment, "/home/me"));
  }
}
