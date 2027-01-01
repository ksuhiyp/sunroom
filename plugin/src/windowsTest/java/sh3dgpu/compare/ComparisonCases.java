// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.compare;

import com.eteks.sweethome3d.io.HomeFileRecorder;
import com.eteks.sweethome3d.j3d.AbstractPhotoRenderer;
import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.Compass;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.ObserverCamera;
import com.eteks.sweethome3d.model.RecorderException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Calendar;
import java.util.Collections;
import java.util.GregorianCalendar;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.TimeZone;
import sh3dgpu.compare.CalibrationScenes.CalibrationCase;
import sh3dgpu.exporter.PackageCheck;

/**
 * The homes compared with SunFlow (ComparisonWinTest, tools/compare.py): the {@code required} entries of
 * {@code golden/scenes.json}, then every entry of the git-ignored {@code golden/local-scenes.json} (Suhayb's own
 * homes, same entry shape, {@code file} an absolute Windows path; golden/README.md, "Local homes"), then four
 * variants: Example7 and Modern Flat at night, Modern Flat with its ceiling light off, which with Modern Flat as saved
 * (ceiling light on) makes the A/B pair of AC-19-1, and Modern Flat at night with its ceiling light off, the night pair
 * the ceiling light is judged on (its on/off difference and its shadows: by day the sun and the sky outweigh it; look
 * fixes design §6.4); and since Plan 3 two Example7 variants that test white balance where it is riskiest (spec §5.6):
 * a low sun ({@link #LOW_SUN}, golden-hour warmth) and dusk with the lamps on ({@link #DUSK}, mixed light); since
 * Plan 6 a third, twilight with the lamps on ({@link #TWILIGHT}, the sun 2 degrees below the horizon: a lamp-lit
 * dusk); and since Plan 4 four lamp cases, each with a {@link View} that aims the camera at lamps (spec §5.7; chosen with
 * tools/lamp_views.py): Example7 by night and by day, Modern Flat by night and Alps Hotel by night; since Plan 7 the
 * kitchen pendant by day ({@link #EXAMPLE7_PENDANT}, a lamp case by its view) and, last, two lens cases (spec §6.6):
 * Example7 through SH3D's Depth of field lens ({@link #EXAMPLE7_DOF}) and as a Spherical panorama
 * ({@link #EXAMPLE7_PANORAMA}). A variant or a view changes the snapshot clone only, never the home or its file.
 * {@link #calibration} gives the calibration homes of contract §8 instead ({@link CalibrationScenes}), {@link #review}
 * the review homes, and {@link #readme} and {@link #candidates} the README's comparison of YafaRay and Sunroom (four
 * gallery homes from one saved camera each, by day and by night) and the candidate views it is picked from.
 *
 * <p>Vendor citations are under vendor/SweetHome3D-7.6.1-src/src/com/eteks/sweethome3d/.
 */
public final class ComparisonCases {
  /** The image width SH3D's photo panel is asked for here, and the height of a lens that keeps it. */
  public static final int WIDTH = 1024;
  public static final int HEIGHT = 768;
  /**
   * The camera's own date and time, as the home stores them, which need not be daytime: rent-A9's own time is night
   * (23:00 Asia/Amman, ceiling light on), so its {@code day} case is a night image.
   */
  public static final String DAY = "day";
  /** {@link #NIGHT_HOUR} on the camera's own date. */
  public static final String NIGHT = "night";
  /** 23:00 on the compass's wall clock: well after sunset at mid latitudes (ComparisonWinTest checks the sun). */
  static final int NIGHT_HOUR = 23;
  /** The camera's own date, in the afternoon, when the sun first drops to {@link #LOW_SUN_ELEVATION_DEG}. */
  public static final String LOW_SUN = "lowsun";
  /** The camera's own date when the sun first drops to {@link #DUSK_ELEVATION_DEG}, with the ceiling light on. */
  public static final String DUSK = "dusk";
  /**
   * The camera's own date when the sun first drops to {@link #TWILIGHT_ELEVATION_DEG} (below the horizon, after sunset),
   * with the ceiling light on as for dusk (Plan 6 spec §6.8).
   */
  public static final String TWILIGHT = "twilight";
  /** LuxCore's sun is r/g 1.86 at about 15 degrees (look diagnosis): golden-hour warmth to be judged. */
  static final double LOW_SUN_ELEVATION_DEG = 15;
  /** Still above TH-11, so the sun stays on, with the lamps lit: the mixed light D4 was chosen for. */
  static final double DUSK_ELEVATION_DEG = 4;
  /**
   * Below the horizon, yet the sun stays on: sin(-2 degrees) = -0.035 is above TH-11 (-0.075), which turns the sun off
   * (SunSky). The sky is dim and the lamps are the room's light: the dusk the lamps are judged in (Plan 6 spec §6.8).
   */
  static final double TWILIGHT_ELEVATION_DEG = -2;
  /**
   * The README's day ({@link #readme}, {@link #candidates}): the camera's own date and time when the sun is at least
   * {@link #README_DAY_MIN_ELEVATION_DEG} high then, else {@link #README_DAY_FALLBACK_HOUR}:00 on that date.
   */
  public static final String DAYLIGHT = "daylight";
  /** The sun's elevation from which {@link #DAYLIGHT} keeps the camera's own time (Suhayb's brief, 30 Dec 2026). */
  static final double README_DAY_MIN_ELEVATION_DEG = 15;
  /** The hour {@link #DAYLIGHT} sets, on the camera's own date, when the sun is lower than that at the camera's time. */
  static final int README_DAY_FALLBACK_HOUR = 14;
  /**
   * The README comparison's image, for YafaRay and the GPU alike: 16:9 (Suhayb, 30 Dec 2026), Full HD since
   * 31 Dec 2026 (Suhayb, after the 960 x 540 pass: at a larger size YafaRay's time grows with its pixels while the
   * GPU's fixed costs do not; it was 1280 x 720, then 640 x 360, then 960 x 540 the same day).
   */
  public static final int README_WIDTH = 1920;
  public static final int README_HEIGHT = 1080;
  /** A candidate view's preview ({@link #candidates}): 16:9 at 640 x 360. */
  public static final int CANDIDATE_WIDTH = 640;
  public static final int CANDIDATE_HEIGHT = 360;
  /** The quality presets of the packages: the comparison's, the README's (High) and the candidates' (Draft). */
  public static final String PRESET_STANDARD = "standard";
  static final String PRESET_HIGH = "high";
  static final String PRESET_DRAFT = "draft";
  /** The ids of the README cases start so, then the home and {@code -day} or {@code -night}. */
  static final String README_PREFIX = "readme-";
  /** The ids of the candidate views start so, then the home and the candidate's number. */
  static final String CANDIDATE_PREFIX = "cand-";
  /**
   * The README comparison's homes, in order, each with the saved camera its two images are taken from
   * ({@link SavedCamera}: a stored point of view's name, {@link SavedCamera#HOME_CAMERA} or
   * {@link SavedCamera#OBSERVER_CAMERA}), filled in from Suhayb's pick among the {@link #candidates} (30 Dec 2026); a
   * README case of a home with no camera (null) fails when it is run, saying so ({@link Case#applyTo}).
   */
  static final Map<String, String> README_CAMERAS;

  static {
    Map<String, String> cameras = new LinkedHashMap<String, String>();
    // Suhayb's picks of 30 Dec 2026 among the Draft candidates (cand-<home>-<n>).
    cameras.put("factory-house", "Lower office");
    cameras.put("georgia", SavedCamera.OBSERVER_CAMERA);
    cameras.put("modern-flat", SavedCamera.HOME_CAMERA);
    cameras.put("modern-office", SavedCamera.HOME_CAMERA);
    README_CAMERAS = Collections.unmodifiableMap(cameras);
  }

  private static final long MINUTE_MS = 60_000L;
  private static final int MINUTES_A_DAY = 24 * 60;
  /** The colour SH3D's photo panel gives the ceiling light when its checkbox is ticked (swing/PhotoPanel.java:449). */
  static final int CEILING_LIGHT_ON = 0xD0D0D0;
  /** golden/scenes.json and golden/local-scenes.json, which tools/windows_test.sh stages into sunroom.golden. */
  static final String SCENE_LIST = "scenes.json";
  static final String LOCAL_LIST = "local-scenes.json";
  /** The off-pack golden homes of {@link #review}, in the order of its cases. */
  private static final List<String> REVIEW_HOMES = Arrays.asList("bedroom", "factory-house", "modern-office");
  /** The golden homes the variants are made of. */
  private static final String EXAMPLE7 = "example7";
  private static final String MODERN_FLAT = "modern-flat";
  static final String ALPS_HOTEL = "alps-hotel";
  private static final int SHA_PREFIX = 12;
  /** The hex digits of a {@link View#digest()} or a {@link SavedCamera#digest()}: 32 bits, enough for a home's views. */
  private static final int VIEW_DIGEST_DIGITS = 8;

  private static final ObjectMapper JSON = new ObjectMapper();

  // The lamp cases' views, chosen with tools/lamp_views.py on the packages of the 23 Nov 2026 run at 1024 x 768: a lamp
  // counts when its body is at least 40 px tall and at least half of it is seen (spec §5.7), and each view was looked at
  // in a draft render. Together the four views show three lamps of the class inside glass, two of glass plus opaque and
  // three open shades: at least two of each class that glows. Only three of them are cases of the run (see
  // MODERN_FLAT_LAMPS), so the run shows one inside-glass lamp.

  /**
   * Example7's dining room, from its west end along the dining table: a hanging light (inside glass, 83 px) and two
   * wall uplights (glass plus opaque, 68 and 43 px).
   */
  static final View EXAMPLE7_LAMPS = new View(68, 602, 144, -1.9303f, -0.0772f, 1.0996f);
  /**
   * Modern Flat's bedroom, from the foot of the bed: the two bedside lamps (inside glass, 132 and 137 px). Not used by
   * {@link #all}: the case {@code modern-flat-lamps-night} is left out of Plan 4 (Suhayb, 25 Nov 2026), because SunFlow's
   * reference for it was stopped three times by its time caps and never finished, so inside-glass lamps have one judgeable
   * lamp in the run and bare lamps none. The view stays for the backlog's "Lamp coverage for inside-glass and bare
   * lamps" item (docs/superpowers/plans/2026-11-22-phase2-plan3-backlog.md): a SunFlow-free path or another view puts
   * the case back with one line in {@code all()}.
   */
  static final View MODERN_FLAT_LAMPS = new View(472, 953, 133, 3.0989f, 0.0597f, 1.2217f);
  /** Alps Hotel's dining hall, from its east end: three pendants (open shade, 168, 380 and 172 px, the nearest tall). */
  static final View ALPS_HOTEL_LAMPS = new View(1524, 396, 145, 2.3499f, -0.05f, 1.2217f);

  // Plan 7's views (spec §6.6, §7). The pendant is the kitchen pendant of Plan 6's log, a view of the PENDANT package
  // (compare run 20261127-041543, plan6-sky-behind-glass): the sky behind glowing glass is judged on it by day. The two lens
  // views are Example7's, the Depth of field one chosen with docs/audit/lenses/dof_view.py.

  /**
   * The kitchen pendant: Example7's kitchen from (6.0, -4.6, 1.75) m, looking at (6.87, -2.08, 1.9) m, 45 degrees wide.
   * The numbers are the {@code camera.sh3d} block of the {@code PENDANT} package.
   */
  static final View EXAMPLE7_PENDANT = new View(600, 460, 175, -2.8091664f, -0.0562058f, 0.7853982f);
  /**
   * Example7's dining area for Depth of field: from (1.5, -6.1, 1.45) m, 1.45 m up and tilted 23 degrees down, across the
   * dining table (its near end under 1 m from the lens, the lens's focus distance being 2.5 m, {@code CameraExporter}) and
   * the living room, to the window wall. Chosen with {@code docs/audit/lenses/dof_view.py} on the package of the 27 Nov 2026
   * run (renderer 0.8.0's CPU, 128 x 96, 4 samples, LuxCore's DEPTH): 2.0 % of the pixels nearer than 1 m and 22.3 % beyond
   * 5 m (the bars of spec §6.6: 1 % and 10 %). Example7's own observer camera, which the spec prefers, has no pixel
   * nearer than 1 m (0 %; 51.4 % beyond 5 m), so it is not used.
   */
  static final View EXAMPLE7_DOF = new View(150, 610, 145, 3.6f, 0.4f, 1.0995574f, Camera.Lens.NORMAL);
  /**
   * Example7's observer camera as a panorama: its position, yaw and field of view, with pitch 0 (a Spherical image is
   * drawn level, PhotoRenderer:605-609, {@link View#forward}). The field of view is not used by that lens.
   */
  static final View EXAMPLE7_PANORAMA = new View(86.18587, 631.01831, 164.0, 47.876831f, 0f, 1.0995574f,
      Camera.Lens.SPHERICAL);

  private ComparisonCases() {
  }

  /** One comparison: a home file, with the settings applied to its clone. */
  public static final class Case {
    private final String id;
    private final Path homeFile;
    private final String sha256;
    private final String variant;
    private final Boolean ceilingLights;
    private final CalibrationCase calibration;
    private final View view;
    private final boolean secondView;
    private final SavedCamera savedCamera;
    private final int[] size;
    private final String preset;
    private final AbstractPhotoRenderer.Quality referenceQuality;

    /**
     * @param id the case's id, unique among the cases: a home's id, or the home's id and the variant
     * @param homeFile the {@code .sh3d} file
     * @param sha256 its SHA-256, lowercase hex
     * @param variant {@link #DAY}, {@link #NIGHT}, {@link #LOW_SUN}, {@link #DUSK}, {@link #TWILIGHT} or
     *     {@link #DAYLIGHT}
     * @param ceilingLights the ceiling light on or off, or null for the home's own setting
     */
    public Case(String id, Path homeFile, String sha256, String variant, Boolean ceilingLights) {
      this(id, homeFile, sha256, variant, ceilingLights, null, null);
    }

    /**
     * A case with a view (a lamp case, the kitchen pendant, a lens case): as
     * {@link #Case(String, Path, String, String, Boolean)}, with {@code view}, where the clone's observer camera is put,
     * with the view's lens, and made the home's camera ({@link #applyTo}).
     */
    public Case(String id, Path homeFile, String sha256, String variant, Boolean ceilingLights, View view) {
      this(id, homeFile, sha256, variant, ceilingLights, null, Objects.requireNonNull(view, "view"));
    }

    /**
     * A case of a calibration home: as {@link #Case(String, Path, String, String, Boolean)}, plus the calibration
     * case the home was built from (its patches and lights).
     */
    public Case(String id, Path homeFile, String sha256, String variant, Boolean ceilingLights,
                CalibrationCase calibration) {
      this(id, homeFile, sha256, variant, ceilingLights, calibration, null);
    }

    /**
     * A review case from the second view: as {@link #Case(String, Path, String, String, Boolean)}, with the camera of
     * {@link ReviewView}'s rule, found on the clone when the case is applied ({@link #applyTo}).
     */
    public static Case withSecondView(String id, Path homeFile, String sha256, String variant, Boolean ceilingLights) {
      return new Case(id, homeFile, sha256, variant, ceilingLights, null, null, true, null, null, PRESET_STANDARD,
          AbstractPhotoRenderer.Quality.HIGH);
    }

    /**
     * A case from a camera the home file saves ({@link SavedCamera}, found on the clone when the case is applied), at
     * a fixed image size and package preset: a README case ({@link #readme}).
     *
     * @param camera the saved camera, whose label may be null for a README home not chosen yet: such a case fails
     *     when it is applied, saying so
     * @param width the image's width, for the reference image and the GPU package alike, whatever the camera's lens
     * @param height its height
     * @param preset the GPU package's quality preset
     */
    public static Case atSavedCamera(String id, Path homeFile, String sha256, String variant, Boolean ceilingLights,
                                     SavedCamera camera, int width, int height, String preset) {
      return atSavedCamera(id, homeFile, sha256, variant, ceilingLights, camera, width, height, preset,
          AbstractPhotoRenderer.Quality.HIGH);
    }

    /**
     * {@link #atSavedCamera(String, Path, String, String, Boolean, SavedCamera, int, int, String)} with the quality of
     * the case's reference image ({@link #referenceQuality}).
     */
    public static Case atSavedCamera(String id, Path homeFile, String sha256, String variant, Boolean ceilingLights,
                                     SavedCamera camera, int width, int height, String preset,
                                     AbstractPhotoRenderer.Quality referenceQuality) {
      if (width <= 0 || height <= 0) {
        throw new IllegalArgumentException("Size " + width + " x " + height + " of " + id + " is not positive");
      }
      return new Case(id, homeFile, sha256, variant, ceilingLights, null, null, false,
          Objects.requireNonNull(camera, "camera"), new int[] {width, height}, Objects.requireNonNull(preset, "preset"),
          Objects.requireNonNull(referenceQuality, "referenceQuality"));
    }

    private Case(String id, Path homeFile, String sha256, String variant, Boolean ceilingLights,
                 CalibrationCase calibration, View view) {
      this(id, homeFile, sha256, variant, ceilingLights, calibration, view, false, null, null, PRESET_STANDARD,
          AbstractPhotoRenderer.Quality.HIGH);
    }

    private Case(String id, Path homeFile, String sha256, String variant, Boolean ceilingLights,
                 CalibrationCase calibration, View view, boolean secondView, SavedCamera savedCamera, int[] size,
                 String preset, AbstractPhotoRenderer.Quality referenceQuality) {
      if (!Arrays.asList(DAY, NIGHT, LOW_SUN, DUSK, TWILIGHT, DAYLIGHT).contains(variant)) {
        throw new IllegalArgumentException("Variant '" + variant + "' of " + id
            + " is not day, night, lowsun, dusk, twilight or daylight");
      }
      if (sha256 == null || !sha256.matches("[0-9a-f]{64}")) {
        throw new IllegalArgumentException("SHA-256 '" + sha256 + "' of " + id + " is not 64 lowercase hex digits");
      }
      this.id = id;
      this.homeFile = homeFile;
      this.sha256 = sha256;
      this.variant = variant;
      this.ceilingLights = ceilingLights;
      this.calibration = calibration;
      this.view = view;
      this.secondView = secondView;
      this.savedCamera = savedCamera;
      this.size = size;
      this.preset = preset;
      this.referenceQuality = referenceQuality;
    }

    public String id() {
      return id;
    }

    public Path homeFile() {
      return homeFile;
    }

    public String sha256() {
      return sha256;
    }

    public String variant() {
      return variant;
    }

    /** The ceiling light on or off, or null for the home's own setting. */
    public Boolean ceilingLights() {
      return ceilingLights;
    }

    public boolean isNight() {
      return NIGHT.equals(variant);
    }

    /** The calibration home this case renders, or null for a golden or local home. */
    public CalibrationCase calibration() {
      return calibration;
    }

    /** The view that sets the camera (at lamps, at the pendant, through a lens), or null for the home's own camera. */
    public View view() {
      return view;
    }

    /** Whether the camera is the review's second view ({@link ReviewView}), which only the clone can say where. */
    public boolean isSecondView() {
      return secondView;
    }

    /** The saved camera the case is taken from (a README case), or null for any other case. */
    public SavedCamera savedCamera() {
      return savedCamera;
    }

    /**
     * The image's {width, height} for SunFlow and the GPU package, or null for the shape SH3D's photo panel gives the
     * camera's lens ({@link #imageShape}), as every case but a README case has.
     */
    public int[] size() {
      return size == null ? null : size.clone();
    }

    /** The GPU package's quality preset: {@link #PRESET_STANDARD} but for a README case's. */
    public String preset() {
      return preset;
    }

    /** The quality of the case's reference image: {@code HIGH} but for a README case of the quick pass. */
    public AbstractPhotoRenderer.Quality referenceQuality() {
      return referenceQuality;
    }

    /** The ceiling setting as a word: {@code on}, {@code off}, or {@code home} for the home's own. */
    public String ceiling() {
      return ceilingLights == null ? "home" : ceilingLights ? "on" : "off";
    }

    /**
     * The reference's file name without extension, its cache key in each engine's folder:
     * {@code <id>-<sha12>-<w>x<h>-<variant>-<ceiling>}, and for a case with a {@link View}, {@code -v<digest>} after it
     * ({@link View#digest}): the id, the home, the size, the variant and the ceiling say nothing of where the camera
     * stands, so a view that moved must not find the reference of the old one. For a case from a saved camera,
     * {@code -c<digest>} ({@link SavedCamera#digest}, of its label: the home's SHA-256 fixes where that camera stands).
     * A reference at {@code LOW} quality ({@link #referenceQuality}) ends in {@code -qlow}, so it never shares a name with
     * one at {@code HIGH}. The names of the cases without a view are those of Plan 2, so their cache stays valid.
     */
    public String referenceName(int width, int height) {
      return id + "-" + sha256.substring(0, SHA_PREFIX) + "-" + width + "x" + height + "-" + variant + "-"
          + ceiling() + (view == null ? "" : "-v" + view.digest())
          + (savedCamera == null ? "" : "-c" + savedCamera.digest())
          + (referenceQuality == AbstractPhotoRenderer.Quality.LOW ? "-qlow" : "");
    }

    /**
     * Applies the view, the variant and the ceiling setting to {@code clone}, the snapshot clone (never the open home).
     * View: first, so that the variant's time lands on the camera the home will use: the observer camera, which takes
     * the view's position, angles and lens (a pinhole for the lamp views, which lamp_views.py measures; Depth of field or
     * Spherical for the lens cases) and the date and time of the camera the home was saved with (Alps Hotel is saved from
     * its top camera, whose time the observer camera does not share), and becomes the home's camera. A second-view
     * case ({@link #isSecondView}) takes its view from {@link ReviewView#view} on the clone as saved, before its camera
     * moves. Night:
     * the clone's camera, the one SunFlow and the exporter render, is set to {@link #NIGHT_HOUR}:00 on its own date.
     * SH3D stores a camera time as the compass zone's wall clock read in a UTC calendar ({@code Camera.getTime},
     * converted with {@code Camera.convertTimeToTimeZone}, model/Camera.java:291-303), so the hour is set in UTC.
     * Low sun, dusk and twilight: the time {@link #timeForElevation} gives for their elevation. Ceiling: the clone's ceiling light
     * colour as the photo panel's checkbox sets it (swing/PhotoPanel.java:449). A case from a saved camera
     * ({@link #savedCamera}) first goes to it as SH3D's Go to point of view does ({@link SavedCamera#goTo}); then
     * {@link #DAYLIGHT} keeps that camera's time when the sun is at least {@link #README_DAY_MIN_ELEVATION_DEG} high then,
     * else sets {@link #README_DAY_FALLBACK_HOUR}:00 on its date, and night sets {@link #NIGHT_HOUR}:00 as above.
     *
     * @return the view the camera was put at, or null when the case has none (the home's own camera, a saved camera)
     * @throws IllegalStateException for a README case whose home has no camera chosen yet, or whose camera the home does
     *     not save
     */
    public View applyTo(Home clone) {
      if (savedCamera != null) {
        if (savedCamera.label() == null) {
          throw new IllegalStateException(id + ": no point of view is chosen for this home yet: set its entry of "
              + "ComparisonCases.README_CAMERAS to the camera of Suhayb's pick (a stored point of view's name, \""
              + SavedCamera.HOME_CAMERA + "\" or \"" + SavedCamera.OBSERVER_CAMERA + "\"; the home's stored points of "
              + "view: " + SavedCamera.storedNames(clone) + ")");
        }
        savedCamera.goTo(clone);
      }
      View applied = secondView ? ReviewView.view(clone) : view;
      if (applied != null) {
        ObserverCamera observer = clone.getObserverCamera();
        observer.setTime(clone.getCamera().getTime());
        observer.setLens(applied.lens());
        observer.setX((float) applied.xCm());
        observer.setY((float) applied.yCm());
        observer.setZ((float) applied.zCm());
        observer.setYaw(applied.yaw());
        observer.setPitch(applied.pitch());
        observer.setFieldOfView(applied.fieldOfView());
        clone.setCamera(observer);
      }
      if (DAYLIGHT.equals(variant)) {
        Camera camera = clone.getCamera();
        if (sunElevationDeg(clone, camera.getTime()) < README_DAY_MIN_ELEVATION_DEG) {
          camera.setTime(atHour(camera.getTime(), README_DAY_FALLBACK_HOUR));
        }
      }
      if (LOW_SUN.equals(variant) || DUSK.equals(variant) || TWILIGHT.equals(variant)) {
        clone.getCamera().setTime(timeForElevation(clone, LOW_SUN.equals(variant) ? LOW_SUN_ELEVATION_DEG
            : DUSK.equals(variant) ? DUSK_ELEVATION_DEG : TWILIGHT_ELEVATION_DEG));
      }
      if (isNight()) {
        Camera camera = clone.getCamera();
        camera.setTime(atHour(camera.getTime(), NIGHT_HOUR));
      }
      if (ceilingLights != null) {
        clone.getEnvironment().setCeillingLightColor(ceilingLights ? CEILING_LIGHT_ON : 0);
      }
      return applied;
    }

    @Override
    public String toString() {
      return id;
    }
  }

  /**
   * Where a lamp case puts the observer camera: SH3D's own numbers, as {@code camera.sh3d} of a package has them
   * ({@code x_cm}, {@code y_cm}, {@code z_cm}, {@code yaw_rad}, {@code pitch_rad}, {@code fieldOfView_rad}). Units:
   * {@code xCm}, {@code yCm} and {@code zCm} in centimetres (y positive to the south, as SH3D has it); {@code yaw},
   * {@code pitch} and {@code fieldOfView} (the horizontal one) in <b>radians</b>, as {@code Camera.setYaw},
   * {@code setPitch} and {@code setFieldOfView} take them (a negative pitch looks up). {@code tools/lamp_views.py --view
   * X_CM,Y_CM,Z_CM,YAW,PITCH,FOV} takes the same six numbers in the same units, so a view measured there is typed here
   * unchanged. A view also has the camera's {@link Camera.Lens}: the Default lens ({@code PINHOLE}) unless it is made with
   * another.
   */
  public static final class View {
    private final double xCm;
    private final double yCm;
    private final double zCm;
    private final float yaw;
    private final float pitch;
    private final float fieldOfView;
    private final Camera.Lens lens;
    private final String room;

    /** A view through the Default lens ({@link Camera.Lens#PINHOLE}). */
    public View(double xCm, double yCm, double zCm, float yaw, float pitch, float fieldOfView) {
      this(xCm, yCm, zCm, yaw, pitch, fieldOfView, Camera.Lens.PINHOLE);
    }

    public View(double xCm, double yCm, double zCm, float yaw, float pitch, float fieldOfView, Camera.Lens lens) {
      this(xCm, yCm, zCm, yaw, pitch, fieldOfView, lens, null);
    }

    /**
     * A view that says which room it stands in (the review's second view, {@link ReviewView}): {@code room} is not part
     * of the view's identity ({@link #digest}, {@link #equals}).
     */
    public View(double xCm, double yCm, double zCm, float yaw, float pitch, float fieldOfView, Camera.Lens lens,
                String room) {
      if (!(fieldOfView > 0 && fieldOfView < Math.PI)) {
        throw new IllegalArgumentException("Field of view " + fieldOfView + " rad is outside (0, pi)");
      }
      this.xCm = xCm;
      this.yCm = yCm;
      this.zCm = zCm;
      this.yaw = yaw;
      this.pitch = pitch;
      this.fieldOfView = fieldOfView;
      this.lens = Objects.requireNonNull(lens, "lens");
      this.room = room;
    }

    public double xCm() {
      return xCm;
    }

    public double yCm() {
      return yCm;
    }

    public double zCm() {
      return zCm;
    }

    public float yaw() {
      return yaw;
    }

    public float pitch() {
      return pitch;
    }

    public float fieldOfView() {
      return fieldOfView;
    }

    /** The lens the camera is drawn through: {@code PINHOLE} (Default), {@code NORMAL} (Depth of field), {@code SPHERICAL}. */
    public Camera.Lens lens() {
      return lens;
    }

    /** The room a second view stands in, as {@link ReviewView} names it, or null for a view that does not say. */
    public String room() {
      return room;
    }

    /** The camera's position in the package's frame, metres, as the exporter writes {@code camera.position}. */
    public double[] position() {
      return new double[] {xCm / 100, -yCm / 100, zCm / 100};
    }

    /**
     * The camera's forward direction in the package's frame, as the exporter writes {@code camera.forward}: a Spherical
     * lens looks level whatever the pitch (SH3D draws a panorama with pitch 0, PhotoRenderer:605-609).
     */
    public double[] forward() {
      double drawnPitch = lens == Camera.Lens.SPHERICAL ? 0 : pitch;
      return new double[] {-Math.sin(yaw) * Math.cos(drawnPitch), -Math.cos(yaw) * Math.cos(drawnPitch),
          -Math.sin(drawnPitch)};
    }

    /**
     * Eight hex digits of the SHA-256 of the six numbers, and of the lens's name unless it is the Default lens: part of
     * a SunFlow reference's name. A pinhole view's digest is what it was before lenses, so every cached reference keeps
     * its name; the same camera through another lens is another image and has another digest.
     */
    public String digest() {
      return hexDigest(String.format(Locale.ROOT, "%.4f,%.4f,%.4f,%.6f,%.6f,%.6f", xCm, yCm, zCm, yaw, pitch,
          fieldOfView) + (lens == Camera.Lens.PINHOLE ? "" : "," + lens.name()));
    }

    @Override
    public boolean equals(Object other) {
      return other instanceof View && digest().equals(((View) other).digest());
    }

    @Override
    public int hashCode() {
      return digest().hashCode();
    }

    @Override
    public String toString() {
      return String.format(Locale.ROOT, "view %.1f,%.1f,%.1f,%.4f,%.4f,%.4f", xCm, yCm, zCm, yaw, pitch, fieldOfView)
          + (lens == Camera.Lens.PINHOLE ? "" : " " + lens.name());
    }
  }

  /**
   * A camera the home file saves, by its label (a README case's camera, {@link #readme}): one of the home's stored points
   * of view ({@code Home.getStoredCameras()}) by its name, the home's own camera ({@link #HOME_CAMERA}), or its observer
   * camera ({@link #OBSERVER_CAMERA}), which a home saved from its top camera also keeps. The label is null for a README
   * home whose camera is not chosen yet.
   */
  public static final class SavedCamera {
    /** The label of the camera the home was saved with, observer or top ({@code Home.getCamera()}). */
    public static final String HOME_CAMERA = "home camera";
    /** The label of the home's observer camera ({@code Home.getObserverCamera()}), the home's camera or not. */
    public static final String OBSERVER_CAMERA = "observer camera";
    private final String label;

    public SavedCamera(String label) {
      this.label = label;
    }

    /** A stored point of view's name, {@link #HOME_CAMERA}, {@link #OBSERVER_CAMERA}, or null when not chosen yet. */
    public String label() {
      return label;
    }

    /**
     * The camera on {@code home}: {@link #HOME_CAMERA} its camera, {@link #OBSERVER_CAMERA} its observer camera, any
     * other label the one stored point of view of that name.
     *
     * @throws IllegalStateException if the label is null, or names no stored point of view or more than one (SH3D keeps
     *     one per name when it stores one, HomeController3D.storeCamera, viewcontroller/HomeController3D.java:208-235,
     *     but a home file may say otherwise), or the home has a stored point of view named as a reserved label
     */
    public Camera find(Home home) {
      if (label == null) {
        throw new IllegalStateException("No saved camera is chosen");
      }
      List<Camera> named = new ArrayList<Camera>();
      for (Camera stored : home.getStoredCameras()) {
        if (label.equals(stored.getName())) {
          named.add(stored);
        }
      }
      boolean reserved = HOME_CAMERA.equals(label) || OBSERVER_CAMERA.equals(label);
      if (reserved && !named.isEmpty()) {
        throw new IllegalStateException("The home has a stored point of view named \"" + label + "\", which is also the "
            + "label of its " + (HOME_CAMERA.equals(label) ? "own" : "observer") + " camera");
      }
      if (HOME_CAMERA.equals(label)) {
        return home.getCamera();
      } else if (OBSERVER_CAMERA.equals(label)) {
        return home.getObserverCamera();
      } else if (named.size() != 1) {
        throw new IllegalStateException("The home has " + named.size() + " stored points of view named \"" + label
            + "\", not one; its stored points of view: " + storedNames(home));
      }
      return named.get(0);
    }

    /**
     * Makes the camera {@link #find} finds the home's camera, as SH3D's Go to point of view does
     * (HomeController3D.goToCamera, viewcontroller/HomeController3D.java:242-249): a stored observer view moves the observer
     * camera to its place and angles and gives it its time, lens and renderer (1495-1501), a stored top view the top camera
     * the same way (1305-1311, without SH3D's fit of the top camera to the home's bounds, which needs its 3D view's
     * controller), and the home's observer camera or its own camera become the home's camera as they are. The selected
     * level is left as saved, as Go to point of view leaves it.
     *
     * @return the camera the home now uses
     */
    public Camera goTo(Home home) {
      Camera saved = find(home);
      if (saved == home.getCamera()) {
        return saved;
      }
      Camera target = saved instanceof ObserverCamera ? home.getObserverCamera() : home.getTopCamera();
      if (saved != target) {
        target.setCamera(saved);
        target.setTime(saved.getTime());
        target.setLens(saved.getLens());
        target.setRenderer(saved.getRenderer());
      }
      home.setCamera(target);
      return target;
    }

    /** Eight hex digits of the SHA-256 of the label: part of a SunFlow reference's name. */
    public String digest() {
      if (label == null) {
        throw new IllegalStateException("No saved camera is chosen: it has no reference name");
      }
      return hexDigest(label);
    }

    /** The names of {@code home}'s stored points of view, in its order. */
    static List<String> storedNames(Home home) {
      List<String> names = new ArrayList<String>();
      for (Camera stored : home.getStoredCameras()) {
        names.add(stored.getName());
      }
      return names;
    }

    @Override
    public String toString() {
      return label == null ? "no camera chosen" : label;
    }
  }

  /**
   * The camera time, as SH3D stores it (the compass zone's wall clock read in a UTC calendar, model/Camera.java:291-303),
   * on the camera's own date after solar noon, at which the sun first drops to {@code elevationDeg}: one minute at a
   * time, each read as SunFlow reads it, {@code Compass.getSunElevation} of {@code Camera.convertTimeToTimeZone}
   * (j3d/PhotoRenderer.java:523).
   *
   * @throws IllegalStateException if the sun never drops to it after noon on that date (a polar day)
   */
  static long timeForElevation(Home clone, double elevationDeg) {
    Compass compass = clone.getCompass();
    Calendar midnight = new GregorianCalendar(TimeZone.getTimeZone("UTC"));
    midnight.setTimeInMillis(clone.getCamera().getTime());
    midnight.set(Calendar.HOUR_OF_DAY, 0);
    midnight.set(Calendar.MINUTE, 0);
    midnight.set(Calendar.SECOND, 0);
    midnight.set(Calendar.MILLISECOND, 0);
    double[] elevation = new double[MINUTES_A_DAY];
    int noon = 0;
    for (int minute = 0; minute < MINUTES_A_DAY; minute++) {
      long time = midnight.getTimeInMillis() + minute * MINUTE_MS;
      elevation[minute] = Math.toDegrees(compass.getSunElevation(
          Camera.convertTimeToTimeZone(time, compass.getTimeZone())));
      if (elevation[minute] > elevation[noon]) {
        noon = minute;
      }
    }
    for (int minute = noon; minute < MINUTES_A_DAY; minute++) {
      if (elevation[minute] <= elevationDeg) {
        return midnight.getTimeInMillis() + minute * MINUTE_MS;
      }
    }
    throw new IllegalStateException("The sun does not drop to " + elevationDeg + " degrees after noon on the camera's "
        + "date (" + compass.getTimeZone() + ")");
  }

  /** The first {@link #VIEW_DIGEST_DIGITS} hex digits of the SHA-256 of {@code text}'s UTF-8 bytes. */
  static String hexDigest(String text) {
    try {
      byte[] hash = MessageDigest.getInstance("SHA-256").digest(text.getBytes(StandardCharsets.UTF_8));
      StringBuilder hex = new StringBuilder();
      for (byte b : hash) {
        hex.append(String.format("%02x", b));
      }
      return hex.substring(0, VIEW_DIGEST_DIGITS);
    } catch (NoSuchAlgorithmException impossible) {
      throw new IllegalStateException(impossible);
    }
  }

  /**
   * {@code hour}:00:00 on the date of {@code time}, a camera time as SH3D stores it (the compass zone's wall clock read
   * in a UTC calendar, model/Camera.java:291-303), so the hour is set in UTC.
   */
  static long atHour(long time, int hour) {
    Calendar wallClock = new GregorianCalendar(TimeZone.getTimeZone("UTC"));
    wallClock.setTimeInMillis(time);
    wallClock.set(Calendar.HOUR_OF_DAY, hour);
    wallClock.set(Calendar.MINUTE, 0);
    wallClock.set(Calendar.SECOND, 0);
    wallClock.set(Calendar.MILLISECOND, 0);
    return wallClock.getTimeInMillis();
  }

  /**
   * The sun's elevation in degrees at camera time {@code time}, as SunFlow and the exporter place the sun:
   * {@code Compass.getSunElevation} of {@code Camera.convertTimeToTimeZone} (j3d/PhotoRenderer.java:522-523).
   */
  static double sunElevationDeg(Home home, long time) {
    Compass compass = home.getCompass();
    return Math.toDegrees(compass.getSunElevation(Camera.convertTimeToTimeZone(time, compass.getTimeZone())));
  }

  /**
   * Every comparison case, in order: the required golden homes, the local homes, then {@code example7-night},
   * {@code modern-flat-night}, {@code modern-flat-ceiling-off}, {@code modern-flat-night-ceiling-off},
   * {@code example7-low-sun}, {@code example7-dusk}, {@code example7-twilight} and the lamp cases, each with
   * its {@link View}:
   * {@code example7-lamps-night}, {@code example7-lamps-day} (the same view by day), {@code alps-hotel-lamps-night} and,
   * since Plan 7, {@code example7-pendant-day} (the kitchen pendant by day, for the sky behind glowing glass); then the
   * two lens cases, by day with the home's own ceiling setting: {@code example7-dof} (Depth of field) and
   * {@code example7-panorama} (Spherical). That is eighteen cases with {@code rent-A9}.
   * {@code modern-flat-lamps-night} is not among them ({@link #MODERN_FLAT_LAMPS}). A local entry with
   * {@code "review": true} is a review home and is left out ({@link #review}).
   *
   * @param goldenDir sunroom.golden: the golden homes, {@code scenes.json} and, if there is one,
   *     {@code local-scenes.json}; a relative {@code file} is resolved against it, an absolute one kept
   * @throws IllegalStateException if a list is malformed, an id repeats, or a home of a variant is not listed
   */
  public static List<Case> all(Path goldenDir) throws IOException {
    List<JsonNode> golden = entries(goldenDir.resolve(SCENE_LIST));
    List<Case> cases = new ArrayList<Case>();
    for (JsonNode entry : golden) {
      if (entry.path("required").asBoolean(false)) {
        cases.add(day(goldenDir, entry));
      }
    }
    Path local = goldenDir.resolve(LOCAL_LIST);
    if (Files.isRegularFile(local)) {
      for (JsonNode entry : entries(local)) {
        if (!isReview(entry)) {
          cases.add(day(goldenDir, entry));
        }
      }
    }
    Case example7 = day(goldenDir, entry(golden, EXAMPLE7));
    Case modernFlat = day(goldenDir, entry(golden, MODERN_FLAT));
    Case alpsHotel = day(goldenDir, entry(golden, ALPS_HOTEL));
    cases.addAll(Arrays.asList(
        new Case(EXAMPLE7 + "-night", example7.homeFile(), example7.sha256(), NIGHT, null),
        new Case(MODERN_FLAT + "-night", modernFlat.homeFile(), modernFlat.sha256(), NIGHT, null),
        new Case(MODERN_FLAT + "-ceiling-off", modernFlat.homeFile(), modernFlat.sha256(), DAY, Boolean.FALSE),
        new Case(MODERN_FLAT + "-night-ceiling-off", modernFlat.homeFile(), modernFlat.sha256(), NIGHT,
            Boolean.FALSE),
        new Case(EXAMPLE7 + "-low-sun", example7.homeFile(), example7.sha256(), LOW_SUN, null),
        new Case(EXAMPLE7 + "-dusk", example7.homeFile(), example7.sha256(), DUSK, Boolean.TRUE),
        new Case(EXAMPLE7 + "-twilight", example7.homeFile(), example7.sha256(), TWILIGHT, Boolean.TRUE),
        new Case(EXAMPLE7 + "-lamps-night", example7.homeFile(), example7.sha256(), NIGHT, null, EXAMPLE7_LAMPS),
        new Case(EXAMPLE7 + "-lamps-day", example7.homeFile(), example7.sha256(), DAY, null, EXAMPLE7_LAMPS),
        new Case(ALPS_HOTEL + "-lamps-night", alpsHotel.homeFile(), alpsHotel.sha256(), NIGHT, null,
            ALPS_HOTEL_LAMPS),
        new Case(EXAMPLE7 + "-pendant-day", example7.homeFile(), example7.sha256(), DAY, null, EXAMPLE7_PENDANT),
        new Case(EXAMPLE7 + "-dof", example7.homeFile(), example7.sha256(), DAY, null, EXAMPLE7_DOF),
        new Case(EXAMPLE7 + "-panorama", example7.homeFile(), example7.sha256(), DAY, null, EXAMPLE7_PANORAMA)));

    Set<String> ids = new HashSet<String>();
    for (Case comparison : cases) {
      if (!ids.add(comparison.id())) {
        throw new IllegalStateException("Comparison case " + comparison.id() + " is listed twice");
      }
    }
    return cases;
  }

  /**
   * The review homes of Phase 2 Plan 9 (BL-135; spec §5.3): {@code bedroom}, {@code factory-house} and
   * {@code modern-office} of {@code scenes.json} (not required, so not cases of {@link #all}: fetched with
   * {@code golden/fetch.py --all}), each with its own camera by day and by night ({@code -night}: the night hour, the
   * home's own ceiling setting, as {@code example7-night}); then each by day and by night from the second view
   * ({@code -view2}, {@code -view2-night}: {@link ReviewView}'s rule on the clone); then every entry of
   * {@code local-scenes.json} with {@code "review": true} the same four ways. None of them has a reference render
   * (ComparisonWinTest, {@code -Dsunroom.compare.review=true}) and none joins the gate's pack.
   *
   * @param goldenDir sunroom.golden, as for {@link #all}
   * @throws IllegalStateException if a list is malformed, an id repeats, or a review home is not listed
   */
  public static List<Case> review(Path goldenDir) throws IOException {
    List<JsonNode> golden = entries(goldenDir.resolve(SCENE_LIST));
    List<Case> homes = new ArrayList<Case>();
    for (String id : REVIEW_HOMES) {
      homes.add(day(goldenDir, entry(golden, id)));
    }
    Path local = goldenDir.resolve(LOCAL_LIST);
    if (Files.isRegularFile(local)) {
      for (JsonNode entry : entries(local)) {
        if (isReview(entry)) {
          homes.add(day(goldenDir, entry));
        }
      }
    }
    List<Case> cases = new ArrayList<Case>();
    // the builtin homes by their own cameras, then by the second view; a local review home follows, the four ways
    for (int i = 0; i < REVIEW_HOMES.size(); i++) {
      cases.addAll(ownCamera(homes.get(i)));
    }
    for (int i = 0; i < REVIEW_HOMES.size(); i++) {
      cases.addAll(secondView(homes.get(i)));
    }
    for (Case home : homes.subList(REVIEW_HOMES.size(), homes.size())) {
      cases.addAll(ownCamera(home));
      cases.addAll(secondView(home));
    }
    Set<String> ids = new HashSet<String>();
    for (Case comparison : cases) {
      if (!ids.add(comparison.id())) {
        throw new IllegalStateException("Review case " + comparison.id() + " is listed twice");
      }
    }
    return cases;
  }

  private static List<Case> ownCamera(Case home) {
    return Arrays.asList(home,
        new Case(home.id() + "-night", home.homeFile(), home.sha256(), NIGHT, null));
  }

  private static List<Case> secondView(Case home) {
    return Arrays.asList(
        Case.withSecondView(home.id() + "-view2", home.homeFile(), home.sha256(), DAY, null),
        Case.withSecondView(home.id() + "-view2-night", home.homeFile(), home.sha256(), NIGHT, null));
  }

  /**
   * The README's comparison of YafaRay and Sunroom (Suhayb, 30 Dec 2026; YafaRay instead of SunFlow, whose images took
   * hours, since 31 Dec 2026; no SunFlow reference): for each home of {@link #README_CAMERAS}, in
   * its order (Factory house, Georgia, Modern flat and Modern office of the sweethome3d.com gallery; {@code scenes.json}
   * lists them, the first, Georgia and the last as optional homes, so {@code golden/fetch.py --all} fetches them), its
   * camera of that table by day ({@code readme-<home>-day}, {@link #DAYLIGHT}, the home's own ceiling setting) and by
   * night ({@code readme-<home>-night}, {@link #NIGHT}, the ceiling light on), each at {@link #README_WIDTH} x
   * {@link #README_HEIGHT} for YafaRay and the GPU package. The final pass has the package at {@link #PRESET_HIGH} and
   * YafaRay at {@code HIGH}; the quick pass, for checking the views ({@code low}), the package at {@link #PRESET_DRAFT}
   * and YafaRay at {@code LOW} ({@code -Dsunroom.compare.readme.quality}). The ids are the same in both. None joins the
   * gate's pack ({@link #all}). A home whose camera is not chosen yet still has its two cases, which fail when run.
   *
   * @param goldenDir sunroom.golden, as for {@link #all}
   * @throws IllegalStateException if a list is malformed or a README home is not listed
   */
  public static List<Case> readme(Path goldenDir) throws IOException {
    return readme(goldenDir, false);
  }

  /** {@link #readme(Path)}, with the quick pass's preset and reference quality when {@code low}. */
  public static List<Case> readme(Path goldenDir, boolean low) throws IOException {
    String preset = low ? PRESET_DRAFT : PRESET_HIGH;
    AbstractPhotoRenderer.Quality quality = low ? AbstractPhotoRenderer.Quality.LOW : AbstractPhotoRenderer.Quality.HIGH;
    List<JsonNode> golden = entries(goldenDir.resolve(SCENE_LIST));
    List<Case> cases = new ArrayList<Case>();
    for (Map.Entry<String, String> home : README_CAMERAS.entrySet()) {
      Case saved = day(goldenDir, entry(golden, home.getKey()));
      SavedCamera camera = new SavedCamera(home.getValue());
      cases.add(Case.atSavedCamera(README_PREFIX + home.getKey() + "-day", saved.homeFile(), saved.sha256(), DAYLIGHT,
          null, camera, README_WIDTH, README_HEIGHT, preset, quality));
      cases.add(Case.atSavedCamera(README_PREFIX + home.getKey() + "-night", saved.homeFile(), saved.sha256(), NIGHT,
          Boolean.TRUE, camera, README_WIDTH, README_HEIGHT, preset, quality));
    }
    return cases;
  }

  /**
   * The candidate views the README's cameras are picked from ({@code -Dsunroom.compare.readme=candidates}): for each home
   * of {@link #README_CAMERAS}, in its order, one case for each camera its file saves ({@link #savedCameraLabels}):
   * {@code cand-<home>-<n>}, n from 1 in that order, by the README's day ({@link #DAYLIGHT}) with the home's own ceiling
   * setting, at {@link #CANDIDATE_WIDTH} x {@link #CANDIDATE_HEIGHT}, the package at {@link #PRESET_DRAFT}. Reads each
   * home (SH3D's {@code HomeFileRecorder}, as ComparisonWinTest does) to list its cameras.
   *
   * @param goldenDir sunroom.golden, as for {@link #all}
   * @throws IllegalStateException if a list is malformed or a README home is not listed
   * @throws IOException if a home cannot be read
   */
  public static List<Case> candidates(Path goldenDir) throws IOException {
    List<JsonNode> golden = entries(goldenDir.resolve(SCENE_LIST));
    List<Case> cases = new ArrayList<Case>();
    for (String home : README_CAMERAS.keySet()) {
      Case saved = day(goldenDir, entry(golden, home));
      Home read;
      try {
        read = new HomeFileRecorder(0, false, null, false, true).readHome(saved.homeFile().toString());
      } catch (RecorderException error) {
        throw new IOException(saved.homeFile() + " cannot be read: " + error.getMessage(), error);
      }
      int n = 0;
      for (String label : savedCameraLabels(read)) {
        cases.add(Case.atSavedCamera(CANDIDATE_PREFIX + home + "-" + (++n), saved.homeFile(), saved.sha256(), DAYLIGHT,
            null, new SavedCamera(label), CANDIDATE_WIDTH, CANDIDATE_HEIGHT, PRESET_DRAFT));
      }
    }
    return cases;
  }

  /**
   * The labels of the cameras {@code home}'s file saves, in the candidates' order ({@link SavedCamera}): the home's own
   * camera ({@link SavedCamera#HOME_CAMERA}), then its observer camera ({@link SavedCamera#OBSERVER_CAMERA}) when the
   * home was saved from its top camera, then each stored point of view's name, in the home's order (SH3D puts the last
   * stored or visited first, HomeController3D.java:208-255).
   */
  static List<String> savedCameraLabels(Home home) {
    List<String> labels = new ArrayList<String>();
    labels.add(SavedCamera.HOME_CAMERA);
    if (home.getCamera() != home.getObserverCamera()) {
      labels.add(SavedCamera.OBSERVER_CAMERA);
    }
    labels.addAll(SavedCamera.storedNames(home));
    return labels;
  }

  /** Whether a list entry is a review home ({@code "review": true}), which {@link #all} leaves out. */
  private static boolean isReview(JsonNode entry) {
    return entry.path("review").asBoolean(false);
  }

  /**
   * The calibration homes of contract §8 ({@link CalibrationScenes#build}), each saved as {@code <calibDir>/<id>.sh3d}
   * unless it is there from the same recipe ({@link CalibrationScenes#save}), at night ({@link #NIGHT}) with the
   * home's own ceiling setting (on in the {@code calib-ceiling-*} homes only).
   *
   * @param calibDir {@code <sunroom.compare>/calib}: outside git, never the jobs folder
   * @param goldenDir sunroom.golden: the lamp homes copy two lamps out of Alps Hotel's home
   */
  public static List<Case> calibration(Path calibDir, Path goldenDir) throws IOException {
    List<Case> cases = new ArrayList<Case>();
    for (CalibrationCase calibration : CalibrationScenes.build(goldenDir)) {
      Path file = CalibrationScenes.save(calibration, calibDir);
      cases.add(new Case(calibration.id(), file, PackageCheck.sha256(file), NIGHT, null, calibration));
    }
    return cases;
  }

  /**
   * The image shape SH3D's photo panel uses for {@code lens} (swing/PhotoPanel.java:829-835), for both engines:
   * {@link #WIDTH} x {@link #HEIGHT}, a fisheye square, a spherical one 2:1. The GPU draws the Depth of field and
   * Spherical lenses since renderer 0.8.0 (Plan 7), so the panorama case compares two panoramas of one shape; a Fisheye
   * is still drawn by the GPU as the Default lens at the square image (TH-25).
   *
   * @return {width, height}
   */
  public static int[] imageShape(Camera.Lens lens) {
    if (lens == Camera.Lens.FISHEYE) {
      return new int[] {WIDTH, WIDTH};
    } else if (lens == Camera.Lens.SPHERICAL) {
      return new int[] {WIDTH, WIDTH / 2};
    }
    return new int[] {WIDTH, HEIGHT};
  }

  /** The case of golden home {@code id} as {@code scenes.json} lists it, at {@link #DAY} with the home as saved. */
  static Case golden(Path goldenDir, String id) throws IOException {
    return day(goldenDir, entry(entries(goldenDir.resolve(SCENE_LIST)), id));
  }

  /** The case of a list entry with the home as saved. */
  private static Case day(Path goldenDir, JsonNode entry) {
    String id = text(entry, "id");
    return new Case(id, goldenDir.resolve(text(entry, "file")), text(entry, "sha256"), DAY, null);
  }

  private static List<JsonNode> entries(Path list) throws IOException {
    if (!Files.isRegularFile(list)) {
      throw new IllegalStateException(list + " is missing: tools/windows_test.sh stages golden/" + list.getFileName());
    }
    JsonNode scenes = JSON.readTree(list.toFile()).path("scenes");
    if (!scenes.isArray()) {
      throw new IllegalStateException(list + " has no \"scenes\" list");
    }
    List<JsonNode> entries = new ArrayList<JsonNode>();
    scenes.forEach(entries::add);
    return entries;
  }

  private static JsonNode entry(List<JsonNode> entries, String id) {
    for (JsonNode entry : entries) {
      if (id.equals(entry.path("id").asText())) {
        return entry;
      }
    }
    throw new IllegalStateException("golden/" + SCENE_LIST + " has no home " + id + " for its comparison variants");
  }

  private static String text(JsonNode entry, String field) {
    JsonNode value = entry.get(field);
    if (value == null || !value.isTextual() || value.asText().isEmpty()) {
      throw new IllegalStateException("Scene entry " + entry + " has no \"" + field + "\"");
    }
    return value.asText();
  }
}
