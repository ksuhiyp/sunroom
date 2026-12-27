// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import java.io.IOException;
import java.io.InterruptedIOException;
import java.nio.channels.FileChannel;
import java.nio.channels.FileLock;
import java.nio.channels.OverlappingFileLockException;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.HashMap;
import java.util.Map;

/**
 * The guard of the renderer folder's swap (P3-5 design section 5.4), a lock on the file {@value #FILE_NAME} beside
 * the folder: every renderer process started from the install folder holds it {@link #shared} while it runs, and the
 * installer takes it {@link #tryExclusive exclusively} to replace the folder, so it knows that no SH3D anywhere runs
 * that renderer. Windows lets the folder be renamed while its python runs, so this lock, not the system, is what
 * protects it.
 *
 * <p>The system's file locks are per process, so this JVM's holds are counted per lock file here: its renderer
 * clients share one lock on the file, and an exclusive hold of this JVM excludes its own shared ones.
 */
public final class RendererLock {
  /** The lock file's name, in the renderer folder's parent. */
  public static final String FILE_NAME = "renderer.lock";

  /** A hold of the lock; {@link #close()} releases it, a second call does nothing. */
  public interface Held extends AutoCloseable {
    @Override
    void close();
  }

  private static final Object GUARD = new Object();
  /** Guarded by {@link #GUARD}: the lock files this JVM holds or is taking. */
  private static final Map<Path, Entry> ENTRIES = new HashMap<Path, Entry>();

  /** This JVM's state of one lock file; guarded by {@link #GUARD}. */
  private static final class Entry {
    int shared;
    /** A thread of this JVM waits for the shared lock. */
    boolean taking;
    boolean exclusive;
    /** The channel holding the lock: one at most per file, as closing any channel may drop the process's locks. */
    FileChannel channel;
  }

  private RendererLock() {
  }

  /** The lock file of the renderer in {@code rendererFolder}: its parent's {@value #FILE_NAME}. */
  public static Path of(Path rendererFolder) {
    return rendererFolder.resolveSibling(FILE_NAME);
  }

  /**
   * A shared hold of {@code lockFile}, created when it is not there (its folder must be). Blocks while another
   * process, or {@link #tryExclusive} in this one, holds it exclusively.
   */
  public static Held shared(Path lockFile) throws IOException {
    Path key = key(lockFile);
    Entry entry;
    synchronized (GUARD) {
      for (;;) {
        entry = ENTRIES.get(key);
        if (entry == null) {
          entry = new Entry();
          ENTRIES.put(key, entry);
          break;
        }
        if (entry.shared > 0 && !entry.exclusive) {
          entry.shared++;
          return held(key, entry, false);
        }
        try {
          GUARD.wait();
        } catch (InterruptedException interrupted) {
          Thread.currentThread().interrupt();
          throw new InterruptedIOException("Interrupted while waiting for " + key);
        }
      }
      entry.taking = true;
    }
    // Outside GUARD: this can wait for another process, and tryExclusive must not wait with it.
    FileChannel channel = null;
    boolean taken = false;
    try {
      channel = open(key);
      channel.lock(0, Long.MAX_VALUE, true);
      taken = true;
    } finally {
      synchronized (GUARD) {
        entry.taking = false;
        if (taken) {
          entry.channel = channel;
          entry.shared = 1;
        } else {
          ENTRIES.remove(key);
        }
        GUARD.notifyAll();
      }
      if (!taken && channel != null) {
        channel.close();
      }
    }
    return held(key, entry, false);
  }

  /** The exclusive hold of {@code lockFile}, or null when this JVM or another process holds it. Never blocks. */
  public static Held tryExclusive(Path lockFile) throws IOException {
    Path key = key(lockFile);
    synchronized (GUARD) {
      if (ENTRIES.containsKey(key)) {
        return null;
      }
      FileChannel channel = open(key);
      FileLock lock = null;
      try {
        lock = channel.tryLock(0, Long.MAX_VALUE, false);
      } catch (OverlappingFileLockException elsewhereInThisJvm) {
        // held by this JVM outside this class (a second copy of the plugin's classes): held all the same
      } finally {
        if (lock == null) {
          channel.close();
        }
      }
      if (lock == null) {
        return null;
      }
      Entry entry = new Entry();
      entry.exclusive = true;
      entry.channel = channel;
      ENTRIES.put(key, entry);
      return held(key, entry, true);
    }
  }

  private static Path key(Path lockFile) {
    return lockFile.toAbsolutePath().normalize();
  }

  /** Read as well as write: Windows needs read access for a shared lock. */
  private static FileChannel open(Path file) throws IOException {
    return FileChannel.open(file, StandardOpenOption.READ, StandardOpenOption.WRITE, StandardOpenOption.CREATE);
  }

  private static Held held(Path key, Entry entry, boolean exclusive) {
    return new Held() {
      /** Guarded by {@link #GUARD}. */
      private boolean closed;

      @Override
      public void close() {
        synchronized (GUARD) {
          if (closed) {
            return;
          }
          closed = true;
          if (!exclusive && --entry.shared > 0) {
            return;
          }
          ENTRIES.remove(key);
          try {
            entry.channel.close();   // releases the lock
          } catch (IOException alreadyClosed) {
            // the channel is closed either way, and the lock with it
          }
          GUARD.notifyAll();
        }
      }
    };
  }
}
