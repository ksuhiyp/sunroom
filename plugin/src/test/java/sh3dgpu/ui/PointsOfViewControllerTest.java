// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.Wall;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.awt.Color;
import java.awt.Dimension;
import java.awt.EventQueue;
import java.awt.Graphics2D;
import java.awt.image.BufferedImage;
import java.beans.PropertyChangeEvent;
import java.io.File;
import java.io.IOException;
import java.lang.reflect.InvocationTargetException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.attribute.FileTime;
import java.text.MessageFormat;
import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.Queue;
import java.util.ResourceBundle;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ConcurrentLinkedQueue;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.atomic.AtomicLong;
import java.util.stream.Collectors;
import java.util.stream.Stream;
import javax.imageio.ImageIO;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import sh3dgpu.exporter.ExportConfig;
import sh3dgpu.exporter.ExportOptions;
import sh3dgpu.exporter.HomeSnapshot;
import sh3dgpu.exporter.ScenePackage;
import sh3dgpu.sidecar.JobFolders;
import sh3dgpu.sidecar.JobOutcome;
import sh3dgpu.sidecar.Platform;
import sh3dgpu.sidecar.Reason;
import sh3dgpu.sidecar.RendererCommand;
import sh3dgpu.sidecar.RendererMessages.Device;
import sh3dgpu.sidecar.RendererMessages.Hello;
import sh3dgpu.sidecar.RendererMessages.RendererError;
import sh3dgpu.sidecar.RendererMessages.Status;
import sh3dgpu.sidecar.RendererMessages.TexturesReduced;
import sh3dgpu.sidecar.RendererUnavailableException;
import sh3dgpu.ui.RendererReadiness.Offer;

/**
 * The points-of-view batch against a {@link ScriptedRenderer}, a fake export and a fake image writer, headless in
 * WSL. As in {@link GpuPhotoControllerTest}, the {@code ui} executor is a queue the test drains on the (headless)
 * Swing event thread, where the controller's methods are also called, and the {@code worker} executor a queue the
 * test drains on its own thread: the snapshot must be taken on the event thread, and every state shown there. The
 * home {@code Villa} has three saved views: {@code Kitchen}, {@code Living room} (another time, Depth of field) and
 * {@code Garden} (Spherical, Kitchen's time). Labels come from the plugin's package.properties, {@code keepJobs} from
 * config/tunables.json.
 */
class PointsOfViewControllerTest {
  private static final long SECOND = 1_000_000_000L;
  private static final String SCENE_JSON = "scene.sh3d_render.json";
  private static final String GPU = "NVIDIA GeForce RTX 3070 Ti";
  private static final long MORNING = 1_750_000_000_000L;
  private static final long EVENING = MORNING + 10 * 3_600_000L;
  private static final int RED = 0xFF0000;
  private static final int GREEN = 0x00FF00;
  private static final int BLUE = 0x0000FF;
  /** The plugin's own renderer folder of the tests' commands. */
  private static final Path FOLDER = Paths.get("Sunroom", "renderer").toAbsolutePath();
  private static int keepJobs;
  private static ResourceBundle labels;

  @TempDir
  Path temp;

  private final Queue<Runnable> uiQueue = new ConcurrentLinkedQueue<Runnable>();
  private final Queue<Runnable> workerQueue = new ConcurrentLinkedQueue<Runnable>();
  private final AtomicLong clock = new AtomicLong(1_000 * SECOND);
  private final ScriptedRenderer renderer = new ScriptedRenderer();
  private final FakeExport export = new FakeExport();
  private final FakeWriter writer = new FakeWriter();
  private final RecordingView view = new RecordingView();
  private Home home;
  private Camera kitchen;
  private Camera living;
  private Camera garden;
  private Path jobsRoot;
  private JobFolders jobs;
  private Path photos;
  private PointsOfViewController controller;
  /** The setup the controller reads the GPU check, the pin and installs from (renderer 0.15.0, Windows, plugin 0.8.0). */
  private TestSetup installs;

  @BeforeAll
  static void readConfigAndLabels() throws IOException {
    keepJobs = new ObjectMapper().readTree(new File(System.getProperty("sunroom.configDir"), "tunables.json"))
        .get("client").get("keepJobs").intValue();
    labels = ResourceBundle.getBundle("sh3dgpu.plugin.package", Locale.ROOT);
  }

  @BeforeEach
  void setUp() throws IOException {
    kitchen = camera("Kitchen", MORNING, Camera.Lens.PINHOLE);
    living = camera("Living room", EVENING, Camera.Lens.NORMAL);
    garden = camera("Garden", MORNING, Camera.Lens.SPHERICAL);
    home = villa(new Home());
    jobsRoot = temp.resolve("jobs");
    jobs = new JobFolders(jobsRoot, keepJobs);
    photos = Files.createDirectories(temp.resolve("photos"));
    installs = new TestSetup(renderer, temp, Platform.WINDOWS_X64);
    controller = newController(home);
  }

  @AfterEach
  void everyStateWasShownOnTheEventThread() {
    assertFalse(view.shownOffTheEventThread, "show() ran off the event thread");
    assertFalse(export.ranOnEventThread, "an export ran on the event thread");
    assertFalse(writer.ranOnEventThread, "an image was written on the event thread");
  }

  // ---- a batch (AC-38-1) ----

  @Test
  @Tag("AC-38-1")
  void aBatchRendersEachViewInOrderAndSavesEachImage() throws Exception {
    open();
    render(all());

    finishView(RED);
    finishView(GREEN);
    finishView(BLUE);

    assertEquals(3, renderer.renders.size(), "three jobs");
    assertEquals(Arrays.asList("Kitchen", "Living room", "Garden"), export.cameraNames, "in the list's order");
    assertEquals(Arrays.asList(MORNING, EVENING, MORNING), export.times, "each view's own time");
    assertEquals(Arrays.asList(Camera.Lens.PINHOLE, Camera.Lens.NORMAL, Camera.Lens.SPHERICAL), export.lenses,
        "each view's own lens");
    assertEquals(Arrays.asList(photos.resolve("Villa - Kitchen.png"), photos.resolve("Villa - Living room.png"),
        photos.resolve("Villa - Garden.png")), writer.targets);
    assertEquals(Arrays.asList(false, false, true), writer.panoramas, "the Spherical view only is a panorama");
    assertEquals(Arrays.asList(RED, GREEN, BLUE), writer.colors, "each view's own final image");
    assertEquals(Arrays.asList(finalPng(0), finalPng(1), finalPng(2)), writer.sources,
        "each written from its job's final.png (BL-030)");
    BatchState state = state();
    assertFalse(state.running());
    assertFalse(state.error());
    assertEquals(format("POINTS_OF_VIEW.saved", "3", "3", photos.toString()), state.message());
    assertEquals(photos, state.folder(), "Open folder opens the batch's folder");
    assertTrue(state.renderEnabled(), "Render… is offered again");
    assertEquals(BLUE, rgb(state.image()), "the last image stays shown");
  }

  @Test
  void theStatusLineNamesTheViewAndItsJobsPhase() throws Exception {
    open();
    render(all());
    assertEquals(format("POINTS_OF_VIEW.view", "1", "3", "Kitchen", format("GPU_PHOTO.exporting", "0:00")),
        state().statusLine());
    assertTrue(state().running());
    assertEquals(-1, state().progress(), "indeterminate until the first preview");

    clock.addAndGet(5 * SECOND);
    renderer.status(Status.LOADING);
    settle();
    assertEquals(format("POINTS_OF_VIEW.view", "1", "3", "Kitchen", format("GPU_PHOTO.loading", "0:05")),
        state().statusLine());
    ScriptedRenderer.Sent first = renderer.last();
    renderer.frame(writePng(first.request.job().resolve("preview.png"), GREEN), 1, 8, 64, 12);
    settle();
    BatchState rendering = state();
    assertEquals(format("POINTS_OF_VIEW.view", "1", "3", "Kitchen", label("GPU_PHOTO.rendering")),
        rendering.statusLine());
    assertEquals(12, rendering.progress());
    assertEquals("8/64", rendering.samples());
    assertEquals(GREEN, rgb(rendering.image()), "the live preview");
    assertEquals("0:05", rendering.elapsed());

    finishView(RED);
    clock.addAndGet(60 * SECOND);
    onEdt(controller::tick);
    assertEquals(format("POINTS_OF_VIEW.view", "2", "3", "Living room", format("GPU_PHOTO.exporting", "1:05")),
        state().statusLine(), "one clock for the batch, from Render…");
    assertEquals(RED, rgb(state().image()), "the saved image shows until the next view's first preview");
    onEdt(controller::stop);
    assertEquals(format("POINTS_OF_VIEW.view", "2", "3", "Living room", label("GPU_PHOTO.stopping")),
        state().statusLine());
    renderer.finish(JobOutcome.stopTimeout(1));
    settle();
    assertEquals(format("GPU_PHOTO.stopped", "1:05"), state().statusLine());
    assertEquals("1:05", state().elapsed());
  }

  @Test
  @Tag("AC-38-1")
  void eachViewsPackageCarriesTheBatchSettings() throws Exception {
    open();
    render(new BatchSettings(Arrays.asList(kitchen, living, garden), 1024, 768, ExportOptions.CUSTOM, 7, true,
        2 / 3.0, "jpg"));

    finishView(RED);
    finishView(GREEN);
    finishView(BLUE);

    assertEquals(3, export.options.size());
    for (ExportOptions options : export.options) {
      // The asked size: the exporter gives a Spherical view its 2:1 shape itself (ruling R1).
      assertEquals(1024, options.width());
      assertEquals(768, options.height());
      assertEquals(ExportOptions.CUSTOM, options.preset());
      assertEquals(7, options.customMinutes(), "Custom minutes count per view");
      assertTrue(options.ceilingLights());
      assertEquals(2 / 3.0, options.exposureEv(), 1e-9);
      assertEquals("Villa", options.homeName());
      assertEquals("gpu", options.device(), "GPU only (BL-232)");
    }
    for (ScriptedRenderer.Sent sent : renderer.renders) {
      assertEquals("gpu", sent.request.device());
    }
    assertEquals(Arrays.asList(Camera.Lens.PINHOLE, Camera.Lens.NORMAL, Camera.Lens.SPHERICAL), export.lenses);
    assertEquals(photos.resolve("Villa - Garden.jpg"), writer.targets.get(2), "the format chosen");
  }

  @Test
  void theRendererIsHeldFromTheFirstViewToTheEnd() throws Exception {
    open();
    render(all());
    String owner = PointsOfViewController.owner(labels, "Villa");
    assertEquals("Villa, points of view", owner);
    assertEquals(1, renderer.holds.size(), "one hold for the batch");
    ScriptedRenderer.Hold hold = renderer.holds.get(0);
    assertEquals(owner, hold.owner);

    finishView(RED);
    finishView(GREEN);
    assertFalse(hold.released, "held between the views");
    assertEquals(owner, renderer.busyOwner(), "another home's GPU Photo is refused, naming the batch");
    finishView(BLUE);

    assertTrue(hold.released, "released after the third view");
    assertEquals(1, renderer.holds.size());
    for (ScriptedRenderer.Sent sent : renderer.renders) {
      assertSame(hold, sent.hold, "every view went through the hold");
    }
    assertNull(renderer.busyOwner());
  }

  // ---- failures, Stop and closing (AC-38-3) ----

  @Test
  @Tag("AC-38-3")
  void aFailedViewIsSkippedAndNamedAtTheEnd() throws Exception {
    open();
    render(all());

    finishView(RED);
    renderer.finish(JobOutcome.ofError(new RendererError(RendererError.OUT_OF_MEMORY, RendererError.OUT_OF_MEMORY,
        "CUDA out of memory")));
    settle();
    finishView(BLUE);

    assertEquals(3, renderer.renders.size(), "the third view rendered");
    assertEquals(Arrays.asList(photos.resolve("Villa - Kitchen.png"), photos.resolve("Villa - Garden.png")),
        writer.targets);
    BatchState state = state();
    assertTrue(state.error());
    assertTrue(state.message().startsWith(format("POINTS_OF_VIEW.saved", "2", "3", photos.toString())),
        state.message());
    assertTrue(state.message().contains(format("POINTS_OF_VIEW.viewFailed", "Living room",
        label("GPU_PHOTO.outOfMemory"))), state.message());
    assertTrue(renderer.holds.get(0).released);
  }

  @Test
  @Tag("AC-38-3")
  void aTooLargeViewIsSkippedAndNamedWithWhy() throws Exception {
    open();
    render(all());

    finishView(RED);
    renderer.finish(JobOutcome.ofError(new RendererError(RendererError.TOO_LARGE, RendererError.TOO_LARGE, "needs",
        5300, 4000, 4200, new int[] {3072, 2304}, "image", null)));
    settle();
    finishView(BLUE);

    assertEquals(Arrays.asList(photos.resolve("Villa - Kitchen.png"), photos.resolve("Villa - Garden.png")),
        writer.targets);
    assertTrue(state().message().contains(format("POINTS_OF_VIEW.viewFailed", "Living room",
        format("GPU_PHOTO.tooLarge.image", "5.2", "3.9", "4.1", "3072", "2304"))), state().message());
    assertTrue(state().error());
  }

  @Test
  @Tag("AC-07-1")
  void stopDuringAViewsFinishingEndsTheBatchAtItsDoneUnsaved() throws Exception {
    open();
    render(all());
    finishView(RED);
    ScriptedRenderer.Sent second = renderer.last();
    renderer.status(Status.FINISHING);
    settle();
    assertEquals(format("POINTS_OF_VIEW.view", "2", "3", "Living room", label("GPU_PHOTO.finishing")),
        state().statusLine());
    assertTrue(state().stopEnabled(), "Stop still ends the batch");

    onEdt(controller::stop);
    settle();
    assertEquals(0, second.stops, "a finishing job is sent nothing");
    assertTrue(state().running(), "the batch ends at the view's end");

    finishView(GREEN);
    assertEquals(2, renderer.renders.size(), "no third job");
    assertEquals(Collections.singletonList(photos.resolve("Villa - Kitchen.png")), writer.targets);
    assertFalse(state().running());
    assertEquals(format("POINTS_OF_VIEW.stopped", "1", "3", photos.toString()), state().message());
    assertTrue(renderer.holds.get(0).released);
  }

  @Test
  @Tag("AC-07-1")
  void aFinishTimeoutEndsTheBatchAndSaysDidNotFinish() throws Exception {
    open();
    render(all());
    onEdt(controller::stop);
    renderer.finish(JobOutcome.finishTimeout(1));
    settle();

    assertEquals(1, renderer.renders.size(), "no other job");
    assertTrue(state().message().startsWith(format("POINTS_OF_VIEW.stopped", "0", "3", photos.toString())),
        state().message());
    assertTrue(state().message().contains(label("GPU_PHOTO.finishTimeout")), state().message());
    assertTrue(renderer.holds.get(0).released);
  }

  @Test
  @Tag("AC-22-1")
  void texturesReducedInAnyViewGivesOneSummaryLine() throws Exception {
    open();
    render(all());
    for (int view = 0; view < 3; view++) {
      ScriptedRenderer.Sent sent = renderer.last();
      Path png = writePng(sent.request.job().resolve("final.png"), RED);
      renderer.finish(JobOutcome.ofDone(ScriptedRenderer.done(png, false, 16, Collections.<String>emptyList(),
          view == 1 ? null : new TexturesReduced(12, 48, 8192, 2048, 3000))));
      settle();
    }

    assertEquals(format("POINTS_OF_VIEW.saved", "3", "3", photos.toString()) + "\n"
        + "Textures were shrunk to fit in GPU memory in 2 of the views.", state().message());
    assertFalse(state().error());

    render(all());   // the next batch counts afresh
    finishView(RED);
    finishView(GREEN);
    finishView(BLUE);
    assertEquals(format("POINTS_OF_VIEW.saved", "3", "3", photos.toString()), state().message());
  }

  @Test
  @Tag("AC-38-3")
  void aCrashedViewIsSkippedAndTheNextOneRenders() throws Exception {
    open();
    render(all());

    finishView(RED);
    renderer.finish(JobOutcome.crashed(-1));
    settle();
    assertEquals(3, renderer.renders.size(), "the next view goes, through the same hold");
    finishView(BLUE);

    assertEquals(Arrays.asList(photos.resolve("Villa - Kitchen.png"), photos.resolve("Villa - Garden.png")),
        writer.targets);
    assertTrue(state().message().contains(format("POINTS_OF_VIEW.viewFailed", "Living room",
        label("GPU_PHOTO.crashed"))), state().message());
    assertTrue(renderer.holds.get(0).released);
  }

  @Test
  void aRendererThatCannotStartEndsTheBatch() throws Exception {
    open();
    render(all());
    Reason why = Reason.of("cannotStart", "Cannot start the renderer python.exe. Details: access denied",
        "python.exe", "access denied");
    renderer.unavailableOnRender = new RendererUnavailableException(why);

    finishView(RED);

    assertEquals(1, renderer.renders.size(), "no third job");
    assertEquals(Collections.singletonList(photos.resolve("Villa - Kitchen.png")), writer.targets);
    BatchState state = state();
    assertFalse(state.running());
    assertTrue(state.error());
    assertTrue(state.message().startsWith(format("POINTS_OF_VIEW.saved", "1", "3", photos.toString())),
        state.message());
    assertTrue(state.message().contains(format("POINTS_OF_VIEW.notRendered", "Living room, Garden",
        format("GPU_PHOTO.why.cannotStart", "python.exe", "access denied"))), state.message());
    assertTrue(renderer.holds.get(0).released);
  }

  @Test
  void aSaveFailureEndsTheBatch() throws Exception {
    open();
    render(all());
    writer.failOnWrite = 2;

    finishView(RED);
    finishView(GREEN);

    assertEquals(2, renderer.renders.size(), "no third job");
    BatchState state = state();
    assertFalse(state.running());
    assertTrue(state.error());
    assertTrue(state.message().startsWith(format("POINTS_OF_VIEW.saved", "1", "3", photos.toString())),
        state.message());
    assertTrue(state.message().contains(format("POINTS_OF_VIEW.saveFailed", "Living room",
        photos.resolve("Villa - Living room.png").toString(), "There is not enough space on the disk")),
        state.message());
    assertTrue(renderer.holds.get(0).released);
  }

  @Test
  @Tag("BL-030")
  void aJpegThatRunsOutOfMemoryEndsTheBatchSayingSaveAsPng() throws Exception {
    open();
    render(all());
    writer.failOnWrite = 2;
    writer.failWith = new IOException(ImageSaver.SAVE_OUT_OF_MEMORY, new OutOfMemoryError("Java heap space"));

    finishView(RED);
    finishView(GREEN);

    assertEquals(2, renderer.renders.size(), "no third job");
    BatchState state = state();
    assertFalse(state.running());
    assertTrue(state.error());
    assertTrue(state.message().contains(format("POINTS_OF_VIEW.saveFailed", "Living room",
        photos.resolve("Villa - Living room.png").toString(), label("GPU_PHOTO.saveOutOfMemory"))),
        state.message());
    assertFalse(state.message().contains(ImageSaver.SAVE_OUT_OF_MEMORY), "the sentence, not its key");
    assertTrue(renderer.holds.get(0).released);
  }

  @Test
  @Tag("BL-030")
  void BL_030_theBatchHoldsItsImagesAtItsWindowsDisplaySize() throws Exception {
    open();
    onEdt(() -> controller.setDisplaySize(new Dimension(160, 120)));
    render(all());
    ScriptedRenderer.Sent first = renderer.last();

    renderer.frame(writePng(first.request.job().resolve("preview.png"), GREEN), 1, 8, 16, 50);
    settle();
    assertEquals(160, state().image().getWidth(), "the 320 x 240 preview, held at the panel's 160 x 120");
    finishView(RED);

    assertEquals(160, state().image().getWidth(), "the final image shown, too");
    assertEquals(Collections.singletonList(finalPng(0)), writer.sources, "the file is written at its own size");
  }

  @Test
  @Tag("BL-030")
  void BL_030_theImageShownIsReadAgainWhenTheWindowGrows() throws Exception {
    open();
    onEdt(() -> controller.setDisplaySize(new Dimension(80, 60)));
    render(new BatchSettings(Collections.singletonList(kitchen), 1024, 768, "standard", 0, false, 0, "png"));
    finishView(RED);
    assertFalse(state().running(), "the batch of one view ended");
    BufferedImage small = state().image();
    assertEquals(80, small.getWidth(), "the 320 x 240 final image, held at the panel's 80 x 60");

    onEdt(() -> controller.setDisplaySize(new Dimension(40, 30)));
    settle();
    assertSame(small, state().image(), "a smaller panel: not read again");

    onEdt(() -> controller.setDisplaySize(new Dimension(160, 120)));
    settle();
    assertEquals(160, state().image().getWidth(), "a larger panel: read again from its file, at 160 x 120");
    assertEquals(120, state().image().getHeight());
    assertEquals(RED, state().image().getRGB(80, 60) & 0xFFFFFF);

    onEdt(() -> controller.setDisplaySize(new Dimension(1000, 1000)));
    settle();
    assertEquals(320, state().image().getWidth(), "never larger than the file");
  }

  @Test
  @Tag("AC-38-3")
  void stopDuringTheSecondViewSavesTheFirstOnly() throws Exception {
    open();
    render(all());
    finishView(RED);
    ScriptedRenderer.Sent second = renderer.last();
    assertTrue(state().stopEnabled());

    onEdt(controller::stop);
    settle();
    assertEquals(1, second.stops, "the running view was stopped");
    assertFalse(state().stopEnabled());
    Path png = writePng(second.request.job().resolve("final.png"), GREEN);
    renderer.finish(JobOutcome.ofDone(ScriptedRenderer.done(png, true, 4, Collections.<String>emptyList())));
    settle();

    assertEquals(2, renderer.renders.size(), "no third job");
    assertEquals(Collections.singletonList(photos.resolve("Villa - Kitchen.png")), writer.targets,
        "the stopped view's image is not saved");
    BatchState state = state();
    assertFalse(state.running());
    assertFalse(state.error());
    assertEquals(format("POINTS_OF_VIEW.stopped", "1", "3", photos.toString()), state.message());
    assertTrue(renderer.holds.get(0).released);
    assertTrue(state.renderEnabled());
  }

  @Test
  void aStopTimeoutEndsTheBatchAndFreesTheRenderer() throws Exception {
    open();
    render(all());
    ScriptedRenderer.Sent first = renderer.last();

    onEdt(controller::stop);
    settle();
    assertEquals(1, first.stops);
    renderer.finish(JobOutcome.stopTimeout(1));
    settle();

    assertEquals(1, renderer.renders.size(), "no other job");
    assertTrue(writer.targets.isEmpty());
    BatchState state = state();
    assertFalse(state.running());
    assertTrue(state.message().startsWith(format("POINTS_OF_VIEW.stopped", "0", "3", photos.toString())),
        state.message());
    assertTrue(state.message().contains(label("GPU_PHOTO.stopTimeout")), state.message());
    assertTrue(renderer.holds.get(0).released);
    assertNull(renderer.busyOwner(), "the renderer's slot is free for GPU Photo");
    assertTrue(state.renderEnabled());
  }

  @Test
  void closeDuringABatchStopsItAndFreesTheRenderer() throws Exception {
    open();
    render(all());
    finishView(RED);
    ScriptedRenderer.Sent second = renderer.last();
    int shown = view.states.size();

    onEdt(controller::close);
    settle();
    assertEquals(1, second.stops, "the running view was stopped");
    Path png = writePng(second.request.job().resolve("final.png"), GREEN);
    renderer.finish(JobOutcome.ofDone(ScriptedRenderer.done(png, true, 4, Collections.<String>emptyList())));
    settle();

    assertTrue(renderer.holds.get(0).released, "released once the job ended");
    assertNull(renderer.busyOwner(), "the renderer's slot is free for GPU Photo");
    assertEquals(2, renderer.renders.size(), "nothing more rendered");
    assertEquals(Collections.singletonList(photos.resolve("Villa - Kitchen.png")), writer.targets,
        "nothing more saved");
    assertEquals(shown, view.states.size(), "nothing shown after close()");
    assertTrue(renderer.busyListeners.isEmpty(), "the busy listener is removed");
  }

  @Test
  @Tag("AC-38-3")
  void stopWhileAViewsFinalImageIsReadSavesNothingMore() throws Exception {
    open();
    render(all());
    finishView(RED);
    ScriptedRenderer.Sent second = renderer.last();
    Path png = writePng(second.request.job().resolve("final.png"), GREEN);
    renderer.finish(JobOutcome.ofDone(ScriptedRenderer.done(png, false, 16, Collections.<String>emptyList())));
    runUi();   // the done is in; final.png is to be read on the worker

    onEdt(controller::stop);
    settle();

    assertEquals(0, second.stops, "the job had ended: nothing to stop");
    assertEquals(2, renderer.renders.size(), "no third job");
    assertEquals(Collections.singletonList(photos.resolve("Villa - Kitchen.png")), writer.targets,
        "nothing more saved after Stop");
    assertEquals(format("POINTS_OF_VIEW.stopped", "1", "3", photos.toString()), state().message());
    assertTrue(renderer.holds.get(0).released);
  }

  @Test
  @Tag("AC-38-3")
  void stopBeforeAQueuedWriteBeginsSkipsIt() throws Exception {
    open();
    render(all());
    finishView(RED);
    ScriptedRenderer.Sent second = renderer.last();
    Path png = writePng(second.request.job().resolve("final.png"), GREEN);
    renderer.finish(JobOutcome.ofDone(ScriptedRenderer.done(png, false, 16, Collections.<String>emptyList())));
    runUi();
    runWorker();   // final.png read
    runUi();       // its write handed to the worker, not begun

    onEdt(controller::stop);
    settle();

    assertEquals(Collections.singletonList(photos.resolve("Villa - Kitchen.png")), writer.targets,
        "the write not yet begun is skipped (ruling R9)");
    assertEquals(2, renderer.renders.size(), "no third job");
    assertEquals(format("POINTS_OF_VIEW.stopped", "1", "3", photos.toString()), state().message(),
        "the skipped image is not counted");
    assertTrue(renderer.holds.get(0).released);
  }

  @Test
  void closeWhileAnImageIsWrittenFreesTheRendererAfterTheWrite() throws Exception {
    open();
    render(all());
    int[] shown = new int[1];
    boolean[] releasedAtClose = new boolean[1];
    writer.onWrite = () -> {   // the write is under way when the window closes
      shown[0] = view.states.size();
      try {
        onEdt(controller::close);
      } catch (Exception e) {
        throw new IllegalStateException(e);
      }
      releasedAtClose[0] = renderer.holds.get(0).released;
    };

    finishView(RED);

    assertFalse(releasedAtClose[0], "the write is under way: the batch had not ended at close()");
    assertEquals(Collections.singletonList(photos.resolve("Villa - Kitchen.png")), writer.targets,
        "the write under way finished");
    assertEquals(1, renderer.renders.size(), "nothing more rendered");
    assertTrue(renderer.holds.get(0).released, "released after the write");
    assertNull(renderer.busyOwner());
    assertEquals(shown[0], view.states.size(), "nothing shown after close()");
  }

  @Test
  @Tag("AC-38-3")
  void stopBeforeAViewsJobBeginsExportsNothing() throws Exception {
    open();
    onEdt(() -> controller.render(all(), photos));
    onEdt(controller::stop);   // the first view's start is still queued on the worker
    settle();

    assertEquals(0, export.calls, "no export");
    assertFalse(Files.exists(jobsRoot), "no job folder");
    assertTrue(renderer.renders.isEmpty(), "nothing sent");
    assertTrue(renderer.holds.get(0).released);
    assertEquals(format("POINTS_OF_VIEW.stopped", "0", "3", photos.toString()), state().message());
    assertTrue(state().renderEnabled());
  }

  // ---- failed views (AC-38-3) ----

  @Test
  @Tag("AC-38-3")
  void aFailedExportSkipsTheView() throws Exception {
    export.failOnExport = 2;
    export.failure = new IOException("No space left on device");
    open();
    render(all());

    finishView(RED);
    assertEquals(2, renderer.renders.size(), "the third view went after the second's export failed");
    finishView(BLUE);

    assertEquals(Arrays.asList(photos.resolve("Villa - Kitchen.png"), photos.resolve("Villa - Garden.png")),
        writer.targets);
    assertTrue(state().message().startsWith(format("POINTS_OF_VIEW.saved", "2", "3", photos.toString())),
        state().message());
    assertTrue(state().message().contains(format("POINTS_OF_VIEW.viewFailed", "Living room",
        format("GPU_PHOTO.exportFailed", "No space left on device"))), state().message());
    assertTrue(state().error());
    assertTrue(renderer.holds.get(0).released);
  }

  @Test
  void outOfMemoryDuringAnExportEndsTheBatch() throws Exception {
    export.failOnExport = 2;
    export.failure = new OutOfMemoryError("Java heap space");
    open();
    render(all());

    finishView(RED);   // view 2's export runs out of memory

    assertEquals(1, renderer.renders.size(), "no other view");
    assertEquals(2, export.calls, "Garden is not exported");
    assertEquals(Collections.singletonList(photos.resolve("Villa - Kitchen.png")), writer.targets);
    BatchState state = state();
    assertFalse(state.running());
    assertTrue(state.error());
    assertTrue(state.message().contains(format("POINTS_OF_VIEW.notRendered", "Living room, Garden",
        label("GPU_PHOTO.sh3dOutOfMemory"))), state.message());
    assertTrue(renderer.holds.get(0).released);
  }

  @Test
  @Tag("BL-029")
  void anOutOfMemoryBehindAnotherFailureEndsTheBatchToo() throws Exception {
    export.failOnExport = 2;
    export.failure = new IllegalStateException("the texture could not be embedded",
        new OutOfMemoryError("Java heap space"));
    open();
    render(all());

    finishView(RED);   // view 2's export fails, Java's heap full behind it

    assertEquals(1, renderer.renders.size(), "no other view: the batch ends, as for a bare out of memory");
    assertEquals(2, export.calls, "Garden is not exported");
    BatchState state = state();
    assertFalse(state.running());
    assertTrue(state.error());
    assertTrue(state.message().contains(format("POINTS_OF_VIEW.notRendered", "Living room, Garden",
        label("GPU_PHOTO.sh3dOutOfMemory"))), state.message());
    assertTrue(renderer.holds.get(0).released);
  }

  @Test
  @Tag("AC-38-3")
  void anUnreadableFinalImageSkipsTheView() throws Exception {
    open();
    render(all());
    finishView(RED);
    Path missing = renderer.last().request.job().resolve("final.png");   // never written, and no final.npz
    renderer.finish(JobOutcome.ofDone(ScriptedRenderer.done(missing, false, 16, Collections.<String>emptyList())));
    settle();
    finishView(BLUE);

    assertEquals(3, renderer.renders.size());
    assertEquals(Arrays.asList(photos.resolve("Villa - Kitchen.png"), photos.resolve("Villa - Garden.png")),
        writer.targets);
    assertTrue(state().message().contains(format("POINTS_OF_VIEW.viewFailed", "Living room",
        format("GPU_PHOTO.finalUnreadable", missing.toString()))), state().message());
    assertTrue(renderer.holds.get(0).released);
  }

  // ---- a failing window (the hold is never stranded) ----

  @Test
  void aWindowThatThrowsCannotKeepTheRendererHeld() throws Exception {
    open();
    view.throwing = true;   // every show() fails from now on: Render…, each view's start, finishing, write and end

    onEdt(() -> controller.render(all(), photos));
    settle();
    finishView(RED);
    finishView(GREEN);
    finishView(BLUE);

    assertEquals(3, writer.targets.size(), "every view rendered and saved");
    assertTrue(renderer.holds.get(0).released, "the hold is released");
    assertNull(renderer.busyOwner(), "GPU Photo can render again");

    onEdt(() -> controller.render(all(), photos));
    settle();
    ScriptedRenderer.Sent first = renderer.last();
    renderer.finish(JobOutcome.ofDone(ScriptedRenderer.done(writePng(first.request.job().resolve("final.png"), RED),
        false, 16, Collections.<String>emptyList())));
    runUi();   // finishing: show() throws, final.png must still be read
    onEdt(controller::stop);
    settle();
    assertTrue(renderer.holds.get(1).released, "Stop still ends a batch whose window throws");
    assertNull(renderer.busyOwner());
  }

  // ---- sharing the renderer (Review Focus 2) ----

  @Test
  void aBusyRendererRefusesTheBatchAndWritesNothing() throws Exception {
    open();
    renderer.takeFor("Other");
    settle();

    onEdt(() -> controller.render(all(), photos));
    settle();

    assertTrue(renderer.holds.isEmpty(), "no hold");
    assertEquals(0, export.calls, "no export");
    assertFalse(Files.exists(jobsRoot), "no job folder");
    assertEquals(0, filesIn(photos), "nothing written");
    BatchState state = state();
    assertEquals(format("GPU_PHOTO.busyElsewhere", "Other"), state.statusLine(), "the busy line names the holder");
    assertFalse(state.renderEnabled());
    assertFalse(state.running());

    renderer.free();
    settle();
    assertTrue(state().renderEnabled(), "Render… is enabled again when the renderer is freed");
  }

  @Test
  void aRendererTakenAsRenderIsPressedRefusesTheBatchAndWritesNothing() throws Exception {
    open();
    renderer.takeSilentlyFor("Other");   // the busy listener has not run yet: Render… is still on

    onEdt(() -> controller.render(all(), photos));
    settle();

    assertTrue(renderer.holds.isEmpty(), "no hold");
    assertEquals(0, export.calls, "no export");
    assertFalse(Files.exists(jobsRoot), "no job folder");
    assertEquals(0, filesIn(photos), "nothing written");
    assertEquals(format("GPU_PHOTO.busyElsewhere", "Other"), state().statusLine());
    assertFalse(state().renderEnabled());

    renderer.free();
    settle();
    assertTrue(state().renderEnabled());
  }

  // ---- the home (Review Focus 5) ----

  @Test
  void editsToTheHomeDuringABatchDoNotReachIt() throws Exception {
    open();
    onEdt(() -> controller.render(all(), photos));
    onEdt(() -> garden.setTime(EVENING + 3_600_000L));   // in SH3D, while the batch runs
    settle();

    finishView(RED);
    finishView(GREEN);
    finishView(BLUE);

    assertEquals(Arrays.asList(MORNING, EVENING, MORNING), export.times, "the exported Garden has the old time");
  }

  @Test
  void theOpenHomeIsNotChanged() throws Exception {
    List<PropertyChangeEvent> events = new CopyOnWriteArrayList<PropertyChangeEvent>();
    for (Home.Property property : Home.Property.values()) {
      home.addPropertyChangeListener(property, events::add);
    }
    Camera current = home.getCamera();
    current.addPropertyChangeListener(events::add);
    List<Camera> stored = new ArrayList<Camera>(home.getStoredCameras());
    for (Camera camera : stored) {
      camera.addPropertyChangeListener(events::add);
    }
    String values = describe(stored);
    String currentValues = describe(current);
    boolean modified = home.isModified();

    open();
    render(all());
    finishView(RED);
    finishView(GREEN);
    finishView(BLUE);

    assertSame(current, home.getCamera(), "the home's camera");
    assertEquals(stored.size(), home.getStoredCameras().size());
    for (int i = 0; i < stored.size(); i++) {
      assertSame(stored.get(i), home.getStoredCameras().get(i), "the home's stored camera " + i);
    }
    assertEquals(values, describe(home.getStoredCameras()), "the stored cameras' values");
    assertEquals(currentValues, describe(home.getCamera()), "the camera's values");
    assertEquals(modified, home.isModified());
    assertEquals(Collections.emptyList(), events, "no property change of the home or its cameras");
  }

  @Test
  void aViewNoLongerInTheHomeIsLeftOut() throws Exception {
    open();
    onEdt(() -> home.setStoredCameras(Arrays.asList(kitchen, garden)));   // deleted in SH3D, still ticked

    render(all());
    finishView(RED);
    finishView(BLUE);

    assertEquals(2, renderer.renders.size(), "Living room is not rendered");
    assertEquals(Arrays.asList("Kitchen", "Garden"), export.cameraNames);
    assertEquals(Arrays.asList(photos.resolve("Villa - Kitchen.png"), photos.resolve("Villa - Garden.png")),
        writer.targets);
    assertEquals(format("POINTS_OF_VIEW.saved", "2", "2", photos.toString()), state().message());

    // None left: nothing happens.
    int holds = renderer.holds.size();
    onEdt(() -> controller.render(new BatchSettings(Collections.singletonList(living), 1024, 768, "draft", 0, false,
        0, "png"), photos));
    settle();
    assertEquals(holds, renderer.holds.size(), "no hold");
    assertEquals(2, export.calls, "no export");
    assertEquals(label("POINTS_OF_VIEW.noViews"), state().message());
    assertFalse(state().running());
  }

  // ---- job folders (Review Focus 4) ----

  @Test
  void sevenViewsLeaveAHeldFolderAlone() throws Exception {
    List<Camera> many = new ArrayList<Camera>();
    for (int i = 1; i <= keepJobs + 2; i++) {
      many.add(camera("View " + i, MORNING, Camera.Lens.PINHOLE));
    }
    onEdt(() -> home.setStoredCameras(many));
    Path held = jobs.create("Other home", LocalDateTime.now());
    Files.setLastModifiedTime(held.resolve(JobFolders.MARKER),
        FileTime.fromMillis(System.currentTimeMillis() - 3_600_000L));   // the oldest job folder
    Object holder = new Object();   // GPU Photo showing that job's image
    JobFolders.hold(holder, held);
    try {
      open();
      render(new BatchSettings(many, 1024, 768, "draft", 0, false, 0, "png"));
      for (int i = 0; i < many.size(); i++) {
        finishView(RED);
      }

      assertEquals(keepJobs + 2, writer.targets.size(), keepJobs + 2 + " views saved");
      assertTrue(Files.isDirectory(held), "the held folder survives");
      assertEquals(keepJobs + 1, markedFolders(), "the newest " + keepJobs + " and the held one");
    } finally {
      JobFolders.release(holder);
    }
  }

  // ---- the copy (BL-029's side for the batch) ----

  @Test
  void anOutOfMemoryErrorTakingTheCopyIsAMessage() throws Exception {
    Home failing = villa(new Home() {
      private static final long serialVersionUID = 1L;

      @Override
      public Home clone() {
        throw new OutOfMemoryError("Java heap space");
      }
    });
    PointsOfViewController failingController = newController(failing);
    onEdt(failingController::open);
    renderer.hello.complete(gpuHello());
    settle();

    onEdt(() -> failingController.render(all(), photos));   // must not throw on the event thread
    settle();

    BatchState state = state();
    assertEquals(label("GPU_PHOTO.sh3dOutOfMemory"), state.message());
    assertTrue(state.error());
    assertFalse(state.running());
    assertTrue(state.renderEnabled());
    assertTrue(renderer.holds.isEmpty(), "no hold");
    assertEquals(0, export.calls);
  }

  // ---- readiness: the GPU before any download, the install offered (AC-04-2, AC-23-2, BL-232, BL-233) ----

  @Test
  @Tag("AC-04-2")
  void AC_04_2_withNoRendererTheGpuIsCheckedThenTheInstallIsOfferedWithItsSize() throws Exception {
    renderer.command = notInstalled();
    onEdt(controller::open);

    BatchState checking = state();
    assertEquals(label("RENDERER_SETUP.checking"), checking.deviceLine());
    assertNull(checking.message());
    assertFalse(checking.renderEnabled());
    assertEquals(Offer.NONE, checking.offer());

    settle();

    BatchState state = state();
    assertEquals(1, installs.smiRuns.get());
    assertEquals(0, renderer.helloCount());
    assertEquals(label("GPU_PHOTO.noRenderer"), state.deviceLine());
    assertEquals(format("RENDERER_SETUP.noRenderer", "167", "360"), state.message());
    assertFalse(state.error());
    assertFalse(state.renderEnabled());
    assertEquals(Offer.INSTALL, state.offer());
  }

  @Test
  @Tag("AC-04-2")
  void AC_04_2_noNvidiaGpuOffersNoInstall() throws Exception {
    renderer.command = notInstalled();
    installs.smiSays(6, "No devices were found");
    onEdt(controller::open);
    settle();

    BatchState state = state();
    assertEquals(format("RENDERER_SETUP.noNvidiaGpu", "No devices were found") + "\n"
        + label("POINTS_OF_VIEW.noGpu"), state.message());
    assertFalse(state.message().contains("CPU"), state.message());
    assertTrue(state.error());
    assertFalse(state.renderEnabled());
    assertEquals(Offer.NONE, state.offer());
  }

  @Test
  @Tag("AC-04-2")
  void AC_04_2_aDriverBelowTheFloorOffersNoInstall() throws Exception {
    renderer.command = notInstalled();
    installs.smiSays(0, GPU + ", 566.36, 8192");
    onEdt(controller::open);
    settle();

    assertEquals(format("RENDERER_SETUP.driverTooOld", "566.36", "570.65") + "\n" + label("POINTS_OF_VIEW.noGpu"),
        state().message());
    assertFalse(state().renderEnabled());
    assertEquals(Offer.NONE, state().offer());
  }

  @Test
  @Tag("AC-23-2")
  void AC_23_2_anOlderRendererIsOfferedTheInstall() throws Exception {
    renderer.command = installFolder();
    onEdt(controller::open);
    renderer.hello.complete(hello("0.14.0", "621.01"));
    settle();

    BatchState state = state();
    assertTrue(state.deviceLine().startsWith(GPU), "the GPU is still named: " + state.deviceLine());
    assertEquals(format("RENDERER_SETUP.olderRenderer", "0.8.0", "0.15.0", "0.14.0") + "\n"
        + format("RENDERER_SETUP.noRenderer", "167", "360"), state.message());
    assertFalse(state.renderEnabled());
    assertEquals(Offer.INSTALL, state.offer());
  }

  @Test
  void aRendererThatWillNotStartIsOfferedTheReinstall() throws Exception {
    renderer.command = installFolder();
    Reason why = Reason.of("noHello", "The renderer sent no hello within 60 s", "60 s");
    onEdt(controller::open);
    renderer.hello.completeExceptionally(new RendererUnavailableException(why));
    settle();

    BatchState state = state();
    assertEquals(label("GPU_PHOTO.noRenderer"), state.deviceLine());
    assertEquals(format("RENDERER_SETUP.wontStart", FOLDER.toString(), format("GPU_PHOTO.why.noHello", "60 s")),
        state.message());
    assertTrue(state.error());
    assertFalse(state.renderEnabled());
    assertEquals(Offer.REINSTALL, state.offer());
  }

  @Test
  void anUnusableDevelopersRendererIsRefusedWithNoOffer() throws Exception {
    Reason why = Reason.of("noHello", "The renderer sent no hello within 60 s", "60 s");
    onEdt(controller::open);
    renderer.hello.completeExceptionally(new RendererUnavailableException(why));
    settle();

    BatchState state = state();
    assertEquals(format("POINTS_OF_VIEW.unavailable", format("GPU_PHOTO.why.noHello", "60 s")), state.message());
    assertFalse(state.message().contains("restart"), state.message());
    assertFalse(state.renderEnabled());
    assertEquals(Offer.NONE, state.offer());
  }

  @Test
  void aSystemWithNoRendererBuiltForItIsUnsupported() throws Exception {
    renderer.command = notInstalled();
    TestSetup elsewhere = new TestSetup(renderer, temp, null);
    controller = newController(home, elsewhere);
    onEdt(controller::open);
    settle();

    assertEquals(label("RENDERER_SETUP.unsupported"), state().message());
    assertFalse(state().renderEnabled());
    assertEquals(Offer.NONE, state().offer());
    assertEquals(0, elsewhere.smiRuns.get());
  }

  @Test
  @Tag("BL-232")
  void render_on_cpu_is_gone() throws Exception {
    onEdt(controller::open);
    renderer.hello.complete(new Hello(1, "0.15.0", "2.10.1", Collections.<Device>emptyList(), false,
        Collections.singletonList("no CUDA GPU found: renders use the CPU")));
    settle();

    BatchState state = state();
    assertFalse(state.renderEnabled(), "no batch on the CPU");
    assertEquals(label("GPU_PHOTO.noRenderer"), state.deviceLine(), "no CPU device line");
    assertEquals(Offer.NONE, state.offer());
    onEdt(() -> controller.render(all(), photos));
    settle();
    assertTrue(renderer.holds.isEmpty(), "Render… does nothing");
  }

  @Test
  void aNoDeviceErrorEndsTheBatchAndTurnsRenderOff() throws Exception {
    open();
    render(all());

    renderer.finish(JobOutcome.ofError(new RendererError(RendererError.NO_DEVICE, RendererError.NO_DEVICE,
        "the renderer's words")));
    settle();

    BatchState state = state();
    assertFalse(state.running());
    assertEquals(1, renderer.renders.size(), "the other views are not tried");
    assertTrue(state.message().contains(format("POINTS_OF_VIEW.notRendered", "Kitchen, Living room, Garden",
        format("GPU_PHOTO.error.noDevice", "the renderer's words"))), state.message());
    assertTrue(state.error());
    assertFalse(state.renderEnabled());
    assertEquals(Offer.NONE, state.offer());
    assertTrue(renderer.holds.get(0).released);
  }

  @Test
  @Tag("BL-032")
  void BL_032_anInstallShowsInstallingAndItsEndBringsTheNewRendererWithoutANewController() throws Exception {
    renderer.command = notInstalled();
    onEdt(controller::open);
    settle();
    assertEquals(Offer.INSTALL, state().offer());

    installs.startInstall();
    settle();
    assertEquals(label("RENDERER_SETUP.installing"), state().deviceLine());
    assertNull(state().message());
    assertFalse(state().renderEnabled());
    assertEquals(Offer.NONE, state().offer());

    renderer.command = installFolder();
    renderer.hello = new CompletableFuture<Hello>();
    installs.finishInstall();
    settle();
    assertEquals(label("RENDERER_SETUP.checking"), state().deviceLine());
    assertEquals(1, renderer.helloCount(), "the new renderer was asked for its hello");
    assertTrue(renderer.refreshCount() >= 2, "and looked for again");
    renderer.hello.complete(gpuHello());
    settle();

    assertTrue(state().renderEnabled(), "READY in the same window");
    assertEquals(Offer.NONE, state().offer());
    render(all());
  }

  @Test
  void theGpuCheckRunsOnTheWorkerNeverOnTheEventThread() throws Exception {
    renderer.command = notInstalled();
    onEdt(controller::open);
    runUi();
    assertEquals(0, installs.smiRuns.get());

    runWorker();
    assertEquals(1, installs.smiRuns.get());
    assertFalse(installs.smiRanOnTheEventThread);
  }

  // ---- a size that cannot fit (AC-09-3) ----

  @Test
  @Tag("AC-09-3")
  void AC_09_3_theBatchNamesTheFirstTickedViewThatDoesNotFit() throws Exception {
    controller = new PointsOfViewController(home, "7.6.1", "0.6.0", renderer, installs.setup, export, jobs,
        uiQueue::add, workerQueue::add, clock::get, VramFitTest.synthetic(), labels, writer, view);
    assertNull(sizeProblem(16000, 16000, kitchen), "no hello yet");
    onEdt(controller::open);
    renderer.hello.complete(new Hello(1, "0.15.0", "2.10.1",
        Collections.singletonList(new Device(GPU, 4096, "621.01")), true, Collections.<String>emptyList()));
    settle();

    assertNull(sizeProblem(1024, 768, kitchen, living, garden));
    assertEquals(format("POINTS_OF_VIEW.viewTooLarge", "Kitchen", "4.8", "4.0", "7280", "5460"),
        sizeProblem(8192, 6144, kitchen, living, garden));
    assertEquals(format("POINTS_OF_VIEW.viewTooLarge", "Living room", "4.8", "4.0", "7280", "5460"),
        sizeProblem(8192, 6144, living, garden));
    // Only the Spherical view's 2:1 shape is too large for this width:
    int[] panorama = VramFit.largestFitting(10000, 5000, 600, 80, 3635.2);
    assertEquals(format("POINTS_OF_VIEW.viewTooLarge", "Garden", "4.8", "4.0", String.valueOf(panorama[0]),
        String.valueOf(panorama[1])), sizeProblem(10000, 100, kitchen, living, garden));
    assertNull(sizeProblem(10000, 100, kitchen, living), "an unticked view is not checked");

    onEdt(() -> controller.render(new BatchSettings(Arrays.asList(kitchen, living, garden), 10000, 100, "draft", 0,
        false, 0, "png"), photos));
    settle();
    assertTrue(renderer.holds.isEmpty(), "Render… does nothing");
    assertEquals(0, export.calls);
  }

  private String sizeProblem(int width, int height, Camera... ticked) throws Exception {
    String[] problem = new String[1];
    onEdt(() -> problem[0] = controller.sizeProblem(width, height, Arrays.asList(ticked)));
    return problem[0];
  }

  // ---- helpers ----

  private Home villa(Home target) {
    target.setName(temp.resolve("Villa.sh3d").toString());
    target.addWall(new Wall(0, 0, 500, 0, 10, 250));
    target.setStoredCameras(Arrays.asList(kitchen, living, garden));
    return target;
  }

  private static Camera camera(String name, long time, Camera.Lens lens) {
    Camera camera = new Camera(100, 200, 170, 0.5f, 0.1f, (float) Math.toRadians(63), time, lens);
    camera.setName(name);
    return camera;
  }

  private BatchSettings all() {
    return new BatchSettings(Arrays.asList(kitchen, living, garden), 1024, 768, "standard", 0, false, 0, "png");
  }

  private PointsOfViewController newController(Home target) {
    return newController(target, installs);
  }

  private PointsOfViewController newController(Home target, TestSetup setup) {
    return new PointsOfViewController(target, "7.6.1", "0.6.0", renderer, setup.setup, export, jobs, uiQueue::add,
        workerQueue::add, clock::get, ExportConfig.load(), labels, writer, view);
  }

  private static Hello hello(String version, String driver) {
    return new Hello(1, version, "2.10.1", Collections.singletonList(new Device(GPU, 8191, driver)), true,
        Collections.<String>emptyList());
  }

  /** The plugin's own renderer, installed in {@link #FOLDER}. */
  private static RendererCommand installFolder() {
    return RendererCommand.of(RendererCommand.Origin.INSTALL_FOLDER, FOLDER, Collections.singletonList("python.exe"));
  }

  /** The plugin's own renderer folder, not there. */
  private static RendererCommand notInstalled() {
    return RendererCommand.missing(RendererCommand.Origin.INSTALL_FOLDER, FOLDER, Reason.of("notInstalled",
        "No renderer found: " + FOLDER + " does not exist (the install folder)", FOLDER.toString(),
        "the install folder"));
  }

  private static Hello gpuHello() {
    return new Hello(1, "0.15.0", "2.10.1", Collections.singletonList(new Device(GPU, 8191, "621.01")), true,
        Collections.<String>emptyList());
  }

  private void open() throws Exception {
    onEdt(controller::open);
    renderer.hello.complete(gpuHello());
    settle();
    assertTrue(state().renderEnabled());
  }

  /** Clicks Render… and lets the first view's export run and its render go out. */
  private void render(BatchSettings settings) throws Exception {
    onEdt(() -> controller.render(settings, photos));
    settle();
    assertNotNull(renderer.last(), "the first view was sent");
  }

  /** The final.png of the batch's job {@code index}, from 0. */
  private Path finalPng(int index) {
    return renderer.renders.get(index).request.job().resolve("final.png");
  }

  /** Ends the running view as run to its halt, its {@code final.png} in {@code color}; the next view goes. */
  private void finishView(int color) throws Exception {
    ScriptedRenderer.Sent sent = renderer.last();
    Path png = writePng(sent.request.job().resolve("final.png"), color);
    renderer.finish(JobOutcome.ofDone(ScriptedRenderer.done(png, false, 16, Collections.<String>emptyList())));
    settle();
  }

  private BatchState state() {
    return view.last();
  }

  private static String describe(List<Camera> cameras) {
    return cameras.stream().map(PointsOfViewControllerTest::describe).collect(Collectors.joining("; "));
  }

  private static String describe(Camera camera) {
    return camera.getName() + " " + camera.getX() + " " + camera.getY() + " " + camera.getZ() + " " + camera.getYaw()
        + " " + camera.getPitch() + " " + camera.getFieldOfView() + " " + camera.getTime() + " " + camera.getLens();
  }

  private static String label(String key) {
    return labels.getString(key);
  }

  private static String format(String key, Object... arguments) {
    return MessageFormat.format(labels.getString(key), arguments);
  }

  private static int rgb(BufferedImage image) {
    return image.getRGB(10, 10) & 0xFFFFFF;
  }

  private static Path writePng(Path file, int color) throws IOException {
    BufferedImage image = new BufferedImage(320, 240, BufferedImage.TYPE_INT_RGB);
    Graphics2D g = image.createGraphics();
    g.setColor(new Color(color));
    g.fillRect(0, 0, 320, 240);
    g.dispose();
    ImageIO.write(image, "png", file.toFile());
    return file;
  }

  private static long filesIn(Path folder) throws IOException {
    try (Stream<Path> entries = Files.list(folder)) {
      return entries.count();
    }
  }

  private long markedFolders() throws IOException {
    try (Stream<Path> entries = Files.list(jobsRoot)) {
      return entries.filter(folder -> Files.isRegularFile(folder.resolve(JobFolders.MARKER))).count();
    }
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

  /** Runs what was posted to {@code ui}, on the event thread, until nothing is left. */
  private void runUi() throws Exception {
    onEdt(() -> {
      Runnable task;
      while ((task = uiQueue.poll()) != null) {
        task.run();
      }
    });
  }

  /** Runs what was posted to {@code worker}, on this thread, until nothing is left. */
  private void runWorker() {
    Runnable task;
    while ((task = workerQueue.poll()) != null) {
      task.run();
    }
  }

  private void settle() throws Exception {
    do {
      runWorker();
      runUi();
    } while (!uiQueue.isEmpty() || !workerQueue.isEmpty());
  }

  /**
   * Writes a package's two files, and records, per export, the copy's camera (its name, time and lens) and the
   * options.
   */
  private static final class FakeExport implements SceneExport {
    volatile int calls;
    final List<String> cameraNames = new CopyOnWriteArrayList<String>();
    final List<Long> times = new CopyOnWriteArrayList<Long>();
    final List<Camera.Lens> lenses = new CopyOnWriteArrayList<Camera.Lens>();
    final List<ExportOptions> options = new CopyOnWriteArrayList<ExportOptions>();
    volatile boolean ranOnEventThread;
    /** The export, counted from 1, that throws {@link #failure}; 0: none. */
    volatile int failOnExport;
    volatile Throwable failure;

    @Override
    public ScenePackage export(HomeSnapshot snapshot, ExportOptions asked, Path folder) throws IOException {
      calls++;
      if (EventQueue.isDispatchThread()) {
        ranOnEventThread = true;
      }
      if (calls == failOnExport) {
        if (failure instanceof IOException) {
          throw (IOException) failure;
        }
        if (failure instanceof RuntimeException) {
          throw (RuntimeException) failure;
        }
        throw (Error) failure;
      }
      Camera camera = snapshot.home().getCamera();
      cameraNames.add(camera.getName());
      times.add(camera.getTime());
      lenses.add(camera.getLens());
      options.add(asked);
      Path glb = Files.write(folder.resolve("scene.glb"), new byte[] {'g', 'l', 'T', 'F'});
      Path json = Files.write(folder.resolve(SCENE_JSON), "{}".getBytes(StandardCharsets.UTF_8));
      return new ScenePackage(glb, json, "0", Collections.<String, Object>emptyMap());
    }
  }

  /**
   * Records each image written (its source, target, panorama flag and colour); write number {@link #failOnWrite}
   * fails.
   */
  private static final class FakeWriter implements ImageWriter {
    final List<Path> sources = new CopyOnWriteArrayList<Path>();
    final List<Path> targets = new CopyOnWriteArrayList<Path>();
    final List<Boolean> panoramas = new CopyOnWriteArrayList<Boolean>();
    final List<Integer> colors = new CopyOnWriteArrayList<Integer>();
    /** The write, counted from 1, that fails as a full disk does (or with {@link #failWith}); 0: none. */
    volatile int failOnWrite;
    /** What write number {@link #failOnWrite} throws; null: a full disk. */
    volatile IOException failWith;
    private volatile int writes;
    volatile boolean ranOnEventThread;
    /** Runs as a write begins, on the worker: what happens while it is under way. */
    volatile Runnable onWrite;

    @Override
    public void write(Path finalPng, Path target, boolean panorama) throws IOException {
      if (EventQueue.isDispatchThread()) {
        ranOnEventThread = true;
      }
      Runnable during = onWrite;
      if (during != null) {
        during.run();
      }
      if (++writes == failOnWrite) {
        IOException failure = failWith;
        throw failure != null ? failure : new IOException("There is not enough space on the disk");
      }
      sources.add(finalPng);
      targets.add(target);
      panoramas.add(panorama);
      colors.add(rgb(ImageIO.read(finalPng.toFile())));
    }
  }

  /** Records every state shown, and whether one was shown off the event thread. */
  private static final class RecordingView implements PointsOfViewView {
    final List<BatchState> states = new CopyOnWriteArrayList<BatchState>();
    volatile boolean shownOffTheEventThread;
    /** When set, every show() records the state, then fails as a broken window would. */
    volatile boolean throwing;

    @Override
    public void show(BatchState state) {
      if (!EventQueue.isDispatchThread()) {
        shownOffTheEventThread = true;
      }
      states.add(state);
      if (throwing) {
        throw new IllegalStateException("the window failed");
      }
    }

    BatchState last() {
      assertFalse(states.isEmpty(), "nothing shown yet");
      return states.get(states.size() - 1);
    }
  }
}
