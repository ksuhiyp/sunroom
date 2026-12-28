// SPDX-License-Identifier: GPL-2.0-or-later
package sh3dgpu.install;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpHandler;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.net.URI;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.Random;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.function.BooleanSupplier;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.Timeout;
import org.junit.jupiter.api.io.TempDir;

@Timeout(30)
class DownloadTest {
  private static final int SIZE = 300_000;
  private static final byte[] BODY = body(SIZE);
  private static final String FILE = "renderer.zip";
  private static final BooleanSupplier NEVER = () -> false;

  @TempDir
  Path temp;

  private Path downloads;
  private Path part;
  private HttpServer server;
  private ExecutorService executor;
  private final CountDownLatch release = new CountDownLatch(1);
  /** One entry per request: its Range header, or "" without one. */
  private final List<String> ranges = Collections.synchronizedList(new ArrayList<String>());
  private final List<String> agents = Collections.synchronizedList(new ArrayList<String>());
  private final List<long[]> progress = new ArrayList<long[]>();

  @BeforeEach
  void startServer() throws IOException {
    downloads = temp.resolve("downloads");
    part = downloads.resolve(FILE + ".part");
    server = HttpServer.create(new InetSocketAddress(InetAddress.getByName("127.0.0.1"), 0), 0);
    executor = Executors.newCachedThreadPool();
    server.setExecutor(executor);
    server.start();
  }

  @AfterEach
  void stopServer() {
    release.countDown();
    server.stop(0);
    executor.shutdownNow();
  }

  @Test
  void a_whole_download_is_renamed_to_the_file() throws Exception {
    serve("/z", this::ranged);

    Path file = fetch(NEVER);

    assertEquals(downloads.resolve(FILE), file);
    assertArrayEquals(BODY, Files.readAllBytes(file));
    assertFalse(Files.exists(part));
    assertEquals(Arrays.asList(""), ranges);
    long[] last = progress.get(progress.size() - 1);
    assertEquals(SIZE, last[0]);
    assertEquals(SIZE, last[1]);
    assertEquals(Arrays.asList("Sunroom/0.8.0"), agents);
  }

  @Test
  void a_resume_sends_range_and_appends_a_206() throws Exception {
    writePart(Arrays.copyOf(BODY, 100_000));
    serve("/z", this::ranged);

    assertArrayEquals(BODY, Files.readAllBytes(fetch(NEVER)));
    assertEquals(Arrays.asList("bytes=100000-"), ranges);
  }

  @Test
  void a_server_that_ignores_range_starts_again_from_0() throws Exception {
    writePart(new byte[100_000]);
    serve("/z", x -> send(x, 200, BODY, SIZE));

    assertArrayEquals(BODY, Files.readAllBytes(fetch(NEVER)));
    assertEquals(Arrays.asList("bytes=100000-"), ranges);
  }

  @Test
  void a_206_from_the_wrong_offset_starts_again() throws Exception {
    writePart(Arrays.copyOf(BODY, 100_000));
    serve("/z", x -> {
      if (range(x) != null) {
        x.getResponseHeaders().set("Content-Range", "bytes 0-" + (SIZE - 1) + "/" + SIZE);
        send(x, 206, BODY, SIZE);
      } else {
        send(x, 200, BODY, SIZE);
      }
    });

    assertArrayEquals(BODY, Files.readAllBytes(fetch(NEVER)));
    assertEquals(Arrays.asList("bytes=100000-", ""), ranges);
  }

  @Test
  void a_cut_then_resume() throws Exception {
    boolean[] cut = {true};
    serve("/z", x -> {
      if (cut[0]) {
        cut[0] = false;
        send(x, 200, Arrays.copyOf(BODY, 150_000), SIZE);
      } else {
        ranged(x);
      }
    });

    InstallFailure failure = assertThrows(InstallFailure.class, () -> fetch(NEVER));
    assertEquals(InstallFailure.Kind.NETWORK, failure.kind());
    assertTrue(failure.manualRoute());
    assertArrayEquals(Arrays.copyOf(BODY, 150_000), Files.readAllBytes(part));

    assertArrayEquals(BODY, Files.readAllBytes(fetch(NEVER)));
    assertEquals(Arrays.asList("", "bytes=150000-"), ranges);
  }

  @Test
  void nothing_listening_is_a_network_failure() throws Exception {
    int port;
    try (ServerSocket socket = new ServerSocket(0)) {
      port = socket.getLocalPort();
    }
    URI uri = URI.create("http://127.0.0.1:" + port + "/z");
    writePart(Arrays.copyOf(BODY, 10));

    InstallFailure failure = assertThrows(InstallFailure.class,
        () -> new Download(uri, true, "Sunroom/0.8.0").fetch(downloads, zip(), this::record, NEVER));
    assertEquals(InstallFailure.Kind.NETWORK, failure.kind());
    assertEquals(10, Files.size(part));
  }

  @Test
  void a_body_longer_than_the_size_is_wrong_size_and_deletes_the_part() throws Exception {
    serve("/z", x -> send(x, 200, body(SIZE + 1000), SIZE + 1000));

    InstallFailure failure = assertThrows(InstallFailure.class, () -> fetch(NEVER));
    assertEquals(InstallFailure.Kind.WRONG_SIZE, failure.kind());
    assertEquals(Long.valueOf(SIZE), failure.arguments()[0]);
    assertTrue((Long) failure.arguments()[1] > SIZE);
    assertTrue(failure.manualRoute());
    assertFalse(Files.exists(part));
    assertFalse(Files.exists(downloads.resolve(FILE)));
  }

  @Test
  void a_wrong_hash_deletes_the_file() throws Exception {
    serve("/z", x -> send(x, 200, new byte[SIZE], SIZE));

    InstallFailure failure = assertThrows(InstallFailure.class, () -> fetch(NEVER));
    assertEquals(InstallFailure.Kind.WRONG_HASH, failure.kind());
    assertEquals(FILE, failure.arguments()[0]);
    assertTrue(failure.manualRoute());
    assertFalse(Files.exists(part));
    assertFalse(Files.exists(downloads.resolve(FILE)));
  }

  @Test
  void a_whole_part_is_verified_without_a_request() throws Exception {
    writePart(BODY);
    serve("/z", this::ranged);

    assertArrayEquals(BODY, Files.readAllBytes(fetch(NEVER)));
    assertFalse(Files.exists(part));
    assertTrue(ranges.isEmpty());
  }

  @Test
  void a_whole_part_with_a_wrong_hash_is_downloaded_again() throws Exception {
    writePart(new byte[SIZE]);
    serve("/z", this::ranged);

    assertArrayEquals(BODY, Files.readAllBytes(fetch(NEVER)));
    assertEquals(Arrays.asList(""), ranges);
  }

  @Test
  void a_part_longer_than_the_size_is_downloaded_again() throws Exception {
    writePart(new byte[SIZE + 1]);
    serve("/z", this::ranged);

    assertArrayEquals(BODY, Files.readAllBytes(fetch(NEVER)));
    assertEquals(Arrays.asList(""), ranges);
  }

  @Test
  void a_verified_file_already_there_is_used_without_a_request() throws Exception {
    Files.createDirectories(downloads);
    Files.write(downloads.resolve(FILE), BODY);
    serve("/z", this::ranged);

    assertArrayEquals(BODY, Files.readAllBytes(fetch(NEVER)));
    assertTrue(ranges.isEmpty());
  }

  @Test
  void a_416_deletes_the_part_and_starts_again_once() throws Exception {
    writePart(new byte[100_000]);
    serve("/z", x -> {
      if (range(x) != null) {
        send(x, 416, new byte[0], -1);
      } else {
        ranged(x);
      }
    });

    assertArrayEquals(BODY, Files.readAllBytes(fetch(NEVER)));
    assertEquals(Arrays.asList("bytes=100000-", ""), ranges);
  }

  @Test
  void a_416_again_is_an_http_status() throws Exception {
    writePart(new byte[100_000]);
    serve("/z", x -> send(x, 416, new byte[0], -1));

    InstallFailure failure = assertThrows(InstallFailure.class, () -> fetch(NEVER));
    assertEquals(InstallFailure.Kind.HTTP_STATUS, failure.kind());
    assertEquals(416, failure.arguments()[0]);
    assertEquals(2, ranges.size());
  }

  @Test
  void five_redirects_are_followed_with_the_range_on_every_hop() throws Exception {
    writePart(Arrays.copyOf(BODY, 100_000));
    redirects(5);

    assertArrayEquals(BODY, Files.readAllBytes(fetch(NEVER)));
    assertEquals(Collections.nCopies(6, "bytes=100000-"), ranges);
  }

  @Test
  void six_redirects_are_too_many() throws Exception {
    redirects(6);

    InstallFailure failure = assertThrows(InstallFailure.class, () -> fetch(NEVER));
    assertEquals(InstallFailure.Kind.TOO_MANY_REDIRECTS, failure.kind());
    assertEquals(Download.MAX_REDIRECTS, failure.arguments()[0]);
    assertTrue(failure.manualRoute());
  }

  // GitHub answers a release asset with a redirect to a signed address: its query must arrive as it was sent.
  @Test
  void aRedirectToASignedUrlWithEncodedCharactersIsFollowed() throws Exception {
    String query = "X-Amz-Signature=a%2Fb%3D&response-content-disposition=attachment%3B%20filename%3Dz.zip";
    String location = address("/file") + "?" + query;
    List<String> queries = Collections.synchronizedList(new ArrayList<String>());
    serve("/z", x -> redirect(x, location));
    serve("/file", x -> {
      queries.add(x.getRequestURI().getRawQuery());
      ranged(x);
    });

    assertArrayEquals(BODY, Files.readAllBytes(fetch(NEVER)));
    assertEquals(Arrays.asList(query), queries);
  }

  @Test
  void a_redirect_to_plain_http_is_refused_without_a_test_address() throws Exception {
    String target = address("/other").toString();
    serve("/z", x -> redirect(x, target));
    serve("/other", this::ranged);

    InstallFailure failure = assertThrows(InstallFailure.class,
        () -> new Download(address("/z"), false, "Sunroom/0.8.0").fetch(downloads, zip(), this::record, NEVER));
    assertEquals(InstallFailure.Kind.REDIRECT_REFUSED, failure.kind());
    assertEquals(target, failure.arguments()[0]);
    assertTrue(failure.manualRoute());
    assertEquals(1, ranges.size());
  }

  @Test
  void a_404_and_a_500_are_http_statuses() throws Exception {
    for (int status : new int[] {404, 500}) {
      writePart(Arrays.copyOf(BODY, 10));
      serve("/" + status, x -> send(x, status, new byte[0], -1));

      InstallFailure failure = assertThrows(InstallFailure.class,
          () -> new Download(address("/" + status), true, "Sunroom/0.8.0")
              .fetch(downloads, zip(), this::record, NEVER));
      assertEquals(InstallFailure.Kind.HTTP_STATUS, failure.kind());
      assertEquals(status, failure.arguments()[0]);
      assertTrue(failure.manualRoute());
      assertEquals(10, Files.size(part));
    }
  }

  @Test
  void stop_keeps_the_part() throws Exception {
    // The server sends 100 000 bytes and then nothing more, so Stop has to end a blocked read.
    serve("/z", x -> {
      x.sendResponseHeaders(200, SIZE);
      x.getResponseBody().write(BODY, 0, 100_000);
      x.getResponseBody().flush();
      await();
    });
    // Stop comes a while after the last byte, when the next read is already waiting.
    long[] arrived = {0};
    long start = System.nanoTime();

    assertThrows(InstallStopped.class, () -> fetch(() -> {
      synchronized (arrived) {
        if (arrived[0] == 0 && part.toFile().length() >= 100_000) {
          arrived[0] = System.nanoTime();
        }
        return arrived[0] != 0 && System.nanoTime() - arrived[0] > TimeUnit.MILLISECONDS.toNanos(400);
      }
    }));

    assertTrue(System.nanoTime() - start < TimeUnit.SECONDS.toNanos(5));
    assertArrayEquals(Arrays.copyOf(BODY, 100_000), Files.readAllBytes(part));
  }

  @Test
  void stop_ends_a_wait_for_the_answer() throws Exception {
    writePart(Arrays.copyOf(BODY, 10));
    serve("/z", x -> await());
    long start = System.nanoTime();

    assertThrows(InstallStopped.class,
        () -> fetch(() -> System.nanoTime() - start > TimeUnit.MILLISECONDS.toNanos(400)));

    assertTrue(System.nanoTime() - start < TimeUnit.SECONDS.toNanos(5));
    assertEquals(10, Files.size(part));
  }

  @Test
  void only_the_download_kinds_have_the_manual_route() {
    List<InstallFailure.Kind> manual = new ArrayList<InstallFailure.Kind>();
    for (InstallFailure.Kind kind : InstallFailure.Kind.values()) {
      if (new InstallFailure(kind, null).manualRoute()) {
        manual.add(kind);
      }
    }
    assertEquals(Arrays.asList(InstallFailure.Kind.NETWORK, InstallFailure.Kind.HTTP_STATUS,
        InstallFailure.Kind.REDIRECT_REFUSED, InstallFailure.Kind.TOO_MANY_REDIRECTS,
        InstallFailure.Kind.WRONG_SIZE, InstallFailure.Kind.WRONG_HASH), manual);
  }

  private Path fetch(BooleanSupplier stopped) throws InstallFailure, InstallStopped {
    return new Download(address("/z"), true, "Sunroom/0.8.0").fetch(downloads, zip(), this::record, stopped);
  }

  private void record(long have, long total) {
    progress.add(new long[] {have, total});
  }

  private URI address(String path) {
    return URI.create("http://127.0.0.1:" + server.getAddress().getPort() + path);
  }

  private void writePart(byte[] bytes) throws IOException {
    Files.createDirectories(downloads);
    Files.write(part, bytes);
  }

  private void serve(String path, HttpHandler handler) {
    server.createContext(path, x -> {
      String range = range(x);
      ranges.add(range == null ? "" : range);
      agents.add(x.getRequestHeaders().getFirst("User-Agent"));
      try {
        handler.handle(x);
      } finally {
        x.close();
      }
    });
  }

  /** {@code /z} redirects {@code count} times, by relative addresses, before the body. */
  private void redirects(int count) {
    serve("/z", x -> {
      String query = x.getRequestURI().getQuery();
      int hop = query == null ? 0 : Integer.parseInt(query);
      if (hop < count) {
        redirect(x, "z?" + (hop + 1));
      } else {
        ranged(x);
      }
    });
  }

  private void redirect(HttpExchange x, String location) throws IOException {
    x.getResponseHeaders().set("Location", location);
    send(x, 302, new byte[0], -1);
  }

  private void ranged(HttpExchange x) throws IOException {
    String range = range(x);
    if (range == null) {
      send(x, 200, BODY, SIZE);
      return;
    }
    int from = Integer.parseInt(range.substring("bytes=".length(), range.length() - 1));
    x.getResponseHeaders().set("Content-Range", "bytes " + from + "-" + (SIZE - 1) + "/" + SIZE);
    send(x, 206, Arrays.copyOfRange(BODY, from, SIZE), SIZE - from);
  }

  private static String range(HttpExchange x) {
    return x.getRequestHeaders().getFirst("Range");
  }

  /** Sends {@code bytes} under a declared length, which a cut connection leaves unfilled; -1 sends no body. */
  private static void send(HttpExchange x, int status, byte[] bytes, long declared) throws IOException {
    x.sendResponseHeaders(status, declared);
    if (declared != -1) {
      OutputStream out = x.getResponseBody();
      out.write(bytes);
      out.flush();
    }
  }

  private void await() {
    try {
      release.await(20, TimeUnit.SECONDS);
    } catch (InterruptedException e) {
      Thread.currentThread().interrupt();
    }
  }

  private static PinnedZip zip() {
    try {
      StringBuilder hex = new StringBuilder();
      for (byte b : MessageDigest.getInstance("SHA-256").digest(BODY)) {
        hex.append(String.format("%02x", b & 0xff));
      }
      return new PinnedZip(FILE, "https://example.invalid/" + FILE, SIZE, hex.toString(), SIZE, 1,
          Collections.<String>emptyList());
    } catch (NoSuchAlgorithmException e) {
      throw new AssertionError(e);
    }
  }

  private static byte[] body(int size) {
    byte[] bytes = new byte[size];
    new Random(9).nextBytes(bytes);
    return bytes;
  }
}
