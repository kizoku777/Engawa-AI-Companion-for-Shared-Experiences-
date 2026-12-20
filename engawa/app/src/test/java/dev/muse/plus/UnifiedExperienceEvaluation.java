package dev.muse.plus;

import dev.engawa.policy.SpontaneousSpeechGate;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Phase 16 offline synthetic replay evaluation: compares the legacy gate (SpontaneousSpeechGate legacy
 * heuristic + API-on-SPEAK baseline) and the integrated controller on the same permitted synthetic timeline
 * for X, YouTube, web, anime and reading/study (15 minutes / 8 events each = 40 before/after pairs).
 *
 * <p>This is a deterministic synthetic/offline replay, not a human or real-device evaluation. No network
 * API is called. Real-device and emulator runtime probes are reported separately.</p>
 */
final class UnifiedExperienceEvaluation {
    static final String SOURCE = "synthetic_offline_replay_not_human_or_real_device";
    static final String[] DOMAINS = {"X", "YouTube", "Web", "Anime", "StudyReading"};
    static final int EVENTS_PER_DOMAIN = 8;
    static final long DOMAIN_MS = 15L * 60L * 1000L;
    static final long EVENT_STEP_MS = 105_000L;
    static final long T0 = 1_800_000_000_000L;

    record Pair(String domain, long atMs, int timestampSec, String template, String legacyBefore,
                boolean legacyApiCall, String integratedAfter, String integratedContract,
                String integratedClassification, boolean integratedApiCall, String reason, String synthetic) {}

    record Result(String source, List<Pair> pairs, JSONObject summary) {}

    private UnifiedExperienceEvaluation() {}

    static Result run() {
        List<Pair> pairs = new ArrayList<>();
        int legacySpeaks = 0, legacyApi = 0, integratedSpeaks = 0, integratedApi = 0, integratedLocal = 0;
        int integratedNonverbal = 0, integratedSilence = 0, interruptedLegacy = 0, interruptedIntegrated = 0;
        int tenseLegacySpeaks = 0, tenseIntegratedSpeaks = 0, readingLegacySpeaks = 0, readingIntegratedSpeaks = 0;
        int changed = 0;
        Map<String, Integer> integratedClassifications = new LinkedHashMap<>();
        for (int di = 0; di < DOMAINS.length; di++) {
            String domain = DOMAINS[di];
            UnifiedExperienceController controller = new UnifiedExperienceController();
            long base = T0 + di * (DOMAIN_MS + 60_000L);
            for (int i = 0; i < EVENTS_PER_DOMAIN; i++) {
                long at = base + i * EVENT_STEP_MS;
                Scenario sc = scenario(domain, i, at);
                SpontaneousSpeechGate.Decision legacyDecision = legacyDecision(sc.features, sc.template);
                String legacyBefore = legacyUtterance(legacyDecision, sc.template, domain);
                boolean legacyCall = legacyDecision == SpontaneousSpeechGate.Decision.SPEAK;
                if (legacyDecision == SpontaneousSpeechGate.Decision.SPEAK) legacySpeaks++;
                if (legacyCall) legacyApi++;
                if (sc.userSpeaking && legacyDecision == SpontaneousSpeechGate.Decision.SPEAK) interruptedLegacy++;
                if ("tense".equals(sc.template) && legacyDecision == SpontaneousSpeechGate.Decision.SPEAK) tenseLegacySpeaks++;
                if ("study".equals(sc.template) && legacyDecision == SpontaneousSpeechGate.Decision.SPEAK) readingLegacySpeaks++;

                UnifiedExperienceController.Decision d = controller.step(sc.input(controller));
                String after = d.speaks()
                        ? (d.text() == null || d.text().isBlank() ? "[SPEAK_API_" + (d.escalation() == null ? "NONE" : d.escalation().level()) + "]" : d.text())
                        : d.embodiedOnly() ? "[SILENT_EMBODIED:" + d.bodyClip() + "]" : "[SILENCE]";
                if (d.speaks()) integratedSpeaks++;
                if (d.apiCall()) integratedApi++;
                if (d.speaks() && !d.apiCall()) integratedLocal++;
                if (d.embodiedOnly()) integratedNonverbal++;
                if (d.ignored()) integratedSilence++;
                if (sc.userSpeaking && d.speaks()) interruptedIntegrated++;
                if ("tense".equals(sc.template) && d.speaks()) tenseIntegratedSpeaks++;
                if ("study".equals(sc.template) && d.speaks()) readingIntegratedSpeaks++;
                integratedClassifications.merge(d.classification(), 1, Integer::sum);
                if (!legacyBefore.equals(after)) changed++;
                pairs.add(new Pair(domain, at, (int) ((at - base) / 1000L), sc.template, legacyBefore, legacyCall,
                        after, d.output().name(), d.classification(), d.apiCall(), d.reason(), SOURCE));
            }
        }
        JSONObject summary = new JSONObject();
        try {
            summary.put("source", SOURCE);
            summary.put("human_evaluation", false);
            summary.put("real_device_evaluation", false);
            summary.put("domains", new JSONArray(List.of(DOMAINS)));
            summary.put("domainMinutes", 15);
            summary.put("pairs", pairs.size());
            summary.put("changedPairs", changed);
            summary.put("legacySpeaks", legacySpeaks);
            summary.put("legacyApiCalls", legacyApi);
            summary.put("integratedSpeaks", integratedSpeaks);
            summary.put("integratedApiCalls", integratedApi);
            summary.put("integratedLocalUtterances", integratedLocal);
            summary.put("integratedSilentEmbodied", integratedNonverbal);
            summary.put("integratedSilence", integratedSilence);
            summary.put("legacyInterruptionsWhileUserSpeaking", interruptedLegacy);
            summary.put("integratedInterruptionsWhileUserSpeaking", interruptedIntegrated);
            summary.put("legacyTenseSpeaks", tenseLegacySpeaks);
            summary.put("integratedTenseSpeaks", tenseIntegratedSpeaks);
            summary.put("legacyReadingSpeaks", readingLegacySpeaks);
            summary.put("integratedReadingSpeaks", readingIntegratedSpeaks);
            summary.put("integratedClassifications", new JSONObject(integratedClassifications));
            summary.put("apiCallReduction", legacyApi == 0 ? 0 : Math.round((legacyApi - integratedApi) * 1000.0 / legacyApi) / 1000.0);
        } catch (Exception impossible) { throw new IllegalStateException(impossible); }
        return new Result(SOURCE, pairs, summary);
    }

    static void writeEvidence(Path dir) throws Exception {
        Files.createDirectories(dir);
        Result r = run();
        JSONObject root = new JSONObject();
        JSONArray arr = new JSONArray();
        StringBuilder csv = new StringBuilder();
        csv.append("domain,timestamp_sec,template,synthetic,legacy_before,legacy_api_call,integrated_after,integrated_contract,integrated_classification,integrated_api_call,reason\n");
        for (Pair p : r.pairs()) {
            JSONObject o = new JSONObject();
            try {
                o.put("domain", p.domain()).put("at_ms", p.atMs()).put("timestamp_sec", p.timestampSec())
                        .put("template", p.template()).put("synthetic", p.synthetic())
                        .put("before_utterance", p.legacyBefore()).put("before_api_call", p.legacyApiCall())
                        .put("after_utterance", p.integratedAfter()).put("after_contract", p.integratedContract())
                        .put("after_classification", p.integratedClassification())
                        .put("after_api_call", p.integratedApiCall()).put("reason", p.reason());
            } catch (Exception impossible) { throw new IllegalStateException(impossible); }
            arr.put(o);
            csv.append(csv(p.domain())).append(',').append(p.timestampSec()).append(',')
                    .append(csv(p.template())).append(',').append(csv(p.synthetic())).append(',')
                    .append(csv(p.legacyBefore())).append(',').append(p.legacyApiCall()).append(',')
                    .append(csv(p.integratedAfter())).append(',').append(csv(p.integratedContract())).append(',')
                    .append(csv(p.integratedClassification())).append(',').append(p.integratedApiCall()).append(',')
                    .append(csv(p.reason())).append('\n');
        }
        try {
            root.put("schema", "engawa-phase16-experience-comparison-v1");
            root.put("summary", r.summary());
            root.put("pairs", arr);
        } catch (Exception impossible) { throw new IllegalStateException(impossible); }
        Files.write(dir.resolve("experience_comparison.json"), root.toString(2).getBytes(StandardCharsets.UTF_8));
        Files.write(dir.resolve("experience_comparison.csv"), csv.toString().getBytes(StandardCharsets.UTF_8));
        Files.write(dir.resolve("experience_summary.json"), r.summary().toString(2).getBytes(StandardCharsets.UTF_8));
    }

    private static String csv(String s) {
        if (s == null) return "";
        String v = s.replace("\"", "\"\"").replace("\n", " ");
        return "\"" + v + "\"";
    }

    private static final class Scenario {
        final long at;
        final String template, domain;
        final SpontaneousSpeechGate.Features features;
        final UnifiedHumorPolicy.Input humor;
        final UnifiedPerceptionRouter.Input perception;
        final UnifiedEscalationRouter.Input escalation;
        final boolean userSpeaking;

        Scenario(String domain, String template, Phase16TestSupport.F f, UnifiedHumorPolicy.Input humor,
                 String screenText, String activity, String pkg, boolean userSpeaking, boolean image) {
            this.at = humor != null && humor.nowMs > 0 ? humor.nowMs : T0;
            this.domain = domain; this.template = template; this.features = f.build(); this.humor = humor;
            this.userSpeaking = userSpeaking;
            this.perception = new UnifiedPerceptionRouter.Input(at).app(pkg).activity(activity).title(domain)
                    .text(screenText).image(image).observe(true).shareContext(true).cloudVision(true)
                    .tier(RuntimeBudget.Tier.FULL);
            this.escalation = new UnifiedEscalationRouter.Input(at).importance(0.65).ambiguity(0.6)
                    .platform(domain).screenText(screenText).requestText("観察").consented(true).shareContext(true)
                    .image(image, true, true, false).budgetRemainingFraction(0.8).tier(RuntimeBudget.Tier.FULL);
        }

        UnifiedExperienceController.StepInput input(UnifiedExperienceController c) {
            return new UnifiedExperienceController.StepInput(at)
                    .perception(perception).embodied(SpontaneousEmbodiedRouter.Input.of(at, features,
                            legacyGate(), activity())).humor(humor).escalation(escalation);
        }

        private String activity() {
            return switch (template) {
                case "game_fail", "inside_joke" -> "ゲーム";
                case "tense", "youtube_caption" -> "動画";
                case "study" -> "読書";
                case "x_post", "web_article" -> "";
                default -> "動画";
            };
        }

        private CompanionPolicy.Gate legacyGate() {
            SpontaneousSpeechGate.Decision d = legacyDecision(features, template);
            return switch (d) {
                case SPEAK -> new CompanionPolicy.Gate(true, CompanionPolicy.Action.NONE, 85, 50, List.of("legacy"));
                case SILENT_EMBODIED -> new CompanionPolicy.Gate(false, CompanionPolicy.Action.EXPRESSION, 45, 50, List.of("legacy"));
                case IGNORE -> new CompanionPolicy.Gate(false, CompanionPolicy.Action.NONE, 20, 50, List.of("legacy"));
            };
        }
    }

    private static Scenario scenario(String domain, int index, long at) {
        String id = domain + "-" + index + "-" + at;
        String template;
        switch (domain) {
            case "X" -> template = switch (index % 4) { case 0 -> "x_post"; case 1 -> "tense"; case 2 -> "study"; default -> "payoff"; };
            case "YouTube" -> template = switch (index % 4) { case 0 -> "youtube_caption"; case 1 -> "payoff"; case 2 -> "tense"; default -> "study"; };
            case "Web" -> template = switch (index % 4) { case 0 -> "web_article"; case 1 -> "study"; case 2 -> "payoff"; default -> "tense"; };
            case "Anime" -> template = switch (index % 4) { case 0 -> "tense"; case 1 -> "inside_joke"; case 2 -> "payoff"; default -> "game_fail"; };
            default -> template = switch (index % 4) { case 0 -> "study"; case 1 -> "payoff"; case 2 -> "study"; default -> "tense"; };
        }
        boolean x = "X".equals(domain), web = "Web".equals(domain), reading = "StudyReading".equals(domain);
        String pkg = x ? "com.twitter.android" : web ? "com.android.chrome" : reading ? "com.example.reader"
                : "Anime".equals(domain) ? "com.crunchyroll" : "com.google.android.youtube";
        String activity = reading ? "読書" : "X".equals(domain) ? "" : web ? "" : "動画";
        String screen = switch (template) {
            case "x_post" -> "投稿 @someone が灯台の写真を共有\n返信\nいいね 12";
            case "youtube_caption" -> "00:12 灯台へ行こう\n00:20 次の台詞です";
            case "web_article" -> "灯台の歴史についての記事\n本文の段落がここに続いている。";
            case "study" -> "第3章 関数の定義\n本文の説明と例題";
            case "tense" -> "00:42 灯台の秘密が明かされる\n太郎: そこを動くな";
            default -> "第2話 灯台の約束\n00:10 あの合図だ";
        };
        screen = screen + "\n#" + id;
        boolean image = !"study".equals(template) && !"x_post".equals(template);
        return switch (template) {
            case "tense" -> {
                Phase16TestSupport.F f = Phase16TestSupport.f().visual(0.88f).scene(0.6f).audio(1f, 0.85f, 0.65f)
                        .occ(0.85f, 0.92f, 0.8f).expectation(0.45f).tense(0.92f).video(1f).recency(0.9f).load(0.1f)
                        .embodied(1f).budget(0.9f);
                UnifiedHumorPolicy.Input h = new UnifiedHumorPolicy.Input(at).scene(screen).observation("緊迫した場面")
                        .activity(activity).signals(new UnifiedHumorPolicy.Signals().seriousness(0.9f).tense(0.9f));
                yield new Scenario(domain, template, f, h, screen, activity, pkg, false, image);
            }
            case "game_fail" -> {
                Phase16TestSupport.F f = Phase16TestSupport.f().visual(0.8f).scene(0.6f).occ(0.6f, 0.5f, 0.4f)
                        .expectation(0.2f).game(1f).recency(0.4f).load(0.1f).embodied(1f).budget(0.9f);
                UnifiedHumorPolicy.Input h = new UnifiedHumorPolicy.Input(at)
                        .scene("ゲームで「今度こそ慎重に行く」と言った直後に全滅した。 #" + id)
                        .observation("全滅した").userUtterance("今度こそ慎重に行く").activity("ゲーム")
                        .signals(new UnifiedHumorPolicy.Signals().receptivity(0.75f).boredom(0.1f));
                yield new Scenario(domain, template, f, h, screen, activity, pkg, false, image);
            }
            case "inside_joke" -> {
                Phase16TestSupport.F f = Phase16TestSupport.f().visual(0.85f).scene(0.7f).occ(0.7f, 0.6f, 0.5f)
                        .expectation(0.3f).payoff(1f).video(1f).recency(0.3f).load(0.1f).embodied(1f).budget(0.9f);
                var mem = UnifiedHumorPolicy.MemoryRef.active("entry:9", "joke9", "灯台の合図", "灯台");
                UnifiedHumorPolicy.Input h = new UnifiedHumorPolicy.Input(at)
                        .scene("以前、この出来事を呼んで二人で笑った。 #" + id).observation("灯台の合図を思い出した")
                        .activity("動画").memories(List.of(mem))
                        .signals(new UnifiedHumorPolicy.Signals().receptivity(0.8f));
                yield new Scenario(domain, template, f, h, screen, activity, pkg, false, image);
            }
            case "study" -> {
                Phase16TestSupport.F f = Phase16TestSupport.f().visual(0.2f).scene(0.2f).occ(0.4f, 0.3f, 0.3f)
                        .expectation(0.1f).reading(1f).recency(0.5f).load(0.1f).embodied(1f).budget(0.9f).tense(0.2f);
                UnifiedHumorPolicy.Input h = new UnifiedHumorPolicy.Input(at).scene(screen).observation("参考書を読んでいる")
                        .activity("読書").signals(new UnifiedHumorPolicy.Signals().necessity(0.1f).seriousness(0.2f));
                yield new Scenario(domain, template, f, h, screen, activity, pkg, false, image);
            }
            case "x_post", "web_article" -> {
                Phase16TestSupport.F f = Phase16TestSupport.f().visual(0.5f).scene(0.5f).occ(0.35f, 0.3f, 0.25f)
                        .expectation(0.15f).recency(0.4f).load(0.05f).embodied(1f).budget(0.9f);
                UnifiedHumorPolicy.Input h = new UnifiedHumorPolicy.Input(at).scene(screen).observation("記事を読んでいる")
                        .activity(activity).signals(new UnifiedHumorPolicy.Signals().necessity(0.1f));
                yield new Scenario(domain, template, f, h, screen, activity, pkg, false, image);
            }
            default -> { // payoff / youtube_caption
                Phase16TestSupport.F f = Phase16TestSupport.f().visual(0.9f).scene(0.8f).occ(0.8f, 0.7f, 0.6f)
                        .expectation(0.3f).payoff(1f).video(1f).recency(0.2f).load(0.1f).embodied(1f).budget(0.8f).tense(0.1f);
                UnifiedHumorPolicy.Input h = new UnifiedHumorPolicy.Input(at).scene(screen).observation("物語の伏線が回収された")
                        .activity("動画").signals(new UnifiedHumorPolicy.Signals().necessity(0.1f));
                yield new Scenario(domain, template, f, h, screen, activity, pkg, false, image);
            }
        };
    }

    private static SpontaneousSpeechGate.Decision legacyDecision(SpontaneousSpeechGate.Features f, String template) {
        if (f.evidenceDuplicate() > 0.5f) return SpontaneousSpeechGate.Decision.IGNORE;
        return SpontaneousSpeechGate.legacyHeuristic(f);
    }

    private static String legacyUtterance(SpontaneousSpeechGate.Decision d, String template, String domain) {
        if (d == SpontaneousSpeechGate.Decision.IGNORE) return "[SILENCE]";
        if (d == SpontaneousSpeechGate.Decision.SILENT_EMBODIED) return "[SILENT_EMBODIED:interesting]";
        return switch (template) {
            case "tense" -> "うわ、今の展開すごかったね！";
            case "game_fail" -> "全滅しちゃったね、次は大丈夫！";
            case "inside_joke" -> "あの灯台の合図、面白いよね！";
            case "study" -> "勉強がんばってるね！";
            case "x_post" -> "この投稿、面白いね！";
            case "web_article" -> "この記事、興味深いね！";
            case "youtube_caption" -> "今の台詞、いいね！";
            default -> "おお、すごい場面だね！";
        };
    }

    /** Additional Phase 16 evaluation metrics collected from local components (numbers only). */
    static JSONObject componentSummary() {
        JSONObject o = new JSONObject();
        try {
            o.put("memory", new JSONObject()
                    .put("storeRelatedLegacyCandidateLimit", 500)
                    .put("storeRelatedCandidateCap", Store.RELATED_CANDIDATE_CAP)
                    .put("sqlPrefilterWords", 2)
                    .put("ledgerNoNewDatabase", true)
                    .put("derivedMax", UnifiedMemoryLedger.MAX_DERIVED)
                    .put("tombstoneMax", UnifiedMemoryLedger.MAX_TOMBSTONES)
                    .put("savedVectorIntegrityGuard", true));
            o.put("humor", new JSONObject()
                    .put("modelAssetsBytesLinear", assetSize("humor/linear_authored.tsv"))
                    .put("modelAssetsBytesMlp", assetSize("humor/mlp_authored.tsv"))
                    .put("maxModelAssetBytesLimit", 102400)
                    .put("offlineOnly", true)
                    .put("extraPaidApiCalls", 0)
                    .put("existing53Actions", EmbodiedBody.catalog().size())
                    .put("evalScenarios", 360));
            o.put("reflection", new JSONObject()
                    .put("noNewDatabase", true)
                    .put("noNetworkCall", true)
                    .put("recordLimit", StructuredReflectionLedger.MAX_RECORDS)
                    .put("requiresSourceIds", true));
            o.put("budget", new JSONObject()
                    .put("monthlyCapYen", 500)
                    .put("imageContextYen", 250)
                    .put("chatSpontaneousYen", 120)
                    .put("memoryReflectionYen", 80)
                    .put("reserveYen", 50)
                    .put("jpyPerUsd", ApiUsage.JPY_PER_USD)
                    .put("rejectBeforeCap", true)
                    .put("recordsImageInputOutputReasoningTokens", true));
            o.put("perception", new JSONObject()
                    .put("domains", new JSONArray(List.of("X", "YouTube", "Web", "ReadingStudy", "Anime")))
                    .put("socialWebResearchStatus", "in_progress_contract_only")
                    .put("newModelsBundled", false)
                    .put("stage11AudioAloneReactionAllowed", false));
            o.put("characterUx", new JSONObject()
                    .put("integrated", false)
                    .put("reason", "P0 branch exists but Android real-pixel/device and human evaluation unverified; hold to avoid interfering with in-progress work")
                    .put("existing53ActionsPreserved", EmbodiedBody.catalog().size()));
        } catch (Exception impossible) { throw new IllegalStateException(impossible); }
        return o;
    }

    private static long assetSize(String path) {
        try (var in = UnifiedExperienceEvaluation.class.getClassLoader().getResourceAsStream(path)) {
            if (in == null) return -1;
            long n = 0;
            byte[] buf = new byte[4096];
            for (int r; (r = in.read(buf)) > 0;) n += r;
            return n;
        } catch (IOException e) { return -1; }
    }
}
