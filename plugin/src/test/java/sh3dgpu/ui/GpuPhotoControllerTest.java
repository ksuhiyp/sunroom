// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNotSame;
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
import java.util.Map;
import java.util.Queue;
import java.util.ResourceBundle;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ConcurrentLinkedQueue;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.atomic.AtomicLong;
import java.util.stream.Stream;
import javax.imageio.ImageIO;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import sh3dgpu.exporter.ExportConfig;
import sh3dgpu.exporter.ExportOptions;
import sh3dgpu.exporter.HomeSnapshot;
import sh3dgpu.exporter.ScenePackage;
import sh3dgpu.sidecar.JobFolders;
import sh3dgpu.sidecar.JobOutcome;
import sh3dgpu.sidecar.Platform;
import sh3dgpu.sidecar.PluginLog;
import sh3dgpu.sidecar.Reason;
import sh3dgpu.sidecar.RendererCommand;
import sh3dgpu.sidecar.RendererMessages;
import sh3dgpu.sidecar.RendererMessages.Device;
import sh3dgpu.sidecar.RendererMessages.Hello;
import sh3dgpu.sidecar.RendererMessages.RendererError;
import sh3dgpu.sidecar.RendererMessages.Status;
import sh3dgpu.sidecar.RendererMessages.TexturesReduced;
import sh3dgpu.sidecar.RendererUnavailableException;
import sh3dgpu.sidecar.SunroomFolders;
import sh3dgpu.ui.RendererReadiness.Offer;

/**
 * The GPU Photo controller against a {@link ScriptedRenderer} and a fake export, headless in WSL. The {@code ui}
 * executor is a queue the test drains on the (headless) Swing event thread, where the controller's methods are also
 * called, as the dialog will; the {@code worker} executor is a queue the test drains on its own thread. The clock is
 * the test's. Labels come from the plugin's package.properties, {@code keepJobs} from config/tunables.json.
 */
class GpuPhotoControllerTest {
  private static final long SECOND = 1_000_000_000L;
  private static final String SCENE_JSON = "scene.sh3d_render.json";
  private static final String GPU = "NVIDIA GeForce RTX 3070 Ti";
  private static final String HOME_NAME = "Maison d'été";
  private static final String DOT = " \u00b7 ";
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
  private final RecordingView view = new RecordingView();
  private final List<RecordingView> views = new CopyOnWriteArrayList<RecordingView>(Arrays.asList(view));
  private Home home;
  private Wall wall;
  private Path jobsRoot;
  private JobFolders jobs;
  private GpuPhotoController controller;
  /** The setup the controller reads the GPU check, the pin and installs from (renderer 0.15.0, Windows, plugin 0.8.0). */
  private TestSetup installs;
  /** When set, the worker executor refuses every task, as a shut-down executor does. */
  private volatile boolean workerRefuses;

  @BeforeAll
  static void readConfigAndLabels() throws IOException {
    keepJobs = new ObjectMapper().readTree(new File(System.getProperty("sunroom.configDir"), "tunables.json"))
        .get("client").get("keepJobs").intValue();
    labels = ResourceBundle.getBundle("sh3dgpu.plugin.package", Locale.ROOT);
  }

  @BeforeEach
  void setUp() {
    home = new Home();
    home.setName(temp.resolve(HOME_NAME + ".sh3d").toString());
    wall = new Wall(0, 0, 500, 0, 10, 250);
    home.addWall(wall);
    jobsRoot = temp.resolve("jobs");
    jobs = new JobFolders(jobsRoot, keepJobs);
    installs = new TestSetup(renderer, temp, Platform.WINDOWS_X64);
    controller = newController(home, view);
  }

  @AfterEach
  void everyViewUpdateHappenedOnTheEventThread() {
    for (RecordingView each : views) {
      assertFalse(each.shownOffTheEventThread, "show() ran off the event thread");
    }
  }

  // ---- the device line (AC-04-1's content, AC-04-2, Review Focus 3) ----

  @Test
  void theDeviceLineNamesTheGpuItsMemoryDriverLuxCoreAndOptix() throws Exception {
    onEdt(controller::open);

    assertEquals(label("RENDERER_SETUP.checking"), state().deviceLine(), "before the hello");
    assertFalse(state().renderEnabled(), "no Render before the hello");

    renderer.hello.complete(gpuHello());
    settle();

    ViewState state = state();
    assertEquals(GPU + DOT + "8 GB" + DOT + "driver 621.01" + DOT + "LuxCore 2.10.1" + DOT + "OptiX",
        state.deviceLine(), "8191 MB rounds to 8 GB");
    assertTrue(state.gpu());
    assertEquals("Render", state.renderLabel());
    assertTrue(state.renderEnabled());
    assertFalse(state.stopEnabled());
    assertFalse(state.saveEnabled());
    assertNull(state.message());
    assertNull(state.busyElsewhere());
  }

  @Test
  void aMissingDriverAndNoOptixAreLeftOutOfTheDeviceLine() throws Exception {
    open(controller, new Hello(1, "0.15.0", "2.10.1",
        Collections.singletonList(new Device("NVIDIA RTX A2000 12GB", 12282, null)), false,
        Collections.<String>emptyList()));

    assertEquals("NVIDIA RTX A2000 12GB" + DOT + "12 GB" + DOT + "LuxCore 2.10.1", state().deviceLine());
  }

  @Test
  void noUsableRendererDisablesRenderAndShowsTheReasonInPlainWords() throws Exception {
    String path = "C:\\Users\\me\\AppData\\Local\\Sunroom\\renderer";
    Reason why = Reason.of("notInstalled", "No renderer found: " + path + " does not exist (the install folder)",
        path, "the install folder");
    onEdt(controller::open);
    renderer.hello.completeExceptionally(new RendererUnavailableException(why));
    settle();

    ViewState state = state();
    assertFalse(state.renderEnabled());
    assertEquals(label("GPU_PHOTO.noRenderer"), state.deviceLine());
    assertTrue(state.error());
    assertEquals(format("GPU_PHOTO.unavailable", format("GPU_PHOTO.why.notInstalled", path, "the install folder")),
        state.message());
    assertFalse(state.message().contains("Exception"), "no stack trace: " + state.message());

    onEdt(() -> controller.render(320, 240, "draft", false));
    settle();
    assertEquals(0, export.calls, "render() does nothing without a renderer");
    assertTrue(renderer.renders.isEmpty());
  }

  // ---- readiness: the GPU before any download, the install offered (AC-04-2, AC-23-2, BL-232, BL-233) ----

  @Test
  @Tag("AC-04-2")
  void AC_04_2_withNoRendererTheGpuIsCheckedThenTheInstallIsOfferedWithItsSize() throws Exception {
    renderer.command = notInstalled();
    onEdt(controller::open);

    ViewState checking = state();
    assertEquals(label("RENDERER_SETUP.checking"), checking.deviceLine());
    assertNull(checking.message());
    assertFalse(checking.renderEnabled());
    assertEquals(Offer.NONE, checking.offer());

    settle();

    ViewState state = state();
    assertEquals(1, installs.smiRuns.get(), "the GPU was checked");
    assertEquals(0, renderer.helloCount(), "no renderer to start");
    assertEquals(label("GPU_PHOTO.noRenderer"), state.deviceLine());
    assertEquals(format("RENDERER_SETUP.noRenderer", "167", "360"), state.message(), "BL-233: the pin's figures");
    assertFalse(state.error(), "a first run is no failure");
    assertFalse(state.renderEnabled());
    assertEquals(Offer.INSTALL, state.offer());
    assertEquals("Render", state.renderLabel());
  }

  @Test
  @Tag("AC-04-2")
  void AC_04_2_noNvidiaGpuOffersNoInstallButSh3dPhoto() throws Exception {
    renderer.command = notInstalled();
    installs.smiSays(6, "No devices were found");
    onEdt(controller::open);
    settle();

    ViewState state = state();
    assertEquals(label("GPU_PHOTO.noRenderer"), state.deviceLine());
    assertEquals(format("RENDERER_SETUP.noNvidiaGpu", "No devices were found") + "\n" + label("GPU_PHOTO.noGpu"),
        state.message());
    assertTrue(state.message().contains("SH3D photo"), "SunFlow is offered: " + state.message());
    assertTrue(state.error());
    assertFalse(state.renderEnabled());
    assertEquals(Offer.NONE, state.offer(), "nothing to download for a PC that cannot run it");
  }

  @Test
  @Tag("AC-04-2")
  void AC_04_2_aDriverBelowTheFloorOffersNoInstall() throws Exception {
    renderer.command = notInstalled();
    installs.smiSays(0, GPU + ", 566.36, 8192");
    onEdt(controller::open);
    settle();

    ViewState state = state();
    assertEquals(format("RENDERER_SETUP.driverTooOld", "566.36", "570.65") + "\n" + label("GPU_PHOTO.noGpu"),
        state.message());
    assertTrue(state.error());
    assertFalse(state.renderEnabled());
    assertEquals(Offer.NONE, state.offer());
  }

  @Test
  void aGpuThatCannotBeCheckedIsOfferedTheInstallWithTheUncheckedLine() throws Exception {
    renderer.command = notInstalled();
    installs.smiTimesOut();
    onEdt(controller::open);
    settle();

    ViewState state = state();
    assertEquals(format("RENDERER_SETUP.gpuUnchecked", "nvidia-smi did not finish within 10000 ms") + "\n"
        + format("RENDERER_SETUP.noRenderer", "167", "360"), state.message());
    assertFalse(state.error());
    assertFalse(state.renderEnabled());
    assertEquals(Offer.INSTALL, state.offer());
  }

  @Test
  @Tag("AC-23-2")
  void AC_23_2_anOlderRendererIsOfferedTheInstall() throws Exception {
    renderer.command = installFolder();
    open(controller, hello("0.14.0", "621.01"));

    ViewState state = state();
    assertEquals(GPU + DOT + "8 GB" + DOT + "driver 621.01" + DOT + "LuxCore 2.10.1" + DOT + "OptiX",
        state.deviceLine(), "the GPU is still named");
    assertEquals(format("RENDERER_SETUP.olderRenderer", "0.8.0", "0.15.0", "0.14.0") + "\n"
        + format("RENDERER_SETUP.noRenderer", "167", "360"), state.message());
    assertFalse(state.error());
    assertFalse(state.renderEnabled());
    assertEquals(Offer.INSTALL, state.offer());
    assertEquals(0, installs.smiRuns.get(), "with a renderer installed, its hello decides");
  }

  @Test
  void aTooOldDeveloperRendererIsRefusedWithNoOffer() throws Exception {
    renderer.command = RendererCommand.of(RendererCommand.Origin.PROPERTY, FOLDER,
        Collections.singletonList("python"));
    open(controller, hello("0.14.0", "621.01"));

    assertEquals(format("GPU_PHOTO.rendererTooOld", "0.14.0", "0.15.0"), state().message());
    assertFalse(state().message().contains("restart"), state().message());
    assertTrue(state().error());
    assertFalse(state().renderEnabled());
    assertEquals(Offer.NONE, state().offer(), "a developer's renderer is never replaced");
  }

  @Test
  void aRendererThatWillNotStartIsOfferedTheReinstall() throws Exception {
    renderer.command = installFolder();
    Reason why = Reason.of("exitedBeforeHello", "The renderer exited with code 1 before its hello", "1");
    onEdt(controller::open);
    renderer.hello.completeExceptionally(new RendererUnavailableException(why));
    settle();

    ViewState state = state();
    assertEquals(label("GPU_PHOTO.noRenderer"), state.deviceLine());
    assertEquals(format("RENDERER_SETUP.wontStart", FOLDER.toString(), format("GPU_PHOTO.why.exitedBeforeHello",
        "1")), state.message());
    assertTrue(state.error());
    assertFalse(state.renderEnabled());
    assertEquals(Offer.REINSTALL, state.offer());
  }

  @Test
  void aSystemWithNoRendererBuiltForItIsUnsupported() throws Exception {
    renderer.command = notInstalled();
    TestSetup elsewhere = new TestSetup(renderer, temp, null);
    controller = newController(home, view, ExportConfig.load(), elsewhere);
    onEdt(controller::open);
    settle();

    ViewState state = state();
    assertEquals(label("RENDERER_SETUP.unsupported"), state.message());
    assertTrue(state.error());
    assertFalse(state.renderEnabled());
    assertEquals(Offer.NONE, state.offer());
    assertEquals(0, elsewhere.smiRuns.get(), "no GPU check for a system no zip is built for");
  }

  @Test
  @Tag("AC-04-2")
  void AC_04_2_aHelloWithNoGpuIsNoUsableGpu() throws Exception {
    open(controller, noGpuHello());

    ViewState state = state();
    assertFalse(state.gpu());
    assertEquals(label("GPU_PHOTO.noRenderer"), state.deviceLine(), "no CPU device line");
    assertEquals(format("RENDERER_SETUP.noNvidiaGpu", "no CUDA GPU found: renders use the CPU") + "\n"
        + label("GPU_PHOTO.noGpu"), state.message());
    assertTrue(state.error());
    assertFalse(state.renderEnabled(), "no render on the CPU");
    assertEquals(Offer.NONE, state.offer());
  }

  @Test
  void aHelloWhoseDriverIsBelowTheFloorIsNoUsableGpu() throws Exception {
    open(controller, hello("0.15.0", "566.36"));

    ViewState state = state();
    assertTrue(state.deviceLine().contains("driver 566.36"), state.deviceLine());
    assertEquals(format("RENDERER_SETUP.driverTooOld", "566.36", "570.65") + "\n" + label("GPU_PHOTO.noGpu"),
        state.message());
    assertFalse(state.renderEnabled());
    assertEquals(Offer.NONE, state.offer());
  }

  @Test
  @Tag("BL-232")
  void render_on_cpu_is_gone() throws Exception {
    for (Hello each : Arrays.asList(gpuHello(), noGpuHello(), hello("0.14.0", "621.01"), hello("0.15.0", "566.36"))) {
      renderer.hello = new CompletableFuture<Hello>();
      RecordingView shown = newView();
      GpuPhotoController opened = newController(home, shown);
      onEdt(opened::open);
      renderer.hello.complete(each);
      settle();
      assertEquals("Render", shown.last().renderLabel(), "hello " + each.renderer() + ", GPU " + each.gpuAvailable());
      onEdt(opened::close);
    }
    assertFalse(labels.containsKey("GPU_PHOTO.renderOnCpu"), "the label is gone");

    renderer.hello = new CompletableFuture<Hello>();
    open(controller, gpuHello());
    ScriptedRenderer.Sent sent = render();
    assertEquals("gpu", sent.request.device(), "the request asks for the GPU");
    assertEquals("gpu", export.options.device(), "and so does the package");
  }

  @Test
  void aDriverTooOldForTheRendererTurnsRenderOff() throws Exception {
    open(controller, gpuHello());
    render();

    renderer.finish(JobOutcome.ofError(new RendererError(RendererError.DRIVER_TOO_OLD, RendererError.DRIVER_TOO_OLD,
        "CUDA_ERROR_UNSUPPORTED_PTX_VERSION")));
    settle();

    ViewState state = state();
    assertEquals(label("RENDERER_SETUP.driverTooOldRenderer"), state.message());
    assertTrue(state.error());
    assertFalse(state.renderEnabled(), "no usable GPU any more");
    assertEquals(Offer.NONE, state.offer());
  }

  @Test
  void noDeviceFromARenderTurnsRenderOff() throws Exception {
    open(controller, gpuHello());
    render();

    renderer.finish(JobOutcome.ofError(new RendererError(RendererError.NO_DEVICE, RendererError.NO_DEVICE,
        "the renderer's words")));
    settle();

    ViewState state = state();
    assertEquals(format("GPU_PHOTO.error.noDevice", "the renderer's words"), state.message());
    assertTrue(state.error());
    assertFalse(state.renderEnabled());
    assertEquals(Offer.NONE, state.offer());
  }

  @Test
  @Tag("BL-032")
  void BL_032_anInstallShowsInstallingAndItsEndBringsTheNewRendererWithoutANewController() throws Exception {
    renderer.command = installFolder();
    open(controller, hello("0.14.0", "621.01"));
    assertEquals(Offer.INSTALL, state().offer());
    int refreshes = renderer.refreshCount();
    int hellos = renderer.helloCount();

    installs.startInstall();   // Install renderer…, from this window or another
    settle();

    ViewState installing = state();
    assertEquals(label("RENDERER_SETUP.installing"), installing.deviceLine());
    assertNull(installing.message());
    assertFalse(installing.error());
    assertFalse(installing.renderEnabled());
    assertEquals(Offer.NONE, installing.offer());
    onEdt(() -> controller.render(320, 240, "draft", false));
    settle();
    assertEquals(0, export.calls, "no render while the renderer is installed");

    renderer.command = installFolder();
    renderer.hello = new CompletableFuture<Hello>();   // the new renderer's process
    installs.finishInstall();
    settle();

    assertEquals(label("RENDERER_SETUP.checking"), state().deviceLine(), "checked again at once");
    assertTrue(renderer.refreshCount() > refreshes, "the renderer was looked for again");
    assertEquals(hellos + 1, renderer.helloCount(), "a new hello was asked");
    renderer.hello.complete(gpuHello());
    settle();

    ViewState ready = state();
    assertTrue(ready.renderEnabled(), "READY, in the same window: " + ready);
    assertEquals(Offer.NONE, ready.offer());
    assertNull(ready.message());
    assertTrue(ready.deviceLine().startsWith(GPU), ready.deviceLine());
    render();
  }

  @Test
  void aWindowOpenedDuringAnInstallShowsInstallingAndChecksWhenItEnds() throws Exception {
    renderer.command = notInstalled();
    installs.startInstall();
    onEdt(controller::open);
    settle();

    assertEquals(label("RENDERER_SETUP.installing"), state().deviceLine());
    assertFalse(state().renderEnabled());
    assertEquals(0, installs.smiRuns.get(), "nothing is looked at while the install runs");
    assertEquals(0, renderer.refreshCount());
    assertEquals(0, renderer.helloCount());

    renderer.command = installFolder();
    renderer.hello.complete(gpuHello());
    installs.finishInstall();
    settle();

    assertTrue(state().renderEnabled());
    assertEquals(1, renderer.refreshCount());
  }

  @Test
  void theGpuCheckRunsOnTheWorkerNeverOnTheEventThread() throws Exception {
    renderer.command = notInstalled();
    onEdt(controller::open);
    runUi();
    assertEquals(0, installs.smiRuns.get(), "open() and the event thread leave it to the worker");

    runWorker();
    assertEquals(1, installs.smiRuns.get());
    assertFalse(installs.smiRanOnTheEventThread);
    settle();
    assertEquals(Offer.INSTALL, state().offer());
  }

  @Test
  void aClosedWindowNoLongerFollowsInstalls() throws Exception {
    renderer.command = notInstalled();
    onEdt(controller::open);
    settle();
    int shown = view.states.size();

    onEdt(controller::close);
    installs.startInstall();
    installs.finishInstall();
    settle();

    assertEquals(shown, view.states.size(), "nothing shown after close");
    assertEquals(1, installs.smiRuns.get(), "nor checked again");
  }

  // ---- the support file's facts (R7) ----

  @Test
  void supportFactsSayNotStartedBeforeAHello() throws Exception {
    onEdt(controller::open);

    Map<String, String> facts = supportFacts();

    assertEquals(Arrays.asList("plugin", "renderer", "luxcore", "sh3d", "java", "os"),
        new ArrayList<String>(facts.keySet()), "the keys, in the order about.txt lists them");
    assertEquals("0.3.0", facts.get("plugin"));
    assertEquals("not started", facts.get("renderer"));
    assertEquals("not started", facts.get("luxcore"));
    assertEquals("7.6.1", facts.get("sh3d"));
    assertEquals(System.getProperty("java.version") + " (" + System.getProperty("java.vendor") + ")",
        facts.get("java"));
    assertEquals(System.getProperty("os.name") + " " + System.getProperty("os.version") + " ("
        + System.getProperty("os.arch") + ")", facts.get("os"));
  }

  @Test
  void supportFactsNameTheRendererAndLuxCoreOfTheHello() throws Exception {
    open(controller, gpuHello());

    Map<String, String> facts = supportFacts();

    assertEquals("0.15.0", facts.get("renderer"));
    assertEquals("2.10.1", facts.get("luxcore"));
  }

  @Test
  void theSupportFileAboutLinesHoldTheDeviceLineTheStatusAndTheMessageShown() throws Exception {
    onEdt(controller::open);
    renderer.hello.completeExceptionally(new RendererUnavailableException(
        Reason.of("noHello", "The renderer sent no hello within 60 s", "60 s")));
    settle();

    Map<String, String> about = GpuPhotoDialog.supportAbout(supportFacts(), state());

    assertEquals("not started", about.get("renderer"), "the renderer never said hello");
    assertEquals(label("GPU_PHOTO.noRenderer"), about.get("device"));
    assertEquals(format("GPU_PHOTO.unavailable", format("GPU_PHOTO.why.noHello", "60 s")).replace("\n", " | "),
        about.get("message"), "the message as one line");
    assertFalse(about.containsKey("status"), "a blank status is left out");
    List<String> keys = new ArrayList<String>(about.keySet());
    assertEquals(Arrays.asList("plugin", "renderer", "luxcore", "sh3d", "java", "os", "device", "message"), keys);
  }

  @Test
  void aMessageOfSeveralLinesStaysOneLineInAbout() throws Exception {
    open(controller, gpuHello());
    ViewState state = state();

    Map<String, String> about = GpuPhotoDialog.supportAbout(supportFacts(),
        withMessage(state, "first\r\nsecond\n  third"));

    assertEquals("first | second | third", about.get("message"));
    assertFalse(GpuPhotoDialog.supportAbout(supportFacts(), null).containsKey("device"), "no state shown yet");
  }

  // ---- the status line and the elapsed time (AC-04-3, R-P3) ----

  @Test
  void aRenderStartsWithTheExportAndOnlyStopIsOffered() throws Exception {
    open(controller, gpuHello());

    onEdt(() -> controller.render(320, 240, "draft", false));

    ViewState state = state();
    assertEquals(format("GPU_PHOTO.exporting", "0:00"), state.statusLine());
    assertEquals(-1, state.progress(), "indeterminate");
    assertEquals("0:00", state.elapsed());
    assertFalse(state.renderEnabled());
    assertTrue(state.stopEnabled());
    assertFalse(state.saveEnabled());
  }

  @Test
  @Tag("AC-04-3")
  void AC_04_3_preparingGpuShowsElapsed() throws Exception {
    open(controller, gpuHello());
    render();
    renderer.status(Status.PREPARING_GPU);
    settle();

    clock.addAndGet(65 * SECOND);
    onEdt(controller::tick);

    assertTrue(label("GPU_PHOTO.preparing").startsWith("Preparing GPU"));
    assertEquals(format("GPU_PHOTO.preparing", "1:05"), state().statusLine());
    assertEquals("1:05", state().elapsed());
    assertEquals(-1, state().progress());
    assertTrue(state().stopEnabled(), "a stop during preparing-gpu is the client's kill rule (protocol 8.4)");
  }

  @Test
  void loadingShowsElapsedFromTheMomentRenderWasClicked() throws Exception {
    open(controller, gpuHello());
    render();
    renderer.status(Status.LOADING);
    settle();

    clock.addAndGet(3 * SECOND);
    onEdt(controller::tick);

    assertEquals(format("GPU_PHOTO.loading", "0:03"), state().statusLine());
    assertEquals("0:03", state().elapsed());
  }

  @Test
  @Tag("AC-40-2")
  void AC_40_2_aReusedSceneShowsUsingTheLoadedHome() throws Exception {
    open(controller, gpuHello());
    render();
    renderer.status(Status.REUSING);
    settle();

    clock.addAndGet(3 * SECOND);
    onEdt(controller::tick);

    assertTrue(label("GPU_PHOTO.reusing").startsWith("Using the loaded home"));
    assertEquals(format("GPU_PHOTO.reusing", "0:03"), state().statusLine());
    assertEquals("0:03", state().elapsed(), "the clock runs from the click, as for loading");
    assertEquals(-1, state().progress(), "indeterminate until the first preview");
    assertTrue(state().stopEnabled());
  }

  // ---- a job that ends before any status (the renderer sends none until it has read the package) ----

  @Test
  @Tag("AC-07-1")
  void AC_07_1_aStopBeforeAnyStatusEndsAsStoppedAndRenderIsOfferedAgain() throws Exception {
    open(controller, gpuHello());
    ScriptedRenderer.Sent sent = render();
    onEdt(controller::stop);
    assertEquals(1, sent.stops);
    Path png = writePng(sent.request.job().resolve("final.png"), BLUE); // black in reality: never shown

    clock.addAndGet(2 * SECOND);
    // The renderer was stopped before it had read the package: this done is the job's first message.
    renderer.finish(JobOutcome.ofDone(ScriptedRenderer.done(png, true, 0, Collections.<String>emptyList())));
    settle();

    ViewState state = state();
    assertEquals(format("GPU_PHOTO.stopped", "0:02"), state.statusLine());
    assertFalse(state.error());
    assertNull(state.message());
    assertNull(state.image());
    assertFalse(state.saveEnabled());
    assertTrue(state.renderEnabled());
    assertFalse(state.stopEnabled());
    assertEquals(0, state.progress());
  }

  // ---- previews (AC-06-1) ----

  @Test
  @Tag("AC-06-1")
  void AC_06_1_frameShowsProgressElapsedAndSamples() throws Exception {
    open(controller, gpuHello());
    ScriptedRenderer.Sent sent = render();
    renderer.status(Status.RENDERING);
    settle();
    assertEquals(label("GPU_PHOTO.rendering"), state().statusLine());

    clock.addAndGet(12 * SECOND);
    writePng(sent.request.job().resolve("preview.png"), RED);
    renderer.frame(sent.request.job().resolve("preview.png"), 1, 30, 64, 47);
    runUi();
    assertNull(imageOnEdt(), "the preview is decoded on the worker, not on the event thread");
    assertFalse(workerQueue.isEmpty());
    settle();

    ViewState state = state();
    assertEquals(47, state.progress());
    assertEquals("0:12", state.elapsed());
    assertEquals("30/64", state.samples());
    assertNotNull(state.image());
    assertEquals(320, state.image().getWidth());
    assertEquals(RED, rgb(state.image()));
    assertSame(state.image(), imageOnEdt());
    assertTrue(state.stopEnabled());
    assertFalse(state.saveEnabled(), "Save waits for the end of the job");
  }

  @Test
  void aFrameWithoutASampleHaltShowsTheSamplesAlone() throws Exception {
    open(controller, gpuHello());
    ScriptedRenderer.Sent sent = render();

    frame(sent, 1, 30, 0, 12, RED);

    assertEquals("30", state().samples());
  }

  /** Ruling R-F1: LuxCore works in batches, so the count can pass the halt; the figure stops at the target. */
  @Test
  @Tag("AC-06-1")
  void AC_06_1_theSamplesFigureNeverExceedsTheTarget() throws Exception {
    open(controller, gpuHello());
    ScriptedRenderer.Sent sent = render();

    frame(sent, 1, 30, 64, 47, RED);
    assertEquals("30/64", state().samples());
    frame(sent, 2, 122, 16, 100, RED);
    assertEquals("16/16", state().samples(), "122 samples of a 16-sample halt");
    frame(sent, 3, 30, 0, 12, RED);
    assertEquals("30", state().samples(), "no sample halt: the count alone");

    frame(sent, 4, 122, 16, 100, RED);
    Path png = writePng(sent.request.job().resolve("final.png"), BLUE);
    renderer.finish(JobOutcome.ofDone(ScriptedRenderer.done(png, false, 122, Collections.<String>emptyList())));
    settle();
    assertEquals("16/16", state().samples(), "the done job too");
  }

  @Test
  void anOlderFrameNeverReplacesANewerOne() throws Exception {
    open(controller, gpuHello());
    ScriptedRenderer.Sent sent = render();
    Path preview = sent.request.job().resolve("preview.png");
    writePng(preview, BLUE);
    renderer.frame(preview, 2, 20, 64, 30);
    runWorker();
    writePng(preview, RED);
    renderer.frame(preview, 1, 10, 64, 15); // decoded after frame 2, as a pool of workers could
    settle();

    assertEquals(BLUE, rgb(state().image()));
    assertEquals(30, state().progress());
    assertEquals("20/64", state().samples());
  }

  // ---- the end of a job (AC-07-1, AC-09-1, AC-09-2, R-T4a) ----

  @Test
  void aJobThatRunsToItsHaltShowsTheFinalImage() throws Exception {
    open(controller, gpuHello());
    ScriptedRenderer.Sent sent = render();
    frame(sent, 1, 8, 16, 50, RED);
    Path png = writePng(sent.request.job().resolve("final.png"), BLUE);
    clock.addAndGet(20 * SECOND);

    renderer.finish(JobOutcome.ofDone(ScriptedRenderer.done(png, false, 16,
        Collections.singletonList("the scene has no light source: the image is black"))));
    runUi();
    assertEquals(RED, rgb(imageOnEdt()), "final.png is read on the worker, not on the event thread");
    assertFalse(state().renderEnabled(), "not before the final image is in");
    settle();

    ViewState state = state();
    assertEquals(BLUE, rgb(state.image()));
    assertEquals(BLUE, rgb(imageOnEdt()));
    assertEquals(100, state.progress());
    assertEquals("16/16", state.samples());
    assertEquals(format("GPU_PHOTO.done", "0:20"), state.statusLine());
    assertEquals("0:20", state.elapsed());
    assertTrue(state.message().contains("the scene has no light source: the image is black"), state.message());
    assertFalse(state.error());
    assertTrue(state.saveEnabled());
    assertTrue(state.renderEnabled());
    assertFalse(state.stopEnabled());
  }

  @Test
  @Tag("AC-07-1")
  void AC_07_1_stopKeepsTheLastPreview() throws Exception {
    open(controller, gpuHello());
    ScriptedRenderer.Sent sent = render();
    renderer.status(Status.RENDERING);
    frame(sent, 1, 8, 64, 12, RED);

    onEdt(controller::stop);

    assertEquals(1, sent.stops);
    assertEquals(label("GPU_PHOTO.stopping"), state().statusLine());
    assertFalse(state().stopEnabled());
    assertFalse(state().renderEnabled());

    Path png = writePng(sent.request.job().resolve("final.png"), BLUE); // the stopped film: not loaded
    clock.addAndGet(3 * SECOND);
    renderer.finish(JobOutcome.ofDone(ScriptedRenderer.done(png, true, 8,
        Collections.singletonList("stopped: not denoised"))));
    settle();

    ViewState state = state();
    assertEquals(RED, rgb(state.image()), "the last preview stays");
    assertEquals(RED, rgb(imageOnEdt()));
    assertEquals(png, savedImageOnEdt(), "Save writes the stopped image the renderer wrote (spec 5.1, BL-030)");
    assertTrue(state.saveEnabled());
    assertTrue(state.renderEnabled());
    assertFalse(state.stopEnabled());
    assertEquals(12, state.progress());
    assertEquals(format("GPU_PHOTO.stopped", "0:03"), state.statusLine());
    assertTrue(state.message().contains("stopped: not denoised"), state.message());
    assertFalse(state.error());

    clock.addAndGet(10 * SECOND);
    onEdt(controller::tick);
    onEdt(controller::stop);
    assertEquals("0:03", state().elapsed(), "the elapsed time stops with the job");
    assertEquals(1, sent.stops, "a stop after the end sends nothing");
  }

  @Test
  @Tag("AC-07-1")
  void AC_07_1_aStopTheRendererDidNotHonourInTimeAlsoKeepsTheLastPreview() throws Exception {
    open(controller, gpuHello());
    ScriptedRenderer.Sent sent = render();
    frame(sent, 1, 8, 64, 12, RED);
    onEdt(controller::stop);

    renderer.finish(JobOutcome.stopTimeout(1));
    settle();

    ViewState state = state();
    assertEquals(RED, rgb(state.image()));
    assertTrue(state.saveEnabled());
    assertTrue(state.renderEnabled());
    assertEquals(format("GPU_PHOTO.stopped", "0:00"), state.statusLine());
    assertEquals(label("GPU_PHOTO.stopTimeout"), state.message());
    assertFalse(state.error());
  }

  @Test
  @Tag("AC-07-1")
  void AC_07_1_aStopBeforeTheFirstPreviewLeavesNothingToSave() throws Exception {
    open(controller, gpuHello());
    ScriptedRenderer.Sent sent = render();
    renderer.status(Status.LOADING);
    settle();
    onEdt(controller::stop);
    Path png = writePng(sent.request.job().resolve("final.png"), BLUE); // black in reality: never shown

    renderer.finish(JobOutcome.ofDone(ScriptedRenderer.done(png, true, 0,
        Collections.singletonList("stopped: not denoised"))));
    settle();

    assertNull(state().image());
    assertNull(imageOnEdt());
    assertFalse(state().saveEnabled());
    assertTrue(state().renderEnabled());
    assertEquals(0, state().progress());
  }

  @Test
  @Tag("AC-07-1")
  void AC_07_1_aPreviewStillBeingDecodedWhenTheStoppedJobEndsIsNotShown() throws Exception {
    open(controller, gpuHello());
    ScriptedRenderer.Sent sent = render();
    onEdt(controller::stop);
    Path preview = writePng(sent.request.job().resolve("preview.png"), RED);
    renderer.frame(preview, 1, 1, 64, 1); // its decoding waits on the worker
    renderer.finish(JobOutcome.ofDone(ScriptedRenderer.done(sent.request.job().resolve("final.png"), true, 1,
        Collections.<String>emptyList())));
    runUi();

    settle();

    assertNull(state().image(), "the job ended before this preview was decoded");
    assertFalse(state().saveEnabled());
  }

  @Test
  @Tag("AC-09-1")
  void AC_09_1_crashShowsAMessageAndLeavesTheHomeAlone() throws Exception {
    boolean modified = home.isModified();
    open(controller, gpuHello());
    ScriptedRenderer.Sent sent = render();
    renderer.status(Status.RENDERING);
    frame(sent, 1, 8, 64, 12, RED);

    renderer.finish(JobOutcome.crashed(1));
    settle();

    ViewState state = state();
    assertTrue(state.error());
    assertEquals(label("GPU_PHOTO.crashed"), state.message());
    assertTrue(state.message().contains("unchanged"), "says the home is unchanged: " + state.message());
    assertTrue(state.renderEnabled(), "SH3D stays usable: Render again");
    assertFalse(state.stopEnabled());
    assertEquals(format("GPU_PHOTO.failed", "0:00"), state.statusLine());
    assertEquals(modified, home.isModified(), "the home is unchanged");
    assertEquals(1, home.getWalls().size());
    assertSame(wall, home.getWalls().iterator().next());
    assertEquals(500, wall.getXEnd(), 0f);

    render();
    assertEquals(2, renderer.renders.size(), "the next render is sent");
  }

  @Test
  @Tag("AC-09-2")
  void AC_09_2_outOfMemoryShowsAClearMessage() throws Exception {
    open(controller, gpuHello());
    render();
    renderer.status(Status.LOADING);

    renderer.finish(JobOutcome.ofError(new RendererError(RendererError.OUT_OF_MEMORY, RendererError.OUT_OF_MEMORY,
        "CUDA_ERROR_OUT_OF_MEMORY: out of memory while allocating 512 MB")));
    settle();

    ViewState state = state();
    assertTrue(state.error());
    assertEquals(label("GPU_PHOTO.outOfMemory"), state.message());
    assertTrue(state.message().contains("GPU ran out of memory"), state.message());
    assertTrue(state.message().contains("smaller size"), state.message());
    assertFalse(state.message().contains("Draft"), state.message());
    assertTrue(state.renderEnabled());
  }

  @Test
  @Tag("AC-09-2")
  void gpuAndHostOutOfMemoryHaveTheirOwnSentences() throws Exception {
    assertEquals("The GPU ran out of memory. Close programs that use the GPU, or try a smaller size.",
        label("GPU_PHOTO.outOfMemory"));
    assertEquals("This PC ran out of memory for this render. Close other programs, or try a smaller size.",
        label("GPU_PHOTO.outOfMemoryHost"));
    open(controller, gpuHello());
    // A memory this plugin does not know is taken for the GPU's.
    for (String memory : Arrays.asList("gpu", "host", "something-new")) {
      render();
      renderer.finish(JobOutcome.ofError(new RendererError(RendererError.OUT_OF_MEMORY, RendererError.OUT_OF_MEMORY,
          "out of memory", null, null, null, null, null, memory)));
      settle();
      assertEquals(label("host".equals(memory) ? "GPU_PHOTO.outOfMemoryHost" : "GPU_PHOTO.outOfMemory"),
          state().message(), memory);
      assertTrue(state().error());
      assertTrue(state().renderEnabled());
    }
  }

  @Test
  @Tag("AC-09-2")
  void tooLargeShowsItsSentenceAndRenderComesBack() throws Exception {
    open(controller, gpuHello());
    render();

    renderer.finish(JobOutcome.ofError(tooLarge("image", new int[] {3072, 2304})));
    settle();

    ViewState state = state();
    assertEquals("Not enough free GPU memory for this size: it needs about 5.2 GB and 3.9 GB is free (other programs "
        + "are using 4.1 GB). Close programs that use the GPU, or try 3072 \u00d7 2304 or smaller.", state.message());
    assertTrue(state.error());
    assertNull(state.image(), "nothing rendered");
    assertEquals(format("GPU_PHOTO.failed", "0:00"), state.statusLine());
    assertTrue(state.renderEnabled());
    assertFalse(state.stopEnabled());
    render();
    assertEquals(2, renderer.renders.size(), "Render works again");
  }

  @Test
  @Tag("AC-09-2")
  void tooLargeForTheHomeNamesNoSize() throws Exception {
    String expected = "Not enough free GPU memory for this home, even with its textures shrunk: it needs about 5.2 GB "
        + "and 3.9 GB is free (other programs are using 4.1 GB). Close programs that use the GPU.";
    open(controller, gpuHello());
    // part home, and an image refusal that has no size to name
    for (RendererError error : Arrays.asList(tooLarge("home", null), tooLarge("home", new int[] {640, 480}),
        tooLarge("image", null))) {
      render();
      renderer.finish(JobOutcome.ofError(error));
      settle();
      assertEquals(expected, state().message(), error.part());
      assertTrue(state().renderEnabled());
    }
  }

  @Test
  @Tag("AC-22-1")
  void texturesReducedIsOnTheDoneLine() throws Exception {
    String shrunk = "Some textures were shrunk to fit in GPU memory (12 of 48; the largest from 8192 to 2048 px).";
    open(controller, gpuHello());
    ScriptedRenderer.Sent sent = render();
    Path png = writePng(sent.request.job().resolve("final.png"), BLUE);
    renderer.finish(JobOutcome.ofDone(ScriptedRenderer.done(png, false, 16, Collections.<String>emptyList(),
        new TexturesReduced(12, 48, 8192, 2048, 3000))));
    settle();
    assertEquals(shrunk, state().message());
    assertFalse(state().error());

    ScriptedRenderer.Sent second = render();
    renderer.finish(JobOutcome.ofDone(ScriptedRenderer.done(writePng(second.request.job().resolve("final.png"), BLUE),
        false, 16, Collections.singletonList("a note"), new TexturesReduced(12, 48, 8192, 2048, 3000))));
    settle();
    assertEquals(shrunk + "\n" + format("GPU_PHOTO.notes", "a note"), state().message(), "beside the notes");

    ScriptedRenderer.Sent third = render();
    frame(third, 1, 8, 64, 12, RED);
    onEdt(controller::stop);
    renderer.finish(JobOutcome.ofDone(ScriptedRenderer.done(third.request.job().resolve("final.png"), true, 8,
        Collections.<String>emptyList(), new TexturesReduced(12, 48, 8192, 2048, 3000))));
    settle();
    assertEquals(shrunk, state().message(), "a stopped image was rendered with them shrunk too");
  }

  @Test
  @Tag("AC-07-1")
  void finishingShowsFinishingAndTurnsStopOff() throws Exception {
    open(controller, gpuHello());
    ScriptedRenderer.Sent sent = render();
    renderer.status(Status.RENDERING);
    Path preview = writePng(sent.request.job().resolve("preview.png"), RED);
    renderer.frame(preview, 1, 64, 64, 99);   // still being decoded when finishing comes
    renderer.status(Status.FINISHING);
    runUi();

    assertEquals("Finishing\u2026", state().statusLine());
    assertFalse(state().stopEnabled());
    assertFalse(state().renderEnabled());

    settle();
    assertEquals(RED, rgb(state().image()), "the late preview is shown");
    assertEquals(label("GPU_PHOTO.finishing"), state().statusLine(), "and does not bring Rendering back");
    assertFalse(state().stopEnabled());
    onEdt(controller::stop);
    assertEquals(0, sent.stops);
    assertEquals(label("GPU_PHOTO.finishing"), state().statusLine());

    finish(sent, BLUE, 0.0);
    assertEquals(format("GPU_PHOTO.done", "0:00"), state().statusLine());
  }

  @Test
  @Tag("AC-07-1")
  void aStopOvertakenByFinishingShowsFinishing() throws Exception {
    open(controller, gpuHello());
    render();
    onEdt(controller::stop);
    renderer.status(Status.FINISHING);   // the renderer had reached its halt: it ignores the stop
    settle();

    assertEquals(label("GPU_PHOTO.finishing"), state().statusLine());
    assertFalse(state().stopEnabled());
  }

  @Test
  @Tag("AC-07-1")
  void aFinishTimeoutSaysDidNotFinish() throws Exception {
    open(controller, gpuHello());
    ScriptedRenderer.Sent sent = render();
    frame(sent, 1, 8, 64, 12, RED);
    onEdt(controller::stop);
    renderer.status(Status.STOPPING);

    renderer.finish(JobOutcome.finishTimeout(1));
    settle();

    ViewState state = state();
    assertEquals("The renderer did not finish in time, so it was closed. The next render starts it again.",
        state.message());
    assertEquals(format("GPU_PHOTO.stopped", "0:00"), state.statusLine());
    assertFalse(state.error());
    assertEquals(RED, rgb(state.image()), "the last preview stays");
    assertTrue(state.saveEnabled());
    assertTrue(state.renderEnabled());
  }

  /** Review Focus 5 of P3-3. */
  @Test
  @Tag("AC-07-1")
  void closingDuringFinishingDoesNotWaitAndTheNextRenderWaitsItsTurn() throws Exception {
    open(controller, gpuHello());
    ScriptedRenderer.Sent sent = render();
    renderer.status(Status.FINISHING);
    settle();

    onEdt(controller::close);
    RecordingView again = newView();
    GpuPhotoController reopened = newController(home, again);
    onEdt(reopened::open);
    settle();

    assertEquals(0, sent.stops, "nothing is sent to a finishing job: nothing is killed");
    assertEquals(HOME_NAME, again.last().busyElsewhere());
    assertEquals(format("GPU_PHOTO.busyElsewhere", HOME_NAME), again.last().statusLine());
    assertFalse(again.last().renderEnabled());
    onEdt(() -> reopened.render(320, 240, "draft", false));
    settle();
    assertEquals(1, renderer.renders.size(), "not before the old job's done");

    renderer.finish(JobOutcome.ofDone(ScriptedRenderer.done(writePng(sent.request.job().resolve("final.png"), BLUE),
        false, 16, Collections.<String>emptyList())));
    settle();
    assertTrue(again.last().renderEnabled());
    onEdt(() -> reopened.render(320, 240, "draft", false));
    settle();
    assertEquals(2, renderer.renders.size(), "then it renders");
    assertEquals(0, sent.stops);
    onEdt(reopened::close);
  }

  /** 5300 MiB needed, 4000 free, 4200 used by others: 5.2, 3.9 and 4.1 GB. */
  private static RendererError tooLarge(String part, int[] fits) {
    return new RendererError(RendererError.TOO_LARGE, RendererError.TOO_LARGE, "the job needs more", 5300, 4000,
        4200, fits, part, null);
  }

  @ParameterizedTest
  @ValueSource(strings = {"bad-scene", "internal", "busy", "bad-message", "something-new"})
  void eachRendererErrorCodeHasItsOwnText(String code) throws Exception {
    open(controller, gpuHello());
    render();

    renderer.finish(JobOutcome.ofError(new RendererError(code, code, "the renderer's words")));
    settle();

    String expected = "something-new".equals(code)
        ? format("GPU_PHOTO.error.unknown", code, "the renderer's words")
        : format("GPU_PHOTO.error." + camel(code), "the renderer's words");
    assertTrue(state().error());
    assertEquals(expected, state().message());
    assertTrue(state().message().endsWith("Details: the renderer's words"), state().message());
    assertEquals("something-new".equals(code), state().message().contains("unknown error"), state().message());
    assertTrue(state().renderEnabled());
  }

  // ---- the snapshot and the export (AC-05-3, plan ruling "Stop while exporting") ----

  @Test
  @Tag("AC-05-3")
  void AC_05_3_theRenderUsesTheSnapshotTakenAtRender() throws Exception {
    open(controller, gpuHello());
    onEdt(() -> controller.render(1024, 768, "standard", false));
    onEdt(() -> {
      wall.setXEnd(900);
      wall.setHeight(300f);
      home.addWall(new Wall(0, 0, 0, 400, 10, 250));
    });
    assertEquals(0, export.calls, "the export runs on the worker, later");

    settle();

    Home exported = export.snapshot.home();
    assertNotSame(home, exported);
    assertEquals(1, exported.getWalls().size(), "the wall added after render() is not in the snapshot");
    Wall copy = exported.getWalls().iterator().next();
    assertEquals(500, copy.getXEnd(), 0f, "the wall moved after render() is where it was");
    assertEquals(250, copy.getHeight(), 0f);
    assertFalse(export.ranOnEventThread, "the export runs off the event thread");

    ExportOptions options = export.options;
    assertEquals(1024, options.width());
    assertEquals(768, options.height());
    assertEquals("standard", options.preset());
    assertEquals("gpu", options.device(), "GPU only (BL-232)");
    assertTrue(options.denoise());
    assertEquals("7.6.1", options.applicationVersion());
    assertEquals("0.3.0", options.pluginVersion());
    assertEquals(HOME_NAME, options.homeName());

    ScriptedRenderer.Sent sent = renderer.last();
    assertEquals(export.folder, sent.request.job());
    assertTrue(sent.request.job().isAbsolute());
    assertEquals(jobsRoot, sent.request.job().getParent());
    assertTrue(sent.request.job().getFileName().toString().startsWith(HOME_NAME + "-"));
    assertTrue(Files.isRegularFile(sent.request.job().resolve(JobFolders.MARKER)));
    assertEquals(SCENE_JSON, sent.request.scene());
    assertEquals("standard", sent.request.preset());
    assertEquals("gpu", sent.request.device());
    assertEquals(Boolean.TRUE, sent.request.denoise());
    assertEquals(HOME_NAME, sent.owner);
  }

  @Test
  @Tag("AC-21-1")
  void aCustomRenderSendsNoPresetAndHandsItsTimeToTheExport() throws Exception {
    open(controller, gpuHello());

    onEdt(() -> controller.render(320, 240, ExportOptions.CUSTOM, 20, false));
    settle();
    ScriptedRenderer.Sent sent = renderer.last();

    assertNull(sent.request.preset(), "no preset: the renderer takes the halts from the package's quality block");
    assertEquals("gpu", sent.request.device());
    assertEquals(ExportOptions.CUSTOM, export.options.preset(), "the export is told custom (the package's quality)");
    assertEquals(20, export.options.customMinutes(), "and its time budget; haltTime_s 1200 is RenderJsonWriterTest's");
    assertNull(export.options.requestPreset());
  }

  @Test
  @Tag("AC-21-1")
  void aPresetRenderKeepsSendingItsPresetAndNoCustomMinutes() throws Exception {
    open(controller, gpuHello());

    onEdt(() -> controller.render(320, 240, "high", false));
    settle();

    assertEquals("high", renderer.last().request.preset());
    assertEquals(0, export.options.customMinutes());
  }

  @Test
  void withNoSampleTargetTheSamplesFigureIsTheCountAlone() throws Exception {
    open(controller, gpuHello());
    ScriptedRenderer.Sent sent = render();

    frame(sent, 1, 24, 0, 12, RED);

    assertEquals("24", state().samples());
  }

  @Test
  @Tag("AC-19-1")
  void AC_19_1_theCeilingBoxGoesIntoTheExportAndNeverIntoTheHome() throws Exception {
    open(controller, gpuHello());
    onEdt(() -> home.getEnvironment().setCeillingLightColor(0xD0D0D0));   // SH3D's option on (PR:302-303)

    onEdt(() -> controller.render(320, 240, "draft", false));   // the box off
    settle();
    finish(renderer.last(), RED, 0);

    assertFalse(export.options.ceilingLights(), "the box off: no ceiling lights in the export");
    assertEquals(0xD0D0D0, home.getEnvironment().getCeillingLightColor(), "the home keeps its own");
    assertEquals(0xD0D0D0, export.snapshot.home().getEnvironment().getCeillingLightColor(),
        "the snapshot is the home as it is");

    onEdt(() -> home.getEnvironment().setCeillingLightColor(0));   // SH3D's option off
    boolean modified = home.isModified();
    onEdt(() -> controller.render(320, 240, "draft", true));   // the box on
    settle();

    assertTrue(export.options.ceilingLights(), "the box on: ceiling lights in the export");
    assertEquals(0, home.getEnvironment().getCeillingLightColor(), "the home is not changed");
    assertEquals(0, export.snapshot.home().getEnvironment().getCeillingLightColor(),
        "the snapshot is the home as it is: the exporter gives it a colour for the export (SceneExporter)");
    assertEquals(modified, home.isModified());
  }

  @Test
  void stopDuringTheExportSendsNoRender() throws Exception {
    open(controller, gpuHello());
    onEdt(() -> controller.render(320, 240, "draft", false));

    onEdt(controller::stop);
    assertEquals(label("GPU_PHOTO.stopping"), state().statusLine());
    assertFalse(state().stopEnabled());
    settle();

    assertEquals(1, export.calls, "the export has no cancel hook: it runs to its end");
    assertTrue(renderer.renders.isEmpty(), "no render is sent");
    assertEquals(format("GPU_PHOTO.stopped", "0:00"), state().statusLine());
    assertTrue(state().renderEnabled());
    assertFalse(state().saveEnabled());
    assertNull(state().image());
  }

  @Test
  void aFailedExportShowsWhyAndRenderIsOfferedAgain() throws Exception {
    export.failure = new IOException("There is not enough space on the disk");
    open(controller, gpuHello());

    onEdt(() -> controller.render(320, 240, "draft", false));
    settle();

    assertTrue(renderer.renders.isEmpty());
    assertTrue(state().error());
    assertEquals(format("GPU_PHOTO.exportFailed", "There is not enough space on the disk"), state().message());
    assertEquals(format("GPU_PHOTO.failed", "0:00"), state().statusLine());
    assertTrue(state().renderEnabled());
  }

  @Test
  void anExportFailureIsASentenceWithItsMessageAfterDetails() throws Exception {
    export.failure = new IOException("There is not enough space on the disk");
    open(controller, gpuHello());

    onEdt(() -> controller.render(320, 240, "draft", false));
    settle();

    assertTrue(state().message().endsWith("Details: There is not enough space on the disk"), state().message());
    assertFalse(state().message().contains("IOException"), "the message, not Throwable.toString()");
  }

  @Test
  void anUnexpectedExportFailureGoesWithItsTraceIntoThePluginLog() throws Exception {
    String before = System.getProperty(SunroomFolders.SETTINGS_PROPERTY);
    System.setProperty(SunroomFolders.SETTINGS_PROPERTY, temp.resolve("settings").toString());
    try {
      export.unexpected = new IllegalStateException("the home has no rooms");
      open(controller, gpuHello());

      onEdt(() -> controller.render(320, 240, "draft", false));
      settle();
    } finally {
      if (before == null) {
        System.clearProperty(SunroomFolders.SETTINGS_PROPERTY);
      } else {
        System.setProperty(SunroomFolders.SETTINGS_PROPERTY, before);
      }
    }

    assertEquals(format("GPU_PHOTO.exportFailed", "the home has no rooms"), state().message());
    String log = new String(Files.readAllBytes(temp.resolve("settings").resolve(PluginLog.FILE_NAME)),
        StandardCharsets.UTF_8);
    assertTrue(log.contains("IllegalStateException: the home has no rooms"), log);
    assertTrue(log.contains("at sh3dgpu.ui.GpuPhotoControllerTest"), "the trace: " + log);
  }

  /** Spec 5.6: the details also go to the log. A disk problem is one line (context and message), not a trace. */
  @Test
  void anExportIoFailureIsOneLineInThePluginLogWithoutATrace() throws Exception {
    String before = System.getProperty(SunroomFolders.SETTINGS_PROPERTY);
    System.setProperty(SunroomFolders.SETTINGS_PROPERTY, temp.resolve("settings-io").toString());
    try {
      export.failure = new IOException("There is not enough space on the disk");
      open(controller, gpuHello());

      onEdt(() -> controller.render(320, 240, "draft", false));
      settle();
    } finally {
      if (before == null) {
        System.clearProperty(SunroomFolders.SETTINGS_PROPERTY);
      } else {
        System.setProperty(SunroomFolders.SETTINGS_PROPERTY, before);
      }
    }

    String log = new String(Files.readAllBytes(temp.resolve("settings-io").resolve(PluginLog.FILE_NAME)),
        StandardCharsets.UTF_8).trim();
    assertTrue(log.endsWith("GPU Photo could not export the home: There is not enough space on the disk"), log);
    assertEquals(1, log.split("\\R").length, "one line, no trace: " + log);
  }

  @Test
  void aRendererThatCannotStartForTheRenderDisablesRender() throws Exception {
    renderer.unavailableOnRender = new RendererUnavailableException(
        Reason.of("noHello", "The renderer sent no hello within 60 s", "60 s"));
    open(controller, gpuHello());

    onEdt(() -> controller.render(320, 240, "draft", false));
    settle();

    assertTrue(state().error());
    assertEquals(format("GPU_PHOTO.unavailable", format("GPU_PHOTO.why.noHello", "60 s")), state().message());
    assertFalse(state().renderEnabled());
    assertFalse(state().stopEnabled());
  }

  @Test
  void anUnavailableRendererShowsTheTranslatedReason() throws Exception {
    onEdt(controller::open);
    renderer.hello.completeExceptionally(new RendererUnavailableException(
        Reason.of("noHello", "The renderer sent no hello within 60 s", "60 s")));
    settle();

    assertTrue(state().error());
    assertEquals(format("GPU_PHOTO.unavailable", format("GPU_PHOTO.why.noHello", "60 s")), state().message());
  }

  @Test
  void aFailureThatIsNotTheRenderersOwnReasonIsAKeyedSentenceWithItsMessageAsTheDetail() throws Exception {
    onEdt(controller::open);
    renderer.hello.completeExceptionally(new IllegalStateException("the hello pipe broke"));
    settle();

    assertEquals(format("GPU_PHOTO.unavailable", format("GPU_PHOTO.why.failed", "the hello pipe broke")),
        state().message());
    String message = state().message();
    assertTrue(message.endsWith("Details: the hello pipe broke"), "outside text is last, after Details: " + message);
    assertTrue(message.indexOf("restart Sweet Home 3D") < message.indexOf("Reason:"),
        "the advice comes before the reason: " + message);
  }

  @Test
  void aStatusThatArrivesBeforeTheHandleIsShownAndAStopStillReachesTheJob() throws Exception {
    renderer.duringRender = listener -> listener.status(new Status(Status.LOADING, 0.0));
    open(controller, gpuHello());
    onEdt(() -> controller.render(320, 240, "draft", false));
    runWorker(); // the export, then render(): its status is posted before the handle

    runUi();
    assertEquals(format("GPU_PHOTO.loading", "0:00"), state().statusLine());
    onEdt(controller::stop);

    assertEquals(1, renderer.last().stops);
  }

  @Test
  void aStopClickedWhileTheRenderIsBeingSentReachesTheJobWhenItsHandleArrives() throws Exception {
    open(controller, gpuHello());
    onEdt(() -> controller.render(320, 240, "draft", false));
    runWorker(); // render() returned on the worker; the handle is not on the event thread yet

    onEdt(controller::stop);
    assertEquals(0, renderer.last().stops);
    runUi();

    assertEquals(1, renderer.last().stops);
  }

  // ---- a size that cannot fit (AC-09-3) ----

  @Test
  @Tag("AC-09-3")
  void AC_09_3_aSizeTooLargeIsRefusedWithAFittingSize() throws Exception {
    controller = newController(home, view, VramFitTest.synthetic());
    open(controller, hello4096());

    assertEquals(format("GPU_PHOTO.sizeTooLarge", "4.8", "4.0", "7280", "5460"), sizeProblem(8192, 6144));
    assertNull(sizeProblem(1024, 768), "a size that fits has no line");

    onEdt(() -> controller.render(8192, 6144, "draft", false));
    settle();
    assertEquals(0, export.calls, "render() does nothing");
    assertTrue(renderer.renders.isEmpty());
  }

  @Test
  @Tag("AC-09-3")
  void AC_09_3_aSizeNoneOfWhoseShapeFitsSaysSo() throws Exception {
    controller = newController(home, view, VramFitTest.synthetic()
        .withOverrides(Collections.singletonMap("memory.baseMB", "4000")));
    open(controller, hello4096());

    assertEquals(format("GPU_PHOTO.sizeNoneFits", "4.4", "4.0"), sizeProblem(1024, 768));
  }

  @Test
  @Tag("AC-09-3")
  void AC_09_3_theLensShapeIsChecked() throws Exception {
    controller = newController(home, view, VramFitTest.synthetic());
    open(controller, hello4096());
    assertNull(sizeProblem(10000, 100), "the Default lens renders the size asked for");

    home.getCamera().setLens(Camera.Lens.SPHERICAL);   // 10000 x 5000
    int[] panorama = VramFit.largestFitting(10000, 5000, 600, 80, 3635.2);
    assertEquals(format("GPU_PHOTO.sizeTooLarge", "4.8", "4.0", String.valueOf(panorama[0]),
        String.valueOf(panorama[1])), sizeProblem(10000, 100));

    home.getCamera().setLens(Camera.Lens.FISHEYE);   // 8192 x 8192
    int[] square = VramFit.largestFitting(8192, 8192, 600, 80, 3635.2);
    assertEquals(square[0], square[1]);
    assertEquals(format("GPU_PHOTO.sizeTooLarge", "6.0", "4.0", String.valueOf(square[0]), String.valueOf(square[1])),
        sizeProblem(8192, 100));
  }

  @Test
  void noLineBeforeHelloOrWithoutAGpu() throws Exception {
    controller = newController(home, view, VramFitTest.synthetic());
    onEdt(controller::open);
    assertNull(sizeProblem(16000, 16000), "no hello yet");

    renderer.hello.complete(new Hello(1, "0.15.0", "2.10.1", Collections.<Device>emptyList(), false,
        Collections.<String>emptyList()));
    settle();
    assertNull(sizeProblem(16000, 16000), "no GPU");
  }

  private String sizeProblem(int width, int height) throws Exception {
    String[] problem = new String[1];
    onEdt(() -> problem[0] = controller.sizeProblem(width, height));
    return problem[0];
  }

  private static Hello hello4096() {
    return new Hello(1, "0.15.0", "2.10.1", Collections.singletonList(new Device(GPU, 4096, "621.01")), true,
        Collections.<String>emptyList());
  }

  // ---- the home's name (R-T4b) ----

  @Test
  void aHomeNeverSavedIsCalledUntitledAndItsJobFolderHome() throws Exception {
    Home unsaved = new Home();
    unsaved.addWall(new Wall(0, 0, 500, 0, 10, 250));
    RecordingView otherView = newView();
    GpuPhotoController other = newController(unsaved, otherView);
    onEdt(controller::open);
    onEdt(other::open);
    renderer.hello.complete(gpuHello());
    settle();

    onEdt(() -> other.render(320, 240, "draft", false));
    settle();

    ScriptedRenderer.Sent sent = renderer.last();
    assertEquals(label("GPU_PHOTO.unsavedHome"), sent.owner);
    assertTrue(sent.request.job().getFileName().toString().startsWith("home-"), sent.request.job().toString());
    assertNull(export.options.homeName());
    assertEquals(format("GPU_PHOTO.busyElsewhere", label("GPU_PHOTO.unsavedHome")), state().statusLine());
  }

  // ---- closing (Review Focus 1) ----

  @Test
  void closeMidRenderStopsTheJobRemovesTheListenerAndNothingIsShownAfterwards() throws Exception {
    open(controller, gpuHello());
    ScriptedRenderer.Sent sent = render();
    renderer.status(Status.RENDERING);
    frame(sent, 1, 8, 64, 12, RED);
    assertEquals(1, renderer.busyListeners.size());
    int shown = view.states.size();

    onEdt(controller::close);

    assertEquals(1, sent.stops, "the job is stopped");
    assertTrue(renderer.busyListeners.isEmpty(), "the busy listener is removed");
    Path preview = writePng(sent.request.job().resolve("preview.png"), BLUE);
    renderer.frame(preview, 2, 16, 64, 25);
    renderer.finish(JobOutcome.ofDone(ScriptedRenderer.done(preview.resolveSibling("final.png"), true, 16,
        Collections.singletonList("stopped: not denoised"))));
    renderer.takeFor("Villa B");
    settle();
    clock.addAndGet(5 * SECOND);
    onEdt(controller::tick);
    onEdt(controller::stop);
    onEdt(() -> controller.render(320, 240, "draft", false));
    settle();

    assertEquals(shown, view.states.size(), "no view update after close()");
    assertEquals(1, renderer.renders.size());
    assertEquals(1, sent.stops);
  }

  @Test
  void closeDuringTheExportSendsNoRenderAndShowsNothing() throws Exception {
    open(controller, gpuHello());
    onEdt(() -> controller.render(320, 240, "draft", false));
    int shown = view.states.size();

    onEdt(controller::close);
    settle();

    assertEquals(1, export.calls);
    assertTrue(renderer.renders.isEmpty(), "no render is sent");
    assertEquals(shown, view.states.size());
  }

  @Test
  void closeWhileTheRenderIsBeingSentStopsTheJobWhenItsHandleArrives() throws Exception {
    open(controller, gpuHello());
    onEdt(() -> controller.render(320, 240, "draft", false));
    runWorker();
    int shown = view.states.size();

    onEdt(controller::close);
    settle();

    assertEquals(1, renderer.last().stops, "no job outlives its dialog");
    assertEquals(shown, view.states.size());
  }

  @Test
  void closeBeforeTheHelloShowsNothingWhenItComes() throws Exception {
    onEdt(controller::open);
    int shown = view.states.size();

    onEdt(controller::close);
    renderer.hello.complete(gpuHello());
    settle();

    assertEquals(shown, view.states.size());
  }

  // ---- two homes (Review Focus 2) ----

  @Test
  void whileAnotherHomeRendersRenderIsDisabledAndNamesItUntilItEnds() throws Exception {
    Home villa = new Home();
    villa.setName(temp.resolve("Villa B.sh3d").toString());
    RecordingView villaView = newView();
    GpuPhotoController villaController = newController(villa, villaView);
    onEdt(controller::open);
    onEdt(villaController::open);
    renderer.hello.complete(gpuHello());
    settle();

    ScriptedRenderer.Sent sent = render(); // home A: Maison d'été

    ViewState other = villaView.last();
    assertEquals(HOME_NAME, other.busyElsewhere());
    assertFalse(other.renderEnabled());
    assertEquals(format("GPU_PHOTO.busyElsewhere", HOME_NAME), other.statusLine());
    assertNull(state().busyElsewhere(), "a home's own job is not 'elsewhere'");
    onEdt(() -> villaController.render(320, 240, "draft", false));
    settle();
    assertEquals(1, renderer.renders.size(), "render() does nothing while another home renders");

    Path png = writePng(sent.request.job().resolve("final.png"), BLUE);
    renderer.finish(JobOutcome.ofDone(ScriptedRenderer.done(png, false, 16, Collections.<String>emptyList())));
    settle();

    assertNull(villaView.last().busyElsewhere());
    assertTrue(villaView.last().renderEnabled());
    assertEquals("", villaView.last().statusLine());
    onEdt(villaController::close);
  }

  @Test
  void aDialogOpenedWhileAnotherHomeRendersShowsItAtOnce() throws Exception {
    renderer.takeFor("Villa B");

    open(controller, gpuHello());

    assertEquals("Villa B", state().busyElsewhere());
    assertFalse(state().renderEnabled());
    renderer.free();
    settle();
    assertTrue(state().renderEnabled());
  }

  @Test
  void aRenderThatFindsTheRendererTakenShowsWhoHasIt() throws Exception {
    open(controller, gpuHello());
    renderer.takeSilentlyFor("Villa B"); // taken between the click and the worker's render()

    onEdt(() -> controller.render(320, 240, "draft", false));
    settle();

    assertTrue(renderer.renders.isEmpty());
    assertEquals("Villa B", state().busyElsewhere());
    assertFalse(state().renderEnabled());
    assertFalse(state().error());
    renderer.free();
    settle();
    assertNull(state().busyElsewhere());
    assertTrue(state().renderEnabled());
  }

  // ---- a worker that refuses tasks (a per-dialog executor shut down when its dialog closed) ----

  @Test
  void aRenderTheWorkerRefusesEndsWithAPlainMessageAndRenderIsOfferedAgain() throws Exception {
    open(controller, gpuHello());
    workerRefuses = true;

    onEdt(() -> controller.render(320, 240, "draft", false)); // must not throw on the event thread
    settle();

    ViewState state = state();
    assertEquals(0, export.calls);
    assertTrue(renderer.renders.isEmpty());
    assertTrue(state.error());
    assertEquals(label("GPU_PHOTO.notStarted"), state.message());
    assertEquals(format("GPU_PHOTO.failed", "0:00"), state.statusLine());
    assertTrue(state.renderEnabled());
    assertFalse(state.stopEnabled());
  }

  @Test
  void aJobThatEndsAfterCloseWithItsWorkerGoneRaisesNothing() throws Exception {
    open(controller, gpuHello());
    ScriptedRenderer.Sent sent = render();
    renderer.status(Status.RENDERING);
    frame(sent, 1, 8, 64, 12, RED);
    onEdt(controller::close);
    int shown = view.states.size();
    workerRefuses = true;

    renderer.finish(JobOutcome.ofDone(ScriptedRenderer.done(sent.request.job().resolve("final.png"), true, 8,
        Collections.singletonList("stopped: not denoised"))));
    settle(); // the prune it asks for is refused: no exception on the event thread

    assertEquals(shown, view.states.size());
  }

  @Test
  void whileTheWorkerRefusesPreviewsAreDroppedAndTheJobStillEnds() throws Exception {
    open(controller, gpuHello());
    ScriptedRenderer.Sent sent = render();
    renderer.status(Status.RENDERING);
    frame(sent, 1, 8, 16, 50, RED);
    workerRefuses = true;

    Path preview = writePng(sent.request.job().resolve("preview.png"), BLUE);
    renderer.frame(preview, 2, 12, 16, 75); // on the renderer's thread: must not throw there
    Path png = writePng(sent.request.job().resolve("final.png"), BLUE);
    renderer.finish(JobOutcome.ofDone(ScriptedRenderer.done(png, false, 16, Collections.<String>emptyList())));
    settle();

    ViewState state = state();
    assertEquals(RED, rgb(state.image()), "the refused preview is dropped, the final image cannot be read");
    assertEquals(100, state.progress(), "the job ran to its halt");
    assertTrue(state.error());
    assertEquals(format("GPU_PHOTO.finalUnreadable", png.toString()), state.message());
    assertTrue(state.renderEnabled(), "no job is left finishing");
    assertFalse(state.stopEnabled());
    assertTrue(state.saveEnabled(), "the last preview can be saved");
  }

  // ---- brightness (AC-31-2; Review Focus 1, 2 and 3) ----

  @Test
  @Tag("AC-31-2")
  void AC_31_2_movingTheSliderDuringARenderTonesTheRunningJob() throws Exception {
    open(controller, gpuHello());
    assertFalse(state().exposureEnabled(), "nothing to brighten before the first render");
    assertEquals(0.0, state().exposureEv(), 0.0, "the automatic exposure");
    ScriptedRenderer.Sent sent = render();
    assertTrue(state().exposureEnabled(), "a job runs");
    renderer.status(Status.RENDERING);
    frame(sent, 1, 8, 64, 12, RED);

    onEdt(() -> controller.setExposure(1.0));
    assertEquals(Collections.singletonList(1.0), sent.tones, "sent at once, with no answer to wait for");
    assertEquals(1.0, state().exposureEv(), 0.0);

    onEdt(() -> controller.setExposure(0.4));    // a third
    onEdt(() -> controller.setExposure(0.3));    // the same third: nothing to send
    onEdt(() -> controller.setExposure(7));      // clamped
    onEdt(() -> controller.setExposure(-3.1));
    assertEquals(Arrays.asList(1.0, 1 / 3.0, 3.0, -3.0), sent.tones);
    assertEquals(-3.0, state().exposureEv(), 0.0);
    assertTrue(renderer.retones.isEmpty(), "the running job is toned, nothing is re-toned");

    Path preview = writePng(sent.request.job().resolve("preview.png"), BLUE);
    renderer.frame(preview, 2, 16, 64, 25, -3.0);   // the renderer's next preview has it
    settle();
    assertEquals(BLUE, rgb(state().image()));
    assertTrue(state().exposureEnabled());
    assertEquals(0, export.options.exposureEv(), 0.0, "this job's package had the value of its Render");
  }

  @Test
  @Tag("AC-31-2")
  void AC_31_2_movingTheSliderAfterwardsRetonesTheFinishedImage() throws Exception {
    open(controller, gpuHello());
    ScriptedRenderer.Sent sent = render();
    Path png = finish(sent, BLUE, 0.0);
    assertTrue(state().exposureEnabled(), "the finished image can be adjusted");

    onEdt(() -> controller.setExposure(1.0));

    assertEquals(1, renderer.retones.size());
    ScriptedRenderer.Retone retone = renderer.retones.get(0);
    assertEquals(sent.request.job(), retone.job, "the finished job's folder");
    assertEquals(1.0, retone.exposureEv, 0.0);
    assertTrue(sent.tones.isEmpty(), "the job is over: its handle is not used");
    assertEquals(BLUE, rgb(state().image()), "the image stays until the re-toned one is in");
    assertEquals(1.0, state().exposureEv(), 0.0);

    writePng(png, RED);   // the renderer re-toned final.png, without rendering
    retone.answer(png);
    runUi();
    assertEquals(BLUE, rgb(imageOnEdt()), "the re-toned PNG is read on the worker, not on the event thread");
    settle();

    ViewState state = state();
    assertEquals(RED, rgb(state.image()), "the toned PNG replaces the shown image");
    assertTrue(state.saveEnabled());
    assertTrue(state.renderEnabled());
    assertNull(state.message());
    assertFalse(state.error());
    assertEquals(format("GPU_PHOTO.done", "0:00"), state.statusLine(), "the job's status stands");
    Path saved = temp.resolve("saved.png");
    ImageSaver.saveFile(savedImageOnEdt(), saved, ExportConfig.load(), false);
    assertEquals(RED, rgb(ImageIO.read(saved.toFile())), "Save writes the re-toned image");
    assertEquals(1, renderer.retones.size(), "the image has the slider's value: nothing more to re-tone");
  }

  @Test
  void aQuickDragSendsOneRetoneAtATimeAndEndsOnTheLastValue() throws Exception {   // Review Focus 1
    open(controller, gpuHello());
    ScriptedRenderer.Sent sent = render();
    Path png = finish(sent, BLUE, 0.0);

    for (int step = 1; step <= 5; step++) {
      double ev = step / 3.0;
      onEdt(() -> controller.setExposure(ev));
    }
    settle();

    assertEquals(1, renderer.retones.size(), "one re-tone at a time: the others wait");
    assertEquals(1 / 3.0, renderer.retones.get(0).exposureEv, 0.0);
    assertEquals(5 / 3.0, state().exposureEv(), 0.0, "the slider shows the last value at once");

    writePng(png, GREEN);
    renderer.retones.get(0).answer(png);
    settle();
    assertEquals(GREEN, rgb(state().image()), "the first answer is shown");
    assertEquals(2, renderer.retones.size(), "the newest value goes when the answer arrives");
    assertEquals(5 / 3.0, renderer.retones.get(1).exposureEv, 0.0, "the values in between are skipped");

    writePng(png, RED);
    renderer.retones.get(1).answer(png);
    settle();
    assertEquals(RED, rgb(state().image()));
    assertEquals(2, renderer.retones.size(), "the image matches the slider: nothing more is sent");
  }

  @Test
  void aSliderMovedAsTheJobFinishesIsAppliedToTheFinalImage() throws Exception {   // Review Focus 2
    open(controller, gpuHello());
    ScriptedRenderer.Sent sent = render();
    renderer.frame(writePng(sent.request.job().resolve("preview.png"), RED), 1, 8, 16, 50, 0.0);
    settle();
    onEdt(() -> controller.setExposure(1.0));   // reaches the renderer after it toned final.png
    assertEquals(Collections.singletonList(1.0), sent.tones);
    Path png = writePng(sent.request.job().resolve("final.png"), BLUE);
    renderer.finish(JobOutcome.ofDone(ScriptedRenderer.done(png, false, 16, Collections.<String>emptyList(), 0.0)));
    runUi();   // the done is in; final.png is being read on the worker
    onEdt(() -> controller.setExposure(4 / 3.0));   // and moved again meanwhile
    assertEquals(Collections.singletonList(1.0), sent.tones, "the finishing job is not toned again");
    settle();

    assertEquals(BLUE, rgb(state().image()), "final.png, toned with the old value, is shown first");
    assertEquals(1, renderer.retones.size(), "then re-toned: done.exposure_EV is not the slider's value");
    assertEquals(sent.request.job(), renderer.retones.get(0).job);
    assertEquals(4 / 3.0, renderer.retones.get(0).exposureEv, 0.0);
    writePng(png, RED);
    renderer.retones.get(0).answer(png);
    settle();
    assertEquals(RED, rgb(state().image()), "the image matches the slider");

    ScriptedRenderer.Sent next = render();
    assertEquals(4 / 3.0, export.options.exposureEv(), 0.0, "the next job's package has the slider's value");
    finish(next, BLUE, 4 / 3.0);
    assertEquals(1, renderer.retones.size(), "a final image toned with the slider's value is not re-toned");
  }

  /**
   * A tone sent to the running job can reach the renderer after its done: the renderer re-tones the folder and its
   * {@code toned}, with that older value, answers the controller's re-tone (they are matched by job). The image is
   * shown, and the slider's value goes again.
   */
  @Test
  void anAnswerWithAnOlderValueIsFollowedByARetoneWithTheSlidersValue() throws Exception {   // Review Focus 1, 2
    open(controller, gpuHello());
    ScriptedRenderer.Sent sent = render();
    Path png = finish(sent, BLUE, 0.0);
    onEdt(() -> controller.setExposure(2 / 3.0));
    ScriptedRenderer.Retone first = renderer.retones.get(0);

    writePng(png, GREEN);
    first.answer.complete(new RendererMessages.Toned(first.job, png, 1 / 3.0, null));
    settle();

    assertEquals(GREEN, rgb(state().image()));
    assertEquals(2, renderer.retones.size(), "the image has 1/3, the slider 2/3: re-toned again");
    assertEquals(2 / 3.0, renderer.retones.get(1).exposureEv, 0.0);
    writePng(png, RED);
    renderer.retones.get(1).answer(png);
    settle();
    assertEquals(RED, rgb(state().image()));
    assertEquals(2, renderer.retones.size());
  }

  @Test
  void aStoppedJobWhosePreviewHasAnOlderValueIsRetonedToo() throws Exception {   // Review Focus 2
    open(controller, gpuHello());
    ScriptedRenderer.Sent sent = render();
    renderer.frame(writePng(sent.request.job().resolve("preview.png"), RED), 1, 8, 64, 12, 0.0);
    settle();
    onEdt(() -> controller.setExposure(-1.0));
    onEdt(controller::stop);
    Path png = writePng(sent.request.job().resolve("final.png"), BLUE);
    renderer.finish(JobOutcome.ofDone(ScriptedRenderer.done(png, true, 8,
        Collections.singletonList("stopped: not denoised"), -1.0)));
    settle();

    assertEquals(RED, rgb(state().image()), "the last preview stays, as before");
    assertEquals(1, renderer.retones.size(), "but it was toned with 0, the slider says -1");
    assertEquals(-1.0, renderer.retones.get(0).exposureEv, 0.0);
    renderer.retones.get(0).answer(png);
    settle();
    assertEquals(BLUE, rgb(state().image()), "the stopped job's final image, toned with -1");
    assertTrue(state().message().contains("stopped: not denoised"), "the job's notes stay: " + state().message());
  }

  @Test
  void aRetoneOfAGoneFolderKeepsTheImageAndSaysSo() throws Exception {   // Review Focus 3
    open(controller, gpuHello());
    ScriptedRenderer.Sent sent = render();
    String cpuNote = "no CUDA GPU found: rendered on the CPU";
    Path png = writePng(sent.request.job().resolve("final.png"), BLUE);
    renderer.finish(JobOutcome.ofDone(ScriptedRenderer.done(png, false, 16, Collections.singletonList(cpuNote), 0.0)));
    settle();
    Path folder = sent.request.job();
    deleteTree(folder);   // pruned by keep-5, or deleted: no final.npz any more
    String gone = "the job folder " + folder + " is gone: its image can no longer be adjusted";   // the renderer's

    onEdt(() -> controller.setExposure(1.0));
    renderer.retones.get(0).fail(gone);
    settle();

    ViewState state = state();
    assertEquals(BLUE, rgb(state.image()), "the image stays");
    assertEquals(BLUE, rgb(imageOnEdt()), "and is what Save writes");
    assertEquals(format("GPU_PHOTO.retoneFailed", gone), state.message(), "the renderer's reason");
    assertEquals(state.message().indexOf("no longer"), state.message().lastIndexOf("no longer"), "said once");
    assertTrue(state.error());
    assertTrue(state.saveEnabled(), "Save still works");
    assertTrue(state.renderEnabled());
    assertEquals(1.0, state.exposureEv(), 0.0, "the slider keeps its value, for the next render");
    assertEquals(1, renderer.retones.size(), "final.npz is gone: no retry");

    // The renderer exits while the next re-tone waits: the next move starts it again, and the dialog says so.
    int crash = -1073741819;   // 0xC0000005 as Java reads a Windows exit code: shown as the log writes it
    Reason exited = Reason.of("exited", "The renderer exited with code " + crash, String.valueOf(crash));
    onEdt(() -> controller.setExposure(2.0));
    renderer.retones.get(1).answer.completeExceptionally(new RendererUnavailableException(exited));
    settle();
    assertEquals(format("GPU_PHOTO.retoneRendererStopped", "The renderer exited with code -1073741819"),
        state().message());
    assertTrue(state().message().endsWith("Reason: The renderer exited with code -1073741819"),
        "the reason is last: " + state().message());
    assertFalse(state().message().contains("no longer"), "not said to be for good: " + state().message());
    assertTrue(state().message().contains("Move the slider again"), state().message());
    assertEquals(BLUE, rgb(state().image()));
    assertTrue(state().saveEnabled());
    assertEquals(2, renderer.retones.size(), "no retry of the same value");

    // A re-tone that works again puts the job's own notes back. (Back at 0, the image's own value: nothing to do.)
    onEdt(() -> controller.setExposure(0.0));
    assertEquals(2, renderer.retones.size(), "the image shown already has 0");
    Files.createDirectories(folder);
    writePng(png, RED);
    onEdt(() -> controller.setExposure(1.0));
    renderer.retones.get(2).answer(png);
    settle();
    assertEquals(RED, rgb(state().image()));
    assertEquals(format("GPU_PHOTO.notes", cpuNote), state().message(), "the job's notes, as at its end");
    assertFalse(state().error());
  }

  /**
   * A re-tone without an image while the job's final.npz is still there was a passing failure (final.png held open as
   * the renderer replaced it, on Windows): the slider's value goes again, once, and nothing is said. A second failure
   * of the same value is said.
   */
  @Test
  void aPassingRetoneFailureIsTriedOnceMoreWithoutAWord() throws Exception {   // Review Focus 1, 3
    open(controller, gpuHello());
    ScriptedRenderer.Sent sent = render();
    Path png = finish(sent, BLUE, 0.0);
    Files.write(sent.request.job().resolve("final.npz"), new byte[] {'P', 'K'});
    String locked = png + " is locked by another program";
    int shown = view.states.size();

    onEdt(() -> controller.setExposure(1.0));
    renderer.retones.get(0).fail(locked);
    settle();

    assertEquals(2, renderer.retones.size(), "sent again");
    assertEquals(1.0, renderer.retones.get(1).exposureEv, 0.0, "with the slider's value");
    for (ViewState each : view.states.subList(shown, view.states.size())) {
      assertNull(each.message(), "nothing said about a passing failure");
      assertFalse(each.error());
    }
    writePng(png, RED);
    renderer.retones.get(1).answer(png);
    settle();
    assertEquals(RED, rgb(state().image()), "the image ends at the slider's value");
    assertNull(state().message());

    // The same value failing twice is said; it is not tried a third time.
    onEdt(() -> controller.setExposure(2.0));
    renderer.retones.get(2).fail(locked);
    settle();
    assertEquals(4, renderer.retones.size(), "the once-more try of 2.0 is out");
    assertEquals(2.0, renderer.retones.get(3).exposureEv, 0.0);
    assertNull(state().message());
    renderer.retones.get(3).fail(locked);
    settle();
    assertEquals(4, renderer.retones.size(), "not a third time");
    assertEquals(format("GPU_PHOTO.retoneFailed", locked), state().message());
    assertEquals(RED, rgb(state().image()));
  }

  /** Ruling R23: final.png unreadable at the end of the job, final.npz there: one re-tone rebuilds the image. */
  @Test
  void anUnreadableFinalImageIsRebuiltByARetoneWhenFinalNpzIsThere() throws Exception {
    open(controller, gpuHello());
    ScriptedRenderer.Sent sent = render();
    frame(sent, 1, 8, 16, 50, RED);
    Path png = Files.write(sent.request.job().resolve("final.png"), "not a PNG".getBytes(StandardCharsets.US_ASCII));
    Files.write(sent.request.job().resolve("final.npz"), new byte[] {'P', 'K'});
    String note = "the scene has no light source: the image is black";
    renderer.finish(JobOutcome.ofDone(ScriptedRenderer.done(png, false, 16, Collections.singletonList(note), 0.0)));
    settle();

    assertEquals(format("GPU_PHOTO.finalUnreadable", png.toString()), state().message());
    assertTrue(state().exposureEnabled(), "the image can be rebuilt");
    assertEquals(1, renderer.retones.size(), "one re-tone, at the slider's value");
    assertEquals(0.0, renderer.retones.get(0).exposureEv, 0.0);
    writePng(png, BLUE);
    renderer.retones.get(0).answer(png);
    settle();

    assertEquals(BLUE, rgb(state().image()), "the final image, rebuilt");
    assertEquals(format("GPU_PHOTO.notes", note), state().message(), "the job's notes instead of the failure");
    assertFalse(state().error());
    assertTrue(state().saveEnabled());
    assertEquals(1, renderer.retones.size());
  }

  @Test
  void anUnreadableFinalImageWithoutFinalNpzCannotBeAdjusted() throws Exception {
    open(controller, gpuHello());
    ScriptedRenderer.Sent sent = render();
    frame(sent, 1, 8, 16, 50, RED);
    Path png = Files.write(sent.request.job().resolve("final.png"), "not a PNG".getBytes(StandardCharsets.US_ASCII));
    renderer.finish(JobOutcome.ofDone(ScriptedRenderer.done(png, false, 16, Collections.<String>emptyList(), 0.0)));
    settle();

    assertEquals(format("GPU_PHOTO.finalUnreadable", png.toString()), state().message());
    assertEquals(RED, rgb(state().image()), "the last preview stays");
    assertFalse(state().exposureEnabled());
    assertTrue(renderer.retones.isEmpty());
  }

  @Test
  void aRetoneAnsweredAfterTheNextRenderStartedIsIgnored() throws Exception {
    open(controller, gpuHello());
    ScriptedRenderer.Sent first = render();
    Path png = finish(first, BLUE, 0.0);
    onEdt(() -> controller.setExposure(1.0));
    ScriptedRenderer.Sent second = render();

    writePng(png, RED);
    renderer.retones.get(0).answer(png);
    settle();

    assertNull(state().image(), "the first job's image is no longer shown");
    assertTrue(state().stopEnabled(), "the second job runs");
    assertTrue(second.tones.isEmpty(), "its package already has the slider's value");
    assertEquals(1.0, export.options.exposureEv(), 0.0);
  }

  @Test
  void aCrashedJobsPreviewCannotBeAdjusted() throws Exception {
    open(controller, gpuHello());
    ScriptedRenderer.Sent sent = render();
    frame(sent, 1, 8, 64, 12, RED);
    renderer.finish(JobOutcome.crashed(1));
    settle();

    assertNotNull(state().image(), "the last preview stays");
    assertFalse(state().exposureEnabled(), "no final image to re-tone: the renderer wrote none");
    onEdt(() -> controller.setExposure(1.0));
    assertTrue(renderer.retones.isEmpty());
  }

  @Test
  @Tag("BL-009")
  void BL_009_aRendererOlderThanTheMinimumSaysUpdateAndDisablesRender() throws Exception {
    assertEquals("0.15.0", GpuPhotoController.MIN_RENDERER,
        "the renderer the plugin pins and installs, which says driver-too-old (P3-5)");
    // 0.14.0 is the renderer just before the minimum.
    open(controller, new Hello(1, "0.14.0", "2.10.1", Collections.singletonList(new Device(GPU, 8191, "621.01")),
        true, Collections.<String>emptyList()));

    ViewState state = state();
    assertFalse(state.renderEnabled(), "a renderer 0.14.0 is older than the pin");
    assertTrue(state.error());
    assertEquals(format("GPU_PHOTO.rendererTooOld", "0.14.0", "0.15.0"), state.message());
    assertTrue(state.message().contains("Update the renderer"), state.message());
    assertFalse(state.exposureEnabled());
    onEdt(() -> controller.render(320, 240, "draft", false));
    settle();
    assertEquals(0, export.calls, "nothing is rendered with it");
    assertTrue(renderer.renders.isEmpty());
  }

  @Test
  @Tag("BL-009")
  void BL_009_aRenderer080IsRefused() throws Exception {
    // 0.8.0 was the minimum until plugin 0.4.3 (13 Dec 2026).
    assertRefused("0.8.0");
  }

  @Test
  @Tag("BL-009")
  void BL_009_aRenderer0103IsRefused() throws Exception {
    // The last renderer before the sky's reference moved (0.11.0).
    assertRefused("0.10.3");
  }

  @Test
  @Tag("BL-009")
  void BL_009_aRenderer0112IsRefused() throws Exception {
    // 0.11.2 was the minimum until P3-3 (24 Dec 2026).
    assertRefused("0.11.2");
  }

  @Test
  @Tag("BL-009")
  void BL_009_aRenderer0130IsRefused() throws Exception {
    // 0.13.0 was the minimum until P3-5 (27 Dec 2026).
    assertRefused("0.13.0");
  }

  private void assertRefused(String version) throws Exception {
    open(controller, new Hello(1, version, "2.10.1", Collections.singletonList(new Device(GPU, 8191, "621.01")), true,
        Collections.<String>emptyList()));
    assertFalse(state().renderEnabled(), version + " is older than the minimum");
    assertEquals(format("GPU_PHOTO.rendererTooOld", version, "0.15.0"), state().message());
  }

  @Test
  @Tag("BL-009")
  void BL_009_aRenderer0150IsAccepted() throws Exception {
    open(controller, new Hello(1, "0.15.0", "2.10.1", Collections.singletonList(new Device(GPU, 8191, "621.01")),
        true, Collections.<String>emptyList()));

    assertTrue(state().renderEnabled());
    assertFalse(state().error());
  }

  @Test
  void theBrightnessIsKeptForTheNextRenderOfTheSameHomeInTheSession() throws Exception {
    boolean modified = home.isModified();
    open(controller, gpuHello());
    ScriptedRenderer.Sent sent = render();
    assertEquals(0.0, export.options.exposureEv(), 0.0, "a home starts at the automatic exposure");
    frame(sent, 1, 8, 64, 12, RED);
    onEdt(() -> controller.setExposure(-2 / 3.0));
    finish(sent, BLUE, -2 / 3.0);
    onEdt(controller::close);

    RecordingView again = newView();
    GpuPhotoController reopened = newController(home, again);
    onEdt(reopened::open);
    settle();
    assertEquals(-2 / 3.0, again.last().exposureEv(), 0.0, "GPU Photo opens with the home's brightness");
    onEdt(() -> reopened.render(320, 240, "draft", false));
    settle();
    assertEquals(-2 / 3.0, export.options.exposureEv(), 0.0, "and the next job's package carries it");
    assertEquals(modified, home.isModified(), "the home itself is not changed");

    Home other = new Home();
    RecordingView otherView = newView();
    onEdt(newController(other, otherView)::open);
    settle();
    assertEquals(0.0, otherView.last().exposureEv(), 0.0, "another home starts at 0");
    assertEquals(0.0, ExposureMemory.get(other), 0.0);
    assertEquals(-2 / 3.0, ExposureMemory.get(home), 0.0);
  }

  // ---- job folders ----

  @Test
  void afterEachJobOnlyTheNewestJobFoldersAreKept() throws Exception {
    long hour = 3_600_000L;
    long old = System.currentTimeMillis() - 100 * hour;
    for (int i = 0; i < keepJobs; i++) {
      Path folder = jobs.create("old" + i, LocalDateTime.of(2026, 1, 1, 0, 0, i));
      Files.setLastModifiedTime(folder.resolve(JobFolders.MARKER), FileTime.fromMillis(old + i * hour));
    }
    open(controller, gpuHello());
    ScriptedRenderer.Sent sent = render();

    renderer.finish(JobOutcome.crashed(null));
    settle();

    assertEquals(keepJobs, markedFolders(), "pruned on the worker after the job");
    assertTrue(Files.isDirectory(sent.request.job()), "this job's folder is the newest");
    assertFalse(Files.exists(jobsRoot.resolve("old0-20260101-000000")), "the oldest is gone");
  }

  @Test
  void theShownJobsFolderIsHeldUntilAnotherImageReplacesIt() throws Exception {
    open(controller, gpuHello());
    ScriptedRenderer.Sent first = render();
    finish(first, BLUE, 0.0);

    new JobFolders(jobsRoot, 0).prune();
    assertTrue(Files.isDirectory(first.request.job()), "the shown image's folder is held");

    ScriptedRenderer.Sent second = render();
    new JobFolders(jobsRoot, 1).prune();   // keeps the running job's folder, the newest
    assertFalse(Files.exists(first.request.job()), "the next Render released it");

    finish(second, RED, 0.0);
    new JobFolders(jobsRoot, 0).prune();
    assertTrue(Files.isDirectory(second.request.job()), "held again");

    onEdt(controller::close);
    new JobFolders(jobsRoot, 0).prune();
    assertFalse(Files.exists(second.request.job()), "close released it");
  }

  // ---- labels (R-T4c) ----

  @Test
  void everyLabelTheControllerReadsIsInPackageProperties() {
    assertTrue(GpuPhotoController.LABEL_KEYS.size() > 10);
    for (String key : GpuPhotoController.LABEL_KEYS) {
      assertTrue(key.startsWith("GPU_PHOTO.") || key.startsWith("RENDERER_SETUP."), key);
      assertTrue(labels.containsKey(key), key + " is missing from package.properties");
      assertFalse(labels.getString(key).contains("'"), key + ": a MessageFormat pattern has no single quote");
    }
  }

  @Test
  void theBrightnessAndUpdateLabelsAreReadAndSayWhatThePlanSays() {
    assertTrue(GpuPhotoController.LABEL_KEYS.containsAll(Arrays.asList("GPU_PHOTO.rendererTooOld",
        "GPU_PHOTO.retoneFailed", "GPU_PHOTO.retoneRendererStopped")), "the controller lists the keys it reads");
    assertEquals("This renderer is version 0.2.0; GPU Photo needs 0.3.0 or later. Update the renderer.",
        format("GPU_PHOTO.rendererTooOld", "0.2.0", "0.3.0"), "no restart: the window checks again (BL-032)");
    // The renderer's reason says whether the image can no longer be adjusted; the dialog does not say it again.
    assertEquals("The brightness could not be applied. Details: why", format("GPU_PHOTO.retoneFailed", "why"));
    assertEquals("Brightness:", label("GPU_PHOTO.brightnessLabel"));
    assertEquals("+0.3 EV", format("GPU_PHOTO.brightnessValue", "+0.3"));
    assertEquals("Auto", label("GPU_PHOTO.auto"));
  }

  // ---- BL-029: Sweet Home 3D's own memory ----

  @Test
  @Tag("BL-029")
  void BL_029_anOutOfMemoryFromTheSnapshotIsShownAndNeverEscapes() throws Exception {
    Home failing = new Home() {
      private static final long serialVersionUID = 1L;

      @Override
      public Home clone() {
        throw new OutOfMemoryError("Java heap space");
      }
    };
    failing.setName(temp.resolve("Villa.sh3d").toString());
    Wall kept = new Wall(0, 0, 400, 0, 10, 250);
    failing.addWall(kept);
    boolean modified = failing.isModified();
    RecordingView failingView = newView();
    GpuPhotoController failingController = newController(failing, failingView);
    String before = System.getProperty(SunroomFolders.SETTINGS_PROPERTY);
    System.setProperty(SunroomFolders.SETTINGS_PROPERTY, temp.resolve("settings-oom").toString());
    try {
      open(failingController, gpuHello());

      // Caught here, not by assertDoesNotThrow: JUnit rethrows an OutOfMemoryError, which ends the whole test run.
      Throwable escaped = null;
      try {
        onEdt(() -> failingController.render(320, 240, "draft", false));
      } catch (Throwable thrown) {
        escaped = thrown;
      }
      assertNull(escaped, "an OutOfMemoryError never escapes onto the event thread");
      settle();
    } finally {
      if (before == null) {
        System.clearProperty(SunroomFolders.SETTINGS_PROPERTY);
      } else {
        System.setProperty(SunroomFolders.SETTINGS_PROPERTY, before);
      }
    }

    ViewState state = failingView.last();
    assertEquals(label("GPU_PHOTO.sh3dOutOfMemory"), state.message());
    assertTrue(state.message().contains("unchanged"), "says the home is unchanged: " + state.message());
    assertTrue(state.error());
    assertTrue(state.renderEnabled(), "Render is offered again");
    assertFalse(state.stopEnabled());
    assertNull(state.image());
    assertEquals(0, export.calls, "nothing exported");
    assertTrue(renderer.renders.isEmpty(), "nothing sent");
    assertEquals(modified, failing.isModified(), "the home is unchanged");
    assertEquals(Collections.singletonList(kept), new ArrayList<Wall>(failing.getWalls()));
    String log = new String(Files.readAllBytes(temp.resolve("settings-oom").resolve(PluginLog.FILE_NAME)),
        StandardCharsets.UTF_8);
    assertTrue(log.contains("OutOfMemoryError: Java heap space"), log);
    assertTrue(log.contains("at sh3dgpu.ui.GpuPhotoControllerTest"), "the trace goes to plugin.log: " + log);
  }

  @Test
  @Tag("BL-029")
  void BL_029_anOutOfMemoryDuringExportGivesTheSh3dSentence() throws Exception {
    boolean modified = home.isModified();
    export.error = new OutOfMemoryError("Java heap space");
    open(controller, gpuHello());

    onEdt(() -> controller.render(320, 240, "draft", false));
    settle();

    ViewState state = state();
    assertEquals(label("GPU_PHOTO.sh3dOutOfMemory"), state.message());
    assertTrue(state.error());
    assertEquals(format("GPU_PHOTO.failed", "0:00"), state.statusLine());
    assertTrue(state.renderEnabled(), "Render is offered again");
    assertTrue(renderer.renders.isEmpty(), "no render is sent");
    assertEquals(modified, home.isModified(), "the home is unchanged");
    assertEquals(500, wall.getXEnd(), 0f);
  }

  @Test
  @Tag("BL-029")
  void anOutOfMemoryBehindAnotherFailureGivesTheSh3dSentenceToo() throws Exception {
    export.unexpected = new IllegalStateException("could not decode a texture",
        new OutOfMemoryError("Java heap space"));
    open(controller, gpuHello());

    onEdt(() -> controller.render(320, 240, "draft", false));
    settle();

    assertEquals(label("GPU_PHOTO.sh3dOutOfMemory"), state().message());
  }

  // ---- BL-030: images held at display size, Save... from the renderer's file ----

  @Test
  @Tag("BL-030")
  void BL_030_imagesAreHeldAtTheDisplaySizeTheDialogGives() throws Exception {
    open(controller, gpuHello());
    onEdt(() -> controller.setDisplaySize(new Dimension(160, 120)));
    ScriptedRenderer.Sent sent = render();

    frame(sent, 1, 8, 64, 12, RED);
    assertEquals(160, state().image().getWidth(), "the 320 x 240 preview, held at the panel's 160 x 120");
    assertEquals(120, state().image().getHeight());
    Path png = finish(sent, BLUE, 0.0);
    assertEquals(160, state().image().getWidth(), "the final image too");

    onEdt(() -> controller.setExposure(1.0));
    writePng(png, RED);
    renderer.retones.get(0).answer(png);
    settle();
    assertEquals(RED, rgb(state().image()), "the re-toned image is shown");
    assertEquals(160, state().image().getWidth(), "at the panel's size too");
    assertEquals(png, savedImageOnEdt(), "Save still writes the full-size file");
  }

  @Test
  @Tag("BL-030")
  void BL_030_theImageShownIsReadAgainWhenTheWindowGrows() throws Exception {
    open(controller, gpuHello());
    onEdt(() -> controller.setDisplaySize(new Dimension(80, 60)));
    ScriptedRenderer.Sent sent = render();
    Path png = finish(sent, BLUE, 0.0);
    BufferedImage small = state().image();
    assertEquals(80, small.getWidth(), "the 320 x 240 final image, held at the panel's 80 x 60");

    onEdt(() -> controller.setDisplaySize(new Dimension(40, 30)));
    settle();
    assertSame(small, state().image(), "a smaller panel: not read again");

    onEdt(() -> controller.setDisplaySize(new Dimension(160, 120)));
    settle();
    assertEquals(160, state().image().getWidth(), "a larger panel: read again from final.png, at 160 x 120");
    assertEquals(120, state().image().getHeight());
    assertEquals(BLUE, rgb(state().image()));
    assertEquals(png, savedImageOnEdt(), "Save still writes final.png");

    onEdt(() -> controller.setDisplaySize(new Dimension(1000, 1000)));
    settle();
    assertEquals(320, state().image().getWidth(), "never larger than the file");
  }

  @Test
  @Tag("BL-030")
  void aLargerPanelWaitsForAReToneThatIsOutAndAReadForAnOlderImageIsDropped() throws Exception {
    open(controller, gpuHello());
    onEdt(() -> controller.setDisplaySize(new Dimension(80, 60)));
    ScriptedRenderer.Sent sent = render();
    Path png = finish(sent, BLUE, 0.0);

    onEdt(() -> controller.setExposure(1.0));   // a re-tone is out
    onEdt(() -> controller.setDisplaySize(new Dimension(160, 120)));
    settle();
    assertEquals(80, state().image().getWidth(), "not read again while the re-tone is out: its image replaces it");
    writePng(png, RED);
    renderer.retones.get(0).answer(png);
    settle();
    assertEquals(RED, rgb(state().image()), "the re-toned image");
    assertEquals(160, state().image().getWidth(), "read at the larger panel");

    onEdt(() -> controller.setDisplaySize(new Dimension(320, 240)));   // a read goes to the worker...
    onEdt(() -> controller.render(320, 240, "draft", false));        // ...and a new Render comes before it runs
    settle();
    assertNull(state().image(), "the read for the earlier image is dropped: the new job has no image yet");
  }

  @Test
  void aReToneOutTurnsSaveOffUntilItsImageIsIn() throws Exception {
    open(controller, gpuHello());
    ScriptedRenderer.Sent sent = render();
    Path png = finish(sent, BLUE, 0.0);
    assertTrue(state().saveEnabled(), "the final image can be saved");

    onEdt(() -> controller.setExposure(1.0));
    settle();
    assertFalse(state().saveEnabled(), "not while the renderer replaces final.png (protocol section 7)");

    writePng(png, RED);
    renderer.retones.get(0).answer(png);
    settle();
    assertTrue(state().saveEnabled(), "the re-toned image can be saved");
  }

  @Test
  void theFolderOfAPreviewLeftByACrashIsHeldWhileItIsShown() throws Exception {
    open(controller, gpuHello());
    ScriptedRenderer.Sent first = render();
    frame(first, 1, 8, 64, 12, RED);
    renderer.finish(JobOutcome.crashed(1));
    settle();
    assertTrue(state().saveEnabled(), "the last preview can be saved");

    new JobFolders(jobsRoot, 0).prune();
    assertTrue(Files.isRegularFile(first.request.job().resolve("preview.png")), "the shown preview's folder is held");

    render();
    new JobFolders(jobsRoot, 1).prune();   // keeps the running job's folder, the newest
    assertFalse(Files.exists(first.request.job()), "the next Render released it");
  }

  @Test
  @Tag("BL-030")
  void BL_030_saveTakesTheRenderersFileOfTheImageShown() throws Exception {
    open(controller, gpuHello());
    assertNull(savedImageOnEdt(), "no image");
    ScriptedRenderer.Sent sent = render();
    assertNull(savedImageOnEdt(), "the job has no image yet");

    frame(sent, 1, 8, 64, 12, RED);
    assertEquals(sent.request.job().resolve("preview.png"), savedImageOnEdt(), "a preview's own file");
    Path png = finish(sent, BLUE, 0.0);
    assertEquals(png, savedImageOnEdt(), "the final image's file: final.png");

    onEdt(() -> controller.setExposure(1.0));
    writePng(png, RED);   // the renderer re-toned final.png
    renderer.retones.get(0).answer(png);
    settle();
    assertEquals(png, savedImageOnEdt(), "the re-toned final.png");
    Path saved = temp.resolve("saved.png");
    ImageSaver.saveFile(savedImageOnEdt(), saved, ExportConfig.load(), false);
    assertArrayEquals(Files.readAllBytes(png), Files.readAllBytes(saved), "the renderer's bytes");

    render();
    assertNull(savedImageOnEdt(), "a new render: no image to save until its first preview");
  }

  @Test
  @Tag("BL-030")
  void aPreviewLeftByACrashIsSavedFromItsPreviewFile() throws Exception {
    open(controller, gpuHello());
    ScriptedRenderer.Sent sent = render();
    frame(sent, 1, 8, 64, 12, RED);

    renderer.finish(JobOutcome.crashed(1));
    settle();

    assertTrue(state().saveEnabled(), "the last preview can still be saved");
    assertEquals(sent.request.job().resolve("preview.png"), savedImageOnEdt());
  }

  // ---- AC-16-2: the image's own lens decides its tags (Review Focus 5) ----

  @Test
  @Tag("AC-16-2")
  void AC_16_2_theImageIsAPanoramaWhenItsJobsLensIsSpherical() throws Exception {
    open(controller, gpuHello());
    assertFalse(panorama(), "no image is shown");

    onEdt(() -> home.getCamera().setLens(Camera.Lens.SPHERICAL));
    ScriptedRenderer.Sent spherical = render();
    assertFalse(panorama(), "the job has no image yet");
    frame(spherical, 1, 8, 64, 12, RED);
    assertTrue(panorama(), "a preview of a Spherical job");
    Path png = finish(spherical, BLUE, 0.0);
    assertTrue(panorama(), "its final image");

    onEdt(() -> home.getCamera().setLens(Camera.Lens.PINHOLE));   // changed in SH3D after the render
    assertTrue(panorama(), "the image keeps its own job's lens, not the home's now");
    onEdt(() -> controller.setExposure(1.0));
    writePng(png, RED);
    renderer.retones.get(0).answer(png);
    settle();
    assertEquals(RED, rgb(state().image()), "the image was re-toned");
    assertTrue(panorama(), "a re-tone of the Spherical job's image");

    ScriptedRenderer.Sent pinhole = render();
    assertFalse(panorama(), "the new job has no image yet");
    frame(pinhole, 1, 8, 64, 12, GREEN);
    assertFalse(panorama(), "a preview of a Pinhole job");
    Path pinholePng = finish(pinhole, BLUE, 1.0);
    assertFalse(panorama(), "its final image");

    onEdt(() -> home.getCamera().setLens(Camera.Lens.SPHERICAL));   // the other way round
    assertFalse(panorama(), "the home's lens is not the image's");
    onEdt(() -> controller.setExposure(0.0));
    writePng(pinholePng, RED);
    renderer.retones.get(1).answer(pinholePng);
    settle();
    assertFalse(panorama(), "a re-tone of the Pinhole job's image");
  }

  private boolean panorama() throws Exception {
    boolean[] panorama = new boolean[1];
    onEdt(() -> panorama[0] = controller.imageIsPanorama());
    return panorama[0];
  }

  // ---- helpers ----

  private Map<String, String> supportFacts() throws Exception {
    List<Map<String, String>> facts = new ArrayList<Map<String, String>>();
    onEdt(() -> facts.add(controller.supportFacts()));
    return facts.get(0);
  }

  private static ViewState withMessage(ViewState state, String message) {
    return new ViewState(state.deviceLine(), state.gpu(), state.renderLabel(), state.statusLine(), state.progress(),
        state.elapsed(), state.samples(), state.image(), message, state.error(), state.renderEnabled(),
        state.stopEnabled(), state.saveEnabled(), state.busyElsewhere(), state.exposureEv(),
        state.exposureEnabled(), state.offer());
  }

  private GpuPhotoController newController(Home home, RecordingView view) {
    return newController(home, view, ExportConfig.load());
  }

  private GpuPhotoController newController(Home home, RecordingView view, ExportConfig config) {
    return newController(home, view, config, installs);
  }

  private GpuPhotoController newController(Home home, RecordingView view, ExportConfig config, TestSetup setup) {
    return new GpuPhotoController(home, "7.6.1", "0.3.0", renderer, setup.setup, export, jobs, uiQueue::add,
        this::toWorker, clock::get, config, labels, view);
  }

  /** The worker executor: queues the task, or refuses it while {@link #workerRefuses} is set. */
  private void toWorker(Runnable task) {
    if (workerRefuses) {
      throw new RejectedExecutionException("the worker is shut down");
    }
    workerQueue.add(task);
  }

  private RecordingView newView() {
    RecordingView added = new RecordingView();
    views.add(added);
    return added;
  }

  private static Hello gpuHello() {
    return new Hello(1, "0.15.0", "2.10.1", Collections.singletonList(new Device(GPU, 8191, "621.01")), true,
        Collections.<String>emptyList());
  }

  private static Hello hello(String version, String driver) {
    return new Hello(1, version, "2.10.1", Collections.singletonList(new Device(GPU, 8191, driver)), true,
        Collections.<String>emptyList());
  }

  /** A renderer 0.15.0 that found no CUDA GPU, with the note it then writes. */
  private static Hello noGpuHello() {
    return new Hello(1, "0.15.0", "2.10.1", Collections.<Device>emptyList(), false,
        Collections.singletonList("no CUDA GPU found: renders use the CPU"));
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

  private void open(GpuPhotoController target, Hello hello) throws Exception {
    onEdt(target::open);
    renderer.hello.complete(hello);
    settle();
  }

  /** Clicks Render (Draft, 320 x 240) and lets the export run and the render go out. */
  private ScriptedRenderer.Sent render() throws Exception {
    int before = renderer.renders.size();
    onEdt(() -> controller.render(320, 240, "draft", false));
    settle();
    assertEquals(before + 1, renderer.renders.size(), "a render was sent");
    return renderer.last();
  }

  /**
   * Ends the job as run to its halt: {@code final.png} in {@code color}, toned (the renderer says) with
   * {@code exposureEv}; it is read and shown. Returns {@code final.png}.
   */
  private Path finish(ScriptedRenderer.Sent sent, int color, double exposureEv) throws Exception {
    Path png = writePng(sent.request.job().resolve("final.png"), color);
    renderer.finish(JobOutcome.ofDone(ScriptedRenderer.done(png, false, 16, Collections.<String>emptyList(),
        exposureEv)));
    settle();
    assertEquals(color, rgb(state().image()), "the final image is shown");
    return png;
  }

  /** A preview in the job's preview.png, announced and shown. */
  private void frame(ScriptedRenderer.Sent sent, int seq, int samples, int target, int progress, int color)
      throws Exception {
    Path preview = writePng(sent.request.job().resolve("preview.png"), color);
    renderer.frame(preview, seq, samples, target, progress);
    settle();
  }

  private ViewState state() {
    return view.last();
  }

  private BufferedImage imageOnEdt() throws Exception {
    BufferedImage[] image = new BufferedImage[1];
    onEdt(() -> image[0] = controller.image());
    return image[0];
  }

  /** The file Save... writes from, read on the event thread. */
  private Path savedImageOnEdt() throws Exception {
    Path[] file = new Path[1];
    onEdt(() -> file[0] = controller.savedImage());
    return file[0];
  }

  private static String label(String key) {
    return labels.getString(key);
  }

  /** {@code bad-scene} as {@code badScene}: the keys of package.properties. */
  private static String camel(String code) {
    StringBuilder camel = new StringBuilder();
    for (String word : code.split("-")) {
      camel.append(camel.length() == 0 ? word : Character.toUpperCase(word.charAt(0)) + word.substring(1));
    }
    return camel.toString();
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

  /** Deletes a folder and what it holds (a job folder: no subfolders). */
  private static void deleteTree(Path folder) throws IOException {
    try (Stream<Path> entries = Files.list(folder)) {
      for (Path entry : (Iterable<Path>) entries::iterator) {
        Files.delete(entry);
      }
    }
    Files.delete(folder);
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

  /** Writes a package's two files, and records what it was given and on which thread. */
  private static final class FakeExport implements SceneExport {
    volatile int calls;
    volatile HomeSnapshot snapshot;
    volatile ExportOptions options;
    volatile Path folder;
    volatile boolean ranOnEventThread;
    volatile IOException failure;
    /** A failure the exporter does not expect (a bug, not a full disk): thrown as it is. */
    volatile RuntimeException unexpected;
    /** An error the export runs into (Java's heap full): thrown as it is. */
    volatile Error error;

    @Override
    public ScenePackage export(HomeSnapshot snapshot, ExportOptions options, Path folder) throws IOException {
      calls++;
      this.snapshot = snapshot;
      this.options = options;
      this.folder = folder;
      this.ranOnEventThread = EventQueue.isDispatchThread();
      if (error != null) {
        throw error;
      }
      if (unexpected != null) {
        throw unexpected;
      }
      if (failure != null) {
        throw failure;
      }
      Path glb = Files.write(folder.resolve("scene.glb"), new byte[] {'g', 'l', 'T', 'F'});
      Path json = Files.write(folder.resolve(SCENE_JSON), "{}".getBytes(StandardCharsets.UTF_8));
      return new ScenePackage(glb, json, "0", Collections.<String, Object>emptyMap());
    }
  }

  /** Records every state shown, and whether one was shown off the event thread. */
  private static final class RecordingView implements GpuPhotoView {
    final List<ViewState> states = new CopyOnWriteArrayList<ViewState>();
    volatile boolean shownOffTheEventThread;

    @Override
    public void show(ViewState state) {
      if (!EventQueue.isDispatchThread()) {
        shownOffTheEventThread = true;
      }
      states.add(state);
    }

    ViewState last() {
      assertFalse(states.isEmpty(), "nothing shown yet");
      return states.get(states.size() - 1);
    }
  }
}
