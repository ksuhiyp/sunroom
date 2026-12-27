// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu;

import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assertions.fail;

import com.eteks.sweethome3d.io.DefaultUserPreferences;
import com.eteks.sweethome3d.io.HomeFileRecorder;
import com.eteks.sweethome3d.model.CatalogLight;
import com.eteks.sweethome3d.model.CatalogPieceOfFurniture;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.HomeApplication;
import com.eteks.sweethome3d.model.HomeLight;
import com.eteks.sweethome3d.model.HomePieceOfFurniture;
import com.eteks.sweethome3d.model.HomeRecorder;
import com.eteks.sweethome3d.model.LightSource;
import com.eteks.sweethome3d.model.PieceOfFurniture;
import com.eteks.sweethome3d.model.Room;
import com.eteks.sweethome3d.model.UserPreferences;
import com.eteks.sweethome3d.model.Wall;
import com.eteks.sweethome3d.tools.URLContent;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.awt.EventQueue;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.lang.reflect.InvocationTargetException;
import java.net.URL;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.channels.FileChannel;
import java.nio.charset.StandardCharsets;
import java.nio.file.FileVisitResult;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.SimpleFileVisitor;
import java.nio.file.StandardOpenOption;
import java.nio.file.attribute.BasicFileAttributes;
import java.text.MessageFormat;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.OptionalLong;
import java.util.ResourceBundle;
import java.util.concurrent.Callable;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.function.BooleanSupplier;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;
import javax.imageio.ImageIO;
import javax.imageio.ImageReader;
import javax.imageio.stream.ImageInputStream;
import sh3dgpu.exporter.ExportConfig;
import sh3dgpu.exporter.ExportOptions;
import sh3dgpu.exporter.HomeSnapshot;
import sh3dgpu.exporter.SceneExporter;
import sh3dgpu.exporter.ScenePackage;
import sh3dgpu.install.InstallSteps;
import sh3dgpu.install.Progress;
import sh3dgpu.install.RendererInstaller;
import sh3dgpu.install.RendererPin;
import sh3dgpu.install.RendererSetup;
import sh3dgpu.sidecar.GpuCheck;
import sh3dgpu.sidecar.Platform;
import sh3dgpu.sidecar.ClientTimings;
import sh3dgpu.sidecar.JobFolders;
import sh3dgpu.sidecar.JobListener;
import sh3dgpu.sidecar.JobOutcome;
import sh3dgpu.sidecar.RenderHandle;
import sh3dgpu.sidecar.RenderRequest;
import sh3dgpu.sidecar.Renderer;
import sh3dgpu.sidecar.RendererBusyException;
import sh3dgpu.sidecar.RendererClient;
import sh3dgpu.sidecar.RendererCommand;
import sh3dgpu.sidecar.RendererHold;
import sh3dgpu.sidecar.RendererMessages.Done;
import sh3dgpu.sidecar.RendererMessages.TexturesReduced;
import sh3dgpu.sidecar.RendererMessages.Frame;
import sh3dgpu.sidecar.RendererMessages.Hello;
import sh3dgpu.sidecar.RendererMessages.Status;
import sh3dgpu.sidecar.RendererMessages.Toned;
import sh3dgpu.sidecar.RendererUnavailableException;
import sh3dgpu.ui.GpuPhotoController;
import sh3dgpu.ui.GpuPhotoView;
import sh3dgpu.ui.SceneExport;
import sh3dgpu.ui.ViewState;

/**
 * What the GPU Photo Windows tests share (RendererClientWinTest, GpuPhotoWinTest, OutOfMemoryWinTest, AlignmentWinTest,
 * GoldenRenderWinTest, and, for the small test room, the event-thread helper and the worker, GpuPhotoDialogWinTest):
 * the configuration, the homes (the golden homes read as SH3D reads them, and a small test room), exports, renderer
 * clients of their own, the Windows processes ({@code tasklist}, {@code taskkill}), the GPU's memory
 * ({@code nvidia-smi}) and a process's working set, recorders of what a job and a controller report, and the
 * measurements each test writes for tools/m3_check.py.
 *
 * <p>Where files go: measurements to {@code sunroom.out/m3/<name>.json} (copied back to WSL by
 * tools/windows_test.sh); exports and job folders, which hold Example7's 172 MB {@code .glb} and LuxCore's files, to
 * {@code m3-*} (AlignmentWinTest: {@code m4-alignment}; GoldenRenderWinTest: {@code m5-golden-jobs}) folders next to
 * {@code sunroom.out} in the stage folder, which stay on Windows and are deleted after each class.
 */
public final class WinTestKit {
  public static final ExportConfig CONFIG = ExportConfig.load();
  public static final ResourceBundle LABELS = ResourceBundle.getBundle("sh3dgpu.plugin.package");
  public static final Path OUT = Paths.get(System.getProperty("sunroom.out"));
  /** The stage folder of tools/windows_test.sh: for big files that need not come back to WSL. */
  public static final Path STAGE = OUT.toAbsolutePath().getParent();
  public static final Path METRICS = OUT.resolve("m3");
  /** P3-3's measurements (StopLargeWinTest, TooLargeWinTest); tools/m3_check.py reads them too. */
  public static final Path METRICS_P33 = OUT.resolve("p3-3");
  public static final int WIDTH = 1024;
  public static final int HEIGHT = 768;
  /** The test's own limit on a render of Example7 (a Standard one takes well under a minute). */
  public static final long JOB_LIMIT_S = 300;
  /** One worker for every controller of the run, never shut down (GpuPhotoController's javadoc). */
  public static final ExecutorService WORKER = Executors.newSingleThreadExecutor(runnable -> {
    Thread thread = new Thread(runnable, "M3 controller worker");
    thread.setDaemon(true);
    return thread;
  });

  private static final Path GOLDEN = Paths.get(System.getProperty("sunroom.golden"));
  private static final ObjectMapper JSON = new ObjectMapper();
  private static final long POLL_MS = 10;
  private static final long VRAM_SAMPLE_MS = 500;

  private WinTestKit() {
  }

  // ---- configuration ----

  /** A threshold of config/thresholds.json, in its unit (seconds for the timings here). */
  public static double threshold(String id) {
    return CONFIG.threshold(id);
  }

  /** A label of package.properties with its arguments filled in. */
  public static String text(String key, Object... arguments) {
    return MessageFormat.format(LABELS.getString(key), arguments);
  }

  // ---- homes and exports ----

  /** A golden home (golden/scenes.json id) read as SH3D reads it (SweetHome3D.java:200 prefers the XML entry). */
  public static Home readGolden(String id) throws Exception {
    JsonNode list = JSON.readTree(GOLDEN.resolve("scenes.json").toFile());
    for (JsonNode scene : list.get("scenes")) {
      if (id.equals(scene.get("id").asText())) {
        Path file = GOLDEN.resolve(scene.get("file").asText());
        assertTrue(Files.isRegularFile(file), file + " is missing: run python3 golden/fetch.py");
        return new HomeFileRecorder(0, false, null, false, true).readHome(file.toString());
      }
    }
    throw new AssertionError("no scene " + id + " in golden/scenes.json");
  }

  /** The ids of the golden homes that golden/scenes.json marks {@code required}, in its order. */
  public static List<String> requiredGolden() throws IOException {
    List<String> ids = new ArrayList<String>();
    for (JsonNode scene : JSON.readTree(GOLDEN.resolve("scenes.json").toFile()).get("scenes")) {
      if (scene.path("required").asBoolean(false)) {
        ids.add(scene.get("id").asText());
      }
    }
    assertTrue(!ids.isEmpty(), "golden/scenes.json marks no scene required");
    return ids;
  }

  /**
   * One 400 x 400 cm room with four walls, a lit lamp and a box, seen by the virtual visitor from its default place
   * in a corner, looking across the room (GpuPhotoDialogWinTest uses it too, as {@code smallHome(null)}).
   * {@code name} becomes the home's file name ({@code <name>.sh3d}), so its snapshot's
   * {@link HomeSnapshot#homeName()} is {@code name}; null leaves the home unsaved.
   */
  public static Home smallHome(String name) throws Exception {
    return onEdt(() -> {
      Home home = new Home();
      if (name != null) {
        home.setName(name + ".sh3d");
        home.setModified(false);
      }
      home.setCamera(home.getObserverCamera());
      float[][] corners = {{0, 0}, {400, 0}, {400, 400}, {0, 400}};
      for (int i = 0; i < 4; i++) {
        home.addWall(new Wall(corners[i][0], corners[i][1], corners[(i + 1) % 4][0], corners[(i + 1) % 4][1], 10,
            250));
      }
      home.addRoom(new Room(corners));
      LightSource[] sources = {new LightSource(0.5f, 0.5f, 0.9f, 0xFFFFFF)};
      HomeLight lamp = new HomeLight(new CatalogLight("lamp", "lamp", null, model("box.obj"), model("box.obj"), 30,
          30, 150, 0, true, sources, PieceOfFurniture.IDENTITY_ROTATION, null, true, null, null));
      lamp.setX(250);
      lamp.setY(250);
      lamp.setPower(0.5f);
      home.addPieceOfFurniture(lamp);
      HomePieceOfFurniture box = new HomePieceOfFurniture(new CatalogPieceOfFurniture(null, "box", null, null,
          model("box.obj"), 60, 60, 60, 0, true, PieceOfFurniture.IDENTITY_ROTATION, null, true, null, null));
      box.setX(300);
      box.setY(120);
      home.addPieceOfFurniture(box);
      return home;
    });
  }

  /** A model of the windowsTest resources' {@code models/} folder ({@code box.obj}: a 1 x 1 x 1 box). */
  public static URLContent model(String name) {
    URL url = WinTestKit.class.getResource("/models/" + name);
    assertNotNull(url, "test resource models/" + name);
    return new URLContent(url);
  }

  /** The snapshot, taken on the event thread as GPU Photo takes it. */
  public static HomeSnapshot snapshot(Home home) throws Exception {
    return onEdt(() -> HomeSnapshot.take(home));
  }

  /**
   * Exports {@code home} into {@code folder} (snapshot on the event thread, export on this thread), without ceiling
   * lights: the renderer tests time and measure the same scenes as before the ceiling-light option (T3).
   */
  public static ScenePackage export(Home home, Path folder, int width, int height, String preset) throws Exception {
    return export(home, folder, width, height, preset, false);
  }

  /**
   * Exports {@code home} into {@code folder} as {@link #export(Home, Path, int, int, String)} does, with SH3D's
   * ceiling-light option on or off ({@code ExportOptions#ceilingLights}, T3), as GPU Photo's Ceiling lights box.
   */
  public static ScenePackage export(Home home, Path folder, int width, int height, String preset,
                                    boolean ceilingLights) throws Exception {
    return export(home, folder, width, height, preset, ceilingLights, CONFIG);
  }

  /**
   * As {@link #export(Home, Path, int, int, String, boolean)} with the exporter running on {@code config}
   * ({@link ExportConfig#withOverrides}: a package with a tunable at another value, BL-135).
   */
  public static ScenePackage export(Home home, Path folder, int width, int height, String preset,
                                    boolean ceilingLights, ExportConfig config) throws Exception {
    HomeSnapshot snapshot = snapshot(home);
    ExportOptions options = new ExportOptions(width, height, preset, "auto", true, 0, ceilingLights, "7.6.1",
        "wintest", Instant.now(), snapshot.homeName());
    return SceneExporter.export(snapshot, options, folder, config);
  }

  /**
   * A render request for an exported package, in its folder, carrying the package's size and its image's pixels as
   * GPU Photo's job fills them ({@code JobRun}), so the client's stop deadlines are production's.
   */
  public static RenderRequest request(ScenePackage exported, String preset) throws IOException {
    JsonNode image = JSON.readTree(exported.json().toFile()).get("image");
    return new RenderRequest(exported.json().getParent(), exported.json().getFileName().toString(), preset, "auto",
        true).withSize(Files.size(exported.json()) + Files.size(exported.glb()),
            image.get("width").asLong() * image.get("height").asLong());
  }

  /**
   * Deletes a folder and everything in it, quietly: once the controllers' worker has run what was queued (its prune
   * of job folders deletes in the same place), then up to three passes, each going on past a file Windows refuses
   * (held open, or being deleted by someone else). What stays is printed.
   */
  public static void deleteQuietly(Path folder) {
    try {
      WORKER.submit(() -> { }).get(60, TimeUnit.SECONDS);
    } catch (Exception busy) {
      System.out.println("the controllers' worker is still busy: " + busy);
    }
    List<String> refused = new ArrayList<String>();
    for (int pass = 0; pass < 3 && Files.exists(folder); pass++) {
      refused.clear();
      try {
        Files.walkFileTree(folder, new SimpleFileVisitor<Path>() {
          @Override
          public FileVisitResult visitFile(Path file, BasicFileAttributes attributes) {
            delete(file, refused);
            return FileVisitResult.CONTINUE;
          }

          @Override
          public FileVisitResult postVisitDirectory(Path directory, IOException failure) {
            delete(directory, refused);
            return FileVisitResult.CONTINUE;
          }
        });
        Thread.sleep(500);
      } catch (IOException | RuntimeException | InterruptedException failure) {
        refused.add(failure.toString());
      }
    }
    if (Files.exists(folder)) {
      System.out.println("could not delete all of " + folder + ": " + refused);
    }
  }

  private static void delete(Path path, List<String> refused) {
    try {
      Files.deleteIfExists(path);
    } catch (IOException | RuntimeException failure) {
      refused.add(failure.toString());
    }
  }

  // ---- the renderer ----

  /**
   * A renderer client of the test's own, not {@link RendererClient#session()}, so a test can close it and start
   * another: the installed renderer (or {@code sunroom.renderer}), the timings of config, its log in
   * {@code sunroom.out/m3}.
   */
  public static RendererClient newClient() {
    return newClient(Collections.<String, String>emptyMap());
  }

  /** As {@link #newClient()}, with {@code variables} added to the renderer's environment (the test switches). */
  public static RendererClient newClient(Map<String, String> variables) {
    return new RendererClient(rendererCommand().withEnvironment(variables), ClientTimings.from(CONFIG),
        METRICS.resolve("renderer-stderr.log"));
  }

  /** The command {@link #newClient()} starts. */
  public static RendererCommand rendererCommand() {
    return RendererCommand.locate(System.getenv(), System.getProperties());
  }

  /** The client's hello, waiting at most {@code client.helloTimeout_s}. */
  public static Hello hello(Renderer client) throws Exception {
    Hello hello = client.hello().get((long) CONFIG.tunable("client.helloTimeout_s"), TimeUnit.SECONDS);
    assertTrue(hello.gpuAvailable(), "this test machine has a CUDA GPU: " + hello.notes());
    return hello;
  }

  /** The running renderer's process id; fails when none runs. */
  public static long pid(RendererClient client) {
    OptionalLong pid = client.pid();
    assertTrue(pid.isPresent(), "a renderer process runs, and SH3D's Java tells its id");
    return pid.getAsLong();
  }

  // ---- Windows ----

  /** Whether a process with this id runs, as {@code tasklist} sees it. */
  public static boolean alive(long pid) throws Exception {
    String listed = run("tasklist", "/FI", "PID eq " + pid, "/NH", "/FO", "CSV");
    return listed.contains("\"" + pid + "\"");
  }

  /** {@code taskkill /PID pid /F}: ends the process at once, as a crash would. Returns taskkill's output. */
  public static String taskkill(long pid) throws Exception {
    return run("taskkill", "/PID", String.valueOf(pid), "/F");
  }

  /**
   * Whether a process with this id has left the process list within {@code limitSeconds}: a process ended by
   * {@code taskkill /F} stays listed while Windows tears it down (about 0.4 s for a GPU renderer, Plan 3 Task 13).
   */
  public static boolean awaitGone(long pid, double limitSeconds) throws Exception {
    long limit = System.nanoTime() + TimeUnit.MILLISECONDS.toNanos(Math.round(limitSeconds * 1000));
    while (alive(pid)) {
      if (System.nanoTime() >= limit) {
        return false;
      }
      Thread.sleep(100);
    }
    return true;
  }

  /** Fails if a process with this id still runs once {@code limitSeconds} have passed. */
  public static void assertGone(long pid, double limitSeconds) throws Exception {
    long limit = System.nanoTime() + TimeUnit.MILLISECONDS.toNanos(Math.round(limitSeconds * 1000));
    while (alive(pid)) {
      assertTrue(System.nanoTime() < limit, "process " + pid + " still runs after " + limitSeconds + " s (tasklist)");
      Thread.sleep(100);
    }
  }

  /** VRAM in use on the first GPU, MiB, the whole GPU's ({@code nvidia-smi}, as ruling R5 measures it). */
  public static int vramUsedMB() throws Exception {
    return gpuMemoryMB("used");
  }

  /** VRAM free on the first GPU, MiB ({@code nvidia-smi}; it leaves out the driver's reserved memory). */
  public static int vramFreeMB() throws Exception {
    return gpuMemoryMB("free");
  }

  /** The first GPU's memory, MiB ({@code nvidia-smi}). */
  public static int vramTotalMB() throws Exception {
    return gpuMemoryMB("total");
  }

  private static int gpuMemoryMB(String which) throws Exception {
    String text = run("nvidia-smi", "--query-gpu=memory." + which, "--format=csv,noheader,nounits").trim();
    return Integer.parseInt(text.split("\\R")[0].trim());
  }

  /** A process's working set now, bytes (PowerShell's {@code WorkingSet64}); null when it cannot be read. */
  public static Long workingSetBytes(long pid) {
    return processBytes(pid, "WorkingSet64");
  }

  /** A process's peak working set since it started, bytes; null when it cannot be read (it has ended). */
  public static Long peakWorkingSetBytes(long pid) {
    return processBytes(pid, "PeakWorkingSet64");
  }

  private static Long processBytes(long pid, String property) {
    try {
      return Long.valueOf(run("powershell", "-NoProfile", "-NonInteractive", "-Command",
          "(Get-Process -Id " + pid + ")." + property).trim());
    } catch (Exception unreadable) {
      System.out.println("no " + property + " of process " + pid + ": " + unreadable);
      return null;
    }
  }

  /** Samples {@link #workingSetBytes} of one process about once a second until {@link #close()}. */
  public static final class WorkingSetSampler implements AutoCloseable {
    private final List<Long> samples = new CopyOnWriteArrayList<Long>();
    private volatile boolean closed;
    private final Thread thread;

    public WorkingSetSampler(long pid) {
      thread = new Thread(() -> {
        while (!closed) {
          Long bytes = workingSetBytes(pid);
          if (bytes != null) {
            samples.add(bytes);
          }
          try {
            Thread.sleep(VRAM_SAMPLE_MS);
          } catch (InterruptedException stopped) {
            return;
          }
        }
      }, "P3-3 working set sampler");
      thread.setDaemon(true);
      thread.start();
    }

    /** The largest sample so far, or null if there is none. */
    public Long peak() {
      return samples.isEmpty() ? null : Collections.max(samples);
    }

    @Override
    public void close() throws InterruptedException {
      closed = true;
      thread.join(60_000);
    }
  }

  /** Runs a Windows program, waits at most 60 s, and returns what it printed (stdout and stderr). */
  private static String run(String... command) throws Exception {
    Process process = new ProcessBuilder(command).redirectErrorStream(true).start();
    process.getOutputStream().close();
    ByteArrayOutputStream out = new ByteArrayOutputStream();
    try (InputStream in = process.getInputStream()) {
      byte[] buffer = new byte[4096];
      for (int read; (read = in.read(buffer)) != -1; ) {
        out.write(buffer, 0, read);
      }
    }
    if (!process.waitFor(60, TimeUnit.SECONDS)) {
      process.destroyForcibly();
      fail(Arrays.toString(command) + " did not end within 60 s");
    }
    return new String(out.toByteArray(), StandardCharsets.ISO_8859_1);
  }

  /** Samples {@link #vramUsedMB()} every 0.5 s on a thread of its own, from its creation to {@link #close()}. */
  public static final class VramSampler implements AutoCloseable {
    private final List<Integer> samples = new CopyOnWriteArrayList<Integer>();
    private volatile boolean closed;
    private final Thread thread;

    public VramSampler() {
      thread = new Thread(() -> {
        while (!closed) {
          try {
            samples.add(vramUsedMB());
            Thread.sleep(VRAM_SAMPLE_MS);
          } catch (Throwable missed) {   // one failed reading is one sample less
            if (missed instanceof InterruptedException) {
              return;
            }
          }
        }
      }, "M3 VRAM sampler");
      thread.setDaemon(true);
      thread.start();
    }

    /** The largest sample so far, or null if there is none. */
    public Integer peak() {
      return samples.isEmpty() ? null : Collections.max(samples);
    }

    @Override
    public void close() throws InterruptedException {
      closed = true;
      thread.join(5000);
    }
  }

  // ---- what a job reports ----

  /**
   * Records what a job reports, with the {@code System.nanoTime()} of each callback, and passes it on to
   * {@code next} (the controller's listener when it is spied on), or to nobody.
   */
  public static final class JobRecorder implements JobListener {
    public final String owner;
    public final RenderRequest request;
    public final long sentNanos = System.nanoTime();
    public final List<Status> statuses = new CopyOnWriteArrayList<Status>();
    public final List<Long> statusNanos = new CopyOnWriteArrayList<Long>();
    public final List<Frame> frames = new CopyOnWriteArrayList<Frame>();
    public final List<Long> frameNanos = new CopyOnWriteArrayList<Long>();
    public final CompletableFuture<JobOutcome> outcome = new CompletableFuture<JobOutcome>();
    public volatile long finishedNanos;
    public volatile RenderHandle handle;
    private final JobListener next;

    public JobRecorder(String owner, RenderRequest request, JobListener next) {
      this.owner = owner;
      this.request = request;
      this.next = next;
    }

    @Override
    public void status(Status status) {
      statusNanos.add(System.nanoTime());
      statuses.add(status);
      if (next != null) {
        next.status(status);
      }
    }

    @Override
    public void frame(Frame frame) {
      frameNanos.add(System.nanoTime());
      frames.add(frame);
      if (next != null) {
        next.frame(frame);
      }
    }

    @Override
    public void finished(JobOutcome ended) {
      finishedNanos = System.nanoTime();
      outcome.complete(ended);
      if (next != null) {
        next.finished(ended);
      }
    }

    /** Waits for the {@code count}th frame; fails if the job ends first or it does not come in time. */
    public void awaitFrames(int count, long limitSeconds) throws Exception {
      long limit = System.nanoTime() + TimeUnit.SECONDS.toNanos(limitSeconds);
      while (frames.size() < count) {
        if (outcome.isDone()) {
          fail("the job ended with " + outcome.get() + " after " + frames.size() + " frames, before frame " + count);
        }
        assertTrue(System.nanoTime() < limit, "frame " + count + " within " + limitSeconds + " s");
        Thread.sleep(POLL_MS);
      }
    }

    /** The job's outcome; fails if it does not end in time. */
    public JobOutcome awaitFinished(double limitSeconds) throws Exception {
      try {
        return outcome.get(Math.round(limitSeconds * 1000), TimeUnit.MILLISECONDS);
      } catch (java.util.concurrent.TimeoutException late) {
        throw new AssertionError("the job did not end within " + limitSeconds + " s", late);
      }
    }

    /** The phases of the job's status messages, in order. */
    public List<String> phases() {
      List<String> phases = new ArrayList<String>();
      for (Status status : statuses) {
        phases.add(status.phase());
      }
      return phases;
    }
  }

  /** Starts a job on {@code client} and records it. */
  public static JobRecorder render(Renderer client, RenderRequest request, String owner) throws Exception {
    JobRecorder recorder = new JobRecorder(owner, request, null);
    recorder.handle = client.render(request, owner, recorder);
    return recorder;
  }

  /** A re-tone a controller asked for, with when it was asked and when its {@code toned} reached the client. */
  public static final class RetoneRecord {
    public final Path job;
    public final double exposureEv;
    public final long askedNanos = System.nanoTime();
    public final CompletableFuture<Toned> answer = new CompletableFuture<Toned>();
    public volatile long answeredNanos;

    RetoneRecord(Path job, double exposureEv) {
      this.job = job;
      this.exposureEv = exposureEv;
    }
  }

  /**
   * The renderer as a controller sees it, with every job it starts and every re-tone it asks for recorded: the real
   * client underneath, the controller's listener called after the recorder's; a hold's jobs are recorded as the others.
   * With {@link #scriptedHello} set, that hello is the answer, and no renderer is started for it.
   */
  public static final class SpyRenderer implements Renderer {
    public final RendererClient client;
    public final List<JobRecorder> jobs = new CopyOnWriteArrayList<JobRecorder>();
    public final List<RetoneRecord> retones = new CopyOnWriteArrayList<RetoneRecord>();
    public volatile Hello scriptedHello;

    public SpyRenderer(RendererClient client) {
      this.client = client;
    }

    @Override
    public CompletableFuture<Hello> hello() {
      Hello scripted = scriptedHello;
      return scripted != null ? CompletableFuture.completedFuture(scripted) : client.hello();
    }

    @Override
    public CompletableFuture<Toned> tone(Path job, double exposureEv) {
      RetoneRecord record = new RetoneRecord(job, exposureEv);
      retones.add(record);
      client.tone(job, exposureEv).whenComplete((toned, failure) -> {
        record.answeredNanos = System.nanoTime();   // on the client's events thread, as the controller gets it
        if (failure != null) {
          record.answer.completeExceptionally(failure);
        } else {
          record.answer.complete(toned);
        }
      });
      return record.answer;
    }

    @Override
    public RenderHandle render(RenderRequest request, String owner, JobListener listener)
        throws RendererBusyException, RendererUnavailableException {
      return record(owner, request, listener, recorder -> client.render(request, owner, recorder));
    }

    @Override
    public RendererHold hold(String owner) throws RendererBusyException {
      RendererHold held = client.hold(owner);
      return new RendererHold() {
        @Override
        public String owner() {
          return held.owner();
        }

        @Override
        public RenderHandle render(RenderRequest request, JobListener listener)
            throws RendererBusyException, RendererUnavailableException {
          return record(held.owner(), request, listener, recorder -> held.render(request, recorder));
        }

        @Override
        public void release() {
          held.release();
        }
      };
    }

    /** Starts a job with a recorder in front of {@code listener}; an unchecked failure takes it off {@link #jobs}. */
    private RenderHandle record(String owner, RenderRequest request, JobListener listener, Start start)
        throws RendererBusyException {
      JobRecorder recorder = new JobRecorder(owner, request, listener);
      jobs.add(recorder);
      try {
        recorder.handle = start.start(recorder);
      } catch (RuntimeException | Error refused) {
        jobs.remove(recorder);
        throw refused;
      }
      return recorder.handle;
    }

    /** {@link Renderer#render} or {@link RendererHold#render}, with the recorder as the listener. */
    private interface Start {
      RenderHandle start(JobListener recorder) throws RendererBusyException;
    }

    @Override
    public RendererCommand command() {
      return client.command();
    }

    @Override
    public void refresh() {
      client.refresh();
    }

    @Override
    public boolean endRenderer() {
      return client.endRenderer();
    }

    @Override
    public String busyOwner() {
      return client.busyOwner();
    }

    @Override
    public void addBusyListener(Runnable listener) {
      client.addBusyListener(listener);
    }

    @Override
    public void removeBusyListener(Runnable listener) {
      client.removeBusyListener(listener);
    }

    /** The last job started; fails if there is none. */
    public JobRecorder lastJob() {
      assertTrue(!jobs.isEmpty(), "a job was started");
      return jobs.get(jobs.size() - 1);
    }
  }

  // ---- the controller ----

  /** Keeps every state the controller shows; the latest is {@link #last()}. */
  public static final class RecordingView implements GpuPhotoView {
    public final List<ViewState> states = new CopyOnWriteArrayList<ViewState>();
    public final List<Long> stateNanos = new CopyOnWriteArrayList<Long>();

    @Override
    public void show(ViewState state) {
      stateNanos.add(System.nanoTime());
      states.add(state);
    }

    /** The state shown last; null before the first. */
    public ViewState last() {
      return states.isEmpty() ? null : states.get(states.size() - 1);
    }
  }

  /**
   * The renderer's setup as GPU Photo… builds it ({@link RendererSetup#session()}), over {@code renderer}: this build's
   * pin, this PC's platform and its real {@code nvidia-smi}, the plugin "wintest"; but an install root in the stage
   * folder that does not exist, so {@link RendererSetup#prepare()} only looks for the renderer again and never touches
   * the user's renderer folder, and an installer that installs nothing (its lock is never had).
   */
  public static RendererSetup setup(Renderer renderer) {
    return new RendererSetup(renderer, RendererPin.load(), Platform.current(), STAGE.resolve("no-install-root"),
        GpuCheck.system(), new RendererInstaller(new NoInstall(), Runnable::run), "wintest");
  }

  /** Install steps that never get the lock, so an install ends at once as one elsewhere, touching nothing. */
  private static final class NoInstall implements InstallSteps {
    @Override
    public InstallLock lock() {
      return null;
    }

    @Override
    public void checkSpace(boolean fromFile) {
      throw new UnsupportedOperationException("the Windows tests install nothing");
    }

    @Override
    public Path download(Progress progress, BooleanSupplier stopped) {
      throw new UnsupportedOperationException("the Windows tests install nothing");
    }

    @Override
    public void checkFile(Path zip) {
      throw new UnsupportedOperationException("the Windows tests install nothing");
    }

    @Override
    public void unpack(Path zip, Progress progress, BooleanSupplier stopped) {
      throw new UnsupportedOperationException("the Windows tests install nothing");
    }

    @Override
    public void smokeTest(BooleanSupplier stopped) {
      throw new UnsupportedOperationException("the Windows tests install nothing");
    }

    @Override
    public void swap() {
      throw new UnsupportedOperationException("the Windows tests install nothing");
    }

    @Override
    public RendererInstaller.Outcome prewarm(RendererInstaller.Listener listener, BooleanSupplier stopped) {
      throw new UnsupportedOperationException("the Windows tests install nothing");
    }

    @Override
    public void cleanUp(boolean installed) {
    }
  }

  /** A controller wired as GPU Photo… wires it, built on the event thread and opened there. */
  public static GpuPhotoController openController(Home home, Renderer renderer, SceneExport export, Path jobsRoot,
                                                  RecordingView view) throws Exception {
    JobFolders jobs = new JobFolders(jobsRoot, (int) CONFIG.tunable("client.keepJobs"));
    return onEdt(() -> {
      GpuPhotoController controller = new GpuPhotoController(home, "7.6.1", "wintest", renderer, setup(renderer),
          export, jobs, EventQueue::invokeLater, WORKER, System::nanoTime, CONFIG, LABELS, view);
      controller.open();
      return controller;
    });
  }

  /** A job started after the first {@code jobsBefore} has ended, and the view shows Render offered again. */
  public static boolean jobEnded(SpyRenderer renderer, RecordingView view, int jobsBefore) {
    if (renderer.jobs.size() <= jobsBefore || !renderer.lastJob().outcome.isDone()) {
      return false;
    }
    ViewState state = view.last();
    return state.renderEnabled() && !state.stopEnabled();
  }

  /** The view shows a job that ran to its end: "Done in m:ss", no error, the final image. */
  public static void assertJobDone(RecordingView view) {
    assertJobDone(view.last());
  }

  /** The state shows a job that ran to its end: "Done in m:ss", no error, the final image. */
  public static void assertJobDone(ViewState state) {
    assertTrue(state.statusLine().startsWith(text("GPU_PHOTO.done", "")), "the job ran to its end: " + state);
    assertTrue(!state.error(), "no error: " + state.message());
    assertNotNull(state.image(), "the final image is shown");
  }

  // ---- the package ----

  /** The JSON chunk of a {@code .glb}, read without loading its binary chunk. */
  public static JsonNode glbJson(Path glb) throws IOException {
    try (FileChannel channel = FileChannel.open(glb, StandardOpenOption.READ)) {
      ByteBuffer header = ByteBuffer.allocate(20).order(ByteOrder.LITTLE_ENDIAN);
      while (header.hasRemaining() && channel.read(header) >= 0) {
        // fill the header
      }
      ByteBuffer text = ByteBuffer.allocate(header.getInt(12));
      while (text.hasRemaining() && channel.read(text) >= 0) {
        // fill the JSON chunk
      }
      return JSON.readTree(text.array());
    }
  }

  /** {@code done.texturesReduced} as the metrics files hold it; null when nothing was shrunk. */
  public static Map<String, Object> reduced(Done done) {
    TexturesReduced reduced = done == null ? null : done.texturesReduced();
    if (reduced == null) {
      return null;
    }
    Map<String, Object> map = new LinkedHashMap<String, Object>();
    map.put("count", reduced.count());
    map.put("of", reduced.of());
    map.put("largestFrom", reduced.largestFrom());
    map.put("largestTo", reduced.largestTo());
    map.put("savedMB", reduced.savedMB());
    return map;
  }

  /** The size of a PNG, {width, height}, from its header: nothing is decoded. */
  public static int[] pngSize(Path png) throws IOException {
    try (ImageInputStream in = ImageIO.createImageInputStream(png.toFile())) {
      assertNotNull(in, png + " can be read");
      Iterator<ImageReader> readers = ImageIO.getImageReaders(in);
      assertTrue(readers.hasNext(), png + " is an image");
      ImageReader reader = readers.next();
      try {
        reader.setInput(in);
        return new int[] {reader.getWidth(0), reader.getHeight(0)};
      } finally {
        reader.dispose();
      }
    }
  }

  // ---- measurements ----

  /** Writes {@code sunroom.out/m3/<name>.json}, which tools/m3_check.py reads, and prints it. */
  public static void writeMetrics(String name, Map<String, Object> metrics) throws IOException {
    writeMetrics(METRICS, name, metrics);
  }

  /** Writes {@code folder/<name>.json} ({@link #METRICS_P33} for P3-3's) and prints it. */
  public static void writeMetrics(Path folder, String name, Map<String, Object> metrics) throws IOException {
    Files.createDirectories(folder);
    Files.write(folder.resolve(name + ".json"), JSON.writerWithDefaultPrettyPrinter().writeValueAsBytes(metrics));
    System.out.println(folder.getFileName() + " " + name + ": " + JSON.writeValueAsString(metrics));
  }

  public static double seconds(long sinceNanos) {
    return seconds(sinceNanos, System.nanoTime());
  }

  public static double seconds(long fromNanos, long toNanos) {
    return (toNanos - fromNanos) / 1e9;
  }

  /** Milliseconds rounded: three decimals of a second. */
  public static double round3(double seconds) {
    return Math.round(seconds * 1000) / 1000.0;
  }

  // ---- SH3D's plug-in machinery ----

  /**
   * A plugin file for {@code PluginManager}, which only reads zip files: ApplicationPlugin.properties from the staged
   * classes and nothing else, so the plugin's classes are this class path's. Written to
   * {@code sunroom.out/plugin/Sunroom-wintest.sh3p}.
   */
  public static URL pluginFile() throws IOException {
    Path file = OUT.resolve("plugin").resolve("Sunroom-wintest.sh3p");
    Files.createDirectories(file.getParent());
    try (InputStream properties = WinTestKit.class.getResourceAsStream("/ApplicationPlugin.properties");
         ZipOutputStream zip = new ZipOutputStream(Files.newOutputStream(file))) {
      assertNotNull(properties, "ApplicationPlugin.properties among the staged classes");
      zip.putNextEntry(new ZipEntry("ApplicationPlugin.properties"));
      byte[] buffer = new byte[8192];
      for (int read; (read = properties.read(buffer)) != -1; ) {
        zip.write(buffer, 0, read);
      }
      zip.closeEntry();
    }
    return file.toUri().toURL();
  }

  /** The application SH3D would be: it holds the open homes and the user's preferences. */
  public static final class TestApplication extends HomeApplication {
    private final UserPreferences preferences = new DefaultUserPreferences();

    @Override
    public HomeRecorder getHomeRecorder() {
      return null;
    }

    @Override
    public UserPreferences getUserPreferences() {
      return preferences;
    }
  }

  // ---- threads ----

  /** Runs {@code task} on the event thread and returns its result; its exception is rethrown here. */
  public static <T> T onEdt(Callable<T> task) throws Exception {
    Object[] result = new Object[1];
    try {
      EventQueue.invokeAndWait(() -> {
        try {
          result[0] = task.call();
        } catch (Exception e) {
          throw new IllegalStateException(e);
        }
      });
    } catch (InvocationTargetException e) {
      Throwable cause = e.getCause() instanceof IllegalStateException && e.getCause().getCause() instanceof Exception
          ? e.getCause().getCause() : e.getCause();
      if (cause instanceof Exception) {
        throw (Exception) cause;
      }
      throw (Error) cause;
    }
    @SuppressWarnings("unchecked")
    T value = (T) result[0];
    return value;
  }

  /** Polls {@code condition} (on this thread) until it holds; fails after {@code limitSeconds}. */
  public static void waitUntil(String what, double limitSeconds, Callable<Boolean> condition) throws Exception {
    long limit = System.nanoTime() + TimeUnit.MILLISECONDS.toNanos(Math.round(limitSeconds * 1000));
    while (!condition.call()) {
      assertTrue(System.nanoTime() < limit, what + " within " + limitSeconds + " s");
      Thread.sleep(POLL_MS);
    }
  }
}
