// SPDX-License-Identifier: GPL-2.0-or-later
package sh3dgpu.install;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assumptions.assumeTrue;

import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.Properties;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.ToLongFunction;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.Timeout;
import org.junit.jupiter.api.io.TempDir;
import sh3dgpu.sidecar.Platform;
import sh3dgpu.sidecar.RendererClient;

/** The real steps end to end: a local server, a tiny renderer zip whose renderer is a shell script. */
@Timeout(60)
class RealInstallStepsTest {
  private static final String V = InstallFixture.VERSION;

  @TempDir
  Path temp;

  private Path root;
  private Path zip;
  private byte[] served;
  private HttpServer server;
  private final AtomicInteger requests = new AtomicInteger();
  private RendererClient client;
  private RendererInstaller installer;
  private final InstallFixture.Events events = new InstallFixture.Events();

  @BeforeEach
  void serve() throws IOException {
    assumeTrue(Platform.current() == Platform.LINUX_X86_64);
    root = InstallFixture.root(temp);
    zip = temp.resolve("made.zip");
    TinyRendererZip.write(zip, V);
    served = Files.readAllBytes(zip);
    server = HttpServer.create(new InetSocketAddress(InetAddress.getByName("127.0.0.1"), 0), 0);
    server.createContext("/", exchange -> {
      requests.incrementAndGet();
      exchange.sendResponseHeaders(200, served.length);
      try (OutputStream body = exchange.getResponseBody()) {
        body.write(served);
      }
    });
    server.start();
    client = InstallFixture.client(root);
  }

  @AfterEach
  void stop() {
    if (client != null) {
      client.close();
    }
    if (server != null) {
      server.stop(0);
    }
  }

  private Properties properties() {
    Properties properties = InstallFixture.properties(root);
    properties.setProperty(DownloadAddress.PROPERTY, "http://127.0.0.1:" + server.getAddress().getPort() + "/");
    return properties;
  }

  private RealInstallSteps steps(ToLongFunction<Path> usableSpace, long helloTimeoutMs) throws IOException {
    return new RealInstallSteps(root, TinyRendererZip.pin(zip, V), Platform.current(), client, InstallFixture.PLUGIN,
        Collections.<String, String>emptyMap(), properties(), Collections.singletonMap("TINY_EXTRA", "given"),
        usableSpace, helloTimeoutMs);
  }

  private RendererInstaller installer() throws IOException {
    installer = new RendererInstaller(steps(folder -> Long.MAX_VALUE, RealInstallSteps.SMOKE_HELLO_TIMEOUT_MS),
        Runnable::run);
    return installer;
  }

  private void script(String serve, String prewarm) throws IOException {
    TinyRendererZip.writeScript(zip, TinyRendererZip.script(serve, prewarm));
    served = Files.readAllBytes(zip);
  }

  private Path download() {
    return root.resolve("downloads").resolve(TinyRendererZip.FILE);
  }

  private static List<String> steps(RendererInstaller.Step... steps) {
    return Arrays.stream(steps).map(s -> "step " + s).collect(java.util.stream.Collectors.toList());
  }

  @Test
  void the_whole_flow_installs_and_a_second_client_finds_it() throws Exception {
    installer().install(events);
    assertEquals("finished INSTALLED", events.last(), events.lines.toString());
    List<String> expected = new java.util.ArrayList<String>(steps(RendererInstaller.Step.SPACE,
        RendererInstaller.Step.DOWNLOAD, RendererInstaller.Step.CHECK, RendererInstaller.Step.UNPACK,
        RendererInstaller.Step.TEST, RendererInstaller.Step.SWAP, RendererInstaller.Step.PREWARM));
    expected.add("prewarm checking null null");
    expected.add("step DONE");
    expected.add("finished INSTALLED");
    assertEquals(expected, events.lines);
    assertEquals(1, requests.get());
    assertFalse(Files.exists(download()));
    assertFalse(Files.exists(root.resolve("renderer.new")));
    RendererClient second = InstallFixture.client(root);
    try {
      assertEquals(V, second.hello().get(30, TimeUnit.SECONDS).renderer());
    } finally {
      second.close();
    }
  }

  @Test
  void a_kept_verified_zip_is_used_without_downloading() throws IOException {
    Files.createDirectories(download().getParent());
    Files.copy(zip, download());
    installer().install(events);
    assertEquals("finished INSTALLED", events.last(), events.lines.toString());
    assertEquals(0, requests.get());
  }

  @Test
  void a_kept_zip_with_a_wrong_hash_is_fetched_again() throws IOException {
    byte[] wrong = served.clone();
    wrong[wrong.length / 2] ^= 1;
    Files.createDirectories(download().getParent());
    Files.write(download(), wrong);
    installer().install(events);
    assertEquals("finished INSTALLED", events.last(), events.lines.toString());
    assertEquals(1, requests.get());
  }

  @Test
  void install_from_a_file_takes_the_pinned_zip_and_keeps_it() throws IOException {
    installer().installFromFile(zip, events);
    assertEquals("finished INSTALLED", events.last(), events.lines.toString());
    assertFalse(events.lines.contains("step DOWNLOAD"));
    assertEquals(0, requests.get());
    assertArrayEquals(served, Files.readAllBytes(zip), "a file the user picked is left");
  }

  @Test
  void install_from_a_file_refuses_a_changed_byte_and_a_wrong_size() throws IOException {
    RendererInstaller installer = installer();
    byte[] changed = served.clone();
    changed[changed.length / 2] ^= 1;
    Path picked = temp.resolve("picked.zip");
    for (byte[] bytes : Arrays.asList(changed, Arrays.copyOf(served, served.length + 1))) {
      Files.write(picked, bytes);
      events.lines.clear();
      installer.installFromFile(picked, events);
      assertEquals("failed CHECK NOT_PINNED", events.last());
      assertArrayEquals(new Object[] {InstallFixture.PLUGIN, TinyRendererZip.FILE}, events.failure.arguments());
      assertFalse(Files.exists(root.resolve("renderer")));
    }
  }

  private void assertSmokeFailed(String reason) {
    assertEquals("failed TEST SMOKE_FAILED", events.last(), events.lines.toString());
    String said = (String) events.failure.arguments()[0];
    assertTrue(said.contains(reason), said);
    assertFalse(Files.exists(root.resolve("renderer")));
    assertFalse(Files.exists(root.resolve("renderer.new")));
  }

  @Test
  void a_hello_of_another_version_fails_the_smoke_test() throws IOException {
    script(TinyRendererZip.serve("0.14.0"), TinyRendererZip.PREWARMED);
    installer().install(events);
    assertSmokeFailed("0.14.0");
  }

  @Test
  void an_early_exit_fails_the_smoke_test_with_its_stderr() throws IOException {
    script("echo 'no such module' >&2\nexit 3", TinyRendererZip.PREWARMED);
    installer().install(events);
    assertSmokeFailed("no such module");
    assertTrue(((String) events.failure.arguments()[0]).contains("3"));
  }

  @Test
  void no_hello_in_time_fails_the_smoke_test_and_ends_the_process() throws IOException {
    script("exec sleep 50", TinyRendererZip.PREWARMED);
    new RendererInstaller(steps(folder -> Long.MAX_VALUE, 500), Runnable::run).install(events);
    assertSmokeFailed("no hello");
  }

  @Test
  void a_line_that_is_not_the_protocol_fails_the_smoke_test() throws IOException {
    script("echo 'Traceback'\nexec sleep 50", TinyRendererZip.PREWARMED);
    installer().install(events);
    assertSmokeFailed("Traceback");
  }

  /** Stops a little after the event {@code line}, while the step's process runs. */
  private void stopSoonAfter(String line) {
    events.then = said -> {
      if (said.equals(line)) {
        stopSoon();
      }
    };
  }

  private void stopSoon() {
    Thread stopper = new Thread(() -> {
      try {
        Thread.sleep(400);
      } catch (InterruptedException e) {
        return;
      }
      installer.stop();
    });
    stopper.setDaemon(true);
    stopper.start();
  }

  @Test
  void a_stop_during_the_smoke_test_ends_the_process() throws IOException {
    script("exec sleep 50", TinyRendererZip.PREWARMED);
    installer();
    stopSoonAfter("step TEST");
    installer.install(events);
    assertEquals("stopped TEST", events.last(), events.lines.toString());
    assertFalse(Files.exists(root.resolve("renderer.new")));
  }

  @Test
  void the_space_needed_is_the_download_the_unpacked_size_and_a_margin() throws IOException {
    RendererPin pin = TinyRendererZip.pin(zip, V);
    long all = served.length + pin.zip(Platform.current()).unpackedSize() + RealInstallSteps.SPACE_MARGIN_BYTES;
    new RendererInstaller(steps(folder -> 5L, 500), Runnable::run).install(events);
    assertEquals("failed SPACE NO_SPACE", events.last());
    assertArrayEquals(new Object[] {all, root.toString()}, events.failure.arguments());
    assertEquals(0, requests.get());

    Files.createDirectories(download().getParent());
    Files.write(download().resolveSibling(TinyRendererZip.FILE + ".part"), Arrays.copyOf(served, 100));
    new RendererInstaller(steps(folder -> 5L, 500), Runnable::run).install(events);
    assertArrayEquals(new Object[] {all - 100, root.toString()}, events.failure.arguments());

    new RendererInstaller(steps(folder -> 5L, 500), Runnable::run).installFromFile(zip, events);
    assertArrayEquals(new Object[] {all - served.length, root.toString()}, events.failure.arguments());

    Files.write(download(), served, StandardOpenOption.CREATE);
    new RendererInstaller(steps(folder -> 5L, 500), Runnable::run).install(events);
    assertArrayEquals(new Object[] {all - served.length, root.toString()}, events.failure.arguments());
  }

  private void assertInstalled(String outcome) {
    assertEquals("finished " + outcome, events.last(), events.lines.toString());
    assertTrue(Files.isRegularFile(root.resolve("renderer").resolve("python/bin/python3")));
  }

  @Test
  void prewarm_lines_reach_the_listener_and_the_environment_reaches_the_renderer() throws IOException {
    script(TinyRendererZip.serve(V), "echo '{\"type\":\"prewarm\",\"phase\":\"compiling\",\"step\":1,\"count\":8}'\n"
        + "echo \"{\\\"type\\\":\\\"prewarm\\\",\\\"phase\\\":\\\"$TINY_EXTRA\\\"}\"\n" + TinyRendererZip.PREWARMED);
    installer().install(events);
    assertInstalled("INSTALLED");
    assertTrue(events.lines.contains("prewarm compiling 1 8"), events.lines.toString());
    assertTrue(events.lines.contains("prewarm given null null"), events.lines.toString());
  }

  @Test
  void prewarmed_without_a_gpu_or_a_driver_too_old_is_no_usable_gpu() throws IOException {
    for (String line : Arrays.asList("{\"type\":\"prewarmed\",\"gpu\":false,\"notes\":[]}",
        "{\"type\":\"error\",\"code\":\"driver-too-old\",\"message\":\"old\"}")) {
      script(TinyRendererZip.serve(V), "echo '" + line + "'");
      events.lines.clear();
      installer().install(events);
      assertInstalled("INSTALLED_NO_USABLE_GPU");
    }
  }

  @Test
  void a_failed_prewarm_keeps_the_renderer_and_says_why() throws IOException {
    script(TinyRendererZip.serve(V),
        "echo '{\"type\":\"error\",\"code\":\"prewarm-failed\",\"message\":\"no kernels\"}'\nexit 1");
    installer().install(events);
    assertInstalled("INSTALLED_NOT_PREWARMED");
    assertTrue(events.detail.contains("no kernels"), events.detail);
  }

  @Test
  void a_prewarm_that_ends_without_an_answer_keeps_the_renderer() throws IOException {
    script(TinyRendererZip.serve(V), "echo 'boom' >&2\nexit 2");
    installer().install(events);
    assertInstalled("INSTALLED_NOT_PREWARMED");
    assertTrue(events.detail.contains("boom"), events.detail);
  }

  @Test
  void a_stop_during_prewarm_ends_the_process_and_keeps_the_renderer() throws IOException {
    script(TinyRendererZip.serve(V), "echo '{\"type\":\"prewarm\",\"phase\":\"compiling\"}'\nexec sleep 50");
    installer();
    stopSoonAfter("prewarm compiling null null");
    installer.install(events);
    assertInstalled("INSTALLED_NOT_PREWARMED");
  }
}
