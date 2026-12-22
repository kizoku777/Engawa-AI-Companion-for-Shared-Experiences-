#!/usr/bin/env python3
"""Weak, deterministic heuristic labels for Stage A6 human commentary analysis.

These are research-proxy labels (not human GT): role/emotion/topic/humor cues
are computed from wording, punctuation, speaker turns and timing so that the
same code can be audited and reapplied to any split. Later LLM-judge labels are
kept separate and never presented as human ground truth.
"""
from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from difflib import SequenceMatcher

KANJI_KATAKANA = re.compile(r"[\u30a0-\u30ff\u3400-\u9fff]{2,}")
QUESTION_RE = re.compile(r"[?？]|かな[?？]?$|かね[?？]?$|だっけ[?？]?$")
LAUGH_RE = re.compile(r"(?:w{2,}|ｗ{2,}|草|(?:\(|（)?笑(?:\)|）)?|ふふ|あは|うふ|ニチャ|ウケ|くっそ)")
SURPRISE_RE = re.compile(r"^(?:え|えっ|えー|うわ|うわあ|おお|おー|まじ|マジ|うそ|嘘|やば|ヤバ|あっ|おっと|うげ|なにこれ|何これ|うわっ|おぉ|おおっ)")
TSUKKOMI_RE = re.compile(r"なんで|なにそれ|何それ|なにやって|何やって|おい|おまえ|お前|こら|そんな|いやいや|いや、|だめ|ダメ|違う|ちがう|意味わからん|意味不明|ちゃんと|急に|なんでやねん|おかしい|どうして|ふざけ|何して|なにして|うるさい|やめろ|やめ|帰れ|消えろ|おかしくない")
BOKE_RE = re.compile(r"(?:やろ|やん|やな|のはず|なわけ|じゃん|だろ)[!！?？。]*$|(?:無限|最強|神|伝説|億|万|1000|全部|絶対|宇宙|次元|チート|バグ|無法|狂気|ロマン|文明|統一|世界征服)")
EVAL_RE = re.compile(r"かわいい|可愛い|すごい|凄い|きれい|綺麗|やばい|ヤバい|面白い|おもしろい|楽しい|嬉しい|うれしい|最高|最悪|ひどい|酷い|うまい|上手|下手|好き|嫌い|こわい|怖い|強い|弱い|大きい|小さい|多い|少ない|嫌だ|いいね|いい感じ|素敵|美しい|エモい|草|笑える|すご|やべ|よき|神")
REPORT_ACTION_RE = re.compile(r"いく|行く|くる|来る|やる|する|みる|見る|とる|取る|押す|引く|動く|走る|発射|開始|スタート|ゴール|クリア|勝つ|勝った|負け|死ぬ|倒す|作る|立てる|置く|掘る|釣る|売る|買う|集める|殴る|撃つ|逃げる|入る|出る|増える|減る|上がる|下がる")
EXPLAIN_RE = re.compile(r"ている|てる|た。|だった|になる|となった|だから|ので|けど|という|みたい|らしい|っぽい|現在|今は|ここは|これが|あれが|ってこと|ということは|\d+%|\d+人|\d+個|\d+回|\d+円|日目|レベル|ステージ")
ACK_RE = re.compile(r"^(?:うん|うんうん|はい|はーい|ええ|ああ|あー|おー|おお|なるほど|たしかに|確かに|そう|そうそう|そうだね|それな|わかる|分かる|草|www+|笑|ふふ|へー|ほー|うわ|え|えっ|うんと|まあ|いや|いやいや|ないない|どうかな|ありがとう|おつ|お疲れ|お疲れ様|了解|りょ|ok|OK)[!！?？ー〜~…、。\s]*$")
PROPOSE_RE = re.compile(r"しよう|してみ|てみ|ていこう|やろう|使おう|買おう|行こう|いこう|置こう|作ろう|次は|まずは|とりあえず|試しに|を試す|してみよう|してみて|してみる")
DENY_RE = re.compile(r"でも|しかし|とはいえ|そうかな|違う|ちがう|いや|けど|けれど|うーん|んー|ないと思う|ではない|無理|無理や|できん|できない")
EMPATHY_RE = re.compile(r"わかる|分かる|たしかに|確かに|そうそう|それな|いいね|よかった|良かった|だろうね|だよね|ですよね|一緒|同じ|いいと思う|それいい")
TOPIC_MARK_RE = re.compile(r"ところで|そういえば|そう言えば|あっそういえば|とりあえず|まあ|さて|別の話|と言えば|っていうか|そういや|それより|次に|まずは")
RECALL_RE = re.compile(r"さっき|前回|前に|昔|いつか|一度|覚えて|忘れ|前の|最初の頃|最初は|昔は|昔の|あの時|この前|去年|昨日|以前")
FUTURE_LEAK_RE = re.compile(r"この後|このあと|結局|最終|最後は|ラスト|答えは|結果|実は|どうなるか|なるはずだった|だったんだ|でした|ました|さっき|前回|知ってる|見たこと|ネタバレ|オチ|次の動画|次回")
EMOTIONS = [
    ("laugh", re.compile(r"w{2,}|ｗ{2,}|草|(?:\(|（)?笑(?:\)|）)?|ふふ|あは|うふ|ウケ|面白い|おもしろい")),
    ("surprise", re.compile(r"えっ|うわ|うそ|嘘|まじ|マジ|やば|ヤバ|まじか|おお|えー|なにこれ|何これ|!！")),
    ("joy", re.compile(r"やった|うれしい|嬉しい|楽しい|好き|かわいい|可愛い|最高|よかった|良かった|ありがとう|神")),
    ("anger", re.compile(r"おい|なんで|ふざけ|うるさ|だめ|ダメ|最悪|イライラ|むかつ|許さ|殺す|こら")),
    ("sad", re.compile(r"悲しい|かなしい|残念|つらい|辛い|泣|無理|しんど|寂しい")),
]


def norm_text(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").strip()
    return re.sub(r"\s+", " ", s)


KANA_VOWEL_FIX = re.compile(r"(?<=[\u3040-\u30ff])一(?=[\u3040-\u30ff])")


def repair_japanese_ocr(s: str) -> str:
    """Conservative post-OCR normalization (kana long-vowel mark and common splittings)."""
    t = norm_text(s)
    t = KANA_VOWEL_FIX.sub("ー", t)
    t = t.replace("ましよう", "ましょう").replace("でしよう", "でしょう")
    t = re.sub(r"\s+([。、！？])", r"\1", t)
    return t.strip()


def compact(s: str) -> str:
    return re.sub(r"\s+", "", norm_text(s)).lower()


def similarity(a: str, b: str) -> float:
    a, b = compact(a), compact(b)
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def char_overlap(a: str, b: str) -> float:
    a, b = compact(a), compact(b)
    if len(a) < 2 or len(b) < 2:
        return 0.0
    ba = {a[i:i + 2] for i in range(len(a) - 1)}
    bb = {b[i:i + 2] for i in range(len(b) - 1)}
    if not ba or not bb:
        return 0.0
    return len(ba & bb) / max(1, min(len(ba), len(bb)))


def classify_role(text: str, prev_text: str | None, prev_role: str | None,
                  same_speaker: bool, gap_ms: int | None) -> tuple[str, list[str]]:
    t = norm_text(text)
    if not t:
        return "沈黙", []
    cues: list[str] = []
    L = len(compact(t))
    if ACK_RE.match(t) and L <= 8:
        cues.append("ack")
        if LAUGH_RE.search(t):
            return "相槌", cues + ["laugh"]
        if SURPRISE_RE.match(t):
            return "驚き", cues + ["surprise"]
        return "相槌", cues
    if LAUGH_RE.search(t):
        cues.append("laugh")
    if SURPRISE_RE.match(t) and L <= 18:
        cues.append("surprise")
    if QUESTION_RE.search(t):
        cues.append("question")
    if DENY_RE.search(t):
        cues.append("deny")
    if EMPATHY_RE.search(t):
        cues.append("empathy")
    if PROPOSE_RE.search(t):
        cues.append("propose")
    if RECALL_RE.search(t):
        cues.append("recall")
    if TOPIC_MARK_RE.search(t):
        cues.append("topic_marker")
    if TSUKKOMI_RE.search(t):
        cues.append("tsukkomi")
    if BOKE_RE.search(t):
        cues.append("boke")
    if EVAL_RE.search(t):
        cues.append("eval")
    if REPORT_ACTION_RE.search(t):
        cues.append("action")
    if EXPLAIN_RE.search(t):
        cues.append("explain")

    if "tsukkomi" in cues or ("question" in cues and prev_text and not same_speaker and L <= 24 and re.search(r"なに|なんで|どう|意味|おい|そんな", t)):
        if prev_role in ("ボケ",) and (LAUGH_RE.search(t) or SURPRISE_RE.match(t) or L <= 8):
            return "冗談への返答", cues
        return "ツッコミ", cues
    if prev_role == "ボケ" and not same_speaker and (LAUGH_RE.search(t) or "empathy" in cues or "ack" in cues or L <= 14):
        return "冗談への返答", cues
    if "surprise" in cues and L <= 16:
        return "驚き", cues
    if "propose" in cues:
        return "提案", cues
    if "recall" in cues:
        return "回想", cues
    if "topic_marker" in cues and not same_speaker:
        return "話題転換", cues
    if "deny" in cues and L <= 28:
        if prev_role in ("提案", "状況説明", "ツッコミ") or "question" in cues:
            return "反論", cues
    if "empathy" in cues and L <= 20:
        return "共感", cues
    if "boke" in cues and not same_speaker:
        return "ボケ", cues
    if "eval" in cues and "action" not in cues:
        return "感想", cues
    if "explain" in cues:
        if prev_text and gap_ms is not None and gap_ms > 900 and char_overlap(t, prev_text) < 0.12 and L > 10:
            return "話題転換", cues
        return "状況説明", cues
    if "action" in cues and L <= 32 and "question" not in cues:
        return "実況", cues
    if "question" in cues:
        return "提案" if "propose" in cues else "状況説明", cues
    return "状況説明", cues


def classify_emotion(text: str) -> tuple[str, list[str]]:
    t = norm_text(text)
    for name, rx in EMOTIONS:
        if rx.search(t):
            return name, [name]
    return "neutral", []


def is_topic_shift(text: str, prev_text: str | None, gap_ms: int | None, role: str) -> tuple[bool, float]:
    if not prev_text:
        return False, 0.0
    ov = char_overlap(text, prev_text)
    marker = bool(TOPIC_MARK_RE.search(text))
    shift = marker or (ov < 0.06 and len(compact(text)) >= 10 and (gap_ms is None or gap_ms >= 1800) and role in ("状況説明", "話題転換", "回想")) or role == "話題転換"
    if role == "話題転換" or marker:
        shift = True
    return bool(shift), round(ov, 4)


def extract_terms(text: str) -> list[str]:
    t = unicodedata.normalize("NFKC", text or "")
    return list(dict.fromkeys(m.group(0) for m in KANJI_KATAKANA.finditer(t)))


def term_overlap(text: str, screen_text: str) -> tuple[int, float, list[str]]:
    a = set(extract_terms(text))
    b = set(extract_terms(screen_text or ""))
    if not a or not b:
        return 0, 0.0, []
    shared = sorted(a & b, key=lambda x: (-len(x), x))
    # also count substring containment for long terms (e.g. 猫様 in 猫様の力)
    if not shared:
        for x in a:
            if len(x) >= 2 and any(x in y or y in x for y in b if len(y) >= 2):
                shared.append(x)
    return len(shared), round(len(shared) / max(1, len(a)), 4), shared[:8]


def future_leak_cues(text: str) -> list[str]:
    return list(dict.fromkeys(FUTURE_LEAK_RE.findall(text or "")))


def boke_tsukkomi_stats(rows: list[dict]) -> dict:
    roles = Counter(r.get("role") for r in rows)
    pairs = 0
    boke = 0
    boke_tsukkomi = 0
    laugh_after = 0
    for prev, cur in zip(rows, rows[1:]):
        if cur.get("video_id") != prev.get("video_id"):
            continue
        gap = cur.get("gap_before_ms")
        if gap is not None and gap > 6000:
            continue
        if prev.get("speaker") == cur.get("speaker"):
            continue
        pairs += 1
        if prev.get("role") == "ボケ":
            boke += 1
            if cur.get("role") == "ツッコミ":
                boke_tsukkomi += 1
            if "laugh" in (cur.get("emotion_cues") or []) or cur.get("role") in ("冗談への返答", "驚き"):
                laugh_after += 1
    return {
        "roles": dict(roles),
        "speaker_switch_pairs": pairs,
        "boke_pairs": boke,
        "boke_tsukkomi_rate": round(boke_tsukkomi / max(1, boke), 4),
        "boke_laugh_or_reaction_rate": round(laugh_after / max(1, boke), 4),
    }
