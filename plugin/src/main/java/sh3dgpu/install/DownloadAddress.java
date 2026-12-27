// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.install;

import java.net.URI;
import java.util.Map;
import java.util.Properties;

/**
 * Where a renderer zip is downloaded from: the pinned url, or for a test another folder named by the system property
 * {@value #PROPERTY} or else the variable {@value #VARIABLE}. Only {@code https} is accepted, and under a test address
 * plain {@code http} to this machine; the pinned SHA-256 guards the bytes whatever the address (P3-5 design §5.1).
 */
public final class DownloadAddress {
  public static final String PROPERTY = "sunroom.rendererDownload";
  public static final String VARIABLE = "SUNROOM_RENDERER_DOWNLOAD";

  private DownloadAddress() {
  }

  /**
   * The address of {@code zip}.
   *
   * @throws IllegalArgumentException if it is one that may not be used
   */
  public static URI of(PinnedZip zip, Map<String, String> env, Properties props) {
    String folder = testFolder(env, props);
    URI uri = folder == null ? URI.create(zip.url())
        : URI.create((folder.endsWith("/") ? folder : folder + "/") + zip.file());
    if (!allowed(uri, folder != null)) {
      throw new IllegalArgumentException("Refused download address " + uri + ": https is needed"
          + (folder == null ? "" : ", or http on 127.0.0.1 or localhost"));
    }
    return uri;
  }

  /** Whether a test address replaces the pinned one. */
  public static boolean testAddress(Map<String, String> env, Properties props) {
    return testFolder(env, props) != null;
  }

  /** Whether {@code uri} may be fetched, a redirect's included; {@code testAddress} as {@link #testAddress} says. */
  public static boolean allowed(URI uri, boolean testAddress) {
    String scheme = uri.getScheme();
    String host = uri.getHost();
    if (host == null) {
      return false;
    }
    if ("https".equalsIgnoreCase(scheme)) {
      return true;
    }
    return testAddress && "http".equalsIgnoreCase(scheme)
        && (host.equals("127.0.0.1") || host.equalsIgnoreCase("localhost"));
  }

  private static String testFolder(Map<String, String> env, Properties props) {
    String folder = props.getProperty(PROPERTY);
    if (folder == null || folder.trim().isEmpty()) {
      folder = env.get(VARIABLE);
    }
    return folder == null || folder.trim().isEmpty() ? null : folder.trim();
  }
}
