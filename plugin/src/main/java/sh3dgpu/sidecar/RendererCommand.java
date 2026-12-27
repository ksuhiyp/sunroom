// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import java.io.File;
import java.nio.file.Files;
import java.nio.file.InvalidPathException;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Properties;

/**
 * The program the client starts as the renderer, found once; immutable. {@link #locate} applies the plan's
 * resolution: the system property {@value #PROPERTY}, else the environment variable {@value #ENVIRONMENT_VARIABLE},
 * else the install folder {@code <Sunroom>\renderer} ({@link SunroomFolders#rendererRoot}). The value is a renderer
 * folder or a program: a folder runs its {@code python\python.exe} (the Windows zip's layout), its
 * {@code python/bin/python3} (the Linux zip's, with {@code -I} as well) or, for a virtual environment, its
 * {@code bin/python}, with {@code -X utf8 -m sunroom_render} (protocol section 8.3: python itself, so killing the
 * process ends the renderer); a file is run as it is, without arguments. {@link #origin()} says where the command came
 * from: only the install folder's renderer may be replaced by the plugin.
 */
public final class RendererCommand {
  /** The system property naming a renderer folder or program. */
  public static final String PROPERTY = "sunroom.renderer";
  /** The environment variable naming a renderer folder or program, used when the property is not set. */
  public static final String ENVIRONMENT_VARIABLE = "SUNROOM_RENDERER";
  private static final List<String> MODULE_ARGUMENTS = Arrays.asList("-X", "utf8", "-m", "sunroom_render");
  private static final String LIBRARY_PATH = "LD_LIBRARY_PATH";

  /** Where a command came from. */
  public enum Origin {
    /** The plugin's own install folder, which it may replace. */
    INSTALL_FOLDER,
    /** The developer's system property {@value RendererCommand#PROPERTY}. */
    PROPERTY,
    /** The developer's environment variable {@value RendererCommand#ENVIRONMENT_VARIABLE}. */
    VARIABLE,
    /** Given by the caller (tests, other renderers). */
    GIVEN
  }

  private final Origin origin;
  private final Path folder;
  private final List<String> argv;
  private final Map<String, String> environment;
  private final Reason problem;

  private RendererCommand(Origin origin, Path folder, List<String> argv, Map<String, String> environment,
      Reason problem) {
    this.origin = origin;
    this.folder = folder;
    this.argv = Collections.unmodifiableList(new ArrayList<String>(argv));
    this.environment = Collections.unmodifiableMap(new LinkedHashMap<String, String>(environment));
    this.problem = problem;
  }

  /**
   * Finds the renderer. Nothing is started; a renderer that is not there gives a command that is not
   * {@link #installed()}, whose {@link #problem()} names the path looked at and where it came from. The command's
   * {@link #environment()} is {@link #launchEnvironment}.
   *
   * @param environment the process environment ({@code System.getenv()})
   * @param properties the system properties ({@code System.getProperties()}); {@code user.home} and
   *     {@value SunroomFolders#INSTALL_PROPERTY} are read for the install folder, {@code os.name} and {@code java.home}
   *     for {@link #launchEnvironment}
   */
  public static RendererCommand locate(Map<String, String> environment, Properties properties) {
    String property = properties.getProperty(PROPERTY);
    String variable = environment.get(ENVIRONMENT_VARIABLE);
    Origin origin = property != null && !property.isEmpty() ? Origin.PROPERTY
        : variable != null && !variable.isEmpty() ? Origin.VARIABLE : Origin.INSTALL_FOLDER;
    Path path;
    try {
      if (origin == Origin.PROPERTY) {
        path = Paths.get(property).toAbsolutePath();
      } else if (origin == Origin.VARIABLE) {
        path = Paths.get(variable).toAbsolutePath();
      } else {
        path = SunroomFolders.rendererRoot(environment, properties.getProperty("user.home"),
            properties.getProperty(SunroomFolders.INSTALL_PROPERTY));
      }
    } catch (InvalidPathException e) {
      return missing(origin, null, Reason.of("pathNotUsable", "the renderer path is not usable: " + e.getMessage(),
          e.getMessage()));
    }
    RendererCommand command = Files.isRegularFile(path)
        ? new RendererCommand(origin, null, Collections.singletonList(path.toString()),
            Collections.<String, String>emptyMap(), null)
        : inFolder(path, origin);
    return command.installed() ? command.withEnvironment(launchEnvironment(environment, properties)) : command;
  }

  /**
   * The variables to override in a renderer's environment, which it otherwise inherits from SH3D: on Linux, the
   * {@code LD_LIBRARY_PATH} without SH3D's own folders ({@link #filteredLibraryPath}), when that differs. SH3D's folder
   * is known only in the bundle's layout, {@code java.home} = {@code <bundle>/runtime} with {@code <bundle>} not the
   * filesystem root (docs/phase3-log.md, "P3-5: renderer install", "Spike", S4); with any other {@code java.home}, a
   * system JDK's for one, nothing is changed. {@link #locate} applies this; a caller of {@link #inFolder} passes it to
   * {@link #withEnvironment}.
   *
   * @param environment the process environment ({@code System.getenv()})
   * @param properties the system properties; {@code os.name} and {@code java.home} are read
   * @return the overrides, unmodifiable; empty when nothing changes, and always off Linux
   */
  public static Map<String, String> launchEnvironment(Map<String, String> environment, Properties properties) {
    String libraryPath = environment.get(LIBRARY_PATH);
    String javaHome = properties.getProperty("java.home");
    if (!properties.getProperty("os.name", "").startsWith("Linux") || libraryPath == null || javaHome == null) {
      return Collections.emptyMap();
    }
    Path runtime = Paths.get(javaHome);
    Path name = runtime.getFileName();
    Path bundle = runtime.getParent();
    if (name == null || !name.toString().equals("runtime") || bundle == null || bundle.getFileName() == null) {
      return Collections.emptyMap();
    }
    String filtered = filteredLibraryPath(libraryPath, bundle);
    return filtered.equals(libraryPath) ? Collections.<String, String>emptyMap()
        : Collections.singletonMap(LIBRARY_PATH, filtered);
  }

  /**
   * The command for the renderer in {@code folder}, by the folder rules alone: no property, variable or environment is
   * read (the installer's smoke test of a folder not yet in place). Not {@link #installed()} when the folder or its
   * Python is not there.
   */
  public static RendererCommand inFolder(Path folder, Origin origin) {
    return inFolder(folder, origin, File.separatorChar == '\\');
  }

  /**
   * As {@link #inFolder(Path, Origin)}, on Windows or not: a folder with no Python names the Python of the zip for
   * its platform ({@code python\python.exe} on Windows, {@code python/bin/python3} elsewhere), then a venv's.
   */
  static RendererCommand inFolder(Path folder, Origin origin, boolean windows) {
    String source = origin == Origin.PROPERTY ? "system property " + PROPERTY
        : origin == Origin.VARIABLE ? "environment variable " + ENVIRONMENT_VARIABLE
            : origin == Origin.INSTALL_FOLDER ? "the install folder" : "the given folder";
    if (!Files.isDirectory(folder)) {
      return missing(origin, folder, Reason.of("notInstalled",
          "No renderer found: " + folder + " does not exist (" + source + ")", folder.toString(), source));
    }
    Path embedded = folder.resolve("python").resolve("python.exe");
    Path linux = folder.resolve("python").resolve("bin").resolve("python3");
    Path venv = folder.resolve("bin").resolve("python");
    List<String> argv = new ArrayList<String>();
    if (Files.isRegularFile(embedded)) {
      argv.add(embedded.toString());
    } else if (Files.isRegularFile(linux)) {
      argv.add(linux.toString());
      argv.add("-I"); // isolated: PYTHON* variables and the user's site-packages are ignored
    } else if (Files.isRegularFile(venv)) {
      argv.add(venv.toString());
    } else {
      Path expected = windows ? embedded : linux;
      return missing(origin, folder, Reason.of("noPython",
          "No renderer found: neither " + expected + " nor " + venv + " exists (" + source + ")",
          expected.toString(), venv.toString(), source));
    }
    argv.addAll(MODULE_ARGUMENTS);
    return new RendererCommand(origin, folder, argv, Collections.<String, String>emptyMap(), null);
  }

  /** A command run as given (tests, other renderers); always {@link #installed()}, origin {@link Origin#GIVEN}. */
  public static RendererCommand of(List<String> argv) {
    return of(Origin.GIVEN, null, argv);
  }

  /** An {@link #installed()} command with the given origin and folder (tests). */
  public static RendererCommand of(Origin origin, Path folder, List<String> argv) {
    if (argv.isEmpty()) {
      throw new IllegalArgumentException("A command needs a program to run");
    }
    return new RendererCommand(origin, folder, argv, Collections.<String, String>emptyMap(), null);
  }

  /** A command that is not {@link #installed()}, for the given reason. */
  public static RendererCommand missing(Origin origin, Path folder, Reason why) {
    return new RendererCommand(origin, folder, Collections.<String>emptyList(),
        Collections.<String, String>emptyMap(), why);
  }

  /**
   * {@code value}, an {@code LD_LIBRARY_PATH}, without the entries that are {@code sh3dFolder} or inside it, so SH3D's
   * own libraries are not loaded into the renderer; other entries, empty ones included, stay as they are. SH3D 7.5's
   * Linux launcher sets no such variable (docs/phase3-log.md, "P3-5: renderer install", "Spike", S4); a
   * distribution's packaging may.
   */
  public static String filteredLibraryPath(String value, Path sh3dFolder) {
    Path sh3d = sh3dFolder.normalize();
    List<String> kept = new ArrayList<String>();
    for (String entry : value.split(":", -1)) {
      boolean inside;
      try {
        inside = !entry.isEmpty() && Paths.get(entry).normalize().startsWith(sh3d);
      } catch (InvalidPathException e) {
        inside = false;
      }
      if (!inside) {
        kept.add(entry);
      }
    }
    return String.join(":", kept);
  }

  /** Where this command came from. */
  public Origin origin() {
    return origin;
  }

  /** Whether the plugin may replace this renderer: only the one in its own install folder. */
  public boolean replaceable() {
    return origin == Origin.INSTALL_FOLDER;
  }

  /**
   * The renderer folder looked at, found or not; null for a program file, for {@link Origin#GIVEN} and for a path
   * Java cannot read.
   */
  public Path folder() {
    return folder;
  }

  /** {@link #argv()} with {@code prewarm} added (protocol section 1); empty when not {@link #installed()}. */
  public List<String> prewarmArgv() {
    if (!installed()) {
      return Collections.emptyList();
    }
    List<String> prewarm = new ArrayList<String>(argv);
    prewarm.add("prewarm");
    return Collections.unmodifiableList(prewarm);
  }

  /** Whether there is a program to start. */
  public boolean installed() {
    return problem == null;
  }

  /** Why there is no renderer to start, in English, naming the path looked at; null when {@link #installed()}. */
  public String problem() {
    return problem != null ? problem.english() : null;
  }

  /** {@link #problem()} as a keyed sentence the dialog translates; null when {@link #installed()}. */
  public Reason problemWhy() {
    return problem;
  }

  /** The program and its arguments; empty when not {@link #installed()}. Unmodifiable. */
  public List<String> argv() {
    return argv;
  }

  /** Variables added to the renderer's environment (it inherits SH3D's otherwise); empty by default. Unmodifiable. */
  public Map<String, String> environment() {
    return environment;
  }

  /** A copy of this command whose {@link #environment()} also holds {@code variables} (they win on a clash). */
  public RendererCommand withEnvironment(Map<String, String> variables) {
    Map<String, String> merged = new LinkedHashMap<String, String>(environment);
    merged.putAll(variables);
    return new RendererCommand(origin, folder, argv, merged, problem);
  }

  @Override
  public String toString() {
    return installed() ? String.join(" ", argv) : problem.english();
  }
}
