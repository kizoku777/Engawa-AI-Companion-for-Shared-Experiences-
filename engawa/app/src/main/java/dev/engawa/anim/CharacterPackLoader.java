package dev.engawa.anim;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Safe, fail-closed character pack loader. Validates schema version, file/path limits, SHA-256 hashes,
 * image headers/resolution, JSON structure and cross-references. Never executes code from a pack.
 */
public final class CharacterPackLoader {
    public static final String SUPPORTED_SCHEMA_VERSION = "1.0";
    public static final Set<String> SUPPORTED_RENDERERS = Set.of("mesh_webp", "full_webp");
    public static final int MAX_FILES = 128;
    public static final int MAX_JSON_BYTES = 256 * 1024;
    public static final int MAX_TEXTURE_BYTES = 4 * 1024 * 1024;
    public static final int MAX_TOTAL_BYTES = 16 * 1024 * 1024;
    public static final int MAX_IMAGE_DIM = 1024;
    public static final int MIN_IMAGE_DIM = 8;
    public static final int MAX_EARS = 8;
    public static final int MAX_ALIASES = 64;
    public static final int MAX_MOTIONS = 200;
    private static final Pattern SAFE_PATH = Pattern.compile("[A-Za-z0-9_./-]+");
    private static final Pattern SAFE_ID = Pattern.compile("[a-z0-9_]+");
    private static final Pattern COLOR = Pattern.compile("#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{8})");
    private static final Set<String> KNOWN_RIG_FEATURES = Set.of(
            "baseResolution", "footAnchor", "neckPivot", "torsoMesh", "ears", "faceOverlay", "bubbleAnchor", "masks");
    private static final Set<String> DRAW_PARTS = Set.of("torso", "ears", "head", "bangs", "brows", "eyes", "mouth");

    private CharacterPackLoader() {}

    public static CharacterPack load(CharacterPackSource source, String expectedId) throws CharacterPackException {
        if (source == null) throw new CharacterPackException("NULL_SOURCE", "pack source is null");
        try {
            byte[] manifestBytes = source.read("manifest.json");
            if (manifestBytes.length == 0 || manifestBytes.length > MAX_JSON_BYTES)
                throw new CharacterPackException("SIZE_LIMIT", "manifest.json exceeds limits");
            JSONObject manifest = parseObject(manifestBytes, "manifest.json");
            String schema = requiredString(manifest, "schemaVersion");
            if (!SUPPORTED_SCHEMA_VERSION.equals(schema))
                throw new CharacterPackException("UNSUPPORTED_SCHEMA", "unsupported schemaVersion: " + schema);
            String id = requiredString(manifest, "characterId");
            if (!SAFE_ID.matcher(id).matches())
                throw new CharacterPackException("INVALID_ID", "invalid characterId: " + id);
            if (expectedId != null && !expectedId.equals(id))
                throw new CharacterPackException("ID_MISMATCH", "folder id " + expectedId + " != manifest " + id);
            String displayName = requiredString(manifest, "displayName");
            String packVersion = requiredString(manifest, "packVersion");

            JSONObject renderer = requiredObject(manifest, "renderer");
            String primary = requiredString(renderer, "primary");
            Set<String> supportedRenderers = stringSet(requiredArray(renderer, "supported"), "renderer.supported", 8);
            if (!SUPPORTED_RENDERERS.contains(primary))
                throw new CharacterPackException("UNSUPPORTED_RENDERER", "unsupported primary renderer: " + primary);
            for (String r : supportedRenderers) if (!SUPPORTED_RENDERERS.contains(r))
                throw new CharacterPackException("UNSUPPORTED_RENDERER", "unsupported renderer mode: " + r);
            if (!supportedRenderers.contains(primary))
                throw new CharacterPackException("UNSUPPORTED_RENDERER", "primary renderer not in supported list");

            JSONObject license = manifest.optJSONObject("license");
            String licenseName = license == null ? "" : license.optString("name", "");
            String licenseFile = license == null ? "" : license.optString("file", "");

            // ---- verify file table, hashes and limits before trusting any other file
            JSONObject filesObj = requiredObject(manifest, "files");
            Map<String, byte[]> blobs = new LinkedHashMap<>();
            Map<String, String> hashes = new LinkedHashMap<>();
            long declaredTotal = 0, actualTotal = 0;
            int fileCount = 1; // manifest itself counts
            JSONArray fileNames = filesObj.names();
            if (fileNames == null) throw new CharacterPackException("MISSING_FILES", "files table is empty");
            for (int i = 0; i < fileNames.length(); i++) {
                String rel = fileNames.getString(i);
                if (!safeRelativePath(rel) || "manifest.json".equals(rel))
                    throw new CharacterPackException("UNSAFE_PATH", "invalid pack file path: " + rel);
                if (++fileCount > MAX_FILES)
                    throw new CharacterPackException("FILE_COUNT_LIMIT", "pack has too many files");
                JSONObject meta = filesObj.optJSONObject(rel);
                if (meta == null) throw new CharacterPackException("INVALID_FILES", "file entry must be object: " + rel);
                String expectedHash = requiredString(meta, "sha256").toLowerCase();
                long expectedBytes = meta.has("bytes") ? meta.getLong("bytes") : -1;
                if (expectedBytes < 0 || expectedBytes > MAX_TEXTURE_BYTES)
                    throw new CharacterPackException("SIZE_LIMIT", "invalid file bytes for " + rel);
                declaredTotal += expectedBytes;
                if (declaredTotal > MAX_TOTAL_BYTES)
                    throw new CharacterPackException("TOTAL_SIZE_LIMIT", "pack declared size limit exceeded");
                int cap = rel.endsWith(".json") ? MAX_JSON_BYTES : MAX_TEXTURE_BYTES;
                byte[] data = readLimited(source, rel, cap);
                actualTotal += data.length;
                if (actualTotal > MAX_TOTAL_BYTES)
                    throw new CharacterPackException("TOTAL_SIZE_LIMIT", "pack actual size limit exceeded");
                if (expectedBytes >= 0 && data.length != expectedBytes)
                    throw new CharacterPackException("HASH_MISMATCH", "byte size mismatch for " + rel);
                String actualHash = sha256(data);
                if (!actualHash.equalsIgnoreCase(expectedHash))
                    throw new CharacterPackException("HASH_MISMATCH", "sha256 mismatch for " + rel);
                blobs.put(rel, data);
                hashes.put(rel, actualHash);
            }
            if (licenseFile != null && !licenseFile.isBlank()) {
                if (!safeRelativePath(licenseFile) || !blobs.containsKey(licenseFile))
                    throw new CharacterPackException("MISSING_LICENSE", "license file missing: " + licenseFile);
            }
            for (String required : List.of("rig.json", "expressions.json", "motions.json"))
                if (!blobs.containsKey(required))
                    throw new CharacterPackException("MISSING_FILE", "required pack file missing: " + required);

            // ---- textures declared in manifest: validate paths, headers and dimensions
            JSONArray texturesArr = requiredArray(manifest, "textures");
            if (texturesArr.length() == 0) throw new CharacterPackException("MISSING_TEXTURES", "textures list is empty");
            Map<String, String> texturePaths = new LinkedHashMap<>();
            Set<String> usedTextureFiles = new LinkedHashSet<>();
            for (int i = 0; i < texturesArr.length(); i++) {
                JSONObject t = texturesArr.optJSONObject(i);
                if (t == null) throw new CharacterPackException("INVALID_TEXTURE", "texture entry must be object");
                String tid = requiredString(t, "id");
                String path = requiredString(t, "path");
                if (tid.isEmpty() || tid.length() > 96) throw new CharacterPackException("INVALID_TEXTURE", "bad texture id");
                if (!safeRelativePath(path) || !blobs.containsKey(path))
                    throw new CharacterPackException("MISSING_TEXTURE", "texture file missing/hash table absent: " + path);
                if (texturePaths.containsKey(tid))
                    throw new CharacterPackException("DUPLICATE_TEXTURE", "duplicate texture id: " + tid);
                if (!usedTextureFiles.add(path))
                    throw new CharacterPackException("DUPLICATE_TEXTURE", "duplicate texture path: " + path);
                int[] dims = imageDimensions(blobs.get(path));
                if (dims == null) throw new CharacterPackException("INVALID_IMAGE", "unrecognized image header: " + path);
                if (dims[0] < MIN_IMAGE_DIM || dims[1] < MIN_IMAGE_DIM
                        || dims[0] > MAX_IMAGE_DIM || dims[1] > MAX_IMAGE_DIM)
                    throw new CharacterPackException("IMAGE_RESOLUTION_LIMIT", "texture dimensions out of range: " + path);
                if (t.has("width") && t.getInt("width") != dims[0])
                    throw new CharacterPackException("IMAGE_SIZE_MISMATCH", "declared width mismatch: " + path);
                if (t.has("height") && t.getInt("height") != dims[1])
                    throw new CharacterPackException("IMAGE_SIZE_MISMATCH", "declared height mismatch: " + path);
                texturePaths.put(tid, path);
            }

            // ---- parse rig.json
            JSONObject rigJson = parseObject(blobs.get("rig.json"), "rig.json");
            CharacterPack.Rig rig = parseRig(rigJson, texturePaths);

            // ---- parse expressions.json
            JSONObject exprJson = parseObject(blobs.get("expressions.json"), "expressions.json");
            String defaultExpr = requiredString(exprJson, "default");
            JSONObject stylesObj = requiredObject(exprJson, "styles");
            Map<String, String> expressions = new LinkedHashMap<>();
            for (java.util.Iterator<String> it = stylesObj.keys(); it.hasNext(); ) {
                String key = it.next();
                if (expressions.size() >= 64) throw new CharacterPackException("STYLE_LIMIT", "too many expressions");
                JSONObject s = stylesObj.optJSONObject(key);
                if (s == null) throw new CharacterPackException("INVALID_EXPRESSION", "expression entry not object: " + key);
                String tex = requiredString(s, "texture");
                if (!texturePaths.containsKey(tex))
                    throw new CharacterPackException("MISSING_EXPRESSION_TEXTURE", "style " + key + " references missing texture " + tex);
                expressions.put(key, tex);
            }
            if (expressions.isEmpty()) throw new CharacterPackException("MISSING_EXPRESSIONS", "expressions.styles is empty");
            if (!expressions.containsKey(defaultExpr))
                throw new CharacterPackException("MISSING_DEFAULT_EXPRESSION", "default expression not defined: " + defaultExpr);
            String fallbackExpr = exprJson.has("fallback") ? requiredString(exprJson, "fallback") : defaultExpr;
            if (!expressions.containsKey(fallbackExpr))
                throw new CharacterPackException("INVALID_EXPRESSION", "fallback expression not defined: " + fallbackExpr);
            Map<String, String> expressionAliases = new LinkedHashMap<>();
            JSONObject aliasesObj = exprJson.optJSONObject("aliases");
            if (aliasesObj != null) {
                for (java.util.Iterator<String> it = aliasesObj.keys(); it.hasNext(); ) {
                    String alias = it.next();
                    if (expressionAliases.size() >= MAX_ALIASES)
                        throw new CharacterPackException("ALIAS_LIMIT", "too many expression aliases");
                    if (!SAFE_ID.matcher(alias).matches() || expressions.containsKey(alias))
                        throw new CharacterPackException("INVALID_EXPRESSION", "bad or duplicate expression alias: " + alias);
                    String target = requiredString(aliasesObj, alias);
                    if (!expressions.containsKey(target))
                        throw new CharacterPackException("INVALID_EXPRESSION", "alias " + alias + " targets unknown style " + target);
                    expressionAliases.put(alias, target);
                }
            }

            // ---- parse motions.json
            JSONObject motionsJson = parseObject(blobs.get("motions.json"), "motions.json");
            JSONObject actionsObj = requiredObject(motionsJson, "actions");
            Map<String, CharacterPack.Motion> motions = new LinkedHashMap<>();
            for (java.util.Iterator<String> it = actionsObj.keys(); it.hasNext(); ) {
                String aid = it.next();
                if (motions.size() >= MAX_MOTIONS) throw new CharacterPackException("MOTION_LIMIT", "too many motions");
                if (!SAFE_ID.matcher(aid).matches()) throw new CharacterPackException("INVALID_MOTION", "bad motion id: " + aid);
                JSONObject m = actionsObj.optJSONObject(aid);
                if (m == null) throw new CharacterPackException("INVALID_MOTION", "motion entry not object: " + aid);
                String mode = requiredString(m, "mode");
                if (!mode.equals("rig") && !mode.equals("passthrough"))
                    throw new CharacterPackException("INVALID_MOTION", "unsupported motion mode: " + mode);
                String emo = m.optString("emotion", "idle");
                double power = finiteRange(m, "power", 0.5, 0.0, 2.0);
                double sway = finiteRange(m, "sway", 0.0, -50.0, 50.0);
                double bob = finiteRange(m, "bob", 0.0, -50.0, 50.0);
                double tilt = finiteRange(m, "tilt", 0.0, -50.0, 50.0);
                double turn = finiteRange(m, "turn", 0.0, -50.0, 50.0);
                double nod = finiteRange(m, "nod", 0.0, -50.0, 50.0);
                double ear = finiteRange(m, "ear", 0.0, -3.0, 3.0);
                String renderMode = m.optString("renderMode", "");
                if (!renderMode.isEmpty() && !renderMode.equals("layered_rig") && !renderMode.equals("hybrid_pose"))
                    throw new CharacterPackException("INVALID_MOTION", "unsupported renderMode for " + aid + ": " + renderMode);
                int anticipationMs = (int) Math.round(finiteRange(m, "anticipationMs", 0.0, 0.0, 2000.0));
                int mainMs = (int) Math.round(finiteRange(m, "mainMs", 0.0, 0.0, 15000.0));
                int afterglowMs = (int) Math.round(finiteRange(m, "afterglowMs", 0.0, 0.0, 15000.0));
                String afterglowEmotion = m.optString("afterglowEmotion", emo);
                String propGroup = m.optString("propGroup", "");
                String humorHint = m.optString("humorHint", "");
                List<String> frames = new ArrayList<>();
                JSONArray framesArr = m.optJSONArray("frames");
                if (framesArr != null) {
                    if (framesArr.length() > 16)
                        throw new CharacterPackException("INVALID_MOTION", "too many frames for " + aid);
                    for (int fi = 0; fi < framesArr.length(); fi++) {
                        String ft = framesArr.optString(fi, "");
                        if (ft.isBlank() || !texturePaths.containsKey(ft))
                            throw new CharacterPackException("MISSING_TEXTURE", "motion " + aid + " frame missing texture: " + ft);
                        frames.add(ft);
                    }
                }
                int[] frameDurs = new int[frames.size()];
                JSONArray dursArr = m.optJSONArray("frameDurationsMs");
                for (int fi = 0; fi < frames.size(); fi++) {
                    int dur = (dursArr != null && fi < dursArr.length()) ? dursArr.optInt(fi, 500) : 500;
                    if (dur < 16 || dur > 15000)
                        throw new CharacterPackException("OUT_OF_RANGE", "frame duration out of range for " + aid);
                    frameDurs[fi] = dur;
                }
                float anchorDx = (float) finiteRange(m, "anchorDx", 0.0, -0.5, 0.5);
                float anchorDy = (float) finiteRange(m, "anchorDy", 0.0, -0.5, 0.5);
                motions.put(aid, new CharacterPack.Motion(aid, mode, emo, power, sway, bob, tilt, turn, nod, ear,
                        renderMode, anticipationMs, mainMs, afterglowMs, afterglowEmotion, propGroup, humorHint,
                        frames, frameDurs, anchorDx, anchorDy));
            }
            if (motions.isEmpty()) throw new CharacterPackException("MISSING_MOTIONS", "motions.actions is empty");
            Map<String, List<String>> fallbackOverrides = new LinkedHashMap<>();
            JSONObject fbObj = motionsJson.optJSONObject("fallbacks");
            if (fbObj != null) {
                for (java.util.Iterator<String> it = fbObj.keys(); it.hasNext(); ) {
                    String key = it.next();
                    JSONArray arr = fbObj.optJSONArray(key);
                    if (arr == null) throw new CharacterPackException("INVALID_FALLBACK", "fallback must be array: " + key);
                    List<String> list = new ArrayList<>();
                    for (int i = 0; i < arr.length() && i < 8; i++) {
                        String target = arr.getString(i);
                        if (!isFallbackTarget(target, motions, expressions))
                            throw new CharacterPackException("INVALID_FALLBACK", "fallback target missing in motions/expressions: " + target);
                        list.add(target);
                    }
                    fallbackOverrides.put(key, list);
                }
            }
            List<String> defaultFallback = new ArrayList<>();
            JSONArray manifestFb = manifest.optJSONObject("fallbacks") == null ? null
                    : manifest.getJSONObject("fallbacks").optJSONArray("default");
            if (manifestFb != null) {
                for (int i = 0; i < manifestFb.length() && i < 8; i++) {
                    String idfb = manifestFb.getString(i);
                    if (!SAFE_ID.matcher(idfb).matches())
                        throw new CharacterPackException("INVALID_FALLBACK", "invalid fallback id: " + idfb);
                    defaultFallback.add(idfb);
                }
            }
            if (defaultFallback.isEmpty()) defaultFallback.add(motionsJson.optString("defaultAction", "idle_alive"));
            for (String fb : defaultFallback) {
                if (!isFallbackTarget(fb, motions, expressions))
                    throw new CharacterPackException("INVALID_FALLBACK", "default fallback target missing: " + fb);
            }
            String defaultAction = motionsJson.optString("defaultAction", "idle_alive");
            if (!motions.containsKey(defaultAction))
                throw new CharacterPackException("INVALID_MOTION", "defaultAction missing in motions: " + defaultAction);

            // ---- manifest cross checks
            Set<String> supportedExpr = stringSet(requiredArray(manifest, "supportedExpressions"), "supportedExpressions", 64);
            for (String e : supportedExpr) if (!expressions.containsKey(e))
                throw new CharacterPackException("INVALID_EXPRESSION_LIST", "supported expression not defined: " + e);
            Set<String> supportedMotions = stringSet(requiredArray(manifest, "supportedMotions"), "supportedMotions", MAX_MOTIONS);
            for (String m : supportedMotions) if (!motions.containsKey(m))
                throw new CharacterPackException("INVALID_MOTION_LIST", "supported motion not defined: " + m);
            Set<String> requiredFeatures = stringSet(requiredArray(manifest, "requiredRigFeatures"), "requiredRigFeatures", 16);
            for (String feature : requiredFeatures) {
                if (!KNOWN_RIG_FEATURES.contains(feature))
                    throw new CharacterPackException("UNSUPPORTED_RIG_FEATURE", "unknown requiredRigFeatures entry: " + feature);
                if (feature.equals("ears") && rig.ears.isEmpty())
                    throw new CharacterPackException("MISSING_RIG_FEATURE", "required feature 'ears' has no ears");
                if (feature.equals("torsoMesh") && (rig.meshColumns < 1 || rig.meshRows < 1))
                    throw new CharacterPackException("MISSING_RIG_FEATURE", "required torsoMesh missing");
            }
            if (!defaultFallback.isEmpty()) {
                boolean hasMotionTarget = false;
                for (String fb : defaultFallback) {
                    if (motions.containsKey(fb)) { hasMotionTarget = true; break; }
                }
                if (!hasMotionTarget)
                    throw new CharacterPackException("INVALID_FALLBACK", "default fallback has no motion target");
            }
            return new CharacterPack(id, displayName, packVersion, schema, primary, licenseName, rig, texturePaths,
                    expressions, expressionAliases, defaultExpr, fallbackExpr, motions, fallbackOverrides,
                    defaultFallback, hashes);
        } catch (CharacterPackException e) {
            throw e;
        } catch (org.json.JSONException e) {
            throw new CharacterPackException("INVALID_JSON", "invalid JSON in pack: " + e.getMessage(), e);
        } catch (IOException e) {
            throw new CharacterPackException("MISSING_FILE", "cannot read pack file: " + e.getMessage(), e);
        } catch (RuntimeException e) {
            throw new CharacterPackException("INVALID_PACK", "pack validation failed: " + e.getMessage(), e);
        }
    }

    private static CharacterPack.Rig parseRig(JSONObject r, Map<String, String> textures) throws CharacterPackException {
        JSONObject baseRes = requiredObject(r, "baseResolution");
        int bw = intRange(baseRes, "width", 16, MAX_IMAGE_DIM);
        int bh = intRange(baseRes, "height", 16, MAX_IMAGE_DIM);
        JSONObject disp = r.optJSONObject("displaySize");
        int dw = disp == null ? bw : intRange(disp, "width", 16, 2048);
        int dh = disp == null ? bh : intRange(disp, "height", 16, 2048);
        JSONObject foot = requiredObject(r, "footAnchor");
        JSONObject neck = requiredObject(r, "neckPivot");
        float fx = unit(foot, "x"), fy = unit(foot, "y"), nx = unit(neck, "x"), ny = unit(neck, "y");

        JSONObject mesh = r.optJSONObject("torsoMesh");
        int cols = 0, rows = 0;
        float[] xs = new float[0], ys = new float[0];
        if (mesh != null) {
            cols = intRange(mesh, "columns", 1, 8);
            rows = intRange(mesh, "rows", 1, 8);
            xs = unitArray(requiredArray(mesh, "xs"), cols + 1, "torsoMesh.xs", true);
            ys = unitArray(requiredArray(mesh, "ys"), rows + 1, "torsoMesh.ys", true);
        }
        List<CharacterPack.Ear> ears = new ArrayList<>();
        JSONArray ea = r.optJSONArray("ears");
        if (ea != null) {
            if (ea.length() > MAX_EARS) throw new CharacterPackException("EAR_LIMIT", "too many ears");
            for (int i = 0; i < ea.length(); i++) {
                JSONObject e = ea.optJSONObject(i);
                if (e == null) throw new CharacterPackException("INVALID_EAR", "ear must be object");
                String id = requiredString(e, "id");
                int side = e.optInt("side", i == 0 ? -1 : 1);
                if (side != -1 && side != 1) throw new CharacterPackException("INVALID_EAR", "ear side must be -1 or 1");
                String tex = requiredString(e, "texture");
                if (!textures.containsKey(tex))
                    throw new CharacterPackException("MISSING_TEXTURE", "ear texture missing: " + tex);
                JSONObject b = requiredObject(e, "bounds");
                JSONObject p = requiredObject(e, "pivot");
                float x0 = unit(b, "x0"), y0 = unit(b, "y0"), x1 = unit(b, "x1"), y1 = unit(b, "y1");
                if (x1 <= x0 || y1 <= y0) throw new CharacterPackException("INVALID_EAR", "ear bounds not increasing");
                ears.add(new CharacterPack.Ear(id, side, tex, x0, y0, x1, y1, unit(p, "x"), unit(p, "y")));
            }
        }

        JSONObject f = requiredObject(r, "face");
        JSONObject el = requiredObject(f, "eyeLeft"), er = requiredObject(f, "eyeRight");
        JSONObject bl = requiredObject(f, "browLeft"), br = requiredObject(f, "browRight");
        JSONObject mo = requiredObject(f, "mouth");
        String irisTex = requiredString(f, "irisTexture");
        if (!textures.containsKey(irisTex))
            throw new CharacterPackException("MISSING_TEXTURE", "irisTexture missing: " + irisTex);
        JSONObject irisSrc = requiredObject(f, "irisSource");
        float irisX = unit(irisSrc, "x"), irisY = unit(irisSrc, "y");
        float irisW = unitNonZero(irisSrc, "w"), irisH = unitNonZero(irisSrc, "h");
        JSONObject bangs = f.optJSONObject("bangsRegion");
        boolean hasBangs = bangs != null;
        float bangsX = hasBangs ? unit(bangs, "x") : 0, bangsY = hasBangs ? unit(bangs, "y") : 0;
        float bangsW = hasBangs ? unitNonZero(bangs, "w") : 0, bangsH = hasBangs ? unitNonZero(bangs, "h") : 0;
        JSONObject masks = r.optJSONObject("masks");
        JSONObject browClip = masks == null ? null : masks.optJSONObject("browClipRegion");
        boolean hasClip = browClip != null;
        float clipX = hasClip ? unit(browClip, "x") : 0, clipY = hasClip ? unit(browClip, "y") : 0;
        float clipW = hasClip ? unitNonZero(browClip, "w") : 0, clipH = hasClip ? unitNonZero(browClip, "h") : 0;
        String mouthStyle = f.optString("mouthStyle", "curved");
        if (!mouthStyle.matches("[a-z_]{1,24}"))
            throw new CharacterPackException("INVALID_RIG", "invalid mouthStyle");
        JSONObject colors = requiredObject(f, "colors");
        int ink = color(colors, "ink"), browInk = color(colors, "brow"), sclera = color(colors, "sclera");
        int mouthInner = color(colors, "mouth"), skin = color(colors, "skin"), skinShadow = color(colors, "skinShadow");
        int lowerLashColor = optColor(colors, "lowerLash", (browInk & 0x00FFFFFF) | 0x88000000);
        int eyeHighlightColor = optColor(colors, "eyeHighlight", 0xDDFFFDF8);
        int cheekBlushColor = optColor(colors, "cheekBlush", 0xFFF25878);
        int tearColor = optColor(colors, "tear", 0xFFBFE8F5);
        int lidShadowColor = optColor(colors, "lidShadow", 0x57411830);
        int tongueColor = optColor(colors, "tongue", 0xFFEE8388);
        int teethColor = optColor(colors, "teeth", 0xFFFFF8EE);
        JSONObject shift = f.optJSONObject("faceShiftBounds");
        float shiftX = shift == null ? 3.0f : clampRange(shiftFloat(shift, "x", 3.0f), 0.0f, 32.0f, "faceShiftBounds.x");
        float shiftY = shift == null ? 2.8f : clampRange(shiftFloat(shift, "y", 2.8f), 0.0f, 32.0f, "faceShiftBounds.y");
        boolean preserve = f.optBoolean("preserveOriginalFace", true);
        CharacterPack.FaceMetrics metrics = parseFaceMetrics(f.optJSONObject("metrics"));
        List<float[]> faceClearPolys = parsePolyList(masks == null ? null : masks.optJSONArray("faceClearPolys"), "masks.faceClearPolys");
        List<float[]> bangsPolys = parsePolyList(masks == null ? null : masks.optJSONArray("bangsPolys"), "masks.bangsPolys");
        List<float[]> browClipPolys = parsePolyList(masks == null ? null : masks.optJSONArray("browClipPolys"), "masks.browClipPolys");
        List<float[]> sideGuardPolys = parsePolyList(masks == null ? null : masks.optJSONArray("sideGuardPolys"), "masks.sideGuardPolys");
        List<float[]> earErasePolys = parsePolyList(masks == null ? null : masks.optJSONArray("earErasePolys"), "masks.earErasePolys");
        float[] headClipPoly = parsePoly(masks == null ? null : masks.optJSONArray("headClipPoly"), "masks.headClipPoly");
        CharacterPack.Face face = new CharacterPack.Face(
                unit(el, "x"), unit(el, "y"), unit(er, "x"), unit(er, "y"),
                unit(bl, "x"), unit(bl, "y"), unit(br, "x"), unit(br, "y"), unit(mo, "x"), unit(mo, "y"),
                irisTex, irisX, irisY, irisW, irisH,
                hasBangs, bangsX, bangsY, bangsW, bangsH, hasClip, clipX, clipY, clipW, clipH,
                mouthStyle, ink, browInk, sclera, mouthInner, skin, skinShadow,
                lowerLashColor, eyeHighlightColor, cheekBlushColor, tearColor, lidShadowColor, tongueColor, teethColor,
                shiftX, shiftY, preserve, metrics,
                faceClearPolys, bangsPolys, browClipPolys, sideGuardPolys, earErasePolys, headClipPoly);

        JSONObject bubble = requiredObject(r, "bubbleAnchor");
        float bubbleX = unit(bubble, "x"), bubbleY = unit(bubble, "y");
        CharacterPack.HumorAccentConfig humorAccents = parseHumorAccents(r.optJSONObject("humorAccents"),
                bubbleX, bubbleY, face);
        CharacterPack.BubbleTheme bubbleTheme = parseBubbleTheme(r.optJSONObject("bubbleTheme"), ink);
        JSONObject lim = r.optJSONObject("limits");
        CharacterPack.Limits limits = new CharacterPack.Limits(
                lim == null ? 18 : positiveRange(lim, "sway", 18),
                lim == null ? 20 : positiveRange(lim, "bob", 20),
                lim == null ? 14 : positiveRange(lim, "tilt", 14),
                lim == null ? 14 : positiveRange(lim, "turn", 14),
                lim == null ? 14 : positiveRange(lim, "nod", 14),
                lim == null ? 1.5 : finiteRange(lim, "ear", 1.5, 0.0, 100.0));
        JSONObject sp = r.optJSONObject("springs");
        CharacterPack.SpringConfig springs = new CharacterPack.SpringConfig(
                sp == null ? 74 : positiveRange(sp, "stiffness", 74),
                sp == null ? 17.5 : positiveRange(sp, "damping", 17.5),
                sp == null ? 36 : positiveRange(sp, "maxVelocity", 36),
                sp == null ? 260 : positiveRange(sp, "maxAcceleration", 260),
                sp == null ? 3800 : positiveRange(sp, "maxJerk", 3800));
        List<String> drawOrder = new ArrayList<>();
        JSONArray order = r.optJSONArray("drawOrder");
        if (order != null) {
            for (int i = 0; i < order.length() && i < 16; i++) {
                Object v = order.opt(i);
                String part = v instanceof String ? (String) v : "";
                if (!DRAW_PARTS.contains(part))
                    throw new CharacterPackException("INVALID_RIG", "unknown drawOrder part: " + part);
                drawOrder.add(part);
            }
        }
        if (drawOrder.isEmpty()) drawOrder = List.of("torso", "ears", "head", "eyes", "bangs", "brows", "mouth");
        List<CharacterPack.LayeredPart> layeredParts = parseLayeredParts(r.optJSONArray("layeredParts"), textures);
        CharacterPack.HybridPolicy hybridPolicy = parseHybridPolicy(r.optJSONObject("hybridPolicy"));
        return new CharacterPack.Rig(bw, bh, dw, dh, fx, fy, nx, ny, cols, rows, xs, ys, ears, face,
                bubbleX, bubbleY, limits, springs, drawOrder, humorAccents, bubbleTheme, layeredParts, hybridPolicy);
    }

    private static List<CharacterPack.LayeredPart> parseLayeredParts(JSONArray arr, Map<String, String> textures)
            throws CharacterPackException {
        if (arr == null || arr.length() == 0) return List.of();
        if (arr.length() > 48) throw new CharacterPackException("INVALID_RIG", "too many layeredParts");
        List<CharacterPack.LayeredPart> out = new ArrayList<>();
        Set<String> seen = new LinkedHashSet<>();
        for (int i = 0; i < arr.length(); i++) {
            JSONObject p = arr.optJSONObject(i);
            if (p == null) throw new CharacterPackException("INVALID_RIG", "layeredParts[" + i + "] must be object");
            String id = requiredString(p, "id");
            if (!SAFE_ID.matcher(id).matches() || !seen.add(id))
                throw new CharacterPackException("INVALID_RIG", "invalid or duplicate layeredPart id: " + id);
            String tex = requiredString(p, "texture");
            if (!textures.containsKey(tex))
                throw new CharacterPackException("MISSING_TEXTURE", "layeredPart " + id + " missing texture: " + tex);
            String role = requiredString(p, "role");
            String parent = p.optString("parent", "torso");
            if (!parent.equals("root") && !parent.equals("torso") && !parent.equals("head"))
                throw new CharacterPackException("INVALID_RIG", "invalid layeredPart parent: " + parent);
            String propGroup = p.optString("propGroup", "");
            JSONObject pv = requiredObject(p, "pivot");
            float px = unit(pv, "x"), py = unit(pv, "y");
            float swayScale = (float) finiteRange(p, "swayScale", 1.0, -4.0, 4.0);
            float bobScale = (float) finiteRange(p, "bobScale", 1.0, -4.0, 4.0);
            float tiltScale = (float) finiteRange(p, "tiltScale", 1.0, -4.0, 4.0);
            int zOrder = intRange(p, "zOrder", 0, 1000);
            boolean defaultVisible = p.optBoolean("defaultVisible", true);
            out.add(new CharacterPack.LayeredPart(id, tex, role, parent, propGroup,
                    px, py, swayScale, bobScale, tiltScale, zOrder, defaultVisible));
        }
        out.sort((a, b) -> Integer.compare(a.zOrder, b.zOrder));
        return out;
    }

    private static CharacterPack.HybridPolicy parseHybridPolicy(JSONObject hp) throws CharacterPackException {
        if (hp == null) return CharacterPack.HybridPolicy.empty();
        JSONArray layeredArr = hp.optJSONArray("layeredExpressions");
        JSONArray poseArr = hp.optJSONArray("poseExpressions");
        Set<String> layered = layeredArr == null ? Set.of()
                : stringSet(layeredArr, "hybridPolicy.layeredExpressions", 64);
        Set<String> pose = poseArr == null ? Set.of()
                : stringSet(poseArr, "hybridPolicy.poseExpressions", 64);
        long dwell = Math.round(finiteRange(hp, "minExpressionDwellMs", 2200.0, 0.0, 15000.0));
        long hold = Math.round(finiteRange(hp, "afterglowHoldMs", 2400.0, 0.0, 15000.0));
        return new CharacterPack.HybridPolicy(layered, pose, dwell, hold);
    }

    private static CharacterPack.FaceMetrics parseFaceMetrics(JSONObject m) throws CharacterPackException {
        CharacterPack.FaceMetrics d = CharacterPack.FaceMetrics.defaults();
        if (m == null) return d;
        return new CharacterPack.FaceMetrics(
                (float) finiteRange(m, "eyeScleraRx", d.eyeScleraRx, 0.05, 0.48),
                (float) finiteRange(m, "eyeHalfHeight", d.eyeHalfHeight, 0.04, 0.45),
                (float) finiteRange(m, "irisWidth", d.irisWidth, 0.08, 0.65),
                (float) finiteRange(m, "irisHeight", d.irisHeight, 0.08, 0.65),
                (float) finiteRange(m, "lashOuterX", d.lashOuterX, 0.06, 0.48),
                (float) finiteRange(m, "lashInnerX", d.lashInnerX, 0.06, 0.48),
                (float) finiteRange(m, "lashWidth", d.lashWidth, 0.01, 0.16),
                (float) finiteRange(m, "lowerLashHalfW", d.lowerLashHalfW, 0.03, 0.40),
                (float) finiteRange(m, "gazeMaxX", d.gazeMaxX, 0.01, 0.30),
                (float) finiteRange(m, "gazeMaxY", d.gazeMaxY, 0.01, 0.30),
                (float) finiteRange(m, "browOuterX", d.browOuterX, 0.05, 0.48),
                (float) finiteRange(m, "browCtrlX", d.browCtrlX, 0.0, 0.35),
                (float) finiteRange(m, "browCtrlY", d.browCtrlY, 0.0, 0.35),
                (float) finiteRange(m, "browInnerX", d.browInnerX, 0.05, 0.45),
                (float) finiteRange(m, "browStroke", d.browStroke, 0.008, 0.12),
                (float) finiteRange(m, "mouthWidthScale", d.mouthWidthScale, 0.25, 2.0),
                (float) finiteRange(m, "mouthMaxOpen", d.mouthMaxOpen, 0.04, 0.45),
                (float) finiteRange(m, "mouthStroke", d.mouthStroke, 0.008, 0.12),
                m.optBoolean("drawCheekBlush", d.drawCheekBlush),
                m.optBoolean("drawCheekHatch", d.drawCheekHatch),
                m.optBoolean("drawDoubleLid", d.drawDoubleLid),
                m.optBoolean("drawNose", d.drawNose),
                (float) finiteRange(m, "noseX", d.noseX, 0.0, 1.0),
                (float) finiteRange(m, "noseY", d.noseY, 0.0, 1.0));
    }

    private static CharacterPack.HumorAccentConfig parseHumorAccents(JSONObject h, float bubbleX, float bubbleY,
                                                                     CharacterPack.Face face) throws CharacterPackException {
        float defSparkX = Math.min(0.92f, bubbleX + 0.18f);
        float defSparkY = Math.max(0.06f, bubbleY + 0.04f);
        float defSweatX = Math.min(0.92f, Math.max(face.eyeRightX + 0.14f, 0.78f));
        float defSweatY = Math.max(0.08f, Math.min(face.browRightY, 0.34f));
        float defChuckleX = Math.min(0.92f, Math.max(face.eyeRightX + 0.16f, 0.78f));
        float defChuckleY = Math.max(0.10f, face.eyeRightY - 0.06f);
        int defSparkColor = 0xFFE8A428;
        int defSweatColor = 0xFF7AD8F5;
        int defChuckleColor = 0xFFE66B8A;
        if (h == null) {
            return new CharacterPack.HumorAccentConfig(defSparkX, defSparkY, defSweatX, defSweatY,
                    defChuckleX, defChuckleY, 1.0f, defSparkColor, defSweatColor, defChuckleColor);
        }
        JSONObject sp = h.optJSONObject("sparkAnchor");
        JSONObject sw = h.optJSONObject("sweatAnchor");
        JSONObject ch = h.optJSONObject("chuckleAnchor");
        return new CharacterPack.HumorAccentConfig(
                sp == null ? defSparkX : unit(sp, "x"), sp == null ? defSparkY : unit(sp, "y"),
                sw == null ? defSweatX : unit(sw, "x"), sw == null ? defSweatY : unit(sw, "y"),
                ch == null ? defChuckleX : unit(ch, "x"), ch == null ? defChuckleY : unit(ch, "y"),
                (float) finiteRange(h, "scale", 1.0, 0.35, 2.5),
                optColor(h, "sparkColor", defSparkColor),
                optColor(h, "sweatColor", defSweatColor),
                optColor(h, "chuckleColor", defChuckleColor));
    }

    private static CharacterPack.BubbleTheme parseBubbleTheme(JSONObject b, int ink) throws CharacterPackException {
        if (b == null) return new CharacterPack.BubbleTheme(0xF5FAF5EC, 0xFFD9CDBF, ink, 0xFFB84737);
        return new CharacterPack.BubbleTheme(
                optColor(b, "bg", 0xF5FAF5EC),
                optColor(b, "border", 0xFFD9CDBF),
                optColor(b, "text", ink),
                optColor(b, "accent", 0xFFB84737));
    }

    private static List<float[]> parsePolyList(JSONArray arr, String label) throws CharacterPackException {
        if (arr == null || arr.length() == 0) return List.of();
        if (arr.length() > 16) throw new CharacterPackException("INVALID_RIG", label + " too many polygons");
        List<float[]> out = new ArrayList<>();
        for (int i = 0; i < arr.length(); i++) {
            float[] poly = parsePoly(arr.optJSONArray(i), label + "[" + i + "]");
            if (poly != null) out.add(poly);
        }
        return out;
    }

    private static float[] parsePoly(JSONArray pts, String label) throws CharacterPackException {
        if (pts == null || pts.length() == 0) return null;
        if (pts.length() < 3 || pts.length() > 64)
            throw new CharacterPackException("INVALID_RIG", label + " polygon must have 3..64 vertices");
        float[] xy = new float[pts.length() * 2];
        for (int i = 0; i < pts.length(); i++) {
            JSONArray p = pts.optJSONArray(i);
            if (p == null || p.length() != 2)
                throw new CharacterPackException("INVALID_RIG", label + " vertex must be [x,y]");
            double x = p.optDouble(0, Double.NaN), y = p.optDouble(1, Double.NaN);
            if (!Double.isFinite(x) || !Double.isFinite(y) || x < -0.1 || x > 1.1 || y < -0.1 || y > 1.1)
                throw new CharacterPackException("INVALID_RIG", label + " vertex out of bounds");
            xy[i * 2] = (float) x;
            xy[i * 2 + 1] = (float) y;
        }
        return xy;
    }

    private static boolean isFallbackTarget(String target, Map<String, CharacterPack.Motion> motions,
                                            Map<String, String> expressions) {
        return target != null && (motions.containsKey(target) || expressions.containsKey(target));
    }

    // ------------------------------------------------------------------ validation helpers
    public static boolean safeRelativePath(String rel) {
        if (rel == null || rel.isEmpty() || rel.length() > 160 || rel.startsWith("/") || rel.endsWith("/")
                || rel.contains("\\") || rel.contains("//")) return false;
        for (String part : rel.split("/")) {
            if (part.isEmpty() || part.equals(".") || part.equals("..")) return false;
        }
        return SAFE_PATH.matcher(rel).matches();
    }

    private static byte[] readLimited(CharacterPackSource source, String path, int maxBytes)
            throws IOException, CharacterPackException {
        byte[] data = source.read(path);
        if (data == null) throw new CharacterPackException("MISSING_FILE", "null file: " + path);
        if (data.length > maxBytes) throw new CharacterPackException("SIZE_LIMIT", "file exceeds limit: " + path);
        return data;
    }

    static String sha256(byte[] data) {
        try {
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            byte[] d = md.digest(data);
            StringBuilder sb = new StringBuilder(64);
            for (byte b : d) sb.append(String.format("%02x", b));
            return sb.toString();
        } catch (Exception e) {
            throw new IllegalStateException(e);
        }
    }

    /** Reads PNG/WebP dimensions from file headers without decoding pixels. */
    public static int[] imageDimensions(byte[] data) {
        if (data == null || data.length < 24) return null;
        // PNG
        if ((data[0] & 0xff) == 0x89 && data[1] == 'P' && data[2] == 'N' && data[3] == 'G'
                && data[12] == 'I' && data[13] == 'H' && data[14] == 'D' && data[15] == 'R') {
            int w = ((data[16] & 0xff) << 24) | ((data[17] & 0xff) << 16) | ((data[18] & 0xff) << 8) | (data[19] & 0xff);
            int h = ((data[20] & 0xff) << 24) | ((data[21] & 0xff) << 16) | ((data[22] & 0xff) << 8) | (data[23] & 0xff);
            return w > 0 && h > 0 ? new int[]{w, h} : null;
        }
        // WebP: RIFF....WEBP + VP8X / VP8 / VP8L
        if (data[0] == 'R' && data[1] == 'I' && data[2] == 'F' && data[3] == 'F'
                && data[8] == 'W' && data[9] == 'E' && data[10] == 'B' && data[11] == 'P') {
            String chunk = new String(data, 12, 4, StandardCharsets.US_ASCII);
            if (chunk.equals("VP8X") && data.length >= 30) {
                int w = 1 + ((data[24] & 0xff) | ((data[25] & 0xff) << 8) | ((data[26] & 0xff) << 16));
                int h = 1 + ((data[27] & 0xff) | ((data[28] & 0xff) << 8) | ((data[29] & 0xff) << 16));
                return new int[]{w, h};
            }
            if (chunk.equals("VP8 ") && data.length >= 30 && data[23] == '9' && data[24] == 0
                    && data[25] == 0 && data[26] == 0) {
                int w = ((data[27] & 0xff) | ((data[28] & 0xff) << 8)) & 0x3fff;
                int h = ((data[29] & 0xff) | ((data[30] & 0xff) << 8)) & 0x3fff;
                return w > 0 && h > 0 ? new int[]{w, h} : null;
            }
            if (chunk.equals("VP8L") && data.length >= 25 && data[20] == 0x2f) {
                int b = (data[21] & 0xff) | ((data[22] & 0xff) << 8) | ((data[23] & 0xff) << 16) | ((data[24] & 0xff) << 24);
                int w = (b & 0x3fff) + 1;
                int h = ((b >> 14) & 0x3fff) + 1;
                return new int[]{w, h};
            }
        }
        return null;
    }

    private static JSONObject parseObject(byte[] bytes, String name) throws CharacterPackException {
        try {
            return new JSONObject(new String(bytes, StandardCharsets.UTF_8));
        } catch (org.json.JSONException e) {
            throw new CharacterPackException("INVALID_JSON", "invalid JSON in " + name, e);
        }
    }

    private static JSONObject requiredObject(JSONObject o, String key) throws CharacterPackException {
        JSONObject v = o.optJSONObject(key);
        if (v == null) throw new CharacterPackException("MISSING_FIELD", "missing object field: " + key);
        return v;
    }

    private static JSONArray requiredArray(JSONObject o, String key) throws CharacterPackException {
        JSONArray v = o.optJSONArray(key);
        if (v == null) throw new CharacterPackException("MISSING_FIELD", "missing array field: " + key);
        return v;
    }

    private static String requiredString(JSONObject o, String key) throws CharacterPackException {
        if (!o.has(key) || o.isNull(key)) throw new CharacterPackException("MISSING_FIELD", "missing string field: " + key);
        String v = o.optString(key, "");
        if (v.isBlank()) throw new CharacterPackException("MISSING_FIELD", "blank string field: " + key);
        return v;
    }

    private static float unit(JSONObject o, String key) throws CharacterPackException {
        double v = finiteRange(o, key, Double.NaN, 0.0, 1.0);
        return (float) v;
    }

    private static float unitNonZero(JSONObject o, String key) throws CharacterPackException {
        double v = finiteRange(o, key, Double.NaN, 0.0001, 1.0);
        return (float) v;
    }

    private static float[] unitArray(JSONArray a, int expected, String label, boolean increasing)
            throws CharacterPackException {
        if (a.length() != expected) throw new CharacterPackException("INVALID_RIG", label + " length must be " + expected);
        float[] out = new float[expected];
        for (int i = 0; i < expected; i++) {
            double v = a.optDouble(i, Double.NaN);
            if (!Double.isFinite(v) || v < 0.0 || v > 1.0)
                throw new CharacterPackException("INVALID_RIG", label + " out of normalized range");
            out[i] = (float) v;
            if (increasing && i > 0 && out[i] <= out[i - 1])
                throw new CharacterPackException("INVALID_RIG", label + " must be strictly increasing");
        }
        return out;
    }

    private static double finiteRange(JSONObject o, String key, double fallback, double lo, double hi)
            throws CharacterPackException {
        if (!o.has(key)) {
            if (Double.isNaN(fallback)) throw new CharacterPackException("MISSING_FIELD", "missing number: " + key);
            return fallback;
        }
        double v = o.optDouble(key, Double.NaN);
        if (!Double.isFinite(v) || v < lo || v > hi)
            throw new CharacterPackException("OUT_OF_RANGE", key + " out of range: " + v);
        return v;
    }

    private static double positiveRange(JSONObject o, String key, double fallback) throws CharacterPackException {
        return finiteRange(o, key, fallback, 0.001, 100000.0);
    }

    private static int intRange(JSONObject o, String key, int lo, int hi) throws CharacterPackException {
        int v = o.optInt(key, Integer.MIN_VALUE);
        if (v < lo || v > hi) throw new CharacterPackException("OUT_OF_RANGE", key + " out of range: " + v);
        return v;
    }

    private static float shiftFloat(JSONObject o, String key, float fallback) throws CharacterPackException {
        return (float) finiteRange(o, key, fallback, 0.0, 32.0);
    }

    private static float clampRange(float v, float lo, float hi, String label) throws CharacterPackException {
        if (!Float.isFinite(v) || v < lo || v > hi) throw new CharacterPackException("OUT_OF_RANGE", label);
        return v;
    }

    private static int color(JSONObject colors, String key) throws CharacterPackException {
        String s = requiredString(colors, key);
        if (!COLOR.matcher(s).matches()) throw new CharacterPackException("INVALID_COLOR", "bad color for " + key + ": " + s);
        if (s.length() == 7) return (int) (0xFF000000L | Long.parseLong(s.substring(1), 16));
        return (int) Long.parseLong(s.substring(1), 16);
    }

    private static int optColor(JSONObject obj, String key, int fallback) throws CharacterPackException {
        if (obj == null || !obj.has(key) || obj.isNull(key)) return fallback;
        return color(obj, key);
    }

    private static Set<String> stringSet(JSONArray arr, String label, int max) throws CharacterPackException {
        if (arr.length() > max) throw new CharacterPackException("LIMIT", label + " too large");
        Set<String> out = new LinkedHashSet<>();
        for (int i = 0; i < arr.length(); i++) {
            Object v = arr.opt(i);
            if (!(v instanceof String) || ((String) v).isBlank())
                throw new CharacterPackException("INVALID_FIELD", label + " must contain strings");
            out.add((String) v);
        }
        return out;
    }
}
