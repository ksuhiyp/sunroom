// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.plugin;

import static org.junit.jupiter.api.Assertions.assertEquals;

import java.nio.file.Path;
import java.nio.file.Paths;
import java.time.LocalDateTime;
import java.util.Collections;
import java.util.HashMap;
import java.util.Map;
import org.junit.jupiter.api.Test;

/**
 * Where Export Render Scene… suggests writing (plan ruling: {@code %LOCALAPPDATA%\Sunroom\exports\<home>-<yyyyMMdd-HHmmss>\}).
 * The dialog itself is Swing and is tried by hand.
 */
class ExportSceneActionTest {
  private static final LocalDateTime NOW = LocalDateTime.of(2026, 11, 17, 9, 5, 3);
  private static final Path ROOT = Paths.get("exports");

  @Test
  void theFolderIsTheHomeNameAndTheTime() {
    assertEquals(ROOT.resolve("Maison d'été-20261117-090503"), ExportSceneAction.defaultFolder(ROOT, "Maison d'été", NOW));
  }

  @Test
  void aHomeNeverSavedIsCalledHome() {
    assertEquals(ROOT.resolve("home-20261117-090503"), ExportSceneAction.defaultFolder(ROOT, null, NOW));
  }

  @Test
  void charactersAWindowsFolderNameCannotHoldBecomeUnderscores() {
    assertEquals(ROOT.resolve("a_b_c_d_e_f_g_h_i_-20261117-090503"),
        ExportSceneAction.defaultFolder(ROOT, "a<b>c:d\"e/f\\g|h?i*", NOW));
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
