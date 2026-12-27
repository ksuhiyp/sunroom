// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.install;

import java.io.EOFException;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.FileAlreadyExistsException;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.nio.file.attribute.PosixFileAttributeView;
import java.nio.file.attribute.PosixFilePermissions;
import java.util.Enumeration;
import java.util.HashSet;
import java.util.Set;
import java.util.function.BooleanSupplier;
import java.util.zip.ZipEntry;
import java.util.zip.ZipException;
import java.util.zip.ZipFile;
import sh3dgpu.sidecar.PluginLog;

/**
 * Unpacks a verified renderer zip into {@code renderer.new} (P3-5 design §5.4 step 3): only entries under
 * {@value #TOP}, which is stripped, as many files and bytes as the pin records, and on POSIX the pin's executables
 * made 0755. Anything else refuses the whole zip and leaves no {@code target}.
 */
public final class Unpacker {
  private static final String TOP = "renderer/";
  private static final String EXECUTABLE_MODE = "rwxr-xr-x";
  private static final int BUFFER = 64 * 1024;

  private Unpacker() {
  }

  /**
   * Deletes {@code target}, then unpacks {@code zip} into it. {@code progress} counts the bytes written against
   * {@link PinnedZip#unpackedSize()}; {@code stopped} is asked between entries and while one is copied. On any
   * failure and on Stop, {@code target} is deleted again.
   *
   * @throws InstallFailure {@code BAD_ZIP} for a zip that is not the pinned one's shape, {@code IO} for a read or a
   *     write that fails
   */
  public static void unpack(Path zip, Path target, PinnedZip pin, Progress progress, BooleanSupplier stopped)
      throws InstallFailure, InstallStopped {
    try {
      RendererSwap.deleteTree(target);
    } catch (IOException ex) {
      throw new InstallFailure(InstallFailure.Kind.IO, ex, ex.toString());
    }
    boolean unpacked = false;
    try (ZipFile archive = new ZipFile(zip.toFile(), StandardCharsets.UTF_8)) {
      extract(archive, target.toAbsolutePath().normalize(), pin, progress, stopped);
      unpacked = true;
    } catch (ZipException | EOFException | FileAlreadyExistsException | IllegalArgumentException ex) {
      // IllegalArgumentException: a name that is not UTF-8, or one the file system cannot hold.
      throw badZip(ex, ex.toString());
    } catch (IOException ex) {
      throw new InstallFailure(InstallFailure.Kind.IO, ex, ex.toString());
    } finally {
      if (!unpacked) {
        try {
          RendererSwap.deleteTree(target);
        } catch (IOException left) {
          // The failure being thrown is the one to tell; the next unpack deletes what is left.
          PluginLog.session().failure("could not delete " + target, left);
        }
      }
    }
  }

  private static void extract(ZipFile archive, Path target, PinnedZip pin, Progress progress,
      BooleanSupplier stopped) throws IOException, InstallFailure, InstallStopped {
    Files.createDirectories(target);
    Set<String> names = new HashSet<String>();
    byte[] buffer = new byte[BUFFER];
    int files = 0;
    long bytes = 0;
    Enumeration<? extends ZipEntry> entries = archive.entries();
    while (entries.hasMoreElements()) {
      checkStop(stopped);
      ZipEntry entry = entries.nextElement();
      String name = entry.getName();
      if (!names.add(name)) {
        throw badZip(null, "the entry " + name + " is there twice");
      }
      Path path = place(target, name);
      if (name.endsWith("/")) {
        Files.createDirectories(path);
        continue;
      }
      if (++files > pin.files()) {
        throw badZip(null, "more than the " + pin.files() + " files expected");
      }
      Files.createDirectories(path.getParent());
      long length = 0;
      try (InputStream in = archive.getInputStream(entry);
          OutputStream out = Files.newOutputStream(path, StandardOpenOption.CREATE_NEW, StandardOpenOption.WRITE)) {
        for (int read = in.read(buffer); read >= 0; read = in.read(buffer)) {
          checkStop(stopped);
          length += read;
          bytes += read;
          if (bytes > pin.unpackedSize()) {
            throw badZip(null, "more than the " + pin.unpackedSize() + " bytes expected");
          }
          out.write(buffer, 0, read);
          progress.bytes(bytes, pin.unpackedSize());
        }
      }
      if (entry.getSize() >= 0 && length != entry.getSize()) {
        throw badZip(null, "the entry " + name + " holds " + length + " bytes, not " + entry.getSize());
      }
    }
    if (files != pin.files() || bytes != pin.unpackedSize()) {
      throw badZip(null, files + " files and " + bytes + " bytes, not " + pin.files() + " and " + pin.unpackedSize());
    }
    makeExecutable(target, pin);
  }

  private static void makeExecutable(Path target, PinnedZip pin) throws IOException, InstallFailure {
    boolean posix = Files.getFileStore(target).supportsFileAttributeView(PosixFileAttributeView.class);
    for (String name : pin.executables()) {
      Path path = place(target, name);
      if (!Files.isRegularFile(path, LinkOption.NOFOLLOW_LINKS)) {
        throw badZip(null, "the executable " + name + " is not there");
      }
      if (posix) {
        Files.setPosixFilePermissions(path, PosixFilePermissions.fromString(EXECUTABLE_MODE));
      }
    }
  }

  /** Where the entry {@code name} goes in {@code target}; BAD_ZIP for a name that could go anywhere else. */
  private static Path place(Path target, String name) throws InstallFailure {
    if (!name.startsWith(TOP) || name.indexOf('\\') >= 0) {
      throw refused(name);
    }
    String relative = name.substring(TOP.length());
    if (relative.isEmpty()) {
      if (name.equals(TOP)) {
        return target;
      }
      throw refused(name);
    }
    // split drops a directory entry's trailing slash; a leading one gives an empty first element.
    for (String element : relative.split("/")) {
      if (element.isEmpty() || element.equals(".") || element.equals("..")
          || element.length() >= 2 && element.charAt(1) == ':') {
        throw refused(name);
      }
    }
    Path path = target.resolve(relative).normalize();
    if (!path.startsWith(target) || path.equals(target)) {
      throw refused(name);
    }
    return path;
  }

  private static InstallFailure refused(String name) {
    return badZip(null, "the entry " + name + " does not belong in the renderer's folder");
  }

  private static InstallFailure badZip(Throwable cause, String reason) {
    return new InstallFailure(InstallFailure.Kind.BAD_ZIP, cause, reason);
  }

  private static void checkStop(BooleanSupplier stopped) throws InstallStopped {
    if (stopped.getAsBoolean()) {
      throw new InstallStopped();
    }
  }
}
