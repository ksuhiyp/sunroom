// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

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
 * folder or a program: a folder runs its {@code python\python.exe} (the installer's layout) or, for a virtual
 * environment, its {@code bin/python}, with {@code -X utf8 -m sunroom_render} (protocol section 8.3: python itself,
 * so killing the process ends the renderer); a file is run as it is, without arguments.
 */
public final class RendererCommand {
  /** The system property naming a renderer folder or program. */
  public static final String PROPERTY = "sunroom.renderer";
  /** The environment variable naming a renderer folder or program, used when the property is not set. */
  public static final String ENVIRONMENT_VARIABLE = "SUNROOM_RENDERER";
  private static final List<String> MODULE_ARGUMENTS = Arrays.asList("-X", "utf8", "-m", "sunroom_render");

  private final List<String> argv;
  private final Map<String, String> environment;
  private final Reason problem;

  private RendererCommand(List<String> argv, Map<String, String> environment, Reason problem) {
    this.argv = Collections.unmodifiableList(new ArrayList<String>(argv));
    this.environment = Collections.unmodifiableMap(new LinkedHashMap<String, String>(environment));
    this.problem = problem;
  }

  /**
   * Finds the renderer. Nothing is started; a renderer that is not there gives a command that is not
   * {@link #installed()}, whose {@link #problem()} names the path looked at and where it came from.
   *
   * @param environment the process environment ({@code System.getenv()})
   * @param properties the system properties ({@code System.getProperties()}); {@code user.home} is read for the
   *     install folder outside Windows
   */
  public static RendererCommand locate(Map<String, String> environment, Properties properties) {
    String property = properties.getProperty(PROPERTY);
    String variable = environment.get(ENVIRONMENT_VARIABLE);
    String source;
    Path path;
    try {
      if (property != null && !property.isEmpty()) {
        source = "system property " + PROPERTY;
        path = Paths.get(property).toAbsolutePath();
      } else if (variable != null && !variable.isEmpty()) {
        source = "environment variable " + ENVIRONMENT_VARIABLE;
        path = Paths.get(variable).toAbsolutePath();
      } else {
        source = "the install folder";
        path = SunroomFolders.rendererRoot(environment, properties.getProperty("user.home"));
      }
    } catch (InvalidPathException e) {
      return notInstalled(Reason.of("pathNotUsable", "the renderer path is not usable: " + e.getMessage(),
          e.getMessage()));
    }
    if (Files.isRegularFile(path)) {
      return new RendererCommand(Collections.singletonList(path.toString()), Collections.<String, String>emptyMap(),
          null);
    }
    if (!Files.isDirectory(path)) {
      return notInstalled(Reason.of("notInstalled",
          "No renderer found: " + path + " does not exist (" + source + ")", path.toString(), source));
    }
    Path embedded = path.resolve("python").resolve("python.exe");
    Path venv = path.resolve("bin").resolve("python");
    Path python = Files.isRegularFile(embedded) ? embedded : Files.isRegularFile(venv) ? venv : null;
    if (python == null) {
      return notInstalled(Reason.of("noPython",
          "No renderer found: neither " + embedded + " nor " + venv + " exists (" + source + ")",
          embedded.toString(), venv.toString(), source));
    }
    List<String> argv = new ArrayList<String>();
    argv.add(python.toString());
    argv.addAll(MODULE_ARGUMENTS);
    return new RendererCommand(argv, Collections.<String, String>emptyMap(), null);
  }

  /** A command run as given (tests, other renderers); always {@link #installed()}. */
  public static RendererCommand of(List<String> argv) {
    if (argv.isEmpty()) {
      throw new IllegalArgumentException("A command needs a program to run");
    }
    return new RendererCommand(argv, Collections.<String, String>emptyMap(), null);
  }

  private static RendererCommand notInstalled(Reason problem) {
    return new RendererCommand(Collections.<String>emptyList(), Collections.<String, String>emptyMap(), problem);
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
    return new RendererCommand(argv, merged, problem);
  }

  @Override
  public String toString() {
    return installed() ? String.join(" ", argv) : problem.english();
  }
}
