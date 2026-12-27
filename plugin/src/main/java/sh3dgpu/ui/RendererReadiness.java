// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.Objects;
import java.util.concurrent.CompletionException;
import java.util.concurrent.ExecutionException;
import java.util.regex.Pattern;
import sh3dgpu.install.PinnedZip;
import sh3dgpu.install.RendererPin;
import sh3dgpu.sidecar.GpuCheck;
import sh3dgpu.sidecar.Platform;
import sh3dgpu.sidecar.PluginLog;
import sh3dgpu.sidecar.Reason;
import sh3dgpu.sidecar.RendererCommand;
import sh3dgpu.sidecar.RendererMessages.Hello;
import sh3dgpu.sidecar.RendererMessages.RendererError;
import sh3dgpu.sidecar.RendererUnavailableException;
import sh3dgpu.sidecar.RendererVersion;

/**
 * Whether GPU Photo's renderer is ready, and what the windows offer when it is not (P3-5 design sections 5.2 and 5.3,
 * AC-04-2, AC-23-2, BL-232, BL-233): the GPU is checked before any download, a PC that cannot run the renderer is
 * offered no install, a missing or older renderer of the plugin's own folder is offered Install renderer…, one that
 * will not start Reinstall renderer…, and a developer's renderer ({@code -Dsunroom.renderer},
 * {@code SUNROOM_RENDERER}, or a given command) is never replaced. Each decider looks at one thing; {@link
 * ReadinessCheck} calls them in order. Immutable; any thread.
 */
public final class RendererReadiness {
  /** What the windows know of the renderer. */
  public enum State {
    /** The GPU or the renderer is being looked at. */
    CHECKING,
    /** No NVIDIA GPU, or its driver is older than the pin's floor: nothing to install. */
    NO_USABLE_GPU,
    /** The plugin's own renderer folder is not there (or holds no renderer), and the GPU passed or could not be read. */
    NO_RENDERER,
    /** The plugin's own renderer is older than the pin's. */
    OLDER_RENDERER,
    /** The plugin's own renderer is there and did not start. */
    WONT_START,
    /** A renderer is being installed, from this window or another. */
    INSTALLING,
    /** The renderer said hello, on a usable GPU, and is new enough. */
    READY,
    /** A developer's renderer cannot be used, or the renderer failed in a way a reinstall does not mend. */
    UNAVAILABLE,
    /** No renderer is built for this system. */
    UNSUPPORTED
  }

  /** What the windows offer to do about it. */
  public enum Offer {
    NONE,
    /** Install renderer…: there is none, or an older one. */
    INSTALL,
    /** Reinstall renderer…: the one there will not start. */
    REINSTALL
  }

  /** The sentence {@link RenderTexts#readiness} gives, with {@link #arguments()}. */
  enum Line {
    NONE,
    CHECKING,
    INSTALLING,
    /** {0} what was seen: nvidia-smi's words, or the renderer's notes. */
    NO_NVIDIA_GPU,
    /** {0} the driver, {1} the floor. */
    DRIVER_TOO_OLD,
    /** The renderer's own {@code driver-too-old}: no floor to name. */
    DRIVER_TOO_OLD_RENDERER,
    /** {0} MB to download, {1} MB on disk. */
    NO_RENDERER,
    /** {0} why the GPU could not be checked, {1} MB to download, {2} MB on disk. */
    GPU_UNCHECKED,
    /** {0} the plugin's version, {1} the renderer it needs, {2} the one installed, {3} and {4} as NO_RENDERER. */
    OLDER_RENDERER,
    /** {0} the folder, {1} why (a {@link Reason}). */
    WONT_START,
    /** {0} why (a {@link Reason}). */
    UNAVAILABLE,
    /** {0} the renderer's version, {1} {@link GpuPhotoController#MIN_RENDERER}. */
    RENDERER_TOO_OLD,
    UNSUPPORTED
  }

  /**
   * The keys of the client's reasons that mean the renderer did not start (P3-5 design section 5.3): a reinstall may
   * mend them when the renderer is the plugin's own. Unmodifiable.
   */
  public static final List<String> WONT_START_KEYS = Collections.unmodifiableList(Arrays.asList("cannotStart",
      "exitedBeforeHello", "closedOutputBeforeHello", "noHello", "notProtocol", "notHello", "wrongProtocol",
      "startError", "noPython"));
  /** A driver version {@link RendererVersion} can compare; others ({@code n/a}, empty) are not compared. */
  private static final Pattern DOTTED = Pattern.compile("[0-9]+(\\.[0-9]+)*");
  private static final Object[] NO_ARGUMENTS = new Object[0];
  private static final RendererReadiness CHECKING = new RendererReadiness(State.CHECKING, Offer.NONE, Line.CHECKING,
      null);
  private static final RendererReadiness INSTALLING = new RendererReadiness(State.INSTALLING, Offer.NONE,
      Line.INSTALLING, null);

  private final State state;
  private final Offer offer;
  private final Line line;
  private final Object[] arguments;
  private final Hello hello;

  private RendererReadiness(State state, Offer offer, Line line, Hello hello, Object... arguments) {
    this.state = state;
    this.offer = offer;
    this.line = line;
    this.hello = hello;
    this.arguments = arguments.length == 0 ? NO_ARGUMENTS : arguments.clone();
  }

  /** The GPU or the renderer is being looked at. */
  static RendererReadiness checking() {
    return CHECKING;
  }

  /** A renderer is being installed. */
  static RendererReadiness installing() {
    return INSTALLING;
  }

  /**
   * What the command alone decides, or null when the GPU check (the plugin's own folder holds no renderer) or the hello
   * (a renderer is there) must decide. A developer's renderer that is not there is {@link State#UNAVAILABLE}, with no
   * offer; the plugin's own folder on a system no zip is built for ({@code platform} null) is
   * {@link State#UNSUPPORTED}.
   */
  public static RendererReadiness ofCommand(RendererCommand command, Platform platform, RendererPin pin) {
    Objects.requireNonNull(command, "command");
    Objects.requireNonNull(pin, "pin");
    if (!command.replaceable()) {
      return command.installed() ? null
          : new RendererReadiness(State.UNAVAILABLE, Offer.NONE, Line.UNAVAILABLE, null, command.problemWhy());
    }
    return platform == null ? unsupported() : null;
  }

  /**
   * What the GPU check decides when the plugin's own folder holds no renderer, before any download: no NVIDIA GPU or a
   * driver below the floor offers no install; a check that could not be read offers it with a line that says so, for
   * the renderer's hello to decide after the install.
   */
  public static RendererReadiness ofGpuCheck(GpuCheck.Result result, RendererPin pin, Platform platform) {
    Objects.requireNonNull(result, "result");
    Objects.requireNonNull(pin, "pin");
    if (platform == null) {
      return unsupported();
    }
    PinnedZip zip = pin.zip(platform);
    String download = megabytes(zip.size());
    String disk = megabytes(zip.unpackedSize());
    switch (result.kind()) {
      case NO_GPU:
        return new RendererReadiness(State.NO_USABLE_GPU, Offer.NONE, Line.NO_NVIDIA_GPU, null, result.detail());
      case DRIVER_TOO_OLD:
        return new RendererReadiness(State.NO_USABLE_GPU, Offer.NONE, Line.DRIVER_TOO_OLD, null, result.driver(),
            result.floor());
      case UNKNOWN:
        return new RendererReadiness(State.NO_RENDERER, Offer.INSTALL, Line.GPU_UNCHECKED, null, result.detail(),
            download, disk);
      default:
        return new RendererReadiness(State.NO_RENDERER, Offer.INSTALL, Line.NO_RENDERER, null, download, disk);
    }
  }

  /**
   * As {@link #ofGpuCheck(GpuCheck.Result, RendererPin, Platform)}, for {@code command}: a folder that is there but
   * holds no Python (a broken install) is offered the reinstall, once the GPU passed or could not be read.
   */
  public static RendererReadiness ofGpuCheck(GpuCheck.Result result, RendererCommand command, RendererPin pin,
                                             Platform platform) {
    RendererReadiness readiness = ofGpuCheck(result, pin, platform);
    Reason why = command.problemWhy();
    if (readiness.offer == Offer.INSTALL && why != null && WONT_START_KEYS.contains(why.key())) {
      return ofFailure(new RendererUnavailableException(why), command);
    }
    return readiness;
  }

  /**
   * What the renderer's hello decides: no GPU, or a driver it names below the pin's floor (a driver that cannot be
   * read does not block: the renderer's own {@code driver-too-old} is the net), is {@link State#NO_USABLE_GPU}; the
   * plugin's own renderer older than the pin's is offered the install, and a newer one is never downgraded; a
   * developer's renderer older than {@link GpuPhotoController#MIN_RENDERER} is refused.
   *
   * @param pluginVersion this plugin's version, named in the older renderer's line
   */
  public static RendererReadiness ofHello(Hello hello, RendererCommand command, RendererPin pin, Platform platform,
                                          String pluginVersion) {
    Objects.requireNonNull(hello, "hello");
    Objects.requireNonNull(command, "command");
    Objects.requireNonNull(pin, "pin");
    if (!hello.gpuAvailable()) {
      String seen = hello.notes().isEmpty() ? "devices: []" : String.join(RenderTexts.NOTE_SEPARATOR, hello.notes());
      return new RendererReadiness(State.NO_USABLE_GPU, Offer.NONE, Line.NO_NVIDIA_GPU, hello, seen);
    }
    String driver = hello.driver();
    String floor = platform == null ? null : pin.minDriver(platform);
    if (driver != null && floor != null && DOTTED.matcher(driver).matches()
        && !RendererVersion.atLeast(driver, floor)) {
      return new RendererReadiness(State.NO_USABLE_GPU, Offer.NONE, Line.DRIVER_TOO_OLD, hello, driver, floor);
    }
    if (command.replaceable() && platform != null) {
      if (!RendererVersion.atLeast(hello.renderer(), pin.renderer())) {
        PinnedZip zip = pin.zip(platform);
        return new RendererReadiness(State.OLDER_RENDERER, Offer.INSTALL, Line.OLDER_RENDERER, hello, pluginVersion,
            pin.renderer(), hello.renderer(), megabytes(zip.size()), megabytes(zip.unpackedSize()));
      }
    } else if (!RendererVersion.atLeast(hello.renderer(), GpuPhotoController.MIN_RENDERER)) {
      return new RendererReadiness(State.UNAVAILABLE, Offer.NONE, Line.RENDERER_TOO_OLD, hello, hello.renderer(),
          GpuPhotoController.MIN_RENDERER);
    }
    return new RendererReadiness(State.READY, Offer.NONE, Line.NONE, hello);
  }

  /**
   * What a failed hello decides: a renderer of the plugin's own folder that did not start ({@link #WONT_START_KEYS})
   * is offered the reinstall; any other failure, or a developer's renderer, is {@link State#UNAVAILABLE} with no
   * offer.
   *
   * @param command the renderer's command, or null when it is not known
   */
  public static RendererReadiness ofFailure(Throwable failure, RendererCommand command) {
    Reason why = reasonOf(failure);
    if (command != null && command.replaceable() && WONT_START_KEYS.contains(why.key())) {
      String folder = command.folder() != null ? command.folder().toString()
          : command.argv().isEmpty() ? "" : command.argv().get(0);
      return new RendererReadiness(State.WONT_START, Offer.REINSTALL, Line.WONT_START, null, folder, why);
    }
    return new RendererReadiness(State.UNAVAILABLE, Offer.NONE, Line.UNAVAILABLE, null, why);
  }

  /**
   * What a render's error decides: {@code no-device} and {@code driver-too-old} leave no usable GPU; null for any
   * other code, which leaves the readiness as it was.
   */
  public static RendererReadiness ofRendererError(RendererError error) {
    String code = error.rawCode() != null ? error.rawCode() : error.code();
    if (RendererError.NO_DEVICE.equals(code)) {
      return new RendererReadiness(State.NO_USABLE_GPU, Offer.NONE, Line.NO_NVIDIA_GPU, null, error.message());
    }
    if (RendererError.DRIVER_TOO_OLD.equals(code)) {
      return new RendererReadiness(State.NO_USABLE_GPU, Offer.NONE, Line.DRIVER_TOO_OLD_RENDERER, null);
    }
    return null;
  }

  /**
   * The client's reason behind {@code failure} (a {@link CompletionException} or {@link ExecutionException} unwrapped);
   * a failure that is not the client's own reason is "The renderer failed", with its message as the detail.
   */
  static Reason reasonOf(Throwable failure) {
    Throwable cause = failure;
    while ((cause instanceof CompletionException || cause instanceof ExecutionException) && cause.getCause() != null) {
      cause = cause.getCause();
    }
    if (cause instanceof RendererUnavailableException) {
      return ((RendererUnavailableException) cause).why();
    }
    String detail = cause != null ? PluginLog.describe(cause) : "no hello";
    return Reason.of("failed", "The renderer failed: " + detail, detail);
  }

  /**
   * Bytes as whole megabytes, decimal (1 MB = 1,000,000 bytes, as a download is counted) and rounded to the nearest,
   * with no grouping: 167,390,485 bytes is "167".
   */
  static String megabytes(long bytes) {
    return Long.toString(Math.round(bytes / 1_000_000.0));
  }

  private static RendererReadiness unsupported() {
    return new RendererReadiness(State.UNSUPPORTED, Offer.NONE, Line.UNSUPPORTED, null);
  }

  public State state() {
    return state;
  }

  public Offer offer() {
    return offer;
  }

  /**
   * The values the window's sentence names, in its order (Strings, or a {@link Reason} for why); a copy. Empty for
   * {@link State#READY}, {@link State#CHECKING} and {@link State#INSTALLING}.
   */
  public Object[] arguments() {
    return arguments.clone();
  }

  /** The sentence the windows show. */
  Line line() {
    return line;
  }

  /** The hello this was decided from, or null: the device line names its GPU. */
  Hello hello() {
    return hello;
  }

  /** Whether the windows show the sentence as a problem: no GPU, a renderer that will not start, or none possible. */
  boolean error() {
    return state == State.NO_USABLE_GPU || state == State.WONT_START || state == State.UNAVAILABLE
        || state == State.UNSUPPORTED;
  }

  @Override
  public String toString() {
    return state + "/" + offer + "/" + line + Arrays.toString(arguments);
  }
}
