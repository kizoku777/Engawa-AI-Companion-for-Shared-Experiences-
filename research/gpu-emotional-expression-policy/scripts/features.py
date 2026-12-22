#!/usr/bin/env python3
"""Android-available feature extraction shared by training, evaluation and export.

No label fields, no scenario IDs, no split metadata, no teacher-only fields are used.
Dense features are deterministic keyword/scalar indicators; sparse features are hashed
Japanese character n-grams. Hash function is FNV-1a 32-bit over UTF-8 bytes, mirrored in
the standalone Java runtime (research/gpu-emotional-expression-policy/android)."""
from __future__ import annotations

import math
import unicodedata

ACTIVITIES = ["雑談", "ゲーム", "アニメ", "勉強", "読書", "SNS", "YouTube", "大学", "通学", "家事"]
OCC = ["joy", "satisfaction", "pride", "gratitude", "love", "admiration", "hope", "relief",
       "surprise", "distress", "fear", "fear_confirmed", "disappointment", "anger",
       "reproach", "hate", "shame", "neutral"]
PREV_PRESETS = [
    "normal_open", "normal_close", "smile_small", "normal2_open", "normal2_close",
    "surprise", "shy_happy", "big_smile", "sparkle_excited", "smug_cat",
    "jito_tsukkomi", "angry_shout", "question", "confused", "sweat_panic",
    "shock_scream", "sleepy_calm", "wink_giggle",
]
# Literal cue lists documented in the appendix of ANDROID_RUNTIME_REPORT.md.
CUES = {
    "joy_peak": ["やったー", "大成功", "大勝利", "優勝", "クリア！", "一発で", "最高です", "最高っ", "やったぞ", "やった", "おめでとう", "神回", "合格", "大逆転", "初見で", "最高すぎる", "満点"],
    "joy_mild": ["嬉しい", "うれしい", "楽しい", "たのしい", "いい感じ", "順調", "よかった", "かわいい", "可愛い", "素敵", "おはよう", "こんにちは", "ありがと", "楽しみ", "面白い", "いいですね", "嬉し"],
    "relief": ["安心", "ほっと", "よかった", "セーフ", "無事", "助かった", "落ち着き", "ひと安心", "お疲れさま", "危なかった", "ふぅ", "一件落着", "納得"],
    "shy": ["照れ", "はずかし", "恥ずかし", "褒められ", "えへへ", "照れます", "照れ隠し"],
    "gratitude": ["ありがと", "感謝", "助かりました", "お礼", "よろしく"],
    "apology": ["申し訳", "すみません", "ごめんなさい", "ごめん", "失礼しました", "失礼"],
    "smug": ["ふふん", "朝飯前", "お手の物", "計算どおり", "計算通り", "任せて", "ドヤ", "完璧すぎ", "お見事", "傑作", "予想が当たり", "見事"],
    "distress": ["つらい", "辛い", "悲し", "寂し", "怪我", "大変でしたね", "無理しすぎ", "無理しない", "惜しかった", "胸がいっぱい", "しんどい", "疲れた", "報われな", "落ち込", "静かにしてたい", "見なかったことに", "心が折れ", "うまくいかず", "泣きそう", "悔しいです", "大丈夫じゃない", "気が重い", "切ない", "悲報", "入院", "別れ", "失っ", "つらかった", "胸にきます", "胸が痛", "疲れ", "落ち込んで", "寂しく", "会えなくな", "取り残され", "涙", "こらえて", "心配", "悩んで"],
    "anxiety_fear": ["不安", "怖", "こわ", "恐ろ", "緊張", "焦り", "焦っ", "ビビ", "心配", "ドキドキ", "ハラハラ", "ピンチ"],
    "anger": ["許せません", "許せない", "ひどい", "理不尽", "抗議", "腹が立", "絶対にダメ", "不誠実", "最低", "ズルい", "ムカつく", "おかしい", "納得いきません", "怒", "憤", "困ります", "不公平"],
    "surprise": ["えっ", "うわ", "びっくり", "驚いた", "まさか", "予想外", "突然", "急に", "おっ", "へえ", "ええっ", "ひゃっ", "まさかの"],
    "shock": ["きゃあ", "ぎゃあ", "うそっ", "待って", "危ない", "ヤバい", "やばい", "！？", "!?", "うわっ", "うわ、", "うわ！", "ひゃっ"],
    "panic": ["あわわ", "冷や汗", "ピンチ", "どうしよう", "まずい", "大変", "困り", "焦", "緊張", "やばい…"],
    "confused": ["追いつきません", "意味が分から", "よく分から", "混乱", "カオス", "はて", "どういう仕組み", "訳が分から", "謎すぎ", "どういう意味", "分からなかった", "困惑", "バグ", "壁抜け", "複雑"],
    "question": ["？", "?", "どうして", "なぜ", "なんで", "かな", "ですか", "ますか", "どう思", "どんな", "どれ", "どこ", "何か", "誰", "いつ", "どういう", "何て", "聞かせて", "教えて"],
    "insight": ["つながっ", "布石", "伏線", "描写", "公式", "解きやす", "なるほど", "そういうこと", "気づき", "発見", "ポイント", "推理", "考察", "面白い", "きれい", "つながる", "理解"],
    "sleepy": ["ふぁ", "眠い", "ねむい", "うとうと", "おやすみ", "まったり", "ゆっくり休", "深夜", "寝不足", "眠く", "落ち着く", "余韻"],
    "neg_joy": ["嬉しくない", "うれしくない", "楽しくない", "たのしくない", "面白くない", "嬉しくな", "楽しくな", "嬉しくはな", "喜べな", "ありがたくない", "嬉しくありません"],
    "neg_anger": ["怒ってない", "怒っていない", "おこってない", "腹が立たない", "キレてない", "怒ってはない", "怒らない", "許せないわけ"],
    "neg_fear": ["怖くない", "こわくない", "不安じゃない", "不安ではない", "焦ってない", "焦っていない", "ビビってない", "恐ろしくない"],
    "neg_surprise": ["驚いてない", "驚いていない", "びっくりしてない", "びっくりしていない", "ショックじゃない", "驚かなかった", "驚いてはない"],
    "double_neg_pos": ["ないわけじゃない", "ないわけではない", "なくはない", "ないこともない", "ないはずはない", "悪くない"],
    "double_neg_anger": ["怒ってないわけじゃない", "怒っていないわけではない", "腹が立ってないわけじゃない"],
    "quote": ["「", "」", "『", "』", "って言", "と言", "って書", "と書", "と叫", "って叫", "という感想", "とコメント", "って反応", "との評価"],
    "third_person": ["彼は", "彼女は", "あの子は", "友達は", "友人は", "友達が", "友人が", "同僚は", "相手は", "主人公は", "登場人物は", "キャラは", "先輩は", "後輩は", "先輩が", "後輩が", "みんなは", "視聴者は", "コメント欄は", "母は", "母が", "父は", "先生は", "先生が", "教授は", "あの人は", "あの人が", "あのキャラ", "あの敵役", "兄が", "仲のいい友達が", "後輩さん"],
    "irony_praise": ["さすが", "完璧", "見事", "革命的", "天才", "安定の", "プロ", "素晴らし", "最高", "お見事"],
    "irony_fail": ["ミス", "失敗", "自爆", "迷子", "同じ罠", "同じとこ", "落下", "落ち", "全滅", "壊", "バグ", "回目", "何度目", "やり直", "迷い込", "またか", "フラグ"],
    "playful": ["笑", "ｗ", "w", "冗談", "なんてね", "なんちゃって", "ぷっ", "くすっ", "やれやれ", "いやいや", "待ってよぉ", "ずるいぞ", "たぶん", "ふふ"],
    "metaphor_laugh": ["腹筋", "お腹が痛い", "お腹が崩壊", "死ぬほど笑", "笑いすぎ", "爆笑", "あはは", "わはは", "ははは", "笑える", "大ウケ", "ツボ"],
    "greeting": ["おはよう", "こんにちは", "よろしく", "お疲れ", "おやすみ", "はじめまして"],
    "memory_cue": ["前の", "前に", "あの時", "あの日", "覚えて", "一緒に", "私たち", "共有", "過去", "また", "以前", "懐かし", "この前", "二人だけ", "いつもの", "あの頃", "続き", "思い出", "変わらず", "いつも"],
    "object_cue": ["この本", "この動画", "この投稿", "このニュース", "このゲーム", "このアニメ", "この曲", "この問題", "この式", "この記号", "このグラフ", "この台詞", "この場面", "この服", "この写真", "この歌", "その動画", "その本", "その話", "この一文", "この演出", "あの歌"],
    "empathy": ["つらかった", "大変でした", "そばにいます", "無理しなく", "ゆっくり", "聞かせて", "落ち着いて", "大丈夫ですよ", "寄り添", "気が重い", "寂し", "胸に", "分かります", "不安になる", "腹が立ちます", "お疲れさま", "休んで", "休みましょう", "無理に話さ", "一緒に考え", "そばに", "つらい", "悲しい", "心配", "安心してください", "気持ち", "大丈夫", "話してくれて", "ありがとうございます"],
    "offer_help": ["手伝", "運び", "聞きます", "聞かせて", "考えましょう", "確認しましょう", "整理しましょう", "見てみましょう", "一緒に"],
    "positive_word": ["うれしい", "嬉しい", "楽しい", "たのしい", "好き", "かわいい", "可愛い", "素敵", "最高", "面白", "おいし", "おめでとう", "よかった", "安心", "ほっと", "ありがと", "楽しみ"],
    "negative_word": ["つらい", "辛い", "悲し", "寂し", "怖", "不安", "怒", "嫌", "しんどい", "疲れ", "落ち込", "最悪", "ひどい", "理不尽", "許せない", "苦しい", "心配"],
}
DENSE_NAMES = (
    [f"scalar_{x}" for x in [
        "mood_valence", "mood_arousal", "mood_energy", "mood_sleepiness", "occ_intensity",
        "occ_secondary_intensity", "continuity_afterglow", "confidence", "silence_clip",
        "repeat_clip", "turn_clip", "persona_exp", "familiarity", "shared_hist",
        "persona_exp_minus1", "user_len_log", "char_len_log", "situation_len_log",
        "has_history_note", "has_prev_turns", "user_present", "char_present", "calm_persona", "lively_persona",
    ]]
    + [f"flag_{x}" for x in ["contested", "topic_changed", "user_distress", "duplicate", "humor_joke", "humor_irony", "humor_tsukkomi", "humor_serious", "dup_or_topic"]]
    + [f"activity_{x}" for x in ACTIVITIES]
    + [f"occ_{x}" for x in OCC]
    + [f"prev_{x}" for x in PREV_PRESETS]
    + [f"cue_char_{x}" for x in CUES]
    + [f"cue_user_{x}" for x in CUES]
)
DENSE_DIM = len(DENSE_NAMES)

def _contains_any(text: str, keys):
    return 1.0 if any(k in text for k in keys) else 0.0

def extract_dense(row: dict):
    """Return a list of floats in DENSE_NAMES order. Uses only runtime-visible input."""
    rt = row.get("runtime", {}) or {}
    persona = row.get("persona", {}) or {}
    rel = row.get("relationship", {}) or {}
    user = row.get("user_utterance", "") or ""
    char = row.get("character_utterance", "") or ""
    situation = row.get("situation", "") or ""
    recent = row.get("recent_turns", []) or []
    activity = row.get("activity", "") or ""
    occ = str(rt.get("occ_dominant", "neutral") or "neutral")
    prev = str(rt.get("prev_preset", "normal_close") or "normal_close")
    humor = str(rt.get("humor_mode", "none") or "none")
    scalars = [
        float(rt.get("mood_valence", 0.0)),
        float(rt.get("mood_arousal", 0.3)),
        float(rt.get("mood_energy", 0.6)),
        float(rt.get("mood_sleepiness", 0.2)),
        float(rt.get("occ_intensity", 0.3)),
        float(rt.get("occ_secondary_intensity", 0.0)),
        float(rt.get("continuity_afterglow", 0.0)),
        float(rt.get("confidence", 0.88)),
        min(float(rt.get("silence_ms", 0) or 0), 120000.0) / 120000.0,
        min(float(rt.get("prev_repeat_count", 0) or 0), 5.0) / 5.0,
        min(float(row.get("turn_index", 0) or 0), 6.0) / 6.0,
        float(persona.get("expressiveness", 1.0)),
        float(rel.get("familiarity", 0.5)),
        float(rel.get("shared_history_valence", 0.0)),
        float(persona.get("expressiveness", 1.0)) - 1.0,
        math.log1p(len(user)) / 6.0,
        math.log1p(len(char)) / 6.0,
        math.log1p(len(situation)) / 6.0,
        1.0 if str(rel.get("shared_history_note", "") or "") else 0.0,
        1.0 if recent else 0.0,
        1.0 if user else 0.0,
        1.0 if char else 0.0,
        1.0 if float(persona.get("expressiveness", 1.0)) <= 0.78 else 0.0,
        1.0 if float(persona.get("expressiveness", 1.0)) >= 1.22 else 0.0,
    ]
    flags = [
        1.0 if rt.get("contested", False) else 0.0,
        1.0 if rt.get("topic_changed", False) else 0.0,
        1.0 if rt.get("user_distress", False) else 0.0,
        1.0 if rt.get("duplicate_evidence", False) else 0.0,
        1.0 if humor == "joke" else 0.0,
        1.0 if humor == "irony" else 0.0,
        1.0 if humor == "tsukkomi" else 0.0,
        1.0 if rt.get("humor_serious", False) else 0.0,
        1.0 if (rt.get("duplicate_evidence", False) or rt.get("topic_changed", False)) else 0.0,
    ]
    act_oh = [1.0 if activity == a else 0.0 for a in ACTIVITIES]
    occ_oh = [1.0 if occ == o else 0.0 for o in OCC]
    prev_oh = [1.0 if prev == p else 0.0 for p in PREV_PRESETS]
    # Cues are evaluated on the character utterance and on the user utterance separately.
    cue_char = [_contains_any(char, keys) for keys in CUES.values()]
    cue_user = [_contains_any(user, keys) for keys in CUES.values()]
    return scalars + flags + act_oh + occ_oh + prev_oh + cue_char + cue_user

def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    return "".join(ch for ch in text.lower() if not ch.isspace())

def fnv1a32(data: bytes) -> int:
    h = 0x811c9dc5
    for b in data:
        h ^= b
        h = (h * 0x01000193) & 0xFFFFFFFF
    return h

def ngram_counts(texts, nmin=1, nmax=3):
    counts = {}
    for text in texts:
        s = _normalize(text)
        L = len(s)
        for n in range(nmin, nmax + 1):
            if L < n:
                continue
            for i in range(L - n + 1):
                gram = s[i:i+n]
                h = fnv1a32(gram.encode("utf-8"))
                counts[h] = counts.get(h, 0) + 1
    return counts

def hashed_sparse(row: dict, dim: int, scale: float = 0.35):
    """Return dict {bucket_index: value} for current user+char+situation char n-grams.
    Values are log1p(count) * scale. Sparse buckets are deterministic (FNV-1a)."""
    texts = [row.get("user_utterance", "") or "", row.get("character_utterance", "") or "", row.get("situation", "") or ""]
    counts = ngram_counts(texts)
    out = {}
    for h, c in counts.items():
        idx = h % dim
        v = math.log1p(c) * scale
        # collisions accumulate (same as sparse scatter-add)
        out[idx] = out.get(idx, 0.0) + v
    return out

def turn_sparse(speaker: str, text: str, dim: int, scale: float = 0.35):
    counts = ngram_counts([text or ""])
    out = {}
    for h, c in counts.items():
        idx = h % dim
        v = math.log1p(c) * scale
        out[idx] = out.get(idx, 0.0) + v
    return out

if __name__ == "__main__":
    import json
    from pathlib import Path
    p = Path(__file__).resolve().parent.parent / "data" / "gold_eval_ood.jsonl"
    r = json.loads(p.read_text(encoding="utf-8").splitlines()[0])
    x = extract_dense(r)
    print("dense_dim", DENSE_DIM, len(x))
    sp = hashed_sparse(r, 1024)
    print("sparse nnz", len(sp), "sum", round(sum(sp.values()), 3))
