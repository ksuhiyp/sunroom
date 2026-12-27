// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertInstanceOf;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.IOException;
import java.io.StringWriter;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import sh3dgpu.exporter.JsonWriter;
import sh3dgpu.sidecar.RendererMessages.Done;
import sh3dgpu.sidecar.RendererMessages.Frame;
import sh3dgpu.sidecar.RendererMessages.Hello;
import sh3dgpu.sidecar.RendererMessages.RendererError;
import sh3dgpu.sidecar.RendererMessages.Status;
import sh3dgpu.sidecar.RendererMessages.TexturesReduced;
import sh3dgpu.sidecar.RendererMessages.Toned;
import sh3dgpu.sidecar.RendererMessages.Unknown;

class RendererMessagesTest {
  /** The example of docs/protocol-v1.md section 3.1, verbatim. */
  private static final String HELLO = "{\"type\": \"hello\", \"protocol\": 1, \"renderer\": \"0.1.0\", "
      + "\"luxcore\": \"2.10.1\", \"devices\": [{\"name\": \"NVIDIA GeForce RTX 3070 Ti\", \"type\": \"CUDA_GPU\", "
      + "\"vramMB\": 8191, \"driver\": \"621.01\"}], \"optix\": false, \"notes\": []}";
  /**
   * The example of docs/protocol-v1.md section 3.4 as a Phase 1 renderer wrote it: without {@code sceneReused} and
   * {@code times.start_s}, which a client must read as false and null.
   */
  private static final String DONE = "{\"type\": \"done\", \"images\": {\"png\": \"C:\\\\jobs\\\\a\\\\final.png\", "
      + "\"exr\": \"C:\\\\jobs\\\\a\\\\final.exr\"}, \"stopped\": false, \"device\": \"gpu\", "
      + "\"deviceName\": \"NVIDIA GeForce RTX 3070 Ti\", \"samples\": 160, \"times\": {\"load_s\": 0.014, "
      + "\"firstSample_s\": 0.268, \"render_s\": 0.514, \"denoise_s\": 0.061}, \"vramPeakMB\": 2957, \"notes\": []}";
  private static final String STATUS = q("{'type': 'status', 'phase': 'preparing-gpu', 'elapsed_s': 12.345}");
  private static final String FRAME = q("{'type': 'frame', 'image': 'C:\\\\jobs\\\\a\\\\preview.png', 'seq': 3, "
      + "'samples': 24, 'target': 160, 'progress': 15, 'elapsed_s': 2.9}");
  private static final String ERROR = q("{'type': 'error', 'code': 'out-of-memory', "
      + "'message': 'CUDA_ERROR_OUT_OF_MEMORY while building the scene'}");
  /** The example of docs/protocol-v1.md section 3.6, verbatim (renderer 0.2.0). */
  private static final String TONED = "{\"type\": \"toned\", \"job\": \"C:\\\\jobs\\\\a\", "
      + "\"image\": \"C:\\\\jobs\\\\a\\\\final.png\", \"exposure_EV\": 0.667, \"message\": null}";
  /** {@code done.exposure} of the example of docs/protocol-v1.md section 3.4 (renderer 0.2.0). */
  private static final Map<String, Object> EXPOSURE = exposure(0.667);

  private static final Object REMOVE = new Object();

  /** Single quotes stand for double quotes, so a JSON line stays readable in Java source. */
  private static String q(String json) {
    return json.replace('\'', '"');
  }

  /** A {@code done.exposure} object: tonemap auto, the example's automatic EV, and {@code exposureEv}. */
  private static Map<String, Object> exposure(Object exposureEv) {
    Map<String, Object> exposure = new LinkedHashMap<String, Object>();
    exposure.put("tonemap", "auto");
    exposure.put("auto_EV", -9.871);
    exposure.put("exposure_EV", exposureEv);
    return exposure;
  }

  /**
   * {@code json} with the value at {@code path} (String keys and Integer list indexes) replaced by
   * {@code replacement}, or the key removed when it is {@link #REMOVE}.
   */
  private static String modified(String json, Object replacement, Object... path) {
    try {
      Object root = JsonReader.parse(json);
      Object node = root;
      for (int i = 0; i < path.length - 1; i++) {
        node = path[i] instanceof Integer ? ((List<?>) node).get((Integer) path[i]) : ((Map<?, ?>) node).get(path[i]);
      }
      @SuppressWarnings("unchecked")
      Map<String, Object> parent = (Map<String, Object>) node;
      String key = (String) path[path.length - 1];
      if (replacement == REMOVE) {
        parent.remove(key);
      } else {
        parent.put(key, replacement);
      }
      StringWriter out = new StringWriter();
      JsonWriter.write(root, out);
      return out.toString();
    } catch (IOException e) {
      throw new AssertionError(e);
    }
  }

  private static void assertRefused(String line) {
    assertThrows(IllegalArgumentException.class, () -> RendererMessages.parse(line), "should refuse: " + line);
  }

  private static void assertRefusedWithout(String line, Object... path) {
    assertRefused(modified(line, REMOVE, path));
  }

  private static void assertRefusedWith(String line, Object replacement, Object... path) {
    assertRefused(modified(line, replacement, path));
  }

  @Test
  void parsesTheHelloExampleFieldForField() {
    Hello hello = assertInstanceOf(Hello.class, RendererMessages.parse(HELLO));
    assertEquals(1, hello.protocol());
    assertEquals("0.1.0", hello.renderer());
    assertEquals("2.10.1", hello.luxcore());
    assertEquals(1, hello.devices().size());
    assertEquals("NVIDIA GeForce RTX 3070 Ti", hello.devices().get(0).name());
    assertEquals(8191, hello.devices().get(0).vramMB());
    assertEquals("621.01", hello.devices().get(0).driver());
    assertFalse(hello.optix());
    assertTrue(hello.notes().isEmpty());
    assertTrue(hello.gpuAvailable());
  }

  @Test
  void theHellosDriverIsItsFirstGpusOrNull() {
    // P3-5 design section 5.2: the first GPU is the renderer's, and its driver is compared with the pin's floor.
    assertEquals("621.01", assertInstanceOf(Hello.class, RendererMessages.parse(HELLO)).driver());
    assertNull(assertInstanceOf(Hello.class, RendererMessages.parse(modified(HELLO, null, "devices", 0, "driver")))
        .driver());
    assertNull(assertInstanceOf(Hello.class, RendererMessages.parse(modified(HELLO, Collections.emptyList(),
        "devices"))).driver(), "no GPU: no driver");
  }

  @Test
  void parsesDriverTooOldWithTheDriverTheRendererSaw() {
    // Renderer 0.15.0 (BL-232): the GPU code needs a newer driver; driver is the one its probe saw, or null.
    RendererError error = assertInstanceOf(RendererError.class, RendererMessages.parse(q("{'type': 'error', "
        + "'code': 'driver-too-old', 'message': 'CUDA_ERROR_UNSUPPORTED_PTX_VERSION', 'driver': '566.36'}")));
    RendererError unknown = assertInstanceOf(RendererError.class, RendererMessages.parse(q("{'type': 'error', "
        + "'code': 'driver-too-old', 'message': 'CUDA_ERROR_UNSUPPORTED_PTX_VERSION', 'driver': null}")));

    assertEquals(RendererError.DRIVER_TOO_OLD, error.code());
    assertEquals("driver-too-old", error.rawCode());
    assertEquals("566.36", error.driver());
    assertTrue(error.endsJob());
    assertNull(unknown.driver());
    assertNull(((RendererError) RendererMessages.parse(ERROR)).driver(), "only driver-too-old names a driver");
  }

  @Test
  void aHelloWithoutAGpuSaysWhyAndIsNotGpuAvailable() {
    String line = q("{'type':'hello','protocol':1,'renderer':'0.1.0','luxcore':'2.10.1','devices':[],'optix':false,"
        + "'notes':['no CUDA GPU found: renders will use the CPU','OptiX is off']}");
    Hello hello = assertInstanceOf(Hello.class, RendererMessages.parse(line));
    assertTrue(hello.devices().isEmpty());
    assertFalse(hello.gpuAvailable());
    assertEquals(Arrays.asList("no CUDA GPU found: renders will use the CPU", "OptiX is off"), hello.notes());
  }

  @Test
  void aNullOrMissingDriverIsNull() {
    Hello nullDriver = (Hello) RendererMessages.parse(modified(HELLO, null, "devices", 0, "driver"));
    assertNull(nullDriver.devices().get(0).driver());
    Hello noDriver = (Hello) RendererMessages.parse(modified(HELLO, REMOVE, "devices", 0, "driver"));
    assertNull(noDriver.devices().get(0).driver());
    assertTrue(noDriver.gpuAvailable());
  }

  @Test
  void aHelloOfAnotherProtocolVersionIsStillAHello() {
    assertEquals(2, ((Hello) RendererMessages.parse(modified(HELLO, 2L, "protocol"))).protocol());
  }

  @Test
  void parsesStatus() {
    Status status = assertInstanceOf(Status.class, RendererMessages.parse(STATUS));
    assertEquals("preparing-gpu", status.phase());
    assertEquals(12.345, status.elapsedS(), 0.0);
    for (String phase : new String[] {"loading", "reusing", "preparing-gpu", "rendering"}) {
      assertEquals(phase, ((Status) RendererMessages.parse(modified(STATUS, phase, "phase"))).phase());
    }
    // A whole number of seconds is still a number.
    assertEquals(0.0, ((Status) RendererMessages.parse(modified(STATUS, 0L, "elapsed_s"))).elapsedS(), 0.0);
  }

  @Test
  void parsesFrame() {
    Frame frame = assertInstanceOf(Frame.class, RendererMessages.parse(FRAME));
    assertEquals(Paths.get("C:\\jobs\\a\\preview.png"), frame.image());
    assertEquals(3, frame.seq());
    assertEquals(24, frame.samples());
    assertEquals(160, frame.target());
    assertEquals(15, frame.progress());
    assertEquals(2.9, frame.elapsedS(), 0.0);
  }

  @Test
  void aFrameWithNoSampleHaltHasTargetZero() {
    Frame frame = (Frame) RendererMessages.parse(modified(modified(FRAME, 0L, "target"), 0L, "progress"));
    assertEquals(0, frame.target());
    assertEquals(0, frame.progress());
    assertEquals(24, frame.samples());
  }

  @Test
  void parsesTheDoneExampleFieldForField() {
    Done done = assertInstanceOf(Done.class, RendererMessages.parse(DONE));
    assertEquals(Paths.get("C:\\jobs\\a\\final.png"), done.png());
    assertEquals(Paths.get("C:\\jobs\\a\\final.exr"), done.exr());
    assertFalse(done.stopped());
    assertEquals("gpu", done.device());
    assertEquals("NVIDIA GeForce RTX 3070 Ti", done.deviceName());
    assertEquals(160, done.samples());
    assertEquals(Double.valueOf(0.268), done.firstSampleS());
    assertEquals(0.014, done.loadS(), 0.0);
    assertEquals(0.514, done.renderS(), 0.0);
    assertEquals(0.061, done.denoiseS(), 0.0);
    assertEquals(Integer.valueOf(2957), done.vramPeakMB());
    assertTrue(done.notes().isEmpty());
  }

  @Test
  void aStoppedCpuJobHasNullFirstSampleAndNullVramPeak() {
    String line = modified(modified(modified(modified(modified(modified(DONE, true, "stopped"), "cpu", "device"),
        0L, "samples"), null, "times", "firstSample_s"), null, "vramPeakMB"),
        Arrays.asList("stopped: not denoised", "no CUDA GPU found: rendered on the CPU"), "notes");
    Done done = assertInstanceOf(Done.class, RendererMessages.parse(line));
    assertTrue(done.stopped());
    assertEquals("cpu", done.device());
    assertEquals(0, done.samples());
    assertNull(done.firstSampleS());
    assertNull(done.vramPeakMB());
    assertEquals(Arrays.asList("stopped: not denoised", "no CUDA GPU found: rendered on the CPU"), done.notes());
  }

  @Test
  void aMissingFirstSampleOrVramPeakCountsAsNull() {
    Done done = (Done) RendererMessages.parse(
        modified(modified(DONE, REMOVE, "times", "firstSample_s"), REMOVE, "vramPeakMB"));
    assertNull(done.firstSampleS());
    assertNull(done.vramPeakMB());
  }

  @Test
  void aDoneFromAnOlderRendererHasNoReusedSceneAndNoStartTime() {
    Done done = assertInstanceOf(Done.class, RendererMessages.parse(DONE));
    assertFalse(done.sceneReused());
    assertNull(done.startS());
    Done explicitNulls = (Done) RendererMessages.parse(modified(modified(DONE, null, "sceneReused"), null, "times",
        "start_s"));
    assertFalse(explicitNulls.sceneReused());
    assertNull(explicitNulls.startS());
  }

  @Test
  @Tag("AC-40-2")
  void AC_40_2_aDoneReportsAReusedSceneAndTheTimeInsideStart() {
    Done done = (Done) RendererMessages.parse(modified(modified(DONE, true, "sceneReused"), 1.5, "times", "start_s"));
    assertTrue(done.sceneReused());
    assertEquals(Double.valueOf(1.5), done.startS());
    assertEquals(0.014, done.loadS(), 0.0, "the other times are read as before");
    assertEquals(0.514, done.renderS(), 0.0);
    // 0 is a whole number of seconds, and a job that built its scene says false.
    Done notReused = (Done) RendererMessages.parse(modified(modified(DONE, false, "sceneReused"), 0L, "times",
        "start_s"));
    assertFalse(notReused.sceneReused());
    assertEquals(Double.valueOf(0.0), notReused.startS());
  }

  @Test
  @Tag("AC-31-2")
  void AC_31_2_aFrameSaysWhichExposureItsPreviewHas() {
    Frame frame = (Frame) RendererMessages.parse(modified(FRAME, 0.667, "exposure_EV"));
    assertEquals(Double.valueOf(0.667), frame.exposureEv());
    assertEquals(Double.valueOf(-1.0), ((Frame) RendererMessages.parse(modified(FRAME, -1L, "exposure_EV")))
        .exposureEv(), "a whole number of EV is still a number");
    assertEquals(24, frame.samples(), "the other fields are read as before");
  }

  @Test
  void aFrameOfAnOlderRendererHasNoExposure() {
    assertNull(((Frame) RendererMessages.parse(FRAME)).exposureEv());
    assertNull(((Frame) RendererMessages.parse(modified(FRAME, null, "exposure_EV"))).exposureEv());
  }

  @Test
  @Tag("AC-31-2")
  void AC_31_2_aDoneSaysWhichExposureFinalPngHas() {
    Done done = (Done) RendererMessages.parse(modified(DONE, EXPOSURE, "exposure"));
    assertEquals(Double.valueOf(0.667), done.exposureEv());
    Done whole = (Done) RendererMessages.parse(modified(DONE, exposure(0L), "exposure"));
    assertEquals(Double.valueOf(0.0), whole.exposureEv());
    assertEquals(160, done.samples(), "the other fields are read as before");
  }

  @Test
  void aDoneOfAnOlderRendererHasNoExposure() {
    assertNull(((Done) RendererMessages.parse(DONE)).exposureEv());
    assertNull(((Done) RendererMessages.parse(modified(DONE, null, "exposure"))).exposureEv());
  }

  @Test
  @Tag("AC-31-2")
  void AC_31_2_parsesTheTonedExampleFieldForField() {
    Toned toned = assertInstanceOf(Toned.class, RendererMessages.parse(TONED));
    assertEquals(Paths.get("C:\\jobs\\a"), toned.job());
    assertEquals(Paths.get("C:\\jobs\\a\\final.png"), toned.image());
    assertEquals(0.667, toned.exposureEv(), 0.0);
    assertNull(toned.message());
  }

  @Test
  @Tag("AC-31-2")
  void AC_31_2_aTonedWithoutAnImageSaysWhy() {
    String gone = "C:\\jobs\\a could not be re-toned: FileNotFoundException: final.npz";
    Toned toned = (Toned) RendererMessages.parse(modified(modified(TONED, null, "image"), gone, "message"));
    assertNull(toned.image());
    assertEquals(gone, toned.message());
    assertEquals(Paths.get("C:\\jobs\\a"), toned.job());
    assertEquals(0.667, toned.exposureEv(), 0.0);
    // Left out counts as null, as for every field the protocol marks "or null".
    Toned bare = (Toned) RendererMessages.parse(modified(modified(TONED, REMOVE, "image"), REMOVE, "message"));
    assertNull(bare.image());
    assertNull(bare.message());
  }

  @Test
  void aTonedNeedsItsJobAndExposureOfTheRightTypes() {
    assertRefusedWithout(TONED, "job");
    assertRefusedWithout(TONED, "exposure_EV");
    for (Object bad : new Object[] {1L, true, Collections.emptyList(), null}) {
      assertRefusedWith(TONED, bad, "job");
    }
    for (Object bad : new Object[] {"0.667", true, Collections.emptyList(), null}) {
      assertRefusedWith(TONED, bad, "exposure_EV");
    }
    for (Object bad : new Object[] {1L, false, Collections.emptyList()}) {
      assertRefusedWith(TONED, bad, "image");
      assertRefusedWith(TONED, bad, "message");
    }
    assertRefusedWith(TONED, "a\u0000b", "image");
  }

  @Test
  void theNewFieldsOfFrameAndDoneMustBeNumbersWhenPresent() {
    for (Object bad : new Object[] {"0.667", true, Collections.emptyList()}) {
      assertRefusedWith(FRAME, bad, "exposure_EV");
      assertRefusedWith(DONE, exposure(bad), "exposure");
    }
    assertRefusedWith(DONE, exposure(null), "exposure");
    assertRefusedWith(DONE, "auto", "exposure");
    assertRefusedWith(DONE, Collections.emptyMap(), "exposure");
  }

  @Test
  @Tag("AC-31-2")
  void AC_31_2_aToneIsOneLineNamingTheJobAsTheRenderDoes() {
    Path job = Paths.get(System.getProperty("java.io.tmpdir")).toAbsolutePath().resolve("Maison d'\u00e9t\u00e9")
        .resolve("j\u00f6b \u03a9 1");
    String line = RendererMessages.toneLine(job, 2 / 3.0);
    String render = new RenderRequest(job, "scene.sh3d_render.json", null, null, null).toLine();

    assertTrue(line.endsWith("\n"));
    assertEquals(line.length() - 1, line.indexOf('\n'), "one line");
    Map<?, ?> tone = (Map<?, ?>) JsonReader.parse(line);
    assertEquals(Arrays.asList("type", "job", "exposure_EV"), Arrays.asList(tone.keySet().toArray()));
    assertEquals("tone", tone.get("type"));
    assertEquals(job.toString(), tone.get("job"), "non-ASCII characters as they are");
    assertEquals(((Map<?, ?>) JsonReader.parse(render)).get("job"), tone.get("job"),
        "the same job string as the render line: the renderer matches the running job by it");
    assertEquals(2 / 3.0, ((Number) tone.get("exposure_EV")).doubleValue(), 0.0, "the value as it is, not rounded");
  }

  @Test
  void aToneTheRendererWouldRefuseCannotBeWritten() {
    Path job = Paths.get(System.getProperty("java.io.tmpdir")).toAbsolutePath().resolve("a");
    assertThrows(IllegalArgumentException.class, () -> RendererMessages.toneLine(Paths.get("relative"), 0));
    assertThrows(IllegalArgumentException.class, () -> RendererMessages.toneLine(null, 0));
    for (double bad : new double[] {Double.NaN, Double.POSITIVE_INFINITY, 20.001, -20.001}) {
      assertThrows(IllegalArgumentException.class, () -> RendererMessages.toneLine(job, bad), "EV " + bad);
    }
    RendererMessages.toneLine(job, 20);   // the schema's range, both ends included
    RendererMessages.toneLine(job, -20);
  }

  @Test
  void parsesAnErrorAndNormalisesItsCode() {
    RendererError oom = assertInstanceOf(RendererError.class, RendererMessages.parse(ERROR));
    assertEquals("out-of-memory", oom.code());
    assertEquals("out-of-memory", oom.rawCode());
    assertEquals("CUDA_ERROR_OUT_OF_MEMORY while building the scene", oom.message());
    assertTrue(oom.endsJob());

    // The code list can grow: an unknown code is an internal error, and the raw code stays for the log.
    RendererError unknown = (RendererError) RendererMessages.parse(modified(ERROR, "gpu-on-fire", "code"));
    assertEquals("internal", unknown.code());
    assertEquals("gpu-on-fire", unknown.rawCode());
    assertTrue(unknown.endsJob());
  }

  @Test
  void onlyBusyAndBadMessageLeaveTheRunningJobAlone() {
    for (String code : new String[] {"busy", "bad-message"}) {
      RendererError error = (RendererError) RendererMessages.parse(modified(ERROR, code, "code"));
      assertEquals(code, error.code());
      assertFalse(error.endsJob(), code);
    }
    for (String code : new String[] {"out-of-memory", "no-device", "bad-scene", "internal", "Busy", "",
        "gpu-on-fire"}) {
      assertTrue(((RendererError) RendererMessages.parse(modified(ERROR, code, "code"))).endsJob(), code);
    }
  }

  @Test
  void aConstructedErrorNormalisesItsCodeToo() {
    assertEquals("internal", new RendererError("nope", "nope", "m").code());
    assertEquals("busy", new RendererError("busy", "busy", "m").code());
    assertFalse(new RendererError("busy", "busy", "m").endsJob());
  }

  /** The {@code too-large} example of docs/protocol-v1.md section 3.5, verbatim. */
  private static final String TOO_LARGE = "{\"type\": \"error\", \"code\": \"too-large\", \"message\": "
      + "\"the job needs 8300 MB of GPU memory and 6656 MB is free (1210 MB in use by other programs): "
      + "7120 x 5340 would fit\", \"needMB\": 8300, \"freeMB\": 6656, \"othersMB\": 1210, "
      + "\"fits\": {\"width\": 7120, \"height\": 5340}, \"part\": \"image\"}";

  @Test
  @Tag("AC-09-2")
  void parsesTooLargeWithItsFields() {
    RendererError error = assertInstanceOf(RendererError.class, RendererMessages.parse(TOO_LARGE));
    assertEquals(RendererError.TOO_LARGE, error.code());
    assertEquals("too-large", error.rawCode());
    assertTrue(error.endsJob());
    assertEquals(Integer.valueOf(8300), error.needMB());
    assertEquals(Integer.valueOf(6656), error.freeMB());
    assertEquals(Integer.valueOf(1210), error.othersMB());
    assertArrayEquals(new int[] {7120, 5340}, error.fits());
    assertEquals("image", error.part());
    assertNull(error.memory());
    for (String field : new String[] {"needMB", "freeMB", "othersMB", "part"}) {
      assertRefusedWithout(TOO_LARGE, field);
    }
    assertRefusedWithout(TOO_LARGE, "fits", "height");
    assertRefusedWith(TOO_LARGE, "8300", "needMB");
    assertRefusedWith(TOO_LARGE, "7120 x 5340", "fits");
  }

  @Test
  void parsesTooLargeForTheHomeWithNoSize() {
    RendererError error = (RendererError) RendererMessages.parse(
        modified(modified(TOO_LARGE, null, "fits"), "home", "part"));
    assertNull(error.fits());
    assertEquals("home", error.part());
    assertEquals(Integer.valueOf(8300), error.needMB());
  }

  @Test
  void anErrorOfAnotherCodeHasNoTooLargeFields() {
    RendererError error = (RendererError) RendererMessages.parse(modified(TOO_LARGE, "internal", "code"));
    assertNull(error.needMB());
    assertNull(error.freeMB());
    assertNull(error.othersMB());
    assertNull(error.fits());
    assertNull(error.part());
    assertNull(error.memory());
  }

  @Test
  void outOfMemoryWithoutMemoryReadsAsGpu() {
    assertEquals("gpu", ((RendererError) RendererMessages.parse(ERROR)).memory());
    assertEquals("gpu", ((RendererError) RendererMessages.parse(modified(ERROR, null, "memory"))).memory());
    assertEquals("gpu",
        new RendererError(RendererError.OUT_OF_MEMORY, RendererError.OUT_OF_MEMORY, "m").memory());
  }

  @Test
  void parsesHostOutOfMemory() {
    RendererError error = (RendererError) RendererMessages.parse(modified(ERROR, "host", "memory"));
    assertEquals("host", error.memory());
    assertRefusedWith(ERROR, 1L, "memory");
  }

  @Test
  void parsesTexturesReduced() {
    Map<String, Object> reduced = new LinkedHashMap<String, Object>();
    reduced.put("count", 3L);
    reduced.put("of", 48L);
    reduced.put("largestFrom", 8192L);
    reduced.put("largestTo", 2048L);
    reduced.put("savedMB", 720L);
    String line = modified(DONE, reduced, "texturesReduced");
    Done done = (Done) RendererMessages.parse(line);
    TexturesReduced textures = done.texturesReduced();
    assertEquals(3, textures.count());
    assertEquals(48, textures.of());
    assertEquals(8192, textures.largestFrom());
    assertEquals(2048, textures.largestTo());
    assertEquals(720, textures.savedMB());
    for (String field : reduced.keySet()) {
      assertRefusedWithout(line, "texturesReduced", field);
    }
  }

  @Test
  void aDoneWithoutTexturesReducedHasNull() {
    assertNull(((Done) RendererMessages.parse(DONE)).texturesReduced());
    assertNull(((Done) RendererMessages.parse(modified(DONE, null, "texturesReduced"))).texturesReduced());
  }

  @Test
  @Tag("AC-07-1")
  void stoppingAndFinishingAreKnownPhases() {
    assertEquals("stopping", Status.STOPPING);
    assertEquals("finishing", Status.FINISHING);
    for (String phase : new String[] {Status.STOPPING, Status.FINISHING}) {
      assertEquals(phase, ((Status) RendererMessages.parse(modified(STATUS, phase, "phase"))).phase());
    }
  }

  @Test
  @Tag("AC-07-1")
  void parsesStopWithin() {
    assertNull(((Status) RendererMessages.parse(STATUS)).stopWithinS());
    Status first = (Status) RendererMessages.parse(modified(STATUS, 4.125, "stopWithin_s"));
    assertEquals(Double.valueOf(4.125), first.stopWithinS());
    assertEquals(Double.valueOf(3.0),
        ((Status) RendererMessages.parse(modified(STATUS, 3L, "stopWithin_s"))).stopWithinS());
    assertRefusedWith(STATUS, "4", "stopWithin_s");
  }

  @Test
  void anUnknownTypeIsUnknownAndItsFieldsAreIgnored() {
    Unknown unknown = assertInstanceOf(Unknown.class,
        RendererMessages.parse(q("{'type':'telemetry','gpuTempC':61,'nested':{'a':[1,2]}}")));
    assertEquals("telemetry", unknown.type());
    // Even a type that looks like a message but is not one of the seven: nothing is required of it.
    assertEquals("render", ((Unknown) RendererMessages.parse(q("{'type':'render'}"))).type());
  }

  @Test
  void unknownFieldsOfKnownTypesAreIgnored() {
    assertInstanceOf(Hello.class, RendererMessages.parse(modified(HELLO, "x", "futureField")));
    assertInstanceOf(Status.class, RendererMessages.parse(modified(STATUS, 1L, "futureField")));
    assertInstanceOf(Frame.class, RendererMessages.parse(modified(FRAME, true, "futureField")));
    assertInstanceOf(Done.class, RendererMessages.parse(modified(DONE, Collections.emptyList(), "futureField")));
    assertInstanceOf(Done.class, RendererMessages.parse(modified(DONE, 1L, "times", "futureField")));
    assertInstanceOf(RendererError.class, RendererMessages.parse(modified(ERROR, null, "futureField")));
    assertInstanceOf(Toned.class, RendererMessages.parse(modified(TONED, 1L, "futureField")));
    assertInstanceOf(Done.class, RendererMessages.parse(modified(modified(DONE, EXPOSURE, "exposure"), 1L,
        "exposure", "futureField")));
  }

  @Test
  void jsonEscapedNonAsciiTextDecodes() {
    // How the renderer writes the job folder "j\u00f6b \u03a9 1": ASCII only, escaped.
    String line = q("{'type':'frame','image':'C:\\\\jobs\\\\j\\u00f6b \\u03a9 1\\\\preview.png','seq':1,'samples':1,"
        + "'target':8,'progress':12,'elapsed_s':1.0}");
    assertTrue(line.contains("\\u00f6"), "the test line is meant to carry the escapes");
    Frame frame = (Frame) RendererMessages.parse(line);
    assertEquals(Paths.get("C:\\jobs\\j\u00f6b \u03a9 1\\preview.png"), frame.image());

    RendererError error = (RendererError) RendererMessages.parse(
        q("{'type':'error','code':'bad-scene','message':'cannot read j\\u00f6b \\u03a9 1'}"));
    assertEquals("cannot read j\u00f6b \u03a9 1", error.message());
  }

  @Test
  void stopAndByeAreOneLineMessages() {
    assertEquals("{\"type\":\"stop\"}\n", RendererMessages.STOP_LINE);
    assertEquals("{\"type\":\"bye\"}\n", RendererMessages.BYE_LINE);
    assertEquals(Collections.singletonMap("type", "stop"), JsonReader.parse(RendererMessages.STOP_LINE));
    assertEquals(Collections.singletonMap("type", "bye"), JsonReader.parse(RendererMessages.BYE_LINE));
  }

  @Test
  void aLineThatIsNotJsonThrowsAndNamesTheOffset() {
    IllegalArgumentException e = assertThrows(IllegalArgumentException.class, () -> RendererMessages.parse("not json"));
    assertTrue(e.getMessage().contains("offset 0"), e.getMessage());
    assertRefused("");
    assertRefused("   ");
    assertRefused("{'type':'hello'}");
  }

  @Test
  void aTruncatedLineThrows() {
    for (String full : new String[] {HELLO, DONE, STATUS, FRAME, ERROR, TONED}) {
      for (int cut = 0; cut < full.length(); cut++) {
        String truncated = full.substring(0, cut);
        assertThrows(IllegalArgumentException.class, () -> RendererMessages.parse(truncated), "cut at " + cut);
      }
    }
    IllegalArgumentException e = assertThrows(IllegalArgumentException.class,
        () -> RendererMessages.parse(DONE.substring(0, 40)));
    assertTrue(e.getMessage().contains("offset 40"), e.getMessage());
  }

  @Test
  void validJsonThatIsNotAMessageThrowsIllegalArgument() {
    assertRefused(null);
    for (String line : new String[] {"[]", "[{\"type\":\"hello\"}]", "5", "null", "true", "\"hello\"", "{}",
        "{\"protocol\":1}", "{\"type\":1}", "{\"type\":null}", "{\"type\":true}", "{\"type\":[\"hello\"]}",
        "{\"type\":{}}"}) {
      assertRefused(line);
    }
  }

  @Test
  void everyDocumentedFieldOfAKnownTypeIsRequired() {
    for (String key : new String[] {"protocol", "renderer", "luxcore", "devices", "optix", "notes"}) {
      assertRefusedWithout(HELLO, key);
    }
    for (String key : new String[] {"name", "vramMB"}) {
      assertRefusedWithout(HELLO, "devices", 0, key);
    }
    for (String key : new String[] {"phase", "elapsed_s"}) {
      assertRefusedWithout(STATUS, key);
    }
    for (String key : new String[] {"image", "seq", "samples", "target", "progress", "elapsed_s"}) {
      assertRefusedWithout(FRAME, key);
    }
    for (String key : new String[] {"images", "stopped", "device", "deviceName", "samples", "times", "notes"}) {
      assertRefusedWithout(DONE, key);
    }
    for (String key : new String[] {"png", "exr"}) {
      assertRefusedWithout(DONE, "images", key);
    }
    for (String key : new String[] {"load_s", "render_s", "denoise_s"}) {
      assertRefusedWithout(DONE, "times", key);
    }
    for (String key : new String[] {"code", "message"}) {
      assertRefusedWithout(ERROR, key);
    }
  }

  @Test
  void aFieldOfTheWrongTypeThrowsIllegalArgumentNeverClassCast() {
    Object[] notAString = {1L, 1.5, true, null, Collections.emptyList()};
    Object[] notAnInteger = {"1", 1.5, true, null, Collections.emptyList(), 99999999999L};
    Object[] notANumber = {"1", true, null, Collections.emptyList()};
    Object[] notABoolean = {"false", 0L, null, Collections.emptyList()};
    Object[] notAList = {"x", 1L, null, Collections.singletonMap("a", "b")};
    Object[] notAnObject = {"x", 1L, null, Collections.emptyList()};
    Object[] notAListOfStrings = {Arrays.asList("ok", 1L), Arrays.asList("ok", null)};

    for (Object bad : notAnInteger) {
      assertRefusedWith(HELLO, bad, "protocol");
      assertRefusedWith(HELLO, bad, "devices", 0, "vramMB");
      assertRefusedWith(FRAME, bad, "seq");
      assertRefusedWith(FRAME, bad, "samples");
      assertRefusedWith(FRAME, bad, "target");
      assertRefusedWith(FRAME, bad, "progress");
      assertRefusedWith(DONE, bad, "samples");
      if (bad != null) { // vramPeakMB may be null
        assertRefusedWith(DONE, bad, "vramPeakMB");
      }
    }
    for (Object bad : notAString) {
      assertRefusedWith(HELLO, bad, "renderer");
      assertRefusedWith(HELLO, bad, "luxcore");
      assertRefusedWith(HELLO, bad, "devices", 0, "name");
      if (bad != null) { // driver may be null
        assertRefusedWith(HELLO, bad, "devices", 0, "driver");
      }
      assertRefusedWith(STATUS, bad, "phase");
      assertRefusedWith(FRAME, bad, "image");
      assertRefusedWith(DONE, bad, "images", "png");
      assertRefusedWith(DONE, bad, "images", "exr");
      assertRefusedWith(DONE, bad, "device");
      assertRefusedWith(DONE, bad, "deviceName");
      assertRefusedWith(ERROR, bad, "code");
      assertRefusedWith(ERROR, bad, "message");
    }
    for (Object bad : notANumber) {
      assertRefusedWith(STATUS, bad, "elapsed_s");
      assertRefusedWith(FRAME, bad, "elapsed_s");
      assertRefusedWith(DONE, bad, "times", "load_s");
      assertRefusedWith(DONE, bad, "times", "render_s");
      assertRefusedWith(DONE, bad, "times", "denoise_s");
      if (bad != null) { // firstSample_s and start_s may be null
        assertRefusedWith(DONE, bad, "times", "firstSample_s");
        assertRefusedWith(DONE, bad, "times", "start_s");
      }
    }
    for (Object bad : notABoolean) {
      assertRefusedWith(HELLO, bad, "optix");
      assertRefusedWith(DONE, bad, "stopped");
      if (bad != null) { // sceneReused may be null
        assertRefusedWith(DONE, bad, "sceneReused");
      }
    }
    for (Object bad : notAList) {
      assertRefusedWith(HELLO, bad, "devices");
      assertRefusedWith(HELLO, bad, "notes");
      assertRefusedWith(DONE, bad, "notes");
    }
    for (Object bad : notAnObject) {
      assertRefusedWith(DONE, bad, "images");
      assertRefusedWith(DONE, bad, "times");
    }
    for (Object bad : notAListOfStrings) {
      assertRefusedWith(HELLO, bad, "notes");
      assertRefusedWith(DONE, bad, "notes");
    }
    assertRefusedWith(HELLO, Arrays.asList(1L), "devices");
    assertRefusedWith(HELLO, Arrays.asList((Object) null), "devices");
  }

  @Test
  void aPathThatTheFileSystemRefusesThrowsAndNamesTheField() {
    IllegalArgumentException e = assertThrows(IllegalArgumentException.class,
        () -> RendererMessages.parse(modified(FRAME, "a\u0000b", "image")));
    assertTrue(e.getMessage().contains("image"), e.getMessage());
  }

  @Test
  void theListsOfAMessageCannotBeChanged() {
    Hello hello = (Hello) RendererMessages.parse(HELLO);
    assertNotNull(hello.devices());
    assertThrows(UnsupportedOperationException.class, () -> hello.devices().clear());
    assertThrows(UnsupportedOperationException.class, () -> hello.notes().add("x"));
    Done done = (Done) RendererMessages.parse(DONE);
    assertThrows(UnsupportedOperationException.class, () -> done.notes().add("x"));
  }
}
