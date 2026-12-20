package dev.muse.plus;

import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import dev.engawa.policy.SpontaneousSpeechGate;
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
 * Phase 18 Android-framework tests for shared-experience memory, v6 schema provenance/deletion and the
 * reflection/humor bridges. Synthetic data only; no API call/GPU/human evaluation is involved.
 */
@RunWith(AndroidJUnit4.class)
public class Phase18SharedMemoryDeviceTest {
    private Context context;
    private final List<String> dbs = new ArrayList<>();

    @Before public void setUp() { context = InstrumentationRegistry.getInstrumentation().getTargetContext(); }
    @After public void tearDown() {
        for (String name : dbs) try { context.deleteDatabase(name); } catch (RuntimeException ignored) {}
    }
    private String db(String tag) {
        String name = "phase18-" + tag + "-" + System.nanoTime() + ".db";
        dbs.add(name);
        return name;
    }

    private static SpontaneousSpeechGate.Features features(boolean userSpeaking, float tense) {
        float[] v = {0.25f, 0.2f, 0.15f, 1f, 0.05f, 0.80f, 0.55f, 0.75f, 0.85f, 1f, 0f, 0f,
                userSpeaking ? 1f : 0f, tense, 1f, 0f, 0f, 0.95f, 0.1f, 1f, 0f, 0.9f};
        return SpontaneousSpeechGate.Features.fromVector(v);
    }

    @Test public void sharedExperienceKindsAreStructuredIdempotentAndUncertain() throws Exception {
        Store store = new Store(context, db("kinds"));
        try {
            long now = 1_800_000_000_000L;
            String work = "星降るアニメ";
            long video = SharedExperienceMemory.recordWatchedVideo(store, work, "ep-1",
                    "灯台の約束を二人で見届けた", "第1話", 4, 90, true, now - 86_400_000L, List.of("event:evt-video"));
            long videoDup = SharedExperienceMemory.recordWatchedVideo(store, work, "ep-1",
                    "灯台の約束を二人で見届けた", "第1話", 4, 90, true, now - 86_400_000L, List.of("event:evt-video"));
            assertEquals("same stable event key is idempotent", video, videoDup);
            long anime = SharedExperienceMemory.recordWatchedAnime(store, "月の本", "ep-2", "静かな余韻だった",
                    "", 3, 70, true, now - 2 * 86_400_000L, List.of());
            long web = SharedExperienceMemory.recordWebFinding(store, null, "x-1", "面白い記事を見つけた",
                    "科学の話題", 2, 45, true, now - 3600_000L, List.of());
            long gameFail = SharedExperienceMemory.recordGameMoment(store, SharedExperienceMemory.GameOutcome.FAILURE,
                    "星降るゲーム", "g-1", "ボスに負けてしまった", "全滅", 4, 95, true, now - 5 * 86_400_000L, List.of());
            long gameWin = SharedExperienceMemory.recordGameMoment(store, SharedExperienceMemory.GameOutcome.COMEBACK,
                    "星降るゲーム", "g-2", "残り1で逆転勝利した", "", 5, 95, true, now - 86_400_000L, List.of());
            long pred = SharedExperienceMemory.recordPrediction(store, work, "p-1", "次の話で灯台が再び光る",
                    0.7, 80, true, now - 3 * 86_400_000L, List.of());
            assertTrue(video > 0 && anime > 0 && web > 0 && gameFail > 0 && gameWin > 0 && pred > 0);
            long outcome = SharedExperienceMemory.recordPredictionOutcome(store, work, pred, "o-1",
                    "次の話で灯台は光らなかった", false, 85, true, now - 86_400_000L, List.of());
            assertTrue("prediction outcome links to prediction", outcome > 0);
            assertTrue("outcome without existing prediction is rejected",
                    SharedExperienceMemory.recordPredictionOutcome(store, work, 999999, "o-bad", "x", true, 80,
                            true, now, List.of()) < 0);

            long joke = SharedExperienceMemory.recordSharedJoke(store, work, "j-1", "灯台の合図", "灯台",
                    "二人で笑った合図", 4, 90, true, now - 2 * 86_400_000L, List.of("entry:" + video));
            assertTrue(joke > 0);
            assertTrue("opinion requires live evidence", SharedExperienceMemory.recordCharacterOpinion(store,
                    work, "灯台", "静かな場面が好き", "", 80, now, List.of()) < 0);
            long opinion1 = SharedExperienceMemory.recordCharacterOpinion(store, work, "灯台", "静かな場面が好き",
                    "", 85, now - 3 * 86_400_000L, List.of("entry:" + video));
            long opinion2 = SharedExperienceMemory.recordCharacterOpinion(store, work, "灯台", "やはり静かな場面が好き",
                    "静かな場面が好き", 88, now - 600_000L, List.of("entry:" + anime));
            assertTrue(opinion1 > 0 && opinion2 > 0);
            assertNotNull(SharedExperienceMemory.latestOpinion(store, work, "灯台"));

            // Canonical columns and provenance.
            JSONObject row = store.memoryRow(video);
            assertNotNull(row);
            assertEquals("星降るアニメ", row.optString("work_key"));
            assertTrue(row.optString("event_key").startsWith("shared:video:"));
            assertEquals("event:evt-video", new JSONArray(row.optString("source_ids")).optString(0));
            JSONArray derived = derivedRows(store, "prediction_result");
            assertEquals(1, derived.length());
            String predictionSource = derived.getJSONObject(0).optJSONArray("source_ids").toString();
            assertTrue(predictionSource.contains("entry:" + pred));
            assertTrue(predictionSource.contains("entry:" + outcome));
            assertEquals(1, derivedRows(store, "inside_joke").length());
            assertEquals(2, derivedRows(store, "character_opinion").length());
            assertTrue("no raw body text in tombstones yet", store.deletionTombstones().isEmpty());

            // Uncertain memories render with explicit hedge; confident ones do not.
            assertEquals("", SharedExperienceMemory.uncertaintyPhrase(90));
            assertEquals("おそらく ", SharedExperienceMemory.uncertaintyPhrase(60));
            assertEquals("はっきりしないが（推測） ", SharedExperienceMemory.uncertaintyPhrase(30));
            List<SharedExperienceMemory.Recalled> recalled = SharedExperienceMemory.recall(store, "灯台 約束", work, now, 5);
            assertFalse(recalled.isEmpty());
            assertEquals("entry:" + video, recalled.stream().filter(r -> r.memory().id() == video).findFirst().orElseThrow().memory().entrySourceId());
            assertTrue(recalled.get(0).citation().contains("entry:"));
            assertFalse("unknown query abstains", SharedExperienceMemory.recall(store, "存在しない未知語QQQ", work, now, 5) != null
                    && SharedExperienceMemory.recall(store, "存在しない未知語QQQ", work, now, 5).stream().anyMatch(r -> r.memory().id() == video));
            assertTrue(SharedExperienceMemory.recall(store, "星降るゲーム", "別作品", now, 5).isEmpty());
            // Work omission still finds the relevant shared experience by content.
            assertTrue(SharedExperienceMemory.recall(store, "逆転勝利", "", now, 5).stream().anyMatch(r -> r.memory().id() == gameWin));
            // Recent typed lookup.
            assertTrue(SharedExperienceMemory.recent(store, SharedExperienceMemory.Kind.SHARED_JOKE, work, now, 3)
                    .stream().anyMatch(r -> r.memory().id() == joke));
        } finally { store.close(); }
    }

    @Test public void promptContextIsBoundedCitedOptInAndMaintenanceForgetsNoise() throws Exception {
        Store store = new Store(context, db("ctx"));
        try {
            long now = 1_800_000_000_000L;
            for (String key : Phase18Flags.ALL) {
                assertFalse("new Phase 18 flag must default OFF: " + key, Phase18Flags.enabled(store, key));
            }
            assertFalse(Phase18Flags.anyEnabled(store));
            assertFalse("release builds cannot activate debug flags", Phase18Flags.active(false, true));
            assertTrue(Phase18Flags.active(true, true));
            for (int i = 0; i < 12; i++) {
                SharedExperienceMemory.recordWatchedVideo(store, "作品" + (i % 3), "v-" + i,
                        "共同体験の長い要約 灯台の場面 " + i + " 詳細な内容がここに続く。", "補足",
                        1 + (i % 2), i == 0 ? 25 : 85, true, now - i * 60_000L, List.of());
            }
            SharedExperienceMemory.PromptContext ctx = SharedExperienceMemory.context(store, "灯台の場面", "", now, 2, 120);
            assertTrue(ctx.tokens() <= 120);
            assertTrue(ctx.memories().size() <= 2);
            assertFalse(ctx.text().isBlank());
            assertTrue(ctx.text().contains("[出典: entry:"));
            assertTrue(ctx.text().contains("動画"));
            assertTrue(SharedExperienceMemory.promptContext(store, "灯台の場面", "", now, 2, 120)
                    .equals(ctx.text()));
            // Low-confidence line carries explicit uncertainty hedge.
            SharedExperienceMemory.PromptContext low = SharedExperienceMemory.context(store, "灯台の場面", "", now, 12, 2000);
            assertTrue(low.text().contains("はっきりしないが（推測）") || low.text().contains("おそらく "));

            // Explicit maintenance (not auto-scheduled): low-value old noise archived, pinned/important kept.
            long old = now - 500L * MemoryRetention.DAY_MS;
            long noise = store.addDetailedAt(old, "episode", "低価値な古いノイズ 記録", "ai", 1, 35,
                    "作品N", "shared:video:noise", List.of(), false);
            long pinned = store.addDetailedAt(old, "episode", "ピン留めした大切な記録 灯台", "user", 1, 40,
                    "作品N", "shared:video:pin", List.of(), true);
            store.setPinned(pinned, true);
            int archived = SharedExperienceMemory.consolidate(store, now, MemoryRetention.Policy.ADAPTIVE);
            assertTrue("low value noise archived", archived >= 1);
            assertEquals(1, store.memoryRow(noise).optLong("archived"));
            assertEquals(0, store.memoryRow(pinned).optLong("archived"));
            assertTrue("archived row hidden from shared recall", SharedExperienceMemory.recall(store, "低価値な古いノイズ", "作品N", now, 5)
                    .stream().noneMatch(r -> r.memory().id() == noise));
            assertTrue("archived row remains visible/exportable", store.rows("memory", 500).stream().anyMatch(r -> r.optLong("id") == noise));
        } finally { store.close(); }
    }

    @Test public void reflectionBridgeUsesRetrievedEvidenceAndDeletionCascades() throws Exception {
        Store store = new Store(context, db("reflect"));
        try {
            long now = System.currentTimeMillis();
            long video = SharedExperienceMemory.recordWatchedVideo(store, "灯台アニメ", "ep-yt",
                    "灯台の秘密が明かされた場面", "第3話", 5, 92, true, now - 86_400_000L, List.of());
            long pred = SharedExperienceMemory.recordPrediction(store, "灯台アニメ", "pred-1",
                    "灯台は次話で消える", 0.8, 85, true, now - 2 * 86_400_000L, List.of());
            long outcome = SharedExperienceMemory.recordPredictionOutcome(store, "灯台アニメ", pred, "out-1",
                    "灯台は消えなかった", false, 90, true, now - 3600_000L, List.of());
            // No relevant memory -> abstain, never fabricate a reflection.
            assertNull(MemoryCognitionBridge.reflect(store, new MemoryCognitionBridge.ReflectionRequest(
                    "存在しない未知語QQQ", "灯台アニメ", "存在しない記憶についての考察"), null, null, null, null, null, null));

            TruthMaintenanceLayer truth = new TruthMaintenanceLayer();
            MemoryCognitionBridge.ReflectionRequest req = new MemoryCognitionBridge.ReflectionRequest(
                    "灯台の秘密が明かされた場面", "灯台アニメ", "灯台の場面は今日の会話と関係がありそう")
                    .kind(StructuredReflectionLedger.INFERENCE).target("結論:灯台")
                    .question("灯台の秘密は何だったか").markSpoken(false);
            ReflectionIntegration.Outcome out = MemoryCognitionBridge.reflect(store, req, truth, null, null, null, null, new ReflectionTiming());
            assertNotNull(out);
            assertTrue(out.record().sourceIds.contains("entry:" + video));
            assertTrue(out.record().evidenceFor.contains("entry:" + video));
            JSONArray reflections = derivedRows(store, "reflection");
            assertEquals(1, reflections.length());
            assertTrue(reflections.getJSONObject(0).optJSONArray("source_ids").toString().contains("entry:" + video));
            // Truth maintenance connection remains active.
            String sources = reflections.getJSONObject(0).optString("source_ids");
            assertFalse(sources.isBlank());

            // Prediction correction cites the original prediction and outcome memory.
            MemoryCognitionBridge.ReflectionRequest corr = new MemoryCognitionBridge.ReflectionRequest(
                    "灯台は消えなかった", "灯台アニメ", "前の予想は外れ、灯台は消えなかった")
                    .kind(StructuredReflectionLedger.CORRECTION).target("結論:灯台").correctionOf("entry:" + pred);
            ReflectionIntegration.Outcome corrected = MemoryCognitionBridge.reflect(store, corr, truth, null, null, null, null, new ReflectionTiming());
            assertNotNull(corrected);
            assertEquals(StructuredReflectionLedger.CORRECTION, corrected.record().kind);
            assertTrue(corrected.record().sourceIds.contains("entry:" + outcome));
            assertTrue(corrected.record().sourceIds.contains("entry:" + pred));

            // Deleting the outcome memory removes reflection derived rows/records that cite it.
            store.delete(outcome);
            completeDeletes(store);
            JSONArray afterDelete = derivedRows(store, "reflection");
            for (int i = 0; i < afterDelete.length(); i++) {
                assertFalse("deleted outcome memory cannot remain cited by reflection",
                        afterDelete.getJSONObject(i).optJSONArray("source_ids").toString().contains("entry:" + outcome));
            }
            assertTrue("reflection narrative state purged by deletion hook",
                    StructuredReflectionLedger.live(store.narrative(), now).stream()
                            .noneMatch(r -> r.sourceIds.contains("entry:" + outcome)));
            assertTrue("outcome shared memory and prediction_result gone",
                    derivedRows(store, "prediction_result").length() == 0);
            ReflectionIntegration.Outcome afterDeleteReflection = MemoryCognitionBridge.reflect(store,
                    new MemoryCognitionBridge.ReflectionRequest("灯台は消えなかった", "灯台アニメ", "削除後の再評価"),
                    null, null, null, null, null, new ReflectionTiming());
            if (afterDeleteReflection != null) {
                assertFalse("deleted outcome cannot be cited by a new reflection",
                        afterDeleteReflection.record().sourceIds.contains("entry:" + outcome));
                assertFalse("deleted outcome cannot be evidence for a new reflection",
                        afterDeleteReflection.record().evidenceFor.contains("entry:" + outcome));
            }
            assertNull("deleted outcome cannot ground a reflection in a work with no live memory",
                    MemoryCognitionBridge.reflect(store, new MemoryCognitionBridge.ReflectionRequest(
                            "灯台は消えなかった", "別作品", "削除後"), null, null, null, null, null, null));
        } finally { store.close(); }
    }

    @Test public void humorBridgeUsesMemoryRespectsRejectionCooldownAndInterruption() throws Exception {
        Store store = new Store(context, db("humor"));
        try {
            long now = System.currentTimeMillis();
            long fail = SharedExperienceMemory.recordGameMoment(store, SharedExperienceMemory.GameOutcome.FAILURE,
                    "星降るゲーム", "g-fail", "ボスに負けてしまった", "挑戦中", 4, 92, true, now - 3 * 86_400_000L, List.of());
            assertTrue(fail > 0);
            MemoryCognitionBridge.HumorRequest ok = new MemoryCognitionBridge.HumorRequest("あのゲームの失敗", "星降るゲーム")
                    .activity("ゲーム").signals(0.1f, 0.1f, 0.8f, 0.1f, 0f).necessity(0.8f)
                    .route(features(false, 0.1f), false, false, false).commitUse(true);
            MemoryCognitionBridge.HumorOutcome first = MemoryCognitionBridge.tryHumor(store, ok);
            assertTrue(first.result() != null);
            assertTrue("memory-backed game joke passes policy: " + (first.result() == null ? "" : first.result().reason()), first.joke());
            assertNotNull("joke cites recalled memory", first.memory());
            assertTrue(first.result().memoryIds().contains("entry:" + fail));
            assertTrue(first.citation().contains("entry:" + fail));
            assertTrue(first.speaks());
            assertTrue(first.recordedUse());

            // Second use immediately: duplicate/inside-joke cooldown or topic cooldown suppresses the same memory candidate.
            MemoryCognitionBridge.HumorRequest again = new MemoryCognitionBridge.HumorRequest("あのゲームの失敗", "星降るゲーム")
                    .activity("ゲーム").signals(0.1f, 0.1f, 0.8f, 0.1f, 0f).necessity(0.8f);
            MemoryCognitionBridge.HumorOutcome second = MemoryCognitionBridge.tryHumor(store, again);
            if (second.joke()) assertFalse("same grounded memory candidate must not repeat within cooldown",
                    second.result().memoryIds().contains("entry:" + fail));

            // Explicit rejection is permanent for topic/label and suppresses proposals.
            HumorIntegration.onExplicitReject(store, "shared:shared:" + first.memory().memory().eventKey(),
                    "星降るゲーム", List.of("あのゲームの失敗"), now);
            MemoryCognitionBridge.HumorOutcome rejected = MemoryCognitionBridge.tryHumor(store, new MemoryCognitionBridge.HumorRequest(
                    "あのゲームの失敗", "星降るゲーム").activity("ゲーム")
                    .signals(0.1f, 0.1f, 0.8f, 0.1f, 0f).necessity(0.8f));
            assertFalse("rejected topic must never be proposed again", rejected.joke()
                    && rejected.result().text() != null && rejected.result().text().contains("ボスに負けて"));

            // User speaking / tense scene / busy route gate suppresses interruption.
            MemoryCognitionBridge.HumorOutcome interrupted = MemoryCognitionBridge.tryHumor(store,
                    new MemoryCognitionBridge.HumorRequest("あのゲームの失敗", "星降るゲーム").activity("ゲーム")
                            .signals(0.1f, 0.1f, 0.8f, 0.1f, 0f).necessity(0.8f)
                            .route(features(true, 0.9f), false, false, false));
            assertFalse(interrupted.speaks());
            assertTrue(interrupted.result() == null);
            assertNotEquals("SPEAK", interrupted.routeContract());
            MemoryCognitionBridge.HumorOutcome busy = MemoryCognitionBridge.tryHumor(store,
                    new MemoryCognitionBridge.HumorRequest("あのゲームの失敗", "星降るゲーム").activity("ゲーム")
                            .signals(0.1f, 0.1f, 0.8f, 0.1f, 0f).necessity(0.8f)
                            .route(features(false, 0.1f), true, false, false));
            assertFalse(busy.speaks());
            assertTrue(busy.result() == null);

            // Deleted memory cannot be used for humor.
            store.delete(fail);
            completeDeletes(store);
            MemoryCognitionBridge.HumorOutcome afterDelete = MemoryCognitionBridge.tryHumor(store, new MemoryCognitionBridge.HumorRequest(
                    "あのゲームの失敗", "星降るゲーム").activity("ゲーム")
                    .signals(0.1f, 0.1f, 0.8f, 0.1f, 0f).necessity(0.8f));
            assertTrue(afterDelete.result() == null);
            assertEquals("no_relevant_memory", afterDelete.reason());
        } finally { store.close(); }
    }

    @Test public void deletionRestartTombstonesAndImportResurrectionGuard() throws Exception {
        String name = db("restart");
        long now = System.currentTimeMillis();
        long memoryId;
        Store store = new Store(context, name);
        try {
            memoryId = SharedExperienceMemory.recordWatchedVideo(store, "星降るアニメ", "ep-del",
                    "削除テストの灯台の記録", "第1話", 4, 90, true, now - 86_400_000L, List.of());
            assertTrue(memoryId > 0);
            long pred = SharedExperienceMemory.recordPrediction(store, "星降るアニメ", "p-del", "灯台が光る", 0.6, 80,
                    true, now - 86_400_000L, List.of());
            assertTrue(SharedExperienceMemory.recordPredictionOutcome(store, "星降るアニメ", pred, "o-del",
                    "灯台は光った", true, 85, true, now, List.of()) > 0);
            String body = store.memoryRow(memoryId).optString("body");
            store.delete(memoryId);
            completeDeletes(store);
            assertNull(store.memoryRow(memoryId));
            assertTrue(store.searchMemories("削除テスト", SqliteMemorySearch.Filter.all(), 10, true).isEmpty());
            JSONArray tomb = new JSONArray(store.deletionTombstones());
            String tombs = tomb.toString();
            assertTrue(tombs.contains("entry:" + memoryId));
            assertFalse("tombstones never store raw deleted body", tombs.contains(body) || tombs.contains("削除テスト"));
            // Backup import of deleted text is refused; a fresh different memory can still be imported.
            store.importMemories("[{\"kind\":\"episode\",\"body\":\"" + body.replace("\"", "\\\"") + "\",\"source\":\"user\",\"weight\":4}]");
            assertEquals(0, store.rows("memory", 100).stream().filter(r -> r.optString("body").equals(body)).count());
            store.importMemories("[{\"kind\":\"episode\",\"body\":\"新しい別の共同体験の記録\",\"source\":\"user\",\"weight\":3}]");
            assertEquals(1, store.rows("memory", 100).stream().filter(r -> r.optString("body").equals("新しい別の共同体験の記録")).count());
        } finally { store.close(); }

        Store reopened = new Store(context, name);
        try {
            assertNull("deleted shared memory stays gone after restart", reopened.memoryRow(memoryId));
            assertTrue("deleted text cannot be searched after restart", reopened.searchMemories("削除テスト", SqliteMemorySearch.Filter.all(), 10, true).isEmpty());
            assertTrue("shared recall after restart excludes deleted", SharedExperienceMemory.recall(reopened, "灯台の記録", "", System.currentTimeMillis(), 5)
                    .stream().noneMatch(r -> r.memory().id() == memoryId));
            assertFalse(reopened.deletionTombstones().isEmpty());
        } finally { reopened.close(); }
    }

    @Test public void legacyPhase16LedgerMigratesOnceIntoV6Tables() throws Exception {
        String name = db("legacy");
        long now = System.currentTimeMillis();
        String deletedText = "削除済みの古い本文";
        String hash = dev.engawa.policy.PrivacySanitizer.textHash16(deletedText);
        long entry;
        Store store = new Store(context, name);
        try {
            entry = store.add("episode", "灯台の約束を残す", "user", 4);
            assertTrue(entry > 0);
            JSONObject derived = new JSONObject().put("id", "d_1").put("kind", "inside_joke")
                    .put("text", "灯台の合図メモ")
                    .put("source_ids", new JSONArray().put("entry:" + entry))
                    .put("work_key", "星降るアニメ")
                    .put("importance", 80).put("pinned", true).put("created_at", now - 1000).put("generation", 0);
            JSONObject legacy = new JSONObject().put("generation", 0)
                    .put("derived", new JSONArray().put(derived))
                    .put("deleted_sources", new JSONArray().put("event:old-event"))
                    .put("deleted_hashes", new JSONArray().put(hash));
            store.narrative().write(UnifiedMemoryLedger.KEY, legacy.toString());
        } finally { store.close(); }

        Store reopened = new Store(context, name);
        try {
            assertNull("legacy narrative ledger removed after one-time migration",
                    reopened.narrative().read(UnifiedMemoryLedger.KEY));
            java.util.List<JSONObject> rows = reopened.derivedLedgerRows();
            assertEquals("legacy derived record migrated into derived_memories", 1, rows.size());
            assertEquals("inside_joke", rows.get(0).optString("kind"));
            assertEquals("灯台の合図メモ", rows.get(0).optString("text"));
            assertEquals(80, rows.get(0).optInt("importance"));
            assertTrue(rows.get(0).optBoolean("pinned"));
            JSONArray migrated = reopened.derivedMemories("inside_joke", null, null).get(0).optJSONArray("source_ids");
            assertEquals("entry:" + entry, migrated.optString(0));
            assertTrue("legacy deleted source becomes a v6 tombstone",
                    reopened.tombstonedSources().contains("event:old-event"));
            assertTrue(UnifiedMemoryLedger.isSourceDeleted(reopened.narrative(), "event:old-event"));
            assertTrue("legacy deleted text hash is kept in v6 tombstones", reopened.isTextTombstoned(deletedText));
            assertEquals("migrated tombstone hash blocks import resurrection", -1L,
                    reopened.add("fact", deletedText, "import", 3));
        } finally { reopened.close(); }

        Store third = new Store(context, name);
        try {
            assertEquals("reopen does not duplicate migrated derived records", 1, third.derivedLedgerRows().size());
            assertEquals(-1L, third.add("fact", deletedText, "import", 3));
        } finally { third.close(); }
    }

    private static void completeDeletes(Store store) {
        for (Store.EntryDelete marker : store.pendingEntryDeletes()) store.completeEntryDelete(marker.generation());
        for (Store.WorkDelete marker : store.pendingWorkDeletes()) store.completeWorkDelete(marker.generation());
    }

    private static JSONArray derivedRows(Store store, String kind) throws Exception {
        return new JSONArray(store.derivedMemories(kind, null, null).toString());
    }
}
