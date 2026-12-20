package dev.muse.plus;

import dev.engawa.world.Ev;
import java.util.ArrayList;
import java.util.List;
import org.junit.Test;
import static org.junit.Assert.*;

/** Phase 16 Phase 2: structured reflection wired to truth maintenance, narrative, world model, OCC, profile, timing. */
public class Phase16ReflectionIntegrationTest {
    private static final long NOW = 1_800_000_000_000L;

    private static Ev claimEv(String id, String topic, String value, long at) {
        Ev e = new Ev();
        e.eventId = id;
        e.eventType = "observation";
        e.text = topic + "=" + value;
        e.mediaMs = at;
        e.availableMs = at;
        e.source = "direct";
        e.sourceType = "direct";
        e.confidence = 0.9;
        e.state = "observed";
        e.attrs.put("topic", topic);
        e.attrs.put("value", value);
        return e;
    }

    private static Ev mysteryEv(String id, String mystery, long at) {
        Ev e = new Ev();
        e.eventId = id;
        e.eventType = "foreshadow_hint";
        e.text = mystery;
        e.mediaMs = at;
        e.availableMs = at;
        e.source = "direct";
        e.attrs.put("mystery", mystery);
        e.attrs.put("work", "workA");
        return e;
    }

    private static AdaptiveProfile profile(Phase16TestSupport.MemoryPersistence p) {
        final boolean[] enabled = {true};
        return new AdaptiveProfile(new AdaptiveProfile.Env() {
            @Override public boolean enabled() { return enabled[0]; }
            @Override public void setEnabled(boolean on) { enabled[0] = on; }
            @Override public String read() { return p.read(AdaptiveProfile.KEY); }
            @Override public void write(String json) { p.write(AdaptiveProfile.KEY, json); }
            @Override public void delete() { p.delete(AdaptiveProfile.KEY); }
            @Override public long epoch() { return 1L; }
            @Override public String readExtra(String key) { return p.read(key); }
            @Override public void writeExtra(String key, String json) { p.write(key, json); }
            @Override public void deleteExtra(String key) { p.delete(key); }
        });
    }

    @Test public void classifiesFactInferenceHypothesisAndNeverAssertsUnconfirmedAsFact() {
        var p = new Phase16TestSupport.MemoryPersistence();
        ReflectionIntegration.Input base = new ReflectionIntegration.Input(NOW, "灯台は内側から開いた")
                .sources("entry:1");
        assertEquals(StructuredReflectionLedger.HYPOTHESIS, ReflectionIntegration.classifyKind(base));
        base.observed(true);
        assertEquals("observed without any supporting evidence is still a hypothesis", StructuredReflectionLedger.HYPOTHESIS,
                ReflectionIntegration.classifyKind(base));
        base.forEvidence("ev1");
        assertEquals("observed but not user-confirmed stays inference", StructuredReflectionLedger.INFERENCE,
                ReflectionIntegration.classifyKind(base));
        base.confirmed(true);
        assertEquals(StructuredReflectionLedger.FACT, ReflectionIntegration.classifyKind(base));
        base.againstEvidence("ev2");
        base.kind(StructuredReflectionLedger.INFERENCE);
        var against = new ReflectionIntegration.Input(NOW, "灯台は内側から開いた")
                .kind(StructuredReflectionLedger.INFERENCE).forEvidence("ev1").againstEvidence("ev2").sources("entry:1");
        assertEquals("evidence on both sides is hypothesis", StructuredReflectionLedger.HYPOTHESIS,
                ReflectionIntegration.classifyKind(against));
        // Requiring source ids: ungrounded reflections are rejected.
        assertNull(ReflectionIntegration.reflect(p, new ReflectionIntegration.Input(NOW, "根拠なしの推測").kind("inference"),
                null, null, null, null, null, null));
    }

    @Test public void connectsTruthMaintenanceNarrativeWorldOccProfileAndTiming() {
        var p = new Phase16TestSupport.MemoryPersistence();
        TruthMaintenanceLayer truth = new TruthMaintenanceLayer();
        truth.ingest(claimEv("ev1", "灯台", "開いた", NOW - 2000));
        NarrativeUnderstanding narrative = new NarrativeUnderstanding();
        narrative.ingest(mysteryEv("m1", "誰が灯台の鍵を持っている？", NOW - 1500));
        WorldModelSession world = new WorldModelSession(p);
        OccAppraisal occ = new OccAppraisal();
        var profStore = new Phase16TestSupport.MemoryPersistence();
        AdaptiveProfile profile = profile(profStore);
        profile.setEnabled(true, NOW);
        profile.setExplicit(AdaptiveProfile.DOMAIN_FREQ, "low", NOW);
        profile.setExplicit(AdaptiveProfile.DOMAIN_FOCUS, "quiet", NOW);
        ReflectionTiming timing = new ReflectionTiming(90_000, 300_000, 600_000, 2);

        OccAppraisal.Input occInput = new OccAppraisal.Input().evidence("ev1").actual(0.8).expected(-0.2)
                .certainty(0.8).agency(-0.5).personEval(0.6).payoff().intensity(1.0);
        ReflectionIntegration.Input in = new ReflectionIntegration.Input(NOW, "灯台は内側から開いた")
                .kind(StructuredReflectionLedger.INFERENCE).target("結論:灯台").work("workA")
                .forEvidence("ev1").sources("entry:1").occ(occInput)
                .comparison("以前の閉じた状態と比べて開いている").alternative("誰かが外から開けた")
                .question("鍵は誰が持っていた？").markSpoken(true);
        var out = ReflectionIntegration.reflect(p, in, truth, narrative, world, occ, profile, timing);
        assertNotNull(out);
        var r = out.record();
        assertEquals("inference", r.kind);
        assertEquals("entry:1", r.sourceIds.get(0));
        assertFalse(r.evidenceFor.isEmpty());
        assertTrue("truth maintenance sees the derived claim: " + r.truthStatus, r.truthStatus.startsWith("derived"));
        assertTrue(r.relatedQuestions.stream().anyMatch(q -> q.contains("鍵")));
        assertTrue(r.relatedQuestions.contains("鍵は誰が持っていた？"));
        assertFalse(r.comparisons.isEmpty());
        assertEquals("誰かが外から開けた", r.alternatives.get(0));
        assertTrue(r.emotionIntensity >= 0 && r.emotionIntensity <= 1);
        assertTrue(r.emotionValence >= -1 && r.emotionValence <= 1);
        assertTrue(r.emotionArousal >= 0 && r.emotionArousal <= 1);
        assertFalse("neutral".equals(r.emotionDominant) && r.emotionIntensity == 0);
        assertEquals(AdaptiveProfile.DOMAIN_FREQ, r.preferenceDomain);
        assertFalse(r.preferenceValue.isBlank());
        assertTrue(r.familiarity >= 0 && r.familiarity <= 1 && r.closeness >= 0 && r.closeness <= 1);
        assertTrue(out.speakEligible());
        assertTrue(out.derived() != null && out.derived().sourceIds().contains("entry:1"));
        assertEquals(1, timing.spokenCount());
        // AdaptiveProfile quiet focus scales timing 1.5x: next try after 100 s is still COOLDOWN (135 s needed).
        var blocked = ReflectionIntegration.reflect(p, new ReflectionIntegration.Input(NOW + 100_000, "別の結論")
                .kind("inference").forEvidence("ev1").sources("entry:2").target("結論:別"), truth, null, null, null,
                profile, timing);
        assertNotNull(blocked);
        assertFalse(blocked.speakEligible());
        assertEquals("COOLDOWN", blocked.timingBlockReason());
        // Neutral timing would allow at 100 s.
        ReflectionTiming neutral = new ReflectionTiming(90_000, 300_000, 600_000, 2);
        neutral.spoken(NOW, "other");
        assertTrue(neutral.blockReason(NOW + 100_000, "next", false, false, false, false, false, false, false, null).isEmpty());
        // Structured context exposes provenance and evidence sides.
        String ctx = ReflectionIntegration.promptContext(p, NOW + 1, 2);
        assertTrue(ctx.contains("inference"));
        assertTrue(ctx.contains("entry:1"));
        assertTrue(ctx.contains("ev1"));
    }

    @Test public void worldModelFactAndPredictionAndCorrectionRetraction() {
        var p = new Phase16TestSupport.MemoryPersistence();
        TruthMaintenanceLayer truth = new TruthMaintenanceLayer();
        truth.ingest(claimEv("ev1", "灯台", "開いた", NOW - 2000));
        WorldModelSession world = new WorldModelSession(p);
        var fact = ReflectionIntegration.reflect(p, new ReflectionIntegration.Input(NOW, "灯台は開いている")
                .kind(StructuredReflectionLedger.FACT).observed(true).confirmed(true).target("灯台の状態")
                .forEvidence("ev1").sources("entry:1"), truth, null, world, null, null, null);
        assertNotNull(fact);
        assertEquals(StructuredReflectionLedger.FACT, fact.record().kind);
        assertFalse("confirmed fact is forwarded to the shared WorldModel log", fact.record().worldRecordId.isBlank());
        var prediction = ReflectionIntegration.reflect(p, new ReflectionIntegration.Input(NOW + 1, "次話で灯台が再び光る")
                .kind(StructuredReflectionLedger.PREDICTION).target("予想")
                .prediction("次話で灯台が再び光る", NOW + 3_600_000).sources("entry:1"), truth, null, world, null, null, null);
        assertNotNull(prediction);
        assertEquals(StructuredReflectionLedger.PREDICTION, prediction.record().kind);
        assertFalse(prediction.record().worldPredictionId.isBlank());
        // Correction retracts the previous evidence in the truth layer.
        var correction = ReflectionIntegration.reflect(p, new ReflectionIntegration.Input(NOW + 2, "灯台は外から開いた")
                .kind(StructuredReflectionLedger.CORRECTION).correctionOf("ev1").target("結論:灯台")
                .forEvidence("ev2").sources("entry:1"), truth, null, null, null, null, null);
        assertNotNull(correction);
        assertEquals(StructuredReflectionLedger.CORRECTION, correction.record().kind);
        TruthMaintenanceLayer.State state = truth.truthOf("topic:灯台");
        assertTrue("retracted evidence is no longer asserted",
                state == null || TruthMaintenanceLayer.UNRESOLVED.equals(state.status));
    }

    @Test public void evidenceAgainstContestsDerivedStateAndDeletionPurgesRecordAndDerivedCopy() {
        var p = new Phase16TestSupport.MemoryPersistence();
        TruthMaintenanceLayer truth = new TruthMaintenanceLayer();
        truth.ingest(claimEv("ev1", "灯台", "開いた", NOW - 2000));
        truth.ingest(claimEv("ev2", "灯台", "閉まっていた", NOW - 1000));
        var in = new ReflectionIntegration.Input(NOW, "灯台は内側から開いた")
                .kind(StructuredReflectionLedger.INFERENCE).target("結論:灯台")
                .forEvidence("ev1").againstEvidence("ev2").sources("entry:5", "entry:6").markSpoken(true);
        ReflectionTiming timing = new ReflectionTiming();
        var out = ReflectionIntegration.reflect(p, in, truth, null, null, null, null, timing);
        assertNotNull(out);
        assertEquals("contested", out.record().status);
        assertTrue("confidence bounded on contested claim", out.record().confidence <= 0.49);
        assertTrue(out.record().truthStatus.startsWith("contested"));
        assertEquals(1, StructuredReflectionLedger.live(p, NOW).size());
        assertEquals(1, UnifiedMemoryLedger.liveDerived(p, NOW).size());

        // Deletion of a source removes the reflection and its derived memory record; new grounded reflection is refused.
        UnifiedMemoryLedger.onEntryDeleted(p, 5, "灯台の記憶", NOW + 10);
        StructuredReflectionLedger.onSourceDeleted(p, "entry:5", "灯台の記憶", NOW + 10);
        assertEquals(0, StructuredReflectionLedger.live(p, NOW + 20).size());
        assertEquals(0, UnifiedMemoryLedger.liveDerived(p, NOW + 20).size());
        assertNull(ReflectionIntegration.reflect(p, new ReflectionIntegration.Input(NOW + 30, "再作成")
                .kind("inference").forEvidence("ev1").sources("entry:5"), truth, null, null, null, null, timing));
        // Deleted claim text cannot be re-created under another source.
        assertNull(ReflectionIntegration.reflect(p, new ReflectionIntegration.Input(NOW + 31, "灯台の記憶")
                .kind("inference").forEvidence("ev1").sources("entry:6"), truth, null, null, null, null, timing));
        // Work deletion removes records bound to the work.
        var other = ReflectionIntegration.reflect(p, new ReflectionIntegration.Input(NOW + 32, "別作品の結論")
                .kind("inference").forEvidence("ev1").sources("entry:9").work("workB").target("結論:別"),
                truth, null, null, null, null, new ReflectionTiming());
        assertNotNull(other);
        StructuredReflectionLedger.onWorkDeleted(p, "workB", "作品B", NOW + 40);
        assertTrue(StructuredReflectionLedger.live(p, NOW + 50).stream().noneMatch(r -> "workB".equals(r.workKey)));
    }

    @Test public void timingBlocksBusyUserSpeakingTenseAndPowerSave() {
        var p = new Phase16TestSupport.MemoryPersistence();
        for (String[] flags : new String[][]{{"busy"}, {"user"}, {"tense"}, {"power"}}) {
            ReflectionIntegration.Input in = new ReflectionIntegration.Input(NOW, "確認 " + flags[0])
                    .kind("hypothesis").sources("entry:1");
            switch (flags[0]) {
                case "busy" -> in.timing(true, false, false, false, false, false, false);
                case "user" -> in.timing(false, false, false, true, false, false, false);
                case "tense" -> in.timing(false, false, false, false, false, true, false);
                case "power" -> in.timing(false, false, false, false, false, false, true);
                default -> { }
            }
            var out = ReflectionIntegration.reflect(p, in, null, null, null, null, null, new ReflectionTiming());
            assertNotNull(out);
            assertFalse(flags[0], out.speakEligible());
            assertFalse(flags[0], out.timingBlockReason().isEmpty());
        }
        // No failures in persistence: corrupt JSON falls back to an empty ledger.
        p.write(StructuredReflectionLedger.KEY, "{broken");
        assertTrue(StructuredReflectionLedger.live(p, NOW).isEmpty());
    }
}
