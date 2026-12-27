// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertSame;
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
import java.awt.EventQueue;
import java.awt.Rectangle;
import java.awt.event.ActionEvent;
import java.awt.event.MouseEvent;
import java.beans.PropertyChangeListener;
import java.nio.file.Path;
import java.text.MessageFormat;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CopyOnWriteArrayList;
import javax.swing.Action;
import javax.swing.JComponent;
import javax.swing.JList;
import javax.swing.KeyStroke;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import sh3dgpu.WinTestKit;
import sh3dgpu.install.RendererSetup;
import sh3dgpu.exporter.ExportOptions;
import sh3dgpu.exporter.SceneExporter;
import sh3dgpu.sidecar.JobFolders;
import sh3dgpu.sidecar.JobListener;
import sh3dgpu.sidecar.Reason;
import sh3dgpu.sidecar.RenderHandle;
import sh3dgpu.sidecar.RenderRequest;
import sh3dgpu.sidecar.Renderer;
import sh3dgpu.sidecar.RendererCommand;
import sh3dgpu.sidecar.RendererHold;
import sh3dgpu.sidecar.RendererMessages.Device;
import sh3dgpu.sidecar.RendererMessages.Hello;
import sh3dgpu.sidecar.RendererMessages.Toned;
import sh3dgpu.sidecar.RendererUnavailableException;

/**
 * The GPU photos at points of view window in SH3D's own Java on the Windows desktop (design P3-2 section 5.2,
 * BL-082): the real {@link PointsOfViewDialog} with a real {@link PointsOfViewController}, wired as the Tools menu
 * action wires them, but with a renderer that only answers its hello ({@link HelloOnly}): nothing is rendered, no
 * renderer process is started, and no job folder is written. A home of three saved points of view is built here with
 * a real {@link HomeController}. The quality is {@link QualityMemory#inMemory()}, so no test reads or writes the
 * user's {@code gpu-photo.properties}. A running batch is shown by driving {@link PointsOfViewDialog#show} with a
 * running {@link BatchState}, as the controller shows it.
 */
class PointsOfViewDialogWinTest {
  private static final String GPU = "NVIDIA GeForce RTX 3070 Ti";
  private static final long OPEN_LIMIT_S = 30;

  private Home home;
  private Camera kitchen;
  private Camera living;
  private Camera garden;
  private PointsOfViewDialog dialog;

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

  @Test
  void itOpensWithEveryViewTicked() throws Exception {
    home = homeWithViews("Villa");
    onEdt(() -> {
      ExposureMemory.put(home, 1.0);   // GPU Photo's brightness of this home in this session
      return null;
    });
    dialog = build(home);
    open(dialog);

    assertEquals(Arrays.asList("Kitchen", "Living room", "Garden"), onEdt(() -> names(dialog.viewList())),
        "the home's saved points of view, in the home's order");
    assertEquals(Arrays.asList(kitchen, living, garden), onEdt(() -> dialog.tickedViews()), "every view is ticked");
    assertTrue(onEdt(() -> dialog.renderButton().isEnabled()), "Render… is on once the renderer said hello");
    assertEquals(MessageFormat.format(LABELS.getString("POINTS_OF_VIEW.title"), "Villa"), onEdt(dialog::getTitle));
    assertTrue(onEdt(() -> dialog.qualityButton(ExportOptions.CUSTOM).getParent()
        == dialog.minutesSpinner().getParent()), "the minutes are on the Quality row");
    assertTrue(onEdt(() -> dialog.qualityButton(QualityMemory.DEFAULT_PRESET).isSelected()), "a new user's quality");
    assertFalse(onEdt(() -> dialog.minutesSpinner().isEnabled()), "the minutes are off while Custom is not chosen");
    assertEquals(QualityMemory.DEFAULT_FORMAT, onEdt(() -> dialog.formatList().getSelectedItem()), "PNG at first");
    assertTrue(onEdt(() -> dialog.ceilingLightsBox().isSelected()),
        "a new home's ceiling light is on: SH3D's default colour 0xD0D0D0 (HomeEnvironment:139)");
    assertFalse(onEdt(() -> dialog.fisheyeLine().isVisible()), "no ticked view is a Fisheye");
    assertFalse(onEdt(() -> dialog.stopButton().isEnabled()), "no batch runs");
    assertFalse(onEdt(() -> dialog.openFolderButton().isEnabled()), "no batch has a folder yet");

    assertEquals(GpuPhotoController.EXPOSURE_STEPS_PER_EV, (int) onEdt(() -> dialog.brightnessSlider().getValue()),
        "the brightness starts at the home's +1.0 EV");
    onEdt(() -> {
      dialog.brightnessSlider().setValue(-2);
      return null;
    });
    assertEquals(-2.0 / GpuPhotoController.EXPOSURE_STEPS_PER_EV, onEdt(() -> ExposureMemory.get(home)), 1e-9,
        "a move is kept for the home, for GPU Photo too");
  }

  /** Ceiling lights starts unticked when the home's ceiling light colour is 0, as SH3D's photo panel reads it. */
  @Test
  void aHomeWithItsCeilingLightOffOpensWithTheBoxUnticked() throws Exception {
    home = homeWithViews("Villa");
    onEdt(() -> {
      home.getEnvironment().setCeillingLightColor(0);
      home.setModified(false);
      return null;
    });
    dialog = build(home);
    open(dialog);

    assertFalse(onEdt(() -> dialog.ceilingLightsBox().isSelected()), "a home whose ceiling light colour is 0");
    assertEquals(0, (int) onEdt(() -> home.getEnvironment().getCeillingLightColor()), "the home is left as it is");
    assertFalse(onEdt(home::isModified));
  }

  @Test
  void untickingEveryViewTurnsRenderOff() throws Exception {
    home = homeWithViews(null);
    dialog = build(home);
    open(dialog);

    click(dialog, 0);   // the mouse, as on any tick box
    pressSpace(dialog, 1);
    assertEquals(Collections.singletonList(garden), onEdt(() -> dialog.tickedViews()));
    assertTrue(onEdt(() -> dialog.renderButton().isEnabled()), "one ticked view is enough");
    pressSpace(dialog, 2);

    assertEquals(Collections.<Camera>emptyList(), onEdt(() -> dialog.tickedViews()));
    assertFalse(onEdt(() -> dialog.renderButton().isEnabled()), "Render… is off when no view is ticked");
    pressSpace(dialog, 1);
    assertEquals(Collections.singletonList(living), onEdt(() -> dialog.tickedViews()));
    assertTrue(onEdt(() -> dialog.renderButton().isEnabled()), "and on again with one");
  }

  @Test
  void aTickedFisheyeShowsTheLine() throws Exception {
    home = homeWithViews("Villa");
    onEdt(() -> {
      Camera fisheye = view(home, "Stairs", Camera.Lens.FISHEYE);
      List<Camera> views = new ArrayList<Camera>(home.getStoredCameras());
      views.add(fisheye);
      home.setStoredCameras(views);
      return null;
    });
    dialog = build(home);
    open(dialog);

    String fisheyeName = LABELS.getString("GPU_PHOTO.lensName.FISHEYE");
    String line = MessageFormat.format(LABELS.getString("POINTS_OF_VIEW.lensNotYet"), fisheyeName, "Stairs");
    assertTrue(onEdt(() -> dialog.fisheyeLine().isVisible()), "a ticked Fisheye shows the line");
    assertEquals(line, onEdt(() -> dialog.fisheyeLine().getText()));
    pressSpace(dialog, 3);
    assertFalse(onEdt(() -> dialog.fisheyeLine().isVisible()), "an unticked Fisheye does not");
    pressSpace(dialog, 3);
    assertTrue(onEdt(() -> dialog.fisheyeLine().isVisible()), "ticked again, it shows again");
    pressSpace(dialog, 0);
    assertEquals(line, onEdt(() -> dialog.fisheyeLine().getText()), "the other views do not change it");
  }

  @Test
  void aSizeChangeIsWrittenIntoTheHome() throws Exception {
    home = homeWithViews("Villa");
    onEdt(() -> {   // the lens GPU Photo turns its Proportions list off for; each view here has its own lens
      home.getCamera().setLens(Camera.Lens.SPHERICAL);
      return null;
    });
    dialog = build(home);
    open(dialog);
    assertTrue(onEdt(() -> dialog.proportionsList().isEnabled()), "the list is on with the home's camera Spherical");

    onEdt(() -> {
      dialog.widthSpinner().setValue(1280);
      return null;
    });
    assertEquals(1280, (int) onEdt(() -> home.getEnvironment().getPhotoWidth()), "the width the user typed");
    assertEquals(onEdt(() -> dialog.heightSpinner().getValue()),
        onEdt(() -> home.getEnvironment().getPhotoHeight()), "with the height that follows it");
    onEdt(() -> {
      dialog.proportionsList().setSelectedItem(AspectRatio.RATIO_4_3);
      return null;
    });

    assertSame(AspectRatio.RATIO_4_3, onEdt(() -> home.getEnvironment().getPhotoAspectRatio()));
    assertEquals(960, (int) onEdt(() -> home.getEnvironment().getPhotoHeight()), "4:3 gives 1280 its 960");
    onEdt(() -> {
      home.getCamera().setLens(Camera.Lens.FISHEYE);
      return null;
    });
    assertTrue(onEdt(() -> dialog.proportionsList().isEnabled()),
        "the list is never off for the home camera's lens, here a Fisheye set while the window is open");
  }

  /** Design section 5.2: opening the window writes nothing into the home, its photo settings or its views. */
  @Test
  void openingWritesNothing() throws Exception {
    home = homeWithViews("Villa");
    HomeController homeController = homeController(home);   // SH3D's own, made before the window is opened
    List<String> events = new CopyOnWriteArrayList<String>();
    PropertyChangeListener recorder = event -> events.add(event.getSource().getClass().getSimpleName() + "."
        + event.getPropertyName());
    onEdt(() -> {
      for (Home.Property property : Home.Property.values()) {
        home.addPropertyChangeListener(property, recorder);
      }
      home.getEnvironment().addPropertyChangeListener(recorder);
      home.getCamera().addPropertyChangeListener(recorder);
      for (Camera stored : home.getStoredCameras()) {
        stored.addPropertyChangeListener(recorder);
      }
      return null;
    });
    double brightnessBefore = onEdt(() -> ExposureMemory.get(home));

    dialog = build(home, homeController);
    open(dialog);
    onEdt(() -> {
      dialog.pack();   // the 3D view and the window laid out again: still nothing written
      return null;
    });

    assertEquals(Collections.<String>emptyList(), events, "no property change event on the home");
    assertFalse(onEdt(() -> home.isModified()), "the home is not modified");
    assertEquals(brightnessBefore, onEdt(() -> ExposureMemory.get(home)), 0, "nor its brightness");
  }

  @Test
  void everySettingIsLockedWhileABatchRuns() throws Exception {
    home = homeWithViews("Villa");
    dialog = build(home);
    open(dialog);
    Path folder = OUT.resolve("points-of-view-dialog");

    onEdt(() -> {
      dialog.show(running(folder));
      return null;
    });

    for (String setting : settings()) {
      assertFalse(onEdt(() -> enabled(dialog, setting)), setting + " is locked while the batch runs");
    }
    assertFalse(onEdt(() -> dialog.renderButton().isEnabled()), "Render… is off");
    assertTrue(onEdt(() -> dialog.stopButton().isEnabled()), "Stop is on");
    assertTrue(onEdt(() -> dialog.openFolderButton().isEnabled()), "the batch's folder can be opened");
    assertEquals("View 1 of 3: Kitchen", onEdt(() -> dialog.statusText()));
    pressSpace(dialog, 0);
    assertEquals(Arrays.asList(kitchen, living, garden), onEdt(() -> dialog.tickedViews()),
        "a locked list keeps its ticks");

    onEdt(() -> {
      dialog.show(ended(folder));
      return null;
    });

    for (String setting : settings()) {
      boolean expected = !setting.equals("minutes");   // the minutes stay off while Custom is not chosen
      assertEquals(expected, onEdt(() -> enabled(dialog, setting)), setting + " after the batch");
    }
    assertTrue(onEdt(() -> dialog.renderButton().isEnabled()), "Render… is on again");
    assertFalse(onEdt(() -> dialog.stopButton().isEnabled()));
    assertEquals("3 of 3 saved.", onEdt(() -> dialog.messageText()));
  }

  /** Review Focus 5: the list follows the home's saved points of view while no batch runs. */
  @Test
  void theListFollowsTheHome() throws Exception {
    home = homeWithViews("Villa");
    dialog = build(home);
    open(dialog);
    pressSpace(dialog, 0);   // Kitchen unticked
    Camera porch = onEdt(() -> view(home, "Porch", Camera.Lens.PINHOLE));

    onEdt(() -> {
      home.setStoredCameras(Arrays.asList(porch, kitchen, living, garden));   // as SH3D stores a new view, first
      return null;
    });
    assertEquals(Arrays.asList("Porch", "Kitchen", "Living room", "Garden"), onEdt(() -> names(dialog.viewList())));
    assertEquals(Arrays.asList(porch, living, garden), onEdt(() -> dialog.tickedViews()),
        "the new view is ticked, Kitchen stays unticked");

    onEdt(() -> {
      home.setStoredCameras(Arrays.asList(living, porch, kitchen));   // Garden deleted, Living room gone to
      return null;
    });
    assertEquals(Arrays.asList("Living room", "Porch", "Kitchen"), onEdt(() -> names(dialog.viewList())));
    assertEquals(Arrays.asList(living, porch), onEdt(() -> dialog.tickedViews()), "ticks kept by view");

    Path folder = OUT.resolve("points-of-view-dialog");
    onEdt(() -> {
      dialog.show(running(folder));
      home.setStoredCameras(Arrays.asList(living, porch, kitchen, garden));
      return null;
    });
    assertEquals(Arrays.asList("Living room", "Porch", "Kitchen"), onEdt(() -> names(dialog.viewList())),
        "while a batch runs the list stays as it was");
    onEdt(() -> {
      dialog.show(ended(folder));
      return null;
    });
    assertEquals(Arrays.asList("Living room", "Porch", "Kitchen", "Garden"), onEdt(() -> names(dialog.viewList())),
        "and follows the home once it ended");
    assertEquals(Arrays.asList(living, porch, garden), onEdt(() -> dialog.tickedViews()));

    onEdt(() -> {
      dialog.close();
      home.setStoredCameras(Collections.singletonList(kitchen));
      return null;
    });
    assertEquals(Arrays.asList("Living room", "Porch", "Kitchen", "Garden"), onEdt(() -> names(dialog.viewList())),
        "a closed window no longer follows the home");
  }

  // ---- the install states (P3-5 design sections 5.2 to 5.4), scripted: nothing is rendered or installed ----

  @Test
  @Tag("AC-04-2")
  void withNoGpuItSaysSoAndOffersNoInstall() throws Exception {
    openScripted(new InstallFakes.Scripted(null), false);
    String message = MessageFormat.format(LABELS.getString("RENDERER_SETUP.noNvidiaGpu"), "No devices were found")
        + "\n" + LABELS.getString("POINTS_OF_VIEW.noGpu");
    waitUntil("the message", OPEN_LIMIT_S, () -> onEdt(() -> message.equals(dialog.messageText())));

    assertFalse(onEdt(() -> dialog.renderButton().isEnabled()), "Render\u2026 is off");
    assertFalse(onEdt(() -> LABELS.getString("RENDERER_SETUP.install").equals(dialog.renderButton().getText())),
        "no install button");
  }

  @Test
  @Tag("AC-23-2")
  void withNoRendererItNamesTheSizeAndInstallsWithoutReopening() throws Exception {
    openScripted(new InstallFakes.Scripted(null), true);
    assertInstalls(MessageFormat.format(LABELS.getString("RENDERER_SETUP.noRenderer"), "167", "360"));
  }

  @Test
  @Tag("AC-23-2")
  void anOlderRendererIsNamedWithTheNeededOne() throws Exception {
    openScripted(new InstallFakes.Scripted("0.14.0"), true);
    assertInstalls(MessageFormat.format(LABELS.getString("RENDERER_SETUP.olderRenderer"), "wintest", "0.15.0",
        "0.14.0") + "\n" + MessageFormat.format(LABELS.getString("RENDERER_SETUP.noRenderer"), "167", "360"));
  }

  /** The window over a scripted renderer, GPU and installer. */
  private void openScripted(InstallFakes.Scripted renderer, boolean gpu) throws Exception {
    steps = new InstallFakes.Steps(renderer);
    RendererSetup setup = InstallFakes.setup(renderer, InstallFakes.gpu(gpu), steps);
    home = homeWithViews("Villa");
    dialog = build(home, homeController(home), renderer, setup);
    onEdt(() -> {
      dialog.controller().open();
      dialog.setVisible(true);
      return null;
    });
  }

  /** The message and the button; the install window's header; once installed, Render\u2026, in the same window. */
  private void assertInstalls(String message) throws Exception {
    String install = LABELS.getString("RENDERER_SETUP.install");
    waitUntil("the message", OPEN_LIMIT_S, () -> onEdt(() -> message.equals(dialog.messageText())));
    assertTrue(onEdt(() -> dialog.renderButton().isEnabled()));
    assertEquals(install, onEdt(() -> dialog.renderButton().getText()));
    steps.hold = true;
    onEdt(() -> {
      dialog.renderButton().doClick();
      return null;
    });
    assertNotNull(onEdt(() -> InstallWindow.current()), "the install window is open");
    assertEquals(MessageFormat.format(LABELS.getString("INSTALL_WINDOW.header"), "0.15.0", "167", "360"),
        onEdt(() -> InstallWindow.current().headerText()));

    steps.hold = false;
    String installed = LABELS.getString("INSTALL_WINDOW.installed");
    waitUntil("installed", OPEN_LIMIT_S, () -> onEdt(() -> installed.equals(InstallWindow.current().lineText())));
    waitUntil("Render\u2026 is offered", OPEN_LIMIT_S, () -> onEdt(() -> dialog.renderButton().isEnabled()
        && !install.equals(dialog.renderButton().getText())));
    assertTrue(onEdt(() -> dialog.isShowing()), "the same window, not reopened");
  }

  // ---- the window ----

  /** A small home with three saved points of view: Kitchen, Living room and Garden, in that order. */
  private Home homeWithViews(String name) throws Exception {
    Home built = smallHome(name);
    onEdt(() -> {
      kitchen = view(built, "Kitchen", Camera.Lens.PINHOLE);
      living = view(built, "Living room", Camera.Lens.NORMAL);
      garden = view(built, "Garden", Camera.Lens.PINHOLE);
      built.setStoredCameras(Arrays.asList(kitchen, living, garden));
      built.setModified(false);
      return null;
    });
    return built;
  }

  /**
   * A saved point of view of {@code of}: a copy of its visitor's camera, as SH3D stores one
   * ({@code HomeController3D.storeCamera}), with its name and lens.
   */
  private static Camera view(Home of, String name, Camera.Lens lens) {
    Camera camera = (Camera) of.getObserverCamera().duplicate();
    camera.setName(name);
    camera.setLens(lens);
    return camera;
  }

  /**
   * Builds the window and its controller on the event thread, as the Tools menu action does, without showing them:
   * the renderer only says hello, and the quality is kept in memory.
   */
  private static PointsOfViewDialog build(Home home) throws Exception {
    return build(home, homeController(home));
  }

  /** As {@link #build(Home)}, with SH3D's controller of the home made beforehand. */
  private static PointsOfViewDialog build(Home home, HomeController homeController) throws Exception {
    HelloOnly renderer = new HelloOnly();
    return build(home, homeController, renderer, WinTestKit.setup(renderer));
  }

  private static PointsOfViewDialog build(Home home, HomeController homeController, Renderer renderer,
                                          RendererSetup setup) throws Exception {
    JobFolders jobs = new JobFolders(OUT.resolve("jobs"), (int) CONFIG.tunable("client.keepJobs"));
    return onEdt(() -> {
      PointsOfViewDialog built = new PointsOfViewDialog(null, home, homeController, CONFIG, LABELS,
          QualityMemory.inMemory());
      PointsOfViewController controller = new PointsOfViewController(home, homeController.getVersion(), "wintest",
          renderer, setup, SceneExporter::export, jobs, EventQueue::invokeLater, WORKER,
          System::nanoTime, CONFIG, LABELS, (png, target, panorama) -> ImageSaver.saveFile(png, target, CONFIG,
          panorama), built);
      built.attach(controller);
      return built;
    });
  }

  /**
   * SH3D's controller of the home with its view built (the home's pane, its 3D view and their controllers), as an
   * open home in SH3D has them before any plugin window opens; made on the event thread.
   */
  private static HomeController homeController(Home home) throws Exception {
    return onEdt(() -> {
      HomeController controller = new HomeController(home, new DefaultUserPreferences(), new SwingViewFactory());
      controller.getView();
      return controller;
    });
  }

  /** What the action does once the window is built: the controller opens, the window shows; then the hello. */
  private static void open(PointsOfViewDialog shown) throws Exception {
    onEdt(() -> {
      shown.controller().open();
      shown.setVisible(true);
      return null;
    });
    waitUntil("the device line names the GPU", OPEN_LIMIT_S, () -> onEdt(() -> shown.deviceLineText().contains(GPU)));
  }

  /** A batch's state at its first view, as the controller shows it: Render… off, Stop on, the folder known. */
  private static BatchState running(Path folder) {
    return new BatchState(GPU, false, true, true, "View 1 of 3: Kitchen", 10, "0:05", "3/64", null, null, false,
        folder, RendererReadiness.Offer.NONE);
  }

  /** The state after the batch ended: Render… on again. */
  private static BatchState ended(Path folder) {
    return new BatchState(GPU, true, false, false, "Done in 0:42", 100, "0:42", "64/64", null, "3 of 3 saved.",
        false, folder, RendererReadiness.Offer.NONE);
  }

  /** The settings a running batch locks, by name. */
  private static List<String> settings() {
    return Arrays.asList("views", "width", "height", "proportions", "draft", "standard", "high", "custom", "minutes",
        "ceilingLights", "format", "brightness", "auto");
  }

  private static boolean enabled(PointsOfViewDialog shown, String setting) {
    switch (setting) {
      case "views":
        return shown.viewList().isEnabled();
      case "width":
        return shown.widthSpinner().isEnabled();
      case "height":
        return shown.heightSpinner().isEnabled();
      case "proportions":
        return shown.proportionsList().isEnabled();
      case "minutes":
        return shown.minutesSpinner().isEnabled();
      case "ceilingLights":
        return shown.ceilingLightsBox().isEnabled();
      case "format":
        return shown.formatList().isEnabled();
      case "brightness":
        return shown.brightnessSlider().isEnabled();
      case "auto":
        return shown.autoButton().isEnabled();
      default:
        return shown.qualityButton(setting).isEnabled();
    }
  }

  /** The names the list shows, in order. */
  private static List<String> names(JList<Camera> list) {
    List<String> names = new ArrayList<String>();
    for (int i = 0; i < list.getModel().getSize(); i++) {
      names.add(list.getModel().getElementAt(i).getName());
    }
    return names;
  }

  /** Selects the view at {@code index} and presses Space on the list, as the keyboard does. */
  private static void pressSpace(PointsOfViewDialog shown, int index) throws Exception {
    onEdt(() -> {
      JList<Camera> list = shown.viewList();
      list.setSelectedIndex(index);
      Object name = list.getInputMap(JComponent.WHEN_FOCUSED).get(KeyStroke.getKeyStroke("pressed SPACE"));
      assertNotNull(name, "Space is bound on the list");
      Action toggle = list.getActionMap().get(name);
      assertNotNull(toggle, "Space's action");
      toggle.actionPerformed(new ActionEvent(list, ActionEvent.ACTION_PERFORMED, "space"));
      return null;
    });
  }

  /** Clicks the view at {@code index} with the mouse, in the middle of its row. */
  private static void click(PointsOfViewDialog shown, int index) throws Exception {
    onEdt(() -> {
      JList<Camera> list = shown.viewList();
      Rectangle cell = list.getCellBounds(index, index);
      assertNotNull(cell, "the list is laid out");
      int x = cell.x + cell.width / 2;
      int y = cell.y + cell.height / 2;
      long now = System.currentTimeMillis();
      list.dispatchEvent(new MouseEvent(list, MouseEvent.MOUSE_PRESSED, now, 0, x, y, 1, false, MouseEvent.BUTTON1));
      list.dispatchEvent(new MouseEvent(list, MouseEvent.MOUSE_RELEASED, now, 0, x, y, 1, false,
          MouseEvent.BUTTON1));
      list.dispatchEvent(new MouseEvent(list, MouseEvent.MOUSE_CLICKED, now, 0, x, y, 1, false, MouseEvent.BUTTON1));
      return null;
    });
  }

  /**
   * A renderer that answers its hello at once, as a renderer 0.15.0 on the test machine's GPU would, and starts
   * nothing: no process, no job. These tests never click Render….
   */
  private static final class HelloOnly implements Renderer {
    @Override
    public CompletableFuture<Hello> hello() {
      return CompletableFuture.completedFuture(new Hello(1, "0.15.0", "2.10.1",
          Collections.singletonList(new Device(GPU, 8191, "621.47")), true, Collections.<String>emptyList()));
    }

    @Override
    public RenderHandle render(RenderRequest request, String owner, JobListener listener)
        throws RendererUnavailableException {
      throw new RendererUnavailableException(Reason.of("clientClosed", "These tests render nothing"));
    }

    @Override
    public RendererHold hold(String owner) {
      return new RendererHold() {
        @Override
        public String owner() {
          return owner;
        }

        @Override
        public RenderHandle render(RenderRequest request, JobListener listener) throws RendererUnavailableException {
          return HelloOnly.this.render(request, owner, listener);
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
      return RendererCommand.of(Collections.singletonList("no program: hello only"));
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
