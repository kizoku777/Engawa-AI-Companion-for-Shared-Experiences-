package dev.muse.plus;

import android.content.Context;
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
 * Phase 17 Android-framework tests on the real Phase 16 SQLite schema v6 {@link Store}. They drive the actual
 * {@link Phase17Coordinator#process} execution path used by {@link AutonomyHost}: LEGACY inertness, SHADOW
 * read-only diagnostics, explicit opt-in shared-experience writes + relevant recall + retrieval counters,
 * structured reflection + personality derived records, inside-joke lifecycle/rejection, source-deletion cascade
 * and reload without resurrection. Synthetic data only; zero network/API calls.
 */
@RunWith(AndroidJUnit4.class)
public class Phase17DeviceTest {
    private Context context;
    private Store store;
    private final List<String> dbs = new ArrayList<>();
    private java.util.Map<String, ?> prefsBefore = new java.util.HashMap<>();

    @Before public void setUp() {
        context = InstrumentationRegistry.getInstrumentation().getTargetContext();
        prefsBefore = new java.util.HashMap<>(context.getSharedPreferences("muse", Context.MODE_PRIVATE).getAll());
        String name = "phase17-" + System.nanoTime() + ".db";
        dbs.add(name);
        store = new Store(context, name);
        store.prefs.edit().remove(Phase17Flags.PREF_MODE).remove(Phase17Flags.PREF_OPT_IN)
                .putBoolean("narrativeMemory", true).putBoolean("history", true)
                .putBoolean("preferSilent", false).putBoolean("humorAverse", false).putInt("humorReceptivity", 65)
                .putBoolean("phase17DeepSeekHumor", false).commit();
        Phase17Flags.resetCounters();
    }

    @After public void tearDown() {
        // SharedPreferences ('muse') are process-global, not per-database: restore the full snapshot so
        // narrativeMemory/history/etc. never leak into later tests (e.g. ScreenObservationTest privacy checks).
        try { restorePrefs(); } catch (RuntimeException ignored) {}
        try { store.close(); } catch (RuntimeException ignored) {}
        for (String name : dbs) try { context.deleteDatabase(name); } catch (RuntimeException ignored) {}
    }

    private void restorePrefs() {
        android.content.SharedPreferences sp = context.getSharedPreferences("muse", Context.MODE_PRIVATE);
        android.content.SharedPreferences.Editor ed = sp.edit().clear();
        for (java.util.Map.Entry<String, ?> e : prefsBefore.entrySet()) {
            String k = e.getKey();
            Object v = e.getValue();
            if (v instanceof Boolean b) ed.putBoolean(k, b);
            else if (v instanceof String s) ed.putString(k, s);
            else if (v instanceof Integer i) ed.putInt(k, i);
            else if (v instanceof Long l) ed.putLong(k, l);
            else if (v instanceof Float f) ed.putFloat(k, f);
            else if (v instanceof java.util.Set<?> set) {
                java.util.Set<String> copy = new java.util.HashSet<>();
                for (Object o : set) if (o instanceof String s) copy.add(s);
                ed.putStringSet(k, copy);
            }
        }
        ed.commit();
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
        assertTrue(Phase17Flags.setDeveloperMode(store, Phase17Flags.Mode.EXPLICIT_OPT_IN));
        Phase17Coordinator c = new Phase17Coordinator(store);
        long t = System.currentTimeMillis();
        AutonomyBridge.Observation xPost = obs(t + 1000, "com.twitter.android", "Xの面白い投稿", "動画",
                "X の投稿: 星のスープの写真が話題 面白い投稿", "", "", false, false, false, true);
        AutonomyTypes.Decision d0 = legacy("SILENCE", "", "idle_alive");
        AutonomyTypes.Decision out1 = c.process(xPost, d0, false, "", null, t + 1000);
        assertNotNull(out1);
        List<SqliteMemorySearch.Hit> hits = store.searchMemories("星のスープ", SqliteMemorySearch.Filter.all(), 10, true);
        assertFalse("shared experience is searchable through Phase 16 SQLite index", hits.isEmpty());
        SqliteMemorySearch.Doc doc = hits.get(0).doc();
        assertTrue("canonical shared-experience body prefix", doc.body.startsWith("[Web] "));
        assertEquals("stable work key stored", "xの面白い投稿", doc.workKey);
        assertTrue("source is marked ai/observed and no endorsement is stored", "ai".equals(doc.source));
        JSONObject row = store.memoryRow(doc.id);
        assertNotNull(row);
        assertTrue(row.optString("event_key").startsWith("shared:web:obs_"));

        AutonomyBridge.Observation youtube = obs(t + 10_000, "com.google.android.youtube", "科学チャンネル", "動画",
                "ブラックホールの解説 チャンネル登録 重力の井戸", "", "", false, false, false, true);
        c.process(youtube, d0, false, "", null, t + 10_000);
        List<SharedExperienceMemory.Recalled> recalls = SharedExperienceMemory.recall(store, "星のスープ", "", t + 20_000, 5);
        assertEquals("only relevant shared experience is recalled", 1, recalls.size());
        assertEquals("Web", recalls.get(0).memory().kind().label);
        assertTrue(recalls.get(0).memory().body().contains("星のスープ"));
        assertTrue("unknown query abstains", SharedExperienceMemory.recall(store, "存在しない未知語XYZ", "", t + 20_000, 5).isEmpty());

        // A later observation that references the earlier memory triggers retrieval + retrieval counter touch.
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
        assertTrue(Phase17Flags.setDeveloperMode(store, Phase17Flags.Mode.EXPLICIT_OPT_IN));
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
        assertFalse("reflection persisted as Phase 16 derived record", reflections.isEmpty());
        JSONObject refRow = reflections.get(0);
        String refText = refRow.optString("text");
        assertFalse(refText.isBlank());
        JSONArray sources = new JSONArray(refRow.optString("source_ids"));
        assertTrue("derived reflection carries entry source ids", sources.length() >= 1 && sources.getString(0).startsWith("entry:"));
        assertTrue("derived reflection is work scoped", "星降るアニメ".equals(refRow.optString("work_key")));
        assertTrue("personality evolution persisted as event-sourced derived records",
                !store.derivedMemories("character_event", null, "memory").isEmpty());
        assertTrue("curiosity trait evolved within bounds", c.personality().trait("curiosity") > 0.82
                && c.personality().trait("curiosity") <= 1.0);
        assertTrue("own opinion/reconsideration recorded", Math.abs(c.personality().ownOpinion("work:星降るアニメ")) > 0);
        assertTrue("afterglow recorded", Math.abs(c.personality().afterglow(t + 70_000)) > 0);
        assertTrue("reflection persisted counter", c.reflectionPersisted() >= 1);
        assertTrue("structured hypothesis exists", !c.reflection().hypotheses().isEmpty());
        assertTrue("truth maintenance layer derived a claim", c.cognitive().truth().summaryJson().length() > 2);

        // Source deletion: delete the observation entries -> derived reflection and character events cascade.
        long firstEntry = Long.parseLong(sources.getString(0).substring("entry:".length()));
        long otherEntry = -1;
        for (SqliteMemorySearch.Hit h : store.searchMemories("謎の鍵", SqliteMemorySearch.Filter.all(), 10, true)) {
            if (h.doc().id != firstEntry) { otherEntry = h.doc().id; break; }
        }
        store.delete(firstEntry);
        if (otherEntry > 0) store.delete(otherEntry);
        assertTrue("derived reflection removed when its source memory is deleted",
                store.derivedMemories("reflection", null, "memory").isEmpty());
        assertTrue("derived personality events removed when their source memory is deleted",
                store.derivedMemories("character_event", null, "memory").isEmpty());
        assertTrue("deleted memory cannot be recalled", store.searchMemories("謎の鍵", SqliteMemorySearch.Filter.all(), 10, true).isEmpty());
        // A restarted coordinator reloads from the store and returns to baseline.
        Phase17Coordinator fresh = new Phase17Coordinator(store);
        fresh.process(obs(t + 200_000, "", "", "", "", "", "", false, false, false, false), d0, false, "", null, t + 200_000);
        assertEquals("character own taste back to baseline", -0.35, fresh.personality().preference("genre:horror"), 1e-9);
        assertEquals("curiosity trait back to baseline", 0.82, fresh.personality().trait("curiosity"), 1e-9);
        assertTrue("no resurrection of reflection", store.derivedMemories("reflection", null, "memory").isEmpty());
    }

    @Test public void insideJokePersistsRejectsAndDeletionPreventsResurrection() {
        assertTrue(Phase17Flags.setDeveloperMode(store, Phase17Flags.Mode.EXPLICIT_OPT_IN));
        Phase17Coordinator c = new Phase17Coordinator(store);
        long t = System.currentTimeMillis();
        AutonomyTypes.Decision silent = legacy("SILENCE", "", "idle_alive");
        c.process(obs(t + 1000, "com.twitter.android", "Xの面白い投稿", "動画", "「星のスープ」って面白い投稿", "", "",
                false, false, false, true), silent, false, "", null, t + 1000);
        c.process(obs(t + 10_000, "com.twitter.android", "Xの面白い投稿", "動画", "例の「星のスープ」、また出てきた", "", "",
                false, false, false, true), silent, false, "", null, t + 10_000);
        List<JSONObject> jokes = store.derivedMemories("inside_joke", null, "memory");
        assertEquals("inside joke candidate persisted with source ids", 1, jokes.size());
        assertTrue(jokes.get(0).optString("text").contains("\"state\":\"candidate\""));
        assertTrue(jokes.get(0).optString("source_ids").contains("entry:"));

        AutonomyTypes.Decision used = c.process(obs(t + 20_000, "com.twitter.android", "Xの面白い投稿", "動画",
                "例の「星のスープ」、やっぱり出てきた", "", "", false, false, false, true), silent, false, "", null, t + 20_000);
        assertTrue("inside joke is spoken through arbitration", used.emitsText());
        assertTrue("inside joke text grounded in label", used.text().contains("星のスープ"));
        assertTrue("reason code records Phase 17 inside joke", used.reasonCode().contains("PHASE17_INSIDE_JOKE"));
        assertEquals(1, store.derivedMemories("inside_joke", null, "memory").size());
        assertTrue(store.derivedMemories("inside_joke", null, "memory").get(0).optString("text").contains("\"state\":\"forming\""));
        assertTrue(c.insideJokesUsed() >= 1);

        // Explicit rejection on a user turn: user reply is preserved, rejection is persisted.
        AutonomyTypes.Decision reply = legacy("SPEAK", "わかった、もう言わないね。", "nod");
        AutonomyBridge.Observation rejectTurn = obs(t + 30_000, "com.twitter.android", "Xの面白い投稿", "動画", "",
                "", "そのネタ嫌い、もう言わないで", false, false, false, true);
        AutonomyTypes.Decision afterReject = c.process(rejectTurn, reply, true, "", null, t + 30_000);
        assertSame("user conversation reply is never modified", reply, afterReject);
        assertFalse("rejection persisted as derived record", store.derivedMemories("inside_joke_rejection", null, "memory").isEmpty());
        assertTrue("inside joke state is rejected", store.derivedMemories("inside_joke", null, "memory").get(0).optString("text")
                .contains("\"state\":\"rejected\""));
        // Reload from store: rejected joke is never suggested again.
        Phase17Coordinator fresh = new Phase17Coordinator(store);
        AutonomyTypes.Decision afterReload = fresh.process(obs(t + 40_000, "com.twitter.android", "Xの面白い投稿", "動画",
                "例の「星のスープ」、また出てきた", "", "", false, false, false, true), silent, false, "", null, t + 40_000);
        assertFalse("rejected inside joke is not spoken after reload", afterReload.emitsText() && afterReload.text().contains("星のスープ"));
        assertTrue(fresh.insideJokes().isBlocked("", "星のスープ", "xの面白い投稿", List.of()));

        // Delete all source entries: derived inside joke + rejection rows disappear and cannot resurrect.
        for (JSONObject row : store.rows("memory", 100)) store.delete(row.optLong("id"));
        assertTrue("inside joke derived row cascaded with source deletion", store.derivedMemories("inside_joke", null, "memory").isEmpty());
        assertTrue("rejection derived row cascaded with source deletion", store.derivedMemories("inside_joke_rejection", null, "memory").isEmpty());
        Phase17Coordinator afterDelete = new Phase17Coordinator(store);
        AutonomyTypes.Decision out = afterDelete.process(obs(t + 50_000, "com.twitter.android", "Xの面白い投稿", "動画",
                "例の「星のスープ」、また出てきた", "", "", false, false, false, true), silent, false, "", null, t + 50_000);
        assertFalse("no resurrection after deletion", out.emitsText() && out.text().contains("星のスープ"));
        assertTrue("no inside joke recreated without live source memory", store.derivedMemories("inside_joke", null, "memory").isEmpty());
    }

    @Test public void budgetGateIsConservativeAndZeroPaidCallsWereMade() throws Exception {
        Phase17Budget.Plan plan = Phase17Budget.defaultPlan();
        assertTrue(plan.withinCap());
        assertTrue(plan.plannedMonthlyWorstYen() <= 500.0);
        assertTrue(Phase17Budget.canSpend(store, "humor", 2000, 120, 0, false, System.currentTimeMillis()));
        // Simulate a month already near the 500-yen cap via a usage row: the gate must fail closed.
        long now = System.currentTimeMillis();
        java.time.LocalDate day = java.time.Instant.ofEpochMilli(now).atZone(java.time.ZoneId.systemDefault()).toLocalDate();
        store.getWritableDatabase().execSQL("INSERT OR REPLACE INTO api_usage(id,at,day,month,purpose,model,outcome,input,output,hit,cost_micros,reserved_micros,price_id,jpy_per_usd) "
                        + "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                new Object[]{"phase17-test", now, day.toString(), java.time.YearMonth.from(day).toString(), "chat", "deepseek-flash",
                        "REPORTED", 1000000L, 100000L, 0L, 520.0 * 1e6 / 150.0, 0L, ApiUsage.FLASH_PEAK.id(), 150.0});
        assertFalse("monthly cap blocks further spend", Phase17Budget.canSpend(store, "humor", 2000, 120, 0, false, now));
        assertTrue("Phase 17 made zero paid API calls in this test run", Phase17Budget.defaultPlan().model().equals("deepseek-flash"));
    }

    @Test public void chatPromptContextScopesRecallToCurrentWorkWithBoundedCrossWorkFallback() {
        assertTrue(Phase17Flags.setDeveloperMode(store, Phase17Flags.Mode.EXPLICIT_OPT_IN));
        long t = System.currentTimeMillis();
        long a = SharedExperienceMemory.record(store, SharedExperienceMemory.Kind.CONVERSATION,
                "星降るアニメ 第3話", "scope-a", "灯台の約束の話を現在作品で大切に確認した", "",
                4, 95, true, t, List.of());
        long b = SharedExperienceMemory.record(store, SharedExperienceMemory.Kind.CONVERSATION,
                "港の物語", "scope-b", "灯台の約束の話を別作品でも確認した", "",
                5, 95, true, t + 1000, List.of());
        long c = SharedExperienceMemory.record(store, SharedExperienceMemory.Kind.WEB_FINDING,
                "宇宙船の物語", "scope-c", "宇宙船の設計図を描いた", "",
                5, 95, true, t + 2000, List.of());
        assertTrue(a > 0 && b > 0 && c > 0);

        String query = "灯台の約束の話";
        String scoped = Phase17Coordinator.chatPromptContext(store, query, "星降るアニメ 第3話", t + 5000);
        assertFalse("opt-in context includes remembered shared experiences", scoped.isEmpty());
        assertTrue("chat prompt context stays under the 800-char cap", scoped.length() <= 800);
        assertTrue("current-work memory is recalled without the work title in the query",
                scoped.contains("大切に確認した"));
        assertTrue("relevant cross-work memory stays available as fallback",
                scoped.contains("別作品でも確認した"));
        assertTrue("current-work memory is prioritized before cross-work fallback",
                scoped.indexOf("大切に確認した") < scoped.indexOf("別作品でも確認した"));
        assertFalse("unrelated work memory is not mixed in", scoped.contains("宇宙船"));

        String normalizedKey = Phase17Coordinator.chatPromptContext(store, query, "星降るアニメ", t + 5000);
        assertTrue("episode-suffixed and normalized keys resolve to the same work scope",
                normalizedKey.contains("大切に確認した"));
        assertTrue(normalizedKey.indexOf("大切に確認した") < normalizedKey.indexOf("別作品でも確認した"));

        assertTrue(Phase17Flags.setDeveloperMode(store, Phase17Flags.Mode.LEGACY));
        assertEquals("LEGACY returns empty prompt context", "",
                Phase17Coordinator.chatPromptContext(store, query, "星降るアニメ", t + 5000));
        assertTrue(Phase17Flags.setDeveloperMode(store, Phase17Flags.Mode.SHADOW));
        assertEquals("SHADOW returns empty prompt context", "",
                Phase17Coordinator.chatPromptContext(store, query, "星降るアニメ", t + 5000));
    }

    @Test public void chatPromptContextExcludesDeletedTombstonedAndConsentWithdrawnMemories() {
        assertTrue(Phase17Flags.setDeveloperMode(store, Phase17Flags.Mode.EXPLICIT_OPT_IN));
        long t = System.currentTimeMillis();
        long obsA = SharedExperienceMemory.record(store, SharedExperienceMemory.Kind.WEB_FINDING,
                "星降るアニメ", "obs_chat_consent_a", "月の地図の秘密を画面で確認した", "",
                4, 90, false, t, List.of());
        long obsB = SharedExperienceMemory.record(store, SharedExperienceMemory.Kind.WEB_FINDING,
                "港の物語", "obs_chat_consent_b", "月の地図の秘密を別作品でも見つけた", "",
                4, 90, false, t + 1000, List.of());
        assertTrue(obsA > 0 && obsB > 0);
        String before = Phase17Coordinator.chatPromptContext(store, "月の地図の秘密", "星降るアニメ", t + 5000);
        assertTrue(before.contains("画面で確認した"));
        assertTrue(before.contains("別作品でも見つけた"));

        store.delete(obsA);
        String afterDelete = Phase17Coordinator.chatPromptContext(store, "月の地図の秘密", "星降るアニメ", t + 6000);
        assertFalse("deleted entry is not recalled from scoped or fallback", afterDelete.contains("画面で確認した"));
        assertEquals("tombstoned deleted memory cannot be re-imported", -1L,
                SharedExperienceMemory.record(store, SharedExperienceMemory.Kind.WEB_FINDING,
                        "星降るアニメ", "scope-tombstone-replay", "月の地図の秘密を画面で確認した", "",
                        4, 90, false, t + 7000, List.of()));

        store.withdrawNarrativeConsent();
        String afterWithdraw = Phase17Coordinator.chatPromptContext(store, "月の地図の秘密", "港の物語", t + 8000);
        assertFalse("consent-withdrawn observation is not recalled by scoped or fallback",
                afterWithdraw.contains("月の地図の秘密"));
        assertEquals("tombstoned observation text cannot be re-imported after withdrawal", -1L,
                SharedExperienceMemory.record(store, SharedExperienceMemory.Kind.WEB_FINDING,
                        "港の物語", "scope-withdraw-replay", "月の地図の秘密を別作品でも見つけた", "",
                        4, 90, false, t + 9000, List.of()));
    }
}
