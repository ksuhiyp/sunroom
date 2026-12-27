// SPDX-License-Identifier: GPL-2.0-or-later
package sh3dgpu.install;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.util.concurrent.TimeUnit;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

/**
 * {@link RendererSwap#deleteTree} on Windows directory junctions, which Java reports as directories that are not
 * symbolic links, so a plain tree walk goes through them and deletes what they name. A junction needs no rights to
 * make, and only Windows has them: hence a windowsTest. It writes under its own temp folder only.
 */
class DeleteTreeWinTest {
  @TempDir
  Path temp;

  private static void junction(Path link, Path target) throws IOException, InterruptedException {
    Process mklink = new ProcessBuilder("cmd.exe", "/c", "mklink", "/J", link.toString(), target.toString())
        .inheritIO().start();
    assertTrue(mklink.waitFor(30, TimeUnit.SECONDS), "mklink did not end");
    assertEquals(0, mklink.exitValue(), "mklink /J");
  }

  private Path outside() throws IOException {
    Path outside = Files.createDirectory(temp.resolve("outside"));
    Files.write(outside.resolve("keep.txt"), "keep".getBytes(StandardCharsets.UTF_8));
    return outside;
  }

  private static boolean exists(Path path) {
    return Files.exists(path, LinkOption.NOFOLLOW_LINKS);
  }

  @Test
  void a_junction_in_the_tree_is_deleted_and_what_it_names_is_kept() throws Exception {
    Path outside = outside();
    Path root = Files.createDirectories(temp.resolve("root"));
    Files.write(root.resolve("own.txt"), "own".getBytes(StandardCharsets.UTF_8));
    Path junction = root.resolve("j");
    junction(junction, outside);
    assertTrue(exists(junction.resolve("keep.txt")), "the junction leads outside");

    RendererSwap.deleteTree(root);

    assertFalse(exists(junction));
    assertFalse(exists(root));
    assertTrue(exists(outside.resolve("keep.txt")), "the file outside the tree is kept");
  }

  @Test
  void a_root_that_is_a_junction_is_deleted_as_itself() throws Exception {
    Path outside = outside();
    Path root = temp.resolve("root");
    junction(root, outside);

    RendererSwap.deleteTree(root);

    assertFalse(exists(root));
    assertTrue(exists(outside.resolve("keep.txt")), "the file it names is kept");
  }

  @Test
  void a_junction_whose_target_is_gone_is_deleted() throws Exception {
    Path outside = Files.createDirectory(temp.resolve("outside"));
    Path root = Files.createDirectories(temp.resolve("root"));
    junction(root.resolve("j"), outside);
    Files.delete(outside);

    RendererSwap.deleteTree(root);

    assertFalse(exists(root));
  }
}
