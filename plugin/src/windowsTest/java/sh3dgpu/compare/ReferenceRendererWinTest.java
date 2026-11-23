// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.compare;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static sh3dgpu.WinTestKit.OUT;
import static sh3dgpu.WinTestKit.onEdt;

import com.eteks.sweethome3d.io.HomeFileRecorder;
import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.Home;
import java.awt.image.BufferedImage;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import javax.imageio.ImageIO;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import sh3dgpu.WinTestKit;
import sh3dgpu.compare.ComparisonCases.Case;
import sh3dgpu.compare.ReferenceRenderer.Engine;

/**
 * YafaRay as a comparison column (UC-41, AC-41-2; spec §5.5): it renders a comparison home in SH3D's own JVM, or says
 * why not, and a silent fallback to SunFlow is caught by class name. Run with
 * {@code plugin/tools/windows_test.sh --select ReferenceRendererWinTest --timeout 1800}; the image lands in
 * {@code sunroom.out/yafaray/}, never in the reference cache.
 */
class ReferenceRendererWinTest {
  private static final Path GOLDEN = Paths.get(System.getProperty("sunroom.golden"));
  private static final String HOME = "example7";

  @Test
  @Tag("slow")
  @Tag("UC-41")
  @Tag("AC-41-2")
  void UC_41_yafarayRendersAComparisonHomeOrSaysWhyNot() throws Exception {
    Case example7 = ComparisonCases.all(GOLDEN).stream().filter(c -> HOME.equals(c.id())).findFirst()
        .orElseThrow(() -> new AssertionError(HOME + " is not a comparison case"));
    Home home = new HomeFileRecorder(0, false, null, false, true).readHome(example7.homeFile().toString());
    Home clone = WinTestKit.snapshot(home).home();
    Camera.Lens lens = onEdt(() -> {
      example7.applyTo(clone);
      return clone.getCamera().getLens();
    });
    int[] shape = ComparisonCases.imageShape(lens);
    Path folder = OUT.resolve(Engine.YAFARAY.folder);
    Files.createDirectories(folder);
    Path png = folder.resolve(example7.referenceName(shape[0], shape[1]) + ".png");
    Files.deleteIfExists(png);
    long start = System.nanoTime();
    String note = ReferenceRenderer.renderOrSayWhyNot(Engine.YAFARAY, clone, shape[0], shape[1], png);
    double seconds = WinTestKit.seconds(start);
    if (note == null) {
      BufferedImage image = ImageIO.read(png.toFile());
      assertEquals(shape[0] + " x " + shape[1], image.getWidth() + " x " + image.getHeight(), "the case's shape");
      assertTrue(brightestChannel(image) > 0, "the YafaRay image is not black");
      System.out.println("yafaray " + HOME + ": " + seconds + " s, " + png);
    } else {
      assertFalse(Files.exists(png), "no image is left behind: " + note);
      assertTrue(note.matches("[A-Za-z]+(Exception|Error): .+"), "the note names the reason: " + note);
      System.out.println("yafaray " + HOME + ": not available (" + note + ") after " + seconds + " s");
    }
  }

  @Test
  @Tag("UC-41")
  void UC_41_aSilentFallbackIsDetectedByClassName() throws Exception {
    Path png = OUT.resolve("never-rendered.png");
    IllegalStateException fallback = assertThrows(IllegalStateException.class, () -> ReferenceRenderer.render(
        "sh3dgpu.compare.NoSuchRenderer", "NoSuch", new Home(), 8, 8, png));
    assertEquals("NoSuch is unavailable: SH3D fell back to " + Engine.SUNFLOW.rendererClass, fallback.getMessage());
    assertFalse(Files.exists(png));
    assertEquals("IllegalStateException: " + fallback.getMessage(), ReferenceRenderer.note(fallback));
  }

  private static int brightestChannel(BufferedImage image) {
    int brightest = 0;
    for (int y = 0; y < image.getHeight(); y++) {
      for (int x = 0; x < image.getWidth(); x++) {
        int rgb = image.getRGB(x, y);
        brightest = Math.max(brightest, Math.max((rgb >> 16) & 0xFF, Math.max((rgb >> 8) & 0xFF, rgb & 0xFF)));
      }
    }
    return brightest;
  }
}
