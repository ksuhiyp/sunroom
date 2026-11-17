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
import java.nio.file.FileAlreadyExistsException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.text.MessageFormat;
import java.time.Instant;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.Locale;
import java.util.Map;
import java.util.ResourceBundle;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import java.util.regex.Pattern;
import javax.swing.JFileChooser;
import javax.swing.JOptionPane;
import sh3dgpu.exporter.ExportOptions;
import sh3dgpu.exporter.HomeSnapshot;
import sh3dgpu.exporter.SceneExporter;
import sh3dgpu.exporter.ScenePackage;

/**
 * "Export Render Scene…" in the Tools menu (UC-10): writes the open home as a scene package
 * ({@code scene.glb} and {@code scene.sh3d_render.json}) into a new folder of its own, {@code <home>-<yyyyMMdd-HHmmss>},
 * inside a parent folder the user picks. The home is snapshotted on the Swing event thread when the command is chosen;
 * the export, folder creation included, runs on its own thread, so SH3D stays responsive and the user may go on
 * editing (CLAUDE.md rule 4). The image size is the home's stored photo size, with the {@code standard} preset,
 * device {@code auto} and denoising on.
 */
final class ExportSceneAction extends PluginAction {
  private static final String BUNDLE = "sh3dgpu.plugin.package";
  private static final String PREFIX = "EXPORT_RENDER_SCENE";
  private static final String PRESET = "standard";
  private static final String DEVICE = "auto";
  private static final boolean DENOISE = true;
  /** Plan ruling: an export's folder is {@code <home>-<yyyyMMdd-HHmmss>}, by default under the exports folder. */
  private static final DateTimeFormatter FOLDER_TIME = DateTimeFormatter.ofPattern("yyyyMMdd-HHmmss", Locale.ROOT);
  private static final String UNSAVED_HOME = "home";
  /** Characters a Windows file name cannot hold, and control characters. */
  private static final Pattern NOT_IN_A_FOLDER_NAME = Pattern.compile("[\\p{Cntrl}<>:\"/\\\\|?*]");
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
    Home home = plugin.getHome();
    HomeSnapshot snapshot = HomeSnapshot.take(home);
    Path parent = chooseParent(labels, exportsRoot(System.getenv(), System.getProperty("user.home")));
    if (parent == null) {
      return;
    }
    LocalDateTime now = LocalDateTime.now();
    HomeEnvironment environment = home.getEnvironment();
    HomeController controller = plugin.getHomeController();
    ExportOptions options = new ExportOptions(environment.getPhotoWidth(), environment.getPhotoHeight(), PRESET,
        DEVICE, DENOISE, controller != null ? controller.getVersion() : "", plugin.getVersion(), Instant.now(),
        snapshot.homeName());
    executor.execute(() -> export(snapshot, options, parent, now, labels));
  }

  /** Runs on the export thread; reports to the user on the event thread. */
  private void export(HomeSnapshot snapshot, ExportOptions options, Path parent, LocalDateTime now,
      ResourceBundle labels) {
    String message;
    int type;
    try {
      Path folder = createExportFolder(parent, snapshot.homeName(), now);
      ScenePackage exported = SceneExporter.export(snapshot, options, folder);
      message = MessageFormat.format(labels.getString(PREFIX + ".doneMessage"),
          exported.glb().toString(), exported.json().toString(), reportText(exported.report(), labels));
      type = JOptionPane.INFORMATION_MESSAGE;
    } catch (Throwable failure) {   // anything, out of memory included, must reach the user: the executor would drop it
      failure.printStackTrace();
      message = MessageFormat.format(labels.getString(PREFIX + ".failedMessage"), failure.toString());
      type = JOptionPane.ERROR_MESSAGE;
    }
    String shown = message;
    int shownType = type;
    EventQueue.invokeLater(() -> JOptionPane.showMessageDialog(parentComponent(), shown,
        labels.getString(PREFIX + ".title"), shownType));
  }

  /** One {@code rule.counter: count} line per counter of the export report. */
  private static String reportText(Map<String, Object> report, ResourceBundle labels) {
    if (report.isEmpty()) {
      return labels.getString(PREFIX + ".emptyReport");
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
    chooser.setDialogTitle(labels.getString(PREFIX + ".chooserTitle"));
    chooser.setFileSelectionMode(JFileChooser.DIRECTORIES_ONLY);
    File exports = exportsRoot.toFile();
    if (exports.isDirectory() || exports.mkdirs()) {
      chooser.setCurrentDirectory(exports);
    }
    if (chooser.showDialog(parentComponent(), labels.getString(PREFIX + ".chooserApprove"))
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

  /**
   * Where exports go: {@code %LOCALAPPDATA%\Sunroom\exports} on Windows (plan ruling), else
   * {@code $XDG_DATA_HOME/Sunroom/exports}, by default {@code ~/.local/share/Sunroom/exports}.
   */
  static Path exportsRoot(Map<String, String> environment, String userHome) {
    String localAppData = environment.get("LOCALAPPDATA");
    if (localAppData != null && !localAppData.isEmpty()) {
      return Paths.get(localAppData, "Sunroom", "exports");
    }
    String dataHome = environment.get("XDG_DATA_HOME");
    Path data = dataHome != null && !dataHome.isEmpty() ? Paths.get(dataHome) : Paths.get(userHome, ".local", "share");
    return data.resolve("Sunroom").resolve("exports");
  }

  /** {@code <home>-<yyyyMMdd-HHmmss>}; a home never saved is called {@code home}. */
  static String folderName(String homeName, LocalDateTime now) {
    String name = homeName != null && !homeName.isEmpty()
        ? NOT_IN_A_FOLDER_NAME.matcher(homeName).replaceAll("_") : UNSAVED_HOME;
    return name + "-" + FOLDER_TIME.format(now);
  }

  /**
   * Creates the export's own folder in {@code parent}: {@link #folderName}, or with {@code -2}, {@code -3}, … when a
   * folder or file of that name exists (two exports in the same second). {@code createDirectory} fails when the name is
   * taken, so the check and the creation are one step and an export never writes into an earlier package.
   */
  static Path createExportFolder(Path parent, String homeName, LocalDateTime now) throws IOException {
    String name = folderName(homeName, now);
    for (int attempt = 1;; attempt++) {
      Path folder = parent.resolve(attempt == 1 ? name : name + "-" + attempt);
      try {
        return Files.createDirectory(folder);
      } catch (FileAlreadyExistsException taken) {
        // try the next name
      }
    }
  }
}
