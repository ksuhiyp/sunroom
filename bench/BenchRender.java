// SPDX-License-Identifier: GPL-2.0-or-later
// Phase 0 baseline (UC-01, AC-01-1): render one golden scene with one of SH3D's own photo
// renderers, the way the photo dialog does (PhotoPanel:797-844), and record time and memory.

import com.eteks.sweethome3d.io.HomeFileRecorder;
import com.eteks.sweethome3d.j3d.AbstractPhotoRenderer;
import com.eteks.sweethome3d.j3d.PhotoRenderer;
import com.eteks.sweethome3d.j3d.YafarayRenderer;
import com.eteks.sweethome3d.model.Camera;
import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.ObserverCamera;
import com.eteks.sweethome3d.model.Selectable;
import java.awt.image.BufferedImage;
import java.io.BufferedReader;
import java.io.File;
import java.io.InputStreamReader;
import java.io.PrintWriter;
import java.io.StringWriter;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;
import javax.imageio.ImageIO;

/**
 * Usage: BenchRender --scene F.sh3d --engine sunflow|yafaray --quality LOW|HIGH
 *                    --size N --out image.png --result result.json
 * Writes one JSON object to --result (javaw.exe has no console). Exit code 0 = ok.
 */
public final class BenchRender {
  public static void main(String[] args) {
    Map<String, String> opt = parse(args);
    Map<String, Object> result = new LinkedHashMap<String, Object>();
    int exit = 1;
    try {
      // Lets the driver kill exactly this process on timeout (SH3D itself is also javaw.exe)
      Files.write(Paths.get(opt.get("result") + ".pid"),
          String.valueOf(ProcessHandle.current().pid()).getBytes(StandardCharsets.US_ASCII));
      String engine = opt.get("engine");
      AbstractPhotoRenderer.Quality quality = AbstractPhotoRenderer.Quality.valueOf(opt.get("quality"));
      int size = Integer.parseInt(opt.get("size"));
      String rendererClass = "sunflow".equals(engine) ? PhotoRenderer.class.getName()
          : "yafaray".equals(engine) ? YafarayRenderer.class.getName() : null;
      if (rendererClass == null) {
        throw new IllegalArgumentException("unknown engine " + engine);
      }

      long t0 = System.nanoTime();
      Home loaded = new HomeFileRecorder().readHome(opt.get("scene"));
      // Same snapshot as the photo dialog: a clone with an empty selection (PhotoPanel:798-800)
      Home home = loaded.clone();
      home.setSelectedItems(Collections.<Selectable>emptyList());
      long t1 = System.nanoTime();

      AbstractPhotoRenderer renderer = AbstractPhotoRenderer.createInstance(rendererClass, home, null, quality);
      if (!renderer.getClass().getName().equals(rendererClass)) {
        throw new IllegalStateException(engine + " unavailable; SH3D fell back to " + renderer.getClass().getName());
      }
      Camera camera = home.getCamera();
      BufferedImage image = new BufferedImage(size, size, BufferedImage.TYPE_INT_RGB);
      long t2 = System.nanoTime();
      renderer.render(image, camera, null);   // includes scene export to the engine
      long t3 = System.nanoTime();
      renderer.dispose();
      ImageIO.write(image, "png", new File(opt.get("out")));

      result.put("status", "ok");
      result.put("load_s", seconds(t1 - t0));
      result.put("render_s", seconds(t3 - t2));
      result.put("camera", camera instanceof ObserverCamera ? "observer" : "top");
      result.put("lens", camera.getLens().name());
      exit = 0;
    } catch (Throwable ex) {
      StringWriter trace = new StringWriter();
      ex.printStackTrace(new PrintWriter(trace));
      result.put("status", "error");
      result.put("error", trace.toString());
    }
    result.put("peak_memory_mb", peakMemoryMb());
    result.put("heap_max_mb", Runtime.getRuntime().maxMemory() >> 20);
    result.put("cpus", Runtime.getRuntime().availableProcessors());
    result.put("java", System.getProperty("java.vendor") + " " + System.getProperty("java.version"));
    result.put("os", System.getProperty("os.name") + " " + System.getProperty("os.version"));
    try {
      Files.write(Paths.get(opt.get("result")), toJson(result).getBytes(StandardCharsets.UTF_8));
    } catch (Exception ex) {
      exit = 2;
    }
    System.exit(exit);
  }

  /** Peak resident memory of this process, in MB: VmHWM on Linux, PeakWorkingSet64 on Windows. */
  private static long peakMemoryMb() {
    try {
      if (System.getProperty("os.name").startsWith("Windows")) {
        Process p = new ProcessBuilder("powershell.exe", "-NoProfile", "-Command",
            "(Get-Process -Id " + ProcessHandle.current().pid() + ").PeakWorkingSet64").start();
        try (BufferedReader in = new BufferedReader(new InputStreamReader(p.getInputStream(), StandardCharsets.US_ASCII))) {
          return Long.parseLong(in.readLine().trim()) >> 20;
        }
      }
      for (String line : Files.readAllLines(Paths.get("/proc/self/status"))) {
        if (line.startsWith("VmHWM:")) {
          return Long.parseLong(line.replaceAll("[^0-9]", "")) >> 10;
        }
      }
    } catch (Exception ex) {
      // fall through
    }
    return -1;
  }

  private static double seconds(long nanos) {
    return Math.round(nanos / 1e6) / 1000.0;
  }

  private static Map<String, String> parse(String[] args) {
    Map<String, String> opt = new LinkedHashMap<String, String>();
    for (int i = 0; i + 1 < args.length; i += 2) {
      opt.put(args[i].replaceFirst("^--", ""), args[i + 1]);
    }
    return opt;
  }

  private static String toJson(Map<String, Object> map) {
    StringBuilder json = new StringBuilder("{");
    for (Map.Entry<String, Object> e : map.entrySet()) {
      if (json.length() > 1) {
        json.append(',');
      }
      json.append('"').append(e.getKey()).append("\":");
      Object v = e.getValue();
      if (v instanceof Number) {
        json.append(v);
      } else {
        json.append('"').append(String.valueOf(v).replace("\\", "\\\\").replace("\"", "\\\"")
            .replace("\r", "\\r").replace("\n", "\\n").replace("\t", "\\t")).append('"');
      }
    }
    return json.append('}').toString();
  }
}
