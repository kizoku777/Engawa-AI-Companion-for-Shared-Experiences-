package dev.engawa.character;

import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;
import org.json.JSONObject;

/**
 * Character-agnostic normalized skeleton, landmark, optional body-part, mesh, and motion-limit
 * specification (Phase 2).
 *
 * <p>All coordinates are normalized to {@code [0.0, 1.0]} relative to the pack's own
 * {@code canvasWidth x canvasHeight}. No Tohoku Itako dimensions, ear positions, or hairstyle
 * offsets are hardcoded into the animation engine.</p>
 */
public final class CharacterRig {

    public record Point2D(float u, float v) {
        public float toX(float canvasW) { return u * canvasW; }
        public float toY(float canvasH) { return v * canvasH; }
        public boolean isNormalized() {
            return Float.isFinite(u) && Float.isFinite(v) && u >= 0f && u <= 1f && v >= 0f && v <= 1f;
        }
    }

    /** Normalized bounding box and pivot for an optional or core body part (ears, hair, ribbon, props). */
    public record PartSpec(
            String id,
            String assetKey,
            float boxU, float boxV, float boxW, float boxH,
            float pivotU, float pivotV,
            boolean optional,
            boolean articulatedMesh
    ) {
        public boolean isValid() {
            return id != null && !id.isBlank()
                    && Float.isFinite(boxU) && Float.isFinite(boxV)
                    && Float.isFinite(boxW) && Float.isFinite(boxH)
                    && boxW > 0f && boxH > 0f
                    && boxU >= 0f && boxV >= 0f && boxU + boxW <= 1.001f && boxV + boxH <= 1.001f
                    && pivotU >= 0f && pivotU <= 1f && pivotV >= 0f && pivotV <= 1f;
        }
    }

    public record MeshConfig(
            int torsoCols,
            int torsoRows,
            int earCols,
            int earRows,
            float neckFeatherBandNorm,
            boolean useGroundedTorsoMesh
    ) {
        public static MeshConfig standard() {
            return new MeshConfig(4, 4, 2, 2, 0.036f, true);
        }
    }

    public record MotionLimits(
            float maxTiltDeg,
            float maxHeadTurnNorm,
            float maxHeadNodNorm,
            float maxBounceNorm,
            float maxEarRotDeg,
            float maxScaleDelta
    ) {
        public static MotionLimits standard() {
            return new MotionLimits(12.0f, 0.035f, 0.028f, 0.030f, 14.0f, 0.06f);
        }
    }

    public static final String PART_LEFT_EAR = "left_ear";
    public static final String PART_RIGHT_EAR = "right_ear";
    public static final String PART_FRONT_HAIR = "front_hair";
    public static final String PART_BACK_HAIR = "back_hair";
    public static final String PART_RIBBON = "ribbon";
    public static final String PART_TAIL = "tail";
    public static final String PART_HANDS = "hands";
    public static final String PART_CUP = "cup";
    public static final String PART_BOOK = "book";
    public static final String PART_ACCESSORY = "accessory";

    public final int canvasWidth;
    public final int canvasHeight;
    public final float headToBodyRatio;
    public final Point2D footAnchor;
    public final Point2D neckPivot;
    public final Point2D headCenter;
    public final Point2D leftEye;
    public final Point2D rightEye;
    public final Point2D mouth;
    public final float browYNorm;
    public final float eyeRadiusNorm;
    public final float mouthWidthNorm;
    public final int inkColorArgb;
    public final int browColorArgb;
    public final int scleraColorArgb;
    public final int mouthInnerArgb;
    public final Map<String, PartSpec> parts;
    public final MeshConfig meshConfig;
    public final MotionLimits motionLimits;

    public CharacterRig(
            int canvasWidth, int canvasHeight, float headToBodyRatio,
            Point2D footAnchor, Point2D neckPivot, Point2D headCenter,
            Point2D leftEye, Point2D rightEye, Point2D mouth,
            float browYNorm, float eyeRadiusNorm, float mouthWidthNorm,
            int inkColorArgb, int browColorArgb, int scleraColorArgb, int mouthInnerArgb,
            Map<String, PartSpec> parts, MeshConfig meshConfig, MotionLimits motionLimits) {
        this.canvasWidth = Math.max(64, Math.min(4096, canvasWidth));
        this.canvasHeight = Math.max(64, Math.min(4096, canvasHeight));
        this.headToBodyRatio = Math.max(1.2f, Math.min(8.0f, headToBodyRatio));
        this.footAnchor = footAnchor;
        this.neckPivot = neckPivot;
        this.headCenter = headCenter;
        this.leftEye = leftEye;
        this.rightEye = rightEye;
        this.mouth = mouth;
        this.browYNorm = browYNorm;
        this.eyeRadiusNorm = eyeRadiusNorm;
        this.mouthWidthNorm = mouthWidthNorm;
        this.inkColorArgb = inkColorArgb;
        this.browColorArgb = browColorArgb;
        this.scleraColorArgb = scleraColorArgb;
        this.mouthInnerArgb = mouthInnerArgb;
        this.parts = parts == null ? Collections.emptyMap() : Collections.unmodifiableMap(new LinkedHashMap<>(parts));
        this.meshConfig = meshConfig == null ? MeshConfig.standard() : meshConfig;
        this.motionLimits = motionLimits == null ? MotionLimits.standard() : motionLimits;
    }

    public boolean hasPart(String partId) {
        return partId != null && parts.containsKey(partId);
    }

    public PartSpec part(String partId) {
        return parts.get(partId);
    }

    public boolean hasEars() {
        return hasPart(PART_LEFT_EAR) || hasPart(PART_RIGHT_EAR);
    }

    public boolean hasBackHair() {
        return hasPart(PART_BACK_HAIR);
    }

    public boolean hasFrontHair() {
        return hasPart(PART_FRONT_HAIR);
    }

    /**
     * Tohoku Itako Stage 4 calibrated rig descriptor (loaded as data, not hardcoded in renderers).
     * Coordinates directly reflect Stage 4 VISUAL_DEFECTS.json audit:
     * foot_anchor=(309,487)/512, neck_pivot=(307,274)/512, true fox ears=(242,134)&(354,132)/512.
     */
    public static CharacterRig itakoStage4Default() {
        Map<String, PartSpec> parts = new LinkedHashMap<>();
        parts.put(PART_LEFT_EAR, new PartSpec(PART_LEFT_EAR, "idle",
                182f / 512f, 56f / 512f, 90f / 512f, 106f / 512f,
                242f / 512f, 134f / 512f, true, true));
        parts.put(PART_RIGHT_EAR, new PartSpec(PART_RIGHT_EAR, "idle",
                336f / 512f, 56f / 512f, 78f / 512f, 106f / 512f,
                354f / 512f, 132f / 512f, true, true));
        parts.put(PART_FRONT_HAIR, new PartSpec(PART_FRONT_HAIR, "idle",
                249f / 512f, 169f / 512f, 122f / 512f, 53f / 512f,
                310f / 512f, 172f / 512f, true, false));
        parts.put(PART_BACK_HAIR, new PartSpec(PART_BACK_HAIR, "idle",
                148f / 512f, 175f / 512f, 128f / 512f, 240f / 512f,
                260f / 512f, 220f / 512f, true, true));
        parts.put(PART_RIBBON, new PartSpec(PART_RIBBON, "idle",
                345f / 512f, 171f / 512f, 35f / 512f, 38f / 512f,
                355f / 512f, 176f / 512f, true, false));
        return new CharacterRig(
                512, 512, 2.35f,
                new Point2D(309f / 512f, 487f / 512f),
                new Point2D(307f / 512f, 274f / 512f),
                new Point2D(310f / 512f, 220f / 512f),
                new Point2D(277.1f / 512f, 230.0f / 512f),
                new Point2D(341.7f / 512f, 227.6f / 512f),
                new Point2D(319.1f / 512f, 257.2f / 512f),
                191.3f / 512f, 17f / 512f, 18f / 512f,
                0xFF300E20, 0xFF482032, 0xFFFFF7EF, 0xFF842940,
                parts, MeshConfig.standard(), MotionLimits.standard()
        );
    }

    /** Generic safe fallback rig for any single-image or legacy v1 character pack without rig metadata. */
    public static CharacterRig genericFallback(int canvasWidth, int canvasHeight) {
        return new CharacterRig(
                canvasWidth, canvasHeight, 3.0f,
                new Point2D(0.50f, 0.95f),
                new Point2D(0.50f, 0.52f),
                new Point2D(0.50f, 0.34f),
                new Point2D(0.42f, 0.36f),
                new Point2D(0.58f, 0.36f),
                new Point2D(0.50f, 0.44f),
                0.29f, 0.032f, 0.036f,
                0xFF2D2A32, 0xFF443E4A, 0xFFFFFFFF, 0xFF9C4155,
                Collections.emptyMap(),
                new MeshConfig(4, 4, 2, 2, 0.035f, true),
                MotionLimits.standard()
        );
    }

    /** Parses a normalized {@link CharacterRig} from a manifest {@code "rig"} JSON object. */
    public static CharacterRig fromJson(JSONObject obj, int canvasW, int canvasH) {
        if (obj == null) return genericFallback(canvasW, canvasH);
        float ratio = (float) obj.optDouble("headToBodyRatio", 3.0);
        Point2D foot = readPoint(obj.optJSONObject("footAnchor"), 0.50f, 0.95f);
        Point2D neck = readPoint(obj.optJSONObject("neckPivot"), 0.50f, 0.52f);
        Point2D head = readPoint(obj.optJSONObject("headCenter"), 0.50f, 0.34f);
        Point2D lEye = readPoint(obj.optJSONObject("leftEye"), 0.42f, 0.36f);
        Point2D rEye = readPoint(obj.optJSONObject("rightEye"), 0.58f, 0.36f);
        Point2D mouth = readPoint(obj.optJSONObject("mouth"), 0.50f, 0.44f);
        float browY = (float) obj.optDouble("browY", 0.29);
        float eyeRad = (float) obj.optDouble("eyeRadius", 0.032);
        float mouthW = (float) obj.optDouble("mouthWidth", 0.036);

        int ink = parseColor(obj.optString("inkColor", ""), 0xFF2D2A32);
        int brow = parseColor(obj.optString("browColor", ""), 0xFF443E4A);
        int sclera = parseColor(obj.optString("scleraColor", ""), 0xFFFFFFFF);
        int mouthIn = parseColor(obj.optString("mouthInnerColor", ""), 0xFF9C4155);

        Map<String, PartSpec> parts = new LinkedHashMap<>();
        JSONObject partsObj = obj.optJSONObject("parts");
        if (partsObj != null) {
            var keys = partsObj.keys();
            while (keys.hasNext()) {
                String k = keys.next();
                JSONObject po = partsObj.optJSONObject(k);
                if (po == null) continue;
                PartSpec spec = new PartSpec(
                        k,
                        po.optString("asset", "idle"),
                        (float) po.optDouble("u", 0.0),
                        (float) po.optDouble("v", 0.0),
                        (float) po.optDouble("w", 0.0),
                        (float) po.optDouble("h", 0.0),
                        (float) po.optDouble("pivotU", 0.5),
                        (float) po.optDouble("pivotV", 0.5),
                        po.optBoolean("optional", true),
                        po.optBoolean("articulatedMesh", false)
                );
                if (spec.isValid()) parts.put(k, spec);
            }
        }

        JSONObject meshObj = obj.optJSONObject("mesh");
        MeshConfig mesh = meshObj == null ? MeshConfig.standard() : new MeshConfig(
                clampInt(meshObj.optInt("torsoCols", 4), 2, 8),
                clampInt(meshObj.optInt("torsoRows", 4), 2, 8),
                clampInt(meshObj.optInt("earCols", 2), 1, 4),
                clampInt(meshObj.optInt("earRows", 2), 1, 4),
                (float) Math.max(0.0, Math.min(0.12, meshObj.optDouble("neckFeatherBand", 0.036))),
                meshObj.optBoolean("useGroundedTorsoMesh", true)
        );

        JSONObject limObj = obj.optJSONObject("motionLimits");
        MotionLimits limits = limObj == null ? MotionLimits.standard() : new MotionLimits(
                (float) Math.max(2.0, Math.min(20.0, limObj.optDouble("maxTiltDeg", 12.0))),
                (float) Math.max(0.0, Math.min(0.10, limObj.optDouble("maxHeadTurn", 0.035))),
                (float) Math.max(0.0, Math.min(0.10, limObj.optDouble("maxHeadNod", 0.028))),
                (float) Math.max(0.0, Math.min(0.10, limObj.optDouble("maxBounce", 0.030))),
                (float) Math.max(0.0, Math.min(22.0, limObj.optDouble("maxEarRotDeg", 14.0))),
                (float) Math.max(0.0, Math.min(0.12, limObj.optDouble("maxScaleDelta", 0.06)))
        );

        return new CharacterRig(canvasW, canvasH, ratio, foot, neck, head, lEye, rEye, mouth,
                browY, eyeRad, mouthW, ink, brow, sclera, mouthIn, parts, mesh, limits);
    }

    private static Point2D readPoint(JSONObject p, float defU, float defV) {
        if (p == null) return new Point2D(defU, defV);
        return new Point2D((float) p.optDouble("u", defU), (float) p.optDouble("v", defV));
    }

    private static int parseColor(String hex, int fallback) {
        if (hex == null || !hex.startsWith("#")) return fallback;
        try {
            String raw = hex.substring(1);
            if (raw.length() == 6) return (int) (0xFF000000L | Long.parseLong(raw, 16));
            if (raw.length() == 8) return (int) Long.parseLong(raw, 16);
        } catch (NumberFormatException ignored) {}
        return fallback;
    }

    private static int clampInt(int v, int lo, int hi) {
        return Math.max(lo, Math.min(hi, v));
    }
}
