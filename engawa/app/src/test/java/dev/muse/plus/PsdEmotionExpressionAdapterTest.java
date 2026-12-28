package dev.muse.plus;

import static org.junit.Assert.*;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;

public class PsdEmotionExpressionAdapterTest {

    @Test
    public void consistencyGuardPreventsAllCoreContradictions() {
        PsdEmotionExpressionAdapter adapter = new PsdEmotionExpressionAdapter();

        // 1. Negated joy must NOT smile
        var cNeg = new PsdEmotionExpressionAdapter.Context();
        cNeg.occDominant = "joy"; cNeg.occIntensity = 0.85; cNeg.moodLabel = "happy";
        cNeg.utterance = "正直、今回は全然嬉しくないです。";
        var dNeg = adapter.decide(1000, cNeg);
        assertFalse("Must not smile on negated joy",
                Set.of("smile_small", "big_smile", "wink_giggle", "smug_cat").contains(dNeg.presetKey()));

        // 2. Third-person anger must NOT trigger angry_shout
        var cTp = new PsdEmotionExpressionAdapter.Context();
        cTp.occDominant = "anger"; cTp.occIntensity = 0.85; cTp.moodLabel = "angry";
        cTp.utterance = "彼はすごく怒っていたみたいですね。";
        var dTp = adapter.decide(2000, cTp);
        assertNotEquals("angry_shout", dTp.presetKey());

        // 3. Emphatic anger 許せません MUST NOT be misclassified as negated anger
        var cRealAnger = new PsdEmotionExpressionAdapter.Context();
        cRealAnger.occDominant = "anger"; cRealAnger.occIntensity = 0.80;
        cRealAnger.utterance = "その不公正な挙動は許せませんね。";
        var dRealAnger = adapter.decide(2500, cRealAnger);
        assertEquals("angry_shout", dRealAnger.presetKey());

        // 4. Playful joke anger routes to jito_tsukkomi, not angry_shout
        var cJoke = new PsdEmotionExpressionAdapter.Context();
        cJoke.occDominant = "anger"; cJoke.occIntensity = 0.70; cJoke.humorMode = "joke";
        cJoke.utterance = "もーっ、またわたしに任せるんですかー笑";
        var dJoke = adapter.decide(3000, cJoke);
        assertEquals("jito_tsukkomi", dJoke.presetKey());

        // 5. Low confidence abstains
        var cLow = new PsdEmotionExpressionAdapter.Context();
        cLow.occDominant = "anger"; cLow.occIntensity = 0.90; cLow.confidence = 0.25;
        var dLow = adapter.decide(4000, cLow);
        assertTrue(dLow.abstained());
        assertEquals("normal_close", dLow.presetKey());

        // 6. Study quiet blocks loud reactions
        var cStudy = new PsdEmotionExpressionAdapter.Context();
        cStudy.activity = "勉強"; cStudy.occDominant = "joy"; cStudy.occIntensity = 0.85;
        var dStudy = adapter.decide(5000, cStudy);
        assertEquals("normal2_close", dStudy.presetKey());

        // 7. Duplicate evidence is suppressed
        adapter.reset();
        var cDup1 = new PsdEmotionExpressionAdapter.Context();
        cDup1.evidenceId = "dup-test-1"; cDup1.occDominant = "joy"; cDup1.occIntensity = 0.85;
        cDup1.utterance = "やったー！";
        adapter.decide(6000, cDup1);
        var cDup2 = new PsdEmotionExpressionAdapter.Context();
        cDup2.evidenceId = "dup-test-1"; cDup2.occDominant = "surprise"; cDup2.occIntensity = 0.90;
        var dDup2 = adapter.decide(7000, cDup2);
        assertTrue(dDup2.abstained());
        assertEquals("dedup_suppressed", dDup2.phase());
    }

    @Test
    public void diagnosticsRingBufferIsBoundedAndClearsCleanly() {
        PsdEmotionDiagnostics.clear();
        PsdEmotionExpressionAdapter adapter = new PsdEmotionExpressionAdapter();
        var ctx = new PsdEmotionExpressionAdapter.Context();
        ctx.userUtterance = "SECRET_USER_PII_DO_NOT_STORE";
        ctx.utterance = "こんにちは、今日もゆっくりお話ししましょう。";
        ctx.occDominant = "joy"; ctx.occIntensity = 0.5;
        for (int i = 0; i < 55; i++) {
            var d = adapter.decide(i * 100L, ctx);
            PsdEmotionDiagnostics.record(i * 100L, ctx.utterance, d);
        }
        assertEquals(PsdEmotionDiagnostics.MAX_ENTRIES, PsdEmotionDiagnostics.size());
        for (var e : PsdEmotionDiagnostics.snapshot()) {
            assertFalse("Must never contain raw user utterance", e.aiUtterancePreview().contains("SECRET_USER_PII"));
            assertFalse("Contributors must be populated", e.contributors().isEmpty());
        }
        PsdEmotionDiagnostics.clear();
        assertEquals(0, PsdEmotionDiagnostics.size());
    }

    @Test
    public void temporalSoftLandingAndAntiRepeatWork() {
        PsdEmotionExpressionAdapter adapter = new PsdEmotionExpressionAdapter();
        var cRel = new PsdEmotionExpressionAdapter.Context();
        cRel.prevPreset = "shock_scream";
        cRel.occDominant = "relief"; cRel.occIntensity = 0.65;
        cRel.utterance = "ああ、セーフでした。ほっと安心しました。";
        var dRel = adapter.decide(1000, cRel);
        assertEquals("sleepy_calm", dRel.presetKey());
        assertTrue(dRel.reason().contains("soft_landing"));

        var cRep = new PsdEmotionExpressionAdapter.Context();
        cRep.prevPreset = "big_smile"; cRep.prevRepeatCount = 3;
        cRep.occDominant = "joy"; cRep.occIntensity = 0.85;
        cRep.utterance = "また勝ちました！";
        var dRep = adapter.decide(2000, cRep);
        assertEquals("smile_small", dRep.presetKey());
        assertTrue(dRep.reason().contains("anti_repeat"));
    }

    @Test
    public void independentV2DatasetNoOracleParityAndAblations() throws Exception {
        Path p = Path.of("../../research/psd-emotional-expression-integration/EVALUATION_DATASET_INDEPENDENT_V2.jsonl");
        if (!Files.isRegularFile(p)) {
            p = Path.of("../research/psd-emotional-expression-integration/EVALUATION_DATASET_INDEPENDENT_V2.jsonl");
        }
        // Research dataset is intentionally not copied into the product branch; skip on clean CI checkouts.
        org.junit.Assume.assumeTrue("V2 research dataset not present at " + p.toAbsolutePath(), Files.isRegularFile(p));
        List<String> lines = Files.readAllLines(p, StandardCharsets.UTF_8);

        double[] full = evalJava(lines, PsdEmotionExpressionAdapter.Config.FULL);
        double[] lite = evalJava(lines, PsdEmotionExpressionAdapter.Config.E_LITE);
        double[] noMem = evalJava(lines, new PsdEmotionExpressionAdapter.Config(false, true, true, true, true));
        double[] noPer = evalJava(lines, new PsdEmotionExpressionAdapter.Config(true, false, true, true, true));
        double[] noGuard = evalJava(lines, new PsdEmotionExpressionAdapter.Config(true, true, true, false, true));

        System.out.printf("JAVA_V2_FULL    fit=%.2f%% contra=%.2f%% nuance=%.2f%% auth=%.2f%% avgLatency=%.2fus%n",
                full[0], full[1], full[2], full[3], full[4]);
        System.out.printf("JAVA_V2_E_LITE  fit=%.2f%% contra=%.2f%% nuance=%.2f%% auth=%.2f%%%n",
                lite[0], lite[1], lite[2], lite[3]);
        System.out.printf("JAVA_V2_NO_MEM  fit=%.2f%% contra=%.2f%% nuance=%.2f%% auth=%.2f%%%n",
                noMem[0], noMem[1], noMem[2], noMem[3]);
        System.out.printf("JAVA_V2_NO_PER  fit=%.2f%% contra=%.2f%% nuance=%.2f%% auth=%.2f%%%n",
                noPer[0], noPer[1], noPer[2], noPer[3]);
        System.out.printf("JAVA_V2_NO_GRD  fit=%.2f%% contra=%.2f%% nuance=%.2f%% auth=%.2f%%%n",
                noGuard[0], noGuard[1], noGuard[2], noGuard[3]);

        assertTrue("V2 E_full fit must be >= 95%, got " + full[0], full[0] >= 95.0);
        assertTrue("V2 E_full contra must be <= 1%, got " + full[1], full[1] <= 1.0);
        assertTrue("E_full must outperform E_lite on pair authenticity", full[3] > lite[3]);
        assertTrue("Memory must genuinely contribute to pair authenticity", full[3] > noMem[3]);
        assertTrue("Persona must genuinely contribute to pair authenticity", full[3] > noPer[3]);
        assertTrue("Guard must drastically reduce contradictions", full[1] + 20.0 < noGuard[1]);
    }

    @Test
    public void t3ExpressionBridgeNullSafeAndBubbleSynced() {
        T3ExpressionBridge bridge = new T3ExpressionBridge();
        var nullOut = bridge.evaluate(null);
        assertTrue(nullOut.abstained());
        assertEquals("normal_close", nullOut.presetKey());
        assertEquals(SpeechBubbleStyle.Emotion.NORMAL, nullOut.bubbleEmotion());

        var joyOut = bridge.evaluate(T3ExpressionBridge.SignalPacket.minimal(
                1000L, "ゲーム", "やったー！大成功ですよーっ！", "joy", 0.85));
        assertEquals("big_smile", joyOut.presetKey());
        assertEquals(SpeechBubbleStyle.Emotion.JOY, joyOut.bubbleEmotion());
        assertEquals("hop_happy", joyOut.motionHint());

        var negOut = bridge.evaluate(T3ExpressionBridge.SignalPacket.minimal(
                2000L, "雑談", "正直、今回は全然嬉しくないです。", "joy", 0.85));
        assertNotEquals(SpeechBubbleStyle.Emotion.JOY, negOut.bubbleEmotion());
        assertFalse(Set.of("big_smile", "smile_small", "wink_giggle", "smug_cat").contains(negOut.presetKey()));

        var jokeOut = bridge.evaluate(new T3ExpressionBridge.SignalPacket(
                3000L, "ゲーム", "ずるい笑", "なんてね、ちょっとずるいぞー笑",
                "anger", 0.72, "", 0.0, 0.0, 0.5, 0.6, 0.2, 0.0,
                false, "joke", false, 0.9, false, false, 0.0, 0.5, 1.0, "", "", false));
        assertEquals("jito_tsukkomi", jokeOut.presetKey());
        assertEquals(SpeechBubbleStyle.Emotion.TSUKKOMI, jokeOut.bubbleEmotion());

        // Reset clears dedup & streak cleanly
        bridge.reset();
    }

    private static double[] evalJava(List<String> lines, PsdEmotionExpressionAdapter.Config cfg) throws Exception {
        PsdEmotionExpressionAdapter adapter = new PsdEmotionExpressionAdapter(cfg);
        int n = 0, fit = 0, contra = 0, nuance = 0;
        long nanos = 0;
        Map<String, String[]> pairs = new HashMap<>();
        Map<String, Boolean[]> pairIdeal = new HashMap<>();

        for (String line : lines) {
            if (line.trim().isEmpty()) continue;
            JSONObject obj = new JSONObject(line);
            adapter.reset();
            var ctx = new PsdEmotionExpressionAdapter.Context();
            ctx.activity = obj.optString("activity");
            ctx.userUtterance = obj.optString("user_utterance");
            ctx.utterance = obj.optString("utterance");
            // Intentionally NO utteranceIntent and NO moodLabel oracle shortcuts!
            ctx.moodValence = obj.optDouble("mood_valence");
            ctx.moodArousal = obj.optDouble("mood_arousal");
            ctx.moodEnergy = obj.optDouble("mood_energy", 0.6);
            ctx.moodSleepiness = obj.optDouble("mood_sleepiness", 0.2);
            ctx.occDominant = obj.optString("occ_dominant");
            ctx.occIntensity = obj.optDouble("occ_intensity");
            ctx.occSecondary = obj.optString("occ_secondary");
            ctx.occSecondaryIntensity = obj.optDouble("occ_secondary_intensity");
            ctx.userDistress = obj.optBoolean("user_distress");
            ctx.humorMode = obj.optString("humor_mode", "none");
            ctx.humorSerious = obj.optBoolean("humor_serious");
            ctx.confidence = obj.optDouble("confidence", 0.9);
            ctx.contested = obj.optBoolean("contested");
            ctx.topicChanged = obj.optBoolean("topic_changed");
            ctx.sharedHistoryValence = obj.optDouble("shared_history_valence");
            ctx.familiarity = obj.optDouble("familiarity", 0.5);
            ctx.personaExpressiveness = obj.optDouble("persona_expressiveness", 1.0);
            ctx.prevPreset = obj.optString("prev_preset", "normal_close");
            ctx.prevRepeatCount = obj.optInt("prev_repeat_count");
            ctx.evidenceId = obj.optString("evidence_id");
            ctx.duplicateEvidence = obj.optBoolean("duplicate_evidence");

            long t0 = System.nanoTime();
            var d = adapter.decide(obj.optLong("t_ms"), ctx);
            nanos += (System.nanoTime() - t0);

            Set<String> acc = toSet(obj.getJSONArray("acceptable_presets"));
            Set<String> idl = toSet(obj.getJSONArray("ideal_nuance_presets"));
            Set<String> forb = toSet(obj.getJSONArray("forbidden_presets"));
            n++;
            if (acc.contains(d.presetKey())) fit++;
            if (forb.contains(d.presetKey())) contra++;
            boolean isIdl = idl.contains(d.presetKey());
            if (isIdl) nuance++;

            String pg = obj.optString("pair_group", "");
            if (!pg.isEmpty()) {
                String[] arr = pairs.computeIfAbsent(pg, k -> new String[2]);
                Boolean[] ia = pairIdeal.computeIfAbsent(pg, k -> new Boolean[2]);
                if (arr[0] == null) { arr[0] = d.presetKey(); ia[0] = isIdl; }
                else { arr[1] = d.presetKey(); ia[1] = isIdl; }
            }
        }
        int pairAuth = 0;
        for (String k : pairs.keySet()) {
            String[] a = pairs.get(k);
            Boolean[] ia = pairIdeal.get(k);
            if (a[0] != null && a[1] != null && !a[0].equals(a[1]) && Boolean.TRUE.equals(ia[0]) && Boolean.TRUE.equals(ia[1])) {
                pairAuth++;
            }
        }
        return new double[]{
                100.0 * fit / n,
                100.0 * contra / n,
                100.0 * nuance / n,
                pairs.isEmpty() ? 0.0 : 100.0 * pairAuth / pairs.size(),
                (nanos / 1000.0) / n
        };
    }

    private static Set<String> toSet(JSONArray arr) throws Exception {
        Set<String> s = new HashSet<>();
        for (int i = 0; i < arr.length(); i++) s.add(arr.getString(i));
        return s;
    }
}
