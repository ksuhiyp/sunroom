// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.support;

import java.io.BufferedOutputStream;
import java.io.IOException;
import java.io.InterruptedIOException;
import java.nio.ByteBuffer;
import java.nio.channels.SeekableByteChannel;
import java.nio.charset.StandardCharsets;
import java.nio.file.AtomicMoveNotSupportedException;
import java.nio.file.DirectoryStream;
import java.nio.file.Files;
import java.nio.file.InvalidPathException;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.attribute.FileTime;
import java.time.LocalDateTime;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.time.format.DateTimeParseException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.function.UnaryOperator;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;
import sh3dgpu.sidecar.GpuCheck;
import sh3dgpu.sidecar.JobFolders;
import sh3dgpu.sidecar.JsonReader;
import sh3dgpu.sidecar.PluginLog;
import sh3dgpu.sidecar.RendererClient;

/**
 * The support zip a user attaches to a bug report (spec section 9, R7). Nothing is sent anywhere: {@link #write} makes
 * one file the user saves and sends themselves. It holds
 * <ul>
 * <li>{@code about.txt}: the caller's {@code key: value} lines (versions), {@code lastJob:} (the newest marked job
 * folder's name, or {@code none}) and a {@code missing:} line for each part that was to be there and is not;
 * <li>{@code nvidia-smi.txt}: the program's output, or {@code nvidia-smi could not run:} and why;
 * <li>{@code logs/renderer-stderr.log} and {@code logs/plugin.log}, each its last {@link #LOG_TAIL_BYTES};
 * <li>{@code last-job/renderer.log} of the last job;
 * <li>with the scene ticked, {@code last-job/<name>.sh3d_render.json} and the {@code .glb} it names;
 * <li>with the images ticked, {@code last-job/final.png} and {@code last-job/preview.png}.
 * </ul>
 * The user's home folder is replaced by {@code ~} in every {@code .txt}, {@code .log} and {@code .json} entry
 * and the user's name by {@code <user>} ({@link #redact}). A machine with none of the files still gets a zip. The last job is the newest marked job folder of
 * any home or session ({@link JobFolders#newest}) unless {@link Inputs#withLastJob} pins another; the scene's
 * {@code .glb} is the one its JSON names, never a path out of the job folder, and no link is followed to a file.
 *
 * <p>Swing-free and slow ({@code nvidia-smi} may take up to {@link #NVIDIA_SMI_TIMEOUT_MS}, the logs and the scene are
 * megabytes): call {@link #write}, {@link #entries} and {@link #lastJob} off the event thread.
 */
public final class SupportFile {
  /** How much of the end of each {@code .log} goes in: 5 MiB. */
  public static final long LOG_TAIL_BYTES = 5L * 1024 * 1024;
  /** How long {@code nvidia-smi} may run before it is killed. */
  public static final long NVIDIA_SMI_TIMEOUT_MS = GpuCheck.NVIDIA_SMI_TIMEOUT_MS;

  /** A job folder's name: {@code <home>-<yyyyMMdd-HHmmss>}, then {@code -2}, {@code -3}… for another in that second. */
  private static final Pattern JOB_NAME = Pattern.compile("(.+)-(\\d{8}-\\d{6})(?:-\\d+)?");
  private static final DateTimeFormatter JOB_TIME = DateTimeFormatter.ofPattern("yyyyMMdd-HHmmss", Locale.ROOT);
  private static final String HOME_MARK = "~";
  private static final String NAME_MARK = "<user>";
  /** A user name shorter than this is not hidden on its own. */
  private static final int NAME_LETTERS_MIN = 3;
  /** The ways Windows may read a folder's name into a short name ({@link #shortNames}). */
  private static final List<UnaryOperator<String>> SHORT_NAME_READINGS = Arrays.<UnaryOperator<String>>asList(
      name -> name.replaceAll("[^A-Za-z0-9]", ""),
      name -> name.replaceAll("[^\\p{L}\\p{N}]", ""),
      name -> name.replaceAll("[ .]", "").replaceAll("[+,;=\\[\\]]", "_"),
      name -> name.replaceAll("[ .]", "").replaceAll("[+,;=\\[\\]]|[^\\x00-\\x7F]", "_"));
  private static final String JOB_FOLDER = "last-job/";
  private static final String SCENE_SUFFIX = ".sh3d_render.json";
  private static final String GLB_SUFFIX = ".glb";
  /**
   * The schema's pattern for {@code gltf.uri} (a file name beside the JSON, no folder), without what a Windows file
   * name cannot hold: control characters (NUL too) and {@code : * ? " < > |}, so {@code D:x.glb} is no name.
   */
  private static final Pattern GLB_URI = Pattern.compile("[^/\\\\:*?\"<>|\\p{Cntrl}]+\\.glb");
  private static final String ABOUT = "about.txt";
  private static final String NVIDIA_SMI = "nvidia-smi.txt";
  private static final String LOGS = "logs/";
  private static final int NVIDIA_SMI_KEPT_BYTES = 1024 * 1024;
  private static final LinkOption[] NO_FOLLOW = {LinkOption.NOFOLLOW_LINKS};

  private SupportFile() {
  }

  /** What {@code nvidia-smi} says; a fake in the tests. */
  public interface NvidiaSmi {
    /**
     * @return the program's output
     * @throws IOException if it cannot run or does not end in time
     * @throws InterruptedException if the caller is cancelled while it waits
     */
    String run() throws IOException, InterruptedException;
  }

  /** What goes in: where the files are, the user's home to hide, the lines of {@code about.txt}, the optional parts. */
  public static final class Inputs {
    private final Path logsRoot;
    private final Path jobsRoot;
    private final String userHome;
    private final String userName;
    private final Map<String, String> about;
    private final NvidiaSmi nvidiaSmi;
    private final boolean scene;
    private final boolean images;
    /** Whether the last job is pinned to {@link #pinnedJob}; when it is not, each call takes the newest marked job. */
    private final boolean pinned;
    private final Path pinnedJob;

    /**
     * Neither the scene nor the images: add them with {@link #withScene} and {@link #withImages}. The last job is the
     * newest marked job folder at each call, until {@link #withLastJob} pins one.
     *
     * @param logsRoot Sunroom's {@code logs} folder, holding {@code renderer-stderr.log} and {@code plugin.log}
     * @param jobsRoot the jobs folder
     * @param userHome the user's home folder ({@code user.home}), replaced by {@code ~}; null or empty for none
     * @param userName the user's name ({@code user.name}), replaced by {@code <user>} where it stands alone; null or
     *     blank for none
     * @param about the lines of {@code about.txt}, {@code key: value}, in this map's order
     * @param nvidiaSmi what to run for {@code nvidia-smi.txt}: {@link #systemNvidiaSmi()}, or a fake
     */
    public Inputs(Path logsRoot, Path jobsRoot, String userHome, String userName, Map<String, String> about,
        NvidiaSmi nvidiaSmi) {
      this(logsRoot, jobsRoot, userHome, userName, new LinkedHashMap<String, String>(about), nvidiaSmi, false, false, false,
          null);
    }

    private Inputs(Path logsRoot, Path jobsRoot, String userHome, String userName, Map<String, String> about,
        NvidiaSmi nvidiaSmi,
        boolean scene, boolean images, boolean pinned, Path pinnedJob) {
      this.logsRoot = logsRoot;
      this.jobsRoot = jobsRoot;
      this.userHome = userHome;
      this.userName = userName;
      this.about = about;
      this.nvidiaSmi = nvidiaSmi;
      this.scene = scene;
      this.images = images;
      this.pinned = pinned;
      this.pinnedJob = pinnedJob;
    }

    /** These inputs with the last job's scene (its JSON and {@code .glb}, the home's geometry) added or not. */
    public Inputs withScene(boolean add) {
      return new Inputs(logsRoot, jobsRoot, userHome, userName, about, nvidiaSmi, add, images, pinned, pinnedJob);
    }

    /** These inputs with the last job's two images added or not. */
    public Inputs withImages(boolean add) {
      return new Inputs(logsRoot, jobsRoot, userHome, userName, about, nvidiaSmi, scene, add, pinned, pinnedJob);
    }

    /** These inputs with other lines in {@code about.txt}: {@code key: value}, in {@code lines}' order. */
    public Inputs withAbout(Map<String, String> lines) {
      return new Inputs(logsRoot, jobsRoot, userHome, userName, new LinkedHashMap<String, String>(lines), nvidiaSmi, scene,
          images, pinned, pinnedJob);
    }

    /**
     * These inputs with the last job pinned to {@code job}: {@link SupportFile#write}, {@link SupportFile#entries} and
     * {@link SupportFile#lastJob} then take that folder's files and name it, however many newer jobs have begun since
     * (a window that named a job and asked to write the zip must not take another). Null pins "no job". The newest
     * job as it is now stays {@link SupportFile#newestJob}'s to find.
     */
    public Inputs withLastJob(Path job) {
      return new Inputs(logsRoot, jobsRoot, userHome, userName, about, nvidiaSmi, scene, images, true, job);
    }
  }

  /**
   * The newest marked job folder of {@code inputs}' jobs folder as it is now ({@link JobFolders#newest}), or null: what
   * an unpinned {@link Inputs} takes as the last job, and what a window compares with the job it named before it
   * writes. The pin is not looked at. Reads the jobs folder: off the event thread.
   */
  public static Path newestJob(Inputs inputs) {
    return JobFolders.newest(inputs.jobsRoot);
  }

  /** The job folder the zip takes its last-job files from: the pinned one, else the newest; null when none. */
  private static Path jobOf(Inputs inputs) {
    return inputs.pinned ? inputs.pinnedJob : newestJob(inputs);
  }

  /** The last job as the window names it: its home and the time it began. */
  public static final class LastJob {
    private final String home;
    private final LocalDateTime time;

    public LastJob(String home, LocalDateTime time) {
      this.home = home;
      this.time = time;
    }

    /** The home's name as the job folder spells it (a name with a character a folder cannot hold has {@code _}). */
    public String home() {
      return home;
    }

    /**
     * When the job began, in the time of the machine that ran it; null when the folder's name has no time and its
     * marker's cannot be read (the folder went between listing and reading).
     */
    public LocalDateTime time() {
      return time;
    }
  }

  /**
   * The last job of {@code inputs}, the one {@link #write} takes its files from, or null when there is none: its home
   * and the time it began, read from its folder's name ({@code <home>-<yyyyMMdd-HHmmss>}, then {@code -2}… for a
   * second job in one second) or, for a folder called something else (renamed by hand, or a stamp that is no date), its
   * name as the home and its marker's time, or no time when that cannot be read. Never fails for a job whose time is
   * unreadable: the line then names the home alone. Reads the jobs folder: call it off the event thread, as
   * {@link #entries}.
   */
  public static LastJob lastJob(Inputs inputs) {
    Path job = jobOf(inputs);
    if (job == null) {
      return null;
    }
    String name = job.getFileName().toString();
    Matcher parts = JOB_NAME.matcher(name);
    if (parts.matches()) {
      try {
        return new LastJob(parts.group(1), LocalDateTime.parse(parts.group(2), JOB_TIME));
      } catch (DateTimeParseException noDate) {
        // 20261399-100000: the marker's time then
      }
    }
    try {
      FileTime marked = Files.getLastModifiedTime(job.resolve(JobFolders.MARKER), NO_FOLLOW);
      return new LastJob(name, LocalDateTime.ofInstant(marked.toInstant(), ZoneId.systemDefault()));
    } catch (IOException | RuntimeException unreadable) {
      return new LastJob(name, null);   // the folder's name is still the job's own
    }
  }

  /**
   * Runs {@code nvidia-smi} with no arguments. It is killed {@link #NVIDIA_SMI_TIMEOUT_MS} after it starts (the call
   * then fails), and its output is read as it comes, so it never blocks on a full pipe.
   */
  public static NvidiaSmi systemNvidiaSmi() {
    return process(Collections.singletonList("nvidia-smi"), NVIDIA_SMI_TIMEOUT_MS);
  }

  /**
   * A run of {@code command}: its output (standard error too, at most 1 MiB of it kept) and, when it ends with a code
   * other than 0, an {@code exit code:} line. Killed {@code timeoutMs} after it starts.
   */
  static NvidiaSmi process(List<String> command, long timeoutMs) {
    return () -> {
      GpuCheck.Output output = GpuCheck.runProcess(command, timeoutMs, NVIDIA_SMI_KEPT_BYTES);
      String text = output.text();
      int exit = output.exitCode();
      if (exit == 0) {
        return text;
      }
      return (text.isEmpty() || text.endsWith("\n") ? text : text + "\n") + "exit code: " + exit + "\n";
    };
  }

  /**
   * The names of the entries {@link #write} would make for these inputs, in the zip's order: for the window's list.
   * Looks at the files (and reads the scene's JSON for the {@code .glb}'s name) but does not run {@code nvidia-smi}.
   */
  public static List<String> entries(Inputs inputs) {
    List<String> names = new ArrayList<String>(Arrays.asList(ABOUT, NVIDIA_SMI));
    names.addAll(plan(inputs).files.keySet());
    return names;
  }

  /**
   * Writes the support zip to {@code zip}: into a temp file beside it, moved into place when whole, so a failure leaves
   * no partial zip (an earlier file at {@code zip} stays) and no temp file, whatever the failure (an {@link Error} such
   * as running out of memory included). A part that cannot be read (a log another program holds) is left out and named
   * by a {@code missing:} line; {@code nvidia-smi} failing is said in its entry.
   *
   * @throws InterruptedIOException if the thread is interrupted while {@code nvidia-smi} runs (the flag is set again)
   * @throws IOException if the zip cannot be written, or a scene or image part cannot be copied
   */
  public static void write(Path zip, Inputs inputs) throws IOException {
    write(zip, inputs, SupportFile::move);
  }

  /** Puts the finished temp file at the zip's place; {@link #move}, or a test's. */
  interface Mover {
    void move(Path temp, Path zip) throws IOException;
  }

  static void write(Path zip, Inputs inputs, Mover mover) throws IOException {
    Plan plan = plan(inputs);
    String smi = nvidiaSmiText(inputs.nvidiaSmi);
    Map<String, byte[]> texts = new LinkedHashMap<String, byte[]>();
    for (Map.Entry<String, Path> part : plan.files.entrySet()) {
      if (isText(part.getKey())) {
        try {
          texts.put(part.getKey(), redactedBytes(part.getKey(), part.getValue(), inputs.userHome,
              inputs.userName));
        } catch (IOException | RuntimeException unreadable) {
          plan.missing.add(part.getKey() + " (" + PluginLog.describe(unreadable) + ")");
        }
      }
    }
    Path folder = zip.toAbsolutePath().getParent();
    Path temp = Files.createTempFile(folder, "support-", ".tmp");
    boolean moved = false;
    try {
      try (ZipOutputStream out = new ZipOutputStream(new BufferedOutputStream(Files.newOutputStream(temp)),
          StandardCharsets.UTF_8)) {
        putText(out, ABOUT, about(inputs, plan), inputs.userHome, inputs.userName);
        putText(out, NVIDIA_SMI, smi, inputs.userHome, inputs.userName);
        for (Map.Entry<String, Path> part : plan.files.entrySet()) {
          String name = part.getKey();
          if (!isText(name)) {
            out.putNextEntry(new ZipEntry(name));
            Files.copy(part.getValue(), out);
            out.closeEntry();
          } else if (texts.containsKey(name)) {
            putBytes(out, name, texts.get(name));
          }
        }
      }
      mover.move(temp, zip);
      moved = true;
    } finally {
      if (!moved) {   // any Throwable: an Error must not leave support-*.tmp in the user's folder either
        try {
          Files.deleteIfExists(temp);
        } catch (IOException | RuntimeException ignored) {
          // the write's failure is the one to report
        }
      }
    }
  }

  /**
   * {@code text} with the user's home folder replaced by {@code ~}, and then the user's name, where it stands alone, by
   * {@code <user>}; in any case.
   *
   * <p>The home is found with {@code \}, {@code /}, JSON's {@code \\} or a URL's {@code %5C} or {@code %2F} between the
   * folder names; with its drive as {@code C:}, {@code C%3A}, WSL's {@code /mnt/c} or left out; with a space as
   * {@code %20} or {@code +} and other characters percent-encoded or JSON-escaped; and with its last folder as a
   * Windows 8.3 short name ({@code JHNSMI~1}). The hashed short names Windows makes after many collisions
   * ({@code JH1A2B~1}) cannot be derived from the name and stay. A folder whose name only starts like the home's
   * ({@code C:\Users\Alice} for the home {@code C:\Users\Al}) is another folder and stays. A null, empty or root
   * {@code userHome} hides nothing.
   *
   * <p>The name is hidden only as a whole word (no letter or digit beside it, a JSON or URL escape aside), and only when
   * it has {@link #NAME_LETTERS_MIN} characters or more: a shorter one is part of too much else. A null or blank
   * {@code userName} hides nothing.
   */
  public static String redact(String text, String userHome, String userName) {
    Pattern home = homePattern(userHome);
    String hidden = home == null ? text : home.matcher(text).replaceAll(Matcher.quoteReplacement(HOME_MARK));
    Pattern name = namePattern(userName);
    return name == null ? hidden : name.matcher(hidden).replaceAll(Matcher.quoteReplacement(NAME_MARK));
  }

  private static Pattern homePattern(String userHome) {
    if (userHome == null) {
      return null;
    }
    String home = userHome.trim();
    List<String> folders = new ArrayList<String>();
    for (String name : home.split("[\\\\/]+")) {
      if (!name.isEmpty()) {
        folders.add(name);
      }
    }
    if (folders.isEmpty()) {
      return null;
    }
    // A match starts nowhere inside a run of slashes, and the repeat is bounded: Java's regex recurses once for each
    // repeat of a group, so an unbounded one overflows the stack on a broken log's long run.
    String separator = "(?>[\\\\/]++|%5C|%2F){1,8}";
    String leading = "(?<![\\\\/])" + separator;
    StringBuilder regex = new StringBuilder();
    int first = 0;
    if (folders.size() > 1 && folders.get(0).matches("[A-Za-z]:")) {
      String drive = folders.get(0).substring(0, 1);
      regex.append("(?:").append(leading).append("mnt").append(separator).append(drive).append(separator)
          .append('|').append(drive).append("(?::|%3A)").append(separator)
          .append('|').append(leading).append(')');
      first = 1;
    } else if (home.startsWith("\\") || home.startsWith("/")) {
      regex.append(leading);
    }
    for (int i = first; i < folders.size(); i++) {
      if (i > first) {
        regex.append(separator);
      }
      if (i < folders.size() - 1) {
        regex.append(spellings(folders.get(i)));
      } else {
        regex.append("(?:").append(spellings(folders.get(i)));
        for (String shortName : shortNames(folders.get(i))) {
          regex.append('|').append(shortName);
        }
        regex.append(')');
      }
    }
    regex.append("(?![\\p{L}\\p{N}_-])"); // not the first letters of another folder's name
    return Pattern.compile(regex.toString(), Pattern.CASE_INSENSITIVE | Pattern.UNICODE_CASE);
  }

  private static Pattern namePattern(String userName) {
    if (userName == null) {
      return null;
    }
    String name = userName.trim();
    if (name.codePointCount(0, name.length()) < NAME_LETTERS_MIN) {
      return null;
    }
    // Before it: no letter or digit, unless they end an escape (\n, %5C).
    return Pattern.compile("(?:(?<![\\p{L}\\p{N}])|(?<=\\\\[bfnrt])|(?<=%[0-9A-F]{2}))" + spellings(name)
        + "(?![\\p{L}\\p{N}])", Pattern.CASE_INSENSITIVE | Pattern.UNICODE_CASE);
  }

  /**
   * A regex for {@code name} as a text may write it: each character as itself, percent-encoded (its UTF-8 bytes) or
   * JSON-escaped, and a space also as {@code +}. For a case-insensitive pattern, which does not reach inside an encoded
   * form, so both cases of a letter are listed.
   */
  private static String spellings(String name) {
    StringBuilder regex = new StringBuilder();
    for (int at = 0; at < name.length(); at += Character.charCount(name.codePointAt(at))) {
      int code = name.codePointAt(at);
      if (code < 128 && Character.isLetterOrDigit(code)) {
        regex.append((char) code);
        continue;
      }
      Set<String> forms = new LinkedHashSet<String>();
      for (int cased : new int[] {code, Character.toLowerCase(code), Character.toUpperCase(code)}) {
        String character = new String(Character.toChars(cased));
        forms.add(Pattern.quote(character));
        StringBuilder percent = new StringBuilder();
        for (byte b : character.getBytes(StandardCharsets.UTF_8)) {
          percent.append(String.format(Locale.ROOT, "%%%02X", b & 0xFF));
        }
        forms.add(percent.toString());
        StringBuilder json = new StringBuilder();
        for (char unit : character.toCharArray()) {
          // The whole run of backslashes, or none of it when the separator before has taken it; never from inside the run.
          json.append(String.format(Locale.ROOT, "(?:(?<!\\\\)\\\\++|(?<=\\\\))u%04x", (int) unit));
        }
        forms.add(json.toString());
      }
      if (code == ' ') {
        forms.add("\\+");
      }
      regex.append("(?:").append(String.join("|", forms)).append(')');
    }
    return regex.toString();
  }

  /**
   * Regexes for the 8.3 short names Windows may give the folder {@code name}: its first six characters, then {@code ~}
   * and a digit. Which characters count depends on the volume and its OEM code page, so each reading is listed: ASCII
   * letters and digits only; any letter or digit; the other characters kept, with {@code _} for those a short name
   * cannot hold, among them or not a letter that is not ASCII. A name with a dot also gives the form with an extension
   * ({@code JOHN~1.SMI}).
   */
  private static Set<String> shortNames(String name) {
    Set<String> names = new LinkedHashSet<String>();
    int dot = name.lastIndexOf('.');
    for (UnaryOperator<String> reading : SHORT_NAME_READINGS) {
      addShortName(names, reading.apply(name), "");
      if (dot > 0) {
        addShortName(names, reading.apply(name.substring(0, dot)), reading.apply(name.substring(dot + 1)));
      }
    }
    return names;
  }

  private static void addShortName(Set<String> names, String stem, String extension) {
    if (!stem.isEmpty()) {
      names.add(spellings(firstCharacters(stem, 6)) + "~[1-9]"
          + (extension.isEmpty() ? "" : "\\." + spellings(firstCharacters(extension, 3))));
    }
  }

  private static String firstCharacters(String text, int count) {
    int length = Math.min(count, text.codePointCount(0, text.length()));
    return text.substring(0, text.offsetByCodePoints(0, length));
  }

  // ---- what goes in ----

  /** The parts that are there, by entry name in the zip's order, and the names of those that are not. */
  private static final class Plan {
    final Path lastJob;
    final Map<String, Path> files = new LinkedHashMap<String, Path>();
    final List<String> missing = new ArrayList<String>();

    Plan(Path lastJob) {
      this.lastJob = lastJob;
    }

    void add(String name, Path file) {
      if (file != null && Files.isRegularFile(file, NO_FOLLOW)) {
        files.put(name, file);
      } else {
        missing.add(name);
      }
    }
  }

  private static Plan plan(Inputs inputs) {
    Plan plan = new Plan(jobOf(inputs));
    Path job = plan.lastJob;
    plan.add(LOGS + RendererClient.LOG_NAME, inputs.logsRoot.resolve(RendererClient.LOG_NAME));
    plan.add(LOGS + PluginLog.FILE_NAME, inputs.logsRoot.resolve(PluginLog.FILE_NAME));
    plan.add(JOB_FOLDER + "renderer.log", job == null ? null : job.resolve("renderer.log"));
    if (inputs.scene) {
      addScene(plan);
    }
    if (inputs.images) {
      for (String image : new String[] {"final.png", "preview.png"}) {
        plan.add(JOB_FOLDER + image, job == null ? null : job.resolve(image));
      }
    }
    return plan;
  }

  private static void addScene(Plan plan) {
    Path json = plan.lastJob == null ? null : sceneJson(plan.lastJob);
    if (json == null) {
      plan.missing.add(JOB_FOLDER + "*" + SCENE_SUFFIX);
      plan.missing.add(JOB_FOLDER + "*" + GLB_SUFFIX);
      return;
    }
    plan.add(JOB_FOLDER + json.getFileName(), json);
    String glb = glbNamedBy(json);
    Path glbFile = glb == null ? null : inside(plan.lastJob, glb);
    if (glbFile == null) {
      plan.missing.add(JOB_FOLDER + "*" + GLB_SUFFIX);
    } else {
      plan.add(JOB_FOLDER + glb, glbFile);
    }
  }

  /**
   * {@code name} in {@code folder}, or null when it is not a plain file name there: a name the system's paths refuse,
   * or one that resolves elsewhere (on Windows {@code D:x.glb} is in drive D's current folder, not in {@code folder}).
   */
  private static Path inside(Path folder, String name) {
    try {
      Path file = folder.resolve(name);
      Path fileName = file.getFileName();
      return fileName != null && name.equals(fileName.toString()) && folder.equals(file.getParent()) ? file : null;
    } catch (InvalidPathException invalid) {
      return null;
    }
  }

  /** The scene package's JSON in {@code job} (the first by name when there are several), or null. */
  private static Path sceneJson(Path job) {
    List<Path> found = new ArrayList<Path>();
    try (DirectoryStream<Path> files = Files.newDirectoryStream(job, "*" + SCENE_SUFFIX)) {
      for (Path file : files) {
        if (Files.isRegularFile(file, NO_FOLLOW)) {
          found.add(file);
        }
      }
    } catch (IOException | RuntimeException unreadable) {
      return null;
    }
    Collections.sort(found);
    return found.isEmpty() ? null : found.get(0);
  }

  /** The file name in the JSON's {@code gltf.uri}, or null when it is unreadable or names anything but a file name. */
  private static String glbNamedBy(Path json) {
    try {
      Object document = JsonReader.parse(new String(Files.readAllBytes(json), StandardCharsets.UTF_8));
      Object gltf = document instanceof Map ? ((Map<?, ?>) document).get("gltf") : null;
      Object uri = gltf instanceof Map ? ((Map<?, ?>) gltf).get("uri") : null;
      return uri instanceof String && GLB_URI.matcher((String) uri).matches() ? (String) uri : null;
    } catch (IOException | RuntimeException unreadable) {
      return null;
    }
  }

  private static String about(Inputs inputs, Plan plan) {
    StringBuilder text = new StringBuilder();
    for (Map.Entry<String, String> line : inputs.about.entrySet()) {
      text.append(line.getKey()).append(": ").append(line.getValue()).append('\n');
    }
    text.append("lastJob: ").append(plan.lastJob == null ? "none" : plan.lastJob.getFileName()).append('\n');
    for (String part : plan.missing) {
      text.append("missing: ").append(part).append('\n');
    }
    return text.toString();
  }

  private static String nvidiaSmiText(NvidiaSmi nvidiaSmi) throws InterruptedIOException {
    try {
      return nvidiaSmi.run();
    } catch (InterruptedException cancelled) {
      Thread.currentThread().interrupt();
      InterruptedIOException stop = new InterruptedIOException("cancelled while nvidia-smi ran");
      stop.initCause(cancelled);
      throw stop;
    } catch (IOException | RuntimeException failure) {
      return "nvidia-smi could not run: " + PluginLog.describe(failure);
    }
  }

  // ---- reading and writing the parts ----

  private static boolean isText(String entry) {
    return entry.endsWith(".txt") || entry.endsWith(".log") || entry.endsWith(".json");
  }

  /** A text part, redacted; a {@code .log} only by its last {@link #LOG_TAIL_BYTES}. */
  private static byte[] redactedBytes(String entry, Path file, String userHome,
      String userName) throws IOException {
    byte[] bytes = entry.endsWith(".log") ? tail(file) : Files.readAllBytes(file);
    return redact(new String(bytes, StandardCharsets.UTF_8), userHome, userName).getBytes(StandardCharsets.UTF_8);
  }

  /**
   * The last {@link #LOG_TAIL_BYTES} of {@code file}; when that cuts a UTF-8 character, its leftover bytes are
   * dropped, so the tail starts on a whole one.
   */
  private static byte[] tail(Path file) throws IOException {
    try (SeekableByteChannel channel = Files.newByteChannel(file)) {
      long size = channel.size();
      long start = Math.max(0, size - LOG_TAIL_BYTES);
      channel.position(start);
      ByteBuffer buffer = ByteBuffer.allocate((int) (size - start));
      while (buffer.hasRemaining() && channel.read(buffer) >= 0) {
        // a log another program is writing may end sooner than its size said
      }
      byte[] bytes = Arrays.copyOf(buffer.array(), buffer.position());
      int skip = 0;
      while (start > 0 && skip < 3 && skip < bytes.length && (bytes[skip] & 0xC0) == 0x80) {
        skip++;
      }
      return skip == 0 ? bytes : Arrays.copyOfRange(bytes, skip, bytes.length);
    }
  }

  private static void putText(ZipOutputStream out, String name, String text, String userHome, String userName)
      throws IOException {
    putBytes(out, name, redact(text, userHome, userName).getBytes(StandardCharsets.UTF_8));
  }

  private static void putBytes(ZipOutputStream out, String name, byte[] bytes) throws IOException {
    out.putNextEntry(new ZipEntry(name));
    out.write(bytes);
    out.closeEntry();
  }

  private static void move(Path temp, Path zip) throws IOException {
    try {
      Files.move(temp, zip, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
    } catch (AtomicMoveNotSupportedException notAtomic) {
      Files.move(temp, zip, StandardCopyOption.REPLACE_EXISTING);
    }
  }
}
