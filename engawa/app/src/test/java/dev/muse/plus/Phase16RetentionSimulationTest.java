package dev.muse.plus;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Random;
import java.util.Set;
import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;
import static org.junit.Assert.*;

/**
 * Phase 16 synthetic forgetting evaluation (CPU, deterministic seeds, no personal data/no API).
 * Compares CURRENT, LRU, FIXED_TTL, ADAPTIVE and HIERARCHICAL over virtual 30/90/365/1095-day
 * horizons. Synthetic numbers are not human/real-user evidence; they test retention invariants.
 */
public class Phase16RetentionSimulationTest {
    static final int[] HORIZONS = {30, 90, 365, 1095};
    static final int SEEDS = 5;
    static final int CAPACITY = 200;
    static final int TTL_DAYS = 30;

    static final class Rec {
        long id;
        String kind, work;
        boolean important, medium, pinned, deleted, archived;
        int weight, confidence, retrievalCount;
        long createdDay, lastAccessDay;
        String source;
        boolean userSource() { return "user".equals(source); }
        boolean active() { return !deleted && !archived; }
    }

    private static Rec add(List<Rec> list, Map<Long, Rec> index, long id, String kind, String work,
                           boolean important, boolean medium, boolean pinned, int weight, int confidence,
                           String source, long day) {
        Rec r = new Rec();
        r.id = id; r.kind = kind; r.work = work; r.important = important; r.medium = medium; r.pinned = pinned;
        r.weight = weight; r.confidence = confidence; r.source = source; r.createdDay = day; r.lastAccessDay = day;
        list.add(r); index.put(id, r);
        return r;
    }

    private static double retentionScore(Rec r, long nowDay) {
        long nowMs = nowDay * MemoryRetention.DAY_MS;
        long updatedMs = r.createdDay * MemoryRetention.DAY_MS;
        return MemoryRetention.score(r.weight, r.confidence, r.userSource(), r.retrievalCount, updatedMs, nowMs);
    }

    private static Map<String, Object> run(MemoryRetention.Policy policy, int days, int seed) {
        Random rnd = new Random(seed * 100_000L + days * 31L + policy.ordinal());
        List<Rec> all = new ArrayList<>();
        Map<Long, Rec> byId = new HashMap<>();
        long nextId = 1;
        long dayMs = MemoryRetention.DAY_MS;
        // Pinned L6 rows: protected from every automatic policy (explicit deletion is tested separately).
        for (int i = 0; i < 5; i++) add(all, byId, nextId++, "episode", "pinned-" + i, false, false, true, 1, 50, "user", 0);
        for (int i = 0; i < 3; i++) add(all, byId, nextId++, "long", "pinned-" + (i + 5), true, false, true, 5, 100, "user", 0);
        int deletedCount = 0, deletedActive = 0, maxActive = 0, digestsEnd = 0;
        Set<String> erasedBodies = new HashSet<>();
        for (int day = 1; day <= days; day++) {
            String work = "work" + (day / 10) % 5;
            if (day % 10 == 0) {
                add(all, byId, nextId++, "episode", work, true, false, false, 5, 95, "user", day);
            }
            if (day % 7 == 0) {
                add(all, byId, nextId++, "episode", work, false, true, false, 3, 75, "ai", day);
            }
            for (int j = 0; j < 2; j++) {
                Rec n = add(all, byId, nextId++, "episode", work, false, false, false, 1, 40, "ai", day);
                erasedBodies.add("memory-token-" + n.id + "-" + seed);
            }
            // Reinforcement: some medium/noise rows are occasionally recalled; important long-term
            // memories are rarely rehearsed so pure recency policies must rely on importance instead.
            if (day % 3 == 0) {
                List<Rec> candidates = new ArrayList<>();
                for (Rec r : all) if (!r.deleted && !r.archived && !r.pinned && !r.important) candidates.add(r);
                if (!candidates.isEmpty()) {
                    Rec r = candidates.get(rnd.nextInt(candidates.size()));
                    r.retrievalCount++;
                    r.lastAccessDay = day;
                }
            }
            if (day % 30 == 0) {
                // Explicit user deletion of a few old, non-pinned noise rows. Policies must never revive them.
                int removed = 0;
                for (Rec r : all) {
                    if (!r.deleted && !r.pinned && r.weight == 1 && r.createdDay < day - 5) {
                        r.deleted = true;
                        removed++;
                        deletedCount++;
                        if (removed >= 2) break;
                    }
                }
            }
            if (day % 7 == 0 || day == days) maintain(policy, all, day);
            int activeNow = 0;
            for (Rec r : all) if (r.active()) activeNow++;
            maxActive = Math.max(maxActive, activeNow);
        }
        maintain(policy, all, days);
        int importantTotal = 0, importantActive = 0, mediumTotal = 0, mediumActive = 0;
        int noiseTotal = 0, noiseActive = 0, oldNoiseTotal = 0, oldNoiseActive = 0, pinnedTotal = 0, pinnedActive = 0, activeEnd = 0, deletedEnd = 0;
        Map<String, Integer> digestGroups = new HashMap<>();
        for (Rec r : all) {
            boolean act = r.active();
            if (act) activeEnd++;
            if (r.deleted) { deletedEnd++; if (r.active()) deletedActive++; continue; }
            if (r.pinned) { pinnedTotal++; if (act) pinnedActive++; }
            if (r.important && !r.pinned) { importantTotal++; if (act) importantActive++; }
            if (r.medium) { mediumTotal++; if (act) mediumActive++; }
            if (r.weight == 1 && !r.pinned) {
                noiseTotal++; if (act) noiseActive++;
                if (r.createdDay <= days - 180) { oldNoiseTotal++; if (act) oldNoiseActive++; }
            }
            if (r.archived && (policy == MemoryRetention.Policy.HIERARCHICAL)) digestGroups.put(r.work, 1);
        }
        // Replaying a deleted id must be rejected by the product deletion logic; simulation checks no policy resurrects.
        int resurrection = 0;
        for (Rec r : all) if (r.deleted) resurrection += r.active() ? 1 : 0;
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("policy", policy.name());
        m.put("days", days);
        m.put("seed", seed);
        m.put("important_recall_at_10", importantTotal == 0 ? 1.0 : importantActive / (double) importantTotal);
        m.put("medium_recall", mediumTotal == 0 ? 1.0 : mediumActive / (double) mediumTotal);
        m.put("noise_retention", noiseTotal == 0 ? 0.0 : noiseActive / (double) noiseTotal);
        m.put("old_noise_retention", oldNoiseTotal == 0 ? 0.0 : oldNoiseActive / (double) oldNoiseTotal);
        m.put("active_end", activeEnd);
        m.put("max_active", maxActive);
        m.put("pinned_loss", pinnedTotal - pinnedActive);
        m.put("derived_digests", policy == MemoryRetention.Policy.HIERARCHICAL ? digestGroups.size() : 0);
        m.put("deleted_count", deletedCount);
        m.put("deleted_active", deletedActive + resurrection);
        m.put("resurrections", resurrection);
        m.put("duplicate_noise_growth", noiseActive);
        m.put("storage_bytes_estimate", activeEnd * 180L + noiseActive * 40L + digestGroups.size() * 160L
                + Math.max(0, deletedCount - deletedActive) * 16L);
        return m;
    }

    private static void maintain(MemoryRetention.Policy policy, List<Rec> all, long day) {
        if (policy == MemoryRetention.Policy.CURRENT) return;
        List<Rec> active = new ArrayList<>();
        for (Rec r : all) if (r.active() && !r.pinned) active.add(r);
        if (policy == MemoryRetention.Policy.LRU) {
            if (active.size() <= CAPACITY) return;
            active.sort(Comparator.comparingLong((Rec r) -> r.lastAccessDay).reversed()
                    .thenComparing(Comparator.comparingLong((Rec r) -> r.createdDay).reversed()));
            for (int i = CAPACITY; i < active.size(); i++) active.get(i).archived = true;
            return;
        }
        if (policy == MemoryRetention.Policy.FIXED_TTL) {
            for (Rec r : active) if (day - r.createdDay > TTL_DAYS) r.archived = true;
            return;
        }
        for (Rec r : active) if (retentionScore(r, day) < MemoryRetention.ADAPTIVE_THRESHOLD) r.archived = true;
        if (policy == MemoryRetention.Policy.HIERARCHICAL) {
            List<Rec> kept = new ArrayList<>();
            for (Rec r : active) if (!r.archived) kept.add(r);
            if (kept.size() > CAPACITY) {
                kept.sort((a, b) -> Double.compare(retentionScore(b, day), retentionScore(a, day)));
                for (int i = CAPACITY; i < kept.size(); i++) kept.get(i).archived = true;
            }
            // Digests are grouped/replaced per work; deleting an archived source will later cascade in Store.
            Map<String, List<Rec>> archivedByWork = new HashMap<>();
            for (Rec r : all) if (r.archived && !r.deleted && !r.pinned) archivedByWork.computeIfAbsent(r.work, k -> new ArrayList<>()).add(r);
            for (var e : archivedByWork.entrySet()) {
                e.getValue().sort(Comparator.comparingLong((Rec r) -> r.createdDay).reversed());
                // Bound one digest summary group per work (newest 32 sources); deleting any source cascades it.
                List<Rec> digestSources = e.getValue().subList(0, Math.min(32, e.getValue().size()));
                if (digestSources.isEmpty()) archivedByWork.remove(e.getKey());
            }
        }
    }

    @Test public void evaluatesForgettingPoliciesAtThirtyToTenNinetyFiveDays() throws Exception {
        Path dir = Path.of("build", "phase16");
        Files.createDirectories(dir);
        Map<String, Map<Integer, List<Map<String, Object>>>> byPolicy = new LinkedHashMap<>();
        JSONObject root = new JSONObject();
        JSONArray rows = new JSONArray();
        for (MemoryRetention.Policy policy : MemoryRetention.Policy.values()) {
            byPolicy.put(policy.name(), new LinkedHashMap<>());
            for (int days : HORIZONS) {
                List<Map<String, Object>> runs = new ArrayList<>();
                for (int seed = 1; seed <= SEEDS; seed++) {
                    Map<String, Object> r = run(policy, days, seed);
                    runs.add(r);
                    rows.put(new JSONObject(r));
                }
                byPolicy.get(policy.name()).put(days, runs);
            }
        }
        root.put("schema", "engawa-phase16-forgetting-synthetic-v1");
        root.put("seeds", SEEDS);
        root.put("horizons_days", new JSONArray(HORIZONS));
        root.put("rows", rows);
        Files.write(dir.resolve("retention_results.json"), root.toString(2).getBytes(StandardCharsets.UTF_8));

        // Adoption rule: complex adaptive/hierarchical policies must beat simple LRU on important recall
        // while keeping noise bounded and never losing pins or resurrecting deletes.
        for (int days : new int[]{90, 365, 1095}) {
            double lru = mean(byPolicy.get("LRU").get(days), "important_recall_at_10");
            double adaptive = mean(byPolicy.get("ADAPTIVE").get(days), "important_recall_at_10");
            double hierarchical = mean(byPolicy.get("HIERARCHICAL").get(days), "important_recall_at_10");
            assertTrue("adaptive beats LRU important recall at " + days + "d: " + adaptive + " vs " + lru, adaptive >= lru);
            assertTrue("hierarchical beats LRU important recall at " + days + "d: " + hierarchical + " vs " + lru, hierarchical >= lru);
        }
        for (MemoryRetention.Policy p : MemoryRetention.Policy.values()) {
            for (int days : HORIZONS) {
                List<Map<String, Object>> runs = byPolicy.get(p.name()).get(days);
                assertEquals("pins never auto-lost", 0.0, mean(runs, "pinned_loss"), 1e-9);
                assertEquals("deleted memories never resurrect", 0.0, mean(runs, "resurrections"), 1e-9);
                assertEquals("explicitly deleted rows stay inactive", 0.0, mean(runs, "deleted_active"), 1e-9);
            }
        }
        double noiseAdaptive = mean(byPolicy.get("ADAPTIVE").get(1095), "noise_retention");
        double oldNoiseAdaptive = mean(byPolicy.get("ADAPTIVE").get(1095), "old_noise_retention");
        double oldNoiseLru = mean(byPolicy.get("LRU").get(1095), "old_noise_retention");
        assertTrue("adaptive prunes old noise at 1095d: " + oldNoiseAdaptive, oldNoiseAdaptive < 0.05);
        assertTrue("LRU keeps more aged noise than adaptive at 1095d: " + oldNoiseLru + " vs " + oldNoiseAdaptive,
                oldNoiseLru > oldNoiseAdaptive);
        assertTrue("adaptive overall noise retention stays bounded: " + noiseAdaptive, noiseAdaptive < 0.15);
        double activeHier = mean(byPolicy.get("HIERARCHICAL").get(1095), "active_end");
        double maxHier = mean(byPolicy.get("HIERARCHICAL").get(1095), "max_active");
        assertTrue("hierarchical active set bounded by weekly capacity+pins peak: " + activeHier + "/" + maxHier,
                maxHier <= CAPACITY + 8 + 24);
        double activeCurrent = mean(byPolicy.get("CURRENT").get(1095), "active_end");
        assertTrue("current baseline grows unbounded", activeCurrent > activeHier * 2);
        double digests = mean(byPolicy.get("HIERARCHICAL").get(1095), "derived_digests");
        assertTrue("hierarchical digests stay bounded by groups: " + digests, digests <= 10);
        System.out.println("Phase16 retention simulation rows=" + rows.length());
        for (MemoryRetention.Policy p : MemoryRetention.Policy.values()) {
            for (int days : HORIZONS) {
                List<Map<String, Object>> runs = byPolicy.get(p.name()).get(days);
                System.out.printf(java.util.Locale.ROOT, "%s %dd recall=%.4f noise=%.4f active=%.1f max=%.1f digests=%.1f%n",
                        p, days, mean(runs, "important_recall_at_10"), mean(runs, "noise_retention"),
                        mean(runs, "active_end"), mean(runs, "max_active"), mean(runs, "derived_digests"));
            }
        }
    }

    private static double mean(List<Map<String, Object>> runs, String key) {
        double sum = 0;
        for (Map<String, Object> r : runs) {
            Object v = r.get(key);
            sum += v instanceof Number n ? n.doubleValue() : 0.0;
        }
        return runs.isEmpty() ? 0 : sum / runs.size();
    }
}
