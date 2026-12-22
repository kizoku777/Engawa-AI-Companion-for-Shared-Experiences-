package dev.muse.plus;

import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * Pure-Java numeric PSD layer mapping loader and emotion resolver (contains zero artwork).
 * Maps user-imported PSD folder/layer indices to named Engawa expression presets.
 */
final class PsdTachieMapping {
    static final String DEFAULT_ASSET_PATH = "psd_presets/itako_layer_mapping.json";

    final String schema;
    final String targetPsd;
    final String folderBody;
    final String folderExpression;
    final String folderEye;
    final String folderMouth;
    final String folderBrow;
    final String folderEmotion;
    final int bodyBaseLayerIndex;
    final Map<String, Integer> overlayLayerIndices;
    final String defaultIdle;
    final String defaultTalkOpen;
    final String defaultTalkSmall;
    final String defaultBlink;
    final Map<String, String> emotionMap;
    final Map<String, PresetSpec> presets;

    static final class PresetSpec {
        final String key;
        final String num;
        final String group;
        final String name;
        final String usage;
        final String motion;
        final boolean blink;
        final int eye;
        final int mouth;
        final int brow;
        final Integer emotion; // nullable
        final List<String> overlays;

        PresetSpec(String key, String num, String group, String name, String usage,
                   String motion, boolean blink, int eye, int mouth, int brow,
                   Integer emotion, List<String> overlays) {
            this.key = key;
            this.num = num;
            this.group = group;
            this.name = name;
            this.usage = usage;
            this.motion = motion;
            this.blink = blink;
            this.eye = eye;
            this.mouth = mouth;
            this.brow = brow;
            this.emotion = emotion;
            this.overlays = Collections.unmodifiableList(overlays);
        }
    }

    private PsdTachieMapping(
            String schema, String targetPsd,
            String folderBody, String folderExpression,
            String folderEye, String folderMouth, String folderBrow, String folderEmotion,
            int bodyBaseLayerIndex, Map<String, Integer> overlayLayerIndices,
            String defaultIdle, String defaultTalkOpen, String defaultTalkSmall, String defaultBlink,
            Map<String, String> emotionMap, Map<String, PresetSpec> presets) {
        this.schema = schema;
        this.targetPsd = targetPsd;
        this.folderBody = folderBody;
        this.folderExpression = folderExpression;
        this.folderEye = folderEye;
        this.folderMouth = folderMouth;
        this.folderBrow = folderBrow;
        this.folderEmotion = folderEmotion;
        this.bodyBaseLayerIndex = bodyBaseLayerIndex;
        this.overlayLayerIndices = Collections.unmodifiableMap(overlayLayerIndices);
        this.defaultIdle = defaultIdle;
        this.defaultTalkOpen = defaultTalkOpen;
        this.defaultTalkSmall = defaultTalkSmall;
        this.defaultBlink = defaultBlink;
        this.emotionMap = Collections.unmodifiableMap(emotionMap);
        this.presets = Collections.unmodifiableMap(presets);
    }

    static PsdTachieMapping parse(String jsonText) throws JSONException {
        JSONObject root = new JSONObject(jsonText);
        String schema = root.optString("schema", "engawa-psd-layer-mapping-v2");
        String targetPsd = root.optString("target_psd", "");

        JSONObject folders = root.getJSONObject("folders");
        String fBody = folders.optString("body", "体");
        String fExpr = folders.optString("expression", "表情");
        String fEye = folders.optString("eye", "目");
        String fMouth = folders.optString("mouth", "口");
        String fBrow = folders.optString("brow", "眉");
        String fEmo = folders.optString("emotion", "エモーション");

        int bodyBaseIdx = root.optInt("body_base_layer_index", -1);
        Map<String, Integer> overlays = new LinkedHashMap<>();
        JSONObject ovJson = root.optJSONObject("overlay_layer_indices");
        if (ovJson != null) {
            for (var it = ovJson.keys(); it.hasNext(); ) {
                String k = it.next();
                overlays.put(k, ovJson.getInt(k));
            }
        }

        JSONObject defs = root.optJSONObject("defaults");
        String dIdle = defs != null ? defs.optString("idle", "normal_close") : "normal_close";
        String dTalkOpen = defs != null ? defs.optString("talk_open", "normal_open") : "normal_open";
        String dTalkSmall = defs != null ? defs.optString("talk_small", dTalkOpen) : dTalkOpen;
        String dBlink = defs != null ? defs.optString("blink", "normal2_close") : "normal2_close";

        Map<String, PresetSpec> presets = new LinkedHashMap<>();
        JSONObject pJson = root.getJSONObject("presets");
        for (var it = pJson.keys(); it.hasNext(); ) {
            String key = it.next();
            JSONObject obj = pJson.getJSONObject(key);
            JSONObject lyr = obj.getJSONObject("layers");
            Integer emo = lyr.has("emotion") && !lyr.isNull("emotion") ? lyr.getInt("emotion") : null;
            List<String> ovList = new ArrayList<>();
            JSONArray ovArr = lyr.optJSONArray("overlays");
            if (ovArr != null) {
                for (int i = 0; i < ovArr.length(); i++) {
                    ovList.add(ovArr.getString(i));
                }
            }
            presets.put(key, new PresetSpec(
                    key,
                    obj.optString("num", ""),
                    obj.optString("group", "base"),
                    obj.optString("name", key),
                    obj.optString("usage", ""),
                    obj.optString("motion", "idle"),
                    obj.optBoolean("blink", false),
                    lyr.getInt("eye"),
                    lyr.getInt("mouth"),
                    lyr.getInt("brow"),
                    emo,
                    ovList
            ));
        }

        Map<String, String> emoMap = new LinkedHashMap<>();
        JSONObject emJson = root.optJSONObject("emotion_map");
        if (emJson != null) {
            for (var it = emJson.keys(); it.hasNext(); ) {
                String k = it.next();
                String target = emJson.getString(k);
                if (presets.containsKey(target)) {
                    emoMap.put(k.toLowerCase(Locale.ROOT), target);
                }
            }
        }
        return new PsdTachieMapping(
                schema, targetPsd,
                fBody, fExpr, fEye, fMouth, fBrow, fEmo,
                bodyBaseIdx, overlays,
                presets.containsKey(dIdle) ? dIdle : firstKey(presets),
                presets.containsKey(dTalkOpen) ? dTalkOpen : firstKey(presets),
                presets.containsKey(dTalkSmall) ? dTalkSmall : firstKey(presets),
                presets.containsKey(dBlink) ? dBlink : firstKey(presets),
                emoMap, presets
        );
    }

    private static String firstKey(Map<String, PresetSpec> map) {
        return map.isEmpty() ? "" : map.keySet().iterator().next();
    }

    PresetSpec preset(String key) {
        PresetSpec spec = presets.get(key);
        return spec != null ? spec : presets.get(defaultIdle);
    }

    /**
     * Resolves current Engawa mood/stage/speech/blink state into one preset key.
     * - Blink overrides only blink-eligible neutral presets (目1 <-> 目11).
     * - Speaking swaps neutral idle to mouth-open talk preset when mouth is open.
     */
    String resolve(String expression, String stage, boolean speaking, String mouth, boolean blink) {
        String key = lookup(expression);
        if (key == null && stage != null && !stage.isEmpty()) {
            String baseStage = stage.startsWith("watch_") ? "watch" : stage;
            key = lookup(baseStage);
        }
        if (key == null) key = defaultIdle;

        boolean mouthOpen = mouth != null && !mouth.isEmpty()
                && !"closed".equals(mouth) && !"idle".equals(mouth);
        if (speaking && defaultIdle.equals(key)) {
            key = mouthOpen ? defaultTalkOpen : defaultTalkSmall;
        }
        PresetSpec spec = presets.get(key);
        if (blink && spec != null && spec.blink && presets.containsKey(defaultBlink)) {
            return defaultBlink;
        }
        return key;
    }

    private String lookup(String raw) {
        if (raw == null || raw.isBlank()) return null;
        String norm = raw.trim().toLowerCase(Locale.ROOT);
        if (presets.containsKey(norm)) return norm;
        return emotionMap.get(norm);
    }
}
