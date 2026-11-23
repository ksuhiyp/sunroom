// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu;

import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

/**
 * The Windows tests run in SH3D's own heap, -Xmx2048m (install/windows/installerLaunch4j-x64.xml:53), so an export that
 * needs more fails here before it fails in the real SH3D (Phase 1 Review Focus 4; GoldenExportWinTest). Only the
 * comparison references, which render SunFlow and YafaRay in the test JVM, get more: tools/windows_test.sh gives
 * ComparisonWinTest and ReferenceRendererWinTest -Xmx6144m (Plan 3 final review).
 */
class HeapWinTest {
  private static final long SH3D_HEAP_BYTES = 2048L * 1024 * 1024;

  @Test
  @Tag("AC-10-2")
  void theTestsRunInSh3dsOwnHeap() {
    long max = Runtime.getRuntime().maxMemory();
    assertTrue(max <= SH3D_HEAP_BYTES, "the test JVM's heap is " + (max >> 20) + " MiB, more than SH3D's 2048 MiB");
  }
}
