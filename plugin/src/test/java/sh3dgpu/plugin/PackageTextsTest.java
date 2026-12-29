// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.plugin;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.ArrayList;
import java.util.Collections;
import java.util.Enumeration;
import java.util.List;
import java.util.Locale;
import java.util.ResourceBundle;
import org.junit.jupiter.api.Test;

/** What the texts of package.properties tell a user who has a problem (P3-6): where to send a report, in plain words. */
class PackageTextsTest {
  private static final ResourceBundle LABELS = ResourceBundle.getBundle("sh3dgpu.plugin.package", Locale.ROOT);
  private static final String ISSUES = "github.com/ksuhiyp/sunroom/issues";
  private static final String ADDRESS = "suhaybapps@gmail.com";

  @Test
  void theSupportIntroNamesTheIssuesPageTheAddressAndThatIssuesArePublic() {
    String intro = LABELS.getString("GPU_PHOTO.support.intro");

    assertTrue(intro.contains(ISSUES), intro);
    assertTrue(intro.contains(ADDRESS), intro);
    assertTrue(intro.contains("public: anyone can read the report and download the file"), intro);
  }

  @Test
  void theSupportWindowSaysWhatIsNotHidden() {   // BL-202
    assertEquals("Your user name is hidden too, unless it is shorter than 3 letters. The names of your homes and of "
        + "other folders are not hidden.", LABELS.getString("GPU_PHOTO.support.notHidden"));
  }

  @Test
  void wontStartSaysWhereToSendTheSupportFile() {
    String wontStart = LABELS.getString("RENDERER_SETUP.wontStart");

    assertTrue(wontStart.contains("Support file\u2026"), wontStart);
    assertTrue(wontStart.contains(ISSUES + " (public)"), wontStart);
    assertTrue(wontStart.contains(ADDRESS), wontStart);
    assertTrue(wontStart.endsWith("Reason: {1}"), "the reason, which may carry Java text, is last: " + wontStart);
  }

  @Test
  void noTextTellsTheUserToRestartSweetHome3D() {   // BL-205: the window finds a new renderer by itself
    List<String> restart = new ArrayList<String>();
    for (Enumeration<String> keys = LABELS.getKeys(); keys.hasMoreElements(); ) {
      String key = keys.nextElement();
      if (LABELS.getString(key).toLowerCase(Locale.ROOT).contains("restart sweet home 3d")) {
        restart.add(key);
      }
    }
    assertEquals(Collections.emptyList(), restart);
  }
}
