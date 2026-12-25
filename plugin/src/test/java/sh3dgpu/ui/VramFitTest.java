// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.LinkedHashMap;
import java.util.Map;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import sh3dgpu.exporter.ExportConfig;

/** Does a size fit on the GPU ({@link VramFit}): the renderer's memory model, for an empty home. */
class VramFitTest {
  /** The synthetic model of the renderer's tests (ruling R8): 80 bytes a pixel with denoise, reserve 256 + 5 %. */
  static ExportConfig synthetic() {
    Map<String, String> overrides = new LinkedHashMap<String, String>();
    overrides.put("memory.baseMB", "600");
    overrides.put("memory.filmBytesPerPixel.plain", "64");
    overrides.put("memory.filmBytesPerPixel.denoise", "16");
    overrides.put("memory.reserveMB", "256");
    overrides.put("memory.reserveShare", "0.05");
    return ExportConfig.load().withOverrides(overrides);
  }

  /** The same vectors as render-core/tests/test_vram_check.py test_largest_fitting_vectors. */
  @Test
  void largestFittingMatchesTheRenderersVectors() {
    assertFitting(8192, 6144, 7280, 5460);
    assertFitting(16384, 8192, 8912, 4456);
    assertFitting(10230, 7670, 7280, 5458);
    assertFitting(16384, 16384, 6304, 6304);
    assertFitting(4096, 3072, 4096, 3072);
    assertFitting(16000, 40, 16000, 40);
    assertNull(VramFit.largestFitting(1024, 768, 600, 80, 600), "nothing fits when the fixed part fills the budget");
  }

  @Test
  @Tag("AC-09-3")
  void theNeedIsTheBaseTheFilmAndTheReserve() {
    VramFit fit = VramFit.of(synthetic(), 4096);

    assertEquals(600 + 3840 + 460.8, fit.needMB(8192, 6144), 1e-9);
    assertFalse(fit.fits(8192, 6144));
    assertTrue(fit.fits(1024, 768));
    assertArrayEquals(new int[] {7280, 5460}, fit.largestFitting(8192, 6144));
  }

  private static void assertFitting(int width, int height, int fitWidth, int fitHeight) {
    assertArrayEquals(new int[] {fitWidth, fitHeight}, VramFit.largestFitting(width, height, 600, 80, 3635.2),
        width + " x " + height);
  }
}
