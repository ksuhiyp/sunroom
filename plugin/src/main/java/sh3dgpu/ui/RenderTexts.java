// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import java.text.MessageFormat;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.Objects;
import java.util.ResourceBundle;
import sh3dgpu.sidecar.PluginLog;
import sh3dgpu.sidecar.Reason;
import sh3dgpu.sidecar.RendererMessages.Device;
import sh3dgpu.sidecar.RendererMessages.Hello;
import sh3dgpu.sidecar.RendererMessages.RendererError;
import sh3dgpu.sidecar.RendererMessages.TexturesReduced;

/**
 * The texts both windows show of the renderer, GPU Photo's ({@link GpuPhotoController}) and the points-of-view
 * batch's, from the {@code GPU_PHOTO.*} and {@code RENDERER_SETUP.*} keys of package.properties: the device line,
 * whether the renderer is ready and what is offered when it is not ({@link RendererReadiness}: the one place both
 * windows read the {@code RENDERER_SETUP.*} texts), a renderer error, a crash, a stop
 * the renderer did not honour in time, a finish it did not reach in time, textures shrunk to fit, a failed export or
 * send (Sweet Home 3D out of its own memory has its own sentence, BL-029), and why an image could not be saved.
 * Plain sentences, never a stack trace; other programs' words come last, after "Details:". Any thread: it only
 * formats.
 */
final class RenderTexts {
  /**
   * Every key of package.properties these texts read, except the texts of the renderer's reasons, which
   * {@link Reason#LABEL_KEYS} lists. Unmodifiable.
   */
  static final List<String> LABEL_KEYS = Collections.unmodifiableList(new ArrayList<String>(Key.ALL));
  /** Between the renderer's notes, in the device line and in a notes message. */
  static final String NOTE_SEPARATOR = "; ";
  private static final String SEPARATOR = " \u00b7 ";
  /** How deep {@link #exportFailed} looks behind a failure for an out-of-memory error (a cycle ends there too). */
  private static final int MAX_CAUSES = 16;

  private final ResourceBundle labels;

  /** @param labels the plugin's package.properties, holding {@link #LABEL_KEYS} and {@link Reason#LABEL_KEYS} */
  RenderTexts(ResourceBundle labels) {
    this.labels = Objects.requireNonNull(labels, "labels");
  }

  /**
   * The device line of {@code hello}: the GPU, its memory, the driver, LuxCore and OptiX; with no hello, or a hello
   * with no GPU, the line that says there is no GPU renderer (GPU only, BL-232).
   */
  String deviceLine(Hello hello) {
    if (hello == null || !hello.gpuAvailable()) {
      return noRenderer();
    }
    Device gpu = hello.devices().get(0); // LuxCore renders on the first CUDA GPU
    List<String> parts = new ArrayList<String>();
    parts.add(gpu.name());
    parts.add(text(Key.DEVICE_MEMORY, String.valueOf(Math.round(gpu.vramMB() / 1024.0))));
    if (gpu.driver() != null) {
      parts.add(text(Key.DEVICE_DRIVER, gpu.driver()));
    }
    parts.add(text(Key.DEVICE_LUXCORE, hello.luxcore()));
    if (hello.optix()) {
      parts.add(text(Key.DEVICE_OPTIX));
    }
    return String.join(SEPARATOR, parts);
  }

  /**
   * The device line of {@code readiness}: "Checking the GPU…", "Installing the renderer…", the GPU of the hello it
   * was decided from, or that there is no GPU renderer.
   */
  String deviceLine(RendererReadiness readiness) {
    switch (readiness.state()) {
      case CHECKING:
        return text(Key.SETUP_CHECKING);
      case INSTALLING:
        return text(Key.SETUP_INSTALLING);
      default:
        return deviceLine(readiness.hello());
    }
  }

  /** The device line when there is no GPU renderer to name a device. */
  String noRenderer() {
    return text(Key.NO_RENDERER);
  }

  /**
   * The sentence of {@code readiness}, or null when it has none (ready, checking, installing). A renderer that cannot
   * be used ({@link RendererReadiness.Line#UNAVAILABLE}) is only why: each window says it in its own words
   * ({@link #readinessMessage}).
   */
  String readiness(RendererReadiness readiness) {
    Object[] a = readiness.arguments();
    switch (readiness.line()) {
      case NO_NVIDIA_GPU:
        return text(Key.SETUP_NO_NVIDIA_GPU, a[0]);
      case DRIVER_TOO_OLD:
        return text(Key.SETUP_DRIVER_TOO_OLD, a[0], a[1]);
      case DRIVER_TOO_OLD_RENDERER:
        return text(Key.SETUP_DRIVER_TOO_OLD_RENDERER);
      case NO_RENDERER:
        return text(Key.SETUP_NO_RENDERER, a[0], a[1]);
      case GPU_UNCHECKED:
        return text(Key.SETUP_GPU_UNCHECKED, a[0]) + "\n" + text(Key.SETUP_NO_RENDERER, a[1], a[2]);
      case OLDER_RENDERER:
        return text(Key.SETUP_OLDER_RENDERER, a[0], a[1], a[2]) + "\n" + text(Key.SETUP_NO_RENDERER, a[3], a[4]);
      case WONT_START:
        return text(Key.SETUP_WONT_START, a[0], why((Reason) a[1]));
      case UNAVAILABLE:
        return why((Reason) a[0]);
      case RENDERER_TOO_OLD:
        return text(Key.RENDERER_TOO_OLD, a[0], a[1]);
      case UNSUPPORTED:
        return text(Key.SETUP_UNSUPPORTED);
      default:
        return null;
    }
  }

  /**
   * The window's message for {@code readiness}: {@link #readiness}, with the window's own next step after a GPU that
   * cannot be used ({@code noGpuKey}: SH3D's own photo), and a renderer that cannot be used in the window's words
   * ({@code unavailableKey}, filled with why).
   */
  String readinessMessage(RendererReadiness readiness, String noGpuKey, String unavailableKey) {
    String sentence = readiness(readiness);
    if (sentence == null) {
      return null;
    }
    if (readiness.state() == RendererReadiness.State.NO_USABLE_GPU) {
      return sentence + "\n" + text(noGpuKey);
    }
    if (readiness.line() == RendererReadiness.Line.UNAVAILABLE) {
      return text(unavailableKey, sentence);
    }
    return sentence;
  }

  /** The label of the button that does what {@code offer} offers: Install renderer… or Reinstall renderer…; null. */
  String offerLabel(RendererReadiness.Offer offer) {
    switch (offer) {
      case INSTALL:
        return text(Key.SETUP_INSTALL);
      case REINSTALL:
        return text(Key.SETUP_REINSTALL);
      default:
        return null;
    }
  }

  /**
   * A renderer error as the sentence of its code: out of memory says whose ran out and what to try, too large says
   * what the job needs and what is free; the other known codes put the
   * renderer's own English message after {@code Details:}; a code this plugin does not know is named as well, as the
   * renderer wrote it ({@link RendererError#code()} would take it for {@code internal}, which tells a support request
   * less).
   */
  String rendererError(RendererError error) {
    String code = error.rawCode() != null ? error.rawCode() : error.code();
    switch (code) {
      case RendererError.OUT_OF_MEMORY: // a memory that is not the host's is taken for the GPU's
        return text("host".equals(error.memory()) ? Key.OUT_OF_MEMORY_HOST : Key.OUT_OF_MEMORY);
      case RendererError.TOO_LARGE:
        return tooLarge(error);
      case RendererError.NO_DEVICE:
        return text(Key.ERROR_NO_DEVICE, error.message());
      case RendererError.DRIVER_TOO_OLD:
        return text(Key.SETUP_DRIVER_TOO_OLD_RENDERER);
      case RendererError.BAD_SCENE:
        return text(Key.ERROR_BAD_SCENE, error.message());
      case RendererError.INTERNAL:
        return text(Key.ERROR_INTERNAL, error.message());
      case RendererError.BUSY:
        return text(Key.ERROR_BUSY, error.message());
      case RendererError.BAD_MESSAGE:
        return text(Key.ERROR_BAD_MESSAGE, error.message());
      default:
        return text(Key.ERROR_UNKNOWN, code, error.message());
    }
  }

  /** The renderer stopped unexpectedly: the home is unchanged, and the next render starts it again. */
  String crashed() {
    return text(Key.CRASHED);
  }

  /** The renderer did not stop in time, so it was closed. */
  String stopTimeout() {
    return text(Key.STOP_TIMEOUT);
  }

  /** The renderer did not finish a stopped image in time, so it was closed. */
  String finishTimeout() {
    return text(Key.FINISH_TIMEOUT);
  }

  /** The line after a render whose textures were shrunk, or null when none were. */
  String texturesReduced(TexturesReduced reduced) {
    if (reduced == null) {
      return null;
    }
    return text(Key.TEXTURES_REDUCED, String.valueOf(reduced.count()), String.valueOf(reduced.of()),
        String.valueOf(reduced.largestFrom()), String.valueOf(reduced.largestTo()));
  }

  /** Names the size that fits when the renderer gives one for the image; else the home is too large. */
  private String tooLarge(RendererError error) {
    int[] fits = error.fits();
    if (fits == null || "home".equals(error.part())) {
      return text(Key.TOO_LARGE_HOME, gigabytes(error.needMB()), gigabytes(error.freeMB()),
          gigabytes(error.othersMB()));
    }
    return text(Key.TOO_LARGE_IMAGE, gigabytes(error.needMB()), gigabytes(error.freeMB()),
        gigabytes(error.othersMB()), String.valueOf(fits[0]), String.valueOf(fits[1]));
  }

  /** MiB as GB with one decimal and a point, as the renderer counts them (1 GB = 1024 MiB). */
  static String gigabytes(double mebibytes) {
    return String.format(Locale.ROOT, "%.1f", mebibytes / 1024.0);
  }

  /** A reason's key in package.properties, filled with its arguments. */
  String why(Reason reason) {
    return text(reason.labelKey(), reason.arguments());
  }

  /**
   * The renderer's reason for not being usable, as the keyed sentence of package.properties. A failure that is not the
   * client's own reason is "The renderer failed", with its message as the detail.
   */
  String reason(Throwable failure) {
    return why(RendererReadiness.reasonOf(failure));
  }

  /**
   * The home could not be taken or exported. Sweet Home 3D's own memory ran out (an {@link OutOfMemoryError}, or one
   * behind the failure): said so, with the home unchanged and what to try (BL-029). Else the failure's message after
   * {@code Details:}.
   */
  String exportFailed(Throwable failure) {
    return outOfMemory(failure) ? text(Key.SH3D_OUT_OF_MEMORY) : text(Key.EXPORT_FAILED, PluginLog.describe(failure));
  }

  /**
   * Why an image could not be saved, for after {@code Details:}: Sweet Home 3D out of memory making a JPEG
   * ({@link ImageSaver#outOfMemory}) as its sentence, which says to save as PNG; else the failure's message.
   */
  String saveFailure(Throwable failure) {
    return ImageSaver.outOfMemory(failure) ? text(Key.SAVE_OUT_OF_MEMORY) : PluginLog.describe(failure);
  }

  /** The render could not be sent to the renderer: the failure's message after {@code Details:}. */
  String renderFailed(Throwable failure) {
    return text(Key.RENDER_FAILED, PluginLog.describe(failure));
  }

  /**
   * Whether {@code failure} is an {@link OutOfMemoryError} or has one among its first causes: Sweet Home 3D's own
   * memory ran out (BL-029). The one test both windows use, for the sentence and for ending a batch.
   */
  static boolean outOfMemory(Throwable failure) {
    Throwable cause = failure;
    for (int depth = 0; cause != null && depth < MAX_CAUSES; depth++) {
      if (cause instanceof OutOfMemoryError) {
        return true;
      }
      cause = cause.getCause();
    }
    return false;
  }

  /** The text of {@code key} in package.properties, a MessageFormat pattern filled with {@code arguments}. */
  String text(String key, Object... arguments) {
    return MessageFormat.format(labels.getString(key), arguments);
  }

  /** The keys of package.properties these texts read; {@link #ALL} fills as they are initialised. */
  private static final class Key {
    private static final String PREFIX = "GPU_PHOTO.";
    private static final String SETUP_PREFIX = "RENDERER_SETUP.";
    static final List<String> ALL = new ArrayList<String>();

    static final String NO_RENDERER = add("noRenderer");
    static final String DEVICE_MEMORY = add("deviceMemory");
    static final String DEVICE_DRIVER = add("deviceDriver");
    static final String DEVICE_LUXCORE = add("deviceLuxCore");
    static final String DEVICE_OPTIX = add("deviceOptix");
    static final String RENDERER_TOO_OLD = add("rendererTooOld");
    static final String STOP_TIMEOUT = add("stopTimeout");
    static final String FINISH_TIMEOUT = add("finishTimeout");
    static final String CRASHED = add("crashed");
    static final String OUT_OF_MEMORY = add("outOfMemory");
    static final String OUT_OF_MEMORY_HOST = add("outOfMemoryHost");
    static final String TOO_LARGE_IMAGE = add("tooLarge.image");
    static final String TOO_LARGE_HOME = add("tooLarge.home");
    static final String TEXTURES_REDUCED = add("texturesReduced");
    static final String ERROR_NO_DEVICE = add("error.noDevice");
    static final String ERROR_BAD_SCENE = add("error.badScene");
    static final String ERROR_INTERNAL = add("error.internal");
    static final String ERROR_BUSY = add("error.busy");
    static final String ERROR_BAD_MESSAGE = add("error.badMessage");
    static final String ERROR_UNKNOWN = add("error.unknown");
    static final String RENDER_FAILED = add("renderFailed");
    static final String EXPORT_FAILED = add("exportFailed");
    static final String SH3D_OUT_OF_MEMORY = add("sh3dOutOfMemory");
    static final String SAVE_OUT_OF_MEMORY = add("saveOutOfMemory");
    static final String SETUP_CHECKING = setup("checking");
    static final String SETUP_NO_NVIDIA_GPU = setup("noNvidiaGpu");
    static final String SETUP_DRIVER_TOO_OLD = setup("driverTooOld");
    static final String SETUP_DRIVER_TOO_OLD_RENDERER = setup("driverTooOldRenderer");
    static final String SETUP_NO_RENDERER = setup("noRenderer");
    static final String SETUP_OLDER_RENDERER = setup("olderRenderer");
    static final String SETUP_GPU_UNCHECKED = setup("gpuUnchecked");
    static final String SETUP_WONT_START = setup("wontStart");
    static final String SETUP_INSTALLING = setup("installing");
    static final String SETUP_UNSUPPORTED = setup("unsupported");
    static final String SETUP_INSTALL = setup("install");
    static final String SETUP_REINSTALL = setup("reinstall");

    private Key() {
    }

    private static String add(String name) {
      String key = PREFIX + name;
      ALL.add(key);
      return key;
    }

    private static String setup(String name) {
      String key = SETUP_PREFIX + name;
      ALL.add(key);
      return key;
    }
  }
}
