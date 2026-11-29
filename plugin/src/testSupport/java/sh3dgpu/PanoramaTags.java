// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.zip.CRC32;
import java.util.zip.InflaterInputStream;

/**
 * Reads the XMP packet a saved panorama carries (AC-16-2): the {@code iTXt} chunk of a PNG whose keyword is
 * {@code XML:com.adobe.xmp}, or the XMP APP1 segment of a JPEG. Plain Java, shared by the WSL tests and the Windows
 * tests (source set {@code testSupport}); it reads the bytes itself, so it checks the file and not what ImageIO
 * makes of it. ImageIO does not check a PNG chunk's CRC, but libpng, Pillow and the viewers do, so the XMP chunk's
 * CRC is recomputed here and a file whose chunk fails it is an {@link IOException}, not a file with tags.
 */
public final class PanoramaTags {
  private static final byte[] PNG_SIGNATURE = {(byte) 0x89, 'P', 'N', 'G', 0x0D, 0x0A, 0x1A, 0x0A};
  private static final String PNG_XMP_KEYWORD = "XML:com.adobe.xmp";
  private static final byte[] JPEG_XMP_HEADER = "http://ns.adobe.com/xap/1.0/\0".getBytes(StandardCharsets.US_ASCII);
  private static final int MARKER = 0xFF;
  private static final int SOI = 0xD8;
  private static final int SOS = 0xDA;
  private static final int APP1 = 0xE1;
  private static final int EOI = 0xD9;

  private PanoramaTags() {
  }

  /**
   * The XMP packet of the PNG or JPEG {@code file} as text (UTF-8), or null when the file has none or is neither.
   *
   * @throws IOException if the file cannot be read, or its PNG's XMP chunk has a wrong CRC
   */
  public static String xmp(Path file) throws IOException {
    byte[] bytes = Files.readAllBytes(file);
    if (startsWith(bytes, 0, PNG_SIGNATURE)) {
      return pngXmp(bytes);
    }
    if (bytes.length >= 2 && (bytes[0] & 0xFF) == MARKER && (bytes[1] & 0xFF) == SOI) {
      return jpegXmp(bytes);
    }
    return null;
  }

  private static String pngXmp(byte[] bytes) throws IOException {
    int at = PNG_SIGNATURE.length;
    while (at + 12 <= bytes.length) {
      int length = int32(bytes, at);
      String type = new String(bytes, at + 4, 4, StandardCharsets.US_ASCII);
      int data = at + 8;
      if ("iTXt".equals(type) && length >= 0 && data + length + 4 <= bytes.length) {
        String text = itxtXmp(bytes, data, data + length);
        if (text != null) {
          CRC32 crc = new CRC32();
          crc.update(bytes, at + 4, 4 + length);   // the type and the data
          if ((int) crc.getValue() != int32(bytes, data + length)) {
            throw new IOException("The iTXt chunk's CRC is " + Integer.toHexString(int32(bytes, data + length))
                + ", the type and data make " + Integer.toHexString((int) crc.getValue()));
          }
          return text;
        }
      }
      if ("IEND".equals(type)) {
        break;
      }
      at = data + length + 4;   // the CRC
    }
    return null;
  }

  /** The text of the iTXt chunk's data bytes {@code from} to {@code to} when its keyword is the XMP one. */
  private static String itxtXmp(byte[] bytes, int from, int to) throws IOException {
    int keywordEnd = indexOfZero(bytes, from, to);
    if (keywordEnd < 0 || keywordEnd + 2 >= to
        || !PNG_XMP_KEYWORD.equals(new String(bytes, from, keywordEnd - from, StandardCharsets.ISO_8859_1))) {
      return null;
    }
    boolean compressed = bytes[keywordEnd + 1] != 0;
    int languageEnd = indexOfZero(bytes, keywordEnd + 3, to);
    int translatedEnd = languageEnd < 0 ? -1 : indexOfZero(bytes, languageEnd + 1, to);
    if (translatedEnd < 0) {
      return null;
    }
    byte[] text = java.util.Arrays.copyOfRange(bytes, translatedEnd + 1, to);
    if (compressed) {
      try (InputStream inflated = new InflaterInputStream(new ByteArrayInputStream(text))) {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buffer = new byte[4096];
        for (int read = inflated.read(buffer); read >= 0; read = inflated.read(buffer)) {
          out.write(buffer, 0, read);
        }
        text = out.toByteArray();
      }
    }
    return new String(text, StandardCharsets.UTF_8);
  }

  private static String jpegXmp(byte[] bytes) {
    int at = 2;   // after SOI
    while (at + 4 <= bytes.length && (bytes[at] & 0xFF) == MARKER) {
      int marker = bytes[at + 1] & 0xFF;
      if (marker == SOS || marker == EOI) {
        return null;   // the tags come before the scan
      }
      int length = ((bytes[at + 2] & 0xFF) << 8) | (bytes[at + 3] & 0xFF);
      int data = at + 4;
      int end = at + 2 + length;
      if (marker == APP1 && end <= bytes.length && startsWith(bytes, data, JPEG_XMP_HEADER)) {
        return new String(bytes, data + JPEG_XMP_HEADER.length, end - data - JPEG_XMP_HEADER.length,
            StandardCharsets.UTF_8);
      }
      at = end;
    }
    return null;
  }

  private static boolean startsWith(byte[] bytes, int at, byte[] prefix) {
    if (at + prefix.length > bytes.length) {
      return false;
    }
    for (int i = 0; i < prefix.length; i++) {
      if (bytes[at + i] != prefix[i]) {
        return false;
      }
    }
    return true;
  }

  private static int indexOfZero(byte[] bytes, int from, int to) {
    for (int i = from; i < to; i++) {
      if (bytes[i] == 0) {
        return i;
      }
    }
    return -1;
  }

  private static int int32(byte[] bytes, int at) {
    return ((bytes[at] & 0xFF) << 24) | ((bytes[at + 1] & 0xFF) << 16) | ((bytes[at + 2] & 0xFF) << 8)
        | (bytes[at + 3] & 0xFF);
  }
}
