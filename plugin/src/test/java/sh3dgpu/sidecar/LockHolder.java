// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.nio.channels.FileChannel;
import java.nio.channels.FileLock;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.StandardOpenOption;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;

/**
 * Another program holding a lock file exclusively, run as its own JVM:
 * {@code java -cp <test class path> sh3dgpu.sidecar.LockHolder <lockFile>}. It waits for the lock, prints
 * {@code locked} and holds it until its stdin closes. {@link #start} runs one for a test.
 */
public final class LockHolder implements AutoCloseable {
  private static final String LOCKED = "locked";
  private static final long WAIT_S = 20;

  private final Process process;
  private final CompletableFuture<String> firstLine = new CompletableFuture<String>();

  private LockHolder(Process process) {
    this.process = process;
    Thread reader = new Thread(() -> {
      try {
        BufferedReader out = new BufferedReader(new InputStreamReader(process.getInputStream(),
            StandardCharsets.UTF_8));
        firstLine.complete(out.readLine());
      } catch (IOException failure) {
        firstLine.completeExceptionally(failure);
      }
    }, "lock holder output");
    reader.setDaemon(true);
    reader.start();
  }

  public static void main(String[] args) throws IOException {
    try (FileChannel channel = FileChannel.open(Paths.get(args[0]), StandardOpenOption.READ,
            StandardOpenOption.WRITE, StandardOpenOption.CREATE);
        FileLock held = channel.lock(0, Long.MAX_VALUE, false)) {
      System.out.println(LOCKED);
      System.out.flush();
      while (System.in.read() >= 0) {
        // held until stdin closes
      }
    }
  }

  /** Starts a holder of {@code lockFile}; it may still be waiting for the lock. Close it in every case. */
  public static LockHolder start(Path lockFile) throws IOException {
    ProcessBuilder builder = new ProcessBuilder(
        Paths.get(System.getProperty("java.home"), "bin", "java").toString(), "-cp",
        System.getProperty("java.class.path"), LockHolder.class.getName(), lockFile.toString());
    builder.redirectError(ProcessBuilder.Redirect.INHERIT);
    return new LockHolder(builder.start());
  }

  /** Whether it took the lock within {@code millis}. */
  public boolean lockedWithin(long millis) throws InterruptedException, ExecutionException {
    try {
      return LOCKED.equals(firstLine.get(millis, TimeUnit.MILLISECONDS));
    } catch (TimeoutException notYet) {
      return false;
    }
  }

  /** Closes its stdin, so that it releases the lock, and waits for it to end (killed if it does not). */
  @Override
  public void close() throws IOException, InterruptedException {
    try {
      process.getOutputStream().close();
    } finally {
      if (!process.waitFor(WAIT_S, TimeUnit.SECONDS)) {
        process.destroyForcibly();
        process.waitFor(WAIT_S, TimeUnit.SECONDS);
      }
    }
  }
}
