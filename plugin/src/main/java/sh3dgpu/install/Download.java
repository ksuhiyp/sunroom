// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.install;

import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.MalformedURLException;
import java.net.URI;
import java.net.URISyntaxException;
import java.net.URL;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.concurrent.Callable;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import java.util.function.BooleanSupplier;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Downloads a pinned renderer zip (P3-5 design §5.4 step 2): into {@code <file>.part}, resumed with
 * {@code Range} when a part is there, and renamed to {@code <file>} once it has the pinned size and SHA-256.
 *
 * <p>Redirects are followed here, at most {@value #MAX_REDIRECTS}, and each hop must pass
 * {@link DownloadAddress#allowed}. The starting address is the caller's, already checked by
 * {@link DownloadAddress#of}.
 *
 * <p>The calls that can block on the network run on a daemon thread, and {@link #fetch} asks Stop while it waits for
 * them. {@code disconnect()} cannot end a read of a server that has gone silent: the JDK's close waits for that very
 * read. So Stop leaves the read behind, which ends with its next byte or after {@value #READ_TIMEOUT_MS} ms.
 */
public final class Download {
  public static final int MAX_REDIRECTS = 5;
  public static final int CONNECT_TIMEOUT_MS = 30_000;
  public static final int READ_TIMEOUT_MS = 60_000;

  private static final int PROGRESS_STEP = 64 * 1024;
  private static final int STOP_POLL_MS = 200;
  private static final Pattern CONTENT_RANGE = Pattern.compile("\\s*bytes\\s+(\\d{1,18})-.*");

  private final URI uri;
  private final boolean testAddress;
  private final String userAgent;

  public Download(URI uri, boolean testAddress, String userAgent) {
    this.uri = uri;
    this.testAddress = testAddress;
    this.userAgent = userAgent;
  }

  /**
   * The verified zip, {@code downloads/<file>}; one already there is used as it is, without a request.
   *
   * @param stopped the user's Stop
   * @throws InstallStopped on Stop; the part is kept
   * @throws InstallFailure a download kind, or {@code IO}. {@code NETWORK} and {@code HTTP_STATUS} keep the part,
   *         {@code WRONG_SIZE} and {@code WRONG_HASH} delete it
   */
  public Path fetch(Path downloads, PinnedZip zip, Progress progress, BooleanSupplier stopped)
      throws InstallFailure, InstallStopped {
    Path file = downloads.resolve(zip.file());
    Path part = downloads.resolve(zip.file() + ".part");
    try {
      Files.createDirectories(downloads);
      // A verified zip is kept for another try when the swap after it fails (§5.4 step 5).
      if (Files.exists(file)) {
        if (Files.size(file) == zip.size() && zip.sha256().equals(sha256(file, stopped))) {
          progress.bytes(zip.size(), zip.size());
          return file;
        }
        Files.delete(file);
      }
      // A run that ended between the last byte and the rename leaves a whole part.
      if (Files.exists(part)) {
        long have = Files.size(part);
        if (have == zip.size() && zip.sha256().equals(sha256(part, stopped))) {
          Files.move(part, file, StandardCopyOption.REPLACE_EXISTING);
          progress.bytes(zip.size(), zip.size());
          return file;
        }
        if (have >= zip.size()) {
          Files.delete(part);
        }
      }
      transfer(part, zip.size(), progress, stopped);
      if (!zip.sha256().equals(sha256(part, stopped))) {
        Files.delete(part);
        throw new InstallFailure(InstallFailure.Kind.WRONG_HASH, null, zip.file());
      }
      Files.move(part, file, StandardCopyOption.REPLACE_EXISTING);
      return file;
    } catch (IOException e) {
      // The network's own failures are NETWORK already: this is the disk's.
      throw new InstallFailure(InstallFailure.Kind.IO, e, e.toString());
    }
  }

  /** Fills {@code part} up to {@code size} bytes. */
  private void transfer(Path part, long size, Progress progress, BooleanSupplier stopped)
      throws IOException, InstallFailure, InstallStopped {
    ExecutorService network = Executors.newSingleThreadExecutor(task -> daemon(task));
    try {
      boolean startedAgain = false;
      while (true) {
        long have = Files.exists(part) ? Files.size(part) : 0;
        HttpURLConnection connection = answer(have, network, stopped);
        boolean abandoned = false;
        try {
          int status = status(connection, network, stopped);
          boolean wrongOffset = status == HttpURLConnection.HTTP_PARTIAL && rangeStart(connection) != have;
          // A part the server will not continue is given up, once.
          if (have > 0 && !startedAgain && (wrongOffset || status == 416)) {
            Files.delete(part);
            startedAgain = true;
            continue;
          }
          if (status == HttpURLConnection.HTTP_OK) {
            read(connection, part, false, size, progress, network, stopped);
          } else if (status == HttpURLConnection.HTTP_PARTIAL && !wrongOffset) {
            read(connection, part, true, size, progress, network, stopped);
          } else {
            throw new InstallFailure(InstallFailure.Kind.HTTP_STATUS, null, status);
          }
          return;
        } catch (InstallStopped e) {
          abandoned = true;
          throw e;
        } finally {
          close(connection, abandoned);
        }
      }
    } finally {
      network.shutdown();
    }
  }

  /** The connection that answers with something else than a redirect. */
  private HttpURLConnection answer(long have, ExecutorService network, BooleanSupplier stopped)
      throws InstallFailure, InstallStopped {
    URI address = uri;
    for (int redirects = 0; ; redirects++) {
      check(stopped);
      HttpURLConnection connection;
      try {
        connection = (HttpURLConnection) address.toURL().openConnection();
      } catch (IOException e) {
        throw network(e, stopped);
      }
      connection.setInstanceFollowRedirects(false);
      connection.setConnectTimeout(CONNECT_TIMEOUT_MS);
      connection.setReadTimeout(READ_TIMEOUT_MS);
      connection.setUseCaches(false);
      connection.setRequestProperty("User-Agent", userAgent);
      if (have > 0) {
        connection.setRequestProperty("Range", "bytes=" + have + "-");
      }
      int status = status(connection, network, stopped);
      if (status != 301 && status != 302 && status != 303 && status != 307 && status != 308) {
        return connection;
      }
      String location = connection.getHeaderField("Location");
      connection.disconnect();
      if (location == null) {
        throw new InstallFailure(InstallFailure.Kind.HTTP_STATUS, null, status);
      }
      if (redirects == MAX_REDIRECTS) {
        throw new InstallFailure(InstallFailure.Kind.TOO_MANY_REDIRECTS, null, MAX_REDIRECTS);
      }
      address = redirected(address, location);
    }
  }

  private URI redirected(URI from, String location) throws InstallFailure {
    URI to;
    try {
      to = new URL(from.toURL(), location).toURI();
    } catch (MalformedURLException | URISyntaxException e) {
      throw new InstallFailure(InstallFailure.Kind.REDIRECT_REFUSED, e, location);
    }
    if (!DownloadAddress.allowed(to, testAddress)) {
      throw new InstallFailure(InstallFailure.Kind.REDIRECT_REFUSED, null, to.toString());
    }
    return to;
  }

  /** The answer's status code; a connection that fails or is stopped here is closed. */
  private static int status(HttpURLConnection connection, ExecutorService network, BooleanSupplier stopped)
      throws InstallFailure, InstallStopped {
    try {
      return await(network, connection::getResponseCode, stopped);
    } catch (IOException | RuntimeException e) {
      connection.disconnect();
      throw network(e, stopped);
    } catch (InstallStopped e) {
      close(connection, true);
      throw e;
    }
  }

  /** {@code call}'s result, asking Stop while it blocks. */
  private static <T> T await(ExecutorService network, Callable<T> call, BooleanSupplier stopped)
      throws IOException, InstallStopped {
    Future<T> future = network.submit(call);
    try {
      while (true) {
        try {
          return future.get(STOP_POLL_MS, TimeUnit.MILLISECONDS);
        } catch (TimeoutException e) {
          check(stopped);
        }
      }
    } catch (InterruptedException e) {
      Thread.currentThread().interrupt();
      throw new InstallStopped();
    } catch (ExecutionException e) {
      if (e.getCause() instanceof IOException) {
        throw (IOException) e.getCause();
      }
      throw new IllegalStateException(e.getCause());
    }
  }

  /** Disconnects; an {@code abandoned} connection on a thread of its own, since that can wait for its read. */
  private static void close(HttpURLConnection connection, boolean abandoned) {
    if (abandoned) {
      daemon(connection::disconnect).start();
    } else {
      connection.disconnect();
    }
  }

  private static Thread daemon(Runnable task) {
    Thread thread = new Thread(task, "sunroom-download");
    thread.setDaemon(true);
    return thread;
  }

  private static long rangeStart(HttpURLConnection connection) {
    String range = connection.getHeaderField("Content-Range");
    Matcher matcher = range == null ? null : CONTENT_RANGE.matcher(range);
    return matcher != null && matcher.matches() ? Long.parseLong(matcher.group(1)) : -1;
  }

  /** Writes the body to {@code part}, which then holds {@code size} bytes. */
  private static void read(HttpURLConnection connection, Path part, boolean append, long size, Progress progress,
      ExecutorService network, BooleanSupplier stopped) throws IOException, InstallFailure, InstallStopped {
    long have = append && Files.exists(part) ? Files.size(part) : 0;
    long reported = have;
    boolean tooLong = false;
    try (OutputStream out = new FileOutputStream(part.toFile(), append)) {
      InputStream in;
      try {
        in = await(network, connection::getInputStream, stopped);
      } catch (IOException | RuntimeException e) {
        throw network(e, stopped);
      }
      byte[] buffer = new byte[16 * 1024];
      while (!tooLong) {
        check(stopped);
        int count;
        try {
          count = await(network, () -> in.read(buffer), stopped);
        } catch (IOException | RuntimeException e) {
          throw network(e, stopped);
        }
        if (count == -1) {
          break;
        }
        if (have + count > size) {
          tooLong = true;
        } else {
          out.write(buffer, 0, count);
        }
        have += count;
        if (!tooLong && have - reported >= PROGRESS_STEP) {
          reported = have;
          progress.bytes(have, size);
        }
      }
    }
    if (tooLong) {
      Files.delete(part);
      throw new InstallFailure(InstallFailure.Kind.WRONG_SIZE, null, size, have);
    }
    progress.bytes(have, size);
    check(stopped);
    if (have < size) {
      throw new InstallFailure(InstallFailure.Kind.NETWORK, null,
          "The connection ended after " + have + " of " + size + " bytes");
    }
  }

  private static void check(BooleanSupplier stopped) throws InstallStopped {
    if (stopped.getAsBoolean()) {
      throw new InstallStopped();
    }
  }

  /** {@code NETWORK}, unless it was Stop that broke the connection. */
  private static InstallFailure network(Exception e, BooleanSupplier stopped) throws InstallStopped {
    check(stopped);
    return new InstallFailure(InstallFailure.Kind.NETWORK, e, e.getMessage());
  }

  /** The file's SHA-256 in lower-case hex. */
  static String sha256(Path file, BooleanSupplier stopped) throws IOException, InstallStopped {
    MessageDigest digest;
    try {
      digest = MessageDigest.getInstance("SHA-256");
    } catch (NoSuchAlgorithmException e) {
      throw new IllegalStateException(e);
    }
    try (InputStream in = Files.newInputStream(file)) {
      byte[] buffer = new byte[64 * 1024];
      for (int count; (count = in.read(buffer)) != -1; ) {
        check(stopped);
        digest.update(buffer, 0, count);
      }
    }
    StringBuilder hex = new StringBuilder();
    for (byte b : digest.digest()) {
      hex.append(String.format("%02x", b & 0xff));
    }
    return hex.toString();
  }
}
