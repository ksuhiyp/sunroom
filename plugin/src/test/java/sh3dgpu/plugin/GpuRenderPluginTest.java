// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.plugin;

import static org.junit.jupiter.api.Assertions.assertEquals;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import org.junit.jupiter.api.Test;

/** What the home's close does to the plug-in's two windows. */
class GpuRenderPluginTest {
  @Test
  void aWindowThatFailsToCloseDoesNotKeepTheOtherOpen() {
    List<String> closed = new ArrayList<String>();

    GpuRenderPlugin.closeBoth(() -> {
      throw new IllegalStateException("first");
    }, () -> closed.add("second"));
    GpuRenderPlugin.closeBoth(() -> closed.add("first"), () -> {
      throw new AssertionError("second");
    });

    assertEquals(Arrays.asList("second", "first"), closed);
  }
}
