package dev.muse.plus;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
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

/**
 * Full-bleed immersive Veranda (縁側) with independent painted scene, grounded character layer,
 * soft contact shadow, emotion-aware speech bubble, progressive non-blocking tutorial hint,
 * unobtrusive observation status badge, dock controls, and compact chat composer.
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
    private final ChatPanel chat;
    private final Paint shadowPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final SpeechExpressionDirector director = new SpeechExpressionDirector();

    private final PowerManager power;
    private WebpMascot art;
    private PsdTachieDrawable psdArt;
    private boolean resumed, thinking, detached;
    private String shown = "";
    private int safeTop;
    private long blinkAt;
    private int appliedTint = Color.TRANSPARENT;
    private float cachedShadowRx = -1f;
    private Shader cachedShadowShader;
    private Shader cachedShadowInner;
    private final BodyMotion motion = new BodyMotion();
    private final Runnable hide = this::hideBubble;
    private VerandaTutorial.Step activeTutorialStep;

    Veranda(Context c, ChatPanel panel, LinearLayout controls) {
        super(c);
        chat = panel;
        dock = controls;
        store = Store.get(c);
        power = c.getSystemService(PowerManager.class);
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
            @Override public void onDismiss() { hideBubble(); }
            @Override public void onOpenHistory() { history(); }
            @Override public void onExpandChanged(boolean expanded) {
                removeCallbacks(hide);
                if (!expanded && !thinking && bubble.getVisibility() == VISIBLE) {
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
                        actor.setBackground(art);
                        actor.setText("");
                        syncAmbientTint();
                        art.invalidateSelf();
                    });
                } catch (Exception | OutOfMemoryError absent) { /* Keep imported PNG or warm neutral fallback. */ }
            }, "VerandaArt").start();
        }
    }

    /** Refreshes all UI chrome smoothly on live TimeTheme changes without losing input or conversation. */
    void refreshTheme() {
        Context c = getContext();
        setBackgroundColor(Ui.tabBar());
        bubble.refreshTheme();
        editor.refreshTheme();
        hint.setBackground(Ui.outlined(c, Ui.bubbleBg(), Ui.border(), 18));
        hint.setTextColor(Ui.wood());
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

    /** Draw a soft grounded double-layer contact shadow ellipse right beneath the character's feet. */
    @Override protected boolean drawChild(Canvas canvas, View child, long drawingTime) {
        if (child == actor && actor.getWidth() > 0 && actor.getHeight() > 0 && (art != null || psdArt != null)) {
            float cx = actor.getLeft() + actor.getWidth() * 0.56f;
            float footY = actor.getTop() + actor.getHeight() * (972f / 1024f);
            // Antigravity visual-quality fix: outer warm ambient penumbra + inner contact core, cached per size.
            float rx = actor.getWidth() * 0.27f;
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
            var filter = tint == Color.TRANSPARENT ? null : new PorterDuffColorFilter(tint, PorterDuff.Mode.SRC_ATOP);
            if (art != null) art.setColorFilter(filter);
            if (psdArt != null) psdArt.setColorFilter(filter);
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
        director.onUserSpeaking(true);
        hint.setVisibility(GONE);
        statusPill.setVisibility(GONE);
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
        refreshStatusPill();
        refreshTutorialHint();
    }

    boolean back() {
        if (!editing()) return false;
        close();
        return true;
    }

    void onEmergencyStop() {
        director.onEmergencyStop();
        thinking = false;
        hideBubble();
        refreshControls();
    }

    private void send(String text) {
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

    private boolean guideShown;
    void refreshControls() {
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
            refreshControls();
            refreshTutorialHint();
            actor.post(tick);
        } else {
            LifeHost.welcome.leave(SystemClock.elapsedRealtime());
            CompanionData.pauseHome(getContext());
        }
    }

    @Override protected void onDetachedFromWindow() {
        detached = true;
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
            String face = thinking ? "think"
                    : (bubble.getVisibility() == VISIBLE && !bubbleExpressionOverride.isEmpty()
                    ? bubbleExpressionOverride : state.expression());
            actor.setRotationY(0f);
            if (blinkAt == 0 || now > blinkAt + 140) blinkAt = now + 2800 + (long) (Math.random() * 3200);
            boolean blink = now >= blinkAt && !store.flag("disableBlink");
            if (store.flag("usePsdTachie") && psdArt != null && psdArt.isReady()) {
                if (actor.getBackground() != psdArt) {
                    actor.setBackground(psdArt);
                    actor.setText("");
                }
                syncAmbientTint();
                psdArt.update(face, state.stage(), false, "", blink,
                        !store.flag("disableBreathing"), power != null && power.isPowerSaveMode(),
                        store.number("gestureAmplitude", 75) / 75f);
            } else if (art != null) {
                if (actor.getBackground() != art) {
                    actor.setBackground(art);
                    actor.setText("");
                }
                if (arriving) {
                    arriving = false;
                    boolean quiet = editing() || thinking || bubble.isShown() || store.number("gestureRate", 75) <= 0
                            || store.number("expressionStrength", 60) <= 0 || store.number("gestureAmplitude", 75) <= 0
                            || store.number("lifeFrequency", 45) <= 0 || power != null && power.isPowerSaveMode();
                    String greeting = LifeHost.welcome.arrive(now, java.time.LocalTime.now().getHour(), quiet,
                            state.action().equals("idle") && state.interrupted().isEmpty() && face.equals("idle"));
                    if (!greeting.isEmpty()) art.track.welcome(greeting, now);
                }
                syncAmbientTint();
                art.setFacing("front", 0f);
                art.update(face, state.stage(), state.elapsed(), false, false, "",
                        blink, !store.flag("disableBreathing"), power != null && power.isPowerSaveMode(),
                        store.number("gestureAmplitude", 75) / 75f);
            } else if (!shown.equals(face)) {
                shown = face;
                var image = CharacterPack.expression(getContext(), face);
                if (image != null) {
                    actor.setBackground(image);
                    actor.setText("");
                }
            }
            actor.postDelayed(this, power != null && power.isPowerSaveMode() ? 500 : 150);
        }
    };

    @Override protected void onMeasure(int width, int height) {
        super.onMeasure(width, height);
        int w = getMeasuredWidth(), h = getMeasuredHeight();
        int bottomUi = (editing() ? editor : dock).getMeasuredHeight();
        int room = Math.max(0, h - getPaddingBottom() - safeTop - bottomUi);
        int maxByWidth = (int) (w * (w > h ? 0.42f : 0.68f));
        int maxByRoom = (int) (room * (w > h ? 0.84f : editing() ? 0.78f : 0.64f));
        int size = Math.max(Ui.dp(getContext(), 96), Math.min(maxByWidth, maxByRoom));
        if (art == null && psdArt == null && CharacterPack.expression(getContext(), "idle") == null) {
            size = Math.min(size, Ui.dp(getContext(), 132));
        }
        actor.measure(MeasureSpec.makeMeasureSpec(size, MeasureSpec.EXACTLY),
                MeasureSpec.makeMeasureSpec(size, MeasureSpec.EXACTLY));
        int maxBubbleH = bubble.isExpanded()
                ? Math.max(Ui.dp(getContext(), 140), (int) (room * 0.52f))
                : Math.max(Ui.dp(getContext(), 64), (int) (room * 0.34f));
        bubble.measure(MeasureSpec.makeMeasureSpec((int) (w * 0.82f), MeasureSpec.AT_MOST),
                MeasureSpec.makeMeasureSpec(maxBubbleH, MeasureSpec.AT_MOST));
        hint.measure(MeasureSpec.makeMeasureSpec((int) (w * 0.80f), MeasureSpec.AT_MOST),
                MeasureSpec.makeMeasureSpec(Ui.dp(getContext(), 48), MeasureSpec.AT_MOST));
        statusPill.measure(MeasureSpec.makeMeasureSpec((int) (w * 0.50f), MeasureSpec.AT_MOST),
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
        int cx = Math.round(sky.anchorX());
        int left = Math.max(0, Math.min(w - size, cx - size / 2));
        actor.layout(left, Math.max(0, actorBottom - size), left + size, actorBottom);

        // Unobtrusive observation status pill at top-right below status bar
        int sw = statusPill.getMeasuredWidth(), sh = statusPill.getMeasuredHeight();
        int sx = w - sw - Ui.dp(getContext(), 12);
        int sy = safeTop + Ui.dp(getContext(), 10);
        statusPill.layout(Math.max(Ui.dp(getContext(), 12), sx), sy, Math.max(Ui.dp(getContext(), 12) + sw, sx + sw), sy + sh);

        // Speech bubble floats gently above her head/ears in portrait, or softly beside her in tight landscape
        int headTop = actor.getTop() + Math.round(size * 0.08f);
        int bw = bubble.getMeasuredWidth(), bh = bubble.getMeasuredHeight();
        int bx, by;
        if (w > h && headTop - bh - Ui.dp(getContext(), 8) < safeTop + Ui.dp(getContext(), 8)) {
            bx = Math.min(w - bw - Ui.dp(getContext(), 16), actor.getRight() + Ui.dp(getContext(), 8));
            if (bx + bw > w - Ui.dp(getContext(), 12)) bx = Math.max(Ui.dp(getContext(), 16), actor.getLeft() - bw - Ui.dp(getContext(), 8));
            by = Math.max(safeTop + Ui.dp(getContext(), 16), actor.getTop() + Math.round(size * 0.14f));
        } else {
            int minTop = sy + sh + Ui.dp(getContext(), 8);
            by = Math.max(minTop, headTop - bh - Ui.dp(getContext(), 8));
            bx = Math.max(Ui.dp(getContext(), 16), Math.min(w - bw - Ui.dp(getContext(), 16), cx - bw / 2));
        }
        bubble.layout(bx, by, bx + bw, by + bh);

        // Progressive tutorial hint pill floats softly above her head when bubble is hidden
        int hw = hint.getMeasuredWidth(), hh = hint.getMeasuredHeight();
        int hy = Math.max(sy + sh + Ui.dp(getContext(), 8), headTop - hh - Ui.dp(getContext(), 10));
        int hx = (w - hw) / 2;
        hint.layout(hx, hy, hx + hw, hy + hh);
    }
}
