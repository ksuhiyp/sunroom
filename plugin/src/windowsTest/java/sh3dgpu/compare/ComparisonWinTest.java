// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.compare;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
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
import com.eteks.sweethome3d.j3d.AbstractPhotoRenderer;
import com.eteks.sweethome3d.j3d.ModelManager;
import com.eteks.sweethome3d.j3d.TextureManager;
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
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.MethodSource;
import sh3dgpu.WinTestKit;
import sh3dgpu.compare.ComparisonCases.Case;
import sh3dgpu.compare.ComparisonCases.SavedCamera;
import sh3dgpu.compare.ReferenceRenderer.Engine;
import sh3dgpu.exporter.ExportConfig;
import sh3dgpu.exporter.PackageCheck;

/**
 * SunFlow references and GPU comparison packages, made by script (UC-31, AC-11-3; Phase 2 Plan 2, Task 1). For every
 * case of {@link ComparisonCases#all} the home is read as SH3D reads it ({@link HomeFileRecorder}, its SHA-256 checked
 * against the case's), its snapshot clone is taken on the Swing event thread, the case's variant (night) and ceiling
 * setting are applied to that clone only (a lamp case's {@link ComparisonCases.View} first, the variant after it), and
 * then, from the clone:
 * <ul>
 *   <li>the SunFlow reference, unless it is cached: {@code <sunroom.compare>/sunflow/<name>.png} and a {@code .json}
 *       beside it (home, SHA-256, camera, lens, time, ceiling, seconds, quality, samplesPerPixel, threads),
 *       {@code <name>} being {@link Case#referenceName}. {@code samplesPerPixel} is SH3D's configured anti-aliasing
 *       minimum for the lens (0 meaning anti-aliasing off), not a count of samples taken, and null for SunFlow;
 *       {@code threads} is the machine's. Both files present is a cache hit, and nothing is rendered: delete them (or
 *       the whole {@code sunflow} folder) to render again;</li>
 *   <li>YafaRay's reference the same way under {@code <sunroom.compare>/yafaray/} (Plan 3, spec §5.5; comparison only):
 *       {@code case.json} names it as {@code yafarayPng}, or says in {@code yafarayNote} why YafaRay could not render
 *       the case, which never fails it, except a README case;</li>
 *   <li>the GPU package in {@code sunroom.out/compare/<id>/} ({@code scene.glb}, {@code scene.sh3d_render.json}:
 *       preset {@code standard}, {@code imagePipeline.tonemap} {@code "auto"}), with {@code case.json} beside it, which
 *       names the case's SunFlow reference by absolute path for tools/compare.py (ruling R1).</li>
 * </ul>
 * Both images have the shape SH3D's photo panel gives the camera's lens ({@link ComparisonCases#imageShape}). The GPU
 * package has the clone's ceiling setting, as GPU Photo's Ceiling lights box starts from it (ceiling light colour > 0,
 * PhotoPanel:440). The home file's bytes must be the same afterwards: nothing here writes a home.
 *
 * <p>With {@code -Dsunroom.calibration=true} the cases are the calibration homes of contract §8 instead
 * ({@link ComparisonCases#calibration}, built in code and saved under {@code <sunroom.compare>/calib/}), and each
 * package folder also gets {@code patches.json} ({@link CalibrationScenes#patchesJson}) for
 * {@code tools/compare.py --calibration}; the package's lights are checked against the home's (AC-11-3, AC-19-1).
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
 * its case is among them. {@code -Dsunroom.compare.noSunflow=ID[,ID...]} exports those cases without a SunFlow render
 * ({@code case.json}'s {@code sunflowNote} says so; YafaRay and the package as before): the gate goes on without a
 * reference SunFlow cannot finish (BL-006, Phase 2 Plan 8 spec section 6.5 item 5).
 *
 * <p>{@code -Dsunroom.compare.exportOverrides=KEY=VALUE[,KEY=VALUE...]} (BL-135, ruling R9) runs the exporter with those
 * tunables of {@code config/tunables.json} at those values, for packages that show a setting at its default (for
 * example {@code roughnessFloor=0}, which the exporter applies to every material); {@code case.json} then has
 * {@code exportOverrides}. An unknown key or a value that is no number fails the run before any export.
 *
 * <p>With {@code -Dsunroom.compare.review=true} the cases are {@link ComparisonCases#review}: the review homes of Phase 2
 * Plan 9 (BL-135), each by day and by night from its own camera and from the second view ({@link ReviewView}), exported
 * with no SunFlow and no YafaRay render ({@code case.json}'s {@code sunflowNote} and {@code yafarayNote} say
 * {@link #REVIEW_NOTE}; {@code compare.py} renders a case with no reference as usual). A second-view case's
 * {@code case.json} also has a {@code view} block: the rule, the room and the camera it chose.
 *
 * <p>With {@code -Dsunroom.compare.readme=true} the cases are {@link ComparisonCases#readme}: the README's comparison of
 * YafaRay and Sunroom, four gallery homes from one saved camera each, by day and by night, at 1920 x 1080 for both engines
 * (the case's {@link Case#size}, not its lens's shape). {@code -Dsunroom.compare.readme.quality} picks the pass:
 * {@code high} (the default) is the package at preset {@code high} and YafaRay at {@code HIGH}; {@code low}, for
 * checking the views quickly, the package at preset {@code draft} and YafaRay at {@code LOW}; any other value fails the
 * run. No SunFlow is rendered ({@code sunflowNote} {@link #README_NOTE}), and unlike every other case a README case fails
 * when YafaRay cannot render it. Such a case's
 * {@code case.json} has a {@code camera} block: the saved camera's label, its kind, place, angles and lens, its own
 * time and the time rendered, which rule gave it and the sun's elevation then.
 *
 * <p>With {@code -Dsunroom.compare.readme=candidates} the cases are {@link ComparisonCases#candidates}: for each README
 * home one case for each camera its file saves, at 640 x 360 with the package at preset {@code draft}, exported with no
 * SunFlow and no YafaRay render ({@code sunflowNote} and {@code yafarayNote} say {@link #CANDIDATE_NOTE}), each with its
 * {@code camera} block, so that Suhayb can pick the README's camera of each home from their Draft renders.
 */
@Tag("slow")
class ComparisonWinTest {
  private static final Path GOLDEN = Paths.get(System.getProperty("sunroom.golden"));
  /** The comparison packages, which tools/compare.py reads from plugin/build/windows-out/compare/. */
  private static final Path PACKAGES = OUT.resolve("compare");
  private static final String CASES_PROPERTY = "sunroom.compare.cases";
  /** The cases exported without a SunFlow reference (BL-006). */
  private static final String NO_SUNFLOW_PROPERTY = "sunroom.compare.noSunflow";
  static final String NO_SUNFLOW_NOTE = "no SunFlow reference (sunroom.compare.noSunflow)";
  /** {@code true}: the calibration homes instead of the golden and local ones. */
  private static final String CALIBRATION_PROPERTY = "sunroom.calibration";
  /** {@code true}: the review homes (BL-135), exported with no reference render. */
  private static final String REVIEW_PROPERTY = "sunroom.compare.review";
  static final String REVIEW_NOTE = "review home: no reference (sunroom.compare.review)";
  /**
   * {@code true}: the README's comparison ({@link ComparisonCases#readme}); {@code candidates}: the candidate views its
   * cameras are picked from ({@link ComparisonCases#candidates}).
   */
  private static final String README_PROPERTY = "sunroom.compare.readme";
  private static final String README_CANDIDATES = "candidates";
  /** The README pass: {@code high} (the default) or {@code low}; read only with {@code sunroom.compare.readme=true}. */
  private static final String README_QUALITY_PROPERTY = "sunroom.compare.readme.quality";
  static final String README_NOTE = "README case: YafaRay, no SunFlow reference (sunroom.compare.readme)";
  static final String CANDIDATE_NOTE = "point-of-view candidate: no reference (sunroom.compare.readme=candidates)";
  /**
   * {@code KEY=VALUE[,KEY=VALUE...]} (ASCII): tunables of {@code config/tunables.json}, such as {@code roughnessFloor=0},
   * that the exporter runs with at these values instead of the packed ones, for a package that shows a setting at its
   * default (BL-135, ruling R9: the roughness floor is applied by the exporter, so only a re-export can turn it off).
   * {@code case.json} records them as {@code exportOverrides}; without the property it has no such field.
   */
  private static final String EXPORT_OVERRIDES_PROPERTY = "sunroom.compare.exportOverrides";
  /**
   * Tunables {@code LightUnits} and {@code CeilingLights} read once and statically: an overridden config does not reach
   * them, so naming one would change nothing and look as if it had.
   */
  private static final String[] STATIC_TUNABLES = {"lightUnits.", "ceilingLight."};
  /** The {@code view} block of a second-view case's {@code case.json}. */
  private static final String VIEW_BLOCK = "view";
  /** The {@code camera} block of a saved-camera case's {@code case.json} (a README case). */
  private static final String CAMERA_BLOCK = "camera";
  /** The field of {@code case.json} that records {@code -Dsunroom.compare.exportOverrides}, when it was given. */
  static final String EXPORT_OVERRIDES_FIELD = "exportOverrides";
  private static final String PATCHES_FILE = "patches.json";
  /** Relative tolerance on a light's watts and colour in the package (float32 in the exporter). */
  private static final double LIGHT_TOLERANCE = 1e-4;
  private static final String TONEMAP = "auto";
  private static final String CASE_FILE = "case.json";
  /** The low-sun, dusk and twilight packages export the sun within this of its target elevation (Plan 3 Task 10). */
  private static final double SUN_ELEVATION_TOLERANCE_DEG = 1;
  /** A lamp case's exported camera is at its view within a millimetre ... */
  private static final double VIEW_POSITION_TOLERANCE_M = 0.001;
  /** ... and looks along its view's direction within a tenth of a degree. */
  private static final double VIEW_FORWARD_TOLERANCE_DEG = 0.1;
  /**
   * The bound on a second run of one case (ruling R6): a cache hit renders nothing, so the run is reading the home,
   * the export and the checks, a few seconds for {@link #CACHE_CASE}, while a SunFlow render takes minutes. A property
   * of this test, not a requirement threshold, so it is not in config/.
   */
  private static final double CACHED_RUN_MAX_S = 10;
  /** The smallest golden home (ruling R6). */
  private static final String CACHE_CASE = "tiny-flat-35m2";
  private static final ObjectMapper JSON = new ObjectMapper();

  /** Whether this run is of the review homes ({@code -Dsunroom.compare.review=true}): no reference is rendered. */
  static boolean review() {
    return Boolean.getBoolean(REVIEW_PROPERTY);
  }

  /**
   * {@code -Dsunroom.compare.readme}: {@code true}, {@code candidates}, or null without it.
   *
   * @throws IllegalArgumentException for another value, so a mistyped one is not read as no README run
   */
  static String readmeMode() {
    String mode = System.getProperty(README_PROPERTY, "").trim();
    if (mode.isEmpty()) {
      return null;
    }
    if (!"true".equals(mode) && !README_CANDIDATES.equals(mode)) {
      throw new IllegalArgumentException(README_PROPERTY + "=" + mode + ": the value is true or " + README_CANDIDATES);
    }
    return mode;
  }

  /**
   * Whether {@code -Dsunroom.compare.readme.quality} asks for the quick pass: true for {@code low}, false for
   * {@code high} or nothing.
   *
   * @throws IllegalArgumentException for another value
   */
  static boolean readmeLow(String quality) {
    String value = quality == null ? "" : quality.trim();
    if (value.isEmpty() || "high".equals(value)) {
      return false;
    }
    if ("low".equals(value)) {
      return true;
    }
    throw new IllegalArgumentException(README_QUALITY_PROPERTY + "=" + value + ": the value is high or low");
  }

  /** Whether this run is of the README's comparison ({@code -Dsunroom.compare.readme=true}): no SunFlow. */
  static boolean readme() {
    return "true".equals(readmeMode());
  }

  /**
   * Whether this run is of the README's candidate views ({@code -Dsunroom.compare.readme=candidates}): no reference is
   * rendered.
   */
  static boolean candidates() {
    return README_CANDIDATES.equals(readmeMode());
  }

  /**
   * The export overrides {@code spec} names, in its order ({@code KEY=VALUE[,KEY=VALUE...]}; an empty spec names none).
   * {@link IllegalArgumentException} for a pair without a key or a value, a key named twice or one that static code
   * reads, and {@link IllegalStateException} naming the key for one that is no tunable or a value that is no number
   * ({@link ExportConfig#withOverrides}).
   */
  static Map<String, String> exportOverrides(String spec) {
    Map<String, String> overrides = new LinkedHashMap<String, String>();
    for (String pair : spec.split(",")) {
      pair = pair.trim();
      if (pair.isEmpty()) {
        continue;
      }
      int equals = pair.indexOf('=');
      if (equals <= 0 || equals == pair.length() - 1) {
        throw new IllegalArgumentException(EXPORT_OVERRIDES_PROPERTY + ": '" + pair + "' is not KEY=VALUE");
      }
      String key = pair.substring(0, equals).trim();
      for (String prefix : STATIC_TUNABLES) {
        if (key.startsWith(prefix)) {
          throw new IllegalArgumentException(EXPORT_OVERRIDES_PROPERTY + ": " + key + " is read by static code, which an "
              + "overridden config does not reach: it cannot be overridden here");
        }
      }
      if (overrides.put(key, pair.substring(equals + 1).trim()) != null) {
        throw new IllegalArgumentException(EXPORT_OVERRIDES_PROPERTY + ": " + key + " is named twice");
      }
    }
    WinTestKit.CONFIG.withOverrides(overrides);   // an unknown key or a value that is no number fails here, key named
    return overrides;
  }

  /** The overrides of {@code -Dsunroom.compare.exportOverrides}; none without it. */
  static Map<String, String> exportOverrides() {
    return exportOverrides(System.getProperty(EXPORT_OVERRIDES_PROPERTY, ""));
  }

  /** Whether {@code sunroom.compare.noSunflow} names the case: it is exported without a SunFlow reference (BL-006). */
  static boolean noSunflow(String id) {
    for (String named : System.getProperty(NO_SUNFLOW_PROPERTY, "").split(",")) {
      if (named.trim().equals(id)) {
        return true;
      }
    }
    return false;
  }

  /**
   * The message of a home whose bytes are no longer those its case names (BL-006): the file, both hashes and how to
   * register the current version and render its references.
   */
  static String hashMessage(String id, Path file, String expected, String actual) {
    return id + ": " + file + " has changed: the case names sha256 " + expected + ", the file has " + actual
        + ". Freeze the current file and register it: render-core/.venv/bin/python plugin/tools/freeze_home.py freeze \""
        + file + "\" --id " + id + "; then render its references alone: plugin/tools/windows_test.sh --select"
        + " ComparisonWinTest --timeout 14400 -Dsunroom.compare.cases=" + id;
  }

  /** The cases of this run: every case, or those {@code sunroom.compare.cases} names, in its order. */
  static List<Case> cases() throws IOException {
    List<String> sets = new ArrayList<String>();
    for (String property : new String[] {REVIEW_PROPERTY, CALIBRATION_PROPERTY}) {
      if (Boolean.getBoolean(property)) {
        sets.add(property);
      }
    }
    if (readmeMode() != null) {
      sets.add(README_PROPERTY);
    }
    if (sets.size() > 1) {
      throw new IllegalStateException(String.join(" and ", sets) + " are other sets of cases: name one");
    }
    exportOverrides();   // a bad override fails the run now, before any export
    List<Case> all = Boolean.getBoolean(CALIBRATION_PROPERTY)
        ? ComparisonCases.calibration(compareRoot().resolve("calib"), GOLDEN)
        : review() ? ComparisonCases.review(GOLDEN)
        : readme() ? ComparisonCases.readme(GOLDEN, readmeLow(System.getProperty(README_QUALITY_PROPERTY)))
        : candidates() ? ComparisonCases.candidates(GOLDEN) : ComparisonCases.all(GOLDEN);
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
  @Tag("AC-19-1")
  void UC_31_AC_11_3_AC_19_1_everyCaseHasASunflowReferenceAndAGpuPackage(Case comparison) throws Exception {
    CaseRun run = run(comparison);

    if (run.png != null) {
      BufferedImage image = ImageIO.read(run.png.toFile());
      assertNotNull(image, run.png + " is a PNG");
      assertEquals(run.shape[0] + " x " + run.shape[1], image.getWidth() + " x " + image.getHeight(),
          comparison.id() + ": the SunFlow image has the shape of its lens, " + run.lens);
      assertTrue(brightestChannel(image) > 0, comparison.id() + ": the SunFlow image is not black");
    }

    assertEquals(Collections.emptyList(), PackageCheck.problems(run.folder), comparison.id());
    JsonNode render = PackageCheck.readJson(run.folder);
    assertEquals(run.shape[0], render.path("image").path("width").asInt(), comparison.id() + ": GPU image width");
    assertEquals(run.shape[1], render.path("image").path("height").asInt(), comparison.id() + ": GPU image height");
    assertEquals(comparison.preset(), render.path("quality").path("preset").asText(), comparison.id() + ": preset");
    assertEquals(TONEMAP, render.path("imagePipeline").path("tonemap").asText());

    JsonNode written = JSON.readTree(run.folder.resolve(CASE_FILE).toFile());
    assertEquals(comparison.id(), written.path("id").asText());
    assertEquals(comparison.ceiling(), written.path("ceiling").asText());
    if (run.png == null) {
      assertTrue(review() || candidates() || readme() || noSunflow(comparison.id()),
          comparison.id() + ": only a noSunflow, a review, a README or a candidate case has no SunFlow image");
      assertTrue(written.path("sunflowPng").isNull(), comparison.id() + ": no sunflowPng");
      assertEquals(review() ? REVIEW_NOTE : candidates() ? CANDIDATE_NOTE : readme() ? README_NOTE : NO_SUNFLOW_NOTE,
          written.path("sunflowNote").asText(), comparison.id() + ": sunflowNote");
    } else {
      assertFalse(review() || candidates() || readme(),
          comparison.id() + ": a review, candidate or README case renders no SunFlow reference");
      assertEquals(run.png.toAbsolutePath().toString(), written.path("sunflowPng").asText());
      assertTrue(Files.isRegularFile(Paths.get(written.path("sunflowJson").asText())), "case.json names the .json");
    }
    assertTrue(written.has("yafarayPng") && written.has("yafarayNote"), "case.json says YafaRay's image or why not");
    assertTrue(written.path("yafarayPng").isNull() != written.path("yafarayNote").isNull(),
        comparison.id() + ": either YafaRay's image or why not, " + written);
    if (review() || candidates()) {
      assertTrue(written.path("yafarayPng").isNull(),
          comparison.id() + ": a review or candidate case renders no YafaRay reference");
      assertEquals(review() ? REVIEW_NOTE : CANDIDATE_NOTE, written.path("yafarayNote").asText(),
          comparison.id() + ": yafarayNote");
    } else if (readme()) {
      Path yafarayPng = Paths.get(written.path("yafarayPng").asText());
      assertTrue(Files.isRegularFile(yafarayPng), comparison.id() + ": a README case has YafaRay's image");
      BufferedImage yafaray = ImageIO.read(yafarayPng.toFile());
      assertNotNull(yafaray, yafarayPng + " is a PNG");
      assertEquals(run.shape[0] + " x " + run.shape[1], yafaray.getWidth() + " x " + yafaray.getHeight(),
          comparison.id() + ": the YafaRay image has the case's size");
      assertTrue(brightestChannel(yafaray) > 0, comparison.id() + ": the YafaRay image is not black");
    }
    assertEquals(written.path("yafarayPng").isNull(), written.path("yafarayJson").isNull(),
        comparison.id() + ": case.json names YafaRay's facts with its image");
    assertTrue(written.path("export_s").isNumber(), comparison.id() + ": export_s");
    assertEquals(!exportOverrides().isEmpty(), written.has(EXPORT_OVERRIDES_FIELD),
        comparison.id() + ": case.json records exportOverrides when the run was given some, and only then");
    for (Map.Entry<String, String> override : exportOverrides().entrySet()) {
      assertEquals(Double.parseDouble(override.getValue()),
          written.path(EXPORT_OVERRIDES_FIELD).path(override.getKey()).asDouble(Double.NaN), 0,
          comparison.id() + ": exportOverrides." + override.getKey());
    }
    assertEquals(comparison.isSecondView(), written.has(VIEW_BLOCK),
        comparison.id() + ": case.json has a view block for a second view and for no other case");
    if (comparison.isSecondView()) {
      assertSecondViewBlock(comparison, written.path(VIEW_BLOCK), render.path("camera"));
    }
    assertEquals(comparison.savedCamera() != null, written.has(CAMERA_BLOCK),
        comparison.id() + ": case.json has a camera block for a saved camera and for no other case");
    if (comparison.size() != null) {
      assertArrayEquals(comparison.size(), run.shape, comparison.id() + ": the case's own size, for both engines");
    }
    assertEquals(run.ceilingOn, render.path("lights").path("ceiling").size() > 0,
        comparison.id() + ": ceiling lights in the package as the clone's ceiling setting says");
    if (comparison.calibration() != null) {
      assertTrue(Files.isRegularFile(run.folder.resolve(PATCHES_FILE)), comparison.id() + ": " + PATCHES_FILE);
      assertCalibrationLights(comparison.calibration(), run.folder, render);
    }
  }

  /**
   * Lets go of the 3D models and textures of the case just run. SH3D's ModelManager and TextureManager keep every model
   * and texture they load for the whole session (vendor j3d/ModelManager.java:294, TextureManager.java:93 clear them),
   * so the nine cases of 21 Nov 2026, rent-A9's scene among them, and this class's two more exports of
   * {@link #CACHE_CASE} filled the 2 GB heap of SH3D's launcher options; SunFlow also ran out rendering a ninth
   * reference after eight exports. The next case loads its own models again; both managers start their loaders anew.
   */
  @AfterEach
  void forgetTheLoadedModels() {
    ModelManager.getInstance().clear();
    TextureManager.getInstance().clear();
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
    final boolean ceilingOn;

    CaseRun(Path png, Path json, boolean cached, Path folder, int[] shape, String lens, boolean ceilingOn) {
      this.png = png;
      this.json = json;
      this.cached = cached;
      this.folder = folder;
      this.shape = shape;
      this.lens = lens;
      this.ceilingOn = ceilingOn;
    }
  }

  /** What the reference's {@code .json} and the checks need of the clone, read on the event thread. */
  private static final class Shot {
    final Camera.Lens lens;
    final String camera;
    final long time;
    final String timeZone;
    final double sunElevation;
    /** The clone's ceiling setting, as GPU Photo's Ceiling lights box starts from it (PhotoPanel:440). */
    final boolean ceilingOn;
    /** A copy of the clone's camera, for the patches' projection off the event thread. */
    final Camera view;
    /** The view the case put the camera at (its own, or a second view's found on the clone), or null. */
    final ComparisonCases.View applied;
    /** A saved-camera case's camera time as the home saves it, before the case's variant; null for other cases. */
    final Long ownTime;
    /** The sun's elevation in degrees at {@link #ownTime}, or NaN without it. */
    final double ownSunElevationDeg;

    Shot(Home clone, ComparisonCases.View applied, Long ownTime) {
      this.applied = applied;
      this.ownTime = ownTime;
      this.ownSunElevationDeg = ownTime == null ? Double.NaN : ComparisonCases.sunElevationDeg(clone, ownTime);
      Camera camera = clone.getCamera();
      Compass compass = clone.getCompass();
      this.ceilingOn = clone.getEnvironment().getCeillingLightColor() > 0;
      this.view = camera.clone();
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
      return wallClockOf(time);
    }

    /** {@code time}, a camera time, as {@link #wallClock} writes it. */
    static String wallClockOf(long time) {
      SimpleDateFormat format = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss", Locale.ROOT);
      format.setTimeZone(TimeZone.getTimeZone("UTC"));
      return format.format(new Date(time));
    }

    /** The view of the camera rendered: its place, angles, field of view and lens. */
    ComparisonCases.View cameraView() {
      return new ComparisonCases.View(view.getX(), view.getY(), view.getZ(), view.getYaw(), view.getPitch(),
          view.getFieldOfView(), lens);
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
    assertEquals(comparison.sha256(), sha256, hashMessage(comparison.id(), file, comparison.sha256(), sha256));

    Home home = new HomeFileRecorder(0, false, null, false, true).readHome(file.toString());
    Home clone = WinTestKit.snapshot(home).home();
    Shot shot = onEdt(() -> {
      SavedCamera saved = comparison.savedCamera();
      Long ownTime = saved == null || saved.label() == null ? null : saved.find(clone).getTime();
      return new Shot(clone, comparison.applyTo(clone), ownTime);
    });
    if (comparison.isNight()) {
      assertTrue(shot.sunElevation < threshold("TH-11"), comparison.id() + ": the sun is "
          + shot.sunElevation + " rad high at " + shot.wallClock() + " " + shot.timeZone + ", not below TH-11");
    }

    if (shot.applied != null) {
      assertEquals("observer", shot.camera, comparison.id() + ": a lamp case renders from the observer camera");
    }
    assertEquals(comparison.isSecondView() || comparison.view() != null, shot.applied != null,
        comparison.id() + ": a view was applied for a case with a view or a second view, and for no other");
    int[] shape = comparison.size() != null ? comparison.size() : ComparisonCases.imageShape(shot.lens);
    if (comparison.size() != null) {
      assertTrue(shot.lens == Camera.Lens.PINHOLE || shot.lens == Camera.Lens.NORMAL, comparison.id() + ": a "
          + shape[0] + " x " + shape[1] + " image needs the Default or the Depth of field lens; the camera's is "
          + shot.lensName());
    }
    Reference sunflow = review() ? new Reference(null, null, false, 0, REVIEW_NOTE)
        : candidates() ? new Reference(null, null, false, 0, CANDIDATE_NOTE)
        : readme() ? new Reference(null, null, false, 0, README_NOTE)
        : noSunflow(comparison.id()) ? new Reference(null, null, false, 0, NO_SUNFLOW_NOTE)
        : reference(Engine.SUNFLOW, comparison, clone, shape, shot, file, sha256);
    // YafaRay never fails a case (spec §5.5): what stops it becomes case.json's yafarayNote; but a README case is
    // useless without it, so there it fails
    Reference yafaray;
    if (review()) {
      yafaray = new Reference(null, null, false, 0, REVIEW_NOTE);
    } else if (candidates()) {
      yafaray = new Reference(null, null, false, 0, CANDIDATE_NOTE);
    } else {
      try {
        yafaray = reference(Engine.YAFARAY, comparison, clone, shape, shot, file, sha256);
      } catch (Exception | LinkageError | OutOfMemoryError error) {
        if (readme()) {
          throw new AssertionError(comparison.id() + ": YafaRay could not render: " + ReferenceRenderer.note(error),
              error);
        }
        yafaray = new Reference(null, null, false, 0, ReferenceRenderer.note(error));
      }
    }
    Path png = sunflow.png;
    Path json = sunflow.json;
    boolean cached = sunflow.cached;
    double sunflowSeconds = sunflow.seconds;

    Path folder = PACKAGES.resolve(comparison.id());
    Map<String, String> overrides = exportOverrides();
    ExportConfig config = overrides.isEmpty() ? WinTestKit.CONFIG : WinTestKit.CONFIG.withOverrides(overrides);
    long exportStart = System.nanoTime();
    WinTestKit.export(clone, folder, shape[0], shape[1], comparison.preset(), shot.ceilingOn, config);
    double exportSeconds = Math.round(seconds(exportStart) * 10) / 10.0;
    if (comparison.isNight()) {
      assertFalse(PackageCheck.readJson(folder).path("environment").path("sun").path("enabled").asBoolean(true),
          comparison.id() + ": the night package exports sun.enabled false");
    }
    boolean lowSun = ComparisonCases.LOW_SUN.equals(comparison.variant());
    boolean twilight = ComparisonCases.TWILIGHT.equals(comparison.variant());
    if (lowSun || twilight || ComparisonCases.DUSK.equals(comparison.variant())) {
      // twilight: below the horizon, but sin(-2 degrees) is above TH-11, so the sun is on (Plan 6 spec §6.8)
      JsonNode sun = PackageCheck.readJson(folder).path("environment").path("sun");
      assertTrue(sun.path("enabled").asBoolean(false), comparison.id() + ": the sun is on");
      assertEquals(lowSun ? ComparisonCases.LOW_SUN_ELEVATION_DEG
              : twilight ? ComparisonCases.TWILIGHT_ELEVATION_DEG : ComparisonCases.DUSK_ELEVATION_DEG,
          sun.path("elevation_deg").asDouble(), SUN_ELEVATION_TOLERANCE_DEG, comparison.id() + ": the sun's elevation");
    }
    if (shot.applied != null) {
      JsonNode exported = PackageCheck.readJson(folder);
      assertExportedLens(comparison, shot.applied, exported, shape);
      assertExportedCameraIsTheView(comparison, shot.applied, exported.path("camera"));
    }
    if (comparison.savedCamera() != null) {
      assertExportedCameraIsTheView(comparison, shot.cameraView(), PackageCheck.readJson(folder).path("camera"));
    }
    Map<String, Object> written = new LinkedHashMap<String, Object>();
    written.put("id", comparison.id());
    written.put("variant", comparison.variant());
    written.put("ceiling", comparison.ceiling());
    written.put("width", shape[0]);
    written.put("height", shape[1]);
    written.put("lens", shot.lensName());
    written.put("homeSha256", sha256);
    written.put("export_s", exportSeconds);
    written.put("sunflowPng", png == null ? null : png.toAbsolutePath().toString());
    written.put("sunflowJson", json == null ? null : json.toAbsolutePath().toString());
    if (png == null) {
      written.put("sunflowNote", sunflow.note);
    }
    if (comparison.isSecondView()) {
      written.put(VIEW_BLOCK, viewBlock(shot.applied));
    }
    if (comparison.savedCamera() != null) {
      written.put(CAMERA_BLOCK, cameraBlock(comparison, shot));
    }
    if (!overrides.isEmpty()) {
      written.put(EXPORT_OVERRIDES_FIELD, exportOverridesBlock(overrides));
    }
    written.put("yafarayPng", yafaray.png == null ? null : yafaray.png.toAbsolutePath().toString());
    written.put("yafarayNote", yafaray.note);
    written.put("yafarayJson", yafaray.json == null ? null : yafaray.json.toAbsolutePath().toString());
    Files.write(folder.resolve(CASE_FILE), JSON.writerWithDefaultPrettyPrinter().writeValueAsBytes(written));
    if (comparison.calibration() != null) {
      Files.write(folder.resolve(PATCHES_FILE), JSON.writerWithDefaultPrettyPrinter().writeValueAsBytes(
          CalibrationScenes.patchesJson(comparison.calibration(), shot.view, shape[0], shape[1])));
    }

    assertEquals(sha256, PackageCheck.sha256(file), comparison.id() + ": the home file's bytes are unchanged");
    System.out.println("compare " + comparison.id() + ": SunFlow "
        + (png == null ? "not rendered (" + sunflow.note + ")" : sunflowSeconds + " s" + (cached ? " (cached)" : "")
           + ", " + png) + "; YafaRay "
        + (yafaray.png == null ? "not available (" + yafaray.note + ")"
           : yafaray.seconds + " s" + (yafaray.cached ? " (cached)" : "") + ", " + yafaray.png)
        + "; package " + folder);
    return new CaseRun(png, json, cached, folder, shape, shot.lensName(), shot.ceilingOn);
  }

  /** {@code case.json}'s record of the export overrides: each key with its value as a number. */
  static Map<String, Object> exportOverridesBlock(Map<String, String> overrides) {
    Map<String, Object> block = new LinkedHashMap<String, Object>();
    for (Map.Entry<String, String> override : overrides.entrySet()) {
      block.put(override.getKey(), Double.valueOf(override.getValue()));
    }
    return block;
  }

  /**
   * The package's camera is drawn with the view's lens (AC-16-1, AC-16-2): {@code camera.lens} is the lens's name,
   * {@code camera.dof} (the focus distance and the lens radius) is there for Depth of field, SH3D's {@code NORMAL}
   * lens, and for no other, and the image has the shape SH3D's photo panel gives the lens
   * ({@link ComparisonCases#imageShape}): 1024 x 512 for the Spherical one.
   */
  private static void assertExportedLens(Case comparison, ComparisonCases.View view, JsonNode render, int[] shape) {
    Camera.Lens lens = view.lens();
    JsonNode camera = render.path("camera");
    assertEquals(lens.name().toLowerCase(Locale.ROOT), camera.path("lens").asText(),
        comparison.id() + ": camera.lens is the view's lens");
    if (lens == Camera.Lens.NORMAL) {
      JsonNode dof = camera.path("dof");
      assertTrue(dof.path("focusDistance_m").asDouble() > 0, comparison.id() + ": camera.dof.focusDistance_m");
      assertTrue(dof.path("lensRadius_m").asDouble() > 0, comparison.id() + ": camera.dof.lensRadius_m");
    } else {
      assertFalse(camera.has("dof"), comparison.id() + ": camera.dof is for the Depth of field lens only");
    }
    int[] expected = ComparisonCases.imageShape(lens);
    assertEquals(expected[0], shape[0], comparison.id() + ": the image's width");
    assertEquals(expected[1], shape[1], comparison.id() + ": the image's height");
    assertEquals(expected[0], render.path("image").path("width").asInt(), comparison.id() + ": the package's width");
    assertEquals(expected[1], render.path("image").path("height").asInt(), comparison.id() + ": the package's height");
    if (lens == Camera.Lens.SPHERICAL) {
      assertEquals(1024, shape[0], comparison.id() + ": a panorama is 1024 wide");
      assertEquals(512, shape[1], comparison.id() + " and 512 high");
    }
  }

  /**
   * The package's camera is the case's view: its position within {@link #VIEW_POSITION_TOLERANCE_M} and its forward
   * direction within {@link #VIEW_FORWARD_TOLERANCE_DEG} (the exporter writes both from the clone's camera, so this
   * also proves that the view reached it, and in the right order with the night hour: a night case exports its sun off,
   * checked after the export).
   */
  private static void assertExportedCameraIsTheView(Case comparison, ComparisonCases.View view, JsonNode camera) {
    double[] position = view.position();
    double[] forward = view.forward();
    double dot = 0;
    for (int axis = 0; axis < 3; axis++) {
      assertEquals(position[axis], camera.path("position").get(axis).asDouble(), VIEW_POSITION_TOLERANCE_M,
          comparison.id() + ": camera position, axis " + axis);
      dot += forward[axis] * camera.path("forward").get(axis).asDouble();
    }
    double degrees = Math.toDegrees(Math.acos(Math.min(1, dot)));
    assertTrue(degrees <= VIEW_FORWARD_TOLERANCE_DEG,
        comparison.id() + ": camera forward is " + degrees + " degrees from the view's");
    assertEquals(Math.toDegrees(view.fieldOfView()), camera.path("horizontalFov_deg").asDouble(), 1e-3,
        comparison.id() + ": camera field of view");
  }

  /**
   * A second-view case's {@code view} block: the rule, the room and the camera in SH3D's units (centimetres, radians; the
   * lamp views' six numbers).
   */
  private static Map<String, Object> viewBlock(ComparisonCases.View view) {
    Map<String, Object> block = new LinkedHashMap<String, Object>();
    block.put("rule", ReviewView.RULE);
    block.put("room", view.room());
    block.put("x_cm", view.xCm());
    block.put("y_cm", view.yCm());
    block.put("z_cm", view.zCm());
    block.put("yaw", (double) view.yaw());
    block.put("pitch", (double) view.pitch());
    block.put("fov", (double) view.fieldOfView());
    return block;
  }

  /**
   * A saved-camera case's {@code camera} block: the camera's label ({@link SavedCamera#label}), the kind of camera
   * rendered ({@code observer} or {@code top}), its place and angles in SH3D's units (centimetres, radians, as a lamp
   * view's six numbers), its lens, its own time as the home saves it and the time rendered (both the compass zone's wall
   * clock), the rule that gave that time ({@code own}: the camera's, the sun high enough; {@code 14:00}: the sun lower
   * than 15 degrees at the camera's own time; {@code 23:00}: night) and the sun's elevation then.
   */
  private static Map<String, Object> cameraBlock(Case comparison, Shot shot) {
    Camera camera = shot.view;
    Map<String, Object> block = new LinkedHashMap<String, Object>();
    block.put("name", comparison.savedCamera().label());
    block.put("kind", shot.camera);
    block.put("x_cm", (double) camera.getX());
    block.put("y_cm", (double) camera.getY());
    block.put("z_cm", (double) camera.getZ());
    block.put("yaw", (double) camera.getYaw());
    block.put("pitch", (double) camera.getPitch());
    block.put("fov", (double) camera.getFieldOfView());
    block.put("lens", shot.lensName());
    block.put("ownTime", Shot.wallClockOf(shot.ownTime));
    block.put("ownSunElevation_deg", shot.ownSunElevationDeg);
    block.put("time", shot.wallClock());
    block.put("timeRule", comparison.isNight() ? String.format(Locale.ROOT, "%02d:00", ComparisonCases.NIGHT_HOUR)
        : shot.ownSunElevationDeg >= ComparisonCases.README_DAY_MIN_ELEVATION_DEG ? "own"
        : String.format(Locale.ROOT, "%02d:00", ComparisonCases.README_DAY_FALLBACK_HOUR));
    block.put("sunElevation_deg", Math.toDegrees(shot.sunElevation));
    return block;
  }

  /**
   * The {@code view} block names the rule and a room, and is the package's camera: its position in the package's frame
   * (metres, Z up, so y flipped) and its field of view.
   */
  private static void assertSecondViewBlock(Case comparison, JsonNode block, JsonNode camera) {
    assertEquals(ReviewView.RULE, block.path("rule").asText(), comparison.id() + ": view.rule");
    assertFalse(block.path("room").asText().isEmpty(), comparison.id() + ": view.room");
    JsonNode position = camera.path("position");
    assertEquals(block.path("x_cm").asDouble() / 100, position.get(0).asDouble(), VIEW_POSITION_TOLERANCE_M,
        comparison.id() + ": view.x_cm is the package's camera");
    assertEquals(-block.path("y_cm").asDouble() / 100, position.get(1).asDouble(), VIEW_POSITION_TOLERANCE_M,
        comparison.id() + ": view.y_cm");
    assertEquals(block.path("z_cm").asDouble() / 100, position.get(2).asDouble(), VIEW_POSITION_TOLERANCE_M,
        comparison.id() + ": view.z_cm");
    assertEquals(0, block.path("pitch").asDouble(), 0, comparison.id() + ": view.pitch, level");
    assertEquals(Math.toDegrees(block.path("fov").asDouble()), camera.path("horizontalFov_deg").asDouble(), 1e-3,
        comparison.id() + ": view.fov");
  }

  /** A reference image of one engine: its PNG and facts (.json) in the cache, or why there is none. */
  private static final class Reference {
    final Path png;
    final Path json;
    final boolean cached;
    final double seconds;
    final String note;

    Reference(Path png, Path json, boolean cached, double seconds, String note) {
      this.png = png;
      this.json = json;
      this.cached = cached;
      this.seconds = seconds;
      this.note = note;
    }
  }

  /**
   * {@code engine}'s reference of the case: {@code <sunroom.compare>/<engine folder>/<referenceName>.png} and its
   * {@code .json} of facts; both present is a cache hit and nothing renders. SunFlow's names are those of Plan 2, so
   * its cache stays valid. The facts include the render's quality, the reference's samples per pixel
   * ({@link #samplesPerPixel}) and the machine's threads; a cache hit keeps the facts as stored (older ones lack these).
   */
  private static Reference reference(Engine engine, Case comparison, Home clone, int[] shape, Shot shot, Path file,
      String sha256) throws IOException {
    String name = comparison.referenceName(shape[0], shape[1]);
    Path cache = compareRoot().resolve(engine.folder);
    Path png = cache.resolve(name + ".png");
    Path json = cache.resolve(name + ".json");
    if (Files.isRegularFile(png) && Files.isRegularFile(json)) {
      return new Reference(png, json, true, JSON.readTree(json.toFile()).path("seconds").asDouble(), null);
    }
    Files.createDirectories(cache);
    long start = System.nanoTime();
    ReferenceRenderer.render(engine, clone, shape[0], shape[1], png, comparison.referenceQuality());
    double renderSeconds = Math.round(seconds(start) * 10) / 10.0;
    Map<String, Object> facts = new LinkedHashMap<String, Object>();
    facts.put("engine", engine.displayName);
    facts.put("home", file.toAbsolutePath().toString());
    facts.put("sha256", sha256);
    facts.put("camera", shot.camera);
    facts.put("lens", shot.lensName());
    facts.put("time", shot.wallClock());
    facts.put("timeZone", shot.timeZone);
    facts.put("ceiling", comparison.ceiling());
    facts.put("seconds", renderSeconds);
    facts.put("quality", comparison.referenceQuality().name());
    facts.put("samplesPerPixel", samplesPerPixel(engine, comparison.referenceQuality(), shot.lens));
    facts.put("threads", Runtime.getRuntime().availableProcessors());
    writeThroughTemporary(json, JSON.writerWithDefaultPrettyPrinter().writeValueAsBytes(facts));
    return new Reference(png, json, false, renderSeconds, null);
  }

  /**
   * YafaRay's anti-aliasing minimum samples as SH3D configures them
   * (vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/j3d/YafarayRenderer.properties, chosen by lens at
   * j3d/YafarayRenderer.java:735-738; copied here, not read at run time): the Depth of field lens ({@code NORMAL}) takes
   * {@code antiAliasingNormalLens.min}, 16 at {@code highQuality} and 2 at {@code lowQuality}; every other lens, the
   * Default one ({@code PINHOLE}) included, {@code antiAliasingOtherLens.min}, 8 and 0. Null for SunFlow.
   */
  static Integer samplesPerPixel(Engine engine, AbstractPhotoRenderer.Quality quality, Camera.Lens lens) {
    if (engine != Engine.YAFARAY) {
      return null;
    }
    boolean high = quality == AbstractPhotoRenderer.Quality.HIGH;
    if (lens == Camera.Lens.NORMAL) {
      return high ? 16 : 2;
    }
    return high ? 8 : 0;
  }

  /**
   * The package's lights are the calibration home's: a point source of {@code kPoint_W · P²} in {@code lin(colour)}
   * per point lamp, mesh lights in {@code lin(diffuse)} at {@code P} for the mesh lamp (which checks
   * {@link CalibrationScenes#MESH_DIFFUSE} against the model), area lights only with the ceiling light (AC-11-3,
   * AC-19-1; contract §8). A lamp home's lamp ({@code kind} {@code "lamp"}, Plan 4 Task 11) has one point source per
   * source it was made with, each {@code kPoint_W · P²} in {@code lin(its colour)}, and its object carries triangles
   * (AC-11-4: a lamp with no body has nothing to glow).
   *
   * @param folder the package's folder, whose {@code .glb} the lamp's triangles are counted in
   * @param render the package's JSON
   */
  static void assertCalibrationLights(CalibrationScenes.CalibrationCase calibration, Path folder, JsonNode render)
      throws IOException {
    JsonNode lights = render.path("lights");
    List<JsonNode> points = new ArrayList<JsonNode>();
    lights.path("point").forEach(points::add);
    int pointLamps = 0;
    boolean meshLamp = false;
    boolean ceiling = false;
    for (Map<String, Object> light : calibration.lights()) {
      String type = (String) light.get("type");
      if ("lamp".equals(light.get("kind"))) {
        double power = ((Number) light.get("power")).doubleValue();
        List<?> colours = (List<?>) light.get("colours");
        assertTrue(colours.size() > 0 && pointLamps + colours.size() <= points.size(), calibration.id()
            + ": a point source for each source of the lamp (" + colours.size() + ")");
        for (Object colour : colours) {
          JsonNode point = points.get(pointLamps++);
          assertEquals(WinTestKit.CONFIG.tunable("lightUnits.kPoint_W") * power * power,
              point.path("power_W").asDouble(), LIGHT_TOLERANCE * point.path("power_W").asDouble(),
              calibration.id() + ": lamp source watts");
          int rgb = Integer.parseInt(((String) colour).substring(1), 16);
          for (int channel = 0; channel < 3; channel++) {
            assertEquals(lin(((rgb >> (16 - 8 * channel)) & 0xFF) / 255.0), point.path("color").get(channel).asDouble(),
                LIGHT_TOLERANCE, calibration.id() + ": lamp source colour, channel " + channel);
          }
          assertTrue(CalibrationScenes.lampTriangles(folder, render, point.path("objectId").asText()) > 0,
              calibration.id() + ": the lamp's object carries triangles");
        }
      } else if ("point".equals(type)) {
        double power = ((Number) light.get("power")).doubleValue();
        int colour = Integer.parseInt(((String) light.get("colour")).substring(1), 16);
        assertTrue(pointLamps < points.size(), calibration.id() + ": a point source for each point lamp");
        JsonNode point = points.get(pointLamps++);
        assertEquals(WinTestKit.CONFIG.tunable("lightUnits.kPoint_W") * power * power, point.path("power_W").asDouble(),
            LIGHT_TOLERANCE * point.path("power_W").asDouble(), calibration.id() + ": point source watts");
        for (int channel = 0; channel < 3; channel++) {
          double expected = lin(((colour >> (16 - 8 * channel)) & 0xFF) / 255.0);
          assertEquals(expected, point.path("color").get(channel).asDouble(), LIGHT_TOLERANCE,
              calibration.id() + ": point source colour, channel " + channel);
        }
      } else if ("mesh".equals(type)) {
        meshLamp = true;
        float power = ((Number) light.get("power")).floatValue();
        assertTrue(lights.path("mesh").size() > 0, calibration.id() + ": the mesh lamp has mesh lights");
        for (JsonNode mesh : lights.path("mesh")) {
          assertEquals(power, mesh.path("sh3dPower").asDouble(), LIGHT_TOLERANCE, calibration.id() + ": mesh P");
          for (int channel = 0; channel < 3; channel++) {
            assertEquals(lin(CalibrationScenes.MESH_DIFFUSE[channel]), mesh.path("color").get(channel).asDouble(),
                1e-3, calibration.id() + ": mesh light colour is lin(MESH_DIFFUSE), channel " + channel);
          }
        }
      } else if ("ceiling".equals(type)) {
        ceiling = true;
      }
    }
    assertEquals(pointLamps, points.size(), calibration.id() + ": one point source per point lamp");
    assertEquals(meshLamp, lights.path("mesh").size() > 0, calibration.id() + ": mesh lights only with the mesh lamp");
    assertEquals(ceiling, lights.path("ceiling").size() > 0,
        calibration.id() + ": ceiling lights only with the ceiling light");
  }

  /** The sRGB decode (IEC 61966-2-1) of a value in 0..1. */
  private static double lin(double encoded) {
    return encoded <= 0.04045 ? encoded / 12.92 : Math.pow((encoded + 0.055) / 1.055, 2.4);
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
