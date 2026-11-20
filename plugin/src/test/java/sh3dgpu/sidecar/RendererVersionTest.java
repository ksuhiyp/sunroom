// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Test;

/** The renderer version gate: dotted numbers compared as numbers, and a version that cannot be read is too old. */
class RendererVersionTest {
  @Test
  void aVersionIsAtLeastItself() {
    assertTrue(RendererVersion.atLeast("0.2.0", "0.2.0"));
  }

  @Test
  void eachPartComparesAsANumberNotAsText() {
    assertTrue(RendererVersion.atLeast("0.10.0", "0.9.1"));
    assertFalse(RendererVersion.atLeast("0.9.1", "0.10.0"));
    assertTrue(RendererVersion.atLeast("0.2.1", "0.2.0"));
    assertTrue(RendererVersion.atLeast("1.0.0", "0.2.0"));
    assertTrue(RendererVersion.atLeast("0.02.0", "0.2.0"), "a leading zero is still the number");
  }

  @Test
  void anOlderVersionIsNotEnough() {
    assertFalse(RendererVersion.atLeast("0.1.0", "0.2.0"));
    assertFalse(RendererVersion.atLeast("0.1.99", "0.2.0"));
  }

  @Test
  void aMissingPartCountsAsZero() {
    assertTrue(RendererVersion.atLeast("0.2", "0.2.0"));
    assertTrue(RendererVersion.atLeast("0.2.0", "0.2"));
    assertFalse(RendererVersion.atLeast("0.1.9.9", "0.2"));
    assertTrue(RendererVersion.atLeast("0.2.0.1", "0.2.0"));
  }

  @Test
  void aVersionThatCannotBeReadIsOlder() {
    for (String have : new String[] {"x", "", "0.2.0-dev", "0.3.0.dev1", "v0.2.0", " 0.2.0", "0.2.0.", "0..2",
        ".2.0", "1e3", "١.2.0"}) {
      assertFalse(RendererVersion.atLeast(have, "0.2.0"), "'" + have + "' must count as older");
    }
    assertFalse(RendererVersion.atLeast(null, "0.2.0"));
    assertTrue(RendererVersion.atLeast("99999999999999999999.0", "0.2.0"), "a huge part is still a number");
  }

  @Test
  void theVersionNeededMustBeReadable() {
    assertThrows(IllegalArgumentException.class, () -> RendererVersion.atLeast("0.2.0", "x"));
    assertThrows(IllegalArgumentException.class, () -> RendererVersion.atLeast("0.2.0", null));
  }
}
