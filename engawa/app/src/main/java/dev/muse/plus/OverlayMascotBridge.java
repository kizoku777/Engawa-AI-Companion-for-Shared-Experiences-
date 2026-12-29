package dev.muse.plus;

import android.content.Context;
import android.os.Handler;
import android.os.PowerManager;
import android.view.View;
import android.widget.TextView;
import java.util.function.BooleanSupplier;

/**
 * Coordinates the overlay's three visual rendering backends behind a single clean interface:
 * 1. PsdTachieDrawable (user-imported or private bundled standing-art PSD presets)
 * 2. PortableCharacterController (data-driven Hybrid 2.5D Rig / Stage4 Mesh packs via WebpMascot)
 * 3. Legacy WebpMascot (default fallback)
 *
 * Extracted from MuseOverlay to reduce God-class coupling without touching cognition, memory, or privacy logic.
 */
final class OverlayMascotBridge {
    private final Context ctx;
    private final Store store;
    private final Handler main;
    private WebpMascot mascot;
    private PsdTachieDrawable psdMascot;
    private volatile boolean destroyed;

    OverlayMascotBridge(Context ctx, Store store, Handler main) {
        this.ctx = ctx.getApplicationContext();
        this.store = store;
        this.main = main;
    }

    WebpMascot mascot() { return mascot; }
    PsdTachieDrawable psdMascot() { return psdMascot; }

    boolean psdPackActive() {
        return store.flag("usePsdTachie") && psdMascot != null && psdMascot.isReady();
    }

    boolean nativePack() {
        return mascot != null && (store.flag("useWebp") || store.text("characterPack", "").isEmpty());
    }

    void markDestroyed() {
        destroyed = true;
    }

    void loadAsync(PowerManager power, Runnable onCapsAndAttachPsd, Runnable onCapsAndAttachMascot) {
        new Thread(() -> {
            // 1. Optional PSD standing-art pack (local imported or private bundled debug assets)
            try {
                if (PsdLayerPack.hasAvailablePack(ctx)) {
                    if (PsdLayerPack.hasBundledAssets(ctx) && !store.prefs.contains("usePsdTachie")) {
                        store.prefs.edit().putBoolean("usePsdTachie", true).apply();
                    }
                    PsdTachieMapping mapping = PsdLayerPack.loadDefaultMapping(ctx);
                    PsdTachieDrawable psdArt = new PsdTachieDrawable(ctx, mapping);
                    main.post(() -> {
                        if (destroyed) return;
                        psdMascot = psdArt;
                        onCapsAndAttachPsd.run();
                    });
                }
            } catch (Exception | OutOfMemoryError failure) {
                android.util.Log.w("Engawa", "PSD tachie unavailable", failure);
            }

            // 2. Native WebP mascot + optional Hybrid 2.5D Rig / Stage4 portable pack controller
            try {
                BooleanSupplier interactive = power::isInteractive;
                WebpMascot art = new WebpMascot(ctx.getAssets(), interactive, 512);
                try {
                    if (CharacterAnimationFlags.portablePack(store)) {
                        PortableCharacterController portable = PortableCharacterController.create(ctx.getAssets(), store);
                        if (portable != null) art.attachPortable(portable);
                    }
                    if (CharacterAnimationFlags.externalPipeline(store)) {
                        var ext = ExternalAnimationPipeline.loadFromAssets(ctx.getAssets());
                        if (ext != null) art.attachExternalPipeline(ext);
                    }
                } catch (RuntimeException ignored) { /* fail closed to legacy WebpMascot */ }
                main.post(() -> {
                    if (destroyed) return;
                    mascot = art;
                    onCapsAndAttachMascot.run();
                });
            } catch (java.io.FileNotFoundException absent) {
                // Public builds use imported character packs or the fallback.
            } catch (Exception | OutOfMemoryError failure) {
                android.util.Log.w("Engawa", "Character assets unavailable", failure);
            }
        }, "EngawaArtwork").start();
    }

    /** Reloads runtime animation engine / character pack on the live overlay without touching cognitive state. */
    void reloadAnimationEngine(Runnable onReloaded) {
        if (store == null) return;
        new Thread(() -> {
            try {
                PortableCharacterController next = CharacterAnimationFlags.portablePack(store)
                        ? PortableCharacterController.create(ctx.getAssets(), store) : null;
                ExternalAnimationPipeline pipeline = CharacterAnimationFlags.externalPipeline(store)
                        ? ExternalAnimationPipeline.loadFromAssets(ctx.getAssets()) : null;
                boolean wantPsd = PsdLayerPack.hasAvailablePack(ctx);
                PsdTachieDrawable nextPsd = null;
                if (wantPsd && psdMascot == null) {
                    try {
                        nextPsd = new PsdTachieDrawable(ctx, PsdLayerPack.loadDefaultMapping(ctx));
                    } catch (Exception ignored) { }
                }
                final PsdTachieDrawable loadedPsd = nextPsd;
                main.post(() -> {
                    if (destroyed) return;
                    if (loadedPsd != null) psdMascot = loadedPsd;
                    if (mascot != null) {
                        PortableCharacterController prev = mascot.portable();
                        mascot.attachPortable(next);
                        mascot.attachExternalPipeline(pipeline);
                        if (prev != null && prev != next) prev.release();
                        mascot.invalidateSelf();
                    }
                    onReloaded.run();
                });
            } catch (RuntimeException ignored) { }
        }, "EngawaReloadAnim").start();
    }

    void attachActiveDrawable(TextView badge, boolean expanded, Runnable clearShownFrame) {
        if (badge == null || expanded) return;
        if (psdPackActive()) {
            badge.animate().cancel();
            badge.setTranslationY(0);
            badge.setBackground(psdMascot);
            badge.setText("");
            clearShownFrame.run();
        } else if (nativePack()) {
            badge.animate().cancel();
            badge.setTranslationY(0);
            badge.setBackground(mascot);
            badge.setText("");
            clearShownFrame.run();
        }
    }

    void applyRenderCaps(int[] caps) {
        boolean cadenceOn = RuntimeFlags.defaultOn(store, RuntimeFlags.RENDER_CADENCE);
        if (psdMascot != null && cadenceOn) {
            psdMascot.setRenderCaps(caps[0], caps[1], caps[2]);
        }
        if (mascot == null) return;
        mascot.setCadenceEnabled(cadenceOn);
        if (!cadenceOn) return;
        mascot.setRenderCaps(caps[0], caps[1], caps[2]);
    }

    void syncBubbleToneEmotion(String emo) {
        if (emo == null || emo.isEmpty()) return;
        if (mascot != null && mascot.portable() != null && mascot.portable().active()) {
            mascot.portable().rig().setEmotion(emo, 0.95);
        }
    }

    void forwardAction(String actionId, long nowMs) {
        if (mascot != null && mascot.portable() != null && mascot.portable().active()) {
            mascot.portable().onAction(actionId, null, nowMs);
        }
    }

    void renderFrame(TextView badge, String expression, String stage, long lifeElapsedMs,
                     boolean walk, boolean speaking, String mouth, boolean blink,
                     boolean breathing, boolean saving, float amplitude,
                     String facing, float facingAngle) {
        renderFrame(badge, expression, expression, stage, lifeElapsedMs, walk, speaking, mouth, blink,
                breathing, saving, amplitude, facing, facingAngle);
    }

    void renderFrame(TextView badge, String expression, String psdExpression, String stage, long lifeElapsedMs,
                     boolean walk, boolean speaking, String mouth, boolean blink,
                     boolean breathing, boolean saving, float amplitude,
                     String facing, float facingAngle) {
        if (psdPackActive()) {
            if (badge.getBackground() != psdMascot) {
                badge.setBackground(psdMascot);
                badge.setText("");
            }
            badge.setScaleY(1f);
            psdMascot.update(psdExpression == null ? expression : psdExpression,
                    stage, speaking, mouth, blink, breathing, saving, amplitude);
        } else if (nativePack()) {
            if (badge.getBackground() != mascot) {
                badge.setBackground(mascot);
                badge.setText("");
            }
            mascot.setFacing(facing, facingAngle);
            mascot.update(expression, stage, lifeElapsedMs, walk, speaking, mouth, blink, breathing, saving, amplitude);
        }
    }
}
