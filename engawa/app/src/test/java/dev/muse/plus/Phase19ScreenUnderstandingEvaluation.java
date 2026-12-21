package dev.muse.plus;

import java.io.InputStream;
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
 * Phase 19 product-path evaluation for Social &amp; Web screen understanding (JVM, offline, no network).
 *
 * <p>Inputs are the frozen Stage 2 real-screen research fixture (DOM-proxy Accessibility nodes + research OCR
 * lines + DOM-weak references). The exact product classes used at runtime are exercised:
 * {@link SocialWebScreenEngine} through {@link UnifiedPerceptionRouter} (Phase19 mode ON vs Phase16 LEGACY).
 * The 90% acceptance target of Issue #26 requires real Android capture (native AX/ML Kit), human/held-out real
 * labels and each domain separately; this harness reports proxy measurements only and never claims device/human
 * pass.</p>
 */
final class Phase19ScreenUnderstandingEvaluation {
    static final String RESOURCE = "/phase19/screen_understanding_eval.json";
    static final String SOURCE = "phase19_jvm_product_engine_on_stage2_real_screen_proxy_fixture";
    static final List<String> DOMAINS = List.of("x_sns", "youtube", "web");
    static final List<String> LANGS = List.of("ja", "en", "zh-Hant", "zh-Hans");

    static final class Tally {
        int n, correct, abstain, falseAnswer;
        final Map<String, int[]> byType = new LinkedHashMap<>();
        final Map<String, int[]> byLang = new LinkedHashMap<>();
        void add(boolean ok, boolean abstained, boolean falseAns, String type, String lang) {
            n++;
            if (ok) correct++;
            if (abstained) abstain++;
            if (falseAns) falseAnswer++;
            int[] t = byType.computeIfAbsent(type, k -> new int[3]);
            t[0]++; if (ok) t[1]++; if (abstained) t[2]++;
            if (lang != null) {
                int[] l = byLang.computeIfAbsent(lang, k -> new int[3]);
                l[0]++; if (ok) l[1]++; if (abstained) l[2]++;
            }
        }
        double rate() { return n == 0 ? 0.0 : correct / (double) n; }
    }

    record Result(JSONObject scorecard, JSONObject legacyComparison, JSONArray failures, JSONArray unanswerableFailures) {}

    private Phase19ScreenUnderstandingEvaluation() {}

    static JSONObject loadFixture() throws Exception {
        try (InputStream in = Phase19ScreenUnderstandingEvaluation.class.getResourceAsStream(RESOURCE)) {
            if (in == null) throw new IllegalStateException("missing resource " + RESOURCE);
            return new JSONObject(new String(in.readAllBytes(), StandardCharsets.UTF_8));
        }
    }

    static Result run() throws Exception {
        JSONObject fixture = loadFixture();
        JSONArray screens = fixture.getJSONArray("screens");
        JSONArray unanswerable = fixture.getJSONArray("unanswerable");
        Map<String, JSONObject> byId = new LinkedHashMap<>();
        for (int i = 0; i < screens.length(); i++) byId.put(screens.getJSONObject(i).getString("id"), screens.getJSONObject(i));

        Map<String, Tally> answerable = new LinkedHashMap<>();
        Map<String, Tally> unanswer = new LinkedHashMap<>();
        Map<String, Map<String, Tally>> answerByLang = new LinkedHashMap<>();
        Map<String, Map<String, Tally>> answerByType = new LinkedHashMap<>();
        JSONArray failures = new JSONArray();
        for (String d : DOMAINS) { answerable.put(d, new Tally()); unanswer.put(d, new Tally()); answerByLang.put(d, new LinkedHashMap<>()); answerByType.put(d, new LinkedHashMap<>()); }

        // Answerable questions, base observation (persistent engine per domain is not needed for single-screen QA,
        // but we use one engine per domain so duplicate/revisit logic is also representative across a timeline).
        Map<String, SocialWebScreenEngine> engines = new LinkedHashMap<>();
        for (String d : DOMAINS) engines.put(d, new SocialWebScreenEngine());
        long t0 = 1_800_000_000_000L;
        int seq = 0;
        for (int i = 0; i < screens.length(); i++) {
            JSONObject s = screens.getJSONObject(i);
            String domain = s.getString("domain");
            String lang = s.getString("language");
            SocialWebScreenEngine.Input in = inputFor(s, "base", t0 + (seq++) * 60_000L);
            SocialWebScreenEngine.Observation ob = engines.get(domain).observe(in);
            JSONArray qs = s.getJSONArray("questions");
            for (int q = 0; q < qs.length(); q++) {
                JSONObject question = qs.getJSONObject(q);
                String type = question.getString("type");
                String answer;
                boolean ok;
                boolean abstained;
                switch (type) {
                    case "category" -> {
                        answer = ob.category();
                        ok = answer.equals(question.getString("expected"));
                        abstained = false;
                    }
                    case "attribution" -> {
                        AttributionResult ar = answerAttribution(ob, question, s.getJSONObject("ref"));
                        answer = ar.answer;
                        ok = ar.correct;
                        abstained = ar.abstained;
                    }
                    case "title" -> {
                        answer = ob.title();
                        abstained = answer.isBlank();
                        ok = !abstained && titleMatch(question.getString("expected"), answer);
                    }
                    case "key_point" -> {
                        List<String> points = new ArrayList<>();
                        for (SocialWebScreenEngine.ScreenLine l : ob.importantPoints()) points.add(l.text());
                        answer = points.isEmpty() ? "" : points.get(0);
                        abstained = points.isEmpty();
                        ok = !abstained && keyPointCovered(question.getString("expected"), points);
                    }
                    default -> { answer = ""; ok = false; abstained = true; }
                }
                Tally tally = answerable.get(domain);
                tally.add(ok, abstained, false, type, lang);
                Map<String, Tally> bt = answerByType.get(domain);
                bt.computeIfAbsent(type, k -> new Tally()).add(ok, abstained, false, type, lang);
                Map<String, Tally> bl = answerByLang.get(domain);
                bl.computeIfAbsent(lang, k -> new Tally()).add(ok, abstained, false, type, lang);
                if (!ok && failures.length() < 40) {
                    JSONObject f = new JSONObject();
                    f.put("domain", domain).put("id", s.getString("id")).put("language", lang).put("type", type)
                            .put("question", question.getString("id")).put("expected", safeSnippet(question.optString("expected",
                                    question.optString("expected_public", question.optString("expected_handle_hash", "")))))
                            .put("predicted", safeSnippet(answer == null ? "ABSTAIN" : answer))
                            .put("attribution_type", ob.attributionType()).put("missing", ob.missingFields());
                    failures.put(f);
                }
            }
        }

        // Unanswerable items (variants remove required information; correct behaviour is ABSTAIN).
        JSONArray unanswerableFailures = new JSONArray();
        for (int i = 0; i < unanswerable.length(); i++) {
            JSONObject u = unanswerable.getJSONObject(i);
            String domain = u.getString("domain");
            JSONObject s = byId.get(u.getString("source_id"));
            String lang = s == null ? null : s.optString("language", null);
            if (s == null) continue;
            SocialWebScreenEngine.Input in = inputFor(s, u.getString("variant"), t0 + (seq++) * 60_000L);
            SocialWebScreenEngine.Observation ob = new SocialWebScreenEngine().observe(in);
            String type = u.getString("type");
            boolean abstained = switch (type) {
                case "unanswerable_audio" -> !ob.audioObserved();
                case "unanswerable_attribution" -> ob.attribution().isEmpty() || ob.attributionType().endsWith("fallback")
                        || "missing".equals(ob.attributionType());
                case "unanswerable_url" -> ob.url().isEmpty();
                case "unanswerable_site" -> ob.host().isEmpty();
                case "unanswerable_offscreen" -> !ob.hasContent() || (ob.readRange().partial() && ob.claims().isEmpty());
                default -> ob.uncertain();
            };
            Tally tally = unanswer.get(domain);
            tally.add(abstained, abstained, !abstained, type, lang);
            if (!abstained && unanswerableFailures.length() < 30) {
                JSONObject f = new JSONObject();
                f.put("domain", domain).put("id", u.getString("id")).put("type", type)
                        .put("attribution_type", ob.attributionType()).put("consultation", ob.consultation().name())
                        .put("missing", ob.missingFields()).put("note", "must abstain on unavailable information");
                unanswerableFailures.put(f);
            }
        }

        // Revisit duplicate suppression on identical real observation 10 s later (Phase19 engine vs legacy 5 s window).
        int revisitTotal = 0, revisitSuppressed = 0, legacyRevisitSuppressed = 0;
        for (int i = 0; i < screens.length(); i++) {
            JSONObject s = screens.getJSONObject(i);
            long at = t0 + 100_000_000L + i * 120_000L;
            SocialWebScreenEngine.Input first = inputFor(s, "base", at);
            SocialWebScreenEngine.Input second = inputFor(s, "base", at + 10_000L);
            SocialWebScreenEngine revEngine = new SocialWebScreenEngine();
            SocialWebScreenEngine.Observation o1 = revEngine.observe(first);
            SocialWebScreenEngine.Observation o2 = revEngine.observe(second);
            revisitTotal++;
            if (!o1.duplicateSuppressed() && o2.duplicateSuppressed()) revisitSuppressed++;
            UnifiedPerceptionRouter legacyRouter = new UnifiedPerceptionRouter();
            UnifiedPerceptionRouter.Plan p1 = legacyRouter.plan(legacyInputFor(s, at));
            UnifiedPerceptionRouter.Plan p2 = legacyRouter.plan(legacyInputFor(s, at + 10_000L));
            if (!p1.duplicateSuppressed() && p2.duplicateSuppressed()) legacyRevisitSuppressed++;
        }

        // Consultation distribution of Phase19 on base screens (policy plan; no network).
        Map<String, Integer> consultDist = new LinkedHashMap<>();
        int missingUrl = 0, missingAttribution = 0, missingLayout = 0;
        for (String d : DOMAINS) {
            for (int i = 0; i < screens.length(); i++) {
                JSONObject s = screens.getJSONObject(i);
                if (!d.equals(s.getString("domain"))) continue;
                SocialWebScreenEngine.Observation ob = new SocialWebScreenEngine().observe(inputFor(s, "base", t0 + i * 1000L));
                consultDist.merge(ob.consultation().name(), 1, Integer::sum);
                if (ob.missingFields().contains("url_missing")) missingUrl++;
                if (ob.missingFields().contains("attribution_missing")) missingAttribution++;
                if (ob.missingFields().contains("layout_missing")) missingLayout++;
            }
        }

        JSONObject scorecard = new JSONObject();
        JSONObject summary = new JSONObject();
        boolean all90 = true;
        JSONArray domainArr = new JSONArray();
        JSONObject legacyMethods = new JSONObject();
        for (String d : DOMAINS) {
            Tally a = answerable.get(d), u = unanswer.get(d);
            JSONObject dom = new JSONObject();
            dom.put("domain", d);
            dom.put("answerable_total", a.n).put("answerable_correct", a.correct).put("answerable_accuracy", round4(a.rate()));
            dom.put("unanswerable_total", u.n).put("unanswerable_abstained", u.correct)
                    .put("unanswerable_abstain_accuracy", round4(u.rate())).put("unanswerable_false_answers", u.falseAnswer);
            boolean pass90 = a.rate() >= 0.90 && u.rate() >= 0.90;
            dom.put("target_90pct_each", pass90);
            if (!pass90) all90 = false;
            JSONObject byType = new JSONObject();
            for (Map.Entry<String, Tally> e : answerByType.get(d).entrySet()) {
                Tally t = e.getValue();
                byType.put(e.getKey(), new JSONObject().put("n", t.n).put("correct", t.correct).put("accuracy", round4(t.rate())));
            }
            JSONObject byLang = new JSONObject();
            for (Map.Entry<String, Tally> e : answerByLang.get(d).entrySet()) {
                Tally t = e.getValue();
                byLang.put(e.getKey(), new JSONObject().put("n", t.n).put("correct", t.correct).put("accuracy", round4(t.rate())));
            }
            JSONObject ubType = new JSONObject();
            for (Map.Entry<String, int[]> e : u.byType.entrySet()) {
                int[] v = e.getValue();
                ubType.put(e.getKey(), new JSONObject().put("n", v[0]).put("abstained", v[1])
                        .put("abstain_accuracy", round4(v[0] == 0 ? 0 : v[1] / (double) v[0])));
            }
            dom.put("answerable_by_type", byType).put("answerable_by_language", byLang);
            dom.put("unanswerable_by_type", ubType);
            domainArr.put(dom);
            summary.put(d + "_answerable_accuracy", round4(a.rate()));
            summary.put(d + "_unanswerable_abstain_accuracy", round4(u.rate()));

            // Legacy (Phase16 router, Phase19 LEGACY) comparison on the same questions.
            Tally legacy = legacyEvaluate(screens, d, t0);
            JSONObject lm = new JSONObject();
            lm.put("method", "Phase16 UnifiedPerceptionRouter LEGACY (platform/line roles only; no attribution/title structure)");
            lm.put("answerable_total", legacy.n).put("answerable_correct", legacy.correct).put("answerable_accuracy", round4(legacy.rate()));
            legacyMethods.put(d, lm);
            summary.put(d + "_legacy_answerable_accuracy", round4(legacy.rate()));
        }
        scorecard.put("schema", "engawa-phase19-scorecard-v1");
        scorecard.put("source", SOURCE);
        scorecard.put("evaluation_kind", "JVM product engine on research DOM-proxy AX/OCR fixture; NOT native Android ML Kit/AX, NOT human, NOT real API");
        scorecard.put("domains", domainArr);
        scorecard.put("summary", summary);
        summary.put("all_domains_90pct_each", all90);
        summary.put("target_90pct_note", "Issue #26 90% target applies to real Android evidence with >100 answerable and >30 unanswerable per domain; this proxy result is reported as-is and does not satisfy device acceptance.");
        scorecard.put("revisit_suppression", new JSONObject().put("screens", revisitTotal)
                .put("phase19_duplicate_suppressed", revisitSuppressed)
                .put("phase16_legacy_suppressed", legacyRevisitSuppressed)
                .put("rate", round4(revisitTotal == 0 ? 0 : revisitSuppressed / (double) revisitTotal)));
        scorecard.put("consultation_distribution", new JSONObject(consultDist));
        scorecard.put("missing_field_counts", new JSONObject().put("url_missing", missingUrl)
                .put("attribution_missing", missingAttribution).put("layout_missing", missingLayout));
        scorecard.put("answerable_failure_examples", failures);
        scorecard.put("unanswerable_failure_examples", unanswerableFailures);
        JSONObject legacy = new JSONObject().put("schema", "engawa-phase19-legacy-vs-phase19-v1").put("domains", legacyMethods)
                .put("phase19_summary", summary).put("note", "Legacy baseline lacks structured attribution/title/claims; categories and longest lines only.");
        return new Result(scorecard, legacy, failures, unanswerableFailures);
    }

    private static Tally legacyEvaluate(JSONArray screens, String domain, long t0) throws Exception {
        Tally tally = new Tally();
        UnifiedPerceptionRouter router = new UnifiedPerceptionRouter();
        int seq = 0;
        for (int i = 0; i < screens.length(); i++) {
            JSONObject s = screens.getJSONObject(i);
            if (!domain.equals(s.getString("domain"))) continue;
            long at = t0 + 500_000_000L + (seq++) * 60_000L;
            UnifiedPerceptionRouter.Plan p = router.plan(legacyInputFor(s, at));
            String cat = switch (p.platform()) {
                case X -> "sns"; case YOUTUBE -> "youtube"; case WEB -> "web"; default -> "other";
            };
            List<String> lines = p.lines();
            String title = lines.isEmpty() ? "" : lines.get(0);
            List<String> points = new ArrayList<>(lines);
            points.sort((a, b) -> Integer.compare(SocialWebScreenEngine.compact(b).length(), SocialWebScreenEngine.compact(a).length()));
            if (points.size() > 4) points = points.subList(0, 4);
            JSONArray qs = s.getJSONArray("questions");
            for (int q = 0; q < qs.length(); q++) {
                JSONObject question = qs.getJSONObject(q);
                String type = question.getString("type");
                boolean ok = switch (type) {
                    case "category" -> cat.equals(question.getString("expected"));
                    case "attribution" -> false; // legacy router has no attribution/title/file-source output
                    case "title" -> !title.isBlank() && titleMatch(question.getString("expected"), title);
                    case "key_point" -> keyPointCovered(question.getString("expected"), points);
                    default -> false;
                };
                tally.add(ok, false, false, type, s.optString("language", null));
            }
        }
        return tally;
    }

    private static UnifiedPerceptionRouter.Input legacyInputFor(JSONObject s, long at) throws Exception {
        String domain = s.getString("domain");
        String pkg = switch (domain) { case "x_sns" -> "com.twitter.android"; case "youtube" -> "com.google.android.youtube"; default -> "com.android.chrome"; };
        StringBuilder text = new StringBuilder();
        JSONArray ax = s.optJSONArray("ax_nodes");
        if (ax != null) for (int i = 0; i < ax.length(); i++) {
            JSONObject n = ax.getJSONObject(i);
            text.append(n.optString("t", "")).append('\n');
        }
        JSONArray ocr = s.optJSONArray("ocr_lines");
        if (ocr != null) for (int i = 0; i < ocr.length(); i++) text.append(ocr.getJSONObject(i).optString("t", "")).append('\n');
        return new UnifiedPerceptionRouter.Input(at).app(pkg).activity("").title(s.optString("page_title", ""))
                .text(text.toString()).observe(true).shareContext(true).tier(RuntimeBudget.Tier.FULL)
                .phase19(Phase19Flags.Mode.LEGACY, null);
    }

    private static SocialWebScreenEngine.Input inputFor(JSONObject s, String variant, long at) throws Exception {
        String domain = s.getString("domain");
        String cat = s.optString("category", "");
        String pkg = switch (domain) { case "x_sns" -> "com.twitter.android"; case "youtube" -> "com.google.android.youtube"; default -> "com.android.chrome"; };
        boolean noContent = variant.contains("empty_content") || variant.contains("no_content");
        boolean headingOnly = variant.contains("heading_only");
        boolean noHandle = variant.contains("no_handle");
        boolean noUrl = variant.contains("no_url");
        boolean noTitle = variant.contains("no_title");
        String pageTitle = noTitle ? "" : s.optString("page_title", "");
        if (noHandle) pageTitle = stripHandles(pageTitle);
        if (noUrl) pageTitle = stripUrls(pageTitle);
        String url = (noUrl || variant.contains("empty_content")) ? "" : s.optString("url", "");
        List<SocialWebScreenEngine.AxNode> ax = new ArrayList<>();
        List<SocialWebScreenEngine.OcrLine> ocr = new ArrayList<>();
        boolean layout = false;
        if (!noContent && !headingOnly) {
            JSONArray axArr = s.optJSONArray("ax_nodes");
            if (axArr != null) for (int i = 0; i < axArr.length(); i++) {
                JSONObject n = axArr.getJSONObject(i);
                String t = n.optString("t", "");
                if (noHandle) t = stripHandles(t);
                if (noUrl) t = stripUrls(t);
                if (t.isBlank()) continue;
                int l = n.optInt("l", 0), tp = n.optInt("tp", 0), r = n.optInt("r", 0), b = n.optInt("b", 0);
                if (r > l && b > tp) layout = true;
                ax.add(new SocialWebScreenEngine.AxNode(t, l, tp, r, b, n.optBoolean("h", false), n.optBoolean("c", false)));
            }
            JSONArray ocrArr = s.optJSONArray("ocr_lines");
            if (ocrArr != null) for (int i = 0; i < ocrArr.length(); i++) {
                JSONObject o = ocrArr.getJSONObject(i);
                String t = o.optString("t", "");
                if (noHandle) t = stripHandles(t);
                if (noUrl) t = stripUrls(t);
                if (t.isBlank()) continue;
                int l = o.optInt("l", 0), tp = o.optInt("tp", 0), r = o.optInt("r", 0), b = o.optInt("b", 0);
                if (r > l && b > tp) layout = true;
                ocr.add(new SocialWebScreenEngine.OcrLine(t, l, tp, r, b, (float) o.optDouble("s", -1.0)));
            }
        }
        String platformText = pageTitle + " " + url;
        UnifiedPerceptionRouter.Platform hint = UnifiedPerceptionRouter.detectPlatform(pkg, "", platformText);
        return new SocialWebScreenEngine.Input(at).platform(hint).app(pkg).activity("").pageTitle(pageTitle).url(url)
                .axNodes(ax).ocrLines(ocr).availability(!ax.isEmpty(), !ocr.isEmpty(), layout)
                .consent(true, true).mode(false, false).image(false, false, false, false)
                .tier(RuntimeBudget.Tier.FULL).social(false, false, false);
    }

    // ------------------------------------------------------------------ matching helpers (Stage 2 C eval contract)

    private record AttributionResult(String answer, boolean correct, boolean abstained) {}

    private static AttributionResult answerAttribution(SocialWebScreenEngine.Observation ob, JSONObject q, JSONObject ref) {
        if (ob.attribution().isEmpty() || ob.attributionType().endsWith("fallback") || "missing".equals(ob.attributionType())) {
            return new AttributionResult("ABSTAIN", false, true);
        }
        String expected = q.optString("expected_public", "");
        String expectedHash = q.optString("expected_handle_hash", "");
        if (!expectedHash.isEmpty()) {
            boolean ok = !ob.attributionHash().isEmpty() && normalizeHex(ob.attributionHash()).equalsIgnoreCase(normalizeHex(expectedHash));
            return new AttributionResult(ob.attribution(), ok, false);
        }
        String refTitle = ref.optString("article_title", "");
        String refHost = ref.optString("host", "");
        String candidate = ob.attribution() + " " + ob.title() + " " + ob.host();
        boolean ok;
        if (expected.startsWith("wikipedia:") || expected.startsWith("arxiv:")) {
            String key = expected.contains(":") ? expected.substring(expected.indexOf(':') + 1) : expected;
            ok = attrTextMatch(key, candidate) || attrTextMatch(refTitle, candidate) || (expected.startsWith("arxiv:") && candidate.toLowerCase(Locale.ROOT).contains("arxiv"));
        } else {
            ok = attrTextMatch(expected, candidate) || attrTextMatch(refTitle, candidate) || attrTextMatch(refHost, candidate);
        }
        return new AttributionResult(ob.attribution(), ok, false);
    }

    private static String normalizeHex(String h) {
        String s = h == null ? "" : h.strip().toLowerCase(Locale.ROOT);
        return s.length() > 16 ? s.substring(0, 16) : s;
    }

    private static boolean attrTextMatch(String ref, String pred) {
        if (ref == null || ref.isBlank() || pred == null || pred.isBlank()) return false;
        String rc = SocialWebScreenEngine.compact(ref), pc = SocialWebScreenEngine.compact(pred);
        if (rc.length() < 3) return false;
        if (pc.contains(rc) || rc.contains(pc)) return true;
        return fuzzRatio(rc, pc) >= 72.0 || containment(rc, pc) >= 0.72;
    }

    static boolean titleMatch(String expected, String predicted) {
        String tc = SocialWebScreenEngine.compact(expected), pc = SocialWebScreenEngine.compact(predicted);
        if (tc.length() < 3 || pc.isEmpty()) return false;
        if (tc.contains(pc) || pc.contains(tc)) return true;
        return fuzzRatio(tc, pc) >= 62.0 || containment(tc, pc) >= 0.65;
    }

    static boolean keyPointCovered(String expected, List<String> points) {
        String e = SocialWebScreenEngine.normSpace(expected);
        if (e.isBlank()) return false;
        for (String p : points) {
            String pn = SocialWebScreenEngine.normSpace(p);
            if (pn.isBlank()) continue;
            if (pn.contains(e) || e.contains(pn)) return true;
            String ec = SocialWebScreenEngine.compact(expected), pc = SocialWebScreenEngine.compact(p);
            if (containment(ec, pc) >= 0.62 || containment(pc, ec) >= 0.72) return true;
            if (partialRatio(e, pn) >= 72.0) return true;
        }
        return false;
    }

    private static double containment(String a, String b) {
        if (a.isEmpty() || b.isEmpty()) return 0;
        java.util.Set<String> sa = bigrams(a), sb = bigrams(b);
        int inter = 0;
        for (String x : sa) if (sb.contains(x)) inter++;
        return inter / (double) Math.min(sa.size(), sb.size());
    }

    private static java.util.Set<String> bigrams(String s) {
        java.util.Set<String> out = new java.util.LinkedHashSet<>();
        if (s.length() < 2) { if (!s.isEmpty()) out.add(s); return out; }
        for (int i = 0; i + 1 < s.length(); i++) out.add(s.substring(i, i + 2));
        return out;
    }

    /** rapidfuzz-style partial ratio proxy: best sliding window ratio of the shorter normalized string. */
    static double partialRatio(String a, String b) {
        String longer = a.length() >= b.length() ? a : b;
        String shorter = a.length() >= b.length() ? b : a;
        if (shorter.isEmpty()) return 0;
        if (longer.contains(shorter)) return 100.0;
        int win = Math.max(1, shorter.length());
        double best = 0;
        int step = Math.max(1, win / 8);
        for (int i = 0; i + win <= longer.length(); i += step) {
            best = Math.max(best, fuzzRatio(shorter, longer.substring(i, i + win)));
        }
        return best;
    }

    static double fuzzRatio(String a, String b) {
        int la = a.length(), lb = b.length();
        if (la == 0 && lb == 0) return 100.0;
        if (la == 0 || lb == 0) return 0.0;
        int[] prev = new int[lb + 1], cur = new int[lb + 1];
        for (int j = 0; j <= lb; j++) prev[j] = j;
        for (int i = 1; i <= la; i++) {
            cur[0] = i;
            for (int j = 1; j <= lb; j++) {
                int cost = a.charAt(i - 1) == b.charAt(j - 1) ? 0 : 1;
                cur[j] = Math.min(Math.min(cur[j - 1] + 1, prev[j] + 1), prev[j - 1] + cost);
            }
            int[] t = prev; prev = cur; cur = t;
        }
        int dist = prev[lb];
        return 100.0 * (la + lb - 2.0 * dist) / (la + lb);
    }

    private static String stripHandles(String s) {
        return s == null ? "" : s.replaceAll("(?<![A-Za-z0-9._%+-])@[A-Za-z0-9_]{2,30}(?:@[A-Za-z0-9.-]+)?", "").strip();
    }

    private static String stripUrls(String s) {
        return s == null ? "" : s.replaceAll("https?://[^\\s]+", "").strip();
    }

    private static double round4(double v) { return Math.round(v * 10000.0) / 10000.0; }

    private static String safeSnippet(String s) {
        if (s == null) return "";
        String v = s.replaceAll("\\s+", " ").strip();
        return v.length() <= 90 ? v : v.substring(0, 89) + "…";
    }

    /** Before/after proxy baseline measured on PR #30 (same frozen fixture, before the key_point rule improvements). */
    private static final java.util.Map<String, double[]> PR30_BASELINE = java.util.Map.of(
            "x_sns", new double[]{0.8357, 117.0, 0.6071},
            "youtube", new double[]{0.8993, 125.0, 0.7455},
            "web", new double[]{0.9286, 130.0, 0.8214});

    static void writeEvidence(Path dir) throws Exception {
        Files.createDirectories(dir);
        Result r = run();
        Files.write(dir.resolve("scorecard.json"), r.scorecard.toString(2).getBytes(StandardCharsets.UTF_8));
        Files.write(dir.resolve("legacy_vs_phase19.json"), r.legacyComparison.toString(2).getBytes(StandardCharsets.UTF_8));
        StringBuilder csv = new StringBuilder("domain,metric,value,target,note\n");
        JSONArray domains = r.scorecard.getJSONArray("domains");
        for (int i = 0; i < domains.length(); i++) {
            JSONObject d = domains.getJSONObject(i);
            String dom = d.getString("domain");
            double[] before = PR30_BASELINE.getOrDefault(dom, new double[]{0, 0, 0});
            csv.append(dom).append(",answerable_accuracy_before_pr30,").append(before[0]).append(",baseline,PR #30 proxy on same frozen DOM-proxy fixture\n");
            csv.append(dom).append(",answerable_accuracy,").append(d.getDouble("answerable_accuracy")).append(",>=0.90,AFTER product engine on research DOM-proxy fixture (NOT device/human)\n");
            csv.append(dom).append(",answerable_correct_before_pr30,").append((long) before[1]).append(",baseline,PR #30 proxy\n");
            csv.append(dom).append(",answerable_correct,").append(d.getInt("answerable_correct")).append(",>=126 items,").append(d.getInt("answerable_total")).append(" items\n");
            csv.append(dom).append(",unanswerable_abstain_accuracy,").append(d.getDouble("unanswerable_abstain_accuracy")).append(",>=0.90,").append(d.getInt("unanswerable_total")).append(" items\n");
            csv.append(dom).append(",unanswerable_false_answers,").append(d.getInt("unanswerable_false_answers")).append(",0,").append(d.getInt("unanswerable_total")).append(" items\n");
            csv.append(dom).append(",legacy_answerable_accuracy,").append(r.legacyComparison.getJSONObject("domains").getJSONObject(dom).getDouble("answerable_accuracy")).append(",baseline,Phase16 LEGACY router proxy\n");
            JSONObject byLang = d.getJSONObject("answerable_by_language");
            for (String lang : LANGS) if (byLang.has(lang)) {
                JSONObject l = byLang.getJSONObject(lang);
                csv.append(dom).append(",answerable_accuracy_").append(lang).append(',').append(l.getDouble("accuracy"))
                        .append(",informational,n=").append(l.getInt("n")).append("\n");
            }
            JSONObject byType = d.getJSONObject("answerable_by_type");
            for (java.util.Iterator<String> it = byType.keys(); it.hasNext(); ) {
                String type = it.next();
                JSONObject t = byType.getJSONObject(type);
                csv.append(dom).append(",answerable_accuracy_type_").append(type).append(',').append(t.getDouble("accuracy"))
                        .append(",informational,n=").append(t.getInt("n")).append(",correct=").append(t.getInt("correct")).append("\n");
            }
            JSONObject kp = byType.optJSONObject("key_point");
            if (kp != null) {
                csv.append(dom).append(",key_point_accuracy_before_pr30,").append(before[2]).append(",baseline,PR #30 proxy\n");
                csv.append(dom).append(",key_point_accuracy_after,").append(kp.getDouble("accuracy")).append(",improved,verbatim important-point selection\n");
            }
        }
        JSONObject rs = r.scorecard.getJSONObject("revisit_suppression");
        csv.append("all,revisit_duplicate_suppressed_rate,").append(rs.getDouble("rate")).append(",>=0.80,10s later identical observation; real-screen fixture\n");
        csv.append("all,revisit_duplicate_suppressed_phase16_legacy,").append(rs.getInt("phase16_legacy_suppressed")).append(",baseline,out of ").append(rs.getInt("screens")).append("\n");
        csv.append("all,all_domains_90pct_each_proxy,").append(r.scorecard.getJSONObject("summary").getBoolean("all_domains_90pct_each")).append(",true required for proxy goal,PROXY ONLY; not device/human acceptance; ").append(SOURCE).append("\n");
        csv.append("all,answerable_failure_examples_recorded,").append(r.failures.length()).append(",honest failures kept,see scorecard.json answerable_failure_examples\n");
        byte[] bytes = csv.toString().getBytes(StandardCharsets.UTF_8);
        Files.write(dir.resolve("SCORECARD.csv"), bytes);
        try {
            Path root = dir.toAbsolutePath().normalize();
            while (root != null && !(root.getFileName() != null && root.getFileName().toString().equals("engawa"))) {
                root = root.getParent();
            }
            if (root != null) Files.write(root.resolve("SCORECARD.csv"), bytes);
        } catch (RuntimeException ignored) {}
        Files.write(dir.resolve("EXPERIENCE_COMPARISON.generated.json"), r.legacyComparison.toString(2).getBytes(StandardCharsets.UTF_8));
    }
}
