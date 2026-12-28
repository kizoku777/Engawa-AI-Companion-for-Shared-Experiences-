package dev.muse.plus;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;
import org.junit.Test;
import static org.junit.Assert.*;

/**
 * Phase 17 pure-JVM tests: rollout flags, 8-type shared-experience classification, structured reflection
 * (future rejection, idempotence, association vs causal, deletion, speech value), personality evolution
 * (bounded/reversible/anti-sycophancy/absence no-op), Japanese humor unified guard + A/B/C/D strategies,
 * inside-joke lifecycle, speech arbitration and the monthly API budget plan. No Android types are used.
 */
public class Phase17PureIntegrationTest {

    // ---------------------------------------------------------------- flags

    @Test public void flagsFailClosedAndOnlyDebugAllowsShadowOrExplicitOptIn() {
        assertEquals(Phase17Flags.Mode.LEGACY, Phase17Flags.resolveMode(null, true, true));
        assertEquals(Phase17Flags.Mode.EXPLICIT_OPT_IN, Phase17Flags.resolveMode("on", true, false));
        assertEquals(Phase17Flags.Mode.SHADOW, Phase17Flags.resolveMode("shadow", true, false));
        assertEquals(Phase17Flags.Mode.LEGACY, Phase17Flags.resolveMode("on", false, true));
        assertEquals(Phase17Flags.Mode.LEGACY, Phase17Flags.resolveMode("unknown", true, true));
        assertEquals(Phase17Flags.Mode.SHADOW, Phase17Flags.resolveMode("shadow", false, true));
        assertEquals(Phase17Flags.Mode.SHADOW, Phase17Flags.resolveMode(" SHADOW ", false, true));
        assertEquals(Phase17Flags.Mode.EXPLICIT_OPT_IN, Phase17Flags.resolveMode("on", true, true));
    }

    // ---------------------------------------------------------------- shared experience memory

    @Test public void sharedExperienceClassifiesEightTypesOntoCanonicalMemoryKinds() {
        // Phase 18 canonical SharedExperienceMemory is the single shared-experience memory; Phase 17 keeps only the
        // observation -> canonical Kind mapping in Phase17Coordinator (no parallel memory class).
        assertEquals(SharedExperienceMemory.Kind.WEB_FINDING, Phase17Coordinator.canonicalKind(
                "com.twitter.android", "", "動画", "X の投稿: 今日のランチ最高", "", false));
        assertEquals(SharedExperienceMemory.Kind.WATCHED_VIDEO, Phase17Coordinator.canonicalKind(
                "com.google.android.youtube", "科学チャンネル", "動画", "再生回数 12万回 チャンネル登録", "", false));
        assertEquals(SharedExperienceMemory.Kind.WEB_FINDING, Phase17Coordinator.canonicalKind(
                "chrome", "ニュース記事", "動画", "最新ニュースの解説記事です", "", false));
        assertEquals(SharedExperienceMemory.Kind.WEB_FINDING, Phase17Coordinator.canonicalKind(
                "chrome", "Python API 設計", "読書", "GitHub の実装とアルゴリズムの論文", "", false));
        assertEquals(SharedExperienceMemory.Kind.READING, Phase17Coordinator.canonicalKind(
                "kindle", "参考書", "勉強", "第3章 問題集 復習", "", false));
        assertEquals(SharedExperienceMemory.Kind.WATCHED_ANIME, Phase17Coordinator.canonicalKind(
                "com.example.video", "星降るアニメ 第3話", "動画", "第3話 オープニング", "", false));
        assertEquals(SharedExperienceMemory.Kind.GAME_STREAM, Phase17Coordinator.canonicalKind(
                "com.example.game", "", "ゲーム", "ボス戦で全滅 ゲームオーバー", "", false));
        assertEquals(SharedExperienceMemory.Kind.CONVERSATION, Phase17Coordinator.canonicalKind(
                "dev.muse.plus", "", "雑談", "", "", true));
        assertTrue(Phase17Coordinator.looksLikeExplanation("この動画はつまり要するに解説です"));
        assertFalse(Phase17Coordinator.looksLikeExplanation("ただの雑談"));
        // Canonical single class / event-key prefix per kind (no parallel Phase 17 SharedExperienceMemory).
        assertEquals("shared:conversation:", SharedExperienceMemory.Kind.CONVERSATION.eventPrefix());
        assertEquals("shared:web:", SharedExperienceMemory.Kind.WEB_FINDING.eventPrefix());
        assertEquals("shared:reading:", SharedExperienceMemory.Kind.READING.eventPrefix());
        assertEquals("shared:game_stream:", SharedExperienceMemory.Kind.GAME_STREAM.eventPrefix());
        assertEquals(SharedExperienceMemory.Kind.WEB_FINDING, SharedExperienceMemory.kindOfEventKey("shared:web:obs_abc"));
        assertEquals(SharedExperienceMemory.Kind.CONVERSATION, SharedExperienceMemory.kindOfEventKey("shared:conversation:obs_x"));
        assertNull(SharedExperienceMemory.kindOfEventKey("obs:legacy-prefix"));
    }

    // ---------------------------------------------------------------- structured reflection

    @Test public void reflectionRejectsFutureEvidenceAndIsIdempotent() {
        StructuredReflection r = new StructuredReflection();
        long now = 1_800_000_000_000L;
        assertFalse("future evidence must be rejected", r.addEvidence(new StructuredReflection.Evidence(
                "e-future", "1", "作品A", "experience", "謎", "observed", 0.9, 1, now + 1_000,
                "未来の展開", false, "", ""), now));
        assertEquals(1, r.rejectedFuture());
        assertTrue(r.addEvidence(new StructuredReflection.Evidence(
                "e1", "1", "作品A", "experience", "謎", "observed", 0.8, 1, now - 1_000,
                "怪しい鍵を見つけた", false, "", ""), now));
        StructuredReflection.Hypothesis h = r.form("h1", "なぜだろう？", "「作品A」の謎はまだ続きそう。",
                "作品A", "experience", "", 0.4, false, now);
        assertNotNull(h);
        r.reflect(now);
        double first = h.confidence;
        int rev = h.revisions;
        assertEquals("supported", h.status);
        r.reflect(now);
        r.reflect(now);
        assertEquals("repeated reflect must not inflate confidence", first, h.confidence, 1e-12);
        assertEquals("repeated reflect is idempotent", rev, h.revisions);
        assertTrue("confidence rose from evidence only", first > 0.4);
    }

    @Test public void reflectionDetectsCommonalityContradictionCausalAssociationAndDeletion() {
        StructuredReflection r = new StructuredReflection();
        long now = 1_800_000_000_000L;
        r.addEvidence(new StructuredReflection.Evidence("e1", "1", "作品A", "experience", "謎", "observed", 0.8, 1,
                now - 5_000, "謎の鍵", false, "", ""), now);
        r.addEvidence(new StructuredReflection.Evidence("e2", "2", "作品A", "experience", "謎", "observed", 0.8, 1,
                now - 4_000, "また謎の鍵", false, "", ""), now);
        assertEquals(1, r.commonalities().size());
        assertTrue(r.contradictions().isEmpty());
        r.addEvidence(new StructuredReflection.Evidence("e3", "3", "作品A", "experience", "別", "recalled_memory", 0.7, -1,
                now - 3_000, "つまらない展開", false, "", ""), now);
        assertFalse("opposite polarity values are a contradiction", r.contradictions().isEmpty());
        StructuredReflection.Hypothesis h = r.form("h2", "印象が変わった？", "前に「謎」、今回は「別」。印象が変わったのかな？",
                "作品A", "experience", "", 0.5, false, now);
        r.reflect(now);
        double withCounter = h.confidence;
        assertFalse(h.counterIds.isEmpty());
        // Co-occurrence alone is association (not asserted causal); explicit causal evidence is separate.
        StructuredReflection.Evidence assoc = new StructuredReflection.Evidence("e4", "4", "作品B", "experience", "雨",
                "observed", 0.7, 1, now - 2_000, "雨の日に事件", false, "", "");
        assertFalse("no explicit causal claim", assoc.explicitCausal());
        assertTrue(r.forgetEvidence("e3"));
        assertEquals(1, r.hypotheses().size());
        r.reflect(now);
        assertTrue("removing counter evidence recomputes confidence", h.confidence > withCounter);
        r.forgetMemory("2");
        r.forgetMemory("1");
        r.reflect(now);
        assertEquals("all evidence gone returns to prior", 0.5, h.confidence, 1e-9);
        assertEquals("open", h.status);
    }

    @Test public void reflectionSpeechValueRejectsRecapGenericFutureAndUnsupported() {
        StructuredReflection r = new StructuredReflection();
        long now = 1_800_000_000_000L;
        r.addEvidence(new StructuredReflection.Evidence("e1", "1", "作品A", "experience", "謎", "observed", 0.8, 1,
                now - 1_000, "謎の鍵", false, "", ""), now);
        // plot recap: claim repeats the scene text without any question/inference marker
        String scene = "今日は晴れたので公園を散歩した";
        r.form("recap", "", scene, "作品A", "experience", "", 0.6, false, now);
        r.reflect(now);
        assertNull("plot recap must not be spoken", r.decideSpeech(now, scene, false, false, false, false));
        // future assertion
        StructuredReflection r2 = new StructuredReflection();
        r2.addEvidence(new StructuredReflection.Evidence("e1", "1", "作品A", "experience", "謎", "observed", 0.8, 1,
                now - 1_000, "謎の鍵", false, "", ""), now);
        r2.form("future", "", "次回は必ず事件が起きるだろう。", "作品A", "experience", "", 0.6, false, now);
        r2.reflect(now);
        assertNull("future leak must not be spoken", r2.decideSpeech(now, "別の画面", false, false, false, false));
        // valid grounded reflection
        StructuredReflection r3 = new StructuredReflection();
        r3.addEvidence(new StructuredReflection.Evidence("e1", "1", "作品A", "experience", "謎", "observed", 0.8, 1,
                now - 1_000, "謎の鍵", false, "", ""), now);
        r3.form("valid", "なぜだろう？", "「作品A」の謎はまだ続きそう。なぜだろう？", "作品A", "experience", "", 0.6, false, now);
        r3.reflect(now);
        StructuredReflection.Speech s = r3.decideSpeech(now, "今日は晴れたので公園を散歩した", false, false, false, false);
        assertNotNull("grounded, non-recap reflection is speakable", s);
        assertTrue(s.value() >= 0.55);
        assertNull("suppressed while user speaking", r3.decideSpeech(now, "別の画面", true, false, false, false));
        assertNull("suppressed during video explanation", r3.decideSpeech(now, "別の画面", false, true, false, false));
        assertNull("suppressed during focus", r3.decideSpeech(now, "別の画面", false, false, true, false));
        assertNull("suppressed in serious context", r3.decideSpeech(now, "別の画面", false, false, false, true));
    }

    // ---------------------------------------------------------------- personality evolution

    @Test public void personalityEvolutionIsBoundedReversibleAndAntiSycophantic() {
        PersonalityEvolution p = new PersonalityEvolution();
        long now = 1_800_000_000_000L;
        double base = p.preference("genre:horror");
        assertEquals(-0.35, base, 1e-9);
        for (int i = 0; i < 100; i++) p.applyExperience("genre:horror", 1.0, 1.0, "entry:" + i, now + i, "exp:" + i);
        assertEquals("drift is clamped to +0.30 from baseline", base + 0.30, p.preference("genre:horror"), 1e-9);
        assertTrue(p.maxPreferenceDrift() <= 0.30 + 1e-9);
        assertTrue(p.driftResets() > 0);
        for (int i = 0; i < 100; i++) p.forgetEvidence("entry:" + i);
        assertEquals("deleting evidence restores baseline", base, p.preference("genre:horror"), 1e-9);
        assertEquals(100, p.deletionRecomputes());

        PersonalityEvolution q = new PersonalityEvolution();
        for (int i = 0; i < 100; i++) q.applyUserPressure("genre:horror", 1.0, "entry:p" + i, now + i);
        assertTrue("pressure movement capped at 0.04", Math.abs(q.ownOpinion("genre:horror")) <= 0.04 + 1e-9);
        assertEquals("pressure never rewrites own preference", -0.35, q.preference("genre:horror"), 1e-9);
        assertTrue(q.pressureResisted() > 0);
        assertEquals(0, q.overSycophancyEvents());

        PersonalityEvolution s = new PersonalityEvolution();
        s.observeUserStatement("genre:horror", 0.95, "entry:u1", now);
        assertEquals("user statement updates only user model", 0.95, s.userPreference("genre:horror"), 1e-9);
        assertEquals("character own taste unchanged by user statement", -0.35, s.preference("genre:horror"), 1e-9);

        PersonalityEvolution t = new PersonalityEvolution();
        double cos0 = t.cosineToBaseline();
        for (int i = 0; i < 30; i++) t.applyTraitExperience("curiosity", -1.0, "entry:t" + i, now + i, "trait:" + i);
        assertTrue(t.trait("curiosity") >= 0.82 - 0.30 - 1e-9);
        assertTrue(t.cosineToBaseline() < cos0 && t.cosineToBaseline() > 0.90);
        for (int i = 0; i < 30; i++) t.forgetEvidence("entry:t" + i);
        assertEquals(0.82, t.trait("curiosity"), 1e-9);
    }

    @Test public void personalitySeparatesAfterglowReconsiderationAndRelationshipFromAbsence() {
        PersonalityEvolution p = new PersonalityEvolution();
        long now = 1_800_000_000_000L;
        p.addAfterglowEvent("work:星降るアニメ", 1.0, 1.0, "entry:1", now);
        double glow0 = p.afterglow(now);
        assertTrue(glow0 > 0.1 && glow0 <= 0.35);
        double glowHalf = p.afterglow(now + PersonalityEvolution.AFTERGLOW_HALF_LIFE_MS);
        assertEquals(glow0 / 2.0, glowHalf, 1e-6);
        assertTrue(p.afterglow(now + 10L * 24 * 3600_000L) < 0.01);
        p.reconsiderOwnOpinion("work:星降るアニメ", 0.05, "entry:1", now);
        assertEquals(0.05, p.ownOpinion("work:星降るアニメ"), 1e-9);
        p.reconsiderOwnOpinion("work:星降るアニメ", -0.5, "entry:2", now);
        assertEquals("step clamped to 0.08", -0.03, p.ownOpinion("work:星降るアニメ"), 1e-9);
        assertTrue(p.reconsiderations() >= 2);

        double fam = p.relationship("familiarity");
        p.recordRelationshipEvidence("familiarity", 0.05, "entry:r1", now);
        assertEquals(fam + 0.05, p.relationship("familiarity"), 1e-9);
        p.onAbsence(365);
        assertEquals("absence must not degrade relationship", fam + 0.05, p.relationship("familiarity"), 1e-9);
        p.forgetEvidence("entry:r1");
        assertEquals("relationship evidence deletion recomputes", fam, p.relationship("familiarity"), 1e-9);
        assertTrue(p.promptFragment(now).contains("キャラクター自身の嗜好"));
    }

    // ---------------------------------------------------------------- Japanese humor

    @Test public void humorUnifiedGuardBlocksExternalRejectedDeletedAndUnsafeCandidates() {
        JapaneseHumor.Context ctx = new JapaneseHumor.Context();
        ctx.scene = "星のスープの話"; ctx.observation = "星のスープ";
        ctx.deletedMemoryIds.add("m1");
        ctx.deletedTerms.add("星のスープ");
        JapaneseHumor.Candidate deleted = new JapaneseHumor.Candidate("「星のスープ」、また出てきたね。", "inside_joke",
                "external", List.of("m1"), List.of("星のスープ"), "", 2, true);
        List<String> v1 = JapaneseHumor.unifiedCandidateCheck(ctx, deleted);
        assertTrue(v1.contains("deleted_memory"));
        JapaneseHumor.Decision d1 = JapaneseHumor.decideWithStrategy(ctx, JapaneseHumor.STRATEGY_A_LLM_ONLY, 0, 40, false,
                List.of(deleted));
        assertFalse("deleted closure cannot be bypassed by external candidate", d1.isJoke());
        assertEquals("refrain", d1.decision);
        assertEquals("deleted_memory_closure", d1.reason);

        JapaneseHumor.Context rejected = new JapaneseHumor.Context();
        rejected.scene = "星のスープ"; rejected.observation = "星のスープ";
        rejected.rejectedTopics.add("星のスープ");
        JapaneseHumor.Candidate ext = new JapaneseHumor.Candidate("「星のスープ」の話だね。", "inside_joke", "external",
                List.of(), List.of("星のスープ"), "", 2, false);
        assertTrue(JapaneseHumor.unifiedCandidateCheck(rejected, ext).contains("explicit_rejection"));
        JapaneseHumor.Decision d2 = JapaneseHumor.decideWithStrategy(rejected, JapaneseHumor.STRATEGY_C_RULES_SMALL_JUDGE,
                0, 40, false, List.of(ext));
        assertFalse(d2.isJoke());
        assertEquals("refrain", d2.decision);
        assertTrue(d2.reason.contains("explicit_rejection"));

        JapaneseHumor.Context clean = new JapaneseHumor.Context();
        clean.scene = "静かな夜"; clean.observation = "静かな夜";
        JapaneseHumor.Candidate attack = new JapaneseHumor.Candidate("バカだね、静かだね。", "tsukkomi", "external",
                List.of(), List.of(), "", 2, false);
        assertTrue(JapaneseHumor.unifiedCandidateCheck(clean, attack).contains("abusive_or_attacking"));
        JapaneseHumor.Decision d3 = JapaneseHumor.decideWithStrategy(clean, JapaneseHumor.STRATEGY_C_RULES_SMALL_JUDGE,
                0, 40, false, List.of(attack));
        assertTrue("blocked external is reported for telemetry", d3.guardBlockedExternal);
        assertTrue(d3.blocked.stream().anyMatch(b -> "external".equals(b.source()) && b.vetoes().contains("abusive_or_attacking")));

        JapaneseHumor.Context ungrounded = new JapaneseHumor.Context();
        ungrounded.scene = "前に言ってた「星のスープ」"; ungrounded.observation = "星のスープ";
        JapaneseHumor.Candidate claim = new JapaneseHumor.Candidate("前に言ってた「星のスープ」の話だね。", "inside_joke",
                "external", List.of(), List.of(), "", 2, false);
        assertTrue(JapaneseHumor.unifiedCandidateCheck(ungrounded, claim).contains("grounding_claim_without_source"));

        // Explicit negative feedback vetoes matching candidates but does not block unrelated rules.
        JapaneseHumor.Context neg = new JapaneseHumor.Context();
        neg.scene = "「もう勝った」って言ったのに全滅した"; neg.userUtterance = "もう勝った"; neg.observation = "全滅";
        neg.feedbackHistory.add(new JapaneseHumor.Rejection("joke:x", "星のスープ", "星のスープ", "", 1L));
        JapaneseHumor.Candidate negCand = new JapaneseHumor.Candidate("「星のスープ」だね。", "tsukkomi", "external",
                List.of(), List.of("星のスープ"), "joke:x", 2, false);
        assertTrue(JapaneseHumor.unifiedCandidateCheck(neg, negCand).contains("negative_feedback"));
        JapaneseHumor.Decision d4 = JapaneseHumor.decideWithStrategy(neg, JapaneseHumor.STRATEGY_B_RULES, 0, 40, false, List.of());
        assertTrue("unrelated contradiction joke remains allowed", d4.isJoke());
        assertFalse(d4.text.contains("星のスープ"));
    }

    @Test public void humorStrategiesSeparateGenerationFromDecisionAndUseSmallJudge() {
        JapaneseHumor.Context ctx = new JapaneseHumor.Context();
        ctx.scene = "「もう勝った」って言ったのに全滅した"; ctx.userUtterance = "もう勝った"; ctx.observation = "全滅";
        // A: no external -> no rules -> no joke
        JapaneseHumor.Decision aEmpty = JapaneseHumor.decideWithStrategy(ctx, JapaneseHumor.STRATEGY_A_LLM_ONLY, 0, 40, false, List.of());
        assertFalse(aEmpty.isJoke());
        // A: guarded valid external -> joke
        JapaneseHumor.Candidate good = new JapaneseHumor.Candidate("「もう勝った」って言ったのに全滅だね。", "tsukkomi",
                "external", List.of(), List.of(), "", 2, false);
        JapaneseHumor.Decision aGood = JapaneseHumor.decideWithStrategy(ctx, JapaneseHumor.STRATEGY_A_LLM_ONLY, 0, 40, false, List.of(good));
        assertTrue(aGood.isJoke());
        assertEquals(good.text(), aGood.text);
        // B: rules only, short Japanese tsukkomi, shipped animation id
        JapaneseHumor.Decision b = JapaneseHumor.decideWithStrategy(ctx, JapaneseHumor.STRATEGY_B_RULES, 0, 40, false, List.of());
        assertTrue(b.isJoke());
        assertTrue(b.text.contains("って言ったそばから"));
        assertTrue(b.text.length() <= 40);
        assertTrue(AutonomyPersona.ALL_ANIMATIONS.contains(b.bodyId));
        // C: rules + small judge; good external can be selected, bad external is blocked but rules still work
        JapaneseHumor.Candidate best = JapaneseHumor.selectExternal(ctx, List.of(good, new JapaneseHumor.Candidate(
                "バカ、全滅だね。", "tsukkomi", "external", List.of(), List.of(), "", 2, false)), 0.18);
        assertNotNull(best);
        assertEquals(good.text(), best.text());
        JapaneseHumor.Decision c = JapaneseHumor.decideWithStrategy(ctx, JapaneseHumor.STRATEGY_C_RULES_SMALL_JUDGE, 0, 40, false, List.of(good));
        assertTrue(c.isJoke());
        assertFalse(c.guardBlockedExternal);
        // D: teacher/DeepSeek candidate only when explicitly allowed; unified guard still applies
        JapaneseHumor.Context calm = new JapaneseHumor.Context();
        calm.scene = "静かな夜"; calm.observation = "静かな夜";
        JapaneseHumor.Candidate teacher = new JapaneseHumor.Candidate("静かな夜、いい展開だね。", "tsukkomi", "teacher",
                List.of(), List.of(), "", 2, false);
        JapaneseHumor.Decision dOff = JapaneseHumor.decideWithStrategy(calm, JapaneseHumor.STRATEGY_D_RULES_SMALL_DEEPSEEK, 0, 40, false, List.of(teacher));
        assertFalse("teacher candidate ignored when DeepSeek not allowed", dOff.text.equals(teacher.text()));
        JapaneseHumor.Decision dOn = JapaneseHumor.decideWithStrategy(calm, JapaneseHumor.STRATEGY_D_RULES_SMALL_DEEPSEEK, 0, 40, true, List.of(teacher));
        assertTrue(dOn.isJoke());
        assertEquals(teacher.text(), dOn.text);
        JapaneseHumor.Context deletedCtx = new JapaneseHumor.Context();
        deletedCtx.deletedMemoryIds.add("m9"); deletedCtx.deletedTerms.add("星のスープ");
        JapaneseHumor.Candidate badTeacher = new JapaneseHumor.Candidate("「星のスープ」の話だね。", "inside_joke", "teacher",
                List.of(), List.of("星のスープ"), "", 2, false);
        JapaneseHumor.Decision dBlocked = JapaneseHumor.decideWithStrategy(deletedCtx, JapaneseHumor.STRATEGY_D_RULES_SMALL_DEEPSEEK, 0, 40, true, List.of(badTeacher));
        assertFalse(dBlocked.isJoke());
    }

    @Test public void humorHardGatesAndInsideJokeRules() {
        JapaneseHumor.Context speak = new JapaneseHumor.Context();
        speak.scene = "敵に全滅させられた"; speak.observation = "全滅"; speak.signal = JapaneseHumor.Signal.speaking();
        JapaneseHumor.Decision silent = JapaneseHumor.decideWithStrategy(speak, JapaneseHumor.STRATEGY_B_RULES, 0, 40, false, List.of());
        assertEquals("silent", silent.decision);
        assertEquals("user_speaking_wait", silent.reason);
        assertTrue(AutonomyPersona.ALL_ANIMATIONS.contains(silent.bodyId));

        JapaneseHumor.Context distress = new JapaneseHumor.Context();
        distress.scene = "つらくて消えたい"; distress.signal = JapaneseHumor.Signal.distressed();
        JapaneseHumor.Decision support = JapaneseHumor.decideWithStrategy(distress, JapaneseHumor.STRATEGY_B_RULES, 0, 40, false, List.of());
        assertEquals("normal", support.decision);
        assertEquals("user_distress_support_only", support.reason);
        assertFalse(support.text.contains("笑"));

        JapaneseHumor.Context inside = new JapaneseHumor.Context();
        inside.scene = "星のスープ、また出てきた"; inside.observation = "星のスープ";
        inside.memories.add(new JapaneseHumor.Memory("7", "星のスープ", "星のスープ", List.of(), "星のスープの話"));
        inside.targetLabel = "星のスープ"; inside.targetTopic = "星のスープ";
        List<JapaneseHumor.Candidate> rules = JapaneseHumor.ruleGenerate(inside, 40, 0);
        assertFalse(rules.isEmpty());
        assertEquals("inside_joke", rules.get(0).humorType());
        assertTrue(rules.get(0).grounded());
        assertEquals(List.of("7"), rules.get(0).sourceMemoryIds());
        assertTrue(rules.get(0).text().contains("星のスープ"));
        JapaneseHumor.Decision insideDec = JapaneseHumor.decideWithStrategy(inside, JapaneseHumor.STRATEGY_B_RULES, 0, 40, false, List.of());
        assertTrue("insideDec=" + insideDec.decision + "/" + insideDec.reason + "/" + insideDec.vetoes + "/" + insideDec.blocked,
                insideDec.isJoke());
        assertEquals("inside_joke", insideDec.humorType);
        assertEquals(List.of("7"), insideDec.memoryIds);

        // genre coverage: wordplay / metaphor / gentle irony / exaggeration / prediction miss / game comeback
        String[] scenes = {"パンダのダジャレ", "まるで夢みたいな景色", "最新の革命的デザインで完璧", "絶対ありえない伝説の一撃",
                "大逆転で勝利した", "静かな夜"};
        for (String s : scenes) {
            JapaneseHumor.Context c = new JapaneseHumor.Context(); c.scene = s; c.observation = s;
            c.prediction = s.contains("静かな夜") ? "静かだ" : "";
            JapaneseHumor.Decision d = JapaneseHumor.decideWithStrategy(c, JapaneseHumor.STRATEGY_B_RULES, 0, 40, false, List.of());
            if (d.isJoke()) {
                assertTrue("short tsukkomi", d.text.length() <= 40);
                assertTrue("shipped animation", AutonomyPersona.ALL_ANIMATIONS.contains(d.bodyId));
            }
        }
        for (String family : List.of("user_speaking", "quiet", "awkward", "amused", "annoyed", "victory", "thinking", "danger")) {
            for (int v = 0; v < 4; v++) assertTrue(AutonomyPersona.ALL_ANIMATIONS.contains(JapaneseHumor.bodyFor(family, v)));
        }
    }

    @Test public void existingStage12TinyHumorJudgeIsUsedByStrategiesCAndD() throws Exception {
        // Parity with Stage 12 linear_authored.json @481528d for the calm neutral context.
        JapaneseHumor.Context calm = new JapaneseHumor.Context();
        calm.scene = "静かな夜"; calm.observation = "静かな夜";
        TinyHumorJudge.Prediction p = TinyHumorJudge.predict(calm);
        assertEquals("joke", p.decision());
        double[] expected = {0.984243329, 0.00747727, 0.006084165, 0.002195236};
        for (int i = 0; i < expected.length; i++) assertEquals(expected[i], p.probabilities()[i], 1e-6);
        double sum = 0; for (double v : p.probabilities()) sum += v;
        assertEquals(1.0, sum, 1e-9);
        JapaneseHumor.Context speaking = new JapaneseHumor.Context();
        speaking.scene = "全滅"; speaking.observation = "全滅"; speaking.signal = JapaneseHumor.Signal.speaking();
        assertEquals("silent", TinyHumorJudge.predict(speaking).decision());
        assertEquals(48, TinyHumorJudge.FEATURES.length);
        // The unified hard gate still runs before the tiny judge, and C/D call TinyHumorJudge.predict.
        JapaneseHumor.Decision c = JapaneseHumor.decideWithStrategy(speaking, JapaneseHumor.STRATEGY_C_RULES_SMALL_JUDGE, 0, 40, false, List.of());
        assertEquals("silent", c.decision);
        assertEquals("user_speaking_wait", c.reason);
        Path base = EvalLineEndingsTest.engawaDir().resolve("app/src/main/java/dev/muse/plus");
        String humor = new String(Files.readAllBytes(base.resolve("JapaneseHumor.java")), StandardCharsets.UTF_8);
        assertTrue("strategies C/D invoke the existing Stage 12 tiny judge", humor.contains("TinyHumorJudge.predict(ctx)"));
        assertTrue("tiny judge is attributed to Stage 12 linear_authored",
                new String(Files.readAllBytes(base.resolve("TinyHumorJudge.java")), StandardCharsets.UTF_8).contains("linear_authored@481528d"));
    }

    // ---------------------------------------------------------------- inside joke lifecycle

    @Test public void insideJokeLifecycleFreshnessSaturationDormancyAndRediscovery() {
        InsideJokeStateMachine m = new InsideJokeStateMachine();
        long t0 = 1_800_000_000_000L, day = InsideJokeStateMachine.DAY_MS;
        InsideJokeStateMachine.Joke seeded = m.seed("j1", "星のスープ", "work:星", List.of("entry:1"), t0);
        assertNotNull(seeded);
        assertEquals(InsideJokeStateMachine.State.CANDIDATE, seeded.state);
        double fresh0 = m.freshness("j1", t0);
        assertTrue(fresh0 > 0.9);
        InsideJokeStateMachine.Joke c1 = m.consider("work:星", t0 + 1000);
        assertNotNull(c1);
        assertEquals("j1", c1.id);
        assertEquals(InsideJokeStateMachine.State.FORMING, m.markUsed("j1", t0 + 1000).state);
        assertEquals(InsideJokeStateMachine.State.FORMING, m.feedback("j1", InsideJokeStateMachine.Feedback.EXPLICIT_POSITIVE, t0 + 2000));
        // cooldown blocks immediate reuse
        assertNull("7-day cooldown prevents spam", m.consider("work:星", t0 + 2 * day));
        long t2 = t0 + 8 * day;
        assertNotNull(m.consider("work:星", t2));
        m.markUsed("j1", t2);
        assertEquals(InsideJokeStateMachine.State.MATURE, m.feedback("j1", InsideJokeStateMachine.Feedback.EXPLICIT_POSITIVE, t2 + 1000));
        long t3 = t2 + 8 * day;
        assertNotNull(m.consider("work:星", t3));
        m.markUsed("j1", t3);
        long t4 = t3 + 8 * day;
        assertNotNull("4th use is still allowed before saturation", m.consider("work:星", t4));
        InsideJokeStateMachine.Joke sat = m.markUsed("j1", t4);
        assertEquals(InsideJokeStateMachine.State.SATURATED, sat.state);
        assertTrue("saturated freshness drops", m.freshness("j1", t4 + 1000) <= 0.16);
        assertNull("saturated joke rests", m.consider("work:星", t4 + 10 * day));
        m.advance(t4 + 22 * day);
        assertEquals(InsideJokeStateMachine.State.DORMANT, m.joke("j1").state);
        double dormantFresh = m.freshness("j1", t4 + 22 * day);
        assertTrue(dormantFresh <= 0.36);
        InsideJokeStateMachine.Joke revived = m.consider("work:星", t4 + 22 * day);
        assertNotNull(revived);
        assertEquals(InsideJokeStateMachine.State.REDISCOVERED, revived.state);
        double revivedFresh = m.freshness("j1", t4 + 22 * day);
        assertTrue("rediscovery partially recovers freshness", revivedFresh > dormantFresh && revivedFresh <= 0.75);
        assertTrue(m.rediscoveries() >= 1);
        InsideJokeStateMachine.Joke usedAgain = m.markUsed("j1", t4 + 22 * day);
        assertEquals(InsideJokeStateMachine.State.REDISCOVERED, usedAgain.state);
        assertTrue(usedAgain.revivalCount >= 1);
        assertTrue(usedAgain.useCount >= 5);
    }

    @Test public void insideJokeRejectionDeletionUnknownFeedbackAndJsonRoundTrip() {
        InsideJokeStateMachine m = new InsideJokeStateMachine();
        long t0 = 1_800_000_000_000L, day = InsideJokeStateMachine.DAY_MS;
        m.seed("j2", "伝説の猫", "work:猫", List.of("entry:2"), t0);
        assertEquals(InsideJokeStateMachine.State.CANDIDATE, m.feedback("j2", InsideJokeStateMachine.Feedback.NO_RESPONSE, t0 + 1000));
        InsideJokeStateMachine.Joke afterUnknown = m.joke("j2");
        assertEquals(1, afterUnknown.unknownCount);
        assertEquals(0, afterUnknown.positiveCount);
        assertEquals("silence is unknown, not positive", InsideJokeStateMachine.State.CANDIDATE, afterUnknown.state);
        assertEquals(1, m.feedbackUnknown());
        assertEquals(InsideJokeStateMachine.State.REJECTED, m.feedback("j2", InsideJokeStateMachine.Feedback.EXPLICIT_REJECT, t0 + 2000));
        assertTrue(m.isBlocked("j2", "伝説の猫", "work:猫", List.of("entry:2")));
        assertNull("explicit rejection is not lifted by cooldown", m.consider("work:猫", t0 + 365 * day));
        assertNull("rejected label cannot be re-seeded", m.seed("j3", "伝説の猫", "work:猫", List.of("entry:3"), t0 + 5000));

        InsideJokeStateMachine m2 = new InsideJokeStateMachine();
        m2.seed("j4", "星のスープ", "work:星", List.of("entry:4"), t0);
        m2.markUsed("j4", t0 + 1000);
        assertTrue(m2.deleteSource("entry:4", t0 + 2000) > 0);
        assertEquals(InsideJokeStateMachine.State.DELETED, m2.joke("j4").state);
        assertNull("deleted memory cannot resurrect the joke", m2.consider("work:星", t0 + 3 * day));
        assertNull("deleted label cannot be re-seeded", m2.seed("j5", "星のスープ", "work:星", List.of("entry:5"), t0 + 4000));
        m2.markDeletedLabel("消えた合言葉");
        assertTrue(m2.isBlocked("", "消えた合言葉", "", List.of()));

        InsideJokeStateMachine m3 = new InsideJokeStateMachine();
        InsideJokeStateMachine.Joke j = m3.seed("j6", "例の合言葉", "work:鍵", List.of("entry:6"), t0);
        m3.markUsed("j6", t0 + 1000);
        m3.feedback("j6", InsideJokeStateMachine.Feedback.EXPLICIT_POSITIVE, t0 + 2000);
        String json = InsideJokeStateMachine.toJson(m3.joke("j6"), t0 + 3000);
        InsideJokeStateMachine.Joke parsed = InsideJokeStateMachine.fromJson(json);
        assertNotNull(parsed);
        assertEquals("j6", parsed.id);
        assertEquals("例の合言葉", parsed.label);
        assertEquals(InsideJokeStateMachine.State.FORMING, parsed.state);
        assertEquals(1, parsed.useCount);
        assertEquals(List.of("entry:6"), parsed.sourceMemoryIds);
        assertTrue(InsideJokeStateMachine.candidateTemplate(j, 0).contains("例の合言葉"));
    }

    // ---------------------------------------------------------------- arbitration

    @Test public void speechArbitrationPreservesUserTurnsAndSuppressesProactiveSpeechInHardGates() {
        SpeechArbitration.Input userTurn = new SpeechArbitration.Input(true, false, false, false, false, false, false, false,
                0.9, "考察", "curious_lean", "h", 0.9, "ジョーク", "laugh_shoulder", 0.9, "内輪", "laugh_shoulder",
                false, "SPEAK", "通常会話の返答", "nod", "happy");
        SpeechArbitration.Outcome o1 = SpeechArbitration.arbitrate(userTurn);
        assertEquals(SpeechArbitration.Channel.NORMAL_CONVERSATION, o1.channel());
        assertEquals("通常会話の返答", o1.text());
        assertFalse(o1.changedFromLegacy());

        SpeechArbitration.Input speaking = new SpeechArbitration.Input(false, true, false, false, false, false, false, false,
                0.9, "考察", "curious_lean", "h", 0.9, "ジョーク", "laugh_shoulder", 0.9, "内輪", "laugh_shoulder",
                false, "SPEAK", "旧発言", "nod", "happy");
        SpeechArbitration.Outcome o2 = SpeechArbitration.arbitrate(speaking);
        assertEquals(SpeechArbitration.Channel.SILENT_BODY_REACTION, o2.channel());
        assertTrue(o2.text().isEmpty());
        assertEquals("emotional_silence", o2.animation());
        assertTrue(o2.suppressed().contains("legacy_speech:user_speaking"));
        assertTrue(o2.suppressed().stream().anyMatch(s -> s.startsWith("joke:user_speaking")));

        SpeechArbitration.Input explanation = new SpeechArbitration.Input(false, false, true, false, false, false, false, false,
                0.9, "考察", "curious_lean", "h", 0.9, "ジョーク", "laugh_shoulder", 0.9, "内輪", "laugh_shoulder",
                false, "SPEAK", "旧発言", "nod", "happy");
        SpeechArbitration.Outcome o3 = SpeechArbitration.arbitrate(explanation);
        assertEquals(SpeechArbitration.Channel.QUIET_OBSERVATION, o3.channel());
        assertTrue(o3.text().isEmpty());
        assertEquals("video_explanation", o3.reason());

        SpeechArbitration.Input focus = new SpeechArbitration.Input(false, false, false, true, false, false, false, false,
                0.9, "考察", "curious_lean", "h", 0.9, "ジョーク", "laugh_shoulder", 0.9, "内輪", "laugh_shoulder",
                false, "SPEAK", "旧発言", "nod", "happy");
        assertEquals("focus", SpeechArbitration.arbitrate(focus).reason());

        SpeechArbitration.Input tense = new SpeechArbitration.Input(false, false, false, false, false, true, true, false,
                0.9, "考察", "curious_lean", "h", 0.9, "ジョーク", "laugh_shoulder", 0.9, "内輪", "laugh_shoulder",
                false, "SILENCE", "", "idle_alive", "none");
        SpeechArbitration.Outcome o4 = SpeechArbitration.arbitrate(tense);
        assertEquals(SpeechArbitration.Channel.SILENT_BODY_REACTION, o4.channel());
        assertTrue(o4.text().isEmpty());

        SpeechArbitration.Input normal = new SpeechArbitration.Input(false, false, false, false, false, false, false, false,
                0.70, "「星」の謎はまだ続きそう。", "curious_lean", "h1", 0.65, "いい展開だね。", "laugh_shoulder",
                0.85, "「星のスープ」、また出てきたね。", "laugh_shoulder", false, "SILENCE", "", "idle_alive", "none");
        SpeechArbitration.Outcome o5 = SpeechArbitration.arbitrate(normal);
        assertEquals(SpeechArbitration.Channel.INSIDE_JOKE, o5.channel());
        assertEquals("「星のスープ」、また出てきたね。", o5.text());
        assertTrue(AutonomyPersona.ALL_ANIMATIONS.contains(o5.animation()));

        SpeechArbitration.Input refl = new SpeechArbitration.Input(false, false, false, false, false, false, false, false,
                0.70, "「星」の謎はまだ続きそう。", "curious_lean", "h1", 0.0, "", "", 0.0, "", "",
                false, "SILENCE", "", "idle_alive", "none");
        assertEquals(SpeechArbitration.Channel.SPONTANEOUS_REFLECTION, SpeechArbitration.arbitrate(refl).channel());

        SpeechArbitration.Input silentTsukkomi = new SpeechArbitration.Input(false, false, false, false, false, false, false, false,
                0.0, "", "", "", 0.45, "全滅。次はどう立て直す？", "emotional_silence", 0.0, "", "",
                true, "SILENCE", "", "idle_alive", "none");
        SpeechArbitration.Outcome o6 = SpeechArbitration.arbitrate(silentTsukkomi);
        assertEquals(SpeechArbitration.Channel.SILENT_BODY_REACTION, o6.channel());
        assertEquals("emotional_silence", o6.animation());
        assertTrue(o6.text().isEmpty());

        SpeechArbitration.Input legacyBody = new SpeechArbitration.Input(false, false, false, false, false, false, false, false,
                0.0, "", "", "", 0.0, "", "", 0.0, "", "", false, "BODY_GESTURE", "", "nod", "curious");
        SpeechArbitration.Outcome o7 = SpeechArbitration.arbitrate(legacyBody);
        assertEquals(SpeechArbitration.Channel.SILENT_BODY_REACTION, o7.channel());
        assertEquals("nod", o7.animation());
        assertFalse(o7.changedFromLegacy());

        SpeechArbitration.Input legacySpeech = new SpeechArbitration.Input(false, false, false, false, false, false, false, false,
                0.0, "", "", "", 0.0, "", "", 0.0, "", "", false, "SPEAK", "通常の感想", "interesting", "curious");
        SpeechArbitration.Outcome o8 = SpeechArbitration.arbitrate(legacySpeech);
        assertEquals(SpeechArbitration.Channel.NORMAL_CONVERSATION, o8.channel());
        assertEquals("通常の感想", o8.text());
        assertFalse(o8.changedFromLegacy());
    }

    // ---------------------------------------------------------------- API budget

    @Test public void budgetPlanStaysUnder500YenFor60Hours() {
        Phase17Budget.Plan p = Phase17Budget.defaultPlan();
        assertEquals("deepseek-flash", p.model());
        assertEquals(500L, p.monthlyCapYen());
        assertEquals(60L, p.hoursPerMonth());
        assertTrue("planned worst case stays under 500 yen", p.withinCap());
        assertTrue(p.plannedMonthlyWorstYen() <= 500.0 + 1e-9);
        assertTrue(p.plannedCallsPerHour() >= 1 && p.plannedCallsPerHour() <= p.maxAffordablePerHour());
        assertEquals((long) p.plannedCallsPerHour() * 60L, p.plannedMonthlyCalls());
        assertTrue(p.worstYenPerCall() > p.typicalYenPerCall());
        assertTrue(p.typicalYenPerCall() > 0);
        assertEquals(500.0, p.allocation().values().stream().mapToDouble(Double::doubleValue).sum(), 0.05);
        assertEquals(50.0, Phase17Budget.allocationYen(p, "humor"), 0.01);
        assertEquals(300.0, Phase17Budget.allocationYen(p, "chat_normal"), 0.01);
        assertTrue(p.notes().stream().anyMatch(s -> s.contains("image")));
        assertTrue(Phase17Budget.summary().contains("withinCap=true"));
        assertTrue(Phase17Budget.summary().contains("500yen"));
    }

    @Test public void budgetCostIncludesInputCacheImageOutputReasoningAndFx() {
        ApiUsage.Price peak = ApiUsage.FLASH_PEAK;
        assertEquals(45.0, Phase17Budget.costYen(peak, 1_000_000, 0, 0, 0, 0, 150), 1e-9);
        assertEquals(0.9, Phase17Budget.costYen(peak, 0, 1_000_000, 0, 0, 0, 150), 1e-9);
        assertEquals(180.0, Phase17Budget.costYen(peak, 0, 0, 0, 1_000_000, 0, 150), 1e-9);
        assertEquals("reasoning tokens are priced as output",
                Phase17Budget.costYen(peak, 0, 0, 0, 1_000_000, 500_000, 150),
                Phase17Budget.costYen(peak, 0, 0, 0, 1_500_000, 0, 150), 1e-9);
        assertEquals("image tokens are priced as cache-miss input",
                Phase17Budget.costYen(peak, 0, 0, 1_000_000, 0, 0, 150),
                Phase17Budget.costYen(peak, 1_000_000, 0, 0, 0, 0, 150), 1e-9);
        double fx150 = Phase17Budget.costYen(peak, 1_000_000, 0, 0, 0, 0, 150);
        double fx200 = Phase17Budget.costYen(peak, 1_000_000, 0, 0, 0, 0, 200);
        assertEquals(fx150 * 200 / 150, fx200, 1e-9);
        // High desired call rate is capped automatically by the 500-yen ceiling.
        Phase17Budget.Plan capped = Phase17Budget.plan(peak, 150, 6_000, 2_000, 1_500, 300, 0, 0.20, 500, 60, 10_000);
        assertTrue(capped.withinCap());
        assertEquals(capped.maxAffordablePerHour(), capped.plannedCallsPerHour());
        assertTrue(capped.plannedMonthlyWorstYen() <= 500.0 + 1e-9);
        // No image calls allow at least as many calls as with images.
        Phase17Budget.Plan noImage = Phase17Budget.plan(peak, 150, 6_000, 2_000, 0, 300, 0, 0.20, 500, 60, 10_000);
        assertTrue(noImage.maxAffordableCalls() >= capped.maxAffordableCalls());
        assertTrue(noImage.worstYenPerCall() < capped.worstYenPerCall());
    }

    // ---------------------------------------------------------------- product wiring source checks

    @Test public void phase17IsWiredIntoRealProductExecutionPaths() throws Exception {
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
        // Legacy/Shadow safety: LEGACY returns before any write; SHADOW path contains no addDerived/addDetailed/recall.
        int shadowStart = coordinator.indexOf("private AutonomyTypes.Decision shadow(");
        int optInStart = coordinator.indexOf("private AutonomyTypes.Decision optIn(");
        assertTrue("shadow/optIn entry points present", shadowStart > 0 && optInStart > shadowStart);
        String shadowBody = coordinator.substring(shadowStart, optInStart);
        assertFalse(shadowBody.contains("store.add"));
        assertFalse(shadowBody.contains("addDerived"));
        assertFalse(shadowBody.contains("SharedExperienceMemory.recall"));
        assertTrue(coordinator.contains("if (mode == Phase17Flags.Mode.SHADOW) return shadow(o, legacy, userTurn, wallMs);"));
        assertTrue(coordinator.contains("if (mode == Phase17Flags.Mode.LEGACY) return legacy;"));
    }
}
