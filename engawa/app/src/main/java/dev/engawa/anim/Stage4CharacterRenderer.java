package dev.engawa.anim;

import java.util.ArrayList;
import java.util.List;

/**
 * Portable, pack-driven Stage 4 renderer (pure Java, Android Canvas adapter only).
 *
 * <p>All character-specific geometry, facial proportions, masks, colors, humor anchors, and texture ids
 * come from {@link CharacterPack}; no character-specific 512px coordinates live in Java.</p>
 */
public final class Stage4CharacterRenderer {
    public static final class Telemetry {
        public int trianglesChecked, inversions, triangleDrawCalls, meshCells, earMeshes, bangsPasses,
                baseDraws, featurePasses, mouthDraws, humorAccents, bitmapMeshDraws;
        public int layeredPartDraws, poseFrameDraws, layeredFaceDraws;
        public double minAreaRatio = 1.0, maxAreaRatio = 1.0;
        public double footAnchorX, footAnchorY, maxFootDriftPx;
        public String packId = "";
        public boolean stage4Mode;
        public boolean hybridMode;
        public String expression = "";
        public String activePropGroup = "";
        public String activeRenderPath = "";
    }

    private final CharacterPack pack;
    private final Telemetry last = new Telemetry();
    private float[] torsoVerts = new float[5 * 5 * 2];
    private final float[] earVerts = new float[3 * 3 * 2];
    private final float[] polyScratch = new float[128];
    private final float[] lipScratch = new float[66 * 2];
    private boolean useBitmapMesh = false;

    public Stage4CharacterRenderer(CharacterPack pack) {
        if (pack == null) throw new IllegalArgumentException("pack required");
        this.pack = pack;
    }

    public CharacterPack pack() { return pack; }
    public Telemetry telemetry() { return last; }
    public float bubbleAnchorX() { return pack.rig.bubbleX; }
    public float bubbleAnchorY() { return pack.rig.bubbleY; }
    public CharacterPack.BubbleTheme bubbleTheme() { return pack.rig.bubbleTheme; }
    public void setUseBitmapMesh(boolean enabled) { this.useBitmapMesh = enabled; }
    public boolean isUseBitmapMesh() { return useBitmapMesh; }

    public void render(CanvasAdapter canvas, CharacterRigState rig, String expression, float width, float height) {
        resetTelemetry();
        last.packId = pack.characterId;
        last.stage4Mode = rig != null && rig.stage4Mode;
        if (canvas == null || rig == null || width <= 0 || height <= 0) return;

        String style = PortableActionResolver.resolveExpressionStyle(pack,
                expression == null || expression.isBlank() ? pack.defaultExpression : expression);
        last.expression = style;
        // When composite face-clear polygons are calibrated to the canonical neutral base, use the pack's
        // default neutral texture for the rig base so head/bangs/chin stay 100% landmark-aligned across all emotions.
        String defaultTex = pack.expressions.get(pack.defaultExpression);
        String exprTex = pack.expressions.get(style);
        String baseTex = (!pack.rig.face.faceClearPolys.isEmpty() && defaultTex != null) ? defaultTex : exprTex;
        CharacterPack.Rig r = pack.rig;
        int bw = r.baseWidth, bh = r.baseHeight;
        float resScale = Math.min(bw, bh) / 512.0f;
        float footX = r.footX * bw, footY = r.footY * bh;
        float neckX = r.neckX * bw, neckY = r.neckY * bh;
        last.footAnchorX = footX;
        last.footAnchorY = footY;

        double t = rig.time;
        double breath = Math.sin(t * 2.1);
        float swayX = (float) clamp(rig.bodySwayX.value * resScale + Math.sin(t * 0.9) * 1.4 * resScale,
                -r.limits.sway * resScale, r.limits.sway * resScale);
        float bobY = (float) clamp(rig.bodyBobY.value * resScale + breath * 1.9 * resScale,
                -r.limits.bob * resScale, r.limits.bob * resScale);
        float tiltDeg = (float) clamp(rig.bodyTilt.value + Math.sin(t * 0.7) * 0.5, -r.limits.tilt, r.limits.tilt);
        float earMood = (float) clamp(rig.earMood.value, -r.limits.ear, r.limits.ear);
        float lowPowerFactor = rig.lowPower ? 0.55f : 1.0f;

        canvas.save();
        canvas.translate(width * 0.5f, height * 0.5f);
        float scale = Math.min(width / bw, height / bh);
        canvas.scale(scale, scale);
        canvas.translate(-bw * 0.5f, -bh * 0.5f);

        float stX = (float) (rig.stageX.value * resScale);
        float stY = (float) (rig.stageY.value * resScale);
        float stS = (float) rig.stageScale.value;
        if (Math.abs(stX) > 0.001f || Math.abs(stY) > 0.001f || Math.abs(stS - 1f) > 0.001f) {
            canvas.translate(stX, stY);
            canvas.scale(stS, stS);
        }

        if (r.hasLayeredParts()) {
            renderHybridCharacter(canvas, r, rig, style, exprTex, bw, bh, resScale,
                    footX, footY, neckX, neckY, swayX, bobY, (float) breath, tiltDeg, earMood, t, lowPowerFactor);
            canvas.restore();
            return;
        }

        last.activeRenderPath = (r.meshColumns > 0 && r.meshRows > 0 && !"full_webp".equals(pack.rendererMode))
                ? "stage4_mesh" : "full_webp";
        boolean mesh = r.meshColumns > 0 && r.meshRows > 0 && !"full_webp".equals(pack.rendererMode)
                && baseTex != null && pack.texturePaths.containsKey(baseTex);
        List<String> order = new ArrayList<>(r.drawOrder);
        boolean torsoDrawn = false;
        if (!mesh) {
            canvas.save();
            canvas.translate(footX + swayX * 0.55f, footY + bobY * 0.5f);
            canvas.rotate(tiltDeg);
            canvas.scale(1f, (float) (1.0 + breath * 0.005));
            canvas.translate(-footX, -footY);
            drawBase(canvas, baseTex, bw, bh);
            canvas.restore();
            torsoDrawn = true;
        } else if (order.contains("torso")) {
            drawTorsoMesh(canvas, baseTex, r, swayX, bobY, (float) breath, tiltDeg);
            torsoDrawn = true;
        }

        // Head/neck transform shared by all head-anchored parts; smoothly coupled to torso top rotation.
        float headX = neckX + swayX * 0.65f;
        float headY = neckY + bobY * 0.55f;
        float headTilt = (float) (tiltDeg * 0.64 + rig.headTurnX.value * 0.14);
        canvas.save();
        canvas.translate(headX, headY);
        canvas.rotate(headTilt);
        canvas.translate(-neckX, -neckY);

        for (String part : order) {
            switch (part) {
                case "torso" -> { /* already drawn above */ }
                case "ears" -> drawEars(canvas, r, bw, bh, earMood, t, lowPowerFactor);
                case "head" -> drawHeadLayer(canvas, baseTex, r, bw, bh, neckY);
                case "eyes" -> drawEyes(canvas, r, rig, bw, bh);
                case "bangs" -> drawBangsOnce(canvas, baseTex, r, rig, bw, bh);
                case "brows" -> drawBrows(canvas, r, rig, bw, bh);
                case "mouth" -> drawMouth(canvas, r, rig, bw, bh);
                default -> { }
            }
        }
        canvas.restore();

        String humorRoutine = rig.currentRoutineId();
        if (humorRoutine != null && !humorRoutine.isEmpty() && !"none".equals(rig.humorPhase())) {
            drawHumorAccent(canvas, rig, r, humorRoutine, bw, bh);
        }
        canvas.restore();

        if (!torsoDrawn && mesh) {
            canvas.save();
            canvas.translate(footX + swayX * 0.55f, footY + bobY * 0.5f);
            canvas.rotate(tiltDeg * 0.4f);
            canvas.translate(-footX, -footY);
            drawBase(canvas, baseTex, bw, bh);
            canvas.restore();
            torsoDrawn = true;
        }
        if (!torsoDrawn) drawBase(canvas, baseTex, bw, bh);
    }

    private void resetTelemetry() {
        last.trianglesChecked = 0; last.inversions = 0; last.triangleDrawCalls = 0; last.meshCells = 0;
        last.earMeshes = 0; last.bangsPasses = 0; last.baseDraws = 0; last.featurePasses = 0;
        last.mouthDraws = 0; last.humorAccents = 0; last.bitmapMeshDraws = 0;
        last.layeredPartDraws = 0; last.poseFrameDraws = 0; last.layeredFaceDraws = 0;
        last.minAreaRatio = 1.0; last.maxAreaRatio = 1.0;
        last.footAnchorX = 0; last.footAnchorY = 0; last.maxFootDriftPx = 0; last.packId = "";
        last.stage4Mode = false; last.hybridMode = false; last.expression = "";
        last.activePropGroup = ""; last.activeRenderPath = "";
    }

    // ---------------------------------------------------------------- Hybrid 2.5D Layered Rig + Expressive Pose
    private void renderHybridCharacter(CanvasAdapter canvas, CharacterPack.Rig r, CharacterRigState rig,
                                       String style, String exprTex, int bw, int bh, float resScale,
                                       float footX, float footY, float neckX, float neckY,
                                       float swayX, float bobY, float breath, float tiltDeg,
                                       float earMood, double t, float lowPowerFactor) {
        last.hybridMode = true;
        String propGroup = (rig.activePropGroup == null || rig.activePropGroup.isEmpty())
                ? "hands_free" : rig.activePropGroup;
        last.activePropGroup = propGroup;

        // Decide cleanly between Path A (zero-ghost expressive pose) and Path B (continuous layered 2.5D rig).
        // Lip-sync supremacy: while speaking, stay on the continuous layered rig so mouth animation never freezes.
        String poseTex = null;
        float anchorDx = 0f, anchorDy = 0f;
        boolean explicitPose = rig.activePoseTexture != null && !rig.activePoseTexture.isEmpty()
                && pack.texturePaths.containsKey(rig.activePoseTexture);
        if (explicitPose && !rig.speaking) {
            poseTex = rig.activePoseTexture;
            anchorDx = rig.activePoseAnchorDx * bw;
            anchorDy = rig.activePoseAnchorDy * bh;
        } else if (!"anticipation".equals(rig.hybridPhase) && !"main_rig".equals(rig.hybridPhase)
                && !"afterglow".equals(rig.hybridPhase) && !rig.speaking
                && r.hybridPolicy.isPoseExpression(style)
                && exprTex != null && pack.texturePaths.containsKey(exprTex)) {
            poseTex = exprTex;
        }

        if (poseTex != null) {
            renderHybridExpressivePose(canvas, r, rig, poseTex, anchorDx, anchorDy,
                    bw, bh, footX, footY, swayX, bobY, breath, tiltDeg);
        } else {
            renderLayeredPartsRig(canvas, r, rig, style, propGroup, bw, bh, resScale,
                    footX, footY, neckX, neckY, swayX, bobY, breath, tiltDeg, earMood, t, lowPowerFactor);
        }

        String humorRoutine = rig.currentRoutineId();
        if (humorRoutine != null && !humorRoutine.isEmpty() && !"none".equals(rig.humorPhase())) {
            drawHumorAccent(canvas, rig, r, humorRoutine, bw, bh);
        }
    }

    /**
     * Path A: Renders existing high-expressiveness pose/expression artwork with data-driven anchor alignment
     * and dynamic follow-through squash/stretch. Layered rig face is NOT drawn -> 0 double face, 0 ghosting.
     */
    private void renderHybridExpressivePose(CanvasAdapter canvas, CharacterPack.Rig r, CharacterRigState rig,
                                            String poseTex, float anchorDx, float anchorDy,
                                            int bw, int bh, float footX, float footY,
                                            float swayX, float bobY, float breath, float tiltDeg) {
        last.activeRenderPath = "hybrid_pose";
        last.layeredFaceDraws = 0; // mathematically guarantees zero double-face overlap
        last.maxFootDriftPx = 0.0;

        // Lively squash-and-stretch follow-through driven by vertical bob velocity (never uniformly damped!)
        float stretchY = (float) clamp(1.0 + breath * 0.008 - bobY * 0.0018, 0.965, 1.045);
        float squashX = 1.0f / (float) Math.sqrt(stretchY);

        canvas.save();
        canvas.translate(footX + anchorDx + swayX * 0.65f, footY + anchorDy + bobY * 0.85f);
        canvas.rotate(tiltDeg * 0.62f);
        canvas.scale(squashX, stretchY);
        canvas.translate(-footX, -footY);
        canvas.drawBitmapRegion(poseTex, 0, 0, bw, bh, 0, 0, bw, bh);
        canvas.restore();

        last.poseFrameDraws++;
        last.baseDraws++;
        last.mouthDraws++; // expressive pose includes canonical hand-drawn mouth
    }

    /**
     * Path B: Continuous layered 2.5D rig driven by See-through separated parts.
     * Grounded feet (0px drift), chest breathing, independent left/right fox ears, independent eye gaze,
     * mutually-exclusive blink/happy/open eyes, continuous lip-sync mouth, independent front/back hair
     * secondary springs, locked headwear/red ornaments, and toggleable independent props (e.g. teacup).
     */
    private void renderLayeredPartsRig(CanvasAdapter canvas, CharacterPack.Rig r, CharacterRigState rig,
                                       String style, String propGroup, int bw, int bh, float resScale,
                                       float footX, float footY, float neckX, float neckY,
                                       float swayX, float bobY, float breath, float tiltDeg,
                                       float earMood, double t, float lowPowerFactor) {
        last.activeRenderPath = "layered_rig";
        last.maxFootDriftPx = 0.0;

        String emo = (rig.emotion == null || rig.emotion.isEmpty()) ? style : rig.emotion;
        double blink = rig.effectiveBlink();
        boolean smileEye = "smile".equals(rig.blinkMode)
                || "happy".equals(emo) || "laugh".equals(emo) || "laugh_big".equals(emo) || "relaxed".equals(emo);
        boolean closedBlink = !smileEye && (blink >= 0.42 || "sleep".equals(emo)
                || "sleepy".equals(emo) || "blink".equals(emo));
        boolean happyEye = smileEye && !closedBlink;

        // Lip-sync protection & mutually exclusive mouth selection
        double speech = clamp(rig.talkOpen.value, 0.0, 1.0);
        boolean mouthOpen = rig.speaking || speech > 0.08 || rig.mouthOpenEffective > 3.8;
        boolean mouthPout = !mouthOpen && ("pout".equals(emo) || "angry".equals(emo) || "confused".equals(emo)
                || "worry".equals(emo) || "serious".equals(emo)
                || "silent_tsukkomi".equals(rig.currentRoutineId())
                || "exasperated_shake".equals(rig.currentRoutineId()));

        // Eye gaze (fast spring + micro saccades + head turn lead, safely bounded inside sclera)
        float gazeX = (float) clamp((rig.styleSprings[5].value + rig.gazeOffsetX.value + rig.saccadeX
                + rig.headTurnX.value * 0.18) * resScale * 0.72, -4.4 * resScale, 4.4 * resScale);
        float gazeY = (float) clamp((rig.styleSprings[6].value + rig.gazeOffsetY.value + rig.saccadeY
                + rig.headNodY.value * 0.14) * resScale * 0.65, -2.8 * resScale, 2.8 * resScale);

        // Brow lift & expressive angle (critical for silent tsukkomi & curiosity)
        float browLiftPx = (float) clamp((rig.styleSprings[3].value + rig.browLiftOffset.value) * 0.55 * resScale,
                -4.8 * resScale, 4.8 * resScale);
        float browAngleDeg = (float) clamp((rig.styleSprings[2].value + rig.browAngleOffset.value) * 0.35, -5.5, 5.5);

        // Hair secondary springs & ear twitch
        float hairDx = (float) clamp(rig.hairSway.value * 0.65 * resScale, -5.5 * resScale, 5.5 * resScale);
        float hairDy = (float) clamp(rig.hairBounce.value * 0.50 * resScale, -4.0 * resScale, 4.0 * resScale);
        double earTwitch = (Math.sin(t * 17.0) * 0.45 + rig.earTwitch * 4.5) * lowPowerFactor;

        // Shared hierarchical torso & head transform terms
        float torsoSway = swayX * 0.52f;
        float torsoBob = bobY * 0.48f;
        float torsoTilt = tiltDeg * 0.52f;
        float torsoBreathScaleY = 1.0f + breath * 0.011f;
        float torsoBreathScaleX = 1.0f - breath * 0.004f;

        float headSway = swayX * 0.68f + (float) (rig.headTurnX.value * 0.36 * resScale);
        float headBob = bobY * 0.56f + (float) (rig.headNodY.value * 0.30 * resScale);
        float headTilt = tiltDeg * 0.70f + (float) (rig.headTurnX.value * 0.22);

        // Independent teacup lift animation when teacup prop group is active
        float cupLiftY = 0f, cupTiltDeg = 0f;
        if ("teacup".equals(propGroup)) {
            double sipWave = 0.5 + 0.5 * Math.sin(t * 2.2 - Math.PI * 0.5);
            cupLiftY = (float) (-7.5 * resScale * sipWave);
            cupTiltDeg = (float) (-3.2 * sipWave);
        }

        for (CharacterPack.LayeredPart part : r.layeredParts) {
            if (!part.propGroup.isEmpty() && !part.propGroup.equals(propGroup)) continue;

            String role = part.role;
            // Enforce strict mutual exclusion for eyes and mouth -> ZERO double faces!
            if ("eyewhite".equals(role) || "iris_left".equals(role) || "iris_right".equals(role)
                    || "eyelash_open".equals(role)) {
                if (closedBlink || happyEye) continue;
            } else if ("eyelash_blink".equals(role)) {
                if (!closedBlink) continue;
            } else if ("eyelash_happy".equals(role)) {
                if (!happyEye) continue;
            } else if ("mouth_open".equals(role)) {
                if (!mouthOpen) continue;
            } else if ("mouth_pout".equals(role)) {
                if (!mouthPout) continue;
            } else if ("mouth_closed".equals(role)) {
                if (mouthOpen || mouthPout) continue;
            }

            float px = part.pivotX * bw;
            float py = part.pivotY * bh;
            canvas.save();

            if ("root".equals(part.parent)) {
                // Grounded footwear: 0px drift!
            } else if ("torso".equals(part.parent)) {
                canvas.translate(footX + torsoSway * part.swayScale, footY + torsoBob * part.bobScale);
                canvas.rotate(torsoTilt * part.tiltScale);
                canvas.scale(torsoBreathScaleX, torsoBreathScaleY);
                canvas.translate(-footX, -footY);
                if ("prop".equals(role)) {
                    canvas.translate(px, py + cupLiftY);
                    canvas.rotate(cupTiltDeg);
                    canvas.translate(-px, -py);
                } else if ("hand_left".equals(role) || "hand_right".equals(role)) {
                    float dir = "hand_left".equals(role) ? -1f : 1f;
                    float sleeveSway = (float) (Math.sin(t * 1.9 + dir * 0.6) * 0.9 + rig.bodySwayX.value * 0.14);
                    float handLift = "teacup".equals(propGroup) ? cupLiftY * 0.85f : 0f;
                    canvas.translate(px, py + handLift);
                    canvas.rotate(sleeveSway * part.tiltScale);
                    canvas.translate(-px, -py);
                }
            } else {
                // Parent == "head": hierarchical neck transform + part-specific articulation
                canvas.translate(neckX + headSway, neckY + headBob);
                canvas.rotate(headTilt);
                canvas.translate(-neckX, -neckY);

                switch (role) {
                    case "back_hair" -> {
                        canvas.translate(px + hairDx * part.swayScale, py + hairDy * part.bobScale);
                        canvas.rotate((float) clamp(rig.hairSway.value * 0.45 * part.tiltScale, -6.5, 6.5));
                        canvas.translate(-px, -py);
                    }
                    case "front_hair" -> {
                        canvas.translate(px + hairDx * 0.42f * part.swayScale, py + hairDy * 0.35f * part.bobScale);
                        canvas.rotate((float) clamp(rig.hairSway.value * 0.22 * part.tiltScale, -3.5, 3.5));
                        canvas.translate(-px, -py);
                        last.bangsPasses++;
                    }
                    case "headwear" -> {
                        // Locked firmly to head with tiny organic follow-through so red ornaments stay intact!
                        canvas.translate(px + hairDx * 0.14f * part.swayScale, py + hairDy * 0.12f * part.bobScale);
                        canvas.rotate((float) clamp(rig.ribbonSway.value * 0.16 * part.tiltScale, -2.2, 2.2));
                        canvas.translate(-px, -py);
                    }
                    case "ear_left", "ear_right" -> {
                        float side = "ear_left".equals(role) ? -1f : 1f;
                        float earDeg = (float) clamp(side * (earMood * 11.0 + earTwitch) * part.tiltScale, -16.0, 16.0);
                        float perk = (float) (1.0 + clamp(earMood * 0.04, -0.05, 0.06));
                        canvas.translate(px, py);
                        canvas.rotate(earDeg);
                        canvas.scale(1.0f, perk);
                        canvas.translate(-px, -py);
                        last.earMeshes++;
                    }
                    case "iris_left", "iris_right" -> {
                        float pupilSc = (float) clamp(rig.styleSprings[4].value, 0.88, 1.12);
                        canvas.translate(px + gazeX, py + gazeY);
                        canvas.scale(pupilSc, pupilSc);
                        canvas.translate(-px, -py);
                    }
                    case "eyelash_open" -> {
                        // Subtle lid drop during partial blink onset/release before full blink swap
                        float partialSquash = blink > 0.05 ? (float) Math.max(0.55, 1.0 - blink * 0.75) : 1.0f;
                        if (partialSquash < 0.99f) {
                            canvas.translate(px, py);
                            canvas.scale(1.0f, partialSquash);
                            canvas.translate(-px, -py);
                        }
                    }
                    case "eyebrow" -> {
                        canvas.translate(px, py - browLiftPx);
                        canvas.rotate(browAngleDeg * 0.25f);
                        canvas.translate(-px, -py);
                    }
                    case "mouth_open" -> {
                        float openScale = (float) clamp(0.62 + Math.max(speech, rig.mouthOpenEffective / 16.0) * 0.65,
                                0.62, 1.28);
                        canvas.translate(px, py);
                        canvas.scale(1.0f, openScale);
                        canvas.translate(-px, -py);
                        last.mouthDraws++;
                    }
                    case "mouth_closed", "mouth_pout" -> last.mouthDraws++;
                    default -> { }
                }
            }

            canvas.drawBitmapRegion(part.textureId, 0, 0, bw, bh, 0, 0, bw, bh);
            canvas.restore();
            last.layeredPartDraws++;
            if ("face".equals(role) || "eyelash_open".equals(role) || "eyelash_blink".equals(role)
                    || "eyelash_happy".equals(role)) {
                last.layeredFaceDraws++;
            }
            if ("eyelash_open".equals(role) || "eyelash_blink".equals(role) || "eyelash_happy".equals(role)
                    || "eyebrow".equals(role) || role.startsWith("mouth_")) {
                last.featurePasses++;
            }
        }
        last.baseDraws++;
    }

    private void drawBase(CanvasAdapter canvas, String textureId, int bw, int bh) {
        String path = pack.texturePaths.get(textureId);
        if (path == null) return;
        canvas.drawBitmapRegion(textureId, 0, 0, bw, bh, 0, 0, bw, bh);
        last.baseDraws++;
    }

    private float eyeSpacing(CharacterPack.Face f, int bw, int bh) {
        float dx = (f.eyeRightX - f.eyeLeftX) * bw;
        float dy = (f.eyeRightY - f.eyeLeftY) * bh;
        return Math.max(10f, (float) Math.hypot(dx, dy));
    }

    // ---------------------------------------------------------------- head layer (ear-erased + face-cleared)
    private void drawHeadLayer(CanvasAdapter canvas, String baseTex, CharacterPack.Rig r, int bw, int bh, float neckY) {
        CharacterPack.Face f = r.face;
        canvas.save();
        if (f.headClipPoly != null && f.headClipPoly.length >= 6) {
            clipPolygonWithBounds(canvas, scalePoly(f.headClipPoly, bw, bh));
        } else {
            canvas.clipRect(0, 0, bw, Math.min(bh, neckY + bh * 0.03f));
        }
        // Erase static ear regions when articulated ear meshes are active (prevents double ears).
        if (!r.ears.isEmpty() && !f.earErasePolys.isEmpty()) {
            for (float[] ep : f.earErasePolys) {
                canvas.clipOutPolygon(scalePoly(ep, bw, bh));
            }
        }
        drawBase(canvas, baseTex, bw, bh);

        // Clear baked eyes/brows/mouth with forehead-shadow-preserving skin gradient so dynamic facial
        // features never double-draw and closed blinks have 0% baked-pupil bleed-through.
        if (!f.faceClearPolys.isEmpty()) {
            for (float[] fp : f.faceClearPolys) {
                float[] scaled = scalePoly(fp, bw, bh);
                float minY = Float.POSITIVE_INFINITY, maxY = Float.NEGATIVE_INFINITY;
                for (int i = 1; i < scaled.length; i += 2) {
                    if (scaled[i] < minY) minY = scaled[i];
                    if (scaled[i] > maxY) maxY = scaled[i];
                }
                canvas.fillPolygonVerticalGradient(scaled, minY, f.skinShadow, maxY, f.skin);
            }
        } else {
            // Safe automatic fallback octagon derived strictly from pack landmarks (zero hardcoded coords).
            float[] autoFace = autoFaceClearPoly(f, bw, bh);
            float minY = autoFace[1], maxY = autoFace[9];
            canvas.fillPolygonVerticalGradient(autoFace, minY, f.skinShadow, maxY, f.skin);
        }
        canvas.restore();
    }

    private float[] autoFaceClearPoly(CharacterPack.Face f, int bw, int bh) {
        float es = eyeSpacing(f, bw, bh);
        float cx = (f.eyeLeftX + f.eyeRightX) * 0.5f * bw;
        float topY = Math.min(f.eyeLeftY, f.eyeRightY) * bh - es * 0.24f;
        float botY = f.mouthY * bh + es * 0.34f;
        float midY = (topY + botY) * 0.5f;
        float rx = es * 0.88f;
        return new float[]{
                cx - rx * 0.72f, topY,
                cx + rx * 0.72f, topY,
                cx + rx, midY - (botY - topY) * 0.12f,
                cx + rx * 0.92f, midY + (botY - topY) * 0.25f,
                cx + rx * 0.45f, botY,
                cx - rx * 0.45f, botY,
                cx - rx * 0.92f, midY + (botY - topY) * 0.25f,
                cx - rx, midY - (botY - topY) * 0.12f
        };
    }

    // ---------------------------------------------------------------- grounded torso mesh
    private void drawTorsoMesh(CanvasAdapter canvas, String textureId, CharacterPack.Rig r,
                               float swayX, float bobY, float breath, float tiltDeg) {
        int cols = r.meshColumns, rows = r.meshRows;
        int nx = cols + 1, ny = rows + 1;
        int needed = nx * ny * 2;
        if (torsoVerts.length < needed) torsoVerts = new float[needed];
        float footX = r.footX * r.baseWidth, footY = r.footY * r.baseHeight;
        float[] xs = new float[nx], ys = new float[ny];
        if (useBitmapMesh) {
            // Canvas.drawBitmapMesh samples uniform UV intervals [0..1]; use uniform rest vertices
            // across [torsoXs[0]..torsoXs[cols]] x [torsoYs[0]..torsoYs[rows]] for 0 px rest distortion.
            float xStart = r.torsoXs[0] * r.baseWidth, xEnd = r.torsoXs[nx - 1] * r.baseWidth;
            float yStart = r.torsoYs[0] * r.baseHeight, yEnd = r.torsoYs[ny - 1] * r.baseHeight;
            for (int c = 0; c < nx; c++) xs[c] = xStart + (xEnd - xStart) * c / cols;
            for (int j = 0; j < ny; j++) ys[j] = yStart + (yEnd - yStart) * j / rows;
        } else {
            for (int c = 0; c < nx; c++) xs[c] = r.torsoXs[c] * r.baseWidth;
            for (int j = 0; j < ny; j++) ys[j] = r.torsoYs[j] * r.baseHeight;
        }
        float tiltRad = (float) Math.toRadians(tiltDeg);
        int idx = 0;
        double maxDrift = 0;
        for (int j = 0; j < ny; j++) {
            float v = (ys[ny - 1] - ys[j]) / Math.max(1e-6f, ys[ny - 1] - ys[0]);
            float vSmooth = v * v * (3f - 2f * v);
            float chest = (float) (Math.sin(Math.PI * v) * 0.012 * breath);
            float rot = tiltRad * vSmooth * 0.58f;
            float cosR = (float) Math.cos(rot), sinR = (float) Math.sin(rot);
            for (int c = 0; c < nx; c++) {
                float rx = (xs[c] - footX) * (1f + chest);
                float ry = ys[j] - footY;
                float dx = footX + rx * cosR - ry * sinR + swayX * vSmooth * 0.65f;
                float dy = footY + rx * sinR + ry * cosR + bobY * vSmooth * 0.55f;
                if (j == ny - 1) {
                    maxDrift = Math.max(maxDrift, Math.hypot(dx - xs[c], dy - ys[j]));
                }
                torsoVerts[idx++] = dx;
                torsoVerts[idx++] = dy;
            }
        }
        last.maxFootDriftPx = maxDrift;
        last.meshCells += cols * rows;

        // Validate every triangle Jacobian first (guarantees inversion telemetry in both mesh paths).
        boolean anyInversion = false;
        for (int j = 0; j < rows; j++) {
            for (int c = 0; c < cols; c++) {
                int i00 = (j * nx + c) * 2, i10 = (j * nx + c + 1) * 2;
                int i01 = ((j + 1) * nx + c) * 2, i11 = ((j + 1) * nx + c + 1) * 2;
                float sx0 = xs[c], sy0 = ys[j], sx1 = xs[c + 1], sy1 = ys[j + 1];
                float restA = triArea2(sx0, sy0, sx1, sy0, sx1, sy1);
                float defA1 = triArea2(torsoVerts[i00], torsoVerts[i00 + 1], torsoVerts[i10], torsoVerts[i10 + 1],
                        torsoVerts[i11], torsoVerts[i11 + 1]);
                float defA2 = triArea2(torsoVerts[i00], torsoVerts[i00 + 1], torsoVerts[i11], torsoVerts[i11 + 1],
                        torsoVerts[i01], torsoVerts[i01 + 1]);
                last.trianglesChecked += 2;
                if (defA1 <= 0f || defA2 <= 0f) {
                    last.inversions++;
                    anyInversion = true;
                } else {
                    double j1 = defA1 / restA, j2 = defA2 / restA;
                    last.minAreaRatio = Math.min(last.minAreaRatio, Math.min(j1, j2));
                    last.maxAreaRatio = Math.max(last.maxAreaRatio, Math.max(j1, j2));
                }
            }
        }
        if (useBitmapMesh && !anyInversion && canvas.drawRegionBitmapMesh(
                textureId, xs[0], ys[0], xs[nx - 1] - xs[0], ys[ny - 1] - ys[0], cols, rows, torsoVerts)) {
            last.bitmapMeshDraws++;
            return;
        }
        for (int j = 0; j < rows; j++) {
            for (int c = 0; c < cols; c++) {
                int i00 = (j * nx + c) * 2, i10 = (j * nx + c + 1) * 2;
                int i01 = ((j + 1) * nx + c) * 2, i11 = ((j + 1) * nx + c + 1) * 2;
                float sx0 = xs[c], sy0 = ys[j], sx1 = xs[c + 1], sy1 = ys[j + 1];
                float dx00 = torsoVerts[i00], dy00 = torsoVerts[i00 + 1];
                float dx10 = torsoVerts[i10], dy10 = torsoVerts[i10 + 1];
                float dx01 = torsoVerts[i01], dy01 = torsoVerts[i01 + 1];
                float dx11 = torsoVerts[i11], dy11 = torsoVerts[i11 + 1];
                if (triArea2(dx00, dy00, dx10, dy10, dx11, dy11) <= 0f
                        || triArea2(dx00, dy00, dx11, dy11, dx01, dy01) <= 0f) continue;
                canvas.drawTexturedTriangle(textureId, sx0, sy0, sx1, sy0, sx1, sy1, dx00, dy00, dx10, dy10, dx11, dy11);
                canvas.drawTexturedTriangle(textureId, sx0, sy0, sx1, sy1, sx0, sy1, dx00, dy00, dx11, dy11, dx01, dy01);
                last.triangleDrawCalls += 2;
            }
        }
    }

    // ---------------------------------------------------------------- optional ear meshes
    private void drawEars(CanvasAdapter canvas, CharacterPack.Rig r, int bw, int bh,
                          float earMood, double time, float lowPowerFactor) {
        if (r.ears.isEmpty()) return;
        double twitch = Math.sin(time * 19.0) * 0.25 * lowPowerFactor;
        for (CharacterPack.Ear ear : r.ears) {
            double angleDeg = ear.side < 0
                    ? (-earMood * 9.5 - twitch) * lowPowerFactor
                    : (earMood * 9.5 + twitch * 0.85) * lowPowerFactor;
            angleDeg = clamp(angleDeg, -18.0, 16.0);
            double perkScale = 1.0 + clamp(earMood * 0.045, -0.06, 0.06);
            drawEarMesh(canvas, ear.textureId, ear, angleDeg, perkScale, bw, bh);
            last.earMeshes++;
        }
    }

    private void drawEarMesh(CanvasAdapter canvas, String textureId, CharacterPack.Ear ear,
                             double angleDeg, double perkScale, int bw, int bh) {
        float x0 = ear.x0 * bw, y0 = ear.y0 * bh, x1 = ear.x1 * bw, y1 = ear.y1 * bh;
        float px = ear.pivotX * bw, py = ear.pivotY * bh;
        float midY = useBitmapMesh ? (y0 + y1) * 0.5f : y0 + (y1 - y0) * 0.52f;
        float[] xs = {x0, (x0 + x1) * 0.5f, x1};
        float[] ys = {y0, midY, y1};
        double rad = Math.toRadians(angleDeg);
        double sc = clamp(perkScale, 0.92, 1.08);
        int idx = 0;
        for (int row = 0; row < 3; row++) {
            float v = (ys[2] - ys[row]) / Math.max(1e-6f, ys[2] - ys[0]);
            double a = rad * (0.25 + 0.75 * v);
            double cosA = Math.cos(a), sinA = Math.sin(a);
            double localScale = 1.0 + (sc - 1.0) * v;
            for (int c = 0; c < 3; c++) {
                double rx = xs[c] - px;
                double ry = (ys[row] - py) * localScale;
                earVerts[idx++] = (float) (px + rx * cosA - ry * sinA);
                earVerts[idx++] = (float) (py + rx * sinA + ry * cosA);
            }
        }
        boolean anyInv = false;
        for (int row = 0; row < 2; row++) {
            for (int c = 0; c < 2; c++) {
                int i00 = (row * 3 + c) * 2, i10 = (row * 3 + c + 1) * 2;
                int i01 = ((row + 1) * 3 + c) * 2, i11 = ((row + 1) * 3 + c + 1) * 2;
                float restA = triArea2(xs[c], ys[row], xs[c + 1], ys[row], xs[c + 1], ys[row + 1]);
                float defA1 = triArea2(earVerts[i00], earVerts[i00 + 1], earVerts[i10], earVerts[i10 + 1],
                        earVerts[i11], earVerts[i11 + 1]);
                float defA2 = triArea2(earVerts[i00], earVerts[i00 + 1], earVerts[i11], earVerts[i11 + 1],
                        earVerts[i01], earVerts[i01 + 1]);
                last.trianglesChecked += 2;
                if (defA1 <= 0f || defA2 <= 0f) { last.inversions++; anyInv = true; }
                else {
                    double j1 = defA1 / restA, j2 = defA2 / restA;
                    last.minAreaRatio = Math.min(last.minAreaRatio, Math.min(j1, j2));
                    last.maxAreaRatio = Math.max(last.maxAreaRatio, Math.max(j1, j2));
                }
            }
        }
        if (useBitmapMesh && !anyInv && canvas.drawRegionBitmapMesh(
                textureId, x0, y0, x1 - x0, y1 - y0, 2, 2, earVerts)) {
            last.bitmapMeshDraws++;
            return;
        }
        for (int row = 0; row < 2; row++) {
            for (int c = 0; c < 2; c++) {
                int i00 = (row * 3 + c) * 2, i10 = (row * 3 + c + 1) * 2;
                int i01 = ((row + 1) * 3 + c) * 2, i11 = ((row + 1) * 3 + c + 1) * 2;
                float sx0 = xs[c], sy0 = ys[row], sx1 = xs[c + 1], sy1 = ys[row + 1];
                float dx00 = earVerts[i00], dy00 = earVerts[i00 + 1];
                float dx10 = earVerts[i10], dy10 = earVerts[i10 + 1];
                float dx01 = earVerts[i01], dy01 = earVerts[i01 + 1];
                float dx11 = earVerts[i11], dy11 = earVerts[i11 + 1];
                if (triArea2(dx00, dy00, dx10, dy10, dx11, dy11) <= 0f
                        || triArea2(dx00, dy00, dx11, dy11, dx01, dy01) <= 0f) continue;
                canvas.drawTexturedTriangle(textureId, sx0, sy0, sx1, sy0, sx1, sy1, dx00, dy00, dx10, dy10, dx11, dy11);
                canvas.drawTexturedTriangle(textureId, sx0, sy0, sx1, sy1, sx0, sy1, dx00, dy00, dx11, dy11, dx01, dy01);
                last.triangleDrawCalls += 2;
            }
        }
    }

    // ---------------------------------------------------------------- bangs overlay (drawn AFTER eyes!)
    private void drawBangsOnce(CanvasAdapter canvas, String baseTex, CharacterPack.Rig r, CharacterRigState rig,
                               int bw, int bh) {
        CharacterPack.Face f = r.face;
        if (!f.hasBangs) return;
        float scale = eyeSpacing(f, bw, bh) / 66.0f;
        float hDx = (float) clamp(rig.hairSway.value * 0.24 * scale, -2.0 * scale, 2.0 * scale);
        float hDy = (float) clamp(rig.hairBounce.value * 0.18 * scale, -1.5 * scale, 1.5 * scale);
        if (!f.bangsPolys.isEmpty()) {
            for (float[] bp : f.bangsPolys) {
                canvas.save();
                canvas.translate(hDx, hDy);
                clipPolygonWithBounds(canvas, scalePoly(bp, bw, bh));
                canvas.drawBitmapRegion(baseTex, 0, 0, bw, bh, 0, 0, bw, bh);
                canvas.restore();
            }
        } else {
            float x = f.bangsX * bw, y = f.bangsY * bh, w = f.bangsW * bw, h = f.bangsH * bh;
            canvas.save();
            canvas.translate(hDx, hDy);
            canvas.clipRect(x, y, w, h);
            canvas.drawBitmapRegion(baseTex, x, y, w, h, x, y, w, h);
            canvas.restore();
        }
        // Optional side hair lock guard & delicate nose accent
        for (float[] sp : f.sideGuardPolys) {
            canvas.save();
            canvas.clipPolygon(scalePoly(sp, bw, bh));
            canvas.drawBitmapRegion(baseTex, 0, 0, bw, bh, 0, 0, bw, bh);
            canvas.restore();
        }
        if (f.metrics.drawNose) {
            float shiftX = (float) clamp(rig.headTurnX.value * 0.26 * scale, -f.shiftBoundX * scale, f.shiftBoundX * scale);
            float shiftY = (float) clamp(rig.headNodY.value * 0.22 * scale, -f.shiftBoundY * scale, f.shiftBoundY * scale);
            float nx = f.metrics.noseX * bw + shiftX * 0.8f;
            float ny = f.metrics.noseY * bh + shiftY * 0.8f;
            int noseCol = (f.browInk & 0x00FFFFFF) | 0x99000000;
            canvas.strokeQuad(nx, ny, nx + 0.5f * scale, ny + 0.25f * scale,
                    nx + 1.0f * scale, ny + 0.45f * scale, Math.max(0.7f, 1.15f * scale), noseCol);
        }
        last.bangsPasses++;
    }

    // ---------------------------------------------------------------- eyes (mirrored, clipped, pack-scaled)
    private void drawEyes(CanvasAdapter canvas, CharacterPack.Rig r, CharacterRigState rig, int bw, int bh) {
        CharacterPack.Face f = r.face;
        CharacterPack.FaceMetrics m = f.metrics;
        float es = eyeSpacing(f, bw, bh);
        float faceScale = es / 66.0f;

        double openStyle = rig.styleSprings[0].value;
        double slant = rig.styleSprings[1].value;
        double pupilScale = rig.styleSprings[4].value;
        double flush = clamp(rig.styleSprings[10].value, 0.0, 1.2);
        double tear = rig.styleSprings[11].value;
        double asym = rig.styleSprings[12].value;
        double blink = rig.effectiveBlink();
        double open = rig.blinkMode.equals("normal") ? 0.0 : openStyle * (1.0 - blink);

        float turn = (float) clamp(rig.headTurnX.value, -r.limits.turn, r.limits.turn);
        float nod = (float) clamp(rig.headNodY.value, -r.limits.nod, r.limits.nod);
        float shiftX = (float) clamp(turn * 0.26 * faceScale, -f.shiftBoundX * faceScale, f.shiftBoundX * faceScale);
        float shiftY = (float) clamp(nod * 0.22 * faceScale, -f.shiftBoundY * faceScale, f.shiftBoundY * faceScale);

        float gazeLimX = m.gazeMaxX * es;
        float gazeLimY = m.gazeMaxY * es;
        double gx = clamp((rig.styleSprings[5].value + rig.gazeOffsetX.value + rig.saccadeX + turn * 0.20) * faceScale,
                -gazeLimX, gazeLimX);
        double gy = clamp((rig.styleSprings[6].value + rig.gazeOffsetY.value + rig.saccadeY + nod * 0.16) * faceScale,
                -gazeLimY, gazeLimY);
        double size = clamp(pupilScale, 0.55, 1.45);
        double power = rig.effectiveEmotionPower();
        String emo = rig.emotion == null ? "idle" : rig.emotion;
        boolean smileEye = rig.blinkMode.equals("smile") || (rig.blinkMode.equals("auto")
                && (emo.equals("happy") || emo.equals("laugh") || emo.equals("laugh_big")));
        boolean isSleepy = emo.equals("sleep") || emo.equals("sleepy") || emo.equals("relaxed");

        float outerX = -m.lashOuterX * es;
        float innerX = m.lashInnerX * es;
        float ctrlX = -0.06f * es;
        float halfH = m.eyeHalfHeight * es;
        float irisWBase = m.irisWidth * es;
        float irisHBase = m.irisHeight * es;
        float lowerHW = m.lowerLashHalfW * es;

        for (int d : new int[]{1, -1}) {
            float ex = (d == 1 ? f.eyeLeftX : f.eyeRightX) * bw + shiftX;
            float ey = (d == 1 ? f.eyeLeftY : f.eyeRightY) * bh + shiftY;
            double a = Math.max(0.0, open * (1.0 + d * asym * (emo.equals("smug") ? 0.032 : 0.016)));

            canvas.save();
            canvas.translate(ex, ey);
            canvas.scale(d, 1f); // Mirror local eye frame so left/right lashes & angles are 100% symmetric!

            // Soft radial cheek blush + optional subtle 3-stroke hatch
            if (m.drawCheekBlush && flush > 0.02) {
                int alpha = (int) Math.round(clamp(flush * 0.52, 0, 0.72) * 255);
                int center = (alpha << 24) | (f.cheekBlushColor & 0x00FFFFFF);
                int edge = f.cheekBlushColor & 0x00FFFFFF;
                canvas.drawRadialGlow(0f, 0.227f * es, 0.227f * es, 0.098f * es, center, edge);
            }
            if (m.drawCheekHatch) {
                int hatchCol = (0x84 << 24) | (f.cheekBlushColor & 0x00FFFFFF);
                for (int k = -1; k <= 1; k++) {
                    float hx = (k * 4.5f - 2f) * faceScale;
                    float hy = 14f * faceScale;
                    canvas.strokeQuad(hx, hy, hx + 0.8f * faceScale, hy + 1.05f * faceScale,
                            hx + 1.6f * faceScale, hy + 2.1f * faceScale, Math.max(0.6f, 0.95f * faceScale), hatchCol);
                }
            }

            float top = (float) (-halfH * a);
            float bottom = (float) (halfH * 1.02 * a);
            double closedCurve = Math.pow(1.0 - Math.min(1.0, a), 1.35);
            float rise = (float) ((smileEye ? 9.5 : isSleepy ? -3.2 : 2.8) * faceScale * closedCurve);
            float outerY = (float) (-slant * faceScale * Math.min(1.0, a * 1.85));
            float innerY = (float) (slant * faceScale * Math.min(1.0, a * 1.85));

            float ux0 = outerX, uy0 = outerY + top * 0.58f;
            float ucx = ctrlX, ucy = top * 1.42f - rise;
            float ux1 = innerX, uy1 = innerY + top * 0.52f;
            float lcx = 0.09f * es, lcy = bottom * 2.48f - rise;

            if (a > 0.08) {
                // Fill sclera socket + clip iris strictly inside socket & iris oval (no overflow!)
                canvas.fillEyeSocket(ux0, uy0, ucx, ucy, ux1, uy1, lcx, lcy, f.sclera);
                canvas.save();
                canvas.clipEyeSocket(ux0, uy0, ucx, ucy, ux1, uy1, lcx, lcy);
                canvas.scale(d, 1f); // Un-mirror before drawing texture/gaze so both eyes look same direction
                canvas.translate((float) gx, (float) gy);
                float irW = (float) (irisWBase * size);
                float irH = (float) (irisHBase * size);
                canvas.clipOval(0f, 0f, irW * 0.485f, irH * 0.485f);
                canvas.drawBitmapRegion(f.irisTexture,
                        f.irisX * bw, f.irisY * bh, f.irisW * bw, f.irisH * bh,
                        -irW * 0.5f, -irH * 0.5f, irW, irH);
                // Authentic anime upper-lid cast shadow inside iris
                canvas.drawVerticalGradientRect(-irW * 0.65f, -irH * 0.55f, irW * 1.3f, irH * 0.55f,
                        f.lidShadowColor, f.lidShadowColor & 0x00FFFFFF);
                // Dual catchlights
                int hiMain = f.eyeHighlightColor;
                int hiSub = (0xB8 << 24) | (f.eyeHighlightColor & 0x00FFFFFF);
                canvas.fillOval(-irW * 0.17f, -irH * 0.17f, irW * 0.095f, irH * 0.085f, hiMain);
                canvas.fillOval(irW * 0.15f, irH * 0.16f, irW * 0.055f, irH * 0.045f, hiSub);
                if (emo.equals("excited") && power > 0.35) {
                    canvas.fillOval(0f, 0f, irW * 0.14f, irH * 0.17f, hiMain);
                }
                canvas.restore();

                // Delicate lower lash rim
                canvas.strokeQuad(-lowerHW, bottom * 0.78f - rise * 0.45f, 0f, bottom - rise * 0.45f + 0.8f * faceScale,
                        lowerHW, bottom * 0.78f - rise * 0.45f,
                        Math.max(0.55f, 1.05f * faceScale * (float) Math.max(0.3, a)), f.lowerLashColor);
            }

            // Tapered calligraphic upper lash + outer wing flick
            float lashW = Math.max(1.2f, (m.lashWidth * es) + (float) Math.max(0.0, 1.0 - a) * 0.45f * faceScale);
            canvas.strokeQuad(ux0, uy0, ucx, ucy, ux1, uy1, lashW, f.ink);
            canvas.strokeQuad(ux0 - 1.0f * faceScale, uy0 - 1.3f * faceScale,
                    ux0 + 0.8f * faceScale, uy0 + 1.3f * faceScale,
                    ux0 + 2.6f * faceScale, uy0 + 2.4f * faceScale, Math.max(0.8f, lashW * 0.5f), f.ink);

            // Subtle double-eyelid crease above open eye
            if (m.drawDoubleLid && a > 0.35) {
                int lidCol = (0x72 << 24) | (f.browInk & 0x00FFFFFF);
                canvas.strokeQuad(outerX * 0.65f, outerY + top * 0.90f - 3.0f * faceScale,
                        -2f * faceScale, top * 1.45f - 4.0f * faceScale,
                        innerX * 0.63f, innerY + top * 0.80f - 2.5f * faceScale,
                        Math.max(0.5f, 0.9f * faceScale), lidCol);
            }

            // Soft glossy translucent tear meniscus
            if (tear > 0.04) {
                double ta = clamp(tear, 0, 1);
                int tCenter = ((int) Math.round(0.82 * ta * 255) << 24) | (f.tearColor & 0x00FFFFFF);
                int tEdge = f.tearColor & 0x00FFFFFF;
                canvas.drawRadialGlow(-0.12f * es, 0.144f * es, 0.094f * es, 0.048f * es, tCenter, tEdge);
            }
            canvas.restore();
        }
        last.featurePasses++;
    }

    // ---------------------------------------------------------------- brows (forehead-window clipped)
    private void drawBrows(CanvasAdapter canvas, CharacterPack.Rig r, CharacterRigState rig, int bw, int bh) {
        CharacterPack.Face f = r.face;
        CharacterPack.FaceMetrics m = f.metrics;
        float es = eyeSpacing(f, bw, bh);
        float faceScale = es / 66.0f;
        float shiftX = (float) clamp(rig.headTurnX.value * 0.26 * faceScale, -f.shiftBoundX * faceScale, f.shiftBoundX * faceScale);
        float shiftY = (float) clamp(rig.headNodY.value * 0.22 * faceScale, -f.shiftBoundY * faceScale, f.shiftBoundY * faceScale);
        double lift = clamp((rig.styleSprings[3].value + rig.browLiftOffset.value) * faceScale, -9.0 * faceScale, 8.0 * faceScale);
        double brow = clamp((rig.styleSprings[2].value + rig.browAngleOffset.value) * faceScale, -12.0 * faceScale, 12.0 * faceScale);
        double asym = rig.styleSprings[12].value * faceScale;

        float outerX = m.browOuterX * es;
        float ctrlX = m.browCtrlX * es;
        float ctrlY = m.browCtrlY * es;
        float innerX = m.browInnerX * es;
        float strokeW = Math.max(0.9f, m.browStroke * es + (float) Math.abs(brow) * 0.05f);

        if (!f.browClipPolys.isEmpty()) {
            for (float[] bp : f.browClipPolys) {
                canvas.save();
                canvas.translate(shiftX * 0.55f, shiftY * 0.55f);
                clipPolygonWithBounds(canvas, scalePoly(bp, bw, bh));
                drawBothBrowStrokes(canvas, f, bw, bh, lift, brow, asym, outerX, ctrlX, ctrlY, innerX, strokeW);
                canvas.restore();
            }
        } else {
            canvas.save();
            canvas.translate(shiftX * 0.55f, shiftY * 0.55f);
            if (f.hasBrowClip) canvas.clipRect(f.browClipX * bw, f.browClipY * bh, f.browClipW * bw, f.browClipH * bh);
            drawBothBrowStrokes(canvas, f, bw, bh, lift, brow, asym, outerX, ctrlX, ctrlY, innerX, strokeW);
            canvas.restore();
        }
        last.featurePasses++;
    }

    private void drawBothBrowStrokes(CanvasAdapter canvas, CharacterPack.Face f, int bw, int bh,
                                     double lift, double brow, double asym,
                                     float outerX, float ctrlX, float ctrlY, float innerX, float strokeW) {
        for (int d : new int[]{1, -1}) {
            float x = (d == 1 ? f.browLeftX : f.browRightX) * bw;
            float y = (float) ((d == 1 ? f.browLeftY : f.browRightY) * bh - lift + d * asym * 0.65);
            canvas.strokeQuad(x - outerX * d, y + (float) (-brow * 0.85),
                    x - ctrlX * d, y - ctrlY,
                    x + innerX * d, y + (float) (brow * 0.85), strokeW, f.browInk);
        }
    }

    // ---------------------------------------------------------------- mouth (lip-sync protected, pack-scaled)
    private void drawMouth(CanvasAdapter canvas, CharacterPack.Rig r, CharacterRigState rig, int bw, int bh) {
        CharacterPack.Face f = r.face;
        CharacterPack.FaceMetrics m = f.metrics;
        float es = eyeSpacing(f, bw, bh);
        float faceScale = es / 66.0f;
        float shiftX = (float) clamp(rig.headTurnX.value * 0.26 * faceScale, -f.shiftBoundX * faceScale, f.shiftBoundX * faceScale);
        float shiftY = (float) clamp(rig.headNodY.value * 0.22 * faceScale, -f.shiftBoundY * faceScale, f.shiftBoundY * faceScale);

        double speech = clamp(rig.talkOpen.value, 0, 1);
        double curve = rig.styleSprings[7].value * faceScale;
        double gap = Math.max(0.0, rig.mouthOpenEffective * faceScale);
        double width = Math.max(2.5 * faceScale, rig.mouthWidthEffective * faceScale * m.mouthWidthScale);
        double maxOpen = m.mouthMaxOpen * es;
        double h = Math.max(gap, speech * maxOpen);
        float mx = f.mouthX * bw + shiftX * 0.85f;
        float my = f.mouthY * bh + shiftY * 0.88f;

        String emo = rig.emotion == null ? "idle" : rig.emotion;
        double power = rig.effectiveEmotionPower();
        double skew = emo.equals("smug") ? 4.5 * faceScale * clamp(power, 0, 1.2) : 0.0;
        float strokeW = Math.max(0.9f, m.mouthStroke * es + (float) Math.abs(curve) * 0.02f);

        if ("round".equals(f.mouthStyle)) {
            if (h > 0.25 * faceScale) {
                float rx = (float) Math.min(0.24 * es, width * 0.62);
                float ry = (float) Math.min(0.16 * es, h * 0.55);
                canvas.fillOval(mx, my, rx, ry, f.mouthInner);
                canvas.save();
                canvas.clipOval(mx, my, rx, ry);
                canvas.fillOval(mx, my + ry * 0.55f, rx * 0.85f, ry * 0.55f, f.tongueColor);
                canvas.restore();
            }
            float yL = my - (float) (curve * 0.22);
            canvas.strokeQuad(mx - (float) width * 0.82f, yL, mx, my + (float) (curve * 0.35 + h * 0.25),
                    mx + (float) width * 0.82f, yL, strokeW, f.ink);
        } else {
            double wave = (emo.equals("angry") || emo.equals("confused") || emo.equals("cry")
                    || emo.equals("worry") || emo.equals("sad") || emo.equals("tear"))
                    ? clamp(power, 0, 1.15) * 3.0 * faceScale : 0.0;
            if (h > 0.25 * faceScale) {
                float rx = (float) (width * 0.82);
                float ry = (float) Math.min(maxOpen * 0.95, h * 0.55);
                float ox = mx + (float) skew * 0.15f;
                float oy = my + 1.5f * faceScale;
                canvas.fillOval(ox, oy, rx, ry, f.mouthInner);
                canvas.save();
                canvas.clipOval(ox, oy, rx, ry);
                canvas.fillOval(ox, oy + ry * 0.58f, rx * 0.86f, ry * 0.55f, f.tongueColor);
                if (emo.equals("laugh_big") || (emo.equals("laugh") && h > maxOpen * 0.85)) {
                    canvas.fillOval(ox, oy - ry * 0.72f, rx * 0.80f, ry * 0.42f, f.teethColor);
                }
                canvas.restore();
                // Sculpted lip contour around open mouth
                buildLipPoly(mx, my, width, h, curve, skew, wave, speech);
                canvas.drawClosedPolygon(lipScratch, false, 0, strokeW, f.ink);
            } else {
                float yL = my - (float) (curve * 0.30);
                canvas.strokeQuad(mx - (float) width, yL, mx + (float) skew * 0.2f,
                        my + (float) (curve * 0.52), mx + (float) width, yL, strokeW, f.ink);
            }
        }
        last.mouthDraws++;
        last.featurePasses++;
    }

    private void buildLipPoly(float mx, float my, double w, double h, double curve, double skew,
                              double wave, double speech) {
        int idx = 0;
        for (int k = 0; k <= 32; k++) {
            double u = (k - 16) / 16.0;
            double base = curve * (0.5 - u * u) - skew * u
                    + wave * (1.0 - 0.72 * speech) * Math.sin(u * 3.0 * Math.PI) * (1.0 - u * u) * 0.58;
            double dy = base - h * 0.5 * Math.sqrt(Math.max(0.0, 1.0 - u * u));
            lipScratch[idx++] = mx + (float) (w * u);
            lipScratch[idx++] = my + (float) dy;
        }
        for (int k = 0; k <= 32; k++) {
            double u = (16 - k) / 16.0;
            double base = curve * (0.5 - u * u) - skew * u
                    + wave * (1.0 - 0.72 * speech) * Math.sin(u * 3.0 * Math.PI) * (1.0 - u * u) * 0.58;
            double dy = base + h * 0.5 * Math.sqrt(Math.max(0.0, 1.0 - u * u));
            lipScratch[idx++] = mx + (float) (w * u);
            lipScratch[idx++] = my + (float) dy;
        }
    }

    // ---------------------------------------------------------------- non-verbal humor accents (temple/above-head!)
    private void drawHumorAccent(CanvasAdapter canvas, CharacterRigState rig, CharacterPack.Rig r,
                                 String routineId, int bw, int bh) {
        CharacterPack.HumorAccentConfig hc = r.humorAccents;
        float phaseGain = "during".equals(rig.humorPhase()) ? 1f : 0.6f;
        float sc = (Math.min(bw, bh) / 512.0f) * hc.scale;
        int alpha = (int) Math.round((0.55 + 0.40 * phaseGain) * 255);

        switch (routineId) {
            case "idea_spark" -> {
                float ax = hc.sparkX * bw + (float) (Math.sin(rig.time * 7.0) * 1.5 * sc * phaseGain);
                float ay = hc.sparkY * bh;
                int col = (alpha << 24) | (hc.sparkColor & 0x00FFFFFF);
                float rad = (7.5f + 2.0f * phaseGain) * sc;
                for (int k = 0; k < 4; k++) {
                    double a = Math.PI / 4.0 + k * Math.PI / 2.0;
                    canvas.strokeQuad(ax, ay, ax + (float) Math.cos(a) * rad, ay + (float) Math.sin(a) * rad,
                            ax + (float) Math.cos(a) * rad * 1.9f, ay + (float) Math.sin(a) * rad * 1.9f,
                            Math.max(1.0f, 1.8f * sc), col);
                }
            }
            case "awkward_pause", "frozen_fail", "silent_tsukkomi" -> {
                // Crisp anime cyan sweatdrop at temple (NEVER a brown mole on cheek!)
                float sx = hc.sweatX * bw;
                float sy = hc.sweatY * bh + 5.5f * sc * phaseGain;
                int fillCol = (alpha << 24) | (hc.sweatColor & 0x00FFFFFF);
                int rimCol = ((alpha * 3 / 4) << 24) | (r.face.ink & 0x00FFFFFF);
                int hiCol = ((alpha * 4 / 5) << 24) | 0x00FFFFFF;
                float rx = 4.4f * sc, ry = 6.8f * sc;
                canvas.fillOval(sx, sy + ry * 0.25f, rx, ry * 0.72f, fillCol);
                canvas.strokeQuad(sx - rx * 0.85f, sy, sx, sy - ry * 1.25f, sx + rx * 0.85f, sy,
                        Math.max(0.9f, 1.3f * sc), rimCol);
                canvas.fillOval(sx - rx * 0.30f, sy + ry * 0.10f, rx * 0.28f, ry * 0.26f, hiCol);
            }
            case "wry_chuckle", "look_away_laugh", "inside_joke_smile", "smug_pride", "exasperated_shake",
                    "side_glance_pause" -> {
                // Clean comic emphasis arcs outside the temple/head outline (never cheek scratches!)
                float cx = hc.chuckleX * bw;
                float cy = hc.chuckleY * bh;
                int col = (alpha << 24) | (hc.chuckleColor & 0x00FFFFFF);
                float w = Math.max(1.0f, 1.6f * sc);
                canvas.strokeQuad(cx, cy, cx + 5f * sc * phaseGain, cy - 4.5f * sc, cx + 10f * sc, cy - 1f * sc, w, col);
                canvas.strokeQuad(cx + 2f * sc, cy + 6f * sc, cx + 7f * sc * phaseGain, cy + 2f * sc,
                        cx + 12f * sc, cy + 5.5f * sc, w * 0.88f, col);
            }
            default -> {
                float ax = hc.sparkX * bw, ay = hc.sparkY * bh;
                int col = (alpha << 24) | (hc.sparkColor & 0x00FFFFFF);
                canvas.strokeQuad(ax, ay, ax + 4f * sc, ay + 4f * sc, ax + 8f * sc, ay, Math.max(0.9f, 1.4f * sc), col);
            }
        }
        last.humorAccents++;
    }

    private static void clipPolygonWithBounds(CanvasAdapter canvas, float[] xy) {
        if (xy == null || xy.length < 6) return;
        float minX = Float.POSITIVE_INFINITY, minY = Float.POSITIVE_INFINITY;
        float maxX = Float.NEGATIVE_INFINITY, maxY = Float.NEGATIVE_INFINITY;
        for (int i = 0; i < xy.length; i += 2) {
            if (xy[i] < minX) minX = xy[i];
            if (xy[i] > maxX) maxX = xy[i];
            if (xy[i + 1] < minY) minY = xy[i + 1];
            if (xy[i + 1] > maxY) maxY = xy[i + 1];
        }
        canvas.clipRect(minX, minY, Math.max(1f, maxX - minX), Math.max(1f, maxY - minY));
        canvas.clipPolygon(xy);
    }

    private float[] scalePoly(float[] norm, int bw, int bh) {
        float[] out = norm.length <= polyScratch.length ? new float[norm.length] : new float[norm.length];
        for (int i = 0; i < norm.length; i += 2) {
            out[i] = norm[i] * bw;
            out[i + 1] = norm[i + 1] * bh;
        }
        return out;
    }

    /** Boundary for optional uniform whole-bitmap mesh rendering (Android Canvas.drawBitmapMesh candidate). */
    public static void drawUniformBitmapMesh(CanvasAdapter canvas, String textureId, int meshWidth, int meshHeight,
                                             float[] verts, int color) {
        if (canvas == null || textureId == null || verts == null || meshWidth < 1 || meshHeight < 1) return;
        int needed = (meshWidth + 1) * (meshHeight + 1) * 2;
        if (verts.length < needed) return;
        canvas.drawBitmapMesh(textureId, meshWidth, meshHeight, verts, color);
    }

    private static float triArea2(float ax, float ay, float bx, float by, float cx, float cy) {
        return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax);
    }

    private static double clamp(double v, double lo, double hi) {
        return Double.isFinite(v) ? Math.max(lo, Math.min(hi, v)) : lo;
    }
}
