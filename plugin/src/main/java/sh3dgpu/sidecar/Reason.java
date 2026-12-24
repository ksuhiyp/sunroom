// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;

/**
 * Why the renderer cannot be used, as a keyed sentence: the dialog shows {@link #labelKey()}'s text in
 * package.properties filled with {@link #arguments()}, so a translator gets the whole sentence; the logs and
 * {@link RendererUnavailableException#reason()} keep {@link #english()}, exactly as the client wrote it before.
 *
 * <p>A sentence the plugin composes takes its figures (a path, a time, a code) as arguments. Text that comes from
 * outside the plugin (an exception's message, the renderer's own error message, a line it wrote) stays English and
 * is the last argument, shown after {@code Details:} in the key's text. An argument is text, never a number:
 * MessageFormat would group the digits of one ({@code -1,073,741,819}) where the log writes {@code -1073741819}, and
 * an exit code is what a user copies into a search.
 */
public final class Reason {
  /** The prefix of every key in package.properties. */
  public static final String PREFIX = "GPU_PHOTO.why.";

  private static final List<String> KEYS = Collections.unmodifiableList(Arrays.asList(
      "notInstalled",
      "noPython",
      "pathNotUsable",
      "noHello",
      "interrupted",
      "failed",
      "clientClosed",
      "cannotStart",
      "exited",
      "exitedBeforeHello",
      "closedOutput",
      "closedOutputBeforeHello",
      "notProtocol",
      "lineNotProtocol",
      "startError",
      "notHello",
      "wrongProtocol",
      "stoppedReading",
      "clientFailure",
      "noDoneAfterStop",
      "noDoneAfterStopping",
      "noExitAfterBye"));

  /** The keys of package.properties the reasons read: {@link #PREFIX} and each key. */
  public static final List<String> LABEL_KEYS = labelKeys();

  private final String key;
  private final String english;
  private final Object[] arguments;

  private Reason(String key, String english, Object[] arguments) {
    this.key = key;
    this.english = english;
    this.arguments = arguments;
  }

  /**
   * A reason.
   *
   * @param key one of the declared keys, without {@link #PREFIX}
   * @param english the sentence as logs and assertions have it
   * @param arguments the figures of the key's text, and last, the detail from outside the plugin if the text has one
   * @throws IllegalArgumentException if {@code key} is not declared, or an argument is a number (pass
   *     {@code String.valueOf})
   */
  public static Reason of(String key, String english, Object... arguments) {
    if (!KEYS.contains(key)) {
      throw new IllegalArgumentException("Not a reason key: " + key);
    }
    for (Object argument : arguments) {
      if (argument instanceof Number) {
        throw new IllegalArgumentException("A number is passed as text, or MessageFormat groups its digits: "
            + argument);
      }
    }
    return new Reason(key, english, arguments.clone());
  }

  /** The key without its prefix. */
  public String key() {
    return key;
  }

  /** The key in package.properties. */
  public String labelKey() {
    return PREFIX + key;
  }

  /** The arguments of the key's text (a copy). */
  public Object[] arguments() {
    return arguments.clone();
  }

  /** The sentence in English, as the logs and {@link RendererUnavailableException#reason()} have it. */
  public String english() {
    return english;
  }

  @Override
  public String toString() {
    return english;
  }

  private static List<String> labelKeys() {
    List<String> labelKeys = new ArrayList<String>();
    for (String key : KEYS) {
      labelKeys.add(PREFIX + key);
    }
    return Collections.unmodifiableList(labelKeys);
  }
}
