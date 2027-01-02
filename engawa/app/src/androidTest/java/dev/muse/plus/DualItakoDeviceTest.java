package dev.muse.plus;

import android.app.Activity;
import android.content.Intent;
import android.os.SystemClock;
import android.view.View;
import android.view.ViewGroup;
import android.widget.EditText;
import android.widget.TextView;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import org.junit.Test;
import org.junit.runner.RunWith;

import static org.junit.Assert.*;

@RunWith(AndroidJUnit4.class)
public final class DualItakoDeviceTest {
    private final android.app.Instrumentation ins = InstrumentationRegistry.getInstrumentation();

    @Test public void verandaShowsBothSpeakersAndStopsOnNewUserTurn() throws Exception {
        var context = ins.getTargetContext();
        var prefs = Store.get(context).prefs;
        var before = prefs.getAll();
        prefs.edit().putString("mode", "mock").putBoolean("history", false)
                .putBoolean("realtimeStreamingTts", false).putBoolean("speakProactive", false)
                .putBoolean(DualItakoBanterCoordinator.PREF_ENABLED, true).commit();
        Activity activity = ins.startActivitySync(new Intent(context, MainActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        try {
            View root = activity.getWindow().getDecorView();
            send(root, "こんにちは");
            await(root, "【イタコA】");
            await(root, "【イタコB】");
            send(root, "こんにちは");
            await(root, "【イタコA】");
            send(root, "静かにして");
            SystemClock.sleep(4300);
            ins.runOnMainSync(() -> {
                assertFalse(visible(root, "【イタコA】"));
                assertFalse(visible(root, "【イタコB】"));
            });
        } finally {
            ins.runOnMainSync(activity::finish);
            var editor = prefs.edit();
            for (String key : new String[]{"mode", "history", "realtimeStreamingTts", "speakProactive",
                    DualItakoBanterCoordinator.PREF_ENABLED}) {
                Object value = before.get(key);
                if (value instanceof String text) editor.putString(key, text);
                else if (value instanceof Boolean flag) editor.putBoolean(key, flag);
                else editor.remove(key);
            }
            editor.commit();
        }
    }

    @Test public void waitsForSpeechAndIgnoresLateCallbacks() {
        var store = Store.get(ins.getTargetContext());
        var prefs = store.prefs;
        String mode = prefs.getString("mode", null);
        String tts = RealtimeSpeechFlags.PREF_STREAMING_TTS;
        boolean original = prefs.getBoolean(tts, true);
        boolean hadTts = prefs.contains(tts);
        prefs.edit().putString("mode", "mock").putBoolean(tts, true).commit();
        try {
            ins.runOnMainSync(() -> {
                var speech = new java.util.ArrayList<Runnable>();
                var scheduled = new java.util.ArrayList<Runnable>();
                var displayed = new java.util.ArrayList<String>();
                SpeechOutput voice = new SpeechOutput() {
                    @Override public boolean speak(String text, boolean offline, Runnable done) {
                        speech.add(done);
                        return true;
                    }
                    @Override public void stop() {}
                };
                var scheduler = new DualItakoBanterCoordinator.Scheduler() {
                    @Override public void postDelayed(Runnable r, long delayMs) { scheduled.add(r); }
                    @Override public void removeCallbacks(Runnable r) { scheduled.remove(r); }
                    @Override public long nowMs() { return 0; }
                };
                var listener = new DualItakoBanterCoordinator.Listener() {
                    @Override public void onThinking(String status) {}
                    @Override public void onTurn(DualItakoBanterCoordinator.BanterTurn turn, boolean more) {
                        displayed.add(turn.speaker());
                    }
                    @Override public void onSequenceFinished(java.util.List<DualItakoBanterCoordinator.BanterTurn> turns) {}
                };
                var coordinator = new DualItakoBanterCoordinator(store, voice, scheduler, (s, request, ok, fail) -> {
                    assertEquals("こんにちは", request.user());
                    assertEquals("画面", request.screen());
                    assertEquals("履歴", request.memory());
                    ok.accept(DualItakoBanterCoordinator.mockJsonResponse(request.user(), request.screen()));
                    return null;
                });
                coordinator.respondToUser("こんにちは", "画面", "履歴", "", "会話", listener);
                assertEquals(java.util.List.of("A"), displayed);
                assertEquals(1, speech.size());
                assertEquals(1, scheduled.size());
                speech.get(0).run();
                speech.get(0).run();
                assertEquals(1, scheduled.size());
                scheduled.remove(0).run();
                assertEquals(java.util.List.of("A", "B"), displayed);
                assertEquals(2, speech.size());
                coordinator.interrupt();
                speech.get(1).run();
                assertTrue(scheduled.isEmpty());
                assertFalse(coordinator.isPlaying());
            });
        } finally {
            var editor = prefs.edit();
            if (mode == null) editor.remove("mode");
            else editor.putString("mode", mode);
            if (hadTts) editor.putBoolean(tts, original);
            else editor.remove(tts);
            editor.commit();
        }
    }

    private void send(View root, String text) {
        ins.runOnMainSync(() -> {
            Veranda veranda = find(root, Veranda.class);
            assertNotNull(veranda);
            veranda.compose();
            EditText input = find(veranda, EditText.class);
            assertNotNull(input);
            input.setText(text);
            ActivityTest.click(veranda, "送信");
        });
    }

    private void await(View root, String label) {
        boolean[] seen = {false};
        long deadline = SystemClock.elapsedRealtime() + 15000;
        while (!seen[0] && SystemClock.elapsedRealtime() < deadline) {
            ins.runOnMainSync(() -> seen[0] = visible(root, label));
            if (!seen[0]) SystemClock.sleep(80);
        }
        assertTrue("Missing speaker " + label, seen[0]);
    }

    private static boolean visible(View view, String text) {
        if (!view.isShown()) return false;
        if (view instanceof TextView label && label.getText().toString().contains(text)) return true;
        if (view instanceof ViewGroup group) {
            for (int i = 0; i < group.getChildCount(); i++) {
                if (visible(group.getChildAt(i), text)) return true;
            }
        }
        return false;
    }

    private static <T extends View> T find(View view, Class<T> type) {
        if (type.isInstance(view)) return type.cast(view);
        if (view instanceof ViewGroup group) {
            for (int i = 0; i < group.getChildCount(); i++) {
                T match = find(group.getChildAt(i), type);
                if (match != null) return match;
            }
        }
        return null;
    }
}
