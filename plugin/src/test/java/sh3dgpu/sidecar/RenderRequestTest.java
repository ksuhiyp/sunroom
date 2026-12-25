// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Map;
import org.junit.jupiter.api.Test;
import sh3dgpu.exporter.ExportOptions;

class RenderRequestTest {
  private static final String SCENE = "scene.sh3d_render.json";

  /** An absolute path on whatever system the test runs on. */
  private static Path absolute(String... names) {
    Path path = Paths.get(System.getProperty("java.io.tmpdir")).toAbsolutePath();
    for (String name : names) {
      path = path.resolve(name);
    }
    return path;
  }

  private static Map<?, ?> read(String line) {
    return (Map<?, ?>) JsonReader.parse(line);
  }

  @Test
  void writesEveryFieldInProtocolOrderOnOneLine() {
    Path job = absolute("sunroom", "jobs", "home-20261117-101500");
    String line = new RenderRequest(job, SCENE, "standard", "gpu", Boolean.TRUE).toLine();

    assertTrue(line.endsWith("\n"));
    assertEquals(line.length() - 1, line.indexOf('\n'), "one line: the only line feed is the last character");
    assertFalse(line.contains("\r"));
    Map<?, ?> message = read(line);
    assertEquals(Arrays.asList("type", "job", "scene", "device", "preset", "denoise"),
        new ArrayList<Object>(message.keySet()));
    assertEquals("render", message.get("type"));
    assertEquals(job.toString(), message.get("job"));
    assertEquals(SCENE, message.get("scene"));
    assertEquals("gpu", message.get("device"));
    assertEquals("standard", message.get("preset"));
    assertEquals(Boolean.TRUE, message.get("denoise"));
  }

  @Test
  void withSizeIsACopyWhoseSizesAreNotWrittenOnTheLine() {
    RenderRequest request = new RenderRequest(absolute("job"), SCENE, "high", "gpu", Boolean.TRUE);

    RenderRequest sized = request.withSize(170L << 20, 4096L * 3072);

    assertEquals(0, request.packageBytes(), "the original is unchanged");
    assertEquals(0, request.pixels());
    assertEquals(170L << 20, sized.packageBytes());
    assertEquals(4096L * 3072, sized.pixels());
    assertEquals(request.toLine(), sized.toLine(), "the sizes are the client's, not the renderer's");
    assertEquals(request.job(), sized.job());
    assertEquals(request.scene(), sized.scene());
    assertEquals(request.preset(), sized.preset());
    assertEquals(request.device(), sized.device());
    assertEquals(request.denoise(), sized.denoise());
    assertThrows(IllegalArgumentException.class, () -> request.withSize(-1, 0));
    assertThrows(IllegalArgumentException.class, () -> request.withSize(0, -1));
  }

  @Test
  void leavesOutTheFieldsThatAreNull() {
    Path job = absolute("job");
    assertEquals(Arrays.asList("type", "job", "scene"),
        new ArrayList<Object>(read(new RenderRequest(job, SCENE, null, null, null).toLine()).keySet()));
    assertEquals(Arrays.asList("type", "job", "scene", "preset"),
        new ArrayList<Object>(read(new RenderRequest(job, SCENE, "draft", null, null).toLine()).keySet()));
    assertEquals(Arrays.asList("type", "job", "scene", "device"),
        new ArrayList<Object>(read(new RenderRequest(job, SCENE, null, "cpu", null).toLine()).keySet()));
    assertEquals(Arrays.asList("type", "job", "scene", "denoise"),
        new ArrayList<Object>(read(new RenderRequest(job, SCENE, null, null, Boolean.FALSE).toLine()).keySet()));
  }

  @Test
  void denoiseIsAJsonBooleanNeverAStringOrANumber() {
    Path job = absolute("job");
    String off = new RenderRequest(job, SCENE, null, null, Boolean.FALSE).toLine();
    String on = new RenderRequest(job, SCENE, null, null, Boolean.TRUE).toLine();
    assertTrue(off.contains("\"denoise\":false"), off);
    assertTrue(on.contains("\"denoise\":true"), on);
    assertEquals(Boolean.FALSE, read(off).get("denoise"));
    assertEquals(Boolean.TRUE, read(on).get("denoise"));
  }

  @Test
  void aJobFolderWithSpacesAndNonAsciiNamesSurvivesTheRoundTrip() {
    Path job = absolute("Sunroom jobs", "j\u00f6b \u03a9 1");
    String line = new RenderRequest(job, SCENE, "draft", "auto", Boolean.TRUE).toLine();
    assertEquals(line.length() - 1, line.indexOf('\n'));
    assertEquals(job, Paths.get((String) read(line).get("job")));
    assertTrue(((String) read(line).get("job")).endsWith("j\u00f6b \u03a9 1"));
  }

  @Test
  void aSceneNameKeepsItsExactText() {
    String scene = "Maison d'\u00e9t\u00e9.sh3d_render.json";
    assertEquals(scene, read(new RenderRequest(absolute("job"), scene, null, null, null).toLine()).get("scene"));
  }

  @Test
  void everyPresetAndDeviceOfTheExporterIsAccepted() {
    for (String preset : ExportOptions.PRESETS) {
      for (String device : ExportOptions.DEVICES) {
        Map<?, ?> message = read(new RenderRequest(absolute("job"), SCENE, preset, device, null).toLine());
        assertEquals(preset, message.get("preset"));
        assertEquals(device, message.get("device"));
      }
    }
  }

  @Test
  void exposesWhatItWasBuiltWith() {
    Path job = absolute("job");
    RenderRequest request = new RenderRequest(job, SCENE, "high", "cpu", Boolean.FALSE);
    assertEquals(job, request.job());
    assertEquals(SCENE, request.scene());
    assertEquals("high", request.preset());
    assertEquals("cpu", request.device());
    assertEquals(Boolean.FALSE, request.denoise());
    RenderRequest bare = new RenderRequest(job, SCENE, null, null, null);
    assertNull(bare.preset());
    assertNull(bare.device());
    assertNull(bare.denoise());
  }

  @Test
  void aRelativeJobFolderIsRefused() {
    IllegalArgumentException e = assertThrows(IllegalArgumentException.class,
        () -> new RenderRequest(Paths.get("jobs", "a"), SCENE, null, null, null));
    assertTrue(e.getMessage().contains("job"), e.getMessage());
    assertThrows(IllegalArgumentException.class, () -> new RenderRequest(Paths.get(""), SCENE, null, null, null));
    assertThrows(IllegalArgumentException.class, () -> new RenderRequest(null, SCENE, null, null, null));
  }

  @Test
  void aSceneThatIsNotABareFileNameIsRefused() {
    for (String scene : new String[] {"sub/scene.json", "sub\\scene.json", "/abs/scene.json", "C:\\jobs\\scene.json",
        "..\\scene.json", "../scene.json", "", null}) {
      IllegalArgumentException e = assertThrows(IllegalArgumentException.class,
          () -> new RenderRequest(absolute("job"), scene, null, null, null), String.valueOf(scene));
      assertTrue(e.getMessage().contains("scene"), e.getMessage());
    }
  }

  @Test
  void aPresetOrDeviceThatTheProtocolDoesNotKnowIsRefused() {
    for (String preset : new String[] {"custom", "Draft", "", "ultra"}) {
      IllegalArgumentException e = assertThrows(IllegalArgumentException.class,
          () -> new RenderRequest(absolute("job"), SCENE, preset, null, null), preset);
      assertTrue(e.getMessage().contains("preset"), e.getMessage());
    }
    for (String device : new String[] {"tpu", "GPU", "", "cuda"}) {
      IllegalArgumentException e = assertThrows(IllegalArgumentException.class,
          () -> new RenderRequest(absolute("job"), SCENE, null, device, null), device);
      assertTrue(e.getMessage().contains("device"), e.getMessage());
    }
  }
}
