// SPDX-License-Identifier: GPL-2.0-or-later
// Copyright (C) 2026 Suhayb. Part of Sunroom, a GPU photo renderer for Sweet Home 3D.
package sh3dgpu.install;

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.io.OutputStream;
import java.io.RandomAccessFile;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * The renderer zips of one folder over {@code http} on 127.0.0.1, answering {@code Range} as GitHub does, with a
 * switch that cuts the next body once after a number of bytes (the connection closes with the body unfinished).
 */
final class ZipServer implements AutoCloseable {
  private static final Pattern RANGE = Pattern.compile("bytes=(\\d+)-");

  private final Path folder;
  private final HttpServer server;
  private final ExecutorService threads = Executors.newCachedThreadPool(task -> {
    Thread thread = new Thread(task, "zip server");
    thread.setDaemon(true);
    return thread;
  });
  /** Each request's {@code Range} header, "" when it had none. */
  private final List<String> ranges = new CopyOnWriteArrayList<String>();
  private volatile long cutAfter = -1;

  ZipServer(Path folder) throws IOException {
    this.folder = folder;
    server = HttpServer.create(new InetSocketAddress(InetAddress.getByName("127.0.0.1"), 0), 0);
    server.createContext("/", this::serve);
    server.setExecutor(threads);
    server.start();
  }

  String address() {
    return "http://127.0.0.1:" + server.getAddress().getPort() + "/";
  }

  /** The next body ends, with its connection, after {@code bytes} bytes. */
  void cutNextBodyAfter(long bytes) {
    cutAfter = bytes;
  }

  List<String> ranges() {
    return new ArrayList<String>(ranges);
  }

  private void serve(HttpExchange exchange) throws IOException {
    try {
      String range = exchange.getRequestHeaders().getFirst("Range");
      ranges.add(range == null ? "" : range);
      Path file = folder.resolve(exchange.getRequestURI().getPath().substring(1));
      if (!Files.isRegularFile(file)) {
        exchange.sendResponseHeaders(404, -1);
        return;
      }
      long size = Files.size(file);
      long from = 0;
      Matcher matcher = range == null ? null : RANGE.matcher(range);
      if (matcher != null && matcher.matches()) {
        from = Long.parseLong(matcher.group(1));
        exchange.getResponseHeaders().add("Content-Range", "bytes " + from + "-" + (size - 1) + "/" + size);
      }
      long cut = cutAfter;
      cutAfter = -1;
      exchange.sendResponseHeaders(from > 0 ? 206 : 200, size - from);
      OutputStream out = exchange.getResponseBody();
      try (RandomAccessFile in = new RandomAccessFile(file.toFile(), "r")) {
        in.seek(from);
        byte[] buffer = new byte[64 * 1024];
        long left = cut >= 0 ? Math.min(cut, size - from) : size - from;
        while (left > 0) {
          int read = in.read(buffer, 0, (int) Math.min(buffer.length, left));
          if (read < 0) {
            break;
          }
          out.write(buffer, 0, read);
          left -= read;
        }
      }
      out.flush();
    } finally {
      // With the body unfinished (the cut), this closes the connection.
      exchange.close();
    }
  }

  @Override
  public void close() {
    server.stop(0);
    threads.shutdownNow();
  }
}
