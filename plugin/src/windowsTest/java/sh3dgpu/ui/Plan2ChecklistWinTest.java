// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assertions.fail;
import static sh3dgpu.WinTestKit.CONFIG;
import static sh3dgpu.WinTestKit.JOB_LIMIT_S;
import static sh3dgpu.WinTestKit.LABELS;
import static sh3dgpu.WinTestKit.OUT;
import static sh3dgpu.WinTestKit.assertGone;
import static sh3dgpu.WinTestKit.onEdt;
import static sh3dgpu.WinTestKit.seconds;
import static sh3dgpu.WinTestKit.text;
import static sh3dgpu.WinTestKit.threshold;
import static sh3dgpu.WinTestKit.waitUntil;

import com.eteks.sweethome3d.io.DefaultUserPreferences;
import com.eteks.sweethome3d.io.HomeFileRecorder;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.swing.SwingViewFactory;
import com.eteks.sweethome3d.viewcontroller.HomeController;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.awt.EventQueue;
import java.awt.image.BufferedImage;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.StandardCopyOption;
import java.nio.file.attribute.FileTime;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Deque;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.OptionalLong;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.function.Predicate;
import javax.imageio.ImageIO;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import sh3dgpu.ImageMetrics;
import sh3dgpu.WinTestKit;
import sh3dgpu.WinTestKit.JobRecorder;
import sh3dgpu.WinTestKit.RetoneRecord;
import sh3dgpu.WinTestKit.SpyRenderer;
import sh3dgpu.exporter.PackageCheck;
import sh3dgpu.exporter.SceneExporter;
import sh3dgpu.sidecar.JobFolders;
import sh3dgpu.sidecar.JobOutcome;
import sh3dgpu.sidecar.RendererClient;
import sh3dgpu.sidecar.RendererMessages.Done;
import sh3dgpu.sidecar.RendererMessages.Frame;
import sh3dgpu.sidecar.RendererMessages.Hello;
import sh3dgpu.sidecar.RendererMessages.Status;
import sh3dgpu.sidecar.RendererMessages.Toned;
import sh3dgpu.sidecar.SunroomFolders;

/**
 * Step 5 of Suhayb's Plan 2 checklist (docs/phase2-log.md, "Suhayb's checklist (Plan 2)"), automated on his own home
 * {@code rent-A9}: the Brightness row (AC-31-2) and the Ceiling lights box (AC-19-1) of the real GPU Photo dialog.
 *
 * <p>The home is the entry {@code rent-A9} of the git-ignored {@code golden/local-scenes.json} (staged into
 * {@code sunroom.golden}): its SHA-256 is checked against the list, then it is read in place with SH3D's own
 * {@link HomeFileRecorder} and named as SH3D names an opened home; the file is never written. The dialog is built as
 * GPU Photo… builds it: the real {@link GpuPhotoDialog}, the real {@link GpuPhotoController} ({@code
 * EventQueue::invokeLater}, one single-thread worker, {@code System::nanoTime}, {@code SceneExporter::export}), a real
 * {@link HomeController} for the home, and a real {@link RendererClient} of the test's own (seen through
 * {@link SpyRenderer}, so the test knows each job's statuses, frames and {@code done}, and each re-tone). The
 * controller shows its states through the dialog; each state is then noted, with the exposure of the preview shown
 * ({@link GpuPhotoController#previewEv}), so a preview is paired with its frame's {@code exposure_EV}. Job folders go
 * to GPU Photo…'s own folder, which tools/windows_test.sh points at {@code sunroom.jobs}, never to the user's
 * {@code %LOCALAPPDATA%\Sunroom\jobs}; they are deleted after the class (each holds a package of about 500 MB).
 *
 * <p>Every render is at the dialog's own size for the home (the size spinners are left as the dialog opens: the home's
 * stored photo size, since the 3D view is not on screen here and has no proportions to keep) and Standard (picked in
 * each dialog: a dialog opens at Draft). The steps, each with its pass rules (the checklist's, step 5):
 *
 * <ul>
 *   <li><b>opening</b>: the device line names the GPU; the Brightness slider at 0, its label {@code 0.0 EV}, Auto off;
 *       Ceiling lights ticked ({@code rent-A9} has its ceiling light on);
 *   <li><b>a</b>, during the render: at the first preview the slider to +1.0 EV; a later frame carries
 *       {@code exposure_EV} 1.0 and its preview's mean luma is higher than the preview before; back to 0.0: a later
 *       frame carries 0 and its preview is darker than the +1.0 one;
 *   <li><b>b</b>, after "Done": +1.0 EV; the re-toned image arrives within {@code checks.retoneMax_s} (TH-35) of the
 *       {@code tone}, is shown, is brighter than the final image, and no job starts (the status stays "Done in");
 *   <li><b>c</b>, Auto: the label {@code 0.0 EV}, the slider at 0, the image shown equal to the final image within
 *       {@link #SAME_IMAGE_MAX_DIFF} of 255 per channel;
 *   <li><b>d</b>, Save: at +1.0 EV the dialog's own save ({@link GpuPhotoDialog#saveTo}, what Save… does once the file
 *       is chosen) to a PNG under {@code sunroom.out}; the file is the renderer's PNG of the image shown, byte for
 *       byte, and the image shown is that file decoded at the preview's size, pixel for pixel (BL-030: images are
 *       held at the preview's size, Save… writes the renderer's file);
 *   <li><b>e</b>, reopen: Close, then a new dialog for the same home: the label reads {@code +1.0 EV}; Render: the
 *       renderer's first status is {@code reusing} ("Using the loaded home…", no "Loading the scene…"),
 *       {@code done.exposure.exposure_EV} is 1.0 and the image is brighter than step a's final; then Auto;
 *   <li><b>f</b>, Ceiling lights off, Render: a reload ({@code loading}); on again, Render: a reload again; the two
 *       packages differ in their {@code lights.ceiling} and the two images differ (mean luma, and the mean luma of a
 *       4 x 4 grid and of the top and bottom thirds, to see where the light falls);
 *   <li><b>g</b>: everything closed, the home file's SHA-256 and last-modified time are unchanged and
 *       {@code Home.isModified()} is false.
 * </ul>
 *
 * <p>A step that fails is recorded and the next steps still run; the test fails at the end, naming every rule that
 * failed. The numbers go to {@code sunroom.out/plan2-checklist/metrics.json} after each step, with the images:
 * {@code a-final-0ev.png} (the first final image), {@code a-preview-*.png} (the previews compared in a),
 * {@code b-toned-plus1.png}, {@code d-saved-plus1.png} (the saved file), {@code e-reopened-plus1.png},
 * {@code f-ceiling-off.png} and {@code f-ceiling-on.png}, with the two jobs' {@code final.npz} and package JSON.
 */
@Tag("slow")
@Tag("AC-31-2")
@Tag("AC-19-1")
class Plan2ChecklistWinTest {
  private static final String HOME_ID = "rent-A9";
  private static final Path EVIDENCE = OUT.resolve("plan2-checklist");
  private static final String PRESET = "standard";
  /** Two exposures closer than this are the same: the steps are a third of an EV apart. */
  private static final double SAME_EV = 1e-6;
  /** Step c: the most a channel of the image after Auto may differ from the final image's, of 255. */
  private static final int SAME_IMAGE_MAX_DIFF = 1;
  /** How long the test waits for a re-tone to be shown; the rule itself is checks.retoneMax_s. */
  private static final double RETONE_WAIT_S = 30;
  /** How long the test waits for a preview with the new exposure during a render. */
  private static final double PREVIEW_WAIT_S = 60;
  /** Slack on TH-05 for the client's bookkeeping when the renderer is closed (as GpuPhotoWinTest). */
  private static final double STOP_SLACK_S = 1.0;
  /** The grid of mean lumas that shows where the light falls (step f): rows x columns. */
  private static final int GRID = 4;
  /** How many of the latest previews the log keeps an image of (each is about 11 MB at 1920 x 1440). */
  private static final int IMAGES_KEPT = 3;
  private static final double[] LUMA = {0.2126, 0.7152, 0.0722};
  private static final ObjectMapper JSON = new ObjectMapper();
  /** Computes the mean luma of each preview shown, off the event thread. */
  private static final ExecutorService LUMA_WORKER = Executors.newSingleThreadExecutor(runnable -> {
    Thread thread = new Thread(runnable, "checklist luma");
    thread.setDaemon(true);
    return thread;
  });

  private static Path jobsRoot;

  private final Map<String, Object> metrics = new LinkedHashMap<String, Object>();
  private final Map<String, Map<String, Object>> steps = new LinkedHashMap<String, Map<String, Object>>();
  private Map<String, Object> current;
  private RendererClient client;
  private SpyRenderer renderer;
  private Home home;
  private ShownLog log;
  /** Step a's final image (0 EV), step b's +1 EV image, step e's. */
  private BufferedImage finalA;
  private BufferedImage tonedB;
  private Double lumaFinalA;

  @AfterAll
  static void deleteTheJobs() {
    if (jobsRoot != null) {
      WinTestKit.deleteQuietly(jobsRoot);
    }
  }

  @Test
  @Tag("AC-31-2")
  @Tag("AC-19-1")
  void AC_31_2_AC_19_1_checklistStep5OnRentA9ThroughTheRealDialog() throws Exception {
    Files.createDirectories(EVIDENCE);
    // The home, read only: path and SHA-256 from golden/local-scenes.json, as ComparisonWinTest reads it.
    JsonNode entry = localEntry(HOME_ID);
    Path file = Paths.get(entry.get("file").asText());
    assertTrue(Files.isRegularFile(file), file + " is missing (golden/local-scenes.json)");
    String shaBefore = PackageCheck.sha256(file);
    FileTime writtenBefore = Files.getLastModifiedTime(file);
    long bytesBefore = Files.size(file);
    Map<String, Object> homeFacts = new LinkedHashMap<String, Object>();
    homeFacts.put("file", file.toString());
    homeFacts.put("sha256", shaBefore);
    homeFacts.put("lastModified", writtenBefore.toString());
    homeFacts.put("bytes", bytesBefore);
    metrics.put("home", homeFacts);
    assertEquals(entry.get("sha256").asText(), shaBefore, file + " is not the home golden/local-scenes.json names");
    long reading = System.nanoTime();
    home = new HomeFileRecorder(0, false, null, false, true).readHome(file.toString());
    onEdt(() -> {
      home.setName(file.toString());   // what SH3D does once it has read a home it opens (HomeController:2116)
      return null;
    });
    homeFacts.put("read_s", round(seconds(reading), 3));
    homeFacts.put("modifiedAfterRead", onEdt(home::isModified));
    int ceilingColour = onEdt(() -> home.getEnvironment().getCeillingLightColor());
    homeFacts.put("ceilingLightColor", String.format("0x%06X", ceilingColour));

    jobsRoot = SunroomFolders.jobsRoot(System.getenv(), System.getProperty("user.home"),
        System.getProperty(SunroomFolders.JOBS_PROPERTY)).toAbsolutePath();
    Path userJobs = SunroomFolders.jobsRoot(System.getenv(), System.getProperty("user.home")).toAbsolutePath();
    assertTrue(System.getProperty(SunroomFolders.JOBS_PROPERTY) != null, "tools/windows_test.sh sets -Dsunroom.jobs");
    assertFalse(jobsRoot.startsWith(userJobs), jobsRoot + " is not in the user's jobs folder " + userJobs);
    metrics.put("jobsRoot", jobsRoot.toString());

    client = WinTestKit.newClient();
    renderer = new SpyRenderer(client);
    Hello hello = WinTestKit.hello(renderer);
    metrics.put("renderer", hello.renderer());
    metrics.put("luxcore", hello.luxcore());
    metrics.put("steps", steps);
    try {
      step("opening", () -> opening(hello));
      step("a", this::stepA);
      step("b", this::stepB);
      step("c", this::stepC);
      step("d", this::stepD);
      step("e", this::stepE);
      step("f", this::stepF);
    } finally {
      step("g", () -> stepG(file, shaBefore, writtenBefore, bytesBefore));
    }

    List<String> failed = new ArrayList<String>();
    for (Map.Entry<String, Map<String, Object>> done : steps.entrySet()) {
      for (Object problem : problems(done.getValue())) {
        failed.add(done.getKey() + ": " + problem);
      }
    }
    if (!failed.isEmpty()) {
      fail("checklist step 5 on " + HOME_ID + ": " + failed.size() + " rule(s) failed:\n  " + String.join("\n  ", failed));
    }
  }

  // ---- the steps ----

  private void opening(Hello hello) throws Exception {
    String gpu = hello.devices().get(0).name();
    log = openDialog();
    waitUntil("the device line names the GPU", CONFIG.tunable("client.helloTimeout_s"),
        () -> onEdt(() -> log.dialog.deviceLineText()).contains(gpu));
    waitUntil("Render is enabled", JOB_LIMIT_S, () -> onEdt(() -> log.dialog.renderButton().isEnabled()));
    GpuPhotoDialog dialog = log.dialog;
    String deviceLine = onEdt(dialog::deviceLineText);
    String label = onEdt(dialog::brightnessText);
    int slider = onEdt(() -> dialog.brightnessSlider().getValue());
    boolean sliderEnabled = onEdt(() -> dialog.brightnessSlider().isEnabled());
    boolean autoEnabled = onEdt(() -> dialog.autoButton().isEnabled());
    boolean ceiling = onEdt(() -> dialog.ceilingLightsBox().isSelected());
    put("deviceLine", deviceLine);
    put("brightnessLabel", label);
    put("slider", slider);
    put("sliderEnabled", sliderEnabled);
    put("autoEnabled", autoEnabled);
    put("ceilingLightsTicked", ceiling);
    put("size", onEdt(() -> dialog.widthSpinner().getValue() + "x" + dialog.heightSpinner().getValue()));
    put("proportions", onEdt(() -> dialog.proportionsList().getSelectedItem()
        + (dialog.proportionsList().isEnabled() ? "" : " (off: the lens fixes the shape)")));
    put("qualityAtOpen", onEdt(() -> selectedPreset(dialog)));
    check(deviceLine.contains(gpu), "the device line names the GPU " + gpu + ": " + deviceLine);
    check(deviceLine.contains(hello.luxcore()), "the device line names LuxCore " + hello.luxcore() + ": " + deviceLine);
    check(text("GPU_PHOTO.brightnessValue", "0.0").equals(label), "the label reads 0.0 EV: '" + label + "'");
    check(slider == 0, "the slider is at 0 (in the middle): " + slider);
    check(!autoEnabled, "Auto is disabled until there is an image");
    check(ceiling, "Ceiling lights is ticked (rent-A9's ceiling light is on)");
  }

  private void stepA() throws Exception {
    GpuPhotoDialog dialog = log.dialog;
    int jobsBefore = renderer.jobs.size();
    long[] clicked = new long[1];
    int mark = onEdt(() -> {
      dialog.qualityButton(PRESET).doClick();
      clicked[0] = System.nanoTime();
      int at = log.states.size();
      dialog.renderButton().doClick();
      return at;
    });
    waitUntil("the first preview", JOB_LIMIT_S, () -> log.fresh(mark, shown -> true) != null
        && onEdt(() -> dialog.stopButton().isEnabled()));
    Shown first = log.fresh(mark, shown -> true);
    put("firstPreview_s", round(seconds(clicked[0], first.nanos), 3));
    put("firstPreviewEv", first.previewEv);
    JobRecorder job = renderer.lastJob();

    // +1.0 EV at the first preview
    long[] up = new long[1];
    int upMark = slide(3, up);
    put("labelAtPlus1", onEdt(dialog::brightnessText));
    waitUntil("a preview at +1.0 EV, or the job's end", PREVIEW_WAIT_S,
        () -> log.fresh(upMark, shown -> same(shown.previewEv, 1.0)) != null || job.outcome.isDone());
    Shown plus = log.fresh(upMark, shown -> same(shown.previewEv, 1.0));
    Frame plusFrame = firstFrame(job, up[0], 1.0);
    put("plus1FrameArrived_s", plusFrame == null ? null : round(seconds(up[0], frameNanos(job, plusFrame)), 3));
    put("plus1FrameSeq", plusFrame == null ? null : plusFrame.seq());
    check(plusFrame != null, "a frame after the move carries exposure_EV 1.0");
    check(plus != null, "a preview shown after the move has exposure_EV 1.0");
    Double lumaPlus = null;
    if (plus != null) {   // else the job still goes on to its end: its final image is the next steps'
      Shown before = log.freshBefore(plus);
      double lumaBefore = before.luma.get();
      lumaPlus = plus.luma.get();
      put("plus1PreviewShown_s", round(seconds(up[0], plus.nanos), 3));
      put("previewBefore", previewFacts(before, lumaBefore));
      put("previewPlus1", previewFacts(plus, lumaPlus));
      writeImage(before.image, "a-preview-0ev.png");
      writeImage(plus.image, "a-preview-plus1.png");
      check(same(before.previewEv, 0.0), "the preview before the +1.0 one has 0 EV: " + before.previewEv);
      check(lumaPlus > lumaBefore, "the +1.0 EV preview is brighter than the one before: mean luma "
          + round(lumaBefore, 2) + " -> " + round(lumaPlus, 2));
    }

    // back to 0.0 EV
    long[] down = new long[1];
    int downMark = slide(0, down);
    put("labelAtZero", onEdt(dialog::brightnessText));
    waitUntil("a preview at 0.0 EV, or the job's end", PREVIEW_WAIT_S,
        () -> log.fresh(downMark, shown -> same(shown.previewEv, 0.0)) != null || job.outcome.isDone());
    Shown back = log.fresh(downMark, shown -> same(shown.previewEv, 0.0));
    Frame backFrame = firstFrame(job, down[0], 0.0);
    put("zeroFrameArrived_s", backFrame == null ? null : round(seconds(down[0], frameNanos(job, backFrame)), 3));
    put("zeroFrameSeq", backFrame == null ? null : backFrame.seq());
    check(backFrame != null, "a frame after the move back carries exposure_EV 0");
    check(back != null, "a preview shown after the move back has exposure_EV 0");
    if (back != null) {
      double lumaBack = back.luma.get();
      put("zeroPreviewShown_s", round(seconds(down[0], back.nanos), 3));
      put("previewBack0", previewFacts(back, lumaBack));
      writeImage(back.image, "a-preview-back0.png");
      check(lumaPlus != null && lumaBack < lumaPlus, "the preview back at 0.0 EV is darker than the +1.0 one: mean "
          + "luma " + (lumaPlus == null ? "none" : round(lumaPlus, 2)) + " -> " + round(lumaBack, 2));
    }
    put("framesWithExposure", exposuresOfFrames(job));

    Done done = awaitDone(jobsBefore, mark);
    put("render", renderFacts(done, mark, clicked[0]));
    finalA = onEdt(dialog::previewImage);
    lumaFinalA = meanLuma(finalA);
    put("finalMeanLuma", round(lumaFinalA, 3));
    put("finalSpeckles", ImageMetrics.isolatedBrightPixels(finalA));
    writeImage(finalA, "a-final-0ev.png");
    check(done.exposureEv() != null && same(done.exposureEv(), 0.0),
        "the final image was toned at 0 EV: done.exposure.exposure_EV " + done.exposureEv());
  }

  private void stepB() throws Exception {
    requireFinal();
    GpuPhotoDialog dialog = log.dialog;
    String doneStatus = onEdt(dialog::statusText);
    int jobsBefore = renderer.jobs.size();
    int retonesBefore = renderer.retones.size();
    long[] moved = new long[1];
    int mark = slide(3, moved);
    Shown shown = awaitRetoneShown(mark, retonesBefore);
    RetoneRecord retone = renderer.retones.get(retonesBefore);
    Toned toned = retone.answer.get();
    double retoneSeconds = seconds(retone.askedNanos, retone.answeredNanos);
    double retoneMax = CONFIG.tunable("checks.retoneMax_s");
    tonedB = onEdt(dialog::previewImage);
    double luma = shown.luma.get();
    put("retone_s", round(retoneSeconds, 3));
    put("retoneMax_s", retoneMax);
    put("shown_s", round(seconds(moved[0], shown.nanos), 3));
    put("retones", retoneFacts(retonesBefore));
    put("tonedEv", toned.exposureEv());
    put("label", onEdt(dialog::brightnessText));
    put("finalMeanLuma", round(lumaFinalA, 3));
    put("tonedMeanLuma", round(luma, 3));
    put("statusesDuring", log.statusesFrom(mark));
    put("message", onEdt(dialog::messageText));
    writeImage(tonedB, "b-toned-plus1.png");
    check(toned.image() != null, "the re-tone gave an image: " + toned.message());
    check(same(toned.exposureEv(), 1.0), "toned at +1.0 EV: " + toned.exposureEv());
    check(retoneSeconds <= retoneMax, "the toned image arrived " + round(retoneSeconds, 3)
        + " s after the tone, checks.retoneMax_s " + retoneMax + " s");
    check(shown.image == tonedB, "the toned image is the one the dialog shows");
    check(luma > lumaFinalA, "brighter than the final image: mean luma " + round(lumaFinalA, 2) + " -> "
        + round(luma, 2));
    check(renderer.jobs.size() == jobsBefore, "no new job started: " + (renderer.jobs.size() - jobsBefore));
    check(log.onlyStatusFrom(mark, doneStatus), "the status stayed '" + doneStatus + "': " + log.statusesFrom(mark));
    check(text("GPU_PHOTO.brightnessValue", "+1.0").equals(onEdt(dialog::brightnessText)), "the label reads +1.0 EV");
    check(!onEdt(dialog::messageShownAsError), "no error: " + onEdt(dialog::messageText));
  }

  private void stepC() throws Exception {
    requireFinal();
    GpuPhotoDialog dialog = log.dialog;
    String doneStatus = onEdt(dialog::statusText);
    int jobsBefore = renderer.jobs.size();
    int retonesBefore = renderer.retones.size();
    long[] clicked = new long[1];
    int mark = onEdt(() -> {
      int at = log.states.size();
      clicked[0] = System.nanoTime();
      dialog.autoButton().doClick();
      return at;
    });
    String label = onEdt(dialog::brightnessText);
    int slider = onEdt(() -> dialog.brightnessSlider().getValue());
    Shown shown = awaitRetoneShown(mark, retonesBefore);
    BufferedImage image = onEdt(dialog::previewImage);
    Map<String, Object> difference = difference(image, finalA);
    put("label", label);
    put("slider", slider);
    put("shown_s", round(seconds(clicked[0], shown.nanos), 3));
    put("retones", retoneFacts(retonesBefore));
    put("meanLuma", round(shown.luma.get(), 3));
    put("finalMeanLuma", round(lumaFinalA, 3));
    put("differenceFromFinal", difference);
    put("tolerance", "every channel within " + SAME_IMAGE_MAX_DIFF + " of 255 of the final image's");
    put("statusesDuring", log.statusesFrom(mark));
    check(text("GPU_PHOTO.brightnessValue", "0.0").equals(label), "the label reads 0.0 EV: '" + label + "'");
    check(slider == 0, "the slider is back at 0: " + slider);
    check(Boolean.TRUE.equals(difference.get("sameSize"))
            && ((Number) difference.get("maxChannelDiff")).intValue() <= SAME_IMAGE_MAX_DIFF,
        "the image equals the final image within " + SAME_IMAGE_MAX_DIFF + "/255: " + difference);
    check(renderer.jobs.size() == jobsBefore, "no new job started");
    check(log.onlyStatusFrom(mark, doneStatus), "the status stayed '" + doneStatus + "': " + log.statusesFrom(mark));
    check(!onEdt(dialog::messageShownAsError), "no error: " + onEdt(dialog::messageText));
  }

  private void stepD() throws Exception {
    requireFinal();
    GpuPhotoDialog dialog = log.dialog;
    int retonesBefore = renderer.retones.size();
    int mark = slide(3, new long[1]);
    Shown shown = awaitRetoneShown(mark, retonesBefore);
    BufferedImage image = onEdt(dialog::previewImage);
    double luma = shown.luma.get();
    Path saved = EVIDENCE.resolve("d-saved-plus1.png");
    Files.deleteIfExists(saved);
    long saving = System.nanoTime();
    Path source = onEdt(() -> dialog.controller().savedImage());
    onEdt(() -> dialog.saveTo(saved)).get(60, TimeUnit.SECONDS);
    double saveSeconds = seconds(saving);
    BufferedImage read = ImageIO.read(saved.toFile());
    boolean sameBytes = source != null && Arrays.equals(Files.readAllBytes(saved),
        Files.readAllBytes(source));
    Map<String, Object> versusShown = difference(subsampled(read, image), image);
    Map<String, Object> versusController = difference(subsampled(read, image),
        onEdt(() -> dialog.controller().image()));
    put("label", onEdt(dialog::brightnessText));
    put("retones", retoneFacts(retonesBefore));
    put("shownMeanLuma", round(luma, 3));
    put("savedFile", saved.toString());
    put("sourceFile", String.valueOf(source));
    put("savedBytes", Files.size(saved));
    put("savedSameBytesAsSource", sameBytes);
    put("saved", read == null ? null : read.getWidth() + "x" + read.getHeight());
    put("shown", image == null ? null : image.getWidth() + "x" + image.getHeight());
    put("save_s", round(saveSeconds, 3));
    put("savedVersusShown", versusShown);
    put("savedVersusController", versusController);
    put("savedVersusStepB", tonedB == null ? null : difference(read, tonedB));
    check(luma > lumaFinalA, "the image shown at +1.0 EV is brighter than the final one: mean luma "
        + round(lumaFinalA, 2) + " -> " + round(luma, 2));
    check(sameBytes, "the saved PNG is the renderer's file of the image shown, byte for byte: " + source);
    check(Boolean.TRUE.equals(versusShown.get("sameSize"))
        && ((Number) versusShown.get("maxChannelDiff")).intValue() == 0, "the image shown is the saved PNG at the "
        + "preview's size, pixel for pixel: " + versusShown);
  }

  /**
   * {@code full} as {@link JobRun#read} subsamples it for an image of {@code shown}'s size: every f-th pixel of every
   * f-th row, f the factor that gives that size; {@code full} itself when none does.
   */
  private static BufferedImage subsampled(BufferedImage full, BufferedImage shown) {
    if (full == null || shown == null) {
      return full;
    }
    for (int f = 1; f <= full.getWidth(); f++) {
      int width = (full.getWidth() + f - 1) / f;
      int height = (full.getHeight() + f - 1) / f;
      if (width == shown.getWidth() && height == shown.getHeight()) {
        BufferedImage picked = new BufferedImage(width, height, BufferedImage.TYPE_INT_RGB);
        for (int y = 0; y < height; y++) {
          for (int x = 0; x < width; x++) {
            picked.setRGB(x, y, full.getRGB(x * f, y * f));
          }
        }
        return picked;
      }
    }
    return full;
  }

  private void stepE() throws Exception {
    requireFinal();
    GpuPhotoDialog first = log.dialog;
    onEdt(() -> {
      first.closeButton().doClick();
      return null;
    });
    put("firstDialogDisposed", !onEdt(first::isDisplayable));
    put("remembered_EV", ExposureMemory.get(home));
    check(!onEdt(first::isDisplayable), "Close disposes the dialog");

    log = openDialog();
    GpuPhotoDialog dialog = log.dialog;
    waitUntil("Render is enabled", JOB_LIMIT_S, () -> onEdt(() -> dialog.renderButton().isEnabled()));
    String label = onEdt(dialog::brightnessText);
    int slider = onEdt(() -> dialog.brightnessSlider().getValue());
    put("labelAtReopen", label);
    put("sliderAtReopen", slider);
    put("sliderEnabledAtReopen", onEdt(() -> dialog.brightnessSlider().isEnabled()));
    put("autoEnabledAtReopen", onEdt(() -> dialog.autoButton().isEnabled()));
    put("ceilingLightsTickedAtReopen", onEdt(() -> dialog.ceilingLightsBox().isSelected()));
    put("qualityAtReopen", onEdt(() -> selectedPreset(dialog)));
    check(text("GPU_PHOTO.brightnessValue", "+1.0").equals(label), "the label reads +1.0 EV after reopening: '"
        + label + "'");
    check(slider == 3, "the slider is at +1.0 EV (3 thirds) after reopening: " + slider);
    check(!onEdt(() -> dialog.brightnessSlider().isEnabled()), "the slider is greyed until there is an image");

    int jobsBefore = renderer.jobs.size();
    long[] clicked = new long[1];
    int mark = clickRender(dialog, clicked);
    Done done = awaitDone(jobsBefore, mark);
    List<String> phases = renderer.lastJob().phases();
    List<String> statuses = log.kindsFrom(mark);
    BufferedImage image = onEdt(dialog::previewImage);
    double luma = meanLuma(image);
    put("render", renderFacts(done, mark, clicked[0]));
    put("meanLuma", round(luma, 3));
    put("stepAFinalMeanLuma", round(lumaFinalA, 3));
    writeImage(image, "e-reopened-plus1.png");
    check(!phases.isEmpty() && Status.REUSING.equals(phases.get(0)), "the renderer's first status is reusing: "
        + phases);
    check(statuses.contains("reusing") && !statuses.contains("loading"), "the dialog says 'Using the loaded home…' and "
        + "not 'Loading the scene…': " + statuses);
    check(done.sceneReused(), "done.sceneReused is true");
    check(done.exposureEv() != null && same(done.exposureEv(), 1.0), "done.exposure.exposure_EV is 1.0: "
        + done.exposureEv());
    check(luma > lumaFinalA, "the +1.0 EV render is brighter than step a's final: mean luma " + round(lumaFinalA, 2)
        + " -> " + round(luma, 2));

    int retonesBefore = renderer.retones.size();
    int autoMark = onEdt(() -> {
      int at = log.states.size();
      dialog.autoButton().doClick();
      return at;
    });
    Shown shown = awaitRetoneShown(autoMark, retonesBefore);
    String autoLabel = onEdt(dialog::brightnessText);
    put("labelAfterAuto", autoLabel);
    put("meanLumaAfterAuto", round(shown.luma.get(), 3));
    put("retonesAfterAuto", retoneFacts(retonesBefore));
    check(text("GPU_PHOTO.brightnessValue", "0.0").equals(autoLabel), "Auto: the label reads 0.0 EV: '" + autoLabel
        + "'");
    check(shown.luma.get() < luma, "Auto: the image is darker than at +1.0 EV");
  }

  private void stepF() throws Exception {
    GpuPhotoDialog dialog = log.dialog;
    Map<String, Object> off = ceilingRender(dialog, false, "f-ceiling-off");
    BufferedImage offImage = onEdt(dialog::previewImage);
    Map<String, Object> on = ceilingRender(dialog, true, "f-ceiling-on");
    BufferedImage onImage = onEdt(dialog::previewImage);
    put("off", off);
    put("on", on);
    double offLuma = (Double) off.get("meanLuma");
    double onLuma = (Double) on.get("meanLuma");
    put("meanLumaOffOverOn", round(offLuma / onLuma, 4));
    double[][] offGrid = grid(offImage);
    double[][] onGrid = grid(onImage);
    double[][] ratio = new double[GRID][GRID];
    for (int row = 0; row < GRID; row++) {
      for (int column = 0; column < GRID; column++) {
        ratio[row][column] = round(offGrid[row][column] / onGrid[row][column], 3);
      }
    }
    put("gridOffOverOn", ratio);
    Map<String, Object> difference = difference(offImage, onImage);
    put("offVersusOn", difference);
    check(((Number) difference.get("differingPixels")).longValue() > 0, "the two images differ");
    check(((Number) off.get("ceilingLights")).intValue() == 0, "unticked: the package has no ceiling light (lights.ceiling)");
    check(((Number) on.get("ceilingLights")).intValue() > 0, "ticked: the package has the rooms' ceiling lights "
        + "(lights.ceiling)");
    check(onEdt(() -> home.getEnvironment().getCeillingLightColor()) != 0, "the home's ceiling light is left on");
  }

  /** Sets the box, renders, checks the reload and keeps the image, its final.npz and its package JSON. */
  private Map<String, Object> ceilingRender(GpuPhotoDialog dialog, boolean ticked, String name) throws Exception {
    Map<String, Object> facts = new LinkedHashMap<String, Object>();
    onEdt(() -> {
      if (dialog.ceilingLightsBox().isSelected() != ticked) {
        dialog.ceilingLightsBox().doClick();
      }
      return null;
    });
    facts.put("ticked", onEdt(() -> dialog.ceilingLightsBox().isSelected()));
    int jobsBefore = renderer.jobs.size();
    long[] clicked = new long[1];
    int mark = clickRender(dialog, clicked);
    Done done = awaitDone(jobsBefore, mark);
    JobRecorder job = renderer.lastJob();
    List<String> phases = job.phases();
    List<String> statuses = log.kindsFrom(mark);
    BufferedImage image = onEdt(dialog::previewImage);
    double luma = meanLuma(image);
    double[][] grid = grid(image);
    facts.put("render", renderFacts(done, mark, clicked[0]));
    facts.put("meanLuma", round(luma, 3));
    facts.put("topThirdMeanLuma", round(bandLuma(image, 0, 1 / 3.0), 3));
    facts.put("bottomThirdMeanLuma", round(bandLuma(image, 2 / 3.0, 1), 3));
    facts.put("grid", grid);
    facts.put("speckles", ImageMetrics.isolatedBrightPixels(image));
    writeImage(image, name + ".png");
    Path folder = job.request.job();
    copy(folder.resolve("final.npz"), EVIDENCE.resolve(name + ".npz"));
    copy(folder.resolve(job.request.scene()), EVIDENCE.resolve(name + ".sh3d_render.json"));
    JsonNode render = JSON.readTree(folder.resolve(job.request.scene()).toFile());
    facts.put("ceilingLights", render.path("lights").path("ceiling").size());
    facts.put("packageExposure_EV", render.path("imagePipeline").path("exposure_EV").asDouble(Double.NaN));
    check(ticked == onEdt(() -> dialog.ceilingLightsBox().isSelected()), name + ": the box is "
        + (ticked ? "ticked" : "unticked"));
    check(!phases.isEmpty() && Status.LOADING.equals(phases.get(0)), name + ": the renderer reloads (first status "
        + "loading): " + phases);
    check(statuses.contains("loading") && !statuses.contains("reusing"), name + ": the dialog says 'Loading the "
        + "scene…', not 'Using the loaded home…': " + statuses);
    check(!done.sceneReused(), name + ": done.sceneReused is false");
    return facts;
  }

  private void stepG(Path file, String shaBefore, FileTime writtenBefore, long bytesBefore) throws Exception {
    if (log != null) {
      GpuPhotoDialog dialog = log.dialog;
      onEdt(() -> {
        dialog.closeButton().doClick();
        return null;
      });
      put("dialogDisposed", !onEdt(dialog::isDisplayable));
    }
    if (client != null) {
      OptionalLong running = client.pid();
      client.close();
      if (running.isPresent()) {
        assertGone(running.getAsLong(), threshold("TH-05") + STOP_SLACK_S);
      }
      put("rendererClosed", true);
    }
    String shaAfter = PackageCheck.sha256(file);
    FileTime writtenAfter = Files.getLastModifiedTime(file);
    long bytesAfter = Files.size(file);
    boolean modified = home != null && onEdt(home::isModified);
    put("sha256Before", shaBefore);
    put("sha256After", shaAfter);
    put("lastModifiedBefore", writtenBefore.toString());
    put("lastModifiedAfter", writtenAfter.toString());
    put("bytesBefore", bytesBefore);
    put("bytesAfter", bytesAfter);
    put("homeIsModified", modified);
    check(shaBefore.equals(shaAfter), "the home file's SHA-256 is unchanged");
    check(writtenBefore.equals(writtenAfter), "the home file's last-modified time is unchanged");
    check(bytesBefore == bytesAfter, "the home file's size is unchanged");
    check(!modified, "Home.isModified() is false");
  }

  // ---- the dialog ----

  /** Builds the dialog and its controller on the event thread as GPU Photo… does, then opens and shows them. */
  private ShownLog openDialog() throws Exception {
    JobFolders jobs = new JobFolders(jobsRoot, (int) CONFIG.tunable("client.keepJobs"));
    return onEdt(() -> {
      HomeController homeController = new HomeController(home, new DefaultUserPreferences(), new SwingViewFactory());
      GpuPhotoDialog built = new GpuPhotoDialog(null, home, homeController, CONFIG, LABELS);
      ShownLog shownLog = new ShownLog(built);
      GpuPhotoController controller = new GpuPhotoController(home, homeController.getVersion(), "wintest", renderer,
          WinTestKit.setup(renderer), SceneExporter::export, jobs, EventQueue::invokeLater, WinTestKit.WORKER,
          System::nanoTime, CONFIG, LABELS, shownLog);
      shownLog.controller = controller;
      built.attach(controller);
      controller.open();
      built.setVisible(true);
      return shownLog;
    });
  }

  /** Picks Standard and clicks Render, leaving the size as it is; returns the log's mark at the click. */
  private int clickRender(GpuPhotoDialog dialog, long[] clicked) throws Exception {
    return onEdt(() -> {
      dialog.qualityButton(PRESET).doClick();
      int at = log.states.size();
      clicked[0] = System.nanoTime();
      dialog.renderButton().doClick();
      return at;
    });
  }

  /** Moves the Brightness slider to {@code thirds} as a user does; returns the log's mark at the move. */
  private int slide(int thirds, long[] moved) throws Exception {
    return onEdt(() -> {
      int at = log.states.size();
      moved[0] = System.nanoTime();
      log.dialog.brightnessSlider().setValue(thirds);
      return at;
    });
  }

  /** Waits for the job started after {@code jobsBefore} to end with Render offered again; it must be Done. */
  private Done awaitDone(int jobsBefore, int mark) throws Exception {
    GpuPhotoDialog dialog = log.dialog;
    waitUntil("the render ends", JOB_LIMIT_S, () -> renderer.jobs.size() > jobsBefore
        && renderer.lastJob().outcome.isDone()
        && onEdt(() -> dialog.renderButton().isEnabled() && !dialog.stopButton().isEnabled()));
    JobOutcome outcome = renderer.lastJob().outcome.get();
    String status = onEdt(dialog::statusText);
    assertEquals(JobOutcome.Kind.DONE, outcome.kind(), "the job ended Done: " + outcome + " / " + status);
    assertFalse(outcome.done().stopped(), "the job ran to its halt");
    assertTrue(status.startsWith(text("GPU_PHOTO.done", "")), "the dialog says Done: " + status + " / "
        + onEdt(dialog::messageText));
    assertFalse(onEdt(dialog::messageShownAsError), "no error: " + onEdt(dialog::messageText));
    return outcome.done();
  }

  /**
   * Waits until every re-tone asked since {@code retonesBefore} is answered and an image shown after the last answer;
   * returns the state that showed it.
   */
  private Shown awaitRetoneShown(int mark, int retonesBefore) throws Exception {
    waitUntil("the re-toned image is shown", RETONE_WAIT_S, () -> {
      if (renderer.retones.size() <= retonesBefore) {
        return false;
      }
      long answered = 0;
      for (RetoneRecord retone : renderer.retones.subList(retonesBefore, renderer.retones.size())) {
        if (!retone.answer.isDone()) {
          return false;
        }
        answered = Math.max(answered, retone.answeredNanos);
      }
      Shown last = log.lastFresh(mark);
      return last != null && last.nanos > answered;
    });
    return log.lastFresh(mark);
  }

  private void requireFinal() {
    assertTrue(finalA != null, "step a's final image is needed (step a did not end)");
  }

  // ---- what the steps report ----

  private Map<String, Object> renderFacts(Done done, int mark, long clicked) {
    Map<String, Object> facts = new LinkedHashMap<String, Object>();
    JobRecorder job = renderer.lastJob();
    facts.put("job", job.request.job().getFileName().toString());
    facts.put("phases", job.phases());
    facts.put("dialogStatuses", log.kindsFrom(mark));
    facts.put("doneStatus", log.states.get(log.states.size() - 1).status);
    facts.put("total_s", round(seconds(clicked, job.finishedNanos), 3));
    facts.put("load_s", done.loadS());
    facts.put("render_s", done.renderS());
    facts.put("denoise_s", done.denoiseS());
    facts.put("samples", done.samples());
    facts.put("device", done.device());
    facts.put("sceneReused", done.sceneReused());
    facts.put("exposure_EV", done.exposureEv());
    facts.put("frames", job.frames.size());
    facts.put("notes", done.notes());
    return facts;
  }

  private Map<String, Object> retoneFacts(int from) throws Exception {
    Map<String, Object> facts = new LinkedHashMap<String, Object>();
    List<Map<String, Object>> each = new ArrayList<Map<String, Object>>();
    for (RetoneRecord retone : renderer.retones.subList(from, renderer.retones.size())) {
      Map<String, Object> one = new LinkedHashMap<String, Object>();
      one.put("asked_EV", retone.exposureEv);
      one.put("answer_s", retone.answer.isDone() ? round(seconds(retone.askedNanos, retone.answeredNanos), 3) : null);
      Toned toned = retone.answer.isDone() && !retone.answer.isCompletedExceptionally() ? retone.answer.get() : null;
      one.put("image", toned == null || toned.image() == null ? null : toned.image().getFileName().toString());
      one.put("toned_EV", toned == null ? null : toned.exposureEv());
      one.put("message", toned == null ? null : toned.message());
      each.add(one);
    }
    facts.put("count", each.size());
    facts.put("each", each);
    return facts;
  }

  private static Map<String, Object> previewFacts(Shown shown, double luma) {
    Map<String, Object> facts = new LinkedHashMap<String, Object>();
    facts.put("exposure_EV", shown.previewEv);
    facts.put("meanLuma", round(luma, 3));
    facts.put("samples", shown.samples);
    return facts;
  }

  /** The first frame of the job that came after {@code since} and carries {@code ev}; null if none. */
  private static Frame firstFrame(JobRecorder job, long since, double ev) {
    for (int i = 0; i < job.frames.size(); i++) {
      Frame frame = job.frames.get(i);
      if (job.frameNanos.get(i) > since && frame.exposureEv() != null && same(frame.exposureEv(), ev)) {
        return frame;
      }
    }
    return null;
  }

  private static long frameNanos(JobRecorder job, Frame frame) {
    return job.frameNanos.get(job.frames.indexOf(frame));
  }

  /** Each frame's seq and exposure_EV, in order. */
  private static List<String> exposuresOfFrames(JobRecorder job) {
    List<String> each = new ArrayList<String>();
    for (Frame frame : job.frames) {
      each.add(frame.seq() + ":" + frame.exposureEv());
    }
    return each;
  }

  private static String selectedPreset(GpuPhotoDialog dialog) {
    for (String preset : sh3dgpu.exporter.ExportOptions.PRESETS) {
      if (dialog.qualityButton(preset).isSelected()) {
        return preset;
      }
    }
    return null;
  }

  // ---- steps and checks ----

  private interface StepBody {
    void run() throws Exception;
  }

  /** Runs one step; a failure is recorded and the next step runs. Writes the metrics after it. */
  private void step(String name, StepBody body) throws Exception {
    current = new LinkedHashMap<String, Object>();
    current.put("pass", Boolean.FALSE);
    current.put("problems", new ArrayList<String>());
    steps.put(name, current);
    long started = System.nanoTime();
    try {
      body.run();
    } catch (Throwable failure) {   // a timeout or an assertion inside the step: recorded, the walk goes on
      problems(current).add("stopped: " + failure);
      failure.printStackTrace();
    }
    current.put("step_s", round(seconds(started), 3));
    current.put("pass", problems(current).isEmpty());
    System.out.println("checklist step " + name + ": " + (problems(current).isEmpty() ? "pass" : "FAIL "
        + problems(current)));
    Files.write(EVIDENCE.resolve("metrics.json"), JSON.writerWithDefaultPrettyPrinter().writeValueAsBytes(metrics));
  }

  private void check(boolean ok, String rule) {
    if (!ok) {
      problems(current).add(rule);
    }
  }

  private void put(String key, Object value) {
    current.put(key, value);
  }

  @SuppressWarnings("unchecked")
  private static List<Object> problems(Map<String, Object> step) {
    return (List<Object>) step.get("problems");
  }

  // ---- images ----

  /** The mean Rec. 709 luma of the image's 8-bit sRGB values (the encoded values), 0 to 255. */
  static double meanLuma(BufferedImage image) {
    return bandLuma(image, 0, 1);
  }

  /** The mean luma of the rows from {@code top} to {@code bottom}, fractions of the height. */
  static double bandLuma(BufferedImage image, double top, double bottom) {
    return regionLuma(image, 0, (int) Math.round(top * image.getHeight()), image.getWidth(),
        (int) Math.round(bottom * image.getHeight()));
  }

  /** The mean luma of the rectangle x0..x1 (exclusive), y0..y1 (exclusive). */
  static double regionLuma(BufferedImage image, int x0, int y0, int x1, int y1) {
    int width = x1 - x0;
    int[] row = new int[width];
    double sum = 0;
    for (int y = y0; y < y1; y++) {
      image.getRGB(x0, y, width, 1, row, 0, width);
      for (int rgb : row) {
        sum += LUMA[0] * (rgb >> 16 & 0xFF) + LUMA[1] * (rgb >> 8 & 0xFF) + LUMA[2] * (rgb & 0xFF);
      }
    }
    return sum / ((double) width * (y1 - y0));
  }

  /** The mean luma of each cell of a {@link #GRID} x {@link #GRID} grid, rows from the top. */
  static double[][] grid(BufferedImage image) {
    double[][] cells = new double[GRID][GRID];
    for (int row = 0; row < GRID; row++) {
      for (int column = 0; column < GRID; column++) {
        cells[row][column] = round(regionLuma(image, column * image.getWidth() / GRID,
            row * image.getHeight() / GRID, (column + 1) * image.getWidth() / GRID,
            (row + 1) * image.getHeight() / GRID), 3);
      }
    }
    return cells;
  }

  /** How two images differ: their sizes, the largest channel difference, the mean one, the pixels that differ. */
  static Map<String, Object> difference(BufferedImage a, BufferedImage b) {
    Map<String, Object> facts = new LinkedHashMap<String, Object>();
    boolean sameSize = a != null && b != null && a.getWidth() == b.getWidth() && a.getHeight() == b.getHeight();
    facts.put("sameSize", sameSize);
    if (!sameSize) {
      facts.put("sizes", (a == null ? "none" : a.getWidth() + "x" + a.getHeight()) + " / "
          + (b == null ? "none" : b.getWidth() + "x" + b.getHeight()));
      facts.put("maxChannelDiff", 255);
      facts.put("differingPixels", -1);
      return facts;
    }
    int width = a.getWidth();
    int[] rowA = new int[width];
    int[] rowB = new int[width];
    int max = 0;
    long sum = 0;
    long differing = 0;
    for (int y = 0; y < a.getHeight(); y++) {
      a.getRGB(0, y, width, 1, rowA, 0, width);
      b.getRGB(0, y, width, 1, rowB, 0, width);
      for (int x = 0; x < width; x++) {
        int pixelMax = 0;
        for (int shift = 0; shift <= 16; shift += 8) {
          int diff = Math.abs((rowA[x] >> shift & 0xFF) - (rowB[x] >> shift & 0xFF));
          sum += diff;
          pixelMax = Math.max(pixelMax, diff);
        }
        max = Math.max(max, pixelMax);
        if (pixelMax > 0) {
          differing++;
        }
      }
    }
    facts.put("maxChannelDiff", max);
    facts.put("meanChannelDiff", round(sum / (3.0 * width * a.getHeight()), 5));
    facts.put("differingPixels", differing);
    return facts;
  }

  private static void writeImage(BufferedImage image, String name) throws Exception {
    if (image != null) {
      ImageIO.write(image, "png", EVIDENCE.resolve(name).toFile());
    }
  }

  private static void copy(Path from, Path to) {
    try {
      Files.copy(from, to, StandardCopyOption.REPLACE_EXISTING);
    } catch (Exception missed) {
      System.out.println("could not copy " + from + ": " + missed);
    }
  }

  // ---- helpers ----

  /** The entry {@code id} of golden/local-scenes.json, staged into sunroom.golden. */
  private static JsonNode localEntry(String id) throws Exception {
    Path list = Paths.get(System.getProperty("sunroom.golden")).resolve("local-scenes.json");
    assertTrue(Files.isRegularFile(list), list + " is missing: golden/local-scenes.json names Suhayb's homes "
        + "(golden/README.md, Local homes)");
    for (JsonNode entry : JSON.readTree(list.toFile()).path("scenes")) {
      if (id.equals(entry.path("id").asText())) {
        return entry;
      }
    }
    throw new AssertionError("no " + id + " in " + list);
  }

  private static boolean same(double a, double b) {
    return Math.abs(a - b) < SAME_EV;
  }

  private static double round(double value, int decimals) {
    double scale = Math.pow(10, decimals);
    return Math.round(value * scale) / scale;
  }

  /** One state the controller showed through the dialog, without its image unless it is one of the latest. */
  private static final class Shown {
    final long nanos = System.nanoTime();
    final String status;
    final String samples;
    final boolean error;
    /** The exposure of the preview shown, EV, while a job runs (the frame's); NaN otherwise. */
    final double previewEv;
    /** True when this state showed a new image. */
    final boolean fresh;
    /** Its mean luma, for a new image; null otherwise. */
    final CompletableFuture<Double> luma;
    /** The new image, kept while it is one of the {@link #IMAGES_KEPT} latest; then null. */
    volatile BufferedImage image;

    Shown(ViewState state, double previewEv, boolean fresh) {
      this.status = state.statusLine();
      this.samples = state.samples();
      this.error = state.error();
      this.previewEv = previewEv;
      this.fresh = fresh;
      BufferedImage shown = state.image();
      this.image = fresh ? shown : null;
      this.luma = fresh ? CompletableFuture.supplyAsync(() -> meanLuma(shown), LUMA_WORKER) : null;
    }
  }

  /**
   * The dialog as the controller's view: each state is shown by the real dialog, then noted with the exposure of the
   * preview shown, read from the controller on the same event-thread call.
   */
  private static final class ShownLog implements GpuPhotoView {
    final GpuPhotoDialog dialog;
    volatile GpuPhotoController controller;
    final List<Shown> states = new CopyOnWriteArrayList<Shown>();
    private final Deque<Shown> withImages = new ArrayDeque<Shown>();
    private BufferedImage lastImage;

    ShownLog(GpuPhotoDialog dialog) {
      this.dialog = dialog;
    }

    @Override
    public void show(ViewState state) {
      dialog.show(state);
      BufferedImage image = state.image();
      boolean fresh = image != null && image != lastImage;
      if (image != null) {
        lastImage = image;
      }
      Shown shown = new Shown(state, controller != null ? controller.previewEv() : Double.NaN, fresh);
      if (fresh) {
        withImages.addLast(shown);
        while (withImages.size() > IMAGES_KEPT) {
          withImages.removeFirst().image = null;
        }
      }
      states.add(shown);
    }

    /** The first state from {@code from} on that showed a new image and passes {@code test}; null if none. */
    Shown fresh(int from, Predicate<Shown> test) {
      for (int i = from; i < states.size(); i++) {
        Shown shown = states.get(i);
        if (shown.fresh && test.test(shown)) {
          return shown;
        }
      }
      return null;
    }

    /** The last state from {@code from} on that showed a new image; null if none. */
    Shown lastFresh(int from) {
      for (int i = states.size() - 1; i >= from; i--) {
        if (states.get(i).fresh) {
          return states.get(i);
        }
      }
      return null;
    }

    /** The state that showed the image before {@code shown}'s. */
    Shown freshBefore(Shown shown) {
      for (int i = states.indexOf(shown) - 1; i >= 0; i--) {
        if (states.get(i).fresh) {
          return states.get(i);
        }
      }
      throw new AssertionError("no image was shown before");
    }

    /** The distinct status lines from {@code from} on, in order, consecutive repeats once. */
    List<String> statusesFrom(int from) {
      List<String> lines = new ArrayList<String>();
      for (int i = from; i < states.size(); i++) {
        String line = states.get(i).status;
        if (lines.isEmpty() || !lines.get(lines.size() - 1).equals(line)) {
          lines.add(line);
        }
      }
      return lines;
    }

    /** Whether every status line from {@code from} on is {@code line}. */
    boolean onlyStatusFrom(int from, String line) {
      for (int i = from; i < states.size(); i++) {
        if (!line.equals(states.get(i).status)) {
          return false;
        }
      }
      return true;
    }

    /**
     * What the status lines from {@code from} on say, in order, consecutive repeats once: exporting, loading,
     * reusing, preparing, rendering, done, or the line itself.
     */
    List<String> kindsFrom(int from) {
      List<String> kinds = new ArrayList<String>();
      for (String line : statusesFrom(from)) {
        String kind = kind(line);
        if (kinds.isEmpty() || !kinds.get(kinds.size() - 1).equals(kind)) {
          kinds.add(kind);
        }
      }
      return kinds;
    }

    private static String kind(String line) {
      String[][] prefixes = {{"exporting", text("GPU_PHOTO.exporting", "")}, {"loading", text("GPU_PHOTO.loading", "")},
          {"reusing", text("GPU_PHOTO.reusing", "")}, {"preparing", text("GPU_PHOTO.preparing", "")},
          {"rendering", text("GPU_PHOTO.rendering")}, {"done", text("GPU_PHOTO.done", "")}};
      for (String[] prefix : prefixes) {
        if (line.startsWith(prefix[1].trim())) {
          return prefix[0];
        }
      }
      return line;
    }
  }
}
