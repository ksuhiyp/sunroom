// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static sh3dgpu.WinTestKit.WORKER;
import static sh3dgpu.WinTestKit.onEdt;
import static sh3dgpu.WinTestKit.smallHome;

import com.eteks.sweethome3d.io.DefaultUserPreferences;
import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.HomeApplication;
import com.eteks.sweethome3d.model.HomeRecorder;
import com.eteks.sweethome3d.model.UserPreferences;
import com.eteks.sweethome3d.plugin.HomePluginController;
import com.eteks.sweethome3d.plugin.Plugin;
import com.eteks.sweethome3d.plugin.PluginAction;
import com.eteks.sweethome3d.plugin.PluginManager;
import com.eteks.sweethome3d.swing.SwingViewFactory;
import com.eteks.sweethome3d.viewcontroller.HomeController;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.awt.AWTException;
import java.awt.EventQueue;
import java.awt.Graphics2D;
import java.awt.Rectangle;
import java.awt.Robot;
import java.awt.Window;
import java.awt.event.WindowEvent;
import java.awt.event.WindowListener;
import java.awt.image.BufferedImage;
import java.io.IOException;
import java.io.InputStream;
import java.net.URL;
import java.nio.file.DirectoryStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.text.MessageFormat;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.ResourceBundle;
import java.util.Set;
import java.util.concurrent.Callable;
import java.util.concurrent.TimeUnit;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;
import javax.imageio.ImageIO;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import sh3dgpu.exporter.ExportConfig;
import sh3dgpu.exporter.RenderJsonWriter;
import sh3dgpu.exporter.SceneExporter;
import sh3dgpu.sidecar.JobFolders;
import sh3dgpu.sidecar.RendererClient;
import sh3dgpu.sidecar.RendererMessages.Hello;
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

  @AfterEach
  void closeTheDialog() throws Exception {
    if (dialog != null) {
      onEdt(() -> {
        dialog.close();
        return null;
      });
    }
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

  @Test
  void aDraftRenderThroughTheDialogIsPreviewedSavedAtItsSizeAndClosedWithNoJobLeft() throws Exception {
    Home home = smallHome(null);
    int storedWidth = home.getEnvironment().getPhotoWidth();
    int storedHeight = home.getEnvironment().getPhotoHeight();
    dialog = build(home);
    boolean modified = home.isModified();
    open(dialog);
    waitUntil("Render is enabled", 2 * (long) CONFIG.threshold("TH-02"), () -> dialog.renderButton().isEnabled());
    assertEquals(storedWidth, (int) onEdt(() -> (Integer) dialog.widthSpinner().getValue()),
        "the size starts as the home's stored photo size");

    long clicked = System.nanoTime();
    onEdt(() -> {
      dialog.keepProportionsBox().setSelected(false);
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
    assertEquals(modified, home.isModified(), "the home is not modified");
    assertEquals(storedWidth, home.getEnvironment().getPhotoWidth(), "the stored photo size is left alone");
    assertEquals(storedHeight, home.getEnvironment().getPhotoHeight(), "the stored photo size is left alone");
  }

  /**
   * A lens the renderer does not make yet is named under the size row ("The Fisheye lens is not rendered yet: GPU
   * Photo renders this view with the Default lens."); the Default lens (pinhole) leaves the line blank. The line
   * follows the home's camera when the dialog is activated again, as it does after SH3D's own camera dialog closes.
   * The home is this test's own (as every test's), so its camera can be changed. No render: the line does not depend
   * on the renderer.
   */
  @Test
  void theLensLineNamesALensThatIsNotRenderedYetAndIsBlankForPinhole() throws Exception {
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
    String[] names = {null, "Spherical", "Depth of field", "Fisheye", null};   // SH3D's own lens names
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
      if (names[i] == null) {
        assertEquals(" ", line, "the Default lens leaves the line blank (not empty: the row keeps its height)");
      } else {
        assertEquals(MessageFormat.format(LABELS.getString("GPU_PHOTO.lensNotYet"), names[i]), line, lens.name());
        assertTrue(line.startsWith("The " + names[i] + " lens is not rendered yet: "), line);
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
    dialog = build(home);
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

  // ---- the dialog ----

  /** Builds the dialog and its controller on the event thread, as GPU Photo… does, without showing it. */
  private static GpuPhotoDialog build(Home home) throws Exception {
    JobFolders jobs = new JobFolders(OUT.resolve("jobs"), (int) CONFIG.tunable("client.keepJobs"));
    return onEdt(() -> {
      HomeController homeController = new HomeController(home, new DefaultUserPreferences(), new SwingViewFactory());
      GpuPhotoDialog built = new GpuPhotoDialog(null, home, homeController, CONFIG, LABELS);
      GpuPhotoController controller = new GpuPhotoController(home, homeController.getVersion(), "wintest",
          RendererClient.session(), SceneExporter::export, jobs, EventQueue::invokeLater, WORKER, System::nanoTime,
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
    onEdt(() -> {
      shown.keepProportionsBox().setSelected(false);
      shown.widthSpinner().setValue(width);
      shown.heightSpinner().setValue(height);
      shown.qualityButton(preset).doClick();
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

  /**
   * A plugin file for {@link PluginManager}, which only reads zip files: ApplicationPlugin.properties from the staged
   * classes and nothing else, so the plugin's classes are this class path's.
   */
  private static URL pluginFile() throws IOException {
    Path file = OUT.resolve("plugin").resolve("Sunroom-wintest.sh3p");
    Files.createDirectories(file.getParent());
    try (InputStream properties = GpuPhotoDialogWinTest.class.getResourceAsStream("/ApplicationPlugin.properties");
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
  private static final class TestApplication extends HomeApplication {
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

  /**
   * The dialog as it looks, for the gate pack: {@code gpu-photo-dialog.png} painted from its root pane (always), and
   * {@code gpu-photo-dialog-screen.png} captured from the screen with its title bar (when the desktop allows it).
   */
  private void writeDialogPictures() throws Exception {
    BufferedImage painted = onEdt(() -> {
      BufferedImage image = new BufferedImage(dialog.getRootPane().getWidth(), dialog.getRootPane().getHeight(),
          BufferedImage.TYPE_INT_RGB);
      Graphics2D graphics = image.createGraphics();
      try {
        dialog.getRootPane().paint(graphics);
      } finally {
        graphics.dispose();
      }
      return image;
    });
    ImageIO.write(painted, "png", OUT.resolve("gpu-photo-dialog.png").toFile());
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
}
