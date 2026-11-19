// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.compare;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assumptions.assumeTrue;
import static sh3dgpu.WinTestKit.OUT;
import static sh3dgpu.WinTestKit.onEdt;
import static sh3dgpu.WinTestKit.seconds;
import static sh3dgpu.WinTestKit.threshold;

import com.eteks.sweethome3d.io.HomeFileRecorder;
import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.Compass;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.ObserverCamera;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.awt.image.BufferedImage;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.StandardCopyOption;
import java.nio.file.attribute.FileTime;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Date;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.TimeZone;
import javax.imageio.ImageIO;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.MethodSource;
import sh3dgpu.WinTestKit;
import sh3dgpu.compare.ComparisonCases.Case;
import sh3dgpu.exporter.PackageCheck;

/**
 * SunFlow references and GPU comparison packages, made by script (UC-31, AC-11-3; Phase 2 Plan 2, Task 1). For every
 * case of {@link ComparisonCases#all} the home is read as SH3D reads it ({@link HomeFileRecorder}, its SHA-256 checked
 * against the case's), its snapshot clone is taken on the Swing event thread, the case's variant (night) and ceiling
 * setting are applied to that clone only, and then, from the clone:
 * <ul>
 *   <li>the SunFlow reference, unless it is cached: {@code <sunroom.compare>/sunflow/<name>.png} and a {@code .json}
 *       beside it (home, SHA-256, camera, lens, time, ceiling, seconds), {@code <name>} being
 *       {@link Case#referenceName}. Both files present is a cache hit, and nothing is rendered: delete them (or the
 *       whole {@code sunflow} folder) to render again;</li>
 *   <li>the GPU package in {@code sunroom.out/compare/<id>/} ({@code scene.glb}, {@code scene.sh3d_render.json}:
 *       preset {@code standard}, {@code imagePipeline.tonemap} {@code "auto"}), with {@code case.json} beside it, which
 *       names the case's SunFlow reference by absolute path for tools/compare.py (ruling R1).</li>
 * </ul>
 * Both images have the shape SH3D's photo panel gives the camera's lens ({@link ComparisonCases#imageShape}). The home
 * file's bytes must be the same afterwards: nothing here writes a home.
 *
 * <p>tools/windows_test.sh sets {@code sunroom.compare} to {@code %LOCALAPPDATA%\Sunroom\compare} (never the jobs
 * folder; another folder with {@code -Dsunroom.compare=...}), and copies {@code sunroom.out} back to
 * {@code plugin/build/windows-out/}, where tools/compare.py reads the packages. Run it as
 * {@code plugin/tools/windows_test.sh --select ComparisonWinTest --timeout 3600} once every reference is cached (then
 * a case is reading, export and checks: seconds). A reference not yet cached takes minutes: measured on 19 Nov 2026
 * at 1024 x 768 with other load on the machine, tiny-flat-35m2 742 s, example7 350 s, alps-hotel 139 s,
 * example7-night 247 s, rent-A9 272 s; the Modern Flat cases were not measured yet (Phase 0 suggests about an hour
 * each). So render missing references a few cases at a time, with a longer {@code --timeout}: a run that is killed
 * keeps the references it finished. {@code -Dsunroom.compare.cases=ID[,ID...]} runs only those cases (for example
 * {@code -Dsunroom.compare.cases=tiny-flat-35m2} while iterating); then {@link #aSecondRunUsesTheCache} runs only if
 * its case is among them.
 */
@Tag("slow")
class ComparisonWinTest {
  private static final Path GOLDEN = Paths.get(System.getProperty("sunroom.golden"));
  /** The comparison packages, which tools/compare.py reads from plugin/build/windows-out/compare/. */
  private static final Path PACKAGES = OUT.resolve("compare");
  private static final String CASES_PROPERTY = "sunroom.compare.cases";
  private static final String PRESET = "standard";
  private static final String TONEMAP = "auto";
  private static final String CASE_FILE = "case.json";
  /**
   * The bound on a second run of one case (ruling R6): a cache hit renders nothing, so the run is reading the home,
   * the export and the checks, a few seconds for {@link #CACHE_CASE}, while a SunFlow render takes minutes. A property
   * of this test, not a requirement threshold, so it is not in config/.
   */
  private static final double CACHED_RUN_MAX_S = 10;
  /** The smallest golden home (ruling R6). */
  private static final String CACHE_CASE = "tiny-flat-35m2";
  private static final ObjectMapper JSON = new ObjectMapper();

  /** The cases of this run: every case, or those {@code sunroom.compare.cases} names, in its order. */
  static List<Case> cases() throws IOException {
    List<Case> all = ComparisonCases.all(GOLDEN);
    String wanted = System.getProperty(CASES_PROPERTY, "").trim();
    if (wanted.isEmpty()) {
      return all;
    }
    List<Case> chosen = new ArrayList<Case>();
    for (String id : wanted.split(",")) {
      chosen.add(find(all, id.trim()));
    }
    return chosen;
  }

  @ParameterizedTest(name = "{0}")
  @MethodSource("cases")
  @Tag("UC-31")
  @Tag("AC-11-3")
  void UC_31_AC_11_3_everyCaseHasASunflowReferenceAndAGpuPackage(Case comparison) throws Exception {
    CaseRun run = run(comparison);

    BufferedImage image = ImageIO.read(run.png.toFile());
    assertNotNull(image, run.png + " is a PNG");
    assertEquals(run.shape[0] + " x " + run.shape[1], image.getWidth() + " x " + image.getHeight(),
        comparison.id() + ": the SunFlow image has the shape of its lens, " + run.lens);
    assertTrue(brightestChannel(image) > 0, comparison.id() + ": the SunFlow image is not black");

    assertEquals(Collections.emptyList(), PackageCheck.problems(run.folder), comparison.id());
    JsonNode render = PackageCheck.readJson(run.folder);
    assertEquals(run.shape[0], render.path("image").path("width").asInt(), comparison.id() + ": GPU image width");
    assertEquals(run.shape[1], render.path("image").path("height").asInt(), comparison.id() + ": GPU image height");
    assertEquals(PRESET, render.path("quality").path("preset").asText());
    assertEquals(TONEMAP, render.path("imagePipeline").path("tonemap").asText());

    JsonNode written = JSON.readTree(run.folder.resolve(CASE_FILE).toFile());
    assertEquals(comparison.id(), written.path("id").asText());
    assertEquals(comparison.ceiling(), written.path("ceiling").asText());
    assertEquals(run.png.toAbsolutePath().toString(), written.path("sunflowPng").asText());
    assertTrue(Files.isRegularFile(Paths.get(written.path("sunflowJson").asText())), "case.json names the .json");
  }

  @Test
  void aSecondRunUsesTheCache() throws Exception {
    List<Case> chosen = cases();
    assumeTrue(contains(chosen, CACHE_CASE), CACHE_CASE + " is not among " + CASES_PROPERTY);
    Case comparison = find(chosen, CACHE_CASE);
    CaseRun first = run(comparison);
    FileTime pngTime = Files.getLastModifiedTime(first.png);
    FileTime jsonTime = Files.getLastModifiedTime(first.json);

    long start = System.nanoTime();
    CaseRun second = run(comparison);
    double secondSeconds = seconds(start);
    System.out.println("compare " + CACHE_CASE + ": second run " + Math.round(secondSeconds * 100) / 100.0 + " s");

    assertTrue(second.cached, "the second run found the reference in the cache");
    assertTrue(secondSeconds < CACHED_RUN_MAX_S,
        "the second run took " + secondSeconds + " s, not under " + CACHED_RUN_MAX_S + " s");
    assertEquals(pngTime, Files.getLastModifiedTime(second.png), "the PNG was not written again");
    assertEquals(jsonTime, Files.getLastModifiedTime(second.json), "the .json was not written again");
  }

  // ---- one case ----

  /** What one run of a case made. */
  private static final class CaseRun {
    final Path png;
    final Path json;
    final boolean cached;
    final Path folder;
    final int[] shape;
    final String lens;

    CaseRun(Path png, Path json, boolean cached, Path folder, int[] shape, String lens) {
      this.png = png;
      this.json = json;
      this.cached = cached;
      this.folder = folder;
      this.shape = shape;
      this.lens = lens;
    }
  }

  /** What the reference's {@code .json} and the checks need of the clone, read on the event thread. */
  private static final class Shot {
    final Camera.Lens lens;
    final String camera;
    final long time;
    final String timeZone;
    final double sunElevation;

    Shot(Home clone) {
      Camera camera = clone.getCamera();
      Compass compass = clone.getCompass();
      this.lens = camera.getLens();
      this.camera = camera instanceof ObserverCamera ? "observer" : "top";
      this.time = camera.getTime();
      this.timeZone = compass.getTimeZone();
      // As SunFlow and the exporter place the sun (PhotoRenderer:522-523, SunSky)
      this.sunElevation = compass.getSunElevation(Camera.convertTimeToTimeZone(time, timeZone));
    }

    String lensName() {
      return lens.name().toLowerCase(Locale.ROOT);
    }

    /** The camera's time as SH3D stores it: the compass zone's wall clock, read in UTC (Camera:291-303). */
    String wallClock() {
      SimpleDateFormat format = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss", Locale.ROOT);
      format.setTimeZone(TimeZone.getTimeZone("UTC"));
      return format.format(new Date(time));
    }
  }

  /**
   * Runs one case: the home read and checked, the clone with the case's settings, the SunFlow reference (unless
   * cached), the GPU package and {@code case.json}; the home file unchanged.
   */
  private static CaseRun run(Case comparison) throws Exception {
    Path file = comparison.homeFile();
    assertTrue(Files.isRegularFile(file), comparison.id() + ": " + file
        + " is missing (golden homes: python3 golden/fetch.py; local homes: golden/local-scenes.json)");
    String sha256 = PackageCheck.sha256(file);
    assertEquals(comparison.sha256(), sha256, comparison.id() + ": " + file + " is not the home the case names");

    Home home = new HomeFileRecorder(0, false, null, false, true).readHome(file.toString());
    Home clone = WinTestKit.snapshot(home).home();
    Shot shot = onEdt(() -> {
      comparison.applyTo(clone);
      return new Shot(clone);
    });
    if (comparison.isNight()) {
      assertTrue(shot.sunElevation < threshold("TH-11"), comparison.id() + ": the sun is "
          + shot.sunElevation + " rad high at " + shot.wallClock() + " " + shot.timeZone + ", not below TH-11");
    }

    int[] shape = ComparisonCases.imageShape(shot.lens);
    String name = comparison.referenceName(shape[0], shape[1]);
    Path sunflow = compareRoot().resolve("sunflow");
    Path png = sunflow.resolve(name + ".png");
    Path json = sunflow.resolve(name + ".json");
    boolean cached = Files.isRegularFile(png) && Files.isRegularFile(json);
    double sunflowSeconds;
    if (cached) {
      sunflowSeconds = JSON.readTree(json.toFile()).path("seconds").asDouble();
    } else {
      Files.createDirectories(sunflow);
      long start = System.nanoTime();
      SunflowReference.render(clone, shape[0], shape[1], png);
      sunflowSeconds = Math.round(seconds(start) * 10) / 10.0;
      Map<String, Object> facts = new LinkedHashMap<String, Object>();
      facts.put("home", file.toAbsolutePath().toString());
      facts.put("sha256", sha256);
      facts.put("camera", shot.camera);
      facts.put("lens", shot.lensName());
      facts.put("time", shot.wallClock());
      facts.put("timeZone", shot.timeZone);
      facts.put("ceiling", comparison.ceiling());
      facts.put("seconds", sunflowSeconds);
      writeThroughTemporary(json, JSON.writerWithDefaultPrettyPrinter().writeValueAsBytes(facts));
    }

    Path folder = PACKAGES.resolve(comparison.id());
    WinTestKit.export(clone, folder, shape[0], shape[1], PRESET);
    if (comparison.isNight()) {
      assertFalse(PackageCheck.readJson(folder).path("environment").path("sun").path("enabled").asBoolean(true),
          comparison.id() + ": the night package exports sun.enabled false");
    }
    Map<String, Object> written = new LinkedHashMap<String, Object>();
    written.put("id", comparison.id());
    written.put("variant", comparison.variant());
    written.put("ceiling", comparison.ceiling());
    written.put("width", shape[0]);
    written.put("height", shape[1]);
    written.put("lens", shot.lensName());
    written.put("homeSha256", sha256);
    written.put("sunflowPng", png.toAbsolutePath().toString());
    written.put("sunflowJson", json.toAbsolutePath().toString());
    Files.write(folder.resolve(CASE_FILE), JSON.writerWithDefaultPrettyPrinter().writeValueAsBytes(written));

    assertEquals(sha256, PackageCheck.sha256(file), comparison.id() + ": the home file's bytes are unchanged");
    System.out.println("compare " + comparison.id() + ": SunFlow " + sunflowSeconds + " s"
        + (cached ? " (cached)" : "") + ", " + png + "; package " + folder);
    return new CaseRun(png, json, cached, folder, shape, shot.lensName());
  }

  // ---- helpers ----

  /** {@code sunroom.compare}, which tools/windows_test.sh sets. */
  private static Path compareRoot() {
    String root = System.getProperty("sunroom.compare");
    assertNotNull(root, "sunroom.compare is not set: run tools/windows_test.sh");
    return Paths.get(root);
  }

  private static Case find(List<Case> cases, String id) {
    for (Case comparison : cases) {
      if (comparison.id().equals(id)) {
        return comparison;
      }
    }
    throw new AssertionError("no comparison case " + id + " among " + cases);
  }

  private static boolean contains(List<Case> cases, String id) {
    for (Case comparison : cases) {
      if (comparison.id().equals(id)) {
        return true;
      }
    }
    return false;
  }

  /** Writes {@code bytes} to a temporary file beside {@code target}, then moves it into place in one step. */
  private static void writeThroughTemporary(Path target, byte[] bytes) throws IOException {
    Path temporary = Files.createTempFile(target.getParent(), target.getFileName().toString(), ".tmp");
    try {
      Files.write(temporary, bytes);
      Files.move(temporary, target, StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
    } finally {
      Files.deleteIfExists(temporary);
    }
  }

  /** The brightest channel value of the image, 0 to 255 (0: black). */
  private static int brightestChannel(BufferedImage image) {
    int brightest = 0;
    for (int y = 0; y < image.getHeight(); y++) {
      for (int x = 0; x < image.getWidth(); x++) {
        int rgb = image.getRGB(x, y);
        brightest = Math.max(brightest, Math.max((rgb >> 16) & 0xFF, Math.max((rgb >> 8) & 0xFF, rgb & 0xFF)));
      }
    }
    return brightest;
  }
}
