// SPDX-License-Identifier: GPL-2.0-or-later
package sh3dgpu.install;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assumptions.assumeTrue;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.attribute.PosixFilePermissions;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.function.BooleanSupplier;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class UnpackerTest {
  private static final BooleanSupplier NEVER = () -> false;
  private static final Progress NONE = (have, total) -> { };

  @TempDir
  Path temp;

  private Path root;
  private Path renderer;
  private Path target;
  private Path zip;
  private Map<String, String> before;

  @BeforeEach
  void installRoot() throws IOException {
    root = Files.createDirectories(temp.resolve("Sünroom Ω"));
    renderer = root.resolve("renderer");
    target = root.resolve("renderer.new");
    zip = root.resolve("renderer.zip");
    Trees.write(renderer.resolve("version.txt"), "old");
    before = Trees.listing(renderer);
  }

  /** Entries in order; a name ending in "/" is a directory entry. */
  private static Map<String, String> entries(String... namesAndTexts) {
    Map<String, String> entries = new LinkedHashMap<String, String>();
    for (int i = 0; i < namesAndTexts.length; i += 2) {
      entries.put(namesAndTexts[i], namesAndTexts[i + 1]);
    }
    return entries;
  }

  private static byte[] zipBytes(Map<String, String> entries) throws IOException {
    ByteArrayOutputStream bytes = new ByteArrayOutputStream();
    try (ZipOutputStream out = new ZipOutputStream(bytes, StandardCharsets.UTF_8)) {
      for (Map.Entry<String, String> entry : entries.entrySet()) {
        out.putNextEntry(new ZipEntry(entry.getKey()));
        out.write(entry.getValue().getBytes(StandardCharsets.UTF_8));
        out.closeEntry();
      }
    }
    return bytes.toByteArray();
  }

  private static PinnedZip pin(int files, long unpackedSize, String... executables) {
    return new PinnedZip("renderer.zip", "https://example.invalid/renderer.zip", 1, "0", unpackedSize, files,
        Arrays.asList(executables));
  }

  private void unpack(Map<String, String> entries, PinnedZip pin) throws Exception {
    Files.write(zip, zipBytes(entries));
    Unpacker.unpack(zip, target, pin, NONE, NEVER);
  }

  private void assertBadZip(PinnedZip pin) throws IOException {
    InstallFailure failure = assertThrows(InstallFailure.class, () -> Unpacker.unpack(zip, target, pin, NONE, NEVER));
    assertEquals(InstallFailure.Kind.BAD_ZIP, failure.kind(), failure.getMessage());
    assertTrue(failure.arguments()[0] instanceof String);
    assertFalse(Files.exists(target), "renderer.new is deleted");
    assertEquals(before, Trees.listing(renderer));
    assertEquals(Arrays.asList("renderer", "renderer.zip"), Trees.names(root), "nothing else is written");
    assertEquals(Arrays.asList("Sünroom Ω"), Trees.names(temp));
  }

  private void assertRefused(Map<String, String> entries, PinnedZip pin) throws IOException {
    Files.write(zip, zipBytes(entries));
    assertBadZip(pin);
  }

  @Test
  void the_entries_are_unpacked_without_the_renderer_folder() throws Exception {
    List<long[]> progress = new ArrayList<long[]>();
    Files.write(zip, zipBytes(entries("renderer/", "", "renderer/a.txt", "one", "renderer/empty/", "",
        "renderer/python/Lib/été.py", "four")));

    Unpacker.unpack(zip, target, pin(2, 7), (have, total) -> progress.add(new long[] {have, total}), NEVER);

    Map<String, String> expected = entries("a.txt", "one", "empty/", "", "python/", "", "python/Lib/", "",
        "python/Lib/été.py", "four");
    assertEquals(expected, Trees.listing(target));
    assertEquals(7, progress.get(progress.size() - 1)[0]);
    assertEquals(7, progress.get(progress.size() - 1)[1]);
    assertEquals(before, Trees.listing(renderer));
  }

  @Test
  void an_entry_outside_renderer_is_refused() throws IOException {
    assertRefused(entries("renderer/a", "x", "other/b", "x"), pin(2, 2));
    assertRefused(entries("renderer", "x"), pin(1, 1));
  }

  @Test
  void an_entry_with_dot_dot_is_refused() throws IOException {
    assertRefused(entries("renderer/../renderer/version.txt", "new"), pin(1, 3));
    assertRefused(entries("renderer/a/../../../evil", "x"), pin(1, 1));
    assertRefused(entries("../evil", "x"), pin(1, 1));
  }

  @Test
  void an_absolute_path_is_refused() throws IOException {
    assertRefused(entries("/renderer/a", "x"), pin(1, 1));
    assertRefused(entries("renderer//" + temp.resolve("evil"), "x"), pin(1, 1));
    assertRefused(entries("renderer/C:/evil", "x"), pin(1, 1));
    assertRefused(entries("renderer/C:evil", "x"), pin(1, 1));
  }

  @Test
  void a_backslash_is_refused() throws IOException {
    assertRefused(entries("renderer/a\\..\\..\\evil", "x"), pin(1, 1));
  }

  @Test
  void a_count_mismatch_is_refused() throws IOException {
    assertRefused(entries("renderer/a", "x", "renderer/b", ""), pin(1, 1));
    assertRefused(entries("renderer/a", "x"), pin(2, 1));
  }

  @Test
  void a_size_mismatch_is_refused() throws IOException {
    assertRefused(entries("renderer/a", "xx"), pin(1, 1));
    assertRefused(entries("renderer/a", "xx"), pin(1, 3));
  }

  @Test
  void a_duplicate_entry_is_refused() throws IOException {
    byte[] bytes = zipBytes(entries("renderer/a", "x", "renderer/b", "y"));
    // ZipOutputStream refuses a duplicate name, so one is renamed in both of the zip's headers afterwards.
    String renamed = new String(bytes, StandardCharsets.ISO_8859_1).replace("renderer/b", "renderer/a");
    Files.write(zip, renamed.getBytes(StandardCharsets.ISO_8859_1));
    assertBadZip(pin(2, 2));
  }

  @Test
  void a_declared_size_that_differs_from_the_bytes_is_refused() throws IOException {
    byte[] bytes = zipBytes(entries("renderer/a", "xxxx"));
    String text = new String(bytes, StandardCharsets.ISO_8859_1);
    int central = text.indexOf("PK\u0001\u0002");
    bytes[central + 24] = 9;   // the central directory's uncompressed size
    Files.write(zip, bytes);
    assertBadZip(pin(1, 4));
  }

  @Test
  void a_file_that_is_no_zip_is_refused() throws IOException {
    Files.write(zip, "not a zip".getBytes(StandardCharsets.UTF_8));
    assertBadZip(pin(1, 1));
  }

  @Test
  void a_pinned_executable_that_is_missing_is_refused() throws IOException {
    assertRefused(entries("renderer/a", "x"), pin(1, 1, "renderer/python/bin/python3"));
  }

  @Test
  void the_listed_files_only_are_made_executable() throws Exception {
    assumeTrue(Files.getFileStore(root).supportsFileAttributeView("posix"));

    unpack(entries("renderer/python/bin/python3", "p", "renderer/sunroom-render", "s", "renderer/other", "o"),
        pin(3, 3, "renderer/python/bin/python3", "renderer/sunroom-render"));

    assertEquals("rwxr-xr-x", mode("python/bin/python3"));
    assertEquals("rwxr-xr-x", mode("sunroom-render"));
    assertFalse(mode("other").contains("x"), mode("other"));
  }

  private String mode(String name) throws IOException {
    return PosixFilePermissions.toString(Files.getPosixFilePermissions(target.resolve(name)));
  }

  @Test
  void a_leftover_new_is_replaced() throws Exception {
    Trees.write(target.resolve("stale/file"), "stale");
    Trees.write(target.resolve("a"), "stale");

    unpack(entries("renderer/a", "new"), pin(1, 3));

    assertEquals(entries("a", "new"), Trees.listing(target));
  }

  @Test
  void stop_between_entries_deletes_new() throws IOException {
    Files.write(zip, zipBytes(entries("renderer/a", "x", "renderer/b", "y")));
    AtomicBoolean stop = new AtomicBoolean();

    assertThrows(InstallStopped.class,
        () -> Unpacker.unpack(zip, target, pin(2, 2), (have, total) -> stop.set(true), stop::get));

    assertFalse(Files.exists(target));
    assertEquals(before, Trees.listing(renderer));
  }

  @Test
  void stop_inside_a_large_entry_deletes_new() throws IOException {
    char[] large = new char[1_000_000];
    Arrays.fill(large, 'x');
    Files.write(zip, zipBytes(entries("renderer/a", new String(large))));
    AtomicBoolean stop = new AtomicBoolean();
    List<Long> progress = new ArrayList<Long>();

    assertThrows(InstallStopped.class, () -> Unpacker.unpack(zip, target, pin(1, large.length), (have, total) -> {
      progress.add(have);
      stop.set(true);
    }, stop::get));

    assertEquals(1, progress.size());
    assertTrue(progress.get(0) < large.length);
    assertFalse(Files.exists(target));
    assertEquals(before, Trees.listing(renderer));
  }
}
