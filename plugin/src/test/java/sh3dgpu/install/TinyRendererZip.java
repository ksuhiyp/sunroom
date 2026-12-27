// SPDX-License-Identifier: GPL-2.0-or-later
package sh3dgpu.install;

import java.io.IOException;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;

/**
 * A renderer zip in miniature: {@code renderer/python/bin/python3} is a POSIX sh script that speaks just enough of the
 * protocol and of {@code prewarm}, and ignores every argument but a last {@code prewarm}. POSIX only.
 */
final class TinyRendererZip {
  static final String PYTHON = "renderer/python/bin/python3";
  static final String FILE = "tiny-renderer.zip";

  private TinyRendererZip() {
  }

  static String hello(String version) {
    return "echo '{\"type\":\"hello\",\"protocol\":1,\"renderer\":\"" + version
        + "\",\"luxcore\":\"2.10\",\"devices\":[],\"optix\":false,\"notes\":[]}'";
  }

  /** Answers {@code hello}, then exits at {@code bye} or at the end of its input. */
  static String serve(String version) {
    return hello(version) + "\nwhile read -r line; do case \"$line\" in *'\"bye\"'*) exit 0;; esac; done";
  }

  static final String PREWARMED = "echo '{\"type\":\"prewarm\",\"phase\":\"checking\"}'\n"
      + "echo '{\"type\":\"prewarmed\",\"gpu\":true,\"cold\":false,\"forced\":false}'";

  /** The script: {@code prewarm} run for a last argument {@code prewarm}, else {@code serve}. */
  static String script(String serve, String prewarm) {
    return "#!/bin/sh\nfor last; do :; done\nif [ \"$last\" = prewarm ]; then\n" + prewarm + "\nexit 0\nfi\n"
        + serve + "\n";
  }

  static void write(Path zip, String version) throws IOException {
    writeScript(zip, script(serve(version), PREWARMED));
  }

  static void writeScript(Path zip, String script) throws IOException {
    try (OutputStream file = Files.newOutputStream(zip);
        ZipOutputStream out = new ZipOutputStream(file, StandardCharsets.UTF_8)) {
      out.putNextEntry(new ZipEntry(PYTHON));
      out.write(script.getBytes(StandardCharsets.UTF_8));
      out.closeEntry();
    }
  }

  /** The pin of {@code zip}, as {@code renderer-pin.json} would give it, for both platforms. */
  static RendererPin pin(Path zip, String version) throws IOException {
    long unpacked = 0;
    int files = 0;
    try (java.util.zip.ZipFile archive = new java.util.zip.ZipFile(zip.toFile())) {
      for (ZipEntry entry : java.util.Collections.list(archive.entries())) {
        unpacked += entry.getSize();
        files++;
      }
    }
    String entry = "{\"file\":\"" + FILE + "\",\"url\":\"https://example.invalid/" + FILE + "\",\"size\":"
        + Files.size(zip) + ",\"sha256\":\"" + sha256(zip) + "\",\"unpackedSize\":" + unpacked + ",\"files\":" + files
        + ",\"executables\":[\"" + PYTHON + "\"]}";
    return RendererPin.parse("{\"pin\":1,\"renderer\":\"" + version + "\",\"release\":\"https://example.invalid/r\","
        + "\"minDriver\":{\"windows\":\"1.0\",\"linux\":\"1.0\"},\"zips\":{\"windows-x64\":" + entry
        + ",\"linux-x86_64\":" + entry + "}}");
  }

  private static String sha256(Path file) throws IOException {
    try {
      StringBuilder hex = new StringBuilder();
      for (byte b : MessageDigest.getInstance("SHA-256").digest(Files.readAllBytes(file))) {
        hex.append(String.format("%02x", b & 0xff));
      }
      return hex.toString();
    } catch (NoSuchAlgorithmException e) {
      throw new AssertionError(e);
    }
  }
}
