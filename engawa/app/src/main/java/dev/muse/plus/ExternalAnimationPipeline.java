package dev.muse.plus;

import android.content.res.AssetManager;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Iterator;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * Experimental Arm C animation runtime controller (debug-only, default OFF via
 * {@link CharacterAnimationFlags#PREF_EXTERNAL_PIPELINE}).
 *
 * Adapts MIT-licensed authoring/runtime techniques from:
 * - Make Desktop Pet (jj199703/make-desktop-pet@833edab): torso-axis anchor alignment,
 *   state-lazy bounded prefetch, non-restarting transitions, per-frame timing preservation.
 * - Desktop Pet (TonyNa-code/desktop-pet@1069236): decoupled continuous life channels
 *   (blink/breath/gaze/lip-sync) vs paced emotion dwell (2-4 s target).
 *
 * Pure-Java logic (except the thin AssetManager JSON loader) so all alignment, selective
 * cross-fade, dwell, 30fps cadence and prefetch invariants are deterministically JVM-testable.
 * Never touches cognition, memory, screen recognition, privacy/consent, or LLM APIs.
 */
final class ExternalAnimationPipeline {
    static final String CORRECTIONS_ASSET = "engawa/external_anchor_corrections.json";
    /** Target emotion dwell window (2-4 s per NEON_HANDOFF.md); urgent evidence-backed events may interrupt. */
    static final long DEFAULT_EMOTION_DWELL_MS = 2800L;
    /** Smooth cross-fade duration for same-body expression transitions. */
    static final long SAME_BODY_CROSSFADE_MS = 160L;
    /** Crisp settle envelope after a dissimilar full-body pose handoff (zero double-contour ghosting). */
    static final long POSE_HANDOFF_SETTLE_MS = 65L;
    /** Target visible active/idle frame interval on FULL budget (~30 fps, vsync-aligned). */
    static final int TARGET_30FPS_MS = 33;
    /** Bounded async prefetch window per action clip. */
    static final int MAX_PREFETCH_FRAMES = 8;

    private static final Set<String> INSTANT_SWAP_SPRITES = Set.of(
            "expressions/blink", "expressions/talk_small", "expressions/talk_large");
    private static final Set<String> URGENT_EXPRESSIONS = Set.of(
            "surprise", "surprise_mild", "win", "happy", "laugh", "laugh_big",
            "sad", "tear", "cry", "angry", "pout", "worry", "sleep");

    record AnchorCorrection(float dx1024, float dy1024, float scale) {
        static final AnchorCorrection IDENTITY = new AnchorCorrection(0f, 0f, 1f);
        boolean isIdentity() {
            return Math.abs(dx1024) < 0.01f && Math.abs(dy1024) < 0.01f && Math.abs(scale - 1f) < 0.0005f;
        }
    }

    enum BlendMode { NONE, SMOOTH_CROSSFADE, CRISP_HANDOFF }

    record CrossfadePlan(BlendMode mode, float outgoingAlpha, float incomingAlpha, float settleScale) {
        static final CrossfadePlan NONE = new CrossfadePlan(BlendMode.NONE, 0f, 1f, 1f);
    }

    record Telemetry(
            long framesRendered,
            long intentionalSwitches,
            long suppressedRapidSwitches,
            long smoothCrossfades,
            long ghostPreventedHandoffs,
            long cacheHits,
            long cacheMisses,
            long lastGoodFallbacks,
            long prefetchEnqueued
    ) {}

    private final Map<String, AnchorCorrection> corrections;
    private final Set<String> dissimilarPoseKeys;

    // Decoupled emotion dwell state
    private String heldExpression = "idle";
    private long heldSinceMs = Long.MIN_VALUE;

    // Resolved sprite transition state
    private String currentSpriteKey = "";
    private String previousSpriteKey = "";
    private long spriteSwitchedAtMs = Long.MIN_VALUE;
    private BlendMode activeBlendMode = BlendMode.NONE;

    // Last prefetched action id (state-lazy, non-repeating)
    private String lastPrefetchedAction = "";

    // Telemetry counters
    private long framesRendered;
    private long intentionalSwitches;
    private long suppressedRapidSwitches;
    private long smoothCrossfades;
    private long ghostPreventedHandoffs;
    private long cacheHits;
    private long cacheMisses;
    private long lastGoodFallbacks;
    private long prefetchEnqueued;

    ExternalAnimationPipeline(Map<String, AnchorCorrection> corrections, Set<String> dissimilarPoseKeys) {
        this.corrections = corrections == null ? Map.of() : Collections.unmodifiableMap(new HashMap<>(corrections));
        this.dissimilarPoseKeys = dissimilarPoseKeys == null ? Set.of() : Collections.unmodifiableSet(new HashSet<>(dissimilarPoseKeys));
    }

    static ExternalAnimationPipeline parseJson(String jsonText) {
        if (jsonText == null || jsonText.isBlank()) return new ExternalAnimationPipeline(Map.of(), Set.of());
        try {
            JSONObject root = new JSONObject(jsonText);
            Map<String, AnchorCorrection> map = new HashMap<>();
            JSONObject corrObj = root.optJSONObject("corrections");
            if (corrObj != null) {
                for (Iterator<String> it = corrObj.keys(); it.hasNext(); ) {
                    String key = it.next();
                    JSONObject entry = corrObj.optJSONObject(key);
                    if (entry == null) continue;
                    float dx = clamp((float) entry.optDouble("dx1024", 0.0), -110f, 110f);
                    float dy = clamp((float) entry.optDouble("dy1024", 0.0), -80f, 80f);
                    float scale = clamp((float) entry.optDouble("scale", 1.0), 0.88f, 1.12f);
                    map.put(key, new AnchorCorrection(dx, dy, scale));
                }
            }
            Set<String> dissimilar = new HashSet<>();
            JSONArray arr = root.optJSONArray("dissimilarPoseKeys");
            if (arr != null) {
                for (int i = 0; i < arr.length(); i++) {
                    String k = arr.optString(i, "");
                    if (!k.isEmpty()) dissimilar.add(k);
                }
            }
            return new ExternalAnimationPipeline(map, dissimilar);
        } catch (JSONException malformed) {
            return new ExternalAnimationPipeline(Map.of(), Set.of());
        }
    }

    static ExternalAnimationPipeline loadFromAssets(AssetManager assets) {
        if (assets == null) return null;
        try (var stream = assets.open(CORRECTIONS_ASSET)) {
            String json = new String(stream.readAllBytes(), StandardCharsets.UTF_8);
            return parseJson(json);
        } catch (IOException unavailable) {
            return new ExternalAnimationPipeline(Map.of(), Set.of());
        }
    }

    /** Render-space coordinate/scale alignment in 1024 logical canvas coordinates (raw WebP untouched). */
    AnchorCorrection correctionFor(String assetKey) {
        if (assetKey == null || assetKey.isEmpty()) return AnchorCorrection.IDENTITY;
        return corrections.getOrDefault(assetKey, AnchorCorrection.IDENTITY);
    }

    int correctionCount() { return corrections.size(); }
    int dissimilarPoseCount() { return dissimilarPoseKeys.size(); }
    boolean isDissimilarPose(String assetKey) { return assetKey != null && dissimilarPoseKeys.contains(assetKey); }

    /**
     * Decouples emotion dwell (2.8 s default) from blinks, gaze, mouth lip-sync and breathing.
     * Urgent evidence-backed reactions and speech interrupt immediately without delay.
     */
    synchronized String resolveExpression(long nowMs, String desired, boolean speaking, boolean urgent) {
        String target = (desired == null || desired.isBlank()) ? "idle" : desired;
        if (heldSinceMs == Long.MIN_VALUE) {
            heldExpression = target;
            heldSinceMs = nowMs;
            return heldExpression;
        }
        if (target.equals(heldExpression)) {
            return heldExpression;
        }
        boolean allowInterrupt = urgent || speaking || URGENT_EXPRESSIONS.contains(target);
        long elapsed = nowMs >= heldSinceMs ? nowMs - heldSinceMs : DEFAULT_EMOTION_DWELL_MS;
        if (allowInterrupt || elapsed >= DEFAULT_EMOTION_DWELL_MS) {
            heldExpression = target;
            heldSinceMs = nowMs;
            intentionalSwitches++;
            return heldExpression;
        }
        suppressedRapidSwitches++;
        return heldExpression;
    }

    /**
     * Silhouette-aware transition planner:
     * - Same-body expressions: smooth 160 ms cross-fade with outgoing alpha decay (no snap, no halo).
     * - Dissimilar full-body poses (measured IoU < 0.78): crisp handoff with 65 ms micro-settle (zero double-contour ghosting).
     * - Blink & lip-sync sprites: instant swap (0 ms blend, zero lip-sync delay).
     */
    synchronized CrossfadePlan observeSpriteAndPlan(String key, long nowMs) {
        String safeKey = key == null ? "" : key;
        if (!safeKey.equals(currentSpriteKey)) {
            if (currentSpriteKey.isEmpty() || INSTANT_SWAP_SPRITES.contains(currentSpriteKey)
                    || INSTANT_SWAP_SPRITES.contains(safeKey)) {
                previousSpriteKey = "";
                spriteSwitchedAtMs = Long.MIN_VALUE;
                activeBlendMode = BlendMode.NONE;
            } else if (dissimilarPoseKeys.contains(currentSpriteKey) || dissimilarPoseKeys.contains(safeKey)) {
                previousSpriteKey = "";
                spriteSwitchedAtMs = nowMs;
                activeBlendMode = BlendMode.CRISP_HANDOFF;
                ghostPreventedHandoffs++;
            } else {
                previousSpriteKey = currentSpriteKey;
                spriteSwitchedAtMs = nowMs;
                activeBlendMode = BlendMode.SMOOTH_CROSSFADE;
                smoothCrossfades++;
            }
            currentSpriteKey = safeKey;
        }
        if (activeBlendMode == BlendMode.SMOOTH_CROSSFADE && spriteSwitchedAtMs != Long.MIN_VALUE) {
            float raw = Math.max(0f, (nowMs - spriteSwitchedAtMs) / (float) SAME_BODY_CROSSFADE_MS);
            if (raw < 1f && !previousSpriteKey.isEmpty() && !previousSpriteKey.equals(safeKey)) {
                float blend = smoothstep(raw);
                return new CrossfadePlan(BlendMode.SMOOTH_CROSSFADE, 1f - 0.65f * blend, blend, 1f);
            }
            previousSpriteKey = "";
            activeBlendMode = BlendMode.NONE;
        } else if (activeBlendMode == BlendMode.CRISP_HANDOFF && spriteSwitchedAtMs != Long.MIN_VALUE) {
            float raw = Math.max(0f, (nowMs - spriteSwitchedAtMs) / (float) POSE_HANDOFF_SETTLE_MS);
            if (raw < 1f) {
                float s = 0.985f + 0.015f * smoothstep(raw);
                return new CrossfadePlan(BlendMode.CRISP_HANDOFF, 0f, 1f, s);
            }
            activeBlendMode = BlendMode.NONE;
        }
        return CrossfadePlan.NONE;
    }

    synchronized String previousSpriteKey() { return previousSpriteKey; }

    /**
     * 30 fps visible active/idle cadence on FULL budget, strictly respecting thermal/low-power/screen-off limits.
     * Returns 0 when non-interactive (screen off).
     */
    static int nextFrameIntervalMs(int activeCapMs, int idleCapMs, int idleStaticCapMs,
                                   boolean activeMotion, boolean saving, boolean interactive) {
        if (!interactive) return 0;
        if (saving || activeCapMs >= 200) return Math.max(100, activeCapMs);
        if (activeCapMs >= 100) return activeCapMs; // MODERATE / SEVERE thermal
        if (activeCapMs >= 66) return activeMotion ? 50 : 66; // LIGHT thermal
        return TARGET_30FPS_MS; // FULL budget: steady 30 fps visible active & idle
    }

    /**
     * State-lazy bounded prefetch list (Make Desktop Pet main.rs:ensure_state pattern).
     * Returns at most {@link #MAX_PREFETCH_FRAMES} unique keys once per action start.
     */
    synchronized List<String> prefetchKeysForAction(MascotTrack track, String actionId) {
        if (track == null || actionId == null || actionId.isEmpty() || actionId.equals(lastPrefetchedAction)) {
            return List.of();
        }
        lastPrefetchedAction = actionId;
        LinkedHashSet<String> keys = new LinkedHashSet<>();
        if (track.expansion != null) {
            Expansion.Clip clip = track.expansion.clips.get(actionId);
            if (clip == null && !actionId.startsWith("extra/")) {
                clip = track.expansion.clips.get("extra/" + actionId);
            }
            if (clip != null) {
                for (Expansion.Phase ph : clip.phases()) {
                    if (keys.size() >= MAX_PREFETCH_FRAMES) break;
                    keys.add(ph.path());
                    for (String ly : ph.layers()) {
                        if (keys.size() >= MAX_PREFETCH_FRAMES) break;
                        keys.add(ly);
                    }
                }
            }
        }
        if (keys.isEmpty()) {
            MascotTrack.Sequence seq = track.sequences.get(actionId);
            if (seq != null) {
                for (String p : seq.paths()) {
                    if (keys.size() >= MAX_PREFETCH_FRAMES) break;
                    keys.add(p);
                }
            }
        }
        prefetchEnqueued += keys.size();
        return new ArrayList<>(keys);
    }

    synchronized void noteFrameRendered() { framesRendered++; }
    synchronized void noteCacheHit() { cacheHits++; }
    synchronized void noteCacheMiss() { cacheMisses++; }
    synchronized void noteLastGoodFallback() { lastGoodFallbacks++; }

    synchronized Telemetry telemetry() {
        return new Telemetry(framesRendered, intentionalSwitches, suppressedRapidSwitches,
                smoothCrossfades, ghostPreventedHandoffs, cacheHits, cacheMisses,
                lastGoodFallbacks, prefetchEnqueued);
    }

    synchronized void reset() {
        heldExpression = "idle";
        heldSinceMs = Long.MIN_VALUE;
        currentSpriteKey = "";
        previousSpriteKey = "";
        spriteSwitchedAtMs = Long.MIN_VALUE;
        activeBlendMode = BlendMode.NONE;
        lastPrefetchedAction = "";
    }

    static float smoothstep(float t) {
        float x = clamp(t, 0f, 1f);
        return x * x * (3f - 2f * x);
    }

    /**
     * Background-thread pixel hygiene for decoded bitmaps (Arm C only; raw WebP files stay untouched):
     * 1. Zeroes RGB channels on fully transparent pixels (a == 0) per Make Desktop Pet validate_pet.py.
     * 2. Applies Engawa's existing Stage4 AlphaDefringe to remove near-white edge halos.
     */
    static void cleanDecodedPixels(int[] argb) {
        if (argb == null || argb.length == 0) return;
        for (int i = 0; i < argb.length; i++) {
            if (((argb[i] >>> 24) & 0xff) == 0) argb[i] = 0;
        }
        dev.engawa.anim.AlphaDefringe.defringeInPlace(argb);
    }

    private static float clamp(float v, float min, float max) {
        return Math.max(min, Math.min(max, v));
    }
}
