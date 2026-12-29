// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.support;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTimeoutPreemptively;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assumptions.assumeFalse;
import static org.junit.jupiter.api.Assumptions.assumeTrue;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.io.InterruptedIOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.attribute.FileTime;
import java.nio.file.attribute.PosixFilePermission;
import java.time.Duration;
import java.time.Instant;
import java.time.LocalDateTime;
import java.time.ZoneId;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.stream.Collectors;
import java.util.stream.Stream;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import sh3dgpu.sidecar.JobFolders;
import sh3dgpu.sidecar.PluginLog;
import sh3dgpu.sidecar.RendererClient;

/**
 * The support zip a user attaches to a bug report (spec section 9, R7): versions, {@code nvidia-smi}, the log tails and
 * the last job's log, the scene and the images only when ticked, and the user's home folder never in it. Every test
 * runs on a temp fixture of a Sunroom folder, never the user's own, and a fake {@code nvidia-smi}.
 */
class SupportFileTest {
  private static final LocalDateTime NOW = LocalDateTime.of(2026, 12, 21, 10, 0, 0);
  private static final long BASE_MS = 1_800_000_000_000L;
  private static final long HOUR_MS = 3_600_000L;
  private static final String RENDERER_LOG = "logs/" + RendererClient.LOG_NAME;
  private static final String PLUGIN_LOG = "logs/" + PluginLog.FILE_NAME;
  private static final String SMI_OUTPUT = "NVIDIA-SMI 560.94  Driver Version: 560.94  CUDA Version: 12.6\n";
  private static final byte[] PNG = {(byte) 0x89, 'P', 'N', 'G', 0x0D, 0x0A, 0x1A, 0x0A, (byte) 0xC3, (byte) 0x28};
  private static final byte[] GLB = {'g', 'l', 'T', 'F', 2, 0, 0, 0, (byte) 0xFF, (byte) 0xFE};

  @TempDir
  Path root;

  // ---- what the zip holds ----

  @Test
  void alwaysHoldsAboutNvidiaSmiTheLogsAndTheLastJobsLog() throws IOException {
    write(logs(), "renderer-stderr.log", "stderr line\n");
    write(logs(), "plugin.log", "plugin line\n");
    Path job = job("kitchen", 0);
    Files.write(job.resolve("renderer.log"), "job log\n".getBytes(StandardCharsets.UTF_8));
    SupportFile.Inputs inputs = inputs(null, fakeSmi(SMI_OUTPUT));

    Path zip = root.resolve("out.zip");
    SupportFile.write(zip, inputs);

    Map<String, byte[]> entries = readZip(zip);
    assertEquals(Arrays.asList("about.txt", "nvidia-smi.txt", RENDERER_LOG, PLUGIN_LOG, "last-job/renderer.log"),
        names(entries));
    assertEquals(names(entries), SupportFile.entries(inputs), "the window lists what the zip holds");
    assertEquals("SH3D: 7.6.1\nplugin: 0.5.0\nlastJob: " + job.getFileName() + "\n", text(entries, "about.txt"),
        "the versions, the last job and nothing missing");
    assertEquals(SMI_OUTPUT, text(entries, "nvidia-smi.txt"));
    assertEquals("stderr line\n", text(entries, RENDERER_LOG));
    assertEquals("plugin line\n", text(entries, PLUGIN_LOG));
    assertEquals("job log\n", text(entries, "last-job/renderer.log"));
  }

  @Test
  void theSceneAndTheImagesOnlyWhenTicked() throws IOException {
    Path job = job("kitchen", 0);
    Files.write(job.resolve("scene.sh3d_render.json"),
        "{\"gltf\":{\"uri\":\"scene.glb\",\"sha256\":\"00\"}}".getBytes(StandardCharsets.UTF_8));
    Files.write(job.resolve("scene.glb"), GLB);
    Files.write(job.resolve("final.png"), PNG);
    Files.write(job.resolve("preview.png"), new byte[] {1, 2, 3});
    List<String> sceneEntries = Arrays.asList("last-job/scene.sh3d_render.json", "last-job/scene.glb");
    List<String> imageEntries = Arrays.asList("last-job/final.png", "last-job/preview.png");

    Map<String, byte[]> neither = zipOf(inputs(null, fakeSmi(SMI_OUTPUT)));
    Map<String, byte[]> scene = zipOf(inputs(null, fakeSmi(SMI_OUTPUT)).withScene(true));
    Map<String, byte[]> images = zipOf(inputs(null, fakeSmi(SMI_OUTPUT)).withImages(true));
    Map<String, byte[]> both = zipOf(inputs(null, fakeSmi(SMI_OUTPUT)).withScene(true).withImages(true));

    for (String entry : concat(sceneEntries, imageEntries)) {
      assertFalse(neither.containsKey(entry), "neither box: no " + entry);
    }
    assertTrue(names(neither).stream().noneMatch(n -> n.endsWith(".glb") || n.endsWith(".json")
        || n.endsWith(".png")), "neither box: no .glb, .json or .png entry: " + names(neither));
    assertTrue(names(scene).containsAll(sceneEntries), names(scene).toString());
    assertTrue(names(scene).stream().noneMatch(n -> n.endsWith(".png")), "the scene box adds no image");
    assertTrue(names(images).containsAll(imageEntries), names(images).toString());
    assertTrue(names(images).stream().noneMatch(n -> n.endsWith(".glb") || n.endsWith(".json")),
        "the images box adds no scene");
    assertTrue(names(both).containsAll(concat(sceneEntries, imageEntries)), names(both).toString());
    assertArrayEquals(GLB, both.get("last-job/scene.glb"), "the .glb as it is, not redacted or re-encoded");
    assertArrayEquals(PNG, both.get("last-job/final.png"), "the image as it is");
    assertArrayEquals(new byte[] {1, 2, 3}, both.get("last-job/preview.png"));
    assertEquals("{\"gltf\":{\"uri\":\"scene.glb\",\"sha256\":\"00\"}}", text(both, "last-job/scene.sh3d_render.json"));
    assertEquals(names(both), SupportFile.entries(inputs(null, fakeSmi(SMI_OUTPUT)).withScene(true).withImages(true)));
  }

  @Test
  void theSceneIsOnlyTheGlbItsJsonNamesInsideTheJobFolder() throws IOException {
    Path job = job("kitchen", 0);
    Files.write(job.resolve("scene.sh3d_render.json"),
        "{\"gltf\":{\"uri\":\"../../secret.glb\"}}".getBytes(StandardCharsets.UTF_8));
    Files.write(root.resolve("secret.glb"), GLB);
    Files.write(job.resolve("other.glb"), GLB);

    Map<String, byte[]> entries = zipOf(inputs(null, fakeSmi(SMI_OUTPUT)).withScene(true));

    assertFalse(names(entries).stream().anyMatch(n -> n.endsWith(".glb")), "a uri that leaves the folder is not read");
    assertTrue(text(entries, "about.txt").contains("missing: last-job/*.glb\n"), text(entries, "about.txt"));
    assertTrue(entries.containsKey("last-job/scene.sh3d_render.json"), "the JSON itself is still there");
  }

  @Test
  void aGlbThatIsALinkOutOfTheJobFolderIsNotFollowed() throws IOException {
    Path job = job("kitchen", 0);
    Files.write(job.resolve("scene.sh3d_render.json"),
        "{\"gltf\":{\"uri\":\"scene.glb\"}}".getBytes(StandardCharsets.UTF_8));
    Path outside = Files.write(root.resolve("outside.glb"), GLB);
    try {
      Files.createSymbolicLink(job.resolve("scene.glb"), outside);
    } catch (UnsupportedOperationException | IOException noLinks) {
      assumeTrue(false, "no symbolic links here: " + noLinks);
    }

    Map<String, byte[]> entries = zipOf(inputs(null, fakeSmi(SMI_OUTPUT)).withScene(true));

    assertFalse(entries.containsKey("last-job/scene.glb"), names(entries).toString());
    assertTrue(text(entries, "about.txt").contains("missing: last-job/scene.glb\n"), text(entries, "about.txt"));
  }

  @Test
  void aGlbNameNoFileCanHaveIsMissingAndNeverFailsTheZip() throws IOException {
    // NUL (an InvalidPathException), control characters, a Windows drive-relative name and Windows' reserved characters
    String[] uris = {"a\\u0000b.glb", "a\\u001fb.glb", "D:secret.glb", "a*b.glb", "a?b.glb", "a|b.glb"};
    for (String uri : uris) {
      Path job = job("kitchen-" + Math.abs(uri.hashCode()), 0);
      Files.write(job.resolve("scene.sh3d_render.json"),
          ("{\"gltf\":{\"uri\":\"" + uri + "\"}}").getBytes(StandardCharsets.UTF_8));
      if (uri.startsWith("D:") && File.separatorChar == '/') {
        Files.write(job.resolve(uri), GLB); // where a colon is no problem, the file is there and still not taken
      }
      SupportFile.Inputs inputs = inputs(null, fakeSmi(SMI_OUTPUT)).withScene(true);

      List<String> listed = SupportFile.entries(inputs);
      Map<String, byte[]> entries = zipOf(inputs);

      assertEquals(listed, names(entries), uri);
      assertTrue(names(entries).stream().noneMatch(n -> n.endsWith(".glb")), uri + ": " + names(entries));
      assertTrue(entries.containsKey("last-job/scene.sh3d_render.json"), uri + ": the JSON is still there");
      assertTrue(text(entries, "about.txt").contains("missing: last-job/*.glb\n"), uri + ": " + text(entries,
          "about.txt"));
      deleteTree(job);
    }
  }

  @Test
  void theLastJobIsTheNewestMarkedFolderOfAnyHome() throws IOException {
    Path kitchen = job("kitchen", 1);
    Path office = job("office", 2);
    Files.write(kitchen.resolve("renderer.log"), "kitchen\n".getBytes(StandardCharsets.UTF_8));
    Files.write(office.resolve("renderer.log"), "office\n".getBytes(StandardCharsets.UTF_8));
    Path unmarked = Files.createDirectories(root.resolve("jobs").resolve("m2-example7"));
    Files.write(unmarked.resolve("renderer.log"), "unmarked\n".getBytes(StandardCharsets.UTF_8));
    Files.setLastModifiedTime(unmarked, FileTime.fromMillis(BASE_MS + 9 * HOUR_MS));
    Files.setLastModifiedTime(unmarked.resolve("renderer.log"), FileTime.fromMillis(BASE_MS + 9 * HOUR_MS));

    Map<String, byte[]> entries = zipOf(inputs(null, fakeSmi(SMI_OUTPUT)));

    assertTrue(text(entries, "about.txt").contains("lastJob: " + office.getFileName() + "\n"),
        text(entries, "about.txt"));
    assertEquals("office\n", text(entries, "last-job/renderer.log"));
  }

  // ---- the last job, named in the window ----

  @Test
  void theLastJobNamesItsHomeAndTheTimeItBegan() throws IOException {
    job("kitchen", 1);
    job("Maison", 2);

    SupportFile.LastJob last = SupportFile.lastJob(inputs(null, fakeSmi(SMI_OUTPUT)));

    assertEquals("Maison", last.home());
    assertEquals(NOW, last.time(), "the folder's own stamp, in the time of the machine that made it");
  }

  @Test
  void aHomeNameWithDashesAndAJobInTheSameSecondAreParsedFromTheEnd() throws IOException {
    job("Villa-Rose", 1);
    job("Villa-Rose", 2);   // the same second: the folder is Villa-Rose-20261221-100000-2
    assertTrue(Files.isDirectory(jobs().resolve("Villa-Rose-20261221-100000-2")));

    SupportFile.LastJob last = SupportFile.lastJob(inputs(null, fakeSmi(SMI_OUTPUT)));

    assertEquals("Villa-Rose", last.home());
    assertEquals(NOW, last.time());
  }

  @Test
  void aMarkedFolderWithAnotherNameIsNamedByItsFolderAndTheMarkersTime() throws IOException {
    Path odd = Files.createDirectories(jobs().resolve("renamed by hand"));
    Path marker = Files.createFile(odd.resolve(JobFolders.MARKER));
    Files.setLastModifiedTime(marker, FileTime.fromMillis(BASE_MS));

    SupportFile.LastJob last = SupportFile.lastJob(inputs(null, fakeSmi(SMI_OUTPUT)));

    assertEquals("renamed by hand", last.home());
    assertEquals(LocalDateTime.ofInstant(Instant.ofEpochMilli(BASE_MS), ZoneId.systemDefault()), last.time());
  }

  @Test
  void aStampThatIsNoDateFallsBackToTheMarkersTime() throws IOException {
    Path odd = Files.createDirectories(jobs().resolve("Maison-20261399-100000"));
    Path marker = Files.createFile(odd.resolve(JobFolders.MARKER));
    Files.setLastModifiedTime(marker, FileTime.fromMillis(BASE_MS));

    SupportFile.LastJob last = SupportFile.lastJob(inputs(null, fakeSmi(SMI_OUTPUT)));

    assertEquals("Maison-20261399-100000", last.home());
    assertEquals(LocalDateTime.ofInstant(Instant.ofEpochMilli(BASE_MS), ZoneId.systemDefault()), last.time());
  }

  @Test
  void noMarkedJobMeansNoLastJob() throws IOException {
    assertNull(SupportFile.lastJob(inputs(null, fakeSmi(SMI_OUTPUT))), "no jobs folder");
    Files.createDirectories(jobs().resolve("m2-example7"));   // unmarked: never a job
    assertNull(SupportFile.lastJob(inputs(null, fakeSmi(SMI_OUTPUT))), "only an unmarked folder");
  }

  // ---- the pinned job: the window names a job, and that job is the one the zip takes ----

  @Test
  void aPinnedJobIsTheOneTheZipTakesWhateverIsNewerNow() throws IOException {
    Path named = job("kitchen", 1);
    Files.write(named.resolve("renderer.log"), "kitchen\n".getBytes(StandardCharsets.UTF_8));
    Path newer = job("office", 2);
    Files.write(newer.resolve("renderer.log"), "office\n".getBytes(StandardCharsets.UTF_8));
    SupportFile.Inputs pinned = inputs(null, fakeSmi(SMI_OUTPUT)).withLastJob(named);

    Map<String, byte[]> entries = zipOf(pinned);

    assertTrue(text(entries, "about.txt").contains("lastJob: " + named.getFileName() + "\n"),
        text(entries, "about.txt"));
    assertEquals("kitchen\n", text(entries, "last-job/renderer.log"), "the named job's files, not the newer job's");
    assertEquals("kitchen", SupportFile.lastJob(pinned).home());
    assertEquals(names(entries), SupportFile.entries(pinned));
    assertEquals(newer, SupportFile.newestJob(pinned), "the pin does not hide a newer job: that is how a change shows");
  }

  @Test
  void aPinnedNoJobMeansNoJobEvenWhenOneHasBegunSince() throws IOException {
    job("kitchen", 1);
    SupportFile.Inputs none = inputs(null, fakeSmi(SMI_OUTPUT)).withScene(true).withImages(true).withLastJob(null);

    Map<String, byte[]> entries = zipOf(none);

    assertTrue(text(entries, "about.txt").contains("lastJob: none\n"), text(entries, "about.txt"));
    assertTrue(names(entries).stream().noneMatch(n -> n.startsWith("last-job/")), names(entries).toString());
    assertNull(SupportFile.lastJob(none));
  }

  @Test
  void withoutAPinTheNewestJobIsTakenAtEachCall() throws IOException {
    SupportFile.Inputs unpinned = inputs(null, fakeSmi(SMI_OUTPUT));
    assertNull(SupportFile.newestJob(unpinned), "no jobs folder yet");
    Path first = job("kitchen", 1);
    assertEquals(first, SupportFile.newestJob(unpinned));
    Path second = job("office", 2);

    assertEquals(second, SupportFile.newestJob(unpinned));
    assertEquals("office", SupportFile.lastJob(unpinned).home());
  }

  @Test
  void thePinKeepsTheOtherSettingsOfTheInputs() throws IOException {
    Path named = job("kitchen", 1);
    Files.write(named.resolve("final.png"), PNG);

    Map<String, byte[]> entries = zipOf(inputs(null, fakeSmi(SMI_OUTPUT)).withLastJob(named).withImages(true));

    assertArrayEquals(PNG, entries.get("last-job/final.png"));
    assertTrue(text(entries, "about.txt").startsWith("SH3D: 7.6.1\nplugin: 0.5.0\n"));
  }

  @Test
  void theAboutLinesCanBeReplacedAndKeepTheOtherSettings() throws IOException {
    Path named = job("kitchen", 1);
    Map<String, String> later = new LinkedHashMap<String, String>();
    later.put("plugin", "0.5.0");
    later.put("status", "Failed after 3 s");

    Map<String, byte[]> entries = zipOf(inputs(null, fakeSmi(SMI_OUTPUT)).withLastJob(named).withAbout(later));

    assertEquals("plugin: 0.5.0\nstatus: Failed after 3 s\nlastJob: " + named.getFileName()
        + "\nmissing: logs/renderer-stderr.log\nmissing: logs/plugin.log\nmissing: last-job/renderer.log\n",
        text(entries, "about.txt"));
  }

  /** The newest folder's marker time cannot be read (it went between listing and reading): the home alone then. */
  @Test
  void aJobWhoseMarkerTimeCannotBeReadIsNamedByItsFolderWithNoTime() throws IOException {
    Path odd = Files.createDirectories(jobs().resolve("renamed by hand"));   // no marker at all

    SupportFile.LastJob last = SupportFile.lastJob(inputs(null, fakeSmi(SMI_OUTPUT)).withLastJob(odd));

    assertEquals("renamed by hand", last.home());
    assertNull(last.time(), "no time: the line names the home alone");
  }

  // ---- the home folder ----

  @Test
  void theUsersFolderBecomesATilde() throws IOException {
    String home = "C:\\Users\\Name";
    write(logs(), "renderer-stderr.log", "loaded C:\\Users\\Name\\AppData\\Local\\Sunroom\\renderer.cmd ok\n");
    write(logs(), "plugin.log", "wrote c:/users/name/x and C:/Users/NAME/y\n");
    Path job = job("kitchen", 0);
    Files.write(job.resolve("renderer.log"), "scene C:\\Users\\Name\\jobs\\kitchen\n".getBytes(StandardCharsets.UTF_8));
    Files.write(job.resolve("scene.sh3d_render.json"),
        ("{\"source\":{\"file\":\"C:\\\\Users\\\\Name\\\\x\"},\"gltf\":{\"uri\":\"scene.glb\"}}")
            .getBytes(StandardCharsets.UTF_8));
    Files.write(job.resolve("scene.glb"), GLB);
    Map<String, String> about = new LinkedHashMap<String, String>();
    about.put("userHome", home);
    SupportFile.Inputs inputs = new SupportFile.Inputs(logs(), jobs(), home, null, about,
        fakeSmi("driver in C:\\Users\\Name\\x\n")).withScene(true);

    Map<String, byte[]> entries = zipOf(inputs);

    assertEquals("loaded ~\\AppData\\Local\\Sunroom\\renderer.cmd ok\n", text(entries, RENDERER_LOG));
    assertEquals("wrote ~/x and ~/y\n", text(entries, PLUGIN_LOG));
    assertEquals("scene ~\\jobs\\kitchen\n", text(entries, "last-job/renderer.log"));
    assertEquals("{\"source\":{\"file\":\"~\\\\x\"},\"gltf\":{\"uri\":\"scene.glb\"}}",
        text(entries, "last-job/scene.sh3d_render.json"));
    assertTrue(text(entries, "about.txt").startsWith("userHome: ~\n"), text(entries, "about.txt"));
    assertEquals("driver in ~\\x\n", text(entries, "nvidia-smi.txt"));
    for (Map.Entry<String, byte[]> entry : entries.entrySet()) {
      if (entry.getKey().endsWith(".glb")) {
        continue;
      }
      String lower = new String(entry.getValue(), StandardCharsets.UTF_8).toLowerCase(Locale.ROOT);
      for (String spelling : new String[] {"users\\name", "users/name", "users\\\\name"}) {
        assertFalse(lower.contains(spelling), entry.getKey() + " holds " + spelling + ": " + lower);
      }
    }
  }

  // ---- every spelling of the home, and the user's name (BL-202) ----

  private static final String JOHN_HOME = "C:\\Users\\J\u00f6hn Smith";

  private static String hidden(String text) {
    return SupportFile.redact(text, JOHN_HOME, null);
  }

  @Test
  void redactsTheShortNameOfTheHome() {
    assertEquals("~\\AppData\\Local\\Temp", hidden("C:\\Users\\JHNSMI~1\\AppData\\Local\\Temp"));
    assertEquals("~\\x", hidden("C:\\Users\\J\u00d6HNSM~1\\x"), "an OEM letter kept");
    assertEquals("~\\x", hidden("C:\\Users\\J_HNSM~2\\x"), "a letter that could not be converted");
    assertEquals("~/x", hidden("c:/users/jhnsmi~9/x"), "in any case");
    assertEquals("~\\x", SupportFile.redact("C:\\Users\\ALBO~1\\x", "C:\\Users\\Al Bo", null), "six letters or fewer");
    assertEquals("~\\x", SupportFile.redact("C:\\Users\\MARY-J~1\\x", "C:\\Users\\Mary-Jane Doe", null));
    assertEquals("~\\x", SupportFile.redact("C:\\Users\\JOHN~1.SMI\\x", "C:\\Users\\john.smith", null));
    assertEquals("C:\\Users\\JHNSMI~10\\x", hidden("C:\\Users\\JHNSMI~10\\x"), "another folder");
  }

  @Test
  void redactsTheWslSpellingOfTheHome() {
    assertEquals("~/x", hidden("/mnt/c/Users/J\u00f6hn Smith/x"));
    assertEquals("~/x", hidden("/MNT/C/Users/J\u00d6HN SMITH/x"));
  }

  @Test
  void redactsTheDrivelessHome() {
    assertEquals("~\\x", hidden("\\Users\\J\u00f6hn Smith\\x"));
  }

  @Test
  void redactsAPercentEncodedHome() {
    assertEquals("~%5Cx", hidden("C%3A%5CUsers%5CJ%C3%B6hn%20Smith%5Cx"));
    assertEquals("~%2fx", hidden("c%3a%2fUsers%2fJ%c3%b6hn+Smith%2fx"), "either case of hex, a space as +");
    assertEquals("file:/~/x", hidden("file:/C:/Users/J%C3%96HN%20SMITH/x"));
  }

  @Test
  void aNonAsciiUserNameIsHiddenInItsJsonEscapedSpelling() {
    assertEquals("\"~\"", hidden("\"C:\\\\Users\\\\J\\u00f6hn Smith\""));
    assertEquals("\"~\"", hidden("\"C:\\\\Users\\\\J\\u00D6HN SMITH\""));
    assertEquals("\"~\"", SupportFile.redact("\"C:\\\\Users\\\\\\u00d6mer\"", "C:\\Users\\\u00d6mer", null));
    assertEquals("by <user>.", SupportFile.redact("by J\\u00f6hn.", null, "J\u00f6hn"));
  }

  @Test
  void userNameIsHiddenAsAWholeWordOnly() {
    assertEquals("<user> started", SupportFile.redact("Alice started", null, "Alice"));
    assertEquals("Malice, Alices, Alice2", SupportFile.redact("Malice, Alices, Alice2", null, "Alice"));
    assertEquals("<user>_1 (<user>) D:\\<user>", SupportFile.redact("ALICE_1 (alice) D:\\Alice", null, "Alice"));
    assertEquals("\\n<user> %5C<user>", SupportFile.redact("\\nAlice %5CAlice", null, "Alice"),
        "after a JSON or URL escape, which ends in a letter or a digit");
    assertEquals("Also Al", SupportFile.redact("Also Al", null, "Al"));
    assertEquals("Alice", SupportFile.redact("Alice", null, "  "));
    assertEquals("~\\x by <user>", SupportFile.redact("C:\\Users\\Alice\\x by Alice", "C:\\Users\\Alice", "Alice"),
        "the home first, then the name alone");
  }

  @Test
  void theZipHidesTheUsersNameInEveryTextFile() throws IOException {
    write(logs(), "renderer-stderr.log", "run by Alice\n");
    Map<String, byte[]> entries = zipOf(new SupportFile.Inputs(logs(), jobs(), null, "Alice", about(),
        fakeSmi("user alice\n")).withScene(false));

    assertEquals("run by <user>\n", text(entries, RENDERER_LOG));
    assertEquals("user <user>\n", text(entries, "nvidia-smi.txt"));
  }

  @Test
  void longRunsOfSeparatorsNeitherOverflowTheStackNorTakeForEver() {
    assertTimeoutPreemptively(Duration.ofSeconds(10), () -> {
      for (String unit : new String[] {"/", "\\", "%5C", "/\\%5C%2F"}) {
        String run = repeated(unit, (unit.length() > 3 ? 5 * 1024 * 1024 / 2 : 300_000) / unit.length()); // the mixed line: 5 MiB
        String text = run + " x " + run;
        assertEquals(text, redactOnASmallStack(text, JOHN_HOME, "\u00d6mer"), unit);
        assertEquals(text, redactOnASmallStack(text, "/home/alice", "Alice"), unit);
      }
    });
    assertEquals("~/x", hidden("///mnt/c///Users///J\u00f6hn Smith/x"));
    assertEquals("a ~\\x", hidden("a \\\\\\Users\\\\\\J\u00f6hn Smith\\x"));
  }

  private static String repeated(String unit, int times) {
    StringBuilder text = new StringBuilder(unit.length() * times);
    for (int i = 0; i < times; i++) {
      text.append(unit);
    }
    return text.toString();
  }

  /** {@code redact} on a thread with 512 KB of stack, so that a pattern that recurses per character fails anywhere. */
  private static String redactOnASmallStack(String text, String home, String name) throws InterruptedException {
    String[] result = new String[1];
    Throwable[] failure = new Throwable[1];
    Thread thread = new Thread(null, () -> {
      try {
        result[0] = SupportFile.redact(text, home, name);
      } catch (Throwable thrown) {
        failure[0] = thrown;
      }
    }, "small-stack", 512 * 1024);
    thread.setDaemon(true); // a regex that never ends must not keep the test JVM alive
    thread.start();
    thread.join();
    if (failure[0] != null) {
      throw new AssertionError("redact failed", failure[0]);
    }
    return result[0];
  }

  @Test
  void redactionKeepsAnotherFolderWhoseNameStartsWithTheHomesName() {
    String text = "C:\\Users\\Alice\\x and C:\\Users\\Al\\y and C:\\Users\\Al.";

    assertEquals("C:\\Users\\Alice\\x and ~\\y and ~.", SupportFile.redact(text, "C:\\Users\\Al", null));
  }

  @Test
  void redactionQuotesTheHomeAndMatchesItWhateverTheSeparatorCaseOrSpacing() {
    String home = "C:\\Users\\A.B (x86)+[1]\\";

    assertEquals("~\\f ~/f \"~\\\\f\" ~ and C:\\Users\\AxB (x86)+[1]\\f",
        SupportFile.redact("C:\\Users\\A.B (x86)+[1]\\f c:/USERS/a.b (x86)+[1]/f \"C:\\\\Users\\\\A.B (x86)+[1]\\\\f\" "
            + "C:\\Users\\A.B (x86)+[1] and C:\\Users\\AxB (x86)+[1]\\f", home, null));
    assertEquals("file:/~/AppData", SupportFile.redact("file:/C:/Users/John%20Smith/AppData", "C:\\Users\\John Smith", null));
    assertEquals("~/.local/share", SupportFile.redact("/home/alice/.local/share", "/home/alice", null));
  }

  @Test
  void redactionLeavesATextAloneWhenThereIsNoHomeToFind() {
    assertEquals("C:\\Users\\Name", SupportFile.redact("C:\\Users\\Name", null, null));
    assertEquals("C:\\Users\\Name", SupportFile.redact("C:\\Users\\Name", "", null));
    assertEquals("C:\\Users\\Name", SupportFile.redact("C:\\Users\\Name", "/", null));
  }

  // ---- a machine with nothing yet, and a failure ----

  @Test
  void aFreshMachineStillGetsAZip() throws IOException {
    SupportFile.Inputs inputs = new SupportFile.Inputs(root.resolve("nothing").resolve("logs"),
        root.resolve("nothing").resolve("jobs"), "/home/x", null, about(), () -> {
          throw new IOException("not found");
        }).withScene(true).withImages(true);

    Path zip = root.resolve("fresh.zip");
    SupportFile.write(zip, inputs);

    Map<String, byte[]> entries = readZip(zip);
    assertEquals(Arrays.asList("about.txt", "nvidia-smi.txt"), names(entries));
    assertEquals("nvidia-smi could not run: not found", text(entries, "nvidia-smi.txt"));
    assertEquals("SH3D: 7.6.1\nplugin: 0.5.0\nlastJob: none\n"
        + "missing: logs/renderer-stderr.log\nmissing: logs/plugin.log\nmissing: last-job/renderer.log\n"
        + "missing: last-job/*.sh3d_render.json\nmissing: last-job/*.glb\n"
        + "missing: last-job/final.png\nmissing: last-job/preview.png\n", text(entries, "about.txt"));
    assertEquals(names(entries), SupportFile.entries(inputs));
  }

  @Test
  void aLastJobWithLessThanEverythingNamesWhatIsMissing() throws IOException {
    Path job = job("kitchen", 0);
    Files.write(job.resolve("final.png"), PNG); // no preview.png, no renderer.log, no scene

    Map<String, byte[]> entries = zipOf(inputs(null, fakeSmi(SMI_OUTPUT)).withImages(true));

    assertEquals("SH3D: 7.6.1\nplugin: 0.5.0\nlastJob: " + job.getFileName() + "\n"
        + "missing: logs/renderer-stderr.log\nmissing: logs/plugin.log\nmissing: last-job/renderer.log\n"
        + "missing: last-job/preview.png\n", text(entries, "about.txt"));
    assertTrue(entries.containsKey("last-job/final.png"));
  }

  @Test
  void aStuckOrFailedNvidiaSmiIsSaidInItsFile() throws IOException {
    Map<String, byte[]> failed = zipOf(inputs(null, () -> {
      throw new IllegalStateException("odd");
    }));
    assertEquals("nvidia-smi could not run: odd", text(failed, "nvidia-smi.txt"));
  }

  @Test
  void aCancelledWriteLeavesNoZipAndKeepsAnEarlierOne() throws IOException {
    Path folder = Files.createDirectories(root.resolve("target"));
    Path zip = folder.resolve("out.zip");
    Files.write(zip, new byte[] {7});

    assertThrows(InterruptedIOException.class, () -> SupportFile.write(zip, inputs(null, () -> {
      throw new InterruptedException("cancel");
    })));

    assertTrue(Thread.interrupted(), "the interrupt is passed on");
    assertArrayEquals(new byte[] {7}, Files.readAllBytes(zip), "the earlier zip is untouched");
    assertEquals(Collections.singletonList("out.zip"), folderNames(folder), "no temp file is left");
  }

  @Test
  void aFailureWhileWritingLeavesNoPartialZipAtTheTarget() throws IOException {
    Path job = job("kitchen", 0);
    Files.write(job.resolve("scene.sh3d_render.json"),
        "{\"gltf\":{\"uri\":\"scene.glb\"}}".getBytes(StandardCharsets.UTF_8));
    Path glb = Files.write(job.resolve("scene.glb"), GLB);
    Set<PosixFilePermission> before = Files.getPosixFilePermissions(glb);
    Files.setPosixFilePermissions(glb, new HashSet<PosixFilePermission>());
    try {
      assumeFalse(Files.isReadable(glb), "running as a user who can read anything (root)");
      Path folder = Files.createDirectories(root.resolve("target"));
      Path zip = folder.resolve("out.zip");
      SupportFile.Inputs inputs = inputs(null, fakeSmi(SMI_OUTPUT)).withScene(true);

      assertThrows(IOException.class, () -> SupportFile.write(zip, inputs));
      assertEquals(Collections.<String>emptyList(), folderNames(folder), "no zip and no temp file");

      Files.write(zip, new byte[] {7});
      assertThrows(IOException.class, () -> SupportFile.write(zip, inputs));
      assertArrayEquals(new byte[] {7}, Files.readAllBytes(zip), "an earlier zip stays");
      assertEquals(Collections.singletonList("out.zip"), folderNames(folder), "and no temp file");
    } finally {
      Files.setPosixFilePermissions(glb, before);
    }
  }

  /** An {@link Error} (out of memory) mid-write is not caught by the write, and must not leave its temp file. */
  @Test
  void anErrorWhileWritingLeavesNoTempFileEither() throws IOException {
    Files.createDirectories(root.resolve("target"));
    Path folder = root.resolve("target");
    Path zip = folder.resolve("out.zip");
    Files.write(zip, new byte[] {7});

    OutOfMemoryError error = assertThrows(OutOfMemoryError.class, () -> SupportFile.write(zip,
        inputs(null, fakeSmi(SMI_OUTPUT)), (temp, target) -> {
          assertTrue(Files.exists(temp), "the zip was whole in its temp file when the error came");
          throw new OutOfMemoryError("test");
        }));

    assertEquals("test", error.getMessage());
    assertArrayEquals(new byte[] {7}, Files.readAllBytes(zip), "an earlier zip stays");
    assertEquals(Collections.singletonList("out.zip"), folderNames(folder), "and no temp file");
  }

  // ---- the logs ----

  @Test
  void onlyTheLastFiveMebibytesOfALog() throws IOException {
    int size = 6 * 1024 * 1024;
    byte[] log = new byte[size];
    for (int i = 0; i < size; i++) {
      log[i] = (byte) ('0' + i % 61); // printable, and a period that no shift by a power of two repeats
    }
    Files.createDirectories(logs());
    Files.write(logs().resolve("renderer-stderr.log"), log);

    byte[] entry = zipOf(inputs(null, fakeSmi(SMI_OUTPUT))).get(RENDERER_LOG);

    assertEquals(SupportFile.LOG_TAIL_BYTES, entry.length);
    assertArrayEquals(Arrays.copyOfRange(log, size - (int) SupportFile.LOG_TAIL_BYTES, size), entry,
        "the file's last bytes, not its first");
  }

  @Test
  void aLogCutInTheMiddleOfACharacterStartsOnTheNextOne() throws IOException {
    int pairs = (int) SupportFile.LOG_TAIL_BYTES / 2;
    ByteArrayOutputStream log = new ByteArrayOutputStream();
    log.write('x');
    for (int i = 0; i < pairs; i++) {
      log.write(0xC3); // e acute, two bytes: the cut falls between them
      log.write(0xA9);
    }
    log.write('y');
    Files.createDirectories(logs());
    Files.write(logs().resolve("plugin.log"), log.toByteArray());

    byte[] entry = zipOf(inputs(null, fakeSmi(SMI_OUTPUT))).get(PLUGIN_LOG);

    String text = new String(entry, StandardCharsets.UTF_8);
    assertFalse(text.contains("\uFFFD"), "no replacement character at the cut");
    assertTrue(text.startsWith("\u00e9") && text.endsWith("\u00e9y"), "whole characters from the cut to the end");
    assertTrue(entry.length <= SupportFile.LOG_TAIL_BYTES, "never more than the tail: " + entry.length);
  }

  // ---- nvidia-smi ----

  @Test
  void aProgramThatEndsGivesItsOutputAndItsExitCode() throws IOException, InterruptedException {
    assumeTrue(Files.isExecutable(Paths.get("/bin/sh")), "needs /bin/sh");

    assertEquals("hello\n", SupportFile.process(Arrays.asList("/bin/sh", "-c", "echo hello"), 10_000).run());
    assertEquals("bad\nexit code: 9\n",
        SupportFile.process(Arrays.asList("/bin/sh", "-c", "echo bad; exit 9"), 10_000).run());
  }

  @Test
  void aProgramThatWritesMoreThanAPipeHoldsDoesNotBlock() throws IOException, InterruptedException {
    assumeTrue(Files.isExecutable(Paths.get("/bin/sh")), "needs /bin/sh");

    String output = SupportFile.process(Arrays.asList("/bin/sh", "-c", "head -c 300000 /dev/zero | tr '\\0' a"),
        10_000).run();

    assertEquals(300000, output.length());
  }

  @Test
  void aProgramThatDoesNotEndIsKilledAtTheTimeout() throws InterruptedException {
    assumeTrue(Files.isExecutable(Paths.get("/bin/sh")), "needs /bin/sh");
    long start = System.nanoTime();

    IOException failure = assertThrows(IOException.class,
        () -> SupportFile.process(Arrays.asList("/bin/sh", "-c", "exec sleep 60"), 300).run());

    assertTrue(failure.getMessage().contains("did not finish"), failure.getMessage());
    assertTrue((System.nanoTime() - start) / 1_000_000 < 20_000, "gave up long before the program would have");
  }

  @Test
  void aProgramThatIsNotThereIsAnIoException() {
    assertThrows(IOException.class,
        () -> SupportFile.process(Collections.singletonList("/no/such/nvidia-smi"), 1000).run());
  }

  // ---- helpers ----

  private Path logs() {
    return root.resolve("logs");
  }

  private Path jobs() {
    return root.resolve("jobs");
  }

  private static Map<String, String> about() {
    Map<String, String> about = new LinkedHashMap<String, String>();
    about.put("SH3D", "7.6.1");
    about.put("plugin", "0.5.0");
    return about;
  }

  private SupportFile.Inputs inputs(String userHome, SupportFile.NvidiaSmi smi) {
    return new SupportFile.Inputs(logs(), jobs(), userHome, null, about(), smi);
  }

  private static SupportFile.NvidiaSmi fakeSmi(String output) {
    return () -> output;
  }

  /** A marked job folder of {@code home} whose marker is {@code hours} hours after a fixed base. */
  private Path job(String home, int hours) throws IOException {
    Path folder = new JobFolders(jobs(), 5).create(home, NOW);
    Files.setLastModifiedTime(folder.resolve(JobFolders.MARKER), FileTime.fromMillis(BASE_MS + hours * HOUR_MS));
    return folder;
  }

  private static void write(Path folder, String name, String text) throws IOException {
    Files.createDirectories(folder);
    Files.write(folder.resolve(name), text.getBytes(StandardCharsets.UTF_8));
  }

  private Map<String, byte[]> zipOf(SupportFile.Inputs inputs) throws IOException {
    Path zip = Files.createTempFile(root, "zip-", ".zip");
    SupportFile.write(zip, inputs);
    return readZip(zip);
  }

  private static Map<String, byte[]> readZip(Path zip) throws IOException {
    Map<String, byte[]> entries = new LinkedHashMap<String, byte[]>();
    try (InputStream file = Files.newInputStream(zip); ZipInputStream in = new ZipInputStream(file)) {
      for (ZipEntry entry = in.getNextEntry(); entry != null; entry = in.getNextEntry()) {
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        byte[] buffer = new byte[8192];
        for (int n = in.read(buffer); n >= 0; n = in.read(buffer)) {
          bytes.write(buffer, 0, n);
        }
        entries.put(entry.getName(), bytes.toByteArray());
      }
    }
    return entries;
  }

  private static List<String> names(Map<String, byte[]> entries) {
    return new ArrayList<String>(entries.keySet());
  }

  private static String text(Map<String, byte[]> entries, String name) {
    assertTrue(entries.containsKey(name), "no entry " + name + " in " + entries.keySet());
    return new String(entries.get(name), StandardCharsets.UTF_8);
  }

  private static List<String> concat(List<String> a, List<String> b) {
    return Stream.concat(a.stream(), b.stream()).collect(Collectors.toList());
  }

  private static void deleteTree(Path folder) throws IOException {
    try (Stream<Path> files = Files.walk(folder)) {
      for (Path file : files.sorted(Comparator.reverseOrder()).collect(Collectors.toList())) {
        Files.delete(file);
      }
    }
  }

  /** What is in {@code folder}, by name: what a write left behind. */
  private static List<String> folderNames(Path folder) throws IOException {
    try (Stream<Path> entries = Files.list(folder)) {
      return entries.map(p -> p.getFileName().toString()).sorted().collect(Collectors.toList());
    }
  }
}
