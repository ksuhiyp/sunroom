// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.compare;

import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.Compass;
import com.eteks.sweethome3d.model.Home;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Calendar;
import java.util.GregorianCalendar;
import java.util.HashSet;
import java.util.List;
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
 * a low sun ({@link #LOW_SUN}, golden-hour warmth) and dusk with the lamps on ({@link #DUSK}, mixed light). A variant
 * changes the snapshot clone only, never the home or its file. {@link #calibration}
 * gives the calibration homes of contract §8 instead ({@link CalibrationScenes}).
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
  /** LuxCore's sun is r/g 1.86 at about 15 degrees (look diagnosis): golden-hour warmth to be judged. */
  static final double LOW_SUN_ELEVATION_DEG = 15;
  /** Still above TH-11, so the sun stays on, with the lamps lit: the mixed light D4 was chosen for. */
  static final double DUSK_ELEVATION_DEG = 4;
  private static final long MINUTE_MS = 60_000L;
  private static final int MINUTES_A_DAY = 24 * 60;
  /** The colour SH3D's photo panel gives the ceiling light when its checkbox is ticked (swing/PhotoPanel.java:449). */
  static final int CEILING_LIGHT_ON = 0xD0D0D0;
  /** golden/scenes.json and golden/local-scenes.json, which tools/windows_test.sh stages into sunroom.golden. */
  static final String SCENE_LIST = "scenes.json";
  static final String LOCAL_LIST = "local-scenes.json";
  /** The golden homes the variants are made of. */
  private static final String EXAMPLE7 = "example7";
  private static final String MODERN_FLAT = "modern-flat";
  private static final int SHA_PREFIX = 12;

  private static final ObjectMapper JSON = new ObjectMapper();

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

    /**
     * @param id the case's id, unique among the cases: a home's id, or the home's id and the variant
     * @param homeFile the {@code .sh3d} file
     * @param sha256 its SHA-256, lowercase hex
     * @param variant {@link #DAY}, {@link #NIGHT}, {@link #LOW_SUN} or {@link #DUSK}
     * @param ceilingLights the ceiling light on or off, or null for the home's own setting
     */
    public Case(String id, Path homeFile, String sha256, String variant, Boolean ceilingLights) {
      this(id, homeFile, sha256, variant, ceilingLights, null);
    }

    /**
     * A case of a calibration home: as {@link #Case(String, Path, String, String, Boolean)}, plus the calibration
     * case the home was built from (its patches and lights).
     */
    public Case(String id, Path homeFile, String sha256, String variant, Boolean ceilingLights,
                CalibrationCase calibration) {
      if (!Arrays.asList(DAY, NIGHT, LOW_SUN, DUSK).contains(variant)) {
        throw new IllegalArgumentException("Variant '" + variant + "' of " + id
            + " is not day, night, lowsun or dusk");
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

    /** The ceiling setting as a word: {@code on}, {@code off}, or {@code home} for the home's own. */
    public String ceiling() {
      return ceilingLights == null ? "home" : ceilingLights ? "on" : "off";
    }

    /**
     * The SunFlow reference's file name without extension, its cache key:
     * {@code <id>-<sha12>-<w>x<h>-<variant>-<ceiling>}.
     */
    public String referenceName(int width, int height) {
      return id + "-" + sha256.substring(0, SHA_PREFIX) + "-" + width + "x" + height + "-" + variant + "-"
          + ceiling();
    }

    /**
     * Applies the variant and the ceiling setting to {@code clone}, the snapshot clone (never the open home). Night:
     * the clone's camera, the one SunFlow and the exporter render, is set to {@link #NIGHT_HOUR}:00 on its own date.
     * SH3D stores a camera time as the compass zone's wall clock read in a UTC calendar ({@code Camera.getTime},
     * converted with {@code Camera.convertTimeToTimeZone}, model/Camera.java:291-303), so the hour is set in UTC.
     * Low sun and dusk: the time {@link #timeForElevation} gives for their elevation. Ceiling: the clone's ceiling light
     * colour as the photo panel's checkbox sets it (swing/PhotoPanel.java:449).
     */
    public void applyTo(Home clone) {
      if (LOW_SUN.equals(variant) || DUSK.equals(variant)) {
        clone.getCamera().setTime(timeForElevation(clone,
            LOW_SUN.equals(variant) ? LOW_SUN_ELEVATION_DEG : DUSK_ELEVATION_DEG));
      }
      if (isNight()) {
        Camera camera = clone.getCamera();
        Calendar wallClock = new GregorianCalendar(TimeZone.getTimeZone("UTC"));
        wallClock.setTimeInMillis(camera.getTime());
        wallClock.set(Calendar.HOUR_OF_DAY, NIGHT_HOUR);
        wallClock.set(Calendar.MINUTE, 0);
        wallClock.set(Calendar.SECOND, 0);
        wallClock.set(Calendar.MILLISECOND, 0);
        camera.setTime(wallClock.getTimeInMillis());
      }
      if (ceilingLights != null) {
        clone.getEnvironment().setCeillingLightColor(ceilingLights ? CEILING_LIGHT_ON : 0);
      }
    }

    @Override
    public String toString() {
      return id;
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

  /**
   * Every comparison case, in order: the required golden homes, the local homes, then {@code example7-night},
   * {@code modern-flat-night}, {@code modern-flat-ceiling-off}, {@code modern-flat-night-ceiling-off},
   * {@code example7-low-sun} and {@code example7-dusk}.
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
        cases.add(day(goldenDir, entry));
      }
    }
    Case example7 = day(goldenDir, entry(golden, EXAMPLE7));
    Case modernFlat = day(goldenDir, entry(golden, MODERN_FLAT));
    cases.addAll(Arrays.asList(
        new Case(EXAMPLE7 + "-night", example7.homeFile(), example7.sha256(), NIGHT, null),
        new Case(MODERN_FLAT + "-night", modernFlat.homeFile(), modernFlat.sha256(), NIGHT, null),
        new Case(MODERN_FLAT + "-ceiling-off", modernFlat.homeFile(), modernFlat.sha256(), DAY, Boolean.FALSE),
        new Case(MODERN_FLAT + "-night-ceiling-off", modernFlat.homeFile(), modernFlat.sha256(), NIGHT,
            Boolean.FALSE),
        new Case(EXAMPLE7 + "-low-sun", example7.homeFile(), example7.sha256(), LOW_SUN, null),
        new Case(EXAMPLE7 + "-dusk", example7.homeFile(), example7.sha256(), DUSK, Boolean.TRUE)));

    Set<String> ids = new HashSet<String>();
    for (Case comparison : cases) {
      if (!ids.add(comparison.id())) {
        throw new IllegalStateException("Comparison case " + comparison.id() + " is listed twice");
      }
    }
    return cases;
  }

  /**
   * The calibration homes of contract §8 ({@link CalibrationScenes#build}), each saved as {@code <calibDir>/<id>.sh3d}
   * unless it is there from the same recipe ({@link CalibrationScenes#save}), at night ({@link #NIGHT}) with the
   * home's own ceiling setting (on in the {@code calib-ceiling-*} homes only).
   *
   * @param calibDir {@code <sunroom.compare>/calib}: outside git, never the jobs folder
   */
  public static List<Case> calibration(Path calibDir) throws IOException {
    List<Case> cases = new ArrayList<Case>();
    for (CalibrationCase calibration : CalibrationScenes.build()) {
      Path file = CalibrationScenes.save(calibration, calibDir);
      cases.add(new Case(calibration.id(), file, PackageCheck.sha256(file), NIGHT, null, calibration));
    }
    return cases;
  }

  /**
   * The image shape SH3D's photo panel uses for {@code lens} (swing/PhotoPanel.java:829-835), for both engines:
   * {@link #WIDTH} x {@link #HEIGHT}, a fisheye square, a spherical one 2:1. Until the GPU renders these lenses
   * (Plan 3), a fisheye or spherical case compares SunFlow's lens image with a GPU pinhole one of the same shape:
   * its brightness is judged, not its framing.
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
