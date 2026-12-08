package es.opofuente.tablet;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.pm.ApplicationInfo;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.WindowInsets;
import android.webkit.ServiceWorkerClient;
import android.webkit.ServiceWorkerController;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;

import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FilterInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.FileOutputStream;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.InterfaceAddress;
import java.net.NetworkInterface;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.security.KeyStore;
import java.security.MessageDigest;
import java.security.cert.Certificate;
import java.security.cert.CertificateFactory;
import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;

import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLContext;
import javax.net.ssl.TrustManagerFactory;

public final class MainActivity extends Activity {
    private static final String HOST = "appassets.androidplatform.net";
    private static final String INDEX = "estudio-datos/indice.json";
    private static final String STATUS = "conexion-tablet.json";
    private static final int PORT = 8767;
    private static final String REMOTE = "(?:estudio-datos/(?:[a-z0-9-]+-[a-f0-9]{16}\\.json|figuras/[\\w.-]+\\.(?:png|jpe?g|webp|gif|svg))|biblioteca/pdf/(?:tai-2026|cyl-soporte-2026|lecturas|colecciones/telegram-tai-2026)/[a-zA-Z0-9-]+\\.pdf)";
    private static final Map<String, String> NO_CACHE = Collections.singletonMap("Cache-Control", "no-store");
    private final Set<String> initialHosts = new LinkedHashSet<>();
    private WebView web;
    private Certificate certificate;
    private SSLContext tls;
    private String authorization;
    private byte[] discovery;
    private String server;
    private long checkedAt = -10000;
    private static final AtomicBoolean SYNCING = new AtomicBoolean();
    private volatile long lastSync = -120000;
    private volatile long received;
    private volatile long total;
    private volatile String syncProblem = "";
    private volatile String currentVersion = "";
    private volatile String activeVersion = "";
    private volatile ZipFile activeLibrary;
    private volatile boolean foreground;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().setStatusBarColor(0xfffafaf7);
        getWindow().setNavigationBarColor(0xfffafaf7);
        getWindow().getDecorView().setSystemUiVisibility(0x00002000 | 0x00000010);
        try {
            configureServer();
            currentVersion = getPreferences(MODE_PRIVATE).getString("library-version", "");
            activateLibrary();
        } catch (Exception failure) {
            throw new IllegalStateException("No se pudo leer la configuración de Opofuente", failure);
        }
        web = new WebView(this);
        web.setBackgroundColor(0xfffafaf7);
        web.getSettings().setJavaScriptEnabled(true);
        web.getSettings().setDomStorageEnabled(true);
        web.getSettings().setAllowFileAccess(false);
        web.getSettings().setAllowContentAccess(false);
        WebView.setWebContentsDebuggingEnabled((getApplicationInfo().flags & ApplicationInfo.FLAG_DEBUGGABLE) != 0);
        web.setWebViewClient(new WebViewClient() {
            @Override public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
                return serve(request);
            }
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri target = request.getUrl();
                if (isLocal(target)) return false;
                if ("https".equals(target.getScheme()) && request.isForMainFrame()) {
                    try { startActivity(new Intent(Intent.ACTION_VIEW, target)); }
                    catch (ActivityNotFoundException ignored) { }
                }
                return true;
            }
        });
        ServiceWorkerController workers = ServiceWorkerController.getInstance();
        workers.getServiceWorkerWebSettings().setAllowContentAccess(false);
        workers.getServiceWorkerWebSettings().setAllowFileAccess(false);
        workers.setServiceWorkerClient(new ServiceWorkerClient() {
            @Override public WebResourceResponse shouldInterceptRequest(WebResourceRequest request) {
                return serve(request);
            }
        });
        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(0xfffafaf7);
        root.addView(web, new FrameLayout.LayoutParams(-1, -1));
        if (Build.VERSION.SDK_INT >= 35) {
            root.setOnApplyWindowInsetsListener((view, insets) -> {
                Insets bars = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                view.setPadding(bars.left, bars.top, bars.right, bars.bottom);
                return insets;
            });
        }
        setContentView(root);
        web.loadUrl("https://" + HOST + "/estudio.html");
    }

    @Override public void onResume() {
        super.onResume();
        foreground = true;
        requestSync();
    }

    @Override public void onStop() {
        foreground = false;
        super.onStop();
    }

    @Override protected void onDestroy() {
        synchronized (this) {
            if (activeLibrary != null) {
                try { activeLibrary.close(); } catch (IOException ignored) { }
                activeLibrary = null;
            }
        }
        super.onDestroy();
    }

    @Override public void onBackPressed() {
        web.evaluateJavascript("if (document.querySelector('dialog[open]')) document.querySelector('dialog[open]').close();" +
                "else if (document.querySelector('#close-question-pdf')) document.querySelector('#close-question-pdf').click();" +
                "else document.querySelector('.sidebar button[data-view=home]')?.click()", null);
    }

    private void configureServer() throws Exception {
        try (InputStream input = getAssets().open("servidor.pem")) {
            certificate = CertificateFactory.getInstance("X.509").generateCertificate(input);
        }
        KeyStore trust = KeyStore.getInstance(KeyStore.getDefaultType());
        trust.load(null, null);
        trust.setCertificateEntry("opofuente", certificate);
        TrustManagerFactory manager = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm());
        manager.init(trust);
        tls = SSLContext.getInstance("TLS");
        tls.init(null, manager.getTrustManagers(), null);
        try (InputStream input = getAssets().open("conexion.json")) {
            JSONObject settings = new JSONObject(readText(input));
            authorization = "Bearer " + settings.getString("token");
            discovery = settings.getString("discovery").getBytes(StandardCharsets.US_ASCII);
            initialHosts.add(settings.getString("host"));
        }
    }

    private static boolean isLocal(Uri uri) {
        return "https".equals(uri.getScheme()) && HOST.equals(uri.getHost()) && uri.getPort() == -1;
    }

    private WebResourceResponse serve(WebResourceRequest request) {
        Uri uri = request.getUrl();
        if (!isLocal(uri)) return response("text/plain", 403, "Forbidden", bytes(""));
        String path = uri.getPath();
        if (!"GET".equals(request.getMethod()) || path == null || path.contains("..") || !path.startsWith("/")) {
            return response("text/plain", 404, "Not Found", bytes(""));
        }
        String resource = path.substring(1);
        try {
            if (resource.equals(STATUS)) {
                boolean connected = findServer() != null;
                if (connected) requestSync();
                JSONObject status = new JSONObject();
                try {
                    status.put("connected", connected).put("complete", activeLibrary != null)
                        .put("updated", !currentVersion.equals(activeVersion)).put("syncing", SYNCING.get())
                        .put("bytes", received).put("total", total).put("size", libraryZip().length()).put("error", syncProblem);
                } catch (org.json.JSONException impossible) { throw new IOException(impossible); }
                return response("application/json", 200, "OK", bytes(status.toString()));
            }
            if (resource.equals("usar-biblioteca.json")) {
                activateLibrary();
                return response("application/json", 200, "OK", bytes("{\"ready\":" +
                    (activeLibrary != null && currentVersion.equals(activeVersion)) + "}"));
            }
            if (resource.equals("estudio.html") && request.isForMainFrame()) activateLibrary();
            if (resource.equals(INDEX) || resource.matches(REMOTE)) {
                InputStream local = libraryEntry(resource);
                if (local != null) return response(mime(resource), 200, "OK", local);
                if (resource.equals(INDEX)) return response("application/json", 200, "OK", manifest());
                return remote(resource);
            }
            if (resource.matches("(?:estudio(?:-[a-z0-9]+)?\\.(?:html|css|mjs|webmanifest)|estudio-icon-(?:192|512)\\.png|vendor/(?:ts-fsrs|pdfjs/pdf(?:\\.worker)?\\.min)\\.mjs)")) {
                return response(mime(resource), 200, "OK", getAssets().open("web/" + resource));
            }
        } catch (IOException failure) {
            return response("text/plain", 503, "Unavailable", bytes("El PC no está disponible en esta Wi-Fi"));
        }
        return response("text/plain", 404, "Not Found", bytes(""));
    }

    private File libraryZip() { return new File(getFilesDir(), "biblioteca.zip"); }

    private synchronized InputStream libraryEntry(String name) throws IOException {
        if (activeLibrary == null) return null;
        ZipEntry entry = activeLibrary.getEntry(name);
        return entry == null ? null : activeLibrary.getInputStream(entry);
    }

    private synchronized void activateLibrary() {
        if (activeLibrary != null && currentVersion.equals(activeVersion) || !libraryZip().isFile()) return;
        try {
            ZipFile next = new ZipFile(libraryZip());
            if (activeLibrary != null) activeLibrary.close();
            activeLibrary = next;
            activeVersion = currentVersion;
        } catch (IOException failure) {
            syncProblem = "No se pudo abrir la biblioteca guardada.";
        }
    }

    private void requestSync() {
        long now = SystemClock.elapsedRealtime();
        long interval = activeLibrary == null ? 12000 : 45000;
        if (!foreground || now - lastSync < interval || !SYNCING.compareAndSet(false, true)) return;
        lastSync = now;
        new Thread(() -> {
            try { syncLibrary(); }
            catch (Exception failure) { syncProblem = "No se pudo actualizar la biblioteca. Se reintentará por Wi-Fi."; }
            finally { SYNCING.set(false); }
        }, "opofuente-sync").start();
    }

    private void syncLibrary() throws Exception {
        String host = findServer();
        if (host == null) return;
        File temp = new File(getFilesDir(), "biblioteca-en-curso.zip");
        HttpsURLConnection link = connect(host, "biblioteca-completa.zip");
        link.setReadTimeout(15000);
        if (libraryZip().isFile() && currentVersion.matches("[a-f0-9]{64}")) {
            link.setRequestProperty("If-None-Match", "\"" + currentVersion + "\"");
        }
        try {
            int status = link.getResponseCode();
            if (status == 304) { syncProblem = ""; return; }
            String tag = link.getHeaderField("ETag");
            long length = link.getContentLengthLong();
            if (status != 200 || tag == null || !tag.matches("\"[a-f0-9]{64}\"") || length <= 0) throw new IOException("Edición no disponible");
            if (getFilesDir().getUsableSpace() < length + (32L << 20)) {
                syncProblem = "No hay espacio libre para actualizar la biblioteca.";
                return;
            }
            total = length;
            received = 0;
            syncProblem = "";
            MessageDigest hash = MessageDigest.getInstance("SHA-256");
            try (InputStream input = link.getInputStream(); FileOutputStream output = new FileOutputStream(temp)) {
                byte[] buffer = new byte[128 * 1024];
                int count;
                while ((count = input.read(buffer)) != -1) {
                    hash.update(buffer, 0, count);
                    output.write(buffer, 0, count);
                    received += count;
                    if (received > length) throw new IOException("Tamaño inesperado");
                }
                output.getFD().sync();
            }
            StringBuilder digest = new StringBuilder();
            for (byte value : hash.digest()) digest.append(String.format(java.util.Locale.ROOT, "%02x", value & 0xff));
            if (received != length || !tag.equals("\"" + digest + "\"")) throw new IOException("Edición incompleta");
            try (ZipFile test = new ZipFile(temp)) {
                if (test.getEntry(INDEX) == null) throw new IOException("Falta el índice");
            }
            synchronized (this) {
                Files.move(temp.toPath(), libraryZip().toPath(), StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
                currentVersion = digest.toString();
                getPreferences(MODE_PRIVATE).edit().putString("library-version", currentVersion).apply();
            }
        } finally {
            link.disconnect();
            Files.deleteIfExists(temp.toPath());
            total = received = 0;
        }
    }

    private synchronized InputStream manifest() throws IOException {
        File saved = new File(getFilesDir(), "indice.json");
        String host = findServer();
        if (host != null) {
            HttpsURLConnection connection = null;
            try {
                connection = connect(host, INDEX);
                try (InputStream input = connection.getInputStream()) {
                    File temp = new File(getFilesDir(), "indice.tmp");
                    Files.copy(input, temp.toPath(), StandardCopyOption.REPLACE_EXISTING);
                    Files.move(temp.toPath(), saved.toPath(), StandardCopyOption.REPLACE_EXISTING);
                }
            } catch (IOException ignored) {
                checkedAt = -10000;
            } finally {
                if (connection != null) connection.disconnect();
            }
        }
        return saved.isFile() ? Files.newInputStream(saved.toPath()) : getAssets().open("web/" + INDEX);
    }

    private WebResourceResponse remote(String path) throws IOException {
        String host = findServer();
        if (host == null) throw new IOException("Sin conexión con el PC");
        HttpsURLConnection connection = connect(host, path);
        try {
            int status = connection.getResponseCode();
            if (status != 200) {
                connection.disconnect();
                return response("text/plain", status == 404 ? 404 : 503, "Unavailable", bytes(""));
            }
            InputStream stream = new FilterInputStream(connection.getInputStream()) {
                @Override public void close() throws IOException {
                    try { super.close(); } finally { connection.disconnect(); }
                }
            };
            return response(mime(path), 200, "OK", stream);
        } catch (IOException failure) {
            connection.disconnect();
            synchronized (this) { checkedAt = -10000; }
            throw failure;
        }
    }

    private HttpsURLConnection connect(String host, String path) throws IOException {
        HttpsURLConnection link = (HttpsURLConnection) new URL("https", host, PORT, "/" + path).openConnection(java.net.Proxy.NO_PROXY);
        link.setSSLSocketFactory(tls.getSocketFactory());
        link.setHostnameVerifier((name, session) -> {
            try { return certificate.equals(session.getPeerCertificates()[0]); }
            catch (Exception failure) { return false; }
        });
        link.setInstanceFollowRedirects(false);
        link.setConnectTimeout(1200);
        link.setReadTimeout(6000);
        link.setRequestProperty("Authorization", authorization);
        return link;
    }

    private synchronized String findServer() {
        if (SystemClock.elapsedRealtime() - checkedAt < 4000) return server;
        Set<String> candidates = new LinkedHashSet<>();
        if (server != null) candidates.add(server);
        candidates.addAll(initialHosts);
        server = null;
        for (String host : candidates) {
            if (healthy(host)) { server = host; break; }
        }
        if (server == null) {
            String host = discover();
            if (host != null && !candidates.contains(host) && healthy(host)) server = host;
        }
        checkedAt = SystemClock.elapsedRealtime();
        return server;
    }

    private boolean healthy(String host) {
        HttpsURLConnection link = null;
        try {
            if (!InetAddress.getByName(host).isSiteLocalAddress()) return false;
            link = connect(host, STATUS);
            link.setReadTimeout(1500);
            try (InputStream input = link.getInputStream()) {
                return new JSONObject(readText(input)).optBoolean("connected");
            }
        } catch (Exception unavailable) {
            return false;
        } finally {
            if (link != null) link.disconnect();
        }
    }

    private String discover() {
        try (DatagramSocket socket = new DatagramSocket()) {
            socket.setBroadcast(true);
            socket.setSoTimeout(550);
            for (NetworkInterface network : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                if (!network.isUp()) continue;
                for (InterfaceAddress address : network.getInterfaceAddresses()) {
                    InetAddress target = address.getBroadcast();
                    if (target instanceof Inet4Address && address.getAddress().isSiteLocalAddress()) {
                        socket.send(new DatagramPacket(discovery, discovery.length, target, PORT));
                    }
                }
            }
            long until = SystemClock.elapsedRealtime() + 550;
            while (SystemClock.elapsedRealtime() < until) {
                DatagramPacket reply = new DatagramPacket(new byte[128], 128);
                socket.receive(reply);
                if (reply.getAddress().isSiteLocalAddress() && reply.getPort() == PORT &&
                        Arrays.equals(discovery, Arrays.copyOf(reply.getData(), reply.getLength()))) {
                    return reply.getAddress().getHostAddress();
                }
            }
        } catch (IOException unavailable) { }
        return null;
    }

    private static InputStream bytes(String value) {
        return new ByteArrayInputStream(value.getBytes(StandardCharsets.UTF_8));
    }

    private static String readText(InputStream input) throws IOException {
        ByteArrayOutputStream text = new ByteArrayOutputStream();
        byte[] buffer = new byte[4096];
        int size;
        while ((size = input.read(buffer)) != -1) text.write(buffer, 0, size);
        return new String(text.toByteArray(), StandardCharsets.UTF_8);
    }

    private static WebResourceResponse response(String mime, int status, String reason, InputStream stream) {
        return new WebResourceResponse(mime, "UTF-8", status, reason, NO_CACHE, stream);
    }

    private static String mime(String path) {
        if (path.endsWith(".mjs")) return "text/javascript";
        if (path.endsWith(".css")) return "text/css";
        if (path.endsWith(".html")) return "text/html";
        if (path.endsWith(".webmanifest")) return "application/manifest+json";
        if (path.endsWith(".json")) return "application/json";
        if (path.endsWith(".pdf")) return "application/pdf";
        if (path.endsWith(".svg")) return "image/svg+xml";
        if (path.endsWith(".png")) return "image/png";
        if (path.endsWith(".webp")) return "image/webp";
        if (path.endsWith(".gif")) return "image/gif";
        return "image/jpeg";
    }
}
