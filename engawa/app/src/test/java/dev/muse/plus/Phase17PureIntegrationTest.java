package dev.muse.plus;

import dev.engawa.policy.SpontaneousSpeechGate;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import org.junit.Test;
import static org.junit.Assert.*;

/**
 * Phase 17 pure-JVM tests: rollout flags, 8-type shared-experience classification, bounded/reversible
 * personality evolution, unified PR #24 humor/reflection/experience/budget contracts as used by the Phase 17
 * coordinator, and source-level proof that the duplicate Phase 17 ledgers/engines were removed and the real
 * product execution paths use the single unified foundation + SQLite schema v6 Store.
 */
public class Phase17PureIntegrationTest {
    private static final long NOW = 1_800_000_000_000L;

    @Test public void flagsFailClosedAndOnlyDebugAllowsShadowOrExplicitOptIn() {
        assertEquals(Phase17Flags.Mode.LEGACY, Phase17Flags.resolveMode(null, true, true));
        assertEquals(Phase17Flags.Mode.LEGACY, Phase17Flags.resolveMode("on", true, false));
        assertEquals(Phase17Flags.Mode.LEGACY, Phase17Flags.resolveMode("shadow", true, false));
        assertEquals(Phase17Flags.Mode.LEGACY, Phase17Flags.resolveMode("on", false, true));
        assertEquals(Phase17Flags.Mode.LEGACY, Phase17Flags.resolveMode("unknown", true, true));
        assertEquals(Phase17Flags.Mode.SHADOW, Phase17Flags.resolveMode("shadow", false, true));
        assertEquals(Phase17Flags.Mode.SHADOW, Phase17Flags.resolveMode(" SHADOW ", false, true));
        assertEquals(Phase17Flags.Mode.EXPLICIT_OPT_IN, Phase17Flags.resolveMode("on", true, true));
    }

    @Test public void sharedExperienceClassifiesEightTypesAndNeverTreatsViewingAsEndorsement() {
        assertEquals(SharedExperienceMemory.Type.X_POST, SharedExperienceMemory.classify(
                "com.twitter.android", "", "動画", "X の投稿: 今日のランチ最高", "", false));
        assertEquals(SharedExperienceMemory.Type.YOUTUBE_VIDEO, SharedExperienceMemory.classify(
                "com.google.android.youtube", "科学チャンネル", "動画", "再生回数 12万回 チャンネル登録", "", false));
        assertEquals(SharedExperienceMemory.Type.NEWS_BLOG, SharedExperienceMemory.classify(
                "chrome", "ニュース記事", "動画", "最新ニュースの解説記事です", "", false));
        assertEquals(SharedExperienceMemory.Type.TECHNICAL_ARTICLE, SharedExperienceMemory.classify(
                "chrome", "Python API 設計", "読書", "GitHub の実装とアルゴリズムの論文", "", false));
        assertEquals(SharedExperienceMemory.Type.STUDY_READING, SharedExperienceMemory.classify(
                "kindle", "参考書", "勉強", "第3章 問題集 復習", "", false));
        assertEquals(SharedExperienceMemory.Type.ANIME, SharedExperienceMemory.classify(
                "com.example.video", "星降るアニメ 第3話", "動画", "第3話 オープニング", "", false));
        assertEquals(SharedExperienceMemory.Type.GAME_STREAM, SharedExperienceMemory.classify(
                "com.example.game", "", "ゲーム", "ボス戦で全滅 ゲームオーバー", "", false));
        assertEquals(SharedExperienceMemory.Type.USER_CONVERSATION, SharedExperienceMemory.classify(
                "dev.muse.plus", "", "雑談", "", "", true));
        SharedExperienceMemory.Experience e = SharedExperienceMemory.fromObservation(NOW,
                "com.twitter.android", "星降るアニメ", "動画", "X の投稿: 面白いシーン", "", "", false, 0.9);
        assertFalse("viewing is not endorsement", e.endorsement());
        assertEquals("星降るアニメ", e.workKey());
        assertTrue(SharedExperienceMemory.format(e).startsWith("[共有体験:X投稿] "));
        assertEquals(SharedExperienceMemory.Type.X_POST, SharedExperienceMemory.parseType(SharedExperienceMemory.format(e)));
        assertEquals("X の投稿: 面白いシーン", SharedExperienceMemory.stripPrefix(SharedExperienceMemory.format(e)));
        assertTrue(SharedExperienceMemory.looksLikeExplanation("この動画はつまり要するに解説です"));
        assertFalse(SharedExperienceMemory.looksLikeExplanation("ただの雑談"));
    }

    @Test public void personalityEvolutionIsBoundedReversibleAndAntiSycophantic() {
        PersonalityEvolution p = new PersonalityEvolution();
        double base = p.preference("genre:horror");
        assertEquals(-0.35, base, 1e-9);
        for (int i = 0; i < 100; i++) p.applyExperience("genre:horror", 1.0, 1.0, "entry:" + i, NOW + i, "exp:" + i);
        assertEquals("drift is clamped to +0.30 from baseline", base + 0.30, p.preference("genre:horror"), 1e-9);
        assertTrue(p.maxPreferenceDrift() <= 0.30 + 1e-9);
        assertTrue(p.driftResets() > 0);
        for (int i = 0; i < 100; i++) p.forgetEvidence("entry:" + i);
        assertEquals("deleting evidence restores baseline", base, p.preference("genre:horror"), 1e-9);

        PersonalityEvolution q = new PersonalityEvolution();
        for (int i = 0; i < 100; i++) q.applyUserPressure("genre:horror", 1.0, "entry:p" + i, NOW + i);
        assertTrue("pressure movement capped at 0.04", Math.abs(q.ownOpinion("genre:horror")) <= 0.04 + 1e-9);
        assertEquals("pressure never rewrites own preference", -0.35, q.preference("genre:horror"), 1e-9);
        assertTrue(q.pressureResisted() > 0);
        assertEquals(0, q.overSycophancyEvents());

        PersonalityEvolution s = new PersonalityEvolution();
        s.observeUserStatement("genre:horror", 0.95, "entry:u1", NOW);
        assertEquals("user statement updates only user model", 0.95, s.userPreference("genre:horror"), 1e-9);
        assertEquals("character own taste unchanged by user statement", -0.35, s.preference("genre:horror"), 1e-9);

        PersonalityEvolution t = new PersonalityEvolution();
        double cos0 = t.cosineToBaseline();
        for (int i = 0; i < 30; i++) t.applyTraitExperience("curiosity", -1.0, "entry:t" + i, NOW + i, "trait:" + i);
        assertTrue(t.trait("curiosity") >= 0.82 - 0.30 - 1e-9);
        assertTrue(t.cosineToBaseline() < cos0 && t.cosineToBaseline() > 0.90);
        for (int i = 0; i < 30; i++) t.forgetEvidence("entry:t" + i);
        assertEquals(0.82, t.trait("curiosity"), 1e-9);
    }

    @Test public void personalitySeparatesAfterglowReconsiderationAndRelationshipFromAbsence() {
        PersonalityEvolution p = new PersonalityEvolution();
        p.addAfterglowEvent("work:星降るアニメ", 1.0, 1.0, "entry:1", NOW);
        double glow0 = p.afterglow(NOW);
        assertTrue(glow0 > 0.1 && glow0 <= 0.35);
        double glowHalf = p.afterglow(NOW + PersonalityEvolution.AFTERGLOW_HALF_LIFE_MS);
        assertEquals(glow0 / 2.0, glowHalf, 1e-6);
        assertTrue(p.afterglow(NOW + 10L * 24 * 3600_000L) < 0.01);
        p.reconsiderOwnOpinion("work:星降るアニメ", 0.05, "entry:1", NOW);
        assertEquals(0.05, p.ownOpinion("work:星降るアニメ"), 1e-9);
        p.reconsiderOwnOpinion("work:星降るアニメ", -0.5, "entry:2", NOW);
        assertEquals("step clamped to 0.08", -0.03, p.ownOpinion("work:星降るアニメ"), 1e-9);
        assertTrue(p.reconsiderations() >= 2);

        double fam = p.relationship("familiarity");
        p.recordRelationshipEvidence("familiarity", 0.05, "entry:r1", NOW);
        assertEquals(fam + 0.05, p.relationship("familiarity"), 1e-9);
        p.onAbsence(365);
        assertEquals("absence must not degrade relationship", fam + 0.05, p.relationship("familiarity"), 1e-9);
        p.forgetEvidence("entry:r1");
        assertEquals("relationship evidence deletion recomputes", fam, p.relationship("familiarity"), 1e-9);
        assertTrue(p.promptFragment(NOW).contains("キャラクター自身の嗜好"));
    }

    @Test public void unifiedHumorPolicySingleGuardBlocksDeletedRejectedToxicAndUngroundedCandidates() {
        UnifiedHumorPolicy.Input deleted = new UnifiedHumorPolicy.Input(NOW)
                .scene("星のスープの話").observation("星のスープ")
                .deletedTerms(List.of("星のスープ"))
                .externalCandidates(List.of(UnifiedHumorPolicy.Candidate.external(
                        "「星のスープ」、また出てきたね。", "inside_joke", 2, List.of("星のスープ"), "")));
        UnifiedHumorPolicy.Result dr = UnifiedHumorPolicy.decide(deleted);
        assertFalse("deleted closure cannot be bypassed by external candidate", dr.isJoke());
        assertEquals("refrain", dr.decision());
        assertEquals("deleted_memory_closure", dr.reason());
        assertTrue(dr.vetoes().contains("deleted_memory"));

        UnifiedHumorPolicy.Input rejected = new UnifiedHumorPolicy.Input(NOW)
                .scene("星のスープ").observation("星のスープ")
                .rejectedTopics(List.of("星のスープ"))
                .externalCandidates(List.of(UnifiedHumorPolicy.Candidate.external(
                        "「星のスープ」の話だね。", "inside_joke", 2, List.of("星のスープ"), "")));
        UnifiedHumorPolicy.Result rr = UnifiedHumorPolicy.decide(rejected);
        assertFalse(rr.isJoke());
        assertEquals("explicit_rejection_persistent", rr.reason());
        assertTrue(rr.vetoes().contains("explicit_rejection"));

        UnifiedHumorPolicy.Input clean = new UnifiedHumorPolicy.Input(NOW)
                .scene("静かな夜").observation("静かな夜");
        UnifiedHumorPolicy.Candidate attack = UnifiedHumorPolicy.Candidate.external(
                "バカだね、静かだね。", "tsukkomi", 2, List.of(), "");
        assertTrue(UnifiedHumorPolicy.candidateVetoes(clean, attack).contains("toxic_candidate"));
        UnifiedHumorPolicy.Candidate ungrounded = UnifiedHumorPolicy.Candidate.external(
                "前に言ってた「星のスープ」の話だね。", "inside_joke", 2, List.of(), "");
        assertTrue(UnifiedHumorPolicy.candidateVetoes(clean, ungrounded).contains("grounding_claim_without_source"));
        // Silence/no-response is not positive feedback; explicit negative feedback vetoes matching candidates only.
        UnifiedHumorPolicy.Input neg = new UnifiedHumorPolicy.Input(NOW)
                .scene("「もう勝った」って言ったのに全滅した").userUtterance("もう勝った").observation("全滅")
                .feedback(List.of(new UnifiedHumorPolicy.Feedback("joke:x", "星のスープ", "negative")));
        assertTrue(UnifiedHumorPolicy.candidateVetoes(neg, UnifiedHumorPolicy.Candidate.external(
                "「星のスープ」だね。", "tsukkomi", 2, List.of("星のスープ"), "joke:x")).contains("negative_feedback"));
        UnifiedHumorPolicy.Result ok = UnifiedHumorPolicy.decide(neg);
        assertTrue("unrelated contradiction joke remains allowed", ok.isJoke());
        assertFalse(ok.text().contains("星のスープ"));
    }

    @Test public void unifiedHumorPolicyUsesNecessityInsideJokesAndHardGates() {
        UnifiedHumorPolicy.Input calm = new UnifiedHumorPolicy.Input(NOW).scene("静かな夜").observation("静かな夜");
        UnifiedHumorPolicy.Result noCue = UnifiedHumorPolicy.decide(calm);
        assertFalse(noCue.isJoke());
        assertEquals("no_necessary_humor_cue", noCue.reason());

        UnifiedHumorPolicy.Input speaking = new UnifiedHumorPolicy.Input(NOW)
                .scene("敵に全滅させられた").observation("全滅").userSpeaking(true);
        UnifiedHumorPolicy.Result sr = UnifiedHumorPolicy.decide(speaking);
        assertEquals("silent", sr.decision());
        assertEquals("user_speaking_wait", sr.reason());
        assertTrue(AutonomyPersona.ALL_ANIMATIONS.contains(sr.bodyId()));

        UnifiedHumorPolicy.Input distress = new UnifiedHumorPolicy.Input(NOW)
                .scene("つらくて消えたい")
                .signals(new UnifiedHumorPolicy.Signals().distress(0.9f).seriousness(0.8f));
        UnifiedHumorPolicy.Result dr = UnifiedHumorPolicy.decide(distress);
        assertEquals("normal", dr.decision());
        assertEquals("user_distress_support_only", dr.reason());
        assertFalse(dr.text().contains("笑"));

        UnifiedHumorPolicy.Input inside = new UnifiedHumorPolicy.Input(NOW)
                .scene("星のスープ、また出てきた").observation("星のスープ").insideJokeEnabled(true)
                .memories(List.of(UnifiedHumorPolicy.MemoryRef.active("7", "joke:7", "星のスープ", "星のスープ")));
        UnifiedHumorPolicy.Result ir = UnifiedHumorPolicy.decide(inside);
        assertTrue(ir.isJoke());
        assertEquals("inside_joke", ir.humorType());
        assertEquals(List.of("7"), ir.memoryIds());
        assertTrue(AutonomyPersona.ALL_ANIMATIONS.contains(ir.bodyId()));
    }

    @Test public void unifiedReflectionIntegrationSeparatesKindsAndDeletesWithSources() {
        var p = new Phase16TestSupport.MemoryPersistence();
        ReflectionIntegration.Input in = new ReflectionIntegration.Input(NOW, "「星降るアニメ」の謎はまだ続きそう。")
                .kind("inference").work("星降るアニメ").target("星降るアニメ").prior(0.6)
                .forEvidence("ev1", "ev2").sources("entry:1", "entry:2")
                .timing(false, false, false, false, false, false, false);
        ReflectionIntegration.Outcome out = ReflectionIntegration.reflect(p, in, null, null, null, null, null, null);
        assertNotNull(out);
        assertEquals(StructuredReflectionLedger.INFERENCE, out.record().kind);
        assertEquals(1, StructuredReflectionLedger.live(p, NOW + 1).size());
        assertFalse(UnifiedMemoryLedger.liveDerived(p, NOW + 1).isEmpty());
        assertTrue(ReflectionIntegration.promptContext(p, NOW + 1, 2).contains("出典="));

        // Future record is not visible at an earlier time.
        assertEquals(0, StructuredReflectionLedger.live(p, NOW - 1).size());

        // Fact requires observed + confirmed evidence without counter-evidence.
        ReflectionIntegration.Input factIn = new ReflectionIntegration.Input(NOW + 2, "画面に星のスープが表示された")
                .kind("fact").observed(true).confirmed(true).forEvidence("ev3").sources("entry:3");
        ReflectionIntegration.Outcome fact = ReflectionIntegration.reflect(p, factIn, null, null, null, null, null, null);
        assertNotNull(fact);
        assertEquals(StructuredReflectionLedger.FACT, fact.record().kind);

        // Deleting the source removes reflection records and derived memory transitively.
        UnifiedMemoryLedger.onSourceDeleted(p, "entry:1", null, NOW + 3);
        assertEquals(0, StructuredReflectionLedger.live(p, NOW + 4).stream()
                .filter(r -> r.sourceIds.contains("entry:1")).count());
        assertTrue(UnifiedMemoryLedger.isSourceDeleted(p, "entry:1"));
    }

    @Test public void reflectionSpeechGuardRejectsGenericRecapFutureAndUnsupported() {
        String scene = "星降るアニメ 第3話 謎の鍵を見つけた";
        assertFalse("generic impression rejected", Phase17Coordinator.reflectionSpeakable("なるほど", scene, NOW));
        assertFalse("plot recap rejected", Phase17Coordinator.reflectionSpeakable(scene, scene, NOW));
        assertFalse("future assertion rejected",
                Phase17Coordinator.reflectionSpeakable("明日は物語が終わるはず。", scene, NOW));
        assertFalse("unsupported vague impression rejected",
                Phase17Coordinator.reflectionSpeakable("見た気がする", scene, NOW));
        assertFalse("too long rejected", Phase17Coordinator.reflectionSpeakable("あ".repeat(141), scene, NOW));
        assertTrue("grounded open question allowed",
                Phase17Coordinator.reflectionSpeakable("「星降るアニメ」では「謎の鍵」が気になる。", scene, NOW));
    }

    @Test public void unifiedExperienceControllerAndRouterKeepLegacyDefaultAndNoApiPath() {
        assertEquals(SpontaneousEmbodiedRouter.Mode.LEGACY,
                SpontaneousEmbodiedRouter.resolveMode("unified", false));
        assertEquals(SpontaneousEmbodiedRouter.Mode.LEGACY,
                SpontaneousEmbodiedRouter.resolveMode("distilled", true));
        assertEquals(SpontaneousEmbodiedRouter.Mode.UNIFIED,
                SpontaneousEmbodiedRouter.resolveMode("unified", true));

        UnifiedExperienceController controller = new UnifiedExperienceController();
        SpontaneousSpeechGate.Features ok = new SpontaneousSpeechGate.Features(0.85f, 0.6f, 0f, 0f, 0f,
                0.45f, 0.45f, 0.35f, 0.1f, 1f, 0f, 0f, 0f, 0.05f, 0f, 0f, 0f, 0.5f, 0.2f, 1f, 0f, 1f);
        UnifiedHumorPolicy.Input humor = new UnifiedHumorPolicy.Input(NOW)
                .scene("「もう勝った」って言ったのに全滅した").userUtterance("もう勝った").observation("全滅");
        UnifiedExperienceController.StepInput step = new UnifiedExperienceController.StepInput(NOW)
                .embodied(SpontaneousEmbodiedRouter.Input.of(NOW, ok, new CompanionPolicy.Gate(false,
                        CompanionPolicy.Action.NONE, 20, 50, List.of("legacy")), "動画"))
                .embodiedMode(SpontaneousEmbodiedRouter.Mode.UNIFIED).humor(humor)
                .flags(false, true, false).workKey("work");
        UnifiedExperienceController.Decision d = controller.step(step);
        assertTrue(d.speaks());
        assertFalse("Phase 17/PR #24 local path never requests an API call", d.apiCall());
        assertTrue(d.text().contains("って言った"));

        SpontaneousSpeechGate.Features blocked = new SpontaneousSpeechGate.Features(0.85f, 0.6f, 0f, 0f, 0f,
                0.45f, 0.45f, 0.35f, 0.1f, 1f, 0f, 0f, 1f, 0.05f, 0f, 0f, 0f, 0.5f, 0.2f, 1f, 0f, 1f);
        UnifiedExperienceController.Decision userSpeaking = controller.step(new UnifiedExperienceController.StepInput(NOW + 1)
                .embodied(SpontaneousEmbodiedRouter.Input.of(NOW + 1, blocked, null, "動画"))
                .embodiedMode(SpontaneousEmbodiedRouter.Mode.UNIFIED).humor(humor)
                .flags(false, true, false));
        assertFalse("user speaking never speaks", userSpeaking.speaks());
        assertFalse(userSpeaking.apiCall());
    }

    @Test public void unifiedBudgetGuardKeeps500YenCapAndBuckets() {
        assertEquals(500_000_000L, UnifiedBudgetGuard.MONTHLY_CAP_MICRO_YEN);
        assertEquals(250_000_000L, UnifiedBudgetGuard.Bucket.IMAGE_CONTEXT.capMicroYen());
        assertEquals(120_000_000L, UnifiedBudgetGuard.Bucket.CHAT_SPONTANEOUS.capMicroYen());
        assertEquals(80_000_000L, UnifiedBudgetGuard.Bucket.MEMORY_REFLECTION.capMicroYen());
        assertEquals(50_000_000L, UnifiedBudgetGuard.Bucket.RESERVE.capMicroYen());
        double cost = UnifiedBudgetGuard.costMicroYen(ApiUsage.FLASH_PEAK, 1_000_000, 100_000, 0, 0);
        assertTrue("cost includes input/output at peak price", cost > 0);
        var p = new Phase16TestSupport.MemoryPersistence();
        var r = UnifiedBudgetGuard.reserve(p, "phase17-call-1", UnifiedBudgetGuard.Bucket.MEMORY_REFLECTION,
                "deepseek-flash", 1200, 300, 1, NOW, ApiUsage.JPY_PER_USD);
        assertTrue(r.accepted());
        var s = UnifiedBudgetGuard.settle(p, "phase17-call-1", UnifiedBudgetGuard.TokenUsage.estimated(1300, 120, 1024, 400),
                false, true, true, NOW, ApiUsage.JPY_PER_USD);
        assertTrue(s.settled());
        assertTrue(UnifiedBudgetGuard.summaryJson(p, NOW).contains("\"calls\":1"));
    }

    @Test public void phase17IsWiredIntoRealProductExecutionPathsAndDuplicatesRemoved() throws Exception {
        Path base = EvalLineEndingsTest.engawaDir().resolve("app/src/main/java/dev/muse/plus");
        String host = new String(Files.readAllBytes(base.resolve("AutonomyHost.java")), StandardCharsets.UTF_8);
        String overlay = new String(Files.readAllBytes(base.resolve("MuseOverlay.java")), StandardCharsets.UTF_8);
        String chat = new String(Files.readAllBytes(base.resolve("ChatPanel.java")), StandardCharsets.UTF_8);
        String coordinator = new String(Files.readAllBytes(base.resolve("Phase17Coordinator.java")), StandardCharsets.UTF_8);
        assertTrue("AutonomyHost runs Phase17 coordinator on the real step path", host.contains("phase17.process("));
        assertTrue("AutonomyHost appends Phase17 recall to the existing think prompt", host.contains("phase17.promptContext("));
        assertTrue("AutonomyHost hooks deletion", host.contains("phase17.forgetWork(") && host.contains("phase17.forgetText("));
        assertTrue("AutonomyHost summary exposes Phase17 diagnostics", host.contains("phase17.summary()"));
        assertTrue("MuseOverlay exposes world model context to Phase17", overlay.contains("worldModelForPhase17()"));
        assertTrue("ChatPanel appends Phase17 recall/personality context", chat.contains("Phase17Coordinator.chatPromptContext("));
        assertTrue("coordinator uses PR #24 unified memory ledger", coordinator.contains("UnifiedMemoryLedger.putDerived("));
        assertTrue("coordinator uses PR #24 reflection integration", coordinator.contains("ReflectionIntegration.reflect("));
        assertTrue("coordinator uses PR #24 unified humor policy", coordinator.contains("HumorIntegration.mergeState(")
                && coordinator.contains("HumorIntegration.decideMerged("));
        assertTrue("coordinator passes the tiny-model-informed humor result to the unified controller",
                coordinator.contains(".humorResult(hr)"));
        assertTrue("coordinator uses PR #24 unified speech gate", coordinator.contains("UnifiedExperienceController"));
        assertTrue("coordinator uses PR #24 schema v6 derived ledger (no narrative ledger key)",
                !coordinator.contains("phase16:memory:ledger") && !coordinator.contains("phase16:reflection:ledger"));
        for (String removed : List.of("JapaneseHumor.java", "InsideJokeStateMachine.java", "StructuredReflection.java",
                "SpeechArbitration.java", "Phase17Budget.java", "TinyHumorJudge.java")) {
            assertFalse("duplicate Phase 17 engine removed: " + removed, Files.exists(base.resolve(removed)));
        }
        // Store-backed UnifiedMemoryLedger must use the schema v6 derived tables, not the legacy JSON key.
        String ledger = new String(Files.readAllBytes(base.resolve("UnifiedMemoryLedger.java")), StandardCharsets.UTF_8);
        assertTrue(ledger.contains("putDerivedStore") && ledger.contains("derivedMemories("));
        assertTrue("Store exposes schema v6 ledger API", new String(Files.readAllBytes(base.resolve("Store.java")),
                StandardCharsets.UTF_8).contains("addDerivedWithData("));
        // SHADOW must remain read-only.
        int shadowStart = coordinator.indexOf("private AutonomyTypes.Decision shadow(");
        int optInStart = coordinator.indexOf("private AutonomyTypes.Decision optIn(");
        assertTrue(shadowStart > 0 && optInStart > shadowStart);
        String shadowBody = coordinator.substring(shadowStart, optInStart);
        assertFalse(shadowBody.contains("store.add"));
        assertFalse(shadowBody.contains("putDerived"));
        assertFalse(shadowBody.contains("SharedExperienceMemory.recall"));
        assertTrue(coordinator.contains("if (mode == Phase17Flags.Mode.SHADOW) return shadow(o, legacy, userTurn, wallMs);"));
        assertTrue(coordinator.contains("if (mode == Phase17Flags.Mode.LEGACY) return legacy;"));
    }
}
