// SPDX-License-Identifier: GPL-2.0-or-later
package sh3dgpu.install;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assumptions.assumeTrue;

import java.io.IOException;
import java.nio.channels.FileChannel;
import java.nio.channels.FileLock;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.concurrent.TimeUnit;
import java.util.function.BooleanSupplier;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.EnumSource;
import sh3dgpu.sidecar.LockHolder;
import sh3dgpu.sidecar.RendererClient;
import sh3dgpu.sidecar.RendererHold;
import sh3dgpu.sidecar.GpuCheck;
import sh3dgpu.sidecar.Platform;

/** The machine, with real space, file check, unpack and swap, and a fake download, smoke test and pre-warm. */
class RendererInstallerTest {
  @TempDir
  Path temp;

  private Path root;
  private Path zip;
  private RendererPin pin;
  private RendererClient client;
  private Fake fake;
  private RendererInstaller installer;
  private final InstallFixture.Events events = new InstallFixture.Events();
  private Map<String, String> before;

  @BeforeEach
  void installed() throws IOException {
    assumeTrue(Platform.current() == Platform.LINUX_X86_64);
    root = InstallFixture.root(temp);
    zip = temp.resolve("picked.zip");
    TinyRendererZip.write(zip, InstallFixture.VERSION);
    pin = TinyRendererZip.pin(zip, InstallFixture.VERSION);
    Trees.write(root.resolve("renderer").resolve("version.txt"), "old");
    before = Trees.listing(root.resolve("renderer"));
    client = InstallFixture.client(root);
    fake = new Fake(new RealInstallSteps(root, pin, Platform.current(), client, InstallFixture.PLUGIN,
        Collections.<String, String>emptyMap(), InstallFixture.properties(root),
        Collections.<String, String>emptyMap()));
    installer = new RendererInstaller(fake, Runnable::run);
    fake.installer = installer;
  }

  @AfterEach
  void close() {
    if (client != null) {
      client.close();
    }
  }

  private void assertUntouched() throws IOException {
    assertEquals(before, Trees.listing(root.resolve("renderer")));
    assertFalse(Files.exists(root.resolve("renderer.new")));
  }

  @ParameterizedTest
  @EnumSource(value = RendererInstaller.Step.class, names = {"SPACE", "DOWNLOAD", "CHECK", "UNPACK", "TEST", "SWAP"})
  void a_failure_at_each_step_leaves_the_renderer_as_it_was(RendererInstaller.Step step) throws IOException {
    fake.failAt = step;
    installer.install(events);
    assertEquals("failed " + step + " IO", events.last());
    assertEquals(1, events.ends());
    assertUntouched();
    assertFalse(installer.running());
  }

  @ParameterizedTest
  @EnumSource(value = RendererInstaller.Step.class, names = {"SPACE", "DOWNLOAD", "CHECK", "UNPACK", "TEST"})
  void a_stop_at_each_step_leaves_the_renderer_as_it_was(RendererInstaller.Step step) throws IOException {
    fake.stopAt = step;
    installer.install(events);
    assertEquals("stopped " + step, events.last());
    assertEquals(1, events.ends());
    assertUntouched();
  }

  @Test
  void an_unexpected_exception_is_an_IO_failure() throws IOException {
    fake.crashAt = RendererInstaller.Step.TEST;
    installer.install(events);
    assertEquals("failed TEST IO", events.last());
    assertUntouched();
  }

  @Test
  void a_failure_in_prewarm_keeps_the_new_renderer() {
    fake.failAt = RendererInstaller.Step.PREWARM;
    installer.install(events);
    assertEquals("finished INSTALLED_NOT_PREWARMED", events.last());
    assertEquals("broken at PREWARM", events.detail);
    assertInstalled();
  }

  @Test
  void a_stop_in_prewarm_keeps_the_new_renderer() {
    fake.stopAt = RendererInstaller.Step.PREWARM;
    installer.install(events);
    assertEquals("finished INSTALLED_NOT_PREWARMED", events.last());
    assertInstalled();
  }

  @Test
  void a_prewarm_without_a_usable_gpu_still_installs() {
    fake.outcome = RendererInstaller.Outcome.INSTALLED_NO_USABLE_GPU;
    installer.install(events);
    assertEquals("finished INSTALLED_NO_USABLE_GPU", events.last());
    assertInstalled();
  }

  private void assertInstalled() {
    assertTrue(Files.isRegularFile(root.resolve("renderer").resolve("python/bin/python3")));
    assertFalse(Files.exists(root.resolve("renderer.new")));
    assertFalse(Files.exists(root.resolve("renderer.old")));
    assertFalse(Files.exists(root.resolve("downloads").resolve(TinyRendererZip.FILE)));
  }

  @Test
  void a_second_install_while_running_is_refused() {
    List<Runnable> queued = new ArrayList<Runnable>();
    RendererInstaller held = new RendererInstaller(fake, queued::add);
    fake.installer = held;
    held.install(events);
    assertTrue(held.running());
    assertThrows(IllegalStateException.class, () -> held.install(events));
    assertThrows(IllegalStateException.class, () -> held.installFromFile(zip, events));
    queued.get(0).run();
    assertEquals("finished INSTALLED", events.last());
    assertFalse(held.running());
  }

  @Test
  void install_lock_held_by_another_process_is_installing_elsewhere() throws Exception {
    Trees.write(root.resolve("renderer.new").resolve("theirs.txt"), "another install's");
    try (LockHolder other = LockHolder.start(root.resolve("install.lock"))) {
      assertTrue(other.lockedWithin(TimeUnit.SECONDS.toMillis(30)));
      installer.install(events);
    }
    assertEquals("failed SPACE INSTALLING_ELSEWHERE", events.last());
    assertEquals(before, Trees.listing(root.resolve("renderer")));
    assertTrue(Files.exists(root.resolve("renderer.new").resolve("theirs.txt")), "the other install's folder stays");
  }

  @Test
  void renderer_lock_held_by_another_SH3D_is_in_use_and_the_zip_is_kept() throws Exception {
    try (LockHolder other = LockHolder.start(root.resolve("renderer.lock"), true)) {
      assertTrue(other.lockedWithin(TimeUnit.SECONDS.toMillis(30)));
      installer.install(events);
    }
    assertEquals("failed SWAP IN_USE_OTHER_SH3D", events.last());
    assertUntouched();
    assertTrue(Files.isRegularFile(root.resolve("downloads").resolve(TinyRendererZip.FILE)));
  }

  @Test
  void a_busy_renderer_refuses_the_swap() throws Exception {
    RendererHold held = client.hold("a render");
    try {
      installer.install(events);
    } finally {
      held.release();
    }
    assertEquals("failed SWAP SWAP_FAILED", events.last());
    assertEquals("GPU Photo is busy", events.failure.arguments()[0]);
    assertUntouched();
  }

  @Test
  void the_running_listeners_fire_at_the_start_and_at_the_end() {
    List<Boolean> seen = new ArrayList<Boolean>();
    Runnable listener = () -> seen.add(installer.running());
    installer.addRunningListener(listener);
    installer.install(events);
    assertEquals(java.util.Arrays.asList(true, false), seen);
    installer.removeRunningListener(listener);
    installer.install(events);
    assertEquals(2, seen.size());
  }

  private RendererSetup setup() {
    return new RendererSetup(client, pin, Platform.current(), root, GpuCheck.system(), installer,
        InstallFixture.PLUGIN);
  }

  @Test
  void prepare_moves_a_lone_renderer_old_back_and_finds_it() throws IOException {
    Files.move(root.resolve("renderer"), root.resolve("renderer.old"));
    client.refresh();
    RendererSetup setup = setup();
    setup.prepare();
    assertEquals(before, Trees.listing(root.resolve("renderer")));
    assertEquals(root.resolve("renderer"), setup.renderer().command().folder());
  }

  @Test
  void prepare_leaves_the_folders_while_another_process_installs() throws Exception {
    Files.move(root.resolve("renderer"), root.resolve("renderer.old"));
    try (LockHolder other = LockHolder.start(root.resolve("install.lock"))) {
      assertTrue(other.lockedWithin(TimeUnit.SECONDS.toMillis(30)));
      setup().prepare();
    }
    assertTrue(Files.exists(root.resolve("renderer.old")));
    assertFalse(Files.exists(root.resolve("renderer")));
  }

  @Test
  void prepare_leaves_the_install_lock_of_this_JVM_alone() throws Exception {
    List<Runnable> queued = new ArrayList<Runnable>();
    RendererInstaller other = new RendererInstaller(fake, queued::add);
    // A second setup whose own installer is idle, while this JVM's lock is held by an install.
    try (InstallSteps.InstallLock mine = fake.lock()) {
      Files.move(root.resolve("renderer"), root.resolve("renderer.old"));
      new RendererSetup(client, pin, Platform.current(), root, GpuCheck.system(), other, InstallFixture.PLUGIN)
          .prepare();
      assertTrue(Files.exists(root.resolve("renderer.old")));
      try (FileChannel channel = FileChannel.open(root.resolve("install.lock"), StandardOpenOption.WRITE)) {
        assertThrows(java.nio.channels.OverlappingFileLockException.class, () -> {
          FileLock second = channel.tryLock();
          second.release();
        });
      }
    }
  }

  @Test
  void the_change_listeners_fire_when_an_install_starts_and_ends() {
    RendererSetup setup = setup();
    List<Boolean> seen = new ArrayList<Boolean>();
    Runnable listener = () -> seen.add(setup.installing());
    setup.addChangeListener(listener);
    installer.install(events);
    assertEquals(java.util.Arrays.asList(true, false), seen);
    setup.removeChangeListener(listener);
    installer.install(events);
    assertEquals(2, seen.size());
  }

  @Test
  void the_plugin_version_is_read_from_the_packed_properties() {
    assertTrue(RendererSetup.packedVersion().matches("[0-9]+\\.[0-9]+\\.[0-9]+"), RendererSetup.packedVersion());
  }

  /** The real steps with a download copying the tiny zip and no processes; one step fails, crashes or stops. */
  private final class Fake implements InstallSteps {
    private final InstallSteps real;
    RendererInstaller installer;
    RendererInstaller.Step failAt;
    RendererInstaller.Step stopAt;
    RendererInstaller.Step crashAt;
    RendererInstaller.Outcome outcome = RendererInstaller.Outcome.INSTALLED;

    Fake(InstallSteps real) {
      this.real = real;
    }

    private void after(RendererInstaller.Step step) throws InstallFailure {
      if (step == failAt) {
        throw new InstallFailure(InstallFailure.Kind.IO, null, "broken at " + step);
      }
      if (step == crashAt) {
        throw new IllegalStateException("a bug");
      }
      if (step == stopAt) {
        installer.stop();
      }
    }

    @Override
    public InstallLock lock() throws InstallFailure {
      return real.lock();
    }

    @Override
    public void checkSpace(boolean fromFile) throws InstallFailure {
      real.checkSpace(fromFile);
      after(RendererInstaller.Step.SPACE);
    }

    @Override
    public Path download(Progress progress, BooleanSupplier stopped) throws InstallFailure {
      Path file = root.resolve("downloads").resolve(TinyRendererZip.FILE);
      try {
        Files.createDirectories(file.getParent());
        Files.copy(zip, file, StandardCopyOption.REPLACE_EXISTING);
      } catch (IOException e) {
        throw new AssertionError(e);
      }
      after(RendererInstaller.Step.DOWNLOAD);
      return file;
    }

    @Override
    public void checkFile(Path file) throws InstallFailure {
      real.checkFile(file);
      after(RendererInstaller.Step.CHECK);
    }

    @Override
    public void unpack(Path file, Progress progress, BooleanSupplier stopped) throws InstallFailure, InstallStopped {
      real.unpack(file, progress, stopped);
      after(RendererInstaller.Step.UNPACK);
    }

    @Override
    public void smokeTest(BooleanSupplier stopped) throws InstallFailure {
      after(RendererInstaller.Step.TEST);
    }

    @Override
    public void swap() throws InstallFailure {
      if (failAt == RendererInstaller.Step.SWAP) {
        after(RendererInstaller.Step.SWAP);
      }
      real.swap();
    }

    @Override
    public RendererInstaller.Outcome prewarm(RendererInstaller.Listener listener, BooleanSupplier stopped)
        throws InstallFailure, InstallStopped {
      after(RendererInstaller.Step.PREWARM);
      if (stopped.getAsBoolean()) {
        throw new InstallStopped();
      }
      return outcome;
    }

    @Override
    public void cleanUp(boolean installed) {
      real.cleanUp(installed);
    }
  }
}
