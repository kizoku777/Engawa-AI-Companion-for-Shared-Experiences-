package dev.muse.plus;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.atomic.AtomicLong;

/**
 * Store-facing Phase 16 humor integration. Opt-in via {@link Phase16Flags#HUMOR}; the tiny Stage 12 model
 * ({@link Phase16Flags#TINY_HUMOR_MODEL}) and inside-joke memory ({@link Phase16Flags#INSIDE_JOKES}) are
 * independent sub-flags. No API call is ever made here; legacy callers are unaffected while flags are off.
 */
final class HumorIntegration {
    private static volatile TinyHumorModel cachedModel;
    private static volatile String cachedModelPath = "";
    private static final AtomicLong evaluations = new AtomicLong();
    private static final AtomicLong jokes = new AtomicLong();
    private static final AtomicLong vetoed = new AtomicLong();

    private HumorIntegration() {}

    static void resetForTests() { cachedModel = null; cachedModelPath = ""; evaluations.set(0); jokes.set(0); vetoed.set(0); }

    static TinyHumorModel model(Store store) {
        return model(store, false);
    }

    static TinyHumorModel model(Store store, boolean allowOptInModel) {
        if (store == null) return null;
        if (!allowOptInModel && !Phase16Flags.enabled(store, Phase16Flags.TINY_HUMOR_MODEL)) return null;
        String path = TinyHumorModel.ASSET_LINEAR;
        TinyHumorModel m = cachedModel;
        if (m != null && path.equals(cachedModelPath)) return m;
        synchronized (HumorIntegration.class) {
            if (cachedModel != null && path.equals(cachedModelPath)) return cachedModel;
            TinyHumorModel loaded = TinyHumorModel.loadAsset(store.context(), path);
            if (loaded == null) loaded = TinyHumorModel.loadAsset(store.context(), TinyHumorModel.ASSET_MLP);
            cachedModel = loaded;
            cachedModelPath = path;
            return loaded;
        }
    }

    /** Merges persisted rejection/feedback/cooldown/deletion state into the input, then decides locally. */
    static UnifiedHumorPolicy.Result decide(Store store, UnifiedHumorPolicy.Input input) {
        return decide(store, input, false, false);
    }

    /** Phase 17 opt-in overload: enables inside-joke templates and the tiny judge without changing PR#24 defaults. */
    static UnifiedHumorPolicy.Result decide(Store store, UnifiedHumorPolicy.Input input,
                                            boolean allowInsideJokes, boolean allowTinyModel) {
        return decideMerged(store, mergeState(store, input, allowInsideJokes), allowTinyModel);
    }

    /** Decides on an already merged input (avoids reading/merging persisted state twice in one coordinator tick). */
    static UnifiedHumorPolicy.Result decideMerged(Store store, UnifiedHumorPolicy.Input merged, boolean allowTinyModel) {
        evaluations.incrementAndGet();
        TinyHumorModel m = model(store, allowTinyModel);
        UnifiedHumorPolicy.Result r = UnifiedHumorPolicy.decide(merged == null
                ? new UnifiedHumorPolicy.Input(System.currentTimeMillis()) : merged, m);
        if (r.isJoke()) jokes.incrementAndGet();
        if (!r.vetoes().isEmpty()) vetoed.incrementAndGet();
        return r;
    }

    static UnifiedHumorPolicy.Input mergeState(Store store, UnifiedHumorPolicy.Input input, boolean allowInsideJokes) {
        UnifiedHumorPolicy.Input in = input == null ? new UnifiedHumorPolicy.Input(System.currentTimeMillis()) : input;
        if (store != null) {
            try {
                NarrativeMemory.Persistence p = store.narrative();
                Set<String> rejected = new LinkedHashSet<>(in.rejectedTopics);
                rejected.addAll(HumorStateStore.rejectedTopics(p));
                Set<String> deletedIds = new LinkedHashSet<>(in.deletedIds);
                for (String source : UnifiedMemoryLedger.deletedSources(p)) {
                    deletedIds.add(source);
                    // Policy memory refs use the bare entry id; tombstones use the canonical "entry:<id>" form.
                    if (source.startsWith(UnifiedMemoryLedger.ENTRY_PREFIX)) {
                        String raw = source.substring(UnifiedMemoryLedger.ENTRY_PREFIX.length());
                        if (!raw.isBlank()) deletedIds.add(raw);
                    }
                }
                Set<String> deletedTerms = new LinkedHashSet<>(in.deletedTerms);
                deletedTerms.addAll(HumorStateStore.deletedTerms(p));
                List<UnifiedHumorPolicy.Feedback> fb = new ArrayList<>(in.feedback);
                for (UnifiedHumorPolicy.Feedback persisted : HumorStateStore.feedbackForPolicy(p)) {
                    if (!fb.contains(persisted)) fb.add(persisted);
                }
                Map<String, Long> uses = new LinkedHashMap<>(HumorStateStore.recentUses(p));
                uses.putAll(in.recentUses);
                in.rejectedTopics(new ArrayList<>(rejected)).deletedIds(new ArrayList<>(deletedIds))
                        .deletedTerms(new ArrayList<>(deletedTerms)).feedback(fb).recentUses(uses);
                in.insideJokeEnabled(allowInsideJokes || in.insideJokeEnabled
                        || Phase16Flags.enabled(store, Phase16Flags.INSIDE_JOKES));
            } catch (RuntimeException ignored) {}
        }
        return in;
    }

    /** Persists a spoken joke use only after the output was actually accepted/displayed. */
    static void recordUse(Store store, UnifiedHumorPolicy.Input input, UnifiedHumorPolicy.Result result,
                          String label, String topic, String sourceMemoryId, String workKey) {
        recordUseAndId(store, input, result, label, topic, sourceMemoryId, workKey);
    }

    static String recordUseAndId(Store store, UnifiedHumorPolicy.Input input, UnifiedHumorPolicy.Result result,
                                 String label, String topic, String sourceMemoryId, String workKey) {
        if (store == null || result == null || !result.isJoke()) return "";
        try {
            String jokeId = "";
            if (input != null) {
                for (UnifiedHumorPolicy.MemoryRef m : input.memories) {
                    if (!m.id.isEmpty() && result.memoryIds().contains(m.id)) {
                        jokeId = m.jokeId.isEmpty() ? m.id : m.jokeId;
                        break;
                    }
                }
            }
            if (jokeId.isEmpty()) jokeId = "rule:" + result.humorType() + ":" + Integer.toHexString(result.text().hashCode());
            String src = result.memoryIds().isEmpty() ? "" : result.memoryIds().get(0);
            HumorStateStore.recordUse(store.narrative(), jokeId, topic, label, src, workKey,
                    input == null ? System.currentTimeMillis() : input.nowMs);
            return jokeId;
        } catch (RuntimeException ignored) {
            return "";
        }
    }

    static boolean onFeedback(Store store, String jokeId, String topic, String signal, long now) {
        if (store == null) return false;
        try { return HumorStateStore.onFeedback(store.narrative(), jokeId, topic, signal, now); }
        catch (RuntimeException ignored) { return false; }
    }

    static void onExplicitReject(Store store, String jokeId, String topic, List<String> aliases, long now) {
        if (store == null) return;
        try { HumorStateStore.onExplicitReject(store.narrative(), jokeId, topic, aliases, now); }
        catch (RuntimeException ignored) {}
    }

    /**
     * Prompt hook used by the observation path. Returns empty unless the feature flag is on and a safe joke
     * candidate passed every local gate. Never includes raw deleted/rejected content.
     */
    static String contextHint(Store store, String activity, String scene, String observation, String userUtterance,
                              boolean userSpeaking, float distress, float seriousness, long now) {
        if (store == null || !Phase16Flags.enabled(store, Phase16Flags.HUMOR)) return "";
        try {
            UnifiedHumorPolicy.Input in = new UnifiedHumorPolicy.Input(now)
                    .activity(activity).scene(scene).observation(observation).userUtterance(userUtterance)
                    .userSpeaking(userSpeaking)
                    .signals(new UnifiedHumorPolicy.Signals().distress(distress).seriousness(seriousness));
            UnifiedHumorPolicy.Result r = decide(store, in);
            if (!r.isJoke()) return "";
            return "\n[端末ユーモア候補] type=" + r.humorType() + " intensity=" + r.intensity()
                    + " text=" + r.text() + "（安全ゲート通過済み。不要なら無視してよい）";
        } catch (RuntimeException ignored) {
            return "";
        }
    }

    static String diagnostics() {
        return "{\"evaluations\":" + evaluations.get() + ",\"jokes\":" + jokes.get()
                + ",\"vetoed\":" + vetoed.get() + ",\"model\":" + (cachedModel != null) + "}";
    }
}
