// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.ui;

import java.awt.Color;
import java.awt.Cursor;
import java.awt.Font;
import java.awt.Insets;
import java.awt.font.TextAttribute;
import java.net.URI;
import java.util.Collections;
import java.util.Objects;
import javax.swing.JButton;
import sh3dgpu.sidecar.PluginLog;

/**
 * A button drawn as a link that opens an address in the system's browser: the render windows' "Rendered with
 * LuxCoreRender" (BL-263). No border and no fill, an underlined text and the hand cursor; it stays a button, so the
 * keyboard reaches and presses it. The tooltip is always the address, so a user whose system opens no browser can
 * still read it; a browser that cannot be started adds one line to {@code plugin.log} and nothing else.
 */
final class CreditLink extends JButton {
  /** LuxCoreRender's own site. */
  static final URI LUXCORE = URI.create("https://luxcorerender.org");

  private static final Color LINK_COLOR = new Color(0x00, 0x56, 0xB3);

  private final URI address;
  private SystemOpener opener;

  CreditLink(String text, URI address, SystemOpener opener) {
    super(text);
    this.address = Objects.requireNonNull(address, "address");
    setOpener(opener);
    setToolTipText(address.toString());
    setBorderPainted(false);
    setContentAreaFilled(false);
    setMargin(new Insets(0, 0, 0, 0));
    setForeground(LINK_COLOR);
    Font font = getFont();
    setFont(font.deriveFont(Collections.singletonMap(TextAttribute.UNDERLINE, TextAttribute.UNDERLINE_ON)));
    setCursor(Cursor.getPredefinedCursor(Cursor.HAND_CURSOR));
    addActionListener(event -> browse());
  }

  /** Replaces what the link opens the address with (a test's: no browser). */
  void setOpener(SystemOpener replacement) {
    opener = Objects.requireNonNull(replacement, "opener");
  }

  /** On a thread of its own: starting a browser can block. */
  private void browse() {
    SystemOpener used = opener;
    Thread thread = new Thread(() -> {
      try {
        used.browse(address);
      } catch (Throwable failure) {   // no browser, or one that cannot start: the tooltip has the address
        PluginLog.session().line("Could not open " + address + " in a browser: " + PluginLog.describe(failure));
      }
    }, "Sunroom open link");
    thread.setDaemon(true);
    thread.start();
  }
}
