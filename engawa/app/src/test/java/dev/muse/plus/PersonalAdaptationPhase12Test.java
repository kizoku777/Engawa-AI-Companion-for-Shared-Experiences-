package dev.muse.plus;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.junit.Test;
import static org.junit.Assert.*;

/**
 * Phase 12 personal adaptation tests: opt-in gate, explicit-first contract, unknown-preference abstention,
 * silence/non-response exclusion, EMA learning, persistence across restart, correction/hide/delete/recompute,
 * work/text deletion, pause/resume, clearAll epoch guard and bounded observation state.
 */
public class PersonalAdaptationPhase12Test {
    private static final class MapEnv implements AdaptiveProfile.Env {
        boolean enabled;
        String storage;
        long epoch = 1;
        String work = "";
        int writes;
        final java.util.Map<String, String> extras = new java.util.LinkedHashMap<>();
        @Override public boolean enabled() { return enabled; }
        @Override public void setEnabled(boolean on) { enabled = on; }
        @Override public String read() { return storage; }
        @Override public void write(String json) { storage = json; writes++; }
        @Override public void delete() { storage = null; }
        @Override public long epoch() { return epoch; }
        @Override public String work() { return work; }
        @Override public String readExtra(String key) { return extras.getOrDefault(key, ""); }
        @Override public void writeExtra(String key, String json) { extras.put(key, json); }
        @Override public void deleteExtra(String key) { extras.remove(key); }
    }

    private static AdaptiveProfile.Item item(AdaptiveProfile p, String domain) {
        for (AdaptiveProfile.Item it : p.items()) if (it.domain().equals(domain)) return it;
        return null;
    }

    @Test public void parserExtractsOnlyClearPreferencesAndStyleInstructions() {
        List<AdaptationSignalParser.Found> a = AdaptationSignalParser.parse("音楽が好きです");
        assertEquals(1, a.size());
        assertEquals("topic:音楽", a.get(0).domain()); assertEquals("like", a.get(0).value());

        List<AdaptationSignalParser.Found> b = AdaptationSignalParser.parse("私は辛い料理は苦手です");
        assertEquals(1, b.size());
        assertEquals("topic:辛い料理", b.get(0).domain()); assertEquals("dislike", b.get(0).value());

        List<AdaptationSignalParser.Found> c = AdaptationSignalParser.parse("読書に興味があります");
        assertEquals(1, c.size()); assertEquals("topic:読書", c.get(0).domain()); assertEquals("like", c.get(0).value());

        List<AdaptationSignalParser.Found> d = AdaptationSignalParser.parse("音楽は好きじゃないです");
        assertEquals(1, d.size()); assertEquals("dislike", d.get(0).value());

        // Questions, silence, acknowledgements, unknown/ambiguous statements and self-directed flattery yield nothing.
        for (String none : new String[]{"", "   ", "うん", "別に", "わからない", "…", "音楽は好きですか？", "これは何？",
                "あなたが好き", "なんとなく", "そうだね", "コーヒーは好き？", "私はあなたが好きです"}) {
            assertTrue("no signal for [" + none + "]", AdaptationSignalParser.parse(none).isEmpty());
        }

        Map<String, String> style = new LinkedHashMap<>();
        for (AdaptationSignalParser.Found f : AdaptationSignalParser.parse("もっと詳しく説明して。簡潔に教えて。集中しているので静かに見守って。集中中は短く声をかけて。もっと話して。あまり話しかけないで。")) {
            style.put(f.domain() + "=" + f.value(), f.type());
        }
        assertEquals("correction", style.get(AdaptiveProfile.DOMAIN_DETAIL + "=detailed"));
        assertEquals("correction", style.get(AdaptiveProfile.DOMAIN_DETAIL + "=brief"));
        assertEquals("correction", style.get(AdaptiveProfile.DOMAIN_FOCUS + "=quiet"));
        assertEquals("correction", style.get(AdaptiveProfile.DOMAIN_FOCUS + "=brief"));
        assertEquals("correction", style.get(AdaptiveProfile.DOMAIN_FREQ + "=high"));
        assertEquals("correction", style.get(AdaptiveProfile.DOMAIN_FREQ + "=low"));
    }

    @Test public void optInDefaultOffIsNeutralAndNeverWrites() {
        MapEnv env = new MapEnv();
        AdaptiveProfile profile = new AdaptiveProfile(env);
        assertFalse(profile.enabled());
        assertEquals(0, profile.observeUserMessage("音楽が好きです", 1000));
        profile.observeSignal("topic:音楽", "like", "direct", 1.0, "x", "", 1000);
        assertEquals(0, env.writes);
        assertEquals(1.0, profile.timingScale(), 0.0);
        assertEquals(1.0, profile.priorityWeight("observation", .5), 0.0);
        assertTrue(profile.allowSpontaneous("observation", .5));
        assertTrue(profile.allowDuringFocus("question", .9));
        assertEquals("", profile.toneHint());
        assertEquals(1, profile.version());
        assertTrue(profile.items().stream().allMatch(it -> it.value().isBlank()));

        profile.setEnabled(true, 2000);
        assertTrue(profile.enabled());
        assertEquals(1, profile.observeUserMessage("音楽が好きです", 3000));
        assertTrue(env.storage.contains("topic:音楽"));
        assertTrue(profile.toneHint().contains("好きな話題: 音楽"));
    }

    @Test public void unknownPreferencesAbstainAndSilenceIsNeverLearned() {
        MapEnv env = new MapEnv(); env.enabled = true;
        AdaptiveProfile profile = new AdaptiveProfile(env);
        for (String quiet : new String[]{"", "うん", "別に", "わからない", "…"}) {
            assertEquals(0, profile.observeUserMessage(quiet, 1000));
        }
        profile.observeSignal("topic:音楽", "like", "silence", 1.0, "沈黙", "", 1000);
        profile.observeSignal("topic:音楽", "like", "nonresponse", 1.0, "無反応", "", 1000);
        profile.observeSignal("topic:音楽", "like", "ignore", 1.0, "無視", "", 1000);
        assertTrue(profile.items().stream().noneMatch(it -> it.domain().startsWith(AdaptiveProfile.TOPIC_PREFIX)));
        assertEquals("unknown does not produce a tone hint", "", profile.toneHint());
        assertEquals("no persisted observations", 0, profile.inspect().get("observations"));
        // Unknown preferences are not guessed even when asking for a hint.
        assertNull(profile.resolvedValue(AdaptiveProfile.DOMAIN_FREQ));
        assertNull(profile.resolvedValue(AdaptiveProfile.DOMAIN_DETAIL));
        assertNull(profile.resolvedValue(AdaptiveProfile.DOMAIN_FOCUS));
    }

    @Test public void explicitSettingsOverrideLearnedAndControlPortBehaviour() {
        MapEnv env = new MapEnv(); env.enabled = true;
        AdaptiveProfile profile = new AdaptiveProfile(env);
        profile.observeUserMessage("音楽が好きです", 1000);
        AdaptiveProfile.Item learned = item(profile, "topic:音楽");
        assertNotNull(learned);
        assertEquals("like", learned.value());
        assertEquals("学習", learned.source());
        assertFalse(learned.basis().isEmpty());

        // Explicit correction overrides the learned preference and is always reported as 明示.
        profile.setExplicit("topic:音楽", "dislike", 2000);
        AdaptiveProfile.Item corrected = item(profile, "topic:音楽");
        assertEquals("dislike", corrected.value());
        assertEquals("明示", corrected.source());
        assertTrue(profile.toneHint().contains("苦手な話題: 音楽"));
        // Deleting the explicit setting reverts to the learned estimate, not back to unknown.
        profile.clearExplicit("topic:音楽", 2500);
        assertEquals("like", item(profile, "topic:音楽").value());
        assertEquals("学習", item(profile, "topic:音楽").source());

        // Style settings drive timing, focus gate and tone hints.
        profile.setExplicit(AdaptiveProfile.DOMAIN_FREQ, "low", 3000);
        assertEquals(1.35, profile.timingScale(), 0.0);
        assertFalse("low frequency holds low-confidence spontaneous remarks", profile.allowSpontaneous("observation", .3));
        assertTrue("high-confidence important remarks still allowed", profile.allowSpontaneous("observation", .9));
        profile.setExplicit(AdaptiveProfile.DOMAIN_FREQ, "high", 3100);
        assertEquals(0.85, profile.timingScale(), 0.0);
        assertTrue(profile.allowSpontaneous("observation", .3));
        profile.setExplicit(AdaptiveProfile.DOMAIN_DETAIL, "detailed", 3200);
        assertTrue(profile.toneHint().contains("やや詳しく"));
        profile.setExplicit(AdaptiveProfile.DOMAIN_DETAIL, "brief", 3300);
        assertTrue(profile.toneHint().contains("短く、結論から"));
        profile.setExplicit(AdaptiveProfile.DOMAIN_FOCUS, "quiet", 3400);
        assertFalse(profile.allowDuringFocus("observation", .85));
        assertTrue("non-focus contexts unaffected", profile.allowDuringFocus("observation", .3));
        assertTrue(profile.toneHint().contains("静かに見守り"));
        profile.setExplicit(AdaptiveProfile.DOMAIN_FOCUS, "brief", 3500);
        assertFalse("questions are held during focus in brief mode", profile.allowDuringFocus("question", .85));
        assertTrue("short reactions allowed in brief mode", profile.allowDuringFocus("observation", .85));
        assertTrue(profile.summaryLine().contains("話す頻度: 多め"));
        assertTrue(profile.summaryLine().contains("説明: 簡潔"));
        assertTrue(profile.summaryLine().contains("集中時: 短く声かけ"));
    }

    @Test public void learnedAndExplicitStateSurvivesRestartWithBasisAndPause() {
        MapEnv env = new MapEnv(); env.enabled = true; env.work = "灯台の秘密";
        AdaptiveProfile first = new AdaptiveProfile(env);
        first.observeUserMessage("音楽が好きです", 1000);
        first.setExplicit(AdaptiveProfile.DOMAIN_FREQ, "low", 1100);
        first.setExplicit("topic:星", "like", 1200);
        first.pause(1300);
        assertEquals(0, first.observeUserMessage("読書に興味があります", 1400)); // paused: no learning
        assertNotNull(env.storage);

        AdaptiveProfile restarted = new AdaptiveProfile(env);
        assertTrue("learned topic persisted", restarted.items().stream().anyMatch(it -> it.domain().equals("topic:音楽") && it.value().equals("like")));
        assertTrue("explicit setting persisted", restarted.items().stream().anyMatch(it -> it.domain().equals("topic:星") && it.explicit()));
        assertTrue("explicit style persisted", restarted.summaryLine().contains("話す頻度: 少なめ"));
        assertTrue("paused flag persisted", restarted.paused());
        assertEquals(0, restarted.observeUserMessage("読書に興味があります", 1500));
        assertTrue("paused did not learn", restarted.items().stream().noneMatch(it -> it.domain().equals("topic:読書")));
        restarted.resume(1600);
        assertEquals(1, restarted.observeUserMessage("読書に興味があります", 1700));
        assertTrue(restarted.items().stream().anyMatch(it -> it.domain().equals("topic:読書")));
        AdaptiveProfile.Item music = restarted.items().stream().filter(it -> it.domain().equals("topic:音楽")).findFirst().orElseThrow();
        assertTrue("basis note restored from persistence", music.basis().stream().anyMatch(b -> b.contains("音楽が好き")));
        Map<String, Object> inspect = restarted.inspect();
        assertEquals(true, inspect.get("enabled"));
        assertTrue(((Number) inspect.get("observations")).intValue() >= 2);
        String stats = restarted.statsJson();
        assertTrue(stats.contains("\"enabled\":true"));
        assertFalse("diagnostics must not contain user text", stats.contains("音楽"));
    }

    @Test public void deleteHidesAndRecomputesAndWorkTextDeletionPurgesDerivedState() {
        MapEnv env = new MapEnv(); env.enabled = true; env.work = "灯台の秘密";
        AdaptiveProfile profile = new AdaptiveProfile(env);
        profile.observeUserMessage("音楽が好きです", 1000);
        profile.observeUserMessage("読書に興味があります", 1100);
        profile.declareTopic("料理", true, 1200);
        assertEquals(1, profile.delete("topic:料理", null, 1300));
        assertNull("deleted explicit topic removed", item(profile, "topic:料理"));
        assertEquals(1, profile.delete("topic:音楽", null, 1400));
        assertNull("deleted learned topic removed", item(profile, "topic:音楽"));
        AdaptiveProfile restarted = new AdaptiveProfile(env);
        assertNull("deletion persists after restart", item(restarted, "topic:音楽"));
        assertNotNull("other topic remains", item(restarted, "topic:読書"));
        // Re-observing a deleted value does not make it asserted again (hidden values stay hidden).
        restarted.observeUserMessage("音楽が好きです", 1500);
        assertNull("deleted value does not resurface", item(restarted, "topic:音楽"));

        // Work recall/forget and text purge recompute derived state.
        MapEnv env2 = new MapEnv(); env2.enabled = true; env2.work = "灯台の秘密";
        AdaptiveProfile p2 = new AdaptiveProfile(env2);
        p2.observeUserMessage("灯台の秘密が好きです", 2000);
        p2.observeUserMessage("音楽が好きです", 2100);
        p2.setExplicit(AdaptiveProfile.DOMAIN_DETAIL, "detailed", 2200);
        assertTrue(p2.toneHint().contains("やっと詳しく") || p2.toneHint().contains("やや詳しく"));
        assertEquals(1, p2.forgetWork("灯台の秘密", 2300));
        assertNull("work-derived preference purged", item(p2, "topic:灯台の秘密"));
        assertNotNull("unrelated preference retained", item(p2, "topic:音楽"));
        assertEquals(1, p2.forgetText("音楽が好きです", 2400));
        assertNull("text-derived preference purged", item(p2, "topic:音楽"));
        assertTrue("explicit style retained", p2.toneHint().contains("やや詳しく"));
    }

    @Test public void disabledForgetPurgesPersistedRootJournalAndBlocksRollbackResurrection() {
        MapEnv env = new MapEnv(); env.enabled = true; env.work = "灯台の秘密";
        AdaptiveProfile p = new AdaptiveProfile(env);
        p.observeSignal("topic:星のスープ", "like", "direct", 0.9, "星のスープ 秘密の合図", env.work, 1000);
        p.observeSignal("topic:音楽", "like", "direct", 0.9, "音楽の観測メモ", "", 1100);
        p.setExplicit("topic:星のスープ 秘密の合図", "dislike", 1200);
        p.declareTopic("秘密の合図", true, 1300);
        p.delete("topic:秘密の合図", null, 1400); // hidden key carries the deleted-body marker
        assertTrue("fixture root holds deleted text", env.storage.contains("秘密の合図"));
        assertTrue("fixture journal holds deleted text", env.extras.get(AdaptiveProfile.KEY_JOURNAL).contains("秘密の合図"));
        assertTrue("fixture root holds unrelated preference", env.storage.contains("topic:音楽"));
        long seqBeforeForget = p.journalSeq();

        // Simulate a cold process with adaptation disabled: persisted root/journal must still be scrubbed.
        env.enabled = false;
        AdaptiveProfile coldDisabled = new AdaptiveProfile(env);
        assertTrue("disabled forget still purges matching persisted state",
                coldDisabled.forgetText("星のスープ 秘密の合図", 2000) >= 1);
        assertFalse("disabled forget cleans persisted root", env.storage.contains("秘密の合図"));
        assertFalse("disabled forget cleans persisted journal", env.extras.get(AdaptiveProfile.KEY_JOURNAL).contains("秘密の合図"));
        assertTrue("disabled forget retains unrelated persisted root", env.storage.contains("topic:音楽"));
        assertTrue("disabled forget retains unrelated persisted journal", env.extras.get(AdaptiveProfile.KEY_JOURNAL).contains("音楽の観測メモ"));

        AdaptiveProfile reloaded = new AdaptiveProfile(env);
        assertFalse("reloaded profile has no deleted topic", reloaded.items().stream().anyMatch(it -> it.domain().contains("星のスープ")
                || it.domain().contains("秘密の合図")));
        assertNotNull("reloaded profile retains unrelated topic", item(reloaded, "topic:音楽"));
        assertTrue("journal integrity valid after purge", reloaded.journalHealthy());
        reloaded.rollbackTo(seqBeforeForget, 2100);
        assertFalse("rollback cannot resurrect deleted observation/explicit/hidden",
                env.storage.contains("秘密の合図") || env.storage.contains("星のスープ"));
        assertFalse("rollback journal cannot resurrect deleted text",
                env.extras.getOrDefault(AdaptiveProfile.KEY_JOURNAL, "").contains("秘密の合図"));
        assertNull("rollback cannot restore deleted topic", item(reloaded, "topic:星のスープ"));

        // New events after the purge must never carry the deleted data back into root or journal.
        env.enabled = true;
        reloaded.observeSignal("topic:余白", "like", "direct", 0.9, "新しい観測メモ", "", 2200);
        assertFalse("new root event contains no deleted text", env.storage.contains("秘密の合図"));
        assertFalse("new journal event contains no deleted text",
                env.extras.getOrDefault(AdaptiveProfile.KEY_JOURNAL, "").contains("秘密の合図"));
        assertTrue("unrelated preference remains after new event", item(reloaded, "topic:音楽") != null);

        // eraseAll behaves the same: a later new event only contains its own state.
        reloaded.eraseAll(2300);
        AdaptiveProfile afterErase = new AdaptiveProfile(env);
        afterErase.observeSignal("topic:再出発", "like", "direct", 0.9, "再開の観測メモ", "", 2400);
        assertTrue("eraseAll new root has only new observation", env.storage.contains("topic:再出発"));
        assertFalse("eraseAll new root carries no pre-erase data", env.storage.contains("音楽の観測メモ"));
        String afterJournal = env.extras.getOrDefault(AdaptiveProfile.KEY_JOURNAL, "");
        assertTrue("eraseAll new journal has only new event", afterJournal.contains("再開の観測メモ"));
        assertFalse("eraseAll new journal carries no pre-erase data", afterJournal.contains("音楽の観測メモ") || afterJournal.contains("秘密の合図"));
        assertNull("eraseAll removes prior topic", item(afterErase, "topic:音楽"));
    }

    @Test public void disabledForgetWorkPurgesPersistedWorkObservationsAndJournal() {
        MapEnv env = new MapEnv(); env.enabled = true; env.work = "灯台の秘密";
        AdaptiveProfile p = new AdaptiveProfile(env);
        p.observeSignal("topic:灯台の秘密", "like", "direct", 0.9, "灯台の秘密の観測", "灯台の秘密", 1000);
        p.observeSignal("topic:音楽", "like", "direct", 0.9, "音楽の観測メモ", "", 1100);
        long seq = p.journalSeq();
        env.enabled = false;
        AdaptiveProfile cold = new AdaptiveProfile(env);
        assertEquals(1, cold.forgetWork("灯台の秘密", 1200));
        assertFalse("work text purged from persisted root", env.storage.contains("灯台の秘密"));
        assertFalse("work text purged from persisted journal", env.extras.get(AdaptiveProfile.KEY_JOURNAL).contains("灯台の秘密"));
        assertTrue("unrelated persisted root retained", env.storage.contains("topic:音楽"));
        AdaptiveProfile reloaded = new AdaptiveProfile(env);
        assertNull("work-derived item gone after reload", item(reloaded, "topic:灯台の秘密"));
        assertNotNull("unrelated item retained after reload", item(reloaded, "topic:音楽"));
        reloaded.rollbackTo(seq, 1300);
        assertNull("rollback cannot restore work-derived observation", item(reloaded, "topic:灯台の秘密"));
        assertFalse("rollback journal excludes deleted work", env.extras.getOrDefault(AdaptiveProfile.KEY_JOURNAL, "").contains("灯台の秘密"));
    }

    @Test public void parserStyleNoteWithPrefixAndMultipleClausesIsPurgedBySameBodyForget() {
        MapEnv env = new MapEnv(); env.enabled = true;
        AdaptiveProfile p = new AdaptiveProfile(env);
        String body = "今日は長い話をした。もっと詳しく説明して";
        assertEquals(1, p.observeUserMessage(body, 1000));
        assertEquals(1, p.observeUserMessage("音楽が好きです", 1100));
        assertTrue("parser style note uses label prefix", env.storage.contains("指示: もっと詳しく説明して"));
        assertTrue("fixture journal records prefixed parser note",
                env.extras.get(AdaptiveProfile.KEY_JOURNAL).contains("指示: もっと詳しく説明して"));
        long seqBeforeForget = p.journalSeq();
        assertEquals("same multi-clause body forget removes parser style observation",
                1, p.forgetText(body, 1200));
        assertFalse("prefixed clipped style note removed from persisted root",
                env.storage.contains("もっと詳しく説明して"));
        assertFalse("prefixed clipped style note removed from persisted journal",
                env.extras.getOrDefault(AdaptiveProfile.KEY_JOURNAL, "").contains("もっと詳しく説明して"));
        assertTrue("unrelated parser topic retained in root", env.storage.contains("音楽が好きです"));
        assertTrue("unrelated parser topic retained in journal",
                env.extras.getOrDefault(AdaptiveProfile.KEY_JOURNAL, "").contains("音楽が好きです"));
        AdaptiveProfile restarted = new AdaptiveProfile(env);
        assertTrue("journal stays integrity-valid after prefixed-note purge", restarted.journalHealthy());
        assertNull("style correction no longer resolved after purge",
                restarted.resolvedValue(AdaptiveProfile.DOMAIN_DETAIL));
        String basis = String.valueOf(restarted.inspect().get("basis"));
        assertFalse("inspect basis has no deleted parser note", basis.contains("もっと詳しく説明して"));
        assertTrue("inspect basis keeps unrelated parser note", basis.contains("音楽が好きです"));
        restarted.rollbackTo(seqBeforeForget, 1300);
        assertNull("pre-forget rollback cannot restore parser style observation",
                restarted.resolvedValue(AdaptiveProfile.DOMAIN_DETAIL));
        assertFalse("post-rollback root/journal exclude prefixed note",
                env.storage.contains("もっと詳しく説明して")
                        || env.extras.getOrDefault(AdaptiveProfile.KEY_JOURNAL, "").contains("もっと詳しく説明して"));
        assertNotNull("unrelated parser topic remains after rollback", item(restarted, "topic:音楽"));
    }

    @Test public void nfkcParserNormalizationIsMatchedByForgetTextForStyleTopicAndExplicit() {
        MapEnv env = new MapEnv(); env.enabled = true;
        AdaptiveProfile p = new AdaptiveProfile(env);
        String styleBody = "今日は長い，もっと詳しく説明して"; // full-width comma -> parser NFKC stores ASCII comma
        String widthTopic = "ＡＢＣが好きです"; // full-width alphanumerics -> parser NFKC stores ABC
        String halfKana = "ｺｰﾋｰが好きです"; // half-width kana -> parser NFKC stores コーヒー
        assertEquals(1, p.observeUserMessage(styleBody, 1000));
        assertEquals(1, p.observeUserMessage(widthTopic, 1100));
        assertEquals(1, p.observeUserMessage(halfKana, 1200));
        assertEquals(1, p.observeUserMessage("音楽が好きです", 1300));
        assertTrue("parser NFKC stores ASCII comma in labeled style note",
                env.storage.contains("指示: 今日は長い,もっと詳しく説明して"));
        assertTrue("parser NFKC stores topic:ABC and labeled note",
                env.storage.contains("topic:ABC") && env.storage.contains("発言: ABCが好きです"));
        assertTrue("parser NFKC stores topic:コーヒー", env.storage.contains("topic:コーヒー"));
        assertTrue("fixture journal has normalized notes",
                env.extras.get(AdaptiveProfile.KEY_JOURNAL).contains("指示: 今日は長い,もっと詳しく説明して")
                        && env.extras.get(AdaptiveProfile.KEY_JOURNAL).contains("topic:ABC"));
        long seqBeforeForget = p.journalSeq();

        assertEquals("full-width comma body forget removes style observation",
                1, p.forgetText(styleBody, 1400));
        assertFalse("NFKC style note removed from root", env.storage.contains("もっと詳しく説明して"));
        assertFalse("NFKC style note removed from journal",
                env.extras.getOrDefault(AdaptiveProfile.KEY_JOURNAL, "").contains("もっと詳しく説明して"));
        AdaptiveProfile afterStyle = new AdaptiveProfile(env);
        assertNull("derived explicit style setting removed after NFKC forget",
                afterStyle.resolvedValue(AdaptiveProfile.DOMAIN_DETAIL));
        assertEquals("full-width alphanumeric body forget removes topic observation",
                1, p.forgetText(widthTopic, 1500));
        assertFalse("topic:ABC removed from root", env.storage.contains("topic:ABC") || env.storage.contains("ABCが好きです"));
        assertFalse("topic:ABC removed from journal",
                env.extras.getOrDefault(AdaptiveProfile.KEY_JOURNAL, "").contains("topic:ABC")
                        || env.extras.getOrDefault(AdaptiveProfile.KEY_JOURNAL, "").contains("ABCが好きです"));
        assertEquals("half-width kana body forget removes topic observation",
                1, p.forgetText(halfKana, 1600));
        assertFalse("half-width kana topic removed from root/journal",
                env.storage.contains("コーヒー")
                        || env.extras.getOrDefault(AdaptiveProfile.KEY_JOURNAL, "").contains("コーヒー"));
        assertTrue("unrelated topic retained in root", env.storage.contains("topic:音楽"));
        assertTrue("unrelated topic retained in journal",
                env.extras.getOrDefault(AdaptiveProfile.KEY_JOURNAL, "").contains("音楽が好きです"));

        AdaptiveProfile restarted = new AdaptiveProfile(env);
        assertTrue("journal integrity valid after NFKC purges", restarted.journalHealthy());
        assertNull("removed topic:ABC stays gone", item(restarted, "topic:ABC"));
        assertNotNull("unrelated topic remains after restart", item(restarted, "topic:音楽"));
        restarted.rollbackTo(seqBeforeForget, 1700);
        assertFalse("rollback cannot resurrect NFKC-normalized deleted notes",
                env.storage.contains("もっと詳しく説明して") || env.storage.contains("ABCが好きです")
                        || env.storage.contains("コーヒー")
                        || env.extras.getOrDefault(AdaptiveProfile.KEY_JOURNAL, "").contains("もっと詳しく説明して")
                        || env.extras.getOrDefault(AdaptiveProfile.KEY_JOURNAL, "").contains("ABCが好きです"));
        assertNotNull("unrelated topic remains after rollback", item(restarted, "topic:音楽"));
    }

    private static AdaptiveProfile genericValueFixture(MapEnv env) {
        AdaptiveProfile p = new AdaptiveProfile(env);
        assertEquals("unrelated like-topic observation recorded", 1, p.observeUserMessage("音楽が好きです", 1000));
        p.setExplicit(AdaptiveProfile.DOMAIN_FREQ, "low", 1100);
        p.setExplicit(AdaptiveProfile.DOMAIN_DETAIL, "brief", 1200);
        p.observeSignal("topic:隠し湯", "like", "explicit", 0.9, "隠し湯の観測", "", 1300);
        assertEquals("topic deletion records hidden value", 1, p.delete("topic:隠し湯", null, 1400));
        assertGenericStateRetained(p);
        return p;
    }

    private static void assertGenericStateRetained(AdaptiveProfile p) {
        AdaptiveProfile.Item music = item(p, "topic:音楽");
        assertNotNull("unrelated topic:音楽 observation retained", music);
        assertEquals("like", music.value());
        assertEquals("low", p.resolvedValue(AdaptiveProfile.DOMAIN_FREQ));
        assertEquals("brief", p.resolvedValue(AdaptiveProfile.DOMAIN_DETAIL));
        assertEquals(1.35, p.timingScale(), 0.0);
        assertTrue("explicit brief detail hint retained", p.toneHint().contains("短く、結論から"));
        Object hidden = p.inspect().get("hidden_values");
        assertTrue("hidden values inspectable", hidden instanceof Map<?, ?>);
        Object vals = ((Map<?, ?>) hidden).get("topic:隠し湯");
        assertTrue("hidden state retained for unrelated domain", vals instanceof List<?> && ((List<?>) vals).contains("like"));
    }

    @Test public void forgetTextPreservesUnrelatedGenericShortValuesExplicitSettingsAndHiddenState() {
        MapEnv env = new MapEnv(); env.enabled = true;
        AdaptiveProfile p = genericValueFixture(env);
        String body = "I like to follow a slow, brief note.";
        assertEquals("unrelated deletion body does not purge generic enum values", 0, p.forgetText(body, 2000));
        assertGenericStateRetained(p);
        assertTrue("journal stays intact", p.journalHealthy());
        AdaptiveProfile restarted = new AdaptiveProfile(env);
        assertTrue("journal integrity valid after precision forget", restarted.journalHealthy());
        assertGenericStateRetained(restarted);
    }

    @Test public void forgetWorkPreservesUnrelatedGenericShortValuesExplicitSettingsAndHiddenState() {
        MapEnv env = new MapEnv(); env.enabled = true;
        AdaptiveProfile p = genericValueFixture(env);
        String work = "I like to follow a slow, brief note.";
        assertEquals("unrelated deleted work does not purge generic enum values", 0, p.forgetWork(work, 2000));
        assertGenericStateRetained(p);
        assertTrue("journal stays intact", p.journalHealthy());
        AdaptiveProfile restarted = new AdaptiveProfile(env);
        assertTrue("journal integrity valid after precision work forget", restarted.journalHealthy());
        assertGenericStateRetained(restarted);
    }

    @Test public void clearAllEpochResetsAndBoundedObservationHistory() {
        MapEnv env = new MapEnv(); env.enabled = true;
        AdaptiveProfile profile = new AdaptiveProfile(env);
        for (int i = 0; i < 320; i++) {
            profile.observeSignal("topic:話題" + (i % 12), "like", "direct", 0.9, "根拠" + i, "", 1000 + i);
        }
        int obs = ((Number) profile.inspect().get("observations")).intValue();
        assertTrue("observation history capped: " + obs, obs <= AdaptiveProfile.MAX_OBSERVATIONS);
        assertTrue("persisted JSON bounded", env.storage.length() < 80_000);
        assertNotNull(item(profile, "topic:話題0"));

        env.enabled = false; // Store.clearAll clears prefs (opt-in resets off) and bumps epoch
        env.epoch++;
        env.storage = null;
        profile.onStoreCleared();
        assertEquals(0, profile.observeUserMessage("音楽が好きです", 9000));
        assertNull("late disabled observation cannot recreate adaptation state", env.storage);
        assertTrue(profile.items().stream().allMatch(it -> it.value().isBlank()));
        assertFalse(profile.paused());
    }
}
