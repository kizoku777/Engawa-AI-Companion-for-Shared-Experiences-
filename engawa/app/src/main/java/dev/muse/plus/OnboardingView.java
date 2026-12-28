package dev.muse.plus;

import android.content.Context;
import android.content.Intent;
import android.graphics.Typeface;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.provider.Settings;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsets;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Switch;
import android.widget.TextView;
import android.widget.Toast;

/**
 * Interactive 6-step first-run onboarding experience over the live Veranda scene (Phase 3 / Issue #5 §9).
 *
 * <p>Reuses {@link VerandaScene}, {@link WebpMascot}, and {@link TimeTheme} so the initial setup
 * itself feels like the user's first shared moment with Tohoku Itako. Zero mandatory fields,
 * instant live previews for reaction frequency and character size (0 API calls), explicit
 * separation of on-device observation vs. memory saving vs. cloud sharing, and safe skip/back/resume.</p>
 */
final class OnboardingView extends FrameLayout {
    interface Host {
        void onOnboardingFinished();
        void onOpenExcludeApps();
        void onRequestOverlayPermission();
        void onRequestAccessibilityPermission();
        void onPickPsdTachie();
        void onOpenPsdSourcePage();
    }

    private final Store store;
    private final Host host;
    private final VerandaScene scene;
    private final LinearLayout contentCol;
    private final LinearLayout stageArea;
    private final TextView actorView;
    private final TextView bubbleView;
    private final LinearLayout dotsRow;
    private final ScrollView cardScroll;
    private final LinearLayout cardBody;
    private final LinearLayout navRow;
    private final PowerManager power;

    private WebpMascot art;
    private PsdTachieDrawable psdArt;
    private boolean resumed = true;
    private boolean detached;
    private int step;
    private int safeTop;
    private int previewSizeDp = 112;
    private TextView tachieStatusView;
    private String tachieImportStatus = "";
    private boolean tachieImporting;
    private boolean draftUsePsdTachie;

    // Draft state kept across step navigation
    private String draftCallName;
    private String draftTone;
    private String draftLikes;
    private String draftPreset;
    private String draftDepth;
    private String draftReactionMode;
    private String draftSide;
    private boolean draftSaveHistory;
    private boolean draftSaveNarrative;
    private boolean draftSpoilerGuard;
    private int draftLifeSupport;
    private boolean draftUseDeepSeek;
    private String draftApiKey = "";
    private int draftDayBudget;
    private int draftMonthBudget;
    private String draftConnStatus = "";
    private boolean draftObserve;
    private boolean draftAudio;
    private boolean draftShareCloud;
    private boolean draftShareImages;
    private boolean showMoreOptions;

    OnboardingView(Context c, Store store, Host host, int initialStep) {
        super(c);
        this.store = store;
        this.host = host;
        this.power = c.getSystemService(PowerManager.class);
        this.step = Math.max(OnboardingState.STEP_WELCOME, Math.min(OnboardingState.STEP_READY, initialStep));
        loadDrafts();

        // Layer 0: Live veranda background
        scene = new VerandaScene(c, store.flag("verandaRain"));
        addView(scene, new LayoutParams(-1, -1));

        // Layer 1: Foreground vertical shell (progress dots + live character stage + step card + nav)
        contentCol = Ui.column(c);
        addView(contentCol, new LayoutParams(-1, -1));

        // Progress indicator row
        dotsRow = Ui.row(c);
        dotsRow.setGravity(Gravity.CENTER);
        Ui.padding(dotsRow, 16, 10);
        contentCol.addView(dotsRow, new LinearLayout.LayoutParams(-1, -2));

        // Compact live character stage (bubble + Tohoku Itako)
        stageArea = Ui.column(c);
        stageArea.setGravity(Gravity.CENTER_HORIZONTAL);
        Ui.padding(stageArea, 16, 2);

        bubbleView = Ui.text(c, "", 14, Ui.textColor());
        bubbleView.setGravity(Gravity.CENTER);
        bubbleView.setBackground(Ui.outlined(c, Ui.bubbleBg(), Ui.bubbleBorder(), 20));
        bubbleView.setElevation(Ui.dp(c, 4));
        Ui.padding(bubbleView, 16, 10);
        LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(-2, -2);
        blp.bottomMargin = Ui.dp(c, 6);
        stageArea.addView(bubbleView, blp);

        actorView = Ui.text(c, "• ᴗ •", 32, Ui.wood());
        actorView.setGravity(Gravity.CENTER);
        actorView.setBackground(Ui.outlined(c, Ui.bubbleBg(), Ui.border(), 999));
        actorView.setContentDescription("東北イタコのプレビュー");
        int initialPx = Ui.dp(c, 138);
        stageArea.addView(actorView, new LinearLayout.LayoutParams(initialPx, initialPx));
        contentCol.addView(stageArea, new LinearLayout.LayoutParams(-1, -2));

        // Step card scroller (persistent scrollbar + vertical fade cue so narrow screens never silently clip)
        cardScroll = new ScrollView(c);
        cardScroll.setFillViewport(false);
        cardScroll.setVerticalScrollBarEnabled(true);
        cardScroll.setScrollbarFadingEnabled(false);
        cardScroll.setVerticalFadingEdgeEnabled(true);
        cardScroll.setFadingEdgeLength(Ui.dp(c, 22));
        cardBody = Ui.column(c);
        cardBody.setPadding(Ui.dp(c, 16), Ui.dp(c, 6), Ui.dp(c, 16), Ui.dp(c, 24));
        cardScroll.addView(cardBody, new ScrollView.LayoutParams(-1, -2));
        contentCol.addView(cardScroll, new LinearLayout.LayoutParams(-1, 0, 1));

        // Bottom navigation bar
        navRow = Ui.row(c);
        navRow.setGravity(Gravity.CENTER_VERTICAL);
        navRow.setBackgroundColor(Ui.tabBar());
        Ui.padding(navRow, 14, 10);
        contentCol.addView(navRow, new LinearLayout.LayoutParams(-1, -2));

        setOnApplyWindowInsetsListener((v, insets) -> {
            var bars = insets.getInsets(WindowInsets.Type.systemBars()
                    | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
            safeTop = bars.top;
            contentCol.setPadding(bars.left, safeTop, bars.right, bars.bottom);
            return insets;
        });

        loadMascotAsync(c);
        renderStep();
    }

    private void loadDrafts() {
        draftCallName = store.text(OnboardingState.KEY_USER_CALL_NAME, "");
        draftTone = store.text(OnboardingState.KEY_SPEECH_TONE, OnboardingState.TONE_AUTO);
        draftLikes = store.text(OnboardingState.KEY_USER_LIKES, "");
        draftPreset = store.text(SettingsMigration.KEY_PRESET, SettingsMigration.PRESET_BALANCED);
        draftDepth = store.text(OnboardingState.KEY_THINKING_DEPTH, OnboardingState.DEPTH_NATURAL);
        draftReactionMode = store.text(OnboardingState.KEY_REACTION_MODE, OnboardingState.REACT_BUBBLE_BODY);
        previewSizeDp = store.number("characterSize", 112);
        draftSide = store.text(OnboardingState.KEY_OVERLAY_SIDE, OnboardingState.SIDE_RIGHT);
        draftSaveHistory = store.prefs.getBoolean("history", false);
        draftSaveNarrative = store.prefs.getBoolean("narrativeMemory", false);
        draftSpoilerGuard = store.prefs.getBoolean(OnboardingState.KEY_SPOILER_GUARD, true);
        draftLifeSupport = store.number("lifeSupport", 0);
        draftUseDeepSeek = "cloud".equals(store.text("mode", Ai.DEVICE)) && "deepseek".equals(store.text("provider", ""));
        draftDayBudget = store.number("dailyBudgetCents", 100);
        draftMonthBudget = store.number("monthlyBudgetCents", UsageBudget.DEFAULT_MONTHLY_BUDGET_CENTS);
        // Fail-closed: observation and cloud sharing always start OFF unless already consented
        draftObserve = store.flag("observe");
        draftAudio = store.flag("audioContext");
        draftShareCloud = store.flag("shareContext");
        draftShareImages = store.flag("deepseekImages");
        draftUsePsdTachie = store.flag("usePsdTachie");
    }

    private boolean usingPsdPreview() {
        return draftUsePsdTachie && psdArt != null && psdArt.isReady();
    }

    private void reloadPsdPreviewAsync(Context c) {
        if (!PsdLayerPack.hasAvailablePack(c)) {
            psdArt = null;
            return;
        }
        Context appCtx = c.getApplicationContext();
        new Thread(() -> {
            try {
                PsdTachieMapping mapping = PsdLayerPack.loadDefaultMapping(appCtx);
                PsdTachieDrawable drawable = new PsdTachieDrawable(appCtx, mapping);
                new Handler(Looper.getMainLooper()).post(() -> {
                    if (detached) return;
                    psdArt = drawable.isReady() ? drawable : null;
                    applyActiveActorDrawable();
                    updateActorPreviewSize();
                    if (step == OnboardingState.STEP_TACHIE_SETUP) renderStep();
                });
            } catch (Exception | OutOfMemoryError ignored) { /* keep WebpMascot fallback */ }
        }, "OnboardingPsdArt").start();
    }

    private void applyActiveActorDrawable() {
        if (usingPsdPreview()) {
            actorView.setBackground(psdArt);
            actorView.setText("");
            psdArt.update(currentExpression, "idle", false, "", false,
                    !Ui.reducedMotion(getContext()),
                    power != null && power.isPowerSaveMode(), 0.9f);
        } else if (art != null) {
            actorView.setBackground(art);
            actorView.setText("");
            art.invalidateSelf();
        }
    }

    void onPsdImportStarted() {
        tachieImporting = true;
        tachieImportStatus = "PSD立ち絵を読み込んでいます…";
        if (step == OnboardingState.STEP_TACHIE_SETUP) renderStep();
    }

    void onPsdImportProgress(int done, int total, String label) {
        String suffix = (label == null || label.isBlank()) ? "" : "（" + label + "）";
        tachieImportStatus = "表情を準備中… " + done + "/" + total + suffix;
        if (tachieStatusView != null) {
            tachieStatusView.setText(tachieImportStatus);
        }
    }

    void onPsdImportFinished(PsdLayerPack.Meta meta, String errorMessage) {
        tachieImporting = false;
        if (meta != null) {
            draftUsePsdTachie = true;
            OnboardingState.saveTachiePreference(store.prefs, true);
            tachieImportStatus = "取り込み完了：" + meta.sourceName + "（" + meta.presetCount + "表情）";
            currentExpression = "happy";
            setBubble("わあ、新しい立ち絵が届きましたわ！下のボタンで表情も試してみてくださいね。");
            reloadPsdPreviewAsync(getContext());
        } else {
            String reason = (errorMessage == null || errorMessage.isBlank()) ? "ファイルを確認してください" : errorMessage;
            tachieImportStatus = "取り込めませんでした：" + reason + "\n（内蔵立ち絵のまま次へ進めます）";
        }
        if (step == OnboardingState.STEP_TACHIE_SETUP) renderStep();
    }

    private void loadMascotAsync(Context c) {
        var assets = c.getAssets();
        reloadPsdPreviewAsync(c);
        new Thread(() -> {
            try {
                var drawable = new WebpMascot(assets,
                        () -> resumed && isShown() && (power == null || power.isInteractive()), 512);
                new Handler(Looper.getMainLooper()).post(() -> {
                    if (detached) return;
                    art = drawable;
                    applyActiveActorDrawable();
                    triggerPreviewClip("welcome", "happy");
                    actorView.post(mascotTick);
                });
            } catch (Exception | OutOfMemoryError ignored) { /* keep warm fallback */ }
        }, "OnboardingArt").start();
    }

    private final Runnable mascotTick = new Runnable() {
        @Override public void run() {
            if (detached || !resumed || !isShown()) return;
            boolean saving = power != null && power.isPowerSaveMode();
            boolean breathe = !Ui.reducedMotion(getContext());
            if (usingPsdPreview()) {
                if (actorView.getBackground() != psdArt) actorView.setBackground(psdArt);
                psdArt.update(currentExpression, "idle", false, "", false, breathe, saving, 0.9f);
            } else if (art != null) {
                if (actorView.getBackground() != art) actorView.setBackground(art);
                art.setFacing("front", 0f);
                art.update(currentExpression, "idle", 0, false, false, "", false, breathe, saving, 0.9f);
            }
            actorView.postDelayed(this, saving ? 450 : 140);
        }
    };

    private String currentExpression = "happy";

    private void triggerPreviewClip(String clipId, String expression) {
        currentExpression = expression == null ? "happy" : expression;
        if (usingPsdPreview()) {
            psdArt.update(currentExpression, "idle", false, "", false,
                    !Ui.reducedMotion(getContext()),
                    power != null && power.isPowerSaveMode(), 0.9f);
            return;
        }
        if (art == null) return;
        long now = android.os.SystemClock.elapsedRealtime();
        if ("welcome".equals(clipId)) {
            art.track.welcome("welcome", now);
        } else {
            art.track.trigger(new BodyMotion.Cue(clipId, "", now, 1800L, 0.85f, 0.7f, false));
        }
        art.invalidateSelf();
    }

    private void setBubble(String text) {
        bubbleView.setText(text);
        bubbleView.setBackground(Ui.outlined(getContext(), Ui.bubbleBg(), Ui.bubbleBorder(), 20));
        bubbleView.setTextColor(Ui.textColor());
    }

    private void updateActorPreviewSize() {
        int px = Ui.dp(getContext(), Math.round(previewSizeDp * 1.25f));
        int h = usingPsdPreview() ? Math.min(Ui.dp(getContext(), 210), Math.round(px * 1.18f)) : px;
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(px, h);
        actorView.setLayoutParams(lp);
    }

    void running(boolean on) {
        resumed = on;
        scene.running(on);
        actorView.removeCallbacks(mascotTick);
        if (on && (art != null || psdArt != null)) actorView.post(mascotTick);
    }

    int currentStep() { return step; }

    boolean handleBack() {
        if (step > OnboardingState.STEP_WELCOME) {
            goToStep(step - 1);
            return true;
        }
        return false;
    }

    void goToStep(int target) {
        step = Math.max(OnboardingState.STEP_WELCOME, Math.min(OnboardingState.STEP_READY, target));
        OnboardingState.saveStep(store.prefs, step);
        renderStep();
    }

    private void renderStep() {
        Context c = getContext();
        renderDots(c);
        cardBody.removeAllViews();
        navRow.removeAllViews();
        navRow.setBackgroundColor(Ui.tabBar());
        updateActorPreviewSize();

        LinearLayout card = Ui.card(c);
        TextView title = Ui.title(c, OnboardingState.stepTitle(step), 19);
        card.addView(title);

        switch (step) {
            case OnboardingState.STEP_WELCOME -> buildStep1Welcome(c, card);
            case OnboardingState.STEP_TACHIE_SETUP -> buildStepTachieSetup(c, card);
            case OnboardingState.STEP_ABOUT_YOU -> buildStep2AboutYou(c, card);
            case OnboardingState.STEP_HOW_TO_SPEND -> buildStep3HowToSpend(c, card);
            case OnboardingState.STEP_CHAT_PREP -> buildStep4ChatPrep(c, card);
            case OnboardingState.STEP_OBSERVE_PREP -> buildStep5ObservePrep(c, card);
            default -> buildStep6Ready(c, card);
        }

        cardBody.addView(card, new LinearLayout.LayoutParams(-1, -2));
        cardScroll.post(() -> cardScroll.scrollTo(0, 0));
    }

    private void renderDots(Context c) {
        dotsRow.removeAllViews();
        for (int i = 0; i < OnboardingState.TOTAL_STEPS; i++) {
            View dot = new View(c);
            boolean active = i == step;
            boolean done = i < step;
            int color = active ? Ui.accent() : done ? Ui.wood() : Ui.border();
            dot.setBackground(Ui.background(c, color, 8));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                    Ui.dp(c, active ? 22 : 8), Ui.dp(c, 8));
            lp.setMargins(Ui.dp(c, 4), 0, Ui.dp(c, 4), 0);
            dotsRow.addView(dot, lp);
        }
        TextView counter = Ui.text(c, " " + (step + 1) + "/" + OnboardingState.TOTAL_STEPS, 12, Ui.muted());
        counter.setBackground(Ui.background(c, Ui.bubbleBg(), 12));
        Ui.padding(counter, 8, 2);
        LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(-2, -2);
        clp.leftMargin = Ui.dp(c, 6);
        dotsRow.addView(counter, clp);
    }

    // ---- Step 1: はじめまして ----
    private void buildStep1Welcome(Context c, LinearLayout card) {
        setBubble("はじめまして、東北イタコですわ。これから一緒に縁側で過ごしましょうね。");
        triggerPreviewClip("welcome", "happy");

        Ui.spaced(card, Ui.text(c,
                "ゲームも、動画も、読書も。すぐそばで表情や言葉で一緒に楽しむ AI コンパニオンです。", 14, Ui.textColor()), 8);
        String[] points = {
                "・ 縁側でタップするだけですぐお話しできます",
                "・ 他のアプリの上でも表情や身振りで一緒に過ごせます",
                "・ 観察や外部送信は、あなたの許可なく始まりません"
        };
        for (String p : points) {
            Ui.spaced(card, Ui.text(c, p, 13, Ui.muted()), 5);
        }

        addNavButton(c, "スキップ", false, () -> {
            OnboardingState.skipSafely(store.prefs);
            host.onOnboardingFinished();
        });
        addNavSpacer(c);
        addNavButton(c, "はじめる", true, () -> goToStep(OnboardingState.STEP_TACHIE_SETUP));
    }

    // ---- Step 2: 立ち絵の準備（任意・東北イタコ PSD 専用ガイド） ----
    private void buildStepTachieSetup(Context c, LinearLayout card) {
        setBubble("わたくしの立ち絵（PSD / ZIP）をお持ちでしたら、ここで取り込めますわ。あとからでも大丈夫ですの。");
        triggerPreviewClip("nod", currentExpression);

        Ui.spaced(card, Ui.text(c,
                "対応立ち絵：" + OnboardingState.PSD_TACHIE_SOURCE_LABEL + "\n"
                        + "感情表現の動きは、このレイヤー分け PSD 立ち絵に合わせて調整しています。",
                13, Ui.textColor()), 8);
        Ui.spaced(card, Ui.text(c,
                "※ 配布元の利用規約および株式会社 SSS LLC の公式ガイドラインをご自身で確認のうえご利用ください。選んだファイルはスマホ内部だけに保存されます（二次配布・外部送信なし）。",
                11, Ui.muted()), 4);

        LinearLayout guideBox = Ui.column(c);
        guideBox.setBackground(Ui.outlined(c, Ui.surface(), Ui.border(), 14));
        Ui.padding(guideBox, 12, 10);
        guideBox.addView(Ui.text(c, "取り込み手順（3ステップ）", 13, Ui.textColor()));
        Ui.spaced(guideBox, Ui.text(c,
                "1. 下の「公式配布ページを開く」から配布ページを開き、利用規約を確認のうえ立ち絵（.psd または .zip）をスマホに保存\n"
                        + "2. Engawa に戻って「立ち絵（PSD / ZIP）を選ぶ」から保存したファイルを選択\n"
                        + "3. 読み込み完了後、上のプレビューで表情を確認",
                12, Ui.muted()), 4);
        Ui.spaced(card, guideBox, 10);

        PsdLayerPack.Meta meta = PsdLayerPack.loadMeta(c);
        String baseStatus = OnboardingState.tachieStatusSummary(
                meta != null && !meta.bundled,
                meta != null && meta.bundled,
                meta != null ? meta.sourceName : "",
                meta != null ? meta.presetCount : 0);
        String displayStatus = tachieImportStatus.isEmpty() ? baseStatus : baseStatus + "\n" + tachieImportStatus;
        tachieStatusView = Ui.text(c, displayStatus, 12, Ui.accentInk());
        tachieStatusView.setBackground(Ui.outlined(c, Ui.accentSoft(), Ui.border(), 12));
        Ui.padding(tachieStatusView, 12, 8);
        Ui.spaced(card, tachieStatusView, 8);

        Button sourceBtn = Ui.pillButton(c,
                "公式配布ページを開く（ニコニコ静画）",
                Ui.surface(), Ui.wood(), Ui.border(),
                host::onOpenPsdSourcePage);
        Ui.spaced(card, sourceBtn, 8);

        Button pickBtn = Ui.pillButton(c,
                tachieImporting ? "読み込み中…" : "立ち絵（PSD / ZIP）を選ぶ",
                Ui.accent(), Ui.accentOnFill(), 0,
                host::onPickPsdTachie);
        pickBtn.setEnabled(!tachieImporting);
        Ui.spaced(card, pickBtn, 10);

        if (meta != null) {
            Switch swUsePsd = makeSwitch(c, "取り込んだPSD立ち絵を使う", draftUsePsdTachie, v -> {
                draftUsePsdTachie = v;
                OnboardingState.saveTachiePreference(store.prefs, v);
                if (MuseOverlay.active != null) MuseOverlay.active.reloadAnimationEngine();
                applyActiveActorDrawable();
                updateActorPreviewSize();
            });
            Ui.spaced(card, swUsePsd, 8);

            Ui.spaced(card, Ui.text(c, "表情プレビューを試す（通信 0 回）", 12, Ui.textColor()), 6);
            LinearLayout expRow = Ui.row(c);
            String[] exps = {"happy", "surprise", "shy", "think"};
            String[] expLabels = {"にっこり", "おどろき", "照れ", "考え中"};
            for (int i = 0; i < exps.length; i++) {
                String key = exps[i];
                Button eb = Ui.pillButton(c, expLabels[i], Ui.surface(), Ui.wood(), Ui.border(), () -> {
                    var rx = OnboardingState.previewForTachieExpression(key);
                    triggerPreviewClip(rx.clipId(), rx.expression());
                    setBubble(rx.bubbleText());
                });
                eb.setTextSize(11);
                Ui.padding(eb, 6, 6);
                LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, Ui.dp(c, 40), 1);
                if (i < exps.length - 1) lp.rightMargin = Ui.dp(c, 4);
                expRow.addView(eb, lp);
            }
            Ui.spaced(card, expRow, 4);
        } else {
            Ui.spaced(card, Ui.text(c,
                    "※ 今すぐ持っていなくても大丈夫です。後から「人物 → プロフィール」でいつでも読み込めます。",
                    11, Ui.muted()), 6);
        }

        addNavButton(c, "戻る", false, () -> goToStep(OnboardingState.STEP_WELCOME));
        addNavSpacer(c);
        addNavButton(c, "あとで設定", false, () -> goToStep(OnboardingState.STEP_ABOUT_YOU));
        addNavButton(c, "次へ", true, () -> goToStep(OnboardingState.STEP_ABOUT_YOU));
    }

    // ---- Step 2: あなたのことを教えてください ----
    private void buildStep2AboutYou(Context c, LinearLayout card) {
        setBubble("お名前や好きなことを教えてくださいますか？ 空欄のままでも大丈夫ですわ。");
        triggerPreviewClip("curious_lean", "happy");

        Ui.spaced(card, Ui.text(c, "すべて任意です。後からいつでも変更できます。", 12, Ui.muted()), 4);

        Ui.spaced(card, Ui.text(c, "呼び名（任意）", 13, Ui.textColor()), 10);
        EditText nameField = Ui.input(c, "例：〇〇さん、ニックネーム", draftCallName);
        Ui.spaced(card, nameField, 4);

        Ui.spaced(card, Ui.text(c, "話し方の好み", 13, Ui.textColor()), 10);
        LinearLayout toneRow = Ui.row(c);
        String[] tones = {OnboardingState.TONE_AUTO, OnboardingState.TONE_POLITE, OnboardingState.TONE_FRIENDLY};
        String[] toneLabels = {"おまかせ", "丁寧", "親しみやすい"};
        for (int i = 0; i < tones.length; i++) {
            String toneVal = tones[i];
            boolean sel = toneVal.equals(draftTone);
            Button b = Ui.pillButton(c, toneLabels[i],
                    sel ? Ui.accentSoft() : Ui.surface(),
                    sel ? Ui.accentInk() : Ui.muted(),
                    sel ? Ui.accent() : Ui.border(), () -> {
                        draftCallName = nameField.getText().toString();
                        draftTone = toneVal;
                        triggerPreviewClip("nod", "happy");
                        setBubble(OnboardingState.TONE_FRIENDLY.equals(toneVal)
                                ? "親しみやすい感じでお話ししますね！"
                                : OnboardingState.TONE_POLITE.equals(toneVal)
                                        ? "丁寧に寄り添ってお話しいたしますわ。"
                                        : "自然な口調でお話ししますわね。");
                        renderStep();
                    });
            b.setTextSize(12);
            Ui.padding(b, 8, 6);
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, Ui.dp(c, 42), 1);
            if (i < tones.length - 1) lp.rightMargin = Ui.dp(c, 6);
            toneRow.addView(b, lp);
        }
        Ui.spaced(card, toneRow, 6);

        Ui.spaced(card, Ui.text(c, "好きなこと（任意）", 13, Ui.textColor()), 10);
        EditText likesField = Ui.input(c, "例：RPG、アニメ鑑賞、ミステリー小説", draftLikes);
        Ui.spaced(card, likesField, 4);

        addNavButton(c, "戻る", false, () -> {
            draftCallName = nameField.getText().toString();
            draftLikes = likesField.getText().toString();
            goToStep(OnboardingState.STEP_TACHIE_SETUP);
        });
        addNavSpacer(c);
        addNavButton(c, "スキップ", false, () -> goToStep(OnboardingState.STEP_HOW_TO_SPEND));
        addNavButton(c, "次へ", true, () -> {
            draftCallName = nameField.getText().toString();
            draftLikes = likesField.getText().toString();
            OnboardingState.saveAboutYou(store.prefs, draftCallName, draftTone, draftLikes);
            goToStep(OnboardingState.STEP_HOW_TO_SPEND);
        });
    }

    // ---- Step 3: どんなふうに過ごしましょうか？ ----
    private void buildStep3HowToSpend(Context c, LinearLayout card) {
        setBubble("タップして試してみてくださいね。その場で雰囲気や大きさを確かめられますわ。");

        Ui.spaced(card, Ui.text(c, "おしゃべりの頻度", 13, Ui.textColor()), 8);
        LinearLayout freqRow = Ui.row(c);
        String[] presets = {SettingsMigration.PRESET_QUIET, SettingsMigration.PRESET_BALANCED, SettingsMigration.PRESET_LIVELY};
        String[] presetLabels = {"静か", "自然", "賑やか"};
        for (int i = 0; i < presets.length; i++) {
            String val = presets[i];
            boolean sel = val.equals(draftPreset);
            Button b = Ui.pillButton(c, presetLabels[i],
                    sel ? Ui.accentSoft() : Ui.surface(),
                    sel ? Ui.accentInk() : Ui.muted(),
                    sel ? Ui.accent() : Ui.border(), () -> {
                        draftPreset = val;
                        var rx = OnboardingState.previewForFrequency(val);
                        triggerPreviewClip(rx.clipId(), rx.expression());
                        setBubble(rx.bubbleText());
                        renderStep();
                    });
            b.setTextSize(13);
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, Ui.dp(c, 42), 1);
            if (i < 2) lp.rightMargin = Ui.dp(c, 6);
            freqRow.addView(b, lp);
        }
        Ui.spaced(card, freqRow, 4);

        Ui.spaced(card, Ui.text(c, "考える深さ（クラウド利用時の相談目安）", 13, Ui.textColor()), 10);
        LinearLayout depthRow = Ui.row(c);
        String[] depths = {OnboardingState.DEPTH_LIGHT, OnboardingState.DEPTH_NATURAL, OnboardingState.DEPTH_DEEP};
        String[] depthLabels = {"控えめ", "自然", "たっぷり"};
        for (int i = 0; i < depths.length; i++) {
            String val = depths[i];
            String lbl = depthLabels[i];
            boolean sel = val.equals(draftDepth);
            Button b = Ui.pillButton(c, lbl,
                    sel ? Ui.accentSoft() : Ui.surface(),
                    sel ? Ui.accentInk() : Ui.muted(),
                    sel ? Ui.accent() : Ui.border(), () -> {
                        draftDepth = val;
                        triggerPreviewClip("interesting", "think");
                        setBubble("考える深さを「" + lbl + "」にしましたわ。ご予算上限は常に守ります。");
                        renderStep();
                    });
            b.setTextSize(13);
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, Ui.dp(c, 42), 1);
            if (i < 2) lp.rightMargin = Ui.dp(c, 6);
            depthRow.addView(b, lp);
        }
        Ui.spaced(card, depthRow, 4);

        Ui.spaced(card, Ui.text(c, "反応方法", 13, Ui.textColor()), 10);
        LinearLayout reactRow = Ui.row(c);
        String[] rModes = {OnboardingState.REACT_BODY_ONLY, OnboardingState.REACT_BUBBLE_BODY};
        String[] rLabels = {"身体演技のみ", "吹き出し＋身体演技"};
        for (int i = 0; i < rModes.length; i++) {
            String val = rModes[i];
            boolean sel = val.equals(draftReactionMode);
            Button b = Ui.pillButton(c, rLabels[i],
                    sel ? Ui.accentSoft() : Ui.surface(),
                    sel ? Ui.accentInk() : Ui.muted(),
                    sel ? Ui.accent() : Ui.border(), () -> {
                        draftReactionMode = val;
                        var rx = OnboardingState.previewForReactionMode(val);
                        triggerPreviewClip(rx.clipId(), rx.expression());
                        setBubble(rx.bubbleText());
                        renderStep();
                    });
            b.setTextSize(12);
            Ui.padding(b, 8, 6);
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, Ui.dp(c, 42), 1);
            if (i == 0) lp.rightMargin = Ui.dp(c, 6);
            reactRow.addView(b, lp);
        }
        Ui.spaced(card, reactRow, 4);

        Ui.spaced(card, Ui.text(c, "常駐キャラクターの大きさ・初期位置", 13, Ui.textColor()), 10);
        LinearLayout sizeRow = Ui.row(c);
        int[] sizes = {90, 112, 136};
        String[] sizeLabels = {"小さめ", "標準", "大きめ"};
        for (int i = 0; i < sizes.length; i++) {
            int val = sizes[i];
            boolean sel = (i == 0 && previewSizeDp < 100) || (i == 1 && previewSizeDp >= 100 && previewSizeDp <= 124) || (i == 2 && previewSizeDp > 124);
            Button b = Ui.pillButton(c, sizeLabels[i],
                    sel ? Ui.woodSoft() : Ui.surface(),
                    sel ? Ui.wood() : Ui.muted(),
                    sel ? Ui.wood() : Ui.border(), () -> {
                        previewSizeDp = val;
                        updateActorPreviewSize();
                        var rx = OnboardingState.previewForSize(val);
                        triggerPreviewClip(rx.clipId(), rx.expression());
                        setBubble(rx.bubbleText());
                        renderStep();
                    });
            b.setTextSize(12);
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, Ui.dp(c, 40), 1);
            if (i < 2) lp.rightMargin = Ui.dp(c, 6);
            sizeRow.addView(b, lp);
        }
        Ui.spaced(card, sizeRow, 4);

        LinearLayout sideRow = Ui.row(c);
        String[] sides = {OnboardingState.SIDE_LEFT, OnboardingState.SIDE_RIGHT};
        String[] sideLabels = {"左側から開始", "右側から開始"};
        for (int i = 0; i < 2; i++) {
            String val = sides[i];
            boolean sel = val.equals(draftSide);
            Button b = Ui.pillButton(c, sideLabels[i],
                    sel ? Ui.woodSoft() : Ui.surface(),
                    sel ? Ui.wood() : Ui.muted(),
                    sel ? Ui.wood() : Ui.border(), () -> {
                        draftSide = val;
                        renderStep();
                    });
            b.setTextSize(12);
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, Ui.dp(c, 40), 1);
            if (i == 0) lp.rightMargin = Ui.dp(c, 6);
            sideRow.addView(b, lp);
        }
        Ui.spaced(card, sideRow, 6);

        // Collapsible optional settings (記憶保存・ネタバレ防止・生活サポート)
        Ui.spaced(card, Ui.subtleRowButton(c,
                showMoreOptions ? "任意オプションを閉じる ▲" : "記憶・ネタバレ防止・生活サポート（任意） ▼", () -> {
                    showMoreOptions = !showMoreOptions;
                    renderStep();
                }), 10);
        if (showMoreOptions) {
            Switch swMem = makeSwitch(c, "会話と作品ごとの思い出を端末に保存する", draftSaveHistory || draftSaveNarrative, v -> {
                draftSaveHistory = v;
                draftSaveNarrative = v;
            });
            Switch swSpoiler = makeSwitch(c, "見ていない先の展開を話さない（ネタバレ防止）", draftSpoilerGuard, v -> draftSpoilerGuard = v);
            Switch swLife = makeSwitch(c, "生活サポート（休憩や就寝のやさしい声かけ）", draftLifeSupport > 0, v -> draftLifeSupport = v ? 1 : 0);
            Ui.spaced(card, swMem, 6);
            Ui.spaced(card, swSpoiler, 4);
            Ui.spaced(card, swLife, 4);
        }

        addNavButton(c, "戻る", false, () -> goToStep(OnboardingState.STEP_ABOUT_YOU));
        addNavSpacer(c);
        addNavButton(c, "次へ", true, () -> {
            OnboardingState.saveHowToSpend(store.prefs, draftPreset, draftDepth, draftReactionMode,
                    previewSizeDp, draftSide, draftSaveHistory, draftSaveNarrative,
                    draftSpoilerGuard, draftLifeSupport);
            goToStep(OnboardingState.STEP_CHAT_PREP);
        });
    }

    // ---- Step 4: 会話の準備 ----
    private void buildStep4ChatPrep(Context c, LinearLayout card) {
        setBubble("API キーの登録はあとからでも大丈夫ですわ。端末内だけでも表情や生活を楽しめます。");
        triggerPreviewClip("read", "happy");

        boolean keyStored = "deepseek\nhttps://api.deepseek.com".equals(store.text("keyEndpoint", ""))
                && !store.text("encryptedKey", "").isBlank();

        Ui.spaced(card, Ui.text(c,
                "DeepSeek API キーを登録すると自然な会話ができます。未登録でも「端末内のみ」で始められます。",
                13, Ui.muted()), 6);

        EditText keyInput = Ui.input(c, keyStored ? "登録済み（空欄で維持）" : "DeepSeek API キー（任意・後回し可）", draftApiKey);
        keyInput.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        keyInput.setSaveEnabled(false);
        keyInput.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        Ui.spaced(card, keyInput, 8);

        Ui.spaced(card, Ui.text(c, "API 利用上限（米セント・0 で停止）", 12, Ui.textColor()), 8);
        Ui.spaced(card, Ui.text(c, "目安：月60時間の共同鑑賞で 500円/月 目標（100セント≒約150円・330セント≒約500円）", 11, Ui.muted()), 3);
        LinearLayout budgetRow = Ui.row(c);
        LinearLayout dayCol = Ui.column(c);
        dayCol.addView(Ui.text(c, "1日の上限（セント）", 11, Ui.muted()));
        EditText dayIn = Ui.input(c, "例: 100", String.valueOf(draftDayBudget));
        dayIn.setInputType(InputType.TYPE_CLASS_NUMBER);
        Ui.spaced(dayCol, dayIn, 2);
        LinearLayout monCol = Ui.column(c);
        monCol.addView(Ui.text(c, "1か月の上限（セント）", 11, Ui.muted()));
        EditText monIn = Ui.input(c, "例: 330〜1000", String.valueOf(draftMonthBudget));
        monIn.setInputType(InputType.TYPE_CLASS_NUMBER);
        Ui.spaced(monCol, monIn, 2);
        LinearLayout.LayoutParams blp1 = new LinearLayout.LayoutParams(0, -2, 1);
        blp1.rightMargin = Ui.dp(c, 8);
        budgetRow.addView(dayCol, blp1);
        budgetRow.addView(monCol, new LinearLayout.LayoutParams(0, -2, 1));
        Ui.spaced(card, budgetRow, 4);

        Ui.spaced(card, Ui.text(c,
                "※ 接続テストは外部通信を行い、わずかな API 費用が発生する場合があります。押した場合のみ実行されます。",
                11, Ui.muted()), 8);

        Ui.spaced(card, Ui.pillButton(c, "接続テストを実行する", Ui.surface(), Ui.wood(), Ui.border(), () -> {
            draftApiKey = keyInput.getText().toString().strip();
            boolean mockMode = "mock".equals(store.text("mode", "")) || store.flag("offline");
            if (mockMode) {
                draftConnStatus = "モック/オフライン環境のため通信せず確認完了（外部通信 0 回）";
                setBubble("通信なしで接続手順を確認できましたわ。このまま進めます。");
                renderStep();
                return;
            }
            if (draftApiKey.isEmpty() && !keyStored) {
                draftConnStatus = "API キーが未入力です。あとから設定画面でも登録できます。";
                renderStep();
                return;
            }
            try {
                if (!draftApiKey.isEmpty()) Keys.save(store, draftApiKey, "deepseek\nhttps://api.deepseek.com");
                draftUseDeepSeek = true;
                draftConnStatus = "キーを Android Keystore に安全に保存しました（実通信はチャット開始時に行います）。";
                setBubble("準備できましたわ！ もし通信できなくても端末内モードで続けられます。");
            } catch (Exception e) {
                draftConnStatus = "キーを保存できませんでしたが、端末内モードのまま初回体験を続けられます。";
            }
            renderStep();
        }), 8);

        if (!draftConnStatus.isEmpty()) {
            Ui.spaced(card, Ui.text(c, draftConnStatus, 12, Ui.accentInk()), 6);
        }

        Runnable persistStep4 = () -> {
            draftApiKey = keyInput.getText().toString().strip();
            draftDayBudget = parsePositiveInt(dayIn.getText().toString(), 100);
            draftMonthBudget = parsePositiveInt(monIn.getText().toString(), 1000);
            boolean hasKey = keyStored;
            if (!draftApiKey.isEmpty()) {
                try {
                    Keys.save(store, draftApiKey, "deepseek\nhttps://api.deepseek.com");
                    hasKey = true;
                    draftUseDeepSeek = true;
                } catch (Exception ignored) { /* continue safely in device mode */ }
            }
            OnboardingState.saveChatPrep(store.prefs, draftUseDeepSeek || hasKey, hasKey, draftDayBudget, draftMonthBudget);
        };

        addNavButton(c, "戻る", false, () -> goToStep(OnboardingState.STEP_HOW_TO_SPEND));
        addNavSpacer(c);
        addNavButton(c, "あとで設定", false, () -> {
            OnboardingState.saveChatPrep(store.prefs, false, keyStored, draftDayBudget, draftMonthBudget);
            goToStep(OnboardingState.STEP_OBSERVE_PREP);
        });
        addNavButton(c, "次へ", true, () -> {
            persistStep4.run();
            goToStep(OnboardingState.STEP_OBSERVE_PREP);
        });
    }

    // ---- Step 5: 一緒に見るための準備 (Issue #5 §8.4 + Phase 15 privacy) ----
    private void buildStep5ObservePrep(Context c, LinearLayout card) {
        setBubble("観察や外部送信は許可したものだけ利用します。オフのままでも大丈夫ですわ。");
        triggerPreviewClip("nod", "calm");

        Ui.spaced(card, Ui.text(c,
                "・ 端末内観察：画面の文字や再生音を端末内で読み取り、反応に使います。\n"
                        + "・ 記憶の保存：会話や思い出を端末内 SQLite に保存します。\n"
                        + "・ クラウド送信：許可した場合のみ、機密情報をマスクして送信します。",
                12, Ui.textColor()), 6);

        // Explicit §8.4 warning (semantic tint + warning text, never color alone)
        TextView warn = Ui.text(c,
                "【ご注意】銀行・決済、パスワード管理、個人的なメッセージなど、大切な情報を扱うアプリは観察対象から外してください。",
                12, Ui.danger());
        warn.setBackground(Ui.outlined(c, Ui.dangerSoft(), Ui.danger(), 14));
        Ui.padding(warn, 12, 8);
        Ui.spaced(card, warn, 8);

        Ui.spaced(card, Ui.subtleRowButton(c, "観察から除外するアプリを選ぶ（手動除外リスト）", host::onOpenExcludeApps), 8);

        Switch swObserve = makeSwitch(c, "端末内での画面観察を許可する", draftObserve, v -> {
            draftObserve = v;
            if (!v) draftAudio = false;
            renderStep();
        });
        Switch swAudio = makeSwitch(c, "前面の再生音の分析も許可する（録音保存なし）", draftAudio, v -> {
            draftAudio = draftObserve && v;
        });
        swAudio.setEnabled(draftObserve);
        Switch swCloud = makeSwitch(c, "クラウドへのデータ送信を許可する（端末内観察とは別同意）", draftShareCloud, v -> {
            draftShareCloud = v;
            if (!v) draftShareImages = false;
            renderStep();
        });
        Switch swImg = makeSwitch(c, "許可した画面の画像もクラウドへ送信する", draftShareImages, v -> {
            draftShareImages = draftShareCloud && v;
        });
        swImg.setEnabled(draftShareCloud);

        Ui.spaced(card, swObserve, 8);
        Ui.spaced(card, swAudio, 4);
        Ui.spaced(card, swCloud, 6);
        Ui.spaced(card, swImg, 4);

        // OS permissions guidance (never bypassed)
        boolean canOverlay = Settings.canDrawOverlays(c);
        boolean canAccess = ScreenAccess.active != null;
        Ui.spaced(card, Ui.subtleRowButton(c,
                canOverlay ? "他のアプリの上に表示する権限：許可済み" : "他のアプリの上に表示する権限を確認（任意）",
                host::onRequestOverlayPermission), 8);
        if (draftObserve) {
            Ui.spaced(card, Ui.subtleRowButton(c,
                    canAccess ? "ユーザー補助サービス：接続済み" : "ユーザー補助設定を開く（観察に必要）",
                    host::onRequestAccessibilityPermission), 6);
        }

        addNavButton(c, "戻る", false, () -> goToStep(OnboardingState.STEP_CHAT_PREP));
        addNavSpacer(c);
        addNavButton(c, "観察なしで進む", false, () -> {
            draftObserve = false;
            draftAudio = false;
            OnboardingState.saveObserveConsent(store.prefs, false, false, draftShareCloud, draftShareImages);
            goToStep(OnboardingState.STEP_READY);
        });
        addNavButton(c, "確認して次へ", true, () -> {
            OnboardingState.saveObserveConsent(store.prefs, draftObserve, draftAudio, draftShareCloud, draftShareImages);
            goToStep(OnboardingState.STEP_READY);
        });
    }

    // ---- Step 6: これから、よろしくお願いしますね。 ----
    private void buildStep6Ready(Context c, LinearLayout card) {
        String greeting = OnboardingState.greetingForName(draftCallName);
        setBubble(greeting);
        triggerPreviewClip("win", "happy");

        Ui.spaced(card, Ui.text(c, greeting, 14, Ui.textColor()), 8);
        String tachieLine = (draftUsePsdTachie && PsdLayerPack.hasAvailablePack(c))
                ? "PSD立ち絵（使用中）" : "内蔵立ち絵（人物設定からいつでも変更可能）";
        String summary = "・ 立ち絵：" + tachieLine + "\n"
                + "・ 反応の雰囲気：" + SettingsMigration.presetLabel(draftPreset) + "\n"
                + "・ 観察設定：" + (draftObserve ? "端末内観察オン（いつでも停止可能）" : "オフ（縁側でいつでもオンにできます）") + "\n"
                + "・ クラウド送信：" + (draftShareCloud ? "許可済み" : "オフ（端末内のみ）");
        Ui.spaced(card, Ui.text(c, summary, 13, Ui.muted()), 8);

        addNavButton(c, "戻る", false, () -> goToStep(OnboardingState.STEP_OBSERVE_PREP));
        addNavSpacer(c);
        addNavButton(c, "縁側へ入る", true, () -> {
            OnboardingState.complete(store.prefs);
            host.onOnboardingFinished();
        });
    }

    private Switch makeSwitch(Context c, String label, boolean checked, java.util.function.Consumer<Boolean> onChange) {
        Switch sw = new Switch(c);
        sw.setText(label);
        sw.setTextSize(13);
        sw.setTextColor(Ui.textColor());
        sw.setMinHeight(Ui.dp(c, 48));
        sw.setChecked(checked);
        sw.setOnCheckedChangeListener((b, isChecked) -> onChange.accept(isChecked));
        return sw;
    }

    private void addNavButton(Context c, String label, boolean primary, Runnable action) {
        Button b = Ui.pillButton(c, label,
                primary ? Ui.accent() : Ui.surface(),
                primary ? Ui.accentOnFill() : Ui.wood(),
                primary ? 0 : Ui.border(), action);
        b.setTextSize(13);
        Ui.padding(b, 16, 8);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-2, Ui.dp(c, 46));
        lp.leftMargin = Ui.dp(c, 6);
        navRow.addView(b, lp);
    }

    private void addNavSpacer(Context c) {
        navRow.addView(new View(c), new LinearLayout.LayoutParams(0, 1, 1));
    }

    private static int parsePositiveInt(String raw, int fallback) {
        if (raw == null || !raw.strip().matches("[0-9]{1,7}")) return fallback;
        try { return Integer.parseInt(raw.strip()); } catch (NumberFormatException e) { return fallback; }
    }

    @Override protected void onDetachedFromWindow() {
        detached = true;
        running(false);
        super.onDetachedFromWindow();
    }
}
