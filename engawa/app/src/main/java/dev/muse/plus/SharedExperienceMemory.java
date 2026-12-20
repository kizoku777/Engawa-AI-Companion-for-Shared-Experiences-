package dev.muse.plus;

import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.regex.Pattern;

/**
 * Phase 17 shared-experience memory over the existing Phase 16 SQLite schema v6 (no new database).
 *
 * <p>Observations are classified into eight experience types, stored as normal {@code entries} with stable
 * {@code work_key}/{@code event_key} through {@link Store#addDetailed}, and recalled only when a non-blank query
 * is lexically relevant (abstain on unknown terms). Viewing is never treated as endorsement: observed screen
 * content is always tagged {@code endorsement=false} and never writes a character or user preference by itself.
 * The durable search index, provenance columns and deletion propagation are the Phase 16 implementations.</p>
 */
final class SharedExperienceMemory {
    enum Type {
        X_POST("X投稿"),
        YOUTUBE_VIDEO("YouTube"),
        NEWS_BLOG("ニュース・ブログ"),
        TECHNICAL_ARTICLE("技術記事"),
        STUDY_READING("勉強・読書"),
        ANIME("アニメ"),
        GAME_STREAM("ゲーム実況"),
        USER_CONVERSATION("利用者との会話");

        final String label;
        Type(String label) { this.label = label; }
    }

    static final String PREFIX = "[共有体験:";
    static final int MAX_BODY = 360;

    record Experience(Type type, String text, String workKey, String eventKey, String app, boolean endorsement,
                      double importance) {}

    record Recall(long id, String text, String workKey, double score, Type type) {
        String line() { return "[" + (type == null ? "共有体験" : type.label) + "] " + text; }
    }

    private static final Pattern X_RE = Pattern.compile("(?i)(twitter|x\\.com|\\bx\\b|リポスト|ポスト|ツイート)");
    private static final Pattern TECH_RE = Pattern.compile("(?i)(python|java|kotlin|javascript|typescript|api|github|gitlab|"
            + "arxiv|論文|paper|コード|実装|アルゴリズム|プログラミング|データベース|sql|llm|機械学習|技術記事|仕様|バグ|デバッグ)");
    private static final Pattern STUDY_RE = Pattern.compile("(勉強|読書|問題集|単語帳|参考書|教科書|ノート|章|ページ|p\\.\\s*\\d+|"
            + "第[0-9一二三四五六七八九十]+章|復習|予習|受験|試験)");
    private static final Pattern ANIME_RE = Pattern.compile("(?i)(アニメ|anime|第[0-9一二三四五六七八九十]+話|オープニング|エンディング|声優)");
    private static final Pattern GAME_RE = Pattern.compile("(?i)(ゲーム|実況|プレイ|steam|switch|ps5|playstation|xbox|"
            + "レベル|ボス|クエスト|ハイスコア|ゲームオーバー|全滅|勝利|敗北)");
    private static final Pattern VIDEO_RE = Pattern.compile("(?i)(youtube|ニコニコ|チャンネル|再生|動画|配信|切り抜き)");
    private static final Pattern NEWS_RE = Pattern.compile("(?i)(ニュース|news|記事|ブログ|blog|解説|コラム|報道|サイト|web)");
    private static final Pattern EXPLANATION_RE = Pattern.compile("(解説|説明|つまり|要するに|という意味|なぜなら|授業|講義|チュートリアル)");

    private SharedExperienceMemory() {}

    /** Deterministic classifier for the eight Phase 17 types. Blank input falls back safely without inventing facts. */
    static Type classify(String app, String work, String activity, String screenText, String subtitle, boolean userTurn) {
        if (userTurn) return Type.USER_CONVERSATION;
        String a = norm(app), w = norm(work), act = activity == null ? "" : activity.strip();
        String text = ((screenText == null ? "" : screenText) + " " + (subtitle == null ? "" : subtitle)).strip();
        String all = (a + " " + w + " " + act + " " + text).toLowerCase(Locale.ROOT);

        if (X_RE.matcher(a).find() || X_RE.matcher(w).find() || text.startsWith("X ") || text.contains("@")
                && (text.contains("リポスト") || text.contains("いいね"))) return Type.X_POST;
        if (GAME_RE.matcher(a).find() || "ゲーム".equals(act) || GAME_RE.matcher(text).find()) return Type.GAME_STREAM;
        if (ANIME_RE.matcher(w).find() || ANIME_RE.matcher(text).find() || (w.contains("アニメ"))) return Type.ANIME;
        if (TECH_RE.matcher(w).find() || TECH_RE.matcher(text).find()) return Type.TECHNICAL_ARTICLE;
        if ("勉強".equals(act) || "読書".equals(act) || STUDY_RE.matcher(a).find() || STUDY_RE.matcher(w).find()
                || STUDY_RE.matcher(text).find()) return Type.STUDY_READING;
        if (VIDEO_RE.matcher(a).find() || VIDEO_RE.matcher(w).find()) return Type.YOUTUBE_VIDEO;
        if (NEWS_RE.matcher(a).find() || NEWS_RE.matcher(w).find() || NEWS_RE.matcher(text).find()) return Type.NEWS_BLOG;
        if ("動画".equals(act)) return Type.YOUTUBE_VIDEO;
        return Type.NEWS_BLOG;
    }

    /** The screen content may explain a video/article; it does not prove an explanatory mode by itself. */
    static boolean looksLikeExplanation(String text) {
        return text != null && !text.isBlank() && EXPLANATION_RE.matcher(text).find();
    }

    static Experience fromObservation(long wallMs, String app, String work, String activity, String screenText,
                                      String subtitle, String userText, boolean userTurn, double importance) {
        String safeWork = MemoryKeys.workKey(work == null ? "" : work);
        String eventKey = "obs:" + Long.toString(wallMs, 36) + ":" + Integer.toHexString(
                ((app == null ? "" : app) + "|" + (screenText == null ? "" : screenText) + "|"
                        + (subtitle == null ? "" : subtitle)).hashCode());
        boolean user = userTurn || (userText != null && !userText.isBlank() && (screenText == null || screenText.isBlank()));
        Type type = classify(app, work, activity, screenText, subtitle, user);
        String text;
        if (user) {
            text = userText == null ? "" : userText.strip();
        } else {
            String s = screenText == null ? "" : screenText.strip();
            String sub = subtitle == null ? "" : subtitle.strip();
            if (!sub.isEmpty() && !s.contains(sub)) s = s.isEmpty() ? sub : s + " / " + sub;
            text = s;
        }
        if (text.length() > MAX_BODY) text = text.substring(0, MAX_BODY - 1) + "…";
        double imp = Double.isFinite(importance) ? Math.max(0.0, Math.min(1.0, importance)) : 0.55;
        return new Experience(type, text, safeWork, eventKey, app == null ? "" : app.strip(), false, imp);
    }

    static String format(Experience e) {
        return PREFIX + e.type.label + "] " + clip(e.text, MAX_BODY);
    }

    /** Persists one experience into Phase 16 {@code entries}. Returns the row id, or -1 when skipped/rejected. */
    static long record(Store store, Experience e, long nowMs) {
        if (store == null || e == null || e.text == null || e.text.isBlank()) return -1;
        boolean user = e.type == Type.USER_CONVERSATION;
        if (!user && !store.flag("narrativeMemory")) return -1;
        if (user && !store.flag("history")) return -1;
        int weight = e.importance >= 0.7 ? 4 : 3;
        int confidence = user ? 90 : 80;
        try {
            return store.addDetailed("episode", format(e), "ai", weight, confidence, e.workKey, e.eventKey,
                    List.of(), false);
        } catch (RuntimeException ignored) {
            return -1;
        }
    }

    /** Relevant shared experiences only; blank query or no lexical match abstains with an empty list. */
    static List<Recall> recall(Store store, String query, String workKey, int limit, long nowMs, boolean touch) {
        if (store == null || query == null || query.strip().length() < 2 || limit <= 0) return List.of();
        String q = query.strip();
        try {
            String wk = workKey == null ? "" : MemoryKeys.workKey(workKey);
            var hits = store.searchMemories(q, new SqliteMemorySearch.Filter(wk, "", 0L, Long.MAX_VALUE, 0, "episode"),
                    Math.min(24, Math.max(limit * 4, 8)), true);
            List<Recall> out = new ArrayList<>();
            Set<Long> ids = new LinkedHashSet<>();
            for (var hit : hits) {
                String body = hit.doc().body == null ? "" : hit.doc().body;
                if (!body.startsWith(PREFIX)) continue;
                Type type = parseType(body);
                String clean = stripPrefix(body);
                if (clean.isBlank()) continue;
                out.add(new Recall(hit.doc().id, clean, hit.doc().workKey, hit.score(), type));
                ids.add(hit.doc().id);
                if (out.size() >= limit) break;
            }
            if (out.isEmpty()) return List.of();
            if (touch) {
                try { store.noteRetrievals(ids, nowMs); } catch (RuntimeException ignored) {}
            }
            return out;
        } catch (RuntimeException ignored) {
            return List.of();
        }
    }

    static Type parseType(String body) {
        if (body == null || !body.startsWith(PREFIX)) return null;
        int end = body.indexOf(']');
        if (end <= PREFIX.length()) return null;
        String label = body.substring(PREFIX.length(), end);
        for (Type t : Type.values()) if (t.label.equals(label)) return t;
        return null;
    }

    static String stripPrefix(String body) {
        if (body == null || !body.startsWith(PREFIX)) return body == null ? "" : body.strip();
        int end = body.indexOf(']');
        return end < 0 ? body.strip() : body.substring(end + 1).strip();
    }

    private static String norm(String s) { return s == null ? "" : s.strip().toLowerCase(Locale.ROOT); }

    private static String clip(String s, int max) {
        String t = s == null ? "" : s.strip().replaceAll("\\s+", " ");
        if (t.length() <= max) return t;
        return t.substring(0, max - 1).stripTrailing() + "…";
    }
}
