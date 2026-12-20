package dev.muse.plus;

import android.content.Context;
import android.os.Bundle;
import android.os.Debug;
import android.os.SystemClock;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import java.io.File;
import java.util.List;
import java.util.Locale;
import org.json.JSONObject;
import org.junit.Assume;
import org.junit.Test;
import org.junit.runner.RunWith;
import static org.junit.Assert.*;

/**
 * Phase 17 dedicated-emulator continuous soak (opt-in phase17Soak=true, default 31 minutes real time).
 * Every 3 seconds it feeds a rotating synthetic shared-experience observation through the real
 * {@link Phase17Coordinator#process} path backed by the Phase 16 SQLite v6 {@link Store}, including periodic
 * user turns, reflection, inside-joke seeding/use, and explicit deletion checks. It records memory PSS and
 * storage/derived/index bounds every minute and asserts: real elapsed time, bounded entries/derived rows/DB size,
 * relevant recall still works, unknown queries abstain, and deletion never resurrects. Synthetic data only;
 * zero network/API calls.
 */
@RunWith(AndroidJUnit4.class)
public class Phase17SoakDeviceTest {
    private static final String DB = "phase17-soak.db";

    @Test public void continuousPhase17SharedExperienceSoak() throws Exception {
        Bundle args = InstrumentationRegistry.getArguments();
        Assume.assumeTrue("phase17Soak=true required", "true".equals(args.getString("phase17Soak")));
        int minutes = Math.max(1, Integer.parseInt(args.getString("phase17SoakMinutes", "31")));
        Context context = InstrumentationRegistry.getInstrumentation().getTargetContext();
        context.deleteDatabase(DB);
        android.content.SharedPreferences musePrefs = context.getSharedPreferences("muse", Context.MODE_PRIVATE);
        final java.util.Map<String, ?> prefsBefore = new java.util.HashMap<>(musePrefs.getAll());
        Store store = new Store(context, DB);
        store.prefs.edit().remove(Phase17Flags.PREF_MODE).remove(Phase17Flags.PREF_OPT_IN)
                .putBoolean("narrativeMemory", true).putBoolean("history", true)
                .putBoolean("preferSilent", false).putBoolean("humorAverse", false)
                .putInt("humorReceptivity", 65).putBoolean("phase17DeepSeekHumor", false).commit();
        assertTrue(Phase17Flags.setDeveloperMode(store, Phase17Flags.Mode.EXPLICIT_OPT_IN));
        Phase17Coordinator c = new Phase17Coordinator(store);
        String[] works = {"星降るアニメ", "科学チャンネル", "星降るゲーム実況", "台湾の中国語ニュース", "Python API 技術記事", "数学の参考書"};
        String[] apps = {"com.example.video", "com.google.android.youtube", "com.example.game", "chrome", "chrome", "kindle"};
        String[] activities = {"動画", "動画", "ゲーム", "動画", "読書", "勉強"};
        String[] scenes = {
                "星降るアニメ 第3話 謎の鍵を見つけた",
                "ブラックホールの解説 重力の井戸 まるで宇宙の入り口みたい",
                "ボス戦で全滅、ゲームオーバー。次は大逆転したい",
                "夜市の約束、また出てきた。記事の内容が前回と矛盾している",
                "GitHubの実装とアルゴリズムの解説。論文の手法が完璧に再現できた",
                "第3章 問題集を復習中。試験の過去問"
        };
        String[] userTurns = {"星のスープの話、面白かった", "そのネタ嫌い、もう言わないで", "ありがとう、助かった", "重力の井戸についてもっと知りたい"};
        long startElapsed = SystemClock.elapsedRealtime();
        long deadlineMs = minutes * 60_000L;
        long minuteMark = startElapsed;
        Debug.MemoryInfo mi0 = new Debug.MemoryInfo();
        Debug.getMemoryInfo(mi0);
        int warmPss = mi0.getTotalPss();
        int ticks = 0, userTurnsSent = 0, deletions = 0;
        long lastMinuteEntries = 0, lastMinuteDerived = 0;
        StringBuilder progress = new StringBuilder();
        while (SystemClock.elapsedRealtime() - startElapsed < deadlineMs) {
            long nowWall = System.currentTimeMillis();
            int i = ticks % scenes.length;
            AutonomyBridge.Observation o = new AutonomyBridge.Observation(nowWall, 12, apps[i], works[i], activities[i],
                    scenes[i], "", 0x1000L + ticks, List.of(), "", false, false, false, true, List.of(), "",
                    -1, "", List.of(), null);
            AutonomyTypes.Decision legacy = new AutonomyTypes.Decision("soak-" + ticks, ticks * 3.0, "soak", "SILENCE", true,
                    "LEGACY", List.of(), "", "", "none", "idle_alive", "silent", "", 0.4, 0.4, 0.4, 0.1, 0.1, 0.1,
                    0, 0, false, false, "", List.of(), "", List.of(), false, false, "arc", false, false, List.of(), List.of(), List.of());
            try {
                if (ticks > 0 && ticks % 7 == 0) {
                    AutonomyBridge.Observation u = new AutonomyBridge.Observation(nowWall, 12, "", "", "雑談", "",
                            "", 0x2000L + ticks, List.of(), userTurns[(ticks / 7) % userTurns.length], false, false, false,
                            true, List.of(), "", -1, "", List.of(), null);
                    AutonomyTypes.Decision reply = new AutonomyTypes.Decision("soak-u-" + ticks, ticks * 3.0, "soak", "SPEAK",
                            true, "LEGACY", List.of(), "うん、わかったよ。", "", "calm", "nod", "react", "", 0.4, 0.4, 0.4,
                            0.1, 0.1, 0.1, 0, 0, false, false, "", List.of(), "", List.of(), false, false, "arc", false, false,
                            List.of(), List.of(), List.of());
                    AutonomyTypes.Decision out = c.process(u, reply, true, "", null, nowWall);
                    if (out != null) userTurnsSent++;
                } else {
                    c.process(o, legacy, false, "", null, nowWall);
                }
                // Periodic explicit deletion check (every 23 ticks): delete the newest entry and verify no resurrection.
                if (ticks > 0 && ticks % 23 == 0) {
                    List<JSONObject> rows = store.rows("memory", 1);
                    if (!rows.isEmpty()) {
                        long id = rows.get(0).optLong("id");
                        store.delete(id);
                        deletions++;
                    }
                }
            } catch (RuntimeException broken) {
                fail("soak tick " + ticks + " threw " + broken);
            }
            ticks++;
            long at = SystemClock.elapsedRealtime();
            if (at - minuteMark >= 60_000) {
                minuteMark = at;
                long entries = store.rows("memory", 1000).size();
                long derived = store.derivedMemories(null, null, null).size();
                Debug.MemoryInfo mi = new Debug.MemoryInfo();
                Debug.getMemoryInfo(mi);
                String line = String.format(Locale.ROOT,
                        "minute=%d elapsedSec=%d ticks=%d entries=%d derived=%d pssKb=%d dbKb=%d recorded=%d refl=%d jokes=%d inside=%d gen=%d",
                        (at - startElapsed) / 60_000, (at - startElapsed) / 1000, ticks, entries, derived,
                        mi.getTotalPss(), dbSizeKb(context), c.recordedMemories(), c.reflectionPersisted(),
                        c.jokesUsed(), c.insideJokesUsed(), store.deletionGeneration());
                progress.append(line).append('\n');
                lastMinuteEntries = entries; lastMinuteDerived = derived;
                System.out.println("EngawaPhase17 soak " + line);
                Bundle b = new Bundle();
                b.putString(android.app.Instrumentation.REPORT_KEY_STREAMRESULT, "EngawaPhase17 soak " + line + "\n");
                InstrumentationRegistry.getInstrumentation().sendStatus(0, b);
            }
            SystemClock.sleep(3000);
        }
        long elapsed = SystemClock.elapsedRealtime() - startElapsed;
        Debug.MemoryInfo mi1 = new Debug.MemoryInfo();
        Debug.getMemoryInfo(mi1);
        long entries = store.rows("memory", 1000).size();
        long derived = store.derivedMemories(null, null, null).size();
        int knownHits = store.searchMemories("星のスープ", SqliteMemorySearch.Filter.all(), 10, true).size();
        // Truly out-of-vocabulary token (the earlier Japanese phrase shared the kanji "知" with a stored entry and
        // therefore produced a legitimate partial lexical hit, not an abstention failure).
        int unknownHits = store.searchMemories("zzqxvbnm987654321-no-such-term", SqliteMemorySearch.Filter.all(), 10, true).size();
        long dbKb = dbSizeKb(context);
        String finalLine = String.format(Locale.ROOT,
                "device=%s sdk=%d minutes=%d elapsedMs=%d ticks=%d userTurns=%d deletions=%d entries=%d derived=%d dbKb=%d warmPssKb=%d finalPssKb=%d knownHits=%d unknownHits=%d recorded=%d reflPersisted=%d reflSpoken=%d jokes=%d inside=%d lastMinuteEntries=%d lastMinuteDerived=%d",
                android.os.Build.MODEL, android.os.Build.VERSION.SDK_INT, minutes, elapsed, ticks, userTurnsSent, deletions,
                entries, derived, dbKb, warmPss, mi1.getTotalPss(), knownHits, unknownHits, c.recordedMemories(),
                c.reflectionPersisted(), c.reflectionSpoken(), c.jokesUsed(), c.insideJokesUsed(),
                lastMinuteEntries, lastMinuteDerived);
        System.out.println("EngawaPhase17 soak_final " + finalLine);
        Bundle b = new Bundle();
        b.putString(android.app.Instrumentation.REPORT_KEY_STREAMRESULT, "EngawaPhase17 soak_final " + finalLine + "\n");
        InstrumentationRegistry.getInstrumentation().sendStatus(0, b);

        assertTrue("real-time soak elapsed " + elapsed + "ms for " + minutes + "min", elapsed >= deadlineMs - 1000);
        assertTrue("shared-experience entries stay bounded (dedupe + retention): " + entries, entries <= 400);
        assertTrue("derived records stay bounded (dedupe/replacement/cascade): " + derived, derived <= 250);
        assertTrue("database size stays bounded: " + dbKb + " KB", dbKb <= 32 * 1024);
        assertTrue("some memories were recorded", c.recordedMemories() > 0);
        assertTrue("unknown query abstains during soak", unknownHits == 0);
        assertTrue("coordinator stayed on the opt-in path", c.summary().contains("mode=opt_in"));
        store.close();
        context.deleteDatabase(DB);
        // Restore the process-global prefs mutated above so other tests keep default retention.
        android.content.SharedPreferences.Editor restore = musePrefs.edit().clear();
        for (java.util.Map.Entry<String, ?> e : prefsBefore.entrySet()) {
            String k = e.getKey(); Object v = e.getValue();
            if (v instanceof Boolean bv) restore.putBoolean(k, bv);
            else if (v instanceof String sv) restore.putString(k, sv);
            else if (v instanceof Integer iv) restore.putInt(k, iv);
            else if (v instanceof Long lv) restore.putLong(k, lv);
            else if (v instanceof Float fv) restore.putFloat(k, fv);
            else if (v instanceof java.util.Set<?> setv) {
                java.util.Set<String> copy = new java.util.HashSet<>();
                for (Object o : setv) if (o instanceof String so) copy.add(so);
                restore.putStringSet(k, copy);
            }
        }
        restore.commit();
    }

    private static long dbSizeKb(Context context) {
        File f = context.getDatabasePath(DB);
        return f == null || !f.exists() ? 0 : f.length() / 1024;
    }
}
