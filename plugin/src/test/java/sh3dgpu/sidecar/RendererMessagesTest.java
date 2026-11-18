// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertInstanceOf;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.IOException;
import java.io.StringWriter;
import java.nio.file.Paths;
import java.util.Arrays;
import java.util.Collections;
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

  private static final Object REMOVE = new Object();

  /** Single quotes stand for double quotes, so a JSON line stays readable in Java source. */
  private static String q(String json) {
    return json.replace('\'', '"');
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

  @Test
  void anUnknownTypeIsUnknownAndItsFieldsAreIgnored() {
    Unknown unknown = assertInstanceOf(Unknown.class,
        RendererMessages.parse(q("{'type':'telemetry','gpuTempC':61,'nested':{'a':[1,2]}}")));
    assertEquals("telemetry", unknown.type());
    // Even a type that looks like a message but is not one of the six: nothing is required of it.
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
    for (String full : new String[] {HELLO, DONE, STATUS, FRAME, ERROR}) {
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
