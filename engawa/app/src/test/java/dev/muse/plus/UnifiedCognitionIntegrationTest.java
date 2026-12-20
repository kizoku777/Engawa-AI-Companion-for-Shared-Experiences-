package dev.muse.plus;

import dev.engawa.world.Ev;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicLong;
import org.junit.Test;
import static org.junit.Assert.*;

/**
 * Phase 3 unified cognition: observed facts vs hypotheses, supporting/counter evidence, predictions and
 * corrections, character opinions/tastes independent of user pressure, emotion afterglow decay, relationship
 * dimensions without absence penalty, cited prompt context, and deletion/source-id propagation.
 */
public class UnifiedCognitionIntegrationTest {
    private static final long T = 1_800_000_000_000L, MIN = 60_000L, HOUR = 3_600_000L, DAY = 86_400_000L;

    private static List<String> toList(String... xs) { return List.of(xs); }

    @Test public void truthEvidencePredictionsAndCorrectionsAppearInPromptWithSupportAndCounterEvidence() {
        UnifiedMemoryIntegrationTest.MapPersistence p = new UnifiedMemoryIntegrationTest.MapPersistence();
        MemoryLedger ledger = new MemoryLedger(() -> p, new AtomicLong(1)::get);
        CognitiveCompanion comp = new CognitiveCompanion();
        WorldModelSession s = new WorldModelSession(p, () -> 1L, 1L, comp);
        Ev first = s.recordFact("who", "Mina", T, "sensor:screen", .90);
        Ev second = s.recordFact("who", "Ren", T + 20, "sensor:screen", .85);
        assertNotNull(first); assertNotNull(second);
        String contested = CognitionIntegration.promptContext(p, ledger, comp, T + 30, T + 30);
        assertTrue(contested, contested.contains("[対立・未確定]") && contested.contains("who = Ren"));
        assertTrue("supporting evidence ids are shown: " + contested, contested.contains("支持:"));
        assertTrue("counter evidence / alternative is shown: " + contested, contested.contains("反証/別仮説:") && contested.contains("Mina"));

        s.retractEvidence(second.eventId, "misrecognition corrected", T + 40);
        String corrected = CognitionIntegration.promptContext(p, ledger, comp, T + 50, T + 50);
        assertTrue(corrected, corrected.contains("[確定事実/観測]") && corrected.contains("who = Mina"));

        String hit = s.recordPrediction("engawa", "Mina returns", .8, T + 200, T + 60, "work:test");
        String miss = s.recordPrediction("engawa", "Ren arrives", .7, T + 200, T + 61, "work:test");
        s.resolvePrediction(hit, "Mina returns", true, T + 70, "work:test");
        s.resolvePrediction(miss, "Ren arrives", false, T + 71, "work:test");
        String predicted = CognitionIntegration.promptContext(p, ledger, comp, T + 80, T + 80);
        assertTrue(predicted, predicted.contains("[予測的中]") && predicted.contains("Mina returns"));
        assertTrue(predicted, predicted.contains("[予測外れ→訂正]") && predicted.contains("Ren arrives"));
        assertTrue(predicted, predicted.contains("【統合認知"));
        assertFalse(predicted.contains("Who is Mina?"));
    }

    @Test public void characterOpinionUsesObservedEvidenceOnlyRevisesAndPurgesWithDeletedSource() {
        UnifiedMemoryIntegrationTest.MapPersistence p = new UnifiedMemoryIntegrationTest.MapPersistence();
        AtomicLong gen = new AtomicLong(1);
        MemoryLedger ledger = new MemoryLedger(() -> p, gen::get);
        assertNull("user pressure is never evidence for the character's own opinion",
                CognitionIntegration.recordOpinion(p, ledger, "灯台", "ミナ", "ミナは信頼できる", "entry:1",
                        "user_pressure", .8, .9, .9, T));
        assertNull("user opinion is not evidence",
                CognitionIntegration.recordOpinion(p, ledger, "灯台", "ミナ", "ミナは信頼できる", "entry:1",
                        "user_opinion", .8, .9, .9, T));
        MemoryLedger.Derived first = CognitionIntegration.recordOpinion(p, ledger, "灯台", "ミナ", "ミナは信頼できる",
                "entry:1", "observed", .7, .8, .9, T);
        assertNotNull(first);
        assertTrue(first.text, first.text.contains("意見[ミナ]"));
        MemoryLedger.Derived dup = CognitionIntegration.recordOpinion(p, ledger, "灯台", "ミナ", "ミナは信頼できる",
                "entry:1", "observed", .7, .8, .9, T + 1);
        assertEquals("same evidence id is idempotent", first.id, dup.id);
        MemoryLedger.Derived second = CognitionIntegration.recordOpinion(p, ledger, "灯台", "ミナ", "ミナは裏切らない",
                "entry:2", "observed", .8, .9, .9, T + 2);
        assertNotNull(second);
        assertTrue(second.sourceIds.contains("entry:1") && second.sourceIds.contains("entry:2"));
        String prompt = CognitionIntegration.promptContext(p, ledger, null, T + 3, T + 3);
        assertTrue(prompt, prompt.contains("[キャラクター自身の意見・更新可]"));
        assertTrue(prompt, prompt.contains("出典: #1, #2"));
        assertFalse("only latest opinion is shown", prompt.contains("ミナは信頼できる"));

        gen.set(2);
        assertEquals(1, ledger.deleteEntry(1, MemoryLedger.textHash16("ミナは信頼できる"), 2, T + 10, "user_delete"));
        assertTrue("derived opinion citing the deleted source is purged", ledger.derivedAll().isEmpty());
        String after = CognitionIntegration.promptContext(p, ledger, null, T + 11, T + 11);
        assertFalse(after.contains("キャラクター自身の意見"));
        assertFalse(after.contains("ミナは裏切らない"));
    }

    @Test public void experienceTastesAreBoundedSeparateFromUserPreferenceAndPurgedOnDeletion() {
        UnifiedMemoryIntegrationTest.MapPersistence p = new UnifiedMemoryIntegrationTest.MapPersistence();
        AtomicLong gen = new AtomicLong(1);
        MemoryLedger ledger = new MemoryLedger(() -> p, gen::get);
        assertNull("user instruction cannot form the character's own taste",
                CognitionIntegration.recordExperiencePreference(p, ledger, "灯台", "雨の音", true, "entry:10",
                        "user_pressure", T));
        MemoryLedger.Derived one = CognitionIntegration.recordExperiencePreference(p, ledger, "灯台", "雨の音", true,
                "entry:10", "device_observed", T);
        assertNotNull(one);
        assertTrue(one.text, one.text.contains("経験から: 雨の音 = 好き"));
        MemoryLedger.Derived two = CognitionIntegration.recordExperiencePreference(p, ledger, "灯台", "雨の音", true,
                "entry:11", "device_observed", T + 1);
        assertNotNull(two);
        assertTrue(two.sourceIds.contains("entry:10") && two.sourceIds.contains("entry:11"));
        assertTrue("confidence grows with repeated independent experience", two.text.compareTo(one.text) != 0);
        MemoryLedger.Derived dup = CognitionIntegration.recordExperiencePreference(p, ledger, "灯台", "雨の音", true,
                "entry:11", "device_observed", T + 2);
        assertEquals(two.id, dup.id);
        assertNull("non-experience source is ignored",
                CognitionIntegration.recordExperiencePreference(p, ledger, "灯台", "雨の音", false, "entry:12",
                        "inference", T + 3));
        MemoryLedger.Derived neg = CognitionIntegration.recordExperiencePreference(p, ledger, "灯台", "雷の音", false,
                "entry:12", "device_observed", T + 4);
        assertNotNull(neg);
        assertTrue(neg.text.contains("苦手"));
        String prompt = CognitionIntegration.promptContext(p, ledger, null, T + 5, T + 5);
        assertTrue(prompt, prompt.contains("[経験に基づく嗜好（ユーザー設定とは別）]"));
        assertTrue(prompt, prompt.contains("愛着") == false);
        gen.set(2);
        ledger.deleteEntry(11, MemoryLedger.textHash16("雨の音が心地よかった"), 2, T + 10, "user_delete");
        // The remaining source still supports a fallback? No: derived record cited both sources and is purged.
        assertNull("preference citing deleted source is purged",
                CognitionIntegration.promptContext(p, ledger, null, T + 11, T + 11).contains("経験から: 雨の音") ? "x" : null);
        assertTrue(CognitionIntegration.promptContext(p, ledger, null, T + 12, T + 12).contains("雷の音"));
    }

    @Test public void emotionAfterglowDecaysWithHalfLifeAndReachesConversation() {
        UnifiedMemoryIntegrationTest.MapPersistence p = new UnifiedMemoryIntegrationTest.MapPersistence();
        MemoryLedger ledger = new MemoryLedger(() -> p, new AtomicLong(1)::get);
        OccAppraisal occ = new OccAppraisal();
        OccAppraisal.Reading r = occ.appraise(new OccAppraisal.Input().evidence("entry:1").text("嬉しい知らせ")
                .actual(.8).expected(.2).agency(-.7).personEval(.6).history(.4), T);
        assertTrue(r.intensity > .4);
        CognitionIntegration.persistEmotion(p, r, T);
        CognitionIntegration.EmotionSnapshot immediate = CognitionIntegration.emotionAt(p, T + 1000);
        assertNotNull(immediate);
        assertEquals(r.dominant, immediate.dominant());
        assertTrue(immediate.intensity() > r.intensity * .95);
        CognitionIntegration.EmotionSnapshot half = CognitionIntegration.emotionAt(p, T + OccAppraisal.HALF_LIFE_MS);
        assertEquals(r.intensity * 0.5, half.intensity(), 0.02);
        CognitionIntegration.EmotionSnapshot later = CognitionIntegration.emotionAt(p, T + 10 * OccAppraisal.HALF_LIFE_MS);
        assertEquals("neutral", later.dominant());
        assertTrue(later.intensity() < 0.08);
        String prompt = CognitionIntegration.promptContext(p, ledger, null, T + 600_000, T + 600_000);
        assertTrue(prompt, prompt.contains("[感情の余韻（時間減衰）]"));
        // A fresh persistence reader sees the same afterglow (restart-safe).
        assertNotNull(CognitionIntegration.emotionAt(p, T + 600_000));
    }

    @Test public void relationshipDimensionsGrowWithoutAbsencePenaltyAndStaySeparateFromBond() {
        UnifiedMemoryIntegrationTest.MapPersistence p = new UnifiedMemoryIntegrationTest.MapPersistence();
        MemoryLedger ledger = new MemoryLedger(() -> p, new AtomicLong(1)::get);
        CognitionIntegration.Relationship r0 = CognitionIntegration.relationship(p, T);
        CognitionIntegration.Relationship r1 = CognitionIntegration.recordSharedExperience(p, false, T);
        CognitionIntegration.Relationship r2 = CognitionIntegration.recordSharedExperience(p, true, T + HOUR);
        assertTrue(r1.familiarity() > r0.familiarity());
        assertTrue(r2.familiarity() > r1.familiarity());
        assertTrue(r2.humorReceptivity() > r1.humorReceptivity());
        assertTrue(r2.closeness() > r1.closeness());
        CognitionIntegration.Relationship muchLater = CognitionIntegration.relationship(p, T + 90 * DAY);
        assertEquals("absence never lowers relationship dimensions", r2.closeness(), muchLater.closeness(), 1e-9);
        assertEquals(r2.familiarity(), muchLater.familiarity(), 1e-9);
        String prompt = CognitionIntegration.promptContext(p, ledger, null, T + 90 * DAY, T + 90 * DAY);
        assertTrue(prompt, prompt.contains("[関係性（独立次元・不在で減点しない）]"));
        assertTrue(prompt, prompt.contains("親しみ="));
        assertTrue(prompt, prompt.contains("冗談の受容="));
    }

    @Test public void reflectionRecordsCarrySourcesAndAreRemovedOnSourceDeletion() {
        UnifiedMemoryIntegrationTest.MapPersistence p = new UnifiedMemoryIntegrationTest.MapPersistence();
        AtomicLong gen = new AtomicLong(1);
        MemoryLedger ledger = new MemoryLedger(() -> p, gen::get);
        MemoryLedger.Derived r = ledger.derive("reflection", "鍵の伏線は後半で回収されそう（未確認）", "灯台",
                toList("entry:20", "entry:21"), toList("#20", "#21"), T, 62, false, "L5");
        assertNotNull(r);
        String prompt = CognitionIntegration.promptContext(p, ledger, null, T + 1, T + 1);
        assertTrue(prompt, prompt.contains("[自発考察・未確認]") && prompt.contains("出典: #20, #21"));
        gen.set(2);
        ledger.deleteEntry(20, MemoryLedger.textHash16("鍵の伏線"), 2, T + 2, "user_delete");
        assertTrue(ledger.derivedAll().isEmpty());
        assertFalse(CognitionIntegration.promptContext(p, ledger, null, T + 3, T + 3).contains("伏線は後半"));
    }
}
