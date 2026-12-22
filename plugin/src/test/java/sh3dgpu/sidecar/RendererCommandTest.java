// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Properties;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

/**
 * Which renderer the client starts (plan: {@code <Sunroom>\renderer\python\python.exe -X utf8 -m sunroom_render},
 * overridden by the system property {@code sunroom.renderer}, else the environment variable
 * {@code SUNROOM_RENDERER}: a renderer folder, or a program run as is).
 */
class RendererCommandTest {
  private static final List<String> MODULE = Arrays.asList("-X", "utf8", "-m", "sunroom_render");

  @TempDir
  Path temp;

  /** A renderer folder in the installer's layout: {@code python/python.exe} inside. */
  private Path installedFolder(String name) throws IOException {
    Path folder = temp.resolve(name);
    Files.createDirectories(folder.resolve("python"));
    Files.createFile(folder.resolve("python").resolve("python.exe"));
    return folder;
  }

  private static Properties properties(String renderer) {
    Properties properties = new Properties();
    properties.setProperty("user.home", "/home/nobody-here");
    if (renderer != null) {
      properties.setProperty(RendererCommand.PROPERTY, renderer);
    }
    return properties;
  }

  private static List<String> folderArgv(Path python) {
    List<String> argv = new java.util.ArrayList<String>();
    argv.add(python.toString());
    argv.addAll(MODULE);
    return argv;
  }

  @Test
  void thePropertyBeatsTheEnvironmentWhichBeatsTheInstallFolder() throws IOException {
    Path byProperty = installedFolder("by property");
    Path byEnvironment = installedFolder("by environment");
    Path localAppData = temp.resolve("Local");
    Path installed = installedFolder("Local/Sunroom/renderer");
    Map<String, String> environment = new HashMap<String, String>();
    environment.put("LOCALAPPDATA", localAppData.toString());
    environment.put(RendererCommand.ENVIRONMENT_VARIABLE, byEnvironment.toString());

    assertEquals(folderArgv(byProperty.resolve("python").resolve("python.exe")),
        RendererCommand.locate(environment, properties(byProperty.toString())).argv());
    assertEquals(folderArgv(byEnvironment.resolve("python").resolve("python.exe")),
        RendererCommand.locate(environment, properties(null)).argv());
    environment.remove(RendererCommand.ENVIRONMENT_VARIABLE);
    RendererCommand command = RendererCommand.locate(environment, properties(null));
    assertEquals(folderArgv(installed.resolve("python").resolve("python.exe")), command.argv());
    assertTrue(command.installed());
    assertNull(command.problem());
  }

  @Test
  void anEmptyPropertyOrVariableCountsAsAbsent() throws IOException {
    Path byEnvironment = installedFolder("by environment");
    Map<String, String> environment = new HashMap<String, String>();
    environment.put(RendererCommand.ENVIRONMENT_VARIABLE, byEnvironment.toString());

    assertEquals(folderArgv(byEnvironment.resolve("python").resolve("python.exe")),
        RendererCommand.locate(environment, properties("")).argv());
    environment.put(RendererCommand.ENVIRONMENT_VARIABLE, "");
    environment.put("LOCALAPPDATA", temp.toString());
    assertTrue(RendererCommand.locate(environment, properties(null)).problem()
        .contains(temp.resolve("Sunroom").resolve("renderer").toString()));
  }

  @Test
  void withoutLocalAppDataTheInstallFolderIsInTheUsersDataFolder() {
    RendererCommand command = RendererCommand.locate(Collections.<String, String>emptyMap(), properties(null));

    assertFalse(command.installed());
    assertTrue(command.problem().contains(
        SunroomFolders.rendererRoot(Collections.<String, String>emptyMap(), "/home/nobody-here").toString()),
        command.problem());
  }

  @Test
  void aVirtualEnvironmentFolderRunsItsBinPython() throws IOException {
    Path venv = temp.resolve("venv");
    Files.createDirectories(venv.resolve("bin"));
    Files.createFile(venv.resolve("bin").resolve("python"));

    RendererCommand command = RendererCommand.locate(Collections.<String, String>emptyMap(),
        properties(venv.toString()));

    assertTrue(command.installed());
    assertEquals(folderArgv(venv.resolve("bin").resolve("python")), command.argv());
  }

  @Test
  void aFileIsRunAsItIs() throws IOException {
    Path program = Files.createFile(temp.resolve("sunroom-render.cmd"));

    RendererCommand command = RendererCommand.locate(Collections.<String, String>emptyMap(),
        properties(program.toString()));

    assertTrue(command.installed());
    assertEquals(Collections.singletonList(program.toString()), command.argv());
  }

  @Test
  void aMissingFolderIsNotInstalledAndTheProblemNamesIt() {
    Path missing = temp.resolve("no renderer here");

    RendererCommand command = RendererCommand.locate(Collections.<String, String>emptyMap(),
        properties(missing.toString()));

    assertFalse(command.installed());
    assertTrue(command.problem().contains(missing.toString()), command.problem());
    assertTrue(command.problem().contains(RendererCommand.PROPERTY), "says where the path came from");
    assertTrue(command.argv().isEmpty());
    Reason why = command.problemWhy();
    assertEquals("notInstalled", why.key());
    assertEquals(command.problem(), why.english(), "logs and assertions keep the English");
    assertEquals(missing.toAbsolutePath().toString(), why.arguments()[0]);
    assertTrue(ReasonTest.text(why).contains(missing.toString()), ReasonTest.text(why));
    assertTrue(ReasonTest.text(why).contains(RendererCommand.PROPERTY), ReasonTest.text(why));
  }

  @Test
  void aFolderWithoutPythonIsNotInstalledAndTheProblemNamesWhereItLooked() throws IOException {
    Path empty = Files.createDirectory(temp.resolve("empty"));
    Map<String, String> environment = Collections.singletonMap(RendererCommand.ENVIRONMENT_VARIABLE, empty.toString());

    RendererCommand command = RendererCommand.locate(environment, properties(null));

    assertFalse(command.installed());
    assertTrue(command.problem().contains(empty.resolve("python").resolve("python.exe").toString()),
        command.problem());
    assertTrue(command.problem().contains(RendererCommand.ENVIRONMENT_VARIABLE), command.problem());
    Reason why = command.problemWhy();
    assertEquals("noPython", why.key());
    assertEquals(command.problem(), why.english());
    assertTrue(ReasonTest.text(why).contains(empty.resolve("python").resolve("python.exe").toString()),
        ReasonTest.text(why));
    assertTrue(ReasonTest.text(why).contains(RendererCommand.ENVIRONMENT_VARIABLE), ReasonTest.text(why));
  }

  @Test
  void aPathJavaCannotReadIsNotInstalledAndTheReasonKeepsJavasMessageAsADetail() {
    RendererCommand command = RendererCommand.locate(Collections.<String, String>emptyMap(),
        properties("bad\u0000path"));

    assertFalse(command.installed());
    Reason why = command.problemWhy();
    assertEquals("pathNotUsable", why.key());
    assertTrue(command.problem().startsWith("the renderer path is not usable: "), command.problem());
    assertEquals(command.problem(), why.english());
    assertTrue(ReasonTest.text(why).endsWith(String.valueOf(why.arguments()[0])), ReasonTest.text(why));
    assertTrue(command.problem().endsWith(String.valueOf(why.arguments()[0])), "the detail is Java's own message");
  }

  @Test
  void ofRunsTheGivenCommandWithNoExtraEnvironment() {
    RendererCommand command = RendererCommand.of(Arrays.asList("java", "-version"));

    assertTrue(command.installed());
    assertNull(command.problem());
    assertNull(command.problemWhy());
    assertEquals(Arrays.asList("java", "-version"), command.argv());
    assertTrue(command.environment().isEmpty());
    assertThrows(UnsupportedOperationException.class, () -> command.argv().add("x"));
    assertThrows(IllegalArgumentException.class, () -> RendererCommand.of(Collections.<String>emptyList()));
  }

  @Test
  void withEnvironmentAddsVariablesToACopy() {
    RendererCommand command = RendererCommand.of(Arrays.asList("renderer"));

    RendererCommand withA = command.withEnvironment(Collections.singletonMap("A", "1"));
    RendererCommand withAB = withA.withEnvironment(Collections.singletonMap("B", "2"));

    assertTrue(command.environment().isEmpty(), "the original is unchanged");
    assertEquals(Collections.singletonMap("A", "1"), withA.environment());
    Map<String, String> both = new HashMap<String, String>();
    both.put("A", "1");
    both.put("B", "2");
    assertEquals(both, withAB.environment());
    assertEquals(command.argv(), withAB.argv());
    assertThrows(UnsupportedOperationException.class, () -> withAB.environment().put("C", "3"));
  }
}
