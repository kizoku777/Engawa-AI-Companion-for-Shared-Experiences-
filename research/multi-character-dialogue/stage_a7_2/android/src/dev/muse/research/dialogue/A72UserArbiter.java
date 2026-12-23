package dev.muse.research.dialogue;

import java.util.ArrayList;
import java.util.List;

/** Android candidate mirror of Stage A7.2 UserTurnArbiter (P0-P6 priority policy). */
public final class A72UserArbiter {
    public static final class Decision {
        public String userType, priority, action; public boolean respondRequired, cancelPrefetch, firstLineDirectAnswer,
                stopConversation, allowBanterBeforeAnswer, suppressApiCall; public int maxLines, deadlineMs;
        Decision(String ut, String p, String a, boolean rr, boolean cp, int ml, boolean fld, boolean sc, boolean ab, boolean sup, int dl) {
            userType=ut; priority=p; action=a; respondRequired=rr; cancelPrefetch=cp; maxLines=ml;
            firstLineDirectAnswer=fld; stopConversation=sc; allowBanterBeforeAnswer=ab; suppressApiCall=sup; deadlineMs=dl;
        }
    }
    private static boolean any(String t, String... ks) { for (String k : ks) if (t.contains(k)) return true; return false; }
    public String classify(String raw) {
        String t = raw == null ? "" : raw.trim();
        if (t.isEmpty()) return "none";
        if (any(t, "やめて","止めて","停止","キャンセル","もういい","やめとく","黙って","静かにして","静か","いらない","拒否","ストップ","STOP")) return "stop_request";
        if (any(t, "空耳","聞き間違い","誤認識","音声認識","今なんて言った","聞き取れ")) return "misrecognition";
        if (any(t, "さんが","ちゃんが","くんが","先生が","友達が","みんなが","ママが","パパが","あの人が","他の人","隣の人が")
                && any(t, "言って","話して","呼んで","聞こえ","会話","話してる")) return "others_conversation";
        if (any(t, "BGM","効果音","ゲームの音","ゲーム音","ファンファーレ","SE","環境音","爆発音","足音が鳴")) return "game_audio";
        if (any(t, "動画","YouTube","ユーチューブ","アニメ","配信","セリフ","台詞","映画","ドラマ")) return "video_line";
        if (any(t, "違う","ちがう","そうじゃない","間違","じゃなくて","訂正","誤り","ちがくて")) return "correction";
        if (any(t, "といえば","そういえば","ところで","話は変わる","別の話","それより","新しい話題")) return "topic_change";
        if (any(t, "笑","あはは","はは","ふふ","ｗ","w ","(笑)","面白すぎ","ウケる")) return "laugh";
        if (any(t, "ミナ","ユキ","ねえ","おい","おーい","聞いて","聞こえる","ちょっと") || t.startsWith("ミナ") || t.startsWith("ユキ")) return "call";
        if (any(t, "たい","休憩","味見して","のんびり","行こう","やってみ","するね") && !t.contains("どう") && !t.contains("何")) return "user_intent";
        if (any(t, "わくわく","楽しい","面白い","すごい","かわいい","好き","きれい","たのしい","いいね","最高","いい感じ")) return "impression";
        if (any(t, "難しい","眠い","疲れた","重い","満足度下がる","嫌","いやだ","最悪","つらい","しんどい","不安","怖い","こわい","下手")) return "dissatisfaction";
        if (any(t, "うわ","やば","びっくり","驚","えっ","あれ","何これ","こわ","すごっ","わっ")) return "surprise";
        if (t.endsWith("?") || t.endsWith("？") || any(t, "何","なに","どこ","どっち","どちら","どう","なんで","なぜ","誰","だれ","いつ","できる","いる","行く","合って","わかる","開け","休","呼ぶ","戻せ","行ける","解く","重い","サメ"))
            return "direct_question";
        return "short_backchannel";
    }
    public static String priorityOf(String ut) {
        switch (ut) {
            case "stop_request": return "P0";
            case "direct_question": case "call": case "correction": case "topic_change": return "P1";
            case "misrecognition": return "P5";
            case "others_conversation": case "game_audio": case "video_line": return "P6";
            default: return "P2";
        }
    }
    public Decision decide(String userText) {
        if (userText == null || userText.trim().isEmpty())
            return new Decision("none","NONE","observe",false,false,0,false,false,false,false,0);
        String ut = classify(userText); String p = priorityOf(ut);
        if (ut.equals("others_conversation") || ut.equals("game_audio") || ut.equals("video_line"))
            return new Decision(ut,"FILTERED","observe",false,false,0,false,false,true,true,0);
        if (ut.equals("misrecognition"))
            return new Decision(ut,"P5","clarify",false,false,1,false,false,true,true,500);
        if (ut.equals("stop_request"))
            return new Decision(ut,"P0","acknowledge_stop",true,true,1,true,true,false,false,100);
        if (ut.equals("direct_question") || ut.equals("call") || ut.equals("correction"))
            return new Decision(ut,"P1","respond_now",true,true,2,true,false,false,false,100);
        if (ut.equals("topic_change"))
            return new Decision(ut,"P1","respond_now",true,true,2,true,false,false,false,100);
        return new Decision(ut,"P2","respond_p2",false,false,2,false,false,false,false,300);
    }
    public List<Decision> orderPriorities(List<Decision> ds) {
        List<Decision> copy = new ArrayList<>(ds);
        copy.sort((a,b) -> Integer.compare(rank(a.priority), rank(b.priority)));
        return copy;
    }
    private int rank(String p) {
        switch (p) { case "P0": return 0; case "P1": return 1; case "P2": return 2; case "P3": return 3;
            case "P4": return 4; case "P5": return 5; case "P6": return 6; case "FILTERED": return 9; default: return 8; }
    }
}
