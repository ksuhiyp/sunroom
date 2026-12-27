// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.install;

import java.io.IOException;
import java.nio.file.AtomicMoveNotSupportedException;
import java.nio.file.DirectoryIteratorException;
import java.nio.file.DirectoryStream;
import java.nio.file.FileAlreadyExistsException;
import java.nio.file.FileSystemException;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.NoSuchFileException;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.attribute.BasicFileAttributes;
import sh3dgpu.sidecar.PluginLog;

/**
 * Puts an unpacked {@code renderer.new} in the place of {@code renderer} (P3-5 design §5.4 step 5): {@code renderer}
 * to {@code renderer.old}, {@code renderer.new} to {@code renderer}; a failed second rename moves {@code renderer.old}
 * back. Deleting thousands of files is not part of the {@link #swap} itself: the caller deletes a leftover
 * {@code renderer.old} before it ({@link #clearOld}) and the replaced renderer after it ({@link #discard}), so that
 * neither happens while it holds {@code renderer.lock}. It holds {@code install.lock} across all three.
 *
 * <p>The rename is not what keeps a running renderer safe: Windows allows renaming its folder under a running
 * {@code python.exe} (ruling R45, {@code docs/decisions.md}), and so does Linux. The caller holds
 * {@code renderer.lock} around {@link #swap}. The retry is for antivirus scans and other passing refusals.
 */
public final class RendererSwap {
  /** Renames a folder, within one drive. */
  public interface Mover {
    void move(Path from, Path to) throws IOException;
  }

  /** Waits between two tries. */
  public interface Sleeper {
    void sleep(long ms) throws InterruptedException;
  }

  /** Deletes a folder with what is in it. */
  public interface Deleter {
    void delete(Path tree) throws IOException;
  }

  private static final long RETRY_STEP_MS = 250;
  private static final long RETRY_FOR_MS = 5_000;

  private final Mover mover;
  private final Sleeper sleeper;

  private final Deleter deleter;

  public RendererSwap(Mover mover, Sleeper sleeper) {
    this(mover, sleeper, RendererSwap::deleteTree);
  }

  public RendererSwap(Mover mover, Sleeper sleeper, Deleter deleter) {
    this.mover = mover;
    this.sleeper = sleeper;
    this.deleter = deleter;
  }

  /** With real renames, which are never a copy, and real waits. */
  public static RendererSwap system() {
    return new RendererSwap((from, to) -> Files.move(from, to, StandardCopyOption.ATOMIC_MOVE), Thread::sleep);
  }

  /**
   * Moves a {@code renderer.old} with no {@code renderer} back, which is what SH3D quitting in the middle of a swap
   * leaves. It never touches {@code renderer.new}. Call it only while holding {@code install.lock}: during a running
   * install's swap, in this JVM or another, the same two folders are there for a moment.
   *
   * @return whether it moved it back
   */
  public boolean restoreLoneOld(Path installRoot) throws IOException {
    Path renderer = installRoot.resolve("renderer");
    Path old = installRoot.resolve("renderer.old");
    if (exists(renderer) || !Files.isDirectory(old, LinkOption.NOFOLLOW_LINKS)) {
      return false;
    }
    mover.move(old, renderer);
    return true;
  }

  /**
   * Deletes a {@code renderer.old} left beside a {@code renderer}, which {@link #swap} needs out of its way. One with
   * no {@code renderer} is the only copy and stays.
   *
   * @throws InstallFailure {@code IN_USE_FOLDER} when it stayed refused for 5 s, else {@code SWAP_FAILED}
   */
  public void clearOld(Path installRoot) throws InstallFailure {
    Path old = installRoot.resolve("renderer.old");
    if (exists(installRoot.resolve("renderer")) && exists(old)) {
      retried(() -> deleter.delete(old), old);
    }
  }

  /**
   * Swaps {@code renderer.new} in; with no {@code renderer} yet, that is one rename. Call {@link #clearOld} first.
   *
   * @return the {@code renderer.old} now to {@link #discard}, or null when there is none
   * @throws InstallFailure {@code IN_USE_FOLDER} with the folder that stayed refused for 5 s, else
   *     {@code SWAP_FAILED}; {@code renderer} is then as it was, unless moving it back failed too, which the reason
   *     says and {@link #restoreLoneOld} repairs
   */
  public Path swap(Path installRoot) throws InstallFailure {
    Path renderer = installRoot.resolve("renderer");
    Path fresh = installRoot.resolve("renderer.new");
    Path old = installRoot.resolve("renderer.old");
    if (!Files.isDirectory(fresh, LinkOption.NOFOLLOW_LINKS)) {
      throw new InstallFailure(InstallFailure.Kind.SWAP_FAILED, null, "there is no " + fresh);
    }
    boolean replacing = exists(renderer);
    if (replacing) {
      retried(() -> mover.move(renderer, old), renderer);
    }
    try {
      retried(() -> mover.move(fresh, renderer), fresh);
    } catch (InstallFailure failure) {
      if (replacing) {
        rollBack(old, renderer, failure);
      }
      throw failure;
    }
    return exists(old) ? old : null;
  }

  /** Deletes what {@link #swap} returned. What cannot be deleted is logged and left for the next install. */
  public void discard(Path old) {
    try {
      deleter.delete(old);
    } catch (IOException | RuntimeException left) {
      PluginLog.session().failure("could not delete " + old + "; the next install deletes it", left);
    }
  }

  private void rollBack(Path old, Path renderer, InstallFailure cause) throws InstallFailure {
    try {
      retried(() -> mover.move(old, renderer), old);
    } catch (InstallFailure stuck) {
      InstallFailure failure = new InstallFailure(InstallFailure.Kind.SWAP_FAILED, cause,
          "the previous renderer is still in " + old);
      failure.addSuppressed(stuck);
      throw failure;
    }
  }

  private interface FileStep {
    void run() throws IOException;
  }

  /** Runs {@code step}, again every 250 ms for up to 5 s while the file system refuses it. */
  private void retried(FileStep step, Path folder) throws InstallFailure {
    for (long waited = 0;; waited += RETRY_STEP_MS) {
      try {
        step.run();
        return;
      } catch (NoSuchFileException | FileAlreadyExistsException | AtomicMoveNotSupportedException ex) {
        throw new InstallFailure(InstallFailure.Kind.SWAP_FAILED, ex, ex.toString());
      } catch (FileSystemException ex) {
        if (waited >= RETRY_FOR_MS) {
          throw new InstallFailure(InstallFailure.Kind.IN_USE_FOLDER, ex, folder.toString());
        }
      } catch (IOException ex) {
        throw new InstallFailure(InstallFailure.Kind.SWAP_FAILED, ex, ex.toString());
      }
      try {
        sleeper.sleep(RETRY_STEP_MS);
      } catch (InterruptedException ex) {
        Thread.currentThread().interrupt();
        throw new InstallFailure(InstallFailure.Kind.SWAP_FAILED, ex, "interrupted");
      }
    }
  }

  private static boolean exists(Path path) {
    return Files.exists(path, LinkOption.NOFOLLOW_LINKS);
  }

  /**
   * Deletes {@code root} and what is in it; nothing there is fine. A symbolic link and a Windows junction, the root
   * included, are deleted as themselves and never what they name. Java reports a junction as a directory that is not
   * a symbolic link, only as {@link BasicFileAttributes#isOther() other}, and {@code Files.walkFileTree} goes through
   * it, so the tree is walked here. Any other reparse point reads the same way: a directory of that kind that holds
   * something is refused as not empty.
   */
  static void deleteTree(Path root) throws IOException {
    if (!exists(root)) {
      return;
    }
    BasicFileAttributes attributes = Files.readAttributes(root, BasicFileAttributes.class, LinkOption.NOFOLLOW_LINKS);
    if (attributes.isDirectory() && !attributes.isOther()) {
      try (DirectoryStream<Path> inside = Files.newDirectoryStream(root)) {
        for (Path path : inside) {
          deleteTree(path);
        }
      } catch (DirectoryIteratorException ex) {
        throw ex.getCause();
      }
    }
    Files.delete(root);
  }
}
