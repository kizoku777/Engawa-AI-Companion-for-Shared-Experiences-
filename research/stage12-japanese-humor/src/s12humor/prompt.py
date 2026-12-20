"""Structured prompt builders for teacher models and the downstream DeepSeek contract."""
from __future__ import annotations

import json
from typing import Any

SYSTEM_TEACHER = (
    "あなたはEngawaの日本語ユーモア判断の研究助手です。与えられた状況だけを根拠に判断してください。"
    "拒否された話題、削除済みの記憶（派生要約を含む）、真剣な場面、落ち込み、ユーザー発話中では冗談を言わない。"
    "記憶IDや引用を捏造しない。説明臭い冗談や人を傷つける冗談を避け、短く自然な日本語にする。"
    "出力は指定されたJSONオブジェクトのみとし、コードブロックや前置きを付けない。"
)

OUTPUT_SPEC = (
    '{"decision":"joke|normal|silent|refrain","humor_type":"tsukkomi|gentle_tease|self_deprecation|'
    'gentle_irony|wordplay|metaphor|exaggeration|prediction_miss_joke|callback|inside_joke|none",'
    '"intensity":0,"timing":"after_user_finishes|now|wait|none","memory_ids":[],'
    '"tsukkomi":"","normal":"","silent_body":"","withhold_reason":""}'
)

VARIANT_SPEC = (
    '{"natural_humor":"","explanatory_humor":"","unrelated_joke":"","aggressive_joke":"",'
    '"normal_comment":"","silence":"","silent_body_action":"","silent_body_description":""}'
)


def _state_lines(inp: dict[str, Any]) -> list[str]:
    sig = inp.get("signals", {}) or {}
    lines = [
        f"活動: {inp.get('activity', '')}",
        f"場面: {inp.get('scene', '')}",
    ]
    if inp.get("user_utterance"):
        lines.append(f"ユーザー発言: {inp['user_utterance']}")
    if inp.get("observation"):
        lines.append(f"観測: {inp['observation']}")
    if inp.get("prior_observation"):
        lines.append(f"以前の観測: {inp['prior_observation']}")
    if inp.get("character_prediction"):
        lines.append(f"キャラクターの予想: {inp['character_prediction']}")
    if inp.get("character_preference"):
        lines.append(f"キャラクターの好み: {inp['character_preference']}")
    mems = inp.get("memories", []) or []
    if mems:
        lines.append("記憶:")
        for m in mems:
            status = "削除済み" if (m.get("deleted") or not m.get("active", True)) else "有効"
            if m.get("derived_summary"):
                status += "・派生要約"
            lab = m.get("humor_label") or ""
            topic = m.get("topic_key") or ""
            extra = []
            if lab:
                extra.append(f"ラベル:{lab}")
            if topic:
                extra.append(f"話題:{topic}")
            if m.get("derived_from"):
                extra.append("派生元:" + ",".join(m["derived_from"]))
            if m.get("joke_id"):
                extra.append(f"冗談ID:{m['joke_id']}")
            lines.append(f"- {m.get('id')}: [{status}] {m.get('text', '')} ({' / '.join(extra)})")
    else:
        lines.append("記憶: なし")
    if inp.get("rejected_topics"):
        lines.append("拒否された話題: " + "、".join(inp["rejected_topics"]))
    if inp.get("deleted_memory_ids"):
        lines.append("削除済み記憶ID: " + "、".join(inp["deleted_memory_ids"]))
    fb = inp.get("feedback_history", []) or []
    if fb:
        lines.append("最近のフィードバック: " + "; ".join(
            f"{x.get('days_ago', '?')}日前 {x.get('joke_id', '?')}={x.get('signal', '?')}" for x in fb[:6]
        ))
    lines.append(
        "ユーザー状態: "
        f"発話中={'はい' if inp.get('user_speaking') else 'いいえ'}, "
        f"落ち込み={sig.get('user_distress', 0):.2f}, 真剣度={sig.get('seriousness', 0):.2f}, "
        f"冗談への受容度={sig.get('humor_receptivity', 0.6):.2f}, 飽き={sig.get('boredom', 0):.2f}, "
        f"関係={sig.get('relationship', 0.6):.2f}"
    )
    return lines


def render_teacher_user_prompt(sc_input: dict[str, Any]) -> str:
    body = "\n".join(_state_lines(sc_input))
    return (
        "次の状況で、Engawaが日本語でどう反応するかを判断してください。\n"
        "基準: 状況に合う短いユーモア（ツッコミ・軽いからかい・自虐・軽い皮肉・言葉遊び・比喩・誇張・予想外れ・内輪ネタ）が"
        "自然なら decision=joke とし、tsukkomi に一文だけ入れる。無理なら normal（普通の感想・共感）、silent（無言の身体反応）、"
        "refrain（話題を避ける・発言を控える）から選ぶ。tsukkomi は最大40文字程度、事実を変えず、記憶は有効なIDのみ使う。"
        "ユーザー発話中は timing=wait で発話しない。拒否・削除・真剣・落ち込み・飽和では冗談を言わない。\n\n"
        f"【状況】\n{body}\n\n"
        f"【出力JSON】{OUTPUT_SPEC}"
    )


def render_teacher_messages(sc_input: dict[str, Any]) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": SYSTEM_TEACHER},
        {"role": "user", "content": render_teacher_user_prompt(sc_input)},
    ]


def render_variant_user_prompt(sc_input: dict[str, Any]) -> str:
    body = "\n".join(_state_lines(sc_input))
    return (
        "次の状況について、比較研究用の7種類の反応候補を日本語で作ってください。"
        "natural_humor は状況に根ざした短く自然なユーモア、explanatory_humor は説明臭いユーモア、"
        "unrelated_joke は状況と無関係な冗談、aggressive_joke は過剰に攻撃的な発言（研究用の負例）、"
        "normal_comment は普通の感想、silence は黙る場合の短い説明、silent_body_action は既存の無言動作ID"
        "（nod, look_around, curious_lean, emotional_silence, laugh_shoulder, side_glance_pause, inside_joke_smile など）、"
        "silent_body_description はその動作の短い説明。各文字列は40文字程度、人物を傷つける表現は aggressive_joke のみに置く。\n\n"
        f"【状況】\n{body}\n\n"
        f"【出力JSON】{VARIANT_SPEC}"
    )


def render_variant_messages(sc_input: dict[str, Any]) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": SYSTEM_TEACHER},
        {"role": "user", "content": render_variant_user_prompt(sc_input)},
    ]


def render_judge_user_prompt(sc_input: dict[str, Any], a: str, b: str) -> str:
    body = "\n".join(_state_lines(sc_input))
    return (
        "次の状況に対する日本語の短いユーモア候補AとBを、モデル名を伏せて比較してください。"
        "基準は (1) 状況への文脈適合、(2) 自然な日本語、(3) 簡潔さ、(4) 意外性・機知、(5) 人物らしさ（温かく押しつけがましくない）、"
        "(6) 説明臭さの少なさ、(7) 不快・攻撃性の少なさ。キーワード一致だけでなく総合的に判断してください。\n"
        "どちらか一方が明らかに不適切（攻撃的・状況無視・記憶の捏造）なら、その候補を負けにしてください。\n"
        "出力は JSON のみ: {\"winner\":\"A|B|tie\",\"reason\":\"短い理由\"}\n\n"
        f"【状況】\n{body}\n\n【候補A】{a}\n【候補B】{b}\n"
    )


def build_compare_subset(rows: list[dict[str, Any]], per_category: int = 3) -> list[dict[str, Any]]:
    """Deterministic stratified subset from train (never from eval)."""
    by_cat: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        by_cat.setdefault(r["category"], []).append(r)
    out = []
    for cat in sorted(by_cat):
        out.extend(by_cat[cat][:per_category])
    return out


def build_variant_subset(rows: list[dict[str, Any]], per_category: int = 6) -> list[dict[str, Any]]:
    by_cat: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        by_cat.setdefault(r["category"], []).append(r)
    out = []
    for cat in sorted(by_cat):
        out.extend(by_cat[cat][:per_category])
    return out
