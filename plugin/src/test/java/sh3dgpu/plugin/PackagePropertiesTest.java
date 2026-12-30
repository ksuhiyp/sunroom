// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.plugin;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.text.MessageFormat;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Properties;
import java.util.Set;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;
import sh3dgpu.sidecar.Reason;
import sh3dgpu.ui.GpuPhotoController;
import sh3dgpu.ui.GpuPhotoDialog;
import sh3dgpu.ui.InstallWindow;
import sh3dgpu.ui.PointsOfViewController;
import sh3dgpu.ui.PointsOfViewDialog;
import sh3dgpu.ui.SupportWindow;

/**
 * {@code package.properties} against the code that reads it, both ways: every text the code asks for is in the file,
 * and the file holds nothing no code asks for. Each reader lists the keys it reads in a {@code LABEL_KEYS} (the
 * controller, the dialog, its Support file window, {@link Reason}, the three actions, the points-of-view batch and its
 * window, and the install window). A sentence the plugin composes is a key with its figures as parameters, so a text never moved into the
 * file, or left there unused, is a defect.
 */
class PackagePropertiesTest {
  private static final String FILE = "/sh3dgpu/plugin/package.properties";
  /** What {@code PluginAction}'s constructor reads for every action (menu entry), not a reader of ours. */
  private static final List<String> MENU_PROPERTIES = Arrays.asList("NAME", "SHORT_DESCRIPTION", "MENU");
  private static byte[] bytes;
  private static Properties labels;

  @BeforeAll
  static void readTheFile() throws IOException {
    ByteArrayOutputStream read = new ByteArrayOutputStream();
    try (InputStream in = PackagePropertiesTest.class.getResourceAsStream(FILE)) {
      assertTrue(in != null, FILE + " is not on the classpath");
      byte[] buffer = new byte[4096];
      for (int count = in.read(buffer); count >= 0; count = in.read(buffer)) {
        read.write(buffer, 0, count);
      }
    }
    bytes = read.toByteArray();
    labels = new Properties();
    labels.load(new ByteArrayInputStream(bytes));
  }

  @Test
  void everyLabelAReaderAsksForIsInTheFile() {
    List<String> missing = new ArrayList<String>();
    addMissing(missing, "GpuPhotoController", GpuPhotoController.LABEL_KEYS);
    addMissing(missing, "GpuPhotoDialog", GpuPhotoDialog.LABEL_KEYS);
    addMissing(missing, "SupportWindow", SupportWindow.LABEL_KEYS);
    addMissing(missing, "Reason", Reason.LABEL_KEYS);
    addMissing(missing, "GpuPhotoAction", GpuPhotoAction.LABEL_KEYS);
    addMissing(missing, "ExportSceneAction", ExportSceneAction.LABEL_KEYS);
    addMissing(missing, "PointsOfViewController", PointsOfViewController.LABEL_KEYS);
    addMissing(missing, "PointsOfViewDialog", PointsOfViewDialog.LABEL_KEYS);
    addMissing(missing, "PointsOfViewAction", PointsOfViewAction.LABEL_KEYS);
    addMissing(missing, "InstallWindow", InstallWindow.LABEL_KEYS);

    assertEquals(Collections.emptyList(), missing, "texts asked for and missing from package.properties");
  }

  @Test
  void everyGpuPhotoLabelInTheFileIsAskedFor() {
    Set<String> asked = new HashSet<String>();
    asked.addAll(GpuPhotoController.LABEL_KEYS);
    asked.addAll(GpuPhotoDialog.LABEL_KEYS);
    asked.addAll(SupportWindow.LABEL_KEYS);
    asked.addAll(Reason.LABEL_KEYS);
    asked.addAll(GpuPhotoAction.LABEL_KEYS);
    asked.addAll(PointsOfViewController.LABEL_KEYS);
    asked.addAll(PointsOfViewDialog.LABEL_KEYS);
    asked.addAll(PointsOfViewAction.LABEL_KEYS);

    assertEquals(Collections.emptyList(), unused("GPU_PHOTO.", asked),
        "GPU_PHOTO texts in package.properties that no code asks for");
  }

  @Test
  void everyPointsOfViewLabelInTheFileIsAskedFor() {
    Set<String> asked = new HashSet<String>(PointsOfViewController.LABEL_KEYS);
    asked.addAll(PointsOfViewDialog.LABEL_KEYS);
    asked.addAll(PointsOfViewAction.LABEL_KEYS);

    assertEquals(Collections.emptyList(), unused("POINTS_OF_VIEW.", asked),
        "POINTS_OF_VIEW texts in package.properties that no code asks for");
  }

  @Test
  void everyRendererSetupLabelInTheFileIsAskedFor() {
    Set<String> asked = new HashSet<String>(GpuPhotoController.LABEL_KEYS);
    asked.addAll(GpuPhotoDialog.LABEL_KEYS);
    asked.addAll(PointsOfViewController.LABEL_KEYS);
    asked.addAll(PointsOfViewDialog.LABEL_KEYS);

    assertEquals(Collections.emptyList(), unused("RENDERER_SETUP.", asked),
        "RENDERER_SETUP texts in package.properties that no code asks for");
  }

  @Test
  void everyInstallWindowLabelInTheFileIsAskedFor() {
    Set<String> asked = new HashSet<String>(InstallWindow.LABEL_KEYS);   // its texts' keys included

    assertEquals(Collections.emptyList(), unused("INSTALL_WINDOW.", asked),
        "INSTALL_WINDOW texts in package.properties that no code asks for");
  }

  @Test
  void bothWindowsReadTheRendererSetupTexts() {
    // P3-5 design section 5.3: one set of texts, read through RenderTexts, so both windows say the same.
    List<String> setup = Arrays.asList("checking", "noNvidiaGpu", "driverTooOld", "driverTooOldRenderer", "noRenderer",
        "olderRenderer", "gpuUnchecked", "wontStart", "installing", "unsupported", "install", "reinstall");
    for (String name : setup) {
      String key = "RENDERER_SETUP." + name;
      assertTrue(labels.containsKey(key), key + " is in package.properties");
      assertTrue(GpuPhotoController.LABEL_KEYS.contains(key), "GPU Photo reads " + key);
      assertTrue(PointsOfViewController.LABEL_KEYS.contains(key), "the points-of-view window reads " + key);
    }
    assertEquals(new HashSet<String>(setup), names("RENDERER_SETUP."), "no other RENDERER_SETUP text");
  }

  @Test
  void renderOnCpuAndTheCpuDeviceLineAreGone() {
    // BL-232: GPU only. Looking for the GPU is "Checking the GPU..." now.
    for (String key : new String[] {"GPU_PHOTO.renderOnCpu", "GPU_PHOTO.cpuDevice", "GPU_PHOTO.cpuDeviceBecause",
        "GPU_PHOTO.probing"}) {
      assertFalse(labels.containsKey(key), key + " is gone");
    }
    for (String key : new String[] {"GPU_PHOTO.noGpu", "GPU_PHOTO.unavailable", "GPU_PHOTO.rendererTooOld",
        "POINTS_OF_VIEW.noGpu", "POINTS_OF_VIEW.unavailable"}) {
      String text = labels.getProperty(key);
      assertFalse(text.contains("restart"), key + " no longer says to restart Sweet Home 3D: " + text);
      assertFalse(text.contains("CPU"), key + " has no CPU sentence: " + text);
    }
  }

  @Test
  void everyExportRenderSceneLabelInTheFileIsAskedFor() {
    Set<String> asked = new HashSet<String>(ExportSceneAction.LABEL_KEYS);

    assertEquals(Collections.emptyList(), unused("EXPORT_RENDER_SCENE.", asked),
        "EXPORT_RENDER_SCENE texts in package.properties that no code asks for");
  }

  @Test
  void theFileIsAsciiAndHasNoSingleQuote() {
    // Java 8 reads .properties as ISO-8859-1: "..." is written \u2026. A single quote makes MessageFormat drop text.
    for (int i = 0; i < bytes.length; i++) {
      assertTrue(bytes[i] >= 0, "byte " + i + " of package.properties is not ASCII");
    }
    List<String> quoted = new ArrayList<String>();
    for (String key : labels.stringPropertyNames()) {
      if (labels.getProperty(key).indexOf('\'') >= 0) {
        quoted.add(key);
      }
    }
    Collections.sort(quoted);
    assertEquals(Collections.emptyList(), quoted, "patterns with a single quote");
  }

  @Test
  void noKeyIsDefinedTwice() {
    // Properties keeps the last definition without a word, so one reader's text would silently become another's.
    Map<String, Integer> first = new HashMap<String, Integer>();
    List<String> twice = new ArrayList<String>();
    String[] lines = new String(bytes, StandardCharsets.ISO_8859_1).split("\r?\n");
    boolean continued = false;
    for (int i = 0; i < lines.length; i++) {
      String line = lines[i].trim();
      boolean comment = !continued && (line.startsWith("#") || line.startsWith("!"));
      if (!continued && !comment && !line.isEmpty()) {
        String key = line.split("[=:\\s]", 2)[0];
        Integer before = first.put(key, i + 1);
        if (before != null) {
          twice.add(key + " on lines " + before + " and " + (i + 1));
        }
      }
      int backslashes = 0;
      while (backslashes < line.length() && line.charAt(line.length() - 1 - backslashes) == '\\') {
        backslashes++;
      }
      continued = !comment && backslashes % 2 == 1;
    }

    assertEquals(Collections.emptyList(), twice, "keys defined twice in package.properties");
  }

  @Test
  void everyValueIsAMessageFormatPattern() {
    for (String key : labels.stringPropertyNames()) {
      try {
        new MessageFormat(labels.getProperty(key));
      } catch (IllegalArgumentException notAPattern) {
        throw new AssertionError(key + " is not a MessageFormat pattern: " + notAPattern.getMessage());
      }
    }
    assertFalse(labels.isEmpty());
  }

  private static void addMissing(List<String> missing, String reader, List<String> keys) {
    assertFalse(keys.isEmpty(), reader + ".LABEL_KEYS is empty");
    for (String key : keys) {
      if (!labels.containsKey(key)) {
        missing.add(reader + ": " + key);
      }
    }
  }

  /** The names after {@code prefix} of the keys that start with it. */
  private static Set<String> names(String prefix) {
    Set<String> names = new HashSet<String>();
    for (String key : labels.stringPropertyNames()) {
      if (key.startsWith(prefix)) {
        names.add(key.substring(prefix.length()));
      }
    }
    return names;
  }

  private static List<String> unused(String prefix, Set<String> asked) {
    List<String> unused = new ArrayList<String>();
    for (String key : labels.stringPropertyNames()) {
      if (key.startsWith(prefix) && !asked.contains(key) && !MENU_PROPERTIES.contains(key.substring(prefix.length()))) {
        unused.add(key);
      }
    }
    Collections.sort(unused);
    return unused;
  }
}
