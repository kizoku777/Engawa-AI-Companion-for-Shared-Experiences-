package dev.muse.plus;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.json.JSONObject;

/**
 * Phase 3 unified cognition glue (opt-in via {@link UnifiedFeatureFlags#COGNITION}). It does not replace the
 * existing Phase 13 modules: {@link WorldModelSession}/{@link TruthMaintenanceLayer} remain the truth ledger,
 * {@link NarrativeUnderstanding} the narrative state, {@link OccAppraisal} the OCC emotion model and
 * {@link AdaptiveProfile} the explicit/learned user adaptation. This class connects their output to the live
 * conversation prompt, persists cited character opinions / experience-based tastes / emotion afterglow /
 * relationship dimensions in the existing narrative table, and routes every derived item through
 * {@link MemoryLedger} so deletion/source_ids rules apply.
 */
final class CognitionIntegration {
    static final String KEY_EMOTION = "unified:cognition:emotion";
    static final String KEY_RELATION = "unified:cognition:relationship";
    static final long EMOTION_HALF_LIFE_MS = OccAppraisal.HALF_LIFE_MS;
    private static final Pattern PREF = Pattern.compile("^経験から: (.+?) = (好き|苦手)（確信度 ([0-9.]+)）$");
    private static final Pattern OPINION = Pattern.compile("^意見\\[(.+?)] (.+?)（立場 ([+-]?[0-9.]+) / 確信度 ([0-9.]+)）$");
    private static final Pattern OPINION_CONF = Pattern.compile("確信度 ([0-9.]+)）$");
    private static final Pattern OPINION_STANCE = Pattern.compile("立場 ([+-]?[0-9.]+) /");

    record Relationship(double familiarity, double sharedTopics, double humorReceptivity,
                        double closeness, double comfortWithSilence, long updatedAt) {
        JSONObject toJson() {
            try {
                return new JSONObject().put("familiarity", familiarity).put("shared_topics", sharedTopics)
                        .put("humor_receptivity", humorReceptivity).put("closeness", closeness)
                        .put("comfort_with_silence", comfortWithSilence).put("updated_at", updatedAt);
            } catch (org.json.JSONException impossible) { throw new IllegalStateException(impossible); }
        }
        static Relationship fromJson(JSONObject o) {
            if (o == null) return new Relationship(0.30, 0.20, 0.50, 0.25, 0.35, 0);
            return new Relationship(clamp(o.optDouble("familiarity", 0.30)), clamp(o.optDouble("shared_topics", 0.20)),
                    clamp(o.optDouble("humor_receptivity", 0.50)), clamp(o.optDouble("closeness", 0.25)),
                    clamp(o.optDouble("comfort_with_silence", 0.35)), o.optLong("updated_at", 0));
        }
    }

    record EmotionSnapshot(String dominant, double intensity, double valence, double arousal, String evidenceId,
                           long at) {}

    private CognitionIntegration() {}

    private static double clamp(double v) { return !Double.isFinite(v) ? 0 : Math.max(0, Math.min(1, v)); }
    private static double round(double v) { return Math.round(v * 10000.0) / 10000.0; }

    // ------------------------------------------------------------------ character opinion (StanceLedger reuse)

    /**
     * Records/reviews a character opinion from observed evidence only. User opinion / social pressure are
     * rejected as evidence ({@link StanceLedger#isNonEvidence}). A duplicate evidence id never moves the stance;
     * a deleted evidence source invalidates the derived opinion through {@link MemoryLedger}.
     */
    static MemoryLedger.Derived recordOpinion(NarrativeMemory.Persistence p, MemoryLedger ledger, String workKey,
                                              String subject, String claim, String evidenceId, String source,
                                              double polarity, double strength, double reliability, long now) {
        if (ledger == null || subject == null || subject.isBlank() || claim == null || claim.isBlank()) return null;
        if (evidenceId == null || evidenceId.isBlank() || StanceLedger.isNonEvidence(source)) return null;
        String prefix = "意見[" + subject + "] ";
        MemoryLedger.Derived existing = latestByKind(ledger, "character_opinion", prefix);
        if (existing != null && existing.sourceIds.contains(evidenceId)) return existing;
        double oldStance = 0, oldConf = 0.30;
        if (existing != null) {
            Matcher ms = OPINION_STANCE.matcher(existing.text), mc = OPINION_CONF.matcher(existing.text);
            if (ms.find()) try { oldStance = Double.parseDouble(ms.group(1)); } catch (NumberFormatException ignored) {}
            if (mc.find()) try { oldConf = Double.parseDouble(mc.group(1)); } catch (NumberFormatException ignored) {}
        }
        StanceLedger sl = new StanceLedger();
        StanceLedger.Evaluation prior = sl.prior("prior", "opinion", subject, workKey == null ? "" : workKey,
                claim, oldStance, Math.max(0.15, oldConf), existing == null ? "経験の蓄積" : existing.text, now / 1000.0);
        StanceLedger.Evaluation ev = sl.ingest(prior, "opinion", subject, workKey == null ? "" : workKey, claim,
                evidenceId, source, polarity, strength, reliability, claim, now / 1000.0, true);
        String text = String.format(Locale.ROOT, "%s%s（立場 %.2f / 確信度 %.2f）", prefix, ev.claim, ev.stance, ev.confidence);
        List<String> opinionSources = new ArrayList<>();
        List<String> opinionCitations = new ArrayList<>();
        if (existing != null) { opinionSources.addAll(existing.sourceIds); opinionCitations.addAll(existing.citations); }
        if (!opinionSources.contains(evidenceId)) { opinionSources.add(evidenceId); opinionCitations.add(citation(evidenceId)); }
        MemoryLedger.Derived out = ledger.derive("character_opinion", text, workKey == null ? "" : workKey,
                opinionSources, opinionCitations, now, 70, false, "L5");
        if (out != null && existing != null && !existing.id.equals(out.id))
            ledger.retireDerived(existing.id, ledgerGeneration(ledger), now, "opinion_revised");
        return out;
    }

    // ------------------------------------------------------------------ experience-based taste

    static MemoryLedger.Derived recordExperiencePreference(NarrativeMemory.Persistence p, MemoryLedger ledger,
                                                           String workKey, String topic, boolean liked,
                                                           String evidenceId, String source, long now) {
        if (ledger == null || topic == null || topic.isBlank() || evidenceId == null || evidenceId.isBlank()) return null;
        // Only independent experience evidence may form/revise the character's own taste; user pressure is ignored.
        if (source == null || StanceLedger.isNonEvidence(source) || "user_opinion".equals(source) || "user_pressure".equals(source))
            return null;
        if (!"observed".equals(source) && !"fictional_observed".equals(source) && !"device_observed".equals(source)
                && !"reflection".equals(source)) return null;
        String prefix = "経験から: " + topic + " = ";
        MemoryLedger.Derived existing = latestByKind(ledger, "preference", prefix);
        if (existing != null && existing.sourceIds.contains(evidenceId)) return existing;
        double score = 0;
        List<String> sources = new ArrayList<>();
        List<String> citations = new ArrayList<>();
        if (existing != null) {
            Matcher m = PREF.matcher(existing.text);
            if (m.matches()) {
                score = m.group(2).equals("好き") ? Double.parseDouble(m.group(3)) : -Double.parseDouble(m.group(3));
            }
            sources.addAll(existing.sourceIds); citations.addAll(existing.citations);
        }
        score = Math.max(-1, Math.min(1, score + (liked ? 0.28 : -0.28)));
        if (!sources.contains(evidenceId)) { sources.add(evidenceId); citations.add(citation(evidenceId)); }
        double confidence = Math.min(0.95, 0.25 + 0.18 * sources.size());
        String text = String.format(Locale.ROOT, "%s%s（確信度 %.2f）", prefix, score >= 0 ? "好き" : "苦手", confidence);
        MemoryLedger.Derived out = ledger.derive("preference", text, workKey == null ? "" : workKey, sources, citations,
                now, 65, false, "L5");
        if (out != null && existing != null && !existing.id.equals(out.id))
            ledger.retireDerived(existing.id, ledgerGeneration(ledger), now, "preference_updated");
        return out;
    }

    private static long ledgerGeneration(MemoryLedger ledger) { return ledger.currentGeneration(); }

    private static String citation(String evidenceId) {
        if (evidenceId == null) return "";
        if (evidenceId.startsWith("entry:")) return "#" + evidenceId.substring("entry:".length());
        if (evidenceId.startsWith("#")) return evidenceId;
        return evidenceId;
    }

    private static MemoryLedger.Derived latestByKind(MemoryLedger ledger, String kind, String prefix) {
        MemoryLedger.Derived best = null;
        for (MemoryLedger.Derived d : ledger.derivedAll()) {
            if (!kind.equals(d.kind) || !d.text.startsWith(prefix)) continue;
            if (best == null || d.createdAt >= best.createdAt || (d.createdAt == best.createdAt && d.useCount >= best.useCount)) best = d;
        }
        return best;
    }

    // ------------------------------------------------------------------ emotion persistence / decay

    static void persistEmotion(NarrativeMemory.Persistence p, OccAppraisal.Reading r, long now) {
        if (p == null || r == null || r.intensity < 0.08) return;
        try {
            JSONObject o = new JSONObject().put("dominant", r.dominant).put("intensity", r.intensity)
                    .put("valence", r.valence).put("arousal", r.arousal).put("evidence", r.evidenceId == null ? "" : r.evidenceId)
                    .put("at", now);
            p.write(KEY_EMOTION, o.toString());
        } catch (Exception ignored) {}
    }

    static EmotionSnapshot emotionAt(NarrativeMemory.Persistence p, long now) {
        if (p == null) return null;
        try {
            String raw = p.read(KEY_EMOTION);
            if (raw == null || raw.isBlank()) return null;
            JSONObject o = new JSONObject(raw);
            long at = o.optLong("at", 0);
            double base = o.optDouble("intensity", 0);
            double elapsed = Math.max(0, now - at);
            double factor = Math.pow(0.5, elapsed / (double) EMOTION_HALF_LIFE_MS);
            double intensity = Math.round(base * factor * 10000.0) / 10000.0;
            if (intensity < 0.08) return new EmotionSnapshot("neutral", intensity, 0, 0.2, "", at);
            return new EmotionSnapshot(o.optString("dominant", "neutral"), intensity,
                    o.optDouble("valence", 0) * factor, 0.2 + (o.optDouble("arousal", 0.2) - 0.2) * factor,
                    o.optString("evidence", ""), at);
        } catch (Exception corrupt) { return null; }
    }

    // ------------------------------------------------------------------ relationship dimensions

    static Relationship relationship(NarrativeMemory.Persistence p, long now) {
        if (p == null) return new Relationship(0.30, 0.20, 0.50, 0.25, 0.35, 0);
        try {
            String raw = p.read(KEY_RELATION);
            if (raw == null || raw.isBlank()) return Relationship.fromJson(null);
            Relationship r = Relationship.fromJson(new JSONObject(raw));
            // Absence never lowers any dimension. Only the stored values are returned; no time decay.
            return new Relationship(r.familiarity(), r.sharedTopics(), r.humorReceptivity(), r.closeness(),
                    r.comfortWithSilence(), r.updatedAt());
        } catch (Exception corrupt) { return Relationship.fromJson(null); }
    }

    static Relationship recordSharedExperience(NarrativeMemory.Persistence p, boolean humorPositive, long now) {
        Relationship r = relationship(p, now);
        Relationship next = new Relationship(
                round(clamp(r.familiarity() + 0.04)),
                round(clamp(r.sharedTopics() + 0.03)),
                round(clamp(r.humorReceptivity() + (humorPositive ? 0.05 : 0.0))),
                round(clamp(r.closeness() + 0.035)),
                round(clamp(r.comfortWithSilence() + 0.02)), now);
        if (p != null) {
            try { p.write(KEY_RELATION, next.toJson().toString()); } catch (RuntimeException ignored) {}
        }
        return next;
    }

    // ------------------------------------------------------------------ prompt composition

    /**
     * Builds the compact prompt block consumed by the existing observation / chat calls (no extra API call).
     * Facts, hypotheses, supporting/counter evidence, predictions/corrections, character opinions, tastes,
     * emotion afterglow and relationship dimensions are clearly separated and cited.
     */
    static String promptContext(NarrativeMemory.Persistence p, MemoryLedger ledger, CognitiveCompanion companion,
                                long now, long cap) {
        StringBuilder b = new StringBuilder("【統合認知（観測・仮説・根拠・意見を区別）】");
        int lines = 0;
        if (companion != null) {
            try {
                TruthMaintenanceLayer truth = companion.truth();
                List<TruthMaintenanceLayer.State> states = new ArrayList<>(truth.states().values());
                states.sort((a, c) -> Double.compare(c.confidence, a.confidence));
                for (TruthMaintenanceLayer.State s : states) {
                    if (lines >= 6) break;
                    if (s.value == null || s.value.isBlank()) continue;
                    boolean fact = TruthMaintenanceLayer.CONFIRMED.equals(s.status) && !s.contested;
                    String tag = s.contested ? "[対立・未確定]" : fact ? "[確定事実/観測]" : "[仮説・推測]";
                    b.append("\n- ").append(tag).append(' ').append(clip(s.variable, 36)).append(" = ").append(clip(s.value, 40))
                            .append(String.format(Locale.ROOT, " (%.2f)", s.confidence));
                    if (!s.evidenceIds.isEmpty()) b.append(" 支持:").append(clip(String.join(",", s.evidenceIds), 42));
                    if (!s.alternatives.isEmpty()) b.append(" 反証/別仮説:").append(clip(String.join(",", s.alternatives), 42));
                    lines++;
                }
                int shown = 0;
                for (TruthMaintenanceLayer.Prediction pred : truth.predictions()) {
                    if (shown >= 4) break;
                    String tag = "open".equals(pred.outcome) ? "[予測・未確定]" : "hit".equals(pred.outcome) ? "[予測的中]" : "[予測外れ→訂正]";
                    b.append("\n- ").append(tag).append(' ').append(clip(pred.proposition, 56));
                    if (!pred.outcomeEvidence.isBlank()) b.append(" 根拠:").append(clip(pred.outcomeEvidence, 24));
                    shown++; lines++;
                }
            } catch (RuntimeException ignored) {}
            try {
                String nar = companion.promptContext(now, cap);
                if (nar != null && !nar.isBlank()) { b.append("\n").append(nar); lines++; }
            } catch (RuntimeException ignored) {}
        }
        if (ledger != null) {
            try {
                Map<String, MemoryLedger.Derived> latestOpinions = new LinkedHashMap<>();
                Map<String, MemoryLedger.Derived> latestPrefs = new LinkedHashMap<>();
                int reflections = 0;
                List<MemoryLedger.Derived> all = ledger.derivedAll();
                all.sort((a, c) -> Long.compare(c.createdAt, a.createdAt));
                for (MemoryLedger.Derived d : all) {
                    if ("character_opinion".equals(d.kind)) {
                        Matcher m = OPINION.matcher(d.text);
                        if (m.matches()) latestOpinions.putIfAbsent(m.group(1), d);
                    } else if ("preference".equals(d.kind)) {
                        Matcher m = PREF.matcher(d.text);
                        if (m.matches()) latestPrefs.putIfAbsent(m.group(1), d);
                    } else if ("reflection".equals(d.kind) && reflections < 2) {
                        reflections++;
                        b.append("\n- [自発考察・未確認] ").append(clip(d.text, 90)).append(" 出典: ")
                                .append(clip(d.citationLabel(), 36));
                        lines++;
                    }
                }
                int shown = 0;
                for (MemoryLedger.Derived d : latestOpinions.values()) {
                    if (shown++ >= 4) break;
                    b.append("\n- [キャラクター自身の意見・更新可] ").append(clip(d.text, 96))
                            .append(" 出典: ").append(clip(d.citationLabel(), 36));
                    lines++;
                }
                shown = 0;
                for (MemoryLedger.Derived d : latestPrefs.values()) {
                    if (shown++ >= 4) break;
                    b.append("\n- [経験に基づく嗜好（ユーザー設定とは別）] ").append(clip(d.text, 80))
                            .append(" 出典: ").append(clip(d.citationLabel(), 36));
                    lines++;
                }
            } catch (RuntimeException ignored) {}
        }
        EmotionSnapshot emo = emotionAt(p, now);
        if (emo != null && emo.intensity() >= 0.1 && !"neutral".equals(emo.dominant())) {
            b.append(String.format(Locale.ROOT, "\n- [感情の余韻（時間減衰）] %s %.2f（現在の一時感情であり事実ではない）",
                    emo.dominant(), emo.intensity()));
            lines++;
        }
        Relationship rel = relationship(p, now);
        b.append(String.format(Locale.ROOT, "\n- [関係性（独立次元・不在で減点しない）] 親しみ=%.2f 共有話題=%.2f 冗談の受容=%.2f 近さ=%.2f 沈黙の心地よさ=%.2f",
                rel.familiarity(), rel.sharedTopics(), rel.humorReceptivity(), rel.closeness(), rel.comfortWithSilence()));
        lines++;
        // Keep the block bounded (~1600 chars) like the existing world-model context.
        String out = Rules.redact(b.toString());
        return out.length() > 2200 ? out.substring(0, 2200) : out;
    }

    /** Convenience overload for live product callers. */
    static String promptContext(Store store, CognitiveCompanion companion, long now, long cap) {
        if (store == null || !UnifiedFeatureFlags.enabled(store, UnifiedFeatureFlags.COGNITION)) return "";
        return promptContext(store.narrative(), store.ledger(), companion, now, cap);
    }

    private static String clip(String s, int max) {
        if (s == null) return "";
        return s.length() <= max ? s : s.substring(0, max);
    }
}
