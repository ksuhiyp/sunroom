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
import sh3dgpu.install.InstallFailure;
import sh3dgpu.install.PinnedZip;
import sh3dgpu.install.RendererInstaller;
import sh3dgpu.install.RendererPin;
import sh3dgpu.sidecar.Platform;

/**
 * The install window's lines (P3-5 design section 5.4): what the installer tells, as sentences from the
 * {@code INSTALL_WINDOW.*} keys of package.properties. Megabytes are counted as {@link RendererReadiness#megabytes},
 * so the window and the GPU Photo windows say the same numbers. Of a reason that comes from another program (a
 * traceback, an exception's message) only the last line that says something is shown, cut to {@link #REASON_CHARS}
 * characters; the whole of it is in {@code plugin.log}. Swing-free, any thread.
 */
final class InstallTexts {
  /** Every key of package.properties these texts read. Unmodifiable. */
  static final List<String> LABEL_KEYS = Collections.unmodifiableList(new ArrayList<String>(Key.ALL));
  /** The most of another program's reason that is shown. */
  static final int REASON_CHARS = 200;
  /** The installer's detail when the user's Stop ended the pre-warm. */
  private static final String STOPPED_DETAIL = "stopped";

  private final ResourceBundle labels;

  /** @param labels the plugin's package.properties, holding {@link #LABEL_KEYS} */
  InstallTexts(ResourceBundle labels) {
    this.labels = Objects.requireNonNull(labels, "labels");
  }

  /** Which renderer is installed and what it takes; "" on a system no renderer is built for. */
  String header(RendererPin pin, Platform platform) {
    PinnedZip zip = pin.zip(platform);
    if (zip == null) {
      return "";
    }
    return text(Key.HEADER, pin.renderer(), RendererReadiness.megabytes(zip.size()),
        RendererReadiness.megabytes(zip.unpackedSize()));
  }

  /**
   * The line of a running step.
   *
   * @param done the bytes of the download or the unpack so far; with {@code total}, 0 when not known
   * @param elapsedMs how long the pre-warm has compiled; negative while it only checks the GPU
   * @param step the pre-warm's step, from 0, or null
   * @param count the pre-warm's number of steps, or null
   */
  String line(RendererInstaller.Step stepNow, long done, long total, long elapsedMs, Integer step, Integer count) {
    switch (stepNow) {
      case SPACE:
        return text(Key.SPACE);
      case DOWNLOAD:
        return total > 0 ? text(Key.DOWNLOAD_OF, RendererReadiness.megabytes(done),
            RendererReadiness.megabytes(total)) : text(Key.DOWNLOAD);
      case CHECK:
        return text(Key.CHECK);
      case UNPACK:
        return total > 0 ? text(Key.UNPACK_OF, RendererReadiness.megabytes(done),
            RendererReadiness.megabytes(total)) : text(Key.UNPACK);
      case TEST:
        return text(Key.TEST);
      case SWAP:
        return text(Key.SWAP);
      case PREWARM:
        if (elapsedMs < 0) {
          return text(Key.PREWARM_CHECKING);
        }
        long seconds = elapsedMs / 1000;
        String time = String.format(Locale.ROOT, "%d:%02d", seconds / 60, seconds % 60);
        String preparing = text(Key.PREWARM_COMPILING, time);
        return step != null && count != null
            ? text(Key.PREWARM_STEP, preparing, String.valueOf(step + 1), String.valueOf(count)) : preparing;
      default:
        return "";
    }
  }

  /**
   * Why the install failed; a download's failure ends with how to get past it by hand.
   *
   * @param zip the pinned zip, or null on a system no renderer is built for
   * @param release the release page's address
   */
  String failure(InstallFailure failure, PinnedZip zip, String release) {
    String sentence = sentence(failure.kind(), failure.arguments());
    if (failure.manualRoute() && zip != null) {
      return sentence + "\n" + text(Key.MANUAL_ROUTE, zip.file(), release);
    }
    return sentence;
  }

  /** What a finished install says; {@code detail} says why it was not pre-warmed, else null. */
  String outcome(RendererInstaller.Outcome outcome, String detail) {
    switch (outcome) {
      case INSTALLED:
        return text(Key.INSTALLED);
      case INSTALLED_NOT_PREWARMED:
        if (detail == null || STOPPED_DETAIL.equals(detail)) {
          return text(Key.NOT_PREPARED);
        }
        return text(Key.PREPARE_FAILED, reason(detail));
      default:
        return text(Key.NO_USABLE_GPU);
    }
  }

  /** The user's Stop ended the install before the renderer was put in place. */
  String stopped() {
    return text(Key.STOPPED);
  }

  private String sentence(InstallFailure.Kind kind, Object[] arguments) {
    switch (kind) {
      case NO_SPACE:
        Object needed = argument(arguments, 0);
        return text(Key.NO_SPACE, needed instanceof Number
            ? RendererReadiness.megabytes(((Number) needed).longValue()) : string(needed), string(argument(arguments, 1)));
      case NETWORK:
        return argument(arguments, 0) == null ? text(Key.NETWORK)
            : text(Key.NETWORK_BECAUSE, reason(string(arguments[0])));
      case HTTP_STATUS:
        return text(Key.HTTP_STATUS, string(argument(arguments, 0)));
      case REDIRECT_REFUSED:
        return text(Key.REDIRECT_REFUSED, reason(string(argument(arguments, 0))));
      case TOO_MANY_REDIRECTS:
        return text(Key.TOO_MANY_REDIRECTS, string(argument(arguments, 0)));
      case WRONG_SIZE:
        return text(Key.WRONG_SIZE, string(argument(arguments, 1)), string(argument(arguments, 0)));
      case WRONG_HASH:
        return text(Key.WRONG_HASH, string(argument(arguments, 0)));
      case NOT_PINNED:
        return text(Key.NOT_PINNED, string(argument(arguments, 0)), string(argument(arguments, 1)));
      case BAD_ZIP:
        return text(Key.BAD_ZIP, reason(string(argument(arguments, 0))));
      case SMOKE_FAILED:
        return text(Key.SMOKE_FAILED, reason(string(argument(arguments, 0))));
      case IN_USE_OTHER_SH3D:
        return text(Key.IN_USE_OTHER);
      case IN_USE_FOLDER:
        return withDetails(text(Key.IN_USE_FOLDER), arguments);
      case SWAP_FAILED:
        return withDetails(text(Key.SWAP_FAILED), arguments);
      case INSTALLING_ELSEWHERE:
        return text(Key.ELSEWHERE);
      default:
        return withDetails(text(Key.FAILED), arguments);
    }
  }

  private String withDetails(String sentence, Object[] arguments) {
    Object detail = argument(arguments, 0);
    return detail == null ? sentence : text(Key.DETAILS, sentence, reason(string(detail)));
  }

  /** The last line of {@code said} that is not blank, at most {@link #REASON_CHARS} characters. */
  static String reason(String said) {
    String last = "";
    for (String line : said.split("\\R")) {
      if (!line.trim().isEmpty()) {
        last = line.trim();
      }
    }
    return last.length() > REASON_CHARS ? last.substring(0, REASON_CHARS) : last;
  }

  private static Object argument(Object[] arguments, int index) {
    return index < arguments.length ? arguments[index] : null;
  }

  /** A number as its digits, with no grouping. */
  private static String string(Object argument) {
    return argument == null ? "" : String.valueOf(argument);
  }

  private String text(String key, Object... arguments) {
    return MessageFormat.format(labels.getString(key), arguments);
  }

  private static final class Key {
    static final List<String> ALL = new ArrayList<String>();

    static final String HEADER = add("header");
    static final String SPACE = add("space");
    static final String DOWNLOAD = add("download");
    static final String DOWNLOAD_OF = add("downloadOf");
    static final String CHECK = add("check");
    static final String UNPACK = add("unpack");
    static final String UNPACK_OF = add("unpackOf");
    static final String TEST = add("test");
    static final String SWAP = add("swap");
    static final String PREWARM_CHECKING = add("prewarm.checking");
    static final String PREWARM_COMPILING = add("prewarm.compiling");
    static final String PREWARM_STEP = add("prewarm.step");
    static final String NO_SPACE = add("failed.noSpace");
    static final String NETWORK = add("failed.network");
    static final String NETWORK_BECAUSE = add("failed.networkBecause");
    static final String HTTP_STATUS = add("failed.httpStatus");
    static final String REDIRECT_REFUSED = add("failed.redirectRefused");
    static final String TOO_MANY_REDIRECTS = add("failed.tooManyRedirects");
    static final String WRONG_SIZE = add("failed.wrongSize");
    static final String WRONG_HASH = add("failed.wrongHash");
    static final String NOT_PINNED = add("failed.notPinned");
    static final String BAD_ZIP = add("failed.badZip");
    static final String SMOKE_FAILED = add("failed.smokeFailed");
    static final String IN_USE_OTHER = add("failed.inUseOtherSh3d");
    static final String IN_USE_FOLDER = add("failed.inUseFolder");
    static final String SWAP_FAILED = add("failed.swap");
    static final String ELSEWHERE = add("failed.installingElsewhere");
    static final String FAILED = add("failed.io");
    static final String DETAILS = add("failed.details");
    static final String MANUAL_ROUTE = add("manualRoute");
    static final String INSTALLED = add("installed");
    static final String NOT_PREPARED = add("installed.notPrepared");
    static final String PREPARE_FAILED = add("installed.prepareFailed");
    static final String NO_USABLE_GPU = add("installed.noUsableGpu");
    static final String STOPPED = add("stopped");

    private Key() {
    }

    private static String add(String name) {
      String key = "INSTALL_WINDOW." + name;
      ALL.add(key);
      return key;
    }
  }
}
