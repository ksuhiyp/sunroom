// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.sidecar;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.text.MessageFormat;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Enumeration;
import java.util.List;
import java.util.Locale;
import java.util.ResourceBundle;
import org.junit.jupiter.api.Test;

/** The keyed reasons the renderer cannot be used: every key has a text in package.properties, the English stays. */
class ReasonTest {
  private static final ResourceBundle LABELS = ResourceBundle.getBundle("sh3dgpu.plugin.package", Locale.ROOT);

  /** The reason as the dialog shows it: its key's text in package.properties, filled with its arguments. */
  static String text(Reason why) {
    return MessageFormat.format(LABELS.getString(why.labelKey()), why.arguments());
  }

  @Test
  void everyKeyHasATextThatFormats() {
    assertFalse(Reason.LABEL_KEYS.isEmpty());
    for (String labelKey : Reason.LABEL_KEYS) {
      assertTrue(LABELS.containsKey(labelKey), labelKey + " is missing from package.properties");
      String pattern = LABELS.getString(labelKey);
      assertFalse(pattern.contains("'"), labelKey + ": a MessageFormat pattern has no single quote");
      Object[] samples = new Object[new MessageFormat(pattern).getFormatsByArgumentIndex().length];
      for (int i = 0; i < samples.length; i++) {
        samples[i] = "<sample" + i + ">";
      }

      String text = MessageFormat.format(pattern, samples);

      assertFalse(text.contains("{") || text.contains("}"), labelKey + " leaves a placeholder: " + text);
      for (Object sample : samples) {
        assertTrue(text.contains((String) sample), labelKey + " does not show " + sample + ": " + text);
      }
    }
  }

  @Test
  void packagePropertiesHoldsNoReasonTextThatNoKeyDeclares() {
    List<String> stray = new ArrayList<String>();
    for (Enumeration<String> keys = LABELS.getKeys(); keys.hasMoreElements(); ) {
      String key = keys.nextElement();
      if (key.startsWith(Reason.PREFIX) && !Reason.LABEL_KEYS.contains(key)) {
        stray.add(key);
      }
    }
    assertEquals(Collections.emptyList(), stray);
  }

  @Test
  void noReasonTextUsesTheProtocolsWords() {
    List<String> jargon = new ArrayList<String>();
    for (Enumeration<String> keys = LABELS.getKeys(); keys.hasMoreElements(); ) {
      String key = keys.nextElement();
      String text = LABELS.getString(key).toLowerCase(Locale.ROOT);
      if (key.startsWith(Reason.PREFIX)
          && (text.contains("hello") || text.contains("protocol v1") || text.contains("bye"))) {
        jargon.add(key);
      }
    }
    Collections.sort(jargon);
    assertEquals(Collections.emptyList(), jargon, "BL-205: these texts use the protocol's words");
  }

  @Test
  void anUndeclaredKeyIsRefused() {
    assertThrows(IllegalArgumentException.class, () -> Reason.of("noSuchReason", "English"));
    assertThrows(IllegalArgumentException.class, () -> Reason.of(Reason.PREFIX + "noHello", "English"));
  }

  @Test
  void aNumberIsRefusedAsAnArgumentBecauseMessageFormatWouldGroupItsDigits() {
    assertThrows(IllegalArgumentException.class, () -> Reason.of("exited", "The renderer exited with code 1", 1));
    assertThrows(IllegalArgumentException.class, () -> Reason.of("exited", "English", Long.valueOf(1)));
  }

  @Test
  void anExitCodeShowsAsTheLogWritesItNotDigitGrouped() {
    int crash = -1073741819;   // 0xC0000005, a Windows access violation, as Java reads the exit code

    Reason beforeHello = Reason.of("exitedBeforeHello", "The renderer exited with code " + crash + " before its hello",
        String.valueOf(crash));
    Reason afterHello = Reason.of("exited", "The renderer exited with code " + crash, String.valueOf(crash));

    assertEquals("The renderer exited with code -1073741819 before it answered", text(beforeHello));
    assertEquals("The renderer exited with code -1073741819", text(afterHello));
    assertEquals("The renderer is for another version of GPU Photo (it speaks version 1000; this plugin needs 1)",
        text(Reason.of("wrongProtocol", "English", "1000", "1")));
  }

  @Test
  void aReasonKeepsItsKeyItsArgumentsAndTheEnglishForTheLog() {
    Object[] given = {"60 s"};
    Reason why = Reason.of("noHello", "The renderer sent no hello within 60 s", given);

    assertEquals("noHello", why.key());
    assertEquals("GPU_PHOTO.why.noHello", why.labelKey());
    assertEquals("The renderer sent no hello within 60 s", why.english());
    assertEquals(why.english(), why.toString());
    assertArrayEquals(new Object[] {"60 s"}, why.arguments());
    assertEquals("The renderer did not answer within 60 s", text(why));
    given[0] = "changed";
    why.arguments()[0] = "changed";
    assertArrayEquals(new Object[] {"60 s"}, why.arguments(), "the arguments are copied in and out");
  }

  @Test
  void everyLabelKeyIsThePrefixAndADeclaredKey() {
    for (String labelKey : Reason.LABEL_KEYS) {
      assertTrue(labelKey.startsWith(Reason.PREFIX), labelKey);
      Reason.of(labelKey.substring(Reason.PREFIX.length()), "English");   // declared: does not throw
    }
  }
}
