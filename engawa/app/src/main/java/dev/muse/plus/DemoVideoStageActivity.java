package dev.muse.plus;

import android.app.Activity;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Bundle;
import android.os.Debug;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.util.Log;
import android.util.TypedValue;
import android.view.Choreographer;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;
import dev.engawa.dialogue.A3ContinuousDialogueSession;
import dev.engawa.dialogue.DialogueMemoryStore;
import dev.engawa.dialogue.LookaheadQueue;
import dev.engawa.dialogue.SemanticDeltaReplanner;
import dev.engawa.dialogue.SpeechOutputAdapter;
import dev.engawa.dialogue.ThreeEdgeRelationship;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.Locale;
import org.json.JSONObject;

/**
 * Debug-only real Android 15 vertical demo video stage (1080x2400 portrait).
 * Launches via:
 *   adb shell am start -n dev.muse.plus/.DemoVideoStageActivity --es scenario A --ei startSec 0
 * Never active in release builds (fails closed when !BuildConfig.DEBUG).
 */
public final class DemoVideoStageActivity extends Activity {
    private static final String TAG = "DemoStage";
    private final Handler main = new Handler(Looper.getMainLooper());
    private final LookaheadQueue lookahead = new LookaheadQueue();
    private final SemanticDeltaReplanner replanner = new SemanticDeltaReplanner();
    private final T3ExpressionBridge bridgeA = new T3ExpressionBridge();
    private final T3ExpressionBridge bridgeB = new T3ExpressionBridge();
    private A3ContinuousDialogueSession dialogueSession;

    private DemoScenarioCatalog.Scenario scenario;
    private DemoMiniGameView gameView;
    private DemoPsdActorView actorA;
    private DemoPsdActorView actorB;
    private TextView hudTop;
    private TextView bubbleA;
    private TextView bubbleB;
    private TextView userBar;

    private int startSec;
    private int nextBeatIdx;
    private long stageStartMs;
    private long frameCount;
    private long droppedFrames;
    private long lastFrameNs;
    private float measuredFps;
    private int discardedTotal;
    private long lastMetricLogMs;
    private File logFile;
    private FileOutputStream logFos;
    private boolean finished;

    private final Choreographer.FrameCallback frameCb = new Choreographer.FrameCallback() {
        @Override public void doFrame(long frameTimeNanos) {
            if (finished) return;
            frameCount++;
            if (lastFrameNs > 0) {
                long diffNs = frameTimeNanos - lastFrameNs;
                if (diffNs > 34_000_000L) droppedFrames++;
                measuredFps = Math.min(120f, 1_000_000_000f / Math.max(1L, diffNs));
            }
            lastFrameNs = frameTimeNanos;
            Choreographer.getInstance().postFrameCallback(this);
        }
    };

    @Override protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        if (!BuildConfig.DEBUG) {
            finish();
            return;
        }
        // Explicitly allow screenrecord in DEBUG demo build ONLY (never release)
        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_SECURE);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);

        String scId = getIntent() != null ? getIntent().getStringExtra("scenario") : "A";
        startSec = getIntent() != null ? getIntent().getIntExtra("startSec", 0) : 0;

        String gpuJson = "";
        try (InputStream is = getAssets().open("demo_scenarios/a4_e1_gpu_replay_sample.json")) {
            gpuJson = new String(is.readAllBytes(), StandardCharsets.UTF_8);
        } catch (Exception ignored) {}
        scenario = DemoScenarioCatalog.get(scId, gpuJson);

        // Initialize real shared memory/relationship/dialogue engine core
        ThreeEdgeRelationship rel = new ThreeEdgeRelationship();
        DialogueMemoryStore mem = new DialogueMemoryStore(rel, lookahead);
        mem.addSharedEvent("m1", "一緒にボスの攻撃パターンを見切った");
        dialogueSession = new A3ContinuousDialogueSession(
                "元気・反応が速い・素直",
                "冷静・ツッコミ役・面倒見が良い",
                mem, rel, lookahead,
                new SpeechOutputAdapter() {
                    @Override public void present(dev.engawa.dialogue.DialogueEvent event) {}
                    @Override public void cancelGeneration(long generationId) {}
                    @Override public void cancelAll() {}
                }
        );

        // Prepare structured JSONL telemetry log (local device filesDir/demo_logs/)
        File logDir = new File(getFilesDir(), "demo_logs");
        logDir.mkdirs();
        logFile = new File(logDir, "scenario_" + scenario.id + (startSec > 0 ? "_p2" : "") + ".jsonl");
        try {
            logFos = new FileOutputStream(logFile, false);
        } catch (Exception e) {
            Log.w(TAG, "Failed opening log file", e);
        }

        // Ensure real Tohoku Itako PSD ZIP is imported into local cache (never bundled in APK!)
        PsdTachieMapping mapping;
        try {
            mapping = PsdLayerPack.loadDefaultMapping(this);
            if (!PsdLayerPack.hasImported(this)) {
                File tmpZip = new File(getFilesDir(), "itako_test.zip");
                if (tmpZip.isFile()) {
                    long t0 = SystemClock.elapsedRealtime();
                    PsdLayerPack.Meta meta = PsdLayerPack.importFromUri(this, Uri.fromFile(tmpZip), mapping, null);
                    Log.i(TAG, "AUTO_IMPORT_OK presets=" + meta.presetCount + " ms=" + (SystemClock.elapsedRealtime() - t0));
                }
            }
        } catch (Exception e) {
            Log.e(TAG, "PSD setup failed", e);
            finish();
            return;
        }

        buildLayout(mapping);

        // Advance beat index if starting mid-scenario (e.g., Video B part 2 at 150s)
        nextBeatIdx = 0;
        while (nextBeatIdx < scenario.beats.size() && scenario.beats.get(nextBeatIdx).atSec < startSec) {
            nextBeatIdx++;
        }

        stageStartMs = SystemClock.elapsedRealtime() - startSec * 1000L;
        lastMetricLogMs = 0L;
        Choreographer.getInstance().postFrameCallback(frameCb);
        main.post(tick);
        logJson("start", new JSONObject());
    }

    private void buildLayout(PsdTachieMapping mapping) {
        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(0xFF0A0D16);

        // 1. Mini-game / backdrop (upper ~58%)
        gameView = new DemoMiniGameView(this);
        gameView.setMode(scenario.mode);
        FrameLayout.LayoutParams gameLp = new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, dp(495));
        gameLp.gravity = Gravity.TOP;
        root.addView(gameView, gameLp);

        // 2. Top status + Evidence-Level Banner
        hudTop = new TextView(this);
        hudTop.setTextColor(0xFFF3F6FC);
        hudTop.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11.5f);
        hudTop.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
        hudTop.setPadding(dp(12), dp(8), dp(12), dp(8));
        GradientDrawable hudBg = new GradientDrawable();
        hudBg.setColor(0xE80C1220);
        hudBg.setStroke(dp(1), 0xAAE6C37E);
        hudBg.setCornerRadius(dp(10));
        hudTop.setBackground(hudBg);
        FrameLayout.LayoutParams hudLp = new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.WRAP_CONTENT);
        hudLp.setMargins(dp(8), dp(10), dp(8), 0);
        hudLp.gravity = Gravity.TOP;
        root.addView(hudTop, hudLp);

        // 3. Lower character stage (~42%)
        LinearLayout actorRow = new LinearLayout(this);
        actorRow.setOrientation(LinearLayout.HORIZONTAL);
        actorRow.setGravity(Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
        actorRow.setPadding(dp(4), 0, dp(4), dp(52));
        FrameLayout.LayoutParams actorRowLp = new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, dp(380));
        actorRowLp.gravity = Gravity.BOTTOM;

        if (scenario.duo) {
            boolean isCompare = "comparison".equals(scenario.mode);
            actorA = new DemoPsdActorView(this, mapping,
                    isCompare ? "旧(A)" : "イタコA(陽)",
                    isCompare ? 0xFFFF6B78 : 0xFF8AB8FF,
                    true, 3900L, 400L, 0.0f, scenario.showGuides);
            actorB = new DemoPsdActorView(this, mapping,
                    isCompare ? "新(E)" : "イタコB(冷静)",
                    isCompare ? 0xFF4AD08C : 0xFFE6C37E,
                    false, 5100L, 1900L, 2.1f, scenario.showGuides);
            actorRow.addView(actorA, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.MATCH_PARENT, 1f));
            actorRow.addView(actorB, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.MATCH_PARENT, 1f));
        } else {
            actorA = new DemoPsdActorView(this, mapping, "東北イタコ", 0xFF8AB8FF,
                    false, 4200L, 500L, 0.0f, scenario.showGuides);
            actorRow.addView(actorA, new LinearLayout.LayoutParams(dp(300), LinearLayout.LayoutParams.MATCH_PARENT));
        }
        root.addView(actorRow, actorRowLp);

        // 4. Crisp high-contrast speech bubbles placed cleanly above actors
        bubbleA = makeBubble(0xFF8AB8FF);
        bubbleB = makeBubble(0xFFE6C37E);
        if (scenario.duo) {
            FrameLayout.LayoutParams lpA = new FrameLayout.LayoutParams(dp(194), FrameLayout.LayoutParams.WRAP_CONTENT);
            lpA.gravity = Gravity.BOTTOM | Gravity.START;
            lpA.setMargins(dp(8), 0, 0, dp(382));
            root.addView(bubbleA, lpA);

            FrameLayout.LayoutParams lpB = new FrameLayout.LayoutParams(dp(194), FrameLayout.LayoutParams.WRAP_CONTENT);
            lpB.gravity = Gravity.BOTTOM | Gravity.END;
            lpB.setMargins(0, 0, dp(8), dp(382));
            root.addView(bubbleB, lpB);
            bubbleB.setVisibility(View.INVISIBLE);
        } else {
            FrameLayout.LayoutParams lpA = new FrameLayout.LayoutParams(dp(360), FrameLayout.LayoutParams.WRAP_CONTENT);
            lpA.gravity = Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL;
            lpA.setMargins(dp(16), 0, dp(16), dp(382));
            root.addView(bubbleA, lpA);
        }
        bubbleA.setVisibility(View.INVISIBLE);

        // 5. Bottom user input / interruption bar
        userBar = new TextView(this);
        userBar.setText("ユーザー入力待機中（割込みなし）");
        userBar.setTextColor(0xFFB8C6E2);
        userBar.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
        userBar.setPadding(dp(12), dp(8), dp(12), dp(8));
        GradientDrawable uBg = new GradientDrawable();
        uBg.setColor(0xEB151B2D);
        uBg.setStroke(dp(1), 0x558AB8FF);
        uBg.setCornerRadius(dp(12));
        userBar.setBackground(uBg);
        FrameLayout.LayoutParams uLp = new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.WRAP_CONTENT);
        uLp.gravity = Gravity.BOTTOM;
        uLp.setMargins(dp(10), 0, dp(10), dp(10));
        root.addView(userBar, uLp);

        setContentView(root);
        applyImmersive();
    }

    private TextView makeBubble(int strokeColor) {
        TextView tv = new TextView(this);
        tv.setTextColor(0xFFF6F8FF);
        tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f);
        tv.setLineSpacing(2f, 1.15f);
        tv.setTypeface(Typeface.DEFAULT_BOLD);
        tv.setPadding(dp(12), dp(9), dp(12), dp(9));
        GradientDrawable gd = new GradientDrawable();
        gd.setColor(0xF0141A2C);
        gd.setStroke(dp(2), strokeColor);
        gd.setCornerRadius(dp(14));
        tv.setBackground(gd);
        return tv;
    }

    private final Runnable tick = new Runnable() {
        @Override public void run() {
            if (finished) return;
            long now = SystemClock.elapsedRealtime();
            int elapsedSec = (int) ((now - stageStartMs) / 1000L);

            while (nextBeatIdx < scenario.beats.size() && scenario.beats.get(nextBeatIdx).atSec <= elapsedSec) {
                executeBeat(scenario.beats.get(nextBeatIdx), now);
                nextBeatIdx++;
            }

            // Update crisp top HUD
            int dispSec = Math.min(scenario.durationSec, elapsedSec);
            String tStr = String.format(Locale.ROOT, "%02d:%02d / %02d:%02d",
                    dispSec / 60, dispSec % 60, scenario.durationSec / 60, scenario.durationSec % 60);
            String pLine = scenario.duo
                    ? ("A:" + actorA.currentPreset() + " B:" + actorB.currentPreset())
                    : ("A:" + actorA.currentPreset());
            hudTop.setText(scenario.title + "   [" + tStr + "]\n"
                    + "証拠区分: " + scenario.evidenceLevel + "\n"
                    + String.format(Locale.ROOT, "FPS:%.1f | Drop:%d | Q:%d | 破棄:%d | %s",
                    measuredFps, droppedFrames, lookahead.size(), discardedTotal, pLine));

            if (now - lastMetricLogMs >= 5000L) {
                lastMetricLogMs = now;
                try {
                    JSONObject m = new JSONObject();
                    m.put("elapsedSec", elapsedSec);
                    m.put("fps", Math.round(measuredFps * 10.0) / 10.0);
                    m.put("frames", frameCount);
                    m.put("dropped", droppedFrames);
                    m.put("javaHeapMb", Math.round((Runtime.getRuntime().totalMemory() - Runtime.getRuntime().freeMemory()) / 10485.76) / 100.0);
                    m.put("nativeHeapMb", Math.round(Debug.getNativeHeapAllocatedSize() / 10485.76) / 100.0);
                    m.put("discarded", discardedTotal);
                    logJson("perf", m);
                } catch (Exception ignored) {}
            }

            main.postDelayed(this, 100L);
        }
    };

    private void executeBeat(DemoScenarioCatalog.Beat beat, long now) {
        if (beat.gameEvent != null && !beat.gameEvent.isEmpty()) {
            gameView.onGameEvent(beat.gameEvent, beat.gameBanner);
            dialogueSession.setScene(scenario.mode, beat.gameEvent, beat.gameBanner);
        }

        // Queue lookahead candidates if present
        if (beat.prefetchTextA != null && !beat.prefetchTextA.isEmpty()) {
            lookahead.offer(new LookaheadQueue.Candidate(beat.atSec, dialogueSession.worldRevision(), now + 15000L, "A", beat.prefetchTextA, "joy", "normal", true));
        }
        if (beat.prefetchTextB != null && !beat.prefetchTextB.isEmpty()) {
            lookahead.offer(new LookaheadQueue.Candidate(beat.atSec, dialogueSession.worldRevision(), now + 15000L, "B", beat.prefetchTextB, "joy", "normal", true));
        }

        // User interruption -> real LookaheadQueue + SemanticDeltaReplanner discard!
        if (beat.interruptLookahead) {
            LookaheadQueue.DiscardReport rep = new LookaheadQueue.DiscardReport();
            int dropped = lookahead.onUserInterrupt(rep);
            discardedTotal += dropped;
            SemanticDeltaReplanner.Decision rd = replanner.decide(
                    new SemanticDeltaReplanner.Delta(0.85, true, false, false, false, 0.0, 0.9, 0.8, 0.0, 0.0, dropped, 0.8, 1, 0.7));
            try {
                JSONObject j = new JSONObject();
                j.put("atSec", beat.atSec);
                j.put("discarded", dropped);
                j.put("replanAction", rd.action().name());
                logJson("interrupt", j);
            } catch (Exception ignored) {}
        }

        if ("USER".equals(beat.speaker)) {
            userBar.setText("ユーザー: 「" + beat.text + "」" + (beat.interruptLookahead ? "  [先読み破棄]" : ""));
            userBar.setTextColor(0xFFFFD68A);
            try {
                JSONObject j = new JSONObject();
                j.put("atSec", beat.atSec);
                j.put("speaker", "USER");
                j.put("text", beat.text);
                logJson("turn", j);
            } catch (Exception ignored) {}
            return;
        }

        if ("SILENCE".equals(beat.speaker)) {
            actorA.applyState("normal_close", "idle", "silent", false, 2000L);
            if (actorB != null) actorB.applyState("normal_close", "idle", "silent", false, 2000L);
            bubbleA.setVisibility(View.INVISIBLE);
            if (bubbleB != null) bubbleB.setVisibility(View.INVISIBLE);
            return;
        }

        // Comparison mode (Video F): Left = OLD Method A naive OCC, Right = NEW Method E T3ExpressionBridge
        if ("comparison".equals(scenario.mode) && actorB != null) {
            String naivePreset = switch (beat.occDom) {
                case "joy" -> "big_smile";
                case "anger" -> "angry_shout";
                case "surprise" -> "shock_scream";
                case "fear" -> "sweat_panic";
                default -> "normal_close";
            };
            var outE = bridgeB.evaluate(new T3ExpressionBridge.SignalPacket(
                    now, "ゲーム", "", beat.text, beat.occDom, beat.occInt, "", 0.0,
                    0.0, 0.5, 0.6, 0.2, 0.0, beat.distress, beat.humor, beat.serious,
                    beat.conf, beat.contested, beat.topicChanged, 0.3, 0.75, 1.0, "", "cmp-" + beat.atSec, false));
            actorA.applyState(naivePreset, "idle", "old_naive", true, 3000L);
            actorB.applyState(outE.presetKey(), outE.motionHint(), outE.phase(), true, outE.holdMs());
            showBubble(bubbleA, "旧(A): " + beat.text + "\n[" + naivePreset + "]", 0xFFFF6B78);
            showBubble(bubbleB, "新(E): " + beat.text + "\n[" + outE.presetKey() + "]", 0xFF4AD08C);
            logTurn("F_compare", beat, outE.presetKey(), outE.motionHint(), outE.lagMs(), outE.reason());
            return;
        }

        // Normal Solo (A/G) or Independent Duo (B/C/D/E/H/I)
        boolean isB = "B".equals(beat.speaker) && actorB != null;
        T3ExpressionBridge spBridge = isB ? bridgeB : bridgeA;
        double personaExp = isB ? 0.74 : 1.24; // B=calm/tsukkomi, A=lively/expressive!
        var out = spBridge.evaluate(new T3ExpressionBridge.SignalPacket(
                now, scenario.mode, "", beat.text, beat.occDom, beat.occInt, "", 0.0,
                beat.distress ? -0.4 : 0.2, beat.occInt, 0.65, 0.2, 0.0,
                beat.distress, beat.humor, beat.serious, beat.conf, beat.contested,
                beat.topicChanged, 0.4, 0.78, personaExp, "",
                scenario.id + "-" + beat.atSec + "-" + beat.speaker, false));

        if (isB) {
            actorB.applyState(out.presetKey(), out.motionHint(), out.phase(), true, out.holdMs());
            showBubble(bubbleB, "B: " + beat.text, 0xFFE6C37E);
            // Independent listener subtle reaction (NOT copy-pasting B's expression!)
            String listenPreset = beat.distress ? "normal2_close" : (beat.occDom.equals("anger") ? "sweat_panic" : "normal_close");
            actorA.applyState(listenPreset, "idle", "listening", false, 1500L);
            bubbleA.setVisibility(View.INVISIBLE);
        } else {
            actorA.applyState(out.presetKey(), out.motionHint(), out.phase(), true, out.holdMs());
            String gpuTag = beat.gpuSec > 0.0 ? String.format(Locale.ROOT, " [T4:%.1fs]", beat.gpuSec) : "";
            showBubble(bubbleA, (scenario.duo ? "A: " : "") + beat.text + gpuTag, 0xFF8AB8FF);
            if (actorB != null) {
                String listenPreset = beat.distress ? "normal2_close" : (beat.occDom.equals("surprise") ? "jito_tsukkomi" : "normal_close");
                actorB.applyState(listenPreset, "idle", "listening", false, 1500L);
                bubbleB.setVisibility(View.INVISIBLE);
            }
        }
        logTurn(beat.speaker, beat, out.presetKey(), out.motionHint(), out.lagMs(), out.reason());
    }

    private void showBubble(TextView tv, String text, int strokeColor) {
        tv.setText(text);
        GradientDrawable gd = new GradientDrawable();
        gd.setColor(0xF0141A2C);
        gd.setStroke(dp(2), strokeColor);
        gd.setCornerRadius(dp(14));
        tv.setBackground(gd);
        tv.setVisibility(View.VISIBLE);
    }

    private void logTurn(String speaker, DemoScenarioCatalog.Beat beat, String preset, String motion, int lagMs, String reason) {
        try {
            JSONObject j = new JSONObject();
            j.put("atSec", beat.atSec);
            j.put("speaker", speaker);
            j.put("text", beat.text);
            j.put("gameEvent", beat.gameEvent);
            j.put("occ", beat.occDom);
            j.put("occInt", beat.occInt);
            j.put("preset", preset);
            j.put("motion", motion);
            j.put("lagMs", lagMs);
            j.put("reason", reason);
            j.put("gpuSeconds", beat.gpuSec);
            logJson("turn", j);
        } catch (Exception ignored) {}
    }

    private void logJson(String type, JSONObject payload) {
        if (logFos == null) return;
        try {
            payload.put("type", type);
            payload.put("scenario", scenario.id);
            payload.put("wallMs", System.currentTimeMillis());
            logFos.write((payload.toString() + "\n").getBytes(StandardCharsets.UTF_8));
            logFos.flush();
        } catch (Exception ignored) {}
    }

    private int dp(int v) {
        return Math.round(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics()));
    }

    private void applyImmersive() {
        try {
            if (getWindow() == null || getWindow().peekDecorView() == null) return;
            WindowInsetsController ctl = getWindow().getInsetsController();
            if (ctl != null) {
                ctl.hide(WindowInsets.Type.statusBars() | WindowInsets.Type.navigationBars());
                ctl.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
            }
        } catch (Throwable ignored) {}
    }

    @Override public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus) applyImmersive();
    }

    @Override protected void onDestroy() {
        finished = true;
        main.removeCallbacksAndMessages(null);
        Choreographer.getInstance().removeFrameCallback(frameCb);
        try { if (logFos != null) logFos.close(); } catch (Exception ignored) {}
        super.onDestroy();
    }
}
