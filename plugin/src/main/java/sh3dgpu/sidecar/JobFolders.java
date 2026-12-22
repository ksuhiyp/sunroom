// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import java.io.IOException;
import java.nio.file.DirectoryStream;
import java.nio.file.FileVisitResult;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.SimpleFileVisitor;
import java.nio.file.attribute.BasicFileAttributes;
import java.nio.file.attribute.FileTime;
import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashSet;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * GPU Photo's job folders in {@code <Sunroom>/jobs} (plan ruling "Job folders", spec section 9 call 2). Each job gets
 * a new folder {@code <home>-<yyyyMMdd-HHmmss>} ({@link SunroomFolders#createUniqueFolder}) holding the marker file
 * {@value #MARKER}; {@link #prune()} keeps the {@code keep} newest marked folders and deletes the others. Folders
 * without the marker ({@code m2-*}, {@code ac-09-2}, anything the user put there) are never touched.
 *
 * <p>A folder an open window still shows is held ({@link #hold}): {@link #prune()} neither deletes nor counts it.
 * The holds are one set for the SH3D session, shared by every instance, and may be changed from any thread.
 */
public final class JobFolders {
  /** The file that makes a folder a GPU Photo job, written when the folder is created. */
  public static final String MARKER = ".sunroom-job";

  private static final LinkOption[] NO_FOLLOW = {LinkOption.NOFOLLOW_LINKS};
  /** The folder each holder holds, absolute and normalized; guarded by itself. */
  private static final Map<Object, Path> HELD = new IdentityHashMap<Object, Path>();
  /**
   * Newest first: by the marker's last-modified time (ruling R-P4: names start with different homes, so name order
   * is not age order), then by folder name, a later name being newer ({@code -2} for a second job in one second).
   */
  private static final Comparator<Job> NEWEST_FIRST = (a, b) -> {
    int byTime = b.markerTime.compareTo(a.markerTime);
    return byTime != 0 ? byTime : b.folder.getFileName().toString().compareTo(a.folder.getFileName().toString());
  };

  private final Path jobsRoot;
  private final int keep;

  /**
   * @param jobsRoot where the job folders go ({@link SunroomFolders#jobsRoot}); created by the first {@link #create}
   * @param keep how many marked folders {@link #prune()} keeps ({@code client.keepJobs} of config/tunables.json)
   * @throws IllegalArgumentException if {@code keep} is negative
   */
  public JobFolders(Path jobsRoot, int keep) {
    if (jobsRoot == null) {
      throw new NullPointerException("jobsRoot");
    }
    if (keep < 0) {
      throw new IllegalArgumentException("keep " + keep + " is negative");
    }
    this.jobsRoot = jobsRoot;
    this.keep = keep;
  }

  /** Where the job folders go. */
  public Path jobsRoot() {
    return jobsRoot;
  }

  /**
   * Creates a new job folder, the jobs folder first if missing, and marks it.
   *
   * @param home the home's name, or null for a home never saved (the folder is then called {@code home-…})
   * @throws IOException if a folder or the marker cannot be written; no unmarked folder is left behind
   */
  public Path create(String home, LocalDateTime now) throws IOException {
    Files.createDirectories(jobsRoot);
    Path folder = SunroomFolders.createUniqueFolder(jobsRoot, home, now);
    try {
      Files.createFile(folder.resolve(MARKER));
    } catch (IOException | RuntimeException failure) {
      try {
        Files.deleteIfExists(folder);
      } catch (IOException | RuntimeException ignored) {
        // the marker's failure is the one to report
      }
      throw failure;
    }
    return folder;
  }

  /**
   * Keeps {@code folder} from every {@link #prune()} while {@code holder} holds it. A holder holds at most one folder:
   * this one replaces its last. A folder two holders hold stays held until both let go.
   *
   * @param holder who shows the folder, told apart by identity
   * @param folder a job folder, or null to release
   */
  public static void hold(Object holder, Path folder) {
    if (holder == null) {
      throw new NullPointerException("holder");
    }
    synchronized (HELD) {
      if (folder == null) {
        HELD.remove(holder);
      } else {
        HELD.put(holder, normalized(folder));
      }
    }
  }

  /** {@code holder} holds no folder any more. */
  public static void release(Object holder) {
    hold(holder, null);
  }

  /**
   * Deletes the marked job folders older than the {@code keep} newest; a held folder is neither deleted nor counted
   * among them. Never throws: a folder that cannot be read or deleted (a file held open on Windows) is skipped, and
   * its marker is deleted last, so the next prune tries again. Links are never followed.
   */
  public void prune() {
    List<Job> marked = markedJobs(jobsRoot);
    Set<Path> held;
    synchronized (HELD) {
      held = new HashSet<Path>(HELD.values());
    }
    marked.removeIf(job -> held.contains(normalized(job.folder)));
    for (Job old : marked.subList(Math.min(keep, marked.size()), marked.size())) {
      delete(old.folder);
    }
  }

  /**
   * The newest marked job folder in {@code jobsRoot}, of any home or session, by the order {@link #prune()} keeps
   * (the marker's time, then the folder name); null when there is none or the folder is missing or unreadable. A
   * folder without the marker is never the answer. Links are not followed.
   */
  public static Path newest(Path jobsRoot) {
    List<Job> marked = markedJobs(jobsRoot);
    return marked.isEmpty() ? null : marked.get(0).folder;
  }

  private static Path normalized(Path folder) {
    return folder.toAbsolutePath().normalize();
  }

  /** The marked folders of {@code jobsRoot}, newest first; empty when it is missing or unreadable. */
  private static List<Job> markedJobs(Path jobsRoot) {
    List<Job> marked = new ArrayList<Job>();
    try (DirectoryStream<Path> entries = Files.newDirectoryStream(jobsRoot)) {
      for (Path entry : entries) {
        try {
          Path marker = entry.resolve(MARKER);
          if (Files.isDirectory(entry, NO_FOLLOW) && Files.isRegularFile(marker, NO_FOLLOW)) {
            marked.add(new Job(entry, Files.getLastModifiedTime(marker, NO_FOLLOW)));
          }
        } catch (IOException | RuntimeException unreadable) {
          // not counted, not deleted
        }
      }
    } catch (IOException | RuntimeException noJobs) {
      return new ArrayList<Job>(); // no jobs folder yet, or it cannot be read
    }
    Collections.sort(marked, NEWEST_FIRST);
    return marked;
  }

  /** Deletes {@code folder} with everything in it, its marker last; gives up quietly at the first failure. */
  private static void delete(Path folder) {
    Path marker = folder.resolve(MARKER);
    try {
      Files.walkFileTree(folder, new SimpleFileVisitor<Path>() {
        @Override
        public FileVisitResult visitFile(Path file, BasicFileAttributes attributes) throws IOException {
          if (!file.equals(marker)) {
            Files.delete(file); // a link is deleted, never what it points to
          }
          return FileVisitResult.CONTINUE;
        }

        @Override
        public FileVisitResult postVisitDirectory(Path directory, IOException failure) throws IOException {
          if (failure != null) {
            throw failure;
          }
          if (!directory.equals(folder)) {
            Files.delete(directory);
          }
          return FileVisitResult.CONTINUE;
        }
      });
      Files.delete(marker);
      Files.delete(folder);
    } catch (IOException | RuntimeException undeletable) {
      // skipped; while its marker is there, the next prune tries again
    }
  }

  /** A marked folder and its marker's time. */
  private static final class Job {
    final Path folder;
    final FileTime markerTime;

    Job(Path folder, FileTime markerTime) {
      this.folder = folder;
      this.markerTime = markerTime;
    }
  }
}
