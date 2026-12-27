// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.install;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** One platform's renderer zip as the pin records it. */
public final class PinnedZip {
  private final String file;
  private final String url;
  private final long size;
  private final String sha256;
  private final long unpackedSize;
  private final int files;
  private final List<String> executables;

  PinnedZip(String file, String url, long size, String sha256, long unpackedSize, int files, List<String> executables) {
    this.file = file;
    this.url = url;
    this.size = size;
    this.sha256 = sha256;
    this.unpackedSize = unpackedSize;
    this.files = files;
    this.executables = Collections.unmodifiableList(new ArrayList<String>(executables));
  }

  /** The zip's file name. */
  public String file() {
    return file;
  }

  /** Where the release holds it; a download takes its address from {@link DownloadAddress}. */
  public String url() {
    return url;
  }

  /** The zip's size in bytes. */
  public long size() {
    return size;
  }

  /** The zip's SHA-256, in lower-case hex. */
  public String sha256() {
    return sha256;
  }

  /** The bytes its files take unpacked. */
  public long unpackedSize() {
    return unpackedSize;
  }

  /** How many files it holds. */
  public int files() {
    return files;
  }

  /** The entries to make executable after unpacking; none on Windows. */
  public List<String> executables() {
    return executables;
  }
}
