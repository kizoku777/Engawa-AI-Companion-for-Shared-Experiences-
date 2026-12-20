package dev.muse.plus;

import android.content.res.AssetManager;
import android.graphics.Canvas;
import android.graphics.Rect;
import dev.engawa.anim.AndroidCharacterCanvas;
import dev.engawa.anim.CharacterPack;
import dev.engawa.anim.CharacterPackException;
import dev.engawa.anim.CharacterPackLoader;
import dev.engawa.anim.CharacterPackRegistry;
import dev.engawa.anim.CharacterPackSource;
import dev.engawa.anim.CharacterRigState;
import dev.engawa.anim.PortableActionResolver;
import dev.engawa.anim.Stage4CharacterRenderer;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.Locale;

/**
 * Minimal Android product glue for the debug-only Stage 4 portable character pack path.
 * Default OFF; legacy WebpMascot remains authoritative when flags are off or a pack fails to load.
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
    private String stage = "idle";
    private String mouth = "";
    private boolean speaking;
    private float amplitude = 1f;
    private long lastDrawNs = -1L;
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

    /** Returns null unless debug + V2 master + Stage4 + portable flags are all enabled. */
    static PortableCharacterController create(AssetManager assets, Store store) {
        if (assets == null || !CharacterAnimationFlags.portablePack(store)) return null;
        CharacterPackRegistry reg = new CharacterPackRegistry(new AssetPackSource(assets), "characters");
        String requested = CharacterAnimationFlags.packId(store);
        PortableCharacterController c = new PortableCharacterController(assets, reg);
        if (!c.switchPack(requested)) {
            // If the requested pack failed, fall back to bundled default if possible; otherwise inactive→LEGACY.
            if (!"itako".equals(requested) && c.switchPack("itako")) {
                // lastError remains available for diagnostics.
            } else {
                return null; // caller never attaches → WebpMascot legacy path stays 100% unchanged
            }
        }
        return c;
    }

    boolean active() { return pack != null && renderer != null; }
    String packId() { return pack == null ? "" : pack.characterId; }
    String lastError() { return registry.lastError(); }
    String lastErrorPackId() { return registry.lastErrorPackId(); }
    CharacterRigState rig() { return rig; }
    CharacterPack pack() { return pack; }
    long frames() { return frames; }
    int maxFps() { return maxFps; }

    /** Loads/switches pack safely; on failure keeps last-good pack/renderer (or stays inactive→LEGACY). */
    boolean switchPack(String packId) {
        boolean ok = registry.load(packId);
        CharacterPack p = registry.current();
        if (p == null) return false;
        if (!ok && p == pack) return false; // last-good kept, current renderer untouched
        if (p != pack) {
            pack = p;
            renderer = new Stage4CharacterRenderer(pack);
            canvasAdapter = new AndroidCharacterCanvas(assets, pack);
            rig.resetAll();
            rig.setStage4Mode(true);
            applyPackSprings();
            expression = pack.defaultExpression;
        }
        selectedPackId = packId;
        return ok;
    }

    private void applyPackSprings() {
        // Pack provides physics coefficients (rig.json springs); validated finite/positive by the loader.
        rig.setStage4Mode(true);
        if (pack != null) rig.applyPackSpringConfig(pack.rig.springs);
    }

    void setLowPower(boolean low) { lowPower = low; rig.setLowPower(low); }
    boolean lowPower() { return lowPower; }

    void setMaxFps(int fps) { maxFps = fps >= 30 ? 60 : 30; }
    long frameIntervalMs() { return lowPower || maxFps <= 30 ? 33L : 16L; }

    void update(String expression, String stage, boolean speaking, String mouth, float amplitude, long nowMs) {
        if (!active()) return;
        this.expression = normalizeExpression(expression);
        this.stage = stage == null ? "" : stage;
        this.speaking = speaking;
        this.mouth = mouth == null ? "" : mouth;
        this.amplitude = Math.max(0f, Math.min(1.2f, amplitude));
        if (lastStepMs < 0) lastStepMs = nowMs;
        double dt = Math.max(0.001, Math.min(0.05, (nowMs - lastStepMs) / 1000.0));
        lastStepMs = nowMs;
        if (rig.stopped || rig.paused) return;
        rig.setEmotion(styleFor(expression), Math.max(0.2, Math.min(1.2, amplitude)));
        double talk = speaking ? ("talk_large".equals(mouth) ? 0.9 : "talk_small".equals(mouth) ? 0.55 : 0.75) : 0.0;
        rig.talkManaged = true;
        rig.setTalkLevel(talk * Math.max(0.25, Math.min(1.0, amplitude > 0 ? amplitude : 0.25)));
        rig.step(dt);
    }

    private String normalizeExpression(String raw) {
        if (pack == null) return "idle";
        if (raw == null) return pack.defaultExpression;
        String s = raw.toLowerCase(Locale.ROOT);
        int slash = s.lastIndexOf('/');
        if (slash >= 0) s = s.substring(slash + 1);
        if (s.endsWith(".webp")) s = s.substring(0, s.length() - 5);
        if (s.endsWith(".png")) s = s.substring(0, s.length() - 4);
        // direct style -> alias -> pack fallback -> pack default (never character-specific Java)
        return PortableActionResolver.resolveExpressionStyle(pack, s);
    }

    private String styleFor(String expr) {
        if ("happy".equals(expr) || "laugh".equals(expr) || "blush".equals(expr)) return "happy";
        if ("surprise".equals(expr)) return "surprise";
        if ("sad".equals(expr) || "worry".equals(expr) || "cry".equals(expr)) return "sad";
        if ("tear".equals(expr)) return "tear";
        if ("sleep".equals(expr) || "sleepy".equals(expr)) return "sleep";
        if ("relaxed".equals(expr) || "tea".equals(expr) || "rest".equals(expr)) return "relaxed";
        if ("curious".equals(expr) || "think".equals(expr)) return "curious";
        if ("serious".equals(expr)) return "serious";
        if ("focus".equals(expr) || "read".equals(expr)) return "focus";
        return "idle";
    }

    /** Applies a semantic legacy action id through the pack's own motion/fallback mapping. */
    boolean onAction(String actionId, Integer variation, long nowMs) {
        if (!active()) return false;
        var res = PortableActionResolver.apply(pack, rig, actionId, variation, true);
        return res != null;
    }

    void draw(Canvas canvas, Rect bounds, long nowMs) {
        if (!active() || canvas == null || bounds == null || bounds.width() <= 0 || bounds.height() <= 0) return;
        // If update() already stepped at this timestamp, do not advance time a second time for the same frame.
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
            // Fail closed for this frame; caller keeps last rendered legacy/next frame retries.
        } finally {
            canvas.restoreToCount(save);
        }
    }

    long renderFailures() { return renderFailures; }
    String selectedPackId() { return selectedPackId == null ? "" : selectedPackId; }
    float bubbleAnchorX() { return renderer == null ? 0f : renderer.bubbleAnchorX(); }
    float bubbleAnchorY() { return renderer == null ? 0f : renderer.bubbleAnchorY(); }

    /** Bounded AssetManager source restricted to characters/<packId>/; rejects path escapes and huge reads. */
    static final class AssetPackSource implements CharacterPackSource {
        private final AssetManager assets;
        AssetPackSource(AssetManager assets) { this.assets = assets; }

        @Override public byte[] read(String relativePath) throws IOException {
            if (!CharacterPackLoader.safeRelativePath(relativePath)) throw new IOException("unsafe path");
            String assetPath = relativePath; // registry already prefixes characters/<packId>/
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
