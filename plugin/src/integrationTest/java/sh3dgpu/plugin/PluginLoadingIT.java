// SPDX-License-Identifier: GPL-2.0-or-later
package sh3dgpu.plugin;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.eteks.sweethome3d.model.Camera;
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
import java.lang.reflect.Method;
import java.net.URL;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.Enumeration;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Properties;
import java.util.Set;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;
import javax.swing.SwingUtilities;
import javax.swing.undo.UndoableEditSupport;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;

/**
 * Loads the built .sh3p with SH3D's own PluginManager, the way SH3D does at start-up.
 * The plugin's classes are not on this test's classpath: they must come from the .sh3p.
 */
class PluginLoadingIT {
  private static final File SH3P = new File(System.getProperty("sunroom.sh3p"));
  private static final String LABELS = "sh3dgpu/plugin/package.properties";
  /** The classes whose public {@code LABEL_KEYS} list the labels they read (ruling R-T4c). */
  private static final List<String> LABEL_READERS =
      Arrays.asList("sh3dgpu.ui.GpuPhotoController", "sh3dgpu.ui.GpuPhotoDialog", "sh3dgpu.ui.SupportWindow",
          "sh3dgpu.sidecar.Reason", "sh3dgpu.ui.PointsOfViewController", "sh3dgpu.ui.PointsOfViewDialog");
  /** The labels GpuPhotoAction reads itself: its menu properties and why the dialog could not open. */
  private static final List<String> ACTION_LABELS =
      Arrays.asList("GPU_PHOTO.NAME", "GPU_PHOTO.SHORT_DESCRIPTION", "GPU_PHOTO.MENU", "GPU_PHOTO.openFailed");
  /** The labels PointsOfViewAction reads itself: its menu properties, and the title and text of its error dialog. */
  private static final List<String> POINTS_OF_VIEW_ACTION_LABELS =
      Arrays.asList("POINTS_OF_VIEW.NAME", "POINTS_OF_VIEW.SHORT_DESCRIPTION", "POINTS_OF_VIEW.MENU",
          "POINTS_OF_VIEW.title", "POINTS_OF_VIEW.openFailed", "GPU_PHOTO.unsavedHome");
  private static final String POINTS_OF_VIEW = "GPU photos at points of view\u2026";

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
  void ac03_1_theActionsAreInTheToolsMenu() throws Exception {
    Plugin plugin = loadPlugin();

    List<String> names = new ArrayList<String>();
    for (PluginAction action : plugin.getActions()) {
      String name = (String) action.getPropertyValue(PluginAction.Property.NAME);
      names.add(name);
      assertEquals("Tools", action.getPropertyValue(PluginAction.Property.MENU), names + " in the Tools menu");
      // a new home has no saved points of view, the only thing that keeps an item off
      assertEquals(!POINTS_OF_VIEW.equals(name), action.isEnabled(), "a disabled menu item cannot be used: " + name);
    }
    assertEquals(Arrays.asList("GPU Photo\u2026", POINTS_OF_VIEW, "Export Render Scene\u2026"), names);
  }

  @Test
  @Tag("BL-082")
  void pointsOfViewIsEnabledExactlyWhileTheHomeHasSavedViews() throws Exception {
    Home home = new Home();
    Plugin plugin = loadPlugin(home);
    PluginAction action = plugin.getActions()[1];
    assertEquals(POINTS_OF_VIEW, action.getPropertyValue(PluginAction.Property.NAME));
    assertFalse(action.isEnabled(), "no saved views");

    home.setStoredCameras(Collections.singletonList(home.getObserverCamera().clone()));
    assertTrue(action.isEnabled(), "a view was saved");
    home.setStoredCameras(Collections.<Camera>emptyList());
    assertFalse(action.isEnabled(), "the last view was deleted");

    plugin.destroy();   // what SH3D does when the home is closed
    SwingUtilities.invokeAndWait(() -> { });   // destroy() posts its work to the event thread
    home.setStoredCameras(Collections.singletonList(home.getObserverCamera().clone()));
    assertFalse(action.isEnabled(), "a closed home is no longer followed");
  }

  @Test
  @Tag("BL-082")
  void pointsOfViewIsEnabledAtOnceForAHomeWithSavedViews() throws Exception {
    Home home = new Home();
    home.setStoredCameras(Collections.singletonList(home.getObserverCamera().clone()));

    assertTrue(loadPlugin(home).getActions()[1].isEnabled());
  }

  @Test
  void everyGpuPhotoLabelTheControllerTheDialogAndTheActionReadIsInPackageProperties() throws Exception {
    Properties labels = readLabels();
    List<String> missing = new ArrayList<String>();
    for (Map.Entry<String, List<String>> reader : labelKeysOfTheSh3p().entrySet()) {
      assertFalse(reader.getValue().isEmpty(), reader.getKey() + ".LABEL_KEYS is empty");
      for (String key : reader.getValue()) {
        if (!labels.containsKey(key)) {
          missing.add(reader.getKey() + ": " + key);
        }
      }
    }
    for (String key : ACTION_LABELS) {
      if (!labels.containsKey(key)) {
        missing.add("GpuPhotoAction: " + key);
      }
    }
    for (String key : POINTS_OF_VIEW_ACTION_LABELS) {
      if (!labels.containsKey(key)) {
        missing.add("PointsOfViewAction: " + key);
      }
    }
    assertEquals(Collections.emptyList(), missing, "labels read but missing from package.properties");
  }

  @Test
  void packagePropertiesHoldsNoLabelThatNothingReads() throws Exception {
    Set<String> read = new HashSet<String>(ACTION_LABELS);
    read.addAll(POINTS_OF_VIEW_ACTION_LABELS);
    for (List<String> keys : labelKeysOfTheSh3p().values()) {
      read.addAll(keys);
    }
    List<String> unread = new ArrayList<String>();
    for (String key : readLabels().stringPropertyNames()) {
      if ((key.startsWith("GPU_PHOTO.") || key.startsWith("POINTS_OF_VIEW.")) && !read.contains(key)) {
        unread.add(key);
      }
    }
    Collections.sort(unread);
    assertEquals(Collections.emptyList(), unread, "GPU_PHOTO and POINTS_OF_VIEW labels nothing reads");
  }

  @Test
  void noLabelHoldsASingleQuoteBecauseMessageFormatDropsIt() throws Exception {
    Properties labels = readLabels();
    List<String> quoted = new ArrayList<String>();
    for (String key : labels.stringPropertyNames()) {
      if (labels.getProperty(key).indexOf('\'') >= 0) {
        quoted.add(key);
      }
    }
    assertEquals(Collections.emptyList(), quoted, "MessageFormat patterns with a single quote");
  }

  @Test
  void theLabelsAreAsciiBecauseJava8ReadsThemAsLatin1() throws Exception {
    // Stock Linux SH3D runs Java 8, whose ResourceBundle reads .properties as ISO-8859-1: "…" must be written \u2026.
    byte[] labels = readEntry(LABELS);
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

  @Test
  void theRendererPinIsPackedAndLoadsThroughThePluginsClassLoader() throws Exception {
    assertTrue(readEntry("sh3dgpu/install/renderer-pin.json").length > 0);
    ClassLoader loader = loadPlugin().getPluginClassLoader();
    Class<?> type = Class.forName("sh3dgpu.install.RendererPin", true, loader);
    assertEquals(loader, type.getClassLoader(), "RendererPin must come from the .sh3p");

    Object pin = type.getMethod("load").invoke(null);   // parses the packed resource

    Object minRenderer = Class.forName("sh3dgpu.ui.GpuPhotoController", true, loader).getField("MIN_RENDERER").get(null);
    Object pinned = type.getMethod("renderer").invoke(pin);
    Method atLeast = Class.forName("sh3dgpu.sidecar.RendererVersion", true, loader)
        .getMethod("atLeast", String.class, String.class);
    assertEquals(Boolean.TRUE, atLeast.invoke(null, pinned, minRenderer), pinned + " is older than " + minRenderer);
  }

  /** The plugin as SH3D makes it for one open home, its classes loaded out of the .sh3p. */
  private static Plugin loadPlugin() throws IOException {
    return loadPlugin(new Home());
  }

  private static Plugin loadPlugin(Home home) throws IOException {
    PluginManager manager = new PluginManager(new URL[] {SH3P.toURI().toURL()});
    HomeApplication application = new MinimalApplication();
    application.addHome(home);

    List<Plugin> plugins = manager.getPlugins(application, home, null, new UndoableEditSupport());

    assertEquals(1, plugins.size());
    return plugins.get(0);
  }

  /**
   * Each label reader's {@code LABEL_KEYS}, read from the class SH3D's plugin class loader loads out of the .sh3p
   * (this test's classpath holds none of the plugin's classes), by simple class name.
   */
  private static Map<String, List<String>> labelKeysOfTheSh3p() throws Exception {
    ClassLoader loader = loadPlugin().getPluginClassLoader();
    Map<String, List<String>> keys = new LinkedHashMap<String, List<String>>();
    for (String name : LABEL_READERS) {
      Class<?> reader = Class.forName(name, true, loader);
      assertEquals(loader, reader.getClassLoader(), name + " must come from the .sh3p");
      List<String> list = new ArrayList<String>();
      for (Object key : (List<?>) reader.getField("LABEL_KEYS").get(null)) {
        list.add((String) key);
      }
      keys.put(reader.getSimpleName(), list);
    }
    return keys;
  }

  /** package.properties as the .sh3p holds it, read as ResourceBundle reads it. */
  private static Properties readLabels() throws IOException {
    Properties labels = new Properties();
    labels.load(new ByteArrayInputStream(readEntry(LABELS)));
    return labels;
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
