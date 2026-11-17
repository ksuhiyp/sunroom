// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.eteks.sweethome3d.io.DefaultUserPreferences;
import com.eteks.sweethome3d.model.CatalogLight;
import com.eteks.sweethome3d.model.CatalogPieceOfFurniture;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.HomeLight;
import com.eteks.sweethome3d.model.HomePieceOfFurniture;
import com.eteks.sweethome3d.model.LightSource;
import com.eteks.sweethome3d.model.PieceOfFurniture;
import com.eteks.sweethome3d.model.Room;
import com.eteks.sweethome3d.model.Wall;
import com.eteks.sweethome3d.swing.SwingViewFactory;
import com.eteks.sweethome3d.tools.URLContent;
import com.eteks.sweethome3d.viewcontroller.HomeController;
import java.awt.AWTException;
import java.awt.EventQueue;
import java.awt.Graphics2D;
import java.awt.Rectangle;
import java.awt.Robot;
import java.awt.image.BufferedImage;
import java.lang.reflect.InvocationTargetException;
import java.net.URL;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.text.MessageFormat;
import java.util.ResourceBundle;
import java.util.concurrent.Callable;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import javax.imageio.ImageIO;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import sh3dgpu.exporter.ExportConfig;
import sh3dgpu.exporter.SceneExporter;
import sh3dgpu.sidecar.JobFolders;
import sh3dgpu.sidecar.RendererClient;
import sh3dgpu.sidecar.RendererMessages.Hello;

/**
 * The GPU Photo dialog in SH3D's own Java on the Windows desktop, against the installed renderer (spec section 6.1,
 * UC-04 to UC-08): the real {@link GpuPhotoDialog}, the real {@link GpuPhotoController} wired as GPU Photo… wires it
 * ({@code EventQueue::invokeLater}, one single-thread worker, {@code System::nanoTime}, {@code SceneExporter::export},
 * {@link RendererClient#session()}), a home built here with a real {@link HomeController}. Job folders go to
 * {@code sunroom.out/jobs} (copied back to build/windows-out), so the user's own jobs are never pruned. The dialog's
 * picture and the saved images are written to {@code sunroom.out} as evidence.
 */
class GpuPhotoDialogWinTest {
  private static final Path OUT = Paths.get(System.getProperty("sunroom.out"));
  private static final ExportConfig CONFIG = ExportConfig.load();
  private static final ResourceBundle LABELS = ResourceBundle.getBundle("sh3dgpu.plugin.package");
  /** One worker for every controller of the run, never shut down, as in SH3D (GpuPhotoController's javadoc). */
  private static final ExecutorService WORKER = Executors.newSingleThreadExecutor(runnable -> {
    Thread thread = new Thread(runnable, "GpuPhotoDialogWinTest worker");
    thread.setDaemon(true);
    return thread;
  });
  private static final long RENDER_LIMIT_S = 120;
  private static final long POLL_MS = 10;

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
    dialog = build(testHome());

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
    Home home = testHome();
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

  // ---- the home ----

  private static URLContent model(String name) {
    URL url = GpuPhotoDialogWinTest.class.getResource("/models/" + name);
    assertNotNull(url, "test resource models/" + name);
    return new URLContent(url);
  }

  /**
   * One 400 x 400 cm room with four walls, a lit lamp and a box, seen by the virtual visitor from its default place
   * in a corner, looking across the room.
   */
  private static Home testHome() throws Exception {
    return onEdt(() -> {
      Home home = new Home();
      home.setCamera(home.getObserverCamera());
      float[][] corners = {{0, 0}, {400, 0}, {400, 400}, {0, 400}};
      for (int i = 0; i < 4; i++) {
        home.addWall(new Wall(corners[i][0], corners[i][1], corners[(i + 1) % 4][0], corners[(i + 1) % 4][1], 10,
            250));
      }
      home.addRoom(new Room(corners));
      LightSource[] sources = {new LightSource(0.5f, 0.5f, 0.9f, 0xFFFFFF)};
      HomeLight lamp = new HomeLight(new CatalogLight("lamp", "lamp", null, model("box.obj"), model("box.obj"), 30,
          30, 150, 0, true, sources, PieceOfFurniture.IDENTITY_ROTATION, null, true, null, null));
      lamp.setX(250);
      lamp.setY(250);
      lamp.setPower(0.5f);
      home.addPieceOfFurniture(lamp);
      HomePieceOfFurniture box = new HomePieceOfFurniture(new CatalogPieceOfFurniture(null, "box", null, null,
          model("box.obj"), 60, 60, 60, 0, true, PieceOfFurniture.IDENTITY_ROTATION, null, true, null, null));
      box.setX(300);
      box.setY(120);
      home.addPieceOfFurniture(box);
      return home;
    });
  }

  // ---- helpers ----

  /** Runs {@code task} on the event thread and returns its result; its exception is rethrown here. */
  private static <T> T onEdt(Callable<T> task) throws Exception {
    Object[] result = new Object[1];
    try {
      EventQueue.invokeAndWait(() -> {
        try {
          result[0] = task.call();
        } catch (Exception e) {
          throw new IllegalStateException(e);
        }
      });
    } catch (InvocationTargetException e) {
      Throwable cause = e.getCause() instanceof IllegalStateException && e.getCause().getCause() instanceof Exception
          ? e.getCause().getCause() : e.getCause();
      if (cause instanceof Exception) {
        throw (Exception) cause;
      }
      throw (Error) cause;
    }
    @SuppressWarnings("unchecked")
    T value = (T) result[0];
    return value;
  }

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
