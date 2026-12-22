// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.eteks.sweethome3d.model.Camera;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.awt.Dimension;
import java.io.File;
import java.io.IOException;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import sh3dgpu.exporter.ExportConfig;

/**
 * The height the 3D view's shape gives the photo (SH3D's rule, AbstractPhotoController) and the size the lens makes
 * the image: G13 / TH-25 for fisheye and spherical (AC-05-1). TH-25 is read from config/thresholds.json. No Swing
 * component is built, so this runs headless in WSL.
 */
class PhotoSizeTest {
  private static final ObjectMapper JSON = new ObjectMapper();
  private static final Pattern TH_25 = Pattern.compile("(\\d+):(\\d+) */ *(\\d+):(\\d+)");

  private final ExportConfig config = ExportConfig.load();

  /** TH-25's four numbers {fisheye w, h, spherical w, h}, from the JSON file the packed config is generated from. */
  private static int[] th25() throws IOException {
    File thresholds = new File(System.getProperty("sunroom.configDir"), "thresholds.json");
    String text = JSON.readTree(thresholds).get("thresholds").get("TH-25").get("value").asText();
    Matcher ratios = TH_25.matcher(text);
    assertTrue(ratios.matches(), "TH-25 is not \"w:h / w:h\": " + text);
    return new int[] {Integer.parseInt(ratios.group(1)), Integer.parseInt(ratios.group(2)),
        Integer.parseInt(ratios.group(3)), Integer.parseInt(ratios.group(4))};
  }

  // ---- rendered: the lens decides the shape (AC-05-1) ----

  @Tag("AC-05-1")
  @Test
  void AC_05_1_lensRulesApplyToTheRenderedSize() throws IOException {
    int[] th25 = th25();
    int fisheyeHeight = 1024 * th25[1] / th25[0];
    int sphericalHeight = 1024 * th25[3] / th25[2];

    assertArrayEquals(new int[] {1024, fisheyeHeight},
        PhotoSize.rendered(Camera.Lens.FISHEYE, 1024, 768, config), "fisheye");
    assertArrayEquals(new int[] {1024, sphericalHeight},
        PhotoSize.rendered(Camera.Lens.SPHERICAL, 1024, 768, config), "spherical");
    assertArrayEquals(new int[] {1024, 768},
        PhotoSize.rendered(Camera.Lens.PINHOLE, 1024, 768, config), "pinhole is unchanged");
    assertArrayEquals(new int[] {1024, 768},
        PhotoSize.rendered(Camera.Lens.NORMAL, 1024, 768, config), "normal lens is unchanged");
    // The numbers the requirement names (TH-25 1:1 / 2:1) hold for the packed values.
    assertEquals(1024, fisheyeHeight, "TH-25 fisheye is square");
    assertEquals(512, sphericalHeight, "TH-25 spherical is 2:1");
  }

  @Test
  @Tag("BL-009")
  void BL_009_onlyTheFisheyeIsRenderedWithTheDefaultLens() {
    assertFalse(PhotoSize.rendersAsDefault(Camera.Lens.PINHOLE), "the Default lens is what is rendered");
    assertFalse(PhotoSize.rendersAsDefault(Camera.Lens.NORMAL), "Depth of field renders (renderer 0.8.0)");
    assertFalse(PhotoSize.rendersAsDefault(Camera.Lens.SPHERICAL), "Spherical renders (renderer 0.8.0)");
    assertTrue(PhotoSize.rendersAsDefault(Camera.Lens.FISHEYE), "the Fisheye is still drawn as the Default lens");
  }

  // ---- heightFor: SH3D's rounding ----

  @Test
  void heightForKeepsThe3DViewProportions() {
    assertEquals(768, PhotoSize.heightFor(1024, new Dimension(800, 600)));
    assertEquals(576, PhotoSize.heightFor(1024, new Dimension(1920, 1080)));
    assertEquals(1024, PhotoSize.heightFor(1024, new Dimension(500, 500)));
  }

  @Test
  void heightForRoundsToTheNearestPixelLikeSh3d() {
    // 1000 / (800f / 600) = 749.99994: SH3D rounds it to 750 (Math.round), a cast would give 749.
    assertEquals(750, PhotoSize.heightFor(1000, new Dimension(800, 600)));
    // 1001 * 600 / 800 = 750.75 -> 751; 1002 * 600 / 800 = 751.5 -> 752 (half rounds up)
    assertEquals(751, PhotoSize.heightFor(1001, new Dimension(800, 600)));
    assertEquals(752, PhotoSize.heightFor(1002, new Dimension(800, 600)));
  }

  @Test
  void heightForIsNeverBelowOnePixel() {
    assertEquals(1, PhotoSize.heightFor(1, new Dimension(3000, 1)));
  }

  @Test
  void heightForNeedsA3DViewWithAnArea() {
    assertFalse(PhotoSize.hasProportions(null));
    assertFalse(PhotoSize.hasProportions(new Dimension(0, 600)));
    assertFalse(PhotoSize.hasProportions(new Dimension(800, 0)));
    assertFalse(PhotoSize.hasProportions(new Dimension(0, 0)));
    assertTrue(PhotoSize.hasProportions(new Dimension(800, 600)));
    assertThrows(IllegalArgumentException.class, () -> PhotoSize.heightFor(1024, new Dimension(800, 0)));
    assertThrows(IllegalArgumentException.class, () -> PhotoSize.heightFor(1024, null));
  }
}
