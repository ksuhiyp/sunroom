// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assertions.fail;
import static sh3dgpu.sidecar.JobOutcome.Kind.CRASHED;
import static sh3dgpu.sidecar.JobOutcome.Kind.DONE;
import static sh3dgpu.sidecar.JobOutcome.Kind.ERROR;
import static sh3dgpu.sidecar.JobOutcome.Kind.FINISH_TIMEOUT;
import static sh3dgpu.sidecar.JobOutcome.Kind.STOP_TIMEOUT;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Properties;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import java.util.function.BooleanSupplier;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import sh3dgpu.exporter.ExportConfig;
import sh3dgpu.sidecar.RendererMessages.Done;
import sh3dgpu.sidecar.RendererMessages.Frame;
import sh3dgpu.sidecar.RendererMessages.Hello;
import sh3dgpu.sidecar.RendererMessages.RendererError;
import sh3dgpu.sidecar.RendererMessages.Status;
import sh3dgpu.sidecar.RendererMessages.Toned;

/**
 * The renderer client against {@link FakeRenderer}, a JVM of its own per renderer process: one process per
 * session, reused; the job's messages in order and one {@code finished}; the busy slot; the start-up failures
 * (Review Focus 3); the crash rule (AC-09-1, TH-06) and the kill rule after {@code stop} and {@code bye} (AC-07-1,
 * Review Focus 5, TH-05); a non-ASCII job folder (Review Focus 4); the stop deadline per status (P3-3: the start-stop
 * deadline before rendering, TH-05 while rendering, the finish deadline after {@code stopping}, none after
 * {@code finishing}). Timed assertions start after the fake's JVM has started (its start-up takes about 0.5 s in WSL)
 * and use TH-05 and TH-06 from config/thresholds.json, or, for the stop deadlines, test timings of a few hundred ms
 * against the fake's {@value FakeRenderer#SLOW_MS} ms slow steps.
 */
class RendererClientTest {
  private static final String SCENE = "scene.sh3d_render.json";
  private static final long WAIT_S = 20;
  /** The plan's margin on the kill after TH-05. */
  private static final long KILL_MARGIN_MS = 500;
  private static long th05Ms;
  private static long th06Ms;

  @TempDir
  Path temp;

  private final List<RendererClient> clients = new ArrayList<RendererClient>();

  @BeforeAll
  static void readThresholds() throws IOException {
    JsonNode thresholds = new ObjectMapper()
        .readTree(new File(System.getProperty("sunroom.configDir"), "thresholds.json")).get("thresholds");
    th05Ms = seconds(thresholds.get("TH-05"));
    th06Ms = seconds(thresholds.get("TH-06"));
  }

  private static long seconds(JsonNode threshold) {
    assertEquals("s", threshold.get("unit").asText());
    return Math.round(threshold.get("value").doubleValue() * 1000);
  }

  @AfterEach
  void closeClients() {
    for (RendererClient client : clients) {
      client.close();
    }
  }

  /** The fake renderer as a command, exactly as a renderer is started. */
  static RendererCommand fake(String scenario) {
    return RendererCommand.of(Arrays.asList(Paths.get(System.getProperty("java.home"), "bin", "java").toString(),
        "-cp", System.getProperty("java.class.path"), "sh3dgpu.sidecar.FakeRenderer", scenario));
  }

  private RendererClient client(String scenario) {
    return client(fake(scenario), ClientTimings.from(ExportConfig.load()));
  }

  private RendererClient client(RendererCommand command, ClientTimings timings) {
    RendererClient client = new RendererClient(command, timings, log());
    clients.add(client);
    return client;
  }

  /** Short timings for the start-up failures; the hello timeout is the one that matters. */
  private static ClientTimings shortTimings(long helloTimeoutMs) {
    return new ClientTimings(helloTimeoutMs, 500, 500);
  }

  /**
   * Test timings for the stop deadlines: hello 10 s, TH-06 500 ms, TH-05 {@code stopGraceMs}, and the start-stop and
   * finish deadlines {@code startStopMs} and {@code finishMs} whatever the job's size (bases only, margin 2, so a
   * {@code stopWithin_s} of s gives 2 s); the halt deadline after {@code rendering} is TH-05.
   */
  private static ClientTimings stopTimings(long stopGraceMs, long startStopMs, long finishMs) {
    return stopTimings(stopGraceMs, startStopMs, stopGraceMs, finishMs);
  }

  /**
   * As {@link #stopTimings(long, long, long)}, with the halt deadline after {@code rendering} the later of TH-05 and
   * {@code haltMs} (ruling R34), whatever the job's size; no nvidia-smi wait.
   */
  private static ClientTimings stopTimings(long stopGraceMs, long startStopMs, long haltMs, long finishMs) {
    return new ClientTimings(10_000, stopGraceMs, 500, startStopMs / 2000.0, 0, 0, 0, haltMs / 2000.0, 0,
        finishMs / 2000.0, 0, 2);
  }

  /** Writes a marker file of {@link FakeRenderer} into a job folder. */
  private static void mark(Path job, String marker, String text) throws IOException {
    Files.write(job.resolve(marker), text.getBytes(StandardCharsets.US_ASCII));
  }

  private Path log() {
    return temp.resolve("logs").resolve("renderer-stderr.log");
  }

  private String logText() throws IOException {
    return new String(Files.readAllBytes(log()), StandardCharsets.UTF_8);
  }

  /** A job folder holding a scene file, under a parent whose name has a space. */
  private Path jobFolder(String name) throws IOException {
    Path folder = Files.createDirectories(temp.resolve("Sunroom jobs").resolve(name));
    Files.write(folder.resolve(SCENE), "{}".getBytes(StandardCharsets.US_ASCII));
    return folder;
  }

  private static RenderRequest request(Path job, String preset) {
    return new RenderRequest(job, SCENE, preset, "auto", Boolean.TRUE);
  }

  private static RendererUnavailableException unavailable(CompletableFuture<Hello> hello) {
    ExecutionException failure = assertThrows(ExecutionException.class, () -> hello.get(WAIT_S, TimeUnit.SECONDS));
    assertTrue(failure.getCause() instanceof RendererUnavailableException, String.valueOf(failure.getCause()));
    return (RendererUnavailableException) failure.getCause();
  }

  private static long millisSince(long nanos, long earlierNanos) {
    return TimeUnit.NANOSECONDS.toMillis(nanos - earlierNanos);
  }

  /** Whether a process lives, through {@code ProcessHandle} (Java 9+, so by reflection: tests compile for 8). */
  private static boolean alive(long pid) throws ReflectiveOperationException {
    Class<?> handles = Class.forName("java.lang.ProcessHandle");
    Optional<?> handle = (Optional<?>) handles.getMethod("of", long.class).invoke(null, pid);
    return handle.isPresent() && (Boolean) handles.getMethod("isAlive").invoke(handle.get());
  }

  private static void awaitTrue(BooleanSupplier condition, String what) throws InterruptedException {
    long deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(WAIT_S);
    while (!condition.getAsBoolean()) {
      if (System.nanoTime() > deadline) {
        fail("Timed out waiting: " + what);
      }
      Thread.sleep(10);
    }
  }

  /** Records what a job's listener receives, in order, and on which threads. */
  static final class Recorder implements JobListener {
    final List<Object> events = new CopyOnWriteArrayList<Object>();
    final List<String> threads = new CopyOnWriteArrayList<String>();
    final CompletableFuture<Frame> firstFrame = new CompletableFuture<Frame>();
    final CompletableFuture<JobOutcome> finished = new CompletableFuture<JobOutcome>();
    final AtomicInteger finishedCalls = new AtomicInteger();
    /** When each phase's first status reached the listener. */
    final Map<String, Long> phaseNanos = new ConcurrentHashMap<String, Long>();
    volatile long finishedNanos;
    volatile long finishedMillis;

    @Override
    public void status(Status status) {
      phaseNanos.putIfAbsent(status.phase(), System.nanoTime());
      record(status);
    }

    @Override
    public void frame(Frame frame) {
      record(frame);
      firstFrame.complete(frame);
    }

    @Override
    public void finished(JobOutcome outcome) {
      finishedNanos = System.nanoTime();
      finishedMillis = System.currentTimeMillis();
      record(outcome);
      finishedCalls.incrementAndGet();
      finished.complete(outcome);
    }

    private void record(Object event) {
      events.add(event);
      threads.add(Thread.currentThread().getName());
    }

    JobOutcome await() throws Exception {
      return finished.get(WAIT_S, TimeUnit.SECONDS);
    }

    List<String> phases() {
      List<String> phases = new ArrayList<String>();
      for (Object event : events) {
        if (event instanceof Status) {
          phases.add(((Status) event).phase());
        }
      }
      return phases;
    }

    List<Frame> frames() {
      List<Frame> frames = new ArrayList<Frame>();
      for (Object event : events) {
        if (event instanceof Frame) {
          frames.add((Frame) event);
        }
      }
      return frames;
    }
  }

  @Test
  void aJobGivesStatusesThenFramesThenOneDoneAndTheProcessIsReused() throws Exception {
    RendererClient client = client("normal");
    Hello hello = client.hello().get(WAIT_S, TimeUnit.SECONDS);
    assertEquals(1, hello.protocol());
    assertEquals(FakeRenderer.GPU_NAME, hello.devices().get(0).name());
    long pid = client.pid().getAsLong();
    Path job = jobFolder("normal");
    Recorder recorder = new Recorder();

    RenderHandle handle = client.render(request(job, "draft"), "Home A", recorder);
    JobOutcome outcome = recorder.await();

    assertEquals(DONE, outcome.kind());
    Done done = outcome.done();
    assertFalse(done.stopped());
    assertEquals(job.resolve("final.png"), done.png());
    assertTrue(Files.isRegularFile(done.png()));
    assertNull(outcome.error());
    assertNull(outcome.exitCode());
    assertEquals(Arrays.asList(Status.LOADING, Status.RENDERING), recorder.phases());
    assertEquals(3, recorder.frames().size());
    for (int i = 0; i < 3; i++) {
      assertEquals(i + 1, recorder.frames().get(i).seq());
      assertEquals(job.resolve("preview.png"), recorder.frames().get(i).image());
    }
    assertEquals(6, recorder.events.size());
    assertTrue(recorder.events.get(0) instanceof Status, "a status first");
    assertSame(outcome, recorder.events.get(5), "the outcome last");
    for (String thread : recorder.threads) {
      assertTrue(thread.startsWith("Sunroom renderer"), "called on a client thread, not " + thread);
    }
    handle.stop();   // the job is over: nothing to stop

    assertEquals(hello.renderer(), client.hello().get(WAIT_S, TimeUnit.SECONDS).renderer());
    assertEquals(pid, client.pid().getAsLong(), "the second hello reuses the process");
    Recorder second = new Recorder();
    client.render(request(job, "draft"), "Home A", second);
    assertEquals(DONE, second.await().kind());
    assertEquals(pid, client.pid().getAsLong(), "the process stays up between jobs");
    assertEquals(1, recorder.finishedCalls.get());
    assertNull(client.busyOwner());
    assertTrue(logText().contains("FakeRenderer normal started"), "the renderer's stderr goes to the log");
  }

  @Test
  void aStopIsAnsweredWithAStoppedDoneWithinTH05AndBusyListenersFireOnStartAndEnd() throws Exception {
    RendererClient client = client("normal");
    List<String> ownersSeen = new CopyOnWriteArrayList<String>();
    List<String> busyThreads = new CopyOnWriteArrayList<String>();
    Runnable busyListener = () -> {
      ownersSeen.add(String.valueOf(client.busyOwner()));
      busyThreads.add(Thread.currentThread().getName());
    };
    client.addBusyListener(busyListener);
    Recorder first = new Recorder();

    RenderHandle handle = client.render(request(jobFolder("a"), "high"), "Maison d'été", first);
    first.firstFrame.get(WAIT_S, TimeUnit.SECONDS);
    long pid = client.pid().getAsLong();

    assertEquals("Maison d'été", client.busyOwner());
    RendererBusyException busy = assertThrows(RendererBusyException.class,
        () -> client.render(request(jobFolder("b"), "draft"), "Home B", new Recorder()));
    assertEquals("Maison d'été", busy.owner());
    assertTrue(busy.getMessage().contains("Maison d'été"), busy.getMessage());

    long stopAt = System.nanoTime();
    handle.stop();
    JobOutcome outcome = first.await();
    assertEquals(DONE, outcome.kind());
    assertTrue(outcome.done().stopped());
    assertTrue(outcome.done().notes().contains(FakeRenderer.STOPPED_NOTE));
    assertTrue(millisSince(first.finishedNanos, stopAt) <= th05Ms);
    awaitTrue(() -> ownersSeen.size() == 2, "the busy listener runs when the slot is freed");
    assertEquals(Arrays.asList("Maison d'été", "null"), ownersSeen, "once when taken, once when freed");
    for (String thread : busyThreads) {
      assertTrue(thread.startsWith("Sunroom renderer"), "called on a client thread, not " + thread);
    }

    client.removeBusyListener(busyListener);
    Recorder next = new Recorder();
    client.render(request(jobFolder("b"), "draft"), "Home B", next);
    assertEquals(DONE, next.await().kind());
    assertEquals(pid, client.pid().getAsLong(), "a stopped job leaves the process up");
    assertEquals(2, ownersSeen.size(), "a removed listener is not called");
  }

  @Test
  @Tag("AC-09-1")
  void AC_09_1_aCrashEndsTheJobWithinTH06() throws Exception {
    RendererClient client = client("crash-mid-render");
    client.hello().get(WAIT_S, TimeUnit.SECONDS);
    long firstPid = client.pid().getAsLong();
    Path job = jobFolder("crash");
    Recorder recorder = new Recorder();

    client.render(request(job, "standard"), "Home A", recorder);
    JobOutcome outcome = recorder.await();

    assertEquals(CRASHED, outcome.kind());
    assertEquals(Integer.valueOf(FakeRenderer.CRASH_EXIT), outcome.exitCode());
    long crashedAt = Long.parseLong(new String(Files.readAllBytes(job.resolve(FakeRenderer.CRASH_MARKER)),
        StandardCharsets.US_ASCII));
    long detectedMs = recorder.finishedMillis - crashedAt;
    assertTrue(detectedMs <= th06Ms, "crash reported " + detectedMs + " ms after the exit; TH-06 is " + th06Ms);
    assertEquals(2, recorder.frames().size());
    assertFalse(alive(firstPid));
    assertFalse(client.pid().isPresent(), "no process runs after the crash");
    assertNull(client.busyOwner());

    Recorder again = new Recorder();
    client.render(request(job, "draft"), "Home A", again);
    assertEquals(DONE, again.await().kind(), "the next render starts a new process and succeeds");
    assertNotEquals(firstPid, client.pid().getAsLong());
    assertEquals(1, recorder.finishedCalls.get());
  }

  @Test
  @Tag("AC-07-1")
  void AC_07_1_aStopThatIsNotHonouredKillsTheRendererAtTheHaltDeadline() throws Exception {   // ruling R34
    RendererClient client = client("ignore-stop");
    Recorder recorder = new Recorder();
    RenderRequest job = request(jobFolder("ignore-stop"), "draft");
    RenderHandle handle = client.render(job, "Home A", recorder);
    recorder.firstFrame.get(WAIT_S, TimeUnit.SECONDS);
    long pid = client.pid().getAsLong();
    long haltMs = ClientTimings.from(ExportConfig.load()).stopHaltMs(job.pixels());
    assertTrue(haltMs >= th05Ms, "the halt deadline is never below TH-05: " + haltMs);

    long stopAt = System.nanoTime();
    handle.stop();
    handle.stop();
    JobOutcome outcome = recorder.await();

    long elapsedMs = millisSince(recorder.finishedNanos, stopAt);
    assertEquals(STOP_TIMEOUT, outcome.kind());
    assertTrue(elapsedMs >= haltMs, "killed after " + elapsedMs + " ms, before the halt deadline (" + haltMs + " ms)");
    assertTrue(elapsedMs <= haltMs + KILL_MARGIN_MS, "killed after " + elapsedMs + " ms");
    assertFalse(alive(pid), "the renderer process is dead");
    assertFalse(client.pid().isPresent());
    assertNull(client.busyOwner());
    assertEquals(1, recorder.finishedCalls.get());
    awaitTrue(() -> logContains("The renderer is gone: No done within ")
        && logContains(" of stop: the renderer was killed"), "the log keeps the English reason");
  }

  @Test
  void closeWhileRenderingEndsTheProcessWithinTH05() throws Exception {   // Review Focus 5
    RendererClient client = client("normal");
    Recorder recorder = new Recorder();
    client.render(request(jobFolder("close"), "high"), "Home A", recorder);
    recorder.firstFrame.get(WAIT_S, TimeUnit.SECONDS);
    long pid = client.pid().getAsLong();

    long closeAt = System.nanoTime();
    client.close();
    long elapsedMs = millisSince(System.nanoTime(), closeAt);

    assertTrue(elapsedMs <= th05Ms, "close() took " + elapsedMs + " ms");
    assertFalse(alive(pid));
    JobOutcome outcome = recorder.await();
    assertEquals(DONE, outcome.kind(), "bye stops the job and its done goes out");
    assertTrue(outcome.done().stopped());
    RendererUnavailableException closedHello = unavailable(client.hello());
    assertTrue(closedHello.reason().contains("closed"));
    assertEquals("clientClosed", closedHello.why().key());
    RendererUnavailableException render = assertThrows(RendererUnavailableException.class,
        () -> client.render(request(jobFolder("after"), "draft"), "Home A", new Recorder()));
    assertTrue(render.reason().contains("closed"));
    assertEquals("clientClosed", render.why().key());
    client.close();   // idempotent
  }

  @Test
  void closeKillsARendererThatIgnoresByeAfterTH05() throws Exception {   // Review Focus 5, the cold-compile case
    RendererClient client = client("ignore-stop");
    Recorder recorder = new Recorder();
    client.render(request(jobFolder("close-ignored"), "draft"), "Home A", recorder);
    recorder.firstFrame.get(WAIT_S, TimeUnit.SECONDS);
    long pid = client.pid().getAsLong();

    long closeAt = System.nanoTime();
    client.close();
    long elapsedMs = millisSince(System.nanoTime(), closeAt);

    assertTrue(elapsedMs >= th05Ms, "killed after " + elapsedMs + " ms, before TH-05");
    assertTrue(elapsedMs <= th05Ms + KILL_MARGIN_MS, "close() took " + elapsedMs + " ms");
    assertFalse(alive(pid), "no renderer is left");
    // close() returns after the note is written (the shutdown hook's last line), whichever thread ended it
    assertTrue(logContains("The renderer is gone: The renderer did not exit within ")
        && logContains(" of bye: killed"), "the log keeps the English reason when close() returns");
    assertEquals(STOP_TIMEOUT, recorder.await().kind());
  }

  @Test
  void aStartUpErrorMakesTheRendererUnavailableAndSaysWhy() throws Exception {   // Review Focus 3
    RendererClient client = client(fake("start-error"), shortTimings(10_000));

    RendererUnavailableException failure = unavailable(client.hello());

    assertTrue(failure.reason().contains(FakeRenderer.START_ERROR), failure.reason());
    assertEquals(failure.reason(), failure.getMessage());
    assertEquals("startError", failure.why().key());
    assertEquals(failure.reason(), failure.why().english());
    assertTrue(ReasonTest.text(failure.why()).contains(FakeRenderer.START_ERROR), ReasonTest.text(failure.why()));
    RendererUnavailableException fromRender = assertThrows(RendererUnavailableException.class,
        () -> client.render(request(jobFolder("start-error"), "draft"), "Home A", new Recorder()));
    assertTrue(fromRender.reason().contains(FakeRenderer.START_ERROR), fromRender.reason());
    assertNull(client.busyOwner(), "the slot is free again");
    assertFalse(client.pid().isPresent());
  }

  @Test
  void aProgramThatCannotStartMakesTheRendererUnavailable() throws Exception {   // Review Focus 3
    Path missing = temp.resolve("no such program");
    RendererClient client = client(RendererCommand.of(Collections.singletonList(missing.toString())),
        shortTimings(10_000));

    RendererUnavailableException failure = unavailable(client.hello());

    assertTrue(failure.reason().contains("Cannot start the renderer"), failure.reason());
    assertTrue(failure.reason().contains(missing.toString()), failure.reason());
    assertEquals("cannotStart", failure.why().key());
    assertTrue(ReasonTest.text(failure.why()).contains(missing.toString()), ReasonTest.text(failure.why()));
    assertFalse(client.pid().isPresent());
  }

  @Test
  void aRendererThatEndsBeforeItsHelloMakesItUnavailableAndSaysSo() throws Exception {   // Review Focus 3
    RendererCommand endsAtOnce = RendererCommand.of(Arrays.asList(
        Paths.get(System.getProperty("java.home"), "bin", "java").toString(), "-version"));
    RendererClient client = client(endsAtOnce, shortTimings(10_000));

    RendererUnavailableException failure = unavailable(client.hello());

    assertTrue(failure.reason().endsWith(" before its hello"), failure.reason());
    assertTrue(Arrays.asList("exitedBeforeHello", "closedOutputBeforeHello").contains(failure.why().key()),
        failure.why().key());   // the exit code is read once the process is gone: a slow exit has none yet
    assertEquals(failure.reason(), failure.why().english());
    assertTrue(ReasonTest.text(failure.why()).endsWith(" before it answered"), ReasonTest.text(failure.why()));
  }

  @Test
  void anotherProtocolVersionMakesTheRendererUnavailable() throws Exception {   // Review Focus 3
    RendererClient client = client(fake("protocol-2"), shortTimings(10_000));

    RendererUnavailableException failure = unavailable(client.hello());

    assertTrue(failure.reason().contains("protocol 2"), failure.reason());
    assertEquals("wrongProtocol", failure.why().key());
    assertEquals("The renderer speaks protocol 2; this plugin needs protocol 1", failure.reason(), "the log");
    assertEquals("The renderer is for another version of GPU Photo (it speaks version 2; this plugin needs 1)",
        ReasonTest.text(failure.why()), "the dialog, in plain words (BL-205)");
    assertFalse(client.pid().isPresent(), "the renderer of another version is not kept running");
  }

  @Test
  void noHelloInTimeMakesTheRendererUnavailable() throws Exception {   // Review Focus 3, ruling R-T2b
    RendererClient client = client(fake("silent"), shortTimings(1_000));
    List<String> ownersSeen = new CopyOnWriteArrayList<String>();
    client.addBusyListener(() -> ownersSeen.add(String.valueOf(client.busyOwner())));

    RendererUnavailableException failure = unavailable(client.hello());
    assertTrue(failure.reason().contains("no hello"), failure.reason());
    assertEquals("noHello", failure.why().key());
    assertEquals("The renderer sent no hello within 1 s", failure.reason());
    assertEquals("1 s", failure.why().arguments()[0]);
    assertFalse(client.pid().isPresent(), "the silent renderer is killed");

    RendererUnavailableException fromRender = assertThrows(RendererUnavailableException.class,
        () -> client.render(request(jobFolder("silent"), "draft"), "Home A", new Recorder()));
    assertTrue(fromRender.reason().contains("no hello"), fromRender.reason());
    assertEquals("noHello", fromRender.why().key());
    assertNull(client.busyOwner(), "render() released the slot");
    awaitTrue(() -> ownersSeen.size() == 2, "busy listeners for the slot taken and released");
    assertEquals("null", ownersSeen.get(1));
  }

  @Test
  void aFirstLineThatIsNotJsonMakesTheRendererUnavailable() throws Exception {   // ruling R-T2a
    RendererClient client = client(fake("garbled-hello"), shortTimings(10_000));

    RendererUnavailableException failure = unavailable(client.hello());

    assertTrue(failure.reason().contains("hello"), failure.reason());
    assertEquals("notProtocol", failure.why().key());
    assertTrue(ReasonTest.text(failure.why()).contains("Details: "), ReasonTest.text(failure.why()));
    assertFalse(client.pid().isPresent());
  }

  @Test
  void aRendererThatIsNotInstalledIsUnavailableAndTheReasonNamesWhereItLooked() throws Exception {
    Path missing = temp.resolve("no renderer");
    Properties properties = new Properties();
    properties.setProperty(RendererCommand.PROPERTY, missing.toString());
    properties.setProperty("user.home", temp.toString());
    RendererClient client = client(RendererCommand.locate(Collections.<String, String>emptyMap(), properties),
        shortTimings(10_000));

    RendererUnavailableException failure = unavailable(client.hello());
    assertTrue(failure.reason().contains(missing.toString()));
    assertEquals("notInstalled", failure.why().key());
    assertEquals(failure.reason(), failure.why().english());
    assertTrue(ReasonTest.text(failure.why()).contains(missing.toString()), ReasonTest.text(failure.why()));
    RendererUnavailableException fromRender = assertThrows(RendererUnavailableException.class,
        () -> client.render(request(jobFolder("missing"), "draft"), "Home A", new Recorder()));
    assertTrue(fromRender.reason().contains(missing.toString()));
    assertNull(client.busyOwner());
  }

  @Test
  void anErrorBeforeTheFirstStatusEndsTheJobButBusyAndBadMessageAfterItDoNot() throws Exception {
    RendererClient client = client("bad-message");
    Recorder refused = new Recorder();

    client.render(request(jobFolder("refused"), "draft"), "Home A", refused);
    JobOutcome outcome = refused.await();

    assertEquals(ERROR, outcome.kind());
    assertEquals(RendererError.BAD_MESSAGE, outcome.error().code());
    assertTrue(refused.phases().isEmpty());
    long pid = client.pid().getAsLong();
    Recorder accepted = new Recorder();
    client.render(request(jobFolder("accepted"), "draft"), "Home A", accepted);
    assertEquals(DONE, accepted.await().kind(), "busy and bad-message after status loading leave the job running");
    assertEquals(3, accepted.frames().size());
    assertEquals(pid, client.pid().getAsLong());
  }

  @Test
  void aJobFolderWithNonAsciiCharactersComesBackIntact() throws Exception {   // Review Focus 4
    RendererClient client = client("normal");
    Path job = jobFolder("Maison d'été/jöb Ω 1");
    Recorder recorder = new Recorder();

    client.render(request(job, "draft"), "Maison d'été", recorder);
    JobOutcome outcome = recorder.await();

    assertEquals(DONE, outcome.kind(), "the renderer found the scene in the folder it was sent: " + outcome);
    assertEquals(job.resolve("final.png"), outcome.done().png());
    assertEquals(job.resolve("final.exr"), outcome.done().exr());
    assertTrue(Files.isRegularFile(outcome.done().png()));
    assertEquals(job.resolve("preview.png"), recorder.frames().get(0).image());
  }

  @Test
  void aRendererWithoutGpuSaysSoInItsHello() throws Exception {   // ruling R-P1
    RendererClient client = client("no-gpu");

    Hello hello = client.hello().get(WAIT_S, TimeUnit.SECONDS);

    assertFalse(hello.gpuAvailable());
    assertTrue(hello.notes().contains(FakeRenderer.NO_GPU_NOTE), String.valueOf(hello.notes()));
  }

  @Test
  void outOfMemoryEndsTheJobWithItsCodeAndTheProcessStaysUp() throws Exception {   // ruling R-P1
    RendererClient client = client("out-of-memory");
    Recorder recorder = new Recorder();

    client.render(request(jobFolder("oom"), "draft"), "Home A", recorder);
    JobOutcome outcome = recorder.await();

    assertEquals(ERROR, outcome.kind());
    assertEquals(RendererError.OUT_OF_MEMORY, outcome.error().code());
    assertEquals(FakeRenderer.OUT_OF_MEMORY, outcome.error().message());
    assertEquals(Arrays.asList(Status.LOADING), recorder.phases());
    long pid = client.pid().getAsLong();
    Recorder next = new Recorder();
    client.render(request(jobFolder("oom"), "draft"), "Home A", next);
    assertEquals(DONE, next.await().kind());
    assertEquals(pid, client.pid().getAsLong());
  }

  @Test
  void preparingGpuIsDeliveredBeforeTheFrames() throws Exception {   // ruling R-P1
    RendererClient client = client("preparing-gpu");
    Recorder recorder = new Recorder();

    client.render(request(jobFolder("cold"), "draft"), "Home A", recorder);

    assertEquals(DONE, recorder.await().kind());
    assertEquals(Arrays.asList(Status.LOADING, Status.PREPARING_GPU, Status.RENDERING), recorder.phases());
    assertTrue(recorder.events.indexOf(recorder.frames().get(0)) > 2, "the frames come after the statuses");
  }

  @Test
  void aLineThatIsNotProtocolV1EndsTheJobAsACrashAndIsLogged() throws Exception {   // ruling R-T2a
    RendererClient client = client("garbled-line");
    client.hello().get(WAIT_S, TimeUnit.SECONDS);
    long pid = client.pid().getAsLong();
    Recorder recorder = new Recorder();

    client.render(request(jobFolder("garbled"), "draft"), "Home A", recorder);
    JobOutcome outcome = recorder.await();

    assertEquals(CRASHED, outcome.kind());
    assertFalse(alive(pid), "the renderer that broke the protocol is killed");
    assertTrue(logText().contains("{\"type\": \"frame\", \"image\""), "the line is in the log");
    client.close();   // the renderer ended before: close() still returns after its end is logged
    assertTrue(logContains("The renderer is gone: The renderer wrote a line that is not protocol v1"),
        "the end of a renderer that ended before close() is in the log when close() returns");
  }

  // ---- renderer.lock, refresh() and endRenderer() (P3-5: BL-032) ----

  /** The fake renderer as if it were in the install folder {@code <temp>/Sunroom/renderer}. */
  private RendererCommand installed(String scenario) throws IOException {
    Path folder = Files.createDirectories(temp.resolve("Sunroom").resolve("renderer"));
    return RendererCommand.of(RendererCommand.Origin.INSTALL_FOLDER, folder, fake(scenario).argv());
  }

  private Path lockFile() {
    return temp.resolve("Sunroom").resolve(RendererLock.FILE_NAME);
  }

  private void assertLockFree() throws IOException {
    try (RendererLock.Held exclusive = RendererLock.tryExclusive(lockFile())) {
      assertNotNull(exclusive, "no renderer holds the lock");
    }
  }

  @Test
  void anInstalledRendererHoldsTheSharedLockWhileItRuns() throws Exception {
    RendererClient client = client(installed("normal"), ClientTimings.from(ExportConfig.load()));
    assertTrue(client.endRenderer(), "nothing runs yet");
    client.hello().get(WAIT_S, TimeUnit.SECONDS);
    long pid = client.pid().getAsLong();
    assertNull(RendererLock.tryExclusive(lockFile()));

    assertTrue(client.endRenderer());

    assertFalse(alive(pid));
    assertFalse(client.pid().isPresent());
    assertLockFree();
    client.hello().get(WAIT_S, TimeUnit.SECONDS);   // not closed: the next use starts another
    assertNull(RendererLock.tryExclusive(lockFile()));
    client.close();
    assertLockFree();
  }

  @Test
  void aRendererThatEndsByItselfOrNeverStartsReleasesTheLock() throws Exception {
    RendererClient failing = client(installed("start-error"), ClientTimings.from(ExportConfig.load()));
    unavailable(failing.hello());
    failing.close();
    assertLockFree();

    Path folder = temp.resolve("Sunroom").resolve("renderer");
    RendererClient unstartable = client(RendererCommand.of(RendererCommand.Origin.INSTALL_FOLDER, folder,
        Collections.singletonList(folder.resolve("no such program").toString())), shortTimings(500));
    unavailable(unstartable.hello());
    unstartable.close();
    assertLockFree();
  }

  @Test
  void aRendererThatIgnoresByeIsKilledByEndRenderer() throws Exception {
    RendererClient client = client(installed("silent"), stopTimings(TEST_GRACE_MS, TEST_GRACE_MS,
        TEST_GRACE_MS));
    CompletableFuture<Hello> hello = client.hello();   // never comes: it reads and writes nothing
    awaitTrue(() -> client.pid().isPresent(), "the renderer started");
    long pid = client.pid().getAsLong();

    assertTrue(client.endRenderer());

    assertFalse(alive(pid));
    assertLockFree();
    assertTrue(logContains("of bye: killed"));
    unavailable(hello);
  }

  @Test
  void aCommandNotFromTheInstallFolderTakesNoLock() throws Exception {
    Path folder = Files.createDirectories(temp.resolve("Sunroom").resolve("renderer"));
    RendererClient client = client(RendererCommand.of(RendererCommand.Origin.GIVEN, folder, fake("normal").argv()),
        ClientTimings.from(ExportConfig.load()));
    client.hello().get(WAIT_S, TimeUnit.SECONDS);

    assertFalse(Files.exists(lockFile()), "nothing is written into a developer's folder");
    assertLockFree();
  }

  @Test
  void aLockThatCannotBeTakenDoesNotBlockRendering() throws Exception {
    RendererCommand command = installed("normal");
    Files.createDirectories(lockFile());   // a folder where the lock file should be

    RendererClient client = client(command, ClientTimings.from(ExportConfig.load()));

    client.hello().get(WAIT_S, TimeUnit.SECONDS);
    assertTrue(logText().contains("The renderer starts without " + lockFile()), logText());
  }

  @Test
  void refreshFindsARendererInstalledSinceAndKeepsTheCommandWhileOneRuns() throws Exception {
    RendererCommand missing = RendererCommand.inFolder(temp.resolve("not yet"),
        RendererCommand.Origin.INSTALL_FOLDER);
    AtomicReference<RendererCommand> found = new AtomicReference<RendererCommand>(missing);
    RendererClient client = new RendererClient(found::get, ClientTimings.from(ExportConfig.load()), log());
    clients.add(client);
    unavailable(client.hello());

    RendererCommand arrived = installed("normal");
    found.set(arrived);
    assertSame(missing, client.command());
    client.refresh();
    assertSame(arrived, client.command());
    assertEquals(FakeRenderer.GPU_NAME,
        client.hello().get(WAIT_S, TimeUnit.SECONDS).devices().get(0).name());

    found.set(missing);
    client.refresh();
    assertSame(arrived, client.command(), "a process runs: the command stays");
    assertTrue(client.endRenderer());
    client.refresh();
    assertSame(missing, client.command());
    unavailable(client.hello());
  }

  @Test
  void endRendererIsRefusedWhileAJobOrAHoldHasTheSlot() throws Exception {
    RendererClient client = client("normal");
    Recorder recorder = new Recorder();
    RenderHandle handle = client.render(request(jobFolder("end"), "high"), "Home A", recorder);
    recorder.firstFrame.get(WAIT_S, TimeUnit.SECONDS);
    long pid = client.pid().getAsLong();

    assertFalse(client.endRenderer());

    assertEquals(pid, client.pid().getAsLong());
    int frames = recorder.frames().size();
    awaitTrue(() -> recorder.frames().size() > frames, "the job goes on");
    handle.stop();
    assertEquals(DONE, recorder.await().kind());

    RendererHold hold = client.hold("Home B");
    assertFalse(client.endRenderer());
    assertEquals(pid, client.pid().getAsLong());
    hold.release();
    assertTrue(client.endRenderer());
    assertFalse(alive(pid));
  }

  // ---- the stop deadline per status (P3-3: AC-07-1, BL-024, BL-025, BL-028) ----

  /** TH-05 of the deadline tests: well under {@link FakeRenderer#SLOW_MS}, so a job that outlives it had more. */
  private static final long TEST_GRACE_MS = 250;

  @Test
  @Tag("AC-07-1")
  void aStopWhileLoadingWaitsTheStartDeadline() throws Exception {
    // Inside the start-stop deadline: the stopped done comes SLOW_MS after the stop, past TH-05, and is not killed.
    RendererClient patient = client(fake("slow-load"),
        stopTimings(TEST_GRACE_MS, 2 * FakeRenderer.SLOW_MS, TEST_GRACE_MS));
    Recorder inside = new Recorder();
    RenderHandle handle = patient.render(request(jobFolder("slow load"), "draft"), "Home A", inside);
    awaitTrue(() -> inside.phases().contains(Status.LOADING), "the job is loading");
    long pid = patient.pid().getAsLong();

    long stopAt = System.nanoTime();
    handle.stop();
    JobOutcome outcome = inside.await();

    assertEquals(DONE, outcome.kind(), "not killed inside the start-stop deadline: " + outcome);
    assertTrue(outcome.done().stopped());
    long waitedMs = millisSince(inside.finishedNanos, stopAt);
    assertTrue(waitedMs >= FakeRenderer.SLOW_MS, "the done came " + waitedMs + " ms after the stop, past TH-05");
    assertEquals(Collections.singletonList(Status.LOADING), inside.phases());
    assertEquals(pid, patient.pid().getAsLong(), "the renderer stays");

    // Past it: killed at the start-stop deadline, not at TH-05.
    long deadlineMs = 2 * TEST_GRACE_MS;   // under SLOW_MS: the stopped done would come later
    RendererClient hasty = client(fake("slow-load"), stopTimings(TEST_GRACE_MS, deadlineMs, TEST_GRACE_MS));
    Recorder past = new Recorder();
    RenderHandle second = hasty.render(request(jobFolder("slow load 2"), "draft"), "Home A", past);
    awaitTrue(() -> past.phases().contains(Status.LOADING), "the second job is loading");
    long secondPid = hasty.pid().getAsLong();

    long secondStopAt = System.nanoTime();
    second.stop();
    JobOutcome killed = past.await();

    long elapsedMs = millisSince(past.finishedNanos, secondStopAt);
    assertEquals(STOP_TIMEOUT, killed.kind());
    assertTrue(elapsedMs >= deadlineMs, "killed after " + elapsedMs + " ms, before the deadline " + deadlineMs);
    assertTrue(elapsedMs <= deadlineMs + KILL_MARGIN_MS, "killed after " + elapsedMs + " ms");
    assertFalse(alive(secondPid), "the renderer process is dead");
    assertNull(hasty.busyOwner());
    awaitTrue(() -> logContains("The renderer is gone: No done within 0.5 s of stop: the renderer was killed"),
        "the log names the deadline the job had");
  }

  @Test
  @Tag("AC-07-1")
  void aLoadingAnnouncementSetsTheStopDeadline() throws Exception {
    long startStopMs = 2 * TEST_GRACE_MS;
    RendererClient client = client(fake("slow-load"), stopTimings(TEST_GRACE_MS, startStopMs, TEST_GRACE_MS));

    // A stop after a loading that announces stopWithin_s 1.0 waits margin (2) x 1.0 s, past the start-stop deadline.
    Path announced = jobFolder("announced");
    mark(announced, FakeRenderer.STOP_WITHIN, "1.0");
    Recorder first = new Recorder();
    RenderHandle handle = client.render(request(announced, "draft"), "Home A", first);
    awaitTrue(() -> first.phases().contains(Status.LOADING), "the job is loading");
    long stopAt = System.nanoTime();
    handle.stop();
    JobOutcome outcome = first.await();
    assertEquals(DONE, outcome.kind(), "the announced 2 s, not the start-stop " + startStopMs + " ms: " + outcome);
    assertTrue(outcome.done().stopped());
    assertTrue(millisSince(first.finishedNanos, stopAt) >= FakeRenderer.SLOW_MS);

    // A stop before any status gets the start-stop deadline; a loading that comes after it, announcing 2 s, moves the
    // deadline to the later of the two.
    Path late = jobFolder("late announcement");
    mark(late, FakeRenderer.LATE_STATUS, "100");
    mark(late, FakeRenderer.STOP_WITHIN, "1.0");
    Recorder second = new Recorder();
    RenderHandle lateHandle = client.render(request(late, "draft"), "Home A", second);
    long lateStopAt = System.nanoTime();
    lateHandle.stop();
    JobOutcome moved = second.await();
    assertEquals(DONE, moved.kind(), "the loading's announcement moved the deadline past the slow load: " + moved);
    assertTrue(moved.done().stopped());
    long waitedMs = millisSince(second.finishedNanos, lateStopAt);
    assertTrue(waitedMs > startStopMs, "the done came " + waitedMs + " ms after the stop, past the start-stop one");
    assertEquals(Collections.singletonList(Status.LOADING), second.phases());

    // An announcement shorter than the deadline already running does not shorten it.
    RendererClient longer = client(fake("slow-load"),
        stopTimings(TEST_GRACE_MS, 2 * FakeRenderer.SLOW_MS, TEST_GRACE_MS));
    Path shortAnnouncement = jobFolder("short announcement");
    mark(shortAnnouncement, FakeRenderer.LATE_STATUS, "100");
    mark(shortAnnouncement, FakeRenderer.STOP_WITHIN, "0.1");   // margin 2: 200 ms from its arrival
    Recorder third = new Recorder();
    RenderHandle shortHandle = longer.render(request(shortAnnouncement, "draft"), "Home A", third);
    shortHandle.stop();
    JobOutcome kept = third.await();
    assertEquals(DONE, kept.kind(), "the later deadline stands: " + kept);
    assertTrue(kept.done().stopped());
  }

  @Test
  @Tag("AC-07-1")
  void aStopWhileRenderingWaitsTheHaltDeadlineThenFinishDeadlineAfterStopping() throws Exception {
    RendererClient client = client(fake("slow-stopping"),
        stopTimings(TEST_GRACE_MS, TEST_GRACE_MS, 2 * FakeRenderer.SLOW_MS));

    // stopping comes within TH-05; the stopped write then takes SLOW_MS, inside the finish deadline.
    Recorder recorder = new Recorder();
    RenderHandle handle = client.render(request(jobFolder("slow stopping"), "draft"), "Home A", recorder);
    recorder.firstFrame.get(WAIT_S, TimeUnit.SECONDS);
    long pid = client.pid().getAsLong();
    long stopAt = System.nanoTime();
    handle.stop();
    JobOutcome outcome = recorder.await();

    assertEquals(DONE, outcome.kind(), "not killed while it writes its stopped image: " + outcome);
    assertTrue(outcome.done().stopped());
    long waitedMs = millisSince(recorder.finishedNanos, stopAt);
    assertTrue(waitedMs >= FakeRenderer.SLOW_MS, "the done came " + waitedMs + " ms after the stop, past TH-05");
    assertEquals(Arrays.asList(Status.LOADING, Status.RENDERING, Status.STOPPING), recorder.phases());
    assertEquals(pid, client.pid().getAsLong(), "the renderer stays");

    // No stopping within the halt deadline, here TH-05 (its fit gives less): killed at TH-05.
    Path late = jobFolder("late stopping");
    mark(late, FakeRenderer.LATE_STOPPING, String.valueOf(FakeRenderer.SLOW_MS));
    Recorder second = new Recorder();
    RenderHandle lateHandle = client.render(request(late, "draft"), "Home A", second);
    second.firstFrame.get(WAIT_S, TimeUnit.SECONDS);
    long lateStopAt = System.nanoTime();
    lateHandle.stop();
    JobOutcome killed = second.await();

    long elapsedMs = millisSince(second.finishedNanos, lateStopAt);
    assertEquals(STOP_TIMEOUT, killed.kind());
    assertTrue(elapsedMs >= TEST_GRACE_MS, "killed after " + elapsedMs + " ms, before TH-05");
    assertTrue(elapsedMs <= TEST_GRACE_MS + KILL_MARGIN_MS, "killed after " + elapsedMs + " ms");
    assertFalse(second.phases().contains(Status.STOPPING));
    assertFalse(alive(pid));
  }

  @Test
  @Tag("AC-07-1")
  void aStoppingPastTH05ButWithinTheHaltDeadlineIsNotKilled() throws Exception {   // ruling R34
    long haltMs = 4 * TEST_GRACE_MS;   // the client's kill: TH-05 stays the bar the renderer is held to
    RendererClient client = client(fake("slow-stopping"),
        stopTimings(TEST_GRACE_MS, TEST_GRACE_MS, haltMs, 2 * FakeRenderer.SLOW_MS));
    Path late = jobFolder("stopping past TH-05");
    mark(late, FakeRenderer.LATE_STOPPING, String.valueOf(2 * TEST_GRACE_MS));   // past TH-05, inside the halt's
    Recorder recorder = new Recorder();
    RenderHandle handle = client.render(request(late, "draft"), "Home A", recorder);
    recorder.firstFrame.get(WAIT_S, TimeUnit.SECONDS);
    long pid = client.pid().getAsLong();

    long stopAt = System.nanoTime();
    handle.stop();
    JobOutcome outcome = recorder.await();

    assertEquals(DONE, outcome.kind(), "not killed: stopping came inside the halt deadline: " + outcome);
    assertTrue(outcome.done().stopped());
    long stoppingMs = millisSince(recorder.phaseNanos.get(Status.STOPPING), stopAt);
    assertTrue(stoppingMs > TEST_GRACE_MS, "stopping came " + stoppingMs + " ms after the stop, not past TH-05");
    assertEquals(Arrays.asList(Status.LOADING, Status.RENDERING, Status.STOPPING), recorder.phases());
    assertEquals(pid, client.pid().getAsLong(), "the renderer stays");

    // No stopping within the halt deadline: killed there, with the message a stop's kill always had.
    Path later = jobFolder("stopping past the halt deadline");
    mark(later, FakeRenderer.LATE_STOPPING, String.valueOf(2 * FakeRenderer.SLOW_MS));
    Recorder second = new Recorder();
    RenderHandle laterHandle = client.render(request(later, "draft"), "Home A", second);
    second.firstFrame.get(WAIT_S, TimeUnit.SECONDS);
    long laterStopAt = System.nanoTime();
    laterHandle.stop();
    JobOutcome killed = second.await();

    long elapsedMs = millisSince(second.finishedNanos, laterStopAt);
    assertEquals(STOP_TIMEOUT, killed.kind());
    assertTrue(elapsedMs >= haltMs, "killed after " + elapsedMs + " ms, before the halt deadline " + haltMs);
    assertTrue(elapsedMs <= haltMs + KILL_MARGIN_MS, "killed after " + elapsedMs + " ms");
    assertFalse(second.phases().contains(Status.STOPPING));
    assertFalse(alive(pid));
    awaitTrue(() -> logContains("The renderer is gone: No done within 1 s of stop: the renderer was killed"),
        "the log names the halt deadline");
  }

  @Test
  @Tag("AC-07-1")
  void aRenderingThatCrossesTheStopGivesTheHaltDeadlineFromItsArrival() throws Exception {   // ruling R34
    long haltMs = 6 * TEST_GRACE_MS;
    RendererClient client = client(fake("slow-stopping"),
        stopTimings(TEST_GRACE_MS, TEST_GRACE_MS, haltMs, 2 * FakeRenderer.SLOW_MS));
    Path crossing = jobFolder("rendering crosses the stop");
    mark(crossing, FakeRenderer.STOP_WITHIN, "0.3");   // margin 2: 600 ms from a stop sent while it loads
    mark(crossing, FakeRenderer.LATE_SECOND_STATUS, "200");   // rendering 200 ms after loading, the stop aside
    mark(crossing, FakeRenderer.LATE_STOPPING, "800");   // stopping 1 s after loading: past the loading's 600 ms
    Recorder recorder = new Recorder();
    RenderHandle handle = client.render(request(crossing, "draft"), "Home A", recorder);
    awaitTrue(() -> recorder.phases().contains(Status.LOADING), "the job is loading");

    long stopAt = System.nanoTime();
    handle.stop();
    JobOutcome outcome = recorder.await();

    assertEquals(DONE, outcome.kind(), "the rendering's arrival + the halt deadline stood: " + outcome);
    assertTrue(outcome.done().stopped());
    assertEquals(Arrays.asList(Status.LOADING, Status.RENDERING, Status.STOPPING), recorder.phases());
    long stoppingMs = millisSince(recorder.phaseNanos.get(Status.STOPPING), stopAt);
    assertTrue(stoppingMs > 2 * 300, "stopping came " + stoppingMs + " ms after the stop, inside the loading's");
  }

  @Test
  @Tag("AC-07-1")
  void aPreparingGpuThatCrossesTheStopGivesTH05FromItsArrival() throws Exception {   // ruling R34
    long graceMs = 3 * TEST_GRACE_MS;   // TH-05 from the preparing-gpu's arrival covers the compile's 300 ms
    RendererClient client = client(fake("preparing-gpu"), stopTimings(graceMs, graceMs, graceMs, graceMs));
    Path crossing = jobFolder("preparing crosses the stop");
    mark(crossing, FakeRenderer.STOP_WITHIN, "0.15");   // margin 2: 300 ms from a stop sent while it loads
    mark(crossing, FakeRenderer.LATE_SECOND_STATUS, "200");   // preparing-gpu 200 ms after loading, the stop aside
    mark(crossing, FakeRenderer.COMPILE, "300");   // the stopped done 500 ms after loading: past the loading's 300 ms
    Recorder recorder = new Recorder();
    RenderHandle handle = client.render(request(crossing, "draft"), "Home A", recorder);
    awaitTrue(() -> recorder.phases().contains(Status.LOADING), "the job is loading");

    long stopAt = System.nanoTime();
    handle.stop();
    JobOutcome outcome = recorder.await();

    assertEquals(DONE, outcome.kind(), "the preparing-gpu's arrival + TH-05 stood: " + outcome);
    assertTrue(outcome.done().stopped());
    assertEquals(Arrays.asList(Status.LOADING, Status.PREPARING_GPU), recorder.phases());
    long waitedMs = millisSince(recorder.finishedNanos, stopAt);
    assertTrue(waitedMs > 2 * 150, "the done came " + waitedMs + " ms after the stop, inside the loading's");
  }

  @Test
  @Tag("AC-07-1")
  void aStopDuringTheCompileKeepsTH05() throws Exception {   // spec line 76: the compile cannot be stopped
    long haltMs = 6 * TEST_GRACE_MS;   // longer than TH-05: preparing-gpu must not take it
    RendererClient client = client(fake("preparing-gpu"),
        stopTimings(TEST_GRACE_MS, TEST_GRACE_MS, haltMs, TEST_GRACE_MS));
    Path compiling = jobFolder("compiling");
    mark(compiling, FakeRenderer.COMPILE, String.valueOf(2 * FakeRenderer.SLOW_MS));
    Recorder recorder = new Recorder();
    RenderHandle handle = client.render(request(compiling, "draft"), "Home A", recorder);
    awaitTrue(() -> recorder.phases().contains(Status.PREPARING_GPU), "the kernels compile");
    long pid = client.pid().getAsLong();

    long stopAt = System.nanoTime();
    handle.stop();
    JobOutcome killed = recorder.await();

    long elapsedMs = millisSince(recorder.finishedNanos, stopAt);
    assertEquals(STOP_TIMEOUT, killed.kind());
    assertTrue(elapsedMs >= TEST_GRACE_MS, "killed after " + elapsedMs + " ms, before TH-05");
    assertTrue(elapsedMs <= TEST_GRACE_MS + KILL_MARGIN_MS, "killed after " + elapsedMs + " ms, not at TH-05");
    assertFalse(alive(pid));
  }

  @Test
  @Tag("AC-07-1")
  void noDoneAfterStoppingIsAFinishTimeout() throws Exception {
    long finishMs = 2 * TEST_GRACE_MS;   // under SLOW_MS: the stopped write takes longer
    RendererClient client = client(fake("slow-stopping"), stopTimings(TEST_GRACE_MS, TEST_GRACE_MS, finishMs));
    Recorder recorder = new Recorder();
    RenderHandle handle = client.render(request(jobFolder("slow write"), "draft"), "Home A", recorder);
    recorder.firstFrame.get(WAIT_S, TimeUnit.SECONDS);
    long pid = client.pid().getAsLong();

    long stopAt = System.nanoTime();
    handle.stop();
    JobOutcome outcome = recorder.await();

    assertEquals(FINISH_TIMEOUT, outcome.kind());
    assertNull(outcome.done());
    assertNull(outcome.error());
    assertTrue(recorder.phases().contains(Status.STOPPING));
    long sinceStopMs = millisSince(recorder.finishedNanos, stopAt);
    long sinceStoppingMs = millisSince(recorder.finishedNanos, recorder.phaseNanos.get(Status.STOPPING));
    assertTrue(sinceStopMs >= finishMs, "killed " + sinceStopMs + " ms after the stop, before the finish deadline");
    assertTrue(sinceStoppingMs <= finishMs + KILL_MARGIN_MS, "killed " + sinceStoppingMs + " ms after stopping");
    assertFalse(alive(pid), "the renderer process is dead");
    assertFalse(client.pid().isPresent());
    assertNull(client.busyOwner());
    assertEquals(1, recorder.finishedCalls.get());
    awaitTrue(() -> logContains("The renderer is gone: No done within 0.5 s of stopping: the renderer was killed")
        && logContains("ended: FINISH_TIMEOUT"), "the log keeps the English reason and the outcome");
  }

  @Test
  @Tag("BL-028")
  void finishingIsNeverKilled() throws Exception {
    RendererClient client = client(fake("finishing"), stopTimings(TEST_GRACE_MS, TEST_GRACE_MS, TEST_GRACE_MS));
    Recorder recorder = new Recorder();
    RenderHandle handle = client.render(request(jobFolder("finishing"), "draft"), "Home A", recorder);
    awaitTrue(() -> recorder.phases().contains(Status.FINISHING), "the job is finishing");
    long pid = client.pid().getAsLong();

    handle.stop();   // finished work: the denoise and the writes run on whatever the PC takes
    JobOutcome outcome = recorder.await();

    assertEquals(DONE, outcome.kind(), "never killed: " + outcome);
    assertFalse(outcome.done().stopped(), "it ran to its halt");
    long finishingMs = millisSince(recorder.finishedNanos, recorder.phaseNanos.get(Status.FINISHING));
    assertTrue(finishingMs >= 2 * TEST_GRACE_MS, "finishing took " + finishingMs + " ms, past every deadline");
    assertEquals(Arrays.asList(Status.LOADING, Status.RENDERING, Status.FINISHING), recorder.phases());
    assertTrue(alive(pid));
    assertEquals(pid, client.pid().getAsLong(), "the renderer stays");
    assertNull(client.busyOwner());
  }

  @Test
  @Tag("BL-028")
  void aStopThatCrossesFinishingIsNeverKilled() throws Exception {   // Review Focus 4
    long graceMs = 3 * TEST_GRACE_MS;   // the fake's 5 frames left (250 ms) come inside it; its finishing write not
    RendererClient client = client(fake("finishing"), stopTimings(graceMs, graceMs, graceMs));
    Recorder recorder = new Recorder();
    RenderHandle handle = client.render(request(jobFolder("crossing"), "standard"), "Home A", recorder);
    recorder.firstFrame.get(WAIT_S, TimeUnit.SECONDS);
    long pid = client.pid().getAsLong();

    long stopAt = System.nanoTime();
    handle.stop();   // while rendering (TH-05); the renderer reaches its halt first and ignores it
    JobOutcome outcome = recorder.await();

    assertEquals(DONE, outcome.kind(), "finishing cleared the deadline: " + outcome);
    assertFalse(outcome.done().stopped(), "the job ran to its halt, with its denoised image");
    long waitedMs = millisSince(recorder.finishedNanos, stopAt);
    assertTrue(waitedMs > graceMs, "the done came " + waitedMs + " ms after the stop, past TH-05");
    assertTrue(logContains(FakeRenderer.STOP_RECEIVED), "the stop went out before finishing came back");
    assertEquals(Arrays.asList(Status.LOADING, Status.RENDERING, Status.FINISHING), recorder.phases());
    assertTrue(alive(pid));
    assertEquals(pid, client.pid().getAsLong(), "the renderer stays");
  }

  @Test
  @Tag("BL-028")
  void stopSendsNothingDuringFinishing() throws Exception {
    RendererClient client = client(fake("finishing"), stopTimings(TEST_GRACE_MS, TEST_GRACE_MS, TEST_GRACE_MS));
    Recorder recorder = new Recorder();
    RenderHandle handle = client.render(request(jobFolder("finishing"), "draft"), "Home A", recorder);
    awaitTrue(() -> recorder.phases().contains(Status.FINISHING), "the job is finishing");

    handle.stop();
    handle.stop();
    JobOutcome outcome = recorder.await();

    assertEquals(DONE, outcome.kind());
    assertFalse(outcome.done().stopped());
    assertFalse(logContains(FakeRenderer.STOP_RECEIVED), "no stop was written once the job was finishing");
  }

  @Test
  void tooLargeEndsTheJob() throws Exception {
    RendererClient client = client("too-large");
    Recorder recorder = new Recorder();

    client.render(request(jobFolder("too large"), "high"), "Home A", recorder);
    JobOutcome outcome = recorder.await();

    assertEquals(ERROR, outcome.kind());
    RendererError error = outcome.error();
    assertEquals(RendererError.TOO_LARGE, error.code());
    assertEquals(FakeRenderer.TOO_LARGE, error.message());
    assertEquals(Integer.valueOf(FakeRenderer.TOO_LARGE_NEED_MB), error.needMB());
    assertEquals(Integer.valueOf(FakeRenderer.TOO_LARGE_FREE_MB), error.freeMB());
    assertEquals(Integer.valueOf(FakeRenderer.TOO_LARGE_OTHERS_MB), error.othersMB());
    assertArrayEquals(new int[] {FakeRenderer.TOO_LARGE_FITS_WIDTH, FakeRenderer.TOO_LARGE_FITS_HEIGHT}, error.fits());
    assertEquals("image", error.part());
    assertTrue(recorder.phases().isEmpty(), "refused before its first status");
    assertNull(client.busyOwner());
    long pid = client.pid().getAsLong();
    Recorder next = new Recorder();
    client.render(request(jobFolder("too large"), "draft"), "Home A", next);
    assertEquals(DONE, next.await().kind(), "the renderer stays up and renders the next job");
    assertEquals(pid, client.pid().getAsLong());
  }

  // ---- the hold: a batch keeps the slot from its first job to its end (P3-2, BL-082, design section 5.5) ----

  private static final String BATCH = "Villa, points of view";

  @Test
  void aHoldRendersJobsOneAfterAnother() throws Exception {
    RendererClient client = client("normal");

    RendererHold hold = client.hold(BATCH);
    assertEquals(BATCH, hold.owner());
    assertEquals(BATCH, client.busyOwner());
    assertFalse(client.pid().isPresent(), "a hold starts nothing");
    Path first = jobFolder("view 1");
    Recorder one = new Recorder();
    hold.render(request(first, "draft"), one);
    JobOutcome firstOutcome = one.await();
    Recorder two = new Recorder();
    hold.render(request(jobFolder("view 2"), "draft"), two);
    JobOutcome secondOutcome = two.await();

    assertEquals(DONE, firstOutcome.kind());
    assertEquals(first.resolve("final.png"), firstOutcome.done().png());
    assertEquals(Arrays.asList(Status.LOADING, Status.RENDERING), one.phases());
    assertEquals(DONE, secondOutcome.kind());
    assertEquals(1, two.finishedCalls.get());
    assertEquals(BATCH, client.busyOwner(), "the slot stays held after its jobs");
    assertTrue(logText().contains("Job for " + BATCH + ": "), "a held job is logged with the hold's owner");
    hold.release();
    assertNull(client.busyOwner());
  }

  @Test
  void aHeldSlotRefusesOtherOwnersBetweenJobs() throws Exception {   // Review Focus 2
    RendererClient client = client("normal");
    RendererHold hold = client.hold(BATCH);
    Recorder one = new Recorder();
    hold.render(request(jobFolder("view 1"), "draft"), one);
    assertEquals(DONE, one.await().kind());
    Path other = jobFolder("other");

    RendererBusyException busy = assertThrows(RendererBusyException.class,
        () -> client.render(request(other, "draft"), "Other", new Recorder()));

    assertEquals(BATCH, busy.owner());
    assertEquals(BATCH, client.busyOwner());
    Recorder two = new Recorder();
    hold.render(request(jobFolder("view 2"), "draft"), two);
    assertEquals(DONE, two.await().kind(), "the hold's next job takes the slot it kept");
    assertFalse(Files.exists(other.resolve("preview.png")) || Files.exists(other.resolve("final.png")),
        "nothing was rendered for the refused job");
    hold.release();
    Recorder afterwards = new Recorder();
    client.render(request(other, "draft"), "Other", afterwards);
    assertEquals(DONE, afterwards.await().kind(), "released, the slot takes another owner's job");
  }

  @Test
  void holdIsRefusedWhileAJobRuns() throws Exception {
    RendererClient client = client("normal");
    Recorder running = new Recorder();
    RenderHandle handle = client.render(request(jobFolder("a"), "high"), "Maison d'été", running);
    running.firstFrame.get(WAIT_S, TimeUnit.SECONDS);

    RendererBusyException busy = assertThrows(RendererBusyException.class, () -> client.hold(BATCH));

    assertEquals("Maison d'été", busy.owner());
    assertEquals("Maison d'été", client.busyOwner());
    handle.stop();
    assertEquals(DONE, running.await().kind());
    RendererHold hold = client.hold(BATCH);
    assertEquals(BATCH, client.busyOwner(), "the job ended: the hold is taken");
    hold.release();
  }

  @Test
  void aSecondHoldIsRefused() throws Exception {
    RendererClient client = client("normal");
    RendererHold first = client.hold(BATCH);

    RendererBusyException busy = assertThrows(RendererBusyException.class,
        () -> client.hold("Chalet, points of view"));

    assertEquals(BATCH, busy.owner());
    assertEquals(BATCH, client.busyOwner());
    first.release();
    RendererHold second = client.hold("Chalet, points of view");
    first.release();   // idempotent: it does not free the slot another hold has
    assertEquals("Chalet, points of view", client.busyOwner());
    second.release();
    assertNull(client.busyOwner());
  }

  @Test
  void releaseFreesTheSlotAndTellsTheBusyListeners() throws Exception {
    RendererClient client = client("normal");
    List<String> ownersSeen = new CopyOnWriteArrayList<String>();
    client.addBusyListener(() -> ownersSeen.add(String.valueOf(client.busyOwner())));

    RendererHold hold = client.hold(BATCH);
    awaitTrue(() -> ownersSeen.size() == 1, "the busy listener runs when the hold is taken");
    Recorder job = new Recorder();
    hold.render(request(jobFolder("view 1"), "draft"), job);
    assertEquals(DONE, job.await().kind());
    hold.release();

    assertNull(client.busyOwner());
    awaitTrue(() -> ownersSeen.size() >= 2, "the busy listener runs when the hold is freed");
    assertEquals(Arrays.asList(BATCH, "null"), ownersSeen, "once taken, once freed: not for the held job");
    hold.release();   // idempotent: no second call
    RendererHold next = client.hold("Chalet, points of view");   // its call comes after any the release posted
    awaitTrue(() -> ownersSeen.size() >= 3, "the busy listener runs for the next hold");
    assertEquals(Arrays.asList(BATCH, "null", "Chalet, points of view"), ownersSeen);
    next.release();
  }

  @Test
  void releaseDuringAJobFreesTheSlotWhenItEnds() throws Exception {
    RendererClient client = client("normal");
    List<String> ownersSeen = new CopyOnWriteArrayList<String>();
    client.addBusyListener(() -> ownersSeen.add(String.valueOf(client.busyOwner())));
    RendererHold hold = client.hold(BATCH);
    awaitTrue(() -> ownersSeen.size() == 1, "the busy listener runs when the hold is taken");
    Recorder job = new Recorder();
    RenderHandle handle = hold.render(request(jobFolder("view 1"), "high"), job);
    job.firstFrame.get(WAIT_S, TimeUnit.SECONDS);
    RendererBusyException ownBusy = assertThrows(RendererBusyException.class,
        () -> hold.render(request(jobFolder("view 2"), "draft"), new Recorder()));
    assertEquals(BATCH, ownBusy.owner(), "the hold's previous job still runs");

    hold.release();

    assertEquals(BATCH, client.busyOwner(), "held until its job ends");
    assertThrows(RendererBusyException.class,
        () -> client.render(request(jobFolder("other"), "draft"), "Other", new Recorder()));
    assertThrows(IllegalStateException.class,
        () -> hold.render(request(jobFolder("view 2"), "draft"), new Recorder()), "a released hold renders nothing");
    handle.stop();
    JobOutcome outcome = job.await();
    assertEquals(DONE, outcome.kind());
    assertTrue(outcome.done().stopped());
    awaitTrue(() -> client.busyOwner() == null, "the slot is freed when the job ends");
    awaitTrue(() -> ownersSeen.size() >= 2, "the busy listener runs when the slot is freed");
    assertEquals(Arrays.asList(BATCH, "null"), ownersSeen);
    Recorder other = new Recorder();
    client.render(request(jobFolder("other"), "draft"), "Other", other);
    assertEquals(DONE, other.await().kind());
  }

  @Test
  void aHeldJobAfterACrashRestartsTheRenderer() throws Exception {
    RendererClient client = client("crash-mid-render");
    RendererHold hold = client.hold(BATCH);
    client.hello().get(WAIT_S, TimeUnit.SECONDS);
    long firstPid = client.pid().getAsLong();
    Path job = jobFolder("crash");
    Recorder one = new Recorder();
    hold.render(request(job, "standard"), one);
    assertEquals(CRASHED, one.await().kind());
    assertFalse(client.pid().isPresent(), "no process runs after the crash");
    assertEquals(BATCH, client.busyOwner(), "the crash does not end the hold");

    Recorder two = new Recorder();
    hold.render(request(job, "draft"), two);   // the folder holds the crash marker: this job renders

    assertEquals(DONE, two.await().kind());
    assertNotEquals(firstPid, client.pid().getAsLong(), "a new renderer");
    assertEquals(2, occurrences(logText(), "Hello: renderer "), "the new renderer said hello");
    assertEquals(1, one.finishedCalls.get());
    hold.release();
    assertNull(client.busyOwner());
  }

  private static int occurrences(String text, String part) {
    int count = 0;
    for (int at = text.indexOf(part); at >= 0; at = text.indexOf(part, at + part.length())) {
      count++;
    }
    return count;
  }

  // ---- brightness (AC-31-2) ----

  @Test
  @Tag("AC-31-2")
  void AC_31_2_toneOfAFinishedJobCompletesWithToned() throws Exception {
    RendererClient client = client("tone");
    Path job = jobFolder("Maison d'été/jöb Ω 1");
    Recorder recorder = new Recorder();
    client.render(request(job, "draft"), "Maison d'été", recorder);
    JobOutcome outcome = recorder.await();
    assertEquals(DONE, outcome.kind());
    assertEquals(Double.valueOf(0.0), outcome.done().exposureEv(), "final.png has the package's exposure");
    byte[] before = Files.readAllBytes(job.resolve("final.png"));

    CompletableFuture<Toned> answer = client.tone(job, 2 / 3.0);
    Toned toned = answer.get(WAIT_S, TimeUnit.SECONDS);

    assertEquals(job, toned.job(), "matched by the job, non-ASCII folder included");
    assertEquals(job.resolve("final.png"), toned.image());
    assertEquals(2 / 3.0, toned.exposureEv(), 0.0);
    assertNull(toned.message());
    assertFalse(Arrays.equals(before, Files.readAllBytes(job.resolve("final.png"))), "final.png was re-toned");

    // Two re-tones at once, as two dialogs would ask: each answer goes to its own request.
    Path other = jobFolder("other");
    FakeRenderer.writeGrey(10, other.resolve("final.png"));
    Path gone = temp.resolve("Sunroom jobs").resolve("pruned");
    CompletableFuture<Toned> forGone = client.tone(gone, -1.0);
    CompletableFuture<Toned> forOther = client.tone(other, 1.0);
    Toned otherToned = forOther.get(WAIT_S, TimeUnit.SECONDS);
    Toned goneToned = forGone.get(WAIT_S, TimeUnit.SECONDS);
    assertEquals(other.resolve("final.png"), otherToned.image());
    assertEquals(1.0, otherToned.exposureEv(), 0.0);
    assertEquals(gone, goneToned.job());
    assertNull(goneToned.image(), "a folder that is gone cannot be re-toned");
    assertTrue(goneToned.message().contains(gone.toString()), goneToned.message());
    assertTrue(logText().contains(gone.toString()), "a re-tone that failed is logged");
    assertNull(client.busyOwner(), "a re-tone never takes the job slot");
  }

  @Test
  @Tag("AC-31-2")
  void AC_31_2_toneOfTheRunningJobIsSentWithoutWaiting() throws Exception {
    RendererClient client = client("tone");
    Path job = jobFolder("Maison d'été/running Ω");
    Recorder recorder = new Recorder();
    RenderHandle handle = client.render(request(job, "high"), "Maison d'été", recorder);
    Frame first = recorder.firstFrame.get(WAIT_S, TimeUnit.SECONDS);
    assertEquals(Double.valueOf(0.0), first.exposureEv());

    long sending = System.nanoTime();
    handle.tone(-2 / 3.0);
    long sentMs = millisSince(System.nanoTime(), sending);
    awaitTrue(() -> lastFrameExposure(recorder) == -2 / 3.0, "a frame toned with the new exposure");
    handle.stop();
    JobOutcome outcome = recorder.await();

    assertTrue(sentMs < 100, "tone() waited " + sentMs + " ms for nothing");
    assertEquals(DONE, outcome.kind());
    assertEquals(Double.valueOf(-2 / 3.0), outcome.done().exposureEv(), "final.png has it too");
    assertTrue(logText().contains(FakeRenderer.RUNNING_JOB_TONED + (-2 / 3.0)),
        "the renderer took it for the running job: the job string is the render's");
    handle.tone(1.0);   // the job is over: nothing is sent (the renderer would re-tone the folder and answer)
    Thread.sleep(500);
    assertFalse(logText().contains("nobody waits for"), "no toned came for a tone of the running job");
  }

  @Test
  void aTonedNobodyWaitsForIsLoggedAndDropped() throws Exception {
    RendererClient client = client("tone");
    Path job = jobFolder("twice");
    FakeRenderer.writeGrey(10, job.resolve("final.png"));
    Files.write(job.resolve(FakeRenderer.ANSWER_TWICE), new byte[0]);

    assertEquals(1.0, client.tone(job, 1.0).get(WAIT_S, TimeUnit.SECONDS).exposureEv(), 0.0);
    awaitTrue(() -> logContains("nobody waits for"), "the second toned is logged");
    Files.delete(job.resolve(FakeRenderer.ANSWER_TWICE));

    assertEquals(2.0, client.tone(job, 2.0).get(WAIT_S, TimeUnit.SECONDS).exposureEv(), 0.0,
        "the stray answer did not complete the next request");
  }

  /**
   * A toned nobody asked for (here 2.0, before the answer to 1.0) goes to the request of its own value, not to the
   * oldest one: each request gets the answer with its value, and the one left over is logged and dropped.
   */
  @Test
  @Tag("AC-31-2")
  void AC_31_2_aStrayTonedBeforeTheRequestedOneGoesToTheRequestOfItsValue() throws Exception {
    RendererClient client = client("tone");
    Path job = jobFolder("stray Ω");
    FakeRenderer.writeGrey(10, job.resolve("final.png"));
    Files.write(job.resolve(FakeRenderer.STRAY_FIRST), "2.0".getBytes(StandardCharsets.US_ASCII));
    client.hello().get(WAIT_S, TimeUnit.SECONDS);

    CompletableFuture<Toned> one = client.tone(job, 1.0);   // answered by a stray 2.0 first, then 1.0
    CompletableFuture<Toned> two = client.tone(job, 2.0);

    assertEquals(1.0, one.get(WAIT_S, TimeUnit.SECONDS).exposureEv(), 0.0, "the request for 1.0 got 1.0");
    assertEquals(2.0, two.get(WAIT_S, TimeUnit.SECONDS).exposureEv(), 0.0, "the request for 2.0 got 2.0");
    assertEquals(job.resolve("final.png"), one.get().image());
    awaitTrue(() -> logContains("nobody waits for"), "the answer left over is logged and dropped");

    // With no request of its value waiting, an answer still goes to the oldest request for the job.
    Files.write(job.resolve(FakeRenderer.STRAY_FIRST), "-1.0".getBytes(StandardCharsets.US_ASCII));
    assertEquals(-1.0, client.tone(job, 0.5).get(WAIT_S, TimeUnit.SECONDS).exposureEv(), 0.0);
  }

  @Test
  void aReToneStillWaitingFailsWhenTheRendererExits() throws Exception {
    RendererClient client = client("tone");
    Path job = jobFolder("slow");
    FakeRenderer.writeGrey(10, job.resolve("final.png"));
    Files.write(job.resolve(FakeRenderer.SLOW_RETONE), new byte[0]);
    client.hello().get(WAIT_S, TimeUnit.SECONDS);

    CompletableFuture<Toned> answer = client.tone(job, 1.0);
    client.close();

    ExecutionException failure = assertThrows(ExecutionException.class, () -> answer.get(WAIT_S, TimeUnit.SECONDS));
    assertTrue(failure.getCause() instanceof RendererUnavailableException, String.valueOf(failure.getCause()));
    Reason exited = ((RendererUnavailableException) failure.getCause()).why();
    assertEquals("exited", exited.key(), "the renderer exited at bye, after its hello");
    assertEquals("The renderer exited with code 0", exited.english());
    assertEquals("The renderer exited with code 0", ReasonTest.text(exited));
    ExecutionException closed = assertThrows(ExecutionException.class,
        () -> client.tone(job, 1.0).get(WAIT_S, TimeUnit.SECONDS));
    assertTrue(((RendererUnavailableException) closed.getCause()).reason().contains("closed"));
  }

  @Test
  void aToneTheRendererWouldRefuseIsRefusedHere() {
    RendererClient client = client("tone");
    assertThrows(IllegalArgumentException.class, () -> client.tone(Paths.get("relative"), 1.0));
    assertThrows(IllegalArgumentException.class, () -> client.tone(temp, Double.NaN));
    assertFalse(client.pid().isPresent(), "nothing was started for it");
  }

  private static double lastFrameExposure(Recorder recorder) {
    List<Frame> frames = recorder.frames();
    Double exposure = frames.get(frames.size() - 1).exposureEv();
    return exposure != null ? exposure : Double.NaN;
  }

  private boolean logContains(String text) {
    try {
      return logText().contains(text);
    } catch (IOException notYet) {
      return false;
    }
  }

  @Test
  void theCommandsEnvironmentReachesTheRenderer() throws Exception {
    RendererCommand command = fake("normal")
        .withEnvironment(Collections.singletonMap(FakeRenderer.NOTE_VARIABLE, "set by the client"));
    RendererClient client = client(command, ClientTimings.from(ExportConfig.load()));

    assertTrue(client.hello().get(WAIT_S, TimeUnit.SECONDS).notes().contains("set by the client"));
  }

  @Test
  void theSessionClientIsShared() {
    assertSame(RendererClient.session(), RendererClient.session());
  }
}
