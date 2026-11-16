// SPDX-License-Identifier: GPL-2.0-or-later
// Phase 0 throwaway (UC-02, AC-02-1): export a home for a pyluxcore test render.
// Geometry: SH3D's own OBJWriter on the photo-renderer object graph (G1, G2, G3).
// Lights, sun and camera: scene.json in Java 3D coordinates (cm, Y-up).
// The real exporter (glTF + SH3D_render, docs/scene-contract.md) is Phase 1 work.

import com.eteks.sweethome3d.io.HomeFileRecorder;
import com.eteks.sweethome3d.j3d.Ground3D;
import com.eteks.sweethome3d.j3d.OBJWriter;
import com.eteks.sweethome3d.j3d.Object3DBranchFactory;
import com.eteks.sweethome3d.j3d.Room3D;
import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.Compass;
import com.eteks.sweethome3d.model.DimensionLine;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.HomeEnvironment;
import com.eteks.sweethome3d.model.HomeFurnitureGroup;
import com.eteks.sweethome3d.model.HomeLight;
import com.eteks.sweethome3d.model.HomePieceOfFurniture;
import com.eteks.sweethome3d.model.Level;
import com.eteks.sweethome3d.model.LightSource;
import com.eteks.sweethome3d.model.ObserverCamera;
import com.eteks.sweethome3d.model.Room;
import com.eteks.sweethome3d.model.Selectable;
import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import javax.media.j3d.Node;
import javax.media.j3d.Transform3D;
import javax.media.j3d.TransformGroup;
import javax.vecmath.Vector3f;

/** Usage: ExportForLux scene.sh3d outDir */
public final class ExportForLux {
  public static void main(String[] args) throws Exception {
    File outDir = new File(args[1]);
    outDir.mkdirs();
    Home home = new HomeFileRecorder().readHome(args[0]).clone();
    home.setSelectedItems(Collections.<Selectable>emptyList());           // PhotoPanel:798-800
    HomeEnvironment env = home.getEnvironment();
    env.setSubpartSizeUnderLight(0);                                      // G1, PR:221-223
    final boolean aerial = !(home.getCamera() instanceof ObserverCamera);

    // G2: copy of AbstractPhotoRenderer.PhotoObject3DFactory (APR:534-549)
    Object3DBranchFactory factory = new Object3DBranchFactory() {
      @Override
      public boolean isDrawingModeEnabled() {
        return false;
      }

      @Override
      public Object createObject3D(Home h, Selectable item, boolean wait) {
        if (item instanceof Room) {
          return new Room3D((Room)item, h, aerial, wait);
        } else if (item instanceof DimensionLine) {
          return null;
        }
        return super.createObject3D(h, item, wait);
      }
    };

    List<Selectable> items = new ArrayList<Selectable>();
    for (Selectable item : home.getSelectableViewableItems()) {         // G15, PR:227
      if (item instanceof HomeFurnitureGroup) {
        for (HomePieceOfFurniture piece : ((HomeFurnitureGroup)item).getAllFurniture()) {
          if (!(piece instanceof HomeFurnitureGroup)) {
            items.add(piece);
          }
        }
      } else {
        items.add(item);
      }
    }

    OBJWriter obj = new OBJWriter(new File(outDir, "scene.obj"), "Sunroom Phase 0 export", -1);
    int n = 0;
    for (Selectable item : items) {
      Node node = (Node)factory.createObject3D(home, item, true);
      if (node != null) {
        String kind = item instanceof HomePieceOfFurniture ? "piece" : item.getClass().getSimpleName().toLowerCase(Locale.ROOT);
        obj.writeNode(node, kind + "_" + ++n);
      }
    }
    // G3: ground 1E7 cm wide, 0.1 cm below floors (PR:258-264)
    Transform3D down = new Transform3D();
    down.setTranslation(new Vector3f(0, -0.1f, 0));
    TransformGroup ground = new TransformGroup(down);
    ground.addChild(new Ground3D(home, -1E7f / 2, -1E7f / 2, 1E7f, 1E7f, true));
    obj.writeNode(ground, "ground");
    obj.close();

    StringBuilder json = new StringBuilder("{\n");
    Camera camera = home.getCamera();
    json.append(cameraJson(camera)).append(",\n");
    json.append(sunJson(home.getCompass(), camera)).append(",\n");
    json.append(String.format(Locale.ROOT, "\"lightColor\": %d, \"groundColor\": %d, \"skyColor\": %d, \"hasSkyTexture\": %b,\n",
        env.getLightColor(), env.getGroundColor(), env.getSkyColor(), env.getSkyTexture() != null));
    json.append(lightsJson(home)).append("\n}\n");
    Files.write(new File(outDir, "scene.json").toPath(), json.toString().getBytes(StandardCharsets.UTF_8));
    System.out.println("exported " + n + " items to " + outDir);
    System.exit(0);
  }

  /** Eye, target, up and horizontal FOV in Java 3D space, as PhotoRenderer builds them (PR:600-626). */
  private static String cameraJson(Camera c) {
    float pitch = c.getLens() == Camera.Lens.SPHERICAL ? 0 : c.getPitch();
    double fov = c.getFieldOfView() == 0 ? Math.PI * 63 / 180 : c.getFieldOfView();  // HomeComponent3D:1193-1195
    double[] f = {-Math.sin(c.getYaw()) * Math.cos(pitch), -Math.sin(pitch), Math.cos(c.getYaw()) * Math.cos(pitch)};
    return String.format(Locale.ROOT,
        "\"camera\": {\"eye\": [%f, %f, %f], \"forward\": [%f, %f, %f], \"yaw\": %f, \"hfovDeg\": %f, \"lens\": \"%s\", \"kind\": \"%s\"}",
        c.getX(), c.getZ(), c.getY(), f[0], f[1], f[2], c.getYaw(), Math.toDegrees(fov), c.getLens(),
        c instanceof ObserverCamera ? "observer" : "top");
  }

  /** Copy of AbstractPhotoRenderer.getSunDirection (APR:278-285). */
  private static String sunJson(Compass compass, Camera camera) {
    long time = Camera.convertTimeToTimeZone(camera.getTime(), compass.getTimeZone());
    float elevation = compass.getSunElevation(time);
    double azimuth = compass.getSunAzimuth(time) + compass.getNorthDirection() - Math.PI / 2;
    return String.format(Locale.ROOT, "\"sun\": {\"dir\": [%f, %f, %f], \"elevationDeg\": %f}",
        Math.cos(azimuth) * Math.cos(elevation), Math.sin(elevation), Math.sin(azimuth) * Math.cos(elevation),
        Math.toDegrees(elevation));
  }

  /** Point light sources placed as PhotoRenderer does (PR:362-438, 1420-1448; ModelManager:656-718). */
  private static String lightsJson(Home home) {
    StringBuilder json = new StringBuilder("\"lights\": [");
    int skippedRotated = 0;
    int skippedMesh = 0;
    List<HomeLight> lights = new ArrayList<HomeLight>();
    for (HomePieceOfFurniture piece : home.getFurniture()) {
      collectLights(piece, lights);
    }
    boolean first = true;
    for (HomeLight light : lights) {
      Level level = light.getLevel();
      if (light.getPower() <= 0 || (level != null && !level.isViewableAndVisible()) || !light.isVisible()) {
        continue;
      }
      if (light.getLightSourceMaterialNames().length > 0) {
        skippedMesh++;                       // mesh lights (G10/G16): not in this Phase 0 test
        continue;
      }
      if (light.isHorizontallyRotated()) {
        skippedRotated++;                    // needs model bounds (ModelManager:668-693)
        continue;
      }
      float width = light.isModelMirrored() ? -light.getWidth() : light.getWidth();
      double cos = Math.cos(-light.getAngle());
      double sin = Math.sin(-light.getAngle());
      float levelElevation = level != null ? level.getElevation() : 0;
      for (LightSource source : light.getLightSources()) {
        double nx = (source.getX() - 0.5f) * width;              // PR:1446-1448, then scale
        double ny = (source.getZ() - 0.5f) * light.getHeight();
        double nz = (0.5f - source.getY()) * light.getDepth();
        double x = cos * nx + sin * nz + light.getX();           // rotY(-angle), then translate
        double y = ny + light.getElevation() + light.getHeight() / 2 + levelElevation;
        double z = -sin * nx + cos * nz + light.getY();
        float radius = source.getDiameter() != null ? source.getDiameter() * light.getWidth() / 2 : 3.25f;
        json.append(first ? "\n  " : ",\n  ").append(String.format(Locale.ROOT,
            "{\"pos\": [%f, %f, %f], \"radius\": %f, \"color\": %d, \"power\": %f}",
            x, y, z, radius, source.getColor(), light.getPower()));
        first = false;
      }
    }
    return json.append("\n], \"skippedRotatedLights\": ").append(skippedRotated)
        .append(", \"skippedMeshLights\": ").append(skippedMesh).toString();
  }

  private static void collectLights(HomePieceOfFurniture piece, List<HomeLight> lights) {
    if (piece instanceof HomeFurnitureGroup) {
      for (HomePieceOfFurniture child : ((HomeFurnitureGroup)piece).getFurniture()) {
        collectLights(child, lights);
      }
    } else if (piece instanceof HomeLight) {
      lights.add((HomeLight)piece);
    }
  }
}
