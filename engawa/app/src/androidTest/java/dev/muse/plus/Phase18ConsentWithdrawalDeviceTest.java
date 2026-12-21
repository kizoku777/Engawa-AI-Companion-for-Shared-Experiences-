package dev.muse.plus;

import android.content.Context;
import android.content.SharedPreferences;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import dev.engawa.episodic.EpisodicMemoryEngine;
import dev.engawa.episodic.RecallResult;
import dev.engawa.policy.PrivacySanitizer;
import java.lang.reflect.Field;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.TimeUnit;
import org.json.JSONObject;
import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import static org.junit.Assert.*;

/**
 * Phase 18/19 consent-withdrawal device test: withdrawing narrative memory consent must delete
 * Phase 18 runtime screen observations (event_key shared:&lt;kind&gt;:obs_*) and Phase 19 screen-understanding
 * entries (source screen19), their derived closure and SQLite search-index rows in the same durable generation,
 * record only IDs + 16-hex text hashes in tombstones, keep unrelated/user/history/diary data, and stay deleted
 * across restart, crash-recovery marker replay and backup re-import. Synthetic text only; no API/network call.
 */
@RunWith(AndroidJUnit4.class)
public class Phase18ConsentWithdrawalDeviceTest {
    private Context context;
    private SharedPreferences prefs;
    private boolean adaptationWasEnabled;
    private final List<String> dbs = new ArrayList<>();

    @Before public void setUp() {
        context = InstrumentationRegistry.getInstrumentation().getTargetContext();
        prefs = context.getSharedPreferences("muse", Context.MODE_PRIVATE);
        adaptationWasEnabled = prefs.getBoolean(AdaptiveProfile.PREF_ENABLED, false);
    }

    @After public void tearDown() {
        prefs.edit().putBoolean(AdaptiveProfile.PREF_ENABLED, adaptationWasEnabled).apply();
        for (String name : dbs) try { context.deleteDatabase(name); } catch (RuntimeException ignored) {}
    }

    private String db(String tag) {
        String name = "phase18-consent-" + tag + "-" + System.nanoTime() + ".db";
        dbs.add(name);
        return name;
    }

    private static long scalar(Store store, String sql, String... args) {
        try (Cursor c = store.getReadableDatabase().rawQuery(sql, args)) {
            return c.moveToFirst() ? c.getLong(0) : -1L;
        }
    }

    private static long searchRows(Store store, int count, String... args) {
        return scalar(store, "SELECT COUNT(*) FROM " + MemorySearchIndex.POSTINGS_TABLE + " WHERE entry_id IN ("
                + placeholders(count) + ")", args);
    }

    private static long docRows(Store store, int count, String... args) {
        return scalar(store, "SELECT COUNT(*) FROM " + MemorySearchIndex.DOCS_TABLE + " WHERE entry_id IN ("
                + placeholders(count) + ")", args);
    }

    private static String placeholders(int count) {
        StringBuilder b = new StringBuilder();
        for (int i = 0; i < count; i++) { if (i > 0) b.append(','); b.append('?'); }
        return b.toString();
    }

    private static boolean hasTombstone(List<JSONObject> tombstones, String targetId, String hash16) {
        for (JSONObject t : tombstones) {
            if (targetId.equals(t.optString("target_id")) && hash16.equals(t.optString("text_hash16"))) return true;
        }
        return false;
    }

    private static String sqlString(String raw) {
        return raw.replace("\\", "\\\\").replace("\"", "\\\"").replace("\n", "\\n");
    }

    private static Object field(Object target, String name) throws Exception {
        Field f = target.getClass().getDeclaredField(name);
        f.setAccessible(true);
        return f.get(target);
    }

    private static void closeCompanion(Store store, CompanionMemory memory, ExecutorService worker) {
        if (store != null) try { store.memorySink(null); } catch (RuntimeException ignored) {}
        if (memory != null) {
            try { memory.awaitReady(5000); } catch (Exception ignored) {}
            try { memory.close(); } catch (RuntimeException ignored) {}
        }
        if (worker != null) {
            try { worker.awaitTermination(8, TimeUnit.SECONDS); }
            catch (InterruptedException ignored) { Thread.currentThread().interrupt(); }
        }
    }

    /** Reads the episodic SQLite file directly (after CompanionMemory closes its store) to verify persistence. */
    private static boolean episodicRowExistsOnDisk(Context context, String dbName, long episodicId) {
        java.io.File file = context.getDatabasePath(dbName);
        if (!file.isFile()) return false;
        SQLiteDatabase db = null;
        try {
            db = SQLiteDatabase.openDatabase(file.getAbsolutePath(), null, SQLiteDatabase.OPEN_READONLY);
            try (Cursor c = db.rawQuery("SELECT (SELECT COUNT(*) FROM hot_memories WHERE id=?) "
                    + "+ (SELECT COUNT(*) FROM cold_meta WHERE id=?)",
                    new String[]{Long.toString(episodicId), Long.toString(episodicId)})) {
                return c.moveToFirst() && c.getLong(0) > 0;
            }
        } catch (RuntimeException ignored) {
            return false;
        } finally {
            if (db != null) try { db.close(); } catch (RuntimeException ignored) {}
        }
    }

    private static final String DIARY_MANUAL_DATE = "2026-12-21";
    private static final String DIARY_UNRELATED_DATE = "2026-12-20";
    private static final String DIARY_MIXED_DATE = "2026-12-19";
    private static final String DIARY_TARGET_ONLY_DATE = "2026-12-18";
    private static final String DELETED_DIARY_18 = "星のスープ 秘密の合図";
    private static final String DELETED_DIARY_19 = "月の地図 忘却対象";
    private static final String KEPT_DIARY_TEXT = "対象外記憶の日記 灯台の記録";
    private static final String MANUAL_DIARY_TEXT = "手書きの日記 朝の散歩";

    /**
     * Mixed diary fixture: items/body sourced from deleted obs18/obs19, a manual line with no item ref,
     * and an item sourced from an unrelated kept entry, plus a target-only day and an unrelated-only day.
     */
    private static void seedDiaryConsentFixture(Store store, long obs18, long obs19, long normal) {
        Diary.Book book = new Diary.Book(store.narrative());
        book.save(new Diary.Entry(DIARY_MIXED_DATE,
                MANUAL_DIARY_TEXT + "\n" + DELETED_DIARY_18 + "の一文\n" + DELETED_DIARY_19 + "の一文\n" + KEPT_DIARY_TEXT,
                List.of(new Diary.Item("memory", DELETED_DIARY_18, "entry:" + obs18, 1L, DELETED_DIARY_18 + "の一文"),
                        new Diary.Item("memory", DELETED_DIARY_19, "entry:" + obs19, 1L, DELETED_DIARY_19 + "の一文"),
                        new Diary.Item("memory", KEPT_DIARY_TEXT, "entry:" + normal, 1L, KEPT_DIARY_TEXT)),
                false, 1L, "device"));
        book.save(new Diary.Entry(DIARY_TARGET_ONLY_DATE,
                DELETED_DIARY_18 + "\n" + DELETED_DIARY_19,
                List.of(new Diary.Item("memory", DELETED_DIARY_18, "entry:" + obs18, 1L, DELETED_DIARY_18),
                        new Diary.Item("memory", DELETED_DIARY_19, "entry:" + obs19, 1L, DELETED_DIARY_19)),
                false, 1L, "device"));
        book.save(new Diary.Entry(DIARY_UNRELATED_DATE,
                KEPT_DIARY_TEXT,
                List.of(new Diary.Item("memory", KEPT_DIARY_TEXT, "entry:" + normal, 1L, KEPT_DIARY_TEXT)),
                false, 1L, "device"));
    }

    private static void assertDiaryConsentFixturePresent(Store store, long obs18, long obs19, long normal, String stage) {
        Diary.Book book = new Diary.Book(store.narrative());
        String mixedRaw = store.narrative().read("diary:" + DIARY_MIXED_DATE);
        assertNotNull(stage + ": mixed diary fixture present", mixedRaw);
        assertTrue(stage + ": deleted-entry refs exist before cleanup",
                mixedRaw.contains("entry:" + obs18) && mixedRaw.contains("entry:" + obs19));
        assertTrue(stage + ": unrelated entry ref exists before cleanup", mixedRaw.contains("entry:" + normal));
        assertFalse(stage + ": deleted obs18 diary fixture searchable", book.search(DELETED_DIARY_18, 10).isEmpty());
        assertFalse(stage + ": deleted obs19 diary fixture searchable", book.search(DELETED_DIARY_19, 10).isEmpty());
        String context = ContextData.recall(book, "今日の日記を思い出して",
                java.time.LocalDateTime.of(2026, 12, 19, 12, 0));
        assertTrue(stage + ": promptContext includes fixture deleted text before cleanup",
                context.contains("秘密の合図") || context.contains("月の地図"));
    }

    private static String adaptationNote(String body) {
        return AdaptationSignalParser.clip(body, 48);
    }

    private static void seedAdaptationConsentFixture(Store store, String body18, String body19, long now) {
        store.prefs.edit().putBoolean(AdaptiveProfile.PREF_ENABLED, true).apply();
        AdaptiveProfile adaptation = store.adaptation();
        String note18 = adaptationNote(body18);
        String note19 = adaptationNote(body19);
        adaptation.observeSignal(AdaptiveProfile.TOPIC_PREFIX + "星のスープ", "like", "direct", 0.9, body18, "", now);
        adaptation.observeSignal(AdaptiveProfile.TOPIC_PREFIX + "月の地図", "dislike", "direct", 0.9, body19, "", now);
        // Deleted-body-derived explicit/hidden state exercises every persisted profile section.
        String derivedDomain = AdaptiveProfile.TOPIC_PREFIX + note18;
        adaptation.setExplicit(derivedDomain, "like", now);
        adaptation.delete(derivedDomain, "like", now);
        assertTrue("adaptation fixture records deleted-entry-derived topic",
                adaptation.items().stream().anyMatch(it -> it.domain().equals(AdaptiveProfile.TOPIC_PREFIX + "星のスープ")));
        String persisted = store.narrative().read(AdaptiveProfile.KEY);
        String journal = store.narrative().read(AdaptiveProfile.KEY_JOURNAL);
        assertTrue("adaptation fixture persisted deleted-entry body",
                persisted != null && persisted.contains(note18) && persisted.contains(note19));
        assertTrue("adaptation journal fixture recorded deleted-entry body",
                journal != null && journal.contains(note18) && journal.contains(note19));
    }

    private static void assertDiaryConsentFixtureCleaned(Store store, long obs18, long obs19, long normal, String stage) {
        Diary.Book book = new Diary.Book(store.narrative());
        String mixedRaw = store.narrative().read("diary:" + DIARY_MIXED_DATE);
        assertNotNull(stage + ": mixed diary entry retained after ref-scoped cleanup", mixedRaw);
        assertFalse(stage + ": deleted obs18 ref remains in diary DB", mixedRaw.contains("entry:" + obs18));
        assertFalse(stage + ": deleted obs19 ref remains in diary DB", mixedRaw.contains("entry:" + obs19));
        assertFalse(stage + ": deleted obs18 text remains in diary DB", mixedRaw.contains(DELETED_DIARY_18));
        assertFalse(stage + ": deleted obs19 text remains in diary DB", mixedRaw.contains(DELETED_DIARY_19));
        assertTrue(stage + ": unrelated entry ref retained in mixed diary", mixedRaw.contains("entry:" + normal));
        assertTrue(stage + ": manual line retained in mixed diary DB", mixedRaw.contains(MANUAL_DIARY_TEXT));
        assertTrue(stage + ": unrelated diary item retained in mixed diary DB", mixedRaw.contains(KEPT_DIARY_TEXT));
        Diary.Entry mixed = book.get(DIARY_MIXED_DATE);
        assertNotNull(stage + ": mixed diary entry readable", mixed);
        assertEquals(stage + ": only unrelated item remains", 1, mixed.items().size());
        assertEquals("entry:" + normal, mixed.items().get(0).ref());
        assertTrue(stage + ": manual line retained in mixed body", mixed.body().contains(MANUAL_DIARY_TEXT));
        assertTrue(stage + ": unrelated line retained in mixed body", mixed.body().contains(KEPT_DIARY_TEXT));
        assertFalse(stage + ": deleted item lines removed from mixed body",
                mixed.body().contains(DELETED_DIARY_18) || mixed.body().contains(DELETED_DIARY_19));
        assertNull(stage + ": target-only diary entry removed", book.get(DIARY_TARGET_ONLY_DATE));
        String unrelatedRaw = store.narrative().read("diary:" + DIARY_UNRELATED_DATE);
        assertNotNull(stage + ": unrelated-entry diary retained in DB", unrelatedRaw);
        assertTrue(stage + ": unrelated-entry ref retained", unrelatedRaw.contains("entry:" + normal));
        assertTrue(stage + ": unrelated-entry body retained", unrelatedRaw.contains(KEPT_DIARY_TEXT));
        String manualRaw = store.narrative().read("diary:" + DIARY_MANUAL_DATE);
        assertNotNull(stage + ": manual diary retained in DB", manualRaw);
        assertTrue(stage + ": manual diary body untouched", manualRaw.contains(MANUAL_DIARY_TEXT));
        assertTrue(stage + ": diary search excludes deleted obs18 text", book.search(DELETED_DIARY_18, 10).isEmpty());
        assertTrue(stage + ": diary search excludes deleted obs19 text", book.search(DELETED_DIARY_19, 10).isEmpty());
        assertFalse(stage + ": manual diary searchable", book.search(MANUAL_DIARY_TEXT, 10).isEmpty());
        assertFalse(stage + ": unrelated-entry diary searchable", book.search(KEPT_DIARY_TEXT, 10).isEmpty());
        String mixedContext = ContextData.recall(book, "今日の日記を思い出して",
                java.time.LocalDateTime.of(2026, 12, 19, 12, 0));
        assertTrue(stage + ": promptContext retains manual diary", mixedContext.contains(MANUAL_DIARY_TEXT));
        assertTrue(stage + ": promptContext retains unrelated diary", mixedContext.contains(KEPT_DIARY_TEXT));
        assertFalse(stage + ": promptContext excludes deleted diary text",
                mixedContext.contains("秘密の合図") || mixedContext.contains("月の地図"));
        String targetOnlyContext = ContextData.recall(book, "今日の日記を思い出して",
                java.time.LocalDateTime.of(2026, 12, 18, 12, 0));
        assertFalse(stage + ": promptContext excludes target-only diary text",
                targetOnlyContext.contains("秘密の合図") || targetOnlyContext.contains("月の地図"));
        String manualContext = ContextData.recall(book, "今日の日記を思い出して",
                java.time.LocalDateTime.of(2026, 12, 21, 12, 0));
        assertTrue(stage + ": promptContext retains manual diary body", manualContext.contains(MANUAL_DIARY_TEXT));
    }

    private static void assertAdaptationConsentFixtureCleaned(Store store, String body18, String body19, String stage) {
        AdaptiveProfile adaptation = store.adaptation();
        String note18 = adaptationNote(body18);
        String note19 = adaptationNote(body19);
        assertTrue(stage + ": adaptation no longer exposes deleted-entry topic preferences",
                adaptation.items().stream().noneMatch(it -> it.domain().equals(AdaptiveProfile.TOPIC_PREFIX + "星のスープ")
                        || it.domain().equals(AdaptiveProfile.TOPIC_PREFIX + "月の地図")
                        || it.domain().contains(note18) || it.domain().contains(note19)));
        String persisted = store.narrative().read(AdaptiveProfile.KEY);
        String journal = store.narrative().read(AdaptiveProfile.KEY_JOURNAL);
        String liveJournal = adaptation.journalEvents().toString();
        assertTrue(stage + ": persisted adaptation root has no deleted-entry text",
                persisted == null || (!persisted.contains(note18) && !persisted.contains(note19)));
        assertTrue(stage + ": persisted adaptation journal has no deleted-entry text",
                journal == null || (!journal.contains(note18) && !journal.contains(note19)));
        assertTrue(stage + ": live adaptation journal has no deleted-entry text",
                !liveJournal.contains(note18) && !liveJournal.contains(note19));
        assertTrue(stage + ": adaptation journal stays integrity-valid after purge", adaptation.journalHealthy());
    }

    @Test public void withdrawDeletesScreenObservationsDerivedIndexAndKeepsUnrelatedData() throws Exception {
        String name = db("withdraw");
        long now = 1_800_000_000_000L;
        long obs18, obs19, normal, history, historyObs, nonObsShared;
        long derObs18, derObs19, derNarrative, derNormal, derHistory, derHistoryJoke;
        String body18, body19;
        Store store = new Store(context, name);
        try {
            // Initialize the archive first so observation bodies would also enter archive:blob if not cleaned up.
            store.memoryArchive();
            obs18 = SharedExperienceMemory.record(store, SharedExperienceMemory.Kind.WEB_FINDING,
                    "星のスープの投稿", "obs_phase18_secret", "画面観測テストの星のスープ 秘密の合図", "",
                    3, 80, false, now, List.of());
            assertTrue("Phase 18 observation stored", obs18 > 0);
            JSONObject row18 = store.memoryRow(obs18);
            assertNotNull(row18);
            assertEquals("shared:web:obs_phase18_secret", row18.optString("event_key"));
            body18 = row18.optString("body");

            obs19 = store.add("memory", "[画面観測:web] 画面理解テストの月の地図 忘却対象", "screen19", 3);
            assertTrue("Phase 19 screen observation stored", obs19 > 0);
            body19 = store.memoryRow(obs19).optString("body");

            normal = store.add("episode", "通常のユーザー記憶 残すべき灯台の記録", "user", 4);
            history = store.addDetailed("episode", "[会話] 履歴スコープの会話 残すべき話し合い", "ai", 3, 85,
                    "星のスープの投稿", "shared:conversation:conv_phase18_keep", List.of(), false);
            // Actual Phase17Coordinator.optIn -> draftObservation(userTurn=true) history-conversation shape:
            // Kind.CONVERSATION + user source + eventId obs_* -> event_key shared:conversation:obs_*.
            historyObs = SharedExperienceMemory.record(store, SharedExperienceMemory.Kind.CONVERSATION,
                    "星のスープの投稿", "obs_phase17_history_keep", "履歴会話の観測形式 残すべき会話記憶", "",
                    3, 90, true, now, List.of());
            JSONObject historyObsRow = store.memoryRow(historyObs);
            assertNotNull(historyObsRow);
            assertEquals("episode", historyObsRow.optString("kind"));
            assertEquals("shared:conversation:obs_phase17_history_keep", historyObsRow.optString("event_key"));
            nonObsShared = SharedExperienceMemory.recordWatchedVideo(store, "星のスープの投稿", "ep_keep",
                    "通常の共有体験 残す記憶", "", 3, 80, true, now, List.of());
            assertTrue(normal > 0 && history > 0 && historyObs > 0 && nonObsShared > 0);

            store.narrative().write("work:星のスープの投稿", "{\"title\":\"星のスープの投稿\"}");
            store.narrative().write("bond", "{\"work\":\"星のスープの投稿\"}");
            store.narrative().write("predictions", "{}");
            store.narrative().write("world:v1", "{}");
            store.narrative().write("diary:2026-12-21", "{\"body\":\"" + MANUAL_DIARY_TEXT + "\"}");
            seedDiaryConsentFixture(store, obs18, obs19, normal);
            seedAdaptationConsentFixture(store, body18, body19, now);

            long gen = store.deletionGeneration();
            derObs18 = store.addDerived(gen, "reflection", "memory", "星のスープの投稿",
                    "画面観測の派生要約 秘密の合図", List.of("entry:" + obs18));
            UnifiedMemoryLedger.Derived ledgerDerived = UnifiedMemoryLedger.putDerived(store.narrative(),
                    "screen_understanding", "画面理解の派生要約 月の地図", List.of("entry:" + obs19),
                    "星のスープの投稿", now, 40, false);
            assertNotNull("Phase 19 ledger derived stored", ledgerDerived);
            derObs19 = Long.parseLong(ledgerDerived.id());
            derNarrative = store.addDerived(gen, "summary", "narrativeMemory", "星のスープの投稿",
                    "物語スコープ要約 秘密の合図", List.of("entry:" + normal));
            derNormal = store.addDerived(gen, "inside_joke", "memory", "灯台", "通常記憶の派生 残すネタ",
                    List.of("entry:" + normal));
            derHistory = store.addDerived(gen, "reflection", "memory", "星のスープの投稿",
                    "履歴会話の派生要約 残すべき会話派生", List.of("entry:" + historyObs));
            derHistoryJoke = store.addDerived(gen, "inside_joke", "memory", "星のスープの投稿",
                    "履歴会話の内輪ネタ 残すべき会話ネタ", List.of("entry:" + historyObs));
            assertTrue(derObs18 > 0 && derObs19 > 0 && derNarrative > 0 && derNormal > 0
                    && derHistory > 0 && derHistoryJoke > 0);

            // Before withdrawal, both observation forms are searchable and the Phase 18 form is recallable.
            assertDiaryConsentFixturePresent(store, obs18, obs19, normal, "pre-withdraw");
            assertFalse(store.searchMemories("秘密の合図", SqliteMemorySearch.Filter.all(), 10, true).isEmpty());
            assertFalse(store.searchMemories("月の地図", SqliteMemorySearch.Filter.all(), 10, true).isEmpty());
            assertTrue("archive fixture contains Phase 18 observation before withdraw",
                    store.memoryArchive().search("秘密の合図", MemoryArchive.Filter.all(now + 10_000), 20).stream()
                            .anyMatch(h -> h.item().id() == obs18 && h.item().body().contains("秘密の合図")));
            assertTrue("archive fixture contains Phase 19 observation before withdraw",
                    store.memoryArchive().search("月の地図", MemoryArchive.Filter.all(now + 10_000), 20).stream()
                            .anyMatch(h -> h.item().id() == obs19 && h.item().body().contains("月の地図")));
            assertTrue(SharedExperienceMemory.recall(store, "秘密の合図", "", now + 1000, 5).stream()
                    .anyMatch(r -> r.memory().id() == obs18));

            long generationBefore = store.deletionGeneration();
            long withdrawalGeneration = store.withdrawNarrativeConsent();
            assertEquals("same durable generation advances once", generationBefore + 1, withdrawalGeneration);

            // Narrative rows deleted; diary scope retained, and only deleted-entry-sourced diary content is removed.
            assertNull(store.narrative().read("work:星のスープの投稿"));
            assertNull(store.narrative().read("bond"));
            assertNull(store.narrative().read("predictions"));
            assertNull(store.narrative().read("world:v1"));
            assertNotNull("diary scope retained", store.narrative().read("diary:2026-12-21"));
            assertDiaryConsentFixtureCleaned(store, obs18, obs19, normal, "after-withdraw");
            assertAdaptationConsentFixtureCleaned(store, body18, body19, "after-withdraw");

            // Primary observation entries and all their search-index rows are gone.
            assertNull(store.memoryRow(obs18));
            assertNull(store.memoryRow(obs19));
            assertEquals(0, scalar(store, "SELECT COUNT(*) FROM entries WHERE id IN (?,?)",
                    Long.toString(obs18), Long.toString(obs19)));
            assertEquals(0, searchRows(store, 2, Long.toString(obs18), Long.toString(obs19)));
            assertEquals(0, docRows(store, 2, Long.toString(obs18), Long.toString(obs19)));
            assertTrue(store.searchMemories("秘密の合図", SqliteMemorySearch.Filter.all(), 10, true).isEmpty());
            assertTrue(store.searchMemories("月の地図", SqliteMemorySearch.Filter.all(), 10, true).isEmpty());
            assertTrue(store.related("秘密の合図").stream().noneMatch(r -> r.optLong("id") == obs18));
            assertTrue(store.like("月の地図", 10).isEmpty());
            assertTrue(SharedExperienceMemory.recall(store, "秘密の合図", "", now + 2000, 5).stream()
                    .noneMatch(r -> r.memory().id() == obs18));

            // Derived rows tied to the observation entries (and narrativeMemory scope) are gone; unrelated remains.
            assertTrue(store.derivedMemories("reflection", null, null).stream().noneMatch(o -> o.optLong("id") == derObs18));
            assertTrue(store.derivedMemories("screen_understanding", null, null).isEmpty());
            assertTrue(store.derivedMemories("summary", null, null).stream().noneMatch(o -> o.optLong("id") == derNarrative));
            assertTrue("unrelated memory-scope derived retained",
                    store.derivedMemories("inside_joke", null, null).stream().anyMatch(o -> o.optLong("id") == derNormal));
            assertEquals(0, scalar(store, "SELECT COUNT(*) FROM derived_memories WHERE id IN (?,?,?)",
                    Long.toString(derObs18), Long.toString(derObs19), Long.toString(derNarrative)));

            // Unrelated entries (normal user, history conversation, non-observation shared) remain searchable.
            assertNotNull(store.memoryRow(normal));
            assertNotNull(store.memoryRow(history));
            assertNotNull(store.memoryRow(historyObs));
            assertNotNull(store.memoryRow(nonObsShared));
            assertEquals("shared:conversation:obs_phase17_history_keep",
                    store.memoryRow(historyObs).optString("event_key"));
            assertTrue("history-conversation obs_* derived reflection retained",
                    store.derivedMemories("reflection", null, null).stream().anyMatch(o -> o.optLong("id") == derHistory));
            assertTrue("history-conversation obs_* derived joke retained",
                    store.derivedMemories("inside_joke", null, null).stream().anyMatch(o -> o.optLong("id") == derHistoryJoke));
            assertTrue(store.searchMemories("残すべき灯台", SqliteMemorySearch.Filter.all(), 10, true).stream()
                    .anyMatch(h -> h.doc().id == normal));
            assertTrue(store.searchMemories("履歴スコープ", SqliteMemorySearch.Filter.all(), 10, true).stream()
                    .anyMatch(h -> h.doc().id == history));
            assertTrue(store.searchMemories("残すべき会話記憶", SqliteMemorySearch.Filter.all(), 10, true).stream()
                    .anyMatch(h -> h.doc().id == historyObs));
            assertTrue(store.searchMemories("通常の共有体験", SqliteMemorySearch.Filter.all(), 10, true).stream()
                    .anyMatch(h -> h.doc().id == nonObsShared));
            assertNull("Phase 18 observation item removed from archive", store.memoryArchive().get(obs18));
            assertNull("Phase 19 observation item removed from archive", store.memoryArchive().get(obs19));
            assertTrue("archive search excludes deleted Phase 18 observation body",
                    store.memoryArchive().search("秘密の合図", MemoryArchive.Filter.all(now + 10_000), 20).stream()
                            .noneMatch(h -> h.item().id() == obs18 || h.item().body().contains("秘密の合図")));
            assertTrue("archive search excludes deleted Phase 19 observation body",
                    store.memoryArchive().search("月の地図", MemoryArchive.Filter.all(now + 10_000), 20).stream()
                            .noneMatch(h -> h.item().id() == obs19 || h.item().body().contains("月の地図")));
            assertTrue(store.memoryArchive().search("残すべき灯台", MemoryArchive.Filter.all(now + 10_000), 5).stream()
                    .anyMatch(h -> h.item().id() == normal));

            // Tombstones keep only entry IDs + 16-hex text hashes, never raw observation text.
            List<JSONObject> tombstones = store.deletionTombstones();
            assertTrue(hasTombstone(tombstones, "entry:" + obs18, PrivacySanitizer.textHash16(body18)));
            assertTrue(hasTombstone(tombstones, "entry:" + obs19, PrivacySanitizer.textHash16(body19)));
            String tombText = tombstones.toString();
            assertFalse("no raw Phase 18 body in tombstones", tombText.contains("秘密の合図"));
            assertFalse("no raw Phase 19 body in tombstones", tombText.contains("月の地図"));
            assertFalse("no raw observation fragment in tombstones", tombText.contains("画面観測") || tombText.contains("画面理解"));
            assertFalse("history conversation obs_* entry is not tombstoned", tombText.contains("entry:" + historyObs));
            for (JSONObject t : tombstones) {
                String hash = t.optString("text_hash16", "");
                if (hash.isEmpty()) continue;
                assertTrue("text_hash16 must stay a 16-hex prefix", hash.matches("[0-9a-f]{16}"));
            }

            // Backup re-import of deleted observation text is rejected; a fresh different memory imports fine.
            store.importMemories("[{\"kind\":\"episode\",\"body\":\"" + sqlString(body18)
                    + "\",\"source\":\"user\",\"weight\":4},{\"kind\":\"episode\",\"body\":\"" + sqlString(body19)
                    + "\",\"source\":\"user\",\"weight\":4}]");
            assertEquals(0, store.rows("memory", 1000).stream()
                    .filter(r -> r.optString("body").equals(body18) || r.optString("body").equals(body19)).count());
            store.importMemories("[{\"kind\":\"episode\",\"body\":\"同意撤回後の新しい記憶 朝日\",\"source\":\"user\",\"weight\":3}]");
            assertTrue(store.rows("memory", 1000).stream().anyMatch(r -> r.optString("body").equals("同意撤回後の新しい記憶 朝日")));

            // A second withdrawal stays monotonic and idempotent (no resurrection, no raw tombstones).
            long genBeforeSecond = store.deletionGeneration();
            long secondGeneration = store.withdrawNarrativeConsent();
            assertTrue(secondGeneration > genBeforeSecond);
            assertEquals(0, scalar(store, "SELECT COUNT(*) FROM entries WHERE id IN (?,?)",
                    Long.toString(obs18), Long.toString(obs19)));
            assertDiaryConsentFixtureCleaned(store, obs18, obs19, normal, "second-withdraw");
            assertNotNull(store.memoryRow(normal));
            assertNotNull(store.memoryRow(history));
            assertNotNull(store.memoryRow(historyObs));
            assertFalse(store.deletionTombstones().toString().contains("秘密の合図"));
            assertEquals("unrelated memory-scope derived still present",
                    1L, store.derivedMemories("inside_joke", null, null).stream()
                            .filter(o -> o.optLong("id") == derNormal).count());
        } finally { store.close(); }

        Store reopened = new Store(context, name);
        try {
            assertNull("Phase 18 observation stays gone after restart", reopened.memoryRow(obs18));
            assertNull("Phase 19 observation stays gone after restart", reopened.memoryRow(obs19));
            assertTrue(reopened.searchMemories("秘密の合図", SqliteMemorySearch.Filter.all(), 10, true).isEmpty());
            assertTrue(reopened.searchMemories("月の地図", SqliteMemorySearch.Filter.all(), 10, true).isEmpty());
            assertTrue(SharedExperienceMemory.recall(reopened, "秘密の合図", "", now + 5000, 5).isEmpty());
            assertFalse("unrelated user memory searchable after restart",
                    reopened.searchMemories("残すべき灯台", SqliteMemorySearch.Filter.all(), 10, true).isEmpty());
            assertFalse("history conversation searchable after restart",
                    reopened.searchMemories("履歴スコープ", SqliteMemorySearch.Filter.all(), 10, true).isEmpty());
            assertNotNull("history-conversation obs_* entry retained after restart", reopened.memoryRow(historyObs));
            assertTrue("history-conversation obs_* searchable after restart",
                    reopened.searchMemories("残すべき会話記憶", SqliteMemorySearch.Filter.all(), 10, true).stream()
                            .anyMatch(h -> h.doc().id == historyObs));
            assertTrue("history-conversation derived reflection retained after restart",
                    reopened.derivedMemories("reflection", null, null).stream().anyMatch(o -> o.optLong("id") == derHistory));
            assertTrue("history-conversation derived joke retained after restart",
                    reopened.derivedMemories("inside_joke", null, null).stream().anyMatch(o -> o.optLong("id") == derHistoryJoke));
            assertEquals(0, searchRows(reopened, 2, Long.toString(obs18), Long.toString(obs19)));
            assertEquals(0, docRows(reopened, 2, Long.toString(obs18), Long.toString(obs19)));
            assertTrue(reopened.derivedMemories("reflection", null, null).stream().noneMatch(o -> o.optLong("id") == derObs18));
            assertTrue(reopened.derivedMemories("screen_understanding", null, null).isEmpty());
            assertTrue(reopened.derivedMemories("inside_joke", null, null).stream().anyMatch(o -> o.optLong("id") == derNormal));
            assertNotNull(reopened.narrative().read("diary:2026-12-21"));
            assertDiaryConsentFixtureCleaned(reopened, obs18, obs19, normal, "after-restart");
            assertAdaptationConsentFixtureCleaned(reopened, body18, body19, "after-restart");
            String tombText = reopened.deletionTombstones().toString();
            assertTrue(tombText.contains("entry:" + obs18));
            assertTrue(tombText.contains("entry:" + obs19));
            assertFalse(tombText.contains("秘密の合図") || tombText.contains("月の地図"));
            // Re-import after restart is still refused by the persisted hash tombstones.
            reopened.importMemories("[{\"kind\":\"episode\",\"body\":\"" + sqlString(body18)
                    + "\",\"source\":\"user\",\"weight\":4}]");
            assertEquals(0, reopened.rows("memory", 1000).stream().filter(r -> r.optString("body").equals(body18)).count());
        } finally { reopened.close(); }
    }

    @Test public void crashRecoveryMarkerCompletesSameDeletionIdempotently() throws Exception {
        String name = db("recovery");
        long now = 1_800_000_000_000L;
        long obs18, obs19, normal, historyObs, derObs18, derNarrative, derNormal, derHistory, derHistoryJoke, markerGeneration;
        String body18, body19;
        Store store = new Store(context, name);
        try {
            // Deleted fixtures use the deletion-only marker 撤去テスト so the post-recovery search contract
            // cannot collide with retained bodies (which intentionally keep the shared term 回復).
            obs18 = SharedExperienceMemory.record(store, SharedExperienceMemory.Kind.WEB_FINDING,
                    "回復作品", "obs_recovery_secret", "撤去テストの観測 灯台の秘密", "", 3, 80, false, now, List.of());
            obs19 = store.add("memory", "[画面観測:web] 撤去テストの画面理解 月の地図", "screen19", 3);
            normal = store.add("episode", "回復後も残る通常記憶 港の灯", "user", 4);
            historyObs = SharedExperienceMemory.record(store, SharedExperienceMemory.Kind.CONVERSATION,
                    "回復作品", "obs_recovery_history", "履歴会話の観測形式 残すべき会話記憶", "",
                    3, 90, true, now, List.of());
            assertTrue(obs18 > 0 && obs19 > 0 && normal > 0 && historyObs > 0);
            JSONObject historyRow = store.memoryRow(historyObs);
            assertEquals("episode", historyRow.optString("kind"));
            assertEquals("shared:conversation:obs_recovery_history", historyRow.optString("event_key"));
            body18 = store.memoryRow(obs18).optString("body");
            body19 = store.memoryRow(obs19).optString("body");
            store.narrative().write("work:回復作品", "{\"title\":\"回復作品\"}");
            store.narrative().write("bond", "{\"work\":\"回復作品\"}");
            store.narrative().write("diary:2026-12-21", "{\"body\":\"" + MANUAL_DIARY_TEXT + "\"}");
            seedDiaryConsentFixture(store, obs18, obs19, normal);
            seedAdaptationConsentFixture(store, body18, body19, now);
            long generation = store.deletionGeneration();
            derObs18 = store.addDerived(generation, "reflection", "memory", "回復作品",
                    "撤去テストの画面観測派生", List.of("entry:" + obs18));
            derNarrative = store.addDerived(generation, "summary", "narrativeMemory", "回復作品",
                    "撤去テストの物語派生", List.of("entry:" + normal));
            derNormal = store.addDerived(generation, "inside_joke", "memory", "港", "回復後も残る派生",
                    List.of("entry:" + normal));
            derHistory = store.addDerived(generation, "reflection", "memory", "回復作品",
                    "回復後の履歴会話派生要約", List.of("entry:" + historyObs));
            derHistoryJoke = store.addDerived(generation, "inside_joke", "memory", "回復作品",
                    "回復後の履歴会話内輪ネタ", List.of("entry:" + historyObs));
            assertTrue(derObs18 > 0 && derNarrative > 0 && derNormal > 0 && derHistory > 0 && derHistoryJoke > 0);

            // Emulate the durable marker commit window: marker + generation + consent tombstone are committed,
            // then the process dies before applyConsentScope physically erases anything.
            markerGeneration = generation + 1;
            SQLiteDatabase db = store.getWritableDatabase();
            db.beginTransaction();
            try {
                db.execSQL("INSERT OR REPLACE INTO deletion_state(key,value) VALUES(?,?)",
                        new Object[]{"generation", Long.toString(markerGeneration)});
                db.execSQL("INSERT INTO deletion_state(key,value) VALUES(?,?)",
                        new Object[]{"consent_withdraw:" + markerGeneration, "{\"scope\":\"narrativeMemory\"}"});
                db.execSQL("INSERT INTO deletion_tombstones(generation,scope,target_id,text_hash16,deleted_at,reason) "
                                + "VALUES(?,?,?,?,?,?)",
                        new Object[]{markerGeneration, "consent", "narrativeMemory", "", now, "consent_withdraw"});
                db.setTransactionSuccessful();
            } finally { db.endTransaction(); }
            assertNotNull("rows still exist in the crash window", store.memoryRow(obs18));
            assertNotNull(store.memoryRow(obs19));
            assertFalse(store.derivedMemories(null, null, null).isEmpty());
            assertDiaryConsentFixturePresent(store, obs18, obs19, normal, "recovery-crash-window");
            List<SqliteMemorySearch.Hit> crashWindowHits =
                    store.searchMemories("撤去テスト", SqliteMemorySearch.Filter.all(), 20, true);
            assertTrue("deletion-only fixture marker hits the target observations in the crash window",
                    crashWindowHits.stream().anyMatch(h -> h.doc().id == obs18)
                            && crashWindowHits.stream().anyMatch(h -> h.doc().id == obs19));
        } finally { store.close(); }

        Store recovered = new Store(context, name);
        try {
            assertNull("Phase 18 observation removed by startup recovery", recovered.memoryRow(obs18));
            assertNull("Phase 19 observation removed by startup recovery", recovered.memoryRow(obs19));
            assertNotNull("unrelated memory survives recovery", recovered.memoryRow(normal));
            assertNotNull("history-conversation obs_* survives consent recovery", recovered.memoryRow(historyObs));
            assertTrue("history-conversation obs_* searchable after consent recovery",
                    recovered.searchMemories("残すべき会話記憶", SqliteMemorySearch.Filter.all(), 10, true).stream()
                            .anyMatch(h -> h.doc().id == historyObs));
            assertTrue("history-conversation derived reflection survives consent recovery",
                    recovered.derivedMemories("reflection", null, null).stream().anyMatch(o -> o.optLong("id") == derHistory));
            assertTrue("history-conversation derived joke survives consent recovery",
                    recovered.derivedMemories("inside_joke", null, null).stream().anyMatch(o -> o.optLong("id") == derHistoryJoke));
            List<SqliteMemorySearch.Hit> deletedMarkerHits =
                    recovered.searchMemories("撤去テスト", SqliteMemorySearch.Filter.all(), 20, true);
            assertTrue("deletion-only fixture marker returns no hits after recovery", deletedMarkerHits.isEmpty());
            assertTrue("deleted obs18/obs19 ids are absent from deletion-marker search hits",
                    deletedMarkerHits.stream().noneMatch(h -> h.doc().id == obs18 || h.doc().id == obs19));
            for (String deletedPhrase : List.of("灯台の秘密", "月の地図")) {
                List<SqliteMemorySearch.Hit> phraseHits =
                        recovered.searchMemories(deletedPhrase, SqliteMemorySearch.Filter.all(), 20, true);
                assertTrue("deleted observation ids are absent from search hits for " + deletedPhrase,
                        phraseHits.stream().noneMatch(h -> h.doc().id == obs18 || h.doc().id == obs19));
            }
            assertTrue("retained normal memory is searchable after recovery",
                    recovered.searchMemories("通常記憶", SqliteMemorySearch.Filter.all(), 10, true).stream()
                            .anyMatch(h -> h.doc().id == normal));
            List<SqliteMemorySearch.Hit> retainedRecoveryHits =
                    recovered.searchMemories("回復", SqliteMemorySearch.Filter.all(), 20, true);
            assertTrue("retained fixture keeps the shared term 回復 searchable",
                    retainedRecoveryHits.stream().anyMatch(h -> h.doc().id == normal));
            assertTrue("deleted observation ids are absent from shared-term search hits",
                    retainedRecoveryHits.stream().noneMatch(h -> h.doc().id == obs18 || h.doc().id == obs19));
            assertEquals(0, searchRows(recovered, 2, Long.toString(obs18), Long.toString(obs19)));
            assertEquals(0, docRows(recovered, 2, Long.toString(obs18), Long.toString(obs19)));
            assertNull(recovered.narrative().read("work:回復作品"));
            assertNull(recovered.narrative().read("bond"));
            assertNotNull(recovered.narrative().read("diary:2026-12-21"));
            assertDiaryConsentFixtureCleaned(recovered, obs18, obs19, normal, "after-recovery");
            assertAdaptationConsentFixtureCleaned(recovered, body18, body19, "after-recovery");
            assertTrue(recovered.derivedMemories("reflection", null, null).stream().noneMatch(o -> o.optLong("id") == derObs18));
            assertTrue(recovered.derivedMemories("summary", null, null).stream().noneMatch(o -> o.optLong("id") == derNarrative));
            assertTrue(recovered.derivedMemories("inside_joke", null, null).stream().anyMatch(o -> o.optLong("id") == derNormal));
            List<JSONObject> tombstones = recovered.deletionTombstones();
            assertTrue(hasTombstone(tombstones, "entry:" + obs18, PrivacySanitizer.textHash16(body18)));
            assertTrue(hasTombstone(tombstones, "entry:" + obs19, PrivacySanitizer.textHash16(body19)));
            assertFalse(tombstones.toString().contains("灯台の秘密") || tombstones.toString().contains("月の地図"));
            assertFalse("history-conversation obs_* entry has no tombstone",
                    tombstones.toString().contains("entry:" + historyObs));
            assertEquals("marker completed by recovery", 0L,
                    scalar(recovered, "SELECT COUNT(*) FROM deletion_state WHERE key LIKE 'consent_withdraw:%'"));
            assertEquals("recovery does not advance generation", markerGeneration, recovered.deletionGeneration());
            recovered.importMemories("[{\"kind\":\"episode\",\"body\":\"" + sqlString(body18)
                    + "\",\"source\":\"user\",\"weight\":4},{\"kind\":\"episode\",\"body\":\"" + sqlString(body19)
                    + "\",\"source\":\"user\",\"weight\":4}]");
            assertEquals(0, recovered.rows("memory", 1000).stream()
                    .filter(r -> r.optString("body").equals(body18) || r.optString("body").equals(body19)).count());

            // Re-running recovery with the same marker (another kill/replay) is idempotent.
            List<JSONObject> beforeReplay = recovered.deletionTombstones();
            SQLiteDatabase replayDb = recovered.getWritableDatabase();
            replayDb.execSQL("INSERT INTO deletion_state(key,value) VALUES(?,?)",
                    new Object[]{"consent_withdraw:" + markerGeneration, "{\"scope\":\"narrativeMemory\"}"});
            recovered.close();

            Store replay = new Store(context, name);
            try {
                assertNull(replay.memoryRow(obs18));
                assertNull(replay.memoryRow(obs19));
                assertNotNull(replay.memoryRow(normal));
                assertTrue("deletion-only fixture marker stays unsearchable after recovery replay",
                        replay.searchMemories("撤去テスト", SqliteMemorySearch.Filter.all(), 20, true).isEmpty());
                assertTrue("deleted observation ids stay absent from search hits after replay",
                        replay.searchMemories("回復", SqliteMemorySearch.Filter.all(), 20, true).stream()
                                .noneMatch(h -> h.doc().id == obs18 || h.doc().id == obs19));
                assertTrue("retained normal memory stays searchable after recovery replay",
                        replay.searchMemories("通常記憶", SqliteMemorySearch.Filter.all(), 10, true).stream()
                                .anyMatch(h -> h.doc().id == normal));
                assertTrue("history-conversation obs_* stays searchable after recovery replay",
                        replay.searchMemories("残すべき会話記憶", SqliteMemorySearch.Filter.all(), 10, true).stream()
                                .anyMatch(h -> h.doc().id == historyObs));
                assertTrue("deleted derived summary stays gone after recovery replay",
                        replay.derivedMemories("summary", null, null).stream().noneMatch(o -> o.optLong("id") == derNarrative));
                assertTrue("deleted observation-derived reflection stays gone after recovery replay",
                        replay.derivedMemories("reflection", null, null).stream().noneMatch(o -> o.optLong("id") == derObs18));
                assertTrue("retained memory-scope derived survives recovery replay",
                        replay.derivedMemories("inside_joke", null, null).stream().anyMatch(o -> o.optLong("id") == derNormal));
                assertNotNull("history-conversation obs_* survives recovery replay", replay.memoryRow(historyObs));
                assertTrue("history-conversation derived reflection survives recovery replay",
                        replay.derivedMemories("reflection", null, null).stream().anyMatch(o -> o.optLong("id") == derHistory));
                assertTrue("history-conversation derived joke survives recovery replay",
                        replay.derivedMemories("inside_joke", null, null).stream().anyMatch(o -> o.optLong("id") == derHistoryJoke));
                assertEquals("generation unchanged on replay", markerGeneration, replay.deletionGeneration());
                assertEquals("tombstones unchanged on replay", beforeReplay.toString(), replay.deletionTombstones().toString());
                assertEquals(0L, scalar(replay, "SELECT COUNT(*) FROM deletion_state WHERE key LIKE 'consent_withdraw:%'"));
                assertNotNull(replay.narrative().read("diary:2026-12-21"));
                assertDiaryConsentFixtureCleaned(replay, obs18, obs19, normal, "after-marker-replay");
                assertAdaptationConsentFixtureCleaned(replay, body18, body19, "after-marker-replay");
            } finally { replay.close(); }
        } finally {
            try { recovered.close(); } catch (RuntimeException ignored) {}
        }
    }

    @Test public void withdrawRemovesScreenObservationsFromEpisodicMirrorAndSearch() throws Exception {
        String storeName = db("episodic-store");
        String episodicName = db("episodic-db");
        long now = 1_800_000_000_000L;
        Store store = new Store(context, storeName);
        CompanionMemory memory = new CompanionMemory(store, episodicName);
        ExecutorService worker = (ExecutorService) field(memory, "worker");
        try {
            memory.awaitReady(8000);
            assertTrue("companion memory ready: " + memory.lastError(), memory.isReady());
            // userShared=true models an explicit shared observation so it is eligible as evidence for recall;
            // the deletion selector is the shared:<kind>:obs_* event_key (source-independent).
            long obs18 = SharedExperienceMemory.record(store, SharedExperienceMemory.Kind.WEB_FINDING,
                    "鏡像テストの作品", "obs_episodic_phase18", "鏡像テストの画面観測 星のスープ 秘密の鍵", "",
                    3, 80, true, now, List.of());
            long obs19 = store.add("memory", "[画面観測:web] 鏡像テストの画面理解 月の地図 忘却対象", "screen19", 3);
            long normal = store.add("episode", "鏡像テストの通常記憶 残す港の灯", "user", 4);
            assertTrue(obs18 > 0 && obs19 > 0 && normal > 0);
            memory.awaitReady(8000);
            EpisodicMemoryEngine engine = (EpisodicMemoryEngine) field(memory, "engine");
            assertNotNull("episodic engine ready", engine);
            Map<Long, Long> before = LegacyMemoryMigrator.loadMapping(engine.store());
            assertTrue("phase18 observation mirrored to episodic DB", before.containsKey(obs18));
            assertTrue("phase19 observation mirrored to episodic DB", before.containsKey(obs19));
            assertTrue("unrelated memory mirrored to episodic DB", before.containsKey(normal));
            long ep18 = before.get(obs18), ep19 = before.get(obs19), epNormal = before.get(normal);
            assertTrue("phase18 mirrored row exists before withdrawal",
                    engine.store().getHot(ep18) != null || engine.store().getColdMeta(ep18) != null);
            RecallResult before18 = memory.search("秘密の鍵", "", "", now + 1000, 5);
            assertNotNull(before18);
            assertTrue("phase18 observation recallable through episodic search", before18.hits.stream()
                    .anyMatch(h -> h.record.text.contains("秘密の鍵")));
            RecallResult before19 = memory.search("月の地図", "", "", now + 1000, 5);
            assertNotNull(before19);
            assertTrue("phase19 observation recallable through episodic search", before19.hits.stream()
                    .anyMatch(h -> h.record.text.contains("月の地図")));

            store.withdrawNarrativeConsent();
            memory.awaitReady(8000);

            assertTrue("durable entry-delete markers completed by CompanionMemory",
                    store.pendingEntryDeletes().isEmpty());
            Map<Long, Long> after = LegacyMemoryMigrator.loadMapping(engine.store());
            assertFalse("phase18 mapping removed", after.containsKey(obs18));
            assertFalse("phase19 mapping removed", after.containsKey(obs19));
            assertTrue("unrelated mapping retained", after.containsKey(normal));
            assertNull("phase18 episodic hot row removed", engine.store().getHot(ep18));
            assertNull("phase18 episodic cold meta removed", engine.store().getColdMeta(ep18));
            assertNull("phase19 episodic hot row removed", engine.store().getHot(ep19));
            assertNull("phase19 episodic cold meta removed", engine.store().getColdMeta(ep19));
            assertTrue("unrelated episodic row retained",
                    engine.store().getHot(epNormal) != null || engine.store().getColdMeta(epNormal) != null);
            RecallResult after18 = memory.search("秘密の鍵", "", "", now + 2000, 5);
            assertTrue("episodic search excludes deleted phase18 text", after18 == null
                    || after18.hits.stream().noneMatch(h -> h.record.text.contains("秘密の鍵")));
            RecallResult after19 = memory.search("月の地図", "", "", now + 2000, 5);
            assertTrue("episodic search excludes deleted phase19 text", after19 == null
                    || after19.hits.stream().noneMatch(h -> h.record.text.contains("月の地図")));
            RecallResult keep = memory.search("残す港の灯", "", "", now + 2000, 5);
            assertNotNull(keep);
            assertFalse("unrelated memory remains recallable", keep.abstained);
            assertTrue(keep.hits.stream().anyMatch(h -> h.record.text.contains("残す港の灯")));
            assertFalse("relationship cache contains no deleted observation text",
                    memory.relationshipSummary().contains("秘密の鍵")
                            || memory.relationshipSummary().contains("月の地図"));
            assertFalse("engine stats cache contains no deleted observation text",
                    memory.engineStatsJson().contains("秘密の鍵") || memory.engineStatsJson().contains("月の地図"));
        } finally {
            closeCompanion(store, memory, worker);
            store.close();
        }
    }

    @Test public void durableEntryMarkersAfterWithdrawRemoveMirroredObservationsOnRestart() throws Exception {
        String storeName = db("episodic-crash-store");
        String episodicName = db("episodic-crash-db");
        long now = 1_800_000_000_000L;
        long obs18, obs19, normal, ep18, ep19, epNormal;
        Store store = new Store(context, storeName);
        CompanionMemory memory = new CompanionMemory(store, episodicName);
        ExecutorService worker = (ExecutorService) field(memory, "worker");
        try {
            memory.awaitReady(8000);
            assertTrue("companion memory ready: " + memory.lastError(), memory.isReady());
            obs18 = SharedExperienceMemory.record(store, SharedExperienceMemory.Kind.WEB_FINDING,
                    "クラッシュ鏡像テストの作品", "obs_crash_phase18", "クラッシュ鏡像テストの観測 珊瑚の鍵", "",
                    3, 80, false, now, List.of());
            obs19 = store.add("memory", "[画面観測:web] クラッシュ鏡像テストの画面理解 銀河の地図", "screen19", 3);
            normal = store.add("episode", "クラッシュ鏡像テストの通常記憶 残す岬の灯", "user", 4);
            assertTrue(obs18 > 0 && obs19 > 0 && normal > 0);
            memory.awaitReady(8000);
            EpisodicMemoryEngine engine = (EpisodicMemoryEngine) field(memory, "engine");
            Map<Long, Long> before = LegacyMemoryMigrator.loadMapping(engine.store());
            assertTrue(before.containsKey(obs18) && before.containsKey(obs19) && before.containsKey(normal));
            ep18 = before.get(obs18);
            ep19 = before.get(obs19);
            epNormal = before.get(normal);
            assertTrue("mirrored phase18 row exists before crash window",
                    engine.store().getHot(ep18) != null || engine.store().getColdMeta(ep18) != null);
        } finally {
            store.memorySink(null);
            memory.awaitReady(5000);
            memory.close();
            worker.awaitTermination(8, TimeUnit.SECONDS);
        }
        // Withdraw with no live CompanionMemory sink: Store must persist entry-delete markers, simulating a
        // process death before the async mirror callback runs.
        store.withdrawNarrativeConsent();
        List<Long> pendingIds = new ArrayList<>();
        for (Store.EntryDelete m : store.pendingEntryDeletes()) pendingIds.add(m.entryId());
        assertTrue("phase18 durable entry marker recorded", pendingIds.contains(obs18));
        assertTrue("phase19 durable entry marker recorded", pendingIds.contains(obs19));
        assertFalse("unrelated entry has no delete marker", pendingIds.contains(normal));
        assertTrue("episodic DB still holds the unobeyed mirror during the crash window",
                episodicRowExistsOnDisk(context, episodicName, ep18));
        store.close();

        Store reopened = new Store(context, storeName);
        CompanionMemory recovered = new CompanionMemory(reopened, episodicName);
        ExecutorService recoveredWorker = (ExecutorService) field(recovered, "worker");
        try {
            recovered.awaitReady(8000);
            assertTrue("recovered companion memory ready: " + recovered.lastError(), recovered.isReady());
            assertTrue("durable entry-delete markers completed on restart",
                    reopened.pendingEntryDeletes().isEmpty());
            EpisodicMemoryEngine recoveredEngine = (EpisodicMemoryEngine) field(recovered, "engine");
            Map<Long, Long> after = LegacyMemoryMigrator.loadMapping(recoveredEngine.store());
            assertFalse("phase18 mapping removed after restart", after.containsKey(obs18));
            assertFalse("phase19 mapping removed after restart", after.containsKey(obs19));
            assertTrue("unrelated mapping retained after restart", after.containsKey(normal));
            assertFalse("phase18 episodic DB row removed after restart",
                    episodicRowExistsOnDisk(context, episodicName, ep18));
            assertFalse("phase19 episodic DB row removed after restart",
                    episodicRowExistsOnDisk(context, episodicName, ep19));
            assertTrue("unrelated episodic DB row retained after restart",
                    episodicRowExistsOnDisk(context, episodicName, epNormal));
            RecallResult after18 = recovered.search("珊瑚の鍵", "", "", now + 2000, 5);
            assertTrue("episodic search excludes restored phase18 text", after18 == null
                    || after18.hits.stream().noneMatch(h -> h.record.text.contains("珊瑚の鍵")));
            RecallResult after19 = recovered.search("銀河の地図", "", "", now + 2000, 5);
            assertTrue("episodic search excludes restored phase19 text", after19 == null
                    || after19.hits.stream().noneMatch(h -> h.record.text.contains("銀河の地図")));
            RecallResult keep = recovered.search("岬の灯", "", "", now + 2000, 5);
            assertNotNull(keep);
            assertFalse("unrelated mirrored memory recallable after restart", keep.abstained);
            assertTrue(keep.hits.stream().anyMatch(h -> h.record.text.contains("岬の灯")));
            assertNull("phase18 Store row removed after restart", reopened.memoryRow(obs18));
            assertNull("phase19 Store row removed after restart", reopened.memoryRow(obs19));
            assertNotNull("unrelated Store row retained after restart", reopened.memoryRow(normal));
        } finally {
            closeCompanion(reopened, recovered, recoveredWorker);
            reopened.close();
        }
    }

    @Test public void consentMarkerRecoveryWithMirrorRemovesEpisodicObservationsAfterRestart() throws Exception {
        String storeName = db("episodic-consent-crash-store");
        String episodicName = db("episodic-consent-crash-db");
        long now = 1_800_000_000_000L;
        long obs18, obs19, normal, ep18, ep19, epNormal, markerGeneration;
        Store store = new Store(context, storeName);
        CompanionMemory memory = new CompanionMemory(store, episodicName);
        ExecutorService worker = (ExecutorService) field(memory, "worker");
        try {
            memory.awaitReady(8000);
            assertTrue("companion memory ready: " + memory.lastError(), memory.isReady());
            obs18 = SharedExperienceMemory.record(store, SharedExperienceMemory.Kind.WEB_FINDING,
                    "同意マーカー回復テストの作品", "obs_consent_recovery_phase18", "同意マーカー回復テストの観測 珊瑚の鍵", "",
                    3, 80, false, now, List.of());
            obs19 = store.add("memory", "[画面観測:web] 同意マーカー回復テストの画面理解 銀河の地図", "screen19", 3);
            normal = store.add("episode", "同意マーカー回復テストの通常記憶 残す岬の灯", "user", 4);
            assertTrue(obs18 > 0 && obs19 > 0 && normal > 0);
            memory.awaitReady(8000);
            EpisodicMemoryEngine engine = (EpisodicMemoryEngine) field(memory, "engine");
            Map<Long, Long> before = LegacyMemoryMigrator.loadMapping(engine.store());
            assertTrue(before.containsKey(obs18) && before.containsKey(obs19) && before.containsKey(normal));
            ep18 = before.get(obs18);
            ep19 = before.get(obs19);
            epNormal = before.get(normal);
            assertTrue("mirrored phase18 row exists before consent marker recovery",
                    engine.store().getHot(ep18) != null || engine.store().getColdMeta(ep18) != null);
        } finally {
            store.memorySink(null);
            memory.awaitReady(5000);
            memory.close();
            worker.awaitTermination(8, TimeUnit.SECONDS);
        }
        // Commit only the durable consent marker/generation and die before applyConsentScope runs.
        long generation = store.deletionGeneration();
        markerGeneration = generation + 1;
        SQLiteDatabase db = store.getWritableDatabase();
        db.beginTransaction();
        try {
            db.execSQL("INSERT OR REPLACE INTO deletion_state(key,value) VALUES(?,?)",
                    new Object[]{"generation", Long.toString(markerGeneration)});
            db.execSQL("INSERT INTO deletion_state(key,value) VALUES(?,?)",
                    new Object[]{"consent_withdraw:" + markerGeneration, "{\"scope\":\"narrativeMemory\"}"});
            db.execSQL("INSERT INTO deletion_tombstones(generation,scope,target_id,text_hash16,deleted_at,reason) "
                            + "VALUES(?,?,?,?,?,?)",
                    new Object[]{markerGeneration, "consent", "narrativeMemory", "", now, "consent_withdraw"});
            db.setTransactionSuccessful();
        } finally { db.endTransaction(); }
        assertNotNull("Store observation still present in crash window", store.memoryRow(obs18));
        assertTrue("episodic mirror still present in crash window",
                episodicRowExistsOnDisk(context, episodicName, ep18));
        store.close();

        Store reopened = new Store(context, storeName);
        try {
            assertNull("phase18 Store row deleted by consent recovery", reopened.memoryRow(obs18));
            assertNull("phase19 Store row deleted by consent recovery", reopened.memoryRow(obs19));
            assertNotNull("unrelated Store row retained by consent recovery", reopened.memoryRow(normal));
            assertFalse("consent recovery creates durable entry-delete markers",
                    reopened.pendingEntryDeletes().isEmpty());
            assertTrue("old episodic mirror still present before CompanionMemory recovery",
                    episodicRowExistsOnDisk(context, episodicName, ep18));
            CompanionMemory recovered = new CompanionMemory(reopened, episodicName);
            ExecutorService recoveredWorker = (ExecutorService) field(recovered, "worker");
            try {
                recovered.awaitReady(8000);
                assertTrue("recovered companion memory ready: " + recovered.lastError(), recovered.isReady());
                assertTrue("entry markers completed after mirror recovery",
                        reopened.pendingEntryDeletes().isEmpty());
                EpisodicMemoryEngine recoveredEngine = (EpisodicMemoryEngine) field(recovered, "engine");
                Map<Long, Long> after = LegacyMemoryMigrator.loadMapping(recoveredEngine.store());
                assertFalse("phase18 mapping removed after consent recovery", after.containsKey(obs18));
                assertFalse("phase19 mapping removed after consent recovery", after.containsKey(obs19));
                assertTrue("unrelated mapping retained after consent recovery", after.containsKey(normal));
                assertFalse("phase18 episodic DB row removed after consent recovery",
                        episodicRowExistsOnDisk(context, episodicName, ep18));
                assertFalse("phase19 episodic DB row removed after consent recovery",
                        episodicRowExistsOnDisk(context, episodicName, ep19));
                assertTrue("unrelated episodic DB row retained after consent recovery",
                        episodicRowExistsOnDisk(context, episodicName, epNormal));
                RecallResult after18 = recovered.search("珊瑚の鍵", "", "", now + 2000, 5);
                assertTrue("episodic search excludes consent-recovered phase18 text", after18 == null
                        || after18.hits.stream().noneMatch(h -> h.record.text.contains("珊瑚の鍵")));
                RecallResult after19 = recovered.search("銀河の地図", "", "", now + 2000, 5);
                assertTrue("episodic search excludes consent-recovered phase19 text", after19 == null
                        || after19.hits.stream().noneMatch(h -> h.record.text.contains("銀河の地図")));
                RecallResult keep = recovered.search("岬の灯", "", "", now + 2000, 5);
                assertNotNull(keep);
                assertFalse("unrelated mirrored memory recallable after consent recovery", keep.abstained);
                assertTrue(keep.hits.stream().anyMatch(h -> h.record.text.contains("岬の灯")));
            } finally {
                closeCompanion(reopened, recovered, recoveredWorker);
            }
        } finally {
            reopened.close();
        }
    }

    @Test public void coldStartDeleteAndDeleteWorkPurgePersistedAdaptation() throws Exception {
        String name = db("adapt-cold");
        long now = 1_800_000_000_000L;
        String bodyA = "[画面観測:web] 冷起動削除テスト 秘密の鍵A";
        String bodyC = "今日は長い，もっと詳しく説明して";
        Store seeded = new Store(context, name);
        long idA, idB, idC;
        String bodyB;
        try {
            seeded.prefs.edit().putBoolean(AdaptiveProfile.PREF_ENABLED, true).apply();
            idA = seeded.add("memory", bodyA, "screen19", 3);
            idB = SharedExperienceMemory.record(seeded, SharedExperienceMemory.Kind.WEB_FINDING,
                    "冷起動の作品", "obs_cold_adapt", "冷起動作品削除テスト 秘密の鍵B", "", 3, 80, false, now, List.of());
            idC = seeded.add("memory", bodyC, "user", 3);
            assertTrue(idA > 0 && idB > 0 && idC > 0);
            bodyB = seeded.memoryRow(idB).optString("body");
            AdaptiveProfile profile = seeded.adaptation();
            profile.observeSignal(AdaptiveProfile.TOPIC_PREFIX + "秘密の鍵A", "like", "direct", 0.9, bodyA, "冷起動の作品", now);
            profile.observeSignal(AdaptiveProfile.TOPIC_PREFIX + "秘密の鍵B", "dislike", "direct", 0.9, bodyB, "冷起動の作品", now);
            String derivedDomain = AdaptiveProfile.TOPIC_PREFIX + adaptationNote(bodyA);
            profile.setExplicit(derivedDomain, "like", now);
            profile.delete(derivedDomain, "like", now);
            // Real parser path: labeled/clipped style note and an unrelated topic note.
            assertEquals("parser style observation fixture", 1, profile.observeUserMessage(bodyC, now));
            assertEquals("parser unrelated topic fixture", 1, profile.observeUserMessage("音楽が好きです", now));
            String persisted = seeded.narrative().read(AdaptiveProfile.KEY);
            String journal = seeded.narrative().read(AdaptiveProfile.KEY_JOURNAL);
            assertTrue("cold-start fixture persisted both deleted bodies",
                    persisted != null && persisted.contains("秘密の鍵A") && persisted.contains("秘密の鍵B"));
            assertTrue("cold-start fixture journal persisted deleted bodies",
                    journal != null && journal.contains("秘密の鍵A") && journal.contains("秘密の鍵B"));
            assertTrue("parser style fixture persisted labeled clipped note (NFKC comma)",
                    persisted != null && persisted.contains("指示: 今日は長い,もっと詳しく説明して")
                            && journal != null && journal.contains("指示: 今日は長い,もっと詳しく説明して"));
            assertTrue("parser unrelated topic fixture persisted",
                    persisted.contains("音楽が好きです") && journal.contains("音楽が好きです"));
        } finally { seeded.close(); }

        // Fresh Store: adaptation was never accessed in this process (cold start).
        Store cold = new Store(context, name);
        try {
            cold.delete(idA);
            String persisted = cold.narrative().read(AdaptiveProfile.KEY);
            String journal = cold.narrative().read(AdaptiveProfile.KEY_JOURNAL);
            assertTrue("cold-start delete purges persisted adaptation root",
                    persisted == null || !persisted.contains("秘密の鍵A"));
            assertTrue("cold-start delete purges persisted adaptation journal",
                    journal == null || !journal.contains("秘密の鍵A"));
            assertTrue("cold-start delete retains unrelated adaptation state",
                    persisted != null && persisted.contains("秘密の鍵B")
                            && persisted.contains("もっと詳しく説明して") && persisted.contains("音楽が好きです"));
            assertTrue("cold-start delete retains unrelated adaptation topic",
                    cold.adaptation().items().stream().noneMatch(it -> it.domain().contains("秘密の鍵A")));

            assertTrue("deleteWorkEntries removes tagged work entry", cold.deleteWorkEntries("冷起動の作品") >= 1);
            persisted = cold.narrative().read(AdaptiveProfile.KEY);
            journal = cold.narrative().read(AdaptiveProfile.KEY_JOURNAL);
            assertTrue("cold-start deleteWork purges persisted adaptation root",
                    persisted == null || !persisted.contains("秘密の鍵B"));
            assertTrue("cold-start deleteWork purges persisted adaptation journal",
                    journal == null || !journal.contains("秘密の鍵B"));
            assertTrue("deleteWork retains parser style and unrelated adaptation",
                    persisted != null && persisted.contains("もっと詳しく説明して") && persisted.contains("音楽が好きです"));

            // Store.delete on an entry whose parser-generated labeled style note must purge root/journal.
            cold.delete(idC);
            persisted = cold.narrative().read(AdaptiveProfile.KEY);
            journal = cold.narrative().read(AdaptiveProfile.KEY_JOURNAL);
            assertTrue("Store.delete purges parser labeled clipped style note from persisted root",
                    persisted == null || (!persisted.contains("もっと詳しく説明して") && !persisted.contains("今日は長い")));
            assertTrue("Store.delete purges parser labeled clipped style note from persisted journal",
                    journal == null || (!journal.contains("もっと詳しく説明して") && !journal.contains("今日は長い")));
            assertTrue("Store.delete retains unrelated parser topic",
                    persisted != null && persisted.contains("音楽が好きです")
                            && journal != null && journal.contains("音楽が好きです"));
            assertTrue("adaptation journal remains valid after cold-start purges", cold.adaptation().journalHealthy());
        } finally {
            cold.close();
        }
    }
}
