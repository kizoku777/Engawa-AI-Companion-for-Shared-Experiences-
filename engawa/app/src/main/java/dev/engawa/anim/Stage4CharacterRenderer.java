package dev.engawa.anim;

import java.util.ArrayList;
import java.util.List;

/**
 * Portable, pack-driven Stage 4 Method G renderer (pure Java, Android Canvas adapter only).
 *
 * <p>All character-specific geometry/colors/texture ids come from {@link CharacterPack}; no character
 * coordinates live in Java. Supports Stage 4 improvements: grounded torso mesh locked at the pack foot anchor,
 * independent neck-pivot head rotation, optional articulated ear meshes (skipped when pack has no ears),
 * acceleration/jerk-constrained springs via {@link CharacterRigState#setStage4Mode(boolean)}, single bangs
 * pass, original art preservation (no flat face repaint), soft-clamped emotion power, lip-sync protected
 * mouth, non-verbal humor accents, and mesh inversion/area-ratio telemetry.</p>
 */
public final class Stage4CharacterRenderer {
    public static final class Telemetry {
        public int trianglesChecked, inversions, triangleDrawCalls, meshCells, earMeshes, bangsPasses,
                baseDraws, featurePasses, mouthDraws, humorAccents;
        public double minAreaRatio = 1.0, maxAreaRatio = 1.0;
        public double footAnchorX, footAnchorY, maxFootDriftPx;
        public String packId = "";
        public boolean stage4Mode;
        public String expression = "";
    }

    private final CharacterPack pack;
    private final Telemetry last = new Telemetry();
    private final float[] torsoVerts = new float[5 * 5 * 2];
    private final float[] earVerts = new float[3 * 3 * 2];

    public Stage4CharacterRenderer(CharacterPack pack) {
        if (pack == null) throw new IllegalArgumentException("pack required");
        this.pack = pack;
    }

    public CharacterPack pack() { return pack; }
    public Telemetry telemetry() { return last; }
    public float bubbleAnchorX() { return pack.rig.bubbleX; }
    public float bubbleAnchorY() { return pack.rig.bubbleY; }

    public void render(CanvasAdapter canvas, CharacterRigState rig, String expression, float width, float height) {
        resetTelemetry();
        last.packId = pack.characterId;
        last.stage4Mode = rig != null && rig.stage4Mode;
        if (canvas == null || rig == null || width <= 0 || height <= 0) return;
        String style = PortableActionResolver.resolveExpressionStyle(pack,
                expression == null || expression.isBlank() ? pack.defaultExpression : expression);
        last.expression = style;
        String baseTex = pack.expressions.get(style);
        CharacterPack.Rig r = pack.rig;
        int bw = r.baseWidth, bh = r.baseHeight;
        float footX = r.footX * bw, footY = r.footY * bh;
        float neckX = r.neckX * bw, neckY = r.neckY * bh;
        last.footAnchorX = footX;
        last.footAnchorY = footY;

        double t = rig.time;
        double breath = Math.sin(t * 2.1);
        float swayX = (float) clamp(rig.bodySwayX.value + Math.sin(t * 0.9) * 1.4, -r.limits.sway, r.limits.sway);
        float bobY = (float) clamp(rig.bodyBobY.value + breath * 1.9, -r.limits.bob, r.limits.bob);
        float tiltDeg = (float) clamp(rig.bodyTilt.value + Math.sin(t * 0.7) * 0.5, -r.limits.tilt, r.limits.tilt);
        float earMood = (float) clamp(rig.earMood.value, -r.limits.ear, r.limits.ear);
        float lowPowerFactor = rig.lowPower ? 0.55f : 1.0f;

        canvas.save();
        canvas.translate(width * 0.5f, height * 0.5f);
        float scale = Math.min(width / bw, height / bh);
        canvas.scale(scale, scale);
        canvas.translate(-bw * 0.5f, -bh * 0.5f);

        float stX = (float) rig.stageX.value, stY = (float) rig.stageY.value, stS = (float) rig.stageScale.value;
        if (Math.abs(stX) > 0.001f || Math.abs(stY) > 0.001f || Math.abs(stS - 1f) > 0.001f) {
            canvas.translate(stX, stY);
            canvas.scale(stS, stS);
        }

        boolean mesh = r.meshColumns > 0 && r.meshRows > 0 && !"full_webp".equals(pack.rendererMode)
                && baseTex != null && pack.texturePaths.containsKey(baseTex);
        // Draw order: torso first, then the head-anchored parts in pack order.
        List<String> order = new ArrayList<>(r.drawOrder);
        boolean torsoDrawn = false;
        if (!mesh) {
            // Pack without a torso mesh (full body WebP mode): anchor the foot at the pack anchor (no 53px offset).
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

        // Head/neck transform shared by all head-anchored parts.
        float headX = neckX + swayX * 0.65f;
        float headY = neckY + bobY * 0.55f;
        double headTiltRad = Math.toRadians(tiltDeg * 0.72 + rig.headTurnX.value * 0.14);
        float headTilt = (float) Math.toDegrees(headTiltRad);
        canvas.save();
        canvas.translate(headX, headY);
        canvas.rotate(headTilt);
        canvas.translate(-neckX, -neckY);

        for (String part : order) {
            switch (part) {
                case "torso" -> { /* already drawn above (or full-webp base) */ }
                case "ears" -> drawEars(canvas, r, bw, bh, earMood, t, lowPowerFactor);
                case "head" -> {
                    // Head/hair region cut; full texture drawn once, clipped below neck seam like a paper puppet.
                    canvas.save();
                    canvas.clipRect(0, 0, bw, bh * (neckY / bh) + bh * 0.012f);
                    drawBase(canvas, baseTex, bw, bh);
                    canvas.restore();
                }
                case "bangs" -> drawBangsOnce(canvas, baseTex, r, rig, bw, bh);
                case "brows" -> drawBrows(canvas, r, rig, bw, bh, tiltDeg);
                case "eyes" -> drawEyes(canvas, r, rig, bw, bh);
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
            // drawOrder without torso still must render the body safely; draw base at foot anchor.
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
        last.mouthDraws = 0; last.humorAccents = 0; last.minAreaRatio = 1.0; last.maxAreaRatio = 1.0;
        last.footAnchorX = 0; last.footAnchorY = 0; last.maxFootDriftPx = 0; last.packId = "";
        last.stage4Mode = false; last.expression = "";
    }

    private void drawBase(CanvasAdapter canvas, String textureId, int bw, int bh) {
        String path = pack.texturePaths.get(textureId);
        if (path == null) return;
        canvas.drawBitmapRegion(textureId, 0, 0, bw, bh, 0, 0, bw, bh);
        last.baseDraws++;
    }

    // ---------------------------------------------------------------- grounded torso mesh
    private void drawTorsoMesh(CanvasAdapter canvas, String textureId, CharacterPack.Rig r,
                               float swayX, float bobY, float breath, float tiltDeg) {
        int cols = r.meshColumns, rows = r.meshRows;
        int nx = cols + 1, ny = rows + 1;
        float footX = r.footX * r.baseWidth, footY = r.footY * r.baseHeight;
        float[] xs = new float[nx], ys = new float[ny];
        for (int c = 0; c < nx; c++) xs[c] = r.torsoXs[c] * r.baseWidth;
        for (int j = 0; j < ny; j++) ys[j] = r.torsoYs[j] * r.baseHeight;
        float tiltRad = (float) Math.toRadians(tiltDeg);
        int idx = 0;
        double maxDrift = 0;
        for (int j = 0; j < ny; j++) {
            float v = (ys[ny - 1] - ys[j]) / Math.max(1e-6f, ys[ny - 1] - ys[0]);
            float vSmooth = v * v * (3f - 2f * v);
            float chest = (float) (Math.sin(Math.PI * v) * 0.012 * breath);
            float rot = tiltRad * vSmooth * 0.35f;
            float cosR = (float) Math.cos(rot), sinR = (float) Math.sin(rot);
            for (int c = 0; c < nx; c++) {
                float rx = (xs[c] - footX) * (1f + chest);
                float ry = ys[j] - footY;
                float dx = footX + rx * cosR - ry * sinR + swayX * vSmooth * 0.65f;
                float dy = footY + rx * sinR + ry * cosR + bobY * vSmooth * 0.55f;
                if (j == ny - 1) {
                    // v=0 on the foot row: sway/bob/tilt/breath vanish, so every foot-row vertex stays
                    // at its rest position (no collapsing of the row onto the single anchor point).
                    maxDrift = Math.max(maxDrift, Math.hypot(dx - xs[c], dy - ys[j]));
                }
                torsoVerts[idx++] = dx;
                torsoVerts[idx++] = dy;
            }
        }
        last.maxFootDriftPx = maxDrift;
        last.meshCells += cols * rows;
        for (int j = 0; j < rows; j++) {
            for (int c = 0; c < cols; c++) {
                int i00 = (j * nx + c) * 2, i10 = (j * nx + c + 1) * 2;
                int i01 = ((j + 1) * nx + c) * 2, i11 = ((j + 1) * nx + c + 1) * 2;
                float sx0 = xs[c], sy0 = ys[j], sx1 = xs[c + 1], sy1 = ys[j + 1];
                float restA = triArea2(sx0, sy0, sx1, sy0, sx1, sy1);
                float dx00 = torsoVerts[i00], dy00 = torsoVerts[i00 + 1];
                float dx10 = torsoVerts[i10], dy10 = torsoVerts[i10 + 1];
                float dx01 = torsoVerts[i01], dy01 = torsoVerts[i01 + 1];
                float dx11 = torsoVerts[i11], dy11 = torsoVerts[i11 + 1];
                float defA1 = triArea2(dx00, dy00, dx10, dy10, dx11, dy11);
                float defA2 = triArea2(dx00, dy00, dx11, dy11, dx01, dy01);
                last.trianglesChecked += 2;
                if (defA1 <= 0f || defA2 <= 0f) { last.inversions++; continue; }
                double j1 = defA1 / restA, j2 = defA2 / restA;
                last.minAreaRatio = Math.min(last.minAreaRatio, Math.min(j1, j2));
                last.maxAreaRatio = Math.max(last.maxAreaRatio, Math.max(j1, j2));
                canvas.drawTexturedTriangle(textureId, sx0, sy0, sx1, sy0, sx1, sy1, dx00, dy00, dx10, dy10, dx11, dy11);
                canvas.drawTexturedTriangle(textureId, sx0, sy0, sx1, sy1, sx0, sy1, dx00, dy00, dx11, dy11, dx01, dy01);
                last.triangleDrawCalls += 2;
            }
        }
    }

    // ---------------------------------------------------------------- optional ear meshes
    private void drawEars(CanvasAdapter canvas, CharacterPack.Rig r, int bw, int bh,
                          float earMood, double time, float lowPowerFactor) {
        if (r.ears.isEmpty()) return; // pack has no ears: safely skip, no fox-ear assumption.
        double twitch = Math.sin(time * 19.0) * 0.25 * lowPowerFactor;
        for (CharacterPack.Ear ear : r.ears) {
            double angleDeg;
            if (ear.side < 0) angleDeg = (-earMood * 9.5 - twitch) * lowPowerFactor;
            else angleDeg = (earMood * 9.5 + twitch * 0.85) * lowPowerFactor;
            angleDeg = clamp(angleDeg, -18.0, 16.0);
            double perkScale = 1.0 + clamp(earMood * 0.045, -0.06, 0.06);
            drawEarMesh(canvas, ear.textureId, r, ear, angleDeg, perkScale, bw, bh);
            last.earMeshes++;
        }
    }

    private void drawEarMesh(CanvasAdapter canvas, String textureId, CharacterPack.Rig r, CharacterPack.Ear ear,
                             double angleDeg, double perkScale, int bw, int bh) {
        float x0 = ear.x0 * bw, y0 = ear.y0 * bh, x1 = ear.x1 * bw, y1 = ear.y1 * bh;
        float px = ear.pivotX * bw, py = ear.pivotY * bh;
        float midY = y0 + (y1 - y0) * 0.52f;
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
        for (int row = 0; row < 2; row++) {
            for (int c = 0; c < 2; c++) {
                int i00 = (row * 3 + c) * 2, i10 = (row * 3 + c + 1) * 2;
                int i01 = ((row + 1) * 3 + c) * 2, i11 = ((row + 1) * 3 + c + 1) * 2;
                float sx0 = xs[c], sy0 = ys[row], sx1 = xs[c + 1], sy1 = ys[row + 1];
                float restA = triArea2(sx0, sy0, sx1, sy0, sx1, sy1);
                float dx00 = earVerts[i00], dy00 = earVerts[i00 + 1];
                float dx10 = earVerts[i10], dy10 = earVerts[i10 + 1];
                float dx01 = earVerts[i01], dy01 = earVerts[i01 + 1];
                float dx11 = earVerts[i11], dy11 = earVerts[i11 + 1];
                float defA1 = triArea2(dx00, dy00, dx10, dy10, dx11, dy11);
                float defA2 = triArea2(dx00, dy00, dx11, dy11, dx01, dy01);
                last.trianglesChecked += 2;
                if (defA1 <= 0f || defA2 <= 0f) { last.inversions++; continue; }
                double j1 = defA1 / restA, j2 = defA2 / restA;
                last.minAreaRatio = Math.min(last.minAreaRatio, Math.min(j1, j2));
                last.maxAreaRatio = Math.max(last.maxAreaRatio, Math.max(j1, j2));
                canvas.drawTexturedTriangle(textureId, sx0, sy0, sx1, sy0, sx1, sy1, dx00, dy00, dx10, dy10, dx11, dy11);
                canvas.drawTexturedTriangle(textureId, sx0, sy0, sx1, sy1, sx0, sy1, dx00, dy00, dx11, dy11, dx01, dy01);
                last.triangleDrawCalls += 2;
            }
        }
    }

    // ---------------------------------------------------------------- face overlay (art preserving)
    private void drawBangsOnce(CanvasAdapter canvas, String baseTex, CharacterPack.Rig r, CharacterRigState rig,
                               int bw, int bh) {
        if (!r.face.hasBangs) return;
        float hDx = (float) clamp(rig.hairSway.value * 0.24, -2.0, 2.0);
        float hDy = (float) clamp(rig.hairBounce.value * 0.18, -1.5, 1.5);
        float x = r.face.bangsX * bw, y = r.face.bangsY * bh, w = r.face.bangsW * bw, h = r.face.bangsH * bh;
        canvas.save();
        canvas.translate(hDx, hDy);
        canvas.clipRect(x, y, w, h);
        canvas.drawBitmapRegion(baseTex, x, y, w, h, x, y, w, h);
        canvas.restore();
        last.bangsPasses++; // exactly one clean pass (no V2 triple-bangs ghosting)
    }

    private void drawEyes(CanvasAdapter canvas, CharacterPack.Rig r, CharacterRigState rig, int bw, int bh) {
        CharacterPack.Face f = r.face;
        double openStyle = rig.styleSprings[0].value;
        double slant = rig.styleSprings[1].value;
        double pupilScale = rig.styleSprings[4].value;
        double asym = rig.styleSprings[12].value;
        double blink = rig.effectiveBlink();
        double open = rig.blinkMode.equals("normal") ? 0.0 : openStyle * (1.0 - blink);
        float turn = (float) clamp(rig.headTurnX.value, -r.limits.turn, r.limits.turn);
        float nod = (float) clamp(rig.headNodY.value, -r.limits.nod, r.limits.nod);
        float shiftX = (float) clamp(turn * 0.26, -f.shiftBoundX, f.shiftBoundX);
        float shiftY = (float) clamp(nod * 0.22, -f.shiftBoundY, f.shiftBoundY);
        double gx = clamp(rig.styleSprings[5].value + rig.gazeOffsetX.value + rig.saccadeX + turn * 0.20, -6.5, 6.5);
        double gy = clamp(rig.styleSprings[6].value + rig.gazeOffsetY.value + rig.saccadeY + nod * 0.16, -4.8, 4.8);
        double size = clamp(pupilScale, 0.5, 1.6);
        double power = rig.effectiveEmotionPower();
        String emo = rig.emotion == null ? "idle" : rig.emotion;
        boolean smileEye = rig.blinkMode.equals("smile") || (rig.blinkMode.equals("auto")
                && (emo.equals("happy") || emo.equals("laugh") || emo.equals("laugh_big")));
        for (int d : new int[]{1, -1}) {
            float ex = (d == 1 ? f.eyeLeftX : f.eyeRightX) * bw + shiftX;
            float ey = (d == 1 ? f.eyeLeftY : f.eyeRightY) * bh + shiftY;
            double a = Math.max(0.0, open * (1.0 + d * asym * (emo.equals("smug") ? 0.032 : 0.016)));
            canvas.save();
            canvas.translate(ex, ey);
            float top = (float) (-9.6 * a), bottom = (float) (9.8 * a);
            float outer = (float) (-slant * Math.min(1.0, a * 1.85));
            float inner = (float) (slant * Math.min(1.0, a * 1.85));
            if (a > 0.08) {
                float ry = Math.max(0.5f, (bottom - top) * 0.5f);
                canvas.fillOval(0, (top + bottom) * 0.5f, 15.5f, ry, f.sclera);
                float irW = (float) (24.0 * size * 0.52);
                float irH = (float) (25.0 * size * 0.5 * Math.min(1.0, a * 1.15));
                canvas.drawBitmapRegion(f.irisTexture,
                        f.irisX * bw, f.irisY * bh, f.irisW * bw, f.irisH * bh,
                        (float) gx - irW * 0.5f, (float) gy - irH * 0.5f, irW, irH);
                if (emo.equals("excited") && power > 0.35) {
                    canvas.fillOval((float) gx, (float) gy, 3.2f, 4.2f, 0xCCFFFDF8);
                }
            }
            float lashW = (float) (3.2 + Math.max(0.0, 1.0 - a) * 0.4);
            canvas.strokeQuad(-18.5f, outer + top * 0.58f, -4f, top * 1.42f - (smileEye ? 6f : 0f),
                    17.5f, inner + top * 0.52f, lashW, f.ink);
            if (a > 0.08) {
                canvas.strokeQuad(-8.5f, bottom * 0.78f, 0f, bottom + 0.8f, 8.5f, bottom * 0.78f,
                        1.05f * (float) Math.max(0.3, a), 0x887E3948);
            }
            double tear = rig.styleSprings[11].value;
            if (tear > 0.04) {
                int alpha = (int) Math.round(clamp(tear, 0, 1) * 0.75 * 255);
                canvas.fillOval(-8f, 9.5f, 5.2f, 2.6f, (alpha << 24) | 0xBFE8F5);
            }
            canvas.restore();
        }
        last.featurePasses++;
    }

    private void drawBrows(CanvasAdapter canvas, CharacterPack.Rig r, CharacterRigState rig, int bw, int bh,
                           float tiltDeg) {
        CharacterPack.Face f = r.face;
        float shiftX = (float) clamp(rig.headTurnX.value * 0.26, -f.shiftBoundX, f.shiftBoundX);
        float shiftY = (float) clamp(rig.headNodY.value * 0.22, -f.shiftBoundY, f.shiftBoundY);
        double lift = clamp(rig.styleSprings[3].value + rig.browLiftOffset.value, -9.0, 8.0);
        double brow = clamp(rig.styleSprings[2].value + rig.browAngleOffset.value, -12.0, 12.0);
        double asym = rig.styleSprings[12].value;
        canvas.save();
        canvas.translate(shiftX * 0.55f, shiftY * 0.55f);
        if (f.hasBrowClip) canvas.clipRect(f.browClipX * bw, f.browClipY * bh, f.browClipW * bw, f.browClipH * bh);
        for (int d : new int[]{1, -1}) {
            float y = (float) ((d == 1 ? f.browLeftY : f.browRightY) * bh - lift + d * asym * 0.65);
            float x = (d == 1 ? f.browLeftX : f.browRightX) * bw;
            canvas.strokeQuad(x - 18f * d, y + (float) (-brow * 0.85), x - 4f * d, y - 6.5f,
                    x + 15f * d, y + (float) (brow * 0.85), 1.9f + (float) Math.abs(brow) * 0.05f, f.browInk);
        }
        canvas.restore();
        last.featurePasses++;
    }

    private void drawMouth(CanvasAdapter canvas, CharacterPack.Rig r, CharacterRigState rig, int bw, int bh) {
        CharacterPack.Face f = r.face;
        float shiftX = (float) clamp(rig.headTurnX.value * 0.26, -f.shiftBoundX, f.shiftBoundX);
        float shiftY = (float) clamp(rig.headNodY.value * 0.22, -f.shiftBoundY, f.shiftBoundY);
        double speech = clamp(rig.talkOpen.value, 0, 1);
        double curve = rig.styleSprings[7].value;
        double gap = Math.max(0.0, rig.mouthOpenEffective);
        double width = Math.max(2.5, rig.mouthWidthEffective);
        double h = Math.max(gap, speech * 9.5);
        float mx = f.mouthX * bw + shiftX * 0.85f, my = f.mouthY * bh + shiftY * 0.88f;
        String emo = rig.emotion == null ? "idle" : rig.emotion;
        double power = rig.effectiveEmotionPower();
        double skew = emo.equals("smug") ? 4.5 * clamp(power, 0, 1.2) : 0.0;
        if ("round".equals(f.mouthStyle)) {
            if (h > 0.25) {
                canvas.fillOval(mx, my, (float) Math.min(12.0, width * 0.55), (float) Math.min(8.0, h * 0.55), f.mouthInner);
            }
            canvas.strokeQuad(mx - (float) width * 0.8f, my, mx, my + (float) (curve * 0.18) + (float) h * 0.18f,
                    mx + (float) width * 0.8f, my, 1.8f, f.ink);
        } else {
            if (h > 0.25) {
                canvas.fillOval(mx + (float) skew * 0.15f, my + 1.5f, (float) (width * 0.82),
                        (float) Math.min(9.0, h * 0.55), f.mouthInner);
            }
            float yL = my - (float) (curve * 0.30);
            canvas.strokeQuad(mx - (float) width, yL, mx + (float) skew * 0.2f,
                    my + (float) (curve * 0.5) + (float) h * 0.22f, mx + (float) width, yL,
                    1.7f + (float) Math.abs(curve) * 0.02f, f.ink);
        }
        last.mouthDraws++;
        last.featurePasses++;
    }

    /** Non-verbal humor accent (Stage 4 Phase D): pack-colored, pack-space, never requires new artwork. */
    private void drawHumorAccent(CanvasAdapter canvas, CharacterRigState rig, CharacterPack.Rig r,
                                 String routineId, int bw, int bh) {
        float phaseGain = "during".equals(rig.humorPhase()) ? 1f : 0.55f;
        float ax = r.bubbleX * bw + 30f + (float) (Math.sin(rig.time * 7.0) * 1.5 * phaseGain);
        float ay = r.bubbleY * bh + 16f;
        int accent = (r.face.browInk & 0x00FFFFFF) | 0xCC000000;
        int soft = (r.face.ink & 0x00FFFFFF) | 0x99000000;
        switch (routineId) {
            case "idea_spark" -> {
                float rad = 5.5f + 1.5f * phaseGain;
                for (int k = 0; k < 4; k++) {
                    double a = Math.PI / 4.0 + k * Math.PI / 2.0;
                    canvas.strokeQuad(ax, ay, ax + (float) Math.cos(a) * rad, ay + (float) Math.sin(a) * rad,
                            ax + (float) Math.cos(a) * rad * 1.85f, ay + (float) Math.sin(a) * rad * 1.85f,
                            1.5f, accent);
                }
            }
            case "awkward_pause", "frozen_fail", "silent_tsukkomi" -> {
                float dx = r.neckX * bw + 42f, dy = r.neckY * bh - 34f;
                canvas.fillOval(dx, dy + 4f * phaseGain, 2.7f, 4.4f, soft);
            }
            case "wry_chuckle", "look_away_laugh", "inside_joke_smile", "smug_pride", "exasperated_shake",
                    "side_glance_pause" -> {
                float my = r.face.mouthY * bh - 7f;
                float mx = r.face.mouthX * bw + 22f;
                canvas.strokeQuad(mx, my, mx + 4f * phaseGain, my - 3.5f, mx + 8f, my - 0.5f, 1.4f, accent);
                canvas.strokeQuad(mx + 2f, my + 4f, mx + 6f * phaseGain, my + 0.8f, mx + 10f, my + 3.4f, 1.2f, soft);
            }
            default -> {
                canvas.strokeQuad(ax, ay, ax + 3f, ay + 3f, ax + 6f, ay, 1.3f, accent);
            }
        }
        last.humorAccents++;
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
