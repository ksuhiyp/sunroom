// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.install;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.nio.channels.FileChannel;
import java.nio.channels.FileLock;
import java.nio.channels.OverlappingFileLockException;
import java.nio.charset.StandardCharsets;
import java.nio.file.DirectoryStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Properties;
import java.util.Set;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;
import java.util.function.BooleanSupplier;
import java.util.function.ToLongFunction;
import sh3dgpu.sidecar.JsonReader;
import sh3dgpu.sidecar.Platform;
import sh3dgpu.sidecar.PluginLog;
import sh3dgpu.sidecar.Renderer;
import sh3dgpu.sidecar.RendererCommand;
import sh3dgpu.sidecar.RendererLock;
import sh3dgpu.sidecar.RendererMessages;

/**
 * The install steps of P3-5 design §5.4 under one install root: {@code downloads}, {@code renderer.new},
 * {@code renderer} and the locks {@code install.lock} and {@code renderer.lock}. The renderers it starts itself, for
 * the smoke test and the pre-warm, are waited for before a step returns. The exclusive {@code renderer.lock} is held
 * only across the swap: another SH3D's renderer start waits for it.
 */
public final class RealInstallSteps implements InstallSteps {
  /** Free space asked beyond the download and the unpacked files: 100 MB (spec §5.4). */
  public static final long SPACE_MARGIN_BYTES = 100_000_000L;
  /** How long {@code renderer.new} has to say {@code hello} (spec §5.4 step 4). */
  public static final long SMOKE_HELLO_TIMEOUT_MS = 60_000;

  private static final String LOCK_FILE = "install.lock";
  private static final int PROTOCOL = 1;
  private static final long POLL_MS = 100;
  private static final long EXIT_WAIT_S = 5;
  /** The {@code install.lock} files this JVM holds; closing a second channel of one would drop its lock. */
  private static final Set<Path> LOCKED = new HashSet<Path>();

  private final Path installRoot;
  private final RendererPin pin;
  private final PinnedZip zip;
  private final Renderer renderer;
  private final String pluginVersion;
  private final Map<String, String> env;
  private final Properties props;
  private final Map<String, String> extraEnvironment;
  private final ToLongFunction<Path> usableSpace;
  private final long helloTimeoutMs;
  private final RendererSwap swapper;

  /**
   * @param platform the platform whose zip is installed; null fails at the first step
   * @param renderer this SH3D's renderer, ended and looked for again at the swap
   * @param env the process environment, for the download address and the renderers' environment
   * @param props the system properties, for the same
   * @param extraEnvironment variables added to the renderers started here (empty in the product)
   */
  public RealInstallSteps(Path installRoot, RendererPin pin, Platform platform, Renderer renderer,
      String pluginVersion, Map<String, String> env, Properties props, Map<String, String> extraEnvironment) {
    this(installRoot, pin, platform, renderer, pluginVersion, env, props, extraEnvironment,
        RealInstallSteps::usableSpace, SMOKE_HELLO_TIMEOUT_MS, RendererSwap.system());
  }

  RealInstallSteps(Path installRoot, RendererPin pin, Platform platform, Renderer renderer, String pluginVersion,
      Map<String, String> env, Properties props, Map<String, String> extraEnvironment,
      ToLongFunction<Path> usableSpace, long helloTimeoutMs, RendererSwap swapper) {
    this.installRoot = installRoot.toAbsolutePath();
    this.pin = pin;
    this.zip = pin.zip(platform);
    this.renderer = renderer;
    this.pluginVersion = pluginVersion;
    this.env = env;
    this.props = props;
    this.extraEnvironment = extraEnvironment;
    this.usableSpace = usableSpace;
    this.helloTimeoutMs = helloTimeoutMs;
    this.swapper = swapper;
  }

  /** Bytes free for this user on the drive of {@code folder}; {@code Long.MAX_VALUE} when the drive does not say. */
  private static long usableSpace(Path folder) {
    try {
      return Files.getFileStore(folder).getUsableSpace();
    } catch (IOException unknown) {
      PluginLog.session().failure("cannot read the free space of " + folder, unknown);
      return Long.MAX_VALUE;
    }
  }

  /**
   * {@code installRoot}'s {@code install.lock}, or null when this JVM or another process holds it. Never blocks.
   * {@code installRoot} must be there.
   */
  static InstallLock tryInstallLock(Path installRoot) throws IOException {
    Path file = installRoot.resolve(LOCK_FILE).toAbsolutePath().normalize();
    synchronized (LOCKED) {
      if (LOCKED.contains(file)) {
        return null;
      }
      FileChannel channel = FileChannel.open(file, StandardOpenOption.WRITE, StandardOpenOption.CREATE);
      FileLock lock = null;
      try {
        lock = channel.tryLock();
      } catch (OverlappingFileLockException elsewhereInThisJvm) {
        // held by a second copy of the plugin's classes: held all the same
      } finally {
        if (lock == null) {
          channel.close();
        }
      }
      if (lock == null) {
        return null;
      }
      LOCKED.add(file);
      return () -> {
        synchronized (LOCKED) {
          if (!channel.isOpen()) {
            return;
          }
          LOCKED.remove(file);
          try {
            channel.close(); // releases the lock
          } catch (IOException closedAllTheSame) {
            PluginLog.session().failure("closing " + file, closedAllTheSame);
          }
        }
      };
    }
  }

  @Override
  public InstallLock lock() throws InstallFailure {
    try {
      Files.createDirectories(installRoot);
      return tryInstallLock(installRoot);
    } catch (IOException ex) {
      throw io(ex);
    }
  }

  @Override
  public void checkSpace(boolean fromFile) throws InstallFailure {
    PinnedZip pinned = pinned();
    try {
      Files.createDirectories(installRoot);
      long needed = (fromFile ? 0 : stillToDownload(pinned)) + pinned.unpackedSize() + SPACE_MARGIN_BYTES;
      if (usableSpace.applyAsLong(installRoot) < needed) {
        throw new InstallFailure(InstallFailure.Kind.NO_SPACE, null, needed, installRoot.toString());
      }
    } catch (IOException ex) {
      throw io(ex);
    }
  }

  private long stillToDownload(PinnedZip pinned) throws IOException {
    Path file = downloads().resolve(pinned.file());
    if (Files.isRegularFile(file) && isPinned(file, pinned)) {
      return 0;
    }
    Path part = downloads().resolve(pinned.file() + ".part");
    long have = Files.isRegularFile(part) ? Files.size(part) : 0;
    return have <= pinned.size() ? pinned.size() - have : pinned.size();
  }

  private static boolean isPinned(Path file, PinnedZip pinned) throws IOException {
    try {
      return Files.size(file) == pinned.size() && pinned.sha256().equals(Download.sha256(file, () -> false));
    } catch (InstallStopped never) {
      throw new AssertionError(never);
    }
  }

  @Override
  public Path download(Progress progress, BooleanSupplier stopped) throws InstallFailure, InstallStopped {
    PinnedZip pinned = pinned();
    Download download = new Download(DownloadAddress.of(pinned, env, props), DownloadAddress.testAddress(env, props),
        "Sunroom/" + pluginVersion);
    return download.fetch(downloads(), pinned, progress, stopped);
  }

  @Override
  public void checkFile(Path file) throws InstallFailure {
    PinnedZip pinned = pinned();
    try {
      if (!isPinned(file, pinned)) {
        throw new InstallFailure(InstallFailure.Kind.NOT_PINNED, null, pluginVersion, pinned.file());
      }
    } catch (IOException ex) {
      throw io(ex);
    }
  }

  @Override
  public void unpack(Path file, Progress progress, BooleanSupplier stopped) throws InstallFailure, InstallStopped {
    Unpacker.unpack(file, fresh(), pinned(), progress, stopped);
  }

  @Override
  public void smokeTest(BooleanSupplier stopped) throws InstallFailure, InstallStopped {
    RendererCommand command = command(fresh());
    if (!command.installed()) {
      throw smokeFailed(command.problem(), null);
    }
    Child child;
    try {
      child = new Child(command.argv(), command.environment());
    } catch (IOException ex) {
      throw smokeFailed("it could not be started: " + PluginLog.describe(ex), null);
    }
    boolean answered = false;
    try {
      String line = child.next(helloTimeoutMs, stopped);
      if (line == null) {
        throw smokeFailed(child.ended()
            ? "it exited with code " + child.exitCode() + " before its hello"
            : "it sent no hello within " + helloTimeoutMs / 1000 + " s", child);
      }
      RendererMessages.Message message;
      try {
        message = RendererMessages.parse(line);
      } catch (IllegalArgumentException ex) {
        throw smokeFailed("it wrote a line that is not the protocol: " + shortened(line), child);
      }
      if (!(message instanceof RendererMessages.Hello)) {
        throw smokeFailed("its first message is not a hello: " + shortened(line), child);
      }
      RendererMessages.Hello hello = (RendererMessages.Hello) message;
      if (hello.protocol() != PROTOCOL || !pin.renderer().equals(hello.renderer())) {
        throw smokeFailed("it is renderer " + hello.renderer() + " with protocol " + hello.protocol() + ", not "
            + pin.renderer() + " with protocol " + PROTOCOL, child);
      }
      answered = true;
    } finally {
      if (answered) {
        child.bye();
      }
      child.end();
    }
  }

  private static InstallFailure smokeFailed(String reason, Child child) {
    String tail = child == null ? "" : child.endedTail();
    String whole = tail.isEmpty() ? reason : reason + ": " + tail;
    PluginLog.session().line("the smoke test failed: " + whole);
    return new InstallFailure(InstallFailure.Kind.SMOKE_FAILED, null, whole);
  }

  @Override
  public void swap() throws InstallFailure {
    if (!renderer.endRenderer()) {
      throw new InstallFailure(InstallFailure.Kind.SWAP_FAILED, null, "GPU Photo is busy");
    }
    swapper.clearOld(installRoot);
    RendererLock.Held exclusive;
    try {
      exclusive = RendererLock.tryExclusive(installRoot.resolve(RendererLock.FILE_NAME));
    } catch (IOException ex) {
      throw new InstallFailure(InstallFailure.Kind.SWAP_FAILED, ex, ex.toString());
    }
    if (exclusive == null) {
      throw new InstallFailure(InstallFailure.Kind.IN_USE_OTHER_SH3D, null, installed().toString());
    }
    Path old;
    try (RendererLock.Held held = exclusive) {
      old = swapper.swap(installRoot);
      try {
        renderer.refresh();
      } catch (RuntimeException ex) {
        // The new renderer is in place; the next readiness check looks for it again.
        PluginLog.session().failure("could not look for the renderer after the swap", ex);
      }
    }
    if (old != null) {
      swapper.discard(old);
    }
  }

  @Override
  public RendererInstaller.Outcome prewarm(RendererInstaller.Listener listener, BooleanSupplier stopped)
      throws InstallFailure, InstallStopped {
    RendererCommand command = command(installed());
    if (!command.installed()) {
      throw notPrewarmed(command.problem(), null);
    }
    Child child;
    try {
      child = new Child(command.prewarmArgv(), command.environment());
    } catch (IOException ex) {
      throw notPrewarmed("it could not be started: " + PluginLog.describe(ex), null);
    }
    try {
      while (true) {
        String line = child.next(Long.MAX_VALUE, stopped);
        if (line == null) {
          throw notPrewarmed("it exited with code " + child.exitCode() + " before it was done", child);
        }
        Map<?, ?> message = object(line);
        if (message == null) {
          throw notPrewarmed("it wrote a line that is not a message: " + shortened(line), child);
        }
        Object type = message.get("type");
        if ("prewarm".equals(type)) {
          listener.prewarm(String.valueOf(message.get("phase")), whole(message.get("step")),
              whole(message.get("count")));
        } else if ("prewarmed".equals(type)) {
          child.awaitExit();
          return Boolean.TRUE.equals(message.get("gpu")) ? RendererInstaller.Outcome.INSTALLED
              : RendererInstaller.Outcome.INSTALLED_NO_USABLE_GPU;
        } else if ("error".equals(type)) {
          child.awaitExit();
          if ("driver-too-old".equals(message.get("code"))) {
            return RendererInstaller.Outcome.INSTALLED_NO_USABLE_GPU;
          }
          throw notPrewarmed(message.get("code") + ": " + message.get("message"), child);
        }
      }
    } finally {
      child.end();
    }
  }

  private static InstallFailure notPrewarmed(String reason, Child child) {
    String tail = child == null ? "" : child.endedTail();
    String whole = tail.isEmpty() ? reason : reason + ": " + tail;
    PluginLog.session().line("the pre-warm failed: " + whole);
    return new InstallFailure(InstallFailure.Kind.IO, null, whole);
  }

  @Override
  public void cleanUp(boolean installed) {
    try {
      RendererSwap.deleteTree(fresh());
    } catch (IOException | RuntimeException left) {
      PluginLog.session().failure("could not delete " + fresh() + "; the next install deletes it", left);
    }
    if (!installed || !Files.isDirectory(downloads())) {
      return;
    }
    try (DirectoryStream<Path> files = Files.newDirectoryStream(downloads())) {
      for (Path file : files) {
        String name = String.valueOf(file.getFileName());
        if (name.endsWith(".part") || zip != null && name.equals(zip.file())) {
          Files.delete(file);
        }
      }
    } catch (IOException | RuntimeException left) {
      PluginLog.session().failure("could not delete the downloaded files in " + downloads(), left);
    }
  }

  private PinnedZip pinned() throws InstallFailure {
    if (zip == null) {
      throw new InstallFailure(InstallFailure.Kind.IO, null, "there is no renderer for this system");
    }
    return zip;
  }

  private Path downloads() {
    return installRoot.resolve("downloads");
  }

  private Path fresh() {
    return installRoot.resolve("renderer.new");
  }

  private Path installed() {
    return installRoot.resolve("renderer");
  }

  private RendererCommand command(Path folder) {
    return RendererCommand.inFolder(folder, RendererCommand.Origin.INSTALL_FOLDER)
        .withEnvironment(RendererCommand.launchEnvironment(env, props))
        .withEnvironment(extraEnvironment);
  }

  private static InstallFailure io(IOException ex) {
    return new InstallFailure(InstallFailure.Kind.IO, ex, ex.toString());
  }

  private static String shortened(String line) {
    return line.length() <= 200 ? line : line.substring(0, 200) + "...";
  }

  /** The line's JSON object, or null. */
  private static Map<?, ?> object(String line) {
    try {
      Object value = JsonReader.parse(line);
      return value instanceof Map ? (Map<?, ?>) value : null;
    } catch (IllegalArgumentException notJson) {
      return null;
    }
  }

  private static Integer whole(Object value) {
    return value instanceof Long ? Integer.valueOf(((Long) value).intValue()) : null;
  }

  /** A renderer process started here: its lines of stdout, and the end of its stderr. */
  private static final class Child {
    private static final int TAIL_BYTES = 4096;
    private static final String END = new String("end of output");

    private final Process process;
    private final BlockingQueue<String> lines = new LinkedBlockingQueue<String>();
    private final byte[] tail = new byte[TAIL_BYTES];
    /** Guarded by {@link #tail}. */
    private long written;
    private final Thread out;
    private final Thread err;
    private boolean outputEnded;

    Child(List<String> argv, Map<String, String> environment) throws IOException {
      ProcessBuilder builder = new ProcessBuilder(argv);
      builder.environment().putAll(environment);
      process = builder.start();
      out = daemon(this::readOutput, "stdout");
      err = daemon(this::readErrors, "stderr");
      out.start();
      err.start();
    }

    private static Thread daemon(Runnable body, String name) {
      Thread thread = new Thread(body, "sunroom-install " + name);
      thread.setDaemon(true);
      return thread;
    }

    private void readOutput() {
      try (BufferedReader reader = new BufferedReader(
          new InputStreamReader(process.getInputStream(), StandardCharsets.UTF_8))) {
        for (String line = reader.readLine(); line != null; line = reader.readLine()) {
          lines.add(line);
        }
      } catch (IOException closed) {
        PluginLog.session().failure("reading the renderer's output", closed);
      } finally {
        lines.add(END);
      }
    }

    private void readErrors() {
      byte[] buffer = new byte[1024];
      try (InputStream in = process.getErrorStream()) {
        for (int n = in.read(buffer); n >= 0; n = in.read(buffer)) {
          synchronized (tail) {
            for (int i = 0; i < n; i++) {
              tail[(int) (written++ % TAIL_BYTES)] = buffer[i];
            }
          }
        }
      } catch (IOException closed) {
        // what was read stands
      }
    }

    /**
     * The next line, or null when the output has ended ({@link #ended()}) or none came within {@code timeoutMs}.
     *
     * @throws InstallStopped on Stop, or when the thread is interrupted
     */
    String next(long timeoutMs, BooleanSupplier stopped) throws InstallStopped {
      long start = System.nanoTime();
      while (!outputEnded) {
        if (stopped.getAsBoolean()) {
          throw new InstallStopped();
        }
        try {
          String line = lines.poll(POLL_MS, TimeUnit.MILLISECONDS);
          if (line == END) {
            outputEnded = true;
          } else if (line != null) {
            return line;
          } else if (TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - start) >= timeoutMs) {
            return null;
          }
        } catch (InterruptedException interrupted) {
          Thread.currentThread().interrupt();
          throw new InstallStopped();
        }
      }
      return null;
    }

    boolean ended() {
      return outputEnded;
    }

    /** The exit code once the output has ended: waits a little for the exit. */
    String exitCode() {
      awaitExit();
      return process.isAlive() ? "unknown" : Integer.toString(process.exitValue());
    }

    /** Sends {@code bye}, closes its input and waits for it to exit. */
    void bye() {
      try (OutputStream in = process.getOutputStream()) {
        in.write(RendererMessages.BYE_LINE.getBytes(StandardCharsets.UTF_8));
      } catch (IOException gone) {
        PluginLog.session().failure("sending bye to the renderer", gone);
      }
      awaitExit();
    }

    void awaitExit() {
      try {
        process.waitFor(EXIT_WAIT_S, TimeUnit.SECONDS);
      } catch (InterruptedException interrupted) {
        Thread.currentThread().interrupt();
      }
    }

    /** Returns once the process is gone: {@code destroy}, then {@code destroyForcibly} after 5 s. */
    void end() {
      boolean interrupted = Thread.interrupted();
      try {
        if (process.isAlive()) {
          process.destroy();
          if (!process.waitFor(EXIT_WAIT_S, TimeUnit.SECONDS)) {
            process.destroyForcibly();
            process.waitFor();
          }
        }
        // A grandchild can keep a pipe open: the readers are daemons and are not waited for longer.
        out.join(1000);
        err.join(1000);
      } catch (InterruptedException again) {
        process.destroyForcibly();
        interrupted = true;
      }
      if (interrupted) {
        Thread.currentThread().interrupt();
      }
    }

    /** Ends the process, then the last of its stderr. */
    String endedTail() {
      end();
      synchronized (tail) {
        int length = (int) Math.min(written, TAIL_BYTES);
        byte[] last = new byte[length];
        for (int i = 0; i < length; i++) {
          last[i] = tail[(int) ((written - length + i) % TAIL_BYTES)];
        }
        return new String(last, StandardCharsets.UTF_8).trim();
      }
    }
  }
}
