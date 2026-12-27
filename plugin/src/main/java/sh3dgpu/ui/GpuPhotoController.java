// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.Home;
import java.awt.Dimension;
import java.awt.image.BufferedImage;
import java.nio.file.Path;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Objects;
import java.util.ResourceBundle;
import java.util.Set;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.Executor;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.TimeUnit;
import java.util.function.LongSupplier;
import sh3dgpu.exporter.ExportConfig;
import sh3dgpu.exporter.ExportOptions;
import sh3dgpu.exporter.HomeSnapshot;
import sh3dgpu.install.RendererSetup;
import sh3dgpu.sidecar.JobFolders;
import sh3dgpu.sidecar.JobOutcome;
import sh3dgpu.sidecar.PluginLog;
import sh3dgpu.sidecar.Reason;
import sh3dgpu.sidecar.RenderHandle;
import sh3dgpu.sidecar.Renderer;
import sh3dgpu.sidecar.RendererMessages.Done;
import sh3dgpu.sidecar.RendererMessages.Frame;
import sh3dgpu.sidecar.RendererMessages.Hello;
import sh3dgpu.sidecar.RendererMessages.RendererError;
import sh3dgpu.sidecar.RendererMessages.Status;
import sh3dgpu.sidecar.RendererMessages.Toned;
import sh3dgpu.sidecar.RendererUnavailableException;

/**
 * Drives one home's GPU photo, from the snapshot to the final image (spec section 6.1), and tells a
 * {@link GpuPhotoView} what to show; it knows nothing of Swing.
 *
 * <p>A job goes through these steps. <b>Render</b> ({@link #render}) takes the snapshot on the calling thread, the
 * Swing event thread (G18, AC-05-3), and starts the elapsed clock (ruling R-P3: one clock from the click, export
 * included). The job's own steps are a {@link JobRun}'s, which the points-of-view batch runs too (design P3-2 section
 * 9): on the {@code worker}, a job folder is created ({@link JobFolders}), the snapshot exported into it, and the
 * {@code render} sent, unless Stop came during the export (plan ruling: the export has no cancel hook, so the render is
 * simply not sent). The texts of the renderer (the device line, why it cannot be used, its errors) are {@link
 * RenderTexts}', shared with the batch too. Until the renderer's first {@code status} the line says "Exporting the
 * home…", the renderer's reading of the package included; the {@code status} messages then say loading, using the
 * loaded home (the renderer kept the last job's scene and only re-applies the camera), preparing the GPU or rendering;
 * a job stopped or failing before its first status has none. Each {@code frame}'s preview is decoded on the {@code
 * worker}. The job ends with a {@code done} that ran to its halt ({@code final.png} is read on the {@code worker} and
 * becomes the image), a stopped {@code done} or a stop the renderer did not honour in time (the last decoded preview
 * stays, ruling R-T4a), a renderer {@code error}, or a crash; each ends with a plain message, never a stack trace, and
 * Render offered again. After each job, old job folders are pruned on the {@code worker}. While another home's job
 * holds the renderer, Render is disabled and the status line names that home (Review Focus 2). Render needs the
 * renderer {@link RendererReadiness.State#READY} (P3-5, {@link ReadinessCheck}): the GPU is checked before any
 * download; without a usable renderer, Render stays disabled, the message says why (Review Focus 3) and the state
 * carries what is offered ({@link ViewState#offer()}: Install renderer… or Reinstall renderer…); while a renderer is
 * installed the window says so, and when the install ends it checks again, so the new renderer is used in the same
 * window (BL-032). GPU only (BL-232): every job asks for the GPU, and a hello with no GPU is no usable renderer.
 *
 * <p><b>Brightness</b> ({@link #setExposure}, AC-31-2): an offset on the automatic exposure in thirds of an EV, from
 * -3 to 3, kept per home for the SH3D session ({@link ExposureMemory}, never in the home) and carried into each job's
 * package ({@link ExportOptions#exposureEv()}). While a job runs, a change is sent to it ({@link RenderHandle#tone}):
 * its next previews and its final image take it. Once a job has ended with a {@code done} and its image is shown, the
 * controller keeps the job's folder, and a change re-tones that job's {@code final.png} without rendering
 * ({@link Renderer#tone}): one re-tone at a time, the latest value going when the answer comes, so a quick drag ends
 * on its last value without a queue of re-tones (plan Review Focus 1). The re-toned PNG is read on the
 * {@code worker} and replaces the shown image; Save writes that PNG ({@link #savedImage}). A job whose
 * {@code final.png} (or, when it was stopped, last preview) was toned with another value than the slider's, because
 * the slider moved while it finished, is re-toned at once (Review Focus 2). A re-tone that gives no image keeps the
 * image shown; the {@code worker} then looks for the job's {@code final.npz}: while it is there the failure was passing
 * ({@code final.png} held open for a moment), and the slider's value is sent again, once per value, without a word;
 * when it is gone (the folder pruned or deleted), or the second try fails too, the message says why, in the
 * renderer's words (Review Focus 3). A renderer that exited before answering is said to be restarted by the next
 * move. A {@code final.png} that cannot be read at the end of a job is rebuilt by one re-tone when its
 * {@code final.npz} is there (ruling R23); a preview left by a crash, an error or a stop timeout cannot be re-toned.
 *
 * <p><b>Sweet Home 3D's own memory</b> (BL-029, BL-030). Every image is held at the size the dialog shows it
 * ({@link #setDisplaySize}; {@link JobRun#read(Path, Dimension)} decodes it subsampled), and Save… writes the
 * renderer's full-size file of the image shown ({@link #savedImage}), never a copy held in memory. Running out of
 * memory while the home is copied ({@link HomeSnapshot#take}) or exported is a plain sentence, the home unchanged and
 * the trace in {@code plugin.log} ({@link RenderTexts#exportFailed}); it never escapes onto the event thread.
 *
 * <p>Threads: {@link #open}, {@link #render}, {@link #stop}, {@link #setExposure}, {@link #tick}, {@link #close} and
 * {@link #image} are called on the {@code ui} executor's thread, the Swing event thread in SH3D, where all the
 * controller's state lives and every {@link GpuPhotoView#show} happens. Renderer callbacks come on a renderer thread
 * and are posted to {@code ui} (frames and re-toned images by way of the {@code worker}, which decodes them; a job's
 * by way of its {@link JobRun}, whose {@link JobRun.Events} the controller's job is); nothing
 * here waits for the renderer on the event thread or on a renderer thread. The {@code worker} should run one task at
 * a time (a single thread); frames stay in order even if it does not. A task the {@code worker} refuses never raises
 * on the event thread or a renderer thread: a refused render ends with a message, a refused preview is dropped, a
 * refused final image ends the job as unreadable, a refused prune waits for the next job. After {@link #close}
 * nothing is shown again (Review Focus 1).
 */
public final class GpuPhotoController {
  /**
   * Every key of package.properties this controller reads, its own and those it reads through {@link RenderTexts}, so
   * the plugin's loading test can check each exists (ruling R-T4c), except the texts of the renderer's reasons, which
   * {@link Reason#LABEL_KEYS} lists. Unmodifiable.
   */
  public static final List<String> LABEL_KEYS = labelKeys();
  /**
   * The oldest renderer GPU Photo works with: 0.15.0 (P3-5), the one the plugin pins and installs
   * ({@code renderer-pin.json}); it says {@code driver-too-old} when the driver cannot run its GPU code. (0.13.0, the
   * minimum until then (P3-3), announces how long a stop may take before rendering ({@code stopWithin_s}), says {@code stopping} when it acted on a stop and {@code finishing} when it reached its
   * halt, so the client waits for a slow load or a large stopped write and never kills a finishing job; an older one
   * sends none of these, so its large stopped writes would be killed at the halt deadline (TH-05 or a few seconds more,
   * {@code ClientTimings.stopHaltMs}) and a Stop during its final writes
   * would kill it. 0.11.2, the minimum before it, tones the plugin 0.4.3's physical sky of turbidity 2.8 against
   * the reference that turbidity belongs to; an older one tones it about 0.4 EV off and says the sky turbidity note.
   * 0.8.0 drew the Depth of field and Spherical lenses, so the dialog no longer says those are drawn as Default.
   * 0.3.0 was the first to render {@code lights.ceiling}, the ceiling light as SunFlow's sphere: 0.2.0's schema lets
   * {@code lights} hold no other field, and the exporter always writes {@code lights.ceiling}, so it would refuse
   * every package of this plugin as {@code bad-scene}.)
   */
  public static final String MIN_RENDERER = "0.15.0";
  /** The brightness goes from minus this to this, EV. */
  public static final int MAX_EXPOSURE_EV = 3;
  /** The brightness's steps per EV: thirds. */
  public static final int EXPOSURE_STEPS_PER_EV = 3;

  /** GPU only (BL-232): no device selector, never the CPU; and the denoiser on. */
  private static final String DEVICE = "gpu";
  private static final boolean DENOISE = true;
  /** What the support file says of the renderer and LuxCore versions before (or without) a hello. */
  private static final String NOT_STARTED = "not started";
  /** Two exposures closer than this are the same: the steps are a third of an EV apart. */
  private static final double SAME_EV = 1e-6;

  private final Home home;
  private final String applicationVersion;
  private final String pluginVersion;
  private final Renderer renderer;
  private final ReadinessCheck readinessCheck;
  private final RendererSetup setup;
  private final ExportConfig config;
  private final SceneExport export;
  private final JobFolders jobs;
  private final Executor ui;
  private final Executor worker;
  private final LongSupplier nanoClock;
  private final RenderTexts texts;
  private final GpuPhotoView view;
  /** Runs on a renderer thread: only posts. */
  private final Runnable busyListener = () -> post(this::busyChanged);
  /**
   * The preview's size in the screen's pixels, which images are decoded for (BL-030): written on the event thread by
   * {@link #setDisplaySize}, read on the {@code worker}. Null: whole.
   */
  private volatile Dimension displaySize;

  // Everything below is read and written on the ui executor only.
  private boolean opened;
  private boolean closed;
  /** The renderer's hello; null until it comes, and when it failed. */
  private Hello hello;
  /** Whether the renderer is ready, and what is offered when it is not; Render needs it READY. */
  private RendererReadiness readiness = RendererReadiness.checking();
  /** The job from Render to its end, or null. */
  private Job job;
  /** The other home whose job holds the renderer, or null; always null while this home has a job. */
  private String busyElsewhere;
  /** The image shown, held at about the preview's size (BL-030); null when there is none. */
  private BufferedImage image;
  /**
   * The renderer's PNG of {@link #image} at its full size, what Save… writes ({@link #savedImage}): the preview's
   * {@code preview.png}, or the job's {@code final.png}; null with no image.
   */
  private Path imageFile;
  /** The preview's size changed while an image was shown or a job ran: the image may be read again (BL-030). */
  private boolean rereadWanted;
  /** A read of the shown image for a larger preview is on the worker. */
  private boolean rereading;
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
   * @param setup the renderer's setup ({@link RendererSetup#session()}): its GPU check, its pin and its installs;
   *     over {@code renderer}
   * @param export writes the scene package ({@code SceneExporter::export})
   * @param jobs creates and prunes the job folders
   * @param ui runs a task on the Swing event thread ({@code EventQueue::invokeLater})
   * @param worker runs the export, image decoding and pruning off the event thread. It must accept tasks for as long
   *     as the renderer can still deliver this controller's events, which is after {@link #close} too (a job that
   *     outlives its dialog still ends, and its folders are pruned): for example one single-thread executor for the
   *     whole SH3D session, never shut down. A task it refuses ({@link RejectedExecutionException}) is handled, at
   *     the cost of that task
   * @param nanoClock the elapsed clock ({@code System::nanoTime})
   * @param config the packed configuration: the lens's image shape and the memory model ({@link #sizeProblem}); the
   *     renderer applies the preset's halts, the renderer client the timings
   * @param labels the plugin's package.properties, holding {@link #LABEL_KEYS} and {@link Reason#LABEL_KEYS}
   * @param view what shows the state
   */
  public GpuPhotoController(Home home, String applicationVersion, String pluginVersion, Renderer renderer,
                            RendererSetup setup, SceneExport export, JobFolders jobs, Executor ui, Executor worker,
                            LongSupplier nanoClock, ExportConfig config, ResourceBundle labels, GpuPhotoView view) {
    this.home = Objects.requireNonNull(home, "home");
    this.applicationVersion = Objects.requireNonNull(applicationVersion, "applicationVersion");
    this.pluginVersion = Objects.requireNonNull(pluginVersion, "pluginVersion");
    this.renderer = Objects.requireNonNull(renderer, "renderer");
    this.export = Objects.requireNonNull(export, "export");
    this.config = Objects.requireNonNull(config, "config");
    this.jobs = Objects.requireNonNull(jobs, "jobs");
    this.ui = Objects.requireNonNull(ui, "ui");
    this.worker = Objects.requireNonNull(worker, "worker");
    this.nanoClock = Objects.requireNonNull(nanoClock, "nanoClock");
    this.texts = new RenderTexts(labels);
    this.view = Objects.requireNonNull(view, "view");
    this.readinessCheck = new ReadinessCheck(renderer, setup, ui, worker, this::readinessDecided);
    this.setup = setup;
  }

  // ---- what the dialog calls, on the event thread ----

  /**
   * Shows the first state, with the home's brightness of this session; listens for other homes' jobs and installs,
   * and checks whether the renderer is ready ({@link ReadinessCheck}: the GPU, or the renderer's {@code hello}, on the
   * {@code worker}). Once.
   */
  public void open() {
    if (opened || closed) {
      return;
    }
    opened = true;
    exposureEv = ExposureMemory.get(home);
    renderer.addBusyListener(busyListener);
    busyElsewhere = renderer.busyOwner();
    readinessCheck.start();   // shows CHECKING, or INSTALLING, at once
  }

  /** {@link #render(int, int, String, int, boolean)} with a preset: no time budget. */
  public void render(int width, int height, String preset, boolean ceilingLights) {
    render(width, height, preset, 0, ceilingLights);
  }

  /**
   * Renders the home as it is now: takes the snapshot here, then exports and sends the render on the worker. Does
   * nothing unless Render is enabled and the size can fit on the GPU ({@link #sizeProblem}).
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
    if (!renderEnabled() || sizeProblem(width, height) != null) {
      return;
    }
    long start = nanoClock.getAsLong();
    HomeSnapshot snapshot;
    ExportOptions options;
    try {
      snapshot = HomeSnapshot.take(home);
      options = new ExportOptions(width, height, preset, customMinutes, DEVICE, DENOISE, exposureEv, ceilingLights,
          applicationVersion, pluginVersion, Instant.now(), snapshot.homeName());
    } catch (RuntimeException | OutOfMemoryError failure) {   // never an uncaught error on the event thread (BL-029)
      if (!(failure instanceof IllegalArgumentException)) {
        PluginLog.session().failure("GPU Photo could not take the home to render", failure);
      }
      message = texts.exportFailed(failure);
      error = true;
      show();
      return;
    }
    Job started = new Job(start, snapshot.homeName() != null ? snapshot.homeName() : text(Key.UNSAVED_HOME),
        exposureEv);
    job = started;
    forgetToneFolder();   // the last job's image goes: a re-tone of it that is still out is ignored
    image = null;
    imageFile = null;
    imageIsPanorama = snapshot.home().getCamera().getLens() == Camera.Lens.SPHERICAL;
    progress = -1;
    samples = "";
    message = null;
    error = false;
    show();
    if (!started.run.start(snapshot, options, snapshot.homeName())) {
      end(Key.FAILED, text(Key.NOT_STARTED), true);
    }
  }

  /** The renderer's setup, for the window's Install renderer… button. */
  RendererSetup setup() {
    return setup;
  }

  /**
   * Why a photo of this size cannot be rendered on this GPU, for the line under the size row (AC-09-3): the image the
   * home camera's lens makes of it does not fit even for an empty home ({@link VramFit}). Null when it fits, and while
   * there is no hello or no CUDA GPU (Render is off then anyway).
   */
  public String sizeProblem(int width, int height) {
    if (hello == null || !hello.gpuAvailable()) {
      return null;
    }
    VramFit fit = VramFit.of(config, hello.devices().get(0).vramMB());
    int[] size = PhotoSize.rendered(home.getCamera().getLens(), width, height, config);
    if (fit.fits(size[0], size[1])) {
      return null;
    }
    int[] largest = fit.largestFitting(size[0], size[1]);
    String need = RenderTexts.gigabytes(fit.needMB(size[0], size[1]));
    String total = RenderTexts.gigabytes(hello.devices().get(0).vramMB());
    return largest == null ? text(Key.SIZE_NONE_FITS, need, total)
        : text(Key.SIZE_TOO_LARGE, need, total, String.valueOf(largest[0]), String.valueOf(largest[1]));
  }

  /** Stops the job: before its render is sent, none is sent; afterwards the renderer is asked to stop. */
  public void stop() {
    if (closed || job == null || job.stopRequested || job.finishing || Status.FINISHING.equals(job.phase)) {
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
    readinessCheck.close();
    if (job != null) {
      if (!job.stopRequested) {
        requestStop(job);
      }
      job.run.over();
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

  /**
   * Sets the size, in the screen's pixels, the preview shows images at: previews, final and re-toned images are decoded
   * for it from then on, held at about that size and never whole when it is smaller (BL-030); the image shown is read
   * again from its file when the larger size gives it more pixels ({@link #rereadIfLarger}). Null or empty: whole.
   * The dialog sets it as it attaches and as its preview is resized. On the event thread.
   */
  public void setDisplaySize(Dimension size) {
    Dimension given = size == null ? null : new Dimension(size);
    if (Objects.equals(given, displaySize)) {
      return;
    }
    displaySize = given;
    if (image != null || job != null) {   // an image decoded for the old size may be shown, now or soon
      rereadWanted = true;
      rereadIfLarger();
    }
  }

  /**
   * The image shown, at about the preview's size: the latest preview, or the final image; null when there is none.
   * Save… writes {@link #savedImage}, its full-size file.
   */
  public BufferedImage image() {
    return image;
  }

  /**
   * The renderer's PNG of the image shown, at its full size: what Save… writes (BL-030). A finished job's
   * {@code final.png}, re-toned or not; a stopped job's {@code final.png}, the stopped image the renderer writes after
   * the last preview (spec section 5.1); the job's {@code preview.png} for a preview left by a crash, an error or a
   * timeout. Null when there is no image. The file may be gone by the time it is read (its job folder deleted), which
   * the save then says.
   */
  public Path savedImage() {
    return image != null ? imageFile : null;
  }

  /**
   * Whether {@link #image} is a panorama: it came from a job whose camera's lens was Spherical when Render was
   * clicked, whatever the home's lens is now, and through that job's re-tones (AC-16-2). False with no image. Save…
   * writes the 360-degree tags into such an image's file.
   */
  public boolean imageIsPanorama() {
    return image != null && imageIsPanorama;
  }

  // ---- on the worker: the re-tone's steps (a job's are its JobRun's) ----

  /** After a re-tone that gave no image: is {@code final.npz} still there? Then back to the event thread. */
  private void checkLinearImage(int generation, double asked, Path folder, String why) {
    boolean there = JobRun.linearImageThere(folder);
    post(() -> retoneRefused(generation, asked, why, there));
  }

  /**
   * The preview grew: the image shown, held at the size it was read for, is read again from its file on the worker
   * when the new size gives it more pixels (BL-030). Never while a job or a re-tone runs, whose next image comes at the
   * new size anyway; then once it ends. One read at a time; it reads the latest size.
   */
  private void rereadIfLarger() {
    if (!rereadWanted || closed || rereading || job != null || retoning || image == null || imageFile == null) {
      return;
    }
    rereadWanted = false;
    rereading = true;
    BufferedImage shown = image;
    Path file = imageFile;
    int generation = toneGeneration;
    if (!submit(() -> {
      Dimension size = displaySize;
      BufferedImage larger = JobRun.readLarger(file, size, shown.getWidth(), shown.getHeight());
      post(() -> reread(generation, shown, size, larger));
    })) {
      rereading = false;
    }
  }

  /**
   * The read for a larger preview came: it replaces the image only if that is still the one shown (the same image of
   * the same generation, no job and no re-tone since), so a stale read never replaces a newer image.
   */
  private void reread(int generation, BufferedImage shown, Dimension size, BufferedImage larger) {
    rereading = false;
    if (closed) {
      return;
    }
    if (larger != null && generation == toneGeneration && image == shown && job == null && !retoning) {
      image = larger;
      show();
    }
    if (!Objects.equals(size, displaySize)) {   // the preview changed again meanwhile
      rereadWanted = true;
    }
    rereadIfLarger();
  }

  /** Reads a re-toned {@code final.png}; it is opened, read and closed at once (protocol section 7). */
  private void loadRetoned(int generation, double asked, Toned toned) {
    BufferedImage loaded = JobRun.read(toned.image(), displaySize);
    post(() -> retoneLoaded(generation, asked, toned, loaded));
  }

  /**
   * Hands {@code task} (a re-tone's step) to the worker; false when the worker refuses it (shut down, or full). Called
   * on the event thread, where nothing may be thrown.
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

  /**
   * The renderer's readiness was decided ({@link ReadinessCheck}): the device line, the message and whether Render can
   * be clicked follow it. A ready renderer's notes are the message.
   */
  private void readinessDecided(RendererReadiness decided) {
    if (closed) {
      return;
    }
    readiness = decided;
    hello = decided.hello();   // null until a hello decides, so a new check forgets the old renderer's
    if (decided.state() == RendererReadiness.State.READY) {
      message = hello.notes().isEmpty() ? null
          : text(Key.NOTES, String.join(RenderTexts.NOTE_SEPARATOR, hello.notes()));
      error = false;
    } else {
      message = texts.readinessMessage(decided, Key.NO_GPU, Key.UNAVAILABLE);
      error = decided.error();
    }
    show();
  }

  /**
   * The render went out. A Stop (or close) that came while it was being sent was applied to it by the job's
   * {@link JobRun}; a brightness changed since Render (the package has the value of Render) is applied now.
   */
  private void renderSent(Job sent, RenderHandle handle) {
    sent.handle = handle;
    if (!sent.stopRequested && sent == job) {
      toneRunningJob(sent);
    }
  }

  /** The job ended before its render was sent: Stop during the export, a failed export, the renderer taken. */
  private void endUnsent(Job ended, String statusKey, String why, boolean failed) {
    if (closed || ended != job) {
      return;
    }
    end(statusKey, why, failed);
  }

  private void renderUnavailable(Job ended, Reason why) {
    if (closed || ended != job) {
      return;
    }
    readiness = RendererReadiness.ofFailure(new RendererUnavailableException(why), renderer.command());
    end(null, texts.readinessMessage(readiness, Key.NO_GPU, Key.UNAVAILABLE), true);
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
    if (!Status.STOPPING.equals(running.phase) && !Status.FINISHING.equals(running.phase)) {
      running.phase = Status.RENDERING;   // a preview decoded late does not undo a later status
    }
    progress = Math.max(0, Math.min(100, frame.progress()));
    samples = samplesText(frame.samples(), frame.target());
    if (decoded != null) {
      image = decoded;
      imageFile = frame.image();
      running.previewEv = frame.exposureEv() != null ? frame.exposureEv() : running.exportEv;
    }
    show();
  }

  /**
   * The job ended otherwise than by a {@code done} that ran to its halt (that one is {@link #jobFinishing}, then
   * {@link #finalLoaded}); its {@link JobRun} prunes the job folders afterwards.
   */
  private void jobFinished(Job ended, JobOutcome outcome) {
    if (closed || ended != job) {
      return;
    }
    switch (outcome.kind()) {
      case DONE:   // stopped
        Done done = outcome.done();
        if (image != null) {   // the last preview stays (ruling R-T4a); the stopped job's final.npz can re-tone it
          if (done.png() != null) {
            imageFile = done.png();   // Save writes the stopped image the renderer wrote after it (spec 5.1)
          }
          keepToneFolder(ended.run.folder(), ended.previewEv);
        }
        end(Key.STOPPED, doneText(done), false);
        retoneIfNeeded();   // the preview has an older value than the slider's
        break;
      case STOP_TIMEOUT:
        holdShownFolder(ended);
        end(Key.STOPPED, texts.stopTimeout(), false);
        break;
      case FINISH_TIMEOUT:
        holdShownFolder(ended);
        end(Key.STOPPED, texts.finishTimeout(), false);
        break;
      case ERROR:
        holdShownFolder(ended);
        noUsableGpu(outcome.error());
        end(Key.FAILED, texts.rendererError(outcome.error()), true);
        break;
      default: // CRASHED
        holdShownFolder(ended);
        end(Key.FAILED, texts.crashed(), true);
        break;
    }
  }

  /** A {@code done} that ran to its halt came: its {@code final.png} is being read on the worker; Stop is off. */
  private void jobFinishing(Job ended) {
    if (closed || ended != job) {
      return;
    }
    ended.finishing = true;
    show();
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
      imageFile = done.png();
      keepToneFolder(ended.run.folder(), done.exposureEv() != null ? done.exposureEv() : ended.exportEv);
      end(Key.DONE, doneText(done), false);
      retoneIfNeeded();   // the slider moved while the job finished: final.png has an older value (Review Focus 2)
    } else if (linearThere && ended.run.folder() != null) {
      // no value is "the same": the re-tone goes whatever the slider says
      keepToneFolder(ended.run.folder(), Double.NaN);
      end(Key.DONE, text(Key.FINAL_UNREADABLE, done.png().toString()), true);
      jobMessage = doneText(done);   // what a re-tone that rebuilds the image puts back
      jobError = false;
      messageAwaitsRetone = true;
      retoneIfNeeded();
    } else {
      holdShownFolder(ended);   // the last preview, if any, stays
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
      showRetoneProblem(text(Key.RETONE_RENDERER_STOPPED, failure != null ? texts.reason(failure) : "no answer"));
      if (!same(asked, exposureEv)) {
        retoneIfNeeded();
      }
      rereadIfLarger();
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
    rereadIfLarger();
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
      rereadIfLarger();
      return;
    }
    image = loaded;
    imageFile = toned.image();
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
    rereadIfLarger();   // the preview grew while the re-tone was out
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
    ended.run.over();   // no preview is decoded, and nothing of this job comes here, any more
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
    rereadIfLarger();   // the preview grew while the job ran
  }

  /** Before the render is sent, none is sent; afterwards the job is asked to stop, now or when its handle comes. */
  private void requestStop(Job running) {
    running.stopRequested = true;
    running.run.requestStop();
  }

  /** Sends the brightness to the running job, if it has not got it and can still take it. */
  private void toneRunningJob(Job running) {
    if (running.handle != null && !running.finishing && !same(exposureEv, running.sentEv)) {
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

  /**
   * A preview left by a crash, an error, a timeout or an unreadable final image stays shown and Save… reads its
   * {@code preview.png}: its folder is held from the prune, as a finished job's is, until the next Render or close.
   */
  private void holdShownFolder(Job ended) {
    if (image != null && ended.run.folder() != null) {
      JobFolders.hold(this, ended.run.folder());
    }
  }

  /**
   * The image shown is no longer one that can be re-toned, nor its folder held; a re-tone still out is ignored when it
   * comes.
   */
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

  /** A render's {@code no-device} or {@code driver-too-old} leaves no usable GPU: Render is off from then on. */
  private void noUsableGpu(RendererError error) {
    RendererReadiness decided = RendererReadiness.ofRendererError(error);
    if (decided != null) {
      readiness = decided;
    }
  }

  private boolean renderEnabled() {
    return !closed && readiness.state() == RendererReadiness.State.READY && job == null && busyElsewhere == null;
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
    String renderLabel = text(Key.RENDER);
    boolean stopEnabled = job != null && !job.stopRequested && !job.finishing && !Status.FINISHING.equals(job.phase)
        && !Status.STOPPING.equals(job.phase);
    // Not while a re-tone is out: the renderer replaces final.png, which a save would hold open (protocol section 7).
    boolean saveEnabled = job == null && image != null && !retoning;
    view.show(new ViewState(deviceLine(), gpu, renderLabel, statusLine(), progress,
        job != null ? elapsed(job) : endElapsed, samples, image, message, error, renderEnabled(), stopEnabled,
        saveEnabled, job == null ? busyElsewhere : null, exposureEv, exposureEnabled(), readiness.offer()));
  }

  private String deviceLine() {
    return texts.deviceLine(readiness);
  }

  private String statusLine() {
    if (job == null) {
      return busyElsewhere != null ? text(Key.BUSY_ELSEWHERE, busyElsewhere) : endStatus;
    }
    // a job that reached its halt is finishing, whatever Stop asked meanwhile: the renderer ignores it
    if (Status.FINISHING.equals(job.phase)) {
      return text(Key.FINISHING);
    }
    if (job.stopRequested || Status.STOPPING.equals(job.phase)) {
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
    return notes.isEmpty() ? null : text(Key.NOTES, String.join(RenderTexts.NOTE_SEPARATOR, notes));
  }

  /** What a job that ended with a {@code done} says: the textures it shrank and its notes, or null. */
  private String doneText(Done done) {
    String shrunk = texts.texturesReduced(done.texturesReduced());
    String notes = notesText(done.notes());
    if (shrunk == null) {
      return notes;
    }
    return notes == null ? shrunk : shrunk + "\n" + notes;
  }

  private String text(String key, Object... arguments) {
    return texts.text(key, arguments);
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

  /** {@link Key#ALL} and {@link RenderTexts#LABEL_KEYS}, once each, unmodifiable. */
  private static List<String> labelKeys() {
    Set<String> keys = new LinkedHashSet<String>(Key.ALL);
    keys.addAll(RenderTexts.LABEL_KEYS);
    return Collections.unmodifiableList(new ArrayList<String>(keys));
  }

  /**
   * The keys of package.properties this controller reads itself (the renderer's texts are {@link RenderTexts}');
   * {@link #ALL} fills as they are initialised.
   */
  private static final class Key {
    private static final String PREFIX = "GPU_PHOTO.";
    static final List<String> ALL = new ArrayList<String>();

    static final String RENDER = add("render");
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
    static final String FINISHING = add("finishing");
    static final String DONE = add("done");
    static final String STOPPED = add("stopped");
    static final String FAILED = add("failed");
    static final String BUSY_ELSEWHERE = add("busyElsewhere");
    static final String FINAL_UNREADABLE = add("finalUnreadable");
    static final String NOT_STARTED = add("notStarted");
    static final String RETONE_FAILED = add("retoneFailed");
    static final String RETONE_RENDERER_STOPPED = add("retoneRendererStopped");
    static final String SIZE_TOO_LARGE = add("sizeTooLarge");
    static final String SIZE_NONE_FITS = add("sizeNoneFits");

    private Key() {
    }

    private static String add(String name) {
      String key = PREFIX + name;
      ALL.add(key);
      return key;
    }
  }

  /**
   * One job, from Render to its end: the dialog's state of it, and what its {@link JobRun} reports, on the event
   * thread.
   */
  private final class Job implements JobRun.Events {
    final long startNanos;
    /** The home's name, or the unsaved-home label (ruling R-T4b): shown to the other homes. */
    final String owner;
    /** The brightness its package carries, EV. */
    final double exportEv;
    /** The job's steps off the event thread: its folder, export, render, previews, final image and prune. */
    final JobRun run;
    // On the event thread only:
    /** Stop or close asked the job to stop. */
    boolean stopRequested;
    /** Null until the render went out and its handle reached the event thread. */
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
      this.run = new JobRun(export, jobs, ui, worker,
          (request, listener) -> renderer.render(request, owner, listener), () -> displaySize, this);
    }

    @Override
    public void exportFailed(Throwable failure) {
      endUnsent(this, Key.FAILED, texts.exportFailed(failure), true);
    }

    @Override
    public void notSent(boolean busy) {
      // busy: the status line names the other home; else Stop came during the export
      endUnsent(this, busy ? null : Key.STOPPED, null, false);
    }

    @Override
    public void unavailable(Reason why) {
      renderUnavailable(this, why);
    }

    @Override
    public void sendFailed(Throwable failure) {
      endUnsent(this, Key.FAILED, texts.renderFailed(failure), true);
    }

    @Override
    public void sent(RenderHandle sent) {
      renderSent(this, sent);
    }

    @Override
    public void status(Status status) {
      statusArrived(this, status);
    }

    @Override
    public void preview(Frame frame, BufferedImage decoded) {
      frameDecoded(this, frame, decoded);
    }

    @Override
    public void finished(JobOutcome outcome) {
      jobFinished(this, outcome);
    }

    @Override
    public void finishing(Done done) {
      jobFinishing(this);
    }

    @Override
    public void finalRead(Done done, BufferedImage image, boolean linearThere) {
      finalLoaded(this, done, image, linearThere);
    }
  }
}
