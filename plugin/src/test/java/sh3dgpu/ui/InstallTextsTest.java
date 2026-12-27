// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.Locale;
import java.util.ResourceBundle;
import org.junit.jupiter.api.Test;
import sh3dgpu.install.InstallFailure;
import sh3dgpu.install.InstallFailure.Kind;
import sh3dgpu.install.PinnedZip;
import sh3dgpu.install.RendererInstaller.Outcome;
import sh3dgpu.install.RendererInstaller.Step;
import sh3dgpu.install.RendererPin;
import sh3dgpu.sidecar.Platform;

/** The install window's lines and failure sentences (P3-5 design section 5.4). */
class InstallTextsTest {
  private final RendererPin pin = RendererPin.parse(TestSetup.PIN_JSON);
  private final PinnedZip zip = pin.zip(Platform.WINDOWS_X64);
  private final InstallTexts texts = new InstallTexts(ResourceBundle.getBundle("sh3dgpu.plugin.package", Locale.ROOT));

  private static final String ROUTE = "Download sunroom-renderer-0.15.0-windows-x64.zip from "
      + "https://example.invalid/releases/tag/v0.8.0 in your browser, then choose Install from a file\u2026.";

  private String failure(Kind kind, Object... arguments) {
    return texts.failure(new InstallFailure(kind, null, arguments), zip, pin.release());
  }

  @Test
  void theHeaderSaysWhatItDownloadsAndTakes() {
    assertEquals("Renderer 0.15.0: about 167 MB to download, 360 MB on disk", texts.header(pin, Platform.WINDOWS_X64));
  }

  @Test
  void theStepLines() {
    assertEquals("Checking the free space\u2026", line(Step.SPACE));
    assertEquals("Downloading\u2026", line(Step.DOWNLOAD));
    assertEquals("Downloading 98 of 167 MB", texts.line(Step.DOWNLOAD, 98_000_000L, 167_390_485L, -1, null, null));
    assertEquals("Checking the download\u2026", line(Step.CHECK));
    assertEquals("Unpacking\u2026", line(Step.UNPACK));
    assertEquals("Unpacking\u2026 120 of 360 MB", texts.line(Step.UNPACK, 120_000_000L, 359_532_907L, -1, null, null));
    assertEquals("Testing the renderer\u2026", line(Step.TEST));
    assertEquals("Putting the renderer in place\u2026", line(Step.SWAP));
    assertEquals("", line(Step.DONE));
  }

  @Test
  void thePrewarmLines() {
    assertEquals("Checking the GPU\u2026", line(Step.PREWARM));
    assertEquals("Preparing the GPU\u2026 1:12", texts.line(Step.PREWARM, 0, 0, 72_400, null, null));
    assertEquals("Preparing the GPU\u2026 1:12 (step 3 of 8)", texts.line(Step.PREWARM, 0, 0, 72_400, 2, 8));
    assertEquals("Preparing the GPU\u2026 0:05", texts.line(Step.PREWARM, 0, 0, 5_000, 2, null));
  }

  private String line(Step step) {
    return texts.line(step, 0, 0, -1, null, null);
  }

  @Test
  void eachDownloadFailureEndsWithTheManualRoute() {
    assertEquals("The renderer could not be downloaded (Connection refused).\n" + ROUTE,
        failure(Kind.NETWORK, "Connection refused"));
    assertEquals("The renderer could not be downloaded.\n" + ROUTE, failure(Kind.NETWORK, new Object[] {null}));
    assertEquals("The renderer could not be downloaded: the server answered 404.\n" + ROUTE,
        failure(Kind.HTTP_STATUS, 404));
    assertEquals("The renderer could not be downloaded: it was sent on to an address that is not allowed "
        + "(http://x/y).\n" + ROUTE, failure(Kind.REDIRECT_REFUSED, "http://x/y"));
    assertEquals("The renderer could not be downloaded: it was sent on more than 5 times.\n" + ROUTE,
        failure(Kind.TOO_MANY_REDIRECTS, 5));
    assertEquals("The download has the wrong size: 12 bytes instead of 167390485.\n" + ROUTE,
        failure(Kind.WRONG_SIZE, 167_390_485L, 12L));
    assertEquals("The downloaded sunroom.zip does not have the expected checksum, so it was deleted.\n" + ROUTE,
        failure(Kind.WRONG_HASH, "sunroom.zip"));
    for (Kind kind : Kind.values()) {
      InstallFailure any = new InstallFailure(kind, null, 1L, 2L);
      assertEquals(any.manualRoute(), texts.failure(any, zip, pin.release()).endsWith(ROUTE), kind.name());
    }
  }

  @Test
  void theOtherFailures() {
    assertEquals("Not enough free space: the renderer needs 627 MB free on the drive of C:\\Sunroom. Free some space, "
        + "then choose Try again.", failure(Kind.NO_SPACE, 626_900_000L, "C:\\Sunroom"));
    assertEquals("This is not the renderer GPU Photo 0.8.0 needs: sunroom-renderer-0.15.0-windows-x64.zip",
        failure(Kind.NOT_PINNED, "0.8.0", "sunroom-renderer-0.15.0-windows-x64.zip"));
    assertEquals("The renderer zip could not be unpacked: a name outside renderer/",
        failure(Kind.BAD_ZIP, "a name outside renderer/"));
    assertEquals("The new renderer did not start: ImportError: no luxcore",
        failure(Kind.SMOKE_FAILED, "Traceback:\n  File x\nImportError: no luxcore\n\n"));
    assertEquals("Another Sweet Home 3D is running the renderer. Close it, then choose Try again.",
        failure(Kind.IN_USE_OTHER_SH3D, "C:\\Sunroom\\renderer"));
    assertEquals("The renderer is in use. Close the programs that use it, then choose Try again.\nDetails: C:\\r",
        failure(Kind.IN_USE_FOLDER, "C:\\r"));
    assertEquals("The new renderer could not be put in place.\nDetails: GPU Photo is busy",
        failure(Kind.SWAP_FAILED, "GPU Photo is busy"));
    assertEquals("Another Sweet Home 3D is installing the renderer.", failure(Kind.INSTALLING_ELSEWHERE));
    assertEquals("The renderer could not be installed.\nDetails: disk full", failure(Kind.IO, "disk full"));
    assertEquals("The renderer could not be installed.", failure(Kind.IO));
  }

  @Test
  void aLongReasonShowsItsLastLineCapped() {
    StringBuilder longLine = new StringBuilder();
    for (int i = 0; i < 500; i++) {
      longLine.append('x');
    }
    String shown = failure(Kind.SMOKE_FAILED, "first\n" + longLine + "\n \n");
    assertTrue(shown.endsWith(longLine.substring(0, 200)), shown);
    assertEquals("The new renderer did not start: ".length() + 200, shown.length());
    assertEquals("The renderer could not be downloaded (last).\n" + ROUTE, failure(Kind.NETWORK, "first\nlast\n"));
  }

  @Test
  void eachOutcomeAndAStop() {
    assertEquals("The renderer is installed.", texts.outcome(Outcome.INSTALLED, null));
    String later = "The renderer is installed. The first render prepares the GPU, which takes a few minutes.";
    assertEquals(later, texts.outcome(Outcome.INSTALLED_NOT_PREWARMED, "stopped"));
    assertEquals(later, texts.outcome(Outcome.INSTALLED_NOT_PREWARMED, null));
    assertEquals("The renderer is installed, but the GPU could not be prepared: out of memory\nThe first render "
        + "prepares it.", texts.outcome(Outcome.INSTALLED_NOT_PREWARMED, "Traceback\nout of memory\n"));
    assertEquals("The renderer is installed, but it finds no GPU it can use. GPU Photo needs an NVIDIA graphics card "
        + "with a recent driver.", texts.outcome(Outcome.INSTALLED_NO_USABLE_GPU, null));
    assertEquals("Stopped. The renderer was not installed.", texts.stopped());
  }
}
