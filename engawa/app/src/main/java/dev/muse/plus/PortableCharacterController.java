package dev.muse.plus;

import android.content.res.AssetManager;
import android.graphics.Canvas;
import android.graphics.Rect;
import dev.engawa.anim.AndroidCharacterCanvas;
import dev.engawa.anim.CharacterPack;
import dev.engawa.anim.CharacterPackLoader;
import dev.engawa.anim.CharacterPackRegistry;
import dev.engawa.anim.CharacterPackSource;
import dev.engawa.anim.CharacterRigState;
import dev.engawa.anim.PortableActionResolver;
import dev.engawa.anim.Stage4CharacterRenderer;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;

/**
 * Android product glue for the Stage 4 portable character pack path.
 * The legacy WebpMascot remains authoritative when flags are off or a pack fails to load.
 * Pack swaps replace only visual rig/pack state: no cognitive/memory keys or Store rows are touched.
 */
final class PortableCharacterController {
    private final AssetManager assets;
    private final CharacterPackRegistry registry;
    private final CharacterRigState rig = new CharacterRigState();
    private CharacterPack pack;
    private Stage4CharacterRenderer renderer;
    private AndroidCharacterCanvas canvasAdapter;
    private String expression = "idle";
    private String lastAppliedEmotion = "";
    private double lastAppliedIntensity = -1.0;
    private String stage = "idle";
    private String mouth = "";
    private boolean speaking;
    private float amplitude = 1f;
    private long lastStepMs = -1L;
    private long frames, renderFailures;
    private String selectedPackId;
    private int maxFps = 60;
    private boolean lowPower;

    private PortableCharacterController(AssetManager assets, CharacterPackRegistry registry) {
        this.assets = assets;
        this.registry = registry;
        rig.setStage4Mode(true);
    }

    /** Returns null unless V2 master + Stage4 + portable flags are all enabled. */
    static PortableCharacterController create(AssetManager assets, Store store) {
        if (assets == null || !CharacterAnimationFlags.portablePack(store)) return null;
        CharacterPackRegistry reg = new CharacterPackRegistry(new AssetPackSource(assets), "characters");
        String requested = CharacterAnimationFlags.packId(store);
        PortableCharacterController c = new PortableCharacterController(assets, reg);
        if (!c.switchPack(requested)) {
            // Try the original Itako pack before unrelated characters if the override cannot load.
            if (!"itako".equals(requested) && c.switchPack("itako")) return c;
            List<String> discovered = discoverBundledPacks(assets, requested);
            if (!c.switchFirstAvailable(discovered)) {
                return null; // caller never attaches → WebpMascot legacy path stays 100% unchanged
            }
        }
        return c;
    }

    private static List<String> discoverBundledPacks(AssetManager assets, String skipId) {
        List<String> out = new ArrayList<>();
        try {
            String[] dirs = assets.list("characters");
            if (dirs != null) {
                Arrays.sort(dirs);
                for (String d : dirs) {
                    if (d != null && d.matches("[a-z0-9_]+") && !d.equals(skipId)) out.add(d);
                }
            }
        } catch (IOException ignored) { }
        return out;
    }

    boolean active() { return pack != null && renderer != null; }
    String packId() { return pack == null ? "" : pack.characterId; }
    String lastError() { return registry.lastError(); }
    String lastErrorPackId() { return registry.lastErrorPackId(); }
    CharacterRigState rig() { return rig; }
    CharacterPack pack() { return pack; }
    Stage4CharacterRenderer renderer() { return renderer; }
    long frames() { return frames; }
    int maxFps() { return maxFps; }

    /** Loads/switches pack safely; on failure keeps last-good pack/renderer (or stays inactive→LEGACY). */
    boolean switchPack(String packId) {
        boolean ok = registry.load(packId);
        CharacterPack p = registry.current();
        if (p == null) return false;
        if (!ok && p == pack) return false;
        if (p != pack) attachPack(p);
        selectedPackId = packId;
        return ok;
    }

    private boolean switchFirstAvailable(List<String> candidates) {
        if (!registry.loadFirstAvailable(candidates)) return false;
        CharacterPack p = registry.current();
        if (p == null) return false;
        attachPack(p);
        selectedPackId = p.characterId;
        return true;
    }

    private void attachPack(CharacterPack p) {
        if (canvasAdapter != null) canvasAdapter.clearCache();
        pack = p;
        renderer = new Stage4CharacterRenderer(pack);
        renderer.setUseBitmapMesh(true);
        canvasAdapter = new AndroidCharacterCanvas(assets, pack);
        rig.resetAll();
        rig.setStage4Mode(true);
        applyPackSprings();
        expression = pack.defaultExpression;
        lastAppliedEmotion = "";
        lastAppliedIntensity = -1.0;
    }

    private void applyPackSprings() {
        rig.setStage4Mode(true);
        if (pack != null) rig.applyPackSpringConfig(pack.rig.springs);
    }

    void setLowPower(boolean low) { lowPower = low; rig.setLowPower(low); }
    boolean lowPower() { return lowPower; }

    void setMaxFps(int fps) { maxFps = fps >= 30 ? 60 : 30; }
    long frameIntervalMs() { return lowPower || maxFps <= 30 ? 33L : 16L; }

    /**
     * QA-P0-06 fix: never collapse expressions through a hardcoded whitelist and never re-call
     * rig.setEmotion() on unchanged frames (preserves EmotionDynamics hold/decay/afterglow/interrupts).
     */
    void update(String expression, String stage, boolean speaking, String mouth, float amplitude, long nowMs) {
        if (!active()) return;
        String resolvedExpr = normalizeExpression(expression);
        this.expression = resolvedExpr;
        this.stage = stage == null ? "" : stage;
        this.speaking = speaking;
        this.mouth = mouth == null ? "" : mouth;
        this.amplitude = Math.max(0f, Math.min(1.2f, amplitude));
        if (lastStepMs < 0) lastStepMs = nowMs;
        double dt = Math.max(0.001, Math.min(0.05, (nowMs - lastStepMs) / 1000.0));
        lastStepMs = nowMs;
        if (rig.stopped || rig.paused) return;

        String targetEmotion = resolveRigEmotion(expression, resolvedExpr);
        double targetIntensity = Math.max(0.2, Math.min(1.2, this.amplitude));
        boolean emotionChanged = !targetEmotion.equals(lastAppliedEmotion);
        boolean intensityChanged = Math.abs(targetIntensity - lastAppliedIntensity) >= 0.08;
        if (emotionChanged || intensityChanged) {
            boolean applied = true;
            if (pack.rig.hasLayeredParts() && pack.rig.hybridPolicy.minExpressionDwellMs > 0) {
                applied = rig.requestExpressionSmooth(targetEmotion, targetIntensity,
                        pack.rig.hybridPolicy.minExpressionDwellMs, speaking);
            } else {
                rig.setEmotion(targetEmotion, targetIntensity);
            }
            if (applied) {
                lastAppliedEmotion = targetEmotion;
                lastAppliedIntensity = targetIntensity;
            }
        }
        double talk = speaking ? ("talk_large".equals(mouth) ? 0.9 : "talk_small".equals(mouth) ? 0.55 : 0.75) : 0.0;
        rig.talkManaged = true;
        rig.setTalkLevel(talk * Math.max(0.25, Math.min(1.0, this.amplitude > 0 ? this.amplitude : 0.25)));
        rig.step(dt);
    }

    /** Triggers a non-verbal co-viewing humor routine (e.g. silent_tsukkomi, wry_chuckle, idea_spark). */
    boolean onHumorRoutine(String routineId, double amplitude) {
        if (!active() || routineId == null || routineId.isEmpty()) return false;
        return rig.playHumorRoutine(routineId, amplitude) != null;
    }

    private String normalizeExpression(String raw) {
        if (pack == null) return "idle";
        if (raw == null) return pack.defaultExpression;
        String s = stripAssetToken(raw);
        return PortableActionResolver.resolveExpressionStyle(pack, s);
    }

    /** Preserves all 27 rig styles (never drops angry/pout/smug/confused/excited/shy to idle). */
    static String resolveRigEmotion(String rawExpression, String packResolvedStyle) {
        String token = stripAssetToken(rawExpression);
        if (!token.isEmpty() && CharacterRigState.STYLES.containsKey(token)) return token;
        if (packResolvedStyle != null && CharacterRigState.STYLES.containsKey(packResolvedStyle)) return packResolvedStyle;
        return "idle";
    }

    private static String stripAssetToken(String raw) {
        if (raw == null) return "";
        String s = raw.trim().toLowerCase(Locale.ROOT);
        int slash = s.lastIndexOf('/');
        if (slash >= 0) s = s.substring(slash + 1);
        if (s.endsWith(".webp")) s = s.substring(0, s.length() - 5);
        if (s.endsWith(".png")) s = s.substring(0, s.length() - 4);
        return s;
    }

    /** Applies a semantic legacy action id through the pack's own motion/fallback mapping. */
    boolean onAction(String actionId, Integer variation, long nowMs) {
        if (!active()) return false;
        var res = PortableActionResolver.apply(pack, rig, actionId, variation, true);
        if (res != null && rig.emotion != null) {
            lastAppliedEmotion = rig.emotion;
            lastAppliedIntensity = rig.emotionPower;
        }
        return res != null;
    }

    void draw(Canvas canvas, Rect bounds, long nowMs) {
        if (!active() || canvas == null || bounds == null || bounds.width() <= 0 || bounds.height() <= 0) return;
        double dt = 0.0;
        if (lastStepMs < 0) {
            lastStepMs = nowMs;
            dt = 0.001;
        } else if (nowMs != lastStepMs) {
            dt = Math.max(0.001, Math.min(0.05, (nowMs - lastStepMs) / 1000.0));
            lastStepMs = nowMs;
        }
        if (dt > 0.0 && !rig.stopped && !rig.paused) rig.step(dt);
        int save = canvas.save();
        try {
            canvas.translate(bounds.left, bounds.top);
            canvasAdapter.begin(canvas);
            renderer.render(canvasAdapter, rig, expression, bounds.width(), bounds.height());
            frames++;
        } catch (RuntimeException error) {
            renderFailures++;
        } finally {
            canvas.restoreToCount(save);
        }
    }

    void release() {
        if (canvasAdapter != null) canvasAdapter.clearCache();
        rig.stop();
        lastAppliedEmotion = "";
        lastAppliedIntensity = -1.0;
    }

    long renderFailures() { return renderFailures; }
    String selectedPackId() { return selectedPackId == null ? "" : selectedPackId; }
    float bubbleAnchorX() { return renderer == null ? 0f : renderer.bubbleAnchorX(); }
    float bubbleAnchorY() { return renderer == null ? 0f : renderer.bubbleAnchorY(); }
    CharacterPack.BubbleTheme bubbleTheme() { return renderer == null ? null : renderer.bubbleTheme(); }

    /** Bounded AssetManager source restricted to characters/<packId>/; rejects path escapes and huge reads. */
    static final class AssetPackSource implements CharacterPackSource {
        private final AssetManager assets;
        AssetPackSource(AssetManager assets) { this.assets = assets; }

        @Override public byte[] read(String relativePath) throws IOException {
            if (!CharacterPackLoader.safeRelativePath(relativePath)) throw new IOException("unsafe path");
            String assetPath = relativePath;
            try (InputStream in = assets.open(assetPath)) {
                ByteArrayOutputStream out = new ByteArrayOutputStream();
                byte[] buf = new byte[16384];
                int total = 0;
                for (int n; (n = in.read(buf)) != -1; ) {
                    total += n;
                    if (total > CharacterPackLoader.MAX_TOTAL_BYTES) throw new IOException("pack read limit exceeded");
                    out.write(buf, 0, n);
                }
                return out.toByteArray();
            }
        }
    }
}
