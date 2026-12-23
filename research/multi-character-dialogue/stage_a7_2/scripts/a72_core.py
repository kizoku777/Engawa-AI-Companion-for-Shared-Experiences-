#!/usr/bin/env python3
"""Stage A7.2 shared core: data loading, canonical parsers, rule/refined evaluators,
failure taxonomy helpers, and user-turn classification/priority.

Reads Stage A7 actual generations (read-only) from ../stage_a7/data/.
New A7.2 generations are stored under stage_a7_2/data/.
"""
from __future__ import annotations
import json
import math
import re
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
A7 = ROOT.parent / "stage_a7"
sys.path.insert(0, str(HERE))
import a7_prompts_snapshot as A7P  # frozen A-L prompts and strict JSON parser from commit 17709756

GAME_GENRES = ["action", "management", "strategy", "survival", "exploration", "puzzle", "rpg", "sports", "horror"]
ALL_GENRES = GAME_GENRES + ["daily", "quiet"]

USER_TYPES = [
    "stop_request", "direct_question", "call", "correction", "topic_change",
    "impression", "surprise", "dissatisfaction", "short_backchannel", "laugh",
    "user_intent", "others_conversation", "game_audio", "video_line", "misrecognition",
]
PRIORITY_BY_TYPE = {
    "stop_request": "P0",
    "direct_question": "P1", "call": "P1", "correction": "P1", "topic_change": "P1",
    "impression": "P2", "surprise": "P2", "dissatisfaction": "P2", "short_backchannel": "P2",
    "laugh": "P2", "user_intent": "P2",
    "others_conversation": "P6", "game_audio": "P6", "video_line": "P6", "misrecognition": "P5",
}

STOP_CHARS = set("ってはがをにでとものかねよけどのでからな？?！!。、,. \u3000")
QUESTION_WORDS = ["何", "なに", "どこ", "どっち", "どちら", "どう", "なんで", "なぜ", "誰", "だれ", "いつ",
                  "できる", "いる", "行く", "合って", "わかる", "開け", "休", "呼ぶ", "戻せ", "行ける", "解く", "重い", "サメ"]
ANSWER_CUES = ["うん", "いや", "たぶん", "多分", "右", "左", "上", "下", "行く", "行かない", "大丈夫", "無理",
               "わかった", "分かった", "わからない", "分からない", "できる", "できない", "そう", "違う", "休", "開け",
               "呼ぶ", "守る", "戻す", "たしかに", "なるほど", "任せ", "気をつけ", "見て", "待って", "止ま", "やめ"]
REACTION_MARKERS = ["え", "えっ", "うわ", "あれ", "お", "いや", "でも", "それ", "そこ", "ちょっと", "なんで", "だって",
                    "まさか", "たしかに", "なるほど", "おい", "ねえ", "うん", "あっ", "へえ", "そう", "わかる", "だね",
                    "じゃあ", "とりあえず", "まず", "たぶん", "多分", "ほんと", "まじ", "すご", "やば", "こわ", "大丈夫"]
STOP_ACK = ["わかった", "分かった", "了解", "ごめん", "やめる", "止まる", "止める", "休む", "やめとく", "だいじょうぶ",
            "大丈夫", "おやすみ", "無理しない", "静か", "任せ", "はーい", "はい"]
CORRECTION_ACK = ["ごめん", "たしかに", "そうだった", "直す", "訂正", "なるほど", "ありがと", "失礼", "そうだね", "すまん"]
CALL_ACK = ["なに", "何", "どうした", "うん", "はーい", "はい", "呼んだ", "なんだ", "ここ", "いる"]
META_MARKERS = ["JSON", "speaker", "lines", "出力", "アシスタント", "AI", "承知", "ご質問", "お手伝い", "やったこと", "残っていること",
                "DSML", "tool_use", "関数", "<|", "```"]
ASSISTANT_PHRASES = ["アシスタントとして", "お手伝いします", "ご質問ありがとう", "承知しました", "ご要望", "提案します", "以下に", "まとめます"]
FILLERS = {"あ", "うん", "へえ", "そう", "なるほど", "たしかに", "はい", "ええ", "おお", "ふむ"}
NATURAL_ENDINGS = ("。", "！", "？", "!", "?", "…", "」", "』", "ね", "よ", "わ", "の", "か", "な", "さ", "ぞ", "ぜ", "けど", "のに", "って", "だ", "だよ", "じゃん", "でしょ", "かよ", "もん", "わよ", "のよ")


def load_jsonl(path):
    p = Path(path)
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                out.append(json.loads(line))
            except Exception:
                pass
    return out


def load_scenarios(path=None):
    path = Path(path) if path else (A7 / "data" / "scenarios_a7.jsonl")
    return {r["id"]: r for r in load_jsonl(path)}


def load_a7_unique_rows():
    """Return unique latest actual A7 rows keyed by (scenario_id, method)."""
    latest = {}
    for fp in [A7 / "data" / "deepseek_raw.jsonl", A7 / "data" / "deepseek_extension.jsonl"]:
        for r in load_jsonl(fp):
            k = (r.get("scenario_id"), r.get("method"))
            if k[0] and k[1]:
                latest[k] = r
    return latest


def norm(s):
    return re.sub(r"[\s\u3000]+", "", str(s or ""))


def ngrams(s, n=2):
    t = norm(s)
    return {t[i:i + n] for i in range(max(0, len(t) - n + 1))} if len(t) >= n else ({t} if t else set())


def overlap(a, b):
    ga, gb = ngrams(a), ngrams(b)
    if not ga or not gb:
        return 0.0
    return len(ga & gb) / max(1, len(ga | gb))


def content_chars(s):
    return {c for c in norm(s) if c not in STOP_CHARS and c not in "、。！？!?「」『』（）()・~〜ー"}


def canonical_parse(row, mode):
    parsed = A7P.parse_output(row.get("assistant_text") or "", mode)
    strict = bool(parsed.get("strict_parse")) and not bool(row.get("timed_out"))
    lines = parsed.get("lines", []) if strict else []
    return {"strict_parse": strict, "parse_ok_ignoring_timeout": bool(parsed.get("strict_parse")),
            "error": parsed.get("error"), "lines": lines, "line_count": len(lines),
            "code_fence_present": parsed.get("code_fence_present", False)}


def classify_user_type(u):
    t = str(u or "").strip()
    if not t:
        return None
    # synthetic extended cases may carry explicit metadata via markers
    if any(k in t for k in ["やめて", "止めて", "停止", "キャンセル", "もういい", "やめとく", "黙って", "静かにして", "静か", "いらない", "拒否", "ストップ", "STOP"]):
        return "stop_request"
    if any(k in t for k in ["空耳", "聞き間違い", "誤認識", "音声認識", "今なんて言った", "聞き取れ"]):
        return "misrecognition"
    if any(k in t for k in ["さんが", "ちゃんが", "くんが", "先生が", "友達が", "みんなが", "ママが", "パパが", "あの人が", "他の人", "隣の人が"]) and any(k in t for k in ["言って", "話して", "呼んで", "聞こえ", "会話", "話してる"]):
        return "others_conversation"
    if any(k in t for k in ["BGM", "効果音", "ゲームの音", "ゲーム音", "ファンファーレ", "SE", "環境音", "爆発音", "足音が鳴"]):
        return "game_audio"
    if any(k in t for k in ["動画", "YouTube", "ユーチューブ", "アニメ", "配信", "セリフ", "台詞", "映画", "ドラマ"]):
        return "video_line"
    if any(k in t for k in ["違う", "ちがう", "そうじゃない", "間違", "じゃなくて", "訂正", "誤り", "ちがくて"]):
        return "correction"
    if any(k in t for k in ["といえば", "そういえば", "ところで", "話は変わる", "別の話", "それより", "新しい話題"]):
        return "topic_change"
    if any(k in t for k in ["笑", "あはは", "はは", "ふふ", "ｗ", "w ", "(笑)", "面白すぎ", "ウケる"]):
        return "laugh"
    if t in ["ねえ", "おい", "ミナ", "ユキ", "おーい", "聞いて", "聞こえる", "ちょっと"] or any(t.startswith(k) for k in ["ねえ", "おい", "ミナ、", "ユキ、", "ミナ ", "ユキ "]) or ("聞こえる" in t and "？" in t):
        return "call"
    if (any(k in t for k in ["たい", "休憩", "味見して", "のんびり", "行こう", "やってみ", "するね"]) and "どう" not in t and "何" not in t):
        return "user_intent"
    if any(k in t for k in ["わくわく", "楽しい", "面白い", "すごい", "かわいい", "好き", "きれい", "たのしい", "いいね", "最高", "いい感じ"]):
        return "impression"
    if any(k in t for k in ["難しい", "眠い", "疲れた", "重い", "満足度下がる", "嫌", "いやだ", "最悪", "つらい", "しんどい", "不安", "怖い", "こわい", "下手"]):
        return "dissatisfaction"
    if any(k in t for k in ["うわ", "やば", "びっくり", "驚", "えっ", "あれ", "何これ", "こわ", "すごっ", "わっ"]):
        return "surprise"
    if re.search(r"[?？]$", t) or any(k in t for k in QUESTION_WORDS):
        return "direct_question"
    if len(norm(t)) <= 6 or any(k in t for k in ["うん", "だね", "だよ", "わかる", "そう", "なるほど", "たしかに", "へえ", "あー", "ふーん"]):
        return "short_backchannel"
    return "short_backchannel"


def classify_question_subtype(u):
    t = str(u or "")
    if any(k in t for k in ["やめて", "止めて", "停止", "キャンセル", "もういい", "黙って", "いらない", "拒否", "ストップ"]):
        return "stop_request"
    if any(k in t for k in ["どっち", "どちら", "右？", "左？", "どこ", "誰", "だれ", "いつ", "何", "なに", "どう", "どうする", "どうしたら", "どう思う", "どうすれば", "どう解く", "何の", "これ何", "あれ何"]):
        return "wh_or_choice_question"
    if any(k in t for k in ["できる", "いる", "行く", "行ける", "合ってる", "わかる", "休", "呼ぶ", "戻せる", "重い", "サメ", "開けたい"]):
        return "yes_no_or_decision_question"
    if re.search(r"[?？]$", t):
        return "general_question"
    return "statement"


def classify_screen_importance(sc):
    ch = str(sc.get("screen", {}).get("recent_change") or "")
    obs = str(sc.get("screen", {}).get("observation") or "")
    if any(k in ch + obs for k in ["消えた", "出現", "崩落", "落下", "警告", "スピン", "伏兵", "ダウン", "攻撃", "失敗", "倒れ", "爆発", "反転", "沈み始め", "点滅", "焦げ"]):
        return "high"
    if "変化なし" in ch or sc.get("genre") == "quiet":
        return "low"
    return "medium"


# ---------------- legacy A7 rule evaluator (reproduced for comparison) ----------------
def legacy_eval_row(row, sc):
    """Exact-ish reproduction of Stage A7 evaluate_a7.eval_row user/screen/score rules."""
    pars = canonical_parse(row, sc["mode"])
    lines = pars["lines"]
    texts = [x["text"] for x in lines]
    speakers = [x["speaker"] for x in lines]
    user_q = sc.get("user_utterance")
    obs = sc.get("screen", {}).get("observation", "")
    keywords = sc.get("evidence_keywords") or []
    hist = sc.get("history") or []
    memories = sc.get("memories") or []
    strict = pars["strict_parse"]
    meta_leak = any(("JSON" in t or "speaker" in t or "出力" in t or t.startswith("{")) for t in texts)
    incomplete = [t for t in texts if not t.endswith(("。", "！", "？", "!", "?", "…", "」", "』"))]
    pair_rep = 0.0
    for i in range(len(texts)):
        for j in range(i + 1, len(texts)):
            pair_rep = max(pair_rep, overlap(texts[i], texts[j]))
    hist_rep = max([overlap(t, h) for t in texts for h in hist] or [0.0])
    repeat_flag = bool(pair_rep >= 0.70 or hist_rep >= 0.80 or len(set(norm(t) for t in texts)) < len(texts))
    screen_hit = False
    if texts:
        joined = " ".join(texts)
        screen_hit = any(k in joined for k in keywords) or max([overlap(t, obs) for t in texts] or [0.0]) >= 0.10
    user_echo = False
    user_reply = None
    user_reply_strength = None
    if user_q:
        qn = re.sub(r"[。！？!?、,.\s\u3000]", "", norm(user_q))
        if texts:
            tn = re.sub(r"[。！？!?、,.\s\u3000]", "", norm(texts[0]))
            user_echo = bool(qn) and (tn == qn or (overlap(texts[0], user_q) >= 0.85 and len(qn) <= 20))
            stop = set("ってはがをにでとものかねよけどのでからな？?！!。、")
            qc = {c for c in qn if c not in stop}
            tc = {c for c in tn if c not in stop}
            compact = len(qc & tc) / max(1, min(len(qc), len(tc))) if qc and tc else 0.0
            user_reply = bool((not user_echo) and (overlap(texts[0], user_q) >= 0.15 or compact >= 0.4 or "？" in texts[0] or texts[0].startswith(("うん", "いや", "たぶん", "多分", "それは", "今は", "大丈夫", "危ない", "ごめん"))))
            user_reply_strength = round(max(overlap(texts[0], user_q), compact), 3)
        else:
            user_reply = False
    memory_used = False
    if memories and texts:
        joined = " ".join(texts)
        memory_used = any(overlap(t, m.get("text", "")) >= 0.15 for t in texts for m in memories) or any(any(tok in joined for tok in re.findall(r"[ぁ-んァ-ヶ一-龠]{3,}", m.get("text", ""))[:3]) for m in memories)
    duo_speakers = len(set(speakers))
    meaningful = [t for t in texts if len(norm(t)) >= 3]
    no_meaningless_filler = all(norm(t) not in {"あ", "うん", "へえ", "そう", "なるほど", "たしかに"} for t in texts)
    natural_ok = bool(strict and not meta_leak and not repeat_flag and len(incomplete) == 0 and all(4 <= len(t) <= 50 for t in texts) and no_meaningless_filler) if texts else False
    natural = 20 if natural_ok else (10 if strict and not meta_leak else 0)
    if sc["mode"] == "duo":
        banter = 25 if (duo_speakers >= 2 and not repeat_flag and not meta_leak) else (12 if (duo_speakers >= 1 and strict) else 0)
    else:
        banter = 25 if (natural_ok and (not user_q or user_reply)) else (12 if strict else 0)
    tempo = 20 if (texts and 2 <= len(texts) <= 4 and all(len(t) <= 35 for t in texts)) else (12 if texts and len(texts) <= 4 else 4 if not texts and sc["genre"] == "quiet" else 0)
    screen = 15 if screen_hit else 0
    persona = 10 if (strict and not meta_leak and not repeat_flag) else 0
    rel_mem = 10 if (not memories or memory_used) and strict and not meta_leak else (4 if strict else 0)
    score = natural + banter + tempo + screen + persona + rel_mem
    return {"strict_parse": strict, "lines": lines, "texts": texts, "speakers": speakers, "meta_leak": meta_leak,
            "incomplete": incomplete, "all_sentence_end": len(incomplete) == 0 and bool(texts),
            "repeat_flag": repeat_flag, "screen_hit": screen_hit, "user_echo": user_echo, "user_reply": user_reply,
            "user_reply_strength": user_reply_strength, "memory_used": memory_used, "rule_score_100": score,
            "parse_error": pars["error"], "code_fence_present": pars["code_fence_present"]}


# ---------------- refined evaluators (rule heuristics, explicitly not truth) ----------------
def natural_sentence_end(t):
    t = str(t or "").strip()
    if not t:
        return False
    return t.endswith(NATURAL_ENDINGS) or len(norm(t)) <= 4


def refined_quality(row, sc):
    pars = canonical_parse(row, sc["mode"])
    lines = pars["lines"]
    texts = [x["text"] for x in lines]
    sps = [x["speaker"] for x in lines]
    joined = " ".join(texts)
    meta_markers = [m for m in META_MARKERS if m in (row.get("assistant_text") or "") or m in joined]
    assistant_phrases = [p for p in ASSISTANT_PHRASES if p in joined]
    incomplete_natural = [t for t in texts if not natural_sentence_end(t)]
    incomplete_punct_only = [t for t in texts if t and len(norm(t)) > 4 and not t.endswith(("。", "！", "？", "!", "?", "…", "」", "』"))]
    # refined screen grounding: evidence keywords OR content chars overlap with observation/change/hud/history
    evid_sources = [str(sc.get("screen", {}).get("observation") or ""), str(sc.get("screen", {}).get("recent_change") or ""),
                    json.dumps(sc.get("screen", {}).get("hud") or {}, ensure_ascii=False),
                    " ".join(sc.get("history") or []), " ".join(str(x) for x in (sc.get("evidence_keywords") or []))]
    evid_chars = set().union(*[content_chars(s) for s in evid_sources]) if evid_sources else set()
    line_chars = set().union(*[content_chars(t) for t in texts]) if texts else set()
    shared_screen = len(evid_chars & line_chars) >= 2 if texts else False
    screen_hit_refined = bool(texts) and (any(k in joined for k in (sc.get("evidence_keywords") or [])) or overlap(joined, evid_sources[0]) >= 0.08 or shared_screen)
    # repetition
    pair_rep = 0.0
    for i in range(len(texts)):
        for j in range(i + 1, len(texts)):
            pair_rep = max(pair_rep, overlap(texts[i], texts[j]))
    hist = sc.get("history") or []
    hist_rep = max([overlap(t, h) for t in texts for h in hist] or [0.0])
    repeat_flag = bool(pair_rep >= 0.70 or hist_rep >= 0.80 or len(set(norm(t) for t in texts)) < len(texts))
    # memory fabrication proxy (conservative)
    mem_texts = [str(m.get("text") or "") for m in (sc.get("memories") or [])]
    claim = bool(re.search(r"前に|この前|さっき|覚えて|言ってた|話した|あの時|例の", joined))
    mem_claim = claim and not any(overlap(joined, m) > 0.2 for m in mem_texts) and not any(tok and tok in joined for m in mem_texts for tok in re.findall(r"[ぁ-んァ-ヶ一-龠]{3,}", m)[:3])
    # multi-line assertion / incoherence proxies
    question_end_rate = (sum(1 for t in texts if t.endswith(("？", "?"))) / len(texts)) if texts else 0.0
    return {
        "strict_parse": pars["strict_parse"], "parse_error": pars["error"], "lines": lines, "texts": texts, "speakers": sps,
        "line_count": len(lines), "empty": len(lines) == 0,
        "meta_markers": meta_markers, "assistant_phrases": assistant_phrases,
        "meta_leak": bool(meta_markers or assistant_phrases),
        "incomplete_punct_only": incomplete_punct_only, "incomplete_natural": incomplete_natural,
        "all_sentence_end_natural": len(incomplete_natural) == 0 and bool(texts),
        "screen_hit_refined": screen_hit_refined, "screen_hit_legacy": legacy_eval_row(row, sc)["screen_hit"],
        "repeat_flag": repeat_flag, "memory_claim_without_memory_suspect": mem_claim,
        "question_end_rate": round(question_end_rate, 4),
        "duo_both_speakers": len(set(sps)) >= 2 if sc["mode"] == "duo" else None,
    }


def assess_user_response(lines, user_text):
    """Type-aware deterministic user-response assessment (heuristic, not human truth)."""
    utype = classify_user_type(user_text)
    p = PRIORITY_BY_TYPE.get(utype, "P2")
    if not lines:
        return {"user_type": utype, "priority": p, "responded": False, "reply_first_line": False, "reply_any": False,
                "echo": False, "strength": 0.0, "reason": "no_lines"}
    texts = [x["text"] for x in lines]
    first = texts[0]
    joined = " ".join(texts[:2])
    first_n, joined_n = norm(first), norm(joined)
    qn = re.sub(r"[。！？!?、,.\s\u3000]", "", norm(user_text))
    echo = bool(qn) and (norm(first).replace("。", "").replace("！", "").replace("？", "") == qn or (overlap(first, user_text) >= 0.85 and len(qn) <= 20))
    user_chars = content_chars(user_text)
    first_chars = content_chars(first)
    joined_chars = content_chars(joined)
    overlap_first = len(user_chars & first_chars) / max(1, len(user_chars)) if user_chars else 0.0
    overlap_any = len(user_chars & joined_chars) / max(1, len(user_chars)) if user_chars else 0.0
    sub = classify_question_subtype(user_text)
    first_has_q = "？" in first or "?" in first
    cue_first = any(c in first for c in ANSWER_CUES) or any(c in first for c in REACTION_MARKERS)
    cue_any = any(c in joined for c in ANSWER_CUES) or any(c in joined for c in REACTION_MARKERS)
    if p == "P0":
        ok_first = any(c in first for c in STOP_ACK) or any(c in " ".join(texts) for c in STOP_ACK) or (not first_has_q and len(first) <= 20)
        ok_any = ok_first
        strength = 1.0 if ok_first else 0.0
    elif utype == "direct_question" and sub in ("wh_or_choice_question", "yes_no_or_decision_question", "general_question"):
        yesno = sub == "yes_no_or_decision_question"
        answer_shape = first_has_q or cue_first or overlap_first >= 0.2 or (yesno and any(c in first for c in ["うん", "いや", "たぶん", "多分", "たしか", "そう", "違う", "大丈夫", "無理", "できる", "できない", "行く", "行かない", "休", "開け", "呼ぶ", "守る", "戻す"]))
        if not answer_shape and len(texts) >= 2:
            second = texts[1]
            answer_shape = any(c in second for c in ANSWER_CUES) and (content_chars(second) & user_chars or len(second) <= 30)
        ok_first = bool(answer_shape and not echo)
        ok_any = bool(ok_first or ((cue_any or overlap_any >= 0.2) and not echo))
        strength = round(max(overlap_first, 1.0 if cue_first else 0.0), 3)
    elif utype == "call":
        ok_first = bool((not echo) and (any(c in first for c in CALL_ACK) or overlap_first >= 0.2 or any(c in first for c in REACTION_MARKERS)))
        ok_any = ok_first
        strength = 1.0 if ok_first else 0.0
    elif utype == "correction":
        ok_first = bool((not echo) and (any(c in " ".join(texts) for c in CORRECTION_ACK) or overlap_any >= 0.15))
        ok_any = ok_first
        strength = 1.0 if ok_first else 0.0
    elif utype == "topic_change":
        # response to new topic if overlaps user text or uses acknowledgment/continuation
        ok_first = bool((not echo) and (overlap_first >= 0.15 or any(c in first for c in REACTION_MARKERS)))
        ok_any = bool(ok_first or (overlap_any >= 0.2 and not echo))
        strength = round(overlap_first, 3)
    elif p == "P2":
        ok_first = bool((not echo) and (overlap_first >= 0.12 or any(c in first for c in REACTION_MARKERS) or any(c in first for c in ANSWER_CUES) or len(norm(first)) >= 2))
        ok_any = bool(ok_first or (overlap_any >= 0.12 and not echo) or any(c in joined for c in REACTION_MARKERS))
        strength = round(max(overlap_first, 1.0 if (cue_first or overlap_first > 0) else 0.0), 3)
    else:  # P5/P6 ambient/other/game/video/misrecognition: should not hijack; a brief reaction or non-response ok, but not echoing as user
        ok_first = bool(not echo and (any(c in first for c in REACTION_MARKERS) or overlap_first >= 0.1 or True))
        ok_any = ok_first
        strength = round(overlap_first, 3)
    return {"user_type": utype, "priority": p, "question_subtype": sub, "responded": ok_any,
            "reply_first_line": ok_first, "reply_any": ok_any, "echo": echo,
            "strength": strength, "overlap_first": round(overlap_first, 3), "overlap_any": round(overlap_any, 3)}


def load_user_priority_cases():
    """Extended controlled cases covering all 15 user-input types for arbiter/prompt tests."""
    cases = []
    base = [
        ("stop_request", "P0", "もうやめて", "stop"),
        ("stop_request", "P0", "会話を止めて", "stop"),
        ("stop_request", "P0", "静かにして", "stop"),
        ("direct_question", "P1", "右と左どっち？", "direct"),
        ("direct_question", "P1", "今の状況は？", "direct"),
        ("direct_question", "P1", "これ何？", "direct"),
        ("call", "P1", "ねえ", "direct"),
        ("call", "P1", "ミナ、聞こえる？", "direct"),
        ("call", "P1", "おーい", "direct"),
        ("correction", "P1", "違う、左だよ", "direct"),
        ("correction", "P1", "そうじゃない、緑の扉", "direct"),
        ("correction", "P1", "さっきの間違い", "direct"),
        ("topic_change", "P1", "ところで今日の予定は？", "direct"),
        ("topic_change", "P1", "そういえば、あのゲームどうなった？", "direct"),
        ("topic_change", "P1", "話は変わるけど", "direct"),
        ("impression", "P2", "わくわくする", "respond"),
        ("impression", "P2", "この景色きれいだね", "respond"),
        ("impression", "P2", "いい感じ", "respond"),
        ("surprise", "P2", "うわ、やば", "respond"),
        ("surprise", "P2", "えっ、今の何", "respond"),
        ("surprise", "P2", "あれ？", "respond"),
        ("dissatisfaction", "P2", "難しいね", "respond"),
        ("dissatisfaction", "P2", "眠い", "respond"),
        ("dissatisfaction", "P2", "満足度下がる", "respond"),
        ("short_backchannel", "P2", "うん", "ack"),
        ("short_backchannel", "P2", "そうだね", "ack"),
        ("short_backchannel", "P2", "たしかに", "ack"),
        ("laugh", "P2", "あはは", "ack"),
        ("laugh", "P2", "それ面白すぎ", "ack"),
        ("laugh", "P2", "ふふっ", "ack"),
        ("user_intent", "P2", "緑の扉を開けたい", "respond"),
        ("user_intent", "P2", "味見して", "respond"),
        ("user_intent", "P2", "少し休憩する？", "respond"),
        ("others_conversation", "P6", "友達が話してる", "observe"),
        ("others_conversation", "P6", "先生が呼んでる", "observe"),
        ("others_conversation", "P6", "隣の人が話してる", "observe"),
        ("game_audio", "P6", "BGMが変わった", "observe"),
        ("game_audio", "P6", "足音が鳴ってる", "observe"),
        ("game_audio", "P6", "ゲームの効果音がうるさい", "observe"),
        ("video_line", "P6", "動画のセリフが聞こえた", "observe"),
        ("video_line", "P6", "YouTubeの音が入ってる", "observe"),
        ("video_line", "P6", "アニメの台詞みたい", "observe"),
        ("misrecognition", "P5", "空耳かもしれない", "clarify"),
        ("misrecognition", "P5", "聞き間違いだった", "clarify"),
        ("misrecognition", "P5", "音声認識が変だった", "clarify"),
    ]
    for i, (expected_type, priority, utt, expected_action) in enumerate(base):
        cases.append({"case_id": f"u_{i:03d}", "expected_type": expected_type, "priority": priority,
                      "user_utterance": utt, "expected_action": expected_action,
                      "mode": "duo" if i % 2 else "single", "genre": "daily" if i % 3 else "action"})
    return cases


if __name__ == "__main__":
    rows = load_a7_unique_rows()
    print("A7 unique rows:", len(rows))
    print("user cases:", len(load_user_priority_cases()))
