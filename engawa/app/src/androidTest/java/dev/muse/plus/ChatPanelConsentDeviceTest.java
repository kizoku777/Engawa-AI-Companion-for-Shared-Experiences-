package dev.muse.plus;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.os.SystemClock;
import android.provider.Settings;
import android.widget.Switch;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import dev.engawa.episodic.AndroidSqliteStore;
import dev.engawa.episodic.RecallHit;
import dev.engawa.episodic.RecallResult;
import java.io.BufferedInputStream;
import java.io.ByteArrayOutputStream;
import java.io.EOFException;
import java.io.File;
import java.io.InputStream;
import java.io.OutputStream;
import java.lang.reflect.Field;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicReference;
import org.json.JSONObject;
import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import static org.junit.Assert.*;

/**
 * P0 consent matrix for the real ChatPanel -> MuseOverlay.userText -> AutonomyHost.userSaid -> CompanionMemory
 * path on Android: (local save OFF/ON) x (global history OFF/ON) with narrativeMemory=false.
 * Local save OFF must retain zero episodic memories/chat rows even when global history=true (and promptContext must
 * not leak the utterance); local save ON writes exactly once through ChatPanel's explicit APIs, so ON/ON matches
 * ON/OFF and never duplicates automatic+explicit writes. The global history flag is never changed by the local
 * switch. Synthetic text only; the chat reply comes from a local 127.0.0.1 loopback server, so zero external or
 * paid API calls are made.
 */
@RunWith(AndroidJUnit4.class)
public class ChatPanelConsentDeviceTest {
    private Context context;
    private Map<String, ?> prefsBefore;
    private String autonomyStateBefore;
    private Set<Long> chatRowsBefore;
    private final List<String> tokens = new ArrayList<>();

    @Before public void setUp() {
        context = InstrumentationRegistry.getInstrumentation().getTargetContext();
        Store store = Store.get(context);
        prefsBefore = new HashMap<>(store.prefs.getAll());
        autonomyStateBefore = store.narrative().read(AutonomyHost.KEY);
        chatRowsBefore = ids(store.rows("chat", 2000));
    }

    @After public void tearDown() {
        Store store = null;
        try {
            store = Store.get(context);
            CompanionMemory memory = CompanionMemory.get(context);
            for (String token : tokens) deleteHits(memory, token, System.currentTimeMillis());
            for (JSONObject row : store.rows("chat", 2000)) {
                long id = row.optLong("id");
                if (!chatRowsBefore.contains(id)) store.delete(id);
            }
        } catch (Exception ignored) {}
        try {
            Store store2 = store == null ? Store.get(context) : store;
            var edit = store2.prefs.edit().clear();
            for (Map.Entry<String, ?> e : prefsBefore.entrySet()) put(edit, e.getKey(), e.getValue());
            edit.commit();
            if (autonomyStateBefore == null) store2.narrative().delete(AutonomyHost.KEY);
            else store2.narrative().write(AutonomyHost.KEY, autonomyStateBefore);
        } catch (RuntimeException ignored) {}
    }

    @Test public void fourChatSaveAndHistoryCombinationsPersistOnlyExplicitlyConsentedRows() throws Exception {
        var ins = InstrumentationRegistry.getInstrumentation();
        Store store = Store.get(context);
        CompanionMemory memory = CompanionMemory.get(context);
        memory.awaitReady(5000);
        assertTrue("episodic engine ready: " + memory.lastError(), memory.isReady());

        String suffix = letters(System.nanoTime());
        boolean wasAllowed = Settings.canDrawOverlays(context);
        Activity activity = ins.startActivitySync(new Intent(context, MainActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        LoopbackChatServer server = null;
        MuseOverlay overlay = null;
        boolean overlayStarted = false;
        try {
            if (!wasAllowed) shell("appops set " + context.getPackageName() + " SYSTEM_ALERT_WINDOW allow");
            assertTrue("overlay permission unavailable", Settings.canDrawOverlays(context));
            // One reply per combination (all four sends call Ai.run, even when local save is OFF).
            server = new LoopbackChatServer(4);
            store.prefs.edit()
                    .putString("mode", "local")
                    .putBoolean("offline", true)
                    .putString("localUrl", "http://127.0.0.1:" + server.port() + "/v1")
                    .putBoolean("observe", false)
                    .putBoolean("sampleViewing", false)
                    .putBoolean("extract", false)
                    .putBoolean("legacyCompanion", false)
                    .putBoolean("narrativeMemory", false)
                    .commit();
            ins.runOnMainSync(() -> activity.startForegroundService(new Intent(context, MuseOverlay.class)));
            long deadline = SystemClock.elapsedRealtime() + 30000;
            while (MuseOverlay.active == null && SystemClock.elapsedRealtime() < deadline) Thread.sleep(100);
            overlay = MuseOverlay.active;
            assertNotNull("overlay did not start", overlay);
            overlayStarted = true;

            Field autonomyField = MuseOverlay.class.getDeclaredField("autonomy");
            autonomyField.setAccessible(true);
            AutonomyHost original = (AutonomyHost) autonomyField.get(overlay);
            assertNotNull("overlay v3 host created", original);
            // Stop the overlay-owned host so only the deterministic recording host receives the chat turns.
            original.discard();
            final MuseOverlay targetOverlay = overlay;

            int[] onOffCounts = null;
            for (boolean localSave : new boolean[]{false, true}) {
                for (boolean history : new boolean[]{false, true}) {
                    String label = (localSave ? "ON" : "OFF") + "/" + (history ? "ON" : "OFF");
                    String token = "同意検証" + suffix + label.replace("/", "") + "入力";
                    tokens.add(token);
                    store.prefs.edit().putBoolean("history", history).putBoolean("narrativeMemory", false).commit();

                    RecordingStage stage = new RecordingStage();
                    stage.latch = new CountDownLatch(1);
                    AtomicReference<AutonomyHost> hostRef = new AtomicReference<>();
                    ins.runOnMainSync(() -> {
                        AutonomyHost host = new AutonomyHost(context, store, stage);
                        hostRef.set(host);
                        try { autonomyField.set(targetOverlay, host); }
                        catch (ReflectiveOperationException error) { throw new AssertionError(error); }
                    });
                    AutonomyHost host = hostRef.get();
                    ChatPanel chat = newChatPanel(ins);
                    Switch save = saveSwitch(chat);
                    ins.runOnMainSync(() -> {
                        assertEquals("local save switch initialises from global history for " + label,
                                history, save.isChecked());
                        save.setChecked(localSave);
                    });
                    assertEquals("turning the local switch must not change global history for " + label,
                            history, store.flag("history"));

                    Set<Long> chatBefore = ids(store.rows("chat", 2000));
                    CountDownLatch replied = new CountDownLatch(1);
                    AtomicBoolean ok = new AtomicBoolean();
                    ins.runOnMainSync(() -> chat.quick(token, (text, success) -> {
                        ok.set(success);
                        replied.countDown();
                    }));
                    assertTrue("chat reply timed out for " + label, replied.await(40, TimeUnit.SECONDS));
                    // The reply callback counts down before ChatPanel finishes explicit assistant/chat saves; drain main.
                    ins.runOnMainSync(() -> { });
                    assertTrue("loopback chat succeeds for " + label, ok.get());
                    assertTrue("AutonomyHost userSaid step delivered for " + label,
                            stage.latch.await(25, TimeUnit.SECONDS));
                    host.close();
                    Thread.sleep(150);
                    drain(memory);

                    assertEquals("global history changed by chat send for " + label, history, store.flag("history"));
                    int hitCount = hits(memory, token).size();
                    int dbRowCount = rowsInDb(context, AndroidSqliteStore.DEFAULT_DB, token);
                    int chatRowCount = newRows(store, chatBefore);
                    String prompt = promptFor(memory, token);

                    if (!localSave) {
                        assertEquals("local save OFF (" + label + ") must keep zero episodic hits", 0, hitCount);
                        assertEquals("local save OFF (" + label + ") must keep zero episodic DB rows", 0, dbRowCount);
                        assertEquals("local save OFF (" + label + ") must keep zero chat rows", 0, chatRowCount);
                        assertFalse("local save OFF (" + label + ") must not leak into promptContext: " + prompt,
                                prompt.contains(token));
                    } else {
                        assertTrue("local save ON (" + label + ") persists explicit user memory", hitCount > 0);
                        assertTrue("local save ON (" + label + ") writes episodic DB rows", dbRowCount > 0);
                        assertEquals("local save ON (" + label + ") writes user+assistant chat rows once",
                                2, chatRowCount);
                        assertTrue("local save ON (" + label + ") promptContext recalls explicit memory: " + prompt,
                                prompt.contains(token));
                        if (!history) {
                            onOffCounts = new int[]{hitCount, dbRowCount, chatRowCount};
                        } else {
                            assertNotNull("ON/OFF baseline measured before ON/ON", onOffCounts);
                            assertEquals("local ON/history ON must not duplicate automatic+explicit episodic hits",
                                    onOffCounts[0], hitCount);
                            assertEquals("local ON/history ON must not duplicate automatic+explicit DB rows",
                                    onOffCounts[1], dbRowCount);
                            assertEquals("local ON/history ON must not duplicate explicit chat rows",
                                    onOffCounts[2], chatRowCount);
                        }
                    }
                }
            }
            assertNull("local loopback mock server must have no errors", server.error.get());
        } finally {
            if (server != null) server.close();
            long stopAt = SystemClock.elapsedRealtime() + 30000;
            if (overlayStarted) {
                ins.runOnMainSync(() -> {
                    context.stopService(new Intent(context, MuseOverlay.class));
                    if (activity != null) activity.finish();
                });
                while (MuseOverlay.active != null && SystemClock.elapsedRealtime() < stopAt) Thread.sleep(100);
                assertNull("overlay did not stop", MuseOverlay.active);
            } else if (activity != null) {
                ins.runOnMainSync(activity::finish);
            }
            if (!wasAllowed) shell("appops set " + context.getPackageName() + " SYSTEM_ALERT_WINDOW default");
        }
    }

    // ------------------------------------------------------------------ loopback markdown/SSE chat stub

    private static final class LoopbackChatServer implements AutoCloseable {
        private final ServerSocket server;
        private final Thread worker;
        final AtomicReference<Throwable> error = new AtomicReference<>();
        private volatile boolean closing;

        LoopbackChatServer(int replies) throws Exception {
            server = new ServerSocket(0, replies + 1, InetAddress.getByName("127.0.0.1"));
            server.setSoTimeout(45000);
            worker = new Thread(() -> {
                try {
                    for (int i = 0; i < replies; i++) {
                        try (Socket client = server.accept()) {
                            client.setSoTimeout(15000);
                            var in = new BufferedInputStream(client.getInputStream());
                            var headers = new ByteArrayOutputStream();
                            int state = 0, value;
                            while (state < 4 && (value = in.read()) != -1) {
                                headers.write(value);
                                state = (state == 0 || state == 2) && value == '\r' ? state + 1
                                        : (state == 1 || state == 3) && value == '\n' ? state + 1 : 0;
                            }
                            String header = headers.toString(StandardCharsets.UTF_8);
                            assertTrue("loopback request line: " + header,
                                    header.startsWith("POST /v1/chat/completions HTTP/1.1\r\n"));
                            assertFalse("loopback test must not send credentials",
                                    header.toLowerCase(Locale.ROOT).contains("authorization:"));
                            int length = 0;
                            for (String line : header.split("\r\n")) {
                                if (line.toLowerCase(Locale.ROOT).startsWith("content-length:"))
                                    length = Integer.parseInt(line.substring(line.indexOf(':') + 1).strip());
                            }
                            int remaining = length;
                            byte[] buf = new byte[4096];
                            while (remaining > 0) {
                                int n = in.read(buf, 0, Math.min(buf.length, remaining));
                                if (n < 0) throw new EOFException("loopback request body truncated");
                                remaining -= n;
                            }
                            byte[] body = ("data: {\"choices\":[{\"delta\":{\"content\":\"確認完了\"}}]}\n\n"
                                    + "data: [DONE]\n\n").getBytes(StandardCharsets.UTF_8);
                            byte[] head = ("HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\n"
                                    + "Connection: close\r\nContent-Length: " + body.length + "\r\n\r\n")
                                    .getBytes(StandardCharsets.US_ASCII);
                            OutputStream out = client.getOutputStream();
                            out.write(head);
                            out.write(body);
                            out.flush();
                        }
                    }
                } catch (Throwable failure) {
                    if (!closing) error.set(failure);
                }
            }, "chat-consent-loopback");
            worker.setDaemon(true);
            worker.start();
        }

        int port() { return server.getLocalPort(); }

        @Override public void close() {
            closing = true;
            try { server.close(); } catch (Exception ignored) {}
            try { worker.join(2000); } catch (InterruptedException interrupted) { Thread.currentThread().interrupt(); }
        }
    }

    // ------------------------------------------------------------------ helpers

    private static final class RecordingStage implements AutonomyHost.Stage {
        volatile CountDownLatch latch = new CountDownLatch(1);
        final AtomicReference<AutonomyTypes.Decision> last = new AtomicReference<>();
        @Override public boolean mayCall() { return false; }
        @Override public void callStarted() {}
        @Override public void callFinished(boolean ok) {}
        @Override public void perform(AutonomyTypes.Decision decision, AutonomyBridge.Observation observation) {
            last.set(decision);
            latch.countDown();
        }
    }

    private ChatPanel newChatPanel(android.app.Instrumentation ins) {
        AtomicReference<ChatPanel> ref = new AtomicReference<>();
        ins.runOnMainSync(() -> ref.set(new ChatPanel(context, new SpeechOutput() {
            @Override public boolean speak(String text, boolean offline, Runnable finished) { return false; }
            @Override public void stop() {}
        }, () -> {})));
        assertNotNull("ChatPanel constructed", ref.get());
        return ref.get();
    }

    private static Switch saveSwitch(ChatPanel panel) throws Exception {
        Field field = ChatPanel.class.getDeclaredField("save");
        field.setAccessible(true);
        return (Switch) field.get(panel);
    }

    private static String promptFor(CompanionMemory memory, String token) {
        String oldMode = memory.searchMode();
        try {
            memory.setSearchMode(CompanionMemory.MODE_EPISODIC);
            return memory.promptContext(token, "", "", System.currentTimeMillis(), 8, "");
        } finally {
            memory.setSearchMode(oldMode);
        }
    }

    private static void drain(CompanionMemory memory) throws Exception {
        memory.flush();
        memory.awaitReady(5000);
    }

    private static List<RecallHit> hits(CompanionMemory memory, String query) {
        RecallResult result = memory.search(query, "", "", System.currentTimeMillis(), 20);
        assertNotNull("search result", result);
        return result.hits;
    }

    private static void deleteHits(CompanionMemory memory, String query, long now) throws Exception {
        for (RecallHit hit : new ArrayList<>(hits(memory, query))) memory.deleteMemory(hit.record.id, now);
        drain(memory);
    }

    private static Set<Long> ids(List<JSONObject> rows) {
        Set<Long> out = new HashSet<>();
        for (JSONObject row : rows) out.add(row.optLong("id"));
        return out;
    }

    private static int newRows(Store store, Set<Long> before) {
        int count = 0;
        for (JSONObject row : store.rows("chat", 2000)) if (!before.contains(row.optLong("id"))) count++;
        return count;
    }

    private static int rowsInDb(Context context, String dbName, String token) {
        File file = context.getDatabasePath(dbName);
        if (!file.isFile()) return 0;
        SQLiteDatabase db = SQLiteDatabase.openDatabase(file.getPath(), null, SQLiteDatabase.OPEN_READONLY);
        try (Cursor c = db.rawQuery("SELECT COUNT(*) FROM hot_memories WHERE text LIKE ?",
                new String[]{"%" + token + "%"})) {
            return c.moveToFirst() ? c.getInt(0) : 0;
        } finally {
            db.close();
        }
    }

    private static void shell(String command) throws Exception {
        var fd = InstrumentationRegistry.getInstrumentation().getUiAutomation().executeShellCommand(command);
        try (InputStream in = new android.os.ParcelFileDescriptor.AutoCloseInputStream(fd)) {
            while (in.read() != -1) { }
        }
    }

    private static String letters(long seed) {
        StringBuilder out = new StringBuilder();
        long value = Math.abs(seed);
        for (int i = 0; i < 12; i++) {
            out.append((char) ('a' + (int) (value % 26)));
            value = value / 26 + 11;
        }
        return out.toString();
    }

    private static void put(android.content.SharedPreferences.Editor edit, String key, Object value) {
        if (value instanceof Boolean b) edit.putBoolean(key, b);
        else if (value instanceof String s) edit.putString(key, s);
        else if (value instanceof Integer i) edit.putInt(key, i);
        else if (value instanceof Long l) edit.putLong(key, l);
        else if (value instanceof Float f) edit.putFloat(key, f);
        else if (value instanceof Set<?> set) {
            Set<String> copy = new HashSet<>();
            for (Object o : set) if (o instanceof String s) copy.add(s);
            edit.putStringSet(key, copy);
        }
    }
}
