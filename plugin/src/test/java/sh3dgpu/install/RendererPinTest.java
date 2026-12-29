// SPDX-License-Identifier: GPL-2.0-or-later
package sh3dgpu.install;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assumptions.assumeTrue;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.List;
import org.junit.jupiter.api.Test;
import sh3dgpu.sidecar.Platform;
import sh3dgpu.sidecar.RendererVersion;
import sh3dgpu.ui.GpuPhotoController;

class RendererPinTest {
  private static final File REPO = new File(System.getProperty("sunroom.repoRoot"));

  private static String pinText() throws IOException {
    return new String(Files.readAllBytes(new File(REPO, "plugin/renderer-pin.json").toPath()), StandardCharsets.UTF_8);
  }

  private static RendererPin committed() throws IOException {
    return RendererPin.parse(pinText());
  }

  @Test
  void the_packed_pin_is_the_committed_one() throws IOException {
    RendererPin packed = RendererPin.load();
    assertEquals(committed().renderer(), packed.renderer());
    for (Platform platform : Platform.values()) {
      assertEquals(committed().zip(platform).sha256(), packed.zip(platform).sha256());
    }
  }

  @Test
  void the_pin_matches_the_manifest_when_the_zips_are_there() throws IOException {
    RendererPin pin = committed();
    File manifestFile = new File(REPO, "render-core/dist/" + pin.renderer() + "/sunroom-renderer-" + pin.renderer()
        + "-manifest.json");
    assumeTrue(manifestFile.isFile(), "no built zips: " + manifestFile);
    JsonNode manifest = new ObjectMapper().readTree(manifestFile);

    assertEquals(manifest.path("renderer").asText(), pin.renderer());
    int platforms = 0;
    for (Platform platform : Platform.values()) {
      assertEquals(manifest.path("minDriver").path(platform.driverKey()).asText(), pin.minDriver(platform));
      for (JsonNode zip : manifest.path("zips")) {
        if (!zip.path("platform").asText().equals(platform.zipKey())) {
          continue;
        }
        platforms++;
        PinnedZip pinned = pin.zip(platform);
        assertEquals(zip.path("file").asText(), pinned.file());
        assertEquals(zip.path("size").asLong(), pinned.size());
        assertEquals(zip.path("sha256").asText(), pinned.sha256());
        assertEquals(zip.path("unpackedSize").asLong(), pinned.unpackedSize());
        assertEquals(zip.path("files").asInt(), pinned.files());
        List<String> executables = new ArrayList<String>();
        for (JsonNode name : zip.path("executables")) {
          executables.add(name.asText());
        }
        assertEquals(executables, pinned.executables());
      }
    }
    assertEquals(2, platforms, "a zip for each platform");
  }

  @Test
  void the_pins_renderer_is_at_least_min_renderer() throws IOException {
    // P3-6: 0.15.1 changes no code, so the minimum stays 0.15.0.
    assertTrue(RendererVersion.atLeast(committed().renderer(), GpuPhotoController.MIN_RENDERER),
        committed().renderer() + " is older than " + GpuPhotoController.MIN_RENDERER);
  }

  @Test
  void each_zips_url_ends_with_its_file_under_the_release_of_the_plugins_version() throws IOException {
    RendererPin pin = committed();
    String tag = pin.release().substring(pin.release().lastIndexOf('/') + 1);
    for (Platform platform : Platform.values()) {
      PinnedZip zip = pin.zip(platform);
      assertEquals("https://github.com/ksuhiyp/sunroom/releases/download/" + tag + "/" + zip.file(), zip.url());
    }
  }

  @Test
  void no_platform_has_no_zip_and_no_driver_floor() throws IOException {
    assertNull(committed().zip(null));
    assertNull(committed().minDriver(null));
  }

  @Test
  void a_pin_that_is_not_readable_is_refused() throws IOException {
    String text = pinText();
    assertThrows(IllegalArgumentException.class, () -> RendererPin.parse("[]"));
    assertThrows(IllegalArgumentException.class, () -> RendererPin.parse("{"));
    assertThrows(IllegalArgumentException.class, () -> RendererPin.parse(text.replace("\"pin\": 1", "\"pin\": 2")));
    assertThrows(IllegalArgumentException.class, () -> RendererPin.parse(text.replace("\"sha256\"", "\"sha\"")));
    assertThrows(IllegalArgumentException.class, () -> RendererPin.parse(text.replace("\"linux-x86_64\"", "\"mac\"")));
  }
}
