import java.io.InputStream;
import java.io.PrintStream;
import java.net.HttpURLConnection;
import java.net.URL;

/** P3-5 spike S1: does this Java reach a GitHub Release asset, through the redirect, with a Range request? */
public final class GithubReach {
    private static final String ASSET =
            "https://github.com/astral-sh/python-build-standalone/releases/download/20261021/SHA256SUMS";

    public static void main(String[] args) throws Exception {
        // An argument names a report file: javaw.exe has no console of its own
        PrintStream out = args.length > 0 ? new PrintStream(args[0], "UTF-8") : System.out;
        out.println("java " + System.getProperty("java.version") + " " + System.getProperty("java.vendor"));
        try {
            fetch(out);
        } catch (Exception e) {
            out.println("failed: " + e);
        }
        out.close();
    }

    private static void fetch(PrintStream out) throws Exception {
        URL url = new URL(ASSET);
        for (int redirects = 0; ; redirects++) {
            if (!"https".equals(url.getProtocol())) {
                throw new IllegalStateException("not https: " + url.getProtocol());
            }
            HttpURLConnection c = (HttpURLConnection) url.openConnection();
            c.setInstanceFollowRedirects(false);
            c.setConnectTimeout(30000);
            c.setReadTimeout(60000);
            c.setRequestProperty("User-Agent", "Sunroom/0.8.0");
            c.setRequestProperty("Range", "bytes=0-99");
            int status = c.getResponseCode();
            out.println("hop " + redirects + " " + url.getHost() + " " + status);
            if (status >= 300 && status < 400) {
                if (redirects == 5) {
                    throw new IllegalStateException("more than 5 redirects");
                }
                url = new URL(url, c.getHeaderField("Location"));
                c.disconnect();
                continue;
            }
            int bytes = 0;
            if (status < 300) {
                try (InputStream in = c.getInputStream()) {
                    byte[] buffer = new byte[4096];
                    for (int n; (n = in.read(buffer)) >= 0; ) {
                        bytes += n;
                    }
                }
            }
            out.println("final " + status + " bytes " + bytes + " content-range " + c.getHeaderField("Content-Range"));
            return;
        }
    }
}
