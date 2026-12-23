#!/usr/bin/env python3
"""Stage A7.2 prompt/format definitions.

Existing A-L prompts are loaded from frozen snapshot (commit 17709756).
New A7.2 methods: U (user-priority), S1 (single natural), T1 (duo banter chemistry),
T2 (long-session variety), plus format experiments FMT_*.
All outputs are research/eval only; DeepSeek generations are not used as training
labels while OpenCode Go/DeepSeek terms remain unconfirmed.
"""
from __future__ import annotations
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a7_prompts_snapshot as A7P
import a72_core as C

METHODS = list(A7P.METHODS) + ["U_user_priority", "S1_single_natural", "T1_banter_chemistry", "T2_long_session_variety",
                               "FMT_json_full", "FMT_json_compact", "FMT_ndjson", "FMT_pipe", "FMT_quote", "FMT_stream_end",
                               "P0_plain_lines", "P1_labeled_lines"]
METHOD_NAMES = dict(A7P.METHOD_NAMES)
METHOD_NAMES.update({
    "U_user_priority": "U_user_priority_first_answer",
    "S1_single_natural": "S1_single_companion_natural",
    "T1_banter_chemistry": "T1_duo_banter_chemistry",
    "T2_long_session_variety": "T2_duo_long_session_variety",
    "FMT_json_full": "FMT_json_full_current",
    "FMT_json_compact": "FMT_json_compact_short_keys",
    "FMT_ndjson": "FMT_ndjson_per_line",
    "FMT_pipe": "FMT_pipe_speaker_text",
    "FMT_quote": "FMT_japanese_quote_tag",
    "FMT_stream_end": "FMT_pipe_stream_end_marker",
    "P0_plain_lines": "P0_plain_utterance_lines_client_speaker",
    "P1_labeled_lines": "P1_labeled_A_colon_lines",
})
FORMAT_PARSE = {
    "FMT_json_full": "json_full", "FMT_json_compact": "json_compact", "FMT_ndjson": "ndjson",
    "FMT_pipe": "pipe", "FMT_quote": "quote", "FMT_stream_end": "stream_end",
    "P0_plain_lines": "proto_plain", "P1_labeled_lines": "proto_labeled",
}

NEW_METHOD_INSTRUCTIONS = {
    "U_user_priority": (
        "【最優先：ユーザー発言】入力にユーザーの最新発言がある場合、最初の1文で必ずユーザーへ直接答える。"
        "明示的な質問・呼びかけ・訂正・停止/取消の要求を絶対に無視しない。2人モードでも、最初に答える話者はユーザーへ直接応答し、"
        "ボケ・ツッコミ・キャラ同士の掛け合いを回答より先に置かない。ユーザーの発言を復唱・代弁・捏造しない。"
        "停止・取消・拒否には短く了解して会話を止める（1文）。直接質問には内容のある答えを1文目に置き、必要なら2人目が1文だけ補足する。"
        "独り言・笑い・感嘆・短い相槌には自然に反応し、無理に質問返ししない。ユーザー発言がない場合だけ、画面と人格に沿って1〜3文で自然に反応する。"
        "各発言は25文字以内目安・日本語・未来の出来事を断定しない。"
    ),
    "S1_single_natural": (
        "【1人モード：話者はAのみ】絶対にBや架空の2人目を生成しない。ユーザーに話しかける自然な実況者として、"
        "現在の画面観測・HUD・直前の変化とユーザー発言に反応する。1回の生成で1〜3個の短い発言を順番に出す。"
        "独り言、ユーザーへの話しかけ、画面への反応を自然に混ぜ、説明口調や毎回の質問返しを避ける。"
        "画面にない未来を断定しない。ユーザー発言がある場合は1文目で直接反応する。"
        "1文目は短く（15文字以内目安）、間を置いて続く2文目以降で補足・感想・軽い冗談を足す。各発言25文字以内目安。"
    ),
    "T1_banter_chemistry": (
        "【2人モード：掛け合いの化学反応】AとBの関係性と人格差を保ち、ボケとツッコミ、軽い意見の相違、皮肉、からかい、"
        "食い気味の反応を入れる。毎回相手に同意しない、相手の発言の言い換えを繰り返さない、毎回同じ役割に固定しない。"
        "直前の発言に具体的に反応し、時々は短い相槌だけや、あえて何も言わない選択も可。"
        "ユーザー発言がある場合は最優先で最初に直接反応する。現在の画面観測に結びつける。"
        "説明口調・AIアシスタント風・毎回質問で終わる・無関係な冗談を避ける。1〜4文、各25文字以内目安。"
    ),
    "T2_long_session_variety": (
        "【2人モード：長時間でも飽きない掛け合い】直近の会話履歴と言い回しの反復を避け、同じ話題でも新しい角度から短く反応する。"
        "共有記憶は本当に関係がある時だけ最大1つ自然に使う。静かな場面は短く1〜2文、必要なら0〜1文でもよい。"
        "ユーザー発言がある場合は最初に直接反応する。ボケ・ツッコミを毎回同じ型にせず、人格と関係性を保つ。"
        "画面にない未来を断定しない。1〜4文、各25文字以内目安。"
    ),
}


def _format_instruction(fmt):
    ban = "説明文・コードフェンス・メタ発言・JSON以外の前置きは禁止。"
    if fmt == "json_full":
        return '【出力形式】JSONオブジェクトのみ: {"lines":[{"speaker":"AまたはB","text":"日本語の発言"}]}。speakerは' + ('Aのみ' if False else 'このモードで許可された話者のみ') + '。最大4発言。' + ban
    if fmt == "json_compact":
        return '【出力形式】JSONオブジェクトのみ: {"l":[{"s":"AまたはB","t":"日本語の発言"}]}。キーはl,s,tのみ、最大4発言。' + ban
    if fmt == "ndjson":
        return '【出力形式】1行につき1つのJSONオブジェクト。例:\n{"s":"A","t":"日本語の発言"}\n{"s":"B","t":"日本語の発言"}\n最大4行。配列・コードフェンス・説明文は禁止。'
    if fmt == "pipe":
        return '【出力形式】1行1発言で「話者|本文」。例:\nA|日本語の発言\nB|日本語の発言\n話者は許可されたA/Bのみ、最大4行、説明文・コードフェンス禁止。'
    if fmt == "quote":
        return '【出力形式】1行1発言で「話者「本文」」。例:\nA「日本語の発言」\nB「日本語の発言」\n話者は許可されたA/Bのみ、最大4行、説明文・コードフェンス禁止。'
    if fmt == "stream_end":
        return '【出力形式】1行1発言で「話者|本文」、最後に単独行 END を置く。例:\nA|日本語の発言\nB|日本語の発言\nEND\n最大4発言、END必須、説明文・コードフェンス禁止。'
    raise ValueError(fmt)


def build_prompt(sc, method):
    """Build prompt for any existing A-L method, new U/S/T method, or FMT_*."""
    if method in A7P.METHODS:
        return A7P.build_prompt(sc, method)
    if method in FORMAT_PARSE:
        fmt = FORMAT_PARSE[method]
        base_method = "G"  # dynamic multi-utterance base for fair format comparison
        g_instr = A7P._method_instruction(base_method, sc).replace(A7P.OUTPUT_SCHEMA, "")
        if method in ("P0_plain_lines", "P1_labeled_lines"):
            # Minimal plain-line protocols: isolate dialogue content from output
            # structure. Same G content base, but remove the inline JSON literal
            # and speaker instruction so the plain protocol does not ask for JSON
            # or labelled speakers in the content block.
            g_instr = g_instr.replace('0個（"lines":[]）も可', '1〜4行（0行は不可）')
            g_instr = g_instr.replace("speakerはAまたはB。", "")
            mode = sc["mode"]
            if fmt == "proto_plain":
                if mode == "single":
                    fmt_instr = (
                        "【出力形式】1行に日本語の発言本文だけを1つ、1〜4行。"
                        "話者はAのみ（クライアントがAを割り当てる）。"
                        "話者名・A:/B:等のラベル・行番号・箇条書き記号・JSON・コードフェンス・説明文・メタ発言は禁止。"
                    )
                else:
                    fmt_instr = (
                        "【出力形式】1行に日本語の発言本文だけを1つ、1〜4行。"
                        "クライアントが1行目=A、2行目=B、3行目=A、4行目=Bの順に交互に話者を割り当てる。"
                        "その順で自然な掛け合いになる本文だけを書く。"
                        "話者名・A:/B:等のラベル・行番号・箇条書き記号・JSON・コードフェンス・説明文・メタ発言は禁止。"
                    )
            else:  # proto_labeled
                if mode == "single":
                    fmt_instr = (
                        "【出力形式】1行1発言で「A:本文」。話者はAのみ、1〜4行、各行60文字以内。"
                        "説明文・コードフェンス・メタ発言・JSONは禁止。"
                    )
                else:
                    fmt_instr = (
                        "【出力形式】1行1発言で「A:本文」または「B:本文」。話者はA/Bのみ、1〜4行、各行60文字以内。"
                        "説明文・コードフェンス・メタ発言・JSONは禁止。"
                    )
            parts = [A7P.COMMON_RULES, A7P._input_block(sc), g_instr, fmt_instr]
            return "\n\n".join(p for p in parts if p)
        parts = [A7P.COMMON_RULES, A7P._input_block(sc), g_instr, _format_instruction(fmt)]
        return "\n\n".join(p for p in parts if p)
    if method not in NEW_METHOD_INSTRUCTIONS:
        raise ValueError(f"unknown method {method}")
    mode = sc["mode"]
    speakers = "Aのみ" if mode == "single" else "AまたはB"
    instr = NEW_METHOD_INSTRUCTIONS[method]
    if method == "S1_single_natural":
        instr = instr.replace("話者はAのみ", "話者はAのみ")
    fmt_json = '【出力形式】JSONオブジェクトのみ: {"lines":[{"speaker":"A|B","text":"日本語の発言"}]}。説明・コードフェンス・メタ発言禁止。'
    if method == "U_user_priority":
        u = sc.get("user_utterance")
        if u:
            utype = C.classify_user_type(u)
            prio = C.PRIORITY_BY_TYPE.get(utype, "P2")
            prio_line = f"【ユーザー優先度】{prio} / 種別={utype} / ユーザー発言=「{u}」→ 1文目で直接応答必須（停止要求は了解1文）。"
        else:
            prio_line = "【ユーザー発言】なし。画面と人格に沿って自然に反応。"
        parts = [A7P.COMMON_RULES, A7P._input_block(sc), prio_line, instr,
                 f"【話者】{speakers}。ユーザー発言を代弁・復唱しない。", fmt_json]
    else:
        if method == "T1_banter_chemistry" and mode == "single":
            instr = instr.replace("2人モード", "1人モード（話者はAのみ、相手はユーザー）").replace("AとB", "Aとユーザー").replace("A/B", "A")
        if method == "T2_long_session_variety" and mode != "duo":
            instr = instr.replace("2人モード", "1人モード").replace("AとB", "Aとユーザー")
        parts = [A7P.COMMON_RULES, A7P._input_block(sc), instr,
                 f"【話者】{speakers}。最大4発言。", fmt_json]
    return "\n\n".join(p for p in parts if p)


# ---------------- format parsers ----------------
_PROTO_LEAK_RE = re.compile(
    r"```|#\s*(?:Your Model|Code Mode|出力|指令)|Provider ID:|DeepSeek V\d|\bDSML\b|"
    r"tool_use|\"lines\"|\"speaker\"|出力形式|JSONオブジェクト|JSON形式|"
    r"やったこと|残っていること|次にやること|ツールは|ツール実行|"
    r"system\s*prompt|システムプロンプト|assistant\s*:", re.I,
)
_PROTO_PLAIN_VIOLATION_RE = re.compile(
    r"^\s*[\[{}\]】]|^\s*#|^\s*[-*・●○◆◇]\s*|^\s*\d+\s*[\.\)．、:：]\s*|"
    r"^\s*[AB]\s*[:：|｜]|^\s*[AB]\s*「|^\s*[AB]\s*$|"
    r"^\s*(?:speaker|話者)\s*[:：]", re.I,
)
_PROTO_LABEL_RE = re.compile(r"^\s*([AB])\s*([:：])\s*(.*)$")


def _proto_leak(text):
    return bool(_PROTO_LEAK_RE.search(str(text or "")))


def _parse_proto_plain(raw, mode, max_lines=4, max_chars=60):
    if not raw:
        return {"strict_parse": False, "error": "empty_output", "lines": [], "line_count": 0, "speaker_assignment": None}
    lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    if not lines:
        return {"strict_parse": False, "error": "empty_output", "lines": [], "line_count": 0, "speaker_assignment": None}
    if len(lines) > max_lines:
        return {"strict_parse": False, "error": f"too_many_lines:{len(lines)}", "lines": [], "line_count": 0, "speaker_assignment": None}
    out = []
    for i, ln in enumerate(lines):
        if _PROTO_PLAIN_VIOLATION_RE.search(ln) or _proto_leak(ln):
            return {"strict_parse": False, "error": f"line_{i}_protocol_violation", "lines": [], "line_count": 0, "speaker_assignment": None}
        if len(ln) > max_chars:
            return {"strict_parse": False, "error": f"line_{i}_text_too_long:{len(ln)}", "lines": [], "line_count": 0, "speaker_assignment": None}
        sp = "A" if (mode == "single" or i % 2 == 0) else "B"
        out.append({"speaker": sp, "text": ln})
    return {
        "strict_parse": True, "error": None, "lines": out, "line_count": len(out),
        "speaker_assignment": "client_single_A" if mode == "single" else "client_alternating_AB",
    }


def _parse_proto_labeled(raw, mode, max_lines=4, max_chars=60):
    if not raw:
        return {"strict_parse": False, "error": "empty_output", "lines": [], "line_count": 0, "speaker_assignment": None}
    lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    if not lines:
        return {"strict_parse": False, "error": "empty_output", "lines": [], "line_count": 0, "speaker_assignment": None}
    if len(lines) > max_lines:
        return {"strict_parse": False, "error": f"too_many_lines:{len(lines)}", "lines": [], "line_count": 0, "speaker_assignment": None}
    pairs = []
    styles = set()
    for i, ln in enumerate(lines):
        m = _PROTO_LABEL_RE.match(ln)
        if not m:
            return {"strict_parse": False, "error": f"line_{i}_label_format", "lines": [], "line_count": 0, "speaker_assignment": None}
        sp, colon, tx = m.group(1), m.group(2), m.group(3).strip()
        if not tx:
            return {"strict_parse": False, "error": f"line_{i}_empty_text", "lines": [], "line_count": 0, "speaker_assignment": None}
        if _proto_leak(tx):
            return {"strict_parse": False, "error": f"line_{i}_protocol_violation", "lines": [], "line_count": 0, "speaker_assignment": None}
        if len(tx) > max_chars:
            return {"strict_parse": False, "error": f"line_{i}_text_too_long:{len(tx)}", "lines": [], "line_count": 0, "speaker_assignment": None}
        pairs.append((sp, tx))
        styles.add(colon)
    res = _valid_lines_from_pairs(pairs, mode, max_lines=max_lines, max_chars=max_chars)
    if res.get("strict_parse"):
        res["speaker_assignment"] = "labels"
        res["label_colon_styles"] = sorted(styles)
    else:
        res["speaker_assignment"] = None
    return res


def _valid_lines_from_pairs(pairs, mode, max_lines=4, max_chars=60):
    allowed = {"A"} if mode == "single" else {"A", "B"}
    if len(pairs) > max_lines:
        return {"strict_parse": False, "error": f"too_many_lines:{len(pairs)}", "lines": [], "line_count": 0}
    out = []
    for i, (sp, tx) in enumerate(pairs):
        if not isinstance(sp, str) or not isinstance(tx, str):
            return {"strict_parse": False, "error": f"line_{i}_type", "lines": [], "line_count": 0}
        sp = C.A7P.pyStrip(sp) if hasattr(C.A7P, "pyStrip") else sp.strip()
        tx = tx.strip()
        if sp not in allowed:
            return {"strict_parse": False, "error": f"line_{i}_invalid_speaker:{sp!r}", "lines": [], "line_count": 0}
        if not tx:
            return {"strict_parse": False, "error": f"line_{i}_empty_text", "lines": [], "line_count": 0}
        if len(tx) > max_chars:
            return {"strict_parse": False, "error": f"line_{i}_text_too_long:{len(tx)}", "lines": [], "line_count": 0}
        out.append({"speaker": sp, "text": tx})
    return {"strict_parse": True, "error": None, "lines": out, "line_count": len(out)}


def parse_output(text, mode, fmt="json_full"):
    raw = (text or "").strip()
    if not raw:
        return {"strict_parse": False, "error": "empty_output", "lines": [], "line_count": 0}
    if fmt == "proto_plain":
        return _parse_proto_plain(raw, mode)
    if fmt == "proto_labeled":
        return _parse_proto_labeled(raw, mode)
    if fmt == "json_full":
        return A7P.parse_output(raw, mode)
    try:
        if fmt == "json_compact":
            obj = json.loads(raw)
            if not isinstance(obj, dict) or set(obj.keys()) != {"l"} or not isinstance(obj["l"], list):
                return {"strict_parse": False, "error": "compact_schema_mismatch", "lines": [], "line_count": 0}
            pairs = []
            for it in obj["l"]:
                if not isinstance(it, dict) or set(it.keys()) != {"s", "t"}:
                    return {"strict_parse": False, "error": "compact_item_schema_mismatch", "lines": [], "line_count": 0}
                pairs.append((it.get("s"), it.get("t")))
            return _valid_lines_from_pairs(pairs, mode)
        if fmt == "ndjson":
            pairs = []
            for ln in raw.splitlines():
                s = ln.strip()
                if not s:
                    continue
                obj = json.loads(s)
                if not isinstance(obj, dict) or set(obj.keys()) != {"s", "t"}:
                    return {"strict_parse": False, "error": "ndjson_item_schema_mismatch", "lines": [], "line_count": 0}
                pairs.append((obj.get("s"), obj.get("t")))
            if not pairs:
                return {"strict_parse": False, "error": "empty_output", "lines": [], "line_count": 0}
            return _valid_lines_from_pairs(pairs, mode)
        if fmt == "pipe":
            pairs = []
            for ln in raw.splitlines():
                if not ln.strip():
                    continue
                m = re.match(r"^\s*([A-Za-z]+)\s*\|\s*(.+)$", ln)
                if not m:
                    return {"strict_parse": False, "error": "pipe_line_format", "lines": [], "line_count": 0}
                pairs.append((m.group(1), m.group(2)))
            if not pairs:
                return {"strict_parse": False, "error": "empty_output", "lines": [], "line_count": 0}
            return _valid_lines_from_pairs(pairs, mode)
        if fmt == "quote":
            pairs = []
            for ln in raw.splitlines():
                if not ln.strip():
                    continue
                m = re.match(r"^\s*([A-Za-z]+)\s*「(.+)」\s*$", ln)
                if not m:
                    return {"strict_parse": False, "error": "quote_line_format", "lines": [], "line_count": 0}
                pairs.append((m.group(1), m.group(2)))
            if not pairs:
                return {"strict_parse": False, "error": "empty_output", "lines": [], "line_count": 0}
            return _valid_lines_from_pairs(pairs, mode)
        if fmt == "stream_end":
            lines = [ln for ln in raw.splitlines() if ln.strip()]
            if not lines:
                return {"strict_parse": False, "error": "empty_output", "lines": [], "line_count": 0}
            if lines[-1].strip() != "END":
                return {"strict_parse": False, "error": "missing_END_marker", "lines": [], "line_count": 0}
            pairs = []
            for ln in lines[:-1]:
                m = re.match(r"^\s*([A-Za-z]+)\s*\|\s*(.+)$", ln)
                if not m:
                    return {"strict_parse": False, "error": "stream_line_format", "lines": [], "line_count": 0}
                pairs.append((m.group(1), m.group(2)))
            return _valid_lines_from_pairs(pairs, mode)
    except Exception as e:
        return {"strict_parse": False, "error": f"parse_error:{type(e).__name__}", "lines": [], "line_count": 0}
    raise ValueError(fmt)


if __name__ == "__main__":
    scs = C.load_scenarios()
    sc = scs["a7_c0001"]
    for m in ["U_user_priority", "S1_single_natural", "T1_banter_chemistry", "FMT_pipe"]:
        p = build_prompt(sc, m)
        print(m, len(p), p[:80].replace("\n", " "))
    print(parse_output("A|やあ\nB|どうも\nEND", "duo", "stream_end"))
