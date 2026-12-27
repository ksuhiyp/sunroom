// SPDX-License-Identifier: GPL-2.0-or-later
package sh3dgpu.sidecar;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;

import org.junit.jupiter.api.Test;

class PlatformTest {
  @Test
  void windows_and_linux_on_x86_64_are_known_and_nothing_else() {
    assertEquals(Platform.WINDOWS_X64, Platform.of("Windows 11", "amd64"));
    assertEquals(Platform.LINUX_X86_64, Platform.of("Linux", "amd64"));
    assertEquals(Platform.LINUX_X86_64, Platform.of("Linux", "x86_64"));
    assertNull(Platform.of("Mac OS X", "x86_64"));
    assertNull(Platform.of("Linux", "aarch64"));
    assertNull(Platform.of("Windows 10", "x86"));
  }

  @Test
  void the_keys_are_the_pins() {
    assertEquals("windows-x64", Platform.WINDOWS_X64.zipKey());
    assertEquals("windows", Platform.WINDOWS_X64.driverKey());
    assertEquals("linux-x86_64", Platform.LINUX_X86_64.zipKey());
    assertEquals("linux", Platform.LINUX_X86_64.driverKey());
  }
}
