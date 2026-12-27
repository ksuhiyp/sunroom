// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.plugin;

import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.plugin.Plugin;
import com.eteks.sweethome3d.plugin.PluginAction;
import com.eteks.sweethome3d.viewcontroller.HomeController;
import java.awt.Component;
import java.awt.EventQueue;
import java.awt.Window;
import java.awt.event.WindowAdapter;
import java.awt.event.WindowEvent;
import java.text.MessageFormat;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.ResourceBundle;
import java.util.concurrent.Executor;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import javax.swing.JOptionPane;
import javax.swing.SwingUtilities;
import sh3dgpu.exporter.ExportConfig;
import sh3dgpu.exporter.SceneExporter;
import sh3dgpu.install.RendererSetup;
import sh3dgpu.sidecar.JobFolders;
import sh3dgpu.sidecar.PluginLog;
import sh3dgpu.sidecar.SunroomFolders;
import sh3dgpu.ui.GpuPhotoController;
import sh3dgpu.ui.GpuPhotoDialog;
import sh3dgpu.ui.QualityMemory;

/**
 * "GPU Photo…" in the Tools menu (UC-04, AC-03-1): opens the home's GPU Photo dialog, or brings it to the front, one
 * per home (spec section 6.1). Each opening builds a new dialog and a new {@link GpuPhotoController}, which looks for
 * the renderer again and asks for its hello, so a renderer that failed to start is started again, and one installed
 * meanwhile is found (P3-5: {@link RendererSetup#prepare()}; an install from an open window is taken up by that window
 * when it ends, BL-032). Closing the dialog closes its controller, and
 * {@link GpuRenderPlugin#destroy()} closes the dialog when the home closes. A closed dialog is not kept: the action
 * lets go of it as it closes, with its controller and its image (BL-030).
 *
 * <p>The controller's wiring: the Swing event thread ({@code EventQueue::invokeLater}), {@link Worker one worker
 * thread} shared by every home's controller for the whole session, {@code System::nanoTime}, the renderer the homes
 * share and its setup ({@link RendererSetup#session()}), {@code SceneExporter::export}, and the job folders in
 * {@code <Sunroom>/jobs} (or the folder of {@code -Dsunroom.jobs}, which the Windows tests set), the
 * {@code client.keepJobs} newest kept.
 */
final class GpuPhotoAction extends PluginAction {
  private static final String BUNDLE = "sh3dgpu.plugin.package";
  private static final String PREFIX = "GPU_PHOTO";
  private static final String TITLE = PREFIX + ".title";
  private static final String OPEN_FAILED = PREFIX + ".openFailed";
  /** The labels this action reads itself, beside the menu properties {@code PluginAction} reads (see its test). */
  static final List<String> LABEL_KEYS = Collections.unmodifiableList(Arrays.asList(TITLE, OPEN_FAILED));

  private final Plugin plugin;
  /** This home's open dialog, or null. Event thread only. */
  private GpuPhotoDialog dialog;

  GpuPhotoAction(Plugin plugin) {
    super(BUNDLE, PREFIX, plugin.getPluginClassLoader(), true);
    this.plugin = plugin;
  }

  /** Called by SH3D on the Swing event thread. */
  @Override
  public void execute() {
    if (dialog != null && dialog.isDisplayable()) {
      dialog.setVisible(true);
      dialog.toFront();
      return;
    }
    dialog = null;
    ResourceBundle labels = ResourceBundle.getBundle(BUNDLE, Locale.getDefault(), plugin.getPluginClassLoader());
    try {
      dialog = open(labels);
    } catch (Throwable failure) {   // out of memory included: it must reach the user, and SH3D must keep running
      PluginLog.session().failure("GPU Photo could not open", failure);
      JOptionPane.showMessageDialog(homeWindow(plugin), MessageFormat.format(labels.getString(OPEN_FAILED),
          PluginLog.describe(failure)), labels.getString(TITLE), JOptionPane.ERROR_MESSAGE);
    }
  }

  /** Closes this home's dialog, if open: its controller stops a running job. Event thread. */
  void closeDialog() {
    if (dialog != null) {
      dialog.close();
      dialog = null;
    }
  }

  /** Builds the dialog and its controller, opens the controller (it asks for the renderer's hello), shows it. */
  private GpuPhotoDialog open(ResourceBundle labels) {
    Home home = plugin.getHome();
    HomeController homeController = plugin.getHomeController();
    ExportConfig config = ExportConfig.load();
    JobFolders jobs = jobFolders(config);
    String version = plugin.getVersion() != null ? plugin.getVersion() : "";
    QualityMemory quality = qualityMemory();
    GpuPhotoDialog opened = new GpuPhotoDialog(homeWindow(plugin), home, homeController, config, labels, quality);
    opened.addWindowListener(new WindowAdapter() {
      @Override
      public void windowClosed(WindowEvent event) {
        if (dialog == opened) {
          dialog = null;   // a closed dialog is not kept, nor its controller and image (BL-030)
        }
      }
    });
    try {
      RendererSetup setup = RendererSetup.session();
      GpuPhotoController controller = new GpuPhotoController(home, homeController.getVersion(), version,
          setup.renderer(), setup, SceneExporter::export, jobs, EventQueue::invokeLater, Worker.INSTANCE,
          System::nanoTime, config, labels, opened);
      opened.attach(controller);
      controller.open();
      opened.setVisible(true);
      return opened;
    } catch (RuntimeException | Error failure) {
      opened.close();
      throw failure;
    }
  }

  /** The job folders in {@code <Sunroom>/jobs}, or in {@code -Dsunroom.jobs}. */
  static JobFolders jobFolders(ExportConfig config) {
    return new JobFolders(SunroomFolders.jobsRoot(System.getenv(), System.getProperty("user.home"),
        System.getProperty(SunroomFolders.JOBS_PROPERTY)), (int) config.tunable("client.keepJobs"));
  }

  /** The remembered quality, read now, so a window opens on the last choice of any home. */
  static QualityMemory qualityMemory() {
    return new QualityMemory(SunroomFolders.settingsRoot(System.getenv(), System.getProperty("user.home"),
        System.getProperty(SunroomFolders.SETTINGS_PROPERTY)).resolve(QualityMemory.FILE_NAME));
  }

  /** The window of the home {@code plugin} belongs to, or null. */
  static Window homeWindow(Plugin plugin) {
    HomeController controller = plugin.getHomeController();
    Object view = controller != null ? controller.getView() : null;
    return view instanceof Component ? SwingUtilities.getWindowAncestor((Component) view) : null;
  }

  /**
   * The worker every home's GPU Photo and points-of-view controllers share: one thread for the whole session, never
   * shut down, so a job that outlives its dialog still ends and its folders are pruned (GpuPhotoController's {@code
   * worker}). Made on first use; a daemon, so it never keeps SH3D from quitting. The controller turns its tasks'
   * failures into messages; a failure that still escapes one is logged ({@link PluginLog}) and the thread goes on.
   */
  static final class Worker {
    private static final ExecutorService THREAD = Executors.newSingleThreadExecutor(runnable -> {
      Thread thread = new Thread(runnable, "Sunroom worker");
      thread.setDaemon(true);
      return thread;
    });
    static final Executor INSTANCE = task -> THREAD.execute(() -> {
      try {
        task.run();
      } catch (Throwable failure) {
        PluginLog.session().failure("A Sunroom task failed on the worker thread", failure);
      }
    });

    private Worker() {
    }
  }
}
