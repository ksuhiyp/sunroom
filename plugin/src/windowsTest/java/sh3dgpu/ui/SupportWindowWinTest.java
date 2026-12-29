// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static sh3dgpu.WinTestKit.onEdt;

import java.awt.Component;
import java.awt.Graphics2D;
import java.awt.image.BufferedImage;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.DirectoryStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.attribute.FileTime;
import java.text.MessageFormat;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.time.format.FormatStyle;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.ResourceBundle;
import java.util.concurrent.Callable;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import java.util.function.Function;
import java.util.function.Supplier;
import java.util.zip.ZipFile;
import javax.imageio.ImageIO;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import sh3dgpu.WinTestKit;
import sh3dgpu.sidecar.JobFolders;
import sh3dgpu.support.SupportFile;

/**
 * The Support file window on the Windows desktop (R7), over a fixture Sunroom folder, so it needs no renderer: what it
 * lists with its two boxes, the zip it writes, a failed write, a cancelled chooser, and a close while the write waits
 * for {@code nvidia-smi}. The window with the GPU Photo dialog's own facts: {@link GpuPhotoDialogWinTest}. Nothing is
 * written outside the test's temp folder.
 */
@Tag("R7")
class SupportWindowWinTest {
  private static final ResourceBundle LABELS = ResourceBundle.getBundle("sh3dgpu.plugin.package");
  private static final String JOB = "Maison-20261222-100000";
  private static final String SCENE = "Maison.sh3d_render.json";
  private static final long LIMIT_S = 30;

  @TempDir
  Path temp;

  private SupportWindow window;

  @AfterEach
  void closeTheWindow() throws Exception {
    if (window != null) {
      onEdt(() -> {
        window.closeButton().doClick();
        return null;
      });
    }
  }

  @Test
  void bothBoxesStartUntickedAndTheListFollowsThem() throws Exception {
    window = open(fixture(), path -> null, "smi");

    waitForEntries(window, "about.txt", "nvidia-smi.txt", "logs/renderer-stderr.log", "logs/plugin.log",
        "last-job/renderer.log");
    assertFalse(onEdt(() -> window.sceneBox().isSelected()), "the scene is not added until the user says so");
    assertFalse(onEdt(() -> window.imagesBox().isSelected()), "nor the images");
    assertEquals(LABELS.getString("GPU_PHOTO.support.addScene"), onEdt(() -> window.sceneBox().getText()));
    assertEquals(LABELS.getString("GPU_PHOTO.support.addImages"), onEdt(() -> window.imagesBox().getText()));

    onEdt(() -> {
      window.sceneBox().doClick();
      return null;
    });
    waitForEntries(window, "about.txt", "nvidia-smi.txt", "logs/renderer-stderr.log", "logs/plugin.log",
        "last-job/renderer.log", "last-job/" + SCENE, "last-job/Maison.glb");

    onEdt(() -> {
      window.imagesBox().doClick();
      return null;
    });
    waitForEntries(window, "about.txt", "nvidia-smi.txt", "logs/renderer-stderr.log", "logs/plugin.log",
        "last-job/renderer.log", "last-job/" + SCENE, "last-job/Maison.glb", "last-job/final.png",
        "last-job/preview.png");

    onEdt(() -> {
      window.sceneBox().doClick();
      window.imagesBox().doClick();
      return null;
    });
    waitForEntries(window, "about.txt", "nvidia-smi.txt", "logs/renderer-stderr.log", "logs/plugin.log",
        "last-job/renderer.log");
  }

  /** The last job is named by its home and the time it began, in the machine's own format, not as the folder has it. */
  @Test
  void aLineNamesTheLastJobByItsHomeAndTime() throws Exception {
    window = open(fixture(), path -> null, "smi");
    waitForEntries(window, "about.txt", "nvidia-smi.txt", "logs/renderer-stderr.log", "logs/plugin.log",
        "last-job/renderer.log");

    String time = DateTimeFormatter.ofLocalizedDateTime(FormatStyle.MEDIUM, FormatStyle.SHORT)
        .format(LocalDateTime.of(2026, 12, 22, 10, 0));
    String line = onEdt(() -> window.lastJobText());
    assertEquals(MessageFormat.format(LABELS.getString("GPU_PHOTO.support.lastJob"), "Maison", time), line);
    assertFalse(line.contains("20261222"), "no raw folder stamp: " + line);

    onEdt(() -> {   // the window with a job and both boxes ticked, as evidence: sunroom.out/support-window-job.png
      window.sceneBox().doClick();
      window.imagesBox().doClick();
      return null;
    });
    waitForEntries(window, "about.txt", "nvidia-smi.txt", "logs/renderer-stderr.log", "logs/plugin.log",
        "last-job/renderer.log", "last-job/" + SCENE, "last-job/Maison.glb", "last-job/final.png",
        "last-job/preview.png");
    BufferedImage painted = onEdt(() -> {
      BufferedImage image = new BufferedImage(window.getRootPane().getWidth(), window.getRootPane().getHeight(),
          BufferedImage.TYPE_INT_RGB);
      Graphics2D graphics = image.createGraphics();
      try {
        window.getRootPane().paint(graphics);
      } finally {
        graphics.dispose();
      }
      return image;
    });
    ImageIO.write(painted, "png", WinTestKit.OUT.resolve("support-window-job.png").toFile());
  }

  @Test
  void withNoJobTheLineSaysSoAndTheListHasNoLastJobFiles() throws Exception {
    Fixture none = fixture();
    deleteTree(none.jobs.resolve(JOB));
    window = open(none, path -> null, "smi");

    waitForEntries(window, "about.txt", "nvidia-smi.txt", "logs/renderer-stderr.log", "logs/plugin.log");
    assertEquals(LABELS.getString("GPU_PHOTO.support.noJob"), onEdt(() -> window.lastJobText()));
  }

  @Test
  void saveWritesTheZipTheListNamedAndSaysWhereItWent() throws Exception {
    Path zip = temp.resolve("out").resolve("support.zip");
    Files.createDirectories(zip.getParent());
    AtomicInteger asked = new AtomicInteger();
    window = open(fixture(), parent -> {
      asked.incrementAndGet();
      return zip;
    }, "the smi text");
    waitForEntries(window, "about.txt", "nvidia-smi.txt", "logs/renderer-stderr.log", "logs/plugin.log",
        "last-job/renderer.log");
    onEdt(() -> {
      window.imagesBox().doClick();
      return null;
    });
    waitForEntries(window, "about.txt", "nvidia-smi.txt", "logs/renderer-stderr.log", "logs/plugin.log",
        "last-job/renderer.log", "last-job/final.png", "last-job/preview.png");

    onEdt(() -> {
      window.saveButton().doClick();
      return null;
    });
    String saved = MessageFormat.format(LABELS.getString("GPU_PHOTO.support.saved"), zip.toString());
    waitUntil("the zip is saved", () -> window.messageText().equals(saved));

    assertFalse(onEdt(() -> window.messageShownAsError()));
    assertTrue(onEdt(() -> window.saveButton().isEnabled()), "Save comes back");
    assertEquals(1, asked.get(), "the chooser was asked once");
    List<String> inTheZip = new ArrayList<String>();
    try (ZipFile file = new ZipFile(zip.toFile())) {
      file.stream().forEach(entry -> inTheZip.add(entry.getName()));
      assertEquals("smi: the smi text", text(file, "nvidia-smi.txt"));
    }
    assertEquals(Arrays.asList("about.txt", "nvidia-smi.txt", "logs/renderer-stderr.log", "logs/plugin.log",
        "last-job/renderer.log", "last-job/final.png", "last-job/preview.png"), inTheZip);
    assertEquals(Collections.<String>emptyList(), tempFiles(zip.getParent()), "no temp file beside the zip");
  }

  @Test
  void aFailedWriteIsShownAsAKeyedSentenceWithItsDetailsAndSaveComesBack() throws Exception {
    Path zip = temp.resolve("no-such-folder").resolve("support.zip");
    window = open(fixture(), parent -> zip, "smi");
    waitForEntries(window, "about.txt", "nvidia-smi.txt", "logs/renderer-stderr.log", "logs/plugin.log",
        "last-job/renderer.log");

    onEdt(() -> {
      window.saveButton().doClick();
      return null;
    });
    waitUntil("the failure is shown", () -> window.messageShownAsError() && !window.writing());

    String message = onEdt(() -> window.messageText());
    String sentence = MessageFormat.format(LABELS.getString("GPU_PHOTO.support.saveFailed"), "");
    assertTrue(message.startsWith(sentence), "the keyed sentence, then the Java message: " + message);
    assertTrue(message.contains("no-such-folder"), "the Java message names what failed: " + message);
    assertTrue(onEdt(() -> window.saveButton().isEnabled()), "Save comes back, to try another place");
    assertFalse(Files.exists(zip), "no zip");
  }

  @Test
  void aCancelledChooserWritesNothingAndLeavesSaveOn() throws Exception {
    AtomicInteger asked = new AtomicInteger();
    window = open(fixture(), parent -> {
      asked.incrementAndGet();
      return null;
    }, "smi");
    waitForEntries(window, "about.txt", "nvidia-smi.txt", "logs/renderer-stderr.log", "logs/plugin.log",
        "last-job/renderer.log");

    onEdt(() -> {
      window.saveButton().doClick();
      return null;
    });

    assertEquals(1, asked.get());
    assertFalse(onEdt(() -> window.writing()));
    assertTrue(onEdt(() -> window.saveButton().isEnabled()));
    assertEquals("", onEdt(() -> window.messageText()));
  }

  // ---- the window names a job and the zip is made of that job (final review I1) ----

  /**
   * A job began after the list was made: Save writes nothing, the line and the list show the newer job and a keyed
   * sentence says so; Save again then writes the job the line now names.
   */
  @Test
  void aNewerJobSinceTheListWritesNothingThenTheNextSaveTakesTheJobTheLineNames() throws Exception {
    Path zip = temp.resolve("support.zip");
    Fixture fixture = fixture();
    window = open(fixture, parent -> zip, "smi");
    waitForEntries(window, "about.txt", "nvidia-smi.txt", "logs/renderer-stderr.log", "logs/plugin.log",
        "last-job/renderer.log");
    String olderLine = onEdt(() -> window.lastJobText());
    Path newer = addJob(fixture, "Bureau-20261222-110000", "newer job log\n");

    onEdt(() -> {
      window.saveButton().doClick();
      return null;
    });
    String changed = LABELS.getString("GPU_PHOTO.support.listChanged");
    waitUntil("Save says the last job changed", () -> window.messageText().equals(changed) && !window.writing());

    assertFalse(Files.exists(zip), "nothing was written for the older job");
    assertEquals(Collections.<String>emptyList(), tempFiles(temp), "no temp file");
    assertEquals(lastJobLine("Bureau", LocalDateTime.of(2026, 12, 22, 11, 0)), onEdt(() -> window.lastJobText()));
    assertNotEquals(olderLine, onEdt(() -> window.lastJobText()), "the line names the newer job now");
    assertFalse(onEdt(() -> window.messageShownAsError()), "a notice, not a failure");
    assertTrue(onEdt(() -> window.saveButton().isEnabled()), "Save comes back");

    onEdt(() -> {
      window.saveButton().doClick();
      return null;
    });
    String saved = MessageFormat.format(LABELS.getString("GPU_PHOTO.support.saved"), zip.toString());
    waitUntil("the zip is saved", () -> window.messageText().equals(saved));
    try (ZipFile file = new ZipFile(zip.toFile())) {
      assertTrue(text(file, "about.txt").contains("lastJob: " + newer.getFileName() + "\n"),
          text(file, "about.txt"));
      assertEquals("newer job log\n", text(file, "last-job/renderer.log"), "the job the line names");
    }
  }

  /** A second click on Support file… lists again: the window then names the job that began meanwhile. */
  @Test
  void refreshingNamesTheNewestJobAndTheNextSaveWritesIt() throws Exception {
    Path zip = temp.resolve("support.zip");
    Fixture fixture = fixture();
    window = open(fixture, parent -> zip, "smi");
    waitForEntries(window, "about.txt", "nvidia-smi.txt", "logs/renderer-stderr.log", "logs/plugin.log",
        "last-job/renderer.log");
    addJob(fixture, "Bureau-20261222-110000", "newer job log\n");

    onEdt(() -> {
      window.refresh();
      return null;
    });
    String bureau = lastJobLine("Bureau", LocalDateTime.of(2026, 12, 22, 11, 0));
    waitUntil("the line names the newer job", () -> window.lastJobText().equals(bureau));
    onEdt(() -> {
      window.saveButton().doClick();
      return null;
    });
    String saved = MessageFormat.format(LABELS.getString("GPU_PHOTO.support.saved"), zip.toString());
    waitUntil("the zip is saved at the first Save", () -> window.messageText().equals(saved));

    try (ZipFile file = new ZipFile(zip.toFile())) {
      assertEquals("newer job log\n", text(file, "last-job/renderer.log"));
    }
  }

  /** A failure after the window opened (its status and message) is in about.txt: the lines are asked at Save. */
  @Test
  void theAboutLinesAreTheStateAtSaveNotAtOpening() throws Exception {
    Path zip = temp.resolve("support.zip");
    AtomicReference<String> status = new AtomicReference<String>("Rendering");
    Supplier<Map<String, String>> about = () -> {
      Map<String, String> lines = new LinkedHashMap<String, String>();
      lines.put("plugin", "wintest");
      lines.put("status", status.get());
      return lines;
    };
    window = open(fixture(), parent -> zip, () -> "smi", null, about);
    waitForEntries(window, "about.txt", "nvidia-smi.txt", "logs/renderer-stderr.log", "logs/plugin.log",
        "last-job/renderer.log");
    status.set("Failed after 3 s");

    onEdt(() -> {
      window.saveButton().doClick();
      return null;
    });
    String saved = MessageFormat.format(LABELS.getString("GPU_PHOTO.support.saved"), zip.toString());
    waitUntil("the zip is saved", () -> window.messageText().equals(saved));

    try (ZipFile file = new ZipFile(zip.toFile())) {
      String aboutText = text(file, "about.txt");
      assertTrue(aboutText.contains("status: Failed after 3 s\n"), aboutText);
      assertFalse(aboutText.contains("Rendering"), aboutText);
    }
  }

  /** A file chooser that throws (a broken Windows shell folder) is said, with its details; Save stays on. */
  @Test
  void aChooserThatThrowsIsShownAsAKeyedSentenceAndSaveStaysOn() throws Exception {
    window = open(fixture(), parent -> {
      throw new IllegalStateException("the shell folder is broken");
    }, "smi");
    waitForEntries(window, "about.txt", "nvidia-smi.txt", "logs/renderer-stderr.log", "logs/plugin.log",
        "last-job/renderer.log");

    onEdt(() -> {
      window.saveButton().doClick();
      return null;
    });

    String message = onEdt(() -> window.messageText());
    String sentence = MessageFormat.format(LABELS.getString("GPU_PHOTO.support.saveFailed"), "");
    assertTrue(message.startsWith(sentence), "the keyed sentence, then the Java message: " + message);
    assertTrue(message.contains("the shell folder is broken"), message);
    assertTrue(onEdt(() -> window.messageShownAsError()));
    assertTrue(onEdt(() -> window.saveButton().isEnabled()), "Save stays on, to try again");
    assertFalse(onEdt(() -> window.writing()));
  }

  /** The home folder is gone from every text entry of the zip, the log tails and the scene's JSON included (m47). */
  @Test
  void theUsersFolderIsAbsentFromEveryTextEntryAndATildeStandsInItsPlace() throws Exception {
    String home = temp.resolve("people").resolve("alice example").toString();
    String escaped = home.replace("\\", "\\\\");   // as JSON writes a Windows path
    Fixture fixture = fixture();
    Files.write(fixture.logs.resolve("renderer-stderr.log"),
        ("renderer at " + home + "\\AppData\n").getBytes(StandardCharsets.UTF_8));
    Files.write(fixture.logs.resolve("plugin.log"), ("plugin saw " + home + "/x\n").getBytes(StandardCharsets.UTF_8));
    Path job = fixture.jobs.resolve(JOB);
    Files.write(job.resolve("renderer.log"), ("job in " + home + "\n").getBytes(StandardCharsets.UTF_8));
    Files.write(job.resolve(SCENE), ("{\"gltf\": {\"uri\": \"Maison.glb\"}, \"note\": \"" + escaped + "\"}")
        .getBytes(StandardCharsets.UTF_8));
    Path zip = temp.resolve("support.zip");
    window = open(fixture, parent -> zip, () -> "smi in " + home, home, null);
    waitForEntries(window, "about.txt", "nvidia-smi.txt", "logs/renderer-stderr.log", "logs/plugin.log",
        "last-job/renderer.log");
    onEdt(() -> {
      window.sceneBox().doClick();
      return null;
    });
    waitForEntries(window, "about.txt", "nvidia-smi.txt", "logs/renderer-stderr.log", "logs/plugin.log",
        "last-job/renderer.log", "last-job/" + SCENE, "last-job/Maison.glb");

    onEdt(() -> {
      window.saveButton().doClick();
      return null;
    });
    String saved = MessageFormat.format(LABELS.getString("GPU_PHOTO.support.saved"), zip.toString());
    waitUntil("the zip is saved", () -> window.messageText().equals(saved));

    try (ZipFile file = new ZipFile(zip.toFile())) {
      for (String entry : Arrays.asList("nvidia-smi.txt", "logs/renderer-stderr.log", "logs/plugin.log",
          "last-job/renderer.log", "last-job/" + SCENE)) {
        String text = text(file, entry);
        assertFalse(text.toLowerCase(Locale.ROOT).contains("alice example"), entry + ": " + text);
        assertTrue(text.contains("~"), entry + " has ~ where the home was: " + text);
      }
    }
  }

  /** Close while {@code nvidia-smi} runs: the write stops (no zip, no temp file) and its thread ends. */
  @Test
  void closingTheWindowWhileTheWriteWaitsForNvidiaSmiStopsItAndLeavesNothing() throws Exception {
    Path zip = temp.resolve("support.zip");
    CountDownLatch smiStarted = new CountDownLatch(1);
    CountDownLatch smiInterrupted = new CountDownLatch(1);
    SupportFile.NvidiaSmi hangs = () -> {
      smiStarted.countDown();
      try {
        new CountDownLatch(1).await();   // until the thread is interrupted
      } catch (InterruptedException cancelled) {
        smiInterrupted.countDown();
        throw cancelled;
      }
      return "never";
    };
    window = open(fixture(), parent -> zip, hangs);
    waitForEntries(window, "about.txt", "nvidia-smi.txt", "logs/renderer-stderr.log", "logs/plugin.log",
        "last-job/renderer.log");
    onEdt(() -> {
      window.saveButton().doClick();
      return null;
    });
    assertTrue(smiStarted.await(LIMIT_S, TimeUnit.SECONDS), "the write reached nvidia-smi");
    assertTrue(onEdt(() -> window.writing()));
    assertFalse(onEdt(() -> window.saveButton().isEnabled()), "Save is off while the write runs");

    onEdt(() -> {
      window.closeButton().doClick();
      return null;
    });

    assertTrue(smiInterrupted.await(LIMIT_S, TimeUnit.SECONDS), "closing the window interrupted the wait");
    waitUntilNoSupportThreadRuns();
    assertFalse(Files.exists(zip), "no zip");
    assertEquals(Collections.<String>emptyList(), tempFiles(temp), "no temp file");
  }

  // ---- helpers ----

  /**
   * A fixture Sunroom folder: both logs, and a last job with its renderer log, the scene package and the two images.
   */
  private Fixture fixture() throws IOException {
    Path logs = Files.createDirectories(temp.resolve("Sunroom").resolve("logs"));
    Files.write(logs.resolve("renderer-stderr.log"), "renderer says hello\n".getBytes(StandardCharsets.UTF_8));
    Files.write(logs.resolve("plugin.log"), "plugin line\n".getBytes(StandardCharsets.UTF_8));
    Path jobs = Files.createDirectories(temp.resolve("Sunroom").resolve("jobs"));
    Path job = Files.createDirectories(jobs.resolve(JOB));
    Files.write(job.resolve(JobFolders.MARKER), new byte[0]);
    Files.write(job.resolve("renderer.log"), "job log\n".getBytes(StandardCharsets.UTF_8));
    Files.write(job.resolve(SCENE), "{\"gltf\": {\"uri\": \"Maison.glb\"}}".getBytes(StandardCharsets.UTF_8));
    Files.write(job.resolve("Maison.glb"), new byte[] {'g', 'l', 'T', 'F'});
    Files.write(job.resolve("final.png"), new byte[] {1, 2, 3});
    Files.write(job.resolve("preview.png"), new byte[] {4, 5});
    return new Fixture(logs, jobs);
  }

  private SupportWindow open(Fixture fixture, Function<Component, Path> chooser, String smiOutput)
      throws Exception {
    return open(fixture, chooser, () -> "smi: " + smiOutput);
  }

  private SupportWindow open(Fixture fixture, Function<Component, Path> chooser,
                             SupportFile.NvidiaSmi nvidiaSmi) throws Exception {
    return open(fixture, chooser, nvidiaSmi, null, null);
  }

  /** @param userHome the home folder to hide, or null; @param aboutNow asked at each listing and Save, or null */
  private SupportWindow open(Fixture fixture, Function<Component, Path> chooser, SupportFile.NvidiaSmi nvidiaSmi,
                             String userHome, Supplier<Map<String, String>> aboutNow) throws Exception {
    Map<String, String> about = new LinkedHashMap<String, String>();
    about.put("plugin", "wintest");
    SupportFile.Inputs inputs = new SupportFile.Inputs(fixture.logs, fixture.jobs, userHome, null, about, nvidiaSmi);
    return onEdt(() -> {
      SupportWindow opened = new SupportWindow(null, LABELS, inputs, aboutNow, chooser);
      opened.setVisible(true);
      return opened;
    });
  }

  /** A marked job folder with a renderer log, whose marker is a minute newer than the fixture's job. */
  private Path addJob(Fixture fixture, String name, String rendererLog) throws IOException {
    Path job = Files.createDirectories(fixture.jobs.resolve(name));
    Path marker = Files.write(job.resolve(JobFolders.MARKER), new byte[0]);
    Files.setLastModifiedTime(marker, FileTime.fromMillis(System.currentTimeMillis() + 60_000));
    Files.write(job.resolve("renderer.log"), rendererLog.getBytes(StandardCharsets.UTF_8));
    return job;
  }

  /** The line that names a job, as the window writes it in this machine's own date and time format. */
  private static String lastJobLine(String home, LocalDateTime began) {
    String time = DateTimeFormatter.ofLocalizedDateTime(FormatStyle.MEDIUM, FormatStyle.SHORT).format(began);
    return MessageFormat.format(LABELS.getString("GPU_PHOTO.support.lastJob"), home, time);
  }

  private static void waitForEntries(SupportWindow shown, String... names) throws Exception {
    List<String> expected = Arrays.asList(names);
    long limit = System.nanoTime() + TimeUnit.SECONDS.toNanos(LIMIT_S);
    List<String> listed = onEdt(() -> shown.listedEntries());
    while (!expected.equals(listed)) {
      assertTrue(System.nanoTime() < limit, "the list is " + expected + " within " + LIMIT_S + " s, is " + listed);
      Thread.sleep(10);
      listed = onEdt(() -> shown.listedEntries());
    }
  }

  private static void waitUntil(String what, Callable<Boolean> condition) throws Exception {
    long limit = System.nanoTime() + TimeUnit.SECONDS.toNanos(LIMIT_S);
    while (!onEdt(condition)) {
      assertTrue(System.nanoTime() < limit, what + " within " + LIMIT_S + " s");
      Thread.sleep(10);
    }
  }

  /** The window's two worker threads are daemons named for it: none may be alive once it is closed and done. */
  private static void waitUntilNoSupportThreadRuns() throws Exception {
    long limit = System.nanoTime() + TimeUnit.SECONDS.toNanos(LIMIT_S);
    while (true) {
      List<String> alive = new ArrayList<String>();
      for (Thread thread : Thread.getAllStackTraces().keySet()) {
        if (thread.getName().startsWith("Sunroom support") && thread.isAlive()) {
          alive.add(thread.getName());
        }
      }
      if (alive.isEmpty()) {
        return;
      }
      assertTrue(System.nanoTime() < limit, "threads still alive after the window closed: " + alive);
      Thread.sleep(10);
    }
  }

  private static void deleteTree(Path folder) throws IOException {
    try (DirectoryStream<Path> files = Files.newDirectoryStream(folder)) {
      for (Path file : files) {
        Files.delete(file);
      }
    }
    Files.delete(folder);
  }

  private static String text(ZipFile file, String entry) throws IOException {
    assertNotNull(file.getEntry(entry), entry + " is in the zip");
    try (InputStream in = file.getInputStream(file.getEntry(entry))) {
      ByteArrayOutputStream read = new ByteArrayOutputStream();
      byte[] buffer = new byte[4096];
      for (int count = in.read(buffer); count >= 0; count = in.read(buffer)) {
        read.write(buffer, 0, count);
      }
      return new String(read.toByteArray(), StandardCharsets.UTF_8);
    }
  }

  /** The temp files SupportFile.write makes beside the zip: none is left once it has ended. */
  private static List<String> tempFiles(Path folder) throws IOException {
    List<String> names = new ArrayList<String>();
    try (DirectoryStream<Path> files = Files.newDirectoryStream(folder, "support-*.tmp")) {
      for (Path file : files) {
        names.add(file.getFileName().toString());
      }
    }
    return names;
  }

  private static final class Fixture {
    final Path logs;
    final Path jobs;

    Fixture(Path logs, Path jobs) {
      this.logs = logs;
      this.jobs = jobs;
    }
  }
}
