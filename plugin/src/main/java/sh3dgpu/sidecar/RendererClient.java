// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.time.LocalDateTime;
import java.time.temporal.ChronoUnit;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.OptionalLong;
import java.util.Properties;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CompletionException;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import java.util.function.Supplier;
import sh3dgpu.exporter.ExportConfig;
import sh3dgpu.sidecar.RendererMessages.Done;
import sh3dgpu.sidecar.RendererMessages.Frame;
import sh3dgpu.sidecar.RendererMessages.Hello;
import sh3dgpu.sidecar.RendererMessages.Message;
import sh3dgpu.sidecar.RendererMessages.RendererError;
import sh3dgpu.sidecar.RendererMessages.Status;
import sh3dgpu.sidecar.RendererMessages.Toned;

/**
 * The renderer over protocol v1 ({@code docs/protocol-v1.md}): one renderer process at a time, started on first use
 * ({@link #hello()} or {@link #render}), reused while it lives, started again on the next use after it died. One
 * job at a time, whoever asks ({@link #busyOwner()}). A {@link #hold} keeps the job slot for one owner from its taking
 * to its release, so a series of jobs (a batch of views) runs with no other job between two of them: the slot is then
 * the hold's, and its jobs take and free only the running job's place in it.
 *
 * <p>Rules (protocol sections 2, 4, 6 and 8): stdin is written as UTF-8, one line per message, by one writer thread;
 * stderr is appended to the log file, where the client also writes what went wrong. A job ends with {@code done};
 * with an {@code error} that {@link RendererError#endsJob() ends it}, or any {@code error} before the job's first
 * {@code status}; with {@link JobOutcome.Kind#CRASHED} as soon as the process exits or closes its output, or writes
 * a line that is not protocol v1 (ruling R-T2a: logged, the process killed); with
 * {@link JobOutcome.Kind#STOP_TIMEOUT} when no {@code done} comes within the stop's deadline (or within TH-05 of
 * {@code bye} in {@link #close()}), and with {@link JobOutcome.Kind#FINISH_TIMEOUT} when the renderer said
 * {@code stopping} but no {@code done} came within the finish deadline, the process then killed. {@code python.exe}
 * is started directly, so killing the process ends the renderer (protocol section 8.3).
 *
 * <p>The stop's deadline follows the job's last status (P3-3, design section 5.6, protocol section 6): with no status
 * yet, {@link ClientTimings#startStopMs} of the request's size; after {@code loading} or {@code reusing},
 * {@link ClientTimings#stopWithinMs} of that status's {@code stopWithin_s} (the start-stop deadline when it has none);
 * after {@code preparing-gpu}, TH-05 (the kernel compile cannot be stopped); after {@code rendering},
 * {@link ClientTimings#stopHaltMs} of the request's size (ruling R34: TH-05 or longer, as the halt grows with the
 * image). A {@code loading}, {@code reusing}, {@code preparing-gpu} or {@code rendering} that comes after the stop
 * moves the deadline to the later of the one running and its arrival plus its own wait; a {@code stopping} that comes
 * after the stop resets it to {@link ClientTimings#finishMs} from its arrival. After {@code finishing} the job has no
 * deadline (it is finished work: the process watch, TH-06, alone stays) and {@link RenderHandle#stop()} sends
 * nothing. A phase this client does not know changes no deadline.
 *
 * <p>Re-tones ({@link #tone}, protocol sections 3.6 and 5.4) are outside the job slot: each is remembered with the
 * process it was sent to until a {@code toned} with its {@code job} comes (the oldest waiting for that job and that
 * exposure takes it, else the oldest waiting for that job); a {@code toned} nobody waits for is logged and dropped;
 * the re-tones still waiting fail when the process ends.
 *
 * <p>A process started from the install folder holds the {@link RendererLock} beside it, shared, from just before
 * its start until it is gone, so that an installer replaces the folder only when no renderer runs from it. The guard
 * never blocks rendering: a lock that cannot be taken is logged and the renderer starts without it. Any other
 * command takes none. While no process runs, {@link #refresh()} looks for the renderer again.
 *
 * <p>Threads, all daemons: per process a <em>watchdog</em> (starts the process, then watches for its exit, the hello
 * timeout and the stop deadline), a <em>reader</em> (stdout) and a <em>writer</em> (stdin); per client one
 * <em>events</em> thread (it ends when idle) that runs every callback in order: the {@link JobListener}, the busy
 * listeners and the completion of the futures {@link #hello()} and {@link #tone} return. Each thread catches
 * {@code Throwable}: a client bug kills the process and ends the job as crashed, a callback that throws is logged.
 * All state is guarded by one lock, never held while a callback runs, a process starts, or the client waits for or
 * kills a process.
 */
public final class RendererClient implements Renderer {
  private static final String THREAD_PREFIX = "Sunroom renderer ";
  private static final int PROTOCOL = 1;
  /** Queued after the last line of a process: the writer closes stdin and ends. Compared by identity. */
  private static final String END_OF_INPUT = new String("end of input");
  private static final long EVENTS_IDLE_SECONDS = 60;
  /** The renderer's stderr log, in Sunroom's {@code logs} folder (the support file reads it). */
  public static final String LOG_NAME = "renderer-stderr.log";
  private static RendererClient session;

  private final Supplier<RendererCommand> locator;
  private final ClientTimings timings;
  private final Path stderrLog;
  private final ThreadPoolExecutor events;
  private final List<Runnable> busyListeners = new CopyOnWriteArrayList<Runnable>();
  private final Object logLock = new Object();
  private final Object lock = new Object();
  /** Guarded by {@link #lock}: after {@link #close()} nothing starts. */
  private boolean closed;
  /** Guarded by {@link #lock}: what the next process is started with; {@link #refresh()} looks again. */
  private RendererCommand command;
  /**
   * Guarded by {@link #lock}: the renderer process last started, or null before the first; once it has
   * ended ({@code Connection.ended}) none runs, and the next use starts another. It is kept after its end so that
   * {@link #close()} can wait for that end to be logged.
   */
  private Connection connection;
  /** Guarded by {@link #lock}: the job that runs (it has the slot, or runs in the hold's), or null. */
  private Job job;
  /** Guarded by {@link #lock}: the hold that has the slot, or null; it outlives its jobs. */
  private Hold hold;

  /**
   * A client that has started nothing yet.
   *
   * @param stderrLog the file the renderer's stderr and the client's own notes are appended to; its folder is
   *     created when the renderer starts
   */
  public RendererClient(RendererCommand command, ClientTimings timings, Path stderrLog) {
    this(always(command), timings, stderrLog);
  }

  /**
   * As {@link #RendererClient(RendererCommand, ClientTimings, Path)}, with the renderer found by {@code locator}:
   * once here, and again at each {@link #refresh()} while no process runs.
   */
  public RendererClient(Supplier<RendererCommand> locator, ClientTimings timings, Path stderrLog) {
    if (locator == null || timings == null || stderrLog == null) {
      throw new NullPointerException("command, timings and stderrLog are required");
    }
    this.locator = locator;
    this.command = located(locator);
    this.timings = timings;
    this.stderrLog = stderrLog.toAbsolutePath();
    this.events = new ThreadPoolExecutor(1, 1, EVENTS_IDLE_SECONDS, TimeUnit.SECONDS,
        new LinkedBlockingQueue<Runnable>(), runnable -> daemon(runnable, "events"));
    this.events.allowCoreThreadTimeOut(true);
  }

  private static Supplier<RendererCommand> always(RendererCommand command) {
    if (command == null) {
      throw new NullPointerException("command, timings and stderrLog are required");
    }
    return () -> command;
  }

  private static RendererCommand located(Supplier<RendererCommand> locator) {
    RendererCommand found = locator.get();
    if (found == null) {
      throw new NullPointerException("command, timings and stderrLog are required");
    }
    return found;
  }

  /**
   * The client SH3D's homes share, made on first call: the renderer {@link RendererCommand#locate found} from this
   * JVM's environment and properties, the timings of {@link ClientTimings#from}, the log
   * {@code <Sunroom>/logs/renderer-stderr.log}. A JVM shutdown hook {@link #close() closes} it, so quitting SH3D sends
   * {@code bye} and leaves no renderer running.
   */
  public static synchronized RendererClient session() {
    if (session == null) {
      Map<String, String> environment = System.getenv();
      Properties properties = System.getProperties();
      RendererClient client = new RendererClient(
          () -> RendererCommand.locate(System.getenv(), System.getProperties()),
          ClientTimings.from(ExportConfig.load()),
          SunroomFolders.logsRoot(environment, properties.getProperty("user.home")).resolve(LOG_NAME));
      Runtime.getRuntime().addShutdownHook(new Thread(client::close, THREAD_PREFIX + "shutdown"));
      session = client;
    }
    return session;
  }

  @Override
  public CompletableFuture<Hello> hello() {
    CompletableFuture<Hello> source;
    try {
      source = connect().hello;
    } catch (RendererUnavailableException unavailable) {
      source = new CompletableFuture<Hello>();
      source.completeExceptionally(unavailable);
    }
    // A future of the caller's own, completed on the events thread: callers cannot complete the shared one, and
    // their dependent actions never run on a reader or watchdog thread.
    CompletableFuture<Hello> answer = new CompletableFuture<Hello>();
    source.whenComplete((hello, failure) -> post(() -> {
      if (failure == null) {
        answer.complete(hello);
      } else {
        answer.completeExceptionally(unwrap(failure));
      }
    }));
    return answer;
  }

  @Override
  public RenderHandle render(RenderRequest request, String owner, JobListener listener)
      throws RendererBusyException, RendererUnavailableException {
    if (request == null || owner == null || listener == null) {
      throw new NullPointerException("request, owner and listener are required");
    }
    Job reserved = new Job(owner, listener, request, null);
    synchronized (lock) {
      if (closed) {
        throw closedException();
      }
      if (hold != null) {
        throw new RendererBusyException(hold.owner);
      }
      if (job != null) {
        throw new RendererBusyException(job.owner);
      }
      job = reserved;
      postBusyChanged();
    }
    return send(request, reserved);
  }

  /**
   * {@inheritDoc} After {@link #close()} a hold is still taken; its jobs are then refused with
   * {@link RendererUnavailableException}, as {@link #render} is.
   */
  @Override
  public RendererHold hold(String owner) throws RendererBusyException {
    if (owner == null) {
      throw new NullPointerException("owner");
    }
    Hold taken = new Hold(owner);
    synchronized (lock) {
      if (hold != null) {
        throw new RendererBusyException(hold.owner);
      }
      if (job != null) {
        throw new RendererBusyException(job.owner);
      }
      hold = taken;
      postBusyChanged();
    }
    log("The job slot is held for " + owner);
    return taken;
  }

  /**
   * Sends the job {@code reserved}, which has just taken the slot (or the hold's place in it): waits for the
   * renderer's hello, starting it if none runs, and queues the {@code render} line. If that fails, the job leaves the
   * slot before the failure is thrown.
   */
  private RenderHandle send(RenderRequest request, Job reserved) {
    try {
      Connection started = awaitHello();
      String line = request.toLine();
      synchronized (lock) {
        if (closed) {
          throw closedException();
        }
        if (started.ended) {
          throw new RendererUnavailableException(started.endReason);
        }
        reserved.connection = started;
        started.send(line);
      }
      log("Job for " + reserved.owner + ": " + line.trim());
      return reserved;
    } catch (RuntimeException | Error failure) {
      synchronized (lock) {
        if (job == reserved) {
          leaveSlot(reserved);
        }
      }
      throw failure;
    }
  }

  /**
   * {@inheritDoc} The {@code tone} line is queued at once, even before the {@code hello} of a renderer being started
   * (it reads it after its hello, protocol section 1). The future completes on the client's events thread, in order
   * with the jobs' callbacks.
   */
  @Override
  public CompletableFuture<Toned> tone(Path job, double exposureEv) {
    String line = RendererMessages.toneLine(job, exposureEv);
    CompletableFuture<Toned> answer = new CompletableFuture<Toned>();
    try {
      Connection current = connect();
      synchronized (lock) {
        if (closed) {
          throw closedException();
        }
        if (current.ended) {
          throw new RendererUnavailableException(current.endReason);
        }
        current.retones.add(new Retone(job, exposureEv, answer));
        current.send(line);
      }
    } catch (RendererUnavailableException unavailable) {
      post(() -> answer.completeExceptionally(unavailable));
    }
    return answer;
  }

  @Override
  public String busyOwner() {
    synchronized (lock) {
      return hold != null ? hold.owner : job != null ? job.owner : null;
    }
  }

  /** {@inheritDoc} Busy listeners run on the client's events thread; one removed is not called afterwards. */
  @Override
  public void addBusyListener(Runnable listener) {
    if (listener == null) {
      throw new NullPointerException("listener");
    }
    busyListeners.add(listener);
  }

  @Override
  public void removeBusyListener(Runnable listener) {
    busyListeners.remove(listener);
  }

  /**
   * Ends the session: sends {@code bye} (a running job stops and its {@code done} goes out), waits up to TH-05 for
   * the renderer to exit, kills it otherwise (a running job then ends with {@link JobOutcome.Kind#STOP_TIMEOUT}).
   * Returns once the process is gone and its end is in the log, also for a process that ended just before (SH3D's
   * JVM halts after the shutdown hook, which would cut that last line). Afterwards {@link #hello()} and
   * {@link #render} fail with {@link RendererUnavailableException}. Idempotent: a second call returns at once.
   */
  public void close() {
    Connection running;
    synchronized (lock) {
      if (closed) {
        return;
      }
      closed = true;
      running = connection;
      if (running == null) {
        return;
      }
      sayBye(running);
    }
    awaitExit(running);
  }

  @Override
  public RendererCommand command() {
    synchronized (lock) {
      return command;
    }
  }

  @Override
  public void refresh() {
    synchronized (lock) {
      if (running()) {
        return;
      }
    }
    RendererCommand found = located(locator);
    synchronized (lock) {
      if (!running()) {
        command = found;
      }
    }
  }

  /**
   * {@inheritDoc} A use that comes while the process is on its way out starts another; this then returns false, as
   * that one runs.
   */
  @Override
  public boolean endRenderer() {
    Connection last;
    synchronized (lock) {
      if (job != null || hold != null) {
        return false;
      }
      last = connection;
      if (last == null) {
        return true;
      }
      sayBye(last);
    }
    awaitExit(last);
    synchronized (lock) {
      return !running();
    }
  }

  /** Whether a process runs, or is being started. With {@link #lock} held. */
  private boolean running() {
    return connection != null && !connection.ended;
  }

  /** Asks the process to exit: {@code bye}, then the end of its input. With {@link #lock} held. */
  private void sayBye(Connection running) {
    running.leaving = true;
    running.send(RendererMessages.BYE_LINE);
    running.send(END_OF_INPUT);
  }

  /** Waits up to TH-05 for a process told {@link #sayBye bye} to be gone, and kills it otherwise. */
  private void awaitExit(Connection running) {
    if (!running.awaitEnd(timings.stopGraceMs())) {
      synchronized (lock) {
        running.stopTimedOut = true;
      }
      String within = seconds(timings.stopGraceMs());
      running.kill(Reason.of("noExitAfterBye", "The renderer did not exit within " + within + " of bye: killed",
          within));
      // The reader, seeing the output end at the kill, may have ended the connection first: wait for its note too.
      running.awaitEnd(timings.crashDetectMs());
    }
  }

  /**
   * The renderer process's id while one runs; empty when none runs, or on Java 8, whose {@code Process} has no
   * {@code pid()} (it is reached by reflection: the plugin is Java 8 bytecode).
   */
  public OptionalLong pid() {
    Process process;
    synchronized (lock) {
      process = connection != null && !connection.ended ? connection.process : null;
    }
    if (process == null) {
      return OptionalLong.empty();
    }
    try {
      return OptionalLong.of((Long) Process.class.getMethod("pid").invoke(process));
    } catch (ReflectiveOperationException | RuntimeException noPid) {
      return OptionalLong.empty();
    }
  }

  /** The live process, or a new one being started; throws when closed or not installed. */
  private Connection connect() {
    synchronized (lock) {
      if (closed) {
        throw closedException();
      }
      if (connection == null || connection.ended || connection.leaving) {
        if (!command.installed()) {
          throw new RendererUnavailableException(command.problemWhy());
        }
        connection = new Connection();
        connection.watchdog.start();
      }
      return connection;
    }
  }

  /** Waits, on the calling thread, for the hello of the process in use; throws if there is none. */
  private Connection awaitHello() {
    Connection current = connect();
    try {
      // The watchdog fails the hello at the timeout and then kills the process; wait a little beyond both.
      current.hello.get(timings.helloTimeoutMs() + timings.crashDetectMs(), TimeUnit.MILLISECONDS);
      return current;
    } catch (ExecutionException failure) {
      throw unwrap(failure.getCause());
    } catch (TimeoutException late) {
      throw new RendererUnavailableException(noHello());
    } catch (InterruptedException interrupted) {
      Thread.currentThread().interrupt();
      throw new RendererUnavailableException(
          Reason.of("interrupted", "Interrupted while waiting for the renderer's hello"));
    }
  }

  /** Called with {@link #lock} held. */
  private void endJob(Job ended, JobOutcome outcome) {
    ended.over = true;
    post(() -> ended.listener.finished(outcome));
    leaveSlot(ended);
  }

  /**
   * The running job {@code left} leaves the slot: a job of its own frees it; a held job leaves it to its hold, or
   * frees it if the hold was released while the job ran. The busy listeners run when the slot is freed. Called with
   * {@link #lock} held.
   */
  private void leaveSlot(Job left) {
    job = null;
    if (left.hold == null) {
      postBusyChanged();
    } else if (left.hold.released && hold == left.hold) {
      hold = null;
      postBusyChanged();
    }
  }

  /** Called with {@link #lock} held. */
  private void postBusyChanged() {
    post(() -> {
      for (Runnable listener : busyListeners) {
        try {
          listener.run();
        } catch (Throwable failure) {
          log("A busy listener failed: " + stackTrace(failure));
        }
      }
    });
  }

  /** Runs {@code callback} on the events thread, after every callback posted before it. Never blocks. */
  private void post(Runnable callback) {
    events.execute(() -> {
      try {
        callback.run();
      } catch (Throwable failure) {
        log("A listener failed: " + stackTrace(failure));
      }
    });
  }

  private static RendererUnavailableException unwrap(Throwable failure) {
    Throwable cause = failure instanceof CompletionException && failure.getCause() != null
        ? failure.getCause() : failure;
    return cause instanceof RendererUnavailableException ? (RendererUnavailableException) cause
        : new RendererUnavailableException(
            Reason.of("failed", "The renderer failed: " + cause, String.valueOf(cause)));
  }

  private static RendererUnavailableException closedException() {
    return new RendererUnavailableException(
        Reason.of("clientClosed", "The renderer client is closed (SH3D is exiting)"));
  }

  private static Reason clientFailure(Throwable failure) {
    return Reason.of("clientFailure", "Renderer client failure: " + failure, String.valueOf(failure));
  }

  private Reason noHello() {
    String within = seconds(timings.helloTimeoutMs());
    return Reason.of("noHello", "The renderer sent no hello within " + within, within);
  }

  /**
   * {@code now} plus {@code millis}, as a {@link System#nanoTime} deadline; a wait too long to count (a renderer's
   * absurd {@code stopWithin_s}) is cut to about 146 years, so the sum never wraps into the past.
   */
  private static long after(long now, long millis) {
    return now + Math.min(TimeUnit.MILLISECONDS.toNanos(millis), Long.MAX_VALUE / 2);
  }

  private static String seconds(long millis) {
    return (millis % 1000 == 0 ? Long.toString(millis / 1000) : Double.toString(millis / 1000.0)) + " s";
  }

  private static Thread daemon(Runnable body, String name) {
    Thread thread = new Thread(body, THREAD_PREFIX + name);
    thread.setDaemon(true);
    return thread;
  }

  /** Waits for a process to exit; false if it still runs after {@code millis}. */
  private static boolean waitFor(Process process, long millis) {
    try {
      return process.waitFor(millis, TimeUnit.MILLISECONDS);
    } catch (InterruptedException interrupted) {
      Thread.currentThread().interrupt();
      return !process.isAlive();
    }
  }

  private static Integer exitCode(Process process) {
    return process != null && !process.isAlive() ? Integer.valueOf(process.exitValue()) : null;
  }

  private static String stackTrace(Throwable failure) {
    return PluginLog.trace(failure);
  }

  /** Appends one line to the log file (the renderer appends its stderr to the same file). Never throws. */
  private void log(String text) {
    String line = "[Sunroom client " + LocalDateTime.now().truncatedTo(ChronoUnit.MILLIS) + "] " + text
        + System.lineSeparator();
    synchronized (logLock) {
      try {
        Files.createDirectories(stderrLog.getParent());
        try (OutputStream out = Files.newOutputStream(stderrLog, StandardOpenOption.CREATE,
            StandardOpenOption.APPEND)) {
          out.write(line.getBytes(StandardCharsets.UTF_8));
        }
      } catch (IOException | RuntimeException unwritable) {
        // nowhere left to report it
      }
    }
  }

  /** A re-tone waiting for its {@code toned}. */
  private static final class Retone {
    final Path job;
    final double exposureEv;
    final CompletableFuture<Toned> answer;

    Retone(Path job, double exposureEv, CompletableFuture<Toned> answer) {
      this.job = job;
      this.exposureEv = exposureEv;
      this.answer = answer;
    }
  }

  /** A job: its slot, its listener and its handle. */
  private final class Job implements RenderHandle {
    final String owner;
    final JobListener listener;
    /** The hold it runs in, or null when it has the slot of its own. */
    final Hold hold;
    /** The job folder of its {@code render}: a {@code tone} for the running job names it the same way. */
    final Path folder;
    /** Guarded by {@link #lock}: the process the job was sent to; null until {@code render} is queued. */
    Connection connection;
    /** Guarded by {@link #lock}: a {@code status} came, so {@code busy} and {@code bad-message} no longer end it. */
    boolean sawStatus;
    /** Guarded by {@link #lock}: {@code finished} is posted. */
    boolean over;
    /** How long a stop before the first status may wait, from the request's size ({@link ClientTimings}). */
    final long startStopMs;
    /** How long a stop once the job renders may wait for {@code stopping}, from the request's pixels (ruling R34). */
    final long haltMs;
    /** How long the stopped write may take after {@code stopping}, from the request's pixels. */
    final long finishMs;
    /** Guarded by {@link #lock}: the last status's phase this client knows, null before the first. */
    String lastPhase;
    /**
     * Guarded by {@link #lock}: how long a stop may wait once {@code loading} or {@code reusing} came: margin ×
     * its {@code stopWithin_s}, or {@link #startStopMs} when it had none.
     */
    long announcedStopMs;
    /** Guarded by {@link #lock}: {@code stop} was sent, at {@link #stopSentNanos}. */
    boolean stopSent;
    long stopSentNanos;
    /** Guarded by {@link #lock}: the renderer is killed at {@link #stopDeadline}; false once {@code finishing} came. */
    boolean stopWatched;
    long stopDeadline;
    /** Guarded by {@link #lock}: the wait {@link #stopDeadline} gives, from the stop (or from {@code stopping}), ms. */
    long stopWaitMs;
    /** Guarded by {@link #lock}: {@code stopping} came after the stop: the deadline is the finish deadline. */
    boolean finishWatched;

    Job(String owner, JobListener listener, RenderRequest request, Hold hold) {
      this.owner = owner;
      this.listener = listener;
      this.folder = request.job();
      this.hold = hold;
      this.startStopMs = timings.startStopMs(request.packageBytes(), request.pixels());
      this.haltMs = timings.stopHaltMs(request.pixels());
      this.finishMs = timings.finishMs(request.pixels());
      this.announcedStopMs = startStopMs;
    }

    /** {@inheritDoc} Once the job's last status is {@code finishing}, nothing is sent: the job runs to its end. */
    @Override
    public void stop() {
      synchronized (lock) {
        if (over || stopSent || connection == null || Status.FINISHING.equals(lastPhase)) {
          return;
        }
        long now = System.nanoTime();
        stopSent = true;
        stopSentNanos = now;
        stopWaitMs = stopWaitMs();
        stopDeadline = after(now, stopWaitMs);
        stopWatched = true;
        finishWatched = Status.STOPPING.equals(lastPhase);
        connection.send(RendererMessages.STOP_LINE);
      }
    }

    /** How long a stop sent now may wait for {@code done}, by the last status. With {@link #lock} held. */
    private long stopWaitMs() {
      if (lastPhase == null) {
        return startStopMs;
      }
      switch (lastPhase) {
        case Status.LOADING:
        case Status.REUSING:
          return announcedStopMs;
        case Status.STOPPING:   // only after a stop the client did not send (bye)
          return finishMs;
        case Status.PREPARING_GPU:   // the kernel compile cannot be interrupted: TH-05, as before (protocol 6)
          return timings.stopGraceMs();
        default:   // rendering: the step in progress, then Stop(), which grow with the image (ruling R34)
          return haltMs;
      }
    }

    /**
     * A status that crossed the stop on the pipe came at {@code now}: the deadline becomes the later of the one running
     * and {@code now} + {@code waitMs}. With {@link #lock} held.
     */
    private void atLeast(long now, long waitMs) {
      long candidate = after(now, waitMs);
      if (candidate - stopDeadline > 0) {
        stopDeadline = candidate;
        stopWaitMs = TimeUnit.NANOSECONDS.toMillis(candidate - stopSentNanos);
      }
    }

    /**
     * A {@code status} of this job came at {@code now}: its phase sets the stop's deadline (class comment). A phase
     * this client does not know changes nothing, and nothing changes once {@code finishing} came. With {@link #lock}
     * held.
     */
    void statusCame(Status status, long now) {
      String phase = status.phase();
      if (Status.FINISHING.equals(lastPhase)) {
        return;   // finished work: no later status (none comes, protocol section 3.2) sets a deadline
      }
      switch (phase) {
        case Status.LOADING:
        case Status.REUSING:
          Double within = status.stopWithinS();
          announcedStopMs = within != null && within > 0 && !within.isInfinite()
              ? timings.stopWithinMs(within) : startStopMs;
          if (stopWatched) {   // the stop crossed it: the later of the two deadlines
            atLeast(now, announcedStopMs);
          }
          break;
        case Status.PREPARING_GPU:
        case Status.RENDERING:
          if (stopWatched && !finishWatched) {   // the stop crossed it: the later deadline, as for loading
            atLeast(now, Status.RENDERING.equals(phase) ? haltMs : timings.stopGraceMs());
          }
          break;
        case Status.STOPPING:
          if (stopWatched) {
            stopDeadline = after(now, finishMs);
            stopWaitMs = finishMs;
            finishWatched = true;
          }
          break;
        case Status.FINISHING:
          stopWatched = false;   // never killed: only the process watch (TH-06) stays
          break;
        default:
          return;
      }
      lastPhase = phase;
    }

    @Override
    public void tone(double exposureEv) {
      String line = RendererMessages.toneLine(folder, exposureEv);
      synchronized (lock) {
        if (over || connection == null) {
          return;
        }
        connection.send(line);
      }
    }
  }

  /** The slot kept for one owner's series of jobs ({@link #hold}). */
  private final class Hold implements RendererHold {
    final String owner;
    /** Guarded by {@link #lock}: {@link #release()} was called; the slot is freed now, or when its job ends. */
    boolean released;

    Hold(String owner) {
      this.owner = owner;
    }

    @Override
    public String owner() {
      return owner;
    }

    @Override
    public RenderHandle render(RenderRequest request, JobListener listener)
        throws RendererBusyException, RendererUnavailableException {
      if (request == null || listener == null) {
        throw new NullPointerException("request and listener are required");
      }
      Job reserved = new Job(owner, listener, request, this);
      synchronized (lock) {
        if (released) {
          throw new IllegalStateException("The renderer hold for " + owner + " was released");
        }
        if (closed) {
          throw closedException();
        }
        if (job != null) {   // while the hold has the slot, only its own job can run
          throw new RendererBusyException(owner);
        }
        job = reserved;
      }
      return send(request, reserved);
    }

    @Override
    public void release() {
      boolean freed = false;
      synchronized (lock) {
        if (released) {
          return;
        }
        released = true;
        if ((job == null || job.hold != this) && hold == this) {
          hold = null;
          postBusyChanged();
          freed = true;
        }
      }
      log("The hold for " + owner + " is released" + (freed ? "" : ": the slot is freed when its job ends"));
    }
  }

  /** One renderer process and its three threads. */
  private final class Connection {
    final CompletableFuture<Hello> hello = new CompletableFuture<Hello>();
    final BlockingQueue<String> outbox = new LinkedBlockingQueue<String>();
    final CountDownLatch endLatch = new CountDownLatch(1);
    final long createdNanos = System.nanoTime();
    final Thread watchdog = daemon(this::watch, "watchdog");
    final Thread reader = daemon(this::read, "reader");
    final Thread writer = daemon(this::write, "writer");
    /** The client's command when this process was asked for. Made with {@link #lock} held. */
    private final RendererCommand launched = command;
    /** Guarded by {@link #lock}: the swap lock this process holds until it is gone, or null. */
    private RendererLock.Held guard;
    /** Guarded by {@link #lock}: the watchdog is in {@link #start()}, which then releases {@link #guard} itself. */
    private boolean starting;
    /** Guarded by {@link #lock}: it was told bye; the next use starts another. */
    boolean leaving;
    /** Guarded by {@link #lock}: the re-tones sent to this process and not answered yet, in the order sent. */
    final List<Retone> retones = new ArrayList<Retone>();
    /** Set once, under {@link #lock}, when the process has started. */
    volatile Process process;
    /** Guarded by {@link #lock}: the process is gone (or going); nothing more is read from or sent to it. */
    boolean ended;
    Reason endReason;
    /** Guarded by {@link #lock}: it was killed for not stopping; a running job ends as STOP_TIMEOUT. */
    boolean stopTimedOut;
    /** Guarded by {@link #lock}: it was killed for not finishing its stopped write; the job ends as FINISH_TIMEOUT. */
    boolean finishTimedOut;
    /**
     * Guarded by {@link #lock}: why the client killed the process. It wins over the exit the reader and the watchdog
     * then see, so a hello that never came is reported as such, not as the exit code of the kill.
     */
    Reason killReason;

    /** Queues a line for stdin. Called with {@link #lock} held. */
    void send(String line) {
      if (!ended) {
        outbox.add(line);
      }
    }

    /** Waits until the connection has ended and its end is logged; false if it has not after {@code millis}. */
    boolean awaitEnd(long millis) {
      try {
        return endLatch.await(millis, TimeUnit.MILLISECONDS);
      } catch (InterruptedException interrupted) {
        Thread.currentThread().interrupt();
        return endLatch.getCount() == 0;
      }
    }

    /** The watchdog thread: starts the process, then watches it until the connection ends. */
    private void watch() {
      try {
        if (!start()) {
          return;
        }
        long pollMs = Math.max(10, Math.min(timings.helloTimeoutMs(),
            Math.min(timings.stopGraceMs(), timings.crashDetectMs())) / 20);
        long helloTimeout = TimeUnit.MILLISECONDS.toNanos(timings.helloTimeoutMs());
        for (;;) {
          if (process.waitFor(pollMs, TimeUnit.MILLISECONDS)) {
            // Let the reader take what the process wrote before it exited (a done, then exit 0 after bye).
            reader.join(Math.max(1, timings.crashDetectMs() / 2));
            end(exitReason());
            return;
          }
          Reason overdue = null;
          synchronized (lock) {
            if (ended) {
              return;
            }
            long now = System.nanoTime();
            if (!hello.isDone() && now - createdNanos >= helloTimeout) {
              overdue = noHello();
            } else if (job != null && job.connection == this && job.stopWatched && now - job.stopDeadline >= 0) {
              String within = seconds(job.stopWaitMs);
              if (job.finishWatched) {
                finishTimedOut = true;
                overdue = Reason.of("noDoneAfterStopping",
                    "No done within " + within + " of stopping: the renderer was killed", within);
              } else {
                stopTimedOut = true;
                overdue = Reason.of("noDoneAfterStop",
                    "No done within " + within + " of stop: the renderer was killed", within);
              }
            }
          }
          if (overdue != null) {
            kill(overdue);
            return;
          }
        }
      } catch (Throwable failure) {
        log("The renderer watchdog failed: " + stackTrace(failure));
        kill(clientFailure(failure));
      }
    }

    /** Starts the process and the reader and writer; false if it did not start or the connection ended meanwhile. */
    private boolean start() {
      synchronized (lock) {
        if (ended) {
          return false;
        }
        starting = true;
      }
      Process started = null;
      Reason cannot = null;
      try {
        takeGuard();
        boolean wanted;
        synchronized (lock) {
          wanted = !ended;   // it may have been given up while the lock was waited for
        }
        if (wanted) {
          Files.createDirectories(stderrLog.getParent());
          ProcessBuilder builder = new ProcessBuilder(launched.argv());
          builder.environment().putAll(launched.environment());
          builder.redirectError(ProcessBuilder.Redirect.appendTo(stderrLog.toFile()));
          started = builder.start();
        }
      } catch (IOException | RuntimeException failure) {
        String why = PluginLog.describe(failure);   // a failure with no message is named by its class, never "null"
        cannot = Reason.of("cannotStart", "Cannot start the renderer " + launched.argv().get(0) + ": " + why,
            launched.argv().get(0), why);
      }
      boolean run;
      synchronized (lock) {
        process = started;
        run = started != null && !ended;
      }
      boolean release;
      synchronized (lock) {
        starting = false;
        release = !run || ended;   // ended: end() left the lock to us
      }
      if (release) {
        if (started != null) {
          started.destroyForcibly();
          waitFor(started, timings.crashDetectMs());
        }
        releaseGuard();
        if (cannot != null) {
          end(cannot);
        }
        return false;
      }
      log("Started the renderer: " + launched);
      reader.start();
      writer.start();
      return true;
    }

    /**
     * Takes the shared swap lock for a renderer the plugin may replace (the install folder's); no other folder gets a
     * lock file. A lock that cannot be taken is logged, and the renderer starts without it.
     */
    private void takeGuard() {
      if (!launched.replaceable() || launched.folder() == null) {
        return;
      }
      Path file = RendererLock.of(launched.folder());
      try {
        RendererLock.Held held = RendererLock.shared(file);
        synchronized (lock) {
          guard = held;
        }
      } catch (IOException | RuntimeException failure) {
        log("The renderer starts without " + file + ": " + PluginLog.describe(failure));
      }
    }

    /** Releases the swap lock, once; the process is gone by then. */
    private void releaseGuard() {
      RendererLock.Held held;
      synchronized (lock) {
        held = guard;
        guard = null;
      }
      if (held != null) {
        held.close();
      }
    }

    /** The reader thread: every line of stdout, then the end of output. */
    private void read() {
      try {
        BufferedReader in = new BufferedReader(new InputStreamReader(process.getInputStream(),
            StandardCharsets.UTF_8));
        String line;
        while ((line = in.readLine()) != null) {
          if (!hello.isDone()) {
            readHello(line);
          } else {
            readMessage(line);
          }
        }
      } catch (IOException closedUnderUs) {
        // the process was killed: its output ends here
      } catch (Throwable failure) {
        log("The renderer reader failed: " + stackTrace(failure));
        kill(clientFailure(failure));
        return;
      }
      if (!waitFor(process, Math.max(1, timings.crashDetectMs() / 2))) {
        log("The renderer closed its output but did not exit: killing it");
        process.destroyForcibly();
        waitFor(process, Math.max(1, timings.crashDetectMs() / 2));
      }
      end(exitReason());
    }

    private void readHello(String line) {
      Message message;
      try {
        message = RendererMessages.parse(line);
      } catch (IllegalArgumentException unreadable) {
        log("The renderer's first line: " + line);
        String why = PluginLog.describe(unreadable);
        kill(Reason.of("notProtocol", "The renderer's first line is not a protocol v1 hello: " + why, why));
        return;
      }
      if (message instanceof RendererError) {
        String why = ((RendererError) message).message();
        kill(Reason.of("startError", "The renderer could not start: " + why, why));
      } else if (!(message instanceof Hello)) {
        kill(Reason.of("notHello", "The renderer's first message is not a hello"));
      } else if (((Hello) message).protocol() != PROTOCOL) {
        int speaks = ((Hello) message).protocol();
        kill(Reason.of("wrongProtocol",
            "The renderer speaks protocol " + speaks + "; this plugin needs protocol " + PROTOCOL,
            String.valueOf(speaks), String.valueOf(PROTOCOL)));
      } else {
        Hello received = (Hello) message;
        log("Hello: renderer " + received.renderer() + ", LuxCore " + received.luxcore() + ", "
            + received.devices().size() + " CUDA GPU(s), OptiX " + received.optix() + ", notes " + received.notes());
        hello.complete(received);
      }
    }

    private void readMessage(String line) {
      Message message;
      try {
        message = RendererMessages.parse(line);
      } catch (IllegalArgumentException unreadable) {   // ruling R-T2a: a protocol breach
        log("The renderer wrote a line that is not protocol v1 (" + unreadable.getMessage() + "): " + line);
        kill(Reason.of("lineNotProtocol", "The renderer wrote a line that is not protocol v1"));
        return;
      }
      String note = null;
      synchronized (lock) {
        if (ended) {
          return;
        }
        Job current = job != null && job.connection == this ? job : null;
        if (message instanceof Status) {
          if (current != null) {
            Status status = (Status) message;
            current.sawStatus = true;
            current.statusCame(status, System.nanoTime());
            post(() -> current.listener.status(status));
          }
        } else if (message instanceof Frame) {
          if (current != null) {
            Frame frame = (Frame) message;
            post(() -> current.listener.frame(frame));
          }
        } else if (message instanceof Done) {
          if (current != null) {
            JobOutcome outcome = JobOutcome.ofDone((Done) message);
            endJob(current, outcome);
            note = "Job for " + current.owner + " ended: " + outcome;
          } else {
            note = "Ignored a done with no job";
          }
        } else if (message instanceof RendererError) {
          RendererError error = (RendererError) message;
          if (current != null && (!current.sawStatus || error.endsJob())) {
            JobOutcome outcome = JobOutcome.ofError(error);
            endJob(current, outcome);
            note = "Job for " + current.owner + " ended: " + outcome;
          } else {
            note = "Ignored error " + error.rawCode() + ": " + error.message();
          }
        } else if (message instanceof Toned) {
          Toned toned = (Toned) message;
          Retone waiting = takeRetone(toned.job(), toned.exposureEv());
          if (waiting == null) {
            note = "Ignored a toned nobody waits for: " + toned.job() + " at " + toned.exposureEv() + " EV";
          } else {
            post(() -> waiting.answer.complete(toned));
            if (toned.image() == null) {
              note = "Re-tone of " + toned.job() + " at " + toned.exposureEv() + " EV gave no image: "
                  + toned.message();
            }
          }
        } else if (message instanceof Hello) {
          note = "Ignored a second hello";
        } // an unknown type is ignored (protocol section 8.5)
      }
      if (note != null) {
        log(note);
      }
    }

    /**
     * The re-tone a {@code toned} answers, taken off the list: the oldest waiting for {@code job} with that exposure
     * (the renderer echoes the value asked exactly), else the oldest waiting for {@code job}; null if none waits for
     * it. Matching the exposure first keeps a stray {@code toned} (a running job's {@code tone} that reached the
     * renderer after its {@code done}, so the renderer re-toned the folder) from answering, and shifting, the
     * requests of another value. With {@link #lock} held.
     */
    private Retone takeRetone(Path job, double exposureEv) {
      int oldest = -1;
      for (int i = 0; i < retones.size(); i++) {
        Retone waiting = retones.get(i);
        if (waiting.job.equals(job)) {
          if (waiting.exposureEv == exposureEv) {
            return retones.remove(i);
          }
          if (oldest < 0) {
            oldest = i;
          }
        }
      }
      return oldest >= 0 ? retones.remove(oldest) : null;
    }

    /** The writer thread: the queued lines, as UTF-8 (protocol section 8.1), then stdin closed. */
    private void write() {
      OutputStream stdin = process.getOutputStream();
      try {
        for (;;) {
          String line = outbox.take();
          if (line == END_OF_INPUT) {
            break;
          }
          stdin.write(line.getBytes(StandardCharsets.UTF_8));
          stdin.flush();
        }
      } catch (IOException failure) {
        boolean gone;
        synchronized (lock) {
          gone = ended;
        }
        if (!gone) {
          log("Cannot write to the renderer: " + failure);
          kill(Reason.of("stoppedReading", "The renderer stopped reading its input"));
        }
      } catch (Throwable failure) {
        log("The renderer writer failed: " + stackTrace(failure));
        kill(clientFailure(failure));
      } finally {
        try {
          stdin.close();
        } catch (IOException alreadyGone) {
          // the process is gone
        }
      }
    }

    private Reason exitReason() {
      Integer code = exitCode(process);
      boolean beforeHello = !hello.isDone();
      String before = beforeHello ? " before its hello" : "";
      String suffix = beforeHello ? "BeforeHello" : "";
      return code != null
          ? Reason.of("exited" + suffix, "The renderer exited with code " + code + before, String.valueOf(code))
          : Reason.of("closedOutput" + suffix, "The renderer closed its output" + before);
    }

    /** Kills the process, waits up to TH-06 for it to be gone, and ends the connection. */
    void kill(Reason reason) {
      synchronized (lock) {
        if (killReason == null) {
          killReason = reason;
        }
      }
      Process running = process;
      if (running != null) {
        running.destroyForcibly();
        waitFor(running, timings.crashDetectMs());
      }
      end(reason);
    }

    /**
     * Ends the connection once (later calls do nothing): a pending hello fails with the reason ({@link #killReason}
     * if the client killed the process, else {@code reason}), a running job ends as crashed (or STOP_TIMEOUT, or
     * FINISH_TIMEOUT), the next use starts a new process; a process still alive is killed.
     */
    private void end(Reason reason) {
      Integer exitCode = exitCode(process);
      String note;
      boolean release;
      synchronized (lock) {
        if (ended) {
          return;
        }
        ended = true;
        release = !starting;
        endReason = killReason != null ? killReason : reason;
        note = "The renderer is gone: " + endReason.english();
        outbox.add(END_OF_INPUT);
        hello.completeExceptionally(new RendererUnavailableException(endReason));
        if (!retones.isEmpty()) {
          note += "; " + retones.size() + " re-tone(s) left unanswered";
          RendererUnavailableException gone = new RendererUnavailableException(endReason);
          for (Retone unanswered : retones) {
            post(() -> unanswered.answer.completeExceptionally(gone));
          }
          retones.clear();
        }
        if (job != null && job.connection == this) {
          JobOutcome outcome = finishTimedOut ? JobOutcome.finishTimeout(exitCode)
              : stopTimedOut ? JobOutcome.stopTimeout(exitCode) : JobOutcome.crashed(exitCode);
          note += "; job for " + job.owner + " ended: " + outcome;
          endJob(job, outcome);
        }
      }
      try {
        Process running = process;
        if (running != null && running.isAlive()) {
          running.destroyForcibly();
          waitFor(running, timings.crashDetectMs());
        }
        if (release) {
          releaseGuard();
        }
        log(note);
      } finally {
        endLatch.countDown();   // last: close() waits for it, so it returns after the note is written
      }
    }
  }
}
