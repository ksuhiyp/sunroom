// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assumptions.assumeFalse;

import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.attribute.FileTime;
import java.nio.file.attribute.PosixFilePermission;
import java.nio.file.attribute.PosixFilePermissions;
import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Set;
import java.util.TreeSet;
import java.util.stream.Stream;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

/**
 * GPU Photo's job folders (plan ruling "Job folders", spec section 9 call 2): each job gets a new folder
 * {@code <home>-<yyyyMMdd-HHmmss>} carrying the marker {@code .sunroom-job}; after each job the newest
 * {@code client.keepJobs} marked folders are kept, ordered by the marker's time (ruling R-P4), and nothing unmarked is
 * ever touched. {@code keepJobs} comes from config/tunables.json.
 */
class JobFoldersTest {
  private static final LocalDateTime NOW = LocalDateTime.of(2026, 11, 17, 9, 5, 3);
  private static final long HOUR_MS = 3_600_000L;
  private static final long BASE_MS = 1_800_000_000_000L;
  private static int keepJobs;

  @TempDir
  Path jobsRoot;

  @BeforeAll
  static void readKeepJobs() throws IOException {
    keepJobs = new ObjectMapper().readTree(new File(System.getProperty("sunroom.configDir"), "tunables.json"))
        .get("client").get("keepJobs").intValue();
    assertTrue(keepJobs >= 2, "the tests below need at least two kept jobs, keepJobs is " + keepJobs);
  }

  // ---- create ----

  @Test
  void aNewJobFolderIsNamedAfterTheHomeAndTheTimeAndCarriesTheMarker() throws IOException {
    JobFolders jobs = new JobFolders(jobsRoot.resolve("jobs"), keepJobs);

    Path folder = jobs.create("Maison d'été", NOW);

    assertEquals(jobsRoot.resolve("jobs").resolve("Maison d'été-20261117-090503"), folder,
        "the jobs folder is created when missing");
    assertTrue(Files.isRegularFile(folder.resolve(JobFolders.MARKER)), "the marker " + JobFolders.MARKER);
    assertEquals(Collections.singletonList(JobFolders.MARKER), names(folder), "nothing else yet");
  }

  @Test
  void twoJobsInTheSameSecondGetTwoFoldersAndAHomeNeverSavedIsCalledHome() throws IOException {
    JobFolders jobs = new JobFolders(jobsRoot, keepJobs);

    Path first = jobs.create(null, NOW);
    Path second = jobs.create(null, NOW);

    assertEquals(jobsRoot.resolve("home-20261117-090503"), first, "ruling R-T4b: an unsaved home's folder is home-");
    assertEquals(jobsRoot.resolve("home-20261117-090503-2"), second);
    assertTrue(Files.isRegularFile(second.resolve(JobFolders.MARKER)));
  }

  // ---- prune ----

  @Test
  void pruneKeepsTheNewestJobsByMarkerTimeAndNeverTouchesUnmarkedFolders() throws IOException {
    JobFolders jobs = new JobFolders(jobsRoot, keepJobs);
    // Home names in reverse alphabetical order of age: name order is not age order (R-P4).
    List<Path> oldestFirst = new ArrayList<Path>();
    int count = keepJobs + 2;
    for (int i = 0; i < count; i++) {
      Path job = jobs.create("home-" + (char) ('z' - i), NOW);
      Files.write(job.resolve("preview.png"), new byte[] {1, 2, 3});
      Files.createDirectories(job.resolve("lux"));
      Files.write(job.resolve("lux").resolve("s0.ply"), new byte[] {4});
      age(job, i);
      oldestFirst.add(job);
    }
    Path m2 = unmarkedFolder("m2-example7", -100);
    Path ac092 = unmarkedFolder("ac-09-2", -100);
    Path looseFile = Files.write(jobsRoot.resolve("notes.txt"), "kept".getBytes(StandardCharsets.UTF_8));

    jobs.prune();

    assertFalse(Files.exists(oldestFirst.get(0)), "the oldest job is deleted");
    assertFalse(Files.exists(oldestFirst.get(1)), "the second oldest job is deleted");
    for (Path kept : oldestFirst.subList(2, count)) {
      assertTrue(Files.isRegularFile(kept.resolve(JobFolders.MARKER)), kept + " is one of the newest " + keepJobs);
      assertTrue(Files.isRegularFile(kept.resolve("lux").resolve("s0.ply")), kept + " keeps its files");
    }
    assertTrue(Files.isRegularFile(m2.resolve("final.png")), "m2-example7 has no marker: untouched");
    assertTrue(Files.isRegularFile(ac092.resolve("final.png")), "ac-09-2 has no marker: untouched");
    assertTrue(Files.isRegularFile(looseFile), "a file in the jobs folder is not a job");
    assertEquals(keepJobs + 3, names(jobsRoot).size());
  }

  @Test
  void jobsWithTheSameMarkerTimeAreOrderedByFolderName() throws IOException {
    JobFolders jobs = new JobFolders(jobsRoot, keepJobs);
    List<Path> created = new ArrayList<Path>();
    for (int i = 0; i < keepJobs + 1; i++) {
      Path job = jobs.create("same", NOW); // same-…, same-…-2, same-…-3: a later name is a later job
      Files.setLastModifiedTime(job.resolve(JobFolders.MARKER), FileTime.fromMillis(BASE_MS));
      created.add(job);
    }

    jobs.prune();

    assertFalse(Files.exists(created.get(0)), "the first name is the oldest of the tie");
    for (Path kept : created.subList(1, created.size())) {
      assertTrue(Files.exists(kept), kept + " kept");
    }
  }

  @Test
  void aFolderThatCannotBeDeletedIsSkippedKeepsItsMarkerAndTheOthersAreStillPruned() throws IOException {
    JobFolders jobs = new JobFolders(jobsRoot, keepJobs);
    List<Path> oldestFirst = new ArrayList<Path>();
    for (int i = 0; i < keepJobs + 2; i++) {
      Path job = jobs.create("job" + i, NOW);
      Files.write(job.resolve("final.png"), new byte[] {1});
      age(job, i);
      oldestFirst.add(job);
    }
    Path locked = oldestFirst.get(0);
    Set<PosixFilePermission> before = Files.getPosixFilePermissions(locked);
    Files.setPosixFilePermissions(locked, PosixFilePermissions.fromString("r-xr-xr-x"));
    try {
      assumeFalse(Files.isWritable(locked), "running as a user who can delete anything (root)");

      jobs.prune(); // must not throw

      assertTrue(Files.isRegularFile(locked.resolve(JobFolders.MARKER)), "skipped, its marker kept for a retry");
      assertTrue(Files.isRegularFile(locked.resolve("final.png")));
      assertFalse(Files.exists(oldestFirst.get(1)), "the next oldest is still deleted");
      for (Path kept : oldestFirst.subList(2, oldestFirst.size())) {
        assertTrue(Files.exists(kept), kept + " kept");
      }
    } finally {
      Files.setPosixFilePermissions(locked, before);
    }
  }

  @Test
  void pruningAJobsFolderThatDoesNotExistDoesNothing() {
    new JobFolders(jobsRoot.resolve("missing"), keepJobs).prune();

    assertFalse(Files.exists(jobsRoot.resolve("missing")));
  }

  // ---- held folders (P3-2, design 5.5) ----

  private final Object first = new Object();
  private final Object second = new Object();

  @AfterEach
  void releaseTheHolds() {
    JobFolders.release(first);
    JobFolders.release(second);
  }

  @Test
  void pruneKeepsAHeldFolderAndDoesNotCountIt() throws IOException {
    List<Path> oldestFirst = agedJobs(7);
    JobFolders.hold(first, oldestFirst.get(0));

    new JobFolders(jobsRoot, 5).prune();

    assertTrue(Files.exists(oldestFirst.get(0)), "the held folder");
    assertFalse(Files.exists(oldestFirst.get(1)), "the oldest of those not held");
    for (Path kept : oldestFirst.subList(2, 7)) {
      assertTrue(Files.exists(kept), kept + " is one of the 5 newest");
    }
    assertEquals(6, names(jobsRoot).size());
  }

  @Test
  void releaseLetsTheNextPruneDeleteIt() throws IOException {
    List<Path> oldestFirst = agedJobs(7);
    JobFolders.hold(first, oldestFirst.get(0));
    new JobFolders(jobsRoot, 5).prune();

    JobFolders.release(first);
    new JobFolders(jobsRoot, 5).prune();

    assertFalse(Files.exists(oldestFirst.get(0)));
    assertEquals(5, names(jobsRoot).size());
  }

  @Test
  void holdingAnotherFolderReleasesTheFirst() throws IOException {
    List<Path> oldestFirst = agedJobs(2);
    JobFolders.hold(first, oldestFirst.get(0));
    JobFolders.hold(first, oldestFirst.get(1));

    new JobFolders(jobsRoot, 0).prune();

    assertFalse(Files.exists(oldestFirst.get(0)), "no longer held");
    assertTrue(Files.exists(oldestFirst.get(1)), "held");

    JobFolders.hold(first, null);
    new JobFolders(jobsRoot, 0).prune();

    assertFalse(Files.exists(oldestFirst.get(1)), "holding null releases");
  }

  @Test
  void twoHoldersOfOneFolderKeepItUntilBothRelease() throws IOException {
    Path job = agedJobs(1).get(0);
    JobFolders.hold(first, job);
    JobFolders.hold(second, jobsRoot.resolve(".").resolve(job.getFileName()));   // the same folder, spelled another way

    JobFolders.release(first);
    new JobFolders(jobsRoot, 0).prune();

    assertTrue(Files.exists(job), "the second holder still holds it");

    JobFolders.release(second);
    new JobFolders(jobsRoot, 0).prune();

    assertFalse(Files.exists(job));
  }

  // ---- newest ----

  @Test
  void newestIsTheNewestMarkedFolderOfAnyHome() throws IOException {
    JobFolders jobs = new JobFolders(jobsRoot, keepJobs);
    Path kitchenOld = jobs.create("kitchen", NOW);
    Path officeNew = jobs.create("office", NOW);
    Path kitchenOlder = jobs.create("kitchen", NOW.minusDays(1));
    age(kitchenOlder, 0);
    age(kitchenOld, 1);
    age(officeNew, 2);
    unmarkedFolder("m2-example7", 50); // newer than every job, but not a job

    assertEquals(officeNew, JobFolders.newest(jobsRoot), "by the marker's time, whatever the home's name");

    age(kitchenOlder, 3);
    assertEquals(kitchenOlder, JobFolders.newest(jobsRoot), "a later marker time wins, a different home or not");
  }

  @Test
  void newestIsNullWithNoMarkedFolderOrNoJobsFolder() throws IOException {
    assertNull(JobFolders.newest(jobsRoot.resolve("missing")), "no jobs folder");
    assertNull(JobFolders.newest(jobsRoot), "an empty jobs folder");
    unmarkedFolder("ac-09-2", 0);
    Files.write(jobsRoot.resolve("notes.txt"), new byte[] {1});
    assertNull(JobFolders.newest(jobsRoot), "an unmarked folder and a file are not jobs");
  }

  // ---- helpers ----

  /** {@code count} job folders, oldest first. */
  private List<Path> agedJobs(int count) throws IOException {
    JobFolders jobs = new JobFolders(jobsRoot, keepJobs);
    List<Path> oldestFirst = new ArrayList<Path>();
    for (int i = 0; i < count; i++) {
      Path job = jobs.create("job" + i, NOW);
      age(job, i);
      oldestFirst.add(job);
    }
    return oldestFirst;
  }

  /** Gives {@code job}'s marker a time {@code hours} hours after a fixed base. */
  private static void age(Path job, int hours) throws IOException {
    Files.setLastModifiedTime(job.resolve(JobFolders.MARKER), FileTime.fromMillis(BASE_MS + hours * HOUR_MS));
  }

  /** A folder without the marker, older than any job: what m2_check.py and the AC-09-2 package leave in jobs/. */
  private Path unmarkedFolder(String name, int hours) throws IOException {
    Path folder = Files.createDirectory(jobsRoot.resolve(name));
    Files.write(folder.resolve("final.png"), new byte[] {9});
    Files.setLastModifiedTime(folder, FileTime.fromMillis(BASE_MS + hours * HOUR_MS));
    return folder;
  }

  private static List<String> names(Path folder) throws IOException {
    try (Stream<Path> entries = Files.list(folder)) {
      List<String> names = new ArrayList<String>();
      entries.forEach(entry -> names.add(entry.getFileName().toString()));
      return new ArrayList<String>(new TreeSet<String>(names));
    }
  }
}
