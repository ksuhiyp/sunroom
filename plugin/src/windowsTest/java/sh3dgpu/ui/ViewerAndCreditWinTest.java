// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static sh3dgpu.WinTestKit.CONFIG;
import static sh3dgpu.WinTestKit.LABELS;
import static sh3dgpu.WinTestKit.OUT;
import static sh3dgpu.WinTestKit.WORKER;
import static sh3dgpu.WinTestKit.onEdt;
import static sh3dgpu.WinTestKit.smallHome;
import static sh3dgpu.WinTestKit.waitUntil;

import com.eteks.sweethome3d.io.DefaultUserPreferences;
import com.eteks.sweethome3d.model.AspectRatio;
import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.swing.SwingViewFactory;
import com.eteks.sweethome3d.viewcontroller.HomeController;
import java.awt.Component;
import java.awt.Container;
import java.awt.Cursor;
import java.awt.EventQueue;
import java.awt.Rectangle;
import java.awt.Window;
import java.awt.image.BufferedImage;
import java.io.IOException;
import java.io.UncheckedIOException;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.text.MessageFormat;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import javax.imageio.ImageIO;
import javax.swing.JButton;
import javax.swing.JDialog;
import javax.swing.JOptionPane;
import javax.swing.SwingUtilities;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import sh3dgpu.WinTestKit;
import sh3dgpu.exporter.SceneExporter;
import sh3dgpu.sidecar.JobFolders;
import sh3dgpu.sidecar.JobListener;
import sh3dgpu.sidecar.JobOutcome;
import sh3dgpu.sidecar.RenderHandle;
import sh3dgpu.sidecar.RenderRequest;
import sh3dgpu.sidecar.Renderer;
import sh3dgpu.sidecar.RendererCommand;
import sh3dgpu.sidecar.RendererHold;
import sh3dgpu.sidecar.RendererMessages.Device;
import sh3dgpu.sidecar.RendererMessages.Done;
import sh3dgpu.sidecar.RendererMessages.Frame;
import sh3dgpu.sidecar.RendererMessages.Hello;
import sh3dgpu.sidecar.RendererMessages.Toned;

/**
 * "Open in viewer" and Save… in GPU Photo (BL-154) and the LuxCoreRender credit in both render windows (BL-263) in SH3D's own
 * Java on the Windows desktop: the real {@link GpuPhotoDialog} and {@link GpuPhotoController} with a scripted renderer
 * that only writes the images it is told to (nothing is rendered), the real {@link PointsOfViewDialog} with no
 * controller, and an opener that records what it is given, so no viewer or browser is started. The job folders are
 * under {@code sunroom.out}.
 */
class ViewerAndCreditWinTest {
  private static final String GPU = "NVIDIA GeForce RTX 3070 Ti";
  private static final long LIMIT_S = 60;

  private final Scripted renderer = new Scripted();
  private final Recording opener = new Recording();
  private GpuPhotoDialog dialog;
  private PointsOfViewDialog batch;

  @AfterEach
  void closeTheDialog() throws Exception {
    opener.release.countDown();
    if (dialog != null) {
      onEdt(() -> {
        dialog.close();
        return null;
      });
    }
    if (batch != null) {
      onEdt(() -> {
        batch.close();
        return null;
      });
    }
  }

  @Test
  void openIsOnExactlyWhenSaveIs() throws Exception {
    open();
    assertImageButtons("before a render", false);

    Path job = render();
    Path preview = writePng(job.resolve("preview.png"));
    renderer.listener.frame(new Frame(preview, 1, 8, 16, 50, 0.5));
    waitUntil("the preview", LIMIT_S, () -> dialog.previewImage() != null);
    assertImageButtons("while the job runs", false);

    finish(job);
    assertImageButtons("after done", true);
    assertEquals(LABELS.getString("GPU_PHOTO.openInViewer"), onEdt(() -> dialog.openButton().getText()));
    assertEquals(LABELS.getString("GPU_PHOTO.openInViewerTip"), onEdt(() -> dialog.openButton().getToolTipText()));
  }

  @Test
  void openHandsTheViewerACopyInTheJobFolder() throws Exception {
    Path job = rendered();
    opener.release.countDown();

    CompletableFuture<Path> opened = onEdt(() -> dialog.openInViewer());
    Path copy = opened.get(LIMIT_S, TimeUnit.SECONDS);

    assertEquals(Collections.singletonList(copy), opener.opened, "the opener got one path");
    assertEquals(job.toAbsolutePath(), copy.getParent(), "in the job folder");
    assertEquals("view 1 - Villa.png", copy.getFileName().toString());
    assertNotNull(ImageIO.read(copy.toFile()), "an image");
    assertImageButtons("after opening", true);
  }

  @Test
  void saveOpenAndBrightnessAreOffWhileTheCopyIsWritten() throws Exception {
    rendered();
    assertTrue(onEdt(() -> dialog.brightnessSlider().isEnabled()), "Brightness is on after done");

    onEdt(() -> {
      dialog.openButton().doClick();
      return null;
    });
    waitUntil("the opener is called", LIMIT_S, () -> opener.opened.size() == 1);
    assertImageButtons("while it opens", false);
    assertFalse(onEdt(() -> dialog.brightnessSlider().isEnabled()), "Brightness is off");
    assertFalse(onEdt(() -> dialog.autoButton().isEnabled()), "Auto is off");
    onEdt(() -> {
      dialog.openButton().doClick();
      return null;
    });
    assertTrue(onEdt(() -> dialog.openInViewer()).isCompletedExceptionally(), "no second copy while one is written");

    opener.release.countDown();
    waitUntil("Open in viewer comes back", LIMIT_S, () -> dialog.openButton().isEnabled());
    assertEquals(1, opener.opened.size(), "the second click opened nothing");
    assertImageButtons("afterwards", true);
    assertTrue(onEdt(() -> dialog.brightnessSlider().isEnabled()), "Brightness is on again");
    assertTrue(onEdt(() -> dialog.autoButton().isEnabled()), "Auto is on again");
  }

  @Test
  void aFailedOpenSaysSoAndTheButtonsComeBack() throws Exception {
    rendered();
    opener.release.countDown();
    opener.failure = new IOException("no program for .png");

    onEdt(() -> {
      dialog.openButton().doClick();
      return null;
    });

    // The words themselves too: a looked-up key alone passes when another reader's text has taken it.
    String said = dismissMessage();
    assertTrue(said.startsWith("The image could not be opened in a viewer. Save it with Save\u2026"), said);
    assertEquals(MessageFormat.format(LABELS.getString("GPU_PHOTO.openInViewerFailed"), "no program for .png"), said);
    assertImageButtons("after a failed open", true);
    assertTrue(onEdt(() -> dialog.brightnessSlider().isEnabled()), "Brightness is on again");
    String logged = pluginLog();
    assertTrue(logged.contains("GPU Photo could not open the image"), logged);
    assertTrue(logged.contains("no program for .png"), logged);
  }

  @Test
  void aSystemThatCannotOpenSaysSo() throws Exception {
    rendered();
    opener.release.countDown();
    opener.unsupported = true;
    int before = pluginLog().length();

    onEdt(() -> {
      dialog.openButton().doClick();
      return null;
    });

    String said = dismissMessage();
    assertTrue(said.startsWith("This system cannot open images from Sweet Home 3D. Save it with Save\u2026"), said);
    assertEquals(LABELS.getString("GPU_PHOTO.openUnsupported"), said);
    assertImageButtons("afterwards", true);
    String logged = pluginLog().substring(before);
    assertTrue(logged.contains("GPU Photo could not open the image"), logged);
    assertTrue(logged.contains("no desktop"), logged);
  }

  @Test
  void aDeletedJobFolderSaysSo() throws Exception {
    Path job = rendered();
    opener.release.countDown();
    WinTestKit.deleteQuietly(job);
    assertFalse(Files.exists(job), "the folder is gone");
    int before = pluginLog().length();

    onEdt(() -> {
      dialog.openButton().doClick();
      return null;
    });

    String said = dismissMessage();
    String start = MessageFormat.format(LABELS.getString("GPU_PHOTO.openInViewerFailed"), "");
    assertTrue(start.startsWith("The image could not be opened in a viewer"), start);
    assertTrue(said.startsWith(start), said);
    assertTrue(opener.opened.isEmpty(), "the opener is not called");
    assertImageButtons("afterwards", true);
    String logged = pluginLog().substring(before);
    assertTrue(logged.contains("GPU Photo could not open the image"), logged);
  }

  @Test
  void saveWritesTheImageWithSaveOpenAndBrightnessOffMeanwhile(@TempDir Path folder) throws Exception {
    rendered();
    Path target = folder.resolve("saved.png");

    // All in one task on the event thread: the controls cannot come back before it ends, however fast the write is.
    CompletableFuture<Path> saved = onEdt(() -> {
      CompletableFuture<Path> first = dialog.saveTo(target);
      assertFalse(dialog.saveButton().isEnabled(), "Save\u2026 is off while it saves");
      assertFalse(dialog.openButton().isEnabled(), "Open in viewer is off");
      assertFalse(dialog.brightnessSlider().isEnabled(), "Brightness is off");
      assertFalse(dialog.autoButton().isEnabled(), "Auto is off");
      assertTrue(dialog.saveTo(folder.resolve("second.png")).isCompletedExceptionally(), "no second save meanwhile");
      return first;
    });

    assertEquals(target, saved.get(LIMIT_S, TimeUnit.SECONDS));
    waitUntil("Save\u2026 comes back", LIMIT_S, () -> dialog.saveButton().isEnabled());
    BufferedImage image = ImageIO.read(target.toFile());
    assertNotNull(image, "an image");
    assertEquals(320, image.getWidth());
    assertEquals(240, image.getHeight());
    assertFalse(Files.exists(folder.resolve("second.png")), "the second save wrote nothing");
    assertImageButtons("after saving", true);
    assertTrue(onEdt(() -> dialog.brightnessSlider().isEnabled()), "Brightness is on again");
    assertTrue(onEdt(() -> dialog.autoButton().isEnabled()), "Auto is on again");
  }

  @Test
  void aFailedSaveSaysSoAndTheButtonsComeBack(@TempDir Path folder) throws Exception {
    rendered();
    Path target = folder.resolve("no such folder").resolve("saved.png");

    onEdt(() -> {
      dialog.saveTo(target);
      return null;
    });

    String said = dismissMessage();
    assertTrue(said.startsWith("The image could not be saved to " + target + "."), said);
    assertFalse(Files.exists(target), "nothing is written");
    assertImageButtons("after a failed save", true);
    assertTrue(onEdt(() -> dialog.brightnessSlider().isEnabled()), "Brightness is on again");
    assertTrue(onEdt(() -> dialog.autoButton().isEnabled()), "Auto is on again");
  }

  @Test
  void theButtonRowFitsTheDialog() throws Exception {
    open();
    onEdt(() -> {
      dialog.pack();
      Container content = dialog.getContentPane();
      JButton[] buttons = {dialog.renderButton(), dialog.stopButton(), dialog.saveButton(), dialog.openButton(),
          dialog.useSh3dPhotoButton(), dialog.closeButton()};
      Rectangle inside = new Rectangle(content.getSize());
      for (JButton button : buttons) {
        Rectangle bounds = SwingUtilities.convertRectangle(button.getParent(), button.getBounds(), content);
        assertTrue(inside.contains(bounds), button.getText() + " at " + bounds + " in " + inside);
        assertTrue(button.getWidth() >= button.getPreferredSize().width, button.getText() + " is squeezed");
      }
      assertEquals(dialog.saveButton().getParent(), dialog.openButton().getParent(), "on the same row");
      assertTrue(dialog.openButton().getX() > dialog.saveButton().getX(), "after Save\u2026");
      assertTrue(dialog.openButton().getX() < dialog.useSh3dPhotoButton().getX(), "before Use SH3D photo\u2026");
      return null;
    });
  }

  @Test
  void bothWindowsShowTheCreditBeforeAnyRendererStarts() throws Exception {
    buildBoth();
    onEdt(() -> {
      assertCredit(dialog, dialog.creditLink(), dialog.closeButton());
      assertCredit(batch, batch.creditLink(), batch.closeButton());
      return null;
    });
    assertTrue(renderer.request == null, "no job was sent");
    assertTrue(opener.browsed.isEmpty(), "nothing is browsed without a click");
  }

  @Test
  void aClickOpensLuxCoresSite() throws Exception {
    buildBoth();
    assertEquals(URI.create("https://luxcorerender.org"), CreditLink.LUXCORE);

    onEdt(() -> {
      dialog.creditLink().doClick();
      return null;
    });
    waitUntil("GPU Photo's link browses", LIMIT_S, () -> opener.browsed.size() == 1);
    assertEquals(Collections.singletonList(CreditLink.LUXCORE), opener.browsed);
    assertFalse(opener.browsedOnEventThread, "off the event thread");

    opener.browsed.clear();
    onEdt(() -> {
      batch.creditLink().doClick();
      return null;
    });
    waitUntil("the points-of-view window's link browses", LIMIT_S, () -> opener.browsed.size() == 1);
    assertEquals(Collections.singletonList(CreditLink.LUXCORE), opener.browsed);
  }

  @Test
  void withNoBrowserTheAddressIsInTheTooltip() throws Exception {
    buildBoth();
    opener.noBrowser = true;
    String address = CreditLink.LUXCORE.toString();
    for (CreditLink link : new CreditLink[] {dialog.creditLink(), batch.creditLink()}) {
      assertEquals(address, onEdt(link::getToolTipText), "before");
      int before = pluginLog().length();
      onEdt(() -> {
        link.doClick();   // the opener throws
        return null;
      });
      waitUntil("a line in plugin.log", LIMIT_S, () -> pluginLog().substring(before).contains(address));
      String logged = pluginLog().substring(before);
      assertTrue(logged.contains("nothing is browsed here"), logged);
      assertEquals(1, logged.trim().split("\\R").length, "one line: " + logged);
      assertEquals(address, onEdt(link::getToolTipText), "after");
    }
    for (Window window : Window.getWindows()) {
      assertFalse(window instanceof JDialog && window.isShowing() && window != dialog && window != batch,
          "no message box");
    }
  }

  // ---- the dialog ----

  /** Both windows shown with no controller, so no renderer is asked anything; their openers record. */
  private void buildBoth() throws Exception {
    opener.noBrowser = false;
    Home home = smallHome("Villa");
    HomeController controller = onEdt(() -> {
      Camera view = home.getCamera().clone();
      view.setName("Kitchen");
      home.setStoredCameras(Collections.singletonList(view));
      HomeController built = new HomeController(home, new DefaultUserPreferences(), new SwingViewFactory());
      built.getView();
      return built;
    });
    onEdt(() -> {
      dialog = new GpuPhotoDialog(null, home, controller, CONFIG, LABELS);
      dialog.setOpener(opener);
      dialog.setVisible(true);
      batch = new PointsOfViewDialog(null, home, controller, CONFIG, LABELS, QualityMemory.inMemory());
      batch.setOpener(opener);
      batch.setVisible(true);
      return null;
    });
  }

  /** The credit: its text, showing inside the window, on its own row below the buttons, at the line's end. */
  private static void assertCredit(JDialog window, CreditLink link, JButton close) {
    assertEquals("Rendered with LuxCoreRender", link.getText());
    assertTrue(link.isShowing(), "showing");
    assertTrue(link.isEnabled() && link.isFocusable(), "the keyboard reaches it");
    assertFalse(link.isBorderPainted(), "no border");
    assertEquals(Cursor.HAND_CURSOR, link.getCursor().getType());
    Container content = window.getContentPane();
    Rectangle inside = new Rectangle(content.getSize());
    Rectangle bounds = SwingUtilities.convertRectangle(link.getParent(), link.getBounds(), content);
    Rectangle closeBounds = SwingUtilities.convertRectangle(close.getParent(), close.getBounds(), content);
    assertTrue(inside.contains(bounds), bounds + " in " + inside);
    assertTrue(link.getWidth() >= link.getPreferredSize().width, "not squeezed");
    assertTrue(bounds.y >= closeBounds.y + closeBounds.height, bounds + " below " + closeBounds);
    assertEquals(closeBounds.x + closeBounds.width, bounds.x + bounds.width, "at the line's end");
  }

  private static String pluginLog() {
    Path log = Paths.get(System.getProperty("sunroom.settings"), "plugin.log");
    try {
      return Files.exists(log) ? new String(Files.readAllBytes(log), StandardCharsets.UTF_8) : "";
    } catch (IOException e) {
      throw new UncheckedIOException(e);
    }
  }

  private void open() throws Exception {
    Home home = smallHome("Villa");
    HomeController controller = onEdt(
        () -> new HomeController(home, new DefaultUserPreferences(), new SwingViewFactory()));
    JobFolders jobs = new JobFolders(OUT.resolve("jobs"), (int) CONFIG.tunable("client.keepJobs"));
    dialog = onEdt(() -> {
      GpuPhotoDialog built = new GpuPhotoDialog(null, home, controller, CONFIG, LABELS);
      built.attach(new GpuPhotoController(home, controller.getVersion(), "wintest", renderer,
          WinTestKit.setup(renderer), SceneExporter::export, jobs, EventQueue::invokeLater, WORKER, System::nanoTime,
          CONFIG, LABELS, built));
      built.setOpener(opener);
      built.controller().open();
      built.setVisible(true);
      return built;
    });
    waitUntil("Render is enabled", LIMIT_S, () -> dialog.renderButton().isEnabled());
  }

  /** Clicks Render and waits for the renderer to be sent the job; returns the job's folder. */
  private Path render() throws Exception {
    onEdt(() -> {
      dialog.proportionsList().setSelectedItem(AspectRatio.FREE_RATIO);
      dialog.widthSpinner().setValue(320);
      dialog.heightSpinner().setValue(240);
      dialog.renderButton().doClick();
      return null;
    });
    waitUntil("the job is sent", LIMIT_S, () -> renderer.request != null);
    return renderer.request.job();
  }

  private void finish(Path job) throws Exception {
    Path png = writePng(job.resolve("final.png"));
    renderer.listener.finished(JobOutcome.ofDone(new Done(png, job.resolve("final.exr"), false, "gpu", GPU, 16, 0.1,
        0.1, 1.0, 0.0, 100, Collections.<String>emptyList())));
    waitUntil("the job ends", LIMIT_S, () -> dialog.saveButton().isEnabled() && dialog.renderButton().isEnabled());
  }

  /** The dialog with an ended job's image; returns the job's folder. */
  private Path rendered() throws Exception {
    open();
    Path job = render();
    finish(job);
    return job;
  }

  private void assertImageButtons(String when, boolean on) throws Exception {
    assertEquals(on, onEdt(() -> dialog.saveButton().isEnabled()), "Save\u2026 " + when);
    assertEquals(on, onEdt(() -> dialog.openButton().isEnabled()), "Open in viewer " + when);
  }

  private static Path writePng(Path file) throws IOException {
    ImageIO.write(new BufferedImage(320, 240, BufferedImage.TYPE_INT_RGB), "png", file.toFile());
    return file;
  }

  /** Waits for the message box, closes it and returns what it said. */
  private static String dismissMessage() throws Exception {
    List<String> said = new ArrayList<String>();
    waitUntil("a message box", LIMIT_S, () -> {
      for (Window window : Window.getWindows()) {
        if (window instanceof JDialog && window.isShowing()) {
          for (Component child : ((JDialog) window).getContentPane().getComponents()) {
            if (child instanceof JOptionPane) {
              said.add(String.valueOf(((JOptionPane) child).getMessage()));
              window.dispose();
              return true;
            }
          }
        }
      }
      return false;
    });
    return said.get(0);
  }

  /** Records what is opened, once {@link #release} lets it go on or fail. */
  private static final class Recording implements SystemOpener {
    final List<Path> opened = new CopyOnWriteArrayList<Path>();
    final CountDownLatch release = new CountDownLatch(1);
    volatile IOException failure;
    volatile boolean unsupported;
    final List<URI> browsed = new CopyOnWriteArrayList<URI>();
    volatile boolean noBrowser = true;
    volatile boolean browsedOnEventThread;

    @Override
    public void open(Path file) throws IOException {
      opened.add(file);
      try {
        release.await(LIMIT_S, TimeUnit.SECONDS);
      } catch (InterruptedException e) {
        throw new IOException(e);
      }
      if (unsupported) {
        throw new UnsupportedOperationException("no desktop");
      }
      if (failure != null) {
        throw failure;
      }
    }

    @Override
    public void browse(URI address) {
      browsedOnEventThread |= EventQueue.isDispatchThread();
      if (noBrowser) {
        throw new UnsupportedOperationException("nothing is browsed here");
      }
      browsed.add(address);
    }
  }

  /** Says hello, and keeps the job sent to it for the test to drive; renders nothing. */
  private static final class Scripted implements Renderer {
    volatile RenderRequest request;
    volatile JobListener listener;

    @Override
    public CompletableFuture<Hello> hello() {
      return CompletableFuture.completedFuture(new Hello(1, "0.15.1", "2.10.1",
          Collections.singletonList(new Device(GPU, 8191, "621.47")), true, Collections.<String>emptyList()));
    }

    @Override
    public RenderHandle render(RenderRequest sent, String owner, JobListener told) {
      listener = told;
      request = sent;
      return new RenderHandle() {
        @Override
        public void stop() {
        }

        @Override
        public void tone(double exposureEv) {
        }
      };
    }

    @Override
    public RendererHold hold(String owner) {
      return new RendererHold() {
        @Override
        public String owner() {
          return owner;
        }

        @Override
        public RenderHandle render(RenderRequest sent, JobListener told) {
          return Scripted.this.render(sent, owner, told);
        }

        @Override
        public void release() {
        }
      };
    }

    @Override
    public CompletableFuture<Toned> tone(Path job, double exposureEv) {
      CompletableFuture<Toned> failed = new CompletableFuture<Toned>();
      failed.completeExceptionally(new IllegalStateException("These tests re-tone nothing"));
      return failed;
    }

    @Override
    public RendererCommand command() {
      return RendererCommand.of(Collections.singletonList("no program: scripted"));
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
