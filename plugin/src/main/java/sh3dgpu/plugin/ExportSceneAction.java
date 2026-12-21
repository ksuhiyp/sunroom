// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.plugin;

import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.HomeEnvironment;
import com.eteks.sweethome3d.plugin.Plugin;
import com.eteks.sweethome3d.plugin.PluginAction;
import com.eteks.sweethome3d.viewcontroller.HomeController;
import java.awt.Component;
import java.awt.EventQueue;
import java.io.File;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.text.MessageFormat;
import java.time.Instant;
import java.time.LocalDateTime;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.ResourceBundle;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import javax.swing.JFileChooser;
import javax.swing.JOptionPane;
import sh3dgpu.exporter.ExportOptions;
import sh3dgpu.exporter.HomeSnapshot;
import sh3dgpu.exporter.SceneExporter;
import sh3dgpu.exporter.ScenePackage;
import sh3dgpu.sidecar.PluginLog;
import sh3dgpu.sidecar.SunroomFolders;

/**
 * "Export Render Scene…" in the Tools menu (UC-10): writes the open home as a scene package
 * ({@code scene.glb} and {@code scene.sh3d_render.json}) into a new folder of its own, {@code <home>-<yyyyMMdd-HHmmss>},
 * inside a parent folder the user picks. The home is snapshotted on the Swing event thread when the command is chosen;
 * the export, folder creation included, runs on its own thread, so SH3D stays responsive and the user may go on
 * editing (CLAUDE.md rule 4). The image size is the home's stored photo size, with the {@code standard} preset,
 * device {@code auto} and denoising on; the ceiling lights are on when the home's ceiling light colour is above 0, as
 * SH3D's own photo renders it (T3).
 *
 * <p>The command is disabled from the moment its export is handed to the thread until it ends, success or failure,
 * so clicks do not queue exports that each hold a copy of the home. Every failure, before the thread (the snapshot,
 * the folder chooser, the options) or on it, ends in the same failure message; a failed export deletes the folder it
 * created when that folder is still empty, and never one that holds anything.
 */
final class ExportSceneAction extends PluginAction {
  private static final String BUNDLE = "sh3dgpu.plugin.package";
  private static final String PREFIX = "EXPORT_RENDER_SCENE";
  private static final String TITLE = PREFIX + ".title";
  private static final String CHOOSER_TITLE = PREFIX + ".chooserTitle";
  private static final String CHOOSER_APPROVE = PREFIX + ".chooserApprove";
  private static final String DONE_MESSAGE = PREFIX + ".doneMessage";
  private static final String EMPTY_REPORT = PREFIX + ".emptyReport";
  private static final String FAILED_MESSAGE = PREFIX + ".failedMessage";
  /** The labels this action reads, beside the menu properties {@code PluginAction} reads (PackagePropertiesTest). */
  static final List<String> LABEL_KEYS = Collections.unmodifiableList(
      Arrays.asList(TITLE, CHOOSER_TITLE, CHOOSER_APPROVE, DONE_MESSAGE, EMPTY_REPORT, FAILED_MESSAGE));
  private static final String PRESET = "standard";
  private static final String DEVICE = "auto";
  private static final boolean DENOISE = true;
  /** The automatic exposure: GPU Photo's brightness is GPU Photo's own (ExposureMemory), not the export's. */
  private static final double EXPOSURE_EV = 0;
  private static final long IDLE_THREAD_SECONDS = 60;

  private final Plugin plugin;
  /** One export at a time, in order; the thread ends when idle, so a home left open keeps none. */
  private final ThreadPoolExecutor executor;

  ExportSceneAction(Plugin plugin) {
    super(BUNDLE, PREFIX, plugin.getPluginClassLoader(), true);
    this.plugin = plugin;
    this.executor = new ThreadPoolExecutor(1, 1, IDLE_THREAD_SECONDS, TimeUnit.SECONDS,
        new LinkedBlockingQueue<Runnable>(), runnable -> {
          Thread thread = new Thread(runnable, "Sunroom export");
          thread.setDaemon(true);
          return thread;
        });
    this.executor.allowCoreThreadTimeOut(true);
  }

  /** Called by SH3D on the Swing event thread. */
  @Override
  public void execute() {
    ResourceBundle labels = ResourceBundle.getBundle(BUNDLE, Locale.getDefault(), plugin.getPluginClassLoader());
    try {
      Home home = plugin.getHome();
      HomeSnapshot snapshot = HomeSnapshot.take(home);
      Path parent = chooseParent(labels, SunroomFolders.exportsRoot(System.getenv(), System.getProperty("user.home")));
      if (parent == null) {
        return;
      }
      LocalDateTime now = LocalDateTime.now();
      HomeEnvironment environment = home.getEnvironment();
      HomeController controller = plugin.getHomeController();
      ExportOptions options = new ExportOptions(environment.getPhotoWidth(), environment.getPhotoHeight(), PRESET,
          DEVICE, DENOISE, EXPOSURE_EV, environment.getCeillingLightColor() > 0,
          controller != null ? controller.getVersion() : "", plugin.getVersion(), Instant.now(), snapshot.homeName());
      setEnabled(false);   // until the export ends: export() enables it again on the event thread
      executor.execute(() -> export(snapshot, options, parent, now, labels));
    } catch (Throwable failure) {   // the snapshot, the chooser, the options or the hand-over: the same message
      PluginLog.session().failure("Export Render Scene could not start", failure);
      setEnabled(true);
      showFailure(failure, labels);
    }
  }

  /** Runs on the export thread; enables the command again and reports to the user, on the event thread. */
  private void export(HomeSnapshot snapshot, ExportOptions options, Path parent, LocalDateTime now,
      ResourceBundle labels) {
    Runnable report = null;
    Path folder = null;
    try {
      folder = SunroomFolders.createUniqueFolder(parent, snapshot.homeName(), now);
      ScenePackage exported = SceneExporter.export(snapshot, options, folder);
      String message = MessageFormat.format(labels.getString(DONE_MESSAGE),
          exported.glb().toString(), exported.json().toString(), reportText(exported.report(), labels));
      report = () -> JOptionPane.showMessageDialog(parentComponent(), message, labels.getString(TITLE),
          JOptionPane.INFORMATION_MESSAGE);
    } catch (Throwable failure) {   // anything, out of memory included, must reach the user: the executor would drop it
      PluginLog.session().failure("Export Render Scene failed", failure);
      deleteIfEmpty(folder);
      report = () -> showFailure(failure, labels);
    } finally {
      Runnable shown = report;
      EventQueue.invokeLater(() -> {
        setEnabled(true);
        if (shown != null) {
          shown.run();
        }
      });
    }
  }

  /** The export failed: one message, whatever failed and wherever. Event thread. */
  private void showFailure(Throwable failure, ResourceBundle labels) {
    JOptionPane.showMessageDialog(parentComponent(),
        MessageFormat.format(labels.getString(FAILED_MESSAGE), PluginLog.describe(failure)),
        labels.getString(TITLE), JOptionPane.ERROR_MESSAGE);
  }

  /**
   * Deletes the folder a failed export created if nothing is in it ({@link Files#delete} refuses a folder that is not
   * empty, so a package, or anything else, is never deleted). Never throws: the export's failure is the one to report.
   */
  private static void deleteIfEmpty(Path folder) {
    if (folder == null) {
      return;
    }
    try {
      Files.delete(folder);
    } catch (IOException | RuntimeException kept) {
      // not empty, already gone, or not deletable: left as it is
    }
  }

  /** One {@code rule.counter: count} line per counter of the export report. */
  private static String reportText(Map<String, Object> report, ResourceBundle labels) {
    if (report.isEmpty()) {
      return labels.getString(EMPTY_REPORT);
    }
    StringBuilder text = new StringBuilder();
    for (Map.Entry<String, Object> rule : report.entrySet()) {
      for (Map.Entry<?, ?> counter : ((Map<?, ?>) rule.getValue()).entrySet()) {
        text.append(rule.getKey()).append('.').append(counter.getKey()).append(": ").append(counter.getValue())
            .append('\n');
      }
    }
    return text.toString().trim();
  }

  /**
   * The parent folder the user picks, the exports folder preselected (it is created first if missing); null if
   * cancelled. Only an existing folder is ever suggested: a chooser in {@code DIRECTORIES_ONLY} mode drops a selection
   * that does not exist yet and returns its current folder instead (Step 4 finding).
   */
  private Path chooseParent(ResourceBundle labels, Path exportsRoot) {
    JFileChooser chooser = new JFileChooser();
    chooser.setDialogTitle(labels.getString(CHOOSER_TITLE));
    chooser.setFileSelectionMode(JFileChooser.DIRECTORIES_ONLY);
    File exports = exportsRoot.toFile();
    if (exports.isDirectory() || exports.mkdirs()) {
      chooser.setCurrentDirectory(exports);
    }
    if (chooser.showDialog(parentComponent(), labels.getString(CHOOSER_APPROVE))
        != JFileChooser.APPROVE_OPTION) {
      return null;
    }
    File picked = chooser.getSelectedFile() != null ? chooser.getSelectedFile() : chooser.getCurrentDirectory();
    return picked != null ? picked.toPath() : null;
  }

  private Component parentComponent() {
    HomeController controller = plugin.getHomeController();
    Object view = controller != null ? controller.getView() : null;
    return view instanceof Component ? (Component) view : null;
  }
}
