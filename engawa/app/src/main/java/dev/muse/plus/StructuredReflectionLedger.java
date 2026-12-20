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

    private static Store storeOf(NarrativeMemory.Persistence p) {
        try { return p == null ? null : p.store(); } catch (RuntimeException ignored) { return null; }
    }

    private static ReflectionRecord recordFromRow(JSONObject row) {
        try {
            ReflectionRecord r = ReflectionRecord.fromJson(new JSONObject(row.optString("data", "{}")));
            if (r == null) {
                r = new ReflectionRecord();
                r.id = "derived_" + row.optLong("id");
                r.claim = row.optString("text", "");
                r.workKey = row.optString("work_key", "");
                r.createdAt = row.optLong("created_at", 0L);
                r.availableAt = r.createdAt;
                JSONArray src = row.optJSONArray("source_ids");
                if (src != null) for (int i = 0; i < src.length(); i++) r.sourceIds.add(src.optString(i, ""));
            }
            return r.id.isEmpty() || r.claim.isEmpty() ? null : r;
        } catch (org.json.JSONException | RuntimeException bad) { return null; }
    }

    static List<ReflectionRecord> load(NarrativeMemory.Persistence p) {
        List<ReflectionRecord> out = new ArrayList<>();
        Store store = storeOf(p);
        if (store != null) {
            for (JSONObject row : store.derivedMemories("reflection_record", null, "memory")) {
                ReflectionRecord r = recordFromRow(row);
                if (r != null) out.add(r);
            }
            return out;
        }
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

    private static Map<String, Long> storeRowIds(Store store) {
        Map<String, Long> out = new LinkedHashMap<>();
        for (JSONObject row : store.derivedMemories("reflection_record", null, "memory")) {
            ReflectionRecord r = recordFromRow(row);
            if (r != null && !r.id.isBlank() && !out.containsKey(r.id)) out.put(r.id, row.optLong("id"));
        }
        return out;
    }

    static void save(NarrativeMemory.Persistence p, List<ReflectionRecord> records) {
        Store store = storeOf(p);
        if (store != null) {
            Map<String, Long> existing = storeRowIds(store);
            Set<String> keep = new LinkedHashSet<>();
            if (records != null) for (ReflectionRecord r : records) {
                if (r == null || r.id.isBlank()) continue;
                keep.add(r.id);
                // Update rows in place so unchanged records are never deleted/tombstoned during a rewrite.
                upsertStore(store, r, existing.get(r.id));
            }
            for (Map.Entry<String, Long> e : existing.entrySet()) {
                if (keep.contains(e.getKey())) continue;
                try { store.deleteDerived(e.getValue(), "reflection_rewrite"); } catch (RuntimeException ignored) {}
            }
            return;
        }
        if (p == null) return;
        try {
            JSONArray arr = new JSONArray();
            for (ReflectionRecord r : records) arr.put(r.toJson());
            p.write(KEY, new JSONObject().put("v", 1).put("records", arr).toString());
        } catch (Exception ignored) {}
    }

    static void clear(NarrativeMemory.Persistence p) {
        Store store = storeOf(p);
        if (store != null) {
            for (JSONObject row : store.derivedMemories("reflection_record", null, "memory")) {
                try { store.deleteDerived(row.optLong("id"), "reflection_clear"); } catch (RuntimeException ignored) {}
            }
            return;
        }
        if (p == null) return;
        try { p.delete(KEY); } catch (RuntimeException ignored) {}
    }

    private static ReflectionRecord upsertStore(Store store, ReflectionRecord record, Long existingRowId) {
        if (store == null || record == null || record.id.isBlank()) return null;
        try {
            JSONObject data = record.toJson();
            if (existingRowId != null) {
                boolean ok = store.updateDerivedData(existingRowId, record.claim, data.toString());
                if (ok) return record;
            }
            long id = store.addDerivedWithData(store.deletionGeneration(), "reflection_record", "memory",
                    record.workKey, record.claim, record.sourceIds, data.toString());
            return id > 0 ? record : null;
        } catch (RuntimeException bad) { return null; }
    }

    /** Upserts by id (keeps createdAt, increments revision), bounded to MAX_RECORDS newest records. */
    static ReflectionRecord upsert(NarrativeMemory.Persistence p, ReflectionRecord record) {
        Store store = storeOf(p);
        if (store != null) {
            if (record == null || record.id.isBlank()) return null;
            ReflectionRecord existing = null; Long existingRow = null;
            for (JSONObject row : store.derivedMemories("reflection_record", null, "memory")) {
                ReflectionRecord r = recordFromRow(row);
                if (r != null && r.id.equals(record.id)) { existing = r; existingRow = row.optLong("id"); break; }
            }
            mergeUpsert(existing, record);
            ReflectionRecord saved = upsertStore(store, record, existingRow);
            if (saved != null) {
                List<ReflectionRecord> all = load(p);
                while (all.size() > MAX_RECORDS) {
                    ReflectionRecord oldest = all.remove(0);
                    for (JSONObject row : store.derivedMemories("reflection_record", null, "memory")) {
                        ReflectionRecord r = recordFromRow(row);
                        if (r != null && r.id.equals(oldest.id)) {
                            try { store.deleteDerived(row.optLong("id"), "reflection_bound"); } catch (RuntimeException ignored) {}
                            break;
                        }
                    }
                }
            }
            return saved;
        }
        if (p == null || record == null || record.id.isBlank()) return null;
        List<ReflectionRecord> all = load(p);
        ReflectionRecord existing = null;
        for (int i = 0; i < all.size(); i++) {
            if (all.get(i).id.equals(record.id)) { existing = all.get(i); all.remove(i); break; }
        }
        mergeUpsert(existing, record);
        all.add(record);
        while (all.size() > MAX_RECORDS) all.remove(0);
        save(p, all);
        return record;
    }

    private static void mergeUpsert(ReflectionRecord existing, ReflectionRecord record) {
        if (existing == null) return;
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

    /** Records visible at now whose sources/claim have not been deleted. Purges dangling records. */
    static List<ReflectionRecord> live(NarrativeMemory.Persistence p, long now) {
        List<ReflectionRecord> all = load(p);
        Store store = storeOf(p);
        if (store != null) {
            Set<String> deleted = UnifiedMemoryLedger.deletedSources(p);
            Map<String, Long> rowIds = null;
            List<ReflectionRecord> out = new ArrayList<>();
            for (ReflectionRecord r : all) {
                boolean bad = r.sourceIds.isEmpty();
                if (!bad) for (String s : r.sourceIds) {
                    if (deleted.contains(UnifiedMemoryLedger.canonicalSource(s))) { bad = true; break; }
                }
                if (!bad && UnifiedMemoryLedger.isTextDeleted(p, r.claim)) bad = true;
                if (bad) {
                    if (rowIds == null) rowIds = storeRowIds(store);
                    Long rowId = rowIds.get(r.id);
                    if (rowId != null) {
                        try { store.deleteDerived(rowId, "reflection_sanitize"); } catch (RuntimeException ignored) {}
                    }
                    continue;
                }
                if (r.availableAt <= now) out.add(r);
            }
            return out;
        }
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
        Store store = storeOf(p);
        if (store != null) {
            int before = store.derivedMemories("reflection_record", null, "memory").size();
            UnifiedMemoryLedger.onSourceDeleted(p, sourceId, text, now);
            return Math.max(0, before - store.derivedMemories("reflection_record", null, "memory").size());
        }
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
        if (storeOf(p) != null) return 0; // Store.deleteWorkEntries cascades reflection_record rows by work_key/sources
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
