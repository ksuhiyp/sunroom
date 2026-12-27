// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.nio.file.Path;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

/** The renderer's swap lock: shared holds counted in this JVM, the exclusive one against other processes too. */
class RendererLockTest {
  private static final long WAIT_MS = 20_000;

  @TempDir
  Path temp;

  private Path lockFile() {
    return temp.resolve(RendererLock.FILE_NAME);
  }

  @Test
  void theLockFileIsBesideTheRendererFolder() {
    assertEquals(temp.resolve("renderer.lock"), RendererLock.of(temp.resolve("renderer")));
  }

  @Test
  void theSwapLockIsRefusedUntilEverySharedHoldIsClosed() throws Exception {
    RendererLock.Held first = RendererLock.shared(lockFile());
    RendererLock.Held second = RendererLock.shared(temp.resolve(".").resolve(RendererLock.FILE_NAME));
    assertNull(RendererLock.tryExclusive(lockFile()));
    first.close();
    first.close();   // a second close does not release the other hold
    assertNull(RendererLock.tryExclusive(lockFile()));
    second.close();
    try (RendererLock.Held exclusive = RendererLock.tryExclusive(lockFile())) {
      assertNotNull(exclusive);
      assertNull(RendererLock.tryExclusive(lockFile()), "held already");
    }
    try (RendererLock.Held again = RendererLock.tryExclusive(lockFile())) {
      assertNotNull(again);
    }
  }

  @Test
  void aSharedHoldKeepsOtherProcessesOutUntilItIsClosed() throws Exception {
    RendererLock.Held first = RendererLock.shared(lockFile());
    RendererLock.Held second = RendererLock.shared(lockFile());
    try (LockHolder holder = LockHolder.start(lockFile())) {
      first.close();
      assertFalse(holder.lockedWithin(1500), "one hold is left: the other program waits");
      second.close();
      assertTrue(holder.lockedWithin(WAIT_MS), "released: the other program has it");
    } finally {
      first.close();
      second.close();
    }
  }

  @Test
  void the_swap_lock_is_refused_while_a_child_jvm_holds_it() throws Exception {
    try (LockHolder holder = LockHolder.start(lockFile())) {
      assertTrue(holder.lockedWithin(WAIT_MS));
      assertNull(RendererLock.tryExclusive(lockFile()));
    }
    try (RendererLock.Held exclusive = RendererLock.tryExclusive(lockFile())) {
      assertNotNull(exclusive);
    }
  }

  @Test
  void aSharedHoldWaitsForAnExclusiveOneOfThisJvm() throws Exception {
    CompletableFuture<RendererLock.Held> shared = new CompletableFuture<RendererLock.Held>();
    Thread taker = new Thread(() -> {
      try {
        shared.complete(RendererLock.shared(lockFile()));
      } catch (Throwable failure) {
        shared.completeExceptionally(failure);
      }
    });
    taker.setDaemon(true);
    try (RendererLock.Held exclusive = RendererLock.tryExclusive(lockFile())) {
      assertNotNull(exclusive);
      taker.start();
      assertThrows(TimeoutException.class, () -> shared.get(300, TimeUnit.MILLISECONDS));
    }
    shared.get(WAIT_MS, TimeUnit.MILLISECONDS).close();
  }
}
