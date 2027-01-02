package dev.muse.plus;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.ColorFilter;
import android.graphics.Paint;
import android.graphics.PorterDuff;
import android.graphics.PorterDuffColorFilter;
import android.graphics.RadialGradient;
import android.graphics.Shader;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.os.SystemClock;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.List;

/**
 * Full-bleed immersive Veranda (縁側) with independent painted scene, grounded character layer,
 * soft contact shadow, emotion-aware speech bubble, progressive non-blocking tutorial hint,
 * unobtrusive observation status badge, dock controls, compact chat composer, and optional
 * experimental 2nd Tohoku Itako actor for live back-and-forth banter ("2人イタコ掛け合い").
 * Child indices 0..4 stay [sky, actor, bubble, dock, editor] for layout & snapshot compatibility.
 */
final class Veranda extends FrameLayout {
    private final Store store;
    final VerandaScene sky;
    private final TextView actor;
    final SpeechBubbleView bubble;
    private final LinearLayout dock;
    private final Composer editor;
    private final TextView hint;
    private final TextView statusPill;
    private final TextView actorB;
    private final TextView dualPill;
    private final TextView banterPill;
    private final ChatPanel chat;
    private final Paint shadowPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final SpeechExpressionDirector director = new SpeechExpressionDirector();
    private final DualItakoBanterCoordinator banter;

    private final PowerManager power;
    private WebpMascot art;
    private PsdTachieDrawable psdArt;
    private WebpMascot artB;
    private PsdTachieDrawable psdArtB;
    private boolean secondArtRequested;
    private boolean resumed, thinking, detached;
    private String shown = "";
    private String shownB = "";
    private int safeTop;
    private long blinkAt;
    private long blinkAtB;
    private int appliedTint = Color.TRANSPARENT;
    private ColorFilter activeTintFilter;
    private float cachedShadowRx = -1f;
    private Shader cachedShadowShader;
    private Shader cachedShadowInner;
    private final BodyMotion motion = new BodyMotion();
    private final BodyMotion motionB = new BodyMotion();
    private final Runnable hide = this::hideBubble;
    private VerandaTutorial.Step activeTutorialStep;

    // Dual-Itako banter presentation state
    private String banterFaceA = "";
    private String banterFaceB = "";
    private String banterActiveSpeaker = "";
    private long banterMouthUntilMs = 0L;

    Veranda(Context c, ChatPanel panel, LinearLayout controls) {
        super(c);
        chat = panel;
        dock = controls;
        store = Store.get(c);
        power = c.getSystemService(PowerManager.class);
        banter = new DualItakoBanterCoordinator(store, chat.speechOutput());
        setBackgroundColor(Ui.tabBar());

        // Child 0: Painted time-of-day / 4-season / weather Veranda scene
        sky = new VerandaScene(c, store.flag("verandaRain"));
        addView(sky, new LayoutParams(-1, -1));

        // Child 1: Character actor layer (grounded on veranda floor/zabuton)
        actor = Ui.text(c, "• ᴗ •", 38, Ui.wood());
        actor.setGravity(Gravity.CENTER);
        actor.setBackground(Ui.outlined(c, Ui.bubbleBg(), Ui.border(), 999));
        actor.setContentDescription("キャラクターに話しかける");
        actor.setOnClickListener(v -> compose());
        actor.setOnLongClickListener(v -> { react("pet"); return true; });
        addView(actor);

        // Child 2: Emotion-aware warm washi speech bubble (expandable, dismissible, history-linked)
        bubble = new SpeechBubbleView(c);
        bubble.setTextSizeSp(store.number("bubbleText", 15));
        bubble.setActions(new SpeechBubbleView.Actions() {
            @Override public void onDismiss() {
                banter.interrupt();
                clearBanterState();
                hideBubble();
            }
            @Override public void onOpenHistory() { history(); }
            @Override public void onExpandChanged(boolean expanded) {
                removeCallbacks(hide);
                if (!expanded && !thinking && !banter.isPlaying() && bubble.getVisibility() == VISIBLE) {
                    long ms = SpeechBubbleStyle.readingDurationMs(bubble.currentText(), bubble.currentEmotion(), false);
                    if (ms > 0) postDelayed(hide, ms);
                }
                requestLayout();
            }
        });
        addView(bubble);
        bubble.setVisibility(GONE);

        // Child 3: Bottom floating dock (together pill + frosted 5-tab bar)
        addView(dock, new LayoutParams(-1, -2, Gravity.BOTTOM));

        // Child 4: Compact tap-to-chat Composer bar
        editor = new Composer(c, this::send, this::close);
        addView(editor, new LayoutParams(-1, -2, Gravity.BOTTOM));
        editor.setVisibility(GONE);

        // Child 5: Progressive non-blocking interactive tutorial chip (1 hint at a time)
        hint = Ui.chip(c, "", Ui.bubbleBg(), Ui.wood());
        hint.setBackground(Ui.outlined(c, Ui.bubbleBg(), Ui.border(), 18));
        hint.setOnClickListener(v -> {
            if (activeTutorialStep != null) {
                VerandaTutorial.markDone(store.prefs, activeTutorialStep);
            }
            refreshTutorialHint();
        });
        addView(hint, new LayoutParams(-2, -2));

        // Child 6: Small clear observation state pill (Issue #5 §8.1: never rely on acting alone)
        statusPill = Ui.chip(c, "", Ui.bubbleBg(), Ui.muted());
        statusPill.setTextSize(11);
        statusPill.setBackground(Ui.outlined(c, Ui.bubbleBg(), Ui.border(), 16));
        statusPill.setContentDescription("観察の状態を確認・切り替え");
        statusPill.setOnClickListener(v -> {
            if (getContext() instanceof MainActivity host) {
                host.toggleQuickObservationPause();
                refreshControls();
            }
        });
        addView(statusPill, new LayoutParams(-2, -2));

        // Child 7: Experimental 2nd Tohoku Itako actor (mirrored to face Itako A)
        actorB = Ui.text(c, "• ᴗ •", 38, Ui.wood());
        actorB.setGravity(Gravity.CENTER);
        actorB.setBackground(Ui.outlined(c, Ui.bubbleBg(), Ui.border(), 999));
        actorB.setContentDescription("2人目のイタコさんに話しかける");
        actorB.setScaleX(-1f);
        actorB.setOnClickListener(v -> compose());
        actorB.setOnLongClickListener(v -> {
            triggerVerandaBanter();
            return true;
        });
        addView(actorB);

        // Child 8: 1-tap Dual-Itako toggle pill at top-left
        dualPill = Ui.chip(c, "", Ui.bubbleBg(), Ui.wood());
        dualPill.setTextSize(11);
        dualPill.setContentDescription("2人のイタコさん掛け合いモードを切り替え");
        dualPill.setOnClickListener(v -> {
            boolean next = !DualItakoBanterCoordinator.enabled(store);
            DualItakoBanterCoordinator.setEnabled(store, next);
            if (MuseOverlay.active != null) MuseOverlay.active.onDualItakoModeChanged(next);
            applyDualModeChange(next);
        });
        addView(dualPill, new LayoutParams(-2, -2));

        // Child 9: 1-tap banter trigger pill shown alongside dualPill when Dual-Itako mode is ON
        banterPill = Ui.chip(c, "掛け合い", Ui.accentSoft(), Ui.accentInk());
        banterPill.setTextSize(11);
        banterPill.setContentDescription("2人のイタコさんの掛け合いを見る");
        banterPill.setOnClickListener(v -> triggerVerandaBanter());
        addView(banterPill, new LayoutParams(-2, -2));

        refreshDualPills();
        refreshTutorialHint();
        refreshStatusPill();

        setOnApplyWindowInsetsListener((v, insets) -> {
            var bars = insets.getInsets(WindowInsets.Type.systemBars()
                    | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
            safeTop = bars.top;
            setPadding(bars.left, 0, bars.right, bars.bottom);
            requestLayout();
            return insets;
        });

        loadPrimaryActorArt(c);
        if (DualItakoBanterCoordinator.enabled(store)) {
            ensureSecondActorArtLoaded();
        }
    }

    private void loadPrimaryActorArt(Context c) {
        if (store.flag("usePsdTachie") && PsdLayerPack.hasAvailablePack(c)) {
            Context appCtx = c.getApplicationContext();
            new Thread(() -> {
                try {
                    PsdTachieMapping mapping = PsdLayerPack.loadDefaultMapping(appCtx);
                    PsdTachieDrawable drawable = new PsdTachieDrawable(appCtx, mapping);
                    new Handler(Looper.getMainLooper()).post(() -> {
                        if (detached || !drawable.isReady()) return;
                        psdArt = drawable;
                        actor.setBackground(psdArt);
                        actor.setText("");
                        syncAmbientTint();
                        psdArt.invalidateSelf();
                    });
                } catch (Exception | OutOfMemoryError ignored) { /* fallback to WebpMascot */ }
            }, "VerandaPsdArt").start();
        }
        if (store.text("characterPack", "").isEmpty() || store.flag("useWebp")) {
            var assets = c.getAssets();
            new Thread(() -> {
                try {
                    var drawable = new WebpMascot(assets, () -> resumed && isShown() && (power == null || power.isInteractive()), 1024);
                    new Handler(Looper.getMainLooper()).post(() -> {
                        if (detached) return;
                        art = drawable;
                        if (!(store.flag("usePsdTachie") && psdArt != null && psdArt.isReady())) {
                            actor.setBackground(art);
                            actor.setText("");
                        }
                        syncAmbientTint();
                        art.invalidateSelf();
                    });
                } catch (Exception | OutOfMemoryError absent) { /* Keep imported PNG or warm neutral fallback. */ }
            }, "VerandaArt").start();
        }
    }

    private void ensureSecondActorArtLoaded() {
        if (secondArtRequested || detached) return;
        secondArtRequested = true;
        Context c = getContext();
        if (store.flag("usePsdTachie") && PsdLayerPack.hasAvailablePack(c)) {
            Context appCtx = c.getApplicationContext();
            new Thread(() -> {
                try {
                    PsdTachieMapping mapping = PsdLayerPack.loadDefaultMapping(appCtx);
                    PsdTachieDrawable drawable = new PsdTachieDrawable(appCtx, mapping);
                    new Handler(Looper.getMainLooper()).post(() -> {
                        if (detached || !drawable.isReady()) return;
                        psdArtB = drawable;
                        if (activeTintFilter != null) psdArtB.setColorFilter(activeTintFilter);
                        actorB.setBackground(psdArtB);
                        actorB.setText("");
                        psdArtB.invalidateSelf();
                    });
                } catch (Exception | OutOfMemoryError ignored) { /* fallback to WebpMascot */ }
            }, "VerandaPsdArtB").start();
        }
        if (store.text("characterPack", "").isEmpty() || store.flag("useWebp")) {
            var assets = c.getAssets();
            new Thread(() -> {
                try {
                    var drawable = new WebpMascot(assets,
                            () -> resumed && isShown() && DualItakoBanterCoordinator.enabled(store)
                                    && (power == null || power.isInteractive()),
                            768);
                    new Handler(Looper.getMainLooper()).post(() -> {
                        if (detached) return;
                        artB = drawable;
                        if (activeTintFilter != null) artB.setColorFilter(activeTintFilter);
                        if (!(store.flag("usePsdTachie") && psdArtB != null && psdArtB.isReady())) {
                            actorB.setBackground(artB);
                            actorB.setText("");
                        }
                        artB.invalidateSelf();
                    });
                } catch (Exception | OutOfMemoryError ignored) { /* Keep imported PNG or warm neutral fallback. */ }
            }, "VerandaArtB").start();
        }
    }

    void onDualItakoModeChanged(boolean enabled) { applyDualModeChange(enabled); }

    private void applyDualModeChange(boolean enabled) {
        banter.withdrawConsent();
        clearBanterState();
        if (enabled) {
            ensureSecondActorArtLoaded();
            refreshDualPills();
            requestLayout();
            banter.playIntroBanter(createBanterListener(false));
        } else {
            hideBubble();
            refreshDualPills();
            requestLayout();
        }
    }

    void triggerVerandaBanter() {
        if (!DualItakoBanterCoordinator.enabled(store)) {
            DualItakoBanterCoordinator.setEnabled(store, true);
            if (MuseOverlay.active != null) MuseOverlay.active.onDualItakoModeChanged(true);
            ensureSecondActorArtLoaded();
            refreshDualPills();
            requestLayout();
        }
        director.onResumeSession();
        String memCtx = chat.isSaveEnabled() ? chat.buildBanterMemoryContext("縁側 お茶 掛け合い") : "";
        banter.triggerBanter("縁側での2人イタコ掛け合い", "", memCtx, "", "雑談",
                true, createBanterListener(false));
    }

    private void clearBanterState() {
        thinking = false;
        banterFaceA = "";
        banterFaceB = "";
        banterActiveSpeaker = "";
        banterMouthUntilMs = 0L;
    }

    private void refreshDualPills() {
        Context c = getContext();
        boolean dual = DualItakoBanterCoordinator.enabled(store);
        boolean hideChrome = editing();
        actorB.setVisibility(dual ? VISIBLE : GONE);

        dualPill.setText(dual ? "2人イタコ ON" : "2人イタコ");
        dualPill.setTextColor(dual ? Ui.accentInk() : Ui.wood());
        dualPill.setBackground(Ui.outlined(c,
                dual ? Ui.accentSoft() : Ui.bubbleBg(),
                dual ? Ui.accentInk() : Ui.border(), 16));
        dualPill.setVisibility(hideChrome ? GONE : VISIBLE);

        banterPill.setText("掛け合い");
        banterPill.setTextColor(Ui.wood());
        banterPill.setBackground(Ui.outlined(c, Ui.bubbleBg(), Ui.border(), 16));
        banterPill.setVisibility((dual && !hideChrome) ? VISIBLE : GONE);
    }

    /** Refreshes all UI chrome smoothly on live TimeTheme changes without losing input or conversation. */
    void refreshTheme() {
        Context c = getContext();
        setBackgroundColor(Ui.tabBar());
        bubble.refreshTheme();
        editor.refreshTheme();
        hint.setBackground(Ui.outlined(c, Ui.bubbleBg(), Ui.border(), 18));
        hint.setTextColor(Ui.wood());
        refreshDualPills();
        refreshStatusPill();
        refreshControls();
        refreshDockTabs();
        sky.syncClock();
        syncAmbientTint();
        invalidate();
    }

    private void refreshDockTabs() {
        if (dock.getChildCount() < 3 || !(dock.getChildAt(2) instanceof LinearLayout wrapper)) return;
        wrapper.setBackgroundColor(Ui.tabBar());
        if (wrapper.getChildCount() > 0) wrapper.getChildAt(0).setBackgroundColor(Ui.border());
        if (wrapper.getChildCount() > 1 && wrapper.getChildAt(1) instanceof LinearLayout bar) {
            Context c = getContext();
            for (int i = 0; i < bar.getChildCount(); i++) {
                if (bar.getChildAt(i) instanceof android.widget.Button b) {
                    boolean active = b.isSelected();
                    b.setBackground(active ? Ui.background(c, Ui.accentSoft(), 20) : null);
                    int tint = active ? Ui.accentInk() : Ui.muted();
                    b.setTextColor(tint);
                    var drawables = b.getCompoundDrawables();
                    if (drawables.length > 1 && drawables[1] != null) {
                        drawables[1].mutate().setTint(tint);
                    }
                }
            }
        }
    }

    private void refreshTutorialHint() {
        if (bubble.getVisibility() == VISIBLE || editing()) {
            hint.setVisibility(GONE);
            return;
        }
        activeTutorialStep = VerandaTutorial.nextHomeHint(
                store.prefs, MuseOverlay.active != null, PsdLayerPack.hasAvailablePack(getContext()));
        if (activeTutorialStep == null) {
            hint.setVisibility(GONE);
        } else {
            hint.setText(activeTutorialStep.message + "  ×");
            hint.setContentDescription(activeTutorialStep.message + "。タップで閉じる");
            hint.setVisibility(VISIBLE);
        }
    }

    private void refreshStatusPill() {
        Context c = getContext();
        boolean overlayOn = MuseOverlay.active != null;
        boolean observing = store.flag("observe");
        String label;
        int fill;
        int ink;
        int stroke;
        if (overlayOn && observing) {
            label = "● 観察中";
            fill = Ui.sageSoft();
            ink = Ui.sageText();
            stroke = Ui.sageText();
        } else if (overlayOn) {
            label = "⏸ 観察一時停止";
            fill = Ui.woodSoft();
            ink = Ui.wood();
            stroke = Ui.border();
        } else if (observing) {
            label = "○ 観察待機中";
            fill = Ui.bubbleBg();
            ink = Ui.muted();
            stroke = Ui.border();
        } else {
            label = "○ 観察オフ";
            fill = Ui.bubbleBg();
            ink = Ui.muted();
            stroke = Ui.border();
        }
        statusPill.setText(label);
        statusPill.setTextColor(ink);
        statusPill.setBackground(Ui.outlined(c, fill, stroke, 16));
        statusPill.setVisibility(editing() ? GONE : VISIBLE);
    }

    /** Draw a soft grounded double-layer contact shadow ellipse right beneath each visible character's feet. */
    @Override protected boolean drawChild(Canvas canvas, View child, long drawingTime) {
        boolean isPrimary = child == actor && actor.getWidth() > 0 && actor.getHeight() > 0 && (art != null || psdArt != null);
        boolean isSecondary = child == actorB && actorB.getVisibility() == VISIBLE
                && actorB.getWidth() > 0 && actorB.getHeight() > 0 && (artB != null || psdArtB != null);
        if (isPrimary || isSecondary) {
            float anchorRatio = isSecondary ? 0.44f : 0.56f;
            float cx = child.getLeft() + child.getWidth() * anchorRatio;
            float footY = child.getTop() + child.getHeight() * (972f / 1024f);
            float rx = child.getWidth() * 0.27f;
            float ry = rx * 0.22f;
            if (cachedShadowShader == null || Math.abs(cachedShadowRx - rx) > 1f) {
                cachedShadowRx = rx;
                cachedShadowShader = new RadialGradient(0, 0, Math.max(1f, rx), 0x663A242E, 0x003A242E, Shader.TileMode.CLAMP);
                cachedShadowInner = new RadialGradient(0, 0, Math.max(1f, rx * 0.58f), 0x5A2A1822, 0x002A1822, Shader.TileMode.CLAMP);
            }
            int saved = canvas.save();
            canvas.translate(cx, footY);
            canvas.scale(1f, ry / Math.max(1f, rx));
            shadowPaint.setShader(cachedShadowShader);
            canvas.drawCircle(0, 0, rx, shadowPaint);
            shadowPaint.setShader(cachedShadowInner);
            canvas.drawCircle(0, 0, rx * 0.58f, shadowPaint);
            shadowPaint.setShader(null);
            canvas.restoreToCount(saved);
        }
        return super.drawChild(canvas, child, drawingTime);
    }

    private void syncAmbientTint() {
        int tint = sky.ambientTintColor();
        if (tint != appliedTint) {
            appliedTint = tint;
            activeTintFilter = tint == Color.TRANSPARENT ? null : new PorterDuffColorFilter(tint, PorterDuff.Mode.SRC_ATOP);
            if (art != null) art.setColorFilter(activeTintFilter);
            if (psdArt != null) psdArt.setColorFilter(activeTintFilter);
            if (artB != null) artB.setColorFilter(activeTintFilter);
            if (psdArtB != null) psdArtB.setColorFilter(activeTintFilter);
        }
    }

    private void history() {
        if (chat.view.getParent() != null) return;
        var dialog = new android.app.AlertDialog.Builder(getContext())
                .setTitle("会話のきろく")
                .setView(chat.view)
                .setPositiveButton("閉じる", null).create();
        dialog.setOnDismissListener(d -> {
            if (chat.view.getParent() instanceof ViewGroup parent) parent.removeView(chat.view);
        });
        dialog.getWindow().addFlags(android.view.WindowManager.LayoutParams.FLAG_SECURE);
        dialog.show();
    }

    void showHistory() { history(); }

    private String bubbleExpressionOverride = "";

    void hideBubble() {
        removeCallbacks(hide);
        bubbleExpressionOverride = "";
        if (!banter.isPlaying()) clearBanterState();
        bubble.setVisibility(GONE);
        refreshTutorialHint();
    }

    static String bubbleEmotionFace(SpeechBubbleStyle.Emotion emotion) {
        if (emotion == null) return "";
        return switch (emotion) {
            case JOY -> "happy";
            case SURPRISE -> "surprise";
            case TSUKKOMI -> "pout";
            case INSIGHT -> "think";
            case SAD -> "sad";
            case URGENT -> "serious";
            default -> "";
        };
    }

    void showPreviewBubble(String line) {
        showPreviewBubble(line, SpeechBubbleStyle.classify("", LifeHost.mood(getContext()).expression(), line));
    }

    void showPreviewBubble(String line, SpeechBubbleStyle.Emotion emotion) {
        removeCallbacks(hide);
        hint.setVisibility(GONE);
        bubbleExpressionOverride = bubbleEmotionFace(emotion);
        if (art != null && !bubbleExpressionOverride.isEmpty()) {
            art.update(bubbleExpressionOverride, "idle", 0L, false, false, "",
                    false, !store.flag("disableBreathing"), power != null && power.isPowerSaveMode(),
                    store.number("gestureAmplitude", 75) / 75f);
            art.invalidateSelf();
        }
        bubble.showMessage(line, emotion, true);
        requestLayout();
    }

    private void say(String line, SpeechBubbleStyle.Emotion emotion, boolean isUserReply) {
        removeCallbacks(hide);
        hint.setVisibility(GONE);
        SpeechExpressionDirector.Scenario scenario = SpeechExpressionDirector.inferScenario("待機", "", emotion);
        SpeechExpressionDirector.EmbodiedUxCue cue = director.plan(scenario, emotion, false, Ui.reducedMotion(getContext()));
        final long cueGen = cue.generation();

        // Body reaction fires immediately at t = 0 ms without waiting for bubble beat
        if (!thinking && !cue.immediateBodyClip().isEmpty()) {
            react(cue.immediateBodyClip());
        }
        if (!thinking && !cue.followUpBodyClip().isEmpty() && cue.followUpBodyDelayMs() > 0) {
            postDelayed(() -> {
                if (!detached && director.canDeliver(cueGen, isUserReply)) react(cue.followUpBodyClip());
            }, cue.followUpBodyDelayMs());
        }

        Runnable deliverBubble = () -> {
            if (detached || editing() || !director.canDeliver(cueGen, isUserReply)) return;
            bubbleExpressionOverride = thinking ? "think" : bubbleEmotionFace(emotion);
            if (art != null && !bubbleExpressionOverride.isEmpty()) {
                art.update(bubbleExpressionOverride, "idle", 0L, false, false, "",
                        false, !store.flag("disableBreathing"), power != null && power.isPowerSaveMode(),
                        store.number("gestureAmplitude", 75) / 75f);
                art.invalidateSelf();
            }
            bubble.showMessage(line, emotion, !thinking);
            requestLayout();
            if (!thinking) {
                long duration = SpeechBubbleStyle.readingDurationMs(line, emotion, bubble.isExpanded());
                if (duration > 0) postDelayed(hide, duration);
            }
        };

        if (thinking || cue.bubbleLeadDelayMs() <= 0L) {
            deliverBubble.run();
        } else {
            postDelayed(deliverBubble, cue.bubbleLeadDelayMs());
        }
    }

    void compose() {
        if (editing()) return;
        VerandaTutorial.markDone(store.prefs, VerandaTutorial.Step.TAP_CHARACTER);
        banter.interrupt();
        clearBanterState();
        director.onUserSpeaking(true);
        hint.setVisibility(GONE);
        statusPill.setVisibility(GONE);
        dualPill.setVisibility(GONE);
        banterPill.setVisibility(GONE);
        hideBubble();
        dock.setVisibility(GONE);
        editor.setVisibility(VISIBLE);
        editor.refreshTheme();
        editor.focus();
        if (MuseOverlay.active != null) MuseOverlay.active.userSpeaking();
    }

    boolean editing() { return editor.getVisibility() == VISIBLE; }

    private void close() {
        editor.dismiss();
        editor.setVisibility(GONE);
        dock.setVisibility(VISIBLE);
        director.onUserSpeaking(false);
        refreshDualPills();
        refreshStatusPill();
        refreshTutorialHint();
    }

    boolean back() {
        if (!editing()) return false;
        close();
        return true;
    }

    void onEmergencyStop() {
        banter.withdrawConsent();
        clearBanterState();
        director.onEmergencyStop();
        thinking = false;
        hideBubble();
        refreshControls();
    }

    private void send(String text) {
        if (DualItakoBanterCoordinator.enabled(store)) {
            sendDualBanter(text);
            return;
        }
        director.onResumeSession();
        thinking = true;
        say("考え中…", SpeechBubbleStyle.Emotion.CONFUSED, true);
        final long sendGen = director.currentGeneration();
        chat.quick(text, (answer, ok) -> {
            thinking = false;
            if (!ok && editor.field.length() == 0) editor.field.setText(text);
            if (!director.canDeliver(sendGen, true)) return;
            String reactionEvent = ok ? ChatPanel.reaction(answer) : "worry";
            SpeechBubbleStyle.Emotion emotion = ok
                    ? SpeechBubbleStyle.classify("", reactionEvent, answer)
                    : SpeechBubbleStyle.Emotion.CONFUSED;
            if (!editing()) say(answer, emotion, true);
            if (ok) react(reactionEvent);
        });
    }

    private void sendDualBanter(String text) {
        String clean = text == null ? "" : text.strip();
        if (clean.isEmpty()) return;
        director.onResumeSession();
        ensureSecondActorArtLoaded();
        boolean persist = chat.isSaveEnabled() && store.flag("history");
        if (MuseOverlay.active != null) {
            MuseOverlay.active.userSpeaking();
            MuseOverlay.active.userText(clean, persist);
        }
        chat.recordUserMessageForBanter(clean, persist);
        String memCtx = persist ? chat.buildBanterMemoryContext(clean) : "";
        banter.respondToUser(clean, "", memCtx, "", "会話", createBanterListener(persist, clean));
    }

    private DualItakoBanterCoordinator.Listener createBanterListener(boolean persistToChat) {
        return createBanterListener(persistToChat, "");
    }

    private DualItakoBanterCoordinator.Listener createBanterListener(boolean persistToChat, String draft) {
        return new DualItakoBanterCoordinator.Listener() {
            @Override public void onThinking(String statusText) {
                if (detached || editing()) return;
                removeCallbacks(hide);
                thinking = true;
                banterActiveSpeaker = "";
                banterFaceA = "think";
                banterFaceB = "think";
                hint.setVisibility(GONE);
                bubble.showMessage(statusText, SpeechBubbleStyle.Emotion.CONFUSED, false);
                requestLayout();
            }

            @Override public void onTurn(DualItakoBanterCoordinator.BanterTurn turn, boolean hasMore) {
                thinking = false;
                if (detached || editing()) return;
                removeCallbacks(hide);
                hint.setVisibility(GONE);
                banterActiveSpeaker = turn.speaker();
                boolean aSpeaks = DualItakoBanterCoordinator.SPEAKER_A.equals(turn.speaker());
                banterFaceA = aSpeaks ? turn.speakerFace() : turn.listenerFace();
                banterFaceB = aSpeaks ? turn.listenerFace() : turn.speakerFace();
                banterMouthUntilMs = SystemClock.elapsedRealtime()
                        + Math.min(turn.holdMs() - 250L, 1100L + turn.text().length() * 75L);
                bubbleExpressionOverride = turn.speakerFace();

                if (aSpeaks) react(turn.bodyReaction());
                else reactSecond(turn.bodyReaction());

                chat.recordBanterTurn(turn.speakerLabel(), turn.text(), persistToChat, false);
                bubble.showMessage(turn.formattedBubble(), turn.bubbleEmotion(), true);
                requestLayout();
            }

            @Override public void onError(String message) {
                clearBanterState();
                if (detached || editing()) return;
                if (editor.field.length() == 0) editor.field.setText(draft);
                say(message, SpeechBubbleStyle.Emotion.CONFUSED, false);
            }

            @Override public void onSequenceFinished(List<DualItakoBanterCoordinator.BanterTurn> deliveredTurns) {
                thinking = false;
                banterMouthUntilMs = 0L;
                if (deliveredTurns.isEmpty()) {
                    clearBanterState();
                    hideBubble();
                    return;
                }
                if (detached || editing() || bubble.getVisibility() != VISIBLE) {
                    clearBanterState();
                    return;
                }
                long linger = bubble.isExpanded() ? 8000L : 3200L;
                removeCallbacks(hide);
                postDelayed(hide, linger);
            }
        };
    }

    private void react(String event) {
        var current = LifeHost.mood(getContext());
        current.event(event.equals("nod") ? "talk" : event);
        if (store.number("gestureRate", 75) == 0) return;
        var cue = motion.choose(event, SystemClock.elapsedRealtime(), false, store.number("gestureRate", 75),
                store.number("gestureAmplitude", 75), store.number("expressionStrength", 60), current.activation(), .8f);
        if (art != null && cue != null) {
            art.track.trigger(cue);
            art.invalidateSelf();
        }
    }

    private void reactSecond(String event) {
        if (store.number("gestureRate", 75) == 0) return;
        var current = LifeHost.mood(getContext());
        var cue = motionB.choose(event, SystemClock.elapsedRealtime(), false, store.number("gestureRate", 75),
                store.number("gestureAmplitude", 75), store.number("expressionStrength", 60), current.activation(), .8f);
        if (artB != null && cue != null) {
            artB.track.trigger(cue);
            artB.invalidateSelf();
        }
    }

    private boolean guideShown;
    void refreshControls() {
        refreshDualPills();
        refreshStatusPill();
        if (dock.getChildAt(0) instanceof TextView label) {
            boolean active = MuseOverlay.active != null;
            if (guideShown != active && dock.getChildAt(1) instanceof TextView guide && getContext() instanceof MainActivity host) {
                guideShown = active;
                String message = active ? host.setupHint() : "";
                guide.setText(message.isEmpty() ? "" : message + " ›");
                guide.setVisibility(message.isEmpty() ? GONE : VISIBLE);
            }
            String target = active ? "常駐を停止" : "一緒に過ごす";
            label.setText(target);
            label.setBackground(Ui.outlined(getContext(),
                    active ? Ui.dangerSoft() : Ui.bubbleBg(),
                    active ? Ui.danger() : Ui.border(), 26));
            label.setTextColor(active ? Ui.danger() : Ui.wood());
        }
    }

    private boolean arriving;
    void running(boolean value) {
        if (resumed == value) return;
        MuseOverlay.homeVisible(value);
        resumed = value;
        sky.running(value);
        actor.removeCallbacks(tick);
        if (value) {
            arriving = true;
            sky.setRain(store.flag("verandaRain"));
            if (DualItakoBanterCoordinator.enabled(store)) ensureSecondActorArtLoaded();
            refreshControls();
            refreshTutorialHint();
            actor.post(tick);
        } else {
            banter.interrupt();
            clearBanterState();
            LifeHost.welcome.leave(SystemClock.elapsedRealtime());
            CompanionData.pauseHome(getContext());
        }
    }

    @Override protected void onDetachedFromWindow() {
        detached = true;
        banter.interrupt();
        running(false);
        removeCallbacks(hide);
        super.onDetachedFromWindow();
    }

    @Override public void onVisibilityAggregated(boolean visible) {
        super.onVisibilityAggregated(visible);
        if (visible && resumed) {
            actor.removeCallbacks(tick);
            actor.post(tick);
        }
    }

    private final Runnable tick = new Runnable() {
        @Override public void run() {
            if (!resumed || !isShown() || (power != null && !power.isInteractive())) return;
            long now = SystemClock.elapsedRealtime();
            refreshControls();
            var state = CompanionData.tickHome(getContext());
            boolean dual = DualItakoBanterCoordinator.enabled(store);
            boolean mouthActive = now < banterMouthUntilMs && !store.flag("disableLipSync");
            boolean speakingA = dual && mouthActive && DualItakoBanterCoordinator.SPEAKER_A.equals(banterActiveSpeaker);
            boolean speakingB = dual && mouthActive && DualItakoBanterCoordinator.SPEAKER_B.equals(banterActiveSpeaker);
            String mouthFrame = ((now / 150L) % 2L == 0L) ? "talk_open" : "";

            String faceA = thinking ? "think"
                    : (!banterFaceA.isEmpty() ? banterFaceA
                    : (bubble.getVisibility() == VISIBLE && !bubbleExpressionOverride.isEmpty()
                    ? bubbleExpressionOverride : state.expression()));
            actor.setRotationY(0f);
            if (blinkAt == 0 || now > blinkAt + 140) blinkAt = now + 2800 + (long) (Math.random() * 3200);
            boolean blink = now >= blinkAt && !store.flag("disableBlink");
            boolean powerSave = power != null && power.isPowerSaveMode();
            float amp = store.number("gestureAmplitude", 75) / 75f;
            boolean breathe = !store.flag("disableBreathing");

            if (store.flag("usePsdTachie") && psdArt != null && psdArt.isReady()) {
                if (actor.getBackground() != psdArt) {
                    actor.setBackground(psdArt);
                    actor.setText("");
                }
                syncAmbientTint();
                psdArt.update(faceA, state.stage(), speakingA, speakingA ? mouthFrame : "", blink,
                        breathe, powerSave, amp);
            } else if (art != null) {
                if (actor.getBackground() != art) {
                    actor.setBackground(art);
                    actor.setText("");
                }
                if (arriving) {
                    arriving = false;
                    boolean quiet = editing() || thinking || bubble.isShown() || store.number("gestureRate", 75) <= 0
                            || store.number("expressionStrength", 60) <= 0 || store.number("gestureAmplitude", 75) <= 0
                            || store.number("lifeFrequency", 45) <= 0 || powerSave;
                    String greeting = LifeHost.welcome.arrive(now, java.time.LocalTime.now().getHour(), quiet,
                            state.action().equals("idle") && state.interrupted().isEmpty() && faceA.equals("idle"));
                    if (!greeting.isEmpty()) art.track.welcome(greeting, now);
                }
                syncAmbientTint();
                art.setFacing("front", 0f);
                art.update(faceA, state.stage(), state.elapsed(), false, speakingA,
                        speakingA ? ("talk_open".equals(mouthFrame) ? "talk_large" : "talk_small") : "",
                        blink, breathe, powerSave, amp);
            } else if (!shown.equals(faceA)) {
                shown = faceA;
                var image = CharacterPack.expression(getContext(), faceA);
                if (image != null) {
                    actor.setBackground(image);
                    actor.setText("");
                }
            }

            if (dual) {
                ensureSecondActorArtLoaded();
                String faceB = thinking ? "think" : (!banterFaceB.isEmpty() ? banterFaceB : "idle");
                if (blinkAtB == 0 || now > blinkAtB + 140) blinkAtB = now + 2300 + (long) (Math.random() * 3400);
                boolean blinkB = now >= blinkAtB && !store.flag("disableBlink");
                if (store.flag("usePsdTachie") && psdArtB != null && psdArtB.isReady()) {
                    if (actorB.getBackground() != psdArtB) {
                        actorB.setBackground(psdArtB);
                        actorB.setText("");
                    }
                    syncAmbientTint();
                    psdArtB.update(faceB, "idle", speakingB, speakingB ? mouthFrame : "", blinkB,
                            breathe, powerSave, amp);
                } else if (artB != null) {
                    if (actorB.getBackground() != artB) {
                        actorB.setBackground(artB);
                        actorB.setText("");
                    }
                    syncAmbientTint();
                    artB.setFacing("front", 0f);
                    artB.update(faceB, "idle", state.elapsed(), false, speakingB,
                            speakingB ? ("talk_open".equals(mouthFrame) ? "talk_large" : "talk_small") : "",
                            blinkB, breathe, powerSave, amp);
                } else if (!shownB.equals(faceB)) {
                    shownB = faceB;
                    var imageB = CharacterPack.expression(getContext(), faceB);
                    if (imageB != null) {
                        actorB.setBackground(imageB);
                        actorB.setText("");
                    }
                }
            }

            actor.postDelayed(this, powerSave ? 500 : 150);
        }
    };

    @Override protected void onMeasure(int width, int height) {
        super.onMeasure(width, height);
        int w = getMeasuredWidth(), h = getMeasuredHeight();
        int bottomUi = (editing() ? editor : dock).getMeasuredHeight();
        int room = Math.max(0, h - getPaddingBottom() - safeTop - bottomUi);
        boolean dual = DualItakoBanterCoordinator.enabled(store);
        int maxByWidth = dual
                ? (int) (w * (w > h ? 0.35f : 0.50f))
                : (int) (w * (w > h ? 0.42f : 0.68f));
        int maxByRoom = (int) (room * (w > h ? 0.84f : editing() ? 0.78f : (dual ? 0.58f : 0.64f)));
        int size = Math.max(Ui.dp(getContext(), 96), Math.min(maxByWidth, maxByRoom));
        if (art == null && psdArt == null && CharacterPack.expression(getContext(), "idle") == null) {
            size = Math.min(size, Ui.dp(getContext(), 132));
        }
        int exactActorSpec = MeasureSpec.makeMeasureSpec(size, MeasureSpec.EXACTLY);
        actor.measure(exactActorSpec, exactActorSpec);
        if (dual) {
            actorB.measure(exactActorSpec, exactActorSpec);
        }
        int maxBubbleH = bubble.isExpanded()
                ? Math.max(Ui.dp(getContext(), 140), (int) (room * 0.52f))
                : Math.max(Ui.dp(getContext(), 64), (int) (room * 0.34f));
        bubble.measure(MeasureSpec.makeMeasureSpec((int) (w * 0.82f), MeasureSpec.AT_MOST),
                MeasureSpec.makeMeasureSpec(maxBubbleH, MeasureSpec.AT_MOST));
        hint.measure(MeasureSpec.makeMeasureSpec((int) (w * 0.80f), MeasureSpec.AT_MOST),
                MeasureSpec.makeMeasureSpec(Ui.dp(getContext(), 48), MeasureSpec.AT_MOST));
        statusPill.measure(MeasureSpec.makeMeasureSpec((int) (w * 0.46f), MeasureSpec.AT_MOST),
                MeasureSpec.makeMeasureSpec(Ui.dp(getContext(), 36), MeasureSpec.AT_MOST));
        dualPill.measure(MeasureSpec.makeMeasureSpec((int) (w * 0.42f), MeasureSpec.AT_MOST),
                MeasureSpec.makeMeasureSpec(Ui.dp(getContext(), 36), MeasureSpec.AT_MOST));
        banterPill.measure(MeasureSpec.makeMeasureSpec((int) (w * 0.30f), MeasureSpec.AT_MOST),
                MeasureSpec.makeMeasureSpec(Ui.dp(getContext(), 36), MeasureSpec.AT_MOST));
    }

    @Override protected void onLayout(boolean changed, int l, int t, int r, int b) {
        super.onLayout(changed, l, t, r, b);
        int w = r - l, h = b - t;
        sky.layout(0, 0, w, h);

        int bottomUi = (editing() ? editor : dock).getMeasuredHeight();
        int maxBottom = h - getPaddingBottom() - bottomUi - Ui.dp(getContext(), editing() ? 6 : 2);
        int size = actor.getMeasuredWidth();
        int footInset = Math.round(size * (1f - 972f / 1024f));
        int desiredFootY = Math.round(sky.anchorFloorY());
        int actorBottom = Math.min(desiredFootY + footInset, maxBottom);
        if (actorBottom - size < safeTop) {
            actorBottom = Math.min(maxBottom, safeTop + size);
        }

        boolean dual = DualItakoBanterCoordinator.enabled(store) && actorB.getVisibility() == VISIBLE;
        int cxA;
        int cxB;
        if (dual) {
            cxA = Math.round(w * (w > h ? 0.34f : 0.30f));
            cxB = Math.round(w * (w > h ? 0.66f : 0.70f));
            int leftA = Math.max(0, Math.min(w - size, cxA - size / 2));
            int leftB = Math.max(0, Math.min(w - size, cxB - size / 2));
            actor.layout(leftA, Math.max(0, actorBottom - size), leftA + size, actorBottom);
            actorB.layout(leftB, Math.max(0, actorBottom - size), leftB + size, actorBottom);
        } else {
            cxA = Math.round(sky.anchorX());
            cxB = cxA;
            int left = Math.max(0, Math.min(w - size, cxA - size / 2));
            actor.layout(left, Math.max(0, actorBottom - size), left + size, actorBottom);
        }

        // Top-right observation status pill & top-left Dual-Itako toggle / banter trigger pills
        int padX = Ui.dp(getContext(), 12);
        int sy = safeTop + Ui.dp(getContext(), 10);
        int sw = statusPill.getMeasuredWidth(), sh = statusPill.getMeasuredHeight();
        int sx = Math.max(padX, w - sw - padX);
        statusPill.layout(sx, sy, sx + sw, sy + sh);

        int dw = dualPill.getMeasuredWidth(), dh = dualPill.getMeasuredHeight();
        dualPill.layout(padX, sy, padX + dw, sy + dh);
        int topBarBottom = sy + Math.max(sh, dh);
        if (banterPill.getVisibility() == VISIBLE) {
            int tw = banterPill.getMeasuredWidth(), th = banterPill.getMeasuredHeight();
            int tx = padX + dw + Ui.dp(getContext(), 6);
            if (tx + tw <= sx - Ui.dp(getContext(), 4)) {
                banterPill.layout(tx, sy, tx + tw, sy + th);
                topBarBottom = Math.max(topBarBottom, sy + th);
            } else {
                int ty = sy + dh + Ui.dp(getContext(), 4);
                banterPill.layout(padX, ty, padX + tw, ty + th);
                topBarBottom = Math.max(topBarBottom, ty + th);
            }
        }

        // Speech bubble floats gently above the active speaking Itako (or centered when idle)
        int headTop = actor.getTop() + Math.round(size * 0.08f);
        int bw = bubble.getMeasuredWidth(), bh = bubble.getMeasuredHeight();
        int speakerCx = !dual ? cxA
                : DualItakoBanterCoordinator.SPEAKER_B.equals(banterActiveSpeaker) ? cxB
                : DualItakoBanterCoordinator.SPEAKER_A.equals(banterActiveSpeaker) ? cxA
                : w / 2;
        int bx, by;
        if (!dual && w > h && headTop - bh - Ui.dp(getContext(), 8) < safeTop + Ui.dp(getContext(), 8)) {
            bx = Math.min(w - bw - Ui.dp(getContext(), 16), actor.getRight() + Ui.dp(getContext(), 8));
            if (bx + bw > w - Ui.dp(getContext(), 12)) bx = Math.max(Ui.dp(getContext(), 16), actor.getLeft() - bw - Ui.dp(getContext(), 8));
            by = Math.max(safeTop + Ui.dp(getContext(), 16), actor.getTop() + Math.round(size * 0.14f));
        } else {
            int minTop = topBarBottom + Ui.dp(getContext(), 8);
            by = Math.max(minTop, headTop - bh - Ui.dp(getContext(), 8));
            bx = Math.max(Ui.dp(getContext(), 16), Math.min(w - bw - Ui.dp(getContext(), 16), speakerCx - bw / 2));
        }
        bubble.layout(bx, by, bx + bw, by + bh);

        // Progressive tutorial hint pill floats softly above her head when bubble is hidden
        int hw = hint.getMeasuredWidth(), hh = hint.getMeasuredHeight();
        int hy = Math.max(topBarBottom + Ui.dp(getContext(), 8), headTop - hh - Ui.dp(getContext(), 10));
        int hx = (w - hw) / 2;
        hint.layout(hx, hy, hx + hw, hy + hh);
    }
}
