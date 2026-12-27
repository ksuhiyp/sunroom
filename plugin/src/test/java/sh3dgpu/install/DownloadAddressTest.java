// SPDX-License-Identifier: GPL-2.0-or-later
package sh3dgpu.install;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.net.URI;
import java.util.Collections;
import java.util.Map;
import java.util.Properties;
import org.junit.jupiter.api.Test;
import sh3dgpu.sidecar.Platform;

class DownloadAddressTest {
  private final PinnedZip zip = RendererPin.load().zip(Platform.WINDOWS_X64);

  private static Map<String, String> env() {
    return Collections.emptyMap();
  }

  private static Map<String, String> env(String address) {
    return Collections.singletonMap("SUNROOM_RENDERER_DOWNLOAD", address);
  }

  private static Properties props() {
    return new Properties();
  }

  private static Properties props(String address) {
    Properties props = new Properties();
    props.setProperty("sunroom.rendererDownload", address);
    return props;
  }

  private URI local(String folder) {
    return URI.create(folder + zip.file());
  }

  @Test
  void the_pinned_url_is_used_without_a_test_address() {
    assertEquals(URI.create(zip.url()), DownloadAddress.of(zip, env(), props()));
    assertEquals(URI.create(zip.url()), DownloadAddress.of(zip, env(""), props("  ")));
    assertFalse(DownloadAddress.testAddress(env(""), props("  ")));
  }

  @Test
  void the_test_address_replaces_the_folder_part() {
    assertEquals(local("http://127.0.0.1:8123/zips/"),
        DownloadAddress.of(zip, env(), props("http://127.0.0.1:8123/zips/")));
    assertTrue(DownloadAddress.testAddress(env(), props("http://127.0.0.1:8123/zips/")));
  }

  @Test
  void a_missing_slash_is_added() {
    assertEquals(local("http://localhost:8123/zips/"),
        DownloadAddress.of(zip, env(), props("http://localhost:8123/zips")));
  }

  @Test
  void the_variable_works_and_the_property_wins() {
    assertEquals(local("https://mirror.example/a/"), DownloadAddress.of(zip, env("https://mirror.example/a"), props()));
    assertTrue(DownloadAddress.testAddress(env("https://mirror.example/a"), props()));
    assertEquals(local("https://other.example/"),
        DownloadAddress.of(zip, env("https://mirror.example/a"), props("https://other.example/")));
  }

  @Test
  void plain_http_is_refused_for_any_other_host() {
    for (String address : new String[] {"http://example.com/zips/", "http://127.0.0.1@example.com/zips/",
        "http://localhost.example.com/", "file:///tmp/zips/", "zips/"}) {
      assertThrows(IllegalArgumentException.class, () -> DownloadAddress.of(zip, env(), props(address)), address);
    }
  }

  @Test
  void allowed_is_https_or_under_a_test_address_loopback_http() {
    assertTrue(DownloadAddress.allowed(URI.create("https://github.com/x"), false));
    assertFalse(DownloadAddress.allowed(URI.create("http://github.com/x"), false));
    assertFalse(DownloadAddress.allowed(URI.create("http://github.com/x"), true));
    assertFalse(DownloadAddress.allowed(URI.create("http://localhost:9/x"), false));
    assertTrue(DownloadAddress.allowed(URI.create("http://localhost:9/x"), true));
    assertTrue(DownloadAddress.allowed(URI.create("http://127.0.0.1:9/x"), true));
    assertFalse(DownloadAddress.allowed(URI.create("ftp://localhost/x"), true));
    assertFalse(DownloadAddress.allowed(URI.create("/x"), true));
  }
}
