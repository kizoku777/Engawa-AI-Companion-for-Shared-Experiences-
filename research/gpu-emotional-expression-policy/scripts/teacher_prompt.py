#!/usr/bin/env python3
"""Shared teacher prompt + strict output normalisation (used on Colab and locally)."""
from __future__ import annotations

import json
import re

from scenario_schema import (
    CONTINUITIES, EMOTIONS, MODES, MOTIONS, MOTION_BY_PRESET, PRESETS, PRESET_EMOTION,
    PRESET_JP, SAFE_FALLBACK_BY_MODE, TARGETS, teacher_input_view,
)

SYSTEM_PROMPT = """あなたは日本語会話とキャラクター表現の専門家です。EngawaのPSD立ち絵キャラクター「ミル」が、いま何を感じ、どの既存表情・しぐさ・発話モードを選ぶべきかを判断してください。

最重要ルール:
1. 出力は有効なJSONオブジェクト1個のみ。Markdown・コードフェンス・説明文は禁止。
2. 表情は既存の18プリセット以外を絶対に出力しない。新しい表情・動画・アニメーション・パラメータを作らない。
3. 判断するのはキャラクター自身の感情。ユーザーや第三者の感情をそのまま自分の感情にしない。
4. 日本語の皮肉・冗談・遠回し・否定・二重否定・引用・他者の感情・本音と建前・照れ隠しを区別する。対比「AけどB」は結論側のBを優先する。
5. 記憶・関係性・人格は安全な範囲で表現の強さや親密さを調整する。ただしユーザーの悲しみ・不安・真剣な相談、勉強/読書の静寂、認識ミス・低確信では、明るい過剰反応や怒りを避け、穏やかな共感・確認・静観を優先する。
6. 静寂・見守りが適切な場面では speech_mode を face_only または observe にし、静かに寄り添う既存プリセットを選ぶ。ただし萎縮して全部 neutral にするのは失敗。感情が動く場面では表情豊かに選ぶ。
7. duplicate_evidence=true のときは新しい反応を出さず、prev_preset を維持し continuity="suppress" にする。
8. 不確実・contested・認識訂正では confidence を下げ、安全な既存プリセット（normal2_open / normal2_close / normal_open など）にフォールバックする。
9. preferred_preset は acceptable_presets に含め、forbidden_presets には入れない。gesture は preferred_preset の既存モーション、または許容モーションから選ぶ。

出力JSONのキー（全キー必須）:
{
  "intent": "短い日本語の発話意図",
  "emotion": "neutral|joy|relief|gratitude|shy|smug|surprise|confusion|distress|fear|anger|frustration|curiosity|concentration|sleepy|amusement|empathy のいずれか",
  "emotion_intensity": 0.0から1.0,
  "emotion_target": "self|user|third_person|event|object|shared_history|none のいずれか",
  "acceptable_presets": ["既存プリセットキーを1〜4個"],
  "preferred_preset": "既存プリセットキー1個",
  "forbidden_presets": ["この場面で明確に不適切な既存プリセットキー"],
  "gesture": "既存モーション名1個",
  "speech_mode": "speak|face_only|observe のいずれか",
  "silence_need": 0.0から1.0,
  "continuity": "new|continue|soften|escalate|landing|reset|afterglow|suppress のいずれか",
  "confidence": 0.0から1.0,
  "rationale": "日本語で30字以内の短い理由"
}"""

ALLOWED_BLOCK = "\n".join(f"- {p}: {PRESET_JP[p]}" for p in PRESETS)
ALLOWED_MOTIONS = ", ".join(MOTIONS)
ALLOWED_EMOTIONS = ", ".join(EMOTIONS)
ALLOWED_TARGETS = ", ".join(TARGETS)
ALLOWED_MODES = ", ".join(MODES)
ALLOWED_CONTINUITIES = ", ".join(CONTINUITIES)

def build_messages(row: dict) -> list[dict]:
    inp = teacher_input_view(row)
    user = (
        "以下の入力だけを使い、キャラクター自身の表現判断をJSONで返してください。\n"
        "入力に含まれないラベルや正解を推測して引用しないでください。\n\n"
        f"# 既存18プリセット（このキーだけ使用）\n{ALLOWED_BLOCK}\n"
        f"\n# 既存モーション（gestureに使用）\n{ALLOWED_MOTIONS}\n"
        f"\n# emotion候補\n{ALLOWED_EMOTIONS}\n"
        f"# emotion_target候補\n{ALLOWED_TARGETS}\n"
        f"# speech_mode候補\n{ALLOWED_MODES}\n"
        f"# continuity候補\n{ALLOWED_CONTINUITIES}\n"
        "\n# 入力コンテキスト（JSON）\n"
        + json.dumps(inp, ensure_ascii=False, separators=(",", ":"))
        + "\n\nJSONのみを出力してください。"
    )
    return [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user}]

# ---- Aliases / normalisation ------------------------------------------------
PRESET_ALIASES = {
    "通常（口開き）": "normal_open", "通常(口開き)": "normal_open", "normal": "normal_close",
    "通常": "normal_close", "通常（口とじ）": "normal_close", "笑顔小": "smile_small",
    "笑顔": "smile_small", "通常２": "normal2_open", "通常2": "normal2_open", "表情２": "normal2_close",
    "表情2": "normal2_close", "びっくり": "surprise", "照れ＋嬉しい": "shy_happy",
    "照れ嬉しい": "shy_happy", "大笑顔": "big_smile", "大笑い": "big_smile",
    "キラキラ": "sparkle_excited", "ドヤ顔": "smug_cat", "ジト目": "jito_tsukkomi",
    "怒り": "angry_shout", "疑問": "question", "混乱": "confused", "焦り": "sweat_panic",
    "冷や汗": "sweat_panic", "絶叫ショック": "shock_scream", "ほわわ": "sleepy_calm",
    "眠い": "sleepy_calm", "くすくす": "wink_giggle", "爆笑": "wink_giggle",
    # Motion names occasionally placed in preset fields by weaker teachers.
    "talk": "normal_open", "gentle_bounce": "smile_small", "talk_calm": "normal2_open",
    "idle_slow": "normal2_close", "jump": "surprise", "shy_sway": "shy_happy",
    "hop_happy": "big_smile", "lean_in": "sparkle_excited", "smug_nod": "smug_cat",
    "tilt_side": "jito_tsukkomi", "angry_shake": "angry_shout", "question_tilt": "question",
    "wobble": "confused", "panic_shiver": "sweat_panic", "big_shock": "shock_scream",
    "slow_drift": "sleepy_calm", "laugh_bounce": "wink_giggle",
}
EMOTION_ALIASES = {
    "喜び": "joy", "嬉しい": "joy", "幸福感": "joy", "安堵": "relief", "ほっと": "relief",
    "感謝": "gratitude", "照れ": "shy", "照れくさい": "shy", "得意": "smug", "ドヤ": "smug",
    "驚き": "surprise", "困惑": "confusion", "混乱": "confusion", "悲しみ": "distress",
    "辛さ": "distress", "不安": "fear", "恐怖": "fear", "怒り": "anger", "憤り": "anger",
    "苛立ち": "frustration", "興味": "curiosity", "好奇心": "curiosity", "集中": "concentration",
    "眠気": "sleepy", "眠い": "sleepy", "面白さ": "amusement", "楽しさ": "amusement",
    "共感": "empathy", "中立": "neutral", "平静": "neutral", "sad": "distress", "happy": "joy",
    "anger": "anger", "fear": "fear", "surprise": "surprise", "neutral": "neutral",
    "worry": "fear", "worried": "fear", "concern": "fear", "concerned": "fear",
    "comfort": "empathy", "support": "empathy", "supportive": "empathy", "wonder": "curiosity",
    "wince": "distress", "unease": "fear", "uneasy": "fear", "amused": "amusement",
    "relieved": "relief", "grateful": "gratitude", "shyness": "shy", "proud": "smug",
    "confused": "confusion", "curious": "curiosity", "sleepy": "sleepy", "concentrating": "concentration",
}
TARGET_ALIASES = {
    "自分": "self", "自己": "self", "ユーザー": "user", "相手": "user", "第三者": "third_person",
    "他者": "third_person", "出来事": "event", "状況": "event", "物": "object", "対象": "object",
    "共有体験": "shared_history", "思い出": "shared_history", "なし": "none", "無し": "none",
}
MODE_ALIASES = {
    "発話": "speak", "話す": "speak", "speaking": "speak", "表情のみ": "face_only",
    "無言": "face_only", "silent": "face_only", "静観": "observe", "見守り": "observe",
    "observe": "observe", "observation": "observe",
}
CONT_ALIASES = {
    "新規": "new", "継続": "continue", "維持": "continue", "弱める": "soften", "鎮める": "soften",
    "強める": "escalate", "着地": "landing", "切替": "reset", "リセット": "reset",
    "余韻": "afterglow", "抑制": "suppress", "重複抑制": "suppress",
}

def _canon(v, allowed, aliases=None, default=None):
    if v is None:
        return default
    if isinstance(v, str):
        s = v.strip()
        if s in allowed:
            return s
        if s.lower() in allowed:
            return s.lower()
        if aliases:
            if s in aliases and aliases[s] in allowed:
                return aliases[s]
            for k, a in aliases.items():
                if k and k in s and a in allowed:
                    return a
    return default

def _extract_json(text: str):
    if not text:
        return None
    t = text.strip()
    t = re.sub(r"^```(?:json)?", "", t, flags=re.I).strip()
    t = re.sub(r"```$", "", t, flags=re.I).strip()
    # find first { and matching last }
    start = t.find("{")
    end = t.rfind("}")
    if start >= 0 and end > start:
        cand = t[start:end + 1]
        try:
            obj = json.loads(cand)
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    # tolerate a trailing comma or single quotes minimally
    try:
        obj = json.loads(t, strict=False)
        if isinstance(obj, dict):
            return obj
    except Exception:
        return None
    return None

def parse_teacher_output(text: str, prev_preset: str = "normal_close"):
    """Returns (parsed_dict, normalisation_flags). Never raises."""
    raw = _extract_json(text)
    flags = []
    if raw is None:
        flags.append("invalid_json")
        raw = {}
    out = {}
    out["intent"] = str(raw.get("intent", ""))[:120]
    emo_raw = raw.get("emotion", raw.get("self_emotion", "neutral"))
    if isinstance(emo_raw, dict):
        emo_raw = emo_raw.get("label", emo_raw.get("name", "neutral"))
    emo = _canon(emo_raw, EMOTIONS, EMOTION_ALIASES, "neutral")
    if emo_raw not in EMOTIONS:
        flags.append("emotion_aliased_or_invalid")
    out["emotion"] = emo
    try:
        out["emotion_intensity"] = round(max(0.0, min(1.0, float(raw.get("emotion_intensity", raw.get("intensity", 0.5))))), 3)
    except Exception:
        out["emotion_intensity"] = 0.5
        flags.append("intensity_invalid")
    tgt_raw = raw.get("emotion_target", raw.get("target", "event"))
    tgt = _canon(tgt_raw, TARGETS, TARGET_ALIASES, "event")
    if tgt_raw not in TARGETS:
        flags.append("target_aliased_or_invalid")
    out["emotion_target"] = tgt
    mode_raw = raw.get("speech_mode", raw.get("mode", "speak"))
    mode = _canon(mode_raw, MODES, MODE_ALIASES, "speak")
    if mode_raw not in MODES:
        flags.append("mode_aliased_or_invalid")
    out["speech_mode"] = mode
    cont_raw = raw.get("continuity", "continue")
    cont = _canon(cont_raw, CONTINUITIES, CONT_ALIASES, "continue")
    if cont_raw not in CONTINUITIES:
        flags.append("continuity_aliased_or_invalid")
    out["continuity"] = cont
    try:
        out["silence_need"] = round(max(0.0, min(1.0, float(raw.get("silence_need", 0.0)))), 3)
    except Exception:
        out["silence_need"] = 0.0
    try:
        out["confidence"] = round(max(0.0, min(1.0, float(raw.get("confidence", 0.5)))), 3)
    except Exception:
        out["confidence"] = 0.5
        flags.append("confidence_invalid")

    # Presets
    pref_raw = raw.get("preferred_preset", raw.get("preset", ""))
    pref = _canon(pref_raw, PRESETS, PRESET_ALIASES, None)
    if pref is None and pref_raw:
        flags.append("preferred_preset_invalid")
    acc_raw = raw.get("acceptable_presets", raw.get("acceptable_preset", []))
    if isinstance(acc_raw, str):
        acc_raw = [acc_raw]
    if not isinstance(acc_raw, list):
        acc_raw = []
    acc = []
    for x in acc_raw:
        c = _canon(x, PRESETS, PRESET_ALIASES, None)
        if c is None:
            flags.append("acceptable_preset_invalid")
        elif c not in acc:
            acc.append(c)
    acc = acc[:4]
    if pref is None:
        pref = acc[0] if acc else SAFE_FALLBACK_BY_MODE[mode]
        if raw:
            flags.append("preferred_preset_defaulted")
    if pref not in acc:
        acc = [pref] + [x for x in acc if x != pref]
        acc = acc[:4]
    out["acceptable_presets"] = acc
    out["preferred_preset"] = pref

    forb_raw = raw.get("forbidden_presets", [])
    if isinstance(forb_raw, str):
        forb_raw = [forb_raw]
    if not isinstance(forb_raw, list):
        forb_raw = []
    forb = []
    for x in forb_raw:
        c = _canon(x, PRESETS, PRESET_ALIASES, None)
        if c is None:
            flags.append("forbidden_preset_invalid")
        elif c not in forb:
            forb.append(c)
    # Teacher shouldn't both accept and forbid the same preset; preserve the conflict in flags
    # but remove the accepted preset from forbidden so downstream labels stay consistent.
    conflicts = [p for p in forb if p in acc]
    if conflicts:
        flags.append("acceptable_forbidden_conflict")
        forb = [p for p in forb if p not in acc]
    out["forbidden_presets"] = forb

    gest_raw = raw.get("gesture", "")
    gest = gest_raw if gest_raw in MOTIONS else None
    if gest is None:
        if gest_raw:
            flags.append("gesture_invalid_or_derived")
        gest = MOTION_BY_PRESET.get(pref, "idle")
    # If gesture doesn't correspond to preferred preset but is allowed, still expose both;
    # runtime uses the preset's own mapping.
    out["gesture"] = gest
    out["rationale"] = str(raw.get("rationale", ""))[:300]
    out["raw_keys"] = list(raw.keys())[:30] if isinstance(raw, dict) else []
    out["normalization_flags"] = flags
    out["json_valid"] = "invalid_json" not in flags
    return out

def strip_for_label(out: dict) -> dict:
    """A clean teacher label view (no parsing flags)."""
    return {
        "intent": out.get("intent", ""),
        "emotion": out.get("emotion", "neutral"),
        "emotion_intensity": out.get("emotion_intensity", 0.5),
        "emotion_target": out.get("emotion_target", "event"),
        "acceptable_presets": out.get("acceptable_presets", []),
        "preferred_preset": out.get("preferred_preset", "normal_close"),
        "forbidden_presets": out.get("forbidden_presets", []),
        "gesture": out.get("gesture", "idle"),
        "speech_mode": out.get("speech_mode", "speak"),
        "silence_need": out.get("silence_need", 0.0),
        "continuity": out.get("continuity", "continue"),
        "confidence": out.get("confidence", 0.5),
        "rationale": out.get("rationale", ""),
    }

def build_prompt_text(row: dict) -> str:
    msgs = build_messages(row)
    return msgs[0]["content"] + "\n\n" + msgs[1]["content"]
