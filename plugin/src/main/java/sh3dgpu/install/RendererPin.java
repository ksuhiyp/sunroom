// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.install;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.EnumMap;
import java.util.List;
import java.util.Map;
import sh3dgpu.sidecar.JsonReader;
import sh3dgpu.sidecar.Platform;

/**
 * The renderer this plugin installs ({@code plugin/renderer-pin.json}, written by
 * {@code render-core/tools/pin_renderer.py} and packed into the .sh3p): its version, the oldest NVIDIA driver it runs
 * on and, per platform, the zip with its size and SHA-256 (P3-5 design §5.1).
 */
public final class RendererPin {
  private static final String RESOURCE = "/sh3dgpu/install/renderer-pin.json";

  private final String renderer;
  private final String release;
  private final Map<Platform, String> minDriver;
  private final Map<Platform, PinnedZip> zips;

  private RendererPin(String renderer, String release, Map<Platform, String> minDriver,
      Map<Platform, PinnedZip> zips) {
    this.renderer = renderer;
    this.release = release;
    this.minDriver = minDriver;
    this.zips = zips;
  }

  /**
   * The pin packed in the plugin.
   *
   * @throws IllegalStateException if it is missing or cannot be read
   */
  public static RendererPin load() {
    try (InputStream in = RendererPin.class.getResourceAsStream(RESOURCE)) {
      if (in == null) {
        throw new IllegalStateException(RESOURCE + " is missing: the build packs it from renderer-pin.json");
      }
      ByteArrayOutputStream bytes = new ByteArrayOutputStream();
      byte[] buffer = new byte[4096];
      for (int read; (read = in.read(buffer)) != -1; ) {
        bytes.write(buffer, 0, read);
      }
      return parse(new String(bytes.toByteArray(), StandardCharsets.UTF_8));
    } catch (IOException e) {
      throw new IllegalStateException("Cannot read " + RESOURCE, e);
    }
  }

  /**
   * Reads a pin of format 1.
   *
   * @throws IllegalArgumentException if {@code json} is not one, naming what is wrong
   */
  public static RendererPin parse(String json) {
    Map<?, ?> pin = object(JsonReader.parse(json), "the pin");
    if (number(pin, "pin") != 1) {
      throw new IllegalArgumentException("Unknown renderer pin format " + pin.get("pin"));
    }
    Map<?, ?> drivers = object(pin.get("minDriver"), "minDriver");
    Map<?, ?> entries = object(pin.get("zips"), "zips");
    Map<Platform, String> minDriver = new EnumMap<Platform, String>(Platform.class);
    Map<Platform, PinnedZip> zips = new EnumMap<Platform, PinnedZip>(Platform.class);
    for (Platform platform : Platform.values()) {
      minDriver.put(platform, string(drivers, platform.driverKey()));
      Map<?, ?> zip = object(entries.get(platform.zipKey()), platform.zipKey());
      Object names = zip.get("executables");
      if (!(names instanceof List)) {
        throw new IllegalArgumentException("Renderer pin: executables must be an array");
      }
      List<String> executables = new ArrayList<String>();
      for (Object name : (List<?>) names) {
        if (!(name instanceof String)) {
          throw new IllegalArgumentException("Renderer pin: an executable that is not a string");
        }
        executables.add((String) name);
      }
      zips.put(platform, new PinnedZip(string(zip, "file"), string(zip, "url"), number(zip, "size"),
          string(zip, "sha256"), number(zip, "unpackedSize"), Math.toIntExact(number(zip, "files")), executables));
    }
    return new RendererPin(string(pin, "renderer"), string(pin, "release"), minDriver, zips);
  }

  /** The pinned renderer's version. */
  public String renderer() {
    return renderer;
  }

  /** The oldest NVIDIA driver the renderer runs on there; null for a null platform. */
  public String minDriver(Platform platform) {
    return platform == null ? null : minDriver.get(platform);
  }

  /** The release page that holds the zips. */
  public String release() {
    return release;
  }

  /** That platform's zip; null for a null platform. */
  public PinnedZip zip(Platform platform) {
    return platform == null ? null : zips.get(platform);
  }

  private static Map<?, ?> object(Object value, String name) {
    if (!(value instanceof Map)) {
      throw new IllegalArgumentException("Renderer pin: " + name + " must be an object");
    }
    return (Map<?, ?>) value;
  }

  private static String string(Map<?, ?> object, String key) {
    Object value = object.get(key);
    if (!(value instanceof String)) {
      throw new IllegalArgumentException("Renderer pin: " + key + " must be a string");
    }
    return (String) value;
  }

  private static long number(Map<?, ?> object, String key) {
    Object value = object.get(key);
    if (!(value instanceof Long)) {
      throw new IllegalArgumentException("Renderer pin: " + key + " must be a whole number");
    }
    return (Long) value;
  }
}
