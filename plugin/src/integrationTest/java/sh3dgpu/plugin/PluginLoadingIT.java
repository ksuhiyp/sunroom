// SPDX-License-Identifier: GPL-2.0-or-later
package sh3dgpu.plugin;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.eteks.sweethome3d.model.Home;
import com.eteks.sweethome3d.model.HomeApplication;
import com.eteks.sweethome3d.model.HomeRecorder;
import com.eteks.sweethome3d.model.Library;
import com.eteks.sweethome3d.model.UserPreferences;
import com.eteks.sweethome3d.plugin.Plugin;
import com.eteks.sweethome3d.plugin.PluginAction;
import com.eteks.sweethome3d.plugin.PluginManager;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.DataInputStream;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.net.URL;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Enumeration;
import java.util.List;
import java.util.Properties;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;
import javax.swing.undo.UndoableEditSupport;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

/**
 * Loads the built .sh3p with SH3D's own PluginManager, the way SH3D does at start-up.
 * The plugin's classes are not on this test's classpath: they must come from the .sh3p.
 */
class PluginLoadingIT {
  private static final File SH3P = new File(System.getProperty("sunroom.sh3p"));

  @Test
  @Tag("AC-03-2")
  void ac03_2_sh3dPluginManagerLoadsTheSh3pInsteadOfSkippingIt() throws Exception {
    List<Library> libraries = new PluginManager(new URL[] {SH3P.toURI().toURL()}).getPluginLibraries();

    assertEquals(1, libraries.size(), "SH3D skipped the plugin (it only logs the reason to System.err)");
    assertEquals(System.getProperty("sunroom.version"), libraries.get(0).getVersion(),
        "ApplicationPlugin.properties version must match the build version");
  }

  @Test
  @Tag("AC-03-2")
  void ac03_2_applicationMinimumVersionIsAtMostTh01() throws Exception {
    String declared = readPluginProperties().getProperty("applicationMinimumVersion");
    String th01 = new ObjectMapper().readTree(new File(System.getProperty("sunroom.thresholds")))
        .path("thresholds").path("TH-01").path("value").asText();

    assertTrue(compareMajorMinor(declared, th01) <= 0,
        "applicationMinimumVersion " + declared + " exceeds TH-01 " + th01);
  }

  @Test
  @Tag("AC-03-2")
  void ac03_2_everyClassRunsOnJava8() throws Exception {
    final int java8ClassFileMajor = 52;
    List<String> tooNew = new ArrayList<String>();
    int classes = 0;
    try (ZipFile zip = new ZipFile(SH3P)) {
      for (Enumeration<? extends ZipEntry> e = zip.entries(); e.hasMoreElements(); ) {
        ZipEntry entry = e.nextElement();
        if (entry.getName().endsWith(".class")) {
          classes++;
          try (DataInputStream in = new DataInputStream(zip.getInputStream(entry))) {
            in.readInt();                       // magic
            in.readUnsignedShort();             // minor
            int major = in.readUnsignedShort();
            if (major > java8ClassFileMajor) {
              tooNew.add(entry.getName() + " (major " + major + ")");
            }
          }
        }
      }
    }
    assertTrue(classes > 0, "no classes in the .sh3p");
    assertTrue(tooNew.isEmpty(), "classes that stock Linux SH3D (Java 8) cannot load: " + tooNew);
  }

  @Test
  @Tag("AC-03-1")
  void ac03_1_gpuPhotoAndExportRenderSceneAreInTheToolsMenu() throws Exception {
    PluginManager manager = new PluginManager(new URL[] {SH3P.toURI().toURL()});
    Home home = new Home();
    HomeApplication application = new MinimalApplication();
    application.addHome(home);

    List<Plugin> plugins = manager.getPlugins(application, home, null, new UndoableEditSupport());

    assertEquals(1, plugins.size());
    List<String> names = new ArrayList<String>();
    for (PluginAction action : plugins.get(0).getActions()) {
      names.add((String) action.getPropertyValue(PluginAction.Property.NAME));
      assertEquals("Tools", action.getPropertyValue(PluginAction.Property.MENU), names + " in the Tools menu");
      assertTrue(action.isEnabled(), "a disabled menu item cannot be used: " + names);
    }
    assertEquals(Arrays.asList("GPU Photo\u2026", "Export Render Scene\u2026"), names);
  }

  @Test
  void theLabelsAreAsciiBecauseJava8ReadsThemAsLatin1() throws Exception {
    // Stock Linux SH3D runs Java 8, whose ResourceBundle reads .properties as ISO-8859-1: "…" must be written \u2026.
    byte[] labels = readEntry("sh3dgpu/plugin/package.properties");
    for (int i = 0; i < labels.length; i++) {
      assertTrue(labels[i] >= 0, "byte " + i + " of package.properties is not ASCII");
    }
  }

  @Test
  void theExportConfigIsPackedInTheSh3p() throws Exception {
    Properties config = new Properties();
    config.load(new ByteArrayInputStream(readEntry("sh3dgpu/exporter/config.properties")));

    String th14 = new ObjectMapper().readTree(new File(System.getProperty("sunroom.thresholds")))
        .path("thresholds").path("TH-14").path("value").asText();
    assertEquals(th14, config.getProperty("TH-14"), "the thresholds of config/thresholds.json");
    assertTrue(config.getProperty("presets.standard.haltSamples") != null, "the tunables of config/tunables.json");
  }

  private static byte[] readEntry(String name) throws IOException {
    try (ZipFile zip = new ZipFile(SH3P)) {
      ZipEntry entry = zip.getEntry(name);
      assertTrue(entry != null, name + " missing from the .sh3p");
      ByteArrayOutputStream bytes = new ByteArrayOutputStream();
      try (InputStream in = zip.getInputStream(entry)) {
        byte[] buffer = new byte[8192];
        for (int read; (read = in.read(buffer)) != -1; ) {
          bytes.write(buffer, 0, read);
        }
      }
      return bytes.toByteArray();
    }
  }

  private static Properties readPluginProperties() throws IOException {
    try (ZipFile zip = new ZipFile(SH3P)) {
      ZipEntry entry = zip.getEntry("ApplicationPlugin.properties");
      assertTrue(entry != null, "ApplicationPlugin.properties missing from the .sh3p root");
      Properties properties = new Properties();
      try (InputStream in = zip.getInputStream(entry)) {
        properties.load(in);
      }
      return properties;
    }
  }

  /** Compares "major.minor" versions numerically, as PluginManager does (PluginManager:239-257). */
  private static int compareMajorMinor(String a, String b) {
    String[] pa = a.split("\\.");
    String[] pb = b.split("\\.");
    int major = Integer.compare(Integer.parseInt(pa[0]), Integer.parseInt(pb[0]));
    return major != 0 ? major : Integer.compare(Integer.parseInt(pa[1]), Integer.parseInt(pb[1]));
  }

  /** The two abstract methods are not used by PluginManager.getPlugins. */
  private static final class MinimalApplication extends HomeApplication {
    @Override
    public HomeRecorder getHomeRecorder() {
      return null;
    }

    @Override
    public UserPreferences getUserPreferences() {
      return null;
    }
  }
}
