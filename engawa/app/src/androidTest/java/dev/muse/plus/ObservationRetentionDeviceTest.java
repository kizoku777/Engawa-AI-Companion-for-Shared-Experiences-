package dev.muse.plus;

import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.widget.Switch;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import dev.engawa.episodic.AndroidSqliteStore;
import dev.engawa.episodic.MemoryRecord;
import dev.engawa.episodic.RecallHit;
import dev.engawa.episodic.RecallResult;
import java.io.File;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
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
 * P0 memory-consent retention measurements on Android framework SQLite:
 * default history=false/narrativeMemory=false must keep observation frames, subtitles and typed chat text out of the
 * episodic DB, recall results and promptContext; narrativeMemory alone keeps screen-derived memories; history alone
 * keeps automatic turns; and the chat panel's local explicit save switch works without flipping the global history
 * flag. Synthetic text only; zero network or paid API calls (mock mode).
 */
@RunWith(AndroidJUnit4.class)
public class ObservationRetentionDeviceTest {
    private Context context;
    private Map<String, ?> prefsBefore;
    private String autonomyStateBefore;

    @Before public void setUp() {
        context = InstrumentationRegistry.getInstrumentation().getTargetContext();
        Store store = Store.get(context);
        prefsBefore = new HashMap<>(store.prefs.getAll());
        autonomyStateBefore = store.narrative().read(AutonomyHost.KEY);
    }

    @After public void tearDown() {
        try {
            Store store = Store.get(context);
            var edit = store.prefs.edit().clear();
            for (Map.Entry<String, ?> e : prefsBefore.entrySet()) put(edit, e.getKey(), e.getValue());
            edit.commit();
            if (autonomyStateBefore == null) store.narrative().delete(AutonomyHost.KEY);
            else store.narrative().write(AutonomyHost.KEY, autonomyStateBefore);
        } catch (RuntimeException ignored) {}
    }

    @Test public void defaultConsentBlocksObservationAndChatWritesAndNarrativeConsentEnablesOnlyScreenMemories()
            throws Exception {
        var ins = InstrumentationRegistry.getInstrumentation();
        Store store = Store.get(context);
        CompanionMemory memory = CompanionMemory.get(context);
        memory.awaitReady(5000);
        assertTrue("episodic engine ready: " + memory.lastError(), memory.isReady());
        store.prefs.edit().putBoolean("history", false).putBoolean("narrativeMemory", false)
                .putString("mode", "mock").putBoolean("observe", true).commit();

        String suffix = letters(System.nanoTime());
        String token = "保持検証" + suffix;
        String screen = token + "勝利画面";
        String subtitle = token + "字幕";
        String input = token + "入力";
        long wall = System.currentTimeMillis();

        // 1. Observation frame path: AutonomyHost.step -> recordObservationMemory -> CompanionMemory automatic write.
        RecordingStage stage = new RecordingStage();
        AutonomyHost host = new AutonomyHost(context, store, stage);
        AutonomyBridge.Observation frame = observation(wall, screen, subtitle, "");
        stage.latch = new CountDownLatch(1);
        host.observe(frame, "");
        assertTrue("observation decision", stage.latch.await(25, TimeUnit.SECONDS));
        // 2. Chat text path: MuseOverlay.userText -> AutonomyHost.userSaid -> CompanionMemory automatic turn write.
        AutonomyBridge.Observation turn = observation(wall + 1000, "", "", input);
        stage.latch = new CountDownLatch(1);
        host.userSaid(turn);
        assertTrue("user turn decision", stage.latch.await(25, TimeUnit.SECONDS));
        host.close();
        Thread.sleep(150);

        // 3. ChatPanel send with its "会話を残す" switch OFF and global history=false.
        ChatPanel chat = newChatPanel(ins);
        assertFalse("save switch defaults to history=false", saveSwitch(chat).isChecked());
        CountDownLatch replied = new CountDownLatch(1);
        AtomicBoolean ok = new AtomicBoolean();
        ins.runOnMainSync(() -> chat.quick(input + "会話", (text, success) -> {
            ok.set(success);
            replied.countDown();
        }));
        assertTrue("chat reply", replied.await(30, TimeUnit.SECONDS));
        assertTrue("mock chat succeeds", ok.get());

        drain(memory);
        assertEquals("default flags must save zero token memories", 0, hits(memory, token).size());
        String oldMode = memory.searchMode();
        try {
            memory.setSearchMode(CompanionMemory.MODE_EPISODIC);
            String contextText = memory.promptContext(token, "", "", System.currentTimeMillis(), 8, null);
            assertFalse("promptContext must not contain default-consent screen/input text: " + contextText,
                    contextText.contains(token));
        } finally {
            memory.setSearchMode(oldMode);
        }
        assertEquals("episodic hot_memories rows must remain zero for the token", 0,
                rowsInDb(AndroidSqliteStore.DEFAULT_DB, token));

        // 4. narrativeMemory=true only: actual observation frame path saves screen-derived memory; history stays off.
        store.prefs.edit().putBoolean("history", false).putBoolean("narrativeMemory", true).commit();
        String screenOn = token + "同意画面";
        RecordingStage stageOn = new RecordingStage();
        AutonomyHost hostOn = new AutonomyHost(context, store, stageOn);
        stageOn.latch = new CountDownLatch(1);
        hostOn.observe(observation(wall + 2000, screenOn + "勝利", "", ""), "");
        assertTrue("narrative consent observation decision", stageOn.latch.await(25, TimeUnit.SECONDS));
        stageOn.latch = new CountDownLatch(1);
        hostOn.userSaid(observation(wall + 3000, "", "", token + "履歴無効入力"));
        assertTrue("history-off user turn decision", stageOn.latch.await(25, TimeUnit.SECONDS));
        hostOn.close();
        Thread.sleep(150);
        drain(memory);
        List<RecallHit> saved = hits(memory, screenOn);
        assertFalse("narrativeMemory=true saves screen-derived observation memory", saved.isEmpty());
        assertTrue("history=false keeps automatic user turn out of episodic memory",
                hits(memory, token + "履歴無効入力").isEmpty());
        assertTrue("episodic hot_memories row count becomes > 0 with narrative consent",
                rowsInDb(AndroidSqliteStore.DEFAULT_DB, token) > 0);
        deleteHits(memory, token, System.currentTimeMillis());
        assertEquals("test cleanup removed token memories", 0, hits(memory, token).size());
    }

    @Test public void consentFlagsAndExplicitApiControlRetainedCountsInFreshEpisodicDb() throws Exception {
        String storeDb = "retention-store-" + System.nanoTime() + ".db";
        String episodicDb = "retention-episodic-" + System.nanoTime() + ".db";
        Store store = new Store(context, storeDb);
        CompanionMemory memory = new CompanionMemory(store, episodicDb);
        try {
            memory.awaitReady(5000);
            assertTrue("fresh engine ready: " + memory.lastError(), memory.isReady());
            long now = System.currentTimeMillis();
            String token = "保持試験" + letters(System.nanoTime());

            // Default history=false/narrativeMemory=false: every automatic write is rejected.
            store.prefs.edit().putBoolean("history", false).putBoolean("narrativeMemory", false).commit();
            memory.observeTurn("scene", token + "場面", now, "W", "");
            memory.remember("SHARED_EXPERIENCE", token + "観察", MemoryRecord.Provenance.OBSERVED, "W", "", "",
                    60, 80, "", "", 0, now, "observe:off");
            memory.observeTurn("user", token + "発話", now, "W", "");
            memory.remember("EPISODIC", token + "発話", MemoryRecord.Provenance.USER_STATED, "W", "", "",
                    60, 100, "", "", 0, now, "turn:off");
            drain(memory);
            assertEquals("default flags retain zero hits", 0, hits(memory, token).size());
            assertEquals("default flags retain zero episodic rows", 0, rowsInDb(episodicDb, token));

            // narrativeMemory=true only: screen-derived scene/OBSERVED/SHARED_EXPERIENCE save; user turn does not.
            store.prefs.edit().putBoolean("history", false).putBoolean("narrativeMemory", true).commit();
            String screenOn = token + "画面同意";
            memory.observeTurn("scene", screenOn, now + 1000, "W", "");
            memory.remember("SHARED_EXPERIENCE", screenOn, MemoryRecord.Provenance.OBSERVED, "W", "", "",
                    60, 80, "", "", 0, now + 1000, "observe:on");
            memory.observeTurn("user", token + "画面時入力", now + 1000, "W", "");
            memory.remember("EPISODIC", token + "画面時入力", MemoryRecord.Provenance.USER_STATED, "W", "", "",
                    60, 100, "", "", 0, now + 1000, "turn:screen");
            drain(memory);
            assertFalse("narrativeMemory=true retains screen-derived memory", hits(memory, screenOn).isEmpty());
            assertTrue("history=false blocks automatic user turn",
                    hits(memory, token + "画面時入力").isEmpty());
            assertTrue("episodic rows > 0 with narrative consent", rowsInDb(episodicDb, token) > 0);

            // history=true only: automatic user turn saves; screen-derived writes do not.
            store.prefs.edit().putBoolean("history", true).putBoolean("narrativeMemory", false).commit();
            String userOn = token + "履歴同意";
            memory.observeTurn("user", userOn, now + 2000, "W", "");
            memory.remember("EPISODIC", userOn, MemoryRecord.Provenance.USER_STATED, "W", "", "",
                    60, 100, "", "", 0, now + 2000, "turn:on");
            memory.observeTurn("scene", token + "画面拒否", now + 2000, "W", "");
            memory.remember("SHARED_EXPERIENCE", token + "画面拒否", MemoryRecord.Provenance.OBSERVED, "W", "", "",
                    60, 80, "", "", 0, now + 2000, "observe:denied");
            drain(memory);
            assertFalse("history=true retains automatic user turn", hits(memory, userOn).isEmpty());
            assertTrue("narrativeMemory=false blocks screen-derived memory",
                    hits(memory, token + "画面拒否").isEmpty());

            // Explicit API (chat panel switch ON): saves without changing the global history flag.
            store.prefs.edit().putBoolean("history", false).putBoolean("narrativeMemory", false).commit();
            String explicitText = token + "明示保存";
            memory.observeTurnExplicit("user", explicitText, now + 3000, "W", "");
            long explicitId = memory.rememberExplicit("EPISODIC", explicitText,
                    MemoryRecord.Provenance.USER_STATED, "W", "", "", 60, 100, "", "", 0, now + 3000, "chat:on");
            memory.observeTurnExplicit("assistant", explicitText + "応答", now + 3000, "W", "");
            drain(memory);
            assertTrue("explicit remember returns a durable id", explicitId > 0);
            assertFalse("explicit save persists with global flags false", hits(memory, explicitText).isEmpty());
            assertFalse("explicit save must not flip global history", store.flag("history"));

            // Confidential or blank text is never retained, even through the explicit API. Use a distinct
            // token for this query so recall cannot hit the explicitly saved row sharing the earlier token.
            String confidentialToken = "機密拒否" + letters(System.nanoTime() + 17);
            String confidential = confidentialToken + "カード番号 4111 1111 1111 1111";
            assertTrue(Rules.confidential(confidential));
            assertEquals(-1, memory.rememberExplicit("EPISODIC", confidential, MemoryRecord.Provenance.USER_STATED,
                    "W", "", "", 60, 100, "", "", 0, now + 4000, "chat:confidential"));
            assertEquals(-1, memory.rememberExplicit("EPISODIC", "   ", MemoryRecord.Provenance.USER_STATED,
                    "W", "", "", 60, 100, "", "", 0, now + 4000, "chat:blank"));
            memory.observeTurnExplicit("assistant", confidential, now + 4000, "W", "");
            memory.observeTurnExplicit("assistant", "", now + 4000, "W", "");
            drain(memory);
            assertTrue("confidential/blank explicit writes are rejected", hits(memory, confidentialToken).isEmpty());
            assertTrue("confidential text absent from promptContext",
                    !memory.promptContext(confidentialToken, "", "", now + 4000, 8, "").contains("4111"));

            // promptContext uses the episodic DB and returns only the explicitly saved memory among test markers.
            memory.setSearchMode(CompanionMemory.MODE_EPISODIC);
            String prompt = memory.promptContext(explicitText, "", "", now + 5000, 8, "");
            assertTrue("promptContext recalls explicit memory: " + prompt, prompt.contains(explicitText));
            assertFalse("promptContext has no rejected default screen text", prompt.contains(token + "画面拒否"));
            assertFalse("promptContext has no rejected user input", prompt.contains(token + "画面時入力"));
        } finally {
            store.memorySink(null);
            memory.close();
            store.close();
            context.deleteDatabase(storeDb);
            context.deleteDatabase(episodicDb);
        }
    }

    @Test public void chatSaveSwitchOnUsesExplicitPathWithoutChangingGlobalHistoryAndOffSavesNothing() throws Exception {
        var ins = InstrumentationRegistry.getInstrumentation();
        Store store = Store.get(context);
        CompanionMemory memory = CompanionMemory.get(context);
        memory.awaitReady(5000);
        store.prefs.edit().putBoolean("history", false).putBoolean("narrativeMemory", false)
                .putString("mode", "mock").commit();

        Set<Long> chatRowsBefore = ids(store.rows("chat", 1000));
        String token = "会話検証" + letters(System.nanoTime());
        String savedText = token + "残す";
        String droppedText = token + "残さない";
        ChatPanel chat = newChatPanel(ins);
        Switch save = saveSwitch(chat);
        assertFalse("history=false initially leaves local save switch OFF", save.isChecked());

        ins.runOnMainSync(() -> save.setChecked(true));
        assertFalse("turning the local switch ON must not change global history", store.flag("history"));
        CountDownLatch onReply = new CountDownLatch(1);
        AtomicBoolean onOk = new AtomicBoolean();
        ins.runOnMainSync(() -> chat.quick(savedText, (text, success) -> {
            onOk.set(success);
            onReply.countDown();
        }));
        assertTrue("chat reply with save ON", onReply.await(30, TimeUnit.SECONDS));
        assertTrue("mock chat succeeds with save ON", onOk.get());
        drain(memory);
        assertFalse("save switch ON persists the chat message via explicit API",
                hits(memory, savedText).isEmpty());
        assertFalse("global history still OFF after explicit save", store.flag("history"));

        ins.runOnMainSync(() -> save.setChecked(false));
        CountDownLatch offReply = new CountDownLatch(1);
        AtomicBoolean offOk = new AtomicBoolean();
        ins.runOnMainSync(() -> chat.quick(droppedText, (text, success) -> {
            offOk.set(success);
            offReply.countDown();
        }));
        assertTrue("chat reply with save OFF", offReply.await(30, TimeUnit.SECONDS));
        assertTrue("mock chat succeeds with save OFF", offOk.get());
        drain(memory);
        assertTrue("save switch OFF must not persist the chat message", hits(memory, droppedText).isEmpty());

        // Cleanup only rows/memories created by this test.
        deleteHits(memory, token, System.currentTimeMillis());
        for (JSONObject row : store.rows("chat", 1000)) {
            long id = row.optLong("id");
            if (!chatRowsBefore.contains(id)) store.delete(id);
        }
        assertEquals("test cleanup removed chat memories", 0, hits(memory, token).size());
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

    private static AutonomyBridge.Observation observation(long wall, String screen, String subtitle, String userText) {
        return new AutonomyBridge.Observation(wall, 12, "com.example.video", "保持検証作品", "動画",
                screen, subtitle, 0x1234abcdL, List.of(), userText, !userText.isEmpty(), false, false, true,
                List.of(), "");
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
        var field = ChatPanel.class.getDeclaredField("save");
        field.setAccessible(true);
        return (Switch) field.get(panel);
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

    private int rowsInDb(String dbName, String token) {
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

    private static String letters(long seed) {
        StringBuilder out = new StringBuilder();
        long value = Math.abs(seed);
        for (int i = 0; i < 10; i++) {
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
