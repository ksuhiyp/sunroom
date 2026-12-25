// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import java.awt.image.BufferedImage;
import java.io.BufferedReader;
import java.io.FileDescriptor;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.PrintStream;
import java.io.StringWriter;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.InvalidPathException;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.StandardCopyOption;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import javax.imageio.ImageIO;
import sh3dgpu.exporter.JsonWriter;

/**
 * A scripted renderer for {@link RendererClientTest}, run as its own JVM:
 * {@code java -cp <test class path> sh3dgpu.sidecar.FakeRenderer <scenario>}. It speaks protocol v1 as the real
 * renderer does ({@code docs/protocol-v1.md}): ASCII-escaped JSON lines out, UTF-8 lines in; {@code hello} first;
 * after an accepted {@code render}, {@code status loading} first, {@code bad-scene} when {@code job}/{@code scene}
 * is not a file; frames whose {@code preview.png} is written to a temporary file and moved; {@code done} with the
 * absolute paths of {@code final.png} and {@code final.exr} in the job folder; {@code stop} ends the job with a
 * stopped {@code done}; {@code busy} while a job runs; {@code bad-message} for a line it cannot act on;
 * {@code bye} or the end of input stops the job, lets its {@code done} out and exits 0. Its stderr carries one
 * line, {@code FakeRenderer <scenario> started}.
 *
 * <p>The preset sets the job's length: {@code draft} (or none) 3 frames, {@code standard} 6, {@code high} 600; one
 * frame every {@value #FRAME_MS} ms. The images are tiny PNGs; {@code final.exr} is a placeholder, not an EXR.
 *
 * <p>Scenarios (the plan's ten, then two for ruling R-T2a):
 * <ul>
 * <li>{@code normal}: as above, one CUDA GPU, no notes;
 * <li>{@code no-gpu}: no device, the renderer's note; jobs render on the CPU with its note;
 * <li>{@code start-error}: {@code error internal} instead of {@code hello}, then exit 1;
 * <li>{@code protocol-2}: a {@code hello} with protocol 2;
 * <li>{@code silent}: writes nothing and reads nothing;
 * <li>{@code crash-mid-render}: the first job in a job folder halts the JVM (exit {@value #CRASH_EXIT}) after its
 *     second frame, leaving {@value #CRASH_MARKER} there (the wall-clock time of the halt, in epoch milliseconds);
 *     a job in a folder holding that file renders normally;
 * <li>{@code ignore-stop}: jobs render without end and ignore {@code stop}, {@code bye} and the end of input;
 * <li>{@code out-of-memory}: the first job ends with {@code error out-of-memory} after {@code status loading}; the
 *     process stays up and later jobs render;
 * <li>{@code bad-message}: the first {@code render} gets {@code error bad-message} and starts nothing; later jobs
 *     send {@code error busy} and {@code error bad-message} after {@code status loading} (as if stray lines were
 *     refused) and then render normally;
 * <li>{@code preparing-gpu}: {@code status preparing-gpu} after {@code loading}, then a normal job;
 * <li>{@code garbled-hello}: the first line is not JSON;
 * <li>{@code garbled-line}: after {@code status loading} a truncated line, then the job goes on;
 * <li>{@code tone}: a renderer 0.2.0, which tones: frames carry {@code exposure_EV} and {@code done} its
 *     {@code exposure}; a {@code tone} for the running job's folder (compared as paths) sets the exposure of its next
 *     frames and of its {@code done}, with no answer; any other {@code tone} is a re-tone, run one at a time in order
 *     on a worker thread and answered by one {@code toned}: {@code final.png} rewritten in a grey that grows with the
 *     exposure, or no image and a message when the folder holds no {@code final.png}. A folder holding
 *     {@value #SLOW_RETONE} takes {@value #SLOW_RETONE_MS} ms to re-tone; one holding {@value #ANSWER_TWICE} gets
 *     its {@code toned} twice; one holding {@value #STRAY_FIRST} (an exposure, as text) gets, once, a {@code toned}
 *     with that exposure {@value #STRAY_DELAY_MS} ms before the real one, as a running job's {@code tone} that reached
 *     the renderer after its {@code done} would give. The other scenarios are a renderer 0.1.0: {@code tone} is an
 *     unknown type ({@code bad-message}).
 * </ul>
 * Four more for the stop deadlines of a renderer 0.13.0 (P3-3 Task 9), with {@value #SLOW_MS} ms for what is slow:
 * <ul>
 * <li>{@code slow-load}: after {@code status loading} the job stays loading until it is stopped (or for ten times
 *     {@value #SLOW_MS} ms, then renders); a stop is answered by a stopped {@code done} after {@value #SLOW_MS} ms,
 *     with no {@code rendering};
 * <li>{@code slow-stopping}: the job renders without end; on {@code stop} it sends {@code status stopping}, then a
 *     stopped {@code done} after {@value #SLOW_MS} ms. A job folder holding {@value #LATE_STOPPING} (milliseconds, as
 *     text) waits that long after the stop before it sends {@code stopping};
 * <li>{@code finishing}: frames to the preset's halt whatever {@code stop} says (a stop that crosses
 *     {@code finishing} on the pipe changes nothing), then {@code status finishing}, then {@code done} (not stopped)
 *     after {@value #SLOW_MS} ms;
 * <li>{@code too-large}: the first job ends with {@code error too-large} ({@value #TOO_LARGE_NEED_MB} MiB needed,
 *     {@value #TOO_LARGE_FREE_MB} free, {@value #TOO_LARGE_OTHERS_MB} used by others, {@code fits}
 *     {@value #TOO_LARGE_FITS_WIDTH} x {@value #TOO_LARGE_FITS_HEIGHT}, {@code part} image) and no {@code status};
 *     the process stays up and later jobs render.
 * </ul>
 * In every scenario a job folder holding {@value #STOP_WITHIN} (seconds, as text) gives the job's first status that
 * {@code stopWithin_s}, and one holding {@value #LATE_STATUS} (milliseconds) delays the first status that long, the
 * job's stop flag aside (as a {@code loading} already on the pipe when the stop is sent); one holding
 * {@value #LATE_SECOND_STATUS} (milliseconds) does the same for the status after {@code loading}, and in scenario
 * {@code preparing-gpu} one holding {@value #COMPILE} (milliseconds) makes the compile that long. Every {@code stop} the fake
 * reads is written to stderr ({@value #STOP_RECEIVED}), so to the client's log.
 * The environment variable {@value #NOTE_VARIABLE}, when set, is added to the {@code hello} notes. Whatever
 * happens, the JVM halts after {@value #LIFETIME_MS} ms, so a test run never leaves one behind.
 */
public final class FakeRenderer {
  static final List<String> SCENARIOS = Collections.unmodifiableList(Arrays.asList("normal", "no-gpu",
      "start-error", "protocol-2", "silent", "crash-mid-render", "ignore-stop", "out-of-memory", "bad-message",
      "preparing-gpu", "garbled-hello", "garbled-line", "tone", "slow-load", "slow-stopping", "finishing",
      "too-large"));
  /** What a tone for the running job writes to stderr (so to the client's log), followed by the exposure. */
  static final String RUNNING_JOB_TONED = "FakeRenderer: the running job's exposure is now ";
  static final String SLOW_RETONE = "fake-slow-retone";
  static final long SLOW_RETONE_MS = 10_000;
  static final String ANSWER_TWICE = "fake-answer-twice";
  /** Holds an exposure: the next re-tone of the folder first sends a toned with it, after a short delay. */
  static final String STRAY_FIRST = "fake-stray-first";
  static final long STRAY_DELAY_MS = 300;
  static final double AUTO_EV = -1.5;
  static final String GPU_NAME = "Fake GPU";
  static final String NO_GPU_NOTE = "no CUDA GPU found: renders use the CPU";
  static final String CPU_NOTE = "no CUDA GPU found: rendered on the CPU";
  static final String STOPPED_NOTE = "stopped: not denoised";
  static final String START_ERROR = "start-up failed: ImportError: the fake LuxCore cannot load";
  static final String OUT_OF_MEMORY = "CUDA_ERROR_OUT_OF_MEMORY: out of memory (fake)";
  static final String CRASH_MARKER = "fake-crashed";
  static final int CRASH_EXIT = 3;
  static final String NOTE_VARIABLE = "SUNROOM_FAKE_NOTE";
  static final long FRAME_MS = 50;
  /** How long the slow step of {@code slow-load}, {@code slow-stopping} and {@code finishing} takes. */
  static final long SLOW_MS = 1_000;
  /** Holds seconds, as text: the job's first status carries them as {@code stopWithin_s}. */
  static final String STOP_WITHIN = "fake-stop-within";
  /** Holds milliseconds, as text: the job's first status comes that late. */
  static final String LATE_STATUS = "fake-late-status";
  /** Holds milliseconds, as text: {@code slow-stopping} sends {@code stopping} that long after the stop. */
  static final String LATE_STOPPING = "fake-late-stopping";
  /**
   * Holds milliseconds, as text: the job's status after {@code loading} ({@code preparing-gpu} in scenario
   * {@code preparing-gpu}, {@code rendering} in the others) comes that long after it, and is sent whatever the stop
   * flag says (as one already on the pipe when the stop is sent).
   */
  static final String LATE_SECOND_STATUS = "fake-late-second-status";
  /** Holds milliseconds, as text: scenario {@code preparing-gpu}'s compile takes that long and cannot be stopped. */
  static final String COMPILE = "fake-compile";
  /** What the fake writes to stderr, so to the client's log, for every {@code stop} it reads. */
  static final String STOP_RECEIVED = "FakeRenderer: stop received";
  static final int TOO_LARGE_NEED_MB = 9216;
  static final int TOO_LARGE_FREE_MB = 6144;
  static final int TOO_LARGE_OTHERS_MB = 1100;
  static final int TOO_LARGE_FITS_WIDTH = 3072;
  static final int TOO_LARGE_FITS_HEIGHT = 2304;
  static final String TOO_LARGE = "the job needs 9.0 GB of GPU memory and 6.0 GB is free (fake)";
  static final long LIFETIME_MS = 60_000;

  private final String scenario;
  private final PrintStream out = new PrintStream(new FileOutputStream(FileDescriptor.out), false);
  private final Object state = new Object();
  /** The re-tone worker of scenario {@code tone}: one daemon thread, so queued re-tones die with the process. */
  private final ExecutorService retoner = Executors.newSingleThreadExecutor(runnable -> {
    Thread thread = new Thread(runnable, "retone");
    thread.setDaemon(true);
    return thread;
  });
  /** The running job, null when idle; guarded by {@link #state}. */
  private Job running;
  private Thread worker;
  private int rendersReceived;
  private int jobsAccepted;

  private FakeRenderer(String scenario) {
    this.scenario = scenario;
  }

  public static void main(String[] args) throws IOException, InterruptedException {
    if (args.length != 1 || !SCENARIOS.contains(args[0])) {
      System.err.println("usage: FakeRenderer " + SCENARIOS);
      System.exit(2);
    }
    System.setProperty("java.awt.headless", "true");   // the PNGs need no display (and WSL has no X libraries)
    Thread guard = new Thread(() -> {
      try {
        Thread.sleep(LIFETIME_MS);
      } catch (InterruptedException e) {
        // halt anyway
      }
      Runtime.getRuntime().halt(99);
    }, "lifetime guard");
    guard.setDaemon(true);
    guard.start();
    new FakeRenderer(args[0]).serve();
  }

  private void serve() throws IOException, InterruptedException {
    System.err.println("FakeRenderer " + scenario + " started");
    System.err.flush();
    if (scenario.equals("start-error")) {
      send(error(RendererMessages.RendererError.INTERNAL, START_ERROR));
      System.exit(1);
    } else if (scenario.equals("silent")) {
      for (;;) {
        Thread.sleep(LIFETIME_MS);   // the lifetime guard halts first
      }
    } else if (scenario.equals("garbled-hello")) {
      sendRaw("LuxCore 2.10.1 says hello, not in JSON");
    } else {
      send(hello());
    }
    BufferedReader in = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
    String line;
    while ((line = in.readLine()) != null) {
      if (!handle(line)) {
        break;
      }
    }
    // bye or the end of input: stop the job, let its done out, exit 0 (ignore-stop: never)
    Thread job;
    synchronized (state) {
      if (running != null && !scenario.equals("ignore-stop")) {
        running.stopped = true;
      }
      job = worker;
    }
    if (job != null) {
      job.join();
    }
    System.exit(0);
  }

  /** Acts on one input line; false after {@code bye}. */
  private boolean handle(String line) {
    Object tree;
    try {
      tree = JsonReader.parse(line);
    } catch (IllegalArgumentException e) {
      send(error(RendererMessages.RendererError.BAD_MESSAGE, "not a JSON line: " + e.getMessage()));
      return true;
    }
    if (!(tree instanceof Map)) {
      send(error(RendererMessages.RendererError.BAD_MESSAGE, "a message is a JSON object"));
      return true;
    }
    Map<?, ?> message = (Map<?, ?>) tree;
    Object type = message.get("type");
    if ("bye".equals(type)) {
      return false;
    } else if ("stop".equals(type)) {
      System.err.println(STOP_RECEIVED);
      System.err.flush();
      synchronized (state) {
        if (running != null && !scenario.equals("ignore-stop") && !scenario.equals("finishing")) {
          running.stopped = true;
        }
      }
    } else if ("render".equals(type)) {
      render(message);
    } else if ("tone".equals(type) && scenario.equals("tone")) {
      tone(message);
    } else {
      send(error(RendererMessages.RendererError.BAD_MESSAGE, "unknown message type " + type));
    }
    return true;
  }

  private void render(Map<?, ?> message) {
    rendersReceived++;
    Object job = message.get("job");
    Object scene = message.get("scene");
    Object preset = message.get("preset");
    Path folder = null;
    try {
      folder = job instanceof String && !((String) job).isEmpty() ? Paths.get((String) job) : null;
    } catch (InvalidPathException e) {
      // refused below
    }
    if (folder == null || !folder.isAbsolute() || !(scene instanceof String) || ((String) scene).isEmpty()) {
      send(error(RendererMessages.RendererError.BAD_MESSAGE, "render: job must be an absolute path, not " + job));
      return;
    }
    if (preset != null && !Arrays.asList("draft", "standard", "high").contains(preset)) {
      send(error(RendererMessages.RendererError.BAD_MESSAGE, "render: preset must be draft, standard or high"));
      return;
    }
    if (scenario.equals("bad-message") && rendersReceived == 1) {
      send(error(RendererMessages.RendererError.BAD_MESSAGE, "render: the fake refuses its first render"));
      return;
    }
    synchronized (state) {
      if (running != null) {
        send(error(RendererMessages.RendererError.BUSY, "a render is already running"));
        return;
      }
      jobsAccepted++;
      Job accepted = new Job(folder, (String) scene, (String) preset, jobsAccepted);
      running = accepted;
      worker = new Thread(accepted::run, "render-job");
      worker.start();
    }
  }

  /** A {@code tone} (scenario {@code tone}): the running job's exposure, or a re-tone queued for the worker. */
  private void tone(Map<?, ?> message) {
    Object job = message.get("job");
    Object exposure = message.get("exposure_EV");
    Path folder = null;
    try {
      folder = job instanceof String && !((String) job).isEmpty() ? Paths.get((String) job) : null;
    } catch (InvalidPathException e) {
      // refused below
    }
    if (folder == null || !folder.isAbsolute() || !(exposure instanceof Number)
        || Math.abs(((Number) exposure).doubleValue()) > 20) {
      send(error(RendererMessages.RendererError.BAD_MESSAGE, "tone: job and exposure_EV must be valid"));
      return;
    }
    double ev = ((Number) exposure).doubleValue();
    synchronized (state) {
      if (running != null && running.folder.equals(folder)) {
        running.exposure = ev;
        System.err.println(RUNNING_JOB_TONED + ev);
        System.err.flush();
        return;
      }
    }
    Path target = folder;
    retoner.execute(() -> retone((String) job, target, ev));
  }

  /** One re-tone, on the worker: final.png rewritten, then {@code toned}. */
  private void retone(String job, Path folder, double ev) {
    try {
      Path stray = folder.resolve(STRAY_FIRST);
      if (Files.exists(stray)) {   // once: a toned nobody asked for comes first, as after a late tone of a job
        double strayEv = Double.parseDouble(new String(Files.readAllBytes(stray), StandardCharsets.US_ASCII).trim());
        Files.delete(stray);
        Thread.sleep(STRAY_DELAY_MS);
        send(retoned(job, folder, strayEv));
      }
      if (Files.exists(folder.resolve(SLOW_RETONE))) {
        Thread.sleep(SLOW_RETONE_MS);
      }
    } catch (Throwable e) {
      // the real answer still comes
    }
    Map<String, Object> toned = retoned(job, folder, ev);
    send(toned);
    if (Files.exists(folder.resolve(ANSWER_TWICE))) {
      send(toned);
    }
  }

  /** final.png rewritten with {@code ev}, and the {@code toned} that says so (or why not). */
  private static Map<String, Object> retoned(String job, Path folder, double ev) {
    Map<String, Object> toned = object("type", "toned", "job", job, "image", null, "exposure_EV", ev,
        "message", null);
    try {
      Path png = folder.resolve("final.png");
      if (!Files.isRegularFile(png)) {
        toned.put("message", job + " could not be re-toned: it holds no final.npz");
      } else {
        writeGrey(Math.max(0, Math.min(255, (int) Math.round(128 + 40 * ev))), folder.resolve("final.tmp.png"));
        Files.move(folder.resolve("final.tmp.png"), png, StandardCopyOption.REPLACE_EXISTING,
            StandardCopyOption.ATOMIC_MOVE);
        toned.put("image", png.toString());
      }
    } catch (Throwable e) {
      toned.put("message", job + " could not be re-toned: " + e);
    }
    return toned;
  }

  /** One job, on its own thread, as the real renderer's worker. */
  private final class Job {
    private final Path folder;
    private final String scene;
    private final String preset;
    private final int number;
    private final long start = System.nanoTime();
    volatile boolean stopped;
    /** Scenario {@code tone}: the exposure of the next frame and of the final image. */
    volatile double exposure;

    Job(Path folder, String scene, String preset, int number) {
      this.folder = folder;
      this.scene = scene;
      this.preset = preset;
      this.number = number;
    }

    void run() {
      Map<String, Object> result;
      try {
        result = render();
      } catch (Throwable e) {   // a fault of the fake must end the job, not hang the test
        result = error(RendererMessages.RendererError.INTERNAL, e.toString());
      }
      synchronized (state) {   // the result and the end of the job are one step: a render sent on done is not busy
        running = null;
        send(result);
      }
    }

    private Map<String, Object> render() throws IOException, InterruptedException {
      if (scenario.equals("too-large") && number == 1) {   // checked before the first status, which never comes
        Map<String, Object> tooLarge = error(RendererMessages.RendererError.TOO_LARGE, TOO_LARGE);
        tooLarge.put("needMB", TOO_LARGE_NEED_MB);
        tooLarge.put("freeMB", TOO_LARGE_FREE_MB);
        tooLarge.put("othersMB", TOO_LARGE_OTHERS_MB);
        tooLarge.put("fits", object("width", TOO_LARGE_FITS_WIDTH, "height", TOO_LARGE_FITS_HEIGHT));
        tooLarge.put("part", "image");
        return tooLarge;
      }
      String late = marker(LATE_STATUS);
      if (late != null) {
        Thread.sleep(Long.parseLong(late));
      }
      Map<String, Object> loading = status(RendererMessages.Status.LOADING);
      String stopWithin = marker(STOP_WITHIN);
      if (stopWithin != null) {
        loading.put("stopWithin_s", Double.parseDouble(stopWithin));
      }
      send(loading);
      if (!Files.isRegularFile(folder.resolve(scene))) {
        return error(RendererMessages.RendererError.BAD_SCENE, "cannot read " + folder.resolve(scene));
      }
      if (scenario.equals("out-of-memory") && number == 1) {
        return error(RendererMessages.RendererError.OUT_OF_MEMORY, OUT_OF_MEMORY);
      } else if (scenario.equals("slow-load")) {
        long loaded = System.nanoTime() + TimeUnit.MILLISECONDS.toNanos(10 * SLOW_MS);
        while (!stopped && System.nanoTime() - loaded < 0) {
          Thread.sleep(10);
        }
        if (stopped) {
          Thread.sleep(SLOW_MS);   // the stop is seen at the end of a long step: a stopped done, nothing rendered
        }
      } else if (scenario.equals("bad-message")) {
        send(error(RendererMessages.RendererError.BUSY, "a render is already running"));
        send(error(RendererMessages.RendererError.BAD_MESSAGE, "not a JSON line: stray"));
      } else if (scenario.equals("garbled-line")) {
        sendRaw("{\"type\": \"frame\", \"image\"");
      }
      String lateSecond = marker(LATE_SECOND_STATUS);
      if (lateSecond != null) {
        Thread.sleep(Long.parseLong(lateSecond));
      }
      if (scenario.equals("preparing-gpu")) {
        send(status(RendererMessages.Status.PREPARING_GPU));
        String compile = marker(COMPILE);
        Thread.sleep(compile == null ? 4 * FRAME_MS : Long.parseLong(compile));
      }
      boolean endless = scenario.equals("ignore-stop") || scenario.equals("garbled-line")
          || scenario.equals("slow-stopping");
      int frames = endless ? Integer.MAX_VALUE : "high".equals(preset) ? 600 : "standard".equals(preset) ? 6 : 3;
      int seq = 0;
      if (!stopped || lateSecond != null && !scenario.equals("preparing-gpu")) {
        send(status(RendererMessages.Status.RENDERING));
      }
      Double firstSample = null;
      while (seq < frames && !stopped) {
        Thread.sleep(FRAME_MS);
        seq++;
        if (firstSample == null) {
          firstSample = seconds();
        }
        writePng(seq, folder.resolve("preview.tmp.png"));
        Files.move(folder.resolve("preview.tmp.png"), folder.resolve("preview.png"),
            StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
        Map<String, Object> frame = object("type", "frame", "image", folder.resolve("preview.png").toString(),
            "seq", seq, "samples", 4 * seq, "target", endless ? 0 : 4 * frames,
            "progress", endless ? 0 : Math.min(100, 100 * seq / frames), "elapsed_s", seconds());
        if (scenario.equals("tone")) {
          frame.put("exposure_EV", exposure);
        }
        send(frame);
        if (scenario.equals("crash-mid-render") && seq == 2 && !Files.exists(folder.resolve(CRASH_MARKER))) {
          Files.write(folder.resolve(CRASH_MARKER),   // when it crashed, for the test's TH-06 clock
              Long.toString(System.currentTimeMillis()).getBytes(StandardCharsets.US_ASCII));
          Runtime.getRuntime().halt(CRASH_EXIT);
        }
      }
      if (scenario.equals("slow-stopping") && stopped) {
        String lateStopping = marker(LATE_STOPPING);
        if (lateStopping != null) {
          Thread.sleep(Long.parseLong(lateStopping));
        }
        send(status(RendererMessages.Status.STOPPING));
        Thread.sleep(SLOW_MS);   // the stopped write of a large image
      } else if (scenario.equals("finishing") && !stopped) {   // stopped only by bye or the end of input
        send(status(RendererMessages.Status.FINISHING));
        Thread.sleep(SLOW_MS);   // the denoise and the final writes
      }
      double finalExposure = exposure;   // a tone that comes after this is not in final.png
      writePng(seq, folder.resolve("final.png"));
      Files.write(folder.resolve("final.exr"), "not an EXR: FakeRenderer\n".getBytes(StandardCharsets.US_ASCII));
      boolean gpu = !scenario.equals("no-gpu");
      List<String> notes = new ArrayList<String>();
      if (!gpu) {
        notes.add(CPU_NOTE);
      }
      if (stopped) {
        notes.add(STOPPED_NOTE);
      }
      Map<String, Object> done = object("type", "done",
          "images", object("png", folder.resolve("final.png").toString(),
              "exr", folder.resolve("final.exr").toString()),
          "stopped", stopped, "device", gpu ? "gpu" : "cpu", "deviceName", gpu ? GPU_NAME : "Fake CPU",
          "samples", 4 * seq,
          "times", object("load_s", 0.001, "firstSample_s", firstSample, "render_s", seconds(), "denoise_s", 0.0),
          "vramPeakMB", gpu ? 1234 : null, "notes", notes);
      if (scenario.equals("tone")) {
        done.put("exposure", object("tonemap", "auto", "auto_EV", AUTO_EV, "exposure_EV", finalExposure));
      }
      return done;
    }

    private Double seconds() {
      return Math.round((System.nanoTime() - start) / 1e6) / 1000.0;
    }

    private Map<String, Object> status(String phase) {
      return object("type", "status", "phase", phase, "elapsed_s", seconds());
    }

    /** The text of the marker file {@code name} in the job folder, trimmed; null when there is none. */
    private String marker(String name) throws IOException {
      Path file = folder.resolve(name);
      return Files.isRegularFile(file)
          ? new String(Files.readAllBytes(file), StandardCharsets.US_ASCII).trim() : null;
    }
  }

  private Map<String, Object> hello() {
    List<Object> devices = new ArrayList<Object>();
    List<String> notes = new ArrayList<String>();
    if (scenario.equals("no-gpu")) {
      notes.add(NO_GPU_NOTE);
    } else {
      devices.add(object("name", GPU_NAME, "type", "CUDA_GPU", "vramMB", 8191, "driver", "621.01"));
    }
    String extra = System.getenv(NOTE_VARIABLE);
    if (extra != null) {
      notes.add(extra);
    }
    return object("type", "hello", "protocol", scenario.equals("protocol-2") ? 2 : 1,
        "renderer", scenario.equals("tone") ? "0.2.0" : "0.1.0", "luxcore", "2.10.1", "devices", devices,
        "optix", false, "notes", notes);
  }

  private static Map<String, Object> error(String code, String message) {
    return object("type", "error", "code", code, "message", message);
  }

  private static Map<String, Object> object(Object... keysAndValues) {
    Map<String, Object> object = new LinkedHashMap<String, Object>();
    for (int i = 0; i < keysAndValues.length; i += 2) {
      object.put((String) keysAndValues[i], keysAndValues[i + 1]);
    }
    return object;
  }

  private static void writePng(int shade, Path file) throws IOException {
    writeGrey(shade * 40 % 256, file);
  }

  /** A tiny PNG in one grey, 0 to 255. */
  static void writeGrey(int grey, Path file) throws IOException {
    BufferedImage image = new BufferedImage(8, 6, BufferedImage.TYPE_INT_RGB);
    for (int y = 0; y < image.getHeight(); y++) {
      for (int x = 0; x < image.getWidth(); x++) {
        image.setRGB(x, y, grey * 0x010101);
      }
    }
    if (!ImageIO.write(image, "png", file.toFile())) {
      throw new IOException("no PNG writer");
    }
  }

  /** One message as the real renderer writes it: compact JSON, every non-ASCII character escaped. */
  private void send(Map<String, Object> message) {
    StringWriter json = new StringWriter();
    try {
      JsonWriter.write(message, json);
    } catch (IOException e) {
      throw new AssertionError(e);
    }
    StringBuilder ascii = new StringBuilder();
    for (char c : json.toString().toCharArray()) {
      if (c < 0x7f) {
        ascii.append(c);
      } else {
        ascii.append(String.format("\\u%04x", (int) c));
      }
    }
    sendRaw(ascii.toString());
  }

  private void sendRaw(String line) {
    synchronized (out) {
      out.print(line);
      out.print('\n');
      out.flush();
      if (out.checkError()) {
        Runtime.getRuntime().halt(1);   // the client is gone, as the real renderer: exit 1 on a broken pipe
      }
    }
  }
}
