// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertSame;

import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.Arrays;
import java.util.Collections;
import java.util.concurrent.CompletionException;
import org.junit.jupiter.api.Tag;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import sh3dgpu.install.RendererPin;
import sh3dgpu.sidecar.GpuCheck;
import sh3dgpu.sidecar.Platform;
import sh3dgpu.sidecar.Reason;
import sh3dgpu.sidecar.RendererCommand;
import sh3dgpu.sidecar.RendererCommand.Origin;
import sh3dgpu.sidecar.RendererMessages.Device;
import sh3dgpu.sidecar.RendererMessages.Hello;
import sh3dgpu.sidecar.RendererMessages.RendererError;
import sh3dgpu.sidecar.RendererUnavailableException;
import sh3dgpu.ui.RendererReadiness.Line;
import sh3dgpu.ui.RendererReadiness.Offer;
import sh3dgpu.ui.RendererReadiness.State;

/**
 * The deciders of {@link RendererReadiness} (P3-5 design §5.2, §5.3): the command, the GPU check, the hello, a failed
 * hello and a render's error, each alone. The pin is {@link TestSetup#PIN_JSON}'s (renderer 0.15.0, driver floor
 * 570.65 on Windows), the plugin 0.8.0.
 */
class RendererReadinessTest {
  private static final Platform WINDOWS = Platform.WINDOWS_X64;
  private static final Path FOLDER = Paths.get("Sunroom", "renderer").toAbsolutePath();
  private static final String GPU = "NVIDIA GeForce RTX 3070 Ti";
  private static final String NO_GPU_NOTE = "no CUDA GPU found: renders use the CPU";
  private final RendererPin pin = RendererPin.parse(TestSetup.PIN_JSON);

  // ---- before any download: the GPU check (AC-04-2) ----

  @Test
  @Tag("AC-04-2")
  void test_AC_04_2_no_nvidia_gpu_offers_no_install() {
    assertNull(RendererReadiness.ofCommand(notInstalled(), WINDOWS, pin),
        "no renderer: the GPU check decides, before any download");

    RendererReadiness noDevice = RendererReadiness.ofGpuCheck(GpuCheck.fromSmi(6, "No devices were found", "570.65"),
        pin, WINDOWS);
    RendererReadiness noDriver = RendererReadiness.ofGpuCheck(new GpuCheck(
        (argv, timeoutMs) -> {
          throw new java.io.IOException("not found");
        }, WINDOWS, Collections.<String, String>emptyMap(), FOLDER).check("570.65"), pin, WINDOWS);

    for (RendererReadiness readiness : Arrays.asList(noDevice, noDriver)) {
      assertEquals(State.NO_USABLE_GPU, readiness.state());
      assertEquals(Offer.NONE, readiness.offer(), "nothing to download for a PC that cannot run it");
      assertEquals(Line.NO_NVIDIA_GPU, readiness.line());
    }
    assertArrayEquals(new Object[] {"No devices were found"}, noDevice.arguments(), "nvidia-smi's own words");
    assertArrayEquals(new Object[] {"no NVIDIA driver"}, noDriver.arguments());
  }

  @Test
  @Tag("AC-04-2")
  void test_AC_04_2_a_driver_below_the_floor_offers_no_install() {
    RendererReadiness readiness = RendererReadiness.ofGpuCheck(
        GpuCheck.fromSmi(0, GPU + ", 566.36, 8192", pin.minDriver(WINDOWS)), pin, WINDOWS);

    assertEquals(State.NO_USABLE_GPU, readiness.state());
    assertEquals(Offer.NONE, readiness.offer());
    assertEquals(Line.DRIVER_TOO_OLD, readiness.line());
    assertArrayEquals(new Object[] {"566.36", "570.65"}, readiness.arguments(), "the driver found, then the floor");
  }

  @Test
  void an_unknown_check_offers_the_install_with_the_unchecked_line() {
    RendererReadiness readiness = RendererReadiness.ofGpuCheck(GpuCheck.fromSmi(255, "Failed to initialize NVML",
        "570.65"), pin, WINDOWS);

    assertEquals(State.NO_RENDERER, readiness.state());
    assertEquals(Offer.INSTALL, readiness.offer(), "the renderer's hello decides after the install");
    assertEquals(Line.GPU_UNCHECKED, readiness.line());
    assertArrayEquals(new Object[] {"Failed to initialize NVML", "167", "360"}, readiness.arguments());
  }

  @Test
  void a_gpu_that_passes_is_offered_the_install_with_the_pins_figures_for_its_platform() {
    GpuCheck.Result ok = GpuCheck.fromSmi(0, TestSetup.SMI_OK, "570.65");

    RendererReadiness windows = RendererReadiness.ofGpuCheck(ok, pin, WINDOWS);
    RendererReadiness linux = RendererReadiness.ofGpuCheck(ok, pin, Platform.LINUX_X86_64);

    assertEquals(State.NO_RENDERER, windows.state());
    assertEquals(Offer.INSTALL, windows.offer());
    assertEquals(Line.NO_RENDERER, windows.line());
    assertArrayEquals(new Object[] {"167", "360"}, windows.arguments(), "BL-233: about 167 MB, 360 MB on disk");
    assertArrayEquals(new Object[] {"231", "561"}, linux.arguments());
  }

  @Test
  void megabytes_are_decimal_and_rounded_to_the_nearest() {
    assertEquals("167", RendererReadiness.megabytes(167_390_485L));
    assertEquals("360", RendererReadiness.megabytes(359_532_907L));
    assertEquals("0", RendererReadiness.megabytes(499_999L));
    assertEquals("1", RendererReadiness.megabytes(500_000L));
    assertEquals("2048", RendererReadiness.megabytes(2_048_000_000L), "no grouping of the digits");
  }

  @Test
  void a_folder_without_python_is_offered_the_reinstall_once_the_gpu_passes() {
    RendererCommand leftover = RendererCommand.missing(Origin.INSTALL_FOLDER, FOLDER, Reason.of("noPython",
        "No renderer found", "python.exe", "bin/python", "the install folder"));
    assertNull(RendererReadiness.ofCommand(leftover, WINDOWS, pin), "the GPU check comes first");

    RendererReadiness passes = RendererReadiness.ofGpuCheck(GpuCheck.fromSmi(0, TestSetup.SMI_OK, "570.65"),
        leftover, pin, WINDOWS);
    RendererReadiness noGpu = RendererReadiness.ofGpuCheck(GpuCheck.fromSmi(6, "No devices were found", "570.65"),
        leftover, pin, WINDOWS);

    assertEquals(State.WONT_START, passes.state());
    assertEquals(Offer.REINSTALL, passes.offer());
    assertEquals(FOLDER.toString(), passes.arguments()[0]);
    assertSame(leftover.problemWhy(), passes.arguments()[1]);
    assertEquals(State.NO_USABLE_GPU, noGpu.state(), "no reinstall for a PC that cannot run it");
    assertEquals(State.NO_RENDERER, RendererReadiness.ofGpuCheck(GpuCheck.fromSmi(0, TestSetup.SMI_OK, "570.65"),
        notInstalled(), pin, WINDOWS).state(), "a folder that is not there is installed, not reinstalled");
  }

  // ---- the hello (AC-23-2) ----

  @Test
  @Tag("AC-23-2")
  void test_AC_23_2_an_older_renderer_is_offered_the_install() {
    Hello hello = hello("0.14.0", "621.01");

    RendererReadiness readiness = RendererReadiness.ofHello(hello, installFolder(), pin, WINDOWS, "0.8.0");

    assertEquals(State.OLDER_RENDERER, readiness.state());
    assertEquals(Offer.INSTALL, readiness.offer());
    assertEquals(Line.OLDER_RENDERER, readiness.line());
    assertArrayEquals(new Object[] {"0.8.0", "0.15.0", "0.14.0", "167", "360"}, readiness.arguments(),
        "the plugin, the renderer it needs, the one installed, then the pin's figures");
    assertSame(hello, readiness.hello(), "the device line still names the GPU");
  }

  @Test
  void a_newer_renderer_is_ready_and_never_downgraded() {
    for (String version : new String[] {"0.15.0", "0.16.0", "1.0"}) {
      RendererReadiness readiness = RendererReadiness.ofHello(hello(version, "621.01"), installFolder(), pin,
          WINDOWS, "0.8.0");

      assertEquals(State.READY, readiness.state(), version);
      assertEquals(Offer.NONE, readiness.offer(), version);
      assertEquals(0, readiness.arguments().length);
    }
  }

  @Test
  void a_too_old_developer_renderer_is_unavailable_with_no_offer() {
    RendererCommand variable = RendererCommand.of(Origin.VARIABLE, FOLDER, Collections.singletonList("python"));
    for (RendererCommand developers : Arrays.asList(property(), variable, RendererCommand.of(
        Collections.singletonList("a given renderer")))) {
      RendererReadiness readiness = RendererReadiness.ofHello(hello("0.14.0", "621.01"), developers, pin, WINDOWS,
          "0.8.0");

      assertEquals(State.UNAVAILABLE, readiness.state(), developers.origin().name());
      assertEquals(Offer.NONE, readiness.offer(), "a developer's renderer is never replaced");
      assertEquals(Line.RENDERER_TOO_OLD, readiness.line());
      assertArrayEquals(new Object[] {"0.14.0", GpuPhotoController.MIN_RENDERER}, readiness.arguments());
    }
  }

  @Test
  void a_hello_with_no_gpu_is_no_usable_gpu() {
    for (String version : new String[] {"0.15.0", "0.14.0"}) {
      Hello cpuOnly = new Hello(1, version, "2.10.1", Collections.<Device>emptyList(), false,
          Collections.singletonList(NO_GPU_NOTE));

      RendererReadiness readiness = RendererReadiness.ofHello(cpuOnly, installFolder(), pin, WINDOWS, "0.8.0");

      assertEquals(State.NO_USABLE_GPU, readiness.state(), version);
      assertEquals(Offer.NONE, readiness.offer(), "no download for a PC without a GPU, whatever the version");
      assertEquals(Line.NO_NVIDIA_GPU, readiness.line());
      assertArrayEquals(new Object[] {NO_GPU_NOTE}, readiness.arguments(), "the renderer's own words");
    }
  }

  @Test
  void a_hello_whose_driver_is_below_the_floor_is_no_usable_gpu_naming_the_floor() {
    Hello old = hello("0.15.0", "566.36");

    RendererReadiness readiness = RendererReadiness.ofHello(old, installFolder(), pin, WINDOWS, "0.8.0");

    assertEquals(State.NO_USABLE_GPU, readiness.state());
    assertEquals(Offer.NONE, readiness.offer());
    assertEquals(Line.DRIVER_TOO_OLD, readiness.line());
    assertArrayEquals(new Object[] {"566.36", "570.65"}, readiness.arguments());
    assertSame(old, readiness.hello());
  }

  @Test
  void a_hello_driver_that_cannot_be_read_does_not_block() {
    // Review Focus 4: the renderer's own driver-too-old is the net.
    for (String driver : new String[] {null, "n/a", "", "570.65a"}) {
      RendererReadiness readiness = RendererReadiness.ofHello(hello("0.15.0", driver), installFolder(), pin,
          WINDOWS, "0.8.0");

      assertEquals(State.READY, readiness.state(), "driver " + driver);
    }
    assertEquals(State.READY, RendererReadiness.ofHello(hello("0.15.0", "570.124.06"), installFolder(), pin,
        Platform.LINUX_X86_64, "0.8.0").state(), "570.124.06 is above Linux's 570.26");
  }

  // ---- a hello that failed ----

  @ParameterizedTest
  @ValueSource(strings = {"cannotStart", "exitedBeforeHello", "closedOutputBeforeHello", "noHello", "notProtocol",
      "notHello", "wrongProtocol", "startError", "noPython"})
  void each_wont_start_key_offers_the_reinstall_of_the_plugins_own_renderer_only(String key) {
    Reason why = Reason.of(key, "the renderer could not start (" + key + ")", "a", "b", "c");

    RendererReadiness own = RendererReadiness.ofFailure(new RendererUnavailableException(why), installFolder());
    RendererReadiness wrapped = RendererReadiness.ofFailure(
        new CompletionException(new RendererUnavailableException(why)), installFolder());
    RendererReadiness developers = RendererReadiness.ofFailure(new RendererUnavailableException(why), property());

    assertEquals(State.WONT_START, own.state());
    assertEquals(Offer.REINSTALL, own.offer());
    assertEquals(Line.WONT_START, own.line());
    assertArrayEquals(new Object[] {FOLDER.toString(), why}, own.arguments(), "the folder, then why");
    assertEquals(State.WONT_START, wrapped.state(), "as the hello's future delivers it");
    assertEquals(State.UNAVAILABLE, developers.state());
    assertEquals(Offer.NONE, developers.offer());
    assertEquals(Line.UNAVAILABLE, developers.line());
    assertArrayEquals(new Object[] {why}, developers.arguments());
  }

  @Test
  void the_wont_start_keys_are_the_nine_of_the_design() {
    assertEquals(Arrays.asList("cannotStart", "exitedBeforeHello", "closedOutputBeforeHello", "noHello",
        "notProtocol", "notHello", "wrongProtocol", "startError", "noPython"), RendererReadiness.WONT_START_KEYS);
  }

  @Test
  void another_failure_is_unavailable_with_no_offer() {
    Reason closed = Reason.of("clientClosed", "The renderer client is closed");

    RendererReadiness readiness = RendererReadiness.ofFailure(new RendererUnavailableException(closed),
        installFolder());
    RendererReadiness bug = RendererReadiness.ofFailure(new IllegalStateException("boom"), installFolder());

    assertEquals(State.UNAVAILABLE, readiness.state());
    assertEquals(Offer.NONE, readiness.offer());
    assertArrayEquals(new Object[] {closed}, readiness.arguments());
    assertEquals(State.UNAVAILABLE, bug.state());
    assertEquals("failed", ((Reason) bug.arguments()[0]).key(), "not the client's reason: the renderer failed");
  }

  // ---- a render's error ----

  @Test
  void driver_too_old_from_a_render_is_no_usable_gpu_naming_no_floor() {
    RendererReadiness readiness = RendererReadiness.ofRendererError(new RendererError(RendererError.DRIVER_TOO_OLD,
        RendererError.DRIVER_TOO_OLD, "CUDA_ERROR_UNSUPPORTED_PTX_VERSION"));

    assertEquals(State.NO_USABLE_GPU, readiness.state());
    assertEquals(Offer.NONE, readiness.offer());
    assertEquals(Line.DRIVER_TOO_OLD_RENDERER, readiness.line());
    assertEquals(0, readiness.arguments().length);
  }

  @Test
  void no_device_from_a_render_is_no_usable_gpu() {
    RendererReadiness readiness = RendererReadiness.ofRendererError(new RendererError(RendererError.NO_DEVICE,
        RendererError.NO_DEVICE, "the device is gpu and there is no CUDA GPU"));

    assertEquals(State.NO_USABLE_GPU, readiness.state());
    assertEquals(Offer.NONE, readiness.offer());
    assertEquals(Line.NO_NVIDIA_GPU, readiness.line());
    assertArrayEquals(new Object[] {"the device is gpu and there is no CUDA GPU"}, readiness.arguments());
  }

  @ParameterizedTest
  @ValueSource(strings = {"out-of-memory", "too-large", "bad-scene", "internal", "busy", "bad-message", "new-code"})
  void other_render_errors_leave_the_readiness_alone(String code) {
    assertNull(RendererReadiness.ofRendererError(new RendererError(code, code, "words")));
  }

  // ---- the command ----

  @Test
  void a_null_platform_is_unsupported() {
    for (RendererCommand command : Arrays.asList(notInstalled(), installFolder())) {
      RendererReadiness readiness = RendererReadiness.ofCommand(command, null, pin);

      assertEquals(State.UNSUPPORTED, readiness.state());
      assertEquals(Offer.NONE, readiness.offer(), "no zip is built for it");
      assertEquals(Line.UNSUPPORTED, readiness.line());
    }
    assertEquals(State.UNSUPPORTED, RendererReadiness.ofGpuCheck(GpuCheck.fromSmi(0, TestSetup.SMI_OK, "570.65"),
        pin, null).state());
    assertNull(RendererReadiness.ofCommand(property(), null, pin), "a developer's renderer says hello anywhere");
  }

  @Test
  void a_developers_renderer_that_is_not_there_is_unavailable_with_no_offer() {
    Reason why = Reason.of("notInstalled", "No renderer found", FOLDER.toString(), "system property");
    RendererCommand missing = RendererCommand.missing(Origin.PROPERTY, FOLDER, why);

    RendererReadiness readiness = RendererReadiness.ofCommand(missing, WINDOWS, pin);

    assertEquals(State.UNAVAILABLE, readiness.state());
    assertEquals(Offer.NONE, readiness.offer());
    assertArrayEquals(new Object[] {why}, readiness.arguments());
    assertNull(RendererReadiness.ofCommand(installFolder(), WINDOWS, pin), "installed: the hello decides");
    assertNull(RendererReadiness.ofCommand(property(), WINDOWS, pin), "installed: the hello decides");
  }

  @Test
  void checking_and_installing_offer_nothing() {
    assertEquals(State.CHECKING, RendererReadiness.checking().state());
    assertEquals(Offer.NONE, RendererReadiness.checking().offer());
    assertEquals(State.INSTALLING, RendererReadiness.installing().state());
    assertEquals(Offer.NONE, RendererReadiness.installing().offer());
  }

  // ---- helpers ----

  private static Hello hello(String version, String driver) {
    return new Hello(1, version, "2.10.1", Collections.singletonList(new Device(GPU, 8191, driver)), true,
        Collections.<String>emptyList());
  }

  private static RendererCommand installFolder() {
    return RendererCommand.of(Origin.INSTALL_FOLDER, FOLDER, Collections.singletonList("python.exe"));
  }

  private static RendererCommand property() {
    return RendererCommand.of(Origin.PROPERTY, FOLDER, Collections.singletonList("python.exe"));
  }

  private static RendererCommand notInstalled() {
    return RendererCommand.missing(Origin.INSTALL_FOLDER, FOLDER, Reason.of("notInstalled",
        "No renderer found: " + FOLDER + " does not exist (the install folder)", FOLDER.toString(),
        "the install folder"));
  }
}
