// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assumptions.assumeTrue;

import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

/** The GPU check before a download (AC-04-2, spec section 5.2). */
class GpuCheckTest {
  private static final String FLOOR = "570.65";
  private static final String SYSTEM32 = "C:\\Windows\\System32\\nvidia-smi.exe";
  private static final List<String> QUERY = Arrays.asList(
      "--query-gpu=name,driver_version,memory.total", "--format=csv,noheader,nounits");
  private static final String PROC =
      "NVRM version: NVIDIA UNIX x86_64 Kernel Module  570.124.06  Thu Feb 13 10:11:12 UTC 2025\n"
          + "GCC version:  gcc version 13.3.0\n";

  @TempDir
  Path folder;

  private final List<List<String>> runs = new ArrayList<List<String>>();

  private static void assertGpu(GpuCheck.Result result, GpuCheck.Kind kind, String name, String driver,
      Integer memoryMB, String floor) {
    assertEquals(kind, result.kind(), result.detail());
    assertEquals(name, result.gpuName());
    assertEquals(driver, result.driver());
    assertEquals(memoryMB, result.memoryMB());
    assertEquals(floor, result.floor());
  }

  @Test
  void one_gpu_is_ok() {
    GpuCheck.Result result = GpuCheck.fromSmi(0, "NVIDIA GeForce RTX 3070 Ti, 576.88, 8192\n", FLOOR);

    assertGpu(result, GpuCheck.Kind.OK, "NVIDIA GeForce RTX 3070 Ti", "576.88", 8192, FLOOR);
    assertEquals("NVIDIA GeForce RTX 3070 Ti, 576.88, 8192", result.detail());
  }

  @Test
  void of_two_gpus_the_first_line_wins() {
    GpuCheck.Result result = GpuCheck.fromSmi(0,
        "NVIDIA GeForce RTX 3070 Ti, 576.88, 8192\nNVIDIA GeForce GTX 1060, 566.36, 6144\n", FLOOR);

    assertGpu(result, GpuCheck.Kind.OK, "NVIDIA GeForce RTX 3070 Ti", "576.88", 8192, FLOOR);
  }

  @Test
  void windows_crlf_and_padding_are_trimmed() {
    GpuCheck.Result result = GpuCheck.fromSmi(0, "  NVIDIA GeForce RTX 3070 Ti ,  576.88 , 8192 \r\n", FLOOR);

    assertGpu(result, GpuCheck.Kind.OK, "NVIDIA GeForce RTX 3070 Ti", "576.88", 8192, FLOOR);
  }

  @Test
  void no_devices_is_no_gpu() {
    GpuCheck.Result result = GpuCheck.fromSmi(6, "No devices were found\r\n", FLOOR);

    assertGpu(result, GpuCheck.Kind.NO_GPU, null, null, null, FLOOR);
    assertEquals("No devices were found", result.detail());
  }

  @Test
  void a_driver_that_does_not_answer_is_no_gpu() {
    String line = "NVIDIA-SMI has failed because it couldn't communicate with the NVIDIA driver.";

    GpuCheck.Result result = GpuCheck.fromSmi(9, line + " Make sure it is installed.\n\n", FLOOR);

    assertGpu(result, GpuCheck.Kind.NO_GPU, null, null, null, FLOOR);
    assertTrue(result.detail().startsWith(line), result.detail());
  }

  @Test
  void another_failure_of_nvidia_smi_is_unknown() {
    GpuCheck.Result result = GpuCheck.fromSmi(18, "Failed to initialize NVML: Driver/library version mismatch\n", FLOOR);

    assertGpu(result, GpuCheck.Kind.UNKNOWN, null, null, null, FLOOR);
    assertEquals("Failed to initialize NVML: Driver/library version mismatch", result.detail());
  }

  @Test
  void test_AC_04_2_a_driver_below_the_floor_is_too_old() {
    GpuCheck.Result result = GpuCheck.fromSmi(0, "NVIDIA GeForce RTX 3070 Ti, 566.36, 8192\n", FLOOR);

    assertGpu(result, GpuCheck.Kind.DRIVER_TOO_OLD, "NVIDIA GeForce RTX 3070 Ti", "566.36", 8192, FLOOR);
  }

  @Test
  void a_three_part_driver_is_compared_number_by_number() {
    GpuCheck.Result result = GpuCheck.fromSmi(0, "NVIDIA GeForce RTX 3070 Ti, 570.124.06, 8192\n", "570.26");

    assertGpu(result, GpuCheck.Kind.OK, "NVIDIA GeForce RTX 3070 Ti", "570.124.06", 8192, "570.26");
  }

  @Test
  void a_driver_field_that_is_not_dotted_numbers_is_unknown() {
    for (String text : new String[] {"GPU, [N/A], 8192\n", "GPU, , 8192\n", "no commas here\n", ""}) {
      GpuCheck.Result result = GpuCheck.fromSmi(0, text, FLOOR);

      assertEquals(GpuCheck.Kind.UNKNOWN, result.kind(), text);
      assertNull(result.driver(), text);
    }
  }

  @Test
  void a_memory_field_that_is_not_a_number_leaves_the_driver_to_decide() {
    GpuCheck.Result result = GpuCheck.fromSmi(0, "GPU, 576.88, [N/A]\n", FLOOR);

    assertGpu(result, GpuCheck.Kind.OK, "GPU", "576.88", null, FLOOR);
  }

  @Test
  void the_recorded_outputs_of_windows_and_wsl_are_ok() throws IOException {
    for (String fixture : new String[] {"smi-windows.txt", "smi-wsl.txt"}) {
      for (String floor : new String[] {"570.65", "570.26"}) {
        GpuCheck.Result result = GpuCheck.fromSmi(0, resource(fixture), floor);

        assertGpu(result, GpuCheck.Kind.OK, "NVIDIA GeForce RTX 3070 Ti", "621.47", 8192, floor);
      }
    }
  }

  @Test
  void windows_asks_system32_first() {
    GpuCheck.Result result = windows(argv -> new GpuCheck.Output(0, "GPU, 576.88, 8192\r\n")).check(FLOOR);

    assertGpu(result, GpuCheck.Kind.OK, "GPU", "576.88", 8192, FLOOR);
    assertEquals(Collections.singletonList(argv(SYSTEM32)), runs);
  }

  @Test
  void windows_tries_the_path_after_system32() {
    GpuCheck.Result result = windows(argv -> {
      if (argv.get(0).equals(SYSTEM32)) {
        throw new IOException("Cannot run program");
      }
      return new GpuCheck.Output(0, "GPU, 576.88, 8192\r\n");
    }).check(FLOOR);

    assertGpu(result, GpuCheck.Kind.OK, "GPU", "576.88", 8192, FLOOR);
    assertEquals(Arrays.asList(argv(SYSTEM32), argv("nvidia-smi")), runs);
  }

  @Test
  void windows_without_nvidia_smi_has_no_gpu() {
    GpuCheck.Result result = windows(argv -> {
      throw new IOException("Cannot run program");
    }).check(FLOOR);

    assertGpu(result, GpuCheck.Kind.NO_GPU, null, null, null, FLOOR);
    assertEquals("no NVIDIA driver", result.detail());
    assertEquals(2, runs.size());
  }

  @Test
  void linux_without_nvidia_smi_reads_the_driver_from_proc() throws IOException {
    Path proc = folder.resolve("version");
    Files.write(proc, PROC.getBytes(StandardCharsets.UTF_8));

    GpuCheck.Result result = linux(argv -> {
      throw new IOException("Cannot run program");
    }, proc).check("570.26");

    assertGpu(result, GpuCheck.Kind.OK, null, "570.124.06", null, "570.26");
    assertEquals(Collections.singletonList(argv("nvidia-smi")), runs);
  }

  @Test
  void linux_with_an_old_driver_in_proc_is_too_old() throws IOException {
    Path proc = folder.resolve("version");
    Files.write(proc, PROC.getBytes(StandardCharsets.UTF_8));

    GpuCheck.Result result = linux(argv -> {
      throw new IOException("Cannot run program");
    }, proc).check("575.51");

    assertGpu(result, GpuCheck.Kind.DRIVER_TOO_OLD, null, "570.124.06", null, "575.51");
  }

  @Test
  void linux_without_nvidia_smi_or_proc_has_no_gpu() {
    GpuCheck.Result result = linux(argv -> {
      throw new IOException("Cannot run program");
    }, folder.resolve("absent")).check("570.26");

    assertGpu(result, GpuCheck.Kind.NO_GPU, null, null, null, "570.26");
    assertEquals("no NVIDIA driver", result.detail());
  }

  @Test
  void linux_with_a_proc_file_that_names_no_driver_is_unknown() throws IOException {
    Path proc = folder.resolve("version");
    Files.write(proc, "something else\n".getBytes(StandardCharsets.UTF_8));

    GpuCheck.Result result = linux(argv -> {
      throw new IOException("Cannot run program");
    }, proc).check("570.26");

    assertGpu(result, GpuCheck.Kind.UNKNOWN, null, null, null, "570.26");
  }

  @Test
  void the_open_kernel_module_s_driver_is_read_too() {
    assertEquals("570.124.06", GpuCheck.driverFromProc(PROC));
    assertEquals("575.51.02", GpuCheck.driverFromProc(
        "NVRM version: NVIDIA UNIX Open Kernel Module for x86_64  575.51.02  Release Build  (dvs@host)\n"));
    assertNull(GpuCheck.driverFromProc("GCC version:  gcc version 13.3.0\n"));
  }

  @Test
  void a_timeout_is_unknown_and_not_retried() {
    GpuCheck.Result result = windows(argv -> {
      throw new GpuCheck.Timeout(argv.get(0) + " did not finish within 10000 ms");
    }).check(FLOOR);

    assertGpu(result, GpuCheck.Kind.UNKNOWN, null, null, null, FLOOR);
    assertEquals(SYSTEM32 + " did not finish within 10000 ms", result.detail());
    assertEquals(1, runs.size());
  }

  @Test
  void the_real_run_of_a_program_that_does_not_end_is_a_timeout() {
    assumeTrue(Files.isExecutable(Paths.get("/bin/sh")), "needs /bin/sh");

    GpuCheck.Timeout failure = assertThrows(GpuCheck.Timeout.class,
        () -> GpuCheck.runProcess(Arrays.asList("/bin/sh", "-c", "exec sleep 60"), 300, 1024));

    assertEquals("/bin/sh did not finish within 300 ms", failure.getMessage());
  }

  @Test
  void the_real_run_keeps_only_so_many_bytes() throws IOException, InterruptedException {
    assumeTrue(Files.isExecutable(Paths.get("/bin/sh")), "needs /bin/sh");

    GpuCheck.Output output = GpuCheck.runProcess(Arrays.asList("/bin/sh", "-c", "echo abcdef; exit 3"), 10_000, 4);

    assertEquals("abcd", output.text());
    assertEquals(3, output.exitCode());
  }

  private interface Script {
    GpuCheck.Output answer(List<String> argv) throws IOException;
  }

  private GpuCheck.Runner recording(Script script) {
    return (argv, timeoutMs) -> {
      assertEquals(10_000, timeoutMs);
      runs.add(new ArrayList<String>(argv));
      return script.answer(argv);
    };
  }

  private GpuCheck windows(Script script) {
    Map<String, String> env = Collections.singletonMap("SystemRoot", "C:\\Windows");
    return new GpuCheck(recording(script), Platform.WINDOWS_X64, env, folder.resolve("absent"));
  }

  private GpuCheck linux(Script script, Path proc) {
    return new GpuCheck(recording(script), Platform.LINUX_X86_64, Collections.<String, String>emptyMap(), proc);
  }

  private static List<String> argv(String program) {
    List<String> argv = new ArrayList<String>();
    argv.add(program);
    argv.addAll(QUERY);
    return argv;
  }

  private static String resource(String name) throws IOException {
    try (InputStream in = GpuCheckTest.class.getResourceAsStream(name)) {
      byte[] bytes = new byte[4096];
      int length = 0;
      for (int n = in.read(bytes); n >= 0 && length < bytes.length; n = in.read(bytes, length, bytes.length - length)) {
        length += n;
      }
      return new String(bytes, 0, length, StandardCharsets.UTF_8);
    }
  }
}
