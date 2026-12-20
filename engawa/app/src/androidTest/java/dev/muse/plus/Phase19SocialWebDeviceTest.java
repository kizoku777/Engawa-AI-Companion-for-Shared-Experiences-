package dev.muse.plus;

import android.content.Context;
import android.content.ContextWrapper;
import android.content.Intent;
import android.content.SharedPreferences;
import android.provider.Settings;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import java.util.List;
import java.util.Map;
import org.json.JSONObject;
import org.junit.Test;
import org.junit.runner.RunWith;
import static org.junit.Assert.*;

/** Phase 19 Android 15 probes: real Store v5 persistence/deletion/wipe and real MuseOverlay mock execution path. */
@RunWith(AndroidJUnit4.class)
public final class Phase19SocialWebDeviceTest {
    private static String shell(String command) throws Exception {
        var descriptor = InstrumentationRegistry.getInstrumentation()
                .getUiAutomation(android.app.UiAutomation.FLAG_DONT_SUPPRESS_ACCESSIBILITY_SERVICES).executeShellCommand(command);
        try (var input = new android.os.ParcelFileDescriptor.AutoCloseInputStream(descriptor)) {
            return new String(input.readAllBytes(), java.nio.charset.StandardCharsets.UTF_8).strip();
        }
    }

    private static void connectScreenService() throws Exception {
        String component = "dev.muse.plus/dev.muse.plus.ScreenAccess";
        String enabled = shell("settings get secure enabled_accessibility_services");
        assertTrue("requires an isolated emulator without other accessibility services",
                enabled.isEmpty() || "null".equals(enabled) || component.equals(enabled));
        if (ScreenAccess.active == null) {
            shell("settings delete secure enabled_accessibility_services");
            shell("settings put secure enabled_accessibility_services " + component);
        }
        shell("settings put secure accessibility_enabled 1");
        long deadline = android.os.SystemClock.elapsedRealtime() + 60000;
        while (ScreenAccess.active == null && android.os.SystemClock.elapsedRealtime() < deadline) Thread.sleep(200);
        assertNotNull("ScreenAccess did not connect", ScreenAccess.active);
    }

    private interface Check { boolean ok() throws Exception; }
    private static void await(String label, Check check, long timeoutMs) throws Exception {
        long deadline = android.os.SystemClock.elapsedRealtime() + timeoutMs;
        while (android.os.SystemClock.elapsedRealtime() < deadline) {
            if (check.ok()) return;
            Thread.sleep(200);
        }
        fail("timeout: " + label + (MuseOverlay.active == null ? "" : " / " + MuseOverlay.active.debugReport()));
    }

    private static SocialWebScreenEngine.Observation webObservation(long now) {
        return new SocialWebScreenEngine().observe(new SocialWebScreenEngine.Input(now)
                .platform(UnifiedPerceptionRouter.Platform.WEB).app("com.android.chrome")
                .pageTitle("灯台の歴史 | 地域ニュース").url("https://news.example.org/lighthouse")
                .axNodes(List.of(new SocialWebScreenEngine.AxNode("灯台の歴史", 10, 10, 500, 40, true, false),
                        new SocialWebScreenEngine.AxNode("灯台は1890年に建設され、現在も保存活動が続いている。", 10, 50, 500, 80, false, false),
                        new SocialWebScreenEngine.AxNode("広告 半額", 10, 90, 500, 120, false, false)))
                .consent(true, true).tier(RuntimeBudget.Tier.FULL));
    }

    @Test public void realStoreV5PersistsScreenMemoryAndDeletionConsentWipePropagate() throws Exception {
        Context context = InstrumentationRegistry.getInstrumentation().getTargetContext().getApplicationContext();
        String prefsName = "phase19-device-" + System.nanoTime(), dbName = prefsName + ".db";
        Context sandbox = new ContextWrapper(context) {
            @Override public SharedPreferences getSharedPreferences(String name, int mode) {
                return context.getSharedPreferences(prefsName, mode);
            }
            @Override public Context getApplicationContext() { return this; }
        };
        Store store = new Store(sandbox, dbName);
        try {
            assertEquals("no schema bump: existing v5", 5, store.getReadableDatabase().getVersion());
            assertEquals(Phase19Flags.Mode.LEGACY, Phase19Flags.mode(store));
            assertTrue("debug developer opt-in", Phase19Flags.setDeveloperMode(store, Phase19Flags.Mode.EXPLICIT_OPT_IN));
            assertEquals(Phase19Flags.Mode.EXPLICIT_OPT_IN, Phase19Flags.mode(store));
            store.prefs.edit().putBoolean("observe", true).commit();
            long now = System.currentTimeMillis();
            SocialWebScreenEngine engine = new SocialWebScreenEngine();
            SocialWebScreenEngine.Observation ob = engine.observe(new SocialWebScreenEngine.Input(now)
                    .platform(UnifiedPerceptionRouter.Platform.WEB).app("com.android.chrome")
                    .pageTitle("灯台の歴史 | 地域ニュース").url("https://news.example.org/lighthouse")
                    .axNodes(List.of(new SocialWebScreenEngine.AxNode("灯台の歴史", 10, 10, 500, 40, true, false),
                            new SocialWebScreenEngine.AxNode("灯台は1890年に建設され、現在も保存活動が続いている。", 10, 50, 500, 80, false, false),
                            new SocialWebScreenEngine.AxNode("広告 半額", 10, 90, 500, 120, false, false)))
                    .consent(true, true).tier(RuntimeBudget.Tier.FULL));
            long id = SocialWebExperienceBridge.remember(store, ob, now);
            assertTrue("memory entry persisted", id > 0);
            SocialWebScreenEngine.Observation dup = engine.observe(new SocialWebScreenEngine.Input(now + 10_000)
                    .platform(UnifiedPerceptionRouter.Platform.WEB).app("com.android.chrome")
                    .pageTitle("灯台の歴史 | 地域ニュース").url("https://news.example.org/lighthouse")
                    .axNodes(List.of(new SocialWebScreenEngine.AxNode("灯台の歴史", 10, 10, 500, 40, true, false),
                            new SocialWebScreenEngine.AxNode("灯台は1890年に建設され、現在も保存活動が続いている。", 10, 50, 500, 80, false, false)))
                    .consent(true, true).tier(RuntimeBudget.Tier.FULL));
            assertTrue("same observation 10 s later is a duplicate", dup.duplicateSuppressed());
            // The existing UNIQUE(kind,body,source) constraint also dedupes identical rows.
            long again = store.add("memory", SocialWebExperienceBridge.memorySummary(ob), "screen19", 3);
            assertEquals("Store UNIQUE(kind,body,source) dedupes identical observations", id, again);
            assertEquals("duplicate observation is never remembered by the bridge", -1L,
                    SocialWebExperienceBridge.remember(store, dup, now + 10_000));
            List<JSONObject> rows = store.rows("memory", 1000);
            assertEquals(1, rows.stream().filter(r -> "screen19".equals(r.optString("source"))).count());
            String ledger = String.valueOf(store.narrative().read(UnifiedMemoryLedger.KEY));
            assertTrue(ledger.contains("screen_understanding"));
            assertTrue(ledger.contains("entry:" + id));
            // Deletion through the real Store cascades to derived ledger and tombstones the text.
            store.delete(id);
            assertTrue(store.rows("memory", 1000).stream().noneMatch(r -> r.optLong("id") == id));
            String afterDelete = String.valueOf(store.narrative().read(UnifiedMemoryLedger.KEY));
            assertFalse("derived record removed by Store.delete", afterDelete.contains("screen_understanding"));
            assertTrue(UnifiedMemoryLedger.isSourceDeleted(store.narrative(), "entry:" + id));
            // Persist a distinct second screen observation, then withdraw narrative observation consent:
            // screen-generated entries are deleted and their derived records are tombstoned.
            SocialWebScreenEngine.Observation secondObs = new SocialWebScreenEngine().observe(new SocialWebScreenEngine.Input(now + 60_000)
                    .platform(UnifiedPerceptionRouter.Platform.WEB).app("com.android.chrome")
                    .pageTitle("別の記事 | 地域ニュース").url("https://news.example.org/second")
                    .axNodes(List.of(new SocialWebScreenEngine.AxNode("別の記事", 10, 10, 500, 40, true, false),
                            new SocialWebScreenEngine.AxNode("二つ目の記事では別の保存活動について説明している。", 10, 50, 500, 80, false, false)))
                    .consent(true, true).tier(RuntimeBudget.Tier.FULL));
            long id2 = SocialWebExperienceBridge.remember(store, secondObs, now + 60_000);
            assertTrue(id2 > 0);
            assertTrue(UnifiedMemoryLedger.liveDerived(store.narrative(), now + 70_000).stream()
                    .anyMatch(d -> d.sourceIds().contains("entry:" + id2)));
            store.withdrawNarrativeConsent();
            assertTrue("consent withdrawal deletes screen-generated entries",
                    store.rows("memory", 1000).stream().noneMatch(r -> "screen19".equals(r.optString("source"))));
            assertTrue("consent withdrawal leaves no live derived screen memory",
                    UnifiedMemoryLedger.liveDerived(store.narrative(), now + 70_000).isEmpty());
            assertTrue("consent withdrawal tombstones the source id", UnifiedMemoryLedger.isSourceDeleted(store.narrative(), "entry:" + id2));
            // Wipe leaves no screen-generated rows or unified keys.
            SocialWebExperienceBridge.remember(store, webObservation(now + 120_000), now + 120_000);
            store.clearAll();
            assertEquals(0, store.rows("memory", 1000).stream().filter(r -> "screen19".equals(r.optString("source"))).count());
            assertNull(store.narrative().read(UnifiedMemoryLedger.KEY));
        } finally {
            try { store.close(); } catch (RuntimeException ignored) {}
            context.deleteDatabase(dbName);
            context.deleteSharedPreferences(prefsName);
        }
    }

    @Test public void mockOverlayExecutionPathRunsPhase19OnStoresAndShadowIsWriteFree() throws Exception {
        var ins = InstrumentationRegistry.getInstrumentation();
        android.util.Log.i("Phase19DeviceTest", "rebindFixtureService=" + InstrumentationRegistry.getArguments().getString("rebindFixtureService"));
        var context = ins.getTargetContext();
        Store store = Store.get(context);
        boolean granted = Settings.canDrawOverlays(context);
        Map<String, ?> before = store.prefs.getAll();
        connectScreenService();
        Intent svc = new Intent(context, MuseOverlay.class);
        var activity = ins.startActivitySync(new Intent(context, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        final android.app.Activity[] activity2 = new android.app.Activity[1];
        try {
            if (!granted) shell("appops set " + context.getPackageName() + " SYSTEM_ALERT_WINDOW allow");
            store.prefs.edit().putBoolean("joinedV1", true).putBoolean("ordinaryApps", true).putString("allow", "dev.muse.fixture")
                    .putString("deny", "").putBoolean("audioContext", false).putBoolean("observe", true).putBoolean("tools", false)
                    .putString("mode", "mock").putString("sharedMode", "自動").putBoolean("preferSilent", false)
                    .putString("talkStyle", "lively").remove("spokeAt").commit();
            // Explicit opt-in (debug-only): actual MuseOverlay evaluate -> UnifiedExperienceController ->
            // SocialWebScreenEngine -> Store v5 memory + derived ledger -> bubble/display path.
            ins.runOnMainSync(() -> {
                Phase19Flags.setDeveloperMode(store, Phase19Flags.Mode.EXPLICIT_OPT_IN);
                ActivityTest.click(activity.getWindow().getDecorView(), "一緒に過ごす");
            });
            await("overlay active", () -> MuseOverlay.active != null, 20000);
            Thread.sleep(1200);
            context.startActivity(new Intent().setClassName("dev.muse.fixture", "dev.muse.fixture.Reader")
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK)
                    .putExtra("text", "灯台の歴史\n灯台は1890年に建設され、現在も保存活動が続いている。\n広告 半額"));
            await("phase19 on report and memory", () -> {
                if (MuseOverlay.active == null || !MuseOverlay.active.debugReport().contains("画面理解19 mode=on")) return false;
                boolean hasRow = store.rows("memory", 200).stream().anyMatch(r -> "screen19".equals(r.optString("source")));
                String led = String.valueOf(store.narrative().read(UnifiedMemoryLedger.KEY));
                return hasRow && led.contains("screen_understanding");
            }, 30000);
            long entryId = -1;
            for (JSONObject row : store.rows("memory", 200)) if ("screen19".equals(row.optString("source"))) entryId = row.optLong("id", -1);
            assertTrue("ON mode stored screen-understanding memory in existing Store v5", entryId > 0);
            String ledger = String.valueOf(store.narrative().read(UnifiedMemoryLedger.KEY));
            assertTrue("derived ledger cites the stored entry", ledger.contains("screen_understanding") && ledger.contains("entry:" + entryId));
            boolean traced = false;
            for (DecisionTrace.Entry e : MuseOverlay.active.recentDecisions(20)) {
                if (DecisionTrace.render(e).contains("画面理解 Phase19")) { traced = true; break; }
            }
            assertTrue("actual execution path emitted Phase19 decision trace", traced);
            store.delete(entryId);
            assertTrue("Store.delete cascades to derived ledger",
                    UnifiedMemoryLedger.liveDerived(store.narrative(), System.currentTimeMillis() + 1000).isEmpty());
            assertTrue(UnifiedMemoryLedger.isSourceDeleted(store.narrative(), "entry:" + entryId));
            // Stop overlay, relaunch in SHADOW mode: counters increase, no memory write, no Phase19 decision trace.
            ins.runOnMainSync(() -> { context.stopService(svc); activity.finish(); });
            shell("am force-stop dev.muse.fixture");
            Thread.sleep(800);
            ins.runOnMainSync(() -> Phase19Flags.setDeveloperMode(store, Phase19Flags.Mode.SHADOW));
            int beforeShadowRows = (int) store.rows("memory", 1000).stream().filter(r -> "screen19".equals(r.optString("source"))).count();
            activity2[0] = ins.startActivitySync(new Intent(context, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            final android.app.Activity a2 = activity2[0];
            ins.runOnMainSync(() -> ActivityTest.click(a2.getWindow().getDecorView(), "一緒に過ごす"));
            long deadline = android.os.SystemClock.elapsedRealtime() + 20000;
            while (MuseOverlay.active == null && android.os.SystemClock.elapsedRealtime() < deadline) Thread.sleep(200);
            assertNotNull("overlay active in shadow", MuseOverlay.active);
            Thread.sleep(1200);
            context.startActivity(new Intent().setClassName("dev.muse.fixture", "dev.muse.fixture.Reader")
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK)
                    .putExtra("text", "別の記事のタイトル\n本文のサンプルがここに表示されています。"));
            await("phase19 shadow counters", () -> Phase19Flags.summaryJson().contains("\"calls\":")
                    && !Phase19Flags.summaryJson().contains("\"calls\":0"), 30000);
            assertTrue("overlay debug report exposes shadow diagnostics", MuseOverlay.active.debugReport().contains("画面理解19"));
            int afterShadowRows = (int) store.rows("memory", 1000).stream().filter(r -> "screen19".equals(r.optString("source"))).count();
            assertEquals("SHADOW never writes screen memory", beforeShadowRows, afterShadowRows);
            boolean shadowTraced = false;
            for (DecisionTrace.Entry e : MuseOverlay.active.recentDecisions(20))
                if (DecisionTrace.render(e).contains("画面理解 Phase19")) { shadowTraced = true; break; }
            assertFalse("SHADOW does not alter decisions with Phase19 trace", shadowTraced);
        } finally {
            ins.runOnMainSync(() -> {
                try { PhoneTools.stop(); } catch (RuntimeException ignored) {}
                try { context.stopService(svc); } catch (RuntimeException ignored) {}
                try { activity.finish(); } catch (RuntimeException ignored) {}
                if (activity2[0] != null) try { activity2[0].finish(); } catch (RuntimeException ignored) {}
            });
            shell("am force-stop dev.muse.fixture");
            if (!granted) shell("appops set " + context.getPackageName() + " SYSTEM_ALERT_WINDOW default");
            SharedPreferences.Editor restore = store.prefs.edit();
            for (String key : new String[]{"joinedV1", "ordinaryApps", "allow", "deny", "audioContext", "observe", "tools", "mode",
                    "sharedMode", "preferSilent", "talkStyle", Phase19Flags.PREF_MODE, Phase19Flags.PREF_OPT_IN}) {
                Object v = before.get(key);
                if (v instanceof Boolean b) restore.putBoolean(key, b);
                else if (v instanceof String s) restore.putString(key, s);
                else restore.remove(key);
            }
            if (before.get("spokeAt") instanceof Long v) restore.putLong("spokeAt", v); else restore.remove("spokeAt");
            restore.commit();
            Phase19Flags.resetCounters();
        }
    }
}
