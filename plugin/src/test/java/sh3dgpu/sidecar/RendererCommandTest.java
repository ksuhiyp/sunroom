// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.File;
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

    // This platform's python: python\python.exe on Windows, python/bin/python3 elsewhere.
    Path python = File.separatorChar == '\\' ? empty.resolve("python").resolve("python.exe")
        : empty.resolve("python").resolve("bin").resolve("python3");
    assertFalse(command.installed());
    assertTrue(command.problem().contains(python.toString()), command.problem());
    assertTrue(command.problem().contains(RendererCommand.ENVIRONMENT_VARIABLE), command.problem());
    Reason why = command.problemWhy();
    assertEquals("noPython", why.key());
    assertEquals(command.problem(), why.english());
    assertTrue(ReasonTest.text(why).contains(python.toString()), ReasonTest.text(why));
    assertTrue(ReasonTest.text(why).contains(RendererCommand.ENVIRONMENT_VARIABLE), ReasonTest.text(why));
  }

  @Test
  void aFolderWithoutPythonNamesThePythonOfItsPlatform() throws IOException {
    // The zip's layout: python\python.exe on Windows, python/bin/python3 on Linux; then a venv's bin/python.
    Path empty = Files.createDirectory(temp.resolve("empty"));

    Reason windows = RendererCommand.inFolder(empty, RendererCommand.Origin.INSTALL_FOLDER, true).problemWhy();
    Reason linux = RendererCommand.inFolder(empty, RendererCommand.Origin.INSTALL_FOLDER, false).problemWhy();

    assertEquals(empty.resolve("python").resolve("python.exe").toString(), windows.arguments()[0]);
    assertEquals(empty.resolve("python").resolve("bin").resolve("python3").toString(), linux.arguments()[0]);
    assertEquals(empty.resolve("bin").resolve("python").toString(), linux.arguments()[1]);
    assertFalse(linux.english().contains("python.exe"), linux.english());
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

  /** A renderer folder in the Linux zip's layout: {@code python/bin/python3} inside. */
  private Path linuxFolder(String name) throws IOException {
    Path folder = temp.resolve(name);
    Files.createDirectories(folder.resolve("python").resolve("bin"));
    Files.createFile(folder.resolve("python").resolve("bin").resolve("python3"));
    return folder;
  }

  private static List<String> linuxArgv(Path folder) {
    return Arrays.asList(folder.resolve("python").resolve("bin").resolve("python3").toString(), "-I", "-X", "utf8",
        "-m", "sunroom_render");
  }

  @Test
  void theLinuxZipsPythonRunsIsolated() throws IOException {
    Path folder = linuxFolder("linux");

    RendererCommand command = RendererCommand.locate(Collections.<String, String>emptyMap(),
        properties(folder.toString()));

    assertTrue(command.installed());
    assertEquals(linuxArgv(folder), command.argv());
  }

  @Test
  void theInstallFolderFollowsTheInstallRootPropertyAndTheOriginSaysWhereItCameFrom() throws IOException {
    Path installed = linuxFolder("root/renderer");
    Path other = installedFolder("other");
    Properties properties = properties(null);
    properties.setProperty(SunroomFolders.INSTALL_PROPERTY, temp.resolve("root").toString());

    RendererCommand command = RendererCommand.locate(Collections.<String, String>emptyMap(), properties);
    assertEquals(linuxArgv(installed), command.argv());
    assertEquals(RendererCommand.Origin.INSTALL_FOLDER, command.origin());
    assertTrue(command.replaceable());
    assertEquals(installed, command.folder());

    Map<String, String> environment = Collections.singletonMap(RendererCommand.ENVIRONMENT_VARIABLE, other.toString());
    RendererCommand byVariable = RendererCommand.locate(environment, properties);
    assertEquals(RendererCommand.Origin.VARIABLE, byVariable.origin());
    assertFalse(byVariable.replaceable());
    assertEquals(other, byVariable.folder());

    properties.setProperty(RendererCommand.PROPERTY, other.toString());
    RendererCommand byProperty = RendererCommand.locate(environment, properties);
    assertEquals(RendererCommand.Origin.PROPERTY, byProperty.origin());
    assertFalse(byProperty.replaceable());
    assertEquals(other, byProperty.folder());
  }

  @Test
  void aMissingInstallFolderKeepsItsOriginAndFolder() {
    Properties properties = properties(null);
    properties.setProperty(SunroomFolders.INSTALL_PROPERTY, temp.resolve("nothing").toString());

    RendererCommand command = RendererCommand.locate(Collections.<String, String>emptyMap(), properties);

    assertFalse(command.installed());
    assertTrue(command.replaceable());
    assertEquals(temp.resolve("nothing").resolve("renderer"), command.folder());
  }

  @Test
  void aProgramFileAndAGivenCommandHaveNoFolder() throws IOException {
    Path program = Files.createFile(temp.resolve("program"));

    RendererCommand file = RendererCommand.locate(Collections.<String, String>emptyMap(),
        properties(program.toString()));
    RendererCommand given = RendererCommand.of(Arrays.asList("renderer"));

    assertNull(file.folder());
    assertEquals(RendererCommand.Origin.PROPERTY, file.origin());
    assertNull(given.folder());
    assertEquals(RendererCommand.Origin.GIVEN, given.origin());
    assertFalse(given.replaceable());
  }

  @Test
  void inFolderAppliesTheFolderRulesAlone() throws IOException {
    Path folder = linuxFolder("renderer.new");

    RendererCommand command = RendererCommand.inFolder(folder, RendererCommand.Origin.INSTALL_FOLDER);

    assertEquals(linuxArgv(folder), command.argv());
    assertEquals(folder, command.folder());
    assertTrue(command.replaceable());
    assertTrue(command.environment().isEmpty());
    RendererCommand missing = RendererCommand.inFolder(temp.resolve("none"), RendererCommand.Origin.INSTALL_FOLDER);
    assertEquals("notInstalled", missing.problemWhy().key());
  }

  @Test
  void prewarmArgvIsTheCommandWithPrewarmAndEmptyWhenNotInstalled() throws IOException {
    Path folder = linuxFolder("warm");
    List<String> expected = new java.util.ArrayList<String>(linuxArgv(folder));
    expected.add("prewarm");

    assertEquals(expected,
        RendererCommand.inFolder(folder, RendererCommand.Origin.INSTALL_FOLDER).prewarmArgv());
    assertTrue(RendererCommand.inFolder(temp.resolve("none"), RendererCommand.Origin.INSTALL_FOLDER).prewarmArgv()
        .isEmpty());
  }

  @Test
  void theFactoriesForTestsKeepWhatTheyAreGiven() {
    Path folder = temp.resolve("f");
    Reason why = Reason.of("noPython", "none", "a", "b", "c");

    RendererCommand command = RendererCommand.of(RendererCommand.Origin.INSTALL_FOLDER, folder,
        Arrays.asList("renderer"));
    RendererCommand missing = RendererCommand.missing(RendererCommand.Origin.VARIABLE, folder, why);

    assertEquals(folder, command.withEnvironment(Collections.singletonMap("A", "1")).folder());
    assertEquals(RendererCommand.Origin.INSTALL_FOLDER,
        command.withEnvironment(Collections.singletonMap("A", "1")).origin());
    assertFalse(missing.installed());
    assertEquals(why, missing.problemWhy());
    assertEquals(folder, missing.folder());
    assertEquals(RendererCommand.Origin.VARIABLE, missing.origin());
  }

  @Test
  void theLibraryPathLosesTheEntriesInsideSh3dsFolder() {
    Path sh3d = java.nio.file.Paths.get("/opt/SweetHome3D-7.6.1");

    assertEquals("/usr/lib/wsl/lib", RendererCommand.filteredLibraryPath(
        "/opt/SweetHome3D-7.6.1/lib:/usr/lib/wsl/lib:/opt/SweetHome3D-7.6.1", sh3d));
    assertEquals("/opt/SweetHome3D-7.6.10/lib::/x",
        RendererCommand.filteredLibraryPath("/opt/SweetHome3D-7.6.10/lib::/x", sh3d));
    assertEquals("", RendererCommand.filteredLibraryPath("/opt/SweetHome3D-7.6.1/lib", sh3d));
  }

  @Test
  void theRendererGetsAFilteredLibraryPathOnlyWhenItDiffers() throws IOException {
    Path folder = linuxFolder("linux");
    Properties properties = properties(folder.toString());
    properties.setProperty("os.name", "Linux");
    properties.setProperty("java.home", "/opt/SweetHome3D-7.6.1/runtime");

    RendererCommand filtered = RendererCommand.locate(Collections.singletonMap("LD_LIBRARY_PATH",
        "/opt/SweetHome3D-7.6.1/lib:/usr/lib/wsl/lib"), properties);
    RendererCommand same = RendererCommand.locate(Collections.singletonMap("LD_LIBRARY_PATH", "/usr/lib/wsl/lib"),
        properties);

    assertEquals(Collections.singletonMap("LD_LIBRARY_PATH", "/usr/lib/wsl/lib"), filtered.environment());
    assertTrue(same.environment().isEmpty());
    assertTrue(RendererCommand.locate(Collections.<String, String>emptyMap(), properties).environment().isEmpty());
  }

  private static Properties launchProperties(String osName, String javaHome) {
    Properties properties = new Properties();
    properties.setProperty("os.name", osName);
    properties.setProperty("java.home", javaHome);
    return properties;
  }

  @Test
  void theLaunchEnvironmentFiltersUnderSh3dsBundledRuntime() {
    Map<String, String> environment = Collections.singletonMap("LD_LIBRARY_PATH", "/opt/sh3d/lib:/usr/lib");

    Map<String, String> overrides = RendererCommand.launchEnvironment(environment,
        launchProperties("Linux", "/opt/sh3d/runtime"));

    assertEquals(Collections.singletonMap("LD_LIBRARY_PATH", "/usr/lib"), overrides);
    assertThrows(UnsupportedOperationException.class, () -> overrides.put("A", "1"));
    assertTrue(RendererCommand.launchEnvironment(environment, launchProperties("Windows 11", "/opt/sh3d/runtime"))
        .isEmpty());
  }

  @Test
  void theLibraryPathIsLeftAloneWhenSh3dsFolderIsUnknown() throws IOException {
    Map<String, String> environment = Collections.singletonMap("LD_LIBRARY_PATH", "/opt/foo/lib:/usr/lib");
    Path folder = linuxFolder("linux");
    for (String javaHome : new String[] {"/opt/jdk-17", "/runtime"}) {
      Properties properties = properties(folder.toString());
      properties.setProperty("os.name", "Linux");
      properties.setProperty("java.home", javaHome);

      assertTrue(RendererCommand.locate(environment, properties).environment().isEmpty(), javaHome);
      assertTrue(RendererCommand.launchEnvironment(environment, properties).isEmpty(), javaHome);
    }
  }
}
