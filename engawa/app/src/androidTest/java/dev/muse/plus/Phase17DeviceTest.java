package dev.muse.plus;

import android.content.Context;
import android.content.ContextWrapper;
import android.content.SharedPreferences;
import android.database.Cursor;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import java.util.ArrayList;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import static org.junit.Assert.*;

/**
 * Phase 17 Android-framework tests on the real Phase 16 SQLite schema v6 {@link Store}, with an isolated
 * SharedPreferences sandbox so no test can leak consent flags into later tests (root cause of the CI
 * ScreenObservationTest "default retention keeps no screen text" failure). Drives the actual
 * {@link Phase17Coordinator#process} execution path: LEGACY inertness, SHADOW read-only diagnostics, explicit
 * opt-in shared-experience writes + relevant recall + retrieval counters, unified reflection/personality
 * derived records, unified humor/inside-joke state and deletion propagation, default retention safety.
 */
@RunWith(AndroidJUnit4.class)
public class Phase17DeviceTest {
    private Context context, sandbox;
    private String prefsName, dbName;
    private Store store;

    @Before public void setUp() {
        context = InstrumentationRegistry.getInstrumentation().getTargetContext().getApplicationContext();
        prefsName = "phase17-device-" + System.nanoTime();
        dbName = prefsName + ".db";
        sandbox = new ContextWrapper(context) {
            @Override public SharedPreferences getSharedPreferences(String name, int mode) {
                return context.getSharedPreferences(prefsName, mode);
            }
            @Override public Context getApplicationContext() { return this; }
        };
        store = new Store(sandbox, dbName);
        Phase17Flags.resetCounters();
    }

    @After public void tearDown() {
        try { store.close(); } catch (RuntimeException ignored) {}
        context.deleteDatabase(dbName);
        context.deleteSharedPreferences(prefsName);
    }

    private void optIn() {
        store.prefs.edit().putBoolean("narrativeMemory", true).putBoolean("history", true)
                .putBoolean("preferSilent", false).putBoolean("humorAverse", false)
                .putInt("humorReceptivity", 65).putBoolean("phase17DeepSeekHumor", false).commit();
        assertTrue(Phase17Flags.setDeveloperMode(store, Phase17Flags.Mode.EXPLICIT_OPT_IN));
    }

    private static AutonomyBridge.Observation obs(long wall, String app, String work, String activity, String screen,
                                                  String sub, String userText, boolean userSpeaking,
                                                  boolean mediaDialogue, boolean tense, boolean permitted) {
        return new AutonomyBridge.Observation(wall, 12, app, work, activity, screen, sub, 0x1234abcdL, List.of(),
                userText, userSpeaking, mediaDialogue, tense, permitted, List.of(), "", -1, "", List.of(), null);
    }

    private static AutonomyTypes.Decision legacy(String action, String text, String animation) {
        return new AutonomyTypes.Decision("tick-" + action, 1.0, "session", action, true, "LEGACY", List.of("legacy"),
                text, "", "curious", animation, "react", "", 0.5, 0.5, 0.5, 0.2, 0.1, 0.2, 0, 0, false, false, "",
                List.of(), "", List.of(), false, false, "arc", false, false, List.of(), List.of(), List.of());
    }

    private int memoryCount() { return store.rows("memory", 1000).size(); }

    @Test public void legacyDefaultIsInertAndLeavesStoreAndDecisionUntouched() {
        assertEquals(Phase17Flags.Mode.LEGACY, Phase17Flags.mode(store));
        Phase17Coordinator c = new Phase17Coordinator(store);
        long before = store.deletionGeneration();
        int rows = memoryCount();
        AutonomyTypes.Decision d = legacy("SPEAK", "既存の通常会話", "nod");
        AutonomyBridge.Observation o = obs(System.currentTimeMillis(), "com.twitter.android", "Xの投稿", "動画",
                "星のスープの面白い投稿", "", "", false, false, false, true);
        AutonomyTypes.Decision out = c.process(o, d, false, "", null, System.currentTimeMillis());
        assertSame("LEGACY returns the exact legacy decision", d, out);
        assertEquals("LEGACY writes no entries", rows, memoryCount());
        assertTrue("LEGACY writes no derived records", store.derivedMemories(null, null, null).isEmpty());
        assertEquals("LEGACY does not change deletion generation", before, store.deletionGeneration());
        assertTrue(c.summary().contains("mode=legacy"));
    }

    @Test public void shadowModeComputesDiagnosticsWithoutWritingMemoryOrChangingDecision() {
        assertTrue("debug androidTest build allows developer shadow mode", Phase17Flags.setDeveloperMode(store, Phase17Flags.Mode.SHADOW));
        assertEquals(Phase17Flags.Mode.SHADOW, Phase17Flags.mode(store));
        Phase17Coordinator c = new Phase17Coordinator(store);
        long before = store.deletionGeneration();
        int rows = memoryCount();
        AutonomyTypes.Decision d = legacy("SILENCE", "", "idle_alive");
        AutonomyBridge.Observation o = obs(System.currentTimeMillis(), "com.example.game", "星降るゲーム実況", "ゲーム",
                "ボス戦で全滅、ゲームオーバー", "", "", false, false, false, true);
        AutonomyTypes.Decision out = c.process(o, d, false, "", null, System.currentTimeMillis());
        assertSame("SHADOW never alters the decision", d, out);
        assertEquals("SHADOW writes no entries", rows, memoryCount());
        assertTrue("SHADOW writes no derived records", store.derivedMemories(null, null, null).isEmpty());
        assertEquals("SHADOW does not change deletion generation", before, store.deletionGeneration());
        assertTrue(Phase17Flags.summary().contains("shadow calls=1"));
        assertTrue(c.summary().contains("mode=shadow"));
    }

    @Test public void optInWritesSharedExperienceToPhase16SqliteAndRecallsOnlyRelevantMemories() {
        optIn();
        Phase17Coordinator c = new Phase17Coordinator(store);
        long t = System.currentTimeMillis();
        AutonomyBridge.Observation xPost = obs(t + 1000, "com.twitter.android", "Xの面白い投稿", "動画",
                "X の投稿: 星のスープの写真が話題 面白い投稿", "", "", false, false, false, true);
        AutonomyTypes.Decision d0 = legacy("SILENCE", "", "idle_alive");
        c.process(xPost, d0, false, "", null, t + 1000);
        List<SqliteMemorySearch.Hit> hits = store.searchMemories("星のスープ", SqliteMemorySearch.Filter.all(), 10, true);
        assertFalse("shared experience is searchable through Phase 16 SQLite index", hits.isEmpty());
        SqliteMemorySearch.Doc doc = hits.get(0).doc();
        assertTrue("classified type prefix", doc.body.startsWith("[共有体験:X投稿] "));
        assertEquals("stable work key stored", "xの面白い投稿", doc.workKey);
        assertTrue("source is marked ai/observed", "ai".equals(doc.source));
        JSONObject row = store.memoryRow(doc.id);
        assertNotNull(row);
        assertTrue(row.optString("event_key").startsWith("obs:"));

        AutonomyBridge.Observation youtube = obs(t + 10_000, "com.google.android.youtube", "科学チャンネル", "動画",
                "ブラックホールの解説 チャンネル登録 重力の井戸", "", "", false, false, false, true);
        c.process(youtube, d0, false, "", null, t + 10_000);
        List<SharedExperienceMemory.Recall> recalls = SharedExperienceMemory.recall(store, "星のスープ", "", 5, t + 20_000, false);
        assertEquals("only relevant shared experience is recalled", 1, recalls.size());
        assertEquals("X投稿", recalls.get(0).type().label);
        assertTrue(recalls.get(0).text().contains("星のスープ"));
        assertTrue("unknown query abstains", SharedExperienceMemory.recall(store, "zzqxvbnm987654321-no-such-term", "", 5, t + 20_000, false).isEmpty());

        AutonomyBridge.Observation again = obs(t + 70_000, "com.twitter.android", "Xの面白い投稿", "動画",
                "星のスープ、また話題になっている", "", "", false, false, false, true);
        c.process(again, d0, false, "", null, t + 70_000);
        try (Cursor cur = store.getReadableDatabase().rawQuery("SELECT retrieval_count FROM entries WHERE id=?",
                new String[]{Long.toString(doc.id)})) {
            assertTrue(cur.moveToFirst());
            assertTrue("relevant recall increments Phase 16 retrieval_count", cur.getLong(0) >= 1);
        }
        assertTrue("opt-in coordinator recorded memories", c.recordedMemories() >= 3);
    }

    @Test public void optInReflectionPersonalityDerivedRecordsAndSourceDeletionCascade() throws Exception {
        optIn();
        Phase17Coordinator c = new Phase17Coordinator(store);
        long t = System.currentTimeMillis();
        WorldModelSession world = new WorldModelSession(store.narrative(), store::clearEpoch, store.clearEpoch());
        world.observeScreen(t + 1000, "com.example.video", "動画", "星降るアニメ 第3話 謎の鍵を見つけた", "星降るアニメ",
                List.of(), List.of("dialogue"), false);
        world.flush();
        AutonomyTypes.Decision d0 = legacy("SILENCE", "", "idle_alive");
        AutonomyBridge.Observation o1 = obs(t + 1000, "com.example.video", "星降るアニメ", "動画",
                "星降るアニメ 第3話 謎の鍵を見つけた", "", "", false, false, false, true);
        c.process(o1, d0, false, "", world, t + 1000);
        AutonomyBridge.Observation o2 = obs(t + 70_000, "com.example.video", "星降るアニメ", "動画",
                "星降るアニメ 第3話 同じ謎の鍵 やっぱり謎だ", "", "", false, false, false, true);
        world.observeScreen(t + 70_000, "com.example.video", "動画", "星降るアニメ 第3話 同じ謎の鍵 やっぱり謎だ",
                "星降るアニメ", List.of(), List.of("dialogue"), false);
        c.process(o2, d0, false, "world context present", world, t + 70_000);

        List<JSONObject> reflections = store.derivedMemories("reflection", null, "memory");
        assertFalse("reflection persisted as Phase 16 schema v6 derived record", reflections.isEmpty());
        JSONObject refRow = reflections.get(0);
        assertFalse(refRow.optString("text").isBlank());
        JSONArray sources = new JSONArray(refRow.optString("source_ids"));
        assertTrue("derived reflection carries entry source ids", sources.length() >= 1 && sources.getString(0).startsWith("entry:"));
        assertEquals("derived reflection is work scoped", "星降るアニメ", refRow.optString("work_key"));
        assertFalse("structured reflection record stored in schema v6 derived table",
                store.derivedMemories("reflection_record", null, "memory").isEmpty());
        assertFalse("structured reflection ledger live record available",
                StructuredReflectionLedger.live(store.narrative(), t + 70_000).isEmpty());
        assertFalse("personality evolution persisted as schema v6 derived records",
                store.derivedMemories("character_event", null, "memory").isEmpty());
        assertTrue("curiosity trait evolved within bounds", c.personality().trait("curiosity") > 0.82
                && c.personality().trait("curiosity") <= 1.0);
        assertTrue("own opinion/reconsideration recorded", Math.abs(c.personality().ownOpinion("work:星降るアニメ")) > 0);
        assertTrue("afterglow recorded", Math.abs(c.personality().afterglow(t + 70_000)) > 0);
        assertTrue("reflection persisted counter", c.reflectionPersisted() >= 1);
        assertTrue("truth maintenance layer derived a claim", c.cognitive().truth().summaryJson().length() > 2);

        long firstEntry = Long.parseLong(sources.getString(0).substring("entry:".length()));
        long otherEntry = -1;
        for (SqliteMemorySearch.Hit h : store.searchMemories("謎の鍵", SqliteMemorySearch.Filter.all(), 10, true)) {
            if (h.doc().id != firstEntry) { otherEntry = h.doc().id; break; }
        }
        store.delete(firstEntry);
        if (otherEntry > 0) store.delete(otherEntry);
        assertTrue("derived reflection removed when its source memory is deleted",
                store.derivedMemories("reflection", null, "memory").isEmpty());
        assertTrue("structured reflection record removed when its source memory is deleted",
                store.derivedMemories("reflection_record", null, "memory").isEmpty());
        assertTrue("derived personality events removed when their source memory is deleted",
                store.derivedMemories("character_event", null, "memory").isEmpty());
        assertTrue("deleted memory cannot be recalled", store.searchMemories("謎の鍵", SqliteMemorySearch.Filter.all(), 10, true).isEmpty());
        Phase17Coordinator fresh = new Phase17Coordinator(store);
        fresh.process(obs(t + 200_000, "", "", "", "", "", "", false, false, false, false), d0, false, "", null, t + 200_000);
        assertEquals("character own taste back to baseline", -0.35, fresh.personality().preference("genre:horror"), 1e-9);
        assertEquals("curiosity trait back to baseline", 0.82, fresh.personality().trait("curiosity"), 1e-9);
        assertTrue("no resurrection of reflection", store.derivedMemories("reflection", null, "memory").isEmpty());
    }

    @Test public void unifiedInsideJokeStateRejectsAndDeletionPropagation() {
        long t = System.currentTimeMillis();
        long entry = store.add("fact", "灯台の秘密の本文データ", "user", 3);
        assertTrue(entry > 0);
        String source = "entry:" + entry;
        HumorStateStore.Joke used = HumorStateStore.recordUse(store.narrative(), "jokeA", "灯台", "灯台の秘密", source, "workA", t);
        assertNotNull(used);
        assertEquals(HumorStateStore.STATE_FORMING, HumorStateStore.stateOf(store.narrative(), "jokeA"));
        // Silence/no response is unknown, never positive feedback.
        assertFalse(HumorStateStore.onFeedback(store.narrative(), "jokeA", "灯台", "unknown", t + 1));
        HumorStateStore.Joke afterUnknown = HumorStateStore.jokes(store.narrative()).get("jokeA");
        assertNotNull(afterUnknown);
        assertEquals(1, afterUnknown.unknownCount);
        assertEquals(0, afterUnknown.positiveCount);
        // Explicit rejection is permanent and persisted.
        HumorIntegration.onExplicitReject(store, "jokeA", "灯台", List.of("灯台の秘密"), t + 2);
        assertEquals(HumorStateStore.STATE_REJECTED, HumorStateStore.stateOf(store.narrative(), "jokeA"));
        assertTrue(HumorStateStore.rejectedTopics(store.narrative()).contains("灯台"));
        UnifiedHumorPolicy.Result rejected = UnifiedHumorPolicy.decide(new UnifiedHumorPolicy.Input(t + 3)
                .scene("灯台の秘密").observation("灯台の秘密").rejectedTopics(List.of("灯台"))
                .externalCandidates(List.of(UnifiedHumorPolicy.Candidate.external("「灯台」だね。", "inside_joke", 2,
                        List.of("灯台"), ""))));
        assertFalse(rejected.isJoke());
        assertTrue(rejected.reason().contains("explicit_rejection"));
        // Real Store deletion propagates through Phase16DeletionHooks to the unified humor state.
        store.delete(entry);
        assertEquals(HumorStateStore.STATE_DELETED, HumorStateStore.stateOf(store.narrative(), "jokeA"));
        assertTrue(HumorStateStore.deletedTerms(store.narrative()).contains("灯台"));
        assertNull(UnifiedMemoryLedger.putDerived(store.narrative(), "summary", "復活要約", List.of(source),
                "workA", t + 10, 70, false));
    }

    @Test public void defaultRetentionNeverPersistsScreenTextWithoutConsent() {
        // Isolated sandbox prefs start empty: narrativeMemory/history default to false.
        assertFalse(store.flag("narrativeMemory"));
        assertFalse(store.flag("history"));
        AutonomyState.Retention retention = AutonomyHost.retention(store);
        assertFalse("default screen-text retention is off", retention.screenText());
        assertFalse("default chat retention is off", retention.chat());
        AutonomyConfig config = AutonomyHost.config(context);
        AutonomyEngine engine = new AutonomyEngine(config, new AutonomyEngine.Model() {
            public Reply think(org.json.JSONObject c, String m, boolean a) { return new Reply(null, false); }
            public Reply reflect(org.json.JSONArray n, org.json.JSONArray o, String m, boolean a) { return new Reply(null, false); }
        });
        long wall = System.currentTimeMillis();
        AutonomyBridge.Observation o = obs(wall, "com.example.game", "星降るゲーム", "ゲーム",
                "ボス戦 開始 残りHPわずか", "", "", false, false, false, true);
        engine.step(AutonomyBridge.tick(o, "session-default", wall / 1000.0, 1), List.of(), List.of());
        String saved = AutonomyState.save(engine, retention);
        assertFalse("default retention keeps no screen text", saved.contains("ボス戦") || saved.contains("残りHP"));
        // Legacy coordinator default is also inert (no screen text in entries/derived).
        Phase17Coordinator c = new Phase17Coordinator(store);
        c.process(o, legacy("SILENCE", "", "idle_alive"), false, "", null, wall);
        assertTrue("default LEGACY stores no shared-experience entries", store.rows("memory", 100).isEmpty());
        assertTrue("default LEGACY stores no derived records", store.derivedMemories(null, null, null).isEmpty());
    }

    @Test public void optInArbitrationUsesUnifiedControllerAndMakesNoPaidCall() {
        optIn();
        Phase17Coordinator c = new Phase17Coordinator(store);
        long t = System.currentTimeMillis();
        AutonomyTypes.Decision silent = legacy("SILENCE", "", "idle_alive");
        AutonomyTypes.Decision out = c.process(obs(t + 1000, "com.example.game", "星降るゲーム実況", "ゲーム",
                "「もう勝った」って言ったのに全滅した", "", "", false, false, false, true), silent, false, "", null, t + 1000);
        assertNotSame("opt-in unified controller can select a local response", silent, out);
        assertTrue("local joke/reflection response is emitted without API", out.emitsText());
        assertTrue(out.reasonCode().startsWith("PHASE17_"));
        assertEquals("zero calls in budget ledger", 0, UnifiedBudgetGuard.summaryJson(store.narrative(), t + 1000).contains("\"calls\":0") ? 0 : 1);
    }
}
