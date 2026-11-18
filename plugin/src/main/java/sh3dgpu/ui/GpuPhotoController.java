// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import com.eteks.sweethome3d.model.Home;
import java.awt.image.BufferedImage;
import java.io.IOException;
import java.nio.file.Path;
import java.text.MessageFormat;
import java.time.Instant;
import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.Objects;
import java.util.ResourceBundle;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CompletionException;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.Executor;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.TimeUnit;
import java.util.function.LongSupplier;
import javax.imageio.ImageIO;
import sh3dgpu.exporter.ExportConfig;
import sh3dgpu.exporter.ExportOptions;
import sh3dgpu.exporter.HomeSnapshot;
import sh3dgpu.exporter.ScenePackage;
import sh3dgpu.sidecar.JobFolders;
import sh3dgpu.sidecar.JobListener;
import sh3dgpu.sidecar.JobOutcome;
import sh3dgpu.sidecar.RenderHandle;
import sh3dgpu.sidecar.RenderRequest;
import sh3dgpu.sidecar.Renderer;
import sh3dgpu.sidecar.RendererBusyException;
import sh3dgpu.sidecar.RendererMessages.Device;
import sh3dgpu.sidecar.RendererMessages.Done;
import sh3dgpu.sidecar.RendererMessages.Frame;
import sh3dgpu.sidecar.RendererMessages.Hello;
import sh3dgpu.sidecar.RendererMessages.RendererError;
import sh3dgpu.sidecar.RendererMessages.Status;
import sh3dgpu.sidecar.RendererUnavailableException;

/**
 * Drives one home's GPU photo, from the snapshot to the final image (spec section 6.1), and tells a
 * {@link GpuPhotoView} what to show; it knows nothing of Swing.
 *
 * <p>A job goes through these steps. <b>Render</b> ({@link #render}) takes the snapshot on the calling thread, the
 * Swing event thread (G18, AC-05-3), and starts the elapsed clock (ruling R-P3: one clock from the click, export
 * included). On the {@code worker}, a job folder is created ({@link JobFolders}), the snapshot exported into it, and
 * the {@code render} sent, unless Stop came during the export (plan ruling: the export has no cancel hook, so the
 * render is simply not sent). Until the renderer's first {@code status} the line says "Exporting the home…", the
 * renderer's reading of the package included; the {@code status} messages then say loading, using the loaded home (the
 * renderer kept the last job's scene and only re-applies the camera), preparing the GPU or rendering; a job stopped
 * or failing before its first status has none. Each {@code frame}'s preview is decoded on the {@code worker}. The job
 * ends with a {@code done} that ran to its halt ({@code final.png} is read on the {@code worker} and becomes the
 * image), a stopped {@code done} or a stop the renderer did not honour in time (the last decoded preview stays,
 * ruling R-T4a), a renderer {@code error}, or a crash; each ends with a plain message, never a stack trace, and
 * Render offered again. After each job, old job folders are pruned on the {@code worker}. While another home's job
 * holds the renderer, Render is disabled and the status line names that home (Review Focus 2). Without a usable
 * renderer, Render stays disabled and the message says why (Review Focus 3).
 *
 * <p>Threads: {@link #open}, {@link #render}, {@link #stop}, {@link #tick}, {@link #close} and {@link #image} are
 * called on the {@code ui} executor's thread, the Swing event thread in SH3D, where all the controller's state lives
 * and every {@link GpuPhotoView#show} happens. Renderer callbacks come on a renderer thread and are posted to
 * {@code ui} (frames by way of the {@code worker}, which decodes them); nothing here waits for the renderer on the
 * event thread or on a renderer thread. The {@code worker} should run one task at a time (a single thread); frames
 * stay in order even if it does not. A task the {@code worker} refuses never raises on the event thread or a renderer
 * thread: a refused render ends with a message, a refused preview is dropped, a refused final image ends the job as
 * unreadable, a refused prune waits for the next job. After {@link #close} nothing is shown again (Review Focus 1).
 */
public final class GpuPhotoController {
  /**
   * Every key of package.properties this controller reads, so the plugin's loading test can check each exists
   * (ruling R-T4c). Unmodifiable.
   */
  public static final List<String> LABEL_KEYS = Collections.unmodifiableList(new ArrayList<String>(Key.ALL));

  /** Plan ruling "Dialog defaults": no device selector in Phase 1, and the denoiser on. */
  private static final String DEVICE = "auto";
  private static final boolean DENOISE = true;
  private static final String SEPARATOR = " \u00b7 ";
  private static final String NOTE_SEPARATOR = "; ";

  private final Home home;
  private final String applicationVersion;
  private final String pluginVersion;
  private final Renderer renderer;
  private final SceneExport export;
  private final JobFolders jobs;
  private final Executor ui;
  private final Executor worker;
  private final LongSupplier nanoClock;
  private final ResourceBundle labels;
  private final GpuPhotoView view;
  /** Runs on a renderer thread: only posts. */
  private final Runnable busyListener = () -> post(this::busyChanged);

  // Everything below is read and written on the ui executor only.
  private boolean opened;
  private boolean closed;
  /** The renderer's hello; null until it comes, and when it failed. */
  private Hello hello;
  /** Why the renderer cannot be used, or null. */
  private String unavailable;
  /** The job from Render to its end, or null. */
  private Job job;
  /** The other home whose job holds the renderer, or null; always null while this home has a job. */
  private String busyElsewhere;
  private BufferedImage image;
  private int progress;
  private String samples = "";
  /** How the last job ended, and its elapsed time when it did. */
  private String endStatus = "";
  private String endElapsed = "";
  private String message;
  private boolean error;

  /**
   * @param home the open home; read only on the event thread, by {@link HomeSnapshot#take}
   * @param applicationVersion SH3D's version, for the package's {@code source}
   * @param pluginVersion Sunroom's version, for the package's {@code source}
   * @param renderer the renderer shared by every home
   * @param export writes the scene package ({@code SceneExporter::export})
   * @param jobs creates and prunes the job folders
   * @param ui runs a task on the Swing event thread ({@code EventQueue::invokeLater})
   * @param worker runs the export, image decoding and pruning off the event thread. It must accept tasks for as long
   *     as the renderer can still deliver this controller's events, which is after {@link #close} too (a job that
   *     outlives its dialog still ends, and its folders are pruned): for example one single-thread executor for the
   *     whole SH3D session, never shut down. A task it refuses ({@link RejectedExecutionException}) is handled, at
   *     the cost of that task
   * @param nanoClock the elapsed clock ({@code System::nanoTime})
   * @param config the packed configuration; nothing here reads it in Phase 1 (the renderer applies the preset's
   *     halts, the renderer client the timings), it is part of the plan's signature
   * @param labels the plugin's package.properties, holding {@link #LABEL_KEYS}
   * @param view what shows the state
   */
  public GpuPhotoController(Home home, String applicationVersion, String pluginVersion, Renderer renderer,
                            SceneExport export, JobFolders jobs, Executor ui, Executor worker, LongSupplier nanoClock,
                            ExportConfig config, ResourceBundle labels, GpuPhotoView view) {
    this.home = Objects.requireNonNull(home, "home");
    this.applicationVersion = Objects.requireNonNull(applicationVersion, "applicationVersion");
    this.pluginVersion = Objects.requireNonNull(pluginVersion, "pluginVersion");
    this.renderer = Objects.requireNonNull(renderer, "renderer");
    this.export = Objects.requireNonNull(export, "export");
    this.jobs = Objects.requireNonNull(jobs, "jobs");
    this.ui = Objects.requireNonNull(ui, "ui");
    this.worker = Objects.requireNonNull(worker, "worker");
    this.nanoClock = Objects.requireNonNull(nanoClock, "nanoClock");
    this.labels = Objects.requireNonNull(labels, "labels");
    this.view = Objects.requireNonNull(view, "view");
  }

  // ---- what the dialog calls, on the event thread ----

  /** Shows the first state, listens for other homes' jobs and asks the renderer for its {@code hello}. Once. */
  public void open() {
    if (opened || closed) {
      return;
    }
    opened = true;
    renderer.addBusyListener(busyListener);
    busyElsewhere = renderer.busyOwner();
    show();
    CompletableFuture<Hello> answer;
    try {
      answer = renderer.hello();
    } catch (RuntimeException failure) {
      answer = new CompletableFuture<Hello>();
      answer.completeExceptionally(failure);
    }
    // Runs on a renderer thread, or here if the hello is already known: either way, only posts.
    answer.whenComplete((received, failure) -> post(() -> helloArrived(received, failure)));
  }

  /**
   * Renders the home as it is now: takes the snapshot here, then exports and sends the render on the worker. Does
   * nothing unless Render is enabled.
   *
   * @param preset one of {@link ExportOptions#PRESETS}
   */
  public void render(int width, int height, String preset) {
    if (!renderEnabled()) {
      return;
    }
    long start = nanoClock.getAsLong();
    HomeSnapshot snapshot;
    ExportOptions options;
    try {
      snapshot = HomeSnapshot.take(home);
      options = new ExportOptions(width, height, preset, DEVICE, DENOISE, applicationVersion, pluginVersion,
          Instant.now(), snapshot.homeName());
    } catch (RuntimeException failure) {
      if (!(failure instanceof IllegalArgumentException)) {
        failure.printStackTrace();
      }
      message = text(Key.EXPORT_FAILED, describe(failure));
      error = true;
      show();
      return;
    }
    Job started = new Job(start, snapshot.homeName() != null ? snapshot.homeName() : text(Key.UNSAVED_HOME));
    job = started;
    image = null;
    progress = -1;
    samples = "";
    message = null;
    error = false;
    show();
    if (!submit(() -> runJob(started, snapshot, options))) {
      end(Key.FAILED, text(Key.NOT_STARTED), true);
    }
  }

  /** Stops the job: before its render is sent, none is sent; afterwards the renderer is asked to stop. */
  public void stop() {
    if (closed || job == null || job.stopRequested || job.finishing) {
      return;
    }
    requestStop(job);
    show();
  }

  /** Called each second by the dialog: refreshes the elapsed time while a job runs. */
  public void tick() {
    if (!closed && job != null) {
      show();
    }
  }

  /**
   * The dialog or the home is closing: a running job is stopped, other homes' jobs are no longer followed, and
   * nothing is shown again. Idempotent.
   */
  public void close() {
    if (closed) {
      return;
    }
    closed = true;
    renderer.removeBusyListener(busyListener);
    if (job != null) {
      if (!job.stopRequested) {
        requestStop(job);
      }
      job.over = true;
    }
  }

  /** The image shown: the latest preview, or the final image; null when there is none. What Save writes. */
  public BufferedImage image() {
    return image;
  }

  // ---- on the worker ----

  /** The job folder, the export, and the render unless Stop came; then back to the event thread. */
  private void runJob(Job started, HomeSnapshot snapshot, ExportOptions options) {
    boolean sent = false;
    try {
      Path folder;
      ScenePackage exported;
      try {
        folder = jobs.create(snapshot.homeName(), LocalDateTime.now()).toAbsolutePath();
        exported = export.export(snapshot, options, folder);
      } catch (Throwable failure) { // out of memory included: it must reach the user
        if (!(failure instanceof IOException)) {
          failure.printStackTrace();
        }
        post(() -> notSent(started, Key.FAILED, text(Key.EXPORT_FAILED, describe(failure)), true));
        return;
      }
      if (started.stopRequested) {
        post(() -> notSent(started, Key.STOPPED, null, false));
        return;
      }
      RenderHandle handle;
      try {
        RenderRequest request = new RenderRequest(folder, exported.json().getFileName().toString(), options.preset(),
            DEVICE, DENOISE);
        handle = renderer.render(request, started.owner, started);
      } catch (RendererBusyException busy) {
        post(() -> notSent(started, null, null, false)); // the status line names the other home
        return;
      } catch (RendererUnavailableException noRenderer) {
        String reason = noRenderer.reason();
        post(() -> renderUnavailable(started, reason));
        return;
      } catch (Throwable failure) {
        failure.printStackTrace();
        post(() -> notSent(started, Key.FAILED, text(Key.RENDER_FAILED, describe(failure)), true));
        return;
      }
      sent = true;
      post(() -> renderSent(started, handle));
    } finally {
      if (!sent) {
        prune();
      }
    }
  }

  /** Decodes a preview; {@code preview.png} is opened, read and closed at once (protocol section 8.8). */
  private void decodeFrame(Job running, Frame frame) {
    if (running.over) {
      return;
    }
    BufferedImage decoded = read(frame.image());
    post(() -> frameDecoded(running, frame, decoded));
  }

  /** Reads {@code final.png}, then prunes the job folders. */
  private void loadFinal(Job ended, Done done) {
    BufferedImage loaded = read(done.png());
    post(() -> finalLoaded(ended, done, loaded));
    prune();
  }

  private static BufferedImage read(Path png) {
    try {
      return ImageIO.read(png.toFile());
    } catch (Throwable unreadable) { // a missing, half-written or huge file: no image this time
      return null;
    }
  }

  private void prune() {
    try {
      jobs.prune();
    } catch (Throwable ignored) {
      // prune never throws; a job's end must not fail on it
    }
  }

  /**
   * Hands {@code task} to the worker; false when the worker refuses it (shut down, or full). Called on the event
   * thread and on a renderer thread, where nothing may be thrown.
   */
  private boolean submit(Runnable task) {
    try {
      worker.execute(task);
      return true;
    } catch (RejectedExecutionException refused) {
      return false;
    }
  }

  // ---- on the event thread: what the worker and the renderer report ----

  private void helloArrived(Hello received, Throwable failure) {
    if (closed) {
      return;
    }
    if (failure != null || received == null) {
      unavailable = reason(failure);
      message = text(Key.UNAVAILABLE, unavailable);
      error = true;
    } else {
      hello = received;
      if (!received.gpuAvailable()) {
        message = text(Key.NO_GPU);
      } else if (!received.notes().isEmpty()) {
        message = text(Key.NOTES, String.join(NOTE_SEPARATOR, received.notes()));
      }
    }
    show();
  }

  /** The render went out. A Stop (or close) that came while it was being sent is applied now. */
  private void renderSent(Job sent, RenderHandle handle) {
    sent.handle = handle;
    if (sent.stopRequested) {
      handle.stop();
    }
  }

  /** The job ended before its render was sent: Stop during the export, a failed export, the renderer taken. */
  private void notSent(Job ended, String statusKey, String why, boolean failed) {
    if (closed || ended != job) {
      return;
    }
    end(statusKey, why, failed);
  }

  private void renderUnavailable(Job ended, String reason) {
    if (closed || ended != job) {
      return;
    }
    unavailable = reason;
    end(null, text(Key.UNAVAILABLE, reason), true);
  }

  private void statusArrived(Job running, Status status) {
    if (closed || running != job || running.finishing) {
      return;
    }
    running.phase = status.phase();
    show();
  }

  private void frameDecoded(Job running, Frame frame, BufferedImage decoded) {
    if (closed || running != job || running.finishing || frame.seq() <= running.lastSeq) {
      return; // an older frame decoded late, or one that came after the end
    }
    running.lastSeq = frame.seq();
    running.target = frame.target();
    running.phase = Status.RENDERING;
    progress = Math.max(0, Math.min(100, frame.progress()));
    samples = samplesText(frame.samples(), frame.target());
    if (decoded != null) {
      image = decoded;
    }
    show();
  }

  private void jobFinished(Job ended, JobOutcome outcome) {
    if (closed || ended != job) {
      submit(this::prune);
      return;
    }
    switch (outcome.kind()) {
      case DONE:
        Done done = outcome.done();
        if (!done.stopped()) {
          ended.finishing = true;
          ended.over = true;
          if (submit(() -> loadFinal(ended, done))) {
            show();
          } else {
            finalLoaded(ended, done, null); // ends the job: the final image cannot be read
          }
          return;
        }
        end(Key.STOPPED, notesText(done.notes()), false);
        break;
      case STOP_TIMEOUT:
        end(Key.STOPPED, text(Key.STOP_TIMEOUT), false);
        break;
      case ERROR:
        RendererError failure = outcome.error();
        end(Key.FAILED, RendererError.OUT_OF_MEMORY.equals(failure.code())
            ? text(Key.OUT_OF_MEMORY) : text(Key.RENDER_FAILED, failure.message()), true);
        break;
      default: // CRASHED
        end(Key.FAILED, text(Key.CRASHED), true);
        break;
    }
    submit(this::prune);
  }

  private void finalLoaded(Job ended, Done done, BufferedImage loaded) {
    if (closed || ended != job) {
      return;
    }
    progress = 100;
    samples = samplesText(done.samples(), ended.target);
    if (loaded != null) {
      image = loaded;
      end(Key.DONE, notesText(done.notes()), false);
    } else {
      end(Key.DONE, text(Key.FINAL_UNREADABLE, done.png().toString()), true);
    }
  }

  private void busyChanged() {
    if (closed) {
      return;
    }
    String owner = job == null ? renderer.busyOwner() : null;
    if (!Objects.equals(owner, busyElsewhere)) {
      busyElsewhere = owner;
      show();
    }
  }

  // ---- state ----

  /** Ends the job: the elapsed time stops, the status says how it ended, Render is offered again. */
  private void end(String statusKey, String why, boolean failed) {
    Job ended = job;
    ended.over = true;
    endElapsed = elapsed(ended);
    endStatus = statusKey != null ? text(statusKey, endElapsed) : "";
    job = null;
    if (progress < 0) {
      progress = 0;
    }
    message = why;
    error = failed;
    busyElsewhere = renderer.busyOwner(); // the slot is never this job's any more: someone else's, or free
    show();
  }

  private void requestStop(Job running) {
    running.stopRequested = true;
    if (running.handle != null) {
      running.handle.stop();
    }
  }

  private boolean renderEnabled() {
    return !closed && hello != null && unavailable == null && job == null && busyElsewhere == null;
  }

  private void show() {
    if (closed) {
      return;
    }
    boolean gpu = hello != null && hello.gpuAvailable();
    String renderLabel = text(hello != null && !gpu ? Key.RENDER_ON_CPU : Key.RENDER);
    boolean stopEnabled = job != null && !job.stopRequested && !job.finishing;
    boolean saveEnabled = job == null && image != null;
    view.show(new ViewState(deviceLine(), gpu, renderLabel, statusLine(), progress,
        job != null ? elapsed(job) : endElapsed, samples, image, message, error, renderEnabled(), stopEnabled,
        saveEnabled, job == null ? busyElsewhere : null));
  }

  private String deviceLine() {
    if (hello == null) {
      return text(unavailable != null ? Key.NO_RENDERER : Key.PROBING);
    }
    if (!hello.gpuAvailable()) {
      String cpu = hello.notes().isEmpty()
          ? text(Key.CPU_DEVICE) : text(Key.CPU_DEVICE_BECAUSE, String.join(NOTE_SEPARATOR, hello.notes()));
      return cpu + SEPARATOR + text(Key.DEVICE_LUXCORE, hello.luxcore());
    }
    Device gpu = hello.devices().get(0); // LuxCore renders on the first CUDA GPU
    List<String> parts = new ArrayList<String>();
    parts.add(gpu.name());
    parts.add(text(Key.DEVICE_MEMORY, String.valueOf(Math.round(gpu.vramMB() / 1024.0))));
    if (gpu.driver() != null) {
      parts.add(text(Key.DEVICE_DRIVER, gpu.driver()));
    }
    parts.add(text(Key.DEVICE_LUXCORE, hello.luxcore()));
    if (hello.optix()) {
      parts.add(text(Key.DEVICE_OPTIX));
    }
    return String.join(SEPARATOR, parts);
  }

  private String statusLine() {
    if (job == null) {
      return busyElsewhere != null ? text(Key.BUSY_ELSEWHERE, busyElsewhere) : endStatus;
    }
    if (job.stopRequested) {
      return text(Key.STOPPING);
    }
    if (job.phase == null) {
      return text(Key.EXPORTING, elapsed(job));
    }
    switch (job.phase) {
      case Status.LOADING:
        return text(Key.LOADING, elapsed(job));
      case Status.REUSING:
        return text(Key.REUSING, elapsed(job));
      case Status.PREPARING_GPU:
        return text(Key.PREPARING, elapsed(job));
      default:
        return text(Key.RENDERING);
    }
  }

  /** {@code m:ss} since Render was clicked (ruling R-P3). */
  private String elapsed(Job running) {
    long seconds = TimeUnit.NANOSECONDS.toSeconds(Math.max(0, nanoClock.getAsLong() - running.startNanos));
    return String.format(Locale.ROOT, "%d:%02d", seconds / 60, seconds % 60);
  }

  /**
   * {@code 30/64}, never above the target: LuxCore works in batches, so a job can take more samples than its halt
   * ({@code 122} of 16); the exact count stays in {@code done.samples} and the logs. The count alone without a
   * sample halt (ruling R-F1).
   */
  private static String samplesText(int samples, int target) {
    return target > 0 ? Math.min(samples, target) + "/" + target : String.valueOf(samples);
  }

  private String notesText(List<String> notes) {
    return notes.isEmpty() ? null : text(Key.NOTES, String.join(NOTE_SEPARATOR, notes));
  }

  private String text(String key, Object... arguments) {
    return MessageFormat.format(labels.getString(key), arguments);
  }

  /** The renderer's reason for not being usable, in its own words. */
  private static String reason(Throwable failure) {
    Throwable cause = failure;
    while ((cause instanceof CompletionException || cause instanceof ExecutionException) && cause.getCause() != null) {
      cause = cause.getCause();
    }
    if (cause instanceof RendererUnavailableException) {
      return ((RendererUnavailableException) cause).reason();
    }
    return cause != null ? describe(cause) : "no hello";
  }

  /** A failure's message for the user, without a stack trace. */
  private static String describe(Throwable failure) {
    String text = failure.getMessage();
    return text != null && !text.trim().isEmpty() ? text : failure.getClass().getSimpleName();
  }

  private void post(Runnable task) {
    ui.execute(task);
  }

  /** The keys of package.properties this controller reads; {@link #ALL} fills as they are initialised. */
  private static final class Key {
    private static final String PREFIX = "GPU_PHOTO.";
    static final List<String> ALL = new ArrayList<String>();

    static final String PROBING = add("probing");
    static final String NO_RENDERER = add("noRenderer");
    static final String DEVICE_MEMORY = add("deviceMemory");
    static final String DEVICE_DRIVER = add("deviceDriver");
    static final String DEVICE_LUXCORE = add("deviceLuxCore");
    static final String DEVICE_OPTIX = add("deviceOptix");
    static final String CPU_DEVICE = add("cpuDevice");
    static final String CPU_DEVICE_BECAUSE = add("cpuDeviceBecause");
    static final String RENDER = add("render");
    static final String RENDER_ON_CPU = add("renderOnCpu");
    static final String NO_GPU = add("noGpu");
    static final String NOTES = add("notes");
    static final String UNAVAILABLE = add("unavailable");
    static final String UNSAVED_HOME = add("unsavedHome");
    static final String EXPORTING = add("exporting");
    static final String LOADING = add("loading");
    static final String REUSING = add("reusing");
    static final String PREPARING = add("preparing");
    static final String RENDERING = add("rendering");
    static final String STOPPING = add("stopping");
    static final String DONE = add("done");
    static final String STOPPED = add("stopped");
    static final String FAILED = add("failed");
    static final String BUSY_ELSEWHERE = add("busyElsewhere");
    static final String STOP_TIMEOUT = add("stopTimeout");
    static final String CRASHED = add("crashed");
    static final String OUT_OF_MEMORY = add("outOfMemory");
    static final String RENDER_FAILED = add("renderFailed");
    static final String EXPORT_FAILED = add("exportFailed");
    static final String FINAL_UNREADABLE = add("finalUnreadable");
    static final String NOT_STARTED = add("notStarted");

    private Key() {
    }

    private static String add(String name) {
      String key = PREFIX + name;
      ALL.add(key);
      return key;
    }
  }

  /** One job, from Render to its end. Its listener methods run on a renderer thread and only post. */
  private final class Job implements JobListener {
    final long startNanos;
    /** The home's name, or the unsaved-home label (ruling R-T4b): shown to the other homes. */
    final String owner;
    /** Written on the event thread by Stop or close; read by the worker before it sends the render. */
    volatile boolean stopRequested;
    /** Written on the event thread when the job is over or the dialog closed: previews are no longer decoded. */
    volatile boolean over;
    // On the event thread only:
    /** Null until render() has returned it to the worker and the worker posted it here. */
    RenderHandle handle;
    /** The last status phase; null before the first. */
    String phase;
    /** A done that ran to its halt came; final.png is being read. */
    boolean finishing;
    int lastSeq;
    int target;

    Job(long startNanos, String owner) {
      this.startNanos = startNanos;
      this.owner = owner;
    }

    @Override
    public void status(Status status) {
      post(() -> statusArrived(this, status));
    }

    @Override
    public void frame(Frame frame) {
      if (!over) {
        submit(() -> decodeFrame(this, frame)); // refused: this preview is dropped, the next one may get through
      }
    }

    @Override
    public void finished(JobOutcome outcome) {
      post(() -> jobFinished(this, outcome));
    }
  }
}
