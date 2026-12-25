// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assertions.fail;
import static sh3dgpu.WinTestKit.HEIGHT;
import static sh3dgpu.WinTestKit.JOB_LIMIT_S;
import static sh3dgpu.WinTestKit.METRICS;
import static sh3dgpu.WinTestKit.STAGE;
import static sh3dgpu.WinTestKit.WIDTH;
import static sh3dgpu.WinTestKit.assertGone;
import static sh3dgpu.WinTestKit.onEdt;
import static sh3dgpu.WinTestKit.round3;
import static sh3dgpu.WinTestKit.seconds;
import static sh3dgpu.WinTestKit.text;
import static sh3dgpu.WinTestKit.threshold;
import static sh3dgpu.WinTestKit.waitUntil;
import static sh3dgpu.WinTestKit.writeMetrics;

import com.eteks.sweethome3d.model.Home;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.awt.image.BufferedImage;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.channels.FileChannel;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;
import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;
import java.util.OptionalLong;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import sh3dgpu.WinTestKit;
import sh3dgpu.WinTestKit.JobRecorder;
import sh3dgpu.WinTestKit.RecordingView;
import sh3dgpu.WinTestKit.SpyRenderer;
import sh3dgpu.WinTestKit.VramSampler;
import sh3dgpu.exporter.SceneExporter;
import sh3dgpu.exporter.ScenePackage;
import sh3dgpu.sidecar.RendererMessages.TexturesReduced;
import sh3dgpu.ui.GpuPhotoController;
import sh3dgpu.ui.SceneExport;
import sh3dgpu.ui.ViewState;

/**
 * AC-09-2 in SH3D's own Java on Windows: a scene whose textures need more VRAM than the GPU has (plan ruling: the
 * package of render-core/tools/make_vram_hog.py, 1.5 x TH-24 counted at 4 bytes per texel), rendered through GPU
 * Photo's controller with the real renderer client. The pass is a clear end or a picture, SH3D never crashing, one of:
 * <ul>
 *   <li>{@code fitted} (P3-3, the expected one): {@code done} on the GPU, not stopped, with textures shrunk
 *       ({@code texturesReduced.count} above 0 and a line for each in {@code renderer.log}), and the renderer's peak
 *       working set below what it held for the same textures with nothing shrunk
 *       ({@code checks.hogUnshrunkPeakMB}; the peak over the textures' full size is in the metrics);</li>
 *   <li>{@code out-of-memory}: the job ends with {@code error out-of-memory}, and the controller shows the sentence of
 *       whose memory it was ({@code memory}: the GPU's or the PC's);</li>
 *   <li>{@code crashed}: the renderer exits (CRASHED), and the controller says so.</li>
 * </ul>
 * A {@code done} with nothing shrunk for textures that need more than the GPU ({@code out-of-core}: the NVIDIA driver's
 * system-memory fallback) does not pass. With {@code -Dsunroom.vramCheckOff=true} (tools/m3_check.py --driver-fail;
 * BL-027) the renderer gets {@code SUNROOM_TEST_NO_VRAM_CHECK=1}, so it shrinks nothing, and the job must end
 * {@code out-of-memory} with {@code memory} {@code gpu}: that needs the driver setting "Prefer No Sysmem Fallback" for
 * the renderer's {@code python.exe}. In each case SH3D's Java and the controller carry on, the home is unchanged, and a
 * Draft render of the small test room then ends {@code done}. The package's folder comes from the system property
 * {@value #HOG_PROPERTY} (tools/m3_check.py passes {@code %LOCALAPPDATA%\Sunroom\jobs\ac-09-2}); the controller's
 * export step copies it into the job folder. Slow: the renderer reads about 9 GiB of textures. The outcome, the
 * renderer's own message and the times go to {@code sunroom.out/m3/AC-09-2-out-of-memory.json} before any assertion,
 * with LuxCore's log of the job next to it.
 */
@Tag("slow")
class OutOfMemoryWinTest {
  static final String HOG_PROPERTY = "sunroom.vramHog";
  /** "true": the renderer's memory check is off (BL-027). */
  static final String CHECK_OFF_PROPERTY = "sunroom.vramCheckOff";
  /** The outcomes, as the metrics and tools/m3_check.py name them; all but out-of-core pass with the check on. */
  static final String OUT_OF_MEMORY = "out-of-memory";
  static final String CRASHED = "crashed";
  static final String FITTED = "fitted";
  static final String OUT_OF_CORE = "out-of-core";
  /** A renderer.log line of one halved texture (scene_loader): {@code texture 3 (name): 8192x8192 -> 4096x4096}. */
  private static final Pattern SHRUNK_LINE = Pattern.compile("texture \\d+ \\(.*\\): \\d+x\\d+ -> \\d+x\\d+");
  /** What says the GPU ran out, in the renderer's own message (engine.py's GPU_OUT_OF_MEMORY). */
  private static final Pattern GPU_OUT_OF_MEMORY = Pattern.compile(
      "CUDA_ERROR_OUT_OF_MEMORY|CL_MEM_OBJECT_ALLOCATION_FAILURE|CL_OUT_OF_RESOURCES");
  private static final byte[] PNG_SIGNATURE = {(byte) 0x89, 'P', 'N', 'G', '\r', '\n', 0x1A, '\n'};
  /** How the plan counts a texel (make_vram_hog.py's BYTES_PER_TEXEL). */
  private static final int COUNTED_BYTES_PER_TEXEL = 4;
  private static final String JSON_NAME = "scene.sh3d_render.json";
  private static final String GLB_NAME = "scene.glb";
  private static final Path JOBS = STAGE.resolve("m3-out-of-memory-jobs");
  /** The test's own limit on the hog's job: loading 48 textures of 8192 x 8192 takes a minute or so. */
  private static final long HOG_LIMIT_S = 900;
  private static final double STOP_SLACK_S = 1.0;

  @AfterAll
  static void deleteTheJobs() {
    WinTestKit.deleteQuietly(JOBS);
  }

  @Test
  @Tag("AC-09-2")
  void AC_09_2_aSceneLargerThanVramIsFittedOrEndsClearlyAndTheNextRenderWorks() throws Exception {
    boolean checkOff = "true".equals(System.getProperty(CHECK_OFF_PROPERTY));
    String property = System.getProperty(HOG_PROPERTY);
    assertNotNull(property, "-D" + HOG_PROPERTY + "=<folder of the package> is not set: run tools/m3_check.py, "
        + "or windows_test.sh --select OutOfMemoryWinTest -D" + HOG_PROPERTY + "=...");
    Path hog = Paths.get(property);
    assertTrue(Files.isRegularFile(hog.resolve(JSON_NAME)) && Files.isRegularFile(hog.resolve(GLB_NAME)),
        hog + " holds no package: render-core/tools/make_vram_hog.py writes it");
    long[] need = textureNeed(hog.resolve(GLB_NAME));

    RendererClient client = checkOff
        ? WinTestKit.newClient(Collections.singletonMap("SUNROOM_TEST_NO_VRAM_CHECK", "1")) : WinTestKit.newClient();
    String python = WinTestKit.rendererCommand().argv().get(0);
    long renderer = -1;
    try {
      SpyRenderer spy = new SpyRenderer(client);
      int deviceVramMB = WinTestKit.hello(spy).devices().get(0).vramMB();
      renderer = WinTestKit.pid(client);
      Home home = WinTestKit.smallHome("ac-09-2");
      RecordingView view = new RecordingView();
      GpuPhotoController controller = WinTestKit.openController(home, spy, copyOf(hog), JOBS, view);
      waitUntil("Render is offered", JOB_LIMIT_S, () -> view.last() != null && view.last().renderEnabled());
      boolean modified = onEdt(home::isModified);

      JobRecorder job;
      Integer vramPeak;
      try (VramSampler sampler = new VramSampler()) {
        onEdt(() -> {
          controller.render(WIDTH, HEIGHT, "draft", false);
          return null;
        });
        waitUntil("the hog's job starts", JOB_LIMIT_S, () -> !spy.jobs.isEmpty());
        job = spy.lastJob();
        job.awaitFinished(HOG_LIMIT_S);
        waitUntil("the controller shows the end", JOB_LIMIT_S, () -> view.last().renderEnabled());
        vramPeak = sampler.peak();
      }
      JobOutcome outcome = job.outcome.get();
      ViewState shown = view.last();
      OptionalLong after = client.pid();
      // While the process lives: its peak since its start, which the hog's job set.
      Long peakWorkingSet = after.isPresent() && after.getAsLong() == renderer
          ? WinTestKit.peakWorkingSetBytes(renderer) : null;
      Path log = job.request.job().resolve("renderer.log");
      int shrunkLines = 0;
      if (Files.isRegularFile(log)) {
        Files.createDirectories(METRICS);
        Files.copy(log, METRICS.resolve("AC-09-2-renderer.log"), StandardCopyOption.REPLACE_EXISTING);
        Matcher matcher = SHRUNK_LINE.matcher(new String(Files.readAllBytes(log), StandardCharsets.UTF_8));
        while (matcher.find()) {
          shrunkLines++;
        }
      }
      Map<String, Object> reduced = WinTestKit.reduced(outcome.done());

      long needMB = need[0] >> 20;
      String outOfMemoryOutcome = outOfMemoryOutcome(outcome, needMB, deviceVramMB);
      BufferedImage image = onEdt(controller::image);
      Map<String, Object> metrics = new LinkedHashMap<String, Object>();
      metrics.put("hog", hog.toString());
      metrics.put("vramCheckOff", checkOff);
      metrics.put("python", python);
      metrics.put("outOfMemoryOutcome", outOfMemoryOutcome);
      metrics.put("textureNeedMB", needMB);
      metrics.put("textureNeedCountedMB", need[1] >> 20);
      metrics.put("deviceVramMB", deviceVramMB);
      metrics.put("outcome", outcome.kind().toString());
      metrics.put("errorCode", outcome.error() != null ? outcome.error().code() : null);
      metrics.put("rendererMessage", outcome.error() != null ? outcome.error().message() : null);
      metrics.put("memory", outcome.error() != null ? outcome.error().memory() : null);
      metrics.put("gpuPatternInMessage", outcome.error() != null
          && GPU_OUT_OF_MEMORY.matcher(outcome.error().message()).find());
      metrics.put("texturesReduced", reduced);
      metrics.put("texturesReducedCount", reduced == null ? null : reduced.get("count"));
      metrics.put("shrunkLinesInRendererLog", shrunkLines);
      metrics.put("rendererPeakWorkingSetBytes", peakWorkingSet);
      metrics.put("textureNeedBytes", need[0]);
      metrics.put("rendererPeakWorkingSetOverTextureNeed",
          peakWorkingSet == null ? null : round3((double) peakWorkingSet / need[0]));
      metrics.put("doneDevice", outcome.done() != null ? outcome.done().device() : null);
      metrics.put("doneSamples", outcome.done() != null ? outcome.done().samples() : null);
      metrics.put("doneVramPeakMB", outcome.done() != null ? outcome.done().vramPeakMB() : null);
      metrics.put("controllerMessage", shown.message());
      metrics.put("controllerStatus", shown.statusLine());
      metrics.put("controllerError", shown.error());
      metrics.put("controllerImage", image != null ? image.getWidth() + "x" + image.getHeight() : null);
      metrics.put("phases", job.phases());
      metrics.put("frames", job.frames.size());
      metrics.put("toEnd_s", round3(seconds(job.sentNanos, job.finishedNanos)));
      metrics.put("vramPeakMB", vramPeak);
      metrics.put("rendererProcessSurvived", after.isPresent() && after.getAsLong() == renderer);
      metrics.put("homeModifiedBefore", modified);
      metrics.put("homeModifiedAfter", onEdt(home::isModified));

      // Then GPU Photo renders again: a Draft render of the small test room, exported for real.
      RecordingView nextView = new RecordingView();
      GpuPhotoController next = WinTestKit.openController(WinTestKit.smallHome("after ac-09-2"), spy,
          SceneExporter::export, JOBS, nextView);
      waitUntil("Render is offered again", JOB_LIMIT_S, () -> nextView.last() != null
          && nextView.last().renderEnabled());
      int jobsBefore = spy.jobs.size();
      long clicked = System.nanoTime();
      onEdt(() -> {
        next.render(WIDTH, HEIGHT, "draft", false);
        return null;
      });
      waitUntil("the next render ends", JOB_LIMIT_S, () -> spy.jobs.size() > jobsBefore
          && spy.lastJob().outcome.isDone() && nextView.last().renderEnabled());
      JobOutcome nextOutcome = spy.lastJob().outcome.get();
      BufferedImage nextImage = onEdt(next::image);
      metrics.put("nextRender", nextOutcome.toString());
      metrics.put("nextRender_s", round3(seconds(clicked)));
      metrics.put("nextImage", nextImage != null ? nextImage.getWidth() + "x" + nextImage.getHeight() : null);
      writeMetrics("AC-09-2-out-of-memory", metrics);
      onEdt(() -> {
        controller.close();
        next.close();
        return null;
      });

      if (checkOff) {
        assertDriverFails(outOfMemoryOutcome, outcome, shown, python);
      } else {
        switch (outOfMemoryOutcome) {
          case FITTED:
            assertTrue(((Integer) reduced.get("count")) > 0, "textures were shrunk: " + reduced);
            assertEquals(reduced.get("count"), shrunkLines, "one line in renderer.log for each shrunk texture");
            assertNotNull(peakWorkingSet, "the renderer's peak working set was read");
            long unshrunkPeakMB = (long) WinTestKit.CONFIG.tunable("checks.hogUnshrunkPeakMB");
            assertTrue(peakWorkingSet < unshrunkPeakMB << 20, "the renderer's peak working set, "
                + (peakWorkingSet >> 20) + " MB, is below the " + unshrunkPeakMB
                + " MB it held with nothing shrunk (checks.hogUnshrunkPeakMB)");
            assertTrue(shown.statusLine().startsWith(text("GPU_PHOTO.done", "")), "the controller shows Done: "
                + shown);
            assertFalse(shown.error(), "no failure shown: " + shown.message());
            TexturesReduced shrunk = outcome.done().texturesReduced();
            assertTrue(shown.message().contains(text("GPU_PHOTO.texturesReduced", String.valueOf(shrunk.count()),
                String.valueOf(shrunk.of()), String.valueOf(shrunk.largestFrom()),
                String.valueOf(shrunk.largestTo()))), "the controller says textures were shrunk: " + shown.message());
            assertNotNull(image, "the controller shows the final image");
            break;
          case OUT_OF_MEMORY:
            boolean host = "host".equals(outcome.error().memory());
            assertEquals(text(host ? "GPU_PHOTO.outOfMemoryHost" : "GPU_PHOTO.outOfMemory"), shown.message(),
                "the controller's message for memory: " + outcome.error().memory() + " (" + outcome.error().message()
                    + ")");
            assertTrue(shown.message().toLowerCase(Locale.ROOT).contains("memory"), "it names memory: "
                + shown.message());
            assertTrue(shown.error(), "shown as a failure");
            break;
          case CRASHED:
            assertEquals(text("GPU_PHOTO.crashed"), shown.message(), "the controller's message");
            assertTrue(shown.error(), "shown as a failure");
            break;
          default:
            fail("AC-09-2 wants a fitted render, error out-of-memory or a detected renderer exit, not "
                + outOfMemoryOutcome + " (" + outcome + ", " + job.phases() + ", " + job.frames.size()
                + " frames, VRAM peak " + vramPeak + " MB, textures " + needMB + " MB, GPU " + deviceVramMB
                + " MB; message: " + shown.message() + ")");
        }
      }
      assertTrue(shown.renderEnabled(), "the controller offers Render again");
      assertEquals(modified, (boolean) onEdt(home::isModified), "the home is unchanged");
      assertEquals(JobOutcome.Kind.DONE, nextOutcome.kind(), "the next render works: " + nextOutcome);
      assertTrue(!nextOutcome.done().stopped() && "gpu".equals(nextOutcome.done().device()), nextOutcome.toString());
      assertNotNull(nextImage, "the next render's image");
    } finally {
      OptionalLong running = client.pid();
      client.close();
      for (long pid : new long[] {renderer, running.isPresent() ? running.getAsLong() : -1}) {
        if (pid > 0) {
          assertGone(pid, threshold("TH-05") + STOP_SLACK_S);
        }
      }
    }
  }

  /**
   * The check-off run (BL-027): {@code out-of-memory} with {@code memory} {@code gpu}. A host out of
   * memory is named; any other end says the driver setting is missing.
   */
  private static void assertDriverFails(String outOfMemoryOutcome, JobOutcome outcome, ViewState shown,
                                        String python) {
    String setting = "the driver setting Prefer No Sysmem Fallback is not on for " + python;
    if (OUT_OF_MEMORY.equals(outOfMemoryOutcome) && "host".equals(outcome.error().memory())) {
      fail("with the memory check off the job ran out of memory: host, not the GPU's: " + outcome.error().message());
    }
    assertTrue(OUT_OF_MEMORY.equals(outOfMemoryOutcome) && "gpu".equals(outcome.error().memory()),
        setting + " (the job ended " + outOfMemoryOutcome + ": " + outcome + ")");
    assertEquals(text("GPU_PHOTO.outOfMemory"), shown.message(), "the controller's message");
    assertTrue(shown.error(), "shown as a failure");
  }

  /**
   * Which outcome the job had, or a description of what it was instead: {@link #OUT_OF_MEMORY} for {@code error
   * out-of-memory}, {@link #CRASHED}, and for a {@code done} on the GPU, not stopped, {@link #FITTED} when textures
   * were shrunk and {@link #OUT_OF_CORE} when none was and the textures need more than the GPU's memory.
   */
  private static String outOfMemoryOutcome(JobOutcome outcome, long needMB, int deviceVramMB) {
    switch (outcome.kind()) {
      case ERROR:
        return OUT_OF_MEMORY.equals(outcome.error().code()) ? OUT_OF_MEMORY : "error " + outcome.error().rawCode();
      case CRASHED:
        return CRASHED;
      case DONE:
        boolean onTheGpu = !outcome.done().stopped() && "gpu".equals(outcome.done().device());
        if (onTheGpu && outcome.done().texturesReduced() != null) {
          return FITTED;
        }
        return onTheGpu && needMB > deviceVramMB ? OUT_OF_CORE
            : "done (" + outcome.done().device() + (outcome.done().stopped() ? ", stopped" : "") + ")";
      default:
        return outcome.kind().toString().toLowerCase(Locale.ROOT);
    }
  }

  /**
   * The memory the package's textures need, from its own files: {decoded bytes, bytes counted at
   * {@value #COUNTED_BYTES_PER_TEXEL} per texel}. Each image's size, channels and bit depth come from its PNG header
   * (IHDR) in the {@code .glb}'s binary chunk; nothing is decoded.
   */
  private static long[] textureNeed(Path glb) throws Exception {
    JsonNode gltf = WinTestKit.glbJson(glb);
    long decoded = 0;
    long counted = 0;
    try (FileChannel channel = FileChannel.open(glb, StandardOpenOption.READ)) {
      ByteBuffer header = ByteBuffer.allocate(20).order(ByteOrder.LITTLE_ENDIAN);
      channel.read(header, 0);
      long binStart = 20L + header.getInt(12) + 8;
      for (JsonNode image : gltf.path("images")) {
        JsonNode view = gltf.get("bufferViews").get(image.get("bufferView").asInt());
        ByteBuffer png = ByteBuffer.allocate(26);   // signature, IHDR length and type, width, height, depth, colour
        channel.read(png, binStart + view.path("byteOffset").asLong(0));
        byte[] signature = new byte[PNG_SIGNATURE.length];
        ((ByteBuffer) png.duplicate().position(0)).get(signature);
        assertTrue(Arrays.equals(PNG_SIGNATURE, signature), "image " + image + " is a PNG");
        long texels = (png.getInt(16) & 0xFFFFFFFFL) * (png.getInt(20) & 0xFFFFFFFFL);
        int channels = new int[] {1, 0, 3, 3, 2, 0, 4}[png.get(25)];   // grey, -, RGB, palette (as RGB), grey+alpha, -, RGBA
        decoded += texels * channels * Math.max(1, png.get(24) / 8);
        counted += texels * COUNTED_BYTES_PER_TEXEL;
      }
    }
    assertTrue(decoded > 0, glb + " holds no PNG texture");
    return new long[] {decoded, counted};
  }

  /** GPU Photo's export step for the hog: its two files copied into the job folder (the snapshot is not used). */
  private static SceneExport copyOf(Path hog) {
    return (snapshot, options, folder) -> {
      Path json = Files.copy(hog.resolve(JSON_NAME), folder.resolve(JSON_NAME));
      Path glb = Files.copy(hog.resolve(GLB_NAME), folder.resolve(GLB_NAME));
      String sha256 = new ObjectMapper().readTree(json.toFile()).get("gltf").get("sha256").asText();
      return new ScenePackage(glb, json, sha256, Collections.<String, Object>emptyMap());
    };
  }
}
