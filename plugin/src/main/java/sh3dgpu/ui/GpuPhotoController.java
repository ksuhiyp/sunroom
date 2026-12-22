// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.Home;
import java.awt.image.BufferedImage;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.text.MessageFormat;
import java.time.Instant;
import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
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
import sh3dgpu.sidecar.PluginLog;
import sh3dgpu.sidecar.Reason;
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
import sh3dgpu.sidecar.RendererMessages.Toned;
import sh3dgpu.sidecar.RendererUnavailableException;
import sh3dgpu.sidecar.RendererVersion;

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
 * renderer, Render stays disabled and the message says why (Review Focus 3); a renderer older than
 * {@link #MIN_RENDERER} is not usable ("update the renderer").
 *
 * <p><b>Brightness</b> ({@link #setExposure}, AC-31-2): an offset on the automatic exposure in thirds of an EV, from
 * -3 to 3, kept per home for the SH3D session ({@link ExposureMemory}, never in the home) and carried into each job's
 * package ({@link ExportOptions#exposureEv()}). While a job runs, a change is sent to it ({@link RenderHandle#tone}):
 * its next previews and its final image take it. Once a job has ended with a {@code done} and its image is shown, the
 * controller keeps the job's folder, and a change re-tones that job's {@code final.png} without rendering
 * ({@link Renderer#tone}): one re-tone at a time, the latest value going when the answer comes, so a quick drag ends
 * on its last value without a queue of re-tones (plan Review Focus 1). The re-toned PNG is read on the
 * {@code worker} and replaces the shown image, which is what Save writes. A job whose {@code final.png} (or, when it
 * was stopped, last preview) was toned with another value than the slider's, because the slider moved while it
 * finished, is re-toned at once (Review Focus 2). A re-tone that gives no image keeps the image shown; the
 * {@code worker} then looks for the job's {@code final.npz}: while it is there the failure was passing
 * ({@code final.png} held open for a moment), and the slider's value is sent again, once per value, without a word;
 * when it is gone (the folder pruned or deleted), or the second try fails too, the message says why, in the
 * renderer's words (Review Focus 3). A renderer that exited before answering is said to be restarted by the next
 * move. A {@code final.png} that cannot be read at the end of a job is rebuilt by one re-tone when its
 * {@code final.npz} is there (ruling R23); a preview left by a crash, an error or a stop timeout cannot be re-toned.
 *
 * <p>Threads: {@link #open}, {@link #render}, {@link #stop}, {@link #setExposure}, {@link #tick}, {@link #close} and
 * {@link #image} are called on the {@code ui} executor's thread, the Swing event thread in SH3D, where all the
 * controller's state lives and every {@link GpuPhotoView#show} happens. Renderer callbacks come on a renderer thread
 * and are posted to {@code ui} (frames and re-toned images by way of the {@code worker}, which decodes them); nothing
 * here waits for the renderer on the event thread or on a renderer thread. The {@code worker} should run one task at
 * a time (a single thread); frames stay in order even if it does not. A task the {@code worker} refuses never raises
 * on the event thread or a renderer thread: a refused render ends with a message, a refused preview is dropped, a
 * refused final image ends the job as unreadable, a refused prune waits for the next job. After {@link #close}
 * nothing is shown again (Review Focus 1).
 */
public final class GpuPhotoController {
  /**
   * Every key of package.properties this controller reads, so the plugin's loading test can check each exists
   * (ruling R-T4c), except the texts of the renderer's reasons, which {@link Reason#LABEL_KEYS} lists. Unmodifiable.
   */
  public static final List<String> LABEL_KEYS = Collections.unmodifiableList(new ArrayList<String>(Key.ALL));
  /**
   * The oldest renderer GPU Photo works with: 0.11.2. The plugin 0.4.3 exports a physical sky with turbidity 2.8, and
   * only a renderer from 0.11.2 tones it against the reference that turbidity belongs to; an older one tones it
   * against the old reference 124.09, about 0.4 EV off, and says the sky turbidity note (hidden since 13 Dec 2026).
   * (0.8.0, the minimum until then, drew the Depth of field and Spherical lenses, so the dialog no longer says those
   * are drawn as Default, which an older renderer would still do. 0.3.0 was the first to render
   * {@code lights.ceiling}, the ceiling light as SunFlow's sphere: 0.2.0's schema lets {@code lights} hold no other
   * field, and the exporter always writes {@code lights.ceiling}, so it would refuse every package of this plugin as
   * {@code bad-scene}.)
   */
  public static final String MIN_RENDERER = "0.11.2";
  /** The brightness goes from minus this to this, EV. */
  public static final int MAX_EXPOSURE_EV = 3;
  /** The brightness's steps per EV: thirds. */
  public static final int EXPOSURE_STEPS_PER_EV = 3;

  /** Plan ruling "Dialog defaults": no device selector in Phase 1, and the denoiser on. */
  private static final String DEVICE = "auto";
  private static final boolean DENOISE = true;
  private static final String SEPARATOR = " \u00b7 ";
  private static final String NOTE_SEPARATOR = "; ";
  /** What the support file says of the renderer and LuxCore versions before (or without) a hello. */
  private static final String NOT_STARTED = "not started";
  /** Two exposures closer than this are the same: the steps are a third of an EV apart. */
  private static final double SAME_EV = 1e-6;
  /** The job's linear image, which a re-tone tones (protocol section 7): while it is there, a re-tone can work. */
  private static final String FINAL_NPZ = "final.npz";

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
  /**
   * Whether {@link #image}, when there is one, came from a job whose snapshot's camera lens was Spherical: set by
   * {@link #render} from the snapshot (the home's lens may change afterwards) and kept through the job's re-tones.
   */
  private boolean imageIsPanorama;
  private int progress;
  private String samples = "";
  /** How the last job ended, and its elapsed time when it did. */
  private String endStatus = "";
  private String endElapsed = "";
  private String message;
  private boolean error;
  /** The brightness, EV, in thirds from -3 to 3: the next job's, and what the shown image is toned to follow. */
  private double exposureEv;
  /** The folder of the finished job whose image is shown and can be re-toned; null when there is none. */
  private Path toneFolder;
  /** The exposure the shown image of {@link #toneFolder} has, EV. */
  private double toneShownEv;
  /** A re-tone of {@link #toneFolder} is asked for and not in yet (its PNG included): the next one waits. */
  private boolean retoning;
  /** Counts the images that can be re-toned: an answer for an earlier one is ignored. */
  private int toneGeneration;
  /** The value already re-sent once after a re-tone failed while final.npz was there (NaN: none). */
  private double retriedEv = Double.NaN;
  /** What the last job's end said, put back by a re-tone that works after a failure. */
  private String jobMessage;
  private boolean jobError;
  /**
   * {@link #message} says the shown image is not what it should be (a re-tone failed, or final.png could not be
   * read): a re-tone that works puts {@link #jobMessage} back.
   */
  private boolean messageAwaitsRetone;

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
   * @param labels the plugin's package.properties, holding {@link #LABEL_KEYS} and {@link Reason#LABEL_KEYS}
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

  /**
   * Shows the first state, with the home's brightness of this session; listens for other homes' jobs and asks the
   * renderer for its {@code hello}. Once.
   */
  public void open() {
    if (opened || closed) {
      return;
    }
    opened = true;
    exposureEv = ExposureMemory.get(home);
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

  /** {@link #render(int, int, String, int, boolean)} with a preset: no time budget. */
  public void render(int width, int height, String preset, boolean ceilingLights) {
    render(width, height, preset, 0, ceilingLights);
  }

  /**
   * Renders the home as it is now: takes the snapshot here, then exports and sends the render on the worker. Does
   * nothing unless Render is enabled.
   *
   * @param preset one of {@link ExportOptions#PRESETS}, or {@link ExportOptions#CUSTOM}
   * @param customMinutes the time budget of Custom, {@link ExportOptions#MIN_CUSTOM_MINUTES} to
   *     {@link ExportOptions#MAX_CUSTOM_MINUTES}; 0 for a preset. Custom goes into the package only: the render
   *     request names no preset, so the renderer takes the halts from the package
   * @param ceilingLights the Ceiling lights box: whether the job has SH3D's ceiling-light option on (T3,
   *     {@link ExportOptions#ceilingLights()}); it goes into the export only, never into the home. A change from the
   *     last job changes the package's lights, so the renderer loads the scene again
   */
  public void render(int width, int height, String preset, int customMinutes, boolean ceilingLights) {
    if (!renderEnabled()) {
      return;
    }
    long start = nanoClock.getAsLong();
    HomeSnapshot snapshot;
    ExportOptions options;
    try {
      snapshot = HomeSnapshot.take(home);
      options = new ExportOptions(width, height, preset, customMinutes, DEVICE, DENOISE, exposureEv, ceilingLights,
          applicationVersion, pluginVersion, Instant.now(), snapshot.homeName());
    } catch (RuntimeException failure) {
      if (!(failure instanceof IllegalArgumentException)) {
        PluginLog.session().failure("GPU Photo could not take the home to render", failure);
      }
      message = text(Key.EXPORT_FAILED, PluginLog.describe(failure));
      error = true;
      show();
      return;
    }
    Job started = new Job(start, snapshot.homeName() != null ? snapshot.homeName() : text(Key.UNSAVED_HOME),
        exposureEv);
    job = started;
    forgetToneFolder();   // the last job's image goes: a re-tone of it that is still out is ignored
    image = null;
    imageIsPanorama = snapshot.home().getCamera().getLens() == Camera.Lens.SPHERICAL;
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

  /**
   * Sets the brightness: {@code ev} clamped to -{@link #MAX_EXPOSURE_EV}..{@link #MAX_EXPOSURE_EV} and rounded to
   * the nearest third; a NaN is ignored. Remembered for the home ({@link ExposureMemory}). While a job runs, it is
   * sent to the job (its next previews and its final image take it); once a job's image is shown, that image is
   * re-toned, one re-tone at a time (the newest value goes when the answer comes). Does nothing when the value does
   * not change, or after {@link #close}.
   */
  public void setExposure(double ev) {
    if (closed || Double.isNaN(ev)) {
      return;
    }
    double clamped = Math.max(-MAX_EXPOSURE_EV, Math.min(MAX_EXPOSURE_EV, ev));
    double wanted = Math.round(clamped * EXPOSURE_STEPS_PER_EV) / (double) EXPOSURE_STEPS_PER_EV;
    if (same(wanted, exposureEv)) {
      return;
    }
    exposureEv = wanted;
    ExposureMemory.put(home, wanted);
    if (job != null) {
      toneRunningJob(job);   // a job finishing (its done is in) is re-toned once its final image is shown
    } else {
      retoneIfNeeded();
    }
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
    JobFolders.release(this);
  }

  /**
   * The versions the support file's {@code about.txt} opens with, in this order: {@code plugin}, {@code renderer} and
   * {@code luxcore} (both {@code not started} while there is no hello, which is also when it failed), {@code sh3d},
   * {@code java} and {@code os}. Plain English, as the other lines the plugin writes to its logs. On the event thread,
   * where the hello is kept.
   */
  public Map<String, String> supportFacts() {
    Map<String, String> facts = new LinkedHashMap<String, String>();
    facts.put("plugin", pluginVersion);
    facts.put("renderer", hello != null ? hello.renderer() : NOT_STARTED);
    facts.put("luxcore", hello != null ? hello.luxcore() : NOT_STARTED);
    facts.put("sh3d", applicationVersion);
    facts.put("java", System.getProperty("java.version") + " (" + System.getProperty("java.vendor") + ")");
    facts.put("os", System.getProperty("os.name") + " " + System.getProperty("os.version") + " ("
        + System.getProperty("os.arch") + ")");
    return facts;
  }

  /** The image shown: the latest preview, or the final image; null when there is none. What Save writes. */
  public BufferedImage image() {
    return image;
  }

  /**
   * Whether {@link #image} is a panorama: it came from a job whose camera's lens was Spherical when Render was
   * clicked, whatever the home's lens is now, and through that job's re-tones (AC-16-2). False with no image. Save…
   * writes the 360-degree tags into such an image's file.
   */
  public boolean imageIsPanorama() {
    return image != null && imageIsPanorama;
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
        started.folder = folder;   // before the render is sent: its end may reach the event thread before the handle
        exported = export.export(snapshot, options, folder);
      } catch (Throwable failure) { // out of memory included: it must reach the user
        if (failure instanceof IOException) {   // a disk or file problem the user is told: its message, no trace
          PluginLog.session().line("GPU Photo could not export the home: " + PluginLog.describe(failure));
        } else {
          PluginLog.session().failure("GPU Photo could not export the home", failure);
        }
        post(() -> notSent(started, Key.FAILED, text(Key.EXPORT_FAILED, PluginLog.describe(failure)), true));
        return;
      }
      if (started.stopRequested) {
        post(() -> notSent(started, Key.STOPPED, null, false));
        return;
      }
      RenderHandle handle;
      try {
        RenderRequest request = new RenderRequest(folder, exported.json().getFileName().toString(),
            options.requestPreset(), DEVICE, DENOISE);
        handle = renderer.render(request, started.owner, started);
      } catch (RendererBusyException busy) {
        post(() -> notSent(started, null, null, false)); // the status line names the other home
        return;
      } catch (RendererUnavailableException noRenderer) {
        Reason why = noRenderer.why();
        post(() -> renderUnavailable(started, why));
        return;
      } catch (Throwable failure) {
        PluginLog.session().failure("GPU Photo could not send the render to the renderer", failure);
        post(() -> notSent(started, Key.FAILED, text(Key.RENDER_FAILED, PluginLog.describe(failure)), true));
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

  /** Reads {@code final.png} (and, when it cannot, looks for {@code final.npz}), then prunes the job folders. */
  private void loadFinal(Job ended, Done done) {
    BufferedImage loaded = read(done.png());
    boolean linearThere = loaded == null && linearImageThere(ended.folder);
    post(() -> finalLoaded(ended, done, loaded, linearThere));
    prune();
  }

  /** Whether {@code folder} holds {@code final.npz}, so a re-tone can still work there. Never throws. */
  private static boolean linearImageThere(Path folder) {
    try {
      return folder != null && Files.isRegularFile(folder.resolve(FINAL_NPZ));
    } catch (RuntimeException unreadable) {
      return false;
    }
  }

  /** After a re-tone that gave no image: is {@code final.npz} still there? Then back to the event thread. */
  private void checkLinearImage(int generation, double asked, Path folder, String why) {
    boolean there = linearImageThere(folder);
    post(() -> retoneRefused(generation, asked, why, there));
  }

  /** Reads a re-toned {@code final.png}; it is opened, read and closed at once (protocol section 7). */
  private void loadRetoned(int generation, double asked, Toned toned) {
    BufferedImage loaded = read(toned.image());
    post(() -> retoneLoaded(generation, asked, toned, loaded));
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
    } else if (!RendererVersion.atLeast(received.renderer(), MIN_RENDERER)) {
      hello = received;   // the device line still names the GPU
      unavailable = text(Key.RENDERER_TOO_OLD, received.renderer(), MIN_RENDERER);
      message = unavailable;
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

  /**
   * The render went out. A Stop (or close) that came while it was being sent is applied now, and so is a brightness
   * changed since Render (the package has the value of Render).
   */
  private void renderSent(Job sent, RenderHandle handle) {
    sent.handle = handle;
    if (sent.stopRequested) {
      handle.stop();
    } else if (sent == job) {
      toneRunningJob(sent);
    }
  }

  /** The job ended before its render was sent: Stop during the export, a failed export, the renderer taken. */
  private void notSent(Job ended, String statusKey, String why, boolean failed) {
    if (closed || ended != job) {
      return;
    }
    end(statusKey, why, failed);
  }

  private void renderUnavailable(Job ended, Reason why) {
    if (closed || ended != job) {
      return;
    }
    unavailable = whyText(why);
    end(null, text(Key.UNAVAILABLE, unavailable), true);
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
      running.previewEv = frame.exposureEv() != null ? frame.exposureEv() : running.exportEv;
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
            finalLoaded(ended, done, null, false); // ends the job: the final image cannot be read
          }
          return;
        }
        if (image != null) {   // the last preview stays (ruling R-T4a); the stopped job's final.npz can re-tone it
          keepToneFolder(ended.folder, ended.previewEv);
        }
        end(Key.STOPPED, notesText(done.notes()), false);
        retoneIfNeeded();   // the preview has an older value than the slider's
        break;
      case STOP_TIMEOUT:
        end(Key.STOPPED, text(Key.STOP_TIMEOUT), false);
        break;
      case ERROR:
        end(Key.FAILED, rendererErrorText(outcome.error()), true);
        break;
      default: // CRASHED
        end(Key.FAILED, text(Key.CRASHED), true);
        break;
    }
    submit(this::prune);
  }

  /**
   * A renderer error as the sentence of its code: out of memory says what to try; the other known codes put the
   * renderer's own English message after {@code Details:}; a code this plugin does not know is named as well, as the
   * renderer wrote it ({@link RendererError#code()} would take it for {@code internal}, which tells a support request
   * less).
   */
  private String rendererErrorText(RendererError failure) {
    String code = failure.rawCode() != null ? failure.rawCode() : failure.code();
    switch (code) {
      case RendererError.OUT_OF_MEMORY:
        return text(Key.OUT_OF_MEMORY);
      case RendererError.NO_DEVICE:
        return text(Key.ERROR_NO_DEVICE, failure.message());
      case RendererError.BAD_SCENE:
        return text(Key.ERROR_BAD_SCENE, failure.message());
      case RendererError.INTERNAL:
        return text(Key.ERROR_INTERNAL, failure.message());
      case RendererError.BUSY:
        return text(Key.ERROR_BUSY, failure.message());
      case RendererError.BAD_MESSAGE:
        return text(Key.ERROR_BAD_MESSAGE, failure.message());
      default:
        return text(Key.ERROR_UNKNOWN, code, failure.message());
    }
  }

  /**
   * The job ran to its halt and {@code final.png} was read, or not: then, when {@code final.npz} is there
   * ({@code linearThere}), one re-tone rebuilds it (ruling R23); the slider is on meanwhile.
   */
  private void finalLoaded(Job ended, Done done, BufferedImage loaded, boolean linearThere) {
    if (closed || ended != job) {
      return;
    }
    progress = 100;
    samples = samplesText(done.samples(), ended.target);
    if (loaded != null) {
      image = loaded;
      keepToneFolder(ended.folder, done.exposureEv() != null ? done.exposureEv() : ended.exportEv);
      end(Key.DONE, notesText(done.notes()), false);
      retoneIfNeeded();   // the slider moved while the job finished: final.png has an older value (Review Focus 2)
    } else if (linearThere && ended.folder != null) {
      keepToneFolder(ended.folder, Double.NaN);   // no value is "the same": the re-tone goes whatever the slider says
      end(Key.DONE, text(Key.FINAL_UNREADABLE, done.png().toString()), true);
      jobMessage = notesText(done.notes());   // what a re-tone that rebuilds the image puts back
      jobError = false;
      messageAwaitsRetone = true;
      retoneIfNeeded();
    } else {
      end(Key.DONE, text(Key.FINAL_UNREADABLE, done.png().toString()), true);
    }
  }

  /**
   * A re-tone's answer: its PNG is read on the worker. Without an image, the worker looks for {@code final.npz}
   * ({@link #retoneRefused}). A renderer that exited before it answered is restarted by the next one: said so, and a
   * value newer than the one asked goes now.
   */
  private void tonedArrived(int generation, double asked, Toned toned, Throwable failure) {
    if (closed || generation != toneGeneration) {
      return; // closed, or the image is no longer shown: a new render started
    }
    if (failure == null && toned != null && toned.image() != null) {
      if (!submit(() -> loadRetoned(generation, asked, toned))) {
        retoneLoaded(generation, asked, toned, null);
      }
      return;
    }
    if (failure != null || toned == null) {
      retoning = false;
      showRetoneProblem(text(Key.RETONE_RENDERER_STOPPED, failure != null ? reason(failure) : "no answer"));
      if (!same(asked, exposureEv)) {
        retoneIfNeeded();
      }
      return;
    }
    String why = toned.message() != null ? toned.message() : toned.job().toString();   // the renderer's words
    Path folder = toneFolder;
    if (!submit(() -> checkLinearImage(generation, asked, folder, why))) {
      retoneRefused(generation, asked, why, false);
    }
  }

  /**
   * A re-tone gave no image. With {@code final.npz} still there ({@code linearThere}) the failure was passing (another
   * program, or this dialog reading the last answer, held {@code final.png} open as the renderer replaced it): the
   * slider's value goes again, once per value, and nothing is said. Else, or when that second try failed too, the
   * image stays and the message gives the renderer's reason; a value newer than the one asked goes now.
   */
  private void retoneRefused(int generation, double asked, String why, boolean linearThere) {
    if (closed || generation != toneGeneration) {
      return;
    }
    if (linearThere && !same(retriedEv, exposureEv)) {
      retriedEv = exposureEv;
      sendRetone();   // retoning stays on
      return;
    }
    retoning = false;
    showRetoneProblem(text(Key.RETONE_FAILED, why));
    if (!same(asked, exposureEv)) {
      retoneIfNeeded();
    }
  }

  /** The re-toned PNG was read (or not): it replaces the shown image; then the newest value goes, if it differs. */
  private void retoneLoaded(int generation, double asked, Toned toned, BufferedImage loaded) {
    if (closed || generation != toneGeneration) {
      return;
    }
    retoning = false;
    if (loaded == null) {
      showRetoneProblem(text(Key.FINAL_UNREADABLE, toned.image().toString()));
      if (!same(asked, exposureEv)) {
        retoneIfNeeded();
      }
      return;
    }
    image = loaded;
    // The value the renderer says the image has: an answer to an earlier tone of this folder (one that reached the
    // job as it ended) can come for this request, and is then followed by one with the slider's value.
    toneShownEv = toned.exposureEv();
    retriedEv = Double.NaN;
    if (messageAwaitsRetone) {   // the job's own end message (its notes), not the failure, is true again
      message = jobMessage;
      error = jobError;
      messageAwaitsRetone = false;
    }
    show();
    retoneIfNeeded();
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
    jobMessage = why;
    jobError = failed;
    messageAwaitsRetone = false;
    busyElsewhere = renderer.busyOwner(); // the slot is never this job's any more: someone else's, or free
    show();
  }

  private void requestStop(Job running) {
    running.stopRequested = true;
    if (running.handle != null) {
      running.handle.stop();
    }
  }

  /** Sends the brightness to the running job, if it has not got it and can still take it. */
  private void toneRunningJob(Job running) {
    if (running.handle != null && !running.finishing && !running.over && !same(exposureEv, running.sentEv)) {
      running.sentEv = exposureEv;
      running.handle.tone(exposureEv);
    }
  }

  /**
   * The image shown is {@code folder}'s and has {@code shownEv}: it can be re-toned. The folder is held from the prune.
   */
  private void keepToneFolder(Path folder, double shownEv) {
    JobFolders.hold(this, folder);
    toneFolder = folder;
    toneShownEv = shownEv;
  }

  /** The image shown is no longer one that can be re-toned; a re-tone still out is ignored when it comes. */
  private void forgetToneFolder() {
    JobFolders.release(this);
    toneFolder = null;
    retoning = false;
    toneGeneration++;
    retriedEv = Double.NaN;
    messageAwaitsRetone = false;
  }

  /**
   * Re-tones the shown image of the finished job when it does not have the slider's value, unless a re-tone is out
   * already: the newest value goes when its answer comes (Review Focus 1).
   */
  private void retoneIfNeeded() {
    if (closed || job != null || toneFolder == null || retoning || same(toneShownEv, exposureEv)) {
      return;
    }
    sendRetone();
  }

  /** Asks the renderer to re-tone {@link #toneFolder} with the slider's value; the answer goes to tonedArrived. */
  private void sendRetone() {
    retoning = true;
    int generation = toneGeneration;
    double asked = exposureEv;
    CompletableFuture<Toned> answer;
    try {
      answer = renderer.tone(toneFolder, asked);
    } catch (RuntimeException failure) {
      answer = new CompletableFuture<Toned>();
      answer.completeExceptionally(failure);
    }
    // Runs on a renderer thread, or here if the answer is already known: either way, only posts.
    answer.whenComplete((toned, failure) -> post(() -> tonedArrived(generation, asked, toned, failure)));
  }

  /** The shown image stays; the message says why it is not the slider's, until a re-tone works. */
  private void showRetoneProblem(String why) {
    message = why;
    error = true;
    messageAwaitsRetone = true;
    show();
  }

  private static boolean same(double a, double b) {
    return Math.abs(a - b) < SAME_EV;
  }

  private boolean renderEnabled() {
    return !closed && hello != null && unavailable == null && job == null && busyElsewhere == null;
  }

  /**
   * A job runs, or a finished job's image, shown or to be rebuilt, can be re-toned: not a preview left by a crash, an
   * error or a stop timeout, which has no {@code final.npz} behind it (ruling R23).
   */
  private boolean exposureEnabled() {
    return !closed && (job != null || toneFolder != null);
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
        saveEnabled, job == null ? busyElsewhere : null, exposureEv, exposureEnabled()));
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

  /**
   * The renderer's reason for not being usable, as the keyed sentence of package.properties. A failure that is not the
   * client's own reason is "The renderer failed", with its message as the detail.
   */
  private String reason(Throwable failure) {
    Throwable cause = failure;
    while ((cause instanceof CompletionException || cause instanceof ExecutionException) && cause.getCause() != null) {
      cause = cause.getCause();
    }
    if (cause instanceof RendererUnavailableException) {
      return whyText(((RendererUnavailableException) cause).why());
    }
    String detail = cause != null ? PluginLog.describe(cause) : "no hello";
    return whyText(Reason.of("failed", "The renderer failed: " + detail, detail));
  }

  /** A reason's key in package.properties, filled with its arguments. */
  private String whyText(Reason why) {
    return text(why.labelKey(), why.arguments());
  }

  private void post(Runnable task) {
    ui.execute(task);
  }

  // ---- for the Windows test (same package) ----

  /**
   * The exposure the preview shown was toned with, EV (its frame's {@code exposure_EV}, or the package's), while a job
   * runs; NaN when none does. On the ui executor.
   */
  double previewEv() {
    return job != null ? job.previewEv : Double.NaN;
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
    static final String ERROR_NO_DEVICE = add("error.noDevice");
    static final String ERROR_BAD_SCENE = add("error.badScene");
    static final String ERROR_INTERNAL = add("error.internal");
    static final String ERROR_BUSY = add("error.busy");
    static final String ERROR_BAD_MESSAGE = add("error.badMessage");
    static final String ERROR_UNKNOWN = add("error.unknown");
    static final String RENDER_FAILED = add("renderFailed");
    static final String EXPORT_FAILED = add("exportFailed");
    static final String FINAL_UNREADABLE = add("finalUnreadable");
    static final String NOT_STARTED = add("notStarted");
    static final String RENDERER_TOO_OLD = add("rendererTooOld");
    static final String RETONE_FAILED = add("retoneFailed");
    static final String RETONE_RENDERER_STOPPED = add("retoneRendererStopped");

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
    /** The brightness its package carries, EV. */
    final double exportEv;
    /** Written on the event thread by Stop or close; read by the worker before it sends the render. */
    volatile boolean stopRequested;
    /** Written on the event thread when the job is over or the dialog closed: previews are no longer decoded. */
    volatile boolean over;
    /** The job folder; written by the worker before the render is sent, null until then. */
    volatile Path folder;
    // On the event thread only:
    /** Null until render() has returned it to the worker and the worker posted it here. */
    RenderHandle handle;
    /** The last status phase; null before the first. */
    String phase;
    /** A done that ran to its halt came; final.png is being read. */
    boolean finishing;
    int lastSeq;
    int target;
    /** The brightness the job was last given, EV: its package's, then each one sent to it. */
    double sentEv;
    /** The exposure of the preview shown last, EV (the package's for a renderer that does not say). */
    double previewEv;

    Job(long startNanos, String owner, double exportEv) {
      this.startNanos = startNanos;
      this.owner = owner;
      this.exportEv = exportEv;
      this.sentEv = exportEv;
      this.previewEv = exportEv;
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
