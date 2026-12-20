package dev.muse.plus;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Phase 16 structured reflection ledger stored in the existing narrative key/value table (no new DB).
 * Each record separates fact / inference / hypothesis (plus question, comparison, opinion, prediction and
 * correction), keeps evidence for and against, bounded emotion, preference, relationship dimensions and
 * source ids. It is repaired on deletion and filtered by availableAt <= now (no future leak).
 */
final class StructuredReflectionLedger {
    static final String KEY = "phase16:reflection:ledger";
    static final int MAX_RECORDS = 64;

    static final String FACT = "fact", INFERENCE = "inference", HYPOTHESIS = "hypothesis", QUESTION = "question",
            COMPARISON = "comparison", OPINION = "opinion", PREDICTION = "prediction", CORRECTION = "correction";

    private StructuredReflectionLedger() {}

    static final class ReflectionRecord {
        String id = "", kind = HYPOTHESIS, claim = "", workKey = "", targetKey = "", status = "open";
        String truthStatus = "", worldRecordId = "", worldPredictionId = "";
        double confidence = 0.5, prior = 0.5, stance = 0;
        final List<String> evidenceFor = new ArrayList<>();
        final List<String> evidenceAgainst = new ArrayList<>();
        final List<String> sourceIds = new ArrayList<>();
        final List<String> relatedQuestions = new ArrayList<>();
        final List<String> comparisons = new ArrayList<>();
        final List<String> alternatives = new ArrayList<>();
        String prediction = "", predictionOutcome = "open", correctionOf = "";
        String emotionDominant = "neutral";
        double emotionIntensity, emotionValence, emotionArousal;
        String preferenceDomain = "", preferenceLabel = "", preferenceValue = "";
        double familiarity = 0.30, sharedTopics = 0.20, humorReceptivity = 0.50,
                closeness = 0.25, comfortWithSilence = 0.35;
        long createdAt, availableAt;
        int revision = 1;
        boolean displayed;

        ReflectionRecord copy() {
            ReflectionRecord r = new ReflectionRecord();
            r.id = id; r.kind = kind; r.claim = claim; r.workKey = workKey; r.targetKey = targetKey;
            r.status = status; r.truthStatus = truthStatus; r.worldRecordId = worldRecordId;
            r.worldPredictionId = worldPredictionId; r.confidence = confidence; r.prior = prior; r.stance = stance;
            r.evidenceFor.addAll(evidenceFor); r.evidenceAgainst.addAll(evidenceAgainst);
            r.sourceIds.addAll(sourceIds); r.relatedQuestions.addAll(relatedQuestions);
            r.comparisons.addAll(comparisons); r.alternatives.addAll(alternatives);
            r.prediction = prediction; r.predictionOutcome = predictionOutcome; r.correctionOf = correctionOf;
            r.emotionDominant = emotionDominant; r.emotionIntensity = emotionIntensity;
            r.emotionValence = emotionValence; r.emotionArousal = emotionArousal;
            r.preferenceDomain = preferenceDomain; r.preferenceLabel = preferenceLabel;
            r.preferenceValue = preferenceValue; r.familiarity = familiarity; r.sharedTopics = sharedTopics;
            r.humorReceptivity = humorReceptivity; r.closeness = closeness;
            r.comfortWithSilence = comfortWithSilence; r.createdAt = createdAt; r.availableAt = availableAt;
            r.revision = revision; r.displayed = displayed;
            return r;
        }

        JSONObject toJson() {
            try {
                return new JSONObject().put("id", id).put("kind", kind).put("claim", claim)
                        .put("work_key", workKey).put("target_key", targetKey).put("status", status)
                        .put("truth_status", truthStatus).put("world_record_id", worldRecordId)
                        .put("world_prediction_id", worldPredictionId).put("confidence", confidence)
                        .put("prior", prior).put("stance", stance)
                        .put("evidence_for", new JSONArray(evidenceFor))
                        .put("evidence_against", new JSONArray(evidenceAgainst))
                        .put("source_ids", new JSONArray(sourceIds))
                        .put("related_questions", new JSONArray(relatedQuestions))
                        .put("comparisons", new JSONArray(comparisons))
                        .put("alternatives", new JSONArray(alternatives))
                        .put("prediction", prediction).put("prediction_outcome", predictionOutcome)
                        .put("correction_of", correctionOf).put("emotion_dominant", emotionDominant)
                        .put("emotion_intensity", emotionIntensity).put("emotion_valence", emotionValence)
                        .put("emotion_arousal", emotionArousal).put("preference_domain", preferenceDomain)
                        .put("preference_label", preferenceLabel).put("preference_value", preferenceValue)
                        .put("familiarity", familiarity).put("shared_topics", sharedTopics)
                        .put("humor_receptivity", humorReceptivity).put("closeness", closeness)
                        .put("comfort_with_silence", comfortWithSilence).put("created_at", createdAt)
                        .put("available_at", availableAt).put("revision", revision).put("displayed", displayed);
            } catch (org.json.JSONException impossible) { throw new IllegalStateException(impossible); }
        }

        static ReflectionRecord fromJson(JSONObject o) {
            if (o == null) return null;
            ReflectionRecord r = new ReflectionRecord();
            r.id = o.optString("id", "");
            r.kind = o.optString("kind", HYPOTHESIS);
            r.claim = o.optString("claim", "");
            if (r.id.isEmpty() || r.claim.isEmpty()) return null;
            r.workKey = o.optString("work_key", "");
            r.targetKey = o.optString("target_key", "");
            r.status = o.optString("status", "open");
            r.truthStatus = o.optString("truth_status", "");
            r.worldRecordId = o.optString("world_record_id", "");
            r.worldPredictionId = o.optString("world_prediction_id", "");
            r.confidence = o.optDouble("confidence", 0.5);
            r.prior = o.optDouble("prior", 0.5);
            r.stance = o.optDouble("stance", 0.0);
            readList(o.optJSONArray("evidence_for"), r.evidenceFor);
            readList(o.optJSONArray("evidence_against"), r.evidenceAgainst);
            readList(o.optJSONArray("source_ids"), r.sourceIds);
            readList(o.optJSONArray("related_questions"), r.relatedQuestions);
            readList(o.optJSONArray("comparisons"), r.comparisons);
            readList(o.optJSONArray("alternatives"), r.alternatives);
            r.prediction = o.optString("prediction", "");
            r.predictionOutcome = o.optString("prediction_outcome", "open");
            r.correctionOf = o.optString("correction_of", "");
            r.emotionDominant = o.optString("emotion_dominant", "neutral");
            r.emotionIntensity = o.optDouble("emotion_intensity", 0.0);
            r.emotionValence = o.optDouble("emotion_valence", 0.0);
            r.emotionArousal = o.optDouble("emotion_arousal", 0.0);
            r.preferenceDomain = o.optString("preference_domain", "");
            r.preferenceLabel = o.optString("preference_label", "");
            r.preferenceValue = o.optString("preference_value", "");
            r.familiarity = o.optDouble("familiarity", 0.30);
            r.sharedTopics = o.optDouble("shared_topics", 0.20);
            r.humorReceptivity = o.optDouble("humor_receptivity", 0.50);
            r.closeness = o.optDouble("closeness", 0.25);
            r.comfortWithSilence = o.optDouble("comfort_with_silence", 0.35);
            r.createdAt = o.optLong("created_at", 0L);
            r.availableAt = o.optLong("available_at", r.createdAt);
            r.revision = Math.max(1, o.optInt("revision", 1));
            r.displayed = o.optBoolean("displayed", false);
            return r;
        }
    }

    private static void readList(JSONArray a, List<String> out) {
        if (a == null) return;
        for (int i = 0; i < a.length(); i++) {
            String s = a.optString(i, "").strip();
            if (!s.isEmpty() && !out.contains(s)) out.add(s);
        }
    }

    static List<ReflectionRecord> load(NarrativeMemory.Persistence p) {
        List<ReflectionRecord> out = new ArrayList<>();
        if (p == null) return out;
        String raw = null;
        try { raw = p.read(KEY); } catch (RuntimeException ignored) {}
        if (raw == null || raw.isBlank()) return out;
        try {
            JSONArray arr = new JSONObject(raw).optJSONArray("records");
            if (arr == null) return out;
            for (int i = 0; i < arr.length(); i++) {
                ReflectionRecord r = ReflectionRecord.fromJson(arr.optJSONObject(i));
                if (r != null) out.add(r);
            }
        } catch (Exception corrupt) {
            return new ArrayList<>();
        }
        return out;
    }

    static void save(NarrativeMemory.Persistence p, List<ReflectionRecord> records) {
        if (p == null) return;
        try {
            JSONArray arr = new JSONArray();
            for (ReflectionRecord r : records) arr.put(r.toJson());
            p.write(KEY, new JSONObject().put("v", 1).put("records", arr).toString());
        } catch (Exception ignored) {}
    }

    static void clear(NarrativeMemory.Persistence p) {
        if (p == null) return;
        try { p.delete(KEY); } catch (RuntimeException ignored) {}
    }

    /** Upserts by id (keeps createdAt, increments revision), bounded to MAX_RECORDS newest records. */
    static ReflectionRecord upsert(NarrativeMemory.Persistence p, ReflectionRecord record) {
        if (p == null || record == null || record.id.isBlank()) return null;
        List<ReflectionRecord> all = load(p);
        ReflectionRecord existing = null;
        for (int i = 0; i < all.size(); i++) {
            if (all.get(i).id.equals(record.id)) { existing = all.get(i); all.remove(i); break; }
        }
        if (existing != null) {
            record.createdAt = existing.createdAt;
            record.revision = existing.revision + 1;
            record.displayed = existing.displayed;
            LinkedHashSet<String> forIds = new LinkedHashSet<>(existing.evidenceFor);
            forIds.addAll(record.evidenceFor);
            record.evidenceFor.clear(); record.evidenceFor.addAll(forIds);
            LinkedHashSet<String> againstIds = new LinkedHashSet<>(existing.evidenceAgainst);
            againstIds.addAll(record.evidenceAgainst);
            record.evidenceAgainst.clear(); record.evidenceAgainst.addAll(againstIds);
            LinkedHashSet<String> qs = new LinkedHashSet<>(existing.relatedQuestions);
            qs.addAll(record.relatedQuestions);
            record.relatedQuestions.clear(); record.relatedQuestions.addAll(qs);
        }
        all.add(record);
        while (all.size() > MAX_RECORDS) all.remove(0);
        save(p, all);
        return record;
    }

    /** Records visible at now whose sources/claim have not been deleted. Purges dangling records. */
    static List<ReflectionRecord> live(NarrativeMemory.Persistence p, long now) {
        List<ReflectionRecord> all = load(p);
        boolean changed = sanitize(p, all);
        if (changed) save(p, all);
        List<ReflectionRecord> out = new ArrayList<>();
        for (ReflectionRecord r : all) if (r.availableAt <= now) out.add(r);
        return out;
    }

    private static boolean sanitize(NarrativeMemory.Persistence p, List<ReflectionRecord> all) {
        Set<String> deleted = UnifiedMemoryLedger.deletedSources(p);
        boolean changed = all.removeIf(r -> {
            if (r.sourceIds.isEmpty()) return true;
            for (String s : r.sourceIds) if (deleted.contains(UnifiedMemoryLedger.canonicalSource(s))) return true;
            if (UnifiedMemoryLedger.isTextDeleted(p, r.claim)) return true;
            return false;
        });
        return changed;
    }

    static int onSourceDeleted(NarrativeMemory.Persistence p, String sourceId, String text, long now) {
        if (p == null || sourceId == null || sourceId.isBlank()) return 0;
        List<ReflectionRecord> all = load(p);
        String src = UnifiedMemoryLedger.canonicalSource(sourceId);
        String rawNeedle = text == null ? "" : text.strip();
        final String needle = rawNeedle.length() > 40 ? rawNeedle.substring(0, 40) : rawNeedle;
        int before = all.size();
        all.removeIf(r -> {
            if (r.sourceIds.contains(src)) return true;
            if (r.evidenceFor.contains(src) || r.evidenceAgainst.contains(src)) return true;
            if (!needle.isEmpty() && needle.length() >= 4
                    && (r.claim.contains(needle) || needle.contains(r.claim))) return true;
            return false;
        });
        int removed = before - all.size();
        if (removed > 0) save(p, all);
        return removed;
    }

    static int onWorkDeleted(NarrativeMemory.Persistence p, String workKey, String title, long now) {
        if (p == null) return 0;
        List<ReflectionRecord> all = load(p);
        String wk = workKey == null ? "" : workKey.strip();
        String tt = title == null ? "" : title.strip();
        int before = all.size();
        all.removeIf(r -> (!wk.isEmpty() && wk.equals(r.workKey))
                || (!tt.isEmpty() && (tt.equals(r.workKey) || r.claim.contains(tt))));
        int removed = before - all.size();
        if (removed > 0) save(p, all);
        return removed;
    }

    /** Structured prompt lines with explicit evidence sides, confidence, bounded emotion and citations. */
    static String promptContext(NarrativeMemory.Persistence p, long now, int limit) {
        List<ReflectionRecord> live = live(p, now);
        StringBuilder b = new StringBuilder();
        int n = 0;
        for (int i = live.size() - 1; i >= 0 && n < Math.max(1, limit); i--) {
            ReflectionRecord r = live.get(i);
            if (b.length() > 0) b.append('\n');
            b.append("[").append(r.kind).append("] ").append(Rules.redact(r.claim))
                    .append(" (確信度 ").append(fmt(r.confidence)).append(", ").append(r.status);
            if (!r.truthStatus.isEmpty()) b.append(", 真偽=").append(r.truthStatus);
            b.append(", 支持=").append(r.evidenceFor).append(", 反証=").append(r.evidenceAgainst);
            if (!r.emotionDominant.equals("neutral") && r.emotionIntensity > 0.08) {
                b.append(", 感情=").append(r.emotionDominant).append(' ').append(fmt(r.emotionIntensity));
            }
            b.append(", 出典=").append(r.sourceIds).append(")");
            n++;
        }
        return b.toString();
    }

    static String summaryJson(NarrativeMemory.Persistence p) {
        List<ReflectionRecord> all = load(p);
        int facts = 0, inferences = 0, hypotheses = 0;
        for (ReflectionRecord r : all) {
            if (FACT.equals(r.kind)) facts++;
            else if (INFERENCE.equals(r.kind)) inferences++;
            else if (HYPOTHESIS.equals(r.kind)) hypotheses++;
        }
        return "{\"records\":" + all.size() + ",\"facts\":" + facts + ",\"inferences\":" + inferences
                + ",\"hypotheses\":" + hypotheses + "}";
    }

    static Map<String, ReflectionRecord> byId(NarrativeMemory.Persistence p) {
        Map<String, ReflectionRecord> out = new LinkedHashMap<>();
        for (ReflectionRecord r : load(p)) out.put(r.id, r);
        return out;
    }

    private static String fmt(double v) { return String.format(Locale.ROOT, "%.2f", v); }
}
