// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assumptions.assumeTrue;
import static sh3dgpu.WinTestKit.WORKER;
import static sh3dgpu.WinTestKit.onEdt;
import static sh3dgpu.WinTestKit.pluginFile;
import static sh3dgpu.WinTestKit.smallHome;

import com.eteks.sweethome3d.io.DefaultUserPreferences;
import com.eteks.sweethome3d.model.AspectRatio;
import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.plugin.HomePluginController;
import com.eteks.sweethome3d.plugin.Plugin;
import com.eteks.sweethome3d.plugin.PluginAction;
import com.eteks.sweethome3d.plugin.PluginManager;
import com.eteks.sweethome3d.swing.SwingViewFactory;
import com.eteks.sweethome3d.viewcontroller.HomeController;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.awt.AWTException;
import java.awt.Component;
import java.awt.EventQueue;
import java.awt.Graphics2D;
import java.awt.Rectangle;
import java.awt.Robot;
import java.awt.Window;
import java.awt.event.WindowEvent;
import java.awt.event.WindowListener;
import java.awt.image.BufferedImage;
import java.beans.PropertyChangeListener;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.nio.file.DirectoryStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.text.MessageFormat;
import java.util.ArrayList;
import java.util.Calendar;
import java.util.Collections;
import java.util.Date;
import java.util.GregorianCalendar;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.ResourceBundle;
import java.util.Set;
import java.util.TreeSet;
import java.util.concurrent.Callable;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.TimeUnit;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;
import javax.imageio.ImageIO;
import javax.swing.JComboBox;
import javax.swing.JDialog;
import javax.swing.JLabel;
import javax.swing.JList;
import javax.swing.JSpinner;
import javax.swing.SpinnerDateModel;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import sh3dgpu.install.RendererSetup;
import java.util.Arrays;
import sh3dgpu.WinTestKit;
import sh3dgpu.WinTestKit.JobRecorder;
import sh3dgpu.WinTestKit.SpyRenderer;
import sh3dgpu.WinTestKit.TestApplication;
import sh3dgpu.exporter.ExportConfig;
import sh3dgpu.exporter.ExportOptions;
import sh3dgpu.exporter.RenderJsonWriter;
import sh3dgpu.exporter.SceneExporter;
import sh3dgpu.sidecar.JobFolders;
import sh3dgpu.sidecar.JobListener;
import sh3dgpu.sidecar.JobOutcome;
import sh3dgpu.sidecar.Reason;
import sh3dgpu.sidecar.RenderHandle;
import sh3dgpu.sidecar.RenderRequest;
import sh3dgpu.sidecar.Renderer;
import sh3dgpu.sidecar.RendererClient;
import sh3dgpu.sidecar.RendererCommand;
import sh3dgpu.sidecar.RendererHold;
import sh3dgpu.sidecar.RendererMessages.Done;
import sh3dgpu.sidecar.RendererMessages.Frame;
import sh3dgpu.sidecar.RendererMessages.Hello;
import sh3dgpu.sidecar.RendererMessages.Toned;
import sh3dgpu.sidecar.RendererUnavailableException;
import sh3dgpu.sidecar.SunroomFolders;

/**
 * The GPU Photo dialog in SH3D's own Java on the Windows desktop, against the installed renderer (spec section 6.1,
 * UC-04 to UC-08): the real {@link GpuPhotoDialog}, the real {@link GpuPhotoController} wired as GPU Photo… wires it
 * ({@code EventQueue::invokeLater}, one single-thread worker, {@code System::nanoTime}, {@code SceneExporter::export},
 * {@link RendererClient#session()}), a home built here with a real {@link HomeController}. Job folders go to
 * {@code sunroom.out/jobs} (copied back to build/windows-out), so the user's own jobs are never pruned; the test that
 * goes through SH3D's plugin machinery uses GPU Photo…'s own folder, which tools/windows_test.sh points at
 * {@code sunroom.out/plugin-jobs} with {@code -Dsunroom.jobs}, and checks that its job folder lies there. The dialog's
 * picture and the saved images are written to {@code sunroom.out} as evidence.
 *
 * <p>Review Focus 1: closing the dialog, or the home, while a render runs stops the job, and the next dialog renders.
 * Those renders are Standard at 1024 x 768, which takes this test home several seconds after its first preview, so
 * a Close that did not stop the job would leave the renderer busy well past TH-05.
 */
class GpuPhotoDialogWinTest {
  private static final Path OUT = Paths.get(System.getProperty("sunroom.out"));
  private static final ExportConfig CONFIG = ExportConfig.load();
  private static final ResourceBundle LABELS = ResourceBundle.getBundle("sh3dgpu.plugin.package");
  private static final long RENDER_LIMIT_S = 120;
  private static final long FIRST_FRAME_LIMIT_S = 60;
  /** Slack on TH-05 for the client's own bookkeeping after the renderer's done (as Task 7's "TH-05 + 1 s"). */
  private static final double STOP_SLACK_S = 1.0;
  private static final long POLL_MS = 10;
  /** The limit on what a scripted renderer and installer do. */
  private static final long SCRIPTED_LIMIT_S = 30;
  /** How a job folder of a home never saved starts ({@link SunroomFolders#folderName}): this class's homes. */
  private static final String UNSAVED_HOME_JOB = "home-";

  private static Hello hello;

  private GpuPhotoDialog dialog;

  /** One warm-up hello: the renderer process runs, so the dialog's hello is the warm case of AC-04-1. */
  @BeforeAll
  static void startTheRenderer() throws Exception {
    long started = System.nanoTime();
    hello = RendererClient.session().hello().get((long) CONFIG.tunable("client.helloTimeout_s"), TimeUnit.SECONDS);
    System.out.printf("warm-up hello after %.2f s: %s, gpuAvailable %s%n", seconds(started),
        hello.devices().isEmpty() ? "no device" : hello.devices().get(0).name(), hello.gpuAvailable());
    assertTrue(hello.gpuAvailable(), "this test machine has a CUDA GPU: " + hello.notes());
  }

  /** The fake install steps of a test of the install states, or null. */
  private InstallFakes.Steps steps;

  @AfterEach
  void closeTheDialog() throws Exception {
    InstallFakes.closeInstallWindow(steps);
    if (dialog != null) {
      onEdt(() -> {
        dialog.close();
        return null;
      });
    }
  }

  // ---- the install states (P3-5 design sections 5.2 to 5.4), scripted: nothing is rendered or installed ----

  @Test
  @Tag("AC-04-2")
  void withNoGpuItSaysSoAndOffersNoInstall() throws Exception {
    openScripted(new InstallFakes.Scripted(null), false);
    String message = MessageFormat.format(LABELS.getString("RENDERER_SETUP.noNvidiaGpu"), "No devices were found")
        + "\n" + LABELS.getString("GPU_PHOTO.noGpu");
    waitUntil("the message", SCRIPTED_LIMIT_S, () -> message.equals(dialog.messageText()));

    assertTrue(onEdt(() -> dialog.messageShownAsError()));
    assertFalse(onEdt(() -> dialog.renderButton().isEnabled()), "Render is off");
    assertEquals(LABELS.getString("GPU_PHOTO.render"), onEdt(() -> dialog.renderButton().getText()),
        "no install button");
    assertTrue(onEdt(() -> dialog.useSh3dPhotoButton().isEnabled()), "Use SH3D photo\u2026 stays on");
  }

  @Test
  @Tag("AC-23-2")
  void withNoRendererItNamesTheSizeAndInstallsWithoutReopening() throws Exception {
    openScripted(new InstallFakes.Scripted(null), true);
    assertInstalls(MessageFormat.format(LABELS.getString("RENDERER_SETUP.noRenderer"), "168", "360"));
  }

  @Test
  @Tag("AC-23-2")
  void anOlderRendererIsNamedWithTheNeededOne() throws Exception {
    openScripted(new InstallFakes.Scripted("0.14.0"), true);
    assertInstalls(MessageFormat.format(LABELS.getString("RENDERER_SETUP.olderRenderer"), "wintest", "0.15.1",
        "0.14.0") + "\n" + MessageFormat.format(LABELS.getString("RENDERER_SETUP.noRenderer"), "168", "360"));
  }

  /** Install from a file\u2026 while the download runs stops it and installs the file. */
  @Test
  @Tag("AC-23-2")
  void aFileChosenDuringTheDownloadIsInstalledInstead() throws Exception {
    openInstallWindow();
    Path zip = OUT.resolve("chosen.zip");
    onEdt(() -> {
      InstallWindow.current().setZipChooser(parent -> zip);
      InstallWindow.current().fromFileButton().doClick();
      return null;
    });

    awaitInstallLine(LABELS.getString("INSTALL_WINDOW.installed"));
    assertEquals(Arrays.asList("download", "check chosen.zip", "unpack chosen.zip", "swap"), steps.calls);
    assertTrue(steps.hold, "the download was stopped, not finished");
  }

  @Test
  @Tag("AC-23-2")
  void theTitleBarsCloseStopsTheInstallThenCloses() throws Exception {
    RendererSetup setup = openInstallWindow();
    onEdt(() -> {
      InstallWindow window = InstallWindow.current();
      window.dispatchEvent(new WindowEvent(window, WindowEvent.WINDOW_CLOSING));
      return null;
    });

    waitUntil("the window closes", SCRIPTED_LIMIT_S, () -> InstallWindow.current() == null);
    assertFalse(setup.installing(), "the install has ended");
    assertEquals(Collections.singletonList("download"), steps.calls, "nothing was installed");
    waitUntil("GPU Photo offers the install again", SCRIPTED_LIMIT_S,
        () -> LABELS.getString("RENDERER_SETUP.install").equals(dialog.renderButton().getText()));
  }

  @Test
  @Tag("AC-23-2")
  void tryAgainRunsAFailedInstallAgain() throws Exception {
    InstallFakes.Scripted renderer = new InstallFakes.Scripted(null);
    openScripted(renderer, true);
    steps.failNextDownload = true;
    clickInstall();
    waitUntil("the failure", SCRIPTED_LIMIT_S, () -> InstallWindow.current().tryAgainButton()
        .isEnabled());
    String line = onEdt(() -> InstallWindow.current().lineText());
    assertTrue(line.startsWith(MessageFormat.format(LABELS.getString("INSTALL_WINDOW.failed.networkBecause"),
        "no network")), line);

    onEdt(() -> {
      InstallWindow.current().tryAgainButton().doClick();
      return null;
    });
    awaitInstallLine(LABELS.getString("INSTALL_WINDOW.installed"));
    assertEquals(Arrays.asList("download", "download", "check downloaded.zip", "unpack downloaded.zip", "swap"),
        steps.calls);
  }

  /** The dialog over a scripted renderer, GPU and installer. */
  private RendererSetup openScripted(InstallFakes.Scripted renderer, boolean gpu) throws Exception {
    steps = new InstallFakes.Steps(renderer);
    RendererSetup setup = InstallFakes.setup(renderer, InstallFakes.gpu(gpu), steps);
    Home home = smallHome(null);
    dialog = build(home, onEdt(() -> new HomeController(home, new DefaultUserPreferences(), new SwingViewFactory())),
        QualityMemory.inMemory(), renderer, setup);
    open(dialog);
    return setup;
  }

  /** A dialog with no renderer whose install runs, its download waiting. */
  private RendererSetup openInstallWindow() throws Exception {
    RendererSetup setup = openScripted(new InstallFakes.Scripted(null), true);
    steps.hold = true;
    clickInstall();
    waitUntil("the download", SCRIPTED_LIMIT_S, () -> steps.calls.contains("download"));
    return setup;
  }

  private void clickInstall() throws Exception {
    String install = LABELS.getString("RENDERER_SETUP.install");
    waitUntil("Install renderer\u2026 is offered", SCRIPTED_LIMIT_S,
        () -> install.equals(dialog.renderButton().getText()) && dialog.renderButton().isEnabled());
    onEdt(() -> {
      dialog.renderButton().doClick();
      return null;
    });
  }

  private static void awaitInstallLine(String line) throws Exception {
    waitUntil("the install window says: " + line, SCRIPTED_LIMIT_S,
        () -> InstallWindow.current() != null && line.equals(InstallWindow.current().lineText()));
  }

  /** The message and the button; the install window's header; once installed, Render, in the same dialog. */
  private void assertInstalls(String message) throws Exception {
    waitUntil("the message", SCRIPTED_LIMIT_S, () -> message.equals(dialog.messageText()));
    steps.hold = true;
    clickInstall();
    assertNotNull(onEdt(() -> InstallWindow.current()), "the install window is open");
    assertEquals(MessageFormat.format(LABELS.getString("INSTALL_WINDOW.header"), "0.15.1", "168", "360"),
        onEdt(() -> InstallWindow.current().headerText()));
    assertTrue(onEdt(() -> InstallWindow.current().isShowing()));

    steps.hold = false;
    awaitInstallLine(LABELS.getString("INSTALL_WINDOW.installed"));
    waitUntil("Render is offered", SCRIPTED_LIMIT_S, () -> dialog.renderButton().isEnabled()
        && LABELS.getString("GPU_PHOTO.render").equals(dialog.renderButton().getText()));
    assertTrue(onEdt(() -> dialog.isShowing()), "the same dialog, not reopened");
  }

  // ---- the criteria ----

  @Test
  @Tag("AC-04-1")
  void AC_04_1_theDeviceLineAppearsWithinTH02() throws Exception {
    double th02 = CONFIG.threshold("TH-02");
    String gpuName = hello.devices().get(0).name();
    dialog = build(smallHome(null));

    long opened = System.nanoTime();
    open(dialog);
    String deviceLine = null;
    long limit = opened + TimeUnit.MILLISECONDS.toNanos(Math.round(2 * th02 * 1000));   // waits past TH-02 to log it
    while (System.nanoTime() < limit) {
      deviceLine = onEdt(() -> dialog.deviceLineText());
      if (deviceLine.contains(gpuName)) {
        break;
      }
      Thread.sleep(POLL_MS);
    }
    double took = seconds(opened);

    System.out.printf("AC-04-1: device line after %.3f s (TH-02 %s s): %s%n", took, th02, deviceLine);
    assertTrue(deviceLine.contains(gpuName), "the device line names the GPU: " + deviceLine);
    assertTrue(deviceLine.contains(hello.luxcore()), "and LuxCore's version: " + deviceLine);
    assertTrue(took <= th02, "device line after " + took + " s, TH-02 is " + th02 + " s");
    assertTrue(onEdt(() -> dialog.renderButton().isEnabled()), "Render is offered once the GPU is known");
  }

  /** A new user's dialog: Standard, and Custom's minutes at 20 but off until Custom is chosen (BL-031, AC-21-1). */
  @Test
  @Tag("AC-21-1")
  void aNewUserOpensOnStandardWithTheMinutesOff() throws Exception {
    dialog = build(smallHome(null));   // the dialog's own memory: none is kept
    open(dialog);

    assertTrue(onEdt(() -> dialog.qualityButton("standard").isSelected()), "Standard is the default quality");
    for (String other : new String[] {"draft", "high", "custom"}) {
      assertFalse(onEdt(() -> dialog.qualityButton(other).isSelected()), other + " is not selected");
    }
    assertEquals(20, (int) onEdt(() -> (Integer) dialog.minutesSpinner().getValue()), "Custom starts at 20 minutes");
    assertFalse(onEdt(() -> dialog.minutesSpinner().isEnabled()), "the minutes are off while Custom is not chosen");
    assertEquals(LABELS.getString("GPU_PHOTO.custom"), onEdt(() -> dialog.qualityButton("custom").getText()));
    assertTrue(onEdt(() -> dialog.minutesSpinner().getParent() == dialog.qualityButton("custom").getParent()),
        "the minutes are on the Quality row");

    onEdt(() -> {
      dialog.qualityButton("custom").doClick();
      return null;
    });
    assertTrue(onEdt(() -> dialog.minutesSpinner().isEnabled()), "choosing Custom turns the minutes on");
    onEdt(() -> {
      dialog.qualityButton("high").doClick();
      return null;
    });
    assertFalse(onEdt(() -> dialog.minutesSpinner().isEnabled()), "choosing another quality turns them off");
  }

  @Test
  @Tag("AC-21-1")
  void theDialogOpensOnTheRememberedQuality(@TempDir Path settings) throws Exception {
    Path file = settings.resolve(QualityMemory.FILE_NAME);
    new QualityMemory(file).remember(ExportOptions.CUSTOM, 45);
    dialog = build(smallHome(null), new QualityMemory(file), null);
    open(dialog);

    assertTrue(onEdt(() -> dialog.qualityButton("custom").isSelected()), "the last quality was Custom");
    assertFalse(onEdt(() -> dialog.qualityButton("standard").isSelected()));
    assertEquals(45, (int) onEdt(() -> (Integer) dialog.minutesSpinner().getValue()), "with its 45 minutes");
    assertTrue(onEdt(() -> dialog.minutesSpinner().isEnabled()), "the minutes are on with Custom");
  }

  /** Render keeps the quality and the minutes: the next dialog opens on them (BL-031, AC-21-1). */
  @Test
  @Tag("AC-21-1")
  void renderRemembersTheChoice(@TempDir Path settings) throws Exception {
    Path file = settings.resolve(QualityMemory.FILE_NAME);
    dialog = build(smallHome(null), new QualityMemory(file), null);
    open(dialog);
    waitUntil("Render is enabled", 2 * (long) CONFIG.threshold("TH-02"), () -> dialog.renderButton().isEnabled());
    assertFalse(Files.exists(file), "opening the dialog writes nothing");

    long clicked = System.nanoTime();
    clickRender(dialog, "custom", 320, 240, 45);
    waitUntil("the first preview", FIRST_FRAME_LIMIT_S, () -> dialog.previewImage() != null
        && dialog.stopButton().isEnabled());
    onEdt(() -> {
      dialog.stopButton().doClick();
      return null;
    });
    waitUntil("the job is stopped", RENDER_LIMIT_S, () -> dialog.renderButton().isEnabled()
        && !dialog.stopButton().isEnabled());
    waitUntilTheRendererIsIdle(clicked);

    QualityMemory next = new QualityMemory(file);
    assertEquals("custom", next.preset());
    assertEquals(45, next.minutes());
  }

  /**
   * Custom's one minute is a time halt and no sample halt: the job ends done, not stopped, on its time (the renderer
   * checks it every 0.1 s, protocol section 5), with samples taken and no target in its frames (BL-031, AC-21-1).
   */
  @Test
  @Tag("AC-21-1")
  void aOneMinuteCustomRenderEndsOnItsTime() throws Exception {
    SpyRenderer spy = new SpyRenderer(RendererClient.session());
    dialog = build(smallHome(null), QualityMemory.inMemory(), spy);
    open(dialog);
    waitUntil("Render is enabled", 2 * (long) CONFIG.threshold("TH-02"), () -> dialog.renderButton().isEnabled());

    long clicked = System.nanoTime();
    clickRender(dialog, "custom", 320, 240, 1);
    waitUntil("the render ends", RENDER_LIMIT_S, () -> dialog.renderButton().isEnabled()
        && !dialog.stopButton().isEnabled());
    double took = seconds(clicked);
    String status = onEdt(() -> dialog.statusText());
    String message = onEdt(() -> dialog.messageText());

    assertEquals(1, spy.jobs.size(), "one job");
    JobRecorder job = spy.lastJob();
    JobOutcome outcome = job.awaitFinished(1);
    assertEquals(JobOutcome.Kind.DONE, outcome.kind(), "the job ended with done: " + outcome + " / " + message);
    Done done = outcome.done();
    System.out.printf("Custom 1 minute at 320 x 240: %.2f s from the click; done: samples %d, load %.2f s, render %.2f s, "
        + "denoise %.2f s, stopped %s; %d frames, targets %s; status \"%s\"%n", took, done.samples(), done.loadS(),
        done.renderS(), done.denoiseS(), done.stopped(), job.frames.size(), targets(job), status);
    assertFalse(done.stopped(), "it ran to its halt, nobody stopped it");
    assertTrue(done.samples() > 0, "samples were taken: " + done.samples());
    assertFalse(job.frames.isEmpty(), "frames were sent");
    for (Frame frame : job.frames) {
      assertEquals(0, frame.target(), "a time halt has no sample target (frame " + frame.seq() + ")");
    }
    assertTrue(done.renderS() >= 60, "the render ran its minute: render_s " + done.renderS());
    assertTrue(done.renderS() < 60 + 10, "and ended on it, within 10 s: render_s " + done.renderS());
    assertTrue(status.startsWith(MessageFormat.format(LABELS.getString("GPU_PHOTO.done"), "")), status);
    assertFalse(onEdt(() -> dialog.messageShownAsError()), "no error: " + message);
  }

  private static String targets(JobRecorder job) {
    Set<Integer> targets = new TreeSet<Integer>();
    for (Frame frame : job.frames) {
      targets.add(frame.target());
    }
    return targets.toString();
  }

  @Test
  void aDraftRenderThroughTheDialogIsPreviewedSavedAtItsSizeAndClosedWithNoJobLeft() throws Exception {
    Home home = smallHome(null);
    int storedWidth = home.getEnvironment().getPhotoWidth();
    dialog = build(home);
    open(dialog);
    waitUntil("Render is enabled", 2 * (long) CONFIG.threshold("TH-02"), () -> dialog.renderButton().isEnabled());
    assertEquals(storedWidth, (int) onEdt(() -> (Integer) dialog.widthSpinner().getValue()),
        "the size starts as the home's stored photo size");

    long clicked = System.nanoTime();
    onEdt(() -> {
      dialog.proportionsList().setSelectedItem(AspectRatio.FREE_RATIO);
      dialog.widthSpinner().setValue(320);
      dialog.heightSpinner().setValue(240);
      dialog.qualityButton("draft").doClick();
      dialog.renderButton().doClick();
      return null;
    });
    assertTrue(onEdt(() -> dialog.stopButton().isEnabled()), "Stop is offered while the job runs");
    waitUntil("the render ends", RENDER_LIMIT_S, () -> dialog.renderButton().isEnabled()
        && !dialog.stopButton().isEnabled());
    double took = seconds(clicked);
    String status = onEdt(() -> dialog.statusText());
    String message = onEdt(() -> dialog.messageText());
    System.out.printf("Draft 320 x 240 through the dialog: %.2f s (status \"%s\", message \"%s\")%n", took, status,
        message);

    String done = MessageFormat.format(LABELS.getString("GPU_PHOTO.done"), "");
    assertTrue(status.startsWith(done), "the job ran to its end: " + status + " / " + message);
    assertFalse(onEdt(() -> dialog.messageShownAsError()), "no error: " + message);
    assertTrue(onEdt(() -> dialog.saveButton().isEnabled()), "Save is offered");
    assertEquals(100, (int) onEdt(() -> dialog.progressBar().getValue()));
    BufferedImage preview = onEdt(() -> dialog.previewImage());
    assertNotNull(preview, "the preview shows the image");
    assertEquals(320, preview.getWidth());
    assertEquals(240, preview.getHeight());

    for (String name : new String[] {"gpu-photo.png", "gpu-photo.jpg"}) {
      Path saved = OUT.resolve(name);
      Files.deleteIfExists(saved);
      onEdt(() -> dialog.saveTo(saved)).get(30, TimeUnit.SECONDS);
      BufferedImage read = ImageIO.read(saved.toFile());
      assertNotNull(read, name + " is an image");
      assertEquals(320, read.getWidth(), name);
      assertEquals(240, read.getHeight(), name);
    }
    writeDialogPictures();

    onEdt(() -> {
      dialog.closeButton().doClick();
      return null;
    });
    assertFalse(onEdt(() -> dialog.isDisplayable()), "Close disposes the dialog");
    assertNull(RendererClient.session().busyOwner(), "no job runs after Close");
    // The user chose Free, 320 x 240: the home holds it, as after Create photo.
    assertEquals(AspectRatio.FREE_RATIO, onEdt(() -> home.getEnvironment().getPhotoAspectRatio()));
    assertEquals(320, (int) onEdt(() -> home.getEnvironment().getPhotoWidth()));
    assertEquals(240, (int) onEdt(() -> home.getEnvironment().getPhotoHeight()));
  }

  /**
   * The dialog opens on the home's own proportions, size and time, as Create photo would show them: the proportions
   * and the width as stored, the height the proportions give the width (576 for 16:9 at 1024, where 700 is stored), and
   * the current camera's date and time in the machine's zone (BL-080). Opening writes nothing: the stored height stays.
   */
  @Test
  @Tag("BL-080")
  void opensWithTheHomesProportionsSizeAndTime() throws Exception {
    Home home = sixteenByNineHome();
    dialog = build(home);
    open(dialog);

    assertEquals(AspectRatio.RATIO_16_9, onEdt(() -> dialog.proportionsList().getSelectedItem()));
    assertEquals("16:9", onEdt(() -> shownLabel(dialog.proportionsList())), "the ratio as Create photo names it");
    assertTrue(onEdt(() -> dialog.proportionsList().isEnabled()), "the Default lens leaves the proportions free");
    assertEquals(1024, (int) onEdt(() -> (Integer) dialog.widthSpinner().getValue()));
    assertEquals(576, (int) onEdt(() -> (Integer) dialog.heightSpinner().getValue()), "1024 / (16/9), rounded");
    assertArrayEquals(new int[] {2027, 6, 21, 14, 0}, onEdt(() -> shownDateTime(dialog)), "21 June 2027, 14:00");
    String dateText = onEdt(() -> ((JSpinner.DefaultEditor) dialog.dateSpinner().getEditor()).getTextField().getText());
    assertTrue(dateText.contains("2027"), "the date shows its four-digit year: " + dateText);
    assertEquals(700, (int) onEdt(() -> home.getEnvironment().getPhotoHeight()), "opening writes nothing");
    assertTrue(onEdt(() -> dialog.dateSpinner().getParent() == dialog.timeSpinner().getParent()),
        "date and time on one row");
  }

  /**
   * What the user changes in GPU Photo goes into the home as Create photo writes it: the proportions and the height
   * they give, the size with its other side following the proportions, and the current camera's time; the other
   * camera's time is left alone. SH3D counts each as an unsaved change, as after Create photo.
   */
  @Test
  @Tag("BL-080")
  void aChangeInGpuPhotoIsWrittenIntoTheHome() throws Exception {
    Home home = sixteenByNineHome();
    long topCameraTime = onEdt(() -> home.getTopCamera().getTime());
    dialog = build(home, homeWindow(home), null, null);
    open(dialog);
    assertFalse(onEdt(home::isModified), "opening is no change");

    onEdt(() -> {
      dialog.proportionsList().setSelectedItem(AspectRatio.RATIO_4_3);
      return null;
    });
    assertEquals(AspectRatio.RATIO_4_3, onEdt(() -> home.getEnvironment().getPhotoAspectRatio()));
    assertEquals(1024, (int) onEdt(() -> home.getEnvironment().getPhotoWidth()));
    assertEquals(768, (int) onEdt(() -> home.getEnvironment().getPhotoHeight()), "1024 / (4/3)");
    assertEquals(768, (int) onEdt(() -> (Integer) dialog.heightSpinner().getValue()));

    onEdt(() -> {
      dialog.widthSpinner().setValue(1280);
      return null;
    });
    assertEquals(1280, (int) onEdt(() -> home.getEnvironment().getPhotoWidth()));
    assertEquals(960, (int) onEdt(() -> home.getEnvironment().getPhotoHeight()), "the height follows the width");
    assertEquals(960, (int) onEdt(() -> (Integer) dialog.heightSpinner().getValue()));

    onEdt(() -> {
      dialog.heightSpinner().setValue(600);
      return null;
    });
    assertEquals(800, (int) onEdt(() -> home.getEnvironment().getPhotoWidth()), "the width follows the height");
    assertEquals(600, (int) onEdt(() -> home.getEnvironment().getPhotoHeight()));
    assertEquals(800, (int) onEdt(() -> (Integer) dialog.widthSpinner().getValue()));

    onEdt(() -> {
      step(dialog.timeSpinner(), Calendar.HOUR_OF_DAY);   // the up arrow with the caret on the hour
      return null;
    });
    assertArrayEquals(new int[] {2027, 6, 21, 15, 0, 0},
        onEdt(() -> PhotoSettings.dateTimeFields(home.getCamera().getTime())), "one hour later");
    onEdt(() -> {
      step(dialog.dateSpinner(), Calendar.DAY_OF_MONTH);
      return null;
    });
    assertArrayEquals(new int[] {2027, 6, 22, 15, 0, 0},
        onEdt(() -> PhotoSettings.dateTimeFields(home.getCamera().getTime())), "one day later");
    assertEquals(topCameraTime, (long) onEdt(() -> home.getTopCamera().getTime()), "the other camera's time");
    assertTrue(onEdt(home::isModified), "SH3D marks the changes as unsaved, as after Create photo "
        + "(HomeController:693-731)");
  }

  /**
   * A change made to the home elsewhere (an open Create photo, the aerial view or the virtual visitor chosen) shows in
   * GPU Photo, which writes nothing back: the stored height stays what it was. Once closed, the dialog no longer
   * follows the home.
   */
  @Test
  @Tag("BL-080")
  void aChangeToTheHomeShowsInGpuPhoto() throws Exception {
    Home home = sixteenByNineHome();   // the virtual visitor at 21 June 2027, 14:00
    onEdt(() -> {
      home.getTopCamera().setTime(PhotoSettings.cameraTime(2027, 1, 10, 9, 30, 0));
      home.setCamera(home.getTopCamera());
      return null;
    });
    dialog = build(home);
    open(dialog);
    assertArrayEquals(new int[] {2027, 1, 10, 9, 30}, onEdt(() -> shownDateTime(dialog)), "the aerial view's time");

    onEdt(() -> {
      home.getEnvironment().setPhotoAspectRatio(AspectRatio.SQUARE_RATIO);
      return null;
    });
    assertEquals(AspectRatio.SQUARE_RATIO, onEdt(() -> dialog.proportionsList().getSelectedItem()));
    assertEquals(1024, (int) onEdt(() -> (Integer) dialog.heightSpinner().getValue()), "square at 1024");
    onEdt(() -> {
      home.getEnvironment().setPhotoWidth(800);
      return null;
    });
    assertEquals(800, (int) onEdt(() -> (Integer) dialog.widthSpinner().getValue()));
    assertEquals(800, (int) onEdt(() -> (Integer) dialog.heightSpinner().getValue()));
    assertEquals(700, (int) onEdt(() -> home.getEnvironment().getPhotoHeight()), "GPU Photo wrote nothing back");

    onEdt(() -> {
      home.getTopCamera().setTime(PhotoSettings.cameraTime(2027, 3, 5, 18, 45, 0));
      return null;
    });
    assertArrayEquals(new int[] {2027, 3, 5, 18, 45}, onEdt(() -> shownDateTime(dialog)), "the time follows");
    onEdt(() -> {
      home.setCamera(home.getObserverCamera());
      return null;
    });
    assertArrayEquals(new int[] {2027, 6, 21, 14, 0}, onEdt(() -> shownDateTime(dialog)), "the visitor's time");
    assertEquals(PhotoSettings.cameraTime(2027, 3, 5, 18, 45, 0), (long) onEdt(() -> home.getTopCamera().getTime()),
        "the aerial view keeps its time");

    onEdt(() -> {
      dialog.close();
      home.getEnvironment().setPhotoAspectRatio(AspectRatio.RATIO_2_1);
      home.getObserverCamera().setTime(PhotoSettings.cameraTime(2028, 2, 2, 8, 0, 0));
      return null;
    });
    assertEquals(AspectRatio.SQUARE_RATIO, onEdt(() -> dialog.proportionsList().getSelectedItem()),
        "a closed dialog no longer listens to the home");
    assertArrayEquals(new int[] {2027, 6, 21, 14, 0}, onEdt(() -> shownDateTime(dialog)));
  }

  /**
   * "3D view" proportions follow the shape of SH3D's 3D view: when the view is resized the height shown follows, and
   * nothing is written into the home (the stored height stays, the home is not modified) until the user's next change.
   * Once the dialog is closed it no longer listens to the view.
   */
  @Test
  @Tag("BL-080")
  void aResizeOfThe3DViewMovesTheShownHeightAndWritesNothingIntoTheHome() throws Exception {
    Home home = sixteenByNineHome();   // stored 1024 x 700
    onEdt(() -> {
      home.getEnvironment().setPhotoAspectRatio(AspectRatio.VIEW_3D_RATIO);
      return null;
    });
    HomeController homeController = homeWindow(home);
    Component view3D = onEdt(() -> {
      Object view = homeController.getHomeController3D().getView();
      return view instanceof Component ? (Component) view : null;
    });
    assumeTrue(view3D != null, "SH3D built no 3D view (no Java 3D)");
    dialog = build(home, homeController, null, null);
    open(dialog);
    assertFalse(onEdt(home::isModified), "opening is no change");

    onEdt(() -> {
      view3D.setSize(800, 400);   // 2:1: at 1024 wide the 3D view's proportions give 512
      return null;
    });
    waitUntil("the height follows the 3D view", 10, () -> (Integer) dialog.heightSpinner().getValue() == 512);
    onEdt(() -> {
      view3D.setSize(600, 600);
      return null;
    });
    waitUntil("and its next shape", 10, () -> (Integer) dialog.heightSpinner().getValue() == 1024);

    assertEquals(700, (int) onEdt(() -> home.getEnvironment().getPhotoHeight()), "the stored height is not rewritten");
    assertEquals(1024, (int) onEdt(() -> home.getEnvironment().getPhotoWidth()));
    assertEquals(AspectRatio.VIEW_3D_RATIO, onEdt(() -> home.getEnvironment().getPhotoAspectRatio()));
    assertFalse(onEdt(home::isModified), "a resize is not a change of the home");

    onEdt(() -> {
      dialog.close();
      view3D.setSize(400, 800);
      return null;
    });
    Thread.sleep(300);   // an event for a listener that was left behind would have come by now
    assertEquals(1024, (int) onEdt(() -> (Integer) dialog.heightSpinner().getValue()),
        "a closed dialog does not follow");
  }

  /**
   * Closing the dialog takes its listeners off both cameras and off the home's current-camera property: a closed
   * dialog neither follows the aerial view's time nor the camera the home switches to.
   */
  @Test
  @Tag("BL-080")
  void aClosedDialogNoLongerFollowsTheTopCameraOrTheCameraSwitch() throws Exception {
    Home home = sixteenByNineHome();   // the virtual visitor at 21 June 2027, 14:00
    onEdt(() -> {
      home.getTopCamera().setTime(PhotoSettings.cameraTime(2027, 1, 10, 9, 30, 0));
      return null;
    });
    dialog = build(home);
    open(dialog);
    onEdt(() -> {
      home.setCamera(home.getTopCamera());
      return null;
    });
    assertArrayEquals(new int[] {2027, 1, 10, 9, 30}, onEdt(() -> shownDateTime(dialog)),
        "while open: the camera switch");
    onEdt(() -> {
      home.getTopCamera().setTime(PhotoSettings.cameraTime(2027, 2, 11, 10, 31, 0));
      return null;
    });
    assertArrayEquals(new int[] {2027, 2, 11, 10, 31}, onEdt(() -> shownDateTime(dialog)), "while open: its time");

    onEdt(() -> {
      dialog.close();
      home.getTopCamera().setTime(PhotoSettings.cameraTime(2029, 3, 12, 11, 32, 0));
      return null;
    });
    assertArrayEquals(new int[] {2027, 2, 11, 10, 31}, onEdt(() -> shownDateTime(dialog)), "closed: the top camera");
    onEdt(() -> {
      home.setCamera(home.getObserverCamera());
      return null;
    });
    assertArrayEquals(new int[] {2027, 2, 11, 10, 31}, onEdt(() -> shownDateTime(dialog)), "closed: the camera switch");
  }

  /**
   * A Fisheye image is square and a Spherical one 2:1 whatever the proportions, so the list is off for those lenses,
   * as in Create photo (PhotoPanel:668-673); it shows the stored proportions and never writes the lens's own (GPU Photo
   * has no lens picker). The list follows the lens and the camera the home looks through.
   */
  @Test
  @Tag("BL-080")
  void aFisheyeOrSphericalLensLocksTheProportions() throws Exception {
    Home home = sixteenByNineHome();
    onEdt(() -> {
      home.getCamera().setLens(Camera.Lens.FISHEYE);
      return null;
    });
    dialog = build(home);
    open(dialog);
    assertFalse(onEdt(() -> dialog.proportionsList().isEnabled()), "off for the Fisheye");
    assertEquals(AspectRatio.RATIO_16_9, onEdt(() -> dialog.proportionsList().getSelectedItem()),
        "the stored proportions, not the lens's square");

    Camera.Lens[] lenses = {Camera.Lens.PINHOLE, Camera.Lens.SPHERICAL, Camera.Lens.NORMAL, Camera.Lens.FISHEYE};
    for (Camera.Lens lens : lenses) {
      onEdt(() -> {
        home.getCamera().setLens(lens);
        return null;
      });
      assertEquals(lens != Camera.Lens.FISHEYE && lens != Camera.Lens.SPHERICAL,
          onEdt(() -> dialog.proportionsList().isEnabled()), lens.name());
    }
    onEdt(() -> {
      home.setCamera(home.getTopCamera());   // the aerial view's lens is the Default one
      return null;
    });
    assertTrue(onEdt(() -> dialog.proportionsList().isEnabled()), "the aerial view's Default lens");
    onEdt(() -> {
      home.setCamera(home.getObserverCamera());
      return null;
    });
    assertFalse(onEdt(() -> dialog.proportionsList().isEnabled()), "back to the visitor's Fisheye");
    assertEquals(AspectRatio.RATIO_16_9, onEdt(() -> home.getEnvironment().getPhotoAspectRatio()),
        "no forced proportions were written");
    assertEquals(700, (int) onEdt(() -> home.getEnvironment().getPhotoHeight()), "nor a size");
  }

  /**
   * Review Focus 2, the anti-goal: GPU Photo changes nothing in the home the user did not change. Listeners on the
   * environment, both cameras and the home count every change from before the dialog is built (SH3D's controller and
   * window, whose listeners mark the home modified, are made first); opening the dialog, one Draft render at the home's
   * own size to its first preview, Stop and Close then fire none, and the home is not modified. The camera's time carries
   * seconds and milliseconds Create photo would have kept, which the date and time fields do not show: Render commits
   * those fields, and that must not write them back rounded.
   */
  @Test
  void openingAndRenderingChangeNothingInTheHome() throws Exception {
    Home home = smallHome(null);
    onEdt(() -> {
      home.getCamera().setTime(PhotoSettings.cameraTime(2027, 6, 21, 14, 0, 37) + 123);
      return null;
    });
    HomeController homeController = homeWindow(home);
    List<String> changes = new CopyOnWriteArrayList<String>();
    PropertyChangeListener counter = event -> changes.add(event.getSource().getClass().getSimpleName() + "."
        + event.getPropertyName() + ": " + event.getOldValue() + " -> " + event.getNewValue());
    onEdt(() -> {
      home.getEnvironment().addPropertyChangeListener(counter);
      home.getTopCamera().addPropertyChangeListener(counter);
      home.getObserverCamera().addPropertyChangeListener(counter);
      for (Home.Property property : Home.Property.values()) {
        home.addPropertyChangeListener(property, counter);
      }
      return null;
    });
    assertFalse(onEdt(home::isModified), "the new home is not modified");

    dialog = build(home, homeController, null, null);
    open(dialog);
    waitUntil("Render is enabled", 2 * (long) CONFIG.threshold("TH-02"), () -> dialog.renderButton().isEnabled());
    long clicked = System.nanoTime();
    onEdt(() -> {
      dialog.qualityButton("draft").doClick();
      dialog.renderButton().doClick();
      return null;
    });
    waitUntil("the first preview", FIRST_FRAME_LIMIT_S, () -> dialog.previewImage() != null
        && dialog.stopButton().isEnabled());
    onEdt(() -> {
      dialog.stopButton().doClick();
      return null;
    });
    waitUntil("the job is stopped", RENDER_LIMIT_S, () -> dialog.renderButton().isEnabled()
        && !dialog.stopButton().isEnabled());
    waitUntilTheRendererIsIdle(clicked);
    onEdt(() -> {
      dialog.closeButton().doClick();
      return null;
    });

    assertEquals(Collections.emptyList(), new ArrayList<String>(changes), "changes to the home");
    assertFalse(onEdt(home::isModified), "the home is not modified");
  }

  /**
   * SH3D's controller of {@code home} with its window built, as SH3D has them before GPU Photo opens: the window's
   * listeners are the ones that mark the home modified on a change to its photo settings or a camera's time
   * (HomeController:373-377, :471, :693-731).
   */
  private static HomeController homeWindow(Home home) throws Exception {
    return onEdt(() -> {
      HomeController controller = new HomeController(home, new DefaultUserPreferences(), new SwingViewFactory());
      controller.getView();
      return controller;
    });
  }

  /** The label the list shows for its selected proportions. */
  private static String shownLabel(JComboBox<AspectRatio> list) {
    Component shown = list.getRenderer().getListCellRendererComponent(new JList<AspectRatio>(),
        (AspectRatio) list.getSelectedItem(), -1, false, false);
    return ((JLabel) shown).getText();
  }

  /** The date and time the spinners show, in the machine's zone: {year, month 1-12, day, hour, minute}. */
  private static int[] shownDateTime(GpuPhotoDialog shown) {
    Calendar date = new GregorianCalendar();
    date.setTime((Date) shown.dateSpinner().getValue());
    Calendar time = new GregorianCalendar();
    time.setTime((Date) shown.timeSpinner().getValue());
    return new int[] {date.get(Calendar.YEAR), date.get(Calendar.MONTH) + 1, date.get(Calendar.DAY_OF_MONTH),
        time.get(Calendar.HOUR_OF_DAY), time.get(Calendar.MINUTE)};
  }

  /** What the spinner's up arrow does with the caret on {@code field}. */
  private static void step(JSpinner spinner, int field) {
    SpinnerDateModel model = (SpinnerDateModel) spinner.getModel();
    model.setCalendarField(field);
    spinner.setValue(model.getNextValue());
  }

  /**
   * A home whose stored photo settings are 16:9 and 1024 wide, with a stored height that is not 16:9's (700, so a
   * height of 576 shown is the proportions' rule), and whose current camera, the virtual visitor, is at 21 June 2027,
   * 14:00.
   */
  private static Home sixteenByNineHome() throws Exception {
    Home home = smallHome(null);
    return onEdt(() -> {
      PhotoSettings.writeProportions(home.getEnvironment(), AspectRatio.RATIO_16_9);
      PhotoSettings.writeSize(home.getEnvironment(), 1024, 700);
      PhotoSettings.writeTime(home, PhotoSettings.cameraTime(2027, 6, 21, 14, 0, 0));
      return home;
    });
  }

  /**
   * Only the Fisheye, the one lens the renderer still draws as the Default lens, is named under the size row ("The
   * Fisheye lens is not rendered yet: GPU Photo renders this view with the Default lens."); the Default lens
   * (pinhole), Depth of field and Spherical, which render since renderer 0.8.0, leave the line blank. The line follows
   * the home's camera when the dialog is activated again, as it does after SH3D's own camera dialog closes. The home
   * is this test's own (as every test's), so its camera can be changed. No render: the line does not depend on the
   * renderer.
   */
  @Test
  @Tag("BL-009")
  void BL_009_theLensLineNamesTheFisheyeOnly() throws Exception {
    Home home = smallHome(null);
    onEdt(() -> {
      home.getCamera().setLens(Camera.Lens.FISHEYE);
      return null;
    });
    dialog = build(home);
    open(dialog);

    String fisheye = onEdt(() -> dialog.lensNotYetText());
    assertTrue(fisheye.startsWith("The Fisheye lens is not rendered yet: "), fisheye);
    assertTrue(fisheye.endsWith("with the Default lens."), fisheye);
    assertEquals(MessageFormat.format(LABELS.getString("GPU_PHOTO.lensNotYet"), "Fisheye"), fisheye);

    Camera.Lens[] lenses = {Camera.Lens.PINHOLE, Camera.Lens.SPHERICAL, Camera.Lens.NORMAL, Camera.Lens.FISHEYE,
        Camera.Lens.PINHOLE};
    for (int i = 0; i < lenses.length; i++) {
      Camera.Lens lens = lenses[i];
      onEdt(() -> {
        home.getCamera().setLens(lens);
        // The dialog is the active window already, so AWT would swallow an activation sent through dispatchEvent:
        // hand the event to the dialog's own listeners, which is what AWT does when SH3D's dialog closes.
        WindowEvent activated = new WindowEvent(dialog, WindowEvent.WINDOW_ACTIVATED);
        for (WindowListener listener : dialog.getWindowListeners()) {
          listener.windowActivated(activated);
        }
        return null;
      });
      String line = onEdt(() -> dialog.lensNotYetText());
      if (lens != Camera.Lens.FISHEYE) {
        assertEquals(" ", line, lens.name() + " leaves the line blank");
        assertFalse(onEdt(() -> dialog.lensNotYetShown()), lens.name() + " hides it: no blank gap under Size (F2)");
      } else {
        assertTrue(onEdt(() -> dialog.lensNotYetShown()), "the Fisheye shows it");
        assertEquals(MessageFormat.format(LABELS.getString("GPU_PHOTO.lensNotYet"), "Fisheye"), line, lens.name());
        assertTrue(line.startsWith("The Fisheye lens is not rendered yet: "), line);
        assertTrue(onEdt(() -> dialog.lensNotYetFits()), "the line is not cut off in the dialog: " + line);
      }
    }
  }

  /**
   * The Ceiling lights box sits on the Quality row and starts from the home's setting, a ceiling light colour above 0
   * as SH3D's photo panel reads it (PhotoPanel:440); it never changes the home. What it says goes into the job's
   * package: no {@code lights.ceiling} with the box off, one entry for the small room with it on (AC-19-1).
   */
  @Test
  @Tag("AC-19-1")
  void theCeilingBoxStartsFromTheHome() throws Exception {
    Home dark = smallHome(null);
    onEdt(() -> {
      dark.getEnvironment().setCeillingLightColor(0);
      return null;
    });
    dialog = build(dark);
    open(dialog);
    assertFalse(onEdt(() -> dialog.ceilingLightsBox().isSelected()), "a home whose ceiling light colour is 0");
    assertEquals(LABELS.getString("GPU_PHOTO.ceilingLights"), onEdt(() -> dialog.ceilingLightsBox().getText()));
    assertTrue(onEdt(() -> dialog.ceilingLightsBox().getParent() == dialog.qualityButton("draft").getParent()),
        "on the Quality row");
    onEdt(() -> {
      dialog.close();
      return null;
    });

    Home home = smallHome(null);   // a new home: SH3D's default ceiling light colour, 0xD0D0D0 (HomeEnvironment:139)
    int colour = home.getEnvironment().getCeillingLightColor();
    assertTrue(colour > 0);
    onEdt(() -> {   // the size the renders below ask for, so that setting it changes nothing in the home
      PhotoSettings.writeProportions(home.getEnvironment(), AspectRatio.FREE_RATIO);
      PhotoSettings.writeSize(home.getEnvironment(), 160, 120);
      return null;
    });
    dialog = build(home, homeWindow(home), null, null);   // with SH3D's window, whose listeners mark a change modified
    boolean modified = home.isModified();
    open(dialog);
    assertTrue(onEdt(() -> dialog.ceilingLightsBox().isSelected()), "the home's ceiling lights are on");
    waitUntil("Render is enabled", 2 * (long) CONFIG.threshold("TH-02"), () -> dialog.renderButton().isEnabled());

    Path jobsRoot = OUT.resolve("jobs");
    JsonNode off = renderWithTheBox(false, jobsRoot);
    JsonNode on = renderWithTheBox(true, jobsRoot);

    assertEquals(0, off.get("lights").get("ceiling").size(), "the box off: no ceiling light");
    JsonNode ceiling = on.get("lights").get("ceiling");
    assertEquals(1, ceiling.size(), "the box on: one for the small home's one room");
    assertEquals(home.getRooms().get(0).getId(), ceiling.get(0).get("roomId").asText());
    assertEquals(colour, home.getEnvironment().getCeillingLightColor(), "the home's setting is left alone");
    assertEquals(modified, home.isModified(), "the home is not modified");
  }

  /** Sets the box, renders a small draft to its end and returns the job's package JSON. */
  private JsonNode renderWithTheBox(boolean ceilingLights, Path jobsRoot) throws Exception {
    Set<Path> before = jobFolders(jobsRoot);
    onEdt(() -> {
      dialog.ceilingLightsBox().setSelected(ceilingLights);
      return null;
    });
    renderToTheEnd(dialog, "draft", 160, 120);
    Set<Path> after = jobFolders(jobsRoot);
    after.removeAll(before);
    assertEquals(1, after.size(), "one new job folder: " + after);
    return new ObjectMapper().readTree(after.iterator().next().resolve(RenderJsonWriter.JSON_NAME).toFile());
  }

  @Test
  void closingTheDialogWhileItRendersStopsTheJobAndTheNextDialogRenders() throws Exception {
    Home home = smallHome(null);
    dialog = build(home);
    open(dialog);
    waitUntil("Render is enabled", 2 * (long) CONFIG.threshold("TH-02"), () -> dialog.renderButton().isEnabled());
    renderUntilTheFirstPreview(dialog, "standard", 1024, 768);
    assertNotNull(RendererClient.session().busyOwner(), "the job still runs when Close is clicked");

    long closed = System.nanoTime();
    onEdt(() -> {
      dialog.closeButton().doClick();
      return null;
    });
    assertFalse(onEdt(() -> dialog.isDisplayable()), "Close disposes the dialog");
    double idle = waitUntilTheRendererIsIdle(closed);
    System.out.printf("Close mid-render: renderer idle %.2f s after Close (TH-05 %s s + %s s)%n", idle,
        CONFIG.threshold("TH-05"), STOP_SLACK_S);

    dialog = build(home);   // GPU Photo… again: a new dialog and a new controller
    open(dialog);
    waitUntil("Render is enabled again", 2 * (long) CONFIG.threshold("TH-02"),
        () -> dialog.renderButton().isEnabled());
    double took = renderToTheEnd(dialog, "draft", 320, 240);
    System.out.printf("next dialog after Close: Draft 320 x 240 in %.2f s (%s)%n", took,
        onEdt(() -> dialog.statusText()));
  }

  /**
   * GPU Photo… and the home-closed hook through SH3D's own plugin machinery: a {@link PluginManager} reads
   * ApplicationPlugin.properties from a plugin file holding only that (the classes come from this class path, the
   * plugin class loader's parent), a {@link HomePluginController} hands itself to the plugin as SH3D does, the action
   * opens one dialog per home, and {@code deleteHome} (SH3D closing the home) calls
   * {@link sh3dgpu.plugin.GpuRenderPlugin#destroy()}, which closes the dialog and so stops the running job. Its job
   * folder lies in {@code sunroom.jobs} ({@code sunroom.out/plugin-jobs}), never in the user's own
   * {@code %LOCALAPPDATA%\Sunroom\jobs}, whose marked folders GPU Photo's keep-{@code client.keepJobs} prune would
   * otherwise delete (Plan 1 backlog, 19 Nov).
   */
  @Test
  void closingTheHomeWhileItRendersClosesItsDialogAndStopsTheJob() throws Exception {
    String jobsProperty = System.getProperty(SunroomFolders.JOBS_PROPERTY);
    assertNotNull(jobsProperty, "tools/windows_test.sh sets -D" + SunroomFolders.JOBS_PROPERTY);
    Path testJobs = Paths.get(jobsProperty).toAbsolutePath();
    Path userJobs = SunroomFolders.jobsRoot(System.getenv(), System.getProperty("user.home")).toAbsolutePath();
    assertFalse(testJobs.startsWith(userJobs), testJobs + " is not in the user's jobs folder " + userJobs);
    Set<Path> testJobsBefore = jobFolders(testJobs);
    Set<Path> userJobsBefore = jobFolders(userJobs);
    String settingsProperty = System.getProperty(SunroomFolders.SETTINGS_PROPERTY);
    assertNotNull(settingsProperty, "tools/windows_test.sh sets -D" + SunroomFolders.SETTINGS_PROPERTY);
    Path testSettings = Paths.get(settingsProperty).toAbsolutePath();
    Path userSettings = SunroomFolders.root(System.getenv(), System.getProperty("user.home")).toAbsolutePath();
    assertFalse(testSettings.startsWith(userSettings), testSettings + " is not in the user's Sunroom folder "
        + userSettings);
    PluginManager manager = new PluginManager(new URL[] {pluginFile()});
    Home home = smallHome(null);
    TestApplication application = onEdt(TestApplication::new);
    PluginAction gpuPhoto = onEdt(() -> {
      application.addHome(home);
      HomePluginController controller = new HomePluginController(home, application, new SwingViewFactory(), null,
          manager);
      List<Plugin> plugins = controller.getPlugins();
      assertEquals(1, plugins.size(), "the plugin SH3D loads");
      for (PluginAction action : plugins.get(0).getActions()) {
        if (LABELS.getString("GPU_PHOTO.NAME").equals(action.getPropertyValue(PluginAction.Property.NAME))) {
          return action;
        }
      }
      throw new AssertionError("no GPU Photo action");
    });

    onEdt(() -> {
      gpuPhoto.execute();
      return null;
    });
    dialog = onEdt(GpuPhotoDialogWinTest::theOpenDialog);
    onEdt(() -> {
      gpuPhoto.execute();   // a second click brings the same dialog to the front
      return null;
    });
    assertTrue(dialog == onEdt(GpuPhotoDialogWinTest::theOpenDialog), "one dialog per home");
    waitUntil("Render is enabled", 2 * (long) CONFIG.threshold("TH-02"), () -> dialog.renderButton().isEnabled());
    renderUntilTheFirstPreview(dialog, "standard", 1024, 768);
    assertNotNull(RendererClient.session().busyOwner(), "the job still runs when the home closes");
    Path settingsFile = testSettings.resolve(QualityMemory.FILE_NAME);
    assertTrue(Files.isRegularFile(settingsFile), "GPU Photo... kept the quality in sunroom.settings: " + settingsFile);
    assertEquals("standard", new QualityMemory(settingsFile).preset(), "the quality the Render used");
    Set<Path> newTestJobs = jobFolders(testJobs);
    newTestJobs.removeAll(testJobsBefore);
    Set<Path> newUserJobs = jobFolders(userJobs);
    newUserJobs.removeAll(userJobsBefore);
    System.out.printf("GPU Photo... job folder: %s (user's jobs folder gained %s)%n", newTestJobs, newUserJobs);
    assertEquals(1, newTestJobs.size(), "GPU Photo...'s job folder lies in sunroom.jobs " + testJobs + ": "
        + newTestJobs + "; new in the user's " + userJobs + ": " + newUserJobs);
    Path jobFolder = newTestJobs.iterator().next();
    assertTrue(jobFolder.startsWith(testJobs) && !jobFolder.startsWith(userJobs), jobFolder.toString());
    for (Path gained : newUserJobs) {
      assertFalse(gained.getFileName().toString().startsWith(UNSAVED_HOME_JOB),
          "this test's unsaved home wrote a job folder into the user's jobs folder: " + gained);
    }

    long closed = System.nanoTime();
    onEdt(() -> {
      application.deleteHome(home);   // what SH3D does when the home is closed: PluginManager calls destroy()
      return null;
    });
    assertFalse(onEdt(() -> dialog.isDisplayable()), "closing the home closes its GPU Photo dialog");
    double idle = waitUntilTheRendererIsIdle(closed);
    System.out.printf("home closed mid-render: renderer idle %.2f s after deleteHome (TH-05 %s s + %s s)%n", idle,
        CONFIG.threshold("TH-05"), STOP_SLACK_S);
  }

  // ---- Support file… (R7) ----

  /**
   * Support file… writes a zip whose about.txt holds the dialog's own device line and the renderer's version; with the
   * two boxes unticked it holds no image. The chooser is the test's, so no file dialog opens; the zip goes to
   * {@code sunroom.out/support}, and the picture of the window to {@code sunroom.out/support-window.png}.
   */
  @Test
  @Tag("R7")
  void theSupportButtonWritesAZipWithTheDialogsFacts() throws Exception {
    String gpuName = hello.devices().get(0).name();
    dialog = build(smallHome(null));
    open(dialog);
    waitUntil("the device line names the GPU", 2 * (long) CONFIG.threshold("TH-02"),
        () -> dialog.deviceLineText().contains(gpuName));
    String deviceLine = onEdt(() -> dialog.deviceLineText());
    Path zip = OUT.resolve("support").resolve("test.zip");
    Files.createDirectories(zip.getParent());
    Files.deleteIfExists(zip);
    onEdt(() -> {
      dialog.setSupportChooser(parent -> zip);
      return null;
    });

    assertTrue(onEdt(() -> dialog.supportButton().isEnabled()), "Support file… is on");
    assertEquals(LABELS.getString("GPU_PHOTO.supportFile"), onEdt(() -> dialog.supportButton().getText()));
    onEdt(() -> {
      dialog.supportButton().doClick();
      return null;
    });
    SupportWindow window = onEdt(() -> dialog.supportWindow());
    assertNotNull(window, "the button opens the window");
    waitUntil("the entries are listed", 30, () -> window.listedEntries().contains("about.txt"));
    assertFalse(onEdt(() -> window.sceneBox().isSelected()));
    assertFalse(onEdt(() -> window.imagesBox().isSelected()));
    assertFalse(onEdt(() -> window.listedEntries().contains("last-job/final.png")), "the images box is unticked");
    String lastJob = onEdt(() -> window.lastJobText());
    String namesAJob = LABELS.getString("GPU_PHOTO.support.lastJob").split("\\{")[0];   // "Last job: "
    assertTrue(lastJob.equals(LABELS.getString("GPU_PHOTO.support.noJob")) || lastJob.startsWith(namesAJob),
        "the window names the last job, or says there is none: " + lastJob);
    writePicture(window, "support-window.png");
    onEdt(() -> {
      dialog.supportButton().doClick();   // a second click brings the same window to the front
      return null;
    });
    assertTrue(window == onEdt(() -> dialog.supportWindow()), "one support window");

    onEdt(() -> {
      window.saveButton().doClick();
      return null;
    });
    waitUntil("the zip is saved", 60, () -> window.messageText().startsWith("Saved to"));

    String about = zipText(zip, "about.txt");
    System.out.println("support about.txt:\n" + about);
    assertTrue(about.contains("device: " + deviceLine), "the device line as shown: " + about);
    assertTrue(about.contains("renderer: " + hello.renderer()), about);
    assertTrue(about.contains("luxcore: " + hello.luxcore()), about);
    assertTrue(about.contains("plugin: wintest"), about);
    assertTrue(about.contains("sh3d: "), about);
    assertTrue(about.contains("java: ") && about.contains("os: "), about);
    assertFalse(about.toLowerCase(Locale.ROOT).contains(System.getProperty("user.home").toLowerCase(Locale.ROOT)),
        "the user's home folder is hidden: " + about);
    try (ZipFile file = new ZipFile(zip.toFile())) {
      assertNull(file.getEntry("last-job/final.png"), "no image: the box was not ticked");
      assertNull(file.getEntry("last-job/preview.png"));
      assertNotNull(file.getEntry("nvidia-smi.txt"));
      // m47: the real logs and the job's files are in the zip too, so the whole zip is looked through, not about.txt
      String home = System.getProperty("user.home").toLowerCase(Locale.ROOT).replace('\\', '/');
      for (ZipEntry inTheZip : Collections.list(file.entries())) {
        String entry = inTheZip.getName();
        if (entry.endsWith(".txt") || entry.endsWith(".log") || entry.endsWith(".json")) {
          String text = zipText(zip, entry).toLowerCase(Locale.ROOT).replaceAll("[\\\\/]+", "/");
          assertFalse(text.contains(home), "the user's home folder is hidden in " + entry);
        }
      }
    }
    onEdt(() -> {
      dialog.close();
      return null;
    });
    assertFalse(onEdt(() -> window.isDisplayable()), "the support window goes with the dialog");
  }

  /** A renderer that was never installed: the button is on, and the zip says the renderer did not start. */
  @Test
  @Tag("R7")
  void theSupportButtonWorksWithNoRenderer() throws Exception {
    dialog = build(smallHome(null), null, new NoRenderer());
    open(dialog);
    waitUntil("the renderer is reported missing", 30,
        () -> dialog.deviceLineText().equals(LABELS.getString("GPU_PHOTO.noRenderer")));
    Path zip = OUT.resolve("support").resolve("no-renderer.zip");
    Files.createDirectories(zip.getParent());
    Files.deleteIfExists(zip);
    onEdt(() -> {
      dialog.setSupportChooser(parent -> zip);
      return null;
    });

    assertTrue(onEdt(() -> dialog.supportButton().isEnabled()), "Support file… is on without a renderer");
    onEdt(() -> {
      dialog.supportButton().doClick();
      return null;
    });
    SupportWindow window = onEdt(() -> dialog.supportWindow());
    waitUntil("the entries are listed", 30, () -> window.listedEntries().contains("about.txt"));
    onEdt(() -> {
      window.saveButton().doClick();
      return null;
    });
    waitUntil("the zip is saved", 60, () -> window.messageText().startsWith("Saved to"));

    String about = zipText(zip, "about.txt");
    assertTrue(about.contains("renderer: not started"), about);
    assertTrue(about.contains("luxcore: not started"), about);
    assertTrue(about.contains("device: " + LABELS.getString("GPU_PHOTO.noRenderer")), about);
    assertTrue(about.contains("message: "), "the reason the renderer cannot be used: " + about);
  }

  // ---- the dialog ----

  /**
   * Builds the dialog and its controller on the event thread, as GPU Photo… does, without showing it. The dialog
   * keeps no quality (the 5-argument constructor), so no test writes the user's settings.
   */
  private static GpuPhotoDialog build(Home home) throws Exception {
    return build(home, null, null);
  }

  /**
   * As {@link #build(Home)}, with the {@code memory} the dialog opens on and writes to (null: none is kept) and the
   * {@code renderer} its controller uses (null: the real session's).
   */
  private static GpuPhotoDialog build(Home home, QualityMemory memory, Renderer renderer) throws Exception {
    return build(home, onEdt(() -> new HomeController(home, new DefaultUserPreferences(), new SwingViewFactory())),
        memory, renderer);
  }

  /** As {@link #build(Home, QualityMemory, Renderer)}, with SH3D's controller of the home made beforehand. */
  private static GpuPhotoDialog build(Home home, HomeController homeController, QualityMemory memory,
                                      Renderer renderer) throws Exception {
    return build(home, homeController, memory, renderer, null);
  }

  /** As above, with the controller's {@code setup}; null for {@link WinTestKit#setup}. */
  private static GpuPhotoDialog build(Home home, HomeController homeController, QualityMemory memory,
                                      Renderer renderer, RendererSetup setup) throws Exception {
    JobFolders jobs = new JobFolders(OUT.resolve("jobs"), (int) CONFIG.tunable("client.keepJobs"));
    return onEdt(() -> {
      GpuPhotoDialog built = memory != null
          ? new GpuPhotoDialog(null, home, homeController, CONFIG, LABELS, memory)
          : new GpuPhotoDialog(null, home, homeController, CONFIG, LABELS);
      Renderer used = renderer != null ? renderer : RendererClient.session();
      GpuPhotoController controller = new GpuPhotoController(home, homeController.getVersion(), "wintest", used,
          setup != null ? setup : WinTestKit.setup(used), SceneExporter::export, jobs, EventQueue::invokeLater, WORKER, System::nanoTime,
          CONFIG, LABELS, built);
      built.attach(controller);
      return built;
    });
  }

  /** What GPU Photo… does once the dialog is built: the controller opens, then the dialog shows. */
  private static void open(GpuPhotoDialog dialog) throws Exception {
    onEdt(() -> {
      dialog.controller().open();
      dialog.setVisible(true);
      return null;
    });
  }

  /** Sets the size and the quality, clicks Render, and waits for the job's first preview with Stop offered. */
  private static void renderUntilTheFirstPreview(GpuPhotoDialog shown, String preset, int width, int height)
      throws Exception {
    clickRender(shown, preset, width, height);
    waitUntil("the first preview", FIRST_FRAME_LIMIT_S, () -> shown.previewImage() != null
        && shown.stopButton().isEnabled());
  }

  /** Renders to the end and checks it ended as Done with no error; returns the seconds from the click. */
  private static double renderToTheEnd(GpuPhotoDialog shown, String preset, int width, int height) throws Exception {
    long clicked = System.nanoTime();
    clickRender(shown, preset, width, height);
    waitUntil("the render ends", RENDER_LIMIT_S, () -> shown.renderButton().isEnabled()
        && !shown.stopButton().isEnabled());
    double took = seconds(clicked);
    String status = onEdt(() -> shown.statusText());
    String message = onEdt(() -> shown.messageText());
    String done = MessageFormat.format(LABELS.getString("GPU_PHOTO.done"), "");
    assertTrue(status.startsWith(done), "the job ran to its end: " + status + " / " + message);
    assertFalse(onEdt(() -> shown.messageShownAsError()), "no error: " + message);
    return took;
  }

  private static void clickRender(GpuPhotoDialog shown, String preset, int width, int height) throws Exception {
    clickRender(shown, preset, width, height, null);
  }

  /** As above, with Custom's minutes set first when {@code minutes} is not null (the quality is then {@code custom}). */
  private static void clickRender(GpuPhotoDialog shown, String preset, int width, int height, Integer minutes)
      throws Exception {
    onEdt(() -> {
      shown.proportionsList().setSelectedItem(AspectRatio.FREE_RATIO);
      shown.widthSpinner().setValue(width);
      shown.heightSpinner().setValue(height);
      shown.qualityButton(preset).doClick();
      if (minutes != null) {
        shown.minutesSpinner().setValue(minutes);
      }
      shown.renderButton().doClick();
      return null;
    });
  }

  /**
   * Waits until no job holds the renderer, at most TH-05 (the stop latency, after which the client kills a renderer
   * that did not stop) plus {@link #STOP_SLACK_S}; returns the seconds since {@code since}.
   */
  private static double waitUntilTheRendererIsIdle(long since) throws Exception {
    double limit = CONFIG.threshold("TH-05") + STOP_SLACK_S;
    while (RendererClient.session().busyOwner() != null) {
      assertTrue(seconds(since) <= limit, "the renderer is still busy " + seconds(since) + " s after closing, "
          + "limit TH-05 + " + STOP_SLACK_S + " = " + limit + " s: the job was not stopped");
      Thread.sleep(POLL_MS);
    }
    return seconds(since);
  }

  /** The marked job folders ({@link JobFolders#MARKER}) in {@code root}, absolute; none when it does not exist. */
  private static Set<Path> jobFolders(Path root) throws IOException {
    Set<Path> folders = new HashSet<Path>();
    if (!Files.isDirectory(root)) {
      return folders;
    }
    try (DirectoryStream<Path> entries = Files.newDirectoryStream(root)) {
      for (Path entry : entries) {
        if (Files.isRegularFile(entry.resolve(JobFolders.MARKER))) {
          folders.add(entry.toAbsolutePath());
        }
      }
    }
    return folders;
  }

  /** The one GPU Photo dialog that is open (displayable); fails if there is none or more than one. */
  private static GpuPhotoDialog theOpenDialog() {
    List<GpuPhotoDialog> open = new ArrayList<GpuPhotoDialog>();
    for (Window window : Window.getWindows()) {
      if (window instanceof GpuPhotoDialog && window.isDisplayable()) {
        open.add((GpuPhotoDialog) window);
      }
    }
    assertEquals(1, open.size(), "open GPU Photo dialogs");
    return open.get(0);
  }

  /** The text of {@code entry} of the zip. */
  private static String zipText(Path zip, String entry) throws IOException {
    try (ZipFile file = new ZipFile(zip.toFile())) {
      assertNotNull(file.getEntry(entry), entry + " is in the zip");
      try (InputStream in = file.getInputStream(file.getEntry(entry))) {
        ByteArrayOutputStream read = new ByteArrayOutputStream();
        byte[] buffer = new byte[4096];
        for (int count = in.read(buffer); count >= 0; count = in.read(buffer)) {
          read.write(buffer, 0, count);
        }
        return new String(read.toByteArray(), StandardCharsets.UTF_8);
      }
    }
  }

  /** {@code window} painted from its root pane into {@code sunroom.out/<name>}. */
  private static void writePicture(JDialog window, String name) throws Exception {
    BufferedImage painted = onEdt(() -> paint(window));
    ImageIO.write(painted, "png", OUT.resolve(name).toFile());
  }

  private static BufferedImage paint(JDialog window) {
    BufferedImage image = new BufferedImage(window.getRootPane().getWidth(), window.getRootPane().getHeight(),
        BufferedImage.TYPE_INT_RGB);
    Graphics2D graphics = image.createGraphics();
    try {
      window.getRootPane().paint(graphics);
    } finally {
      graphics.dispose();
    }
    return image;
  }

  /**
   * The dialog as it looks, for the gate pack: {@code gpu-photo-dialog.png} painted from its root pane (always), and
   * {@code gpu-photo-dialog-screen.png} captured from the screen with its title bar (when the desktop allows it).
   */
  private void writeDialogPictures() throws Exception {
    writePicture(dialog, "gpu-photo-dialog.png");
    Rectangle bounds = onEdt(() -> {
      dialog.toFront();
      return dialog.getBounds();
    });
    Thread.sleep(300);   // lets the window manager bring it up
    try {
      BufferedImage screen = new Robot().createScreenCapture(bounds);
      ImageIO.write(screen, "png", OUT.resolve("gpu-photo-dialog-screen.png").toFile());
    } catch (AWTException | SecurityException noCapture) {
      System.out.println("no screen capture of the dialog: " + noCapture);
    }
  }

  // ---- helpers ----

  /** Polls {@code condition} on the event thread until it holds; fails after {@code limitSeconds}. */
  private static void waitUntil(String what, long limitSeconds, Callable<Boolean> condition) throws Exception {
    long limit = System.nanoTime() + TimeUnit.SECONDS.toNanos(limitSeconds);
    while (!onEdt(condition)) {
      assertTrue(System.nanoTime() < limit, what + " within " + limitSeconds + " s");
      Thread.sleep(POLL_MS);
    }
  }

  private static double seconds(long since) {
    return (System.nanoTime() - since) / 1e9;
  }

  /**
   * A renderer that is not installed: its hello fails as the client's does, and no job can start, through a hold
   * either.
   */
  private static final class NoRenderer implements Renderer {
    @Override
    public CompletableFuture<Hello> hello() {
      CompletableFuture<Hello> failed = new CompletableFuture<Hello>();
      failed.completeExceptionally(new RendererUnavailableException(Reason.of("notInstalled",
          "No renderer found: C:\\Sunroom\\renderer does not exist (the install folder)", "C:\\Sunroom\\renderer",
          "the install folder")));
      return failed;
    }

    @Override
    public RenderHandle render(RenderRequest request, String owner, JobListener listener)
        throws RendererUnavailableException {
      throw new RendererUnavailableException(Reason.of("clientClosed", "The renderer client is closed"));
    }

    @Override
    public RendererHold hold(String owner) {
      return new RendererHold() {
        @Override
        public String owner() {
          return owner;
        }

        @Override
        public RenderHandle render(RenderRequest request, JobListener listener) {
          return NoRenderer.this.render(request, owner, listener);
        }

        @Override
        public void release() {
        }
      };
    }

    @Override
    public CompletableFuture<Toned> tone(Path job, double exposureEv) {
      CompletableFuture<Toned> failed = new CompletableFuture<Toned>();
      failed.completeExceptionally(new IllegalStateException("no renderer"));
      return failed;
    }

    @Override
    public RendererCommand command() {
      return RendererCommand.missing(RendererCommand.Origin.INSTALL_FOLDER, null, Reason.of("notInstalled",
          "No renderer found: C:\\Sunroom\\renderer does not exist (the install folder)", "C:\\Sunroom\\renderer",
          "the install folder"));
    }

    @Override
    public void refresh() {
    }

    @Override
    public boolean endRenderer() {
      return true;
    }

    @Override
    public String busyOwner() {
      return null;
    }

    @Override
    public void addBusyListener(Runnable listener) {
    }

    @Override
    public void removeBusyListener(Runnable listener) {
    }
  }
}
