// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.Home;
import java.awt.Dimension;
import java.awt.image.BufferedImage;
import java.io.IOException;
import java.nio.file.Path;
import java.text.MessageFormat;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Objects;
import java.util.ResourceBundle;
import java.util.Set;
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
import sh3dgpu.sidecar.RendererBusyException;
import sh3dgpu.sidecar.RendererHold;
import sh3dgpu.sidecar.RendererMessages.Done;
import sh3dgpu.sidecar.RendererMessages.Frame;
import sh3dgpu.sidecar.RendererMessages.Hello;
import sh3dgpu.sidecar.RendererMessages.RendererError;
import sh3dgpu.sidecar.RendererMessages.Status;
import sh3dgpu.sidecar.RendererUnavailableException;

/**
 * Renders a home's saved points of view one after another, each into an image file of one folder (design P3-2
 * sections 5.3 to 5.5), and tells a {@link PointsOfViewView} what to show; it knows nothing of Swing.
 *
 * <p><b>Render…</b> ({@link #render}), on the Swing event thread: the ticked views still in the home are matched to
 * their place in {@code home.getStoredCameras()} (a view deleted since it was ticked is left out; none left, nothing
 * happens); one copy of the home is taken ({@link HomeSnapshot#take}, as GPU Photo takes it), so edits made while the
 * batch runs do not reach it; the file names are built ({@link ViewFiles}, from the copy's home name); and the
 * renderer is held for the whole batch ({@link Renderer#hold}, owner {@link #owner}), so no other job takes the slot
 * between two views. A busy renderer refuses the batch, which then writes nothing: the status line names the holder.
 *
 * <p><b>Each view</b>, in the list's order: one task on the {@code worker} sets the copy's camera to the copy's own
 * stored camera of that view ({@code Home.setCamera}, as SH3D's batch does, {@code swing/PhotosPanel.java:643}), so its
 * position, date and time and lens follow the view, and starts one job ({@link JobRun}) through the hold; the job's
 * export is queued on the {@code worker} behind that task (ruling R2). Every view's package carries the size asked
 * for, the quality, Ceiling lights and brightness of {@link BatchSettings}; the exporter gives a Fisheye or Spherical
 * view its lens's shape itself (ruling R1). The previews, the progress and the phase show as in GPU Photo, under
 * "View N of M: name", held at the preview's size ({@link #setDisplaySize}, BL-030). A job that ran to its halt has
 * its {@code final.png} written on the {@code worker} by the {@link ImageWriter}, the renderer's file at its full size
 * (a Spherical view's as a panorama, by the view's lens when Render… was clicked, which is the copy's), then the next
 * view starts.
 *
 * <p><b>The ends</b> (section 5.4). A view that fails (its export, a renderer {@code error}, a crash, an unreadable
 * {@code final.png}) is skipped and named with its reason at the end; a crashed renderer is started again by the next
 * view's job. A renderer that cannot be started ends the batch, naming the views not rendered; so does running out of
 * memory while exporting. A save that fails ends the batch, naming the view and why. Stop (and {@link #close}) stops
 * the running job: its image is not saved and nothing more is rendered or saved; a view whose job has not begun is
 * not exported, and an image whose write has not begun is not written (ruling R9; a write under way finishes and
 * counts); a stop the renderer did not honour in time ends the batch too. The hold is released at every end, once,
 * when no job of the batch can still be sent (a released hold must never render, ruling R6): after the running job's
 * end, or after the last image's write. A window whose {@link PointsOfViewView#show} throws is logged and cannot stop
 * a batch's steps, so it cannot keep the renderer held.
 *
 * <p>Threads: {@link #open}, {@link #render}, {@link #stop}, {@link #tick} and {@link #close} are called on the
 * {@code ui} executor's thread, the Swing event thread in SH3D, where all the controller's state lives and every
 * {@link PointsOfViewView#show} happens; the open home is read only there. The copy of the home belongs to the batch:
 * after {@link #render} took it, only the {@code worker} reads and changes it. Renderer callbacks come on a renderer
 * thread and only post (a job's by way of its {@link JobRun}). The {@code worker} should run one task at a time (a
 * single thread, the one GPU Photo uses). After {@link #close} nothing is shown again.
 */
public final class PointsOfViewController {
  /**
   * Every key of package.properties this controller reads, its own, GPU Photo's it shares and those it reads through
   * {@link RenderTexts}, except the texts of the renderer's reasons, which {@link Reason#LABEL_KEYS} lists.
   * Unmodifiable.
   */
  public static final List<String> LABEL_KEYS = labelKeys();

  /** As GPU Photo: GPU only (BL-232), and the final image is denoised. */
  private static final String DEVICE = "gpu";
  private static final boolean DENOISE = true;
  /** Between the names of the views not rendered. */
  private static final String NAME_SEPARATOR = ", ";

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
  private final ResourceBundle labels;
  private final RenderTexts texts;
  private final ImageWriter writer;
  private final PointsOfViewView view;
  /** Runs on a renderer thread: only posts. */
  private final Runnable busyListener = () -> post(this::busyChanged);
  /** The preview's size in the screen's pixels: written on the event thread, read on the {@code worker}. */
  private volatile Dimension displaySize;

  // Everything below is read and written on the ui executor only.
  private boolean opened;
  private boolean closed;
  /** The renderer's hello; null until it comes, and when it failed. */
  private Hello hello;
  /** Whether the renderer is ready, and what is offered when it is not; Render… needs it READY, as GPU Photo's. */
  private RendererReadiness readiness = RendererReadiness.checking();
  /** The batch from Render… to its end, or null. */
  private Batch batch;
  /** The other job or batch that holds the renderer, or null; always null while a batch runs here. */
  private String busyElsewhere;
  /** The image shown, held at about the preview's size (BL-030); null when there is none. */
  private BufferedImage image;
  /** The renderer's PNG of {@link #image} at its full size: a job's {@code preview.png} or {@code final.png}. */
  private Path imageFile;
  /** The preview's size changed while an image was shown or a batch ran: the image may be read again (BL-030). */
  private boolean rereadWanted;
  /** A read of the shown image for a larger preview is on the worker. */
  private boolean rereading;
  private int progress;
  private String samples = "";
  /** How the last batch ended, and its length. */
  private String endStatus = "";
  private String endElapsed = "";
  private String message;
  private boolean error;
  /** The last batch's folder, for Open folder; null before the first. */
  private Path folder;
  /** A failure of the window's show was logged: the next ones are not. */
  private boolean showFailureLogged;

  /**
   * @param home the open home; read only on the event thread
   * @param applicationVersion SH3D's version, for the packages' {@code source}
   * @param pluginVersion Sunroom's version, for the packages' {@code source}
   * @param renderer the renderer shared by every home
   * @param setup the renderer's setup ({@link RendererSetup#session()}): its GPU check, its pin and its installs;
   *     over {@code renderer}
   * @param export writes a scene package ({@code SceneExporter::export})
   * @param jobs creates and prunes the job folders
   * @param ui runs a task on the Swing event thread ({@code EventQueue::invokeLater})
   * @param worker runs the copy's camera change, the exports, image decoding and writing, and pruning, off the event
   *     thread; one task at a time. It must accept tasks for as long as the renderer can still deliver this batch's
   *     events, which is after {@link #close} too, as GPU Photo's ({@link GpuPhotoController})
   * @param nanoClock the elapsed clock ({@code System::nanoTime})
   * @param config the packed configuration: each view's image shape and the memory model ({@link #sizeProblem}); the
   *     exporter gives a view its lens's shape itself (ruling R1)
   * @param labels the plugin's package.properties, holding {@link #LABEL_KEYS} and {@link Reason#LABEL_KEYS}
   * @param writer saves each view's image from its {@code final.png} ({@code ImageSaver::saveFile} with the
   *     configuration bound)
   * @param view what shows the state
   */
  public PointsOfViewController(Home home, String applicationVersion, String pluginVersion, Renderer renderer,
                                RendererSetup setup, SceneExport export, JobFolders jobs, Executor ui, Executor worker,
                                LongSupplier nanoClock, ExportConfig config, ResourceBundle labels,
                                ImageWriter writer, PointsOfViewView view) {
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
    this.labels = Objects.requireNonNull(labels, "labels");
    this.texts = new RenderTexts(labels);
    this.writer = Objects.requireNonNull(writer, "writer");
    this.view = Objects.requireNonNull(view, "view");
    this.readinessCheck = new ReadinessCheck(renderer, setup, ui, worker, this::readinessDecided);
    this.setup = setup;
  }

  /**
   * A view's name as it is shown and its file named: its own, or, when it has none (SH3D's window never makes such a
   * view, a file or another plug-in can), {@code POINTS_OF_VIEW.unnamedView} with its place.
   *
   * @param place the view's place in the home's saved views, from 0
   */
  static String viewName(Camera view, int place, ResourceBundle labels) {
    String name = view.getName();
    return name != null && !name.trim().isEmpty()
        ? name
        : MessageFormat.format(labels.getString(Key.UNNAMED_VIEW), String.valueOf(place + 1));
  }

  /**
   * Who renders while a batch holds the renderer, as the other homes' GPU Photo names it ("Rendering Villa, points of
   * view…"): {@code POINTS_OF_VIEW.owner} with the home's name, or GPU Photo's name of a home never saved.
   *
   * @param homeName the home's name without folder or extension ({@link HomeSnapshot#displayName}), or null
   */
  public static String owner(ResourceBundle labels, String homeName) {
    String name = homeName != null ? homeName : labels.getString(Key.UNSAVED_HOME);
    return MessageFormat.format(labels.getString(Key.OWNER), name);
  }

  // ---- what the window calls, on the event thread ----

  /**
   * Shows the first state; listens for other jobs taking the renderer and for installs, and checks whether the
   * renderer is ready, as GPU Photo does ({@link ReadinessCheck}). Once.
   */
  public void open() {
    if (opened || closed) {
      return;
    }
    opened = true;
    renderer.addBusyListener(busyListener);
    busyElsewhere = renderer.busyOwner();
    readinessCheck.start();   // shows CHECKING, or INSTALLING, at once
  }

  /**
   * Renders the ticked views still in the home into {@code target}, one image file each; the copy of the home is
   * taken here. Does nothing unless Render… is enabled and the size can fit on the GPU ({@link #sizeProblem}); with no ticked view left in the home, says so and renders
   * nothing. Never throws for the home or the renderer: a copy that cannot be taken (out of memory included) or a
   * busy renderer is a message.
   *
   * @param target the folder the images go into, which the window chose; the batch asks nothing more (the window
   *     asked whether to replace the files there)
   */
  public void render(BatchSettings settings, Path target) {
    Objects.requireNonNull(settings, "settings");
    Objects.requireNonNull(target, "target");
    if (!renderEnabled() || sizeProblem(settings.width(), settings.height(), settings.views()) != null) {
      return;
    }
    long start = nanoClock.getAsLong();
    List<Integer> places = new ArrayList<Integer>();
    List<String> names = new ArrayList<String>();
    List<Camera.Lens> lenses = new ArrayList<Camera.Lens>();
    List<Camera> stored = home.getStoredCameras();
    for (Camera ticked : settings.views()) {
      int place = indexOf(stored, ticked);
      if (place >= 0) {   // a view deleted from the home since it was ticked is left out
        places.add(place);
        names.add(viewName(ticked, place, labels));
        lenses.add(ticked.getLens());
      }
    }
    if (places.isEmpty()) {
      message = text(Key.NO_VIEWS);
      error = true;
      show();
      return;
    }
    HomeSnapshot snapshot;
    ExportOptions options;
    try {
      snapshot = HomeSnapshot.take(home);
      String preset = settings.preset();
      options = new ExportOptions(settings.width(), settings.height(), preset,
          ExportOptions.CUSTOM.equals(preset) ? settings.customMinutes() : 0, DEVICE, DENOISE, settings.exposureEv(),
          settings.ceilingLights(), applicationVersion, pluginVersion, Instant.now(), snapshot.homeName());
    } catch (RuntimeException | OutOfMemoryError failure) {   // never an uncaught error on the event thread (BL-029)
      if (!(failure instanceof IllegalArgumentException)) {
        PluginLog.session().failure("GPU photos at points of view could not take the home to render", failure);
      }
      message = texts.exportFailed(failure);
      error = true;
      show();
      return;
    }
    List<Path> files = new ArrayList<Path>();
    for (String name : ViewFiles.names(snapshot.homeName(), names, settings.format())) {
      try {
        files.add(target.resolve(name));
      } catch (RuntimeException invalid) {   // InvalidPathException: a name this file system refuses, before the hold
        message = text(Key.SAVE_TO_FAILED, target.toString(), PluginLog.describe(invalid));
        error = true;
        show();
        return;
      }
    }
    RendererHold hold;
    try {
      hold = renderer.hold(owner(labels, snapshot.homeName()));
    } catch (RendererBusyException busy) {   // taken as Render… was pressed: nothing is written
      busyElsewhere = busy.owner();
      show();
      return;
    } catch (RuntimeException failure) {
      PluginLog.session().failure("GPU photos at points of view could not hold the renderer", failure);
      message = texts.renderFailed(failure);
      error = true;
      show();
      return;
    }
    Batch started = new Batch(start, hold, snapshot, options, target, places, names, lenses, files);
    batch = started;
    folder = target;
    image = null;
    imageFile = null;
    message = null;
    error = false;
    startView(started);
  }

  /** The renderer's setup, for the window's Install renderer… button. */
  RendererSetup setup() {
    return setup;
  }

  /**
   * Why the ticked views cannot be rendered at this size on this GPU, for the line under the size row (AC-09-3), as
   * GPU Photo's ({@link GpuPhotoController#sizeProblem}): it names the first ticked view, still in the home, whose
   * lens makes an image that does not fit, and the largest size of that image's shape that does. Null when every view
   * fits, and while there is no hello or no CUDA GPU.
   */
  public String sizeProblem(int width, int height, List<Camera> ticked) {
    if (hello == null || !hello.gpuAvailable()) {
      return null;
    }
    VramFit fit = VramFit.of(config, hello.devices().get(0).vramMB());
    List<Camera> stored = home.getStoredCameras();
    for (Camera camera : ticked) {
      int place = indexOf(stored, camera);
      if (place < 0) {
        continue;
      }
      int[] size = PhotoSize.rendered(camera.getLens(), width, height, config);
      if (!fit.fits(size[0], size[1])) {
        int[] largest = fit.largestFitting(size[0], size[1]);
        String name = viewName(camera, place, labels);
        String need = RenderTexts.gigabytes(fit.needMB(size[0], size[1]));
        String total = RenderTexts.gigabytes(hello.devices().get(0).vramMB());
        return largest == null ? text(Key.VIEW_NONE_FITS, name, need, total)
            : text(Key.VIEW_TOO_LARGE, name, need, total, String.valueOf(largest[0]), String.valueOf(largest[1]));
      }
    }
    return null;
  }

  /**
   * Sets the size, in the screen's pixels, the window's preview shows images at: previews and final images are decoded
   * for it from then on (BL-030), as GPU Photo's ({@link GpuPhotoController#setDisplaySize}), and the image shown is
   * read again when a larger size gives it more pixels; each view's file is still written at its full size, from the
   * renderer's {@code final.png}. Null or empty: whole. On the event thread.
   */
  public void setDisplaySize(Dimension size) {
    Dimension given = size == null ? null : new Dimension(size);
    if (Objects.equals(given, displaySize)) {
      return;
    }
    displaySize = given;
    if (image != null || batch != null) {   // an image decoded for the old size may be shown, now or soon
      rereadWanted = true;
      rereadIfLarger();
    }
  }

  /**
   * The preview grew: the image shown, held at the size it was read for, is read again from its file on the worker
   * when the new size gives it more pixels (BL-030). Never while a batch runs, whose next image comes at the new size;
   * then at its end. One read at a time; it reads the latest size.
   */
  private void rereadIfLarger() {
    if (!rereadWanted || closed || rereading || batch != null || image == null || imageFile == null) {
      return;
    }
    rereadWanted = false;
    rereading = true;
    BufferedImage shown = image;
    Path file = imageFile;
    if (!submit(() -> {
      Dimension size = displaySize;
      BufferedImage larger = JobRun.readLarger(file, size, shown.getWidth(), shown.getHeight());
      post(() -> reread(shown, size, larger));
    })) {
      rereading = false;
    }
  }

  /** The read for a larger preview came: it replaces the image only if that is still shown, no batch running. */
  private void reread(BufferedImage shown, Dimension size, BufferedImage larger) {
    rereading = false;
    if (closed) {
      return;
    }
    if (larger != null && image == shown && batch == null) {
      image = larger;
      show();
    }
    if (!Objects.equals(size, displaySize)) {   // the preview changed again meanwhile
      rereadWanted = true;
    }
    rereadIfLarger();
  }

  /** Stops the batch: the running view's job is stopped and its image not saved; nothing more is rendered. */
  public void stop() {
    if (closed || batch == null || batch.stopRequested) {
      return;
    }
    requestStop(batch);
    show();
  }

  /** Called each second by the window: refreshes the elapsed time while a batch runs. */
  public void tick() {
    if (!closed && batch != null) {
      show();
    }
  }

  /**
   * The window or the home is closing: a running batch is stopped as by {@link #stop} (its hold is released when its
   * running job ends), other jobs are no longer followed, and nothing is shown again. Idempotent.
   */
  public void close() {
    if (closed) {
      return;
    }
    closed = true;
    renderer.removeBusyListener(busyListener);
    readinessCheck.close();
    if (batch != null && !batch.stopRequested) {
      requestStop(batch);
    }
  }

  // ---- on the event thread: the renderer's hello and the slot ----

  /** The renderer's readiness was decided, as in GPU Photo: the device line, the message and Render… follow it. */
  private void readinessDecided(RendererReadiness decided) {
    if (closed) {
      return;
    }
    readiness = decided;
    hello = decided.hello();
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

  private void busyChanged() {
    if (closed) {
      return;
    }
    String owner = batch == null ? renderer.busyOwner() : null;
    if (!Objects.equals(owner, busyElsewhere)) {
      busyElsewhere = owner;
      show();
    }
  }

  // ---- the views, on the event thread ----

  /**
   * Starts the batch's current view: one worker task sets the copy's camera to the view and starts its job, whose
   * export the worker runs next (ruling R2). The task is handed on before anything is shown, as the image's write is:
   * once a job can be sent, its end releases the hold, whatever a view does.
   */
  private void startView(Batch running) {
    ViewJob job = new ViewJob(running, running.index);
    running.job = job;
    progress = -1;
    samples = "";
    int place = running.places.get(running.index);
    Runnable setCameraAndStart = () -> {
      if (running.stopRequested) {   // Stop or close came before this view began: it is not exported (M3)
        post(() -> stoppedBeforeTheJob(job));
        return;
      }
      boolean started;
      try {
        Home copy = running.snapshot.home();
        copy.setCamera(copy.getStoredCameras().get(place));
        started = job.run.start(running.snapshot, running.options, running.snapshot.homeName());
      } catch (Throwable failure) {   // out of memory included: it must reach the user, on the event thread
        PluginLog.session().failure("GPU photos at points of view could not set the view", failure);
        post(() -> job.exportFailed(failure));
        return;
      }
      if (!started) {
        post(() -> notStarted(job));
      }
    };
    if (!submit(setCameraAndStart)) {
      notStarted(job);
      return;
    }
    show();
  }

  /** Stop or close came before the view's job began: none was started, so the batch ends here. */
  private void stoppedBeforeTheJob(ViewJob job) {
    if (job.isCurrent()) {
      endBatch(Key.STOPPED, null, false);
    }
  }

  /** The worker refused the view's job: the batch ends, the views left named as not rendered. */
  private void notStarted(ViewJob job) {
    if (job.isCurrent()) {
      endBatch(Key.FAILED, notRendered(text(Key.NOT_STARTED)), true);
    }
  }

  /** The current view failed: named with its reason at the end, and the next view goes. */
  private void viewFailed(ViewJob job, String why) {
    batch.failures.add(text(Key.VIEW_FAILED, batch.names.get(job.index), why));
    nextView();
  }

  /** The current view is over: the next one starts, unless the batch was stopped or it was the last. */
  private void nextView() {
    Batch running = batch;
    running.job.run.over();
    running.job = null;
    if (running.stopRequested) {
      endBatch(Key.STOPPED, null, false);
    } else if (running.index + 1 < running.names.size()) {
      running.index++;
      startView(running);
    } else {
      endBatch(Key.DONE, null, false);
    }
  }

  /**
   * The job ran to its halt and {@code final.png} was read (at the preview's size, {@code loaded}, shown meanwhile):
   * the file {@code png} is written on the worker at its full size, then the next view.
   */
  private void writeImage(ViewJob job, Path png, BufferedImage loaded) {
    Batch running = batch;
    Path file = running.files.get(job.index);
    boolean panorama = running.lenses.get(job.index) == Camera.Lens.SPHERICAL;
    image = loaded;   // shown until the next view's first preview
    imageFile = png;
    job.saving = true;
    boolean submitted = submit(() -> {
      if (running.stopRequested) {   // Stop or close came before the write began: it is skipped (ruling R9)
        post(() -> writeSkipped(job));
        return;
      }
      Throwable failure = null;
      try {
        writer.write(png, file, panorama);
      } catch (Throwable unwritten) {   // a full disk, a folder gone, out of memory: the batch ends
        failure = unwritten;
        if (unwritten instanceof IOException && !ImageSaver.outOfMemory(unwritten)) {   // the user is told: one line
          PluginLog.session().line("GPU photos at points of view could not save " + file + ": "
              + PluginLog.describe(unwritten));
        } else {
          PluginLog.session().failure("GPU photos at points of view could not save " + file, unwritten);
        }
      }
      Throwable written = failure;
      post(() -> imageWritten(job, file, written));
    });
    if (!submitted) {
      imageWritten(job, file, new RejectedExecutionException("the worker refused the write"));
      return;
    }
    show();
  }

  /** Stop or close came before the image's write began: it is not written, nor counted, and the batch ends. */
  private void writeSkipped(ViewJob job) {
    if (job.isCurrent()) {
      endBatch(Key.STOPPED, null, false);
    }
  }

  /** The image was written ({@code failure} null), or not: then the batch ends, as the next save would fail too. */
  private void imageWritten(ViewJob job, Path file, Throwable failure) {
    if (!job.isCurrent()) {
      return;
    }
    if (failure != null) {
      endBatch(Key.FAILED, text(Key.SAVE_FAILED, batch.names.get(job.index), file.toString(),
          texts.saveFailure(failure)), true);
      return;
    }
    batch.saved++;
    if (job.texturesReduced) {
      batch.savedShrunk++;
    }
    nextView();
  }

  /**
   * The batch ends: the running view's job is over, the hold released (the one place it is), and, unless the window
   * closed, the end shown: how many images were saved and where, each failed view with its reason, and
   * {@code endLine}, what ended it early, when something did.
   */
  private void endBatch(String statusKey, String endLine, boolean failed) {
    Batch ended = batch;
    batch = null;
    if (ended.job != null) {
      ended.job.run.over();
      ended.job = null;
    }
    ended.hold.release();
    if (closed) {
      return;
    }
    endElapsed = elapsed(ended);
    endStatus = text(statusKey, endElapsed);
    if (progress < 0) {
      progress = 0;
    }
    List<String> lines = new ArrayList<String>();
    lines.add(text(statusKey.equals(Key.STOPPED) ? Key.STOPPED_SUMMARY : Key.SAVED, String.valueOf(ended.saved),
        String.valueOf(ended.names.size()), ended.folder.toString()));
    lines.addAll(ended.failures);
    if (ended.savedShrunk > 0) {
      lines.add(text(Key.TEXTURES_REDUCED, String.valueOf(ended.savedShrunk)));
    }
    if (endLine != null) {
      lines.add(endLine);
    }
    message = String.join("\n", lines);
    error = failed || !ended.failures.isEmpty();
    busyElsewhere = renderer.busyOwner();   // never this batch's any more: someone else's, free, or freed soon
    show();
    rereadIfLarger();   // the preview grew while the batch ran
  }

  /** The views from the current one on, named as not rendered, and why. */
  private String notRendered(String why) {
    List<String> left = batch.names.subList(batch.index, batch.names.size());
    return text(Key.NOT_RENDERED, String.join(NAME_SEPARATOR, left), why);
  }

  /**
   * Stop or close: the running view's job is stopped (before its render is sent, none is); a job finishing, or an
   * image being written, ends the batch when it is done.
   */
  private void requestStop(Batch running) {
    running.stopRequested = true;
    ViewJob job = running.job;
    if (job != null && !job.finishing) {
      job.run.requestStop();
    }
  }

  // ---- the running view's job, on the event thread ----

  private void statusArrived(ViewJob job, Status status) {
    if (closed || !job.isCurrent() || job.finishing) {
      return;
    }
    job.phase = status.phase();
    show();
  }

  private void frameDecoded(ViewJob job, Frame frame, BufferedImage decoded) {
    if (closed || !job.isCurrent() || job.finishing || frame.seq() <= job.lastSeq) {
      return; // an older frame decoded late, or one that came after the end
    }
    job.lastSeq = frame.seq();
    job.target = frame.target();
    if (!Status.STOPPING.equals(job.phase) && !Status.FINISHING.equals(job.phase)) {
      job.phase = Status.RENDERING;   // a preview decoded late does not undo a later status
    }
    progress = Math.max(0, Math.min(100, frame.progress()));
    samples = samplesText(frame.samples(), frame.target());
    if (decoded != null) {
      image = decoded;
      imageFile = frame.image();
    }
    show();
  }

  /** Every end of a job but a {@code done} that ran to its halt. */
  private void jobFinished(ViewJob job, JobOutcome outcome) {
    if (!job.isCurrent()) {
      return;
    }
    switch (outcome.kind()) {
      case DONE:   // stopped: its image is not saved (section 5.4)
        endBatch(Key.STOPPED, null, false);
        break;
      case STOP_TIMEOUT:
        endBatch(Key.STOPPED, texts.stopTimeout(), false);
        break;
      case FINISH_TIMEOUT:
        endBatch(Key.STOPPED, texts.finishTimeout(), false);
        break;
      case ERROR:
        rendererError(job, outcome.error());
        break;
      default: // CRASHED: the next view's job starts the renderer again
        viewFailed(job, texts.crashed());
        break;
    }
  }

  private void jobFinishing(ViewJob job, Done done) {
    if (closed || !job.isCurrent()) {
      return;
    }
    job.finishing = true;
    job.texturesReduced = done.texturesReduced() != null;
    progress = 100;
    samples = samplesText(done.samples(), job.target);
    show();
  }

  /**
   * The job ran to its halt: its image is written, unless Stop or close came meanwhile (nothing more is saved) or
   * {@code final.png} could not be read (the view failed).
   */
  private void finalRead(ViewJob job, Done done, BufferedImage loaded) {
    if (!job.isCurrent()) {
      return;
    }
    if (batch.stopRequested) {
      endBatch(Key.STOPPED, null, false);
    } else if (loaded == null) {
      viewFailed(job, text(Key.FINAL_UNREADABLE, done.png().toString()));
    } else {
      writeImage(job, done.png(), loaded);
    }
  }

  /**
   * The job's export failed: the view is skipped; out of memory, bare or behind another failure, ends the batch
   * (section 5.4), as {@link RenderTexts#exportFailed} then says.
   */
  private void exportFailed(ViewJob job, Throwable failure) {
    if (!job.isCurrent()) {
      return;
    }
    if (RenderTexts.outOfMemory(failure)) {
      endBatch(Key.FAILED, notRendered(texts.exportFailed(failure)), true);
    } else {
      viewFailed(job, texts.exportFailed(failure));
    }
  }

  /** No render was sent: Stop came during the export, or the hold refused (its previous job still ran). */
  private void notSent(ViewJob job, boolean busy) {
    if (!job.isCurrent()) {
      return;
    }
    if (busy) {
      viewFailed(job, texts.renderFailed(new RendererBusyException(batch.hold.owner())));
    } else {
      endBatch(Key.STOPPED, null, false);
    }
  }

  /**
   * The renderer said why the view's job failed: the view is skipped; {@code no-device} and {@code driver-too-old}
   * leave no usable GPU, so the batch ends there, and Render… stays off, as in GPU Photo.
   */
  private void rendererError(ViewJob job, RendererError error) {
    RendererReadiness decided = RendererReadiness.ofRendererError(error);
    if (decided == null) {
      viewFailed(job, texts.rendererError(error));
    } else {
      readiness = decided;
      endBatch(Key.FAILED, notRendered(texts.rendererError(error)), true);
    }
  }

  /** The renderer cannot be started: the batch ends, and Render… stays off, as in GPU Photo. */
  private void renderUnavailable(ViewJob job, Reason why) {
    if (!job.isCurrent()) {
      return;
    }
    readiness = RendererReadiness.ofFailure(new RendererUnavailableException(why), renderer.command());
    endBatch(Key.FAILED, notRendered(texts.why(why)), true);
  }

  // ---- state ----

  private boolean renderEnabled() {
    return !closed && readiness.state() == RendererReadiness.State.READY && batch == null && busyElsewhere == null;
  }

  /**
   * Shows the state. Never throws: it is called inside the steps that start the next view, write an image or end the
   * batch and release the hold, which a failing window must not stop (the failure is logged once).
   */
  private void show() {
    if (closed) {
      return;
    }
    try {
      boolean running = batch != null;
      view.show(new BatchState(deviceLine(), renderEnabled(), running && !batch.stopRequested, running, statusLine(),
          progress, running ? elapsed(batch) : endElapsed, samples, image, message, error, folder,
          readiness.offer()));
    } catch (RuntimeException | Error failure) {
      if (!showFailureLogged) {
        showFailureLogged = true;
        PluginLog.session().failure("GPU photos at points of view could not show its state", failure);
      }
    }
  }

  private String deviceLine() {
    return texts.deviceLine(readiness);
  }

  private String statusLine() {
    if (batch == null) {
      return busyElsewhere != null ? text(Key.BUSY_ELSEWHERE, busyElsewhere) : endStatus;
    }
    ViewJob job = batch.job;
    String phase;
    if (batch.stopRequested) {
      phase = text(Key.STOPPING);
    } else if (job == null || job.finishing || job.saving) {
      phase = text(Key.SAVING);
    } else if (job.phase == null) {
      phase = text(Key.EXPORTING, elapsed(batch));
    } else {
      switch (job.phase) {
        case Status.LOADING:
          phase = text(Key.LOADING, elapsed(batch));
          break;
        case Status.REUSING:
          phase = text(Key.REUSING, elapsed(batch));
          break;
        case Status.PREPARING_GPU:
          phase = text(Key.PREPARING, elapsed(batch));
          break;
        case Status.STOPPING:
          phase = text(Key.STOPPING);
          break;
        case Status.FINISHING:
          phase = text(Key.FINISHING);
          break;
        default:
          phase = text(Key.RENDERING);
          break;
      }
    }
    return text(Key.VIEW, String.valueOf(batch.index + 1), String.valueOf(batch.names.size()),
        batch.names.get(batch.index), phase);
  }

  /** {@code m:ss} since Render… was clicked: one clock for the batch, as GPU Photo's for its job. */
  private String elapsed(Batch running) {
    long seconds = TimeUnit.NANOSECONDS.toSeconds(Math.max(0, nanoClock.getAsLong() - running.startNanos));
    return String.format(Locale.ROOT, "%d:%02d", seconds / 60, seconds % 60);
  }

  /** {@code 30/64}, never above the target, as GPU Photo's; the count alone without a sample halt. */
  private static String samplesText(int samples, int target) {
    return target > 0 ? Math.min(samples, target) + "/" + target : String.valueOf(samples);
  }

  /** The place of {@code camera} in {@code cameras}, by identity (a camera is one object of the home); -1 if none. */
  private static int indexOf(List<Camera> cameras, Camera camera) {
    for (int i = 0; i < cameras.size(); i++) {
      if (cameras.get(i) == camera) {
        return i;
      }
    }
    return -1;
  }

  private String text(String key, Object... arguments) {
    return texts.text(key, arguments);
  }

  private void post(Runnable task) {
    ui.execute(task);
  }

  /** Hands {@code task} to the worker; false when it refuses it. Never throws. */
  private boolean submit(Runnable task) {
    try {
      worker.execute(task);
      return true;
    } catch (RejectedExecutionException refused) {
      return false;
    }
  }

  /** {@link Key#ALL} and {@link RenderTexts#LABEL_KEYS}, once each, unmodifiable. */
  private static List<String> labelKeys() {
    Set<String> keys = new LinkedHashSet<String>(Key.ALL);
    keys.addAll(RenderTexts.LABEL_KEYS);
    return Collections.unmodifiableList(new ArrayList<String>(keys));
  }

  /**
   * The keys of package.properties this controller reads itself, its own ({@code POINTS_OF_VIEW.*}) and GPU Photo's
   * texts it shows as they are ({@code GPU_PHOTO.*}); {@link #ALL} fills as they are initialised.
   */
  private static final class Key {
    static final List<String> ALL = new ArrayList<String>();

    static final String OWNER = own("owner");
    static final String VIEW = own("view");
    /** The name of a view that has none; {0} its place in the home's saved views, from 1. */
    static final String UNNAMED_VIEW = own("unnamedView");
    static final String SAVING = own("saving");
    static final String SAVED = own("saved");
    static final String STOPPED_SUMMARY = own("stopped");
    static final String VIEW_FAILED = own("viewFailed");
    static final String TEXTURES_REDUCED = own("texturesReduced");
    static final String SAVE_FAILED = own("saveFailed");
    static final String NOT_RENDERED = own("notRendered");
    static final String NOT_STARTED = own("notStarted");
    static final String NO_VIEWS = own("noViews");
    static final String UNAVAILABLE = own("unavailable");
    static final String NO_GPU = own("noGpu");
    static final String VIEW_TOO_LARGE = own("viewTooLarge");
    static final String VIEW_NONE_FITS = own("viewNoneFits");

    static final String UNSAVED_HOME = gpuPhoto("unsavedHome");
    static final String NOTES = gpuPhoto("notes");
    static final String EXPORTING = gpuPhoto("exporting");
    static final String LOADING = gpuPhoto("loading");
    static final String REUSING = gpuPhoto("reusing");
    static final String PREPARING = gpuPhoto("preparing");
    static final String RENDERING = gpuPhoto("rendering");
    static final String STOPPING = gpuPhoto("stopping");
    static final String FINISHING = gpuPhoto("finishing");
    static final String DONE = gpuPhoto("done");
    static final String STOPPED = gpuPhoto("stopped");
    static final String FAILED = gpuPhoto("failed");
    static final String BUSY_ELSEWHERE = gpuPhoto("busyElsewhere");
    static final String FINAL_UNREADABLE = gpuPhoto("finalUnreadable");
    static final String SAVE_TO_FAILED = gpuPhoto("saveFailed");

    private Key() {
    }

    private static String own(String name) {
      return add("POINTS_OF_VIEW." + name);
    }

    private static String gpuPhoto(String name) {
      return add("GPU_PHOTO." + name);
    }

    private static String add(String key) {
      ALL.add(key);
      return key;
    }
  }

  /** One batch, from Render… to its end; on the event thread, but for what the worker reads (final, volatile). */
  private static final class Batch {
    final long startNanos;
    final RendererHold hold;
    /** The copy of the home: after Render…, only the worker reads and changes it. */
    final HomeSnapshot snapshot;
    /** Every view's options: the size asked for, the quality, Ceiling lights and brightness. */
    final ExportOptions options;
    final Path folder;
    /** Per view, in order: its place in the home's (and the copy's) stored cameras, name, lens and image file. */
    final List<Integer> places;
    final List<String> names;
    final List<Camera.Lens> lenses;
    final List<Path> files;
    // On the event thread only:
    /** The view being rendered or saved. */
    int index;
    /** The running view's job; null between views and after the end. */
    ViewJob job;
    int saved;
    /** How many of the saved views were rendered with textures shrunk to fit. */
    int savedShrunk;
    /** "Name failed: why", one per failed view. */
    final List<String> failures = new ArrayList<String>();
    /**
     * Stop or close came: nothing more is rendered or saved. Written on the event thread; read on the worker too,
     * before a view's job begins and before an image's write begins.
     */
    volatile boolean stopRequested;

    Batch(long startNanos, RendererHold hold, HomeSnapshot snapshot, ExportOptions options, Path folder,
          List<Integer> places, List<String> names, List<Camera.Lens> lenses, List<Path> files) {
      this.startNanos = startNanos;
      this.hold = hold;
      this.snapshot = snapshot;
      this.options = options;
      this.folder = folder;
      this.places = Collections.unmodifiableList(new ArrayList<Integer>(places));
      this.names = Collections.unmodifiableList(new ArrayList<String>(names));
      this.lenses = Collections.unmodifiableList(new ArrayList<Camera.Lens>(lenses));
      this.files = Collections.unmodifiableList(new ArrayList<Path>(files));
    }
  }

  /** One view's job: what its {@link JobRun} reports, on the event thread. */
  private final class ViewJob implements JobRun.Events {
    /** The batch this view belongs to. */
    final Batch of;
    final int index;
    /** The job's steps off the event thread, through the batch's hold. */
    final JobRun run;
    // On the event thread only:
    /** The last status phase; null before the first. */
    String phase;
    int lastSeq;
    int target;
    /** A done that ran to its halt came; final.png is being read. */
    boolean finishing;
    /** final.png was read and is being written. */
    boolean saving;
    /** Its done said textures were shrunk. */
    boolean texturesReduced;

    ViewJob(Batch of, int index) {
      this.of = of;
      this.index = index;
      RendererHold hold = of.hold;
      this.run = new JobRun(export, jobs, ui, worker, (request, listener) -> hold.render(request, listener),
          () -> displaySize, this);
    }

    /** Whether this is the running batch's current job: an event of an earlier one is ignored. */
    boolean isCurrent() {
      return batch == of && of.job == this;
    }

    @Override
    public void exportFailed(Throwable failure) {
      PointsOfViewController.this.exportFailed(this, failure);
    }

    @Override
    public void notSent(boolean busy) {
      PointsOfViewController.this.notSent(this, busy);
    }

    @Override
    public void unavailable(Reason why) {
      renderUnavailable(this, why);
    }

    @Override
    public void sendFailed(Throwable failure) {
      if (isCurrent()) {
        viewFailed(this, texts.renderFailed(failure));
      }
    }

    @Override
    public void sent(RenderHandle handle) {
      // A Stop that came while the render was being sent was applied to it by the JobRun.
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
      jobFinishing(this, done);
    }

    @Override
    public void finalRead(Done done, BufferedImage loaded, boolean linearThere) {
      PointsOfViewController.this.finalRead(this, done, loaded);
    }
  }
}
