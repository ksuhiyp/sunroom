// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTimeoutPreemptively;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.awt.image.BufferedImage;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.Arrays;
import java.util.List;
import java.util.stream.Collectors;
import java.util.stream.Stream;
import javax.imageio.ImageIO;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import sh3dgpu.PanoramaTags;
import sh3dgpu.exporter.ExportConfig;

/**
 * "Open in viewer" (BL-154) opens a copy of the shown image, made beside it in the job folder, so that a viewer holding
 * the file never gets in the renderer's way: the copy is the file's bytes under a new name each time, a panorama's with
 * the GPano 360-degree tags.
 */
class ViewCopyTest {
  private final ExportConfig config = ExportConfig.load();

  @TempDir
  Path job;

  /** A small PNG named as the renderer's, in the job folder. */
  private Path shownImage() throws IOException {
    BufferedImage image = new BufferedImage(64, 32, BufferedImage.TYPE_INT_RGB);
    for (int x = 0; x < image.getWidth(); x++) {
      for (int y = 0; y < image.getHeight(); y++) {
        image.setRGB(x, y, x * 4 << 16 | y * 8 << 8 | 128);
      }
    }
    Path shown = job.resolve("final.png");
    assertTrue(ImageIO.write(image, "png", shown.toFile()));
    return shown;
  }

  private List<String> files() throws IOException {
    try (Stream<Path> listed = Files.list(job)) {
      return listed.map(file -> file.getFileName().toString()).sorted().collect(Collectors.toList());
    }
  }

  @Test
  void theCopyIsTheShownFilesBytesBesideIt() throws IOException {
    Path shown = shownImage();
    byte[] before = Files.readAllBytes(shown);

    Path copy = ViewCopy.write(shown, "Flat", config, false);

    assertEquals(shown.getParent(), copy.getParent());
    assertEquals("view 1 - Flat.png", copy.getFileName().toString());
    assertArrayEquals(before, Files.readAllBytes(copy));
    assertArrayEquals(before, Files.readAllBytes(shown), "the shown image is only read");
  }

  @Test
  void eachCopyHasANewNameAndTheEarlierStays() throws IOException {
    Path shown = shownImage();

    Path first = ViewCopy.write(shown, "Flat", config, false);
    byte[] firstBytes = Files.readAllBytes(first);
    Path second = ViewCopy.write(shown, "Flat", config, false);

    assertNotEquals(first, second);
    assertEquals("view 2 - Flat.png", second.getFileName().toString());
    assertTrue(Files.exists(first));
    assertArrayEquals(firstBytes, Files.readAllBytes(first));
  }

  @Test
  void aPanoramasCopyCarriesThe360Tags() throws IOException {
    Path shown = shownImage();

    Path panorama = ViewCopy.write(shown, "Flat", config, true);
    Path plain = ViewCopy.write(shown, "Flat", config, false);

    assertEquals(ImageSaver.gpanoXmp(64, 32), PanoramaTags.xmp(panorama));
    assertNull(PanoramaTags.xmp(plain));
  }

  @Test
  void aHomeNameWindowsRefusesGivesAValidName() throws IOException {
    Path shown = shownImage();

    Path refused = ViewCopy.write(shown, "a:b?/c", config, false);
    Path unnamed = ViewCopy.write(shown, null, config, false);

    assertEquals("view 1 - a-b--c.png", refused.getFileName().toString());
    assertEquals("view 1.png", unnamed.getFileName().toString());
    for (Path copy : Arrays.asList(refused, unnamed)) {
      assertTrue(Files.isRegularFile(copy));
      assertFalse(copy.getFileName().toString().matches(".*[\\\\/:*?\"<>|].*"), copy.toString());
    }
  }

  @Test
  void aLongHomeNameIsCutAndKeepsTheCopysNumber() throws IOException {
    assertTimeoutPreemptively(Duration.ofSeconds(5), () -> {
      Path shown = shownImage();
      char[] letters = new char[400];
      Arrays.fill(letters, 'h');
      String home = new String(letters);

      Path first = ViewCopy.write(shown, home, config, false);
      Path second = ViewCopy.write(shown, home, config, false);

      String cut = home.substring(0, 40);
      assertEquals("view 1 - " + cut + ".png", first.getFileName().toString());
      assertEquals("view 2 - " + cut + ".png", second.getFileName().toString());
    });
  }

  @Test
  void theCutNeverSplitsASurrogatePair() throws IOException {
    Path shown = shownImage();
    char[] letters = new char[39];
    Arrays.fill(letters, 'h');
    String before = new String(letters);   // the pair then starts at the 40th character

    Path copy = ViewCopy.write(shown, before + "\uD83D\uDE00" + "more letters", config, false);

    assertEquals("view 1 - " + before + ".png", copy.getFileName().toString());
  }

  @Test
  void aMissingShownImageThrowsIOExceptionAndLeavesNoCopy() throws IOException {
    IOException failure = assertThrows(IOException.class,
        () -> ViewCopy.write(job.resolve("final.png"), "Flat", config, false));

    assertNotNull(failure.getMessage());
    assertEquals(Arrays.asList(), files());
  }

  @Test
  void anUnreadableShownImageThrowsIOExceptionAndLeavesNoCopy() throws IOException {
    Path shown = job.resolve("final.png");
    Files.write(shown, "not a PNG".getBytes(StandardCharsets.US_ASCII));

    assertThrows(IOException.class, () -> ViewCopy.write(shown, "Flat", config, false));

    assertEquals(Arrays.asList("final.png"), files());
  }
}
