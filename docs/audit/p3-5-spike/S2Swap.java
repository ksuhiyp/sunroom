import java.io.BufferedReader;
import java.io.File;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.io.PrintStream;
import java.io.Writer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.attribute.BasicFileAttributes;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.TreeMap;
import java.util.TreeSet;
import java.util.concurrent.TimeUnit;
import java.util.stream.Stream;

/**
 * P3-5 spike S2: does Windows rename or empty a renderer folder while its python.exe runs? Give it a COPY of the
 * installed renderer: it deletes files from it. Arguments: the copy, a report file (javaw.exe has no console).
 * The installed renderer and the caches under %LOCALAPPDATA%\\Sunroom are listed before and after; a change exits 1.
 * With `--list` in place of the copy, only that listing runs.
 */
public final class S2Swap {
    private static PrintStream out;

    public static void main(String[] args) throws Exception {
        out = new PrintStream(args[1], "UTF-8");
        Map<String, String> before = userListing();
        try {
            if (!"--list".equals(args[0])) {
                swap(args);
            }
        } finally {
            boolean unchanged = compare(before, userListing());
            out.close();
            if (!unchanged) {
                System.exit(1);
            }
        }
    }

    /** Every file and folder of the user's renderer and cache: relative path to size and modification time. */
    private static Map<String, String> userListing() throws IOException {
        Path sunroom = Paths.get(System.getenv("LOCALAPPDATA"), "Sunroom");
        Map<String, String> found = new TreeMap<String, String>();
        for (String name : new String[] {"renderer", "cache"}) {
            if (!Files.exists(sunroom.resolve(name))) {
                continue;
            }
            try (Stream<Path> paths = Files.walk(sunroom.resolve(name))) {
                for (Path path : (Iterable<Path>) paths::iterator) {
                    BasicFileAttributes a = Files.readAttributes(path, BasicFileAttributes.class);
                    found.put(sunroom.relativize(path).toString(),
                            (a.isDirectory() ? "folder" : a.size() + " bytes") + ", " + a.lastModifiedTime());
                }
            }
        }
        return found;
    }

    private static boolean compare(Map<String, String> before, Map<String, String> after) {
        boolean unchanged = before.equals(after);
        out.println("user's renderer and cache (" + before.size() + " entries before, " + after.size() + " after): "
                + (unchanged ? "UNCHANGED" : "CHANGED"));
        Set<String> names = new TreeSet<String>(before.keySet());
        names.addAll(after.keySet());
        for (String name : names) {
            if (!Objects.equals(before.get(name), after.get(name))) {
                out.println("  " + name + ": " + before.get(name) + " -> " + after.get(name));
            }
        }
        return unchanged;
    }

    private static void swap(String[] args) throws Exception {
        Path renderer = Paths.get(args[0]).toAbsolutePath();
        Path old = renderer.resolveSibling(renderer.getFileName() + ".old");
        out.println("java " + System.getProperty("java.version"));
        ProcessBuilder builder = new ProcessBuilder(renderer.resolve("python\\python.exe").toString(), "-X", "utf8",
                "-m", "sunroom_render");
        builder.redirectError(new File(args[1] + ".stderr"));
        // Without this the renderer's write probe (kernel_cache.place) lands in the user's own kernel cache folder
        builder.environment().put("SUNROOM_KERNEL_CACHE", renderer.resolveSibling("kernel-cache").toString());
        Process process = builder.start();
        try {
            BufferedReader in = new BufferedReader(
                    new InputStreamReader(process.getInputStream(), StandardCharsets.UTF_8));
            out.println("first line: " + in.readLine());

            rename("running", renderer, old);
            Path site = renderer.resolve("python\\Lib\\site-packages\\sunroom_render");
            delete("running, a .py the renderer has imported", site.resolve("engine.py"));
            delete("running, python313.dll", renderer.resolve("python\\python313.dll"));
            delete("running, python.exe", renderer.resolve("python\\python.exe"));

            Writer stdin = new OutputStreamWriter(process.getOutputStream(), StandardCharsets.UTF_8);
            stdin.write("{\"type\": \"bye\"}\n");
            stdin.close();
            while (in.readLine() != null) {
                // drain
            }
            if (!process.waitFor(30, TimeUnit.SECONDS)) {
                out.println("no exit within 30 s of bye");
                return;
            }
            out.println("exit " + process.exitValue());
            rename("after exit", renderer, old);
        } finally {
            if (process.isAlive()) {
                process.destroyForcibly(); // the process started above, and no other
            }
        }
    }

    /** Renames and, when that worked, renames back. */
    private static void rename(String when, Path from, Path to) throws IOException {
        try {
            Files.move(from, to);
        } catch (IOException e) {
            out.println("rename " + when + ": refused, " + e.getClass().getName() + ": " + e.getMessage());
            return;
        }
        out.println("rename " + when + ": allowed");
        Files.move(to, from);
    }

    private static void delete(String what, Path file) {
        try {
            Files.delete(file);
            out.println("delete " + what + ": allowed");
        } catch (IOException e) {
            out.println("delete " + what + ": refused, " + e.getClass().getName());
        }
    }
}
