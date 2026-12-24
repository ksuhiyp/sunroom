// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.Wall;
import java.awt.Color;
import java.awt.Dimension;
import java.awt.EventQueue;
import java.awt.Graphics2D;
import java.awt.image.BufferedImage;
import java.io.IOException;
import java.lang.reflect.InvocationTargetException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.Executor;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.atomic.AtomicInteger;
import javax.imageio.ImageIO;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import sh3dgpu.exporter.ExportOptions;
import sh3dgpu.exporter.HomeSnapshot;
import sh3dgpu.exporter.ScenePackage;
import sh3dgpu.sidecar.JobFolders;
import sh3dgpu.sidecar.JobOutcome;
import sh3dgpu.sidecar.Reason;
import sh3dgpu.sidecar.RenderHandle;
import sh3dgpu.sidecar.RendererMessages.Done;
import sh3dgpu.sidecar.RendererMessages.Frame;
import sh3dgpu.sidecar.RendererMessages.Status;
import sh3dgpu.sidecar.RendererUnavailableException;

/**
 * One job's path ({@link JobRun}) against a {@link ScriptedRenderer} and a fake export, with executors that run each
 * task at once on the calling thread: the steps GPU Photo and the points-of-view batch share (design P3-2 section 9).
 * The jobs root keeps no job, so a prune deletes every job folder that is not held.
 */
class JobRunTest {
  private static final String OWNER = "Villa";
  private static final int RED = 0xFF0000;
  private static final int BLUE = 0x0000FF;

  @TempDir
  Path temp;

  private final ScriptedRenderer renderer = new ScriptedRenderer();
  private final FakeExport export = new FakeExport();
  private final RecordingEvents events = new RecordingEvents();
  private final AtomicInteger workerTasks = new AtomicInteger();
  private JobFolders jobs;
  private HomeSnapshot snapshot;
  private ExportOptions options;
  private JobRun run;
  /** When set, the worker refuses every task, as a shut-down executor does. */
  private volatile boolean workerRefuses;
  /** The window's preview size the job decodes its images for; null: none (full size). */
  private volatile Dimension displaySize;

  @BeforeEach
  void setUp() throws Exception {
    Home home = new Home();
    home.setName(temp.resolve(OWNER + ".sh3d").toString());
    home.addWall(new Wall(0, 0, 500, 0, 10, 250));
    HomeSnapshot[] taken = new HomeSnapshot[1];
    onEdt(() -> taken[0] = HomeSnapshot.take(home));
    snapshot = taken[0];
    options = new ExportOptions(320, 240, "draft", 0, "auto", true, 0.0, false, "7.6.1", "0.6.0", Instant.now(),
        snapshot.homeName());
    jobs = new JobFolders(temp.resolve("jobs"), 0);
    Executor ui = Runnable::run;
    Executor worker = task -> {
      if (workerRefuses) {
        throw new RejectedExecutionException("the worker is shut down");
      }
      workerTasks.incrementAndGet();
      task.run();
    };
    run = new JobRun(export, jobs, ui, worker, (request, listener) -> renderer.render(request, OWNER, listener),
        () -> displaySize, events);
  }

  @Test
  void aStopDuringTheExportSendsNoRender() throws Exception {
    export.during = run::requestStop;

    assertTrue(run.start(snapshot, options, snapshot.homeName()));

    assertEquals(1, export.calls, "the export has no cancel hook: it runs to its end");
    assertTrue(renderer.renders.isEmpty(), "no render is sent");
    assertEquals(Collections.singletonList("notSent false"), events.names);
    assertNotNull(run.folder());
    assertFalse(Files.exists(run.folder()), "the folder is pruned");
  }

  @Test
  void anExportFailureIsReportedAndNothingIsSent() throws Exception {
    IOException full = new IOException("There is not enough space on the disk");
    export.failure = full;

    assertTrue(run.start(snapshot, options, snapshot.homeName()));

    assertTrue(renderer.renders.isEmpty());
    assertEquals(Collections.singletonList("exportFailed"), events.names);
    assertSame(full, events.failure);
    assertFalse(Files.exists(run.folder()), "the folder is pruned");
  }

  @Test
  void aBusySlotIsReportedAsNotSent() throws Exception {
    renderer.takeSilentlyFor("Maison B");

    assertTrue(run.start(snapshot, options, snapshot.homeName()));

    assertTrue(renderer.renders.isEmpty());
    assertEquals(Collections.singletonList("notSent true"), events.names);
    assertFalse(Files.exists(run.folder()), "the folder is pruned");
  }

  @Test
  void anUnavailableRendererIsReportedWithItsReason() throws Exception {
    Reason why = Reason.of("noHello", "The renderer sent no hello within 60 s", "60 s");
    renderer.unavailableOnRender = new RendererUnavailableException(why);

    assertTrue(run.start(snapshot, options, snapshot.homeName()));

    assertEquals(Collections.singletonList("unavailable"), events.names);
    assertSame(why, events.why);
  }

  @Test
  void theRenderGoesOutWithTheFolderThePackageAndTheOptions() throws Exception {
    assertTrue(run.start(snapshot, options, snapshot.homeName()));

    ScriptedRenderer.Sent sent = renderer.last();
    assertEquals(run.folder(), sent.request.job());
    assertTrue(run.folder().isAbsolute());
    assertTrue(run.folder().getFileName().toString().startsWith(OWNER + "-"), run.folder().toString());
    assertEquals(FakeExport.SCENE_JSON, sent.request.scene());
    assertEquals("draft", sent.request.preset());
    assertEquals("auto", sent.request.device());
    assertEquals(Boolean.TRUE, sent.request.denoise());
    assertEquals(OWNER, sent.owner);
    assertEquals(Collections.singletonList("sent"), events.names);
    assertSame(sent, events.handle);
    assertSame(snapshot, export.snapshot);
    assertSame(options, export.options);
  }

  /** P3-3: the client's stop deadlines grow with the package's bytes and the image's pixels (the renderer's own). */
  @Test
  void theRequestCarriesThePackagesSizeAndItsImagesPixels() throws Exception {
    String json = "{\"image\": {\"width\": 640, \"height\": 320}, \"camera\": {}}";
    export.json = json;

    assertTrue(run.start(snapshot, options, snapshot.homeName()));

    ScriptedRenderer.Sent sent = renderer.last();
    assertEquals(FakeExport.GLB.length + json.getBytes(StandardCharsets.UTF_8).length, sent.request.packageBytes(),
        "the JSON and the .glb on disk");
    assertEquals(640L * 320, sent.request.pixels(), "the package's image (a lens may change the options' shape)");
  }

  @Test
  void aPackageWithoutAnImageSizeTakesTheOptionsPixels() throws Exception {
    assertTrue(run.start(snapshot, options, snapshot.homeName()));   // the fake's JSON is {}

    ScriptedRenderer.Sent sent = renderer.last();
    assertEquals(320L * 240, sent.request.pixels());
    assertEquals(FakeExport.GLB.length + 2, sent.request.packageBytes());
  }

  @Test
  void aStatusAndAPreviewReachTheEvents() throws Exception {
    run.start(snapshot, options, snapshot.homeName());
    renderer.status(Status.RENDERING);
    renderer.frame(writePng(run.folder().resolve("preview.png"), RED), 1, 8, 16, 50);

    assertEquals(Arrays.asList("sent", "status", "preview"), events.names);
    assertEquals(RED, rgb(events.decoded));
    assertEquals(1, events.frame.seq());
  }

  @Test
  void aDoneThatRanToItsHaltReadsTheFinalImage() throws Exception {
    run.start(snapshot, options, snapshot.homeName());
    Path png = writePng(run.folder().resolve("final.png"), BLUE);
    Done done = ScriptedRenderer.done(png, false, 16, Collections.<String>emptyList());

    renderer.finish(JobOutcome.ofDone(done));

    assertEquals(Arrays.asList("sent", "finishing", "finalRead"), events.names);
    assertSame(done, events.done);
    assertEquals(BLUE, rgb(events.image));
    assertFalse(events.linearThere);
  }

  @Test
  void anUnreadableFinalImageLooksForTheLinearImage() throws Exception {
    run.start(snapshot, options, snapshot.homeName());
    Path png = Files.write(run.folder().resolve("final.png"), "not a PNG".getBytes(StandardCharsets.US_ASCII));
    Files.write(run.folder().resolve("final.npz"), new byte[] {'P', 'K'});
    renderer.finish(JobOutcome.ofDone(ScriptedRenderer.done(png, false, 16, Collections.<String>emptyList())));

    assertEquals("finalRead", events.last());
    assertNull(events.image);
    assertTrue(events.linearThere, "final.npz is there: a re-tone can rebuild the image");
  }

  @Test
  void anUnreadableFinalImageWithoutTheLinearImageCannotBeRebuilt() throws Exception {
    run.start(snapshot, options, snapshot.homeName());
    Path png = run.folder().resolve("final.png");   // never written

    renderer.finish(JobOutcome.ofDone(ScriptedRenderer.done(png, false, 16, Collections.<String>emptyList())));

    assertEquals("finalRead", events.last());
    assertNull(events.image);
    assertFalse(events.linearThere);
  }

  @Test
  void aFinalReadTheWorkerRefusesEndsAsUnreadable() throws Exception {
    run.start(snapshot, options, snapshot.homeName());
    Path png = writePng(run.folder().resolve("final.png"), BLUE);
    workerRefuses = true;

    renderer.finish(JobOutcome.ofDone(ScriptedRenderer.done(png, false, 16, Collections.<String>emptyList())));

    assertEquals("finalRead", events.last(), "the job still ends");
    assertNull(events.image);
    assertFalse(events.linearThere);
  }

  @Test
  void aStoppedDoneIsAnEndAndTheFolderIsPruned() throws Exception {
    run.start(snapshot, options, snapshot.homeName());
    Path png = writePng(run.folder().resolve("final.png"), BLUE);

    renderer.finish(JobOutcome.ofDone(ScriptedRenderer.done(png, true, 8, Collections.<String>emptyList())));

    assertEquals(Arrays.asList("sent", "finished"), events.names);
    assertEquals(JobOutcome.Kind.DONE, events.outcome.kind());
    assertFalse(Files.exists(run.folder()), "pruned after the end");
  }

  @Test
  void noPreviewIsDecodedAfterOver() throws Exception {
    run.start(snapshot, options, snapshot.homeName());
    int tasks = workerTasks.get();

    run.over();
    renderer.frame(writePng(run.folder().resolve("preview.png"), RED), 1, 8, 16, 50);
    renderer.status(Status.RENDERING);

    assertEquals(tasks, workerTasks.get(), "nothing given to the worker");
    assertEquals(Collections.singletonList("sent"), events.names, "nothing reported after over()");
  }

  @Test
  void aJobThatEndsAfterOverIsStillPruned() throws Exception {
    run.start(snapshot, options, snapshot.homeName());
    run.over();

    renderer.finish(JobOutcome.crashed(1));

    assertEquals(Collections.singletonList("sent"), events.names);
    assertFalse(Files.exists(run.folder()), "pruned after the end");
  }

  @Test
  void aStopAfterTheRenderWentOutStopsItsHandle() throws Exception {
    run.start(snapshot, options, snapshot.homeName());

    run.requestStop();

    assertEquals(1, renderer.last().stops);
  }

  @Test
  void aStopRequestedDuringFinishingSendsNothing() throws Exception {
    run.start(snapshot, options, snapshot.homeName());
    renderer.status(Status.FINISHING);

    run.requestStop();

    assertEquals(0, renderer.last().stops);
  }

  @Test
  void finishingThatComesBeforeTheHandleKeepsAnEarlierStopFromIt() throws Exception {
    List<Runnable> posted = new ArrayList<Runnable>();
    JobRun queued = new JobRun(export, jobs, posted::add, Runnable::run,
        (request, listener) -> renderer.render(request, OWNER, listener), () -> null, events);
    queued.start(snapshot, options, snapshot.homeName());   // the handle is posted, not in yet
    renderer.status(Status.FINISHING);

    queued.requestStop();
    for (Runnable task : posted) {
      task.run();
    }

    assertEquals(0, renderer.last().stops);
  }

  @Test
  void aStopBeforeTheHandleArrivesReachesTheJobWhenItDoes() throws Exception {
    List<Runnable> posted = new ArrayList<Runnable>();
    JobRun queued = new JobRun(export, jobs, posted::add, Runnable::run,
        (request, listener) -> renderer.render(request, OWNER, listener), () -> null, events);
    queued.start(snapshot, options, snapshot.homeName());   // the handle is posted, not in yet

    queued.requestStop();
    assertEquals(0, renderer.last().stops);
    queued.over();   // the dialog closed meanwhile: the handle is still stopped
    for (Runnable task : posted) {
      task.run();
    }

    assertEquals(1, renderer.last().stops);
    assertTrue(events.names.isEmpty(), "nothing reported after over()");
  }

  @Test
  void aJobTheWorkerRefusesIsNotStarted() throws Exception {
    workerRefuses = true;

    assertFalse(run.start(snapshot, options, snapshot.homeName()));

    assertEquals(0, export.calls);
    assertTrue(events.names.isEmpty());
    assertNull(run.folder());
  }

  // ---- BL-030: images held at display size ----

  @Test
  @Tag("BL-030")
  void BL_030_previewsAreDecodedAtDisplaySize() throws Exception {
    Path png = writePng(temp.resolve("large.png"), RED, 4000, 3000);

    BufferedImage fitted = JobRun.read(png, new Dimension(800, 600));
    BufferedImage wider = JobRun.read(png, new Dimension(1000, 700));

    assertEquals(800, fitted.getWidth(), "4000 / 800 = 5");
    assertEquals(600, fitted.getHeight());
    assertEquals(RED, rgb(fitted));
    assertEquals(1000, wider.getWidth(), "the smaller of 4000 / 1000 and 3000 / 700 (4, integer division)");
    assertEquals(750, wider.getHeight(), "never below the display in either direction");
  }

  @Test
  @Tag("BL-030")
  void anImageIsReadAgainOnlyWhenTheLargerDisplayGivesItMorePixels() throws Exception {
    Path png = writePng(temp.resolve("large.png"), BLUE, 4000, 3000);

    assertNull(JobRun.readLarger(png, new Dimension(800, 600), 800, 600), "the same size: not read");
    assertNull(JobRun.readLarger(png, new Dimension(500, 400), 800, 600), "smaller: not read");
    assertNull(JobRun.readLarger(png, new Dimension(800, 500), 800, 600), "still subsampled by 5: not read");
    BufferedImage larger = JobRun.readLarger(png, new Dimension(1000, 750), 800, 600);
    assertEquals(1000, larger.getWidth(), "subsampled by 4: read");
    assertEquals(750, larger.getHeight());
    assertEquals(4000, JobRun.readLarger(png, null, 800, 600).getWidth(), "no display: whole");
    assertNull(JobRun.readLarger(temp.resolve("missing.png"), new Dimension(1000, 750), 800, 600), "no file");
  }

  @Test
  @Tag("BL-030")
  void anImageNoLargerThanTheDisplayOrWithNoDisplayIsReadWhole() throws Exception {
    Path png = writePng(temp.resolve("small.png"), BLUE, 320, 240);

    for (Dimension display : new Dimension[] {new Dimension(800, 600), new Dimension(400, 100), null,
        new Dimension(0, 0), new Dimension(100, 0), new Dimension(-1, 50)}) {
      BufferedImage read = JobRun.read(png, display);
      assertEquals(320, read.getWidth(), String.valueOf(display));
      assertEquals(240, read.getHeight(), String.valueOf(display));
    }
    assertNull(JobRun.read(temp.resolve("missing.png"), new Dimension(80, 60)), "an unreadable file is no image");
  }

  @Test
  @Tag("BL-030")
  void BL_030_theJobDecodesItsPreviewsAndItsFinalImageAtTheWindowsDisplaySize() throws Exception {
    displaySize = new Dimension(160, 120);
    run.start(snapshot, options, snapshot.homeName());

    renderer.frame(writePng(run.folder().resolve("preview.png"), RED), 1, 8, 16, 50);
    assertEquals(160, events.decoded.getWidth(), "the 320 x 240 preview, for a 160 x 120 panel");
    assertEquals(120, events.decoded.getHeight());

    displaySize = new Dimension(320, 240);   // the window grew: the final image follows it
    Path png = writePng(run.folder().resolve("final.png"), BLUE);
    renderer.finish(JobOutcome.ofDone(ScriptedRenderer.done(png, false, 16, Collections.<String>emptyList())));
    assertEquals(320, events.image.getWidth());
    assertEquals(BLUE, rgb(events.image));
  }

  // ---- helpers ----

  private static int rgb(BufferedImage image) {
    return image.getRGB(10, 10) & 0xFFFFFF;
  }

  private static Path writePng(Path file, int color) throws IOException {
    return writePng(file, color, 320, 240);
  }

  private static Path writePng(Path file, int color, int width, int height) throws IOException {
    BufferedImage image = new BufferedImage(width, height, BufferedImage.TYPE_INT_RGB);
    Graphics2D g = image.createGraphics();
    g.setColor(new Color(color));
    g.fillRect(0, 0, width, height);
    g.dispose();
    ImageIO.write(image, "png", file.toFile());
    return file;
  }

  private static void onEdt(Runnable action) throws Exception {
    try {
      EventQueue.invokeAndWait(action);
    } catch (InvocationTargetException e) {
      Throwable cause = e.getCause();
      if (cause instanceof Error) {
        throw (Error) cause;
      }
      throw (Exception) cause;
    }
  }

  /** Writes a package's two files; runs {@link #during} first, as if it came while the export ran. */
  private static final class FakeExport implements SceneExport {
    static final String SCENE_JSON = "scene.sh3d_render.json";
    static final byte[] GLB = {'g', 'l', 'T', 'F'};
    volatile int calls;
    /** The package JSON it writes. */
    volatile String json = "{}";
    volatile Runnable during;
    volatile IOException failure;
    volatile HomeSnapshot snapshot;
    volatile ExportOptions options;

    @Override
    public ScenePackage export(HomeSnapshot snapshot, ExportOptions options, Path folder) throws IOException {
      calls++;
      this.snapshot = snapshot;
      this.options = options;
      Runnable hook = during;
      if (hook != null) {
        hook.run();
      }
      if (failure != null) {
        throw failure;
      }
      Path glb = Files.write(folder.resolve("scene.glb"), GLB);
      Path written = Files.write(folder.resolve(SCENE_JSON), json.getBytes(StandardCharsets.UTF_8));
      return new ScenePackage(glb, written, "0", Collections.<String, Object>emptyMap());
    }
  }

  /** Records each event's name, in order, and what the last of each kind carried. */
  private static final class RecordingEvents implements JobRun.Events {
    final List<String> names = new ArrayList<String>();
    Throwable failure;
    Reason why;
    RenderHandle handle;
    Frame frame;
    BufferedImage decoded;
    JobOutcome outcome;
    Done done;
    BufferedImage image;
    boolean linearThere;

    String last() {
      assertFalse(names.isEmpty(), "no event yet");
      return names.get(names.size() - 1);
    }

    @Override
    public void exportFailed(Throwable failure) {
      names.add("exportFailed");
      this.failure = failure;
    }

    @Override
    public void notSent(boolean busy) {
      names.add("notSent " + busy);
    }

    @Override
    public void unavailable(Reason why) {
      names.add("unavailable");
      this.why = why;
    }

    @Override
    public void sendFailed(Throwable failure) {
      names.add("sendFailed");
      this.failure = failure;
    }

    @Override
    public void sent(RenderHandle handle) {
      names.add("sent");
      this.handle = handle;
    }

    @Override
    public void status(Status status) {
      names.add("status");
    }

    @Override
    public void preview(Frame frame, BufferedImage decoded) {
      names.add("preview");
      this.frame = frame;
      this.decoded = decoded;
    }

    @Override
    public void finished(JobOutcome outcome) {
      names.add("finished");
      this.outcome = outcome;
    }

    @Override
    public void finishing(Done done) {
      names.add("finishing");
      this.done = done;
    }

    @Override
    public void finalRead(Done done, BufferedImage image, boolean linearThere) {
      names.add("finalRead");
      this.done = done;
      this.image = image;
      this.linearThere = linearThere;
    }
  }
}
