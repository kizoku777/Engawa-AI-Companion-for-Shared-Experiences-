package dev.engawa.character;

import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * Versioned portable character asset pack descriptor (Phase 2).
 *
 * <p>Decouples character visual assets, normalized rig geometry, renderer strategy, and license
 * metadata from Engawa's personality, memory, cognition, and voice subsystems. Supports both:</p>
 * <ul>
 *   <li>Version 2.0 portable manifests ({@code schemaVersion: "2.0"}) with full rig, rendererType,
 *       aliases, and license attribution</li>
 *   <li>Legacy v1 manifests (plain {@code expressions} / {@code layers} / {@code animations})
 *       automatically upgraded in-memory with {@link CharacterRig#genericFallback(int, int)}</li>
 * </ul>
 */
public final class PortableCharacterPack {
    public static final String CURRENT_SCHEMA_VERSION = "2.0";

    public enum RendererType {
        WEBP_FRAMES("webp_frames"),
        LAYERED_PNG("layered_png"),
        MESH_RIG("mesh_rig");

        public final String id;
        RendererType(String id) { this.id = id; }

        public static RendererType fromId(String id) {
            if (id == null) return LAYERED_PNG;
            return switch (id.trim().toLowerCase(java.util.Locale.ROOT)) {
                case "webp_frames", "webp" -> WEBP_FRAMES;
                case "mesh_rig", "mesh", "stage4" -> MESH_RIG;
                default -> LAYERED_PNG;
            };
        }
    }

    public record LicenseInfo(
            String author,
            String license,
            String rightsStatus,
            String attribution,
            boolean nonCommercialOnly,
            String sourceUrl
    ) {
        public boolean hasAttribution() {
            return author != null && !author.isBlank() && license != null && !license.isBlank();
        }
    }

    public record FrameStep(String expression, int durationMs) {}

    public final String schemaVersion;
    public final String packId;
    public final String displayName;
    public final String packVersion;
    public final RendererType rendererType;
    public final LicenseInfo license;
    public final CharacterRig rig;
    public final Map<String, String> expressions;
    public final Map<String, String> layers;
    public final Map<String, String> poses;
    public final Map<String, List<FrameStep>> animations;
    public final Map<String, String> aliases;
    public final String rootUri;

    public PortableCharacterPack(
            String schemaVersion, String packId, String displayName, String packVersion,
            RendererType rendererType, LicenseInfo license, CharacterRig rig,
            Map<String, String> expressions, Map<String, String> layers,
            Map<String, String> poses, Map<String, List<FrameStep>> animations,
            Map<String, String> aliases, String rootUri) {
        this.schemaVersion = schemaVersion;
        this.packId = packId;
        this.displayName = displayName;
        this.packVersion = packVersion;
        this.rendererType = rendererType;
        this.license = license;
        this.rig = rig;
        this.expressions = Collections.unmodifiableMap(new LinkedHashMap<>(expressions));
        this.layers = Collections.unmodifiableMap(new LinkedHashMap<>(layers));
        this.poses = Collections.unmodifiableMap(new LinkedHashMap<>(poses));
        this.animations = Collections.unmodifiableMap(new LinkedHashMap<>(animations));
        this.aliases = Collections.unmodifiableMap(new LinkedHashMap<>(aliases));
        this.rootUri = rootUri == null ? "" : rootUri;
    }

    /** Parses either a v2.0 portable manifest or a v1 legacy Engawa manifest JSON string. */
    public static PortableCharacterPack fromManifestJson(String json, String rootUri) throws JSONException {
        if (json == null || json.isBlank()) throw new JSONException("Empty manifest JSON");
        JSONObject root = new JSONObject(json);
        String schema = root.optString("schemaVersion", "1.0");
        JSONObject meta = root.optJSONObject("character");
        String packId = meta != null ? meta.optString("id", "custom_pack") : root.optString("id", "legacy_pack");
        String displayName = meta != null ? meta.optString("displayName", packId) : root.optString("displayName", packId);
        String packVersion = meta != null ? meta.optString("version", "1.0.0") : root.optString("version", "1.0.0");
        int canvasW = meta != null ? meta.optInt("canvasWidth", 512) : root.optInt("canvasWidth", 512);
        int canvasH = meta != null ? meta.optInt("canvasHeight", 512) : root.optInt("canvasHeight", 512);
        String rendererId = meta != null ? meta.optString("rendererType", "layered_png")
                : root.optString("rendererType", "layered_png");
        RendererType rType = RendererType.fromId(rendererId);

        JSONObject licObj = root.optJSONObject("license");
        LicenseInfo license = licObj == null
                ? new LicenseInfo("unknown", "unspecified", "user_local", "", true, "")
                : new LicenseInfo(
                        licObj.optString("author", ""),
                        licObj.optString("license", ""),
                        licObj.optString("rightsStatus", "user_local"),
                        licObj.optString("attribution", ""),
                        licObj.optBoolean("nonCommercialOnly", false),
                        licObj.optString("sourceUrl", "")
                );

        CharacterRig rig = CharacterRig.fromJson(root.optJSONObject("rig"), canvasW, canvasH);

        Map<String, String> expressions = readStringMap(root.optJSONObject("expressions"));
        Map<String, String> layers = readStringMap(root.optJSONObject("layers"));
        Map<String, String> poses = readStringMap(root.optJSONObject("poses"));
        Map<String, String> aliases = readStringMap(root.optJSONObject("aliases"));

        Map<String, List<FrameStep>> animations = new LinkedHashMap<>();
        JSONObject animsObj = root.optJSONObject("animations");
        if (animsObj != null) {
            var keys = animsObj.keys();
            while (keys.hasNext()) {
                String k = keys.next();
                JSONArray arr = animsObj.optJSONArray(k);
                if (arr == null) continue;
                List<FrameStep> steps = new ArrayList<>();
                for (int i = 0; i < arr.length() && i < 32; i++) {
                    JSONObject step = arr.optJSONObject(i);
                    if (step == null) continue;
                    String expr = step.optString("expression", "idle");
                    int ms = Math.max(50, Math.min(5000, step.optInt("ms", 350)));
                    steps.add(new FrameStep(expr, ms));
                }
                if (!steps.isEmpty()) animations.put(k, Collections.unmodifiableList(steps));
            }
        }

        return new PortableCharacterPack(schema, packId, displayName, packVersion, rType, license,
                rig, expressions, layers, poses, animations, aliases, rootUri);
    }

    /** Built-in descriptor for the bundled Tohoku Itako asset pack (non-destructive reference). */
    public static PortableCharacterPack builtinItakoPack() {
        Map<String, String> expr = new LinkedHashMap<>();
        expr.put("idle", "engawa/webp512/expressions/idle.webp");
        expr.put("happy", "engawa/webp512/expressions/happy.webp");
        expr.put("sad", "engawa/webp512/expressions/sad.webp");
        expr.put("surprise", "engawa/webp512/expressions/surprise.webp");
        expr.put("think", "engawa/webp512/expressions/think.webp");
        expr.put("curious", "engawa/webp512/expressions/curious.webp");
        expr.put("angry", "engawa/webp512/expressions/angry.webp");
        expr.put("laugh", "engawa/webp512/expressions/laugh.webp");
        expr.put("shy", "engawa/webp512/expressions/shy.webp");
        expr.put("pout", "engawa/webp512/expressions/pout.webp");
        expr.put("smug", "engawa/webp512/expressions/smug.webp");
        expr.put("sleep", "engawa/webp512/expressions/sleep.webp");
        expr.put("relaxed", "engawa/webp512/expressions/relaxed.webp");
        expr.put("worry", "engawa/webp512/expressions/worry.webp");
        Map<String, String> layers = new LinkedHashMap<>();
        layers.put("blink", "engawa/webp512/layers/blink_overlay.webp");
        return new PortableCharacterPack(
                CURRENT_SCHEMA_VERSION,
                "builtin_tohoku_itako",
                "東北イタコ（内蔵パック）",
                "1.0.0",
                RendererType.MESH_RIG,
                new LicenseInfo(
                        "Engawa Contributors (Unofficial Fan Art)",
                        "SSS LLC Tohoku Zunko/Itako Non-Commercial Guideline",
                        "non_commercial_derivative",
                        "東北イタコ © 株式会社SSS LLC",
                        true,
                        "https://zunko.jp/guideline.html"
                ),
                CharacterRig.itakoStage4Default(),
                expr, layers, Collections.emptyMap(), Collections.emptyMap(), Collections.emptyMap(),
                "assets://engawa"
        );
    }

    /** Returns every asset path referenced by expressions, layers, poses, and rig parts. */
    public List<String> allReferencedPaths() {
        List<String> out = new ArrayList<>();
        out.addAll(expressions.values());
        out.addAll(layers.values());
        out.addAll(poses.values());
        return out;
    }

    private static Map<String, String> readStringMap(JSONObject obj) {
        Map<String, String> map = new LinkedHashMap<>();
        if (obj == null) return map;
        var keys = obj.keys();
        while (keys.hasNext()) {
            String k = keys.next();
            String v = obj.optString(k, "").strip();
            if (!k.isBlank() && !v.isBlank()) map.put(k, v);
        }
        return map;
    }
}
