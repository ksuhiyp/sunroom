// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.NoSuchFileException;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import java.util.concurrent.TimeUnit;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Whether this PC can run the renderer, asked of {@code nvidia-smi} before any download (AC-04-2, spec section 5.2):
 * an NVIDIA GPU whose driver is at or above the renderer pin's floor, none, a driver below the floor, or no answer.
 * The first GPU is the renderer's. Swing-free and slow ({@code nvidia-smi} may take up to
 * {@link #NVIDIA_SMI_TIMEOUT_MS}): call {@link #check} off the event thread.
 */
public final class GpuCheck {
  /** How long {@code nvidia-smi} may run before it is killed. */
  public static final long NVIDIA_SMI_TIMEOUT_MS = 10_000;

  private static final int KEPT_BYTES = 1024 * 1024;
  private static final List<String> QUERY = Arrays.asList(
      "--query-gpu=name,driver_version,memory.total", "--format=csv,noheader,nounits");
  /** nvidia-smi's exit codes for "no device found" and "the driver is not loaded". */
  private static final int EXIT_NOT_FOUND = 6;
  private static final int EXIT_DRIVER_NOT_LOADED = 9;
  private static final String NO_DRIVER = "no NVIDIA driver";
  private static final Pattern VERSION = Pattern.compile("[0-9]+(\\.[0-9]+)*");
  /** The driver's line of {@code /proc/driver/nvidia/version}, of the closed kernel module or the open one. */
  private static final Pattern PROC_DRIVER = Pattern.compile(
      "NVRM version:[^\\n]*?Kernel Module[^\\n]*?\\s([0-9]+(?:\\.[0-9]+)+)(?=\\s|$)");

  /** Runs a program. */
  public interface Runner {
    /**
     * @throws Timeout if the program did not end within {@code timeoutMs}
     * @throws IOException if it could not start
     */
    Output run(List<String> argv, long timeoutMs) throws IOException, InterruptedException;
  }

  /** How a program ended: its exit code and what it wrote (standard error too). */
  public static final class Output {
    private final int exitCode;
    private final String text;

    public Output(int exitCode, String text) {
      this.exitCode = exitCode;
      this.text = text;
    }

    public int exitCode() {
      return exitCode;
    }

    public String text() {
      return text;
    }
  }

  /** A program that did not end in time and was killed. */
  public static final class Timeout extends IOException {
    private static final long serialVersionUID = 1L;

    public Timeout(String message) {
      super(message);
    }
  }

  public enum Kind {
    OK,
    /** No NVIDIA driver, or none that sees a GPU. */
    NO_GPU,
    DRIVER_TOO_OLD,
    /** The check could not run to an answer; the renderer's hello decides. */
    UNKNOWN
  }

  /** What the check found. */
  public static final class Result {
    private final Kind kind;
    private final String gpuName;
    private final String driver;
    private final Integer memoryMB;
    private final String floor;
    private final String detail;

    private Result(Kind kind, String gpuName, String driver, Integer memoryMB, String floor, String detail) {
      this.kind = kind;
      this.gpuName = gpuName;
      this.driver = driver;
      this.memoryMB = memoryMB;
      this.floor = floor;
      this.detail = detail;
    }

    public Kind kind() {
      return kind;
    }

    /** Null when unknown. */
    public String gpuName() {
      return gpuName;
    }

    /** Null when unknown. */
    public String driver() {
      return driver;
    }

    /** Null when unknown. */
    public Integer memoryMB() {
      return memoryMB;
    }

    /** The oldest driver the renderer runs on, as given. */
    public String floor() {
      return floor;
    }

    /** nvidia-smi's first line, or why it could not run. */
    public String detail() {
      return detail;
    }
  }

  private final Runner runner;
  private final Platform platform;
  private final Map<String, String> env;
  private final Path procVersion;

  public GpuCheck(Runner runner, Platform platform, Map<String, String> env, Path procVersion) {
    this.runner = runner;
    this.platform = platform;
    this.env = env;
    this.procVersion = procVersion;
  }

  /** The check of this PC. */
  public static GpuCheck system() {
    return new GpuCheck((argv, timeoutMs) -> runProcess(argv, timeoutMs, KEPT_BYTES), Platform.current(),
        System.getenv(), Paths.get("/proc/driver/nvidia/version"));
  }

  /**
   * Asks {@code nvidia-smi} for the GPUs: on Windows the one in System32, then the one on {@code PATH}; elsewhere the
   * one on {@code PATH}, then the driver's version alone from {@code /proc}.
   *
   * @param floor the oldest driver the renderer runs on, dotted numbers
   */
  public Result check(String floor) {
    List<String> programs = new ArrayList<String>();
    if (platform == Platform.WINDOWS_X64) {
      String root = systemRoot();
      if (root != null) {
        programs.add(root + "\\System32\\nvidia-smi.exe");
      }
    }
    programs.add("nvidia-smi");
    for (String program : programs) {
      List<String> argv = new ArrayList<String>();
      argv.add(program);
      argv.addAll(QUERY);
      try {
        Output output = runner.run(argv, NVIDIA_SMI_TIMEOUT_MS);
        return fromSmi(output.exitCode(), output.text(), floor);
      } catch (Timeout timeout) {
        return unknown(floor, timeout.getMessage());
      } catch (IOException notStarted) {
        // the next one
      } catch (InterruptedException interrupted) {
        Thread.currentThread().interrupt();
        return unknown(floor, "interrupted");
      }
    }
    return platform == Platform.WINDOWS_X64 ? noGpu(floor, NO_DRIVER) : fromProc(floor);
  }

  /** What a run of {@code nvidia-smi} with the query of {@link #check} says. */
  public static Result fromSmi(int exitCode, String text, String floor) {
    String line = firstLine(text);
    if (exitCode == EXIT_NOT_FOUND || exitCode == EXIT_DRIVER_NOT_LOADED || text.contains("No devices were found")
        || text.contains("couldn't communicate with the NVIDIA driver")) {
      return noGpu(floor, line);
    }
    String[] fields = line.split(",", -1);
    if (exitCode != 0 || fields.length != 3 || !VERSION.matcher(fields[1].trim()).matches()) {
      return unknown(floor, line.isEmpty() ? "nvidia-smi exit code " + exitCode : line);
    }
    Integer memoryMB = null;
    try {
      memoryMB = Integer.valueOf(fields[2].trim());
    } catch (NumberFormatException notReported) {
      // the driver decides without it
    }
    return judged(fields[0].trim(), fields[1].trim(), memoryMB, floor, line);
  }

  /** The driver's version in the text of {@code /proc/driver/nvidia/version}, or null. */
  public static String driverFromProc(String text) {
    Matcher matcher = PROC_DRIVER.matcher(text);
    return matcher.find() ? matcher.group(1) : null;
  }

  /**
   * Runs {@code argv}: its standard output and error together, read as they come so that it never blocks on a full
   * pipe, at most {@code keptBytes} of them kept (UTF-8).
   *
   * @throws Timeout if it did not end within {@code timeoutMs}; it is killed
   * @throws IOException if it could not start
   */
  public static Output runProcess(List<String> argv, long timeoutMs, int keptBytes)
      throws IOException, InterruptedException {
    Process process = new ProcessBuilder(argv).redirectErrorStream(true).start();
    ByteArrayOutputStream output = new ByteArrayOutputStream();
    Thread drain = new Thread(() -> drain(process.getInputStream(), output, keptBytes), "Sunroom: " + argv.get(0));
    drain.setDaemon(true);
    drain.start();
    try {
      if (!process.waitFor(timeoutMs, TimeUnit.MILLISECONDS)) {
        throw new Timeout(argv.get(0) + " did not finish within " + timeoutMs + " ms");
      }
      drain.join(2000);
    } finally {
      process.destroyForcibly(); // a no-op once it has ended
    }
    synchronized (output) {
      return new Output(process.exitValue(), new String(output.toByteArray(), StandardCharsets.UTF_8));
    }
  }

  private static void drain(InputStream in, ByteArrayOutputStream kept, int keptBytes) {
    byte[] buffer = new byte[8192];
    try {
      for (int n = in.read(buffer); n >= 0; n = in.read(buffer)) {
        synchronized (kept) {
          kept.write(buffer, 0, Math.min(n, Math.max(0, keptBytes - kept.size())));
        }
      }
    } catch (IOException closedWithTheProcess) {
      // what was read stands
    }
  }

  /** {@code SystemRoot} of the environment, whose names Windows takes in any case; null when not set. */
  private String systemRoot() {
    for (Map.Entry<String, String> variable : env.entrySet()) {
      if (variable.getKey().equalsIgnoreCase("SystemRoot")) {
        return variable.getValue();
      }
    }
    return null;
  }

  private Result fromProc(String floor) {
    String text;
    try {
      // ISO-8859-1 reads any byte; what is looked for is ASCII
      text = new String(Files.readAllBytes(procVersion), StandardCharsets.ISO_8859_1);
    } catch (NoSuchFileException noDriver) {
      return noGpu(floor, NO_DRIVER);
    } catch (IOException unreadable) {
      return unknown(floor, unreadable.toString());
    }
    String driver = driverFromProc(text);
    return driver == null ? unknown(floor, firstLine(text)) : judged(null, driver, null, floor, firstLine(text));
  }

  private static Result judged(String gpuName, String driver, Integer memoryMB, String floor, String detail) {
    Kind kind = RendererVersion.atLeast(driver, floor) ? Kind.OK : Kind.DRIVER_TOO_OLD;
    return new Result(kind, gpuName, driver, memoryMB, floor, detail);
  }

  private static Result noGpu(String floor, String detail) {
    return new Result(Kind.NO_GPU, null, null, null, floor, detail);
  }

  private static Result unknown(String floor, String detail) {
    return new Result(Kind.UNKNOWN, null, null, null, floor, detail);
  }

  /** The first line that is not blank, trimmed; empty when there is none. */
  private static String firstLine(String text) {
    for (String line : text.split("\n")) {
      if (!line.trim().isEmpty()) {
        return line.trim();
      }
    }
    return "";
  }
}
