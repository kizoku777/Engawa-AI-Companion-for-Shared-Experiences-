package dev.engawa.anim;

import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** Data-only character pack: rig geometry, expression map, motion map, texture paths and fallbacks. */
public final class CharacterPack {
    public final String characterId, displayName, packVersion, schemaVersion, rendererMode, licenseName;
    public final Rig rig;
    public final Map<String, String> texturePaths;      // texture id -> relative path inside pack
    public final Map<String, String> expressions;       // style name -> texture id
    public final Map<String, String> expressionAliases; // alias -> style name
    public final String defaultExpression;
    public final String fallbackExpression;             // expression style used for unknown styles
    public final Map<String, Motion> motions;           // semantic action id -> motion
    public final Map<String, List<String>> fallbackOverrides;
    public final List<String> defaultFallback;
    public final Map<String, String> fileHashes;

    CharacterPack(String characterId, String displayName, String packVersion, String schemaVersion,
                  String rendererMode, String licenseName, Rig rig, Map<String, String> texturePaths,
                  Map<String, String> expressions, Map<String, String> expressionAliases,
                  String defaultExpression, String fallbackExpression, Map<String, Motion> motions,
                  Map<String, List<String>> fallbackOverrides, List<String> defaultFallback,
                  Map<String, String> fileHashes) {
        this.characterId = characterId;
        this.displayName = displayName;
        this.packVersion = packVersion;
        this.schemaVersion = schemaVersion;
        this.rendererMode = rendererMode;
        this.licenseName = licenseName;
        this.rig = rig;
        this.texturePaths = Collections.unmodifiableMap(new LinkedHashMap<>(texturePaths));
        this.expressions = Collections.unmodifiableMap(new LinkedHashMap<>(expressions));
        this.expressionAliases = Collections.unmodifiableMap(new LinkedHashMap<>(expressionAliases));
        this.defaultExpression = defaultExpression;
        this.fallbackExpression = fallbackExpression;
        this.motions = Collections.unmodifiableMap(new LinkedHashMap<>(motions));
        this.fallbackOverrides = Collections.unmodifiableMap(new LinkedHashMap<>(fallbackOverrides));
        this.defaultFallback = List.copyOf(defaultFallback);
        this.fileHashes = Collections.unmodifiableMap(new LinkedHashMap<>(fileHashes));
    }

    public static final class Point {
        public final float x, y;
        public Point(float x, float y) { this.x = x; this.y = y; }
    }

    public static final class Ear {
        public final String id, textureId;
        public final int side;
        public final float x0, y0, x1, y1, pivotX, pivotY;
        public Ear(String id, int side, String textureId, float x0, float y0, float x1, float y1,
                   float pivotX, float pivotY) {
            this.id = id; this.side = side; this.textureId = textureId;
            this.x0 = x0; this.y0 = y0; this.x1 = x1; this.y1 = y1;
            this.pivotX = pivotX; this.pivotY = pivotY;
        }
    }

    /** Normalized eye/brow/mouth ratios relative to inter-ocular eye spacing (character-resolution independent). */
    public static final class FaceMetrics {
        public final float eyeScleraRx, eyeHalfHeight, irisWidth, irisHeight;
        public final float lashOuterX, lashInnerX, lashWidth, lowerLashHalfW;
        public final float gazeMaxX, gazeMaxY;
        public final float browOuterX, browCtrlX, browCtrlY, browInnerX, browStroke;
        public final float mouthWidthScale, mouthMaxOpen, mouthStroke;
        public final boolean drawCheekBlush, drawCheekHatch, drawDoubleLid, drawNose;
        public final float noseX, noseY;

        public FaceMetrics(float eyeScleraRx, float eyeHalfHeight, float irisWidth, float irisHeight,
                           float lashOuterX, float lashInnerX, float lashWidth, float lowerLashHalfW,
                           float gazeMaxX, float gazeMaxY,
                           float browOuterX, float browCtrlX, float browCtrlY, float browInnerX, float browStroke,
                           float mouthWidthScale, float mouthMaxOpen, float mouthStroke,
                           boolean drawCheekBlush, boolean drawCheekHatch, boolean drawDoubleLid,
                           boolean drawNose, float noseX, float noseY) {
            this.eyeScleraRx = eyeScleraRx; this.eyeHalfHeight = eyeHalfHeight;
            this.irisWidth = irisWidth; this.irisHeight = irisHeight;
            this.lashOuterX = lashOuterX; this.lashInnerX = lashInnerX;
            this.lashWidth = lashWidth; this.lowerLashHalfW = lowerLashHalfW;
            this.gazeMaxX = gazeMaxX; this.gazeMaxY = gazeMaxY;
            this.browOuterX = browOuterX; this.browCtrlX = browCtrlX;
            this.browCtrlY = browCtrlY; this.browInnerX = browInnerX; this.browStroke = browStroke;
            this.mouthWidthScale = mouthWidthScale; this.mouthMaxOpen = mouthMaxOpen; this.mouthStroke = mouthStroke;
            this.drawCheekBlush = drawCheekBlush; this.drawCheekHatch = drawCheekHatch;
            this.drawDoubleLid = drawDoubleLid; this.drawNose = drawNose;
            this.noseX = noseX; this.noseY = noseY;
        }

        /** Proportions derived from Stage 4 JS normalized to inter-ocular eye spacing (~66px at 512px). */
        public static FaceMetrics defaults() {
            return new FaceMetrics(
                    0.235f, 0.147f, 0.364f, 0.394f,
                    0.280f, 0.265f, 0.055f, 0.129f,
                    0.098f, 0.073f,
                    0.273f, 0.061f, 0.098f, 0.227f, 0.026f,
                    1.0f, 0.144f, 0.024f,
                    true, false, true, false, 0.5f, 0.5f);
        }
    }

    /** Pack-defined non-verbal humor accent anchors and colors (normalized 0..1 coordinates). */
    public static final class HumorAccentConfig {
        public final float sparkX, sparkY, sweatX, sweatY, chuckleX, chuckleY, scale;
        public final int sparkColor, sweatColor, chuckleColor;

        public HumorAccentConfig(float sparkX, float sparkY, float sweatX, float sweatY,
                                 float chuckleX, float chuckleY, float scale,
                                 int sparkColor, int sweatColor, int chuckleColor) {
            this.sparkX = sparkX; this.sparkY = sparkY;
            this.sweatX = sweatX; this.sweatY = sweatY;
            this.chuckleX = chuckleX; this.chuckleY = chuckleY;
            this.scale = scale;
            this.sparkColor = sparkColor; this.sweatColor = sweatColor; this.chuckleColor = chuckleColor;
        }
    }

    /** Pack-defined speech bubble color hints (optional, falls back to app veranda palette). */
    public static final class BubbleTheme {
        public final int bg, border, text, accent;
        public BubbleTheme(int bg, int border, int text, int accent) {
            this.bg = bg; this.border = border; this.text = text; this.accent = accent;
        }
    }

    public static final class Face {
        public final float eyeLeftX, eyeLeftY, eyeRightX, eyeRightY;
        public final float browLeftX, browLeftY, browRightX, browRightY;
        public final float mouthX, mouthY;
        public final String irisTexture;
        public final float irisX, irisY, irisW, irisH;
        public final boolean hasBangs;
        public final float bangsX, bangsY, bangsW, bangsH;
        public final boolean hasBrowClip;
        public final float browClipX, browClipY, browClipW, browClipH;
        public final String mouthStyle;
        public final int ink, browInk, sclera, mouthInner, skin, skinShadow;
        public final int lowerLashColor, eyeHighlightColor, cheekBlushColor, tearColor, lidShadowColor, tongueColor, teethColor;
        public final float shiftBoundX, shiftBoundY;
        public final boolean preserveOriginalFace;
        public final FaceMetrics metrics;
        public final List<float[]> faceClearPolys;
        public final List<float[]> bangsPolys;
        public final List<float[]> browClipPolys;
        public final List<float[]> sideGuardPolys;
        public final List<float[]> earErasePolys;
        public final float[] headClipPoly;

        Face(float eyeLeftX, float eyeLeftY, float eyeRightX, float eyeRightY,
             float browLeftX, float browLeftY, float browRightX, float browRightY,
             float mouthX, float mouthY, String irisTexture,
             float irisX, float irisY, float irisW, float irisH,
             boolean hasBangs, float bangsX, float bangsY, float bangsW, float bangsH,
             boolean hasBrowClip, float browClipX, float browClipY, float browClipW, float browClipH,
             String mouthStyle, int ink, int browInk, int sclera, int mouthInner, int skin, int skinShadow,
             int lowerLashColor, int eyeHighlightColor, int cheekBlushColor, int tearColor,
             int lidShadowColor, int tongueColor, int teethColor,
             float shiftBoundX, float shiftBoundY, boolean preserveOriginalFace,
             FaceMetrics metrics,
             List<float[]> faceClearPolys, List<float[]> bangsPolys, List<float[]> browClipPolys,
             List<float[]> sideGuardPolys, List<float[]> earErasePolys, float[] headClipPoly) {
            this.eyeLeftX = eyeLeftX; this.eyeLeftY = eyeLeftY; this.eyeRightX = eyeRightX; this.eyeRightY = eyeRightY;
            this.browLeftX = browLeftX; this.browLeftY = browLeftY; this.browRightX = browRightX; this.browRightY = browRightY;
            this.mouthX = mouthX; this.mouthY = mouthY; this.irisTexture = irisTexture;
            this.irisX = irisX; this.irisY = irisY; this.irisW = irisW; this.irisH = irisH;
            this.hasBangs = hasBangs; this.bangsX = bangsX; this.bangsY = bangsY; this.bangsW = bangsW; this.bangsH = bangsH;
            this.hasBrowClip = hasBrowClip; this.browClipX = browClipX; this.browClipY = browClipY;
            this.browClipW = browClipW; this.browClipH = browClipH;
            this.mouthStyle = mouthStyle; this.ink = ink; this.browInk = browInk; this.sclera = sclera;
            this.mouthInner = mouthInner; this.skin = skin; this.skinShadow = skinShadow;
            this.lowerLashColor = lowerLashColor; this.eyeHighlightColor = eyeHighlightColor;
            this.cheekBlushColor = cheekBlushColor; this.tearColor = tearColor;
            this.lidShadowColor = lidShadowColor; this.tongueColor = tongueColor; this.teethColor = teethColor;
            this.shiftBoundX = shiftBoundX; this.shiftBoundY = shiftBoundY;
            this.preserveOriginalFace = preserveOriginalFace;
            this.metrics = metrics == null ? FaceMetrics.defaults() : metrics;
            this.faceClearPolys = faceClearPolys == null ? List.of() : List.copyOf(faceClearPolys);
            this.bangsPolys = bangsPolys == null ? List.of() : List.copyOf(bangsPolys);
            this.browClipPolys = browClipPolys == null ? List.of() : List.copyOf(browClipPolys);
            this.sideGuardPolys = sideGuardPolys == null ? List.of() : List.copyOf(sideGuardPolys);
            this.earErasePolys = earErasePolys == null ? List.of() : List.copyOf(earErasePolys);
            this.headClipPoly = headClipPoly;
        }
    }

    public static final class Limits {
        public final double sway, bob, tilt, turn, nod, ear;
        Limits(double sway, double bob, double tilt, double turn, double nod, double ear) {
            this.sway = sway; this.bob = bob; this.tilt = tilt; this.turn = turn; this.nod = nod; this.ear = ear;
        }
    }

    public static final class SpringConfig {
        public final double stiffness, damping, maxVelocity, maxAcceleration, maxJerk;
        SpringConfig(double stiffness, double damping, double maxVelocity, double maxAcceleration, double maxJerk) {
            this.stiffness = stiffness; this.damping = damping; this.maxVelocity = maxVelocity;
            this.maxAcceleration = maxAcceleration; this.maxJerk = maxJerk;
        }
    }

    /** Optional data-driven layered 2.5D rig part (e.g. See-through separated parts + independent props). */
    public static final class LayeredPart {
        public final String id, textureId, role, parent, propGroup;
        public final float pivotX, pivotY, swayScale, bobScale, tiltScale;
        public final int zOrder;
        public final boolean defaultVisible;

        public LayeredPart(String id, String textureId, String role, String parent, String propGroup,
                           float pivotX, float pivotY, float swayScale, float bobScale, float tiltScale,
                           int zOrder, boolean defaultVisible) {
            this.id = id;
            this.textureId = textureId;
            this.role = role;
            this.parent = parent;
            this.propGroup = propGroup == null ? "" : propGroup;
            this.pivotX = pivotX;
            this.pivotY = pivotY;
            this.swayScale = swayScale;
            this.bobScale = bobScale;
            this.tiltScale = tiltScale;
            this.zOrder = zOrder;
            this.defaultVisible = defaultVisible;
        }
    }

    /** Optional pack-driven hybrid expression routing policy (zero hardcoded character rules in Java). */
    public static final class HybridPolicy {
        public final java.util.Set<String> layeredExpressions;
        public final java.util.Set<String> poseExpressions;
        public final long minExpressionDwellMs;
        public final long afterglowHoldMs;

        public HybridPolicy(java.util.Set<String> layeredExpressions, java.util.Set<String> poseExpressions,
                            long minExpressionDwellMs, long afterglowHoldMs) {
            this.layeredExpressions = layeredExpressions == null
                    ? Collections.emptySet() : Collections.unmodifiableSet(new java.util.LinkedHashSet<>(layeredExpressions));
            this.poseExpressions = poseExpressions == null
                    ? Collections.emptySet() : Collections.unmodifiableSet(new java.util.LinkedHashSet<>(poseExpressions));
            this.minExpressionDwellMs = minExpressionDwellMs;
            this.afterglowHoldMs = afterglowHoldMs;
        }

        public static HybridPolicy empty() {
            return new HybridPolicy(Collections.emptySet(), Collections.emptySet(), 0L, 0L);
        }

        public boolean isPoseExpression(String style) {
            return style != null && poseExpressions.contains(style);
        }
    }

    public static final class Rig {
        public final int baseWidth, baseHeight, displayWidth, displayHeight;
        public final float footX, footY, neckX, neckY;     // normalized 0..1
        public final int meshColumns, meshRows;
        public final float[] torsoXs, torsoYs;             // normalized 0..1, length columns+1 / rows+1
        public final List<Ear> ears;
        public final Face face;
        public final float bubbleX, bubbleY;               // normalized 0..1
        public final Limits limits;
        public final SpringConfig springs;
        public final List<String> drawOrder;
        public final HumorAccentConfig humorAccents;
        public final BubbleTheme bubbleTheme;
        public final List<LayeredPart> layeredParts;
        public final HybridPolicy hybridPolicy;

        Rig(int baseWidth, int baseHeight, int displayWidth, int displayHeight,
            float footX, float footY, float neckX, float neckY, int meshColumns, int meshRows,
            float[] torsoXs, float[] torsoYs, List<Ear> ears, Face face, float bubbleX, float bubbleY,
            Limits limits, SpringConfig springs, List<String> drawOrder,
            HumorAccentConfig humorAccents, BubbleTheme bubbleTheme,
            List<LayeredPart> layeredParts, HybridPolicy hybridPolicy) {
            this.baseWidth = baseWidth; this.baseHeight = baseHeight;
            this.displayWidth = displayWidth; this.displayHeight = displayHeight;
            this.footX = footX; this.footY = footY; this.neckX = neckX; this.neckY = neckY;
            this.meshColumns = meshColumns; this.meshRows = meshRows;
            this.torsoXs = torsoXs; this.torsoYs = torsoYs;
            this.ears = Collections.unmodifiableList(List.copyOf(ears));
            this.face = face; this.bubbleX = bubbleX; this.bubbleY = bubbleY;
            this.limits = limits; this.springs = springs;
            this.drawOrder = List.copyOf(drawOrder);
            this.humorAccents = humorAccents;
            this.bubbleTheme = bubbleTheme;
            this.layeredParts = layeredParts == null ? List.of() : Collections.unmodifiableList(List.copyOf(layeredParts));
            this.hybridPolicy = hybridPolicy == null ? HybridPolicy.empty() : hybridPolicy;
        }

        public boolean hasLayeredParts() { return !layeredParts.isEmpty(); }
    }

    public static final class Motion {
        public final String id, mode, emotion;
        public final double power, sway, bob, tilt, turn, nod, ear;
        public final String renderMode;        // "", "layered_rig", or "hybrid_pose"
        public final int anticipationMs, mainMs, afterglowMs;
        public final String afterglowEmotion, propGroup, humorHint;
        public final List<String> frameTextures;
        public final int[] frameDurationsMs;
        public final float anchorDx, anchorDy;

        public Motion(String id, String mode, String emotion, double power, double sway, double bob,
                      double tilt, double turn, double nod, double ear) {
            this(id, mode, emotion, power, sway, bob, tilt, turn, nod, ear,
                    "", 0, 0, 0, emotion, "", "", List.of(), new int[0], 0f, 0f);
        }

        public Motion(String id, String mode, String emotion, double power, double sway, double bob,
                      double tilt, double turn, double nod, double ear,
                      String renderMode, int anticipationMs, int mainMs, int afterglowMs,
                      String afterglowEmotion, String propGroup, String humorHint,
                      List<String> frameTextures, int[] frameDurationsMs, float anchorDx, float anchorDy) {
            this.id = id; this.mode = mode; this.emotion = emotion; this.power = power;
            this.sway = sway; this.bob = bob; this.tilt = tilt; this.turn = turn; this.nod = nod; this.ear = ear;
            this.renderMode = renderMode == null ? "" : renderMode;
            this.anticipationMs = Math.max(0, anticipationMs);
            this.mainMs = Math.max(0, mainMs);
            this.afterglowMs = Math.max(0, afterglowMs);
            this.afterglowEmotion = (afterglowEmotion == null || afterglowEmotion.isBlank()) ? emotion : afterglowEmotion;
            this.propGroup = propGroup == null ? "" : propGroup;
            this.humorHint = humorHint == null ? "" : humorHint;
            this.frameTextures = frameTextures == null ? List.of() : List.copyOf(frameTextures);
            this.frameDurationsMs = frameDurationsMs == null ? new int[0] : frameDurationsMs.clone();
            this.anchorDx = anchorDx;
            this.anchorDy = anchorDy;
        }

        public boolean hasHybridChoreography() {
            return !renderMode.isEmpty() || !frameTextures.isEmpty() || mainMs > 0 || !propGroup.isEmpty();
        }
    }
}
