package dev.engawa.character;

import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Semantic Action ID -> Character-pack asset/rig resolver (Phase 2).
 *
 * <p>Preserves full backwards compatibility with all 53 existing Engawa semantic action IDs
 * (16 base + 37 {@code extra/*} expansion IDs) plus Phase 6 non-verbal humor IDs, while allowing
 * arbitrary character packs with partial or different asset inventories to degrade gracefully
 * without ever crashing or requiring edits to {@code MuseOverlay} or {@code CompanionPolicy}.</p>
 */
public final class AnimationResolver {

    public enum ResolutionTier {
        EXACT_PACK_ANIMATION,
        EXACT_PACK_POSE,
        MANIFEST_ALIAS,
        SEMANTIC_FAMILY_FALLBACK,
        PROCEDURAL_RIG_FALLBACK,
        IDLE_SAFE_FALLBACK
    }

    public record ResolvedAction(
            String requestedId,
            String resolvedExpression,
            String resolvedPoseKey,
            String resolvedRigAction,
            ResolutionTier tier,
            boolean redirectEarToBrowHead,
            boolean usedFallback
    ) {}

    /** Complete canonical list of the 53 existing Engawa semantic action IDs (16 base + 37 extra). */
    public static final List<String> LEGACY_53_ACTIONS = List.of(
            // 16 base actions
            "pet", "win", "surprise", "sad", "interesting", "sleep", "tea", "read",
            "rest", "laugh", "music", "tense", "lose", "walk", "stretch", "idle_alive",
            // 37 expansion actions
            "extra/victory", "extra/victory_comeback", "extra/victory_double_jump",
            "extra/laugh_shoulder", "extra/laugh_hard", "extra/angry", "extra/angry_big",
            "extra/frustrated", "extra/head_shake", "extra/sad", "extra/cry", "extra/moved",
            "extra/emotional_silence", "extra/startled", "extra/scared_watch", "extra/hide_peek",
            "extra/trembling", "extra/nervous", "extra/curious_lean", "extra/realization",
            "extra/explain", "extra/debate", "extra/nod", "extra/book_react", "extra/book_sad",
            "extra/dance", "extra/dance_excited", "extra/music_end", "extra/head_bob",
            "extra/walk_left", "extra/sit_down", "extra/stand_up", "extra/look_around",
            "extra/tea_hot", "extra/pet_shy", "extra/ticklish", "extra/lifted"
    );

    /** Semantic fallback map: maps every canonical action ID to ordered candidate expression names. */
    private static final Map<String, List<String>> SEMANTIC_FAMILIES;
    static {
        Map<String, List<String>> m = new LinkedHashMap<>();
        // Base 16
        m.put("pet", List.of("happy", "blush", "relaxed", "idle"));
        m.put("win", List.of("excited", "happy", "laugh", "idle"));
        m.put("surprise", List.of("surprise", "surprise_mild", "curious", "idle"));
        m.put("sad", List.of("sad", "worry", "tear", "idle"));
        m.put("interesting", List.of("curious", "think", "happy", "idle"));
        m.put("sleep", List.of("sleep", "sleepy", "relaxed", "idle"));
        m.put("tea", List.of("relaxed", "happy", "idle"));
        m.put("read", List.of("focus", "think", "relaxed", "idle"));
        m.put("rest", List.of("relaxed", "sleepy", "idle"));
        m.put("laugh", List.of("laugh", "happy", "excited", "idle"));
        m.put("music", List.of("happy", "relaxed", "idle"));
        m.put("tense", List.of("serious", "focus", "worry", "idle"));
        m.put("lose", List.of("sad", "pout", "worry", "idle"));
        m.put("walk", List.of("idle", "happy"));
        m.put("stretch", List.of("relaxed", "happy", "idle"));
        m.put("idle_alive", List.of("idle", "relaxed"));
        // Expansion 37
        m.put("extra/victory", List.of("excited", "happy", "laugh", "idle"));
        m.put("extra/victory_comeback", List.of("excited", "laugh", "happy", "idle"));
        m.put("extra/victory_double_jump", List.of("excited", "laugh_big", "happy", "idle"));
        m.put("extra/laugh_shoulder", List.of("laugh", "happy", "idle"));
        m.put("extra/laugh_hard", List.of("laugh_big", "laugh", "happy", "idle"));
        m.put("extra/angry", List.of("angry", "pout", "serious", "idle"));
        m.put("extra/angry_big", List.of("angry", "serious", "pout", "idle"));
        m.put("extra/frustrated", List.of("pout", "angry", "sad", "idle"));
        m.put("extra/head_shake", List.of("confused", "pout", "serious", "idle"));
        m.put("extra/sad", List.of("sad", "tear", "worry", "idle"));
        m.put("extra/cry", List.of("cry", "tear", "sad", "idle"));
        m.put("extra/moved", List.of("tear", "happy", "sad", "idle"));
        m.put("extra/emotional_silence", List.of("relaxed", "sad", "serious", "idle"));
        m.put("extra/startled", List.of("surprise", "worry", "idle"));
        m.put("extra/scared_watch", List.of("worry", "serious", "sad", "idle"));
        m.put("extra/hide_peek", List.of("worry", "shy", "curious", "idle"));
        m.put("extra/trembling", List.of("worry", "sad", "idle"));
        m.put("extra/nervous", List.of("worry", "serious", "think", "idle"));
        m.put("extra/curious_lean", List.of("curious", "think", "idle"));
        m.put("extra/realization", List.of("surprise_mild", "curious", "happy", "idle"));
        m.put("extra/explain", List.of("happy", "curious", "idle"));
        m.put("extra/debate", List.of("serious", "think", "curious", "idle"));
        m.put("extra/nod", List.of("happy", "relaxed", "idle"));
        m.put("extra/book_react", List.of("curious", "happy", "think", "idle"));
        m.put("extra/book_sad", List.of("sad", "tear", "worry", "idle"));
        m.put("extra/dance", List.of("happy", "excited", "laugh", "idle"));
        m.put("extra/dance_excited", List.of("excited", "laugh", "happy", "idle"));
        m.put("extra/music_end", List.of("relaxed", "happy", "idle"));
        m.put("extra/head_bob", List.of("happy", "relaxed", "idle"));
        m.put("extra/walk_left", List.of("idle", "happy"));
        m.put("extra/sit_down", List.of("relaxed", "idle"));
        m.put("extra/stand_up", List.of("idle", "happy"));
        m.put("extra/look_around", List.of("curious", "idle"));
        m.put("extra/tea_hot", List.of("surprise_mild", "shy", "idle"));
        m.put("extra/pet_shy", List.of("shy", "blush", "happy", "idle"));
        m.put("extra/ticklish", List.of("laugh", "shy", "happy", "idle"));
        m.put("extra/lifted", List.of("surprise", "shy", "idle"));
        // Phase 6 non-verbal humor semantic IDs
        m.put("humor/exasperated_stare", List.of("pout", "serious", "confused", "idle"));
        m.put("humor/half_lid_deadpan", List.of("smug", "focus", "serious", "idle"));
        m.put("humor/wry_smile", List.of("shy", "happy", "relaxed", "idle"));
        m.put("humor/smug_proud", List.of("smug", "happy", "idle"));
        m.put("humor/surprise_to_laugh", List.of("surprise", "laugh", "happy", "idle"));
        m.put("humor/silent_tsukkomi", List.of("confused", "pout", "surprise_mild", "idle"));
        m.put("humor/micro_silence_beat", List.of("serious", "think", "idle"));
        m.put("humor/shy_coverup", List.of("shy", "blush", "happy", "idle"));
        m.put("humor/hope_and_let_down", List.of("sad", "worry", "pout", "idle"));
        m.put("humor/victory_afterglow", List.of("happy", "relaxed", "excited", "idle"));
        SEMANTIC_FAMILIES = Collections.unmodifiableMap(m);
    }

    /** Resolves any semantic action ID against the active character pack with deterministic fallback. */
    public static ResolvedAction resolve(PortableCharacterPack pack, String actionId) {
        String req = actionId == null ? "idle" : actionId.strip();
        boolean redirectEar = pack != null && !pack.rig.hasEars();
        if (pack == null) {
            return new ResolvedAction(req, "idle", "", "idle_alive",
                    ResolutionTier.IDLE_SAFE_FALLBACK, true, true);
        }

        // 1. Exact pack animation sequence
        if (pack.animations.containsKey(req)) {
            String firstExpr = pack.animations.get(req).get(0).expression();
            String safeExpr = pack.expressions.containsKey(firstExpr) ? firstExpr : "idle";
            return new ResolvedAction(req, safeExpr, "", req,
                    ResolutionTier.EXACT_PACK_ANIMATION, redirectEar, false);
        }

        // 2. Exact pack pose
        if (pack.poses.containsKey(req)) {
            return new ResolvedAction(req, "idle", req, req,
                    ResolutionTier.EXACT_PACK_POSE, redirectEar, false);
        }

        // 3. Manifest alias map
        String alias = pack.aliases.get(req);
        if (alias != null && !alias.isBlank()) {
            if (pack.expressions.containsKey(alias)) {
                return new ResolvedAction(req, alias, "", req,
                        ResolutionTier.MANIFEST_ALIAS, redirectEar, false);
            }
            if (pack.poses.containsKey(alias)) {
                return new ResolvedAction(req, "idle", alias, req,
                        ResolutionTier.MANIFEST_ALIAS, redirectEar, false);
            }
        }

        // 4. Semantic family fallback against expressions present in the pack
        List<String> family = SEMANTIC_FAMILIES.get(req);
        if (family == null && req.startsWith("extra/")) {
            family = SEMANTIC_FAMILIES.get(req.substring(6));
        }
        if (family != null) {
            for (String candidate : family) {
                if (pack.expressions.containsKey(candidate)) {
                    return new ResolvedAction(req, candidate, "", req,
                            ResolutionTier.SEMANTIC_FAMILY_FALLBACK, redirectEar, true);
                }
            }
        }

        // 5. Procedural rig fallback (for mesh_rig / layered packs with only idle expression)
        if (pack.rendererType == PortableCharacterPack.RendererType.MESH_RIG
                || pack.rendererType == PortableCharacterPack.RendererType.LAYERED_PNG) {
            return new ResolvedAction(req, "idle", "", req,
                    ResolutionTier.PROCEDURAL_RIG_FALLBACK, redirectEar, true);
        }

        // 6. Ultimate safe fallback
        return new ResolvedAction(req, "idle", "", "idle_alive",
                ResolutionTier.IDLE_SAFE_FALLBACK, redirectEar, true);
    }

    private AnimationResolver() {}
}
