#!/usr/bin/env python3
"""Stage A8-API conversation prompt builders.

Methods:
  A = existing Engawa style (A7/A7.2 prompt, JSON full)
  D = screen-event emphasis
  G = dynamic multi-utterance
  U = user-priority first answer
  V = D + G + U combined (full input, JSON full, streaming)
  W = V + minimal output format (pipe: A|text / B|text)
  X = V + compressed input (non-streaming)
  Y = V + compressed input + streaming
  Z = quality-first method (A7.1 O prompt, full input, JSON full)
All prompts use only authored synthetic scenarios; no future screen events are included.
"""
from __future__ import annotations
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parent
# Reuse existing frozen prompts (no modifications to existing files)
sys.path.insert(0, str((ROOT / "stage_a7_2" / "scripts").resolve()))
sys.path.insert(0, str((ROOT / "stage_a7" / "scripts").resolve()))
import a7_prompts_snapshot as A7P  # noqa: E402
import prompts_a72 as P72  # noqa: E402
import prompts_a7 as P71  # noqa: E402

METHODS = ["A", "D", "G", "U", "V", "W", "X", "Y", "Z"]
METHOD_NAMES = {
    "A": "A_existing_engawa_style", "D": "D_screen_event", "G": "G_dynamic_multi_utterance",
    "U": "U_user_priority", "V": "V_screen_dynamic_user_priority",
    "W": "W_V_minimal_output_format", "X": "X_V_compressed_input", "Y": "Y_V_compressed_input_streaming",
    "Z": "Z_quality_first",
}
FORMATS = ["json_full", "json_compact", "ndjson", "pipe"]


def _allowed(mode: str) -> str:
    return "Aのみ" if mode == "single" else "AまたはB"


def format_instruction(fmt: str, mode: str, max_lines: int = 4) -> str:
    allowed = _allowed(mode)
    ban = "説明文・コードフェンス・メタ発言・JSON以外の前置きは禁止。"
    if fmt == "json_full":
        return (f'【出力形式】JSONオブジェクトのみ: {{"lines":[{{"speaker":"AまたはB","text":"日本語の発言"}}]}}。'
                f'speakerは{allowed}のみ、最大{max_lines}発言。{ban}')
    if fmt == "json_compact":
        return (f'【出力形式】JSONオブジェクトのみ: {{"l":[{{"s":"AまたはB","t":"日本語の発言"}}]}}。'
                f'キーはl,s,tのみ、speakerは{allowed}のみ、最大{max_lines}発言。{ban}')
    if fmt == "ndjson":
        return ('【出力形式】1行につき1つのJSONオブジェクト。例:\n'
                '{"s":"A","t":"日本語の発言"}\n{"s":"B","t":"日本語の発言"}\n'
                f'キーはs,tのみ、話者は{allowed}のみ、最大{max_lines}行。配列・コードフェンス・説明文は禁止。')
    if fmt == "pipe":
        return ('【出力形式】1行1発言で「話者|本文」。例:\nA|日本語の発言\nB|日本語の発言\n'
                f'話者は{allowed}のみ、最大{max_lines}行、説明文・コードフェンス禁止。')
    raise ValueError(fmt)


def v_instruction(mode: str, user: str | None = None) -> str:
    allowed = _allowed(mode)
    user_rule = ("入力にユーザー発言がある場合、最初の1文で必ずユーザーへ直接答える。"
                 "明示的な質問・呼びかけ・訂正・停止/取消の要求を絶対に無視しない。"
                 "停止・取消・拒否には短く了解して会話を止める（1文）。ユーザー発言を復唱・代弁・捏造しない。"
                 if user else "ユーザー発言がない場合は画面と人格に沿って自然に反応する。")
    return (
        "【生成指示】画面イベント重視＋動的発言数＋ユーザー応答優先。"
        "現在の画面観測・HUD・直前の変化に具体的に結びつけ、画面にない未来の出来事を捏造しない。"
        "発言数は状況に応じて動的に決める: ユーザー発言・急展開・緊張時は1〜2個で即応、"
        "落ち着いた雑談は2〜4個、静かで話題がない場面では0個（\"lines\":[] または出力なし）も可。"
        "ただしユーザー発言がある時は必ず1個以上返す。"
        + user_rule +
        "画面の観測にない古い出来事を断定せず、説明口調・定型相槌・同じ冗談の繰り返しを避ける。"
        "各発言は25文字以内目安、句点（。！？）で終える。"
        f"speakerは{allowed}。"
    )


def compact_input(sc: dict, max_obs: int = 140) -> str:
    mode = sc["mode"]
    pa = str(sc.get("persona_a", ""))
    pa_short = pa.split("。")[0][:44]
    lines = [f"【モード】{'1人(Aのみ)' if mode == 'single' else '2人(A/B)'}", f"【A】{pa_short}"]
    if mode != "single":
        pb = str(sc.get("persona_b", ""))
        lines.append(f"【B】{pb.split('。')[0][:44]}")
    obs = str(sc.get("screen", {}).get("observation", ""))[:max_obs]
    lines.append(f"【画面】{obs}")
    hud = sc.get("screen", {}).get("hud", {})
    if hud:
        lines.append("【HUD】" + json.dumps(hud, ensure_ascii=False, separators=(",", ":")))
    rc = sc.get("screen", {}).get("recent_change", "")
    if rc and rc != "画面の変化なし":
        lines.append(f"【変化】{rc}")
    hist = sc.get("history") or []
    if hist:
        lines.append("【履歴】" + " / ".join(hist[-2:]))
    mems = sc.get("memories") or []
    if mems:
        lines.append("【記憶】" + str(mems[0].get("text", "")))
    u = sc.get("user_utterance")
    if u:
        lines.append(f"【ユーザー】{u}")
    return "\n".join(lines)


def build_v_prompt(sc: dict, fmt: str = "json_full", input_mode: str = "full", max_lines: int = 4) -> str:
    mode = sc["mode"]
    if input_mode == "full":
        input_text = "\n\n".join([A7P.COMMON_RULES, A7P._input_block(sc)])
    elif input_mode == "compact":
        rules = "日本語の自然な短い会話を生成する。入力の観測だけを使い、未来を捏造せず、句点で終える。"
        input_text = rules + "\n\n" + compact_input(sc)
    else:
        raise ValueError(input_mode)
    parts = [input_text, v_instruction(mode, sc.get("user_utterance")), format_instruction(fmt, mode, max_lines)]
    return "\n\n".join(parts)


def build_line_count_prompt(sc: dict, target: int | str) -> str:
    mode = sc["mode"]
    if target == "dynamic":
        count_instr = "発言数は状況に応じて動的に決める（1〜4個、静かで話題がない時は0個も可、ユーザー発言時は必ず1個以上）。"
    else:
        n = int(target)
        count_instr = f"必ずちょうど{n}個の発言を生成する（{n}行）。{n}行未満・{n}行超は禁止。"
    parts = [A7P.COMMON_RULES, A7P._input_block(sc), v_instruction(mode, sc.get("user_utterance")).replace(
        "発言数は状況に応じて動的に決める: ユーザー発言・急展開・緊張時は1〜2個で即応、落ち着いた雑談は2〜4個、静かで話題がない場面では0個（\"lines\":[] または出力なし）も可。ただしユーザー発言がある時は必ず1個以上返す。",
        count_instr), format_instruction("pipe", mode, max_lines=6)]
    return "\n\n".join(parts)


def build_method_prompt(sc: dict, method: str, fmt: str | None = None) -> str:
    if method == "A":
        return P72.build_prompt(sc, "A")
    if method == "D":
        return P72.build_prompt(sc, "D")
    if method == "G":
        return P72.build_prompt(sc, "G")
    if method == "U":
        return P72.build_prompt(sc, "U_user_priority")
    if method == "V":
        return build_v_prompt(sc, fmt=fmt or "json_full", input_mode="full")
    if method == "W":
        return build_v_prompt(sc, fmt="pipe", input_mode="full")
    if method in ("X", "Y"):
        return build_v_prompt(sc, fmt=fmt or "json_full", input_mode="compact")
    if method == "Z":
        return P71.build_prompt(sc, "O")
    raise ValueError(method)


def build_format_prompt(sc: dict, fmt: str) -> str:
    return build_v_prompt(sc, fmt=fmt, input_mode="full")


def build_cache_messages(sc: dict, *, stable: bool, turn_index: int, personas_pool: list[dict]) -> list[dict]:
    """Cache experiment:
    - system = fixed character basics + common rules + output format + basic relationship
    - user = dynamic current screen/emotion/event/history/memory/user utterance
    stable=True keeps the system prefix identical across turns (same character);
    stable=False changes the system prefix each turn by rotating the character basics (no padding added).
    """
    chosen = sc if stable else personas_pool[turn_index % len(personas_pool)]
    pa = str(chosen.get("persona_a", ""))
    pb = str(chosen.get("persona_b", ""))
    rel = json.dumps(chosen.get("relationship", {}), ensure_ascii=False)
    system = (
        "あなたは日本語の自然なゲーム実況・会話を生成する。入力の観測情報だけを使い、未来を捏造しない。\n"
        f"【キャラクターA】{pa}\n"
        + (f"【キャラクターB】{pb}\n" if sc["mode"] != "single" else "")
        + f"【基本関係性】{rel}\n"
        "【共通指示】画面イベント重視＋動的発言数＋ユーザー応答優先。ユーザー発言があれば最初の1文で直接答える。"
        "説明口調・定型相槌・同じ冗談の繰り返しを避け、各発言は25文字以内目安・句点で終える。\n"
        + format_instruction("pipe", sc["mode"], max_lines=4)
    )
    screen = sc.get("screen", {})
    dyn_parts = [
        f"【現在の画面観測】{screen.get('observation', '')}",
        f"【HUD】{json.dumps(screen.get('hud', {}), ensure_ascii=False, separators=(',', ':'))}",
        f"【直前の画面変化】{screen.get('recent_change', '')}",
        f"【感情】A={sc.get('emotion_a')}" + (f" B={sc.get('emotion_b')}" if sc["mode"] != "single" else ""),
    ]
    hist = sc.get("history") or []
    if hist:
        dyn_parts.append("【最近の会話】" + " / ".join(hist[-2:]))
    mems = sc.get("memories") or []
    if mems:
        dyn_parts.append(f"【関連記憶】{mems[0].get('text', '')}")
    if sc.get("user_utterance"):
        dyn_parts.append(f"【ユーザー発言】{sc['user_utterance']}")
    dyn_parts.append("上記の現在の観測だけを使って、自然な発言を1〜3個生成してください。")
    user = "\n".join(dyn_parts)
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]
