package dev.muse.plus;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.ColorFilter;
import android.graphics.PixelFormat;
import android.graphics.drawable.Drawable;
import dev.engawa.character.CharacterRenderer;
import dev.engawa.character.NonverbalHumorContract;
import dev.engawa.character.PackValidator;
import dev.engawa.character.PortableCharacterPack;
import java.io.File;
import java.io.InputStream;
import java.util.Set;

/**
 * Developer-opt-in portable character host & Android {@link Drawable} wrapper (Phase 1, 2 & 6).
 *
 * <p>Guarantees:</p>
 * <ul>
 *   <li>Default OFF: active only when {@link CharacterAnimationFlags#mode(Store)} resolves to {@code V2}
 *       (debug builds only; release builds always fail closed to {@code LEGACY}).</li>
 *   <li>Instant rollback: setting {@code characterAnimationV2=false} returns immediately to {@link WebpMascot}.</li>
 *   <li>Zero edits needed in {@link MuseOverlay} or {@code CompanionPolicy} when swapping character packs.</li>
 *   <li>Clean memory release on swap, background hide, or {@code onTrimMemory}.</li>
 * </ul>
 */
final class PortableCharacterHost extends Drawable {
    private final Context appContext;
    private final Store store;
    private final PackValidator.SwapManager swapManager;
    private final AndroidCanvasAdapter canvasAdapter = new AndroidCanvasAdapter();
    private CharacterRenderer renderer;
    private File currentPackDir;
    private boolean released;

    PortableCharacterHost(Context context, Store store) {
        this.appContext = context.getApplicationContext();
        this.store = store;
        PortableCharacterPack initial = PortableCharacterPack.builtinItakoPack();
        this.swapManager = new PackValidator.SwapManager(initial);
        mountPack(initial, null);
    }

    boolean isEnabled() {
        return CharacterAnimationFlags.mode(store) == CharacterAnimationFlags.Mode.V2;
    }

    PortableCharacterPack activePack() {
        return swapManager.activePack();
    }

    CharacterRenderer renderer() {
        return renderer;
    }

    /** Atomically validates & swaps to a new character ZIP pack; keeps old pack untouched on failure. */
    PackValidator.ValidationResult swapFromZip(InputStream zipStream, String rootUri, File extractedDir) {
        return swapManager.trySwapFromZip(zipStream, rootUri, () -> {
            if (renderer != null) renderer.release();
            canvasAdapter.release();
        });
    }

    /** Atomically validates & swaps to a parsed pack (used by sample pack switcher & tests). */
    PackValidator.ValidationResult swapToPack(PortableCharacterPack candidate, Set<String> availablePaths, File localDir) {
        var result = swapManager.trySwapPack(candidate, availablePaths, () -> {
            if (renderer != null) renderer.release();
            canvasAdapter.release();
        });
        if (result.valid() && result.pack() != null) {
            mountPack(result.pack(), localDir);
        }
        return result;
    }

    private void mountPack(PortableCharacterPack pack, File localDir) {
        released = false;
        currentPackDir = localDir;
        renderer = CharacterRenderer.Factory.create(pack);
        canvasAdapter.loadPack(pack, appContext.getAssets(), localDir);
        invalidateSelf();
    }

    void applyEmbodiedAction(String actionId, double intensity, long nowMs) {
        if (!released && renderer != null) {
            renderer.applyAction(actionId, intensity, nowMs);
        }
    }

    void applyHumorPlan(NonverbalHumorContract.StagedHumorPlan plan, long nowMs) {
        if (released || renderer == null || plan == null || !plan.playable() || plan.expression() == null) return;
        renderer.applyAction(plan.expression().semanticActionId, plan.normalizedIntensity(), nowMs);
    }

    void setLipSync(boolean speaking, float openLevel) {
        if (!released && renderer != null) renderer.setLipSync(speaking, openLevel);
    }

    void applyRuntimeBudget(RuntimeBudget.Outputs out) {
        if (released || renderer == null || out == null) return;
        renderer.setLowPower(out.conserveBattery() || out.tier() != RuntimeBudget.Tier.FULL);
        renderer.setPaused(out.observationPaused());
    }

    boolean step(double dtSec) {
        if (released || renderer == null) return false;
        boolean stepped = renderer.step(dtSec);
        if (stepped) invalidateSelf();
        return stepped;
    }

    long estimatedBitmapBytes() {
        return canvasAdapter.estimatedBitmapBytes();
    }

    void release() {
        released = true;
        if (renderer != null) renderer.release();
        canvasAdapter.release();
    }

    @Override public void draw(Canvas canvas) {
        if (released || renderer == null || canvas == null) return;
        var b = getBounds();
        if (b.width() <= 0 || b.height() <= 0) return;
        canvasAdapter.bind(canvas);
        renderer.render(canvasAdapter, b.width(), b.height());
        canvasAdapter.bind(null);
    }

    @Override public void setAlpha(int alpha) {}
    @Override public void setColorFilter(ColorFilter colorFilter) {}
    @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
}
