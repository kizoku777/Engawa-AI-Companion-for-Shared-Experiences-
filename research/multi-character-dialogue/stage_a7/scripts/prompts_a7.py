#!/usr/bin/env python3
"""Stage A7 prompt methods A-H (DeepSeek conversation generation) and strict JSON parsing."""
from __future__ import annotations
import json
import re
from typing import Any

METHODS = ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L"]
METHOD_NAMES = {
    "A": "A_existing_style",
    "B": "B_short",
    "C": "C_persona_relationship",
    "D": "D_screen_event",
    "E": "E_banter_humor",
    "F": "F_shared_memory",
    "G": "G_dynamic_multiple",
    "H": "H_best_combination",
    "I": "I_priority_dynamic_count",
    "J": "J_immediate_lookahead_safe",
    "K": "K_relationship_humor",
    "L": "L_integrated_optimized",
}

OUTPUT_SCHEMA = (
    '出力はJSONオブジェクトのみ: {"lines":[{"speaker":"AまたはB","text":"日本語の発言"}]}。'
    "説明・コードフェンス・メタ発言・未来の出来事の捏造は禁止。"
)

COMMON_RULES = (
    "あなたは日本語の自然な会話・ゲーム実況を生成する。入力の観測情報（現在の画面、HUD、画面変化、直近履歴、記憶）だけを使う。"
    "画面に写っていない未来の展開や正解を断定しない。ユーザー発言があれば最初の発言で必ず直接反応する。"
    "同じ語彙・言い回し・状況説明の復唱を繰り返さない。各発言は25文字以内を目安に短く、必ず句点（。！？）で終える。"
)


def _input_block(sc: dict[str, Any]) -> str:
    mode = sc["mode"]
    lines = [
        f"【モード】{'1人モード（話者はAのみ）' if mode == 'single' else '2人モード（AとBの掛け合い、必要なら3者会話）'}",
        f"【ジャンル】{sc.get('genre')}",
        f"【場面】{sc.get('setting')}",
        f"【キャラクターA】{sc.get('persona_a')}",
    ]
    if mode != "single":
        lines.append(f"【キャラクターB】{sc.get('persona_b')}")
    lines += [
        f"【感情状態】A={sc.get('emotion_a')}" + (f" B={sc.get('emotion_b')}" if mode != "single" else ""),
        f"【関係性】{json.dumps(sc.get('relationship', {}), ensure_ascii=False)}",
        f"【現在の画面観測】{sc.get('screen', {}).get('observation')}",
        f"【HUD】{json.dumps(sc.get('screen', {}).get('hud', {}), ensure_ascii=False)}",
        f"【直前の画面変化】{sc.get('screen', {}).get('recent_change')}",
        f"【以前の画面状況】{sc.get('screen', {}).get('prior_context')}",
        "【直近の会話履歴】" + (" / ".join(sc.get("history", [])) if sc.get("history") else "なし"),
    ]
    mems = sc.get("memories", []) or []
    if mems:
        lines.append("【関係する共有記憶（自然に使える場合のみ最大1つ。捏造禁止）】")
        for m in mems[:3]:
            lines.append(f"- [{m.get('id')}] {m.get('kind')}: {m.get('text')}")
    else:
        lines.append("【関係する共有記憶】なし")
    u = sc.get("user_utterance")
    lines.append(f"【ユーザーの最新発言】{u if u else 'なし'}")
    if u:
        lines.append("【最優先】最初の発言でユーザーの発言に直接答える。質問を復唱しない。")
    return "\n".join(lines)


def _method_instruction(method: str, sc: dict[str, Any]) -> str:
    mode = sc["mode"]
    speakers = "Aのみ" if mode == "single" else "AまたはB"
    standard_count = f"2〜4個の短い発言を生成する（speakerは{speakers}）。"
    if method == "A":
        return (
            "【生成指示】" + standard_count +
            "現在の画面・直前の変化・履歴に基づき、状況を説明しすぎず自然に反応する。"
            "感情・表情・しぐさ・表示時間・キャンセル判断は出力しない（端末側で推定する）。"
            + OUTPUT_SCHEMA
        )
    if method == "B":
        return "【生成指示】短く。" + standard_count + "状況に合う自然な反応だけ。" + OUTPUT_SCHEMA
    if method == "C":
        return (
            "【生成指示】" + standard_count +
            "各話者の人格・話し方・関係性を一貫させ、BはAの単純な復唱役にしない。"
            "AとBの性格差が出る言い回しを選ぶ。ユーザーとの関係も尊重する。" + OUTPUT_SCHEMA
        )
    if method == "D":
        return (
            "【生成指示】" + standard_count +
            "現在の画面観測・HUD・直前の変化に具体的に結びつける。画面にない出来事を捏造しない。"
            "不確実な点は断定せず、短く触れる。画面の変化が小さい時は無理に大げさにしない。" + OUTPUT_SCHEMA
        )
    if method == "E":
        return (
            "【生成指示】" + standard_count +
            "掛け合いとユーモアを重視する。ボケ・ツッコミ・軽い皮肉・予想の外し方を使い、"
            "説明口調や定型の相槌を避ける。勢いだけでなく、直前の発言に具体的に反応する。" + OUTPUT_SCHEMA
        )
    if method == "F":
        return (
            "【生成指示】" + standard_count +
            "共有記憶は関係がある場合のみ最大1つ自然に引用する。記憶にないことを捏造しない。"
            "無理に思い出し話にせず、現在の画面と会話の流れを優先する。" + OUTPUT_SCHEMA
        )
    if method == "G":
        return (
            "【生成指示】発言数を状況に応じて動的に決める。急な展開・緊張・ユーザー発言時は1〜2個、"
            "落ち着いた雑談や画面変化が小さい時は2〜4個。本当に話題がない静かな場面では0個（\"lines\":[]）も可。"
            "ただしユーザー発言がある時は必ず1個以上返す。speakerは" + speakers + "。"
            "1発言目は短く（15文字以内目安）、状況に合わない無理な相槌や水増しは禁止。" + OUTPUT_SCHEMA
        )
    if method == "H":
        return (
            "【生成指示】短く自然に、人格と関係性を保ち、現在の画面観測・HUD・直前の変化に結びつけ、"
            "掛け合いとユーモアを入れ、共有記憶は関係がある時だけ最大1つ自然に使う。"
            "発言数は状況に応じて1〜4個（急展開やユーザー発言時は1〜2個、落ち着いた雑談は2〜4個、"
            "本当に静かで話題がない時は0個も可。ユーザー発言時は必ず1個以上）。"
            "説明口調・復唱・未来の捏造・定型相槌の連発を避ける。speakerは" + speakers + "。" + OUTPUT_SCHEMA
        )
    if method == "I":
        return (
            "【生成指示】発言数を優先度で動的に決める。ユーザー発言時は1〜2個で必ず即答、"
            "画面の大変化や失敗・成功時は1〜2個、落ち着いた雑談は2〜3個、"
            "静かな場面で話題がない時は0個（\"lines\":[]）も可。speakerは" + speakers + "。"
            "水増し・情報のない相槌だけの連発は禁止。" + OUTPUT_SCHEMA
        )
    if method == "J":
        return (
            "【生成指示】先読みと再計画を前提に、現在の画面観測と直前の変化だけで成立する即時発言を1〜2個生成する。"
            "未来の展開や次の画面を予測した発言は禁止。強い画面変化・ユーザー割込みが来たら破棄・再生成されてもよいよう、"
            "1発言目は特に短く状況に密着させる。speakerは" + speakers + "。ユーザー発言時は必ず1個以上。" + OUTPUT_SCHEMA
        )
    if method == "K":
        return (
            "【生成指示】2人の関係性と軽いユーモアを前面に出す。ボケとツッコミ、軽いからかい、"
            "相手の発言を受けた具体的な返しを入れ、説明口調を避ける。人格の差と関係性の距離感を保ち、"
            "ユーザー発言時は最初に直接反応する。speakerは" + speakers + "。2〜4個の短い発言。" + OUTPUT_SCHEMA
        )
    if method == "L":
        return (
            "【生成指示】統合最適化: 短く自然な文（各25文字以内目安）、人格と関係性を保ち、"
            "現在の画面観測・HUD・直前の変化に具体的に結びつけ、掛け合いと軽いユーモアを入れ、"
            "共有記憶は本当に関係がある時だけ最大1つ自然に使う。発言数は状況に応じて1〜4個"
            "（ユーザー発言・急展開は1〜2個、静かで話題がない時は0個も可、ユーザー発言時は必ず1個以上）。"
            "未来の捏造・復唱・説明口調・定型相槌の連発を避ける。speakerは" + speakers + "。" + OUTPUT_SCHEMA
        )
    raise ValueError(f"unknown method {method}")


def build_prompt(sc: dict[str, Any], method: str) -> str:
    return "\n\n".join([COMMON_RULES, _input_block(sc), _method_instruction(method, sc)])


def parse_output(text: str, mode: str) -> dict[str, Any]:
    """Strict fail-closed parser for {"lines":[{"speaker":..,"text":..}]}.

    No code-fence stripping or repair. Returns parse diagnostics and normalized lines.
    """
    raw = (text or "").strip()
    res = {"strict_parse": False, "error": None, "lines": [], "line_count": 0,
           "code_fence_present": "```" in raw, "meta_or_extra_keys": False}
    if not raw:
        res["error"] = "empty_output"; return res
    try:
        obj = json.loads(raw)
    except Exception as e:
        res["error"] = f"json_error:{type(e).__name__}"; return res
    if not isinstance(obj, dict):
        res["error"] = "not_object"; return res
    if set(obj.keys()) != {"lines"}:
        res["error"] = f"top_keys_mismatch:{sorted(obj.keys())}"; return res
    lines = obj.get("lines")
    if not isinstance(lines, list):
        res["error"] = "lines_not_list"; return res
    if len(lines) > 4:
        res["error"] = f"too_many_lines:{len(lines)}"; return res
    allowed = {"A"} if mode == "single" else {"A", "B"}
    parsed = []
    for i, item in enumerate(lines):
        if not isinstance(item, dict):
            res["error"] = f"line_{i}_not_object"; return res
        if set(item.keys()) != {"speaker", "text"}:
            res["meta_or_extra_keys"] = True
            res["error"] = f"line_{i}_keys_mismatch:{sorted(item.keys())}"; return res
        sp = item.get("speaker"); tx = item.get("text")
        if not isinstance(sp, str) or sp.strip() not in allowed:
            res["error"] = f"line_{i}_invalid_speaker:{sp!r}"; return res
        if not isinstance(tx, str) or not tx.strip():
            res["error"] = f"line_{i}_empty_text"; return res
        tx = tx.strip()
        if len(tx) > 60:
            res["error"] = f"line_{i}_text_too_long:{len(tx)}"; return res
        parsed.append({"speaker": sp.strip(), "text": tx})
    res.update({"strict_parse": True, "lines": parsed, "line_count": len(parsed)})
    return res


if __name__ == "__main__":
    import sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    sc = json.loads(open(root / "data" / "scenarios_a7.jsonl", encoding="utf-8").readline())
    print(build_prompt(sc, "H")[:1200])
