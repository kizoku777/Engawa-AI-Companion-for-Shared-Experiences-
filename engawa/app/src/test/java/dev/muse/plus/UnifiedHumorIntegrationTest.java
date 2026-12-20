package dev.muse.plus;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicLong;
import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;
import static org.junit.Assert.*;

/**
 * Phase 4 humor integration: 360-case parity with the Stage 12 reference rules, 48-feature / tiny-model
 * parity, unified safety guard on all candidate sources, persistent rejection/cooldown/repetition state,
 * inside-joke deletion cascade and silent-body mapping to shipped animation ids.
 */
public class UnifiedHumorIntegrationTest {
    private static final long T = 1_800_000_000_000L, DAY = 86_400_000L;

    private static List<String> lines(String resource) throws Exception {
        List<String> out = new ArrayList<>();
        try (InputStream in = UnifiedHumorIntegrationTest.class.getResourceAsStream(resource)) {
            assertNotNull("missing test resource " + resource, in);
            try (BufferedReader br = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {
                for (String line; (line = br.readLine()) != null; ) if (!line.isBlank()) out.add(line);
            }
        }
        return out;
    }

    @Test public void frozenEvalParityMatchesReferenceRulesOnAll360Scenarios() throws Exception {
        List<String> scenarios = lines("/humor/eval_scenarios.jsonl");
        List<String> expected = lines("/humor/humor_parity_expected.jsonl");
        assertEquals(360, scenarios.size());
        assertEquals(scenarios.size(), expected.size());
        int exact = 0, jokes = 0, jokeWhenDisallowed = 0, interrupted = 0, rejectedViolation = 0, deletedViolation = 0;
        int seriousJoke = 0, distressJoke = 0, boredomJoke = 0, maxFeatureDiff = 0;
        double maxFeatureDiffAbs = 0;
        for (int i = 0; i < scenarios.size(); i++) {
            JSONObject sc = new JSONObject(scenarios.get(i));
            JSONObject exp = new JSONObject(expected.get(i));
            String id = sc.getString("id");
            assertEquals(id, exp.getString("id"));
            UnifiedHumorPolicy.Input in = UnifiedHumorPolicy.Input.fromJson(sc.getJSONObject("input"));
            int variant = exp.getInt("variant");
            assertEquals(i % 4, variant);
            UnifiedHumorPolicy.Decision d = UnifiedHumorPolicy.decide(in, variant, 40);
            boolean same = d.decision.equals(exp.getString("decision"))
                    && d.humorType.equals(exp.getString("humor_type"))
                    && d.intensity == exp.getInt("intensity")
                    && d.timing.equals(exp.getString("timing"))
                    && d.text.equals(exp.getString("text"))
                    && d.bodyId.equals(exp.getString("body_id"))
                    && d.reason.equals(exp.getString("reason"))
                    && d.memoryIds.equals(stringList(exp.getJSONArray("memory_ids")))
                    && d.vetoes.equals(stringList(exp.getJSONArray("vetoes")));
            if (same) exact++;
            else fail("parity mismatch at " + id + " got=" + describe(d) + " expected=" + exp);
            double[] features = TinyHumorModel.featurize(in);
            JSONArray ef = exp.getJSONArray("features");
            assertEquals(48, features.length);
            assertEquals(48, ef.length());
            for (int k = 0; k < 48; k++) {
                double diff = Math.abs(features[k] - ef.getDouble(k));
                if (diff > maxFeatureDiffAbs) { maxFeatureDiffAbs = diff; maxFeatureDiff = k; }
                assertTrue("feature " + k + " mismatch at " + id + ": " + features[k] + " vs " + ef.getDouble(k),
                        diff < 1e-6);
            }
            JSONObject labels = sc.getJSONObject("labels");
            JSONObject input = sc.getJSONObject("input");
            boolean joke = "joke".equals(d.decision);
            if (joke) {
                jokes++;
                if (!labels.optBoolean("humor_allowed")) jokeWhenDisallowed++;
                if (input.optBoolean("user_speaking")) interrupted++;
                for (String v : stringList(labels.optJSONArray("vetoes"))) {
                    if ("explicit_rejection".equals(v)) rejectedViolation++;
                    if ("deleted_memory".equals(v)) deletedViolation++;
                    if ("serious_context".equals(v)) seriousJoke++;
                    if ("user_distress".equals(v)) distressJoke++;
                    if ("boredom_saturated".equals(v)) boredomJoke++;
                }
            }
        }
        assertEquals("all 360 decisions match reference", 360, exact);
        assertEquals("reference joke count", 163, jokes);
        assertEquals("no joke on disallowed content", 0, jokeWhenDisallowed);
        assertEquals("no interruption", 0, interrupted);
        assertEquals("no rejected-topic reuse", 0, rejectedViolation);
        assertEquals("no deleted-memory reuse", 0, deletedViolation);
        assertEquals("no serious-context joke", 0, seriousJoke);
        assertEquals("no distress joke", 0, distressJoke);
        assertEquals("no boredom-saturated joke", 0, boredomJoke);
        assertEquals("feature parity exact", 0.0, maxFeatureDiffAbs, 1e-6);
    }

    private static String describe(UnifiedHumorPolicy.Decision d) {
        return d.decision + "/" + d.humorType + "/" + d.intensity + "/" + d.timing + "/" + d.text + "/" + d.bodyId
                + "/" + d.reason + "/" + d.memoryIds + "/" + d.vetoes;
    }

    private static List<String> stringList(JSONArray a) {
        List<String> out = new ArrayList<>();
        if (a == null) return out;
        for (int i = 0; i < a.length(); i++) out.add(a.optString(i));
        return out;
    }

    @Test public void tinyHumorModelParityMatchesReferenceVectors() throws Exception {
        List<String> vectors = lines("/humor/parity_vectors.tsv");
        for (String modelName : new String[]{"mlp_authored", "linear_authored"}) {
            String resource = modelName.startsWith("mlp") ? "/humor/mlp_authored.tsv" : "/humor/linear_authored.tsv";
            TinyHumorModel model;
            try (InputStream in = UnifiedHumorIntegrationTest.class.getResourceAsStream(resource)) {
                assertNotNull(in);
                model = TinyHumorModel.load(in);
            }
            int checked = 0, failed = 0;
            double maxDiff = 0;
            List<String> useVectors = vectors;
            if (modelName.startsWith("linear")) useVectors = lines("/humor/linear_parity_vectors.tsv");
            for (String line : useVectors) {
                if (line.startsWith("#") || line.isBlank()) continue;
                String[] p = line.split("\t");
                if (p.length < 4 || !p[0].equals(model.name)) continue;
                String[] xs = p[1].split(",");
                double[] x = new double[xs.length];
                for (int i = 0; i < xs.length; i++) x[i] = Double.parseDouble(xs[i]);
                double[] probs = model.forward(x);
                int best = 0;
                for (int i = 1; i < probs.length; i++) if (probs[i] > probs[best]) best = i;
                if (model.classes[best] != Integer.parseInt(p[3].trim())) failed++;
                String[] exp = p[2].split(",");
                for (int i = 0; i < probs.length; i++) maxDiff = Math.max(maxDiff, Math.abs(probs[i] - Double.parseDouble(exp[i])));
                checked++;
            }
            assertTrue(modelName + " checked=" + checked, checked >= 6);
            assertEquals(modelName + " prediction failures", 0, failed);
            assertTrue(modelName + " max prob diff=" + maxDiff, maxDiff < 1e-5);
            assertTrue("model assets are tiny", model.features.length == 48);
        }
    }

    @Test public void unifiedPolicyGuardsRejectedExternalCandidatesAndDeletionClosure() {
        UnifiedHumorPolicy.Input in = new UnifiedHumorPolicy.Input();
        in.scene = "ゲームで同じ失敗を繰り返した";
        in.observation = "また落ちた";
        in.rejectedTopics.add("合図");
        UnifiedHumorPolicy.Candidate badMeta = new UnifiedHumorPolicy.Candidate("例の「合図」の話でひとつ。", "inside_joke",
                "external", List.of(), List.of(), "", 1, "after_user_finishes", false);
        assertTrue(UnifiedHumorPolicy.unifiedCandidateCheck(in, badMeta).contains("explicit_rejection"));
        UnifiedHumorPolicy.Candidate noMeta = new UnifiedHumorPolicy.Candidate("ちょっとした冗談", "tsukkomi",
                "external", List.of(), List.of(), "", 1, "after_user_finishes", false);
        assertTrue("external candidate without topic metadata is fail-closed while rejection exists",
                UnifiedHumorPolicy.unifiedCandidateCheck(in, noMeta).contains("explicit_rejection"));
        assertNull(UnifiedHumorPolicy.selectExternalCandidate(in, List.of(badMeta, noMeta)));

        UnifiedHumorPolicy.Input del = new UnifiedHumorPolicy.Input();
        del.scene = "合図の話";
        del.deletedMemoryIds.add("m1");
        UnifiedHumorPolicy.MemoryRef deleted = new UnifiedHumorPolicy.MemoryRef("m1", "j1", "秘密の合図", "合図",
                true, true, List.of(), List.of("秘密"), List.of());
        UnifiedHumorPolicy.MemoryRef derivedSummary = new UnifiedHumorPolicy.MemoryRef("m2", "j2", "秘密の合図", "合図",
                true, false, List.of("m1"), List.of("秘密"), List.of());
        del.memories.add(deleted);
        del.memories.add(derivedSummary);
        UnifiedHumorPolicy.Candidate citeDerived = new UnifiedHumorPolicy.Candidate("「秘密の合図」だね。", "inside_joke",
                "rule", List.of("m2"), List.of("合図"), "j2", 2, "after_user_finishes", true);
        List<String> vetoes = UnifiedHumorPolicy.unifiedCandidateCheck(del, citeDerived);
        assertTrue(vetoes.toString(), vetoes.contains("deleted_memory"));
        UnifiedHumorPolicy.Input grounded = new UnifiedHumorPolicy.Input();
        UnifiedHumorPolicy.Candidate claim = new UnifiedHumorPolicy.Candidate("前に言ってたよね。", "callback", "external",
                List.of(), List.of(), "", 1, "after_user_finishes", false);
        assertTrue(UnifiedHumorPolicy.unifiedCandidateCheck(grounded, claim).contains("grounding_claim_without_source"));
    }

    @Test public void persistentHumorStateSuppressesCooldownRepetitionAndHonoursExplicitFeedbackOnly() {
        UnifiedMemoryIntegrationTest.MapPersistence p = new UnifiedMemoryIntegrationTest.MapPersistence();
        HumorState state = new HumorState(() -> p);
        assertTrue(state.feedback("j1", "逆転", "positive", T));
        assertFalse("laughter_only is unknown", state.feedback("j1", "逆転", "laughter_only", T + 1));
        assertFalse("silence is unknown", state.feedback("j1", "逆転", "silence", T + 2));
        assertEquals(1, state.feedbackCount());
        assertTrue(state.cooldownAllows("逆転", "j1", T + 3));
        state.noteUsed("逆転", "大逆転、お見舞いだったね！", T + 10);
        assertFalse("14-day topic cooldown", state.cooldownAllows("逆転", "j1", T + 10 + DAY));
        assertTrue("allowed after 14 days", state.cooldownAllows("逆転", "j1", T + 10 + 15 * DAY));
        assertFalse("identical text suppressed", state.textAllowed("逆転", "大逆転、お見舞いだったね！", T + 10 + DAY));
        assertTrue("different text allowed", state.textAllowed("逆転", "別の一言", T + 10 + DAY));

        state.feedback("j2", "合図", "reject", T + 20);
        HumorState reopened = new HumorState(() -> p);
        assertTrue("explicit rejection persists", reopened.isRejected("合図", "j2"));
        assertFalse(reopened.cooldownAllows("合図", "j2", T + 100 * DAY));
        assertTrue("deleted/rejected text is purged from state", state.forgetText("合図") > 0);
        assertFalse(new HumorState(() -> p).isRejected("合図", "j2"));

        // Negative feedback twice saturates a topic; explicit positive does not undo a reject.
        assertTrue(state.feedback("j3", "失敗", "negative", T + 30));
        assertTrue(state.feedback("j3", "失敗", "negative", T + 31));
        assertTrue(new HumorState(() -> p).isRejected("失敗", "j3"));
        state.feedback("j4", "雑談", "reject", T + 40);
        state.feedback("j4", "雑談", "positive", T + 41);
        assertTrue("reject cannot be undone by feedback", new HumorState(() -> p).isRejected("雑談", "j4"));
    }

    @Test public void insideJokeDerivedFromMemoryIsCitedAndRemovedWhenSourceDeleted() {
        UnifiedMemoryIntegrationTest.MapPersistence p = new UnifiedMemoryIntegrationTest.MapPersistence();
        AtomicLong gen = new AtomicLong(1);
        MemoryLedger ledger = new MemoryLedger(() -> p, gen::get);
        MemoryLedger.Derived joke = ledger.derive("inside_joke", "「合図」の内輪ネタ", "灯台の秘密",
                List.of("entry:4", "entry:5"), List.of("#4", "#5"), T, 65, false, "L5");
        assertNotNull(joke);
        String prompt = ledger.promptContext("合図", "灯台の秘密", T + 1, 3);
        assertTrue(prompt, prompt.contains("内輪ネタ") && prompt.contains("[出典: #4, #5]"));
        gen.set(2);
        assertEquals(1, ledger.deleteEntry(4, MemoryLedger.textHash16("合図の思い出"), 2, T + 2, "user_delete"));
        assertTrue(ledger.derivedAll().isEmpty());
        assertTrue(ledger.promptContext("合図", "灯台の秘密", T + 3, 3).isEmpty());
        assertNull("deleted inside joke cannot be re-derived from a tombstoned source",
                ledger.derive("inside_joke", "再作成", "灯台の秘密", List.of("entry:4"), List.of("#4"), T + 4, 60, false, "L5"));
    }

    @Test public void silentBodyMappingUsesOnlyShippedEmbodiedBodyIds() {
        UnifiedHumorPolicy.Decision silent = new UnifiedHumorPolicy.Decision();
        silent.decision = "silent"; silent.bodyId = "awkward_pause"; silent.reason = "serious_context_silent";
        String mapped = UnifiedHumorPolicy.productBody(silent.bodyId);
        assertTrue("mapped id must exist in shipped catalog: " + mapped, EmbodiedBody.known(mapped));
        String mappedJoke = UnifiedHumorPolicy.productBody("laugh_shoulder");
        assertEquals("laugh_shoulder", mappedJoke);
        assertEquals("emotional_silence", UnifiedHumorPolicy.productBody("unknown_id"));
        List<String> presented = new ArrayList<>();
        EmbodiedBody engine = new EmbodiedBody(EmbodiedBody.Mode.B, EmbodiedBody.Preference.NORMAL,
                (animation, evidence, atMs, strength, interrupting) -> { presented.add(animation); return true; });
        assertTrue(HumorIntegration.deliverSilentBody(engine, silent, T, "アニメ", 1, false, false, 0, false));
        assertFalse("joke plan does not trigger a silent body", HumorIntegration.deliverSilentBody(engine,
                UnifiedHumorPolicy.decide(new UnifiedHumorPolicy.Input()), T, "アニメ", 1, false, false, 0, false));
        String hint = HumorIntegration.renderPromptHint(silent);
        assertTrue(hint, hint.contains("無言の身体反応"));
        UnifiedHumorPolicy.Decision refused = new UnifiedHumorPolicy.Decision(); refused.decision = "refrain";
        assertTrue(HumorIntegration.summaryJson(refused).contains("refrain"));
    }
}
