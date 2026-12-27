// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import java.io.IOException;
import java.nio.file.FileAlreadyExistsException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.Locale;
import java.util.Map;
import java.util.regex.Pattern;

/**
 * Where Sunroom keeps its files, and how a new export or job folder is named and created. The root is
 * {@code %LOCALAPPDATA%\Sunroom} on Windows (plan ruling), else {@code $XDG_DATA_HOME/Sunroom}, by default
 * {@code ~/.local/share/Sunroom}; under it {@code exports}, {@code jobs}, {@code logs} and {@code renderer}. The
 * environment and the home folder are parameters, so the rules are testable on any system.
 */
public final class SunroomFolders {
  /** The system property naming another jobs folder (an absolute folder), for the tests: see {@code jobsRoot}. */
  public static final String JOBS_PROPERTY = "sunroom.jobs";
  /** The system property naming another folder for GPU Photo's settings (an absolute folder), for the tests. */
  public static final String SETTINGS_PROPERTY = "sunroom.settings";
  /** The system property naming another folder to install the renderer under (an absolute folder), for the tests. */
  public static final String INSTALL_PROPERTY = "sunroom.installRoot";
  /** Plan ruling: an export's or a job's folder is {@code <home>-<yyyyMMdd-HHmmss>}. */
  private static final DateTimeFormatter FOLDER_TIME = DateTimeFormatter.ofPattern("yyyyMMdd-HHmmss", Locale.ROOT);
  private static final String UNSAVED_HOME = "home";
  /** Characters a Windows file name cannot hold, and control characters. */
  private static final Pattern NOT_IN_A_FOLDER_NAME = Pattern.compile("[\\p{Cntrl}<>:\"/\\\\|?*]");

  private SunroomFolders() {
  }

  /** Sunroom's own folder; nothing is created. */
  public static Path root(Map<String, String> environment, String userHome) {
    String localAppData = environment.get("LOCALAPPDATA");
    if (localAppData != null && !localAppData.isEmpty()) {
      return Paths.get(localAppData, "Sunroom");
    }
    String dataHome = environment.get("XDG_DATA_HOME");
    Path data = dataHome != null && !dataHome.isEmpty() ? Paths.get(dataHome) : Paths.get(userHome, ".local", "share");
    return data.resolve("Sunroom");
  }

  /** Where Export Render Scene… suggests to write: {@code <root>/exports}. */
  public static Path exportsRoot(Map<String, String> environment, String userHome) {
    return root(environment, userHome).resolve("exports");
  }

  /** Where GPU Photo's job folders go: {@code <root>/jobs}. */
  public static Path jobsRoot(Map<String, String> environment, String userHome) {
    return root(environment, userHome).resolve("jobs");
  }

  /**
   * Where GPU Photo… puts its job folders: the folder named by the system property {@value #JOBS_PROPERTY} when it is
   * set and not empty (made absolute, as {@code -Dsunroom.renderer} is), else {@link #jobsRoot(Map, String)}. The
   * Windows tests set it to their own output folder (tools/windows_test.sh), so a test never writes into, nor prunes,
   * the user's own jobs.
   *
   * @param jobsProperty the property's value ({@code System.getProperty(JOBS_PROPERTY)}), or null
   */
  public static Path jobsRoot(Map<String, String> environment, String userHome, String jobsProperty) {
    if (jobsProperty != null && !jobsProperty.isEmpty()) {
      return Paths.get(jobsProperty).toAbsolutePath();
    }
    return jobsRoot(environment, userHome);
  }

  /**
   * Where GPU Photo… keeps its settings file ({@code gpu-photo.properties}): the folder named by the system property
   * {@value #SETTINGS_PROPERTY} when it is set and not empty (made absolute, as {@link #jobsRoot(Map, String, String)}
   * does), else Sunroom's own folder, {@link #root(Map, String)}. The Windows tests set it to their own output folder
   * (tools/windows_test.sh), so a test never reads, nor writes, the user's own settings.
   *
   * @param settingsProperty the property's value ({@code System.getProperty(SETTINGS_PROPERTY)}), or null
   */
  public static Path settingsRoot(Map<String, String> environment, String userHome, String settingsProperty) {
    if (settingsProperty != null && !settingsProperty.isEmpty()) {
      return Paths.get(settingsProperty).toAbsolutePath();
    }
    return root(environment, userHome);
  }

  /** Where the renderer's stderr log goes: {@code <root>/logs}. */
  public static Path logsRoot(Map<String, String> environment, String userHome) {
    return root(environment, userHome).resolve("logs");
  }

  /**
   * The folder the renderer is installed under: the folder named by the system property {@value #INSTALL_PROPERTY}
   * when it is set and not empty (made absolute), else Sunroom's own folder, {@link #root(Map, String)}.
   *
   * @param installProperty the property's value, or null
   */
  public static Path installRoot(Map<String, String> environment, String userHome, String installProperty) {
    if (installProperty != null && !installProperty.isEmpty()) {
      return Paths.get(installProperty).toAbsolutePath();
    }
    return root(environment, userHome);
  }

  /** Where the installer puts the renderer by default: {@code <root>/renderer}. */
  public static Path rendererRoot(Map<String, String> environment, String userHome) {
    return rendererRoot(environment, userHome, null);
  }

  /** Where the installer puts the renderer: {@code renderer} under {@link #installRoot}. */
  public static Path rendererRoot(Map<String, String> environment, String userHome, String installProperty) {
    return installRoot(environment, userHome, installProperty).resolve("renderer");
  }

  /** {@code <home>-<yyyyMMdd-HHmmss>}; a home never saved is called {@code home}. */
  public static String folderName(String homeName, LocalDateTime now) {
    String name = homeName != null && !homeName.isEmpty()
        ? NOT_IN_A_FOLDER_NAME.matcher(homeName).replaceAll("_") : UNSAVED_HOME;
    return name + "-" + FOLDER_TIME.format(now);
  }

  /**
   * Creates a new folder in {@code parent}: {@link #folderName}, or with {@code -2}, {@code -3}, … when a folder or
   * file of that name exists (two in the same second). {@code createDirectory} fails when the name is taken, so the
   * check and the creation are one step and nothing is ever written into an earlier folder.
   */
  public static Path createUniqueFolder(Path parent, String homeName, LocalDateTime now) throws IOException {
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
