// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import java.awt.Dimension;
import java.awt.image.BufferedImage;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.LocalDateTime;
import java.util.Iterator;
import java.util.Map;
import java.util.Objects;
import java.util.concurrent.Executor;
import java.util.concurrent.RejectedExecutionException;
import java.util.function.Supplier;
import javax.imageio.ImageIO;
import javax.imageio.ImageReadParam;
import javax.imageio.ImageReader;
import javax.imageio.stream.ImageInputStream;
import sh3dgpu.exporter.ExportOptions;
import sh3dgpu.exporter.HomeSnapshot;
import sh3dgpu.exporter.ScenePackage;
import sh3dgpu.sidecar.JobFolders;
import sh3dgpu.sidecar.JobListener;
import sh3dgpu.sidecar.JobOutcome;
import sh3dgpu.sidecar.JsonReader;
import sh3dgpu.sidecar.PluginLog;
import sh3dgpu.sidecar.Reason;
import sh3dgpu.sidecar.RenderHandle;
import sh3dgpu.sidecar.RenderRequest;
import sh3dgpu.sidecar.RendererBusyException;
import sh3dgpu.sidecar.RendererMessages.Done;
import sh3dgpu.sidecar.RendererMessages.Frame;
import sh3dgpu.sidecar.RendererMessages.Status;
import sh3dgpu.sidecar.RendererUnavailableException;

/**
 * One render job off the event thread: folder, export, render sent, previews decoded, final image read, prune. GPU
 * Photo ({@link GpuPhotoController}) and the batch of points of view run each job through one of these, so a job goes
 * the same way in both (design P3-2 section 9); what its events mean to a window is the window's ({@link Events}).
 *
 * <p>Steps. {@link #start} hands the job to the {@code worker}, behind whatever is queued there already. There a job
 * folder is created ({@link JobFolders}), named after the home, the snapshot exported into it, and the render sent
 * through the {@link Sender}, unless {@link #requestStop} came during the export (the export has no cancel hook, so
 * the render is simply not sent). The request carries the package's size and its image's pixels
 * ({@link RenderRequest#withSize}), which the client's stop deadline before the first status grows with. The
 * renderer's {@code status} messages are passed on, and each {@code frame}'s preview is decoded on the
 * {@code worker} ({@code preview.png} is opened, read and closed at once, protocol section 8.8). A {@code done}
 * that ran to its halt is {@link Events#finishing}; {@code final.png} is then read on the {@code worker} and, when
 * it cannot be, {@code final.npz} looked for, so a re-tone can still rebuild the image (ruling R23). Images are
 * decoded at the size the window shows them ({@link #read(Path, Dimension)}, BL-030), never whole when the window is
 * smaller, so a 4096 x 3072 render is not held full size in SH3D's memory; the files keep the full size:
 * {@link Events#finalRead}. Every other end (a stopped {@code done}, a stop the renderer did not honour in time, a
 * renderer {@code error}, a crash) is {@link Events#finished}. After every end, and after a render that was
 * not sent, old job folders are pruned on the {@code worker}, also after {@link #over}.
 *
 * <p>Threads. {@link #requestStop} and {@link #over} are called on the {@code ui} executor's thread (the Swing event
 * thread in SH3D), {@link #start} on any thread. Every {@link Events} call runs on {@code ui}, never after
 * {@link #over}. The renderer's callbacks ({@link JobListener}) come on a renderer thread and only post: to
 * {@code ui}, or, for a preview, to the {@code worker}, which decodes it. Nothing here waits for the renderer on
 * {@code ui} or on a renderer thread. The {@code worker} should run one task at a time; a task it refuses
 * ({@link RejectedExecutionException}) never raises on {@code ui} or a renderer thread: a refused job is not started
 * ({@link #start} says false), a refused preview is dropped, a refused final read ends as an unreadable image, a
 * refused prune waits for the next job.
 */
final class JobRun implements JobListener {
  /** The job's linear image, which a re-tone tones (protocol section 7): while it is there, a re-tone can work. */
  static final String FINAL_NPZ = "final.npz";

  /** How the render goes out: {@code Renderer.render} with the window's owner, or {@code RendererHold.render}. */
  interface Sender {
    /** Sends the render; called on the {@code worker}. As {@code Renderer.render}, it may wait for a hello. */
    RenderHandle send(RenderRequest request, JobListener listener)
        throws RendererBusyException, RendererUnavailableException;
  }

  /** What one job reports. Every call on the {@code ui} executor, never after {@link #over}. */
  interface Events {
    /** The job folder or the export failed (out of memory included): no render was sent. */
    void exportFailed(Throwable failure);

    /**
     * No render was sent: {@code busy}, the renderer's slot was taken by another owner (the renderer's busy owner
     * names it); else Stop came during the export.
     */
    void notSent(boolean busy);

    /** No render was sent: the renderer could not be started for it. */
    void unavailable(Reason why);

    /** No render was sent: sending it failed otherwise (logged with its trace). */
    void sendFailed(Throwable failure);

    /**
     * The render went out. A {@code status}, or even the job's end, can come before it. A {@link #requestStop} that
     * came while it was being sent has been applied to {@code handle} already.
     */
    void sent(RenderHandle handle);

    void status(Status status);

    /** A preview, in the renderer's order; {@code decoded} is null when {@code preview.png} could not be read. */
    void preview(Frame frame, BufferedImage decoded);

    /** Every end but a {@code done} that ran to its halt: a stopped {@code done}, a stop timeout, an error, a crash. */
    void finished(JobOutcome outcome);

    /**
     * A {@code done} that ran to its halt came: no preview comes any more, and {@code final.png} is being read;
     * {@link #finalRead} follows.
     */
    void finishing(Done done);

    /**
     * The end of a {@code done} that ran to its halt: {@code image} is {@code final.png}, or null when it could not be
     * read (or the {@code worker} refused to read it); then {@code linearThere} says whether {@code final.npz} is in
     * the job folder, so one re-tone can rebuild the image.
     */
    void finalRead(Done done, BufferedImage image, boolean linearThere);
  }

  private final SceneExport export;
  private final JobFolders jobs;
  private final Executor ui;
  private final Executor worker;
  private final Sender sender;
  /** The window's preview size, read on the {@code worker} as each image is decoded; null or empty: whole. */
  private final Supplier<Dimension> displaySize;
  private final Events events;
  /** Written on ui by requestStop; read by the worker before it sends the render. */
  private volatile boolean stopRequested;
  /** Written on ui by over(); read on every thread: previews are no longer decoded, events no longer delivered. */
  private volatile boolean over;
  /** Written on ui when a done that ran to its halt came: previews are no longer decoded. */
  private volatile boolean finishing;
  /**
   * Written on a renderer thread when the status {@code finishing} came: the job reached its halt, so a stop is not
   * sent to it any more (AC-07-1).
   */
  private volatile boolean halted;
  /** The job folder; written by the worker before the render is sent, null until then. */
  private volatile Path folder;
  /** On ui only: the render's handle, null until the worker posted it. */
  private RenderHandle handle;

  /**
   * @param export writes the scene package
   * @param jobs creates and prunes the job folders
   * @param ui runs a task on the Swing event thread ({@code EventQueue::invokeLater})
   * @param worker runs the export, image decoding and pruning off the event thread; it must accept tasks for as long
   *     as the renderer can deliver this job's events, which is after {@link #over} too (see
   *     {@link GpuPhotoController})
   * @param sender sends the render
   * @param displaySize the size, in the screen's pixels, the window shows the job's images at; called on the
   *     {@code worker} before each preview and the final image are decoded, so it must be safe there (a volatile
   *     the window's controller keeps); it may give null, decoded whole then
   * @param events what the job reports, on {@code ui}
   */
  JobRun(SceneExport export, JobFolders jobs, Executor ui, Executor worker, Sender sender,
         Supplier<Dimension> displaySize, Events events) {
    this.export = Objects.requireNonNull(export, "export");
    this.jobs = Objects.requireNonNull(jobs, "jobs");
    this.ui = Objects.requireNonNull(ui, "ui");
    this.worker = Objects.requireNonNull(worker, "worker");
    this.sender = Objects.requireNonNull(sender, "sender");
    this.displaySize = Objects.requireNonNull(displaySize, "displaySize");
    this.events = Objects.requireNonNull(events, "events");
  }

  /**
   * Submits the job to the worker, behind what is queued there: folder named after homeName, the export, then the
   * render; false if refused (nothing is then done, and no event comes). Once per job; on any thread.
   *
   * @param homeName the home's name, or null for a home never saved (the folder is then called {@code home-…})
   */
  boolean start(HomeSnapshot snapshot, ExportOptions options, String homeName) {
    Objects.requireNonNull(snapshot, "snapshot");
    Objects.requireNonNull(options, "options");
    return submit(() -> runJob(snapshot, options, homeName));
  }

  /**
   * Stops the job: before its render is sent, none is sent ({@link Events#notSent}); afterwards its handle is asked to
   * stop, at once or when it reaches {@code ui}. A job that said {@code finishing} is sent nothing: it runs to its
   * end. Once is enough: a second call does nothing. On {@code ui}.
   */
  void requestStop() {
    if (stopRequested) {
      return;
    }
    stopRequested = true;
    if (handle != null && !halted) {
      handle.stop();
    }
  }

  /**
   * The window is done with this job (it ended, or the window closed): previews are no longer decoded and no event is
   * delivered any more. A {@link #requestStop} still reaches the handle, and the job folders are still pruned at its
   * end. On {@code ui}; idempotent.
   */
  void over() {
    over = true;
  }

  /** The job folder: null until the worker made it. Any thread. */
  Path folder() {
    return folder;
  }

  // ---- the renderer's callbacks, on a renderer thread: they only post ----

  @Override
  public void status(Status status) {
    if (Status.FINISHING.equals(status.phase())) {
      halted = true;
    }
    post(() -> events.status(status));
  }

  @Override
  public void frame(Frame frame) {
    if (!over && !finishing) {
      submit(() -> decodeFrame(frame)); // refused: this preview is dropped, the next one may get through
    }
  }

  @Override
  public void finished(JobOutcome outcome) {
    ui.execute(() -> jobEnded(outcome));
  }

  // ---- on the worker ----

  /** The job folder, the export, and the render unless Stop came; then back to ui. */
  private void runJob(HomeSnapshot snapshot, ExportOptions options, String homeName) {
    boolean sent = false;
    try {
      Path made;
      ScenePackage exported;
      try {
        made = jobs.create(homeName, LocalDateTime.now()).toAbsolutePath();
        folder = made;   // before the render is sent: its end may reach ui before the handle
        exported = export.export(snapshot, options, made);
      } catch (Throwable failure) { // out of memory included: it must reach the user
        if (failure instanceof IOException) {   // a disk or file problem the user is told: its message, no trace
          PluginLog.session().line("GPU Photo could not export the home: " + PluginLog.describe(failure));
        } else {
          PluginLog.session().failure("GPU Photo could not export the home", failure);
        }
        post(() -> events.exportFailed(failure));
        return;
      }
      if (stopRequested) {
        post(() -> events.notSent(false));
        return;
      }
      RenderHandle sentHandle;
      try {
        RenderRequest request = new RenderRequest(made, exported.json().getFileName().toString(),
            options.requestPreset(), options.device(), options.denoise())
            .withSize(packageBytes(exported), imagePixels(exported.json(), options));
        sentHandle = sender.send(request, this);
      } catch (RendererBusyException busy) {
        post(() -> events.notSent(true));
        return;
      } catch (RendererUnavailableException noRenderer) {
        Reason why = noRenderer.why();
        post(() -> events.unavailable(why));
        return;
      } catch (Throwable failure) {
        PluginLog.session().failure("GPU Photo could not send the render to the renderer", failure);
        post(() -> events.sendFailed(failure));
        return;
      }
      sent = true;
      ui.execute(() -> renderSent(sentHandle));
    } finally {
      if (!sent) {
        prune();
      }
    }
  }

  private void decodeFrame(Frame frame) {
    if (over || finishing) {
      return;
    }
    BufferedImage decoded = read(frame.image(), displaySize.get());
    post(() -> {
      if (!finishing) {   // a preview decoded as the job finished is not shown
        events.preview(frame, decoded);
      }
    });
  }

  /** Reads {@code final.png} (and, when it cannot, looks for {@code final.npz}), then prunes the job folders. */
  private void loadFinal(Done done) {
    BufferedImage loaded = read(done.png(), displaySize.get());
    boolean linearThere = loaded == null && linearImageThere(folder);
    post(() -> events.finalRead(done, loaded, linearThere));
    prune();
  }

  /** The package's JSON and {@code .glb} on disk, bytes; a file whose size cannot be read counts 0. Never throws. */
  static long packageBytes(ScenePackage written) {
    return size(written.json()) + size(written.glb());
  }

  private static long size(Path file) {
    try {
      return Files.size(file);
    } catch (IOException | RuntimeException unreadable) {
      return 0;
    }
  }

  /**
   * The image's pixels as the package has them, its {@code image.width} × {@code image.height} (a Fisheye or
   * Spherical lens gives the image a shape of its own); the options' width × height when the JSON does not say.
   * Never throws.
   */
  static long imagePixels(Path json, ExportOptions options) {
    try {
      Object tree = JsonReader.parse(new String(Files.readAllBytes(json), StandardCharsets.UTF_8));
      Object image = tree instanceof Map ? ((Map<?, ?>) tree).get("image") : null;
      if (image instanceof Map) {
        Object width = ((Map<?, ?>) image).get("width");
        Object height = ((Map<?, ?>) image).get("height");
        if (width instanceof Long && height instanceof Long && (Long) width > 0 && (Long) height > 0) {
          return Math.multiplyExact((Long) width, (Long) height);
        }
      }
    } catch (IOException | RuntimeException unreadable) {
      // the options' size below
    }
    return (long) options.width() * options.height();
  }

  /** Whether {@code folder} holds {@code final.npz}, so a re-tone can still work there. Never throws. */
  static boolean linearImageThere(Path folder) {
    try {
      return folder != null && Files.isRegularFile(folder.resolve(FINAL_NPZ));
    } catch (RuntimeException unreadable) {
      return false;
    }
  }

  /**
   * Reads a PNG the renderer wrote at about the size it is shown (BL-030): ImageIO's source subsampling keeps every
   * {@link #subsampling f}-th pixel of every f-th row, so the image is never smaller than {@code display} in either
   * direction and less than twice its size in one; whole when {@code display} is null or empty, or the image no larger.
   * Null when it cannot be read. Opened, read and closed at once.
   */
  static BufferedImage read(Path png, Dimension display) {
    return read(png, display, 0, 0);
  }

  /**
   * Reads {@code png} again for a larger {@code display} (BL-030): as {@link #read(Path, Dimension)}, but only when the
   * image would come out larger than {@code heldWidth} x {@code heldHeight}, the size it is held at; else, or when it
   * cannot be read, null, having read only its header.
   */
  static BufferedImage readLarger(Path png, Dimension display, int heldWidth, int heldHeight) {
    return read(png, display, heldWidth, heldHeight);
  }

  private static BufferedImage read(Path png, Dimension display, int heldWidth, int heldHeight) {
    try (ImageInputStream input = ImageIO.createImageInputStream(png.toFile())) {
      Iterator<ImageReader> readers = input != null ? ImageIO.getImageReaders(input) : null;
      if (readers == null || !readers.hasNext()) {
        return null;
      }
      ImageReader reader = readers.next();
      try {
        reader.setInput(input, true, true);
        ImageReadParam param = reader.getDefaultReadParam();
        int width = reader.getWidth(0);
        int height = reader.getHeight(0);
        int factor = subsampling(width, height, display);
        if ((width + factor - 1) / factor <= heldWidth && (height + factor - 1) / factor <= heldHeight) {
          return null;   // no larger than the image held
        }
        if (factor > 1) {
          param.setSourceSubsampling(factor, factor, 0, 0);
        }
        return reader.read(0, param);
      } finally {
        reader.dispose();
      }
    } catch (Throwable unreadable) { // a missing, half-written or huge file, out of memory: no image this time
      return null;
    }
  }

  /**
   * The source subsampling for an image of {@code width} x {@code height} shown at {@code display}: the smaller of the
   * two whole ratios ({@code width / display.width}, {@code height / display.height}, integer division), at least 1;
   * 1 when {@code display} is null or empty.
   */
  static int subsampling(int width, int height, Dimension display) {
    if (display == null || display.width <= 0 || display.height <= 0) {
      return 1;
    }
    return Math.max(1, Math.min(width / display.width, height / display.height));
  }

  private void prune() {
    try {
      jobs.prune();
    } catch (Throwable ignored) {
      // prune never throws; a job's end must not fail on it
    }
  }

  // ---- on ui ----

  /** The render went out: a Stop that came while it was being sent is applied now. */
  private void renderSent(RenderHandle sent) {
    handle = sent;
    if (stopRequested && !halted) {
      sent.stop();
    }
    if (!over) {
      events.sent(sent);
    }
  }

  /** The renderer ended the job: the final image is read, or the end reported; the folders are pruned. */
  private void jobEnded(JobOutcome outcome) {
    if (over) {
      submit(this::prune);
      return;
    }
    if (outcome.kind() == JobOutcome.Kind.DONE && !outcome.done().stopped()) {
      Done done = outcome.done();
      finishing = true;
      events.finishing(done);
      if (!submit(() -> loadFinal(done)) && !over) {
        events.finalRead(done, null, false); // ends the job: the final image cannot be read
      }
      return;
    }
    events.finished(outcome);
    submit(this::prune);
  }

  // ---- executors ----

  /** Runs {@code event} on ui unless the job is over by then. */
  private void post(Runnable event) {
    ui.execute(() -> {
      if (!over) {
        event.run();
      }
    });
  }

  /**
   * Hands {@code task} to the worker; false when the worker refuses it (shut down, or full). Called on ui, on a
   * renderer thread and on the worker, where nothing may be thrown.
   */
  private boolean submit(Runnable task) {
    try {
      worker.execute(task);
      return true;
    } catch (RejectedExecutionException refused) {
      return false;
    }
  }
}
