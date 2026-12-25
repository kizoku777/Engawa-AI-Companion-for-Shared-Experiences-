package dev.muse.plus;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Structured, neutral visual scene memo produced by Stage 1 perception VLM.
 *
 * <p>Explicitly separates observed facts from {@code uncertainOrOccluded} items to prevent visual
 * hallucination and sycophancy in Stage 2 dialogue generation.</p>
 */
record SceneMemo(
        String sceneType,
        String appContext,
        String mainSubject,
        String deltaFromPrev,
        List<String> hudOrTextVerified,
        String visualMood,
        List<String> uncertainOrOccluded,
        double speakWorthiness,
        double confidence,
        long frameHash,
        long capturedAtMs,
        String modelId
) {
    static final String SCENE_UNKNOWN = "unknown";
    static final String SCENE_BLACKOUT = "blackout_drm";

    static SceneMemo empty(String app, long frameHash, long capturedAtMs) {
        return new SceneMemo(SCENE_UNKNOWN, app == null ? SCENE_UNKNOWN : app, "", "none",
                List.of(), "unclear", List.of(), 0.0, 0.0, frameHash, capturedAtMs, "");
    }

    static SceneMemo parse(String raw, long frameHash, long capturedAtMs, String modelId) {
        if (raw == null || raw.isBlank()) return empty(SCENE_UNKNOWN, frameHash, capturedAtMs);
        String cleaned = stripCodeFence(raw);
        try {
            JSONObject obj = extractObject(cleaned);
            if (obj == null) return empty(SCENE_UNKNOWN, frameHash, capturedAtMs);
            String sceneType = clean(obj.optString("scene_type", SCENE_UNKNOWN), SCENE_UNKNOWN);
            String appContext = clean(obj.optString("app_context", SCENE_UNKNOWN), SCENE_UNKNOWN);
            String mainSubject = limit(clean(obj.optString("main_subject", ""), ""), 60);
            String delta = limit(clean(obj.optString("delta_from_prev", "none"), "none"), 60);
            List<String> hud = readList(obj.optJSONArray("hud_or_text_verified"), 3);
            String visualMood = clean(obj.optString("visual_mood", "unclear"), "unclear");
            List<String> uncertain = readList(obj.optJSONArray("uncertain_or_occluded"), 4);
            double worth = clamp01(obj.optDouble("speak_worthiness", 0.0));
            double conf = clamp01(obj.optDouble("confidence", 0.0));
            return new SceneMemo(sceneType, appContext, mainSubject, delta, hud, visualMood,
                    uncertain, worth, conf, frameHash, capturedAtMs, modelId == null ? "" : modelId);
        } catch (Exception ignored) {
            return empty(SCENE_UNKNOWN, frameHash, capturedAtMs);
        }
    }

    boolean isBlackout() {
        return SCENE_BLACKOUT.equals(sceneType);
    }

    boolean isMeaningful() {
        return !SCENE_UNKNOWN.equals(sceneType) || !mainSubject.isEmpty();
    }

    /** Compact ~80-120 token grounded snippet appended to Stage 2 screen context. */
    String toPromptSnippet() {
        StringBuilder sb = new StringBuilder();
        sb.append("[視覚メモ scene=").append(sceneType)
                .append(" mood=").append(visualMood)
                .append(String.format(Locale.ROOT, " conf=%.2f", confidence))
                .append("]\n");
        if (!mainSubject.isEmpty()) sb.append("観察: ").append(mainSubject).append('\n');
        if (!deltaFromPrev.isEmpty() && !"none".equalsIgnoreCase(deltaFromPrev)) {
            sb.append("変化: ").append(deltaFromPrev).append('\n');
        }
        if (!hudOrTextVerified.isEmpty()) {
            sb.append("確認済み文字: ").append(String.join(" / ", hudOrTextVerified)).append('\n');
        }
        if (!uncertainOrOccluded.isEmpty()) {
            sb.append("不確実/判読不可(断定禁止): ").append(String.join(" / ", uncertainOrOccluded)).append('\n');
        } else if (confidence < 0.6) {
            sb.append("不確実/判読不可(断定禁止): 全体の視認信頼度が低い\n");
        }
        return sb.toString().strip();
    }

    String toShortSummary() {
        if (mainSubject.isEmpty()) return "scene=" + sceneType;
        return sceneType + ": " + mainSubject;
    }

    private static String stripCodeFence(String s) {
        String t = s.strip();
        if (t.startsWith("```")) {
            int nl = t.indexOf('\n');
            if (nl >= 0) t = t.substring(nl + 1);
            if (t.endsWith("```")) t = t.substring(0, t.length() - 3);
        }
        return t.strip();
    }

    private static JSONObject extractObject(String s) throws Exception {
        if (s.startsWith("{")) return new JSONObject(s);
        int start = s.indexOf('{');
        int end = s.lastIndexOf('}');
        if (start >= 0 && end > start) return new JSONObject(s.substring(start, end + 1));
        return null;
    }

    private static List<String> readList(JSONArray arr, int maxItems) {
        if (arr == null || arr.length() == 0) return List.of();
        List<String> out = new ArrayList<>();
        for (int i = 0; i < arr.length() && out.size() < maxItems; i++) {
            String item = clean(arr.optString(i, ""), "");
            if (!item.isEmpty()) out.add(limit(item, 40));
        }
        return List.copyOf(out);
    }

    private static String clean(String s, String fallback) {
        if (s == null) return fallback;
        String t = s.replace('\n', ' ').replace('\r', ' ').strip();
        return t.isEmpty() ? fallback : t;
    }

    private static String limit(String s, int maxLen) {
        return s.length() <= maxLen ? s : s.substring(0, maxLen);
    }

    private static double clamp01(double v) {
        return Double.isFinite(v) ? Math.max(0.0, Math.min(1.0, v)) : 0.0;
    }
}
