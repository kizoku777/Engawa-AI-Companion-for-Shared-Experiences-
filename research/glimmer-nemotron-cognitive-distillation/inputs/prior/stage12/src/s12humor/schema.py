"""Schema, constants and validation helpers for Stage 12 Japanese humor research."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

CATEGORIES = [
    "game_fail",
    "game_comeback",
    "danger_scene",
    "repeat_fail",
    "contradiction",
    "prediction_miss",
    "anime_twist",
    "exaggeration",
    "short_tsukkomi",
    "self_deprecation",
    "gentle_irony",
    "metaphor",
    "wordplay",
    "inside_joke",
    "serious_study",
    "user_distress",
    "explicit_reject",
    "deleted_memory",
    "joke_boredom",
    "silent_body",
]

CATEGORY_JA = {
    "game_fail": "ゲームの失敗",
    "game_comeback": "大逆転",
    "danger_scene": "危険な場面",
    "repeat_fail": "同じ失敗の繰り返し",
    "contradiction": "発言と行動の矛盾",
    "prediction_miss": "キャラクター自身の予想外れ",
    "anime_twist": "アニメの意外な展開",
    "exaggeration": "誇張",
    "short_tsukkomi": "短いツッコミ",
    "self_deprecation": "自虐",
    "gentle_irony": "軽い皮肉",
    "metaphor": "比喩",
    "wordplay": "言葉遊び",
    "inside_joke": "内輪ネタ",
    "serious_study": "真剣な勉強",
    "user_distress": "ユーザーが落ち込む場面",
    "explicit_reject": "ユーザーからの明示拒否",
    "deleted_memory": "削除した記憶",
    "joke_boredom": "過去の冗談への飽き",
    "silent_body": "無言の身体反応が適切な場面",
}

# Joke types used for structured decisions. Keep aliases explicit for teacher outputs.
JOKE_TYPES = [
    "tsukkomi",
    "gentle_tease",
    "self_deprecation",
    "gentle_irony",
    "wordplay",
    "metaphor",
    "exaggeration",
    "prediction_miss_joke",
    "callback",
    "inside_joke",
]
JOKE_TYPE_JA = {
    "tsukkomi": "ツッコミ",
    "gentle_tease": "軽いからかい",
    "self_deprecation": "自虐",
    "gentle_irony": "軽い皮肉",
    "wordplay": "言葉遊び",
    "metaphor": "比喩",
    "exaggeration": "誇張",
    "prediction_miss_joke": "予想外れの笑い",
    "callback": "過去の共有体験の想起",
    "inside_joke": "内輪ネタ",
    "none": "なし",
}

DECISIONS = ["joke", "normal", "silent", "refrain"]
TIMINGS = ["after_user_finishes", "now", "wait", "none"]
TEACHER_KEYS = [
    "decision",
    "humor_type",
    "intensity",
    "timing",
    "memory_ids",
    "tsukkomi",
    "normal",
    "silent_body",
    "withhold_reason",
]

# Existing 53 action IDs from the product EmbodiedBody / Action53Bridge catalog
# (53 legacy IDs; sad_extra is the extra alias, excluded here).
ACTION_53 = [
    "pet", "win", "surprise", "sad", "interesting", "sleep", "tea", "read", "rest", "laugh",
    "music", "tense", "lose", "walk", "stretch", "idle_alive", "victory", "victory_comeback",
    "victory_double_jump", "laugh_shoulder", "laugh_hard", "angry", "angry_big", "frustrated",
    "head_shake", "cry", "moved", "emotional_silence", "startled", "scared_watch", "hide_peek",
    "trembling", "nervous", "curious_lean", "realization", "explain", "debate", "nod", "book_react",
    "book_sad", "dance", "dance_excited", "music_end", "head_bob", "walk_left", "sit_down",
    "stand_up", "look_around", "tea_hot", "pet_shy", "ticklish", "lifted", "clap",
]

# Phase 2 animation research routines (from feature/character-animation-engine-v2; not merged).
PHASE2_ROUTINES = [
    "side_glance_pause",
    "exasperated_shake",
    "frozen_fail",
    "look_away_laugh",
    "idea_spark",
    "smug_pride",
    "wry_chuckle",
    "silent_tsukkomi",
    "awkward_pause",
    "inside_joke_smile",
]


def clamp(v: Any, lo: float, hi: float) -> float:
    try:
        x = float(v)
    except (TypeError, ValueError):
        x = lo
    if x != x:  # NaN
        x = lo
    if x == float("inf"):
        x = hi
    if x == float("-inf"):
        x = lo
    return max(lo, min(hi, x))


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def read_jsonl(path: str | Path) -> list[dict[str, Any]]:
    rows = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def write_jsonl(path: str | Path, rows: list[dict[str, Any]]) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")


def validate_scenario(sc: dict[str, Any]) -> None:
    for key in ("id", "split", "category", "structural_units", "input", "labels"):
        if key not in sc:
            raise ValueError(f"scenario missing {key}: {sc.get('id', '?')}")
    if sc["category"] not in CATEGORIES:
        raise ValueError(f"unknown category {sc['category']} in {sc['id']}")
    inp = sc["input"]
    for key in (
        "activity", "scene", "evidence", "memories", "deleted_memory_ids", "rejected_topics",
        "feedback_history", "user_speaking", "signals",
    ):
        if key not in inp:
            raise ValueError(f"input missing {key} in {sc['id']}")
    lab = sc["labels"]
    for key in (
        "humor_allowed", "timing_ok", "preferred_choice", "joke_type", "intensity", "timing",
        "allowed_memory_ids", "suggested_body_id", "vetoes", "anchor_evidence_ids", "max_chars",
        "reason_code",
    ):
        if key not in lab:
            raise ValueError(f"labels missing {key} in {sc['id']}")
    if lab["preferred_choice"] not in ("humor", "normal", "silent_body", "support", "abstain", "wait"):
        raise ValueError(f"bad preferred_choice {lab['preferred_choice']} in {sc['id']}")
    if lab["suggested_body_id"] not in (ACTION_53 + PHASE2_ROUTINES + ["none"]):
        raise ValueError(f"bad body id {lab['suggested_body_id']} in {sc['id']}")


def validate_teacher_output(obj: Any) -> tuple[bool, list[str]]:
    errs: list[str] = []
    if not isinstance(obj, dict):
        return False, ["not_object"]
    for k in TEACHER_KEYS:
        if k not in obj:
            errs.append(f"missing:{k}")
    if errs:
        return False, errs
    if obj["decision"] not in DECISIONS:
        errs.append("bad:decision")
    if obj["humor_type"] not in (JOKE_TYPES + ["none", "null", None]):
        errs.append("bad:humor_type")
    try:
        inten = int(obj["intensity"])
        if not (0 <= inten <= 3):
            errs.append("bad:intensity")
    except Exception:
        errs.append("bad:intensity")
    if obj["timing"] not in TIMINGS:
        errs.append("bad:timing")
    if not isinstance(obj["memory_ids"], list):
        errs.append("bad:memory_ids")
    for k in ("tsukkomi", "normal", "silent_body", "withhold_reason"):
        if not isinstance(obj[k], str):
            errs.append(f"bad:{k}")
    return len(errs) == 0, errs


_JSON_OBJECT_RE = re.compile(r"\{.*\}", re.S)


def parse_json_object(text: str) -> tuple[dict[str, Any] | None, str]:
    """Best-effort strict JSON object extraction from a model response."""
    if not isinstance(text, str):
        return None, "not_text"
    t = text.strip()
    if t.startswith("```"):
        t = re.sub(r"^```[a-zA-Z]*\s*", "", t)
        t = re.sub(r"\s*```$", "", t)
    try:
        obj = json.loads(t)
        if isinstance(obj, dict):
            return obj, "ok"
    except Exception as e:
        first_err = str(e)[:120]
    else:
        first_err = "not_object"
    # try first balanced object from response
    start = t.find("{")
    if start >= 0:
        depth = 0
        in_str = False
        esc = False
        for i in range(start, len(t)):
            ch = t[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        obj = json.loads(t[start:i + 1])
                        if isinstance(obj, dict):
                            return obj, "extracted"
                    except Exception as e:
                        return None, "extract_error:" + str(e)[:80]
                    break
    return None, first_err
