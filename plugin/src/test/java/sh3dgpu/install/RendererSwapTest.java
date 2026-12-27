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
import java.nio.file.AccessDeniedException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class RendererSwapTest {
  @TempDir
  Path temp;

  private Path root;
  private Path renderer;
  private Path renderNew;
  private Path old;
  private long slept;
  private final List<String> moves = new ArrayList<String>();

  @BeforeEach
  void installRoot() throws IOException {
    root = Files.createDirectories(temp.resolve("Sünroom Ω"));
    renderer = root.resolve("renderer");
    renderNew = root.resolve("renderer.new");
    old = root.resolve("renderer.old");
  }

  private static void folder(Path folder, String version) throws IOException {
    Trees.write(folder.resolve("version.txt"), version);
    Trees.write(folder.resolve("python/lib.py"), version);
  }

  private void move(Path from, Path to) throws IOException {
    moves.add(from.getFileName() + " > " + to.getFileName());
    Files.move(from, to, StandardCopyOption.ATOMIC_MOVE);
  }

  private RendererSwap swap(RendererSwap.Mover mover) {
    return new RendererSwap(mover, ms -> slept += ms);
  }

  /** What the installer does around its lock: clear, swap, discard. */
  private static void replace(RendererSwap swap, Path root) throws InstallFailure {
    swap.clearOld(root);
    Path left = swap.swap(root);
    if (left != null) {
      swap.discard(left);
    }
  }

  private static String version(Path folder) throws IOException {
    return Trees.listing(folder).get("version.txt");
  }

  @Test
  void the_swap_moves_the_old_aside_then_the_new_in_and_deletes_the_old() throws Exception {
    folder(renderer, "old");
    folder(renderNew, "new");

    replace(swap(this::move), root);

    assertEquals(Arrays.asList("renderer > renderer.old", "renderer.new > renderer"), moves);
    assertEquals("new", version(renderer));
    assertEquals(Collections.singletonList("renderer"), Trees.names(root));
  }

  @Test
  void the_system_swap_works_on_real_folders() throws Exception {
    folder(renderer, "old");
    folder(renderNew, "new");

    replace(RendererSwap.system(), root);

    assertEquals("new", version(renderer));
    assertEquals(Collections.singletonList("renderer"), Trees.names(root));
  }

  @Test
  void the_swap_itself_deletes_nothing_and_returns_the_old() throws Exception {
    folder(renderer, "old");
    folder(renderNew, "new");
    RendererSwap swap = new RendererSwap(this::move, ms -> slept += ms, tree -> {
      throw new AssertionError("deleted " + tree);
    });

    swap.clearOld(root);
    assertEquals(old, swap.swap(root));

    assertEquals("new", version(renderer));
    assertEquals("old", version(old));
  }

  @Test
  void a_lone_old_is_not_cleared_before_the_swap() throws Exception {
    folder(old, "old");

    swap(this::move).clearOld(root);

    assertEquals("old", version(old));
  }

  @Test
  void a_first_install_has_only_the_second_rename() throws Exception {
    folder(renderNew, "new");

    replace(swap(this::move), root);

    assertEquals(Collections.singletonList("renderer.new > renderer"), moves);
    assertEquals("new", version(renderer));
    assertEquals(Collections.singletonList("renderer"), Trees.names(root));
  }

  @Test
  void a_stale_old_is_deleted_before_the_swap() throws Exception {
    folder(old, "older");
    folder(renderer, "old");
    folder(renderNew, "new");

    replace(swap(this::move), root);

    assertEquals("new", version(renderer));
    assertEquals(Collections.singletonList("renderer"), Trees.names(root));
  }

  @Test
  void without_a_new_renderer_nothing_moves() throws Exception {
    folder(renderer, "old");

    InstallFailure failure = assertThrows(InstallFailure.class, () -> replace(swap(this::move), root));

    assertEquals(InstallFailure.Kind.SWAP_FAILED, failure.kind());
    assertTrue(moves.isEmpty());
    assertEquals("old", version(renderer));
  }

  @Test
  void a_lone_old_is_restored_and_a_leftover_new_is_cleared() throws Exception {
    folder(old, "old");
    folder(renderNew, "half");
    Trees.write(renderNew.resolve("leftover"), "half");
    Map<String, String> oldListing = Trees.listing(old);
    Map<String, String> leftover = Trees.listing(renderNew);

    assertTrue(swap(this::move).restoreLoneOld(root));

    assertEquals(oldListing, Trees.listing(renderer));
    assertEquals(leftover, Trees.listing(renderNew), "the restore never touches renderer.new");
    assertFalse(Files.exists(old));

    ByteArrayOutputStream bytes = new ByteArrayOutputStream();
    try (ZipOutputStream out = new ZipOutputStream(bytes, StandardCharsets.UTF_8)) {
      out.putNextEntry(new ZipEntry("renderer/version.txt"));
      out.write("new".getBytes(StandardCharsets.UTF_8));
    }
    Path zip = Files.write(root.resolve("renderer.zip"), bytes.toByteArray());
    Unpacker.unpack(zip, renderNew, new PinnedZip("renderer.zip", "https://example.invalid/renderer.zip", 1, "0", 3, 1,
        Collections.<String>emptyList()), (have, total) -> { }, () -> false);
    assertEquals(Collections.singletonList("version.txt"), Trees.names(renderNew));

    replace(swap(this::move), root);

    assertEquals("new", version(renderer));
    assertEquals(Arrays.asList("renderer", "renderer.zip"), Trees.names(root));
  }

  @Test
  void an_old_beside_a_renderer_or_no_old_is_not_restored() throws Exception {
    assertFalse(swap(this::move).restoreLoneOld(root));
    folder(renderer, "current");
    folder(old, "old");

    assertFalse(swap(this::move).restoreLoneOld(root));

    assertTrue(moves.isEmpty());
    assertEquals("current", version(renderer));
  }

  @Test
  void a_refused_second_rename_leaves_renderer_as_it_was() throws Exception {
    folder(renderer, "old");
    folder(renderNew, "new");
    Map<String, String> before = Trees.listing(renderer);

    InstallFailure failure = assertThrows(InstallFailure.class, () -> swap((from, to) -> {
      if (from.equals(renderNew)) {
        throw new AccessDeniedException(from.toString());
      }
      move(from, to);
    }).swap(root));

    assertEquals(InstallFailure.Kind.IN_USE_FOLDER, failure.kind());
    assertEquals(before, Trees.listing(renderer));
    assertEquals(Arrays.asList("renderer", "renderer.new"), Trees.names(root));
  }

  @Test
  void a_second_rename_that_fails_outright_is_not_retried() throws Exception {
    folder(renderer, "old");
    folder(renderNew, "new");
    Map<String, String> before = Trees.listing(renderer);

    InstallFailure failure = assertThrows(InstallFailure.class, () -> swap((from, to) -> {
      if (from.equals(renderNew)) {
        throw new IOException("disk");
      }
      move(from, to);
    }).swap(root));

    assertEquals(InstallFailure.Kind.SWAP_FAILED, failure.kind());
    assertEquals(0, slept);
    assertEquals(before, Trees.listing(renderer));
  }

  @Test
  void a_busy_folder_is_retried_then_refused() throws Exception {
    folder(renderer, "old");
    folder(renderNew, "new");
    Map<String, String> before = Trees.listing(renderer);
    int[] refusals = {25};
    RendererSwap swap = swap((from, to) -> {
      if (refusals[0] > 0) {
        refusals[0]--;
        throw new AccessDeniedException(from.toString());
      }
      move(from, to);
    });

    InstallFailure failure = assertThrows(InstallFailure.class, () -> swap.swap(root));

    assertEquals(InstallFailure.Kind.IN_USE_FOLDER, failure.kind());
    assertEquals(renderer.toString(), failure.arguments()[0]);
    assertEquals(5_000, slept);
    assertEquals(4, refusals[0], "one try and twenty retries");
    assertEquals(before, Trees.listing(renderer));
    assertTrue(Files.isDirectory(renderNew));

    replace(swap, root);

    assertEquals("new", version(renderer));
    assertEquals(Collections.singletonList("renderer"), Trees.names(root));
  }

  @Test
  void delete_tree_deletes_links_as_themselves() throws Exception {
    assumeTrue(Files.getFileStore(root).supportsFileAttributeView("posix"));
    Path outside = temp.resolve("outside");
    folder(outside, "kept");
    Path file = Files.write(temp.resolve("outside.txt"), "kept".getBytes(StandardCharsets.UTF_8));
    Map<String, String> before = Trees.listing(outside);
    folder(renderer, "old");
    Files.createSymbolicLink(renderer.resolve("folder-link"), outside);
    Files.createSymbolicLink(renderer.resolve("file-link"), file);
    Path rootLink = Files.createSymbolicLink(root.resolve("root-link"), outside);

    RendererSwap.deleteTree(renderer);
    RendererSwap.deleteTree(rootLink);

    assertEquals(Collections.<String>emptyList(), Trees.names(root));
    assertEquals(before, Trees.listing(outside));
    assertTrue(Files.exists(file));
  }
}
