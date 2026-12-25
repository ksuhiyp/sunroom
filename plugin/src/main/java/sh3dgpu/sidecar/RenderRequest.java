// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import java.io.IOException;
import java.io.StringWriter;
import java.nio.file.Path;
import java.util.LinkedHashMap;
import java.util.Map;
import sh3dgpu.exporter.ExportOptions;
import sh3dgpu.exporter.JsonWriter;

/**
 * The {@code render} message the client sends (protocol section 5.1). The constructor refuses what the renderer
 * would answer with {@code bad-message} (section 8.7), so a request that exists is one the renderer accepts.
 * It also carries the package's size and the image's pixels ({@link #withSize}), which the client's stop deadline
 * before the first status grows with (P3-3); they are never written on the line. Immutable.
 */
public final class RenderRequest {
  private final Path job;
  private final String scene;
  private final String preset;
  private final String device;
  private final Boolean denoise;
  private final long packageBytes;
  private final long pixels;

  /**
   * @param job the job folder, an absolute path; every output of the job goes there
   * @param scene the package's JSON file name: a bare, non-empty name inside {@code job}, no {@code /} or {@code \}
   * @param preset one of {@link ExportOptions#PRESETS}, or null to keep the package's halts
   * @param device one of {@link ExportOptions#DEVICES}, or null to keep the package's {@code quality.device}
   * @param denoise true or false, or null to keep the package's {@code quality.denoise}
   * @throws IllegalArgumentException if {@code job} is null or relative, {@code scene} is null, empty or has a
   *     folder part, or {@code preset} or {@code device} is not in its list
   */
  public RenderRequest(Path job, String scene, String preset, String device, Boolean denoise) {
    this(job, scene, preset, device, denoise, 0, 0);
  }

  private RenderRequest(Path job, String scene, String preset, String device, Boolean denoise, long packageBytes,
                        long pixels) {
    if (job == null || !job.isAbsolute()) {
      throw new IllegalArgumentException("The job folder must be an absolute path, not " + job);
    }
    if (scene == null || scene.isEmpty() || scene.indexOf('/') >= 0 || scene.indexOf('\\') >= 0) {
      throw new IllegalArgumentException("The scene must be a bare file name, not '" + scene + "'");
    }
    if (preset != null && !ExportOptions.PRESETS.contains(preset)) {
      throw new IllegalArgumentException("The preset '" + preset + "' is not one of " + ExportOptions.PRESETS);
    }
    if (device != null && !ExportOptions.DEVICES.contains(device)) {
      throw new IllegalArgumentException("The device '" + device + "' is not one of " + ExportOptions.DEVICES);
    }
    if (packageBytes < 0 || pixels < 0) {
      throw new IllegalArgumentException("Sizes must not be negative: " + packageBytes + ", " + pixels);
    }
    this.job = job;
    this.scene = scene;
    this.preset = preset;
    this.device = device;
    this.denoise = denoise;
    this.packageBytes = packageBytes;
    this.pixels = pixels;
  }

  /**
   * A copy that carries the job's size, for the client's stop deadline before the job's first status
   * ({@link ClientTimings#startStopMs}, {@link ClientTimings#finishMs}); the line is the same.
   *
   * @param packageBytes the package's JSON and {@code .glb} on disk, bytes
   * @param pixels the image's width × height, as the package has it
   * @throws IllegalArgumentException if a size is negative
   */
  public RenderRequest withSize(long packageBytes, long pixels) {
    return new RenderRequest(job, scene, preset, device, denoise, packageBytes, pixels);
  }

  /** The job folder. */
  public Path job() {
    return job;
  }

  /** The package's JSON file name. */
  public String scene() {
    return scene;
  }

  /** The quality preset, or null. */
  public String preset() {
    return preset;
  }

  /** The device, or null. */
  public String device() {
    return device;
  }

  /** Whether to denoise, or null. */
  public Boolean denoise() {
    return denoise;
  }

  /** The package's JSON and {@code .glb} on disk, bytes; 0 when not given ({@link #withSize}). */
  public long packageBytes() {
    return packageBytes;
  }

  /** The image's width × height; 0 when not given ({@link #withSize}). */
  public long pixels() {
    return pixels;
  }

  /**
   * The message as one line, ending {@code \n}, to be written to the renderer's stdin encoded as UTF-8 (protocol
   * section 8.1): the text carries non-ASCII characters of the path as they are. Fields that are null are left
   * out; {@code denoise} is a JSON boolean.
   */
  public String toLine() {
    Map<String, Object> message = new LinkedHashMap<String, Object>();
    message.put("type", "render");
    message.put("job", job.toString());
    message.put("scene", scene);
    if (device != null) {
      message.put("device", device);
    }
    if (preset != null) {
      message.put("preset", preset);
    }
    if (denoise != null) {
      message.put("denoise", denoise);
    }
    StringWriter out = new StringWriter();
    try {
      JsonWriter.write(message, out);
    } catch (IOException e) {
      throw new AssertionError(e); // a StringWriter does not fail
    }
    out.write('\n');
    return out.toString();
  }
}
