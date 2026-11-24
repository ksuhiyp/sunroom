// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.compare;

import static sh3dgpu.exporter.CatalogLamps.catalogLamp;

import com.eteks.sweethome3d.io.HomeFileRecorder;
import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.HomeFurnitureGroup;
import com.eteks.sweethome3d.model.HomeLight;
import com.eteks.sweethome3d.model.HomePieceOfFurniture;
import com.eteks.sweethome3d.model.LightSource;
import com.eteks.sweethome3d.model.ObserverCamera;
import com.eteks.sweethome3d.model.RecorderException;
import com.eteks.sweethome3d.model.Room;
import com.eteks.sweethome3d.model.Wall;
import com.fasterxml.jackson.databind.JsonNode;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Calendar;
import java.util.Collections;
import java.util.GregorianCalendar;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.TimeZone;
import sh3dgpu.WinTestKit;
import sh3dgpu.exporter.PackageCheck;

/**
 * The calibration homes of contract §8 (calibration plan, steps 1 to 3; Phase 2 Plan 2, Task 11), built in code from
 * SH3D's default catalog and rendered by SunFlow and the GPU through {@link ComparisonWinTest} with
 * {@code -Dsunroom.calibration=true}; tools/compare.py {@code --calibration} measures their patches and writes the
 * ratio table. Never the open home: each home is new, saved under {@code <sunroom.compare>/calib/} (outside git).
 *
 * <p>Every home is one closed room, 250 cm high, its walls outside its outline (so the room is exactly its outline),
 * every surface the neutral grey {@link #SURFACE}, at night (variant {@link ComparisonCases#NIGHT}), seen by the
 * virtual visitor at (50, 50, 170) cm looking at the far corner:
 * <ul>
 *   <li>{@code calib-point-<P>-<colour>}: a 4 x 4 m room, {@link #POINT_LAMP} at its centre, P in {@link #POWERS},
 *       source colour white, red {@code 0xFF0000} or warm {@code 0xFFC080};</li>
 *   <li>{@code calib-mesh-<P>}: the same room, {@link #MESH_LAMP} at its centre;</li>
 *   <li>{@code calib-ceiling-<9|16|36>}: rooms of 9, 16 and 36 m², no lamp, SH3D's ceiling light on;</li>
 *   <li>{@code calib-mixed}: the 4 x 4 m room, one of each lamp at P 0.5, the point source in the mesh lamp's
 *       diffuse colour {@link #MIXED_POINT_COLOUR}, so both lights have the same colour factor;</li>
 *   <li>{@code calib-lamp-glass}, {@code calib-lamp-glass-opaque}, {@code calib-lamp-shade} and {@code calib-lamp-bare}
 *       (Phase 2 Plan 4, Task 11): the 4 x 4 m room, one lamp at its centre at the elevation it was made with, one
 *       home per class of lamp that glows ({@link #LAMP_HOME_PREFIX}). tools/compare.py renders these with the glow on and off
 *       and measures that the room is lit the same ([TH-50]).</li>
 * </ul>
 * Patches, 24 x 24 px around the projection of a world point: {@code floor} under the lamp, or at the room centre
 * ({@code floor-point} and {@code floor-mesh} under each lamp of {@code calib-mixed}), and {@code wall}, on the far
 * wall ({@code y} = the room's side) at 1.25 m, half way along it. The camera's pitch centres the patches vertically.
 *
 * <p>Why grey, not white (contract §8 says a white room): a white room clips SunFlow at the default power already. A
 * point source of power P is a sphere of radiance 5P²/r² · c · h (PR:1423-1428), whose white floor right under it at
 * 2.25 m has radiance about 5.2 P² (8-bit 255 from 1.0), and the mesh lamp's floor about 4 times that at P 1. And
 * SunFlow renders a night with direct light only (no {@code gi.engine} at night with an observer camera,
 * PR:557-577), while the GPU adds every bounce: in a white room the bounces would be most of the GPU's light and
 * would differ between light shapes. {@link #SURFACE} (SunFlow's reflectance 31/255 = 0.12, the GPU's
 * {@code lin(31/255)} = 0.014) keeps SunFlow's patches below 250 except the mesh lamp's floor at P 1, and the GPU's
 * indirect light to about 1 % of its direct light, so the two engines compare the same, direct, light.
 *
 * <p>A home is written only when its file is missing or was built from another recipe (a text beside it, {@code
 * <id>.recipe}): SH3D's file holds write times, so a rewrite changes its SHA-256 and with it the SunFlow cache key
 * ({@link ComparisonCases.Case#referenceName}). Delete {@code calib/} to build every home again.
 */
public final class CalibrationScenes {
  /**
   * "White light source" ({@code eTeks#lightSource}): the first light of the catalog's own list
   * (DefaultFurnitureCatalog.properties, entry 53) with one source and no light-source materials. A 10 cm source at
   * 220 cm whose model is lines only, so nothing of it shades or shows: its source is all there is.
   */
  static final String POINT_LAMP = "eTeks#lightSource";
  /**
   * "Outdoor light" ({@code SpaceMushrooms#uYwtvpcB9QyNjZnYsdCc}): the catalog's only light with light-source
   * materials (entry 150, material {@code Lamp}), 74.4 x 27.8 x 402.2 cm: a pole at one side, its lamp panel at the
   * top, facing up and down.
   */
  static final String MESH_LAMP = "SpaceMushrooms#uYwtvpcB9QyNjZnYsdCc";
  /** Scales the 402 cm Outdoor light to 201 cm, standing on the floor; its lamp panel is then at about 197 cm. */
  static final float MESH_SCALE = 0.5f;
  /** The diffuse colour (Kd) of the Outdoor light's {@code Lamp} material (outdoor-light-18/Outdoor-light-082.mtl). */
  static final double[] MESH_DIFFUSE = {1.00, 0.88, 0.72};
  /** SH3D powers P of the point and mesh lamps. */
  static final float[] POWERS = {0.25f, 0.5f, 1f};
  /** Point source colours, by name. */
  static final Map<String, Integer> COLOURS;
  /** The point source of {@code calib-mixed}: {@link #MESH_DIFFUSE} in bytes. */
  static final int MIXED_POINT_COLOUR = 0xFFE0B8;
  /** The power of both lamps of {@code calib-mixed}. */
  static final float MIXED_POWER = 0.5f;
  /**
   * The lamp homes' lamps (Phase 2 Plan 4, Task 11), found by probing SH3D 7.6.1's default catalog (its 22 lights) with
   * {@code CalibrationScenesWinTest#AC_11_4_exportsEachCatalogLightForClassification} and classing each light's sources
   * with {@code sunroom_render.lamps.plan_lamps}: the first catalog light of each class. Glass plus opaque: "Wall uplight",
   * entry 65 (glass 0.445, opaque 0.40, miss 0.155 of 200 rays), 24 x 12 x 26 cm, made to hang at 165 cm.
   */
  static final String LAMP_GLASS_OPAQUE = "eTeks#wallUplight";
  /**
   * Open shade or hood: "Floor uplight", entry 61 (miss 0.66, glass 0.14, opaque 0.20), 33 x 33 x 181 cm, standing on the
   * floor.
   */
  static final String LAMP_SHADE = "eTeks#floorUplight";
  /**
   * The catalog has no light inside glass (none of its 22 lights is a cover with half of its rays through glass) and no
   * candle, so these two homes copy a lamp out of Alps Hotel, found in {@code AlpsHotel.sh3d} by its object id, which is
   * also its {@code lights.point[].objectId} in the package of the 23 Nov 2026 run (renderer 0.4.0). Inside glass: the
   * first source of that package of this class, a "Wall spotlight" (glass 0.985, one source, made to hang at 124 cm).
   * Bare: its first bare source, the "Candlestick" (three sources, miss 0.83, 0.88 and 0.825 of 200 rays, made to stand at
   * 121 cm).
   */
  static final String ALPS_GLASS_LAMP = "light-890bd31c-d238-40bb-823b-612fddf5f155";
  static final String ALPS_BARE_LAMP = "light-75a72d23-82e1-40d3-90d7-a4888818466e";
  /** Each such lamp's {@code lights()} {@code catalogId} reads {@code alps-hotel:<objectId>}. */
  static final String ALPS_PREFIX = "alps-hotel:";
  /**
   * The patches of each lamp home besides the far wall's: {@code "floor"} under the lamp or {@code "ceiling"} above it,
   * whichever it lights directly. The floor and ceiling patches cannot both be in the image (39 degrees below the eye and
   * 21 above it, in a field 49 degrees tall), so each home has one of them and the wall's. Chosen from the
   * share of each source's rays that reach each patch along an unblocked line (glass lets light through), and checked
   * against a 0.4.0 Standard render of each home (glow off; linear Y of the two patches): glass, floor 0.0092 and wall
   * 0.0027; glass plus opaque, ceiling 0.2707 and wall 0.0168 (the floor 0.0014, bounce only); shade, ceiling 0.3191 and
   * wall 0.0201 (floor 0.0029); bare, ceiling 0.0296 and wall 0.0047 (floor 0.0001). The Wall spotlight lights the floor and
   * the wall but not the ceiling (0.0); the uplights', the shade's and the candle's openings face up.
   */
  private static final String[] LAMP_GLASS_SURFACES = {"floor"};
  private static final String[] LAMP_GLASS_OPAQUE_SURFACES = {"ceiling"};
  private static final String[] LAMP_SHADE_SURFACES = {"ceiling"};
  private static final String[] LAMP_BARE_SURFACES = {"ceiling"};
  /** The lamp classes, worded as {@code sunroom_render.lamps.detail_class} words them. */
  static final String CLASS_INSIDE_GLASS = "inside glass";
  static final String CLASS_GLASS_PLUS_OPAQUE = "glass plus opaque";
  static final String CLASS_OPEN_SHADE = "open shade or hood";
  static final String CLASS_BARE = "bare";
  /** The lamp homes' ids start with this: tools/compare.py renders them with the glow on and off (TH-50). */
  static final String LAMP_HOME_PREFIX = "calib-lamp-";
  /** Every surface: walls (both sides), floor and ceiling. */
  static final int SURFACE = 0x1F1F1F;
  /** The lamp rooms' side, cm. */
  static final int ROOM_SIDE_CM = 400;
  /** The ceiling-light rooms' sides, cm: 9, 16 and 36 m². */
  static final int[] CEILING_SIDES_CM = {300, 400, 600};
  static final float HEIGHT_CM = 250;
  static final float WALL_THICKNESS_CM = 10;
  /** The virtual visitor's eye, cm: SH3D's default observer place (model/Home.java:415). */
  static final double[] EYE_CM = {50, 50, 170};
  /** Towards the far corner, which is at 45 degrees from the eye in every room (Home.java:415's default yaw). */
  static final float YAW = (float) (7 * Math.PI / 4);
  /** SH3D's default field of view, 63 degrees (Home.java:414-416). */
  static final float FIELD_OF_VIEW = (float) Math.toRadians(63);
  static final double WALL_PATCH_ELEVATION_CM = 125;
  /** Where the lamps of {@code calib-mixed} stand, cm: either side of the eye's diagonal, as far from the eye. */
  static final double[] MIXED_POINT_AT = {130, 270};
  static final double[] MIXED_MESH_AT = {270, 130};
  /** A patch's side, pixels. */
  static final int PATCH_PX = 24;
  /** The camera's own date, wall clock 12:00; the night variant makes it 23:00 (ComparisonCases.Case#applyTo). */
  private static final int[] DATE = {2026, Calendar.JANUARY, 15};
  /** Paris: any place where 23:00 in January is night. Radians. */
  private static final float LATITUDE = (float) Math.toRadians(48.8566);
  private static final float LONGITUDE = (float) Math.toRadians(2.3522);
  private static final String TIME_ZONE = "Europe/Paris";
  /** Bump when a home changes in a way its recipe text does not say. */
  private static final String RECIPE_VERSION = "calibration-home v1";

  static {
    Map<String, Integer> colours = new LinkedHashMap<String, Integer>();
    colours.put("white", 0xFFFFFF);
    colours.put("red", 0xFF0000);
    colours.put("warm", 0xFFC080);
    COLOURS = Collections.unmodifiableMap(colours);
  }

  private CalibrationScenes() {
  }

  /** One calibration home: its id, the home, its patches and lights, and the recipe it was built from. */
  public static final class CalibrationCase {
    private final String id;
    private final Home home;
    private final Map<String, double[]> patches;
    private final List<Map<String, Object>> lights;
    private final Map<String, Object> room;
    private final String recipe;

    CalibrationCase(String id, Home home, Map<String, double[]> patches, List<Map<String, Object>> lights,
                    Map<String, Object> room, String recipe) {
      this.id = id;
      this.home = home;
      this.patches = Collections.unmodifiableMap(patches);
      this.lights = Collections.unmodifiableList(lights);
      this.room = Collections.unmodifiableMap(room);
      this.recipe = recipe;
    }

    public String id() {
      return id;
    }

    /** The home, built in code; never one the user has open. */
    public Home home() {
      return home;
    }

    /** Each patch's world point, cm: plan x, plan y, elevation. In order. */
    public Map<String, double[]> patches() {
      return patches;
    }

    /** The lights, as patches.json lists them for tools/compare.py. */
    public List<Map<String, Object>> lights() {
      return lights;
    }

    /** The room: side and height (cm), surface colour. */
    public Map<String, Object> room() {
      return room;
    }

    /** Everything the home is built from, as text: a file built from another recipe is built again. */
    public String recipe() {
      return recipe;
    }

    /**
     * True for the four lamp homes ({@link #LAMP_HOME_PREFIX}): their patches get {@code "lamp": true} in patches.json,
     * which tools/compare.py reads to keep their glow-on against glow-off rows apart from the SunFlow ones (TH-50).
     */
    public boolean isLampHome() {
      return id.startsWith(LAMP_HOME_PREFIX);
    }

    @Override
    public String toString() {
      return id;
    }
  }

  /**
   * Every calibration home, in order: point (power, then colour), mesh, ceiling, mixed, then the four lamp homes
   * ({@link #LAMP_HOME_PREFIX}).
   *
   * @param goldenDir sunroom.golden: the lamp homes of Alps Hotel's lamps read {@code AlpsHotel.sh3d} from it, as {@code
   *     golden/scenes.json} names the file, its SHA-256 checked
   * @throws IllegalStateException if the golden list or Alps Hotel's home is missing or not the one the list names, or a
   *     lamp is not in it
   */
  public static List<CalibrationCase> build(Path goldenDir) throws IOException {
    List<CalibrationCase> cases = new ArrayList<CalibrationCase>();
    double centre = ROOM_SIDE_CM / 2.0;
    for (float power : POWERS) {
      for (Map.Entry<String, Integer> colour : COLOURS.entrySet()) {
        Builder home = new Builder(ROOM_SIDE_CM);
        home.point(centre, centre, power, colour.getValue());
        home.patch("floor", centre, centre, 0);
        cases.add(home.build("calib-point-" + powerName(power) + "-" + colour.getKey()));
      }
    }
    for (float power : POWERS) {
      Builder home = new Builder(ROOM_SIDE_CM);
      home.mesh(centre, centre, power);
      home.patch("floor", centre, centre, 0);
      cases.add(home.build("calib-mesh-" + powerName(power)));
    }
    for (int side : CEILING_SIDES_CM) {
      Builder home = new Builder(side);
      home.ceilingLight();
      home.patch("floor", side / 2.0, side / 2.0, 0);
      cases.add(home.build("calib-ceiling-" + Math.round(side * side / 10000.0)));
    }
    Builder mixed = new Builder(ROOM_SIDE_CM);
    mixed.point(MIXED_POINT_AT[0], MIXED_POINT_AT[1], MIXED_POWER, MIXED_POINT_COLOUR);
    mixed.mesh(MIXED_MESH_AT[0], MIXED_MESH_AT[1], MIXED_POWER);
    mixed.patch("floor-point", MIXED_POINT_AT[0], MIXED_POINT_AT[1], 0);
    mixed.patch("floor-mesh", MIXED_MESH_AT[0], MIXED_MESH_AT[1], 0);
    cases.add(mixed.build("calib-mixed"));
    Home alps = alpsHotel(goldenDir);
    cases.add(lampHome("calib-lamp-glass", alpsLamp(alps, ALPS_GLASS_LAMP), ALPS_PREFIX + ALPS_GLASS_LAMP,
        CLASS_INSIDE_GLASS, LAMP_GLASS_SURFACES));
    cases.add(lampHome("calib-lamp-glass-opaque", catalogLamp(LAMP_GLASS_OPAQUE), LAMP_GLASS_OPAQUE,
        CLASS_GLASS_PLUS_OPAQUE, LAMP_GLASS_OPAQUE_SURFACES));
    cases.add(lampHome("calib-lamp-shade", catalogLamp(LAMP_SHADE), LAMP_SHADE, CLASS_OPEN_SHADE, LAMP_SHADE_SURFACES));
    cases.add(lampHome("calib-lamp-bare", alpsLamp(alps, ALPS_BARE_LAMP), ALPS_PREFIX + ALPS_BARE_LAMP, CLASS_BARE,
        LAMP_BARE_SURFACES));
    return cases;
  }

  /** Alps Hotel's home, read from the golden folder, checked against the list's SHA-256. */
  private static Home alpsHotel(Path goldenDir) throws IOException {
    ComparisonCases.Case golden = ComparisonCases.golden(goldenDir, ComparisonCases.ALPS_HOTEL);
    Path file = golden.homeFile();
    if (!Files.isRegularFile(file)) {
      throw new IllegalStateException(file + " is missing: the lamp homes copy lamps out of Alps Hotel "
          + "(python3 golden/fetch.py)");
    }
    String sha256 = PackageCheck.sha256(file);
    if (!golden.sha256().equals(sha256)) {
      throw new IllegalStateException(file + " is not the home golden/scenes.json names (SHA-256 " + sha256 + ")");
    }
    try {
      return new HomeFileRecorder(0, false, null, false, true).readHome(file.toString());
    } catch (RecorderException error) {
      throw new IOException("Cannot read " + file, error);
    }
  }

  /** A copy of the light of {@code home} with this object id, looked for in furniture groups too. */
  private static HomeLight alpsLamp(Home home, String objectId) {
    HomeLight lamp = find(home.getFurniture(), objectId);
    if (lamp == null) {
      throw new IllegalStateException("Alps Hotel's home has no light with id " + objectId);
    }
    return (HomeLight) lamp.clone();
  }

  private static HomeLight find(List<HomePieceOfFurniture> furniture, String objectId) {
    for (HomePieceOfFurniture piece : furniture) {
      if (piece instanceof HomeFurnitureGroup) {
        HomeLight inGroup = find(((HomeFurnitureGroup) piece).getFurniture(), objectId);
        if (inGroup != null) {
          return inGroup;
        }
      } else if (piece instanceof HomeLight && objectId.equals(piece.getId())) {
        return (HomeLight) piece;
      }
    }
    return null;
  }

  /** {@code 0.25}, {@code 0.5}, {@code 1}: a power as the case ids write it. */
  static String powerName(float power) {
    return power == Math.rint(power) ? Integer.toString((int) power) : Float.toString(power);
  }

  /**
   * One lamp alone in the calibration room, at its centre, at its own elevation: a patch on each of {@code surfaces}
   * ({@code "floor"} under the lamp, {@code "ceiling"} above it) and the far wall's, which every home has. The probe of
   * the catalog's lights (CalibrationScenesWinTest) and the lamp homes are built the same way.
   */
  static CalibrationCase lampHome(String id, HomeLight lamp, String lampId, String lampClass, String... surfaces) {
    Builder home = new Builder(ROOM_SIDE_CM);
    home.lamp(lamp, lampId, lampClass);
    double centre = ROOM_SIDE_CM / 2.0;
    for (String surface : surfaces) {
      home.patch(surface, centre, centre, "ceiling".equals(surface) ? HEIGHT_CM : 0);
    }
    return home.build(id);
  }

  /**
   * The triangles of object {@code objectId} in a package: the index counts of the primitives of its {@code .glb} nodes
   * and their children, divided by 3. A lamp whose model is lines only (SH3D's light sources) has none.
   *
   * @param folder the package's folder
   * @param render its {@code .sh3d_render.json}
   */
  static int lampTriangles(Path folder, JsonNode render, String objectId) throws IOException {
    JsonNode gltf = WinTestKit.glbJson(folder.resolve(PackageCheck.GLB_NAME));
    int triangles = 0;
    for (JsonNode object : render.path("objects")) {
      if (objectId.equals(object.path("id").asText())) {
        List<Integer> nodes = new ArrayList<Integer>();
        object.path("nodes").forEach(node -> nodes.add(node.asInt()));
        for (int i = 0; i < nodes.size(); i++) {  // the list grows as children are met
          JsonNode node = gltf.path("nodes").get(nodes.get(i));
          node.path("children").forEach(child -> nodes.add(child.asInt()));
          for (JsonNode primitive : gltf.path("meshes").path(node.path("mesh").asInt(-1)).path("primitives")) {
            triangles += gltf.path("accessors").path(primitive.path("indices").asInt()).path("count").asInt() / 3;
          }
        }
      }
    }
    return triangles;
  }

  /**
   * Saves {@code calibration}'s home as {@code <dir>/<id>.sh3d}, unless that file exists and {@code <id>.recipe}
   * beside it holds the same recipe. The home and then the recipe go through temporary files moved into place, so a
   * run that stops half way leaves no recipe naming a file it did not write.
   *
   * @return the home file
   */
  public static Path save(CalibrationCase calibration, Path dir) throws IOException {
    Files.createDirectories(dir);
    Path file = dir.resolve(calibration.id() + ".sh3d");
    Path recipe = dir.resolve(calibration.id() + ".recipe");
    if (Files.isRegularFile(file) && Files.isRegularFile(recipe)
        && new String(Files.readAllBytes(recipe), StandardCharsets.UTF_8).equals(calibration.recipe())) {
      return file;
    }
    Files.deleteIfExists(recipe);
    Path temporary = Files.createTempFile(dir, calibration.id(), ".sh3d.tmp");
    try {
      new HomeFileRecorder(0, false, null, false, true).writeHome(calibration.home(), temporary.toString());
      Files.move(temporary, file, StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
    } catch (RecorderException error) {
      throw new IOException("Cannot write " + file, error);
    } finally {
      Files.deleteIfExists(temporary);
    }
    Path recipeTemporary = Files.createTempFile(dir, calibration.id(), ".recipe.tmp");
    try {
      Files.write(recipeTemporary, calibration.recipe().getBytes(StandardCharsets.UTF_8));
      Files.move(recipeTemporary, recipe, StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
    } finally {
      Files.deleteIfExists(recipeTemporary);
    }
    return file;
  }

  /**
   * Where {@code world} (cm: plan x, plan y, elevation) lands in a {@code width} x {@code height} image of
   * {@code camera}, a pinhole as SunFlow places it (PR:600-628: eye at (x, z, y), the point looked at
   * {@code (x - sin(yaw) cos(pitch), z - sin(pitch), y + cos(yaw) cos(pitch))}, {@code fov} the horizontal field of
   * view) and the exporter does (CameraExporter). Pixel coordinates from the image's top left corner, x right, y
   * down; pixel (i, j) covers [i, i + 1) x [j, j + 1).
   *
   * @return {x, y}, or null if the point is behind the camera
   */
  public static double[] project(Camera camera, double[] world, int width, int height) {
    double yaw = camera.getYaw();
    double pitch = camera.getPitch();
    double[] forward = {-Math.sin(yaw) * Math.cos(pitch), Math.cos(yaw) * Math.cos(pitch), -Math.sin(pitch)};
    double[] right = {-Math.cos(yaw), -Math.sin(yaw), 0};
    double[] up = {-Math.sin(yaw) * Math.sin(pitch), Math.cos(yaw) * Math.sin(pitch), Math.cos(pitch)};
    double[] d = {world[0] - camera.getX(), world[1] - camera.getY(), world[2] - camera.getZ()};
    double depth = dot(d, forward);
    if (depth <= 0) {
      return null;
    }
    double focal = width / 2.0 / Math.tan(camera.getFieldOfView() / 2);
    return new double[] {width / 2.0 + focal * dot(d, right) / depth, height / 2.0 - focal * dot(d, up) / depth};
  }

  /**
   * patches.json for {@code calibration} as {@code camera} sees it in a {@code width} x {@code height} image: the
   * case, its room and lights, and per patch its world point, its projection and its box
   * ({@code [x, y, width, height]}, pixels, {@link #PATCH_PX} square, centred on the projection); the patches of a lamp
   * home ({@link CalibrationCase#isLampHome}) also carry {@code "lamp": true}, which tools/compare.py reads to keep them
   * apart from the SunFlow ratio rows.
   *
   * @throws IllegalStateException if a box is not wholly inside the image
   */
  public static Map<String, Object> patchesJson(CalibrationCase calibration, Camera camera, int width, int height) {
    List<Map<String, Object>> patches = new ArrayList<Map<String, Object>>();
    for (Map.Entry<String, double[]> patch : calibration.patches().entrySet()) {
      double[] centre = project(camera, patch.getValue(), width, height);
      int x = centre == null ? -1 : (int) Math.round(centre[0] - PATCH_PX / 2.0);
      int y = centre == null ? -1 : (int) Math.round(centre[1] - PATCH_PX / 2.0);
      if (x < 0 || y < 0 || x + PATCH_PX > width || y + PATCH_PX > height) {
        throw new IllegalStateException(calibration.id() + ": patch " + patch.getKey() + " at "
            + Arrays.toString(patch.getValue()) + " cm lands at " + Arrays.toString(centre) + ", outside the "
            + width + " x " + height + " image");
      }
      Map<String, Object> entry = new LinkedHashMap<String, Object>();
      entry.put("name", patch.getKey());
      entry.put("world_cm", patch.getValue());
      entry.put("centre_px", centre);
      entry.put("box", new int[] {x, y, PATCH_PX, PATCH_PX});
      if (calibration.isLampHome()) {
        entry.put("lamp", true);
      }
      patches.add(entry);
    }
    Map<String, Object> json = new LinkedHashMap<String, Object>();
    json.put("id", calibration.id());
    json.put("width", width);
    json.put("height", height);
    json.put("room", calibration.room());
    json.put("lights", calibration.lights());
    json.put("patches", patches);
    return json;
  }

  // ---- building ----

  /** One home: the room, then lamps or the ceiling light, then patches; {@link #build} adds the camera. */
  private static final class Builder {
    private final Home home = new Home();
    private final int side;
    private final Map<String, double[]> patches = new LinkedHashMap<String, double[]>();
    private final List<Map<String, Object>> lights = new ArrayList<Map<String, Object>>();
    private final StringBuilder recipe = new StringBuilder(RECIPE_VERSION).append('\n');

    Builder(int side) {
      this.side = side;
      float near = -WALL_THICKNESS_CM / 2;
      float far = side + WALL_THICKNESS_CM / 2;
      float[][] corners = {{near, near}, {far, near}, {far, far}, {near, far}};
      Wall[] walls = new Wall[corners.length];
      for (int i = 0; i < corners.length; i++) {
        float[] to = corners[(i + 1) % corners.length];
        walls[i] = new Wall(corners[i][0], corners[i][1], to[0], to[1], WALL_THICKNESS_CM, HEIGHT_CM);
        walls[i].setLeftSideColor(SURFACE);
        walls[i].setRightSideColor(SURFACE);
        home.addWall(walls[i]);
      }
      for (int i = 0; i < walls.length; i++) {
        Wall next = walls[(i + 1) % walls.length];
        walls[i].setWallAtEnd(next);
        next.setWallAtStart(walls[i]);
      }
      Room room = new Room(new float[][] {{0, 0}, {side, 0}, {side, side}, {0, side}});
      room.setFloorColor(SURFACE);
      room.setCeilingColor(SURFACE);
      home.addRoom(room);
      home.getEnvironment().setLightColor(0xD0D0D0);  // SH3D's default home light colour: factor 1 (contract §7)
      home.getEnvironment().setCeillingLightColor(0);  // a new Home has it on (HomeEnvironment:139)
      recipe.append(String.format(Locale.ROOT, "room %d x %d x %.1f cm, walls %.1f cm outside, surface %06X%n", side,
          side, HEIGHT_CM, WALL_THICKNESS_CM, SURFACE));
    }

    void point(double x, double y, float power, int colour) {
      HomeLight lamp = catalogLamp(POINT_LAMP);
      lamp.setX((float) x);
      lamp.setY((float) y);
      lamp.setPower(power);
      LightSource source = lamp.getLightSources()[0];
      lamp.setLightSources(new LightSource[] {
        new LightSource(source.getX(), source.getY(), source.getZ(), colour, source.getDiameter())});
      home.addPieceOfFurniture(lamp);
      double elevation = lamp.getElevation() + source.getZ() * lamp.getHeight();
      Map<String, Object> light = new LinkedHashMap<String, Object>();
      light.put("type", "point");
      light.put("catalogId", POINT_LAMP);
      light.put("power", power);
      light.put("colour", String.format(Locale.ROOT, "#%06X", colour));
      light.put("centre_cm", new double[] {x, y, elevation});
      lights.add(light);
      recipe.append(String.format(Locale.ROOT, "point %s at %.2f, %.2f, %.2f cm, P %s, colour %06X%n", POINT_LAMP, x,
          y, elevation, powerName(power), colour));
    }

    /**
     * The mesh lamp at (x, y), turned so that its pole (model x -37.2 to -26.1 cm of +-37.2: the lamp's -x side)
     * stands behind its lamp panel as the eye sees it, off the floor patch under the panel.
     */
    void mesh(double x, double y, float power) {
      HomeLight lamp = catalogLamp(MESH_LAMP);
      lamp.scale(MESH_SCALE);
      lamp.setX((float) x);
      lamp.setY((float) y);
      // The pole is on the lamp's -x side: turn that side away from the eye (local x maps to (cos a, sin a))
      double angle = Math.atan2(-(y - EYE_CM[1]), -(x - EYE_CM[0]));
      lamp.setAngle((float) angle);
      lamp.setPower(power);
      home.addPieceOfFurniture(lamp);
      Map<String, Object> light = new LinkedHashMap<String, Object>();
      light.put("type", "mesh");
      light.put("catalogId", MESH_LAMP);
      light.put("power", power);
      light.put("diffuse", MESH_DIFFUSE);
      light.put("materials", lamp.getLightSourceMaterialNames());
      light.put("at_cm", new double[] {x, y});
      lights.add(light);
      recipe.append(String.format(Locale.ROOT, "mesh %s x %.2f at %.2f, %.2f cm, angle %.6f, P %s%n", MESH_LAMP,
          MESH_SCALE, x, y, angle, powerName(power)));
    }

    /**
     * One lamp at the room's centre, at the elevation it was made with (a catalog light's own, the candle's in its
     * home). {@code lampId} names it for tools: a catalog id, or {@code alps-hotel:<objectId>}; {@code lampClass} is the
     * class the probe found, as {@code lamps.detail_class} words it.
     */
    void lamp(HomeLight lamp, String lampId, String lampClass) {
      double centre = side / 2.0;
      lamp.setX((float) centre);
      lamp.setY((float) centre);
      home.addPieceOfFurniture(lamp);
      List<String> colours = new ArrayList<String>();
      for (LightSource source : lamp.getLightSources()) {
        colours.add(String.format(Locale.ROOT, "#%06X", source.getColor() & 0xFFFFFF));
      }
      Map<String, Object> light = new LinkedHashMap<String, Object>();
      light.put("kind", "lamp");
      light.put("catalogId", lampId);
      light.put("class", lampClass);
      light.put("power", lamp.getPower());
      light.put("colours", colours);
      light.put("centre_cm", new double[] {centre, centre, lamp.getElevation()});
      lights.add(light);
      recipe.append(String.format(Locale.ROOT, "lamp %s class %s at %.2f, %.2f cm, elevation %.2f, angle %.6f, size "
          + "%.2f x %.2f x %.2f cm, P %s, source colours %s%n", lampId, lampClass, centre, centre, lamp.getElevation(),
          lamp.getAngle(), lamp.getWidth(), lamp.getDepth(), lamp.getHeight(), powerName(lamp.getPower()), colours));
    }

    void ceilingLight() {
      home.getEnvironment().setCeillingLightColor(ComparisonCases.CEILING_LIGHT_ON);
      Map<String, Object> light = new LinkedHashMap<String, Object>();
      light.put("type", "ceiling");
      light.put("colour", String.format(Locale.ROOT, "#%06X", ComparisonCases.CEILING_LIGHT_ON));
      light.put("area_m2", side * side / 10000.0);
      lights.add(light);
      recipe.append(String.format(Locale.ROOT, "ceiling light %06X%n", ComparisonCases.CEILING_LIGHT_ON));
    }

    void patch(String name, double x, double y, double elevation) {
      patches.put(name, new double[] {x, y, elevation});
    }

    CalibrationCase build(String id) {
      patches.put("wall", new double[] {side / 2.0, side, WALL_PATCH_ELEVATION_CM});
      double lowest = Double.NEGATIVE_INFINITY;
      double highest = Double.POSITIVE_INFINITY;
      for (double[] point : patches.values()) {
        double depression = Math.atan2(EYE_CM[2] - point[2], Math.hypot(point[0] - EYE_CM[0], point[1] - EYE_CM[1]));
        lowest = Math.max(lowest, depression);
        highest = Math.min(highest, depression);
      }
      float pitch = (float) ((lowest + highest) / 2);
      ObserverCamera camera = home.getObserverCamera();
      camera.setX((float) EYE_CM[0]);
      camera.setY((float) EYE_CM[1]);
      camera.setZ((float) EYE_CM[2]);
      camera.setYaw(YAW);
      camera.setPitch(pitch);
      camera.setFieldOfView(FIELD_OF_VIEW);
      Calendar wallClock = new GregorianCalendar(TimeZone.getTimeZone("UTC"));
      wallClock.clear();
      wallClock.set(DATE[0], DATE[1], DATE[2], 12, 0, 0);
      camera.setTime(wallClock.getTimeInMillis());
      home.setCamera(camera);
      home.getCompass().setLatitude(LATITUDE);
      home.getCompass().setLongitude(LONGITUDE);
      home.getCompass().setTimeZone(TIME_ZONE);
      recipe.append(String.format(Locale.ROOT, "camera %.1f, %.1f, %.1f cm, yaw %.6f, pitch %.6f, fov %.6f, %tF 12:00 "
          + "%s (%.6f, %.6f)%n", EYE_CM[0], EYE_CM[1], EYE_CM[2], YAW, pitch, FIELD_OF_VIEW, wallClock, TIME_ZONE,
          LATITUDE, LONGITUDE));
      for (Map.Entry<String, double[]> patch : patches.entrySet()) {
        recipe.append("patch ").append(patch.getKey()).append(' ').append(Arrays.toString(patch.getValue()))
            .append('\n');
      }
      Map<String, Object> room = new LinkedHashMap<String, Object>();
      room.put("side_cm", side);
      room.put("height_cm", HEIGHT_CM);
      room.put("surface", String.format(Locale.ROOT, "#%06X", SURFACE));
      return new CalibrationCase(id, home, patches, lights, room, recipe.toString());
    }
  }

  private static double dot(double[] a, double[] b) {
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  }
}
