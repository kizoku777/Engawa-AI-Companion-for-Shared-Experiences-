package dev.muse.plus;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * In-memory dynamic-TTL cache and echo-hash lookup table for Stage 1 {@link SceneMemo} results.
 *
 * <p>Wipes immediately on app switches, DRM blackouts, or privacy invalidations.</p>
 */
final class SceneMemoCache {
    static final long TTL_ACTION_MS = 6_000L;
    static final long TTL_VIDEO_MENU_MS = 15_000L;
    static final long TTL_STATIC_FEED_MS = 45_000L;
    static final long ECHO_MAX_AGE_MS = 120_000L;
    static final int RECENT_RING_CAPACITY = 5;
    static final int BY_HASH_CAPACITY = 16;

    private String currentApp = "";
    private SceneMemo currentMemo;
    private final ArrayDeque<SceneMemo> recentRing = new ArrayDeque<>(RECENT_RING_CAPACITY);
    private final Map<Long, SceneMemo> byHash = new LinkedHashMap<>(BY_HASH_CAPACITY, 0.75f, true) {
        @Override protected boolean removeEldestEntry(Map.Entry<Long, SceneMemo> eldest) {
            return size() > BY_HASH_CAPACITY;
        }
    };

    private long cacheHits;
    private long echoHits;

    synchronized void invalidateAll() {
        currentApp = "";
        currentMemo = null;
        recentRing.clear();
        byHash.clear();
    }

    synchronized void resetStats() {
        cacheHits = 0;
        echoHits = 0;
    }

    synchronized long cacheHits() { return cacheHits; }
    synchronized long echoHits() { return echoHits; }

    synchronized void put(String app, SceneMemo memo) {
        String normalized = app == null ? "" : app;
        if (memo == null || memo.isBlackout()) {
            invalidateAll();
            currentApp = normalized;
            return;
        }
        if (!normalized.equals(currentApp)) {
            invalidateAll();
            currentApp = normalized;
        }
        currentMemo = memo;
        while (recentRing.size() >= RECENT_RING_CAPACITY) recentRing.removeFirst();
        recentRing.addLast(memo);
        if (memo.frameHash() != 0L) {
            byHash.put(memo.frameHash(), memo);
        }
    }

    synchronized SceneMemo latest(String app) {
        if (app == null || !app.equals(currentApp)) return null;
        return currentMemo;
    }

    synchronized SceneMemo fresh(String app, long nowMs) {
        if (app == null || !app.equals(currentApp) || currentMemo == null) return null;
        long ttl = ttlMsFor(currentMemo.sceneType());
        if (ttl <= 0L) return null;
        if (nowMs >= currentMemo.capturedAtMs() && nowMs - currentMemo.capturedAtMs() <= ttl) {
            cacheHits++;
            return currentMemo;
        }
        return null;
    }

    synchronized SceneMemo forHash(long hash, String app, long nowMs) {
        if (hash == 0L || app == null || !app.equals(currentApp)) return null;
        SceneMemo memo = byHash.get(hash);
        if (memo == null || memo.isBlackout()) return null;
        if (nowMs >= memo.capturedAtMs() && nowMs - memo.capturedAtMs() <= ECHO_MAX_AGE_MS) {
            echoHits++;
            return memo;
        }
        return null;
    }

    synchronized List<SceneMemo> recent(String app) {
        if (app == null || !app.equals(currentApp)) return List.of();
        return new ArrayList<>(recentRing);
    }

    synchronized String prevSummary(String app) {
        SceneMemo memo = latest(app);
        return memo == null ? "" : memo.toShortSummary();
    }

    static long ttlMsFor(String sceneType) {
        if (sceneType == null) return TTL_VIDEO_MENU_MS;
        return switch (sceneType) {
            case SceneMemo.SCENE_BLACKOUT -> 0L;
            case "gameplay_combat", "action_game" -> TTL_ACTION_MS;
            case "sns_feed", "web_article", "reading", "static_ui" -> TTL_STATIC_FEED_MS;
            default -> TTL_VIDEO_MENU_MS;
        };
    }
}
