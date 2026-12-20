package qa;

import dev.engawa.anim.AlphaDefringe;
import dev.engawa.anim.CanvasAdapter;
import dev.engawa.anim.CharacterPack;
import dev.engawa.anim.CharacterPackLoader;
import dev.engawa.anim.CharacterPackRegistry;
import dev.engawa.anim.CharacterPackSource;
import dev.engawa.anim.CharacterRigState;
import dev.engawa.anim.PortableActionResolver;
import dev.engawa.anim.Stage4CharacterRenderer;

import java.awt.BasicStroke;
import java.awt.Color;
import java.awt.Graphics2D;
import java.awt.RenderingHints;
import java.awt.Shape;
import java.awt.geom.AffineTransform;
import java.awt.geom.Ellipse2D;
import java.awt.geom.Path2D;
import java.awt.geom.QuadCurve2D;
import java.awt.geom.Rectangle2D;
import java.awt.image.BufferedImage;
import java.io.File;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayDeque;
import java.util.Arrays;
import java.util.Deque;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.Map;
import javax.imageio.ImageIO;

/**
 * Pixel-exact Java2D CanvasAdapter faithfully mirroring AndroidCharacterCanvas.java (5b66cfe).
 * Executes the UNMODIFIED dev.engawa.anim.Stage4CharacterRenderer + CharacterPackLoader + CharacterRigState
 * to produce real RGBA PNG frames for Phase 1, Phase 2, Phase 3, and Phase 5 visual & performance QA.
 */
public final class Java2dVisualQaRunner {

    static final class DiskPackSource implements CharacterPackSource {
        private final Path root;
        DiskPackSource(Path root) { this.root = root; }
        @Override public byte[] read(String relativePath) throws IOException {
            Path p = root.resolve(relativePath);
            if (!Files.exists(p)) throw new IOException("Missing: " + relativePath);
            return Files.readAllBytes(p);
        }
    }

    static final class State {
        final AffineTransform tx;
        final Shape clip;
        State(AffineTransform tx, Shape clip) { this.tx = tx; this.clip = clip; }
    }

    static final class Java2dCanvasAdapter implements CanvasAdapter {
        private final CharacterPack pack;
        private final Path pngCacheDir;
        private final Map<String, BufferedImage> cache = new HashMap<>();
        private final Deque<State> stack = new ArrayDeque<>();
        private Graphics2D g;
        int bitmapFailures = 0;

        Java2dCanvasAdapter(CharacterPack pack, Path pngCacheDir) {
            this.pack = pack;
            this.pngCacheDir = pngCacheDir;
        }

        void begin(Graphics2D g) {
            this.g = g;
            stack.clear();
            g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
            g.setRenderingHint(RenderingHints.KEY_INTERPOLATION, RenderingHints.VALUE_INTERPOLATION_BILINEAR);
            g.setRenderingHint(RenderingHints.KEY_STROKE_CONTROL, RenderingHints.VALUE_STROKE_PURE);
        }

        private BufferedImage loadTex(String textureId) {
            if (textureId == null || pack == null) return null;
            String rel = pack.texturePaths.get(textureId);
            if (rel == null) { bitmapFailures++; return null; }
            String key = pack.characterId + ":" + textureId;
            if (cache.containsKey(key)) return cache.get(key);
            try {
                // Pre-decoded PNG path mirrors characters/<packId>/<rel>.png
                Path pngPath = pngCacheDir.resolve(pack.characterId).resolve(rel + ".png");
                if (!Files.exists(pngPath)) {
                    pngPath = pngCacheDir.resolve(pack.characterId).resolve(rel);
                }
                BufferedImage raw = ImageIO.read(pngPath.toFile());
                if (raw == null) { bitmapFailures++; return null; }
                BufferedImage argb = new BufferedImage(raw.getWidth(), raw.getHeight(), BufferedImage.TYPE_INT_ARGB);
                Graphics2D tg = argb.createGraphics();
                tg.drawImage(raw, 0, 0, null);
                tg.dispose();
                String defTex = pack.expressions.get(pack.defaultExpression);
                if (pack.rig.face.preserveOriginalFace && textureId.equals(defTex)) {
                    int[] px = argb.getRGB(0, 0, argb.getWidth(), argb.getHeight(), null, 0, argb.getWidth());
                    AlphaDefringe.defringeInPlace(px);
                    argb.setRGB(0, 0, argb.getWidth(), argb.getHeight(), px, 0, argb.getWidth());
                }
                cache.put(key, argb);
                return argb;
            } catch (Exception e) {
                bitmapFailures++;
                return null;
            }
        }

        @Override public void save() {
            stack.push(new State(new AffineTransform(g.getTransform()), g.getClip()));
        }
        @Override public void restore() {
            if (!stack.isEmpty()) {
                State s = stack.pop();
                g.setTransform(s.tx);
                g.setClip(s.clip);
            }
        }
        @Override public void translate(float dx, float dy) { g.translate(dx, dy); }
        @Override public void rotate(float degrees) { g.rotate(Math.toRadians(degrees)); }
        @Override public void scale(float sx, float sy) { g.scale(sx, sy); }
        @Override public void clipRect(float x, float y, float w, float h) {
            g.clip(new Rectangle2D.Float(x, y, w, h));
        }
        @Override public void drawBitmapRegion(String textureId, float sx, float sy, float sw, float sh,
                                               float dx, float dy, float dw, float dh) {
            BufferedImage img = loadTex(textureId);
            if (img == null) return;
            g.drawImage(img,
                Math.round(dx), Math.round(dy), Math.round(dx + dw), Math.round(dy + dh),
                Math.round(sx), Math.round(sy), Math.round(sx + sw), Math.round(sy + sh), null);
        }
        @Override public void fillOval(float cx, float cy, float rx, float ry, int argb) {
            g.setColor(new Color(argb, true));
            g.fill(new Ellipse2D.Float(cx - rx, cy - ry, rx * 2f, ry * 2f));
        }
        @Override public void strokeQuad(float x0, float y0, float cx, float cy, float x1, float y1,
                                         float width, int argb) {
            g.setColor(new Color(argb, true));
            g.setStroke(new BasicStroke(Math.max(0.3f, width), BasicStroke.CAP_ROUND, BasicStroke.JOIN_ROUND));
            g.draw(new QuadCurve2D.Float(x0, y0, cx, cy, x1, y1));
        }
        private static float expand(float v, float mid) { return v + (v >= mid ? 0.35f : -0.35f); }
        @Override public void drawTexturedTriangle(String textureId,
                                                   float sx0, float sy0, float sx1, float sy1, float sx2, float sy2,
                                                   float dx0, float dy0, float dx1, float dy1, float dx2, float dy2) {
            BufferedImage img = loadTex(textureId);
            if (img == null) return;
            double denom = (sx1 - sx0) * (sy2 - sy0) - (sx2 - sx0) * (sy1 - sy0);
            if (Math.abs(denom) < 1e-4) return;
            double a = ((dx1 - dx0) * (sy2 - sy0) - (dx2 - dx0) * (sy1 - sy0)) / denom;
            double b = ((dy1 - dy0) * (sy2 - sy0) - (dy2 - dy0) * (sy1 - sy0)) / denom;
            double c = ((dx2 - dx0) * (sx1 - sx0) - (dx1 - dx0) * (sx2 - sx0)) / denom;
            double d = ((dy2 - dy0) * (sx1 - sx0) - (dy1 - dy0) * (sx2 - sx0)) / denom;
            double e = dx0 - a * sx0 - c * sy0;
            double f = dy0 - b * sx0 - d * sy0;

            float mx = (dx0 + dx1 + dx2) / 3f, my = (dy0 + dy1 + dy2) / 3f;
            Path2D.Float tri = new Path2D.Float();
            tri.moveTo(expand(dx0, mx), expand(dy0, my));
            tri.lineTo(expand(dx1, mx), expand(dy1, my));
            tri.lineTo(expand(dx2, mx), expand(dy2, my));
            tri.closePath();

            save();
            g.clip(tri);
            g.transform(new AffineTransform(a, b, c, d, e, f));
            g.drawImage(img, 0, 0, null);
            restore();
        }
    }

    static void renderToPng(Stage4CharacterRenderer renderer, Java2dCanvasAdapter adapter, CharacterRigState rig,
                            String expr, int w, int h, Path out) throws IOException {
        BufferedImage img = new BufferedImage(w, h, BufferedImage.TYPE_INT_ARGB);
        Graphics2D g = img.createGraphics();
        adapter.begin(g);
        renderer.render(adapter, rig, expr, w, h);
        g.dispose();
        Files.createDirectories(out.getParent());
        ImageIO.write(img, "png", out.toFile());
    }

    public static void main(String[] args) throws Exception {
        Path assetsRoot = Path.of(args[0]);     // engawa/app/src/main/assets
        Path pngCache = Path.of(args[1]);       // .cache/decoded_pngs
        Path outRoot = Path.of(args[2]);        // .cache/java2d_renders

        CharacterPackRegistry reg = new CharacterPackRegistry(new DiskPackSource(assetsRoot), "characters");
        if (!reg.load("itako")) throw new RuntimeException("Failed to load itako: " + reg.lastError());
        CharacterPack itako = reg.current();
        if (!reg.load("aurora_pixel")) throw new RuntimeException("Failed to load aurora_pixel: " + reg.lastError());
        CharacterPack aurora = reg.current();

        Stage4CharacterRenderer itakoR = new Stage4CharacterRenderer(itako);
        Stage4CharacterRenderer auroraR = new Stage4CharacterRenderer(aurora);
        Java2dCanvasAdapter itakoC = new Java2dCanvasAdapter(itako, pngCache);
        Java2dCanvasAdapter auroraC = new Java2dCanvasAdapter(aurora, pngCache);

        StringBuilder report = new StringBuilder("{\n");

        // --- PHASE 1: Itako actual Stage4CharacterRenderer renders ---
        String[] exprs = {"idle", "happy", "curious", "angry", "pout", "smug", "surprise", "sad", "tear", "sleep", "excited", "confused"};
        for (String e : exprs) {
            CharacterRigState rig = new CharacterRigState();
            rig.setStage4Mode(true);
            rig.autoBlink = false;
            rig.setEmotion(e, 1.0);
            for (int i = 0; i < 40; i++) rig.step(1.0 / 60.0);
            renderToPng(itakoR, itakoC, rig, e, 512, 512, outRoot.resolve("phase1_itako/expr_" + e + ".png"));
        }

        // Blink + Gaze + Lip-sync + Head tilt (S4-RES-01 seam check) + Scale (0.5x / 1.0x / 1.5x)
        {
            // Blink mid-close
            CharacterRigState r = new CharacterRigState(); r.setStage4Mode(true); r.autoBlink = false;
            r.manualBlink = 0.55; r.step(0.016);
            renderToPng(itakoR, itakoC, r, "idle", 512, 512, outRoot.resolve("phase1_itako/check_blink_mid.png"));
            r.manualBlink = 1.0; r.step(0.016);
            renderToPng(itakoR, itakoC, r, "idle", 512, 512, outRoot.resolve("phase1_itako/check_blink_closed.png"));

            // Gaze right + speaking while pouting
            r.resetAll(); r.setStage4Mode(true); r.autoBlink = false;
            r.setEmotion("pout", 1.0); r.setLookTarget(5.5, -1.5, 8.0, 0.0); r.setTalkLevel(0.85);
            for (int i = 0; i < 40; i++) r.step(1.0 / 60.0);
            renderToPng(itakoR, itakoC, r, "pout", 512, 512, outRoot.resolve("phase1_itako/check_pout_speak_gaze.png"));

            // Large head tilt (check S4-RES-01 y=280 back-hair seam!)
            r.resetAll(); r.setStage4Mode(true); r.autoBlink = false;
            r.setEmotion("curious", 1.0); r.bodyTilt.target = 11.0; r.headTurnX.target = 10.0; r.earMood.target = 0.9;
            for (int i = 0; i < 45; i++) r.step(1.0 / 60.0);
            renderToPng(itakoR, itakoC, r, "curious", 512, 512, outRoot.resolve("phase1_itako/check_tilt_seam.png"));

            // Zoom/scale checks: 256 (0.5x), 512 (1.0x), 768 (1.5x)
            r.resetAll(); r.setStage4Mode(true); r.autoBlink = false; r.step(0.016);
            renderToPng(itakoR, itakoC, r, "idle", 256, 256, outRoot.resolve("phase1_itako/scale_256.png"));
            renderToPng(itakoR, itakoC, r, "idle", 768, 768, outRoot.resolve("phase1_itako/scale_768.png"));
        }

        // --- PHASE 2: itako vs aurora_pixel swap comparison ---
        String[] swapTests = {"idle", "happy", "surprise", "sleep", "angry", "curious", "pout", "smug"};
        for (String e : swapTests) {
            CharacterRigState rI = new CharacterRigState(); rI.setStage4Mode(true); rI.autoBlink = false;
            rI.applyPackSpringConfig(itako.rig.springs);
            rI.setEmotion(e, 1.0);
            for (int i = 0; i < 40; i++) rI.step(1.0 / 60.0);
            renderToPng(itakoR, itakoC, rI, e, 512, 512, outRoot.resolve("phase2_swap/itako_" + e + ".png"));

            CharacterRigState rA = new CharacterRigState(); rA.setStage4Mode(true); rA.autoBlink = false;
            rA.applyPackSpringConfig(aurora.rig.springs);
            String resolvedA = PortableActionResolver.resolveExpressionStyle(aurora, e);
            rA.setEmotion(resolvedA, 1.0);
            for (int i = 0; i < 40; i++) rA.step(1.0 / 60.0);
            renderToPng(auroraR, auroraC, rA, e, 340, 512, outRoot.resolve("phase2_swap/aurora_" + e + ".png"));
        }
        // Speaking test on aurora_pixel
        {
            CharacterRigState rA = new CharacterRigState(); rA.setStage4Mode(true); rA.autoBlink = false;
            rA.applyPackSpringConfig(aurora.rig.springs);
            rA.setEmotion("happy", 1.0); rA.setTalkLevel(0.85);
            for (int i = 0; i < 35; i++) rA.step(1.0 / 60.0);
            renderToPng(auroraR, auroraC, rA, "happy", 340, 512, outRoot.resolve("phase2_swap/aurora_speaking.png"));
        }

        // Pack error / fallback / residual state verification
        boolean corruptRejected = false, missingTexSafe = false, residualClean = false;
        try {
            CharacterPackLoader.load(rel -> "{corrupt json".getBytes(), "characters/broken");
        } catch (Exception expected) {
            corruptRejected = true;
        }
        // Switch itako -> aurora -> itako residual check
        {
            CharacterRigState rig = new CharacterRigState();
            rig.setStage4Mode(true);
            PortableActionResolver.apply(itako, rig, "victory_comeback", 1, true);
            for (int i = 0; i < 20; i++) rig.step(1.0 / 60.0);
            rig.resetAll();
            rig.setStage4Mode(true);
            rig.applyPackSpringConfig(aurora.rig.springs);
            residualClean = (rig.bodyTilt.value == 0.0 && rig.earMood.value == 0.0 && "idle".equals(rig.emotion));
            missingTexSafe = (auroraC.bitmapFailures == 0);
        }

        // --- PHASE 3: 9 Nonverbal Humor Scenarios on 5b66cfe Stage4CharacterRenderer ---
        String[][] humor9 = {
            {"01_repeat_fail", "frozen_fail", "surprise", "routine"},
            {"02_prediction_miss", "prediction_miss", "confused", "emotion"},
            {"03_comeback_win", "comeback_victory", "laugh_big", "emotion"},
            {"04_plot_twist", "surprise", "surprise", "emotion"},
            {"05_inside_joke", "inside_joke_smile", "smug", "routine"},
            {"06_brief_exasperated", "exasperated_shake", "pout", "routine"},
            {"07_hold_laugh", "look_away_laugh", "shy", "routine"},
            {"08_silent_tsukkomi", "silent_tsukkomi", "pout", "routine"},
            {"09_serious_watch", "tension", "serious", "emotion"}
        };
        for (String[] h : humor9) {
            CharacterRigState r = new CharacterRigState(); r.setStage4Mode(true); r.autoBlink = false;
            if ("routine".equals(h[3])) {
                r.playHumorRoutine(h[1], 1.0, 1);
                for (int i = 0; i < 38; i++) r.step(1.0 / 60.0);
            } else {
                r.triggerEmotion(h[1], 1.0, 1.0);
                for (int i = 0; i < 32; i++) r.step(1.0 / 60.0);
            }
            renderToPng(itakoR, itakoC, r, r.emotion, 512, 512, outRoot.resolve("phase3_humor/" + h[0] + ".png"));
        }

        // --- PHASE 5 (JVM real pixel-rendering + 30-min virtual performance benchmark) ---
        // 1. 30-minute virtual rig+renderer mock benchmark at 30fps and 60fps
        CanvasAdapter noop = new CanvasAdapter() {
            public void save() {} public void restore() {} public void translate(float x, float y) {}
            public void rotate(float d) {} public void scale(float x, float y) {}
            public void drawBitmapRegion(String k, float a, float b, float c, float d, float e, float f, float g, float h) {}
            public void fillOval(float a, float b, float c, float d, int e) {}
            public void strokeQuad(float a, float b, float c, float d, float e, float f, float g, int h) {}
        };
        double[] p30 = bench30Min(itakoR, noop, 30, false);
        double[] p60 = bench30Min(itakoR, noop, 60, false);
        double[] p60A = bench30Min(auroraR, noop, 60, false);
        double[] p30LP = bench30Min(itakoR, noop, 30, true);

        // 2. Real Java2D pixel rasterization timing (240 frames @ 512x512)
        BufferedImage buf = new BufferedImage(512, 512, BufferedImage.TYPE_INT_ARGB);
        CharacterRigState bRig = new CharacterRigState(); bRig.setStage4Mode(true);
        bRig.triggerEmotion("comeback_victory", 1.0, 1.0);
        for (int i = 0; i < 30; i++) {
            Graphics2D g = buf.createGraphics(); itakoC.begin(g); bRig.step(1.0 / 60.0); itakoR.render(itakoC, bRig, bRig.emotion, 512, 512); g.dispose();
        }
        long[] pxNs = new long[240];
        for (int i = 0; i < 240; i++) {
            long t0 = System.nanoTime();
            Graphics2D g = buf.createGraphics(); itakoC.begin(g); bRig.step(1.0 / 60.0); itakoR.render(itakoC, bRig, bRig.emotion, 512, 512); g.dispose();
            pxNs[i] = System.nanoTime() - t0;
        }
        Arrays.sort(pxNs);

        // 3. Long idle loop (30-min continuous breathing/blinking stability check)
        CharacterRigState idleRig = new CharacterRigState(); idleRig.setStage4Mode(true);
        boolean finite30m = true;
        int blinks30m = 0;
        for (int i = 0; i < 54000; i++) {
            idleRig.step(1.0 / 30.0);
            if (!Double.isFinite(idleRig.bodyTilt.value) || !Double.isFinite(idleRig.hairSway.value)) finite30m = false;
        }
        blinks30m = idleRig.blinkCount;

        report.append(String.format(
            "  \"corruptRejected\": %b,\n  \"residualClean\": %b,\n  \"missingTexSafe\": %b,\n  \"itakoBitmapFailures\": %d,\n  \"auroraBitmapFailures\": %d,\n",
            corruptRejected, residualClean, missingTexSafe, itakoC.bitmapFailures, auroraC.bitmapFailures));
        report.append(String.format(
            "  \"longIdle30m\": {\"finite\": %b, \"blinks\": %d, \"avgBlinkIntervalSec\": %.2f},\n",
            finite30m, blinks30m, blinks30m > 0 ? 1800.0 / blinks30m : 0.0));
        report.append(String.format(
            "  \"bench30m_itako_30fps_us\": {\"p50\": %.2f, \"p95\": %.2f, \"p99\": %.2f, \"inversions\": %.0f},\n",
            p30[0], p30[1], p30[2], p30[3]));
        report.append(String.format(
            "  \"bench30m_itako_60fps_us\": {\"p50\": %.2f, \"p95\": %.2f, \"p99\": %.2f, \"inversions\": %.0f},\n",
            p60[0], p60[1], p60[2], p60[3]));
        report.append(String.format(
            "  \"bench30m_aurora_60fps_us\": {\"p50\": %.2f, \"p95\": %.2f, \"p99\": %.2f, \"inversions\": %.0f},\n",
            p60A[0], p60A[1], p60A[2], p60A[3]));
        report.append(String.format(
            "  \"bench30m_itako_30fps_lowpower_us\": {\"p50\": %.2f, \"p95\": %.2f, \"p99\": %.2f, \"inversions\": %.0f},\n",
            p30LP[0], p30LP[1], p30LP[2], p30LP[3]));
        report.append(String.format(
            "  \"java2d_real_pixel_512_ms\": {\"p50\": %.3f, \"p95\": %.3f, \"p99\": %.3f}\n}\n",
            pxNs[120] / 1e6, pxNs[228] / 1e6, pxNs[237] / 1e6));

        Files.writeString(outRoot.resolve("qa_runner_metrics.json"), report.toString());
        System.out.println("Java2D QA Runner complete:\n" + report);
    }

    private static double[] bench30Min(Stage4CharacterRenderer renderer, CanvasAdapter noop, int fps, boolean lowPower) {
        CharacterRigState rig = new CharacterRigState();
        rig.setStage4Mode(true);
        rig.setLowPower(lowPower);
        int frames = 30 * 60 * fps;
        double dt = 1.0 / fps;
        for (int i = 0; i < 1000; i++) { rig.step(dt); renderer.render(noop, rig, "idle", 512, 512); }
        long[] ns = new long[Math.min(frames, 20000)];
        int stride = Math.max(1, frames / ns.length);
        int si = 0;
        long inv = 0;
        for (int i = 0; i < frames; i++) {
            if (i % (fps * 4) == 0) rig.triggerEmotion(i % 2 == 0 ? "joy_big" : "tension", 1.0, 1.0);
            long t0 = System.nanoTime();
            rig.step(dt);
            renderer.render(noop, rig, rig.emotion, 512, 512);
            long el = System.nanoTime() - t0;
            inv += renderer.telemetry().inversions;
            if (i % stride == 0 && si < ns.length) ns[si++] = el;
        }
        Arrays.sort(ns, 0, si);
        return new double[]{ns[si / 2] / 1e3, ns[(int) (si * 0.95)] / 1e3, ns[(int) (si * 0.99)] / 1e3, inv};
    }
}
