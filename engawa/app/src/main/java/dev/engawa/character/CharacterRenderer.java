package dev.engawa.character;

import dev.engawa.anim.Action53Bridge;
import dev.engawa.anim.CanvasAdapter;
import dev.engawa.anim.CharacterRigState;
import dev.engawa.anim.MeshDeformer;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.function.Function;

/**
 * Pluggable character rendering strategy abstraction (Phase 2).
 *
 * <p>Supports three built-in rendering backends plus runtime registration for future renderers
 * (e.g., transparent animated WebP video clips from {@code VIDEO_ANIMATION_HANDOFF.md}):</p>
 * <ul>
 *   <li>{@link WebpFrameRenderer} — wraps existing WebP frame/sequence packs</li>
 *   <li>{@link LayeredSpriteRenderer} — renders multi-layer PNG/WebP packs using normalized {@link CharacterRig}</li>
 *   <li>{@link MeshRigRenderer} — Stage 4 + V2 grounded 4x4 torso mesh, optional articulated ear meshes,
 *       back-hair seam mitigation, and critically damped springs driven purely by {@link CharacterRig}</li>
 * </ul>
 */
public interface CharacterRenderer {

    PortableCharacterPack.RendererType rendererType();

    void applyAction(String semanticActionId, double intensity, long nowMs);

    void setLipSync(boolean speaking, float openLevel);

    void setLowPower(boolean lowPower);

    void setPaused(boolean paused);

    boolean step(double dtSec);

    void render(CanvasAdapter canvas, float viewWidth, float viewHeight);

    void release();

    CharacterRigState rigState();

    // ==================== 1. WebP Frame Renderer (Legacy Compatible) ====================

    final class WebpFrameRenderer implements CharacterRenderer {
        private final PortableCharacterPack pack;
        private final CharacterRigState state = new CharacterRigState();
        private String currentAssetKey = "idle";
        private boolean released;

        public WebpFrameRenderer(PortableCharacterPack pack) {
            this.pack = pack == null ? PortableCharacterPack.builtinItakoPack() : pack;
        }

        @Override public PortableCharacterPack.RendererType rendererType() {
            return PortableCharacterPack.RendererType.WEBP_FRAMES;
        }

        @Override public void applyAction(String semanticActionId, double intensity, long nowMs) {
            if (released) return;
            var resolved = AnimationResolver.resolve(pack, semanticActionId);
            currentAssetKey = !resolved.resolvedPoseKey().isEmpty()
                    ? resolved.resolvedPoseKey() : resolved.resolvedExpression();
            Action53Bridge.apply(resolved.resolvedRigAction(), state);
            state.emotionPower = dev.engawa.anim.ConstrainedSpring.softClampPower(
                    state.emotionPower * Math.max(0.25, intensity));
        }

        @Override public void setLipSync(boolean speaking, float openLevel) {
            state.setTalkLevel(speaking ? Math.max(0.05, openLevel) : 0.0);
        }

        @Override public void setLowPower(boolean lowPower) { state.lowPower = lowPower; }
        @Override public void setPaused(boolean paused) { state.paused = paused; }

        @Override public boolean step(double dtSec) {
            if (released || state.paused || state.stopped) return false;
            state.step(dtSec);
            return true;
        }

        @Override public void render(CanvasAdapter canvas, float viewWidth, float viewHeight) {
            if (released || canvas == null) return;
            float cw = pack.rig.canvasWidth;
            float ch = pack.rig.canvasHeight;
            float scale = Math.min(viewWidth / cw, viewHeight / ch);
            float footX = pack.rig.footAnchor.toX(cw);
            float footY = pack.rig.footAnchor.toY(ch);

            canvas.save();
            canvas.translate(viewWidth * 0.5f, viewHeight * 0.5f);
            canvas.scale(scale, scale);
            canvas.translate((float) state.bodySwayX.value, (float) state.bodyBobY.value);
            canvas.translate(footX - cw * 0.5f, footY - ch * 0.5f);
            canvas.rotate((float) Math.max(-pack.rig.motionLimits.maxTiltDeg(),
                    Math.min(pack.rig.motionLimits.maxTiltDeg(), state.bodyTilt.value)));
            canvas.translate(-footX, -footY);
            canvas.drawBitmapRegion(currentAssetKey, 0f, 0f, cw, ch, 0f, 0f, cw, ch);
            canvas.restore();
        }

        @Override public void release() {
            released = true;
            state.stop();
        }

        @Override public CharacterRigState rigState() { return state; }
    }

    // ==================== 2. Layered Sprite Renderer (PNG / WebP Layers) ====================

    final class LayeredSpriteRenderer implements CharacterRenderer {
        private final PortableCharacterPack pack;
        private final CharacterRigState state = new CharacterRigState();
        private String currentExpression = "idle";
        private boolean released;

        public LayeredSpriteRenderer(PortableCharacterPack pack) {
            this.pack = pack == null ? PortableCharacterPack.builtinItakoPack() : pack;
        }

        @Override public PortableCharacterPack.RendererType rendererType() {
            return PortableCharacterPack.RendererType.LAYERED_PNG;
        }

        @Override public void applyAction(String semanticActionId, double intensity, long nowMs) {
            if (released) return;
            var resolved = AnimationResolver.resolve(pack, semanticActionId);
            currentExpression = resolved.resolvedExpression();
            Action53Bridge.apply(resolved.resolvedRigAction(), state);
            state.emotionPower = dev.engawa.anim.ConstrainedSpring.softClampPower(
                    state.emotionPower * Math.max(0.25, intensity));
            if (resolved.redirectEarToBrowHead()) {
                // Gracefully redirect ear expressiveness to brow/head for ear-free characters
                state.browLiftOffset.target += state.earMood.target * 1.4;
                state.bodyTilt.target += state.earMood.target * 1.1;
            }
        }

        @Override public void setLipSync(boolean speaking, float openLevel) {
            state.setTalkLevel(speaking ? Math.max(0.05, openLevel) : 0.0);
        }

        @Override public void setLowPower(boolean lowPower) { state.lowPower = lowPower; }
        @Override public void setPaused(boolean paused) { state.paused = paused; }

        @Override public boolean step(double dtSec) {
            if (released || state.paused || state.stopped) return false;
            state.step(dtSec);
            return true;
        }

        @Override public void render(CanvasAdapter canvas, float viewWidth, float viewHeight) {
            if (released || canvas == null) return;
            CharacterRig rig = pack.rig;
            float cw = rig.canvasWidth;
            float ch = rig.canvasHeight;
            float scale = Math.min(viewWidth / cw, viewHeight / ch);
            float footX = rig.footAnchor.toX(cw);
            float footY = rig.footAnchor.toY(ch);
            float breath = (float) Math.sin(state.time * 2.1);

            canvas.save();
            canvas.translate(viewWidth * 0.5f, viewHeight * 0.5f);
            canvas.scale(scale, scale);
            canvas.translate(footX - cw * 0.5f + (float) state.bodySwayX.value * (cw / 512f),
                    footY - ch * 0.5f + (float) (state.bodyBobY.value + breath * 1.8) * (ch / 512f));
            canvas.rotate((float) Math.max(-rig.motionLimits.maxTiltDeg(),
                    Math.min(rig.motionLimits.maxTiltDeg(), state.bodyTilt.value)));
            canvas.scale(1f, 1f + breath * 0.005f);
            canvas.translate(-footX, -footY);

            // Optional back_hair behind body
            if (pack.layers.containsKey("back_hair")) {
                canvas.save();
                canvas.translate((float) state.hairSway.value * 0.35f, (float) state.hairBounce.value * 0.25f);
                canvas.drawPartBitmap("layer:back_hair", 0f, 0f, cw, ch, 1f);
                canvas.restore();
            }

            // Base body or expression
            if (pack.layers.containsKey("body")) {
                canvas.drawPartBitmap("layer:body", 0f, 0f, cw, ch, 1f);
            }
            canvas.drawBitmapRegion(currentExpression, 0f, 0f, cw, ch, 0f, 0f, cw, ch);

            // Optional eyes / blink overlay
            boolean blinking = state.effectiveBlink() > 0.55;
            if (blinking && pack.layers.containsKey("blink")) {
                canvas.drawPartBitmap("layer:blink", 0f, 0f, cw, ch, 1f);
            } else if (pack.layers.containsKey("eyes")) {
                float gx = (float) CharacterRigState.clamp(state.gazeOffsetX.value + state.saccadeX, -5.0, 5.0) * (cw / 512f);
                float gy = (float) CharacterRigState.clamp(state.gazeOffsetY.value + state.saccadeY, -4.0, 4.0) * (ch / 512f);
                canvas.save();
                canvas.translate(gx, gy);
                canvas.drawPartBitmap("layer:eyes", 0f, 0f, cw, ch, 1f);
                canvas.restore();
            }

            // Optional front hair / ears (skipped cleanly if character lacks them)
            if (pack.layers.containsKey("hair")) {
                canvas.save();
                canvas.translate((float) state.hairSway.value * 0.28f, (float) state.hairBounce.value * 0.20f);
                canvas.drawPartBitmap("layer:hair", 0f, 0f, cw, ch, 1f);
                canvas.restore();
            }
            if (pack.layers.containsKey("ears") && rig.hasEars()) {
                canvas.save();
                canvas.rotate((float) (state.earMood.value * 3.5));
                canvas.drawPartBitmap("layer:ears", 0f, 0f, cw, ch, 1f);
                canvas.restore();
            }

            // Lip-sync mouth overlay (protected while speaking)
            double open = state.mouthOpenEffective();
            if (open > 4.5 && pack.layers.containsKey("talk_large")) {
                canvas.drawPartBitmap("layer:talk_large", 0f, 0f, cw, ch, 1f);
            } else if (open > 1.2 && pack.layers.containsKey("talk_small")) {
                canvas.drawPartBitmap("layer:talk_small", 0f, 0f, cw, ch, 1f);
            }

            canvas.restore();
        }

        @Override public void release() {
            released = true;
            state.stop();
        }

        @Override public CharacterRigState rigState() { return state; }
    }

    // ==================== 3. Stage 4 + V2 Portable Mesh Rig Renderer ====================

    final class MeshRigRenderer implements CharacterRenderer {
        private final PortableCharacterPack pack;
        private final CharacterRigState state = new CharacterRigState();
        private final float[] torsoVerts;
        private final float[] earLVerts;
        private final float[] earRVerts;
        private final float[] backHairVerts;
        private int frameCounter;
        private boolean released;

        public MeshRigRenderer(PortableCharacterPack pack) {
            this.pack = pack == null ? PortableCharacterPack.builtinItakoPack() : pack;
            CharacterRig.MeshConfig mc = this.pack.rig.meshConfig;
            this.torsoVerts = new float[(mc.torsoCols() + 1) * (mc.torsoRows() + 1) * 2];
            this.earLVerts = new float[(mc.earCols() + 1) * (mc.earRows() + 1) * 2];
            this.earRVerts = new float[(mc.earCols() + 1) * (mc.earRows() + 1) * 2];
            this.backHairVerts = new float[4 * 4 * 2]; // 3x3 grid = 16 verts = 32 floats
        }

        @Override public PortableCharacterPack.RendererType rendererType() {
            return PortableCharacterPack.RendererType.MESH_RIG;
        }

        @Override public void applyAction(String semanticActionId, double intensity, long nowMs) {
            if (released) return;
            var resolved = AnimationResolver.resolve(pack, semanticActionId);
            Action53Bridge.apply(resolved.resolvedRigAction(), state);
            state.emotionPower = dev.engawa.anim.ConstrainedSpring.softClampPower(
                    state.emotionPower * Math.max(0.25, intensity));
            if (resolved.redirectEarToBrowHead()) {
                // Non-fox characters redirect ear mood cleanly to expressive brow + subtle head tilt
                state.browLiftOffset.target += state.earMood.target * 1.6;
                state.bodyTilt.target += state.earMood.target * 0.9;
            }
        }

        @Override public void setLipSync(boolean speaking, float openLevel) {
            state.setTalkLevel(speaking ? Math.max(0.05, openLevel) : 0.0);
        }

        @Override public void setLowPower(boolean lowPower) { state.lowPower = lowPower; }
        @Override public void setPaused(boolean paused) { state.paused = paused; }

        @Override public boolean step(double dtSec) {
            if (released || state.paused || state.stopped) return false;
            state.step(dtSec);
            return true;
        }

        @Override public void render(CanvasAdapter canvas, float viewWidth, float viewHeight) {
            if (released || canvas == null) return;
            frameCounter++;
            CharacterRig rig = pack.rig;
            float cw = rig.canvasWidth;
            float ch = rig.canvasHeight;
            float scale = Math.min(viewWidth / cw, viewHeight / ch);
            float unitX = cw / 512f;
            float unitY = ch / 512f;
            double t = state.time;
            double breath = Math.sin(t * 2.1);
            float powerScale = state.lowPower ? 0.55f : 1.0f;

            canvas.save();
            canvas.translate(viewWidth * 0.5f, viewHeight * 0.5f);
            canvas.scale(scale, scale);

            // Stage placement channel
            float stageX = (float) state.stageX.value * unitX;
            float stageY = (float) state.stageY.value * unitY;
            float stageS = (float) state.stageScale.value;
            if (Math.abs(stageX) > 0.001f || Math.abs(stageY) > 0.001f || Math.abs(stageS - 1f) > 0.001f) {
                canvas.translate(stageX, stageY);
                canvas.scale(stageS, stageS);
            }
            canvas.translate(-cw * 0.5f, -ch * 0.5f);

            float swayPx = (float) (state.bodySwayX.value + Math.sin(t * 0.9) * 1.4) * unitX * powerScale;
            float bobPx = (float) (state.bodyBobY.value + breath * 1.8) * unitY * powerScale;
            float tiltDeg = (float) Math.max(-rig.motionLimits.maxTiltDeg(),
                    Math.min(rig.motionLimits.maxTiltDeg(),
                            (state.bodyTilt.value + Math.sin(t * 0.7) * 0.5) * powerScale));
            float breathScaleY = (float) (1.0 + breath * 0.006 * powerScale);

            // 1. Optional behind-torso back-hair mesh (resolves Stage 4 S4-RES-01 horizontal split seam!)
            CharacterRig.PartSpec backHair = rig.part(CharacterRig.PART_BACK_HAIR);
            if (backHair != null && backHair.articulatedMesh()) {
                MeshDeformer.buildBackHairMesh(
                        backHair.boxU() * cw, backHair.boxV() * ch,
                        backHair.boxW() * cw, backHair.boxH() * ch,
                        3, 3,
                        swayPx * 0.85f, bobPx * 0.75f,
                        (float) state.hairSway.value * 0.45f * unitX * powerScale,
                        (float) state.hairBounce.value * 0.30f * unitY * powerScale,
                        backHairVerts);
                if (!MeshDeformer.hasInvertedTriangle(backHairVerts, 3, 3)) {
                    canvas.drawBitmapMesh("part:back_hair", 3, 3, backHairVerts, 1f);
                }
            }

            // 2. Grounded 4x4 torso mesh locked at normalized footAnchor (Stage 4 S4-FIX-03: foot drift <= 1px)
            CharacterRig.MeshConfig mc = rig.meshConfig;
            MeshDeformer.buildGroundedTorsoMesh(cw, ch, rig.footAnchor.u(), rig.footAnchor.v(),
                    mc.torsoCols(), mc.torsoRows(), swayPx, bobPx, tiltDeg, breathScaleY, torsoVerts);
            if (mc.useGroundedTorsoMesh() && !MeshDeformer.hasInvertedTriangle(torsoVerts, mc.torsoCols(), mc.torsoRows())) {
                canvas.drawBitmapMesh("part:torso", mc.torsoCols(), mc.torsoRows(), torsoVerts, 1f);
            } else {
                canvas.drawBitmapRegion("idle", 0f, 0f, cw, ch, 0f, 0f, cw, ch);
            }

            // 3. Independent head + neck pivot (with feathered contour mask on Android)
            float neckX = rig.neckPivot.toX(cw);
            float neckY = rig.neckPivot.toY(ch);
            float headTurnPx = (float) state.headTurnX.value * 0.35f * unitX * powerScale;
            float headNodPx = (float) state.headNodY.value * 0.30f * unitY * powerScale;
            float headTilt = tiltDeg * 0.55f + (float) state.headTurnX.value * 0.14f;

            canvas.save();
            canvas.translate(neckX + swayPx * 0.85f + headTurnPx * 0.4f, neckY + bobPx * 0.85f + headNodPx * 0.4f);
            canvas.rotate(headTilt);
            canvas.translate(-neckX, -neckY);

            canvas.drawPartBitmap("part:head_feathered", 0f, 0f, cw, ch, 1f);

            // 4. Optional articulated 2x2 ear meshes (Stage 4 S4-FIX-02; skipped cleanly for non-fox characters!)
            if (rig.hasEars() && (!state.lowPower || (frameCounter & 1) == 0)) {
                float earDeg = (float) Math.max(-rig.motionLimits.maxEarRotDeg(),
                        Math.min(rig.motionLimits.maxEarRotDeg(),
                                (state.earMood.value * 6.5 + Math.sin(t * 18.0) * state.earTwitch * 4.2) * powerScale));
                float tipBend = (float) state.ribbonSway.value * 0.18f * unitX * powerScale;
                drawOptionalEar(canvas, rig.part(CharacterRig.PART_LEFT_EAR), "part:left_ear",
                        cw, ch, mc.earCols(), mc.earRows(), earDeg, tipBend, true, earLVerts);
                drawOptionalEar(canvas, rig.part(CharacterRig.PART_RIGHT_EAR), "part:right_ear",
                        cw, ch, mc.earCols(), mc.earRows(), earDeg, tipBend, false, earRVerts);
            }

            // 5. Continuous normalized facial features (eyes, brows, lip-sync protected mouth)
            renderNormalizedFace(canvas, rig, cw, ch, unitX, unitY, headTurnPx, headNodPx);

            // 6. Optional front hair & ribbon secondary motion (single pass — S4-FIX-01 no double ghosting!)
            CharacterRig.PartSpec frontHair = rig.part(CharacterRig.PART_FRONT_HAIR);
            if (frontHair != null) {
                canvas.save();
                canvas.translate((float) state.hairSway.value * 0.28f * unitX * powerScale,
                        (float) state.hairBounce.value * 0.22f * unitY * powerScale);
                canvas.drawBitmapRegion(frontHair.assetKey(),
                        frontHair.boxU() * cw, frontHair.boxV() * ch, frontHair.boxW() * cw, frontHair.boxH() * ch,
                        frontHair.boxU() * cw, frontHair.boxV() * ch, frontHair.boxW() * cw, frontHair.boxH() * ch);
                canvas.restore();
            }
            CharacterRig.PartSpec ribbon = rig.part(CharacterRig.PART_RIBBON);
            if (ribbon != null && (Math.abs(state.ribbonSway.value) > 0.02 || Math.abs(state.ribbonBounce.value) > 0.02)) {
                canvas.save();
                canvas.translate((float) state.ribbonSway.value * 0.22f * unitX * powerScale,
                        (float) state.ribbonBounce.value * 0.16f * unitY * powerScale);
                canvas.drawBitmapRegion(ribbon.assetKey(),
                        ribbon.boxU() * cw, ribbon.boxV() * ch, ribbon.boxW() * cw, ribbon.boxH() * ch,
                        ribbon.boxU() * cw, ribbon.boxV() * ch, ribbon.boxW() * cw, ribbon.boxH() * ch);
                canvas.restore();
            }

            canvas.restore(); // head
            canvas.restore(); // root
        }

        private void drawOptionalEar(CanvasAdapter canvas, CharacterRig.PartSpec ear, String partKey,
                                     float cw, float ch, int cols, int rows,
                                     float earDeg, float tipBend, boolean isLeft, float[] verts) {
            if (ear == null) return;
            MeshDeformer.buildArticulatedEarMesh(
                    ear.boxU() * cw, ear.boxV() * ch, ear.boxW() * cw, ear.boxH() * ch,
                    ear.pivotU() * cw, ear.pivotV() * ch,
                    cols, rows, earDeg, tipBend, isLeft, verts);
            if (!MeshDeformer.hasInvertedTriangle(verts, cols, rows)) {
                canvas.drawBitmapMesh(partKey, cols, rows, verts, 1f);
            }
        }

        private void renderNormalizedFace(CanvasAdapter canvas, CharacterRig rig,
                                          float cw, float ch, float unitX, float unitY,
                                          float faceShiftX, float faceShiftY) {
            double open = state.styleSprings[0].value * (1.0 - state.effectiveBlink());
            double slant = state.styleSprings[1].value;
            double browAngle = state.styleSprings[2].value + state.browAngleOffset.value;
            double browLift = state.styleSprings[3].value + state.browLiftOffset.value;
            double gx = CharacterRigState.clamp(state.styleSprings[5].value + state.gazeOffsetX.value
                    + state.saccadeX + state.headTurnX.value * 0.22, -7.0, 7.0) * unitX;
            double gy = CharacterRigState.clamp(state.styleSprings[6].value + state.gazeOffsetY.value
                    + state.saccadeY + state.headNodY.value * 0.18, -5.0, 5.0) * unitY;
            double curve = state.styleSprings[7].value;
            double asym = state.styleSprings[12].value;

            float eyeR = rig.eyeRadiusNorm * cw;
            CharacterRig.Point2D[] eyes = {rig.leftEye, rig.rightEye};
            int[] dirs = {1, -1};
            for (int i = 0; i < 2; i++) {
                int d = dirs[i];
                float ex = eyes[i].toX(cw) + faceShiftX;
                float ey = eyes[i].toY(ch) + faceShiftY;
                double a = Math.max(0.0, open * (1.0 + d * asym * 0.018));
                canvas.save();
                canvas.translate(ex, ey);
                if (a > 0.03) {
                    canvas.fillOval(0f, 0f, eyeR, (float) (eyeR * 0.65 * a), rig.scleraColorArgb);
                    canvas.fillOval((float) gx, (float) gy, eyeR * 0.56f, (float) (eyeR * 0.62 * Math.min(1.0, a * 1.1)),
                            rig.inkColorArgb);
                }
                float top = (float) (-eyeR * 0.60 * a);
                float outer = (float) (-slant * unitY * Math.min(1.0, a * 2.0));
                float inner = (float) (slant * unitY * Math.min(1.0, a * 2.0));
                canvas.strokeQuad(-eyeR * 1.1f * d, outer + top * 0.6f, -eyeR * 0.3f * d, top * 1.4f,
                        eyeR * 1.05f * d, inner + top * 0.55f, Math.max(2.0f, 4.2f * unitX), rig.inkColorArgb);
                canvas.restore();

                // Brow
                float bx = eyes[i].toX(cw) + faceShiftX * 0.8f;
                float by = rig.browYNorm * ch - (float) (browLift * unitY) + (float) (d * asym * unitY) + faceShiftY * 0.7f;
                canvas.save();
                canvas.translate(bx, by);
                canvas.strokeQuad(-eyeR * 1.05f * d, (float) (-browAngle * unitY), -eyeR * 0.25f * d, -6f * unitY,
                        eyeR * 0.95f * d, (float) (browAngle * unitY), Math.max(1.5f, 2.0f * unitX), rig.browColorArgb);
                canvas.restore();
            }

            // Lip-sync protected mouth
            double speech = CharacterRigState.clamp(state.talkOpen.value, 0.0, 1.0);
            float mw = (float) Math.max(2.0, state.mouthWidthEffective() * unitX);
            float mh = (float) Math.max(0.0, state.mouthOpenEffective() * unitY);
            float mx = rig.mouth.toX(cw) + faceShiftX * 0.9f;
            float my = rig.mouth.toY(ch) + faceShiftY * 0.95f;
            if (mh > 0.3f) {
                canvas.fillOval(mx, my, mw * 0.85f, mh * 0.55f, rig.mouthInnerArgb);
            }
            float mouthCurveY = (float) (curve * 0.5 * unitY * (1.0 - 0.35 * speech));
            canvas.strokeQuad(mx - mw, my - (float) (curve * 0.3 * unitY), mx, my + mouthCurveY + mh * 0.25f,
                    mx + mw, my - (float) (curve * 0.3 * unitY), Math.max(1.4f, 1.8f * unitX), rig.inkColorArgb);
        }

        public float[] lastTorsoVerts() { return torsoVerts; }
        public float[] lastEarLVerts() { return earLVerts; }
        public float[] lastBackHairVerts() { return backHairVerts; }

        @Override public void release() {
            released = true;
            state.stop();
        }

        @Override public CharacterRigState rigState() { return state; }
    }

    // ==================== Extensible Factory Registry ====================

    final class Factory {
        private static final Map<PortableCharacterPack.RendererType, Function<PortableCharacterPack, CharacterRenderer>> REGISTRY =
                new LinkedHashMap<>();
        static {
            REGISTRY.put(PortableCharacterPack.RendererType.WEBP_FRAMES, WebpFrameRenderer::new);
            REGISTRY.put(PortableCharacterPack.RendererType.LAYERED_PNG, LayeredSpriteRenderer::new);
            REGISTRY.put(PortableCharacterPack.RendererType.MESH_RIG, MeshRigRenderer::new);
        }

        public static void register(PortableCharacterPack.RendererType type,
                                    Function<PortableCharacterPack, CharacterRenderer> creator) {
            if (type != null && creator != null) REGISTRY.put(type, creator);
        }

        public static CharacterRenderer create(PortableCharacterPack pack) {
            PortableCharacterPack p = pack == null ? PortableCharacterPack.builtinItakoPack() : pack;
            Function<PortableCharacterPack, CharacterRenderer> fn = REGISTRY.get(p.rendererType);
            return fn != null ? fn.apply(p) : new LayeredSpriteRenderer(p);
        }

        private Factory() {}
    }
}
