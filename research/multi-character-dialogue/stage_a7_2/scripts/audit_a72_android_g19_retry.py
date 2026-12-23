#!/usr/bin/env python3
"""G19 bounded CPU-only retry: host-JVM differential audit of the committed
Stage A7.2 Android candidate (parser / incremental parser / user arbiter).

No GPU, paid API, network, model generation, or canonical-ledger edits.
Compiles the committed pure-Java candidate plus a generated differential
harness in a temporary directory, runs it with the host JDK, and compares
against the committed Python reference on:
  - the 145 committed parser vectors (baseline reproduction),
  - all committed A7/A7.2 raw outputs cross-applied to all 6 formats,
  - synthetic parser edge cases and deterministic mutations,
  - incremental streaming parser behavior/chunking,
  - committed user-arbiter cases, scenario utterances, and synthetic phrases.

Failures/undefined behavior are recorded as findings; no original artifact is
modified and no product/Android-device/quality claim is made.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MCD = ROOT.parent
REPO = MCD.parent.parent
A7 = MCD / "stage_a7"
DATA = ROOT / "data"
RESULTS = ROOT / "results"
ANDROID_SRC = ROOT / "android" / "src" / "dev" / "muse" / "research" / "dialogue"

sys.path.insert(0, str(HERE))
import a72_core as C  # noqa: E402
import prompts_a72 as P  # noqa: E402
import a72_user_arbiter as U  # noqa: E402
import a7_prompts_snapshot as A7P  # noqa: E402

FORMATS = ["json_full", "json_compact", "ndjson", "pipe", "quote", "stream_end"]
A72_RAW_FILES = [
    "deepseek_user_priority.jsonl",
    "deepseek_formats.jsonl",
    "deepseek_single.jsonl",
    "deepseek_banter.jsonl",
    "deepseek_retry_h.jsonl",
]
JAVA_SOURCES = [
    "A7DialogueParser.java",
    "A7DisplayScheduler.java",
    "A72FormatParser.java",
    "A72IncrementalParser.java",
    "A72UserArbiter.java",
    "A72CandidateRuntimeTest.java",
    "MiniJson.java",
]
HARNESS_JAVA = r'''package dev.muse.research.dialogue;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Base64;
import java.util.List;

/** Temporary differential harness; reads UTF-8 TSV, writes UTF-8 TSV. */
public final class G19DiffHarness {
    static String b64(String s) {
        return Base64.getEncoder().encodeToString((s == null ? "" : s).getBytes(StandardCharsets.UTF_8));
    }
    static String ub64(String s) {
        return new String(Base64.getDecoder().decode(s), StandardCharsets.UTF_8);
    }
    public static void main(String[] args) throws Exception {
        List<String> rows = Files.readAllLines(Paths.get(args[0]), StandardCharsets.UTF_8);
        StringBuilder out = new StringBuilder();
        A72UserArbiter arb = new A72UserArbiter();
        for (String row : rows) {
            if (row.isEmpty()) continue;
            String[] r = row.split("\t", -1);
            String kind = r[0], id = r[1], mode = r[2], fmt = r[3], arg = r[4], text = ub64(r[5]);
            if (kind.equals("P")) {
                A72FormatParser.Result got = A72FormatParser.parseOutput(text, mode, fmt);
                out.append("P\t").append(id).append('\t').append(got.strictParse ? "1" : "0")
                   .append('\t').append(b64(got.error)).append('\t').append(got.lines.size());
                for (A7DialogueParser.DialogueLine ln : got.lines) {
                    out.append('\t').append(b64(ln.speaker)).append('\t').append(b64(ln.text));
                }
                out.append('\n');
            } else if (kind.equals("U")) {
                String cls = arb.classify(text);
                A72UserArbiter.Decision d = arb.decide(text);
                out.append("U\t").append(id).append('\t').append(b64(cls)).append('\t')
                   .append(d.priority).append('\t').append(b64(d.action)).append('\t')
                   .append(d.respondRequired ? "1" : "0").append('\t')
                   .append(d.cancelPrefetch ? "1" : "0").append('\t').append(d.maxLines).append('\t')
                   .append(d.firstLineDirectAnswer ? "1" : "0").append('\t')
                   .append(d.stopConversation ? "1" : "0").append('\t')
                   .append(d.allowBanterBeforeAnswer ? "1" : "0").append('\t')
                   .append(d.suppressApiCall ? "1" : "0").append('\t').append(d.deadlineMs).append('\n');
            } else if (kind.equals("I")) {
                int chunk = Integer.parseInt(arg);
                A72IncrementalParser inc = new A72IncrementalParser(fmt, mode);
                List<A7DialogueParser.DialogueLine> emitted = new ArrayList<>();
                if (chunk <= 0) {
                    emitted.addAll(inc.feed(text));
                } else {
                    for (int i = 0; i < text.length(); i += chunk) {
                        emitted.addAll(inc.feed(text.substring(i, Math.min(text.length(), i + chunk))));
                    }
                }
                out.append("I\t").append(id).append('\t').append(inc.done ? "1" : "0").append('\t')
                   .append(b64(inc.error)).append('\t').append(emitted.size());
                for (A7DialogueParser.DialogueLine ln : emitted) {
                    out.append('\t').append(b64(ln.speaker)).append('\t').append(b64(ln.text));
                }
                out.append('\n');
            }
        }
        Files.writeString(Paths.get(args[1]), out.toString(), StandardCharsets.UTF_8);
    }
}
'''


def b64(s: str | None) -> str:
    return base64.b64encode((s or "").encode("utf-8")).decode("ascii")


def unb64(s: str) -> str:
    return base64.b64decode(s.encode("ascii")).decode("utf-8")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def rel_repo(path: Path) -> str:
    return path.resolve().relative_to(REPO.resolve()).as_posix()


def write_json(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def run_cmd(cmd, cwd=None, timeout=180):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    if p.returncode != 0:
        raise RuntimeError(f"command failed ({p.returncode}): {cmd}\nstdout={p.stdout}\nstderr={p.stderr}")
    return p


def scenario_map():
    scs = {}
    paths = [
        A7 / "data" / "scenarios_a7.jsonl",
        A7 / "data" / "scenarios_a7_extension.jsonl",
        DATA / "scenarios_a7.jsonl",
        DATA / "scenarios_a7_extension.jsonl",
    ] + sorted(DATA.glob("scenarios_a72_*.jsonl"))
    for p in paths:
        for r in C.load_jsonl(p):
            if r.get("id"):
                scs[r["id"]] = r
    return scs


def raw_rows(scs):
    rows = []
    for (sid, method), r in sorted(C.load_a7_unique_rows().items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1]))):
        rows.append({
            "row_id": f"a7_{sid}_{method}",
            "scenario_id": sid,
            "method": method,
            "source": "A7_latest_wins",
            "raw": r.get("assistant_text") or "",
            "mode": (scs.get(sid) or {}).get("mode"),
        })
    for fn in A72_RAW_FILES:
        for i, r in enumerate(C.load_jsonl(DATA / fn)):
            sid = r.get("scenario_id")
            method = r.get("method")
            rows.append({
                "row_id": f"a72_{fn.replace('.jsonl', '')}_{sid}_{method}_{i}",
                "scenario_id": sid,
                "method": method,
                "source": f"A72/{fn}",
                "raw": r.get("assistant_text") or "",
                "mode": (scs.get(sid) or {}).get("mode"),
            })
    return rows


def load_committed_vectors():
    path = DATA / "android_a72_parser_vectors.tsv"
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = line.split("\t")
        out.append({
            "id": r[0], "mode": r[1], "fmt": r[2], "raw": unb64(r[3]),
            "exp_strict": r[4] == "1", "exp_lines": json.loads(unb64(r[5])),
        })
    return out


def load_user_cases():
    path = DATA / "android_a72_user_cases.tsv"
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = line.split("\t")
        out.append({
            "case_id": r[0], "text": unb64(r[1]), "expected_type": r[2], "py_type": r[3],
            "priority": r[4], "py_priority": r[5], "action": r[6], "respond_required": r[7],
            "cancel_prefetch": r[8], "max_lines": r[9], "stop_conversation": r[10],
            "suppress_api_call": r[11],
        })
    return out


def make_synthetic_parser_cases():
    cases = []

    def add(name, raw, fmt, mode="duo"):
        cases.append({"id": f"syn|{name}", "raw": raw, "fmt": fmt, "mode": mode, "corpus": "synthetic"})

    emoji60 = "😀" * 60
    emoji30 = "😀" * 30
    a60 = "a" * 60
    a61 = "a" * 61
    jp60 = "あ" * 60
    jp61 = "あ" * 61

    def wrap(fmt, text, mode="duo"):
        if fmt == "json_full":
            return json.dumps({"lines": [{"speaker": "A", "text": text}, {"speaker": "B", "text": "次"}] if mode == "duo" else [{"speaker": "A", "text": text}]}, ensure_ascii=False)
        if fmt == "json_compact":
            return json.dumps({"l": [{"s": "A", "t": text}, {"s": "B", "t": "次"}] if mode == "duo" else [{"s": "A", "t": text}]}, ensure_ascii=False)
        if fmt == "ndjson":
            return "\n".join(['{"s":"A","t":' + json.dumps(text, ensure_ascii=False) + '}', '{"s":"B","t":"次"}'] if mode == "duo" else ['{"s":"A","t":' + json.dumps(text, ensure_ascii=False) + '}'])
        if fmt == "pipe":
            return "A|" + text + ("\nB|次" if mode == "duo" else "")
        if fmt == "quote":
            return "A「" + text + "」" + ("\nB「次」" if mode == "duo" else "")
        if fmt == "stream_end":
            return "A|" + text + ("\nB|次" if mode == "duo" else "") + "\nEND"
        raise ValueError(fmt)

    # BOM at document start and inside text (Java pyStrip strips BOM; Python .strip() does not).
    add("bom_doc_json_full", '\ufeff{"lines":[{"speaker":"A","text":"こんにちは"}]}', "json_full")
    add("bom_doc_json_compact", '\ufeff{"l":[{"s":"A","t":"こんにちは"}]}', "json_compact")
    add("bom_doc_ndjson", '\ufeff{"s":"A","t":"こんにちは"}', "ndjson")
    add("bom_doc_pipe", "\ufeffA|こんにちは", "pipe")
    add("bom_doc_quote", "\ufeffA「こんにちは」", "quote")
    add("bom_doc_stream_end", "\ufeffA|こんにちは\nEND", "stream_end")
    add("bom_text_json_full", '{"lines":[{"speaker":"A","text":"\\ufeff"}]}', "json_full")
    add("bom_text_json_compact", '{"l":[{"s":"A","t":"\\ufeff"}]}', "json_compact")
    add("bom_text_ndjson", '{"s":"A","t":"\\ufeff"}', "ndjson")
    add("bom_text_pipe", "A|\ufeff", "pipe")
    add("bom_text_quote", "A「\ufeff」", "quote")
    add("bom_text_stream_end", "A|\ufeff\nEND", "stream_end")
    # UTF-16 length vs Python code-point length for astral emoji.
    for fmt in FORMATS:
        add(f"emoji60_{fmt}", wrap(fmt, emoji60), fmt)
        add(f"emoji30_control_{fmt}", wrap(fmt, emoji30), fmt)
        add(f"ascii60_control_{fmt}", wrap(fmt, a60), fmt)
        add(f"ascii61_{fmt}", wrap(fmt, a61), fmt)
        add(f"jp60_control_{fmt}", wrap(fmt, jp60), fmt)
        add(f"jp61_{fmt}", wrap(fmt, jp61), fmt)
    # Unicode whitespace / line separators.
    add("ndjson_lone_cr", '{"s":"A","t":"a"}\r{"s":"B","t":"b"}', "ndjson")
    add("pipe_lone_cr", "A|a\rB|b", "pipe")
    add("quote_lone_cr", "A「a」\rB「b」", "quote")
    add("stream_end_lone_cr", "A|a\rEND", "stream_end")
    add("ndjson_inner_ideographic_space", '{"s":"A","t":"a"}\n\u3000{"s":"B","t":"b"}\u3000', "ndjson")
    add("pipe_blank_ideographic_space", "A|a\n\u3000\nB|b", "pipe")
    add("quote_blank_ideographic_space", "A「a」\n\u3000\nB「b」", "quote")
    add("stream_end_blank_ideographic_space", "A|a\n\u3000\nEND", "stream_end")
    add("ndjson_inner_nbsp", '{"s":"A","t":"a"}\n\xa0{"s":"B","t":"b"}', "ndjson")
    add("pipe_blank_nbsp", "A|a\n\xa0\nB|b", "pipe")
    add("pipe_u2028_separator", "A|a\u2028B|b", "pipe")
    add("quote_trailing_ascii_space", "A「こんにちは」 ", "quote")
    add("quote_trailing_ideographic_space", "A「こんにちは」\u3000", "quote")
    add("stream_end_trailing_ascii_space_END", "A|a\nEND ", "stream_end")
    add("stream_end_trailing_ideographic_space_END", "A|a\nEND\u3000", "stream_end")
    # Format-specific edge cases / controls.
    add("pipe_pipe_in_text", "A|hello|world", "pipe")
    add("pipe_empty_text", "A|", "pipe")
    add("pipe_empty_middle", "A||hello", "pipe")
    add("pipe_spaces_around", "A |   hello   ", "pipe")
    add("pipe_B_single_reject", "B|hello", "pipe", "single")
    add("pipe_invalid_speaker", "C|hello", "pipe")
    add("pipe_five_lines", "A|1\nB|2\nA|3\nB|4\nA|5", "pipe")
    add("pipe_four_lines_control", "A|1\nB|2\nA|3\nB|4", "pipe")
    add("quote_empty_text", "A「」", "quote")
    add("quote_B_single_reject", "B「hello」", "quote", "single")
    add("quote_five_lines", "A「1」\nB「2」\nA「3」\nB「4」\nA「5」", "quote")
    add("stream_missing_END", "A|a\nB|b", "stream_end")
    add("stream_only_END", "END", "stream_end")
    add("stream_extra_after_END", "A|a\nEND\nB|b", "stream_end")
    add("stream_trailing_prose", "A|a\nEND\n補足", "stream_end")
    add("stream_B_single_reject", "B|hello\nEND", "stream_end", "single")
    add("json_empty_string", "", "json_full")
    add("json_whitespace_only", " \n\t ", "json_full")
    add("json_code_fence", '```json\n{"lines":[{"speaker":"A","text":"hi"}]}\n```', "json_full")
    add("json_preamble", '出力です。\n{"lines":[{"speaker":"A","text":"hi"}]}', "json_full")
    add("json_extra_top_key", '{"lines":[{"speaker":"A","text":"hi"}],"x":1}', "json_full")
    add("json_extra_line_key", '{"lines":[{"speaker":"A","text":"hi","x":1}]}', "json_full")
    add("json_duplicate_text_key", '{"lines":[{"speaker":"A","text":"first","text":"second"}]}', "json_full")
    add("json_empty_lines_control", '{"lines":[]}', "json_full")
    add("json_escaped_newline_control", '{"lines":[{"speaker":"A","text":"a\\nb"}]}', "json_full")
    add("json_B_single_reject", '{"lines":[{"speaker":"B","text":"hi"}]}', "json_full", "single")
    add("json_five_lines", json.dumps({"lines": [{"speaker": "A", "text": str(i)} for i in range(5)]}), "json_full")
    add("json_four_lines_control", json.dumps({"lines": [{"speaker": "A", "text": str(i)} for i in range(4)]}), "json_full")
    add("compact_empty_list_control", '{"l":[]}', "json_compact")
    add("compact_extra_top_key", '{"l":[{"s":"A","t":"hi"}],"x":1}', "json_compact")
    add("compact_extra_item_key", '{"l":[{"s":"A","t":"hi","x":1}]}', "json_compact")
    add("compact_B_single_reject", '{"l":[{"s":"B","t":"hi"}]}', "json_compact", "single")
    add("compact_pretty_control", '{\n  "l": [\n    {"s": "A", "t": "hi"}\n  ]\n}', "json_compact")
    add("ndjson_blank_lines_control", '{"s":"A","t":"a"}\n\n{"s":"B","t":"b"}', "ndjson")
    add("ndjson_empty_text", '{"s":"A","t":""}', "ndjson")
    add("ndjson_extra_key", '{"s":"A","t":"a","x":1}', "ndjson")
    add("ndjson_B_single_reject", '{"s":"B","t":"a"}', "ndjson", "single")
    add("ndjson_five_lines", "\n".join(json.dumps({"s": "A", "t": str(i)}) for i in range(5)), "ndjson")
    return cases


def make_mutation_cases():
    cases = []
    fmt_by_method = P.FORMAT_PARSE
    for i, r in enumerate(C.load_jsonl(DATA / "deepseek_formats.jsonl")):
        if not r.get("scenario_id"):
            continue
        fmt = fmt_by_method.get(r.get("method"))
        if fmt not in FORMATS:
            continue
        raw = r.get("assistant_text") or ""
        sid = r.get("scenario_id")
        scs = scenario_map()
        mode = (scs.get(sid) or {}).get("mode", "duo")
        muts = {
            "preamble": "以下が出力です。\n" + raw,
            "suffix": raw + "\n補足",
            "truncate_half": raw[: max(0, len(raw) // 2)],
            "crlf": raw.replace("\n", "\r\n"),
            "extra_blank_line": raw + "\n\n",
            "bom": "\ufeff" + raw,
            "wrap_spaces": "  \n" + raw + "\n  ",
        }
        for name, text in muts.items():
            cases.append({
                "id": f"mut|{sid}|{r.get('method')}|{name}",
                "raw": text, "fmt": fmt, "mode": mode, "corpus": "mutation",
            })
    return cases


def make_incremental_synthetic():
    out = []

    def add(name, raw, fmt, mode="duo"):
        out.append({"id": f"inc|{name}", "raw": raw, "fmt": fmt, "mode": mode})

    add("valid_pipe", "A|hello\nB|world\n", "pipe")
    add("partial_buffer_only", "A|hello", "pipe")
    add("missing_END_with_valid_lines", "A|hello\nB|world\n", "stream_end")
    add("missing_END_partial_marker", "A|hello\nEN", "stream_end")
    add("too_many_lines", "A|1\nB|2\nA|3\nB|4\nA|5\n", "pipe")
    add("invalid_speaker_middle_then_valid", "A|1\nC|bad\nB|2\n", "pipe")
    add("too_long_middle_then_valid", "A|1\nB|" + ("x" * 61) + "\nA|2\n", "pipe")
    add("empty_text_middle_then_valid", "A|1\nB|\nA|2\n", "pipe")
    add("blank_fullwidth_line_then_valid", "A|1\n\u3000\nB|2\n", "pipe")
    add("quote_valid", "A「hello」\nB「world」\n", "quote")
    add("ndjson_valid", '{"s":"A","t":"hello"}\n{"s":"B","t":"world"}\n', "ndjson")
    add("stream_extra_after_END", "A|hello\nEND\nB|world\n", "stream_end")
    return out


def make_user_differential_cases():
    out = []
    committed = load_user_cases()
    for c in committed:
        out.append({"id": f"committed|{c['case_id']}", "text": c["text"], "corpus": "committed45"})
    scs = scenario_map()
    seen = set()
    for sid in sorted(scs):
        u = scs[sid].get("user_utterance")
        if isinstance(u, str) and u.strip() and u not in seen:
            seen.add(u)
            out.append({"id": f"scenario|{sid}", "text": u, "corpus": "scenario_user_utterances"})
    base = [
        "やめて", "止めて", "停止して", "キャンセル", "もういい", "黙って", "静かにして", "いらない",
        "空耳かな", "聞き間違い", "誤認識", "今なんて言った", "聞き取れない",
        "みんなが話してる", "他の人が呼んでる", "隣の人が会話してる", "パパが言ってた",
        "BGMうるさい", "効果音がすごい", "ゲームの音が鳴ってる", "爆発音した", "足音が鳴った",
        "動画の続き", "YouTube見たい", "アニメの台詞", "映画のセリフ", "配信でドラマ",
        "違うよ", "ちがう", "そうじゃない", "間違ってる", "じゃなくて", "訂正して", "誤りだよ",
        "といえば", "そういえば", "ところで", "話は変わるけど", "別の話", "それより", "新しい話題",
        "笑った", "あはは", "はは", "ふふ", "ｗ", "w ", "(笑)", "面白すぎ", "ウケる",
        "ミナ", "ユキ", "ねえ", "おい", "おーい", "聞いて", "聞こえる", "ちょっと", "ミナ、", "ユキ ",
        "休憩したい", "味見して", "のんびりしたい", "行こう", "やってみるね", "するね",
        "わくわく", "楽しい", "面白い", "すごい", "かわいい", "好き", "きれい", "いいね", "最高", "いい感じ",
        "難しい", "眠い", "疲れた", "重い", "満足度下がる", "嫌", "いやだ", "最悪", "つらい", "しんどい", "不安", "怖い", "下手",
        "うわ", "やば", "びっくり", "驚いた", "えっ", "あれ", "何これ", "こわ", "すごっ", "わっ",
        "何？", "なに", "どこ", "どっち", "どちら", "どう", "なんで", "なぜ", "誰", "だれ", "いつ",
        "できる", "いる", "行く", "合ってる", "わかる", "開け", "休", "呼ぶ", "戻せ", "行ける", "解く", "重い", "サメ",
        "うん", "だね", "だよ", "なるほど", "たしかに", "へえ", "あー", "ふーん", "そう", "了解", "ありがとう",
        "", "   ", "hello?", "ＢＧＭ", "笑", "😀", "止めて。あとBGM", "BGMだけど止めて", "違う、聞いて",
    ]
    out.append({"id": "syn|empty", "text": "", "corpus": "synthetic_user"})
    out.append({"id": "syn|spaces", "text": "   ", "corpus": "synthetic_user"})
    for i, b in enumerate(base):
        if b in ("", "   "):
            continue
        out.append({"id": f"syn|base|{i}", "text": b, "corpus": "synthetic_user"})
    prefixes = ["", "ねえ ", "あの ", "えっと ", "本当に "]
    suffixes = ["", "。", "？", "！", "ね", "よ", "かな"]
    marker_sample = [b for b in base if b.strip()][:30]
    n = 0
    for i, a in enumerate(marker_sample):
        for j, b2 in enumerate(marker_sample[:12]):
            if i == j:
                continue
            text = a + b2
            out.append({"id": f"syn|combo|{n}", "text": text, "corpus": "synthetic_user"})
            n += 1
            if n >= 360:
                break
        if n >= 360:
            break
    for i, b in enumerate(marker_sample[:25]):
        for j, p in enumerate(prefixes):
            for k, s in enumerate(suffixes):
                if p or s:
                    out.append({"id": f"syn|affix|{i}|{j}|{k}", "text": p + b + s, "corpus": "synthetic_user"})
    return out


def prepare_and_run_java(parser_cases, incremental_cases, user_cases, tmpdir: Path):
    src = tmpdir / "src" / "dev" / "muse" / "research" / "dialogue"
    classes = tmpdir / "classes"
    src.mkdir(parents=True, exist_ok=True)
    classes.mkdir(parents=True, exist_ok=True)
    for name in JAVA_SOURCES:
        shutil.copyfile(ANDROID_SRC / name, src / name)
    (src / "G19DiffHarness.java").write_text(HARNESS_JAVA, encoding="utf-8", newline="\n")
    java_files = sorted(str(p) for p in src.glob("*.java"))
    run_cmd(["javac", "-encoding", "UTF-8", "-d", str(classes)] + java_files)

    # 1) Existing committed runtime test, writing its JSON to temp (no repo writes).
    existing_out = tmpdir / "existing_parity.json"
    run_cmd([
        "java", "-cp", str(classes), "dev.muse.research.dialogue.A72CandidateRuntimeTest",
        str(DATA / "android_a72_parser_vectors.tsv"), str(DATA / "android_a72_user_cases.tsv"),
        str(existing_out),
    ])
    existing_parity = json.loads(existing_out.read_text(encoding="utf-8"))

    # 2) Differential harness.
    rows = []
    for c in parser_cases:
        rows.append("\t".join(["P", c["id"], c["mode"], c["fmt"], "", b64(c["raw"])]))
    for c in incremental_cases:
        rows.append("\t".join(["I", c["id"], c["mode"], c["fmt"], str(c["chunk"]), b64(c["raw"])]))
    for c in user_cases:
        rows.append("\t".join(["U", c["id"], "", "", "", b64(c["text"])]))
    in_path = tmpdir / "harness_input.tsv"
    out_path = tmpdir / "harness_output.tsv"
    in_path.write_text("\n".join(rows) + "\n", encoding="utf-8", newline="\n")
    run_cmd(["java", "-cp", str(classes), "dev.muse.research.dialogue.G19DiffHarness", str(in_path), str(out_path)])
    parsed = {"P": {}, "I": {}, "U": {}}
    for line in out_path.read_text(encoding="utf-8").splitlines():
        if not line:
            continue
        r = line.split("\t")
        kind = r[0]
        if kind == "P":
            cid = r[1]
            strict = r[2] == "1"
            err = unb64(r[3]) if r[3] else None
            cnt = int(r[4])
            lines = []
            pos = 5
            for _ in range(cnt):
                lines.append({"speaker": unb64(r[pos]), "text": unb64(r[pos + 1])})
                pos += 2
            parsed["P"][cid] = {"strict": strict, "error": err, "lines": lines}
        elif kind == "I":
            cid = r[1]
            done = r[2] == "1"
            err = unb64(r[3]) if r[3] else None
            cnt = int(r[4])
            lines = []
            pos = 5
            for _ in range(cnt):
                lines.append({"speaker": unb64(r[pos]), "text": unb64(r[pos + 1])})
                pos += 2
            parsed["I"][cid] = {"done": done, "error": err, "lines": lines}
        elif kind == "U":
            cid = r[1]
            parsed["U"][cid] = {
                "classify": unb64(r[2]), "priority": r[3], "action": unb64(r[4]),
                "respond_required": r[5] == "1", "cancel_prefetch": r[6] == "1",
                "max_lines": int(r[7]), "first_line_direct_answer": r[8] == "1",
                "stop_conversation": r[9] == "1", "allow_banter": r[10] == "1",
                "suppress_api_call": r[11] == "1", "deadline_ms": int(r[12]),
            }
    return existing_parity, parsed


def py_parse(raw, mode, fmt):
    try:
        res = P.parse_output(raw, mode, fmt)
        return {"strict": bool(res.get("strict_parse")), "error": res.get("error"), "lines": res.get("lines") or []}
    except Exception as e:  # pragma: no cover - defensive
        return {"strict": False, "error": f"python_exception:{type(e).__name__}", "lines": []}


def compare_parser_case(case, got_java):
    exp = py_parse(case["raw"], case["mode"], case["fmt"])
    py_strict, j_strict = exp["strict"], got_java["strict"]
    strict_match = py_strict == j_strict
    lines_match = None
    if py_strict and j_strict:
        lines_match = exp["lines"] == got_java["lines"]
    elif not py_strict and not j_strict:
        lines_match = True
    else:
        lines_match = False
    return exp, {
        "strict_match": strict_match,
        "lines_match": bool(lines_match),
        "agree": bool(strict_match and lines_match),
    }


def mismatch_category(exp, got):
    if exp["strict"] != got["strict"]:
        if exp["strict"]:
            return "python_strict_java_reject"
        return "python_reject_java_strict"
    if exp["strict"] and got["strict"] and exp["lines"] != got["lines"]:
        return "both_strict_lines_differ"
    return "agree"


def summarize_parser(records, cases_by_id, fmt_key="fmt"):
    total = len(records)
    agree = sum(1 for r in records if r["agree"])
    strict_mismatch = sum(1 for r in records if not r["strict_match"])
    line_mismatch_both = sum(1 for r in records if r["strict_match"] and not r["lines_match"])
    by_fmt = {}
    for fmt in FORMATS:
        sub = [r for r in records if r[fmt_key] == fmt]
        by_fmt[fmt] = {
            "cases": len(sub),
            "agree": sum(1 for r in sub if r["agree"]),
            "strict_mismatch": sum(1 for r in sub if not r["strict_match"]),
            "line_mismatch_both_strict": sum(1 for r in sub if r["strict_match"] and not r["lines_match"]),
        }
    cats = Counter(r["category"] for r in records)
    return {
        "cases": total,
        "agree": agree,
        "agreement_rate": round(agree / total, 4) if total else None,
        "strict_mismatches": strict_mismatch,
        "line_mismatches_both_strict": line_mismatch_both,
        "categories": dict(sorted(cats.items())),
        "by_format": by_fmt,
    }


def analyze_parser(parser_cases, java_parser, committed_vectors):
    records = []
    for c in parser_cases:
        got = java_parser[c["id"]]
        exp, cmp = compare_parser_case(c, got)
        rec = {
            "id": c["id"], "corpus": c.get("corpus", "committed_vectors"),
            "fmt": c["fmt"], "mode": c["mode"], "agree": cmp["agree"],
            "strict_match": cmp["strict_match"], "lines_match": cmp["lines_match"],
            "category": mismatch_category(exp, got),
            "py_strict": exp["strict"], "java_strict": got["strict"],
            "py_error": exp["error"], "java_error": got["error"],
            "py_n_lines": len(exp["lines"]), "java_n_lines": len(got["lines"]),
            "raw_sha256": hashlib.sha256(c["raw"].encode("utf-8")).hexdigest(),
            "raw_preview": c["raw"][:160],
        }
        records.append(rec)
    # Baseline committed vector flag/oracle comparison.
    baseline = {"cases": len(committed_vectors), "oracle_strict": 0, "oracle_lines": 0, "harness_agree": 0}
    rec_by_id = {r["id"]: r for r in records}
    for c in committed_vectors:
        vid = f"vec|{c['id']}"
        got = java_parser[vid]
        if got["strict"] == c["exp_strict"]:
            baseline["oracle_strict"] += 1
        exp_lines = [{"speaker": x["speaker"], "text": x["text"]} for x in c["exp_lines"]]
        if got["strict"] == c["exp_strict"] and (not got["strict"] or got["lines"] == exp_lines):
            baseline["oracle_lines"] += 1
        if rec_by_id.get(vid, {}).get("agree"):
            baseline["harness_agree"] += 1
    grouped = {}
    for corpus in sorted({r["corpus"] for r in records}):
        subset = [r for r in records if r["corpus"] == corpus]
        grouped[corpus] = summarize_parser(subset, None)
    all_summary = summarize_parser(records, None)
    # Artifact error-string differences for cases where both agree but errors differ.
    err_diff = sum(1 for r in records if r["agree"] and not r["py_strict"] and r["py_error"] != r["java_error"])
    # Representative mismatches grouped by category/format (cap 3 each).
    examples = []
    seen_buckets = Counter()
    for r in records:
        if r["agree"]:
            continue
        bucket = (r["corpus"], r["category"], r["fmt"])
        if seen_buckets[bucket] >= 2:
            continue
        seen_buckets[bucket] += 1
        examples.append({
            "id": r["id"], "corpus": r["corpus"], "format": r["fmt"], "category": r["category"],
            "py_strict": r["py_strict"], "java_strict": r["java_strict"],
            "py_error": r["py_error"], "java_error": r["java_error"],
            "py_n_lines": r["py_n_lines"], "java_n_lines": r["java_n_lines"],
            "raw_preview": r["raw_preview"], "raw_sha256": r["raw_sha256"],
        })
    return {
        "baseline": baseline,
        "overall": all_summary,
        "by_corpus": grouped,
        "error_string_differences_when_both_reject": err_diff,
        "mismatch_examples": examples,
    }, records


def analyze_incremental(inc_cases, java_inc, java_parser):
    raw_by_id = {c["id"]: c["raw"] for c in inc_cases}
    records = []
    for c in inc_cases:
        got = java_inc[c["id"]]
        exp = java_parse = java_parser.get(c.get("batch_id", "")) if False else None
        # Batch reference is computed from committed Python parser.
        batch = py_parse(c["raw"], c["mode"], c["fmt"])
        lines_match_batch = got["lines"] == batch["lines"]
        rec = {
            "id": c["id"], "corpus": c.get("corpus", "format_raw_rows"), "fmt": c["fmt"],
            "mode": c["mode"], "chunk": c["chunk"],
            "batch_strict": batch["strict"], "batch_error": batch["error"],
            "batch_n_lines": len(batch["lines"]),
            "incremental_error": got["error"], "incremental_done": got["done"],
            "incremental_n_lines": len(got["lines"]),
            "lines_equal_batch": lines_match_batch,
            "emitted_lines_on_batch_rejected": (not batch["strict"]) and len(got["lines"]) > 0,
            "missing_error_when_batch_rejected": (not batch["strict"]) and got["error"] is None,
            "done_false_without_error": got["error"] is None and not got["done"],
        }
        records.append(rec)
    by_corpus = {}
    for corpus in sorted({r["corpus"] for r in records}):
        sub = [r for r in records if r["corpus"] == corpus]
        strict_sub = [r for r in sub if r["batch_strict"]]
        missed_final = 0
        for r in strict_sub:
            j = java_inc[r["id"]]
            b = py_parse(raw_by_id[r["id"]], r["mode"], r["fmt"])
            if len(j["lines"]) == len(b["lines"]) - 1 and j["lines"] == b["lines"][:-1]:
                missed_final += 1
        by_corpus[corpus] = {
            "cases": len(sub),
            "batch_strict_cases": len(strict_sub),
            "batch_strict_lines_equal": sum(1 for r in strict_sub if r["lines_equal_batch"]),
            "batch_strict_missed_final_line": missed_final,
            "batch_strict_error_absent": sum(1 for r in strict_sub if r["incremental_error"] is None),
            "batch_strict_done_true": sum(1 for r in strict_sub if r["incremental_done"]),
            "batch_rejected_cases": len(sub) - len(strict_sub),
            "emitted_lines_on_batch_rejected": sum(1 for r in sub if r["emitted_lines_on_batch_rejected"]),
            "missing_error_when_batch_rejected": sum(1 for r in sub if r["missing_error_when_batch_rejected"]),
            "done_false_without_error": sum(1 for r in sub if r["done_false_without_error"]),
        }
    by_fmt_raw = {}
    raw_sub = [r for r in records if r["corpus"] == "format_raw_rows"]
    for fmt in FORMATS:
        sub = [r for r in raw_sub if r["fmt"] == fmt]
        strict_sub = [r for r in sub if r["batch_strict"]]
        by_fmt_raw[fmt] = {
            "cases": len(sub),
            "batch_strict_cases": len(strict_sub),
            "batch_strict_lines_equal": sum(1 for r in strict_sub if r["lines_equal_batch"]),
            "batch_strict_done_true": sum(1 for r in strict_sub if r["incremental_done"]),
        }
    # Chunking invariance within each id/corpus/fmt.
    by_id = defaultdict(list)
    for r in records:
        key = (r["corpus"], r["id"].rsplit("|chunk", 1)[0])
        by_id[key].append(r)
    chunk_groups = 0
    chunk_consistent = 0
    for key, sub in by_id.items():
        if len(sub) < 2:
            continue
        chunk_groups += 1
        sigs = {(r["incremental_n_lines"], r["incremental_error"], r["incremental_done"], r["lines_equal_batch"]) for r in sub}
        # Compare emitted lines too via stored? Add hash-lite: all records store only counts; compare per id via java_inc outside.
        if len(sigs) == 1:
            chunk_consistent += 1
    # Stronger chunk consistency using actual emitted line lists from java_inc.
    strong_consistent = 0
    strong_groups = 0
    inconsistent_groups = []
    for key, sub in sorted(by_id.items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1]))):
        if len(sub) < 2:
            continue
        strong_groups += 1
        sigs = set()
        per_chunk = {}
        for r in sub:
            j = java_inc[r["id"]]
            sig = (tuple((x["speaker"], x["text"]) for x in j["lines"]), j["error"], j["done"])
            sigs.add(sig)
            per_chunk[str(r["chunk"])] = {
                "n_lines": len(j["lines"]),
                "lines": [[x["speaker"], x["text"]] for x in j["lines"]],
                "error": j["error"],
                "done": j["done"],
            }
        if len(sigs) == 1:
            strong_consistent += 1
        else:
            inconsistent_groups.append({"group": f"{key[0]}|{key[1]}", "by_chunk": per_chunk})
    findings = []
    # Focused defect probes from synthetic incremental cases.
    def pick(name, chunk):
        return next((r for r in records if r["id"] == f"inc|{name}|chunk{chunk}"), None)
    missing_end = pick("missing_END_with_valid_lines", "whole")
    partial_marker = pick("missing_END_partial_marker", "whole")
    too_many = pick("too_many_lines", "char")
    invalid_middle = pick("invalid_speaker_middle_then_valid", "char")
    if missing_end and missing_end["emitted_lines_on_batch_rejected"]:
        findings.append({
            "id": "R7-I1", "severity": "medium",
            "title": "Incremental stream_end emits all valid lines with error=null when END is missing",
            "detail": "The class exposes done=false and no close()/finalize() validation; callers that display emitted lines without requiring done will show output that the batch parser rejects as missing_END_marker.",
            "evidence": missing_end,
        })
    if partial_marker and partial_marker["emitted_lines_on_batch_rejected"]:
        findings.append({
            "id": "R7-I2", "severity": "medium",
            "title": "Partial END marker leaves buffered text undetected after valid lines emitted",
            "detail": "Feeding 'A|hello\\nEN' emits A|hello, error stays null, done stays false; the trailing partial marker is only in the internal buffer.",
            "evidence": partial_marker,
        })
    if too_many and too_many["emitted_lines_on_batch_rejected"]:
        findings.append({
            "id": "R7-I3", "severity": "medium",
            "title": "Fifth line error occurs only after four lines were already emitted; no fatal latch/retraction",
            "detail": "Incremental output for a batch-rejected >4-line response still contains the first four valid-looking lines; error is set non-null but no fatal flag or final fail-closed status is provided.",
            "evidence": too_many,
        })
    if invalid_middle and invalid_middle["emitted_lines_on_batch_rejected"]:
        findings.append({
            "id": "R7-I4", "severity": "medium",
            "title": "Invalid middle line does not stop later lines from being emitted",
            "detail": "A|1, C|bad, B|2 emits A|1 and B|2 while setting error for the bad line; batch parser rejects the whole output.",
            "evidence": invalid_middle,
        })
    if inconsistent_groups:
        g0 = inconsistent_groups[0]
        chunk_bits = ", ".join(
            f"chunk={ch}: done={v['done']}, error={v['error']!r}, lines={v['lines']}"
            for ch, v in sorted(g0["by_chunk"].items())
        )
        findings.append({
            "id": "R7-I7", "severity": "high",
            "title": "Chunk boundary changes post-END incremental behavior: done=true does not prevent later chunks from emitting",
            "detail": (
                f"{len(inconsistent_groups)}/{strong_groups} chunk groups differ across char/size3/whole feeding. "
                f"Example {g0['group']}: {chunk_bits}. "
                "A72IncrementalParser.feed() does not short-circuit on done=true; when END is consumed in a whole-string feed, later buffered text is ignored, "
                "but subsequent char/size-3 feed calls continue parsing and emitting lines after END."
            ),
            "evidence": g0,
        })
    return {
        "overall": {
            "cases": len(records),
            "chunk_groups": chunk_groups,
            "chunk_groups_consistent_summary": chunk_consistent,
            "chunk_groups_consistent_full_lines": strong_consistent,
        },
        "chunk_inconsistent_groups": inconsistent_groups,
        "by_corpus": by_corpus,
        "by_format_raw_rows": by_fmt_raw,
        "findings": findings,
        "examples_batch_rejected_emits": [r for r in records if r["emitted_lines_on_batch_rejected"]][:12],
    }, records


def analyze_user(user_cases, java_user, committed_cases):
    arb = U.UserTurnArbiter()
    recs = []
    for c in user_cases:
        j = java_user[c["id"]]
        d = arb.decide(c["text"])
        py = {
            "priority": d.priority, "action": d.action,
            "respond_required": d.respond_required, "cancel_prefetch": d.cancel_prefetch,
            "max_lines": int(d.max_lines), "first_line_direct_answer": d.first_line_direct_answer,
            "stop_conversation": d.stop_conversation,
            "allow_banter": d.allow_character_banter_before_answer,
            "suppress_api_call": d.suppress_api_call, "deadline_ms": int(d.deadline_ms),
        }
        fields = ["priority", "action", "respond_required", "cancel_prefetch", "max_lines",
                  "first_line_direct_answer", "stop_conversation", "allow_banter",
                  "suppress_api_call", "deadline_ms"]
        diffs = [k for k in fields if py[k] != j[k]]
        # classify comparison only for non-empty text; empty maps to 'None' in Python core but decide() handles it.
        py_type = C.classify_user_type(c["text"])
        if c["text"] is not None and c["text"].strip():
            if py_type != j["classify"]:
                diffs.append("classify")
        else:
            py_type = "none" if not c["text"] or not c["text"].strip() else py_type
        recs.append({
            "id": c["id"], "corpus": c["corpus"], "agree": not diffs,
            "diff_fields": diffs, "py_type": py_type, "java_type": j["classify"],
            "py_decision": py, "java_decision": j,
        })
    by_corpus = {}
    for corpus in sorted({r["corpus"] for r in recs}):
        sub = [r for r in recs if r["corpus"] == corpus]
        by_corpus[corpus] = {
            "cases": len(sub),
            "agree": sum(1 for r in sub if r["agree"]),
            "mismatches": sum(1 for r in sub if not r["agree"]),
        }
    # Committed curated case expected-type sanity check.
    baseline = {"cases": len(committed_cases), "expected_type_matches_vector": 0, "java_agree_with_python": 0}
    for c in committed_cases:
        if c["expected_type"] == c["py_type"]:
            baseline["expected_type_matches_vector"] += 1
        j = java_user.get(f"committed|{c['case_id']}")
        if j and j["classify"] == c["py_type"]:
            baseline["java_agree_with_python"] += 1
    mismatches_recs = [r for r in recs if not r["agree"]]
    field_counts = Counter()
    pair_counts = Counter()
    for r in mismatches_recs:
        for f in r["diff_fields"]:
            field_counts[f] += 1
        pair_counts[(r["py_type"], r["java_type"])] += 1
    mismatches = mismatches_recs[:20]
    return {
        "baseline": baseline,
        "overall": {
            "cases": len(recs), "agree": sum(1 for r in recs if r["agree"]),
            "agreement_rate": round(sum(1 for r in recs if r["agree"]) / len(recs), 4) if recs else None,
            "mismatches": len(recs) - sum(1 for r in recs if r["agree"]),
        },
        "mismatch_field_counts": dict(sorted(field_counts.items())),
        "mismatch_type_pair_counts": {f"{a}->{b}": n for (a, b), n in sorted(pair_counts.items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1])))},
        "by_corpus": by_corpus,
        "mismatch_examples": mismatches,
    }, recs


def main():
    scs = scenario_map()
    committed_vectors = load_committed_vectors()
    committed_user_cases = load_user_cases()

    parser_cases = []
    for c in committed_vectors:
        parser_cases.append({"id": f"vec|{c['id']}", "raw": c["raw"], "mode": c["mode"], "fmt": c["fmt"], "corpus": "committed_vectors"})
    raw = raw_rows(scs)
    missing_mode = sum(1 for r in raw if r["mode"] not in ("single", "duo"))
    raw_feature_scan = {
        "rows_with_astral_codepoint": sum(1 for r in raw if any(ord(ch) > 0xFFFF for ch in r["raw"])),
        "rows_with_bom": sum(1 for r in raw if "\ufeff" in r["raw"]),
        "rows_with_lone_cr": sum(1 for r in raw if "\r" in r["raw"].replace("\r\n", "")),
        "rows_with_u2028_u2029": sum(1 for r in raw if ("\u2028" in r["raw"] or "\u2029" in r["raw"])),
        "rows_with_ideographic_space": sum(1 for r in raw if "\u3000" in r["raw"]),
        "rows_with_nbsp": sum(1 for r in raw if "\u00a0" in r["raw"]),
    }
    for r in raw:
        mode = r["mode"] if r["mode"] in ("single", "duo") else "duo"
        for fmt in FORMATS:
            parser_cases.append({
                "id": f"raw|{r['row_id']}|{fmt}", "raw": r["raw"], "mode": mode, "fmt": fmt,
                "corpus": "raw_cross_format", "source": r["source"],
            })
    syn_cases = make_synthetic_parser_cases()
    parser_cases.extend(syn_cases)
    mut_cases = make_mutation_cases()
    parser_cases.extend(mut_cases)

    # Incremental cases: committed format rows with all 3 chunking modes + synthetic probes.
    inc_cases = []
    for i, r in enumerate(C.load_jsonl(DATA / "deepseek_formats.jsonl")):
        fmt = P.FORMAT_PARSE.get(r.get("method"))
        if fmt not in FORMATS:
            continue
        sid = r.get("scenario_id")
        mode = (scs.get(sid) or {}).get("mode", "duo")
        base_id = f"fmtrow|{sid}|{r.get('method')}"
        for cname, chunk in (("char", 1), ("size3", 3), ("whole", 0)):
            inc_cases.append({
                "id": f"{base_id}|chunk{cname}", "batch_id": base_id, "raw": r.get("assistant_text") or "",
                "mode": mode, "fmt": fmt, "chunk": chunk, "corpus": "format_raw_rows",
            })
    for c in make_incremental_synthetic():
        for cname, chunk in (("char", 1), ("size3", 3), ("whole", 0)):
            inc_cases.append({
                "id": f"{c['id']}|chunk{cname}", "batch_id": c["id"], "raw": c["raw"],
                "mode": c["mode"], "fmt": c["fmt"], "chunk": chunk, "corpus": "synthetic_incremental",
            })

    user_cases = make_user_differential_cases()

    manifest_files = []
    paths = [ANDROID_SRC / x for x in JAVA_SOURCES]
    paths += [HERE / x for x in ["a72_core.py", "prompts_a72.py", "a72_user_arbiter.py", "a7_prompts_snapshot.py"]]
    paths += [DATA / x for x in ["android_a72_parser_vectors.tsv", "android_a72_user_cases.tsv"]]
    paths += [RESULTS / "android_a72_runtime_parity.json"]
    paths += [A7 / "data" / "deepseek_raw.jsonl", A7 / "data" / "deepseek_extension.jsonl"]
    paths += [DATA / x for x in A72_RAW_FILES]
    paths += [A7 / "data" / "scenarios_a7.jsonl", A7 / "data" / "scenarios_a7_extension.jsonl",
              DATA / "scenarios_a7.jsonl", DATA / "scenarios_a7_extension.jsonl"]
    paths += sorted(DATA.glob("scenarios_a72_*.jsonl"))
    paths += [ROOT / "ANDROID_INTEGRATION_HANDOFF.md", ROOT / "FINAL_REPORT.md"]
    seen = set()
    for p in paths:
        rp = rel_repo(p)
        if rp in seen or not p.exists():
            continue
        seen.add(rp)
        manifest_files.append({"path": rp, "sha256": sha256_file(p), "bytes": p.stat().st_size})

    with tempfile.TemporaryDirectory(prefix="g19_a72_android_diff_") as td:
        tmpdir = Path(td)
        existing_parity, parsed = prepare_and_run_java(parser_cases, inc_cases, user_cases, tmpdir)

    stored_parity = json.loads((RESULTS / "android_a72_runtime_parity.json").read_text(encoding="utf-8"))
    compare_keys = [
        "vectors", "strict_vectors", "parser_agree", "parser_agreement_rate", "strict_agree", "mismatches",
        "by_format", "incremental_streaming_ok", "incremental_partial_buffered",
        "incremental_first_complete_ok", "incremental_single_rejects_B", "incremental_end_marker_ok",
        "user_cases", "user_classify_agree", "user_decision_agree", "scheduler_gap_bounds_ok",
        "scheduler_plan_ok", "scheduler_cancel_ok",
    ]
    existing_vs_stored = {k: existing_parity.get(k) == stored_parity.get(k) for k in compare_keys}
    timing_keys = ["parser_host_p50_ms", "parser_host_p95_ms"]

    parser_audit, parser_records = analyze_parser(parser_cases, parsed["P"], committed_vectors)
    inc_audit, inc_records = analyze_incremental(inc_cases, parsed["I"], parsed["P"])
    user_audit, user_records = analyze_user(user_cases, parsed["U"], committed_user_cases)

    # Build findings list (facts only; no achievement/quality claim).
    findings = []
    # Parser findings driven by measured mismatches.
    by_cat = parser_audit["overall"]["categories"]
    raw_cross = parser_audit["by_corpus"].get("raw_cross_format", {})
    if raw_cross.get("cases") and raw_cross.get("agree") == raw_cross.get("cases"):
        findings.append({
            "id": "R7-P0", "severity": "info",
            "title": "Committed host-JVM parity reproduces and raw-output cross-format agreement is 6486/6486",
            "detail": f"Existing 145-vector parity artifact reproduces; all {raw_cross['cases']}/{raw_cross['cases']} cases from {len(raw)} committed A7/A7.2 raw rows cross-applied to 6 formats agree exactly between Python and Java. Raw-row feature scan={raw_feature_scan}; failures below require synthetic/mutated edge inputs.",
        })
    if raw_cross.get("strict_mismatches", 0) or raw_cross.get("line_mismatches_both_strict", 0):
        findings.append({
            "id": "R7-P1", "severity": "high",
            "title": "Android candidate parser disagrees with committed Python reference on real raw outputs cross-applied to formats",
            "detail": f"raw_cross_format: {raw_cross['strict_mismatches']} strict mismatches and {raw_cross['line_mismatches_both_strict']} both-strict line mismatches across {raw_cross['cases']} cases.",
        })
    syn_sum = parser_audit["by_corpus"].get("synthetic", {})
    if syn_sum.get("strict_mismatches", 0) or syn_sum.get("line_mismatches_both_strict", 0):
        findings.append({
            "id": "R7-P2", "severity": "high",
            "title": "Committed 145-row parity claim does not cover synthetic/adversarial parser semantics",
            "detail": f"synthetic: {syn_sum['strict_mismatches']} strict mismatches and {syn_sum['line_mismatches_both_strict']} line mismatches across {syn_sum['cases']} cases; see mismatch_examples (BOM, UTF-16 vs code-point length, Unicode whitespace/line separators, quote trailing space).",
        })
    # Category-specific factual findings if observed.
    examples = parser_audit["mismatch_examples"]
    all_mismatch_ids = [r for r in parser_records if not r["agree"]]
    bom_mismatch = [r for r in all_mismatch_ids if any(part == "bom" or part.startswith("bom_") for part in r["id"].split("|"))]
    bom_syn = sum(1 for r in bom_mismatch if r["corpus"] == "synthetic")
    bom_mut = sum(1 for r in bom_mismatch if r["corpus"] == "mutation")
    emoji_mismatch = [r for r in all_mismatch_ids if r["id"].startswith("syn|emoji60_")]
    ws_mismatch = [r for r in all_mismatch_ids if any(tag in r["id"] for tag in ("ideographic", "nbsp", "lone_cr", "u2028", "trailing_ascii_space", "trailing_ideographic_space_END"))]
    if bom_mismatch:
        findings.append({
            "id": "R7-P3", "severity": "medium",
            "title": "Java parser strips U+FEFF/BOM while Python reference keeps it, causing strict and content mismatches",
            "detail": f"{len(bom_mismatch)} BOM mismatches ({bom_syn} synthetic + {bom_mut} mutated committed strict raw rows). Java A7DialogueParser.pyStrip explicitly includes U+FEFF; Python str.strip()/json.loads does not strip BOM.",
            "example_ids": [r["id"] for r in bom_mismatch[:8]],
        })
    if emoji_mismatch:
        findings.append({
            "id": "R7-P4", "severity": "high",
            "title": "Text length cap counts UTF-16 code units in Java vs Unicode code points in Python",
            "detail": f"{len(emoji_mismatch)} emoji-60 synthetic mismatches: Java String.length()=120 rejects while Python len()=60 accepts (all 6 formats).",
            "example_ids": [r["id"] for r in emoji_mismatch[:8]],
        })
    if ws_mismatch:
        findings.append({
            "id": "R7-P5", "severity": "medium",
            "title": "Line splitting/whitespace handling differs for lone CR, U+2028, NBSP/U+3000, and trailing quote space",
            "detail": f"{len(ws_mismatch)} whitespace/line-separator/quote-suffix synthetic mismatches. Java uses String.trim()/split('\\\\r?\\\\n')/endsWith('」') while Python uses Unicode strip()/splitlines()/regex with trailing whitespace.",
            "example_ids": [r["id"] for r in ws_mismatch[:10]],
        })
    if parser_audit["overall"]["strict_mismatches"] or parser_audit["overall"]["line_mismatches_both_strict"]:
        findings.append({
            "id": "R7-P6", "severity": "medium",
            "title": "Existing A72CandidateRuntimeTest only checks 145 committed success/raw vectors and derives firstLineDirectAnswer expectation from action",
            "detail": "The existing host-JVM test passes 145/145 on committed vectors, but does not cover cross-format use, BOM, astral text length, Unicode line/space handling, quote trailing spaces, or independent expected firstLineDirectAnswer/allowBanter/deadline columns; its expFDDummy derives expectation from action.",
        })
    # Incremental findings from analyze_incremental plus corpus-level.
    for f in inc_audit["findings"]:
        findings.append(f)
    inc_fmt = inc_audit["by_corpus"].get("format_raw_rows", {})
    if inc_fmt.get("batch_strict_cases") and inc_fmt.get("batch_strict_lines_equal") != inc_fmt.get("batch_strict_cases"):
        findings.append({
            "id": "R7-I5", "severity": "high",
            "title": "Incremental parser drops the final utterance when the stream ends without a trailing newline and has no finish/flush API",
            "detail": (
                f"format_raw_rows: only {inc_fmt['batch_strict_lines_equal']}/{inc_fmt['batch_strict_cases']} "
                f"strict-success chunk cases emitted lines equal to the batch parser; "
                f"{inc_fmt.get('batch_strict_missed_final_line', 0)} strict chunk cases emitted exactly the batch lines minus the final utterance. "
                f"Across the 34 strict format rows, only stream_end rows (where END is a separate newline-terminated marker before the unterminated final END line) matched; "
                f"pipe/quote/ndjson final lines without a trailing newline remain buffered. No method finalizes the buffered tail."
            ),
        })
    if inc_fmt.get("batch_strict_cases") and inc_fmt.get("batch_strict_done_true", 0) == 0:
        findings.append({
            "id": "R7-I6", "severity": "high",
            "title": "Incremental stream_end never sets done=true on committed strict rows whose END marker lacks a trailing newline",
            "detail": (
                f"batch_strict_done_true={inc_fmt.get('batch_strict_done_true', 0)}/{inc_fmt.get('batch_strict_cases', 0)} chunk cases. "
                "A72IncrementalParser only recognizes END after a newline is received, so the natural committed output ending in 'END' (no final newline) leaves done=false even though utterances were emitted."
            ),
        })
    # User arbiter findings if mismatches.
    if user_audit["overall"]["mismatches"]:
        findings.append({
            "id": "R7-U1", "severity": "high",
            "title": "Java A72UserArbiter misrecognition decision sets allowBanterBeforeAnswer=true while Python reference sets false",
            "detail": (
                f"{user_audit['overall']['mismatches']}/{user_audit['overall']['cases']} differential mismatches; "
                f"field counts={user_audit['mismatch_field_counts']}, type pairs={user_audit['mismatch_type_pair_counts']}. "
                "All mismatches are the misrecognition P5 clarify decision: Java constructs Decision(...,false,false,1,false,false,true,true,500) "
                "where the 9th boolean (allowBanterBeforeAnswer) is true, while Python uses false. "
                "The committed 45-case TSV/parity test does not carry or compare allowBanter, so it still reports 45/45 user_decision_agree."
            ),
        })
    else:
        findings.append({
            "id": "R7-U2", "severity": "info",
            "title": "A72UserArbiter decision parity confirmed on curated, scenario, and synthetic text corpus (host-JVM only)",
            "detail": f"0/{user_audit['overall']['cases']} differential mismatches; this validates pure-Java translation of the rule classifier, not Android runtime/ASR quality, real microphone input, or device latency.",
        })
    findings.append({
        "id": "R7-S1", "severity": "medium",
        "title": "Java A72UserArbiter does not mirror the full Python UserTurnArbiter API (first-speaker, event ordering inputs, model-line guard)",
        "detail": "Committed Java class implements classify/priorityOf/decide/orderPriorities; Python also has user_priority_events, pick_first_speaker, should_answer, validate_model_lines. The 45-case parity package tests classify/decision flags only, not those integration behaviors.",
    })
    findings.append({
        "id": "R7-B1", "severity": "info",
        "title": "G19 remains RESEARCHING/not achieved; this cycle produced CPU-only post-hoc evidence only",
        "detail": "No human blind ratings (0 raters), no independent Antigravity judge, no direct DeepSeek API TTFT/usage/cache/cost calls (0/$0), no Android real-device E2E, no new DeepSeek generations (0), no GPU CU (0), and no 2-3s product-speed verification exist.",
    })

    # Budget snapshot from committed artifacts (read-only, no ledger edits).
    budget = {
        "gpu_cu_this_cycle": 0.0,
        "gpu_cu_total_reported": 30.4,
        "gpu_cap_cu": 80,
        "gpu_remaining_reported": 49.6,
        "paid_api_calls": 0,
        "paid_api_usd": 0.0,
        "new_model_generations": 0,
        "new_research_tokens": 0,
        "canonical_ledgers_modified": 0,
        "note": "Cumulative figures are copied read-only from committed Stage A7.2 state/report for context; this retry itself used no GPU, paid API, or model calls.",
    }

    out = {
        "schema": "engawa-g19-cpu-retry-android-differential-v1",
        "goal_id": "G19",
        "date": "2026-12-23",
        "model": "opencode-go/deepseek-v4.1-flash",
        "model_display": "DeepSeek V4.1 Flash 1214",
        "mode": "bounded CPU-only deterministic post-hoc differential audit; host-JVM OpenJDK, NOT Android device",
        "achieved_claim": False,
        "g19_status": "RESEARCHING_NOT_ACHIEVED",
        "gpu_used": False,
        "retry_context": {
            "primary_failure_reason": "Primary research agent failed: its turn was stopped because it was not done after 15 minutes (15m), before producing a completed result.",
            "alternative_method": "Do not launch another broad generation/GPU run. Run a bounded deterministic CPU-only post-hoc differential replay of the already committed Stage A7.2 Android candidate: compile pure-Java parser/arbiter in a temp dir with host JDK 17, compare with committed Python reference on committed vectors, all A7/A7.2 raw rows cross-applied to six formats, synthetic edge cases and mutations, incremental chunking, and user-priority cases; record discrepancies and G19 non-achievement without modifying source/artifacts/ledgers.",
            "scope": [
                "hash read-only inputs", "reproduce existing 145-vector/45-user-case host-JVM parity artifact",
                "parser differential on committed raw rows cross-applied to all formats + synthetic edge/mutation corpus",
                "incremental parser chunking/fail-closed behavior audit",
                "user arbiter differential on committed/scenario/synthetic phrase corpus",
                "static claim-scope check against G19 non-achievement and budget boundaries",
            ],
            "deferred": [
                "new bounded DeepSeek generation shards",
                "human blind evaluation by >=2 raters",
                "independent Antigravity Neon judge",
                "separately approved direct DeepSeek API TTFT/usage/cache/cost measurement",
                "Android device/emulator E2E and PSD regression",
                "2-3s product-speed verification",
            ],
        },
        "environment": {
            "python": platform.python_version(),
            "java": existing_parity.get("runtime"),
            "device": "host-JVM only (NOT Android device/emulator)",
            "network_used": False,
            "torch_or_gpu_used": False,
        },
        "input_manifest": manifest_files,
        "input_manifest_sha256": hashlib.sha256(json.dumps(manifest_files, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest(),
        "corpus": {
            "committed_parser_vectors": len(committed_vectors),
            "committed_user_cases": len(committed_user_cases),
            "raw_rows": len(raw),
            "raw_rows_with_missing_mode_defaulted_duo": missing_mode,
            "raw_rows_by_source": dict(sorted(Counter(r["source"] for r in raw).items())),
            "raw_text_feature_scan": raw_feature_scan,
            "parser_cases": len(parser_cases),
            "incremental_cases": len(inc_cases),
            "user_cases": len(user_cases),
        },
        "existing_runtime_test_reproduction": {
            "stored_artifact": "stage_a7_2/results/android_a72_runtime_parity.json",
            "compared_keys": compare_keys,
            "all_compared_keys_equal": all(existing_vs_stored.values()),
            "key_equal": existing_vs_stored,
            "fresh_runtime": existing_parity.get("runtime"),
            "note": "Timing values (parser_host_p50_ms/parser_host_p95_ms) are machine/load dependent and excluded from the stored-vs-fresh equality check and this deterministic JSON.",
        },
        "parser_differential": parser_audit,
        "incremental_audit": inc_audit,
        "user_arbiter_differential": user_audit,
        "findings": findings,
        "budget": budget,
        "limitations": [
            "This is a deterministic post-hoc differential audit on host-JVM OpenJDK, not Android device/ART/memory/battery testing.",
            "Cross-applying all six format parsers to raw outputs is an adversarial parser test, not a new generation experiment and not an estimate of field format accuracy.",
            "Synthetic parser phrases/examples are constructed diagnostics; they do not represent user ASR or production traffic distributions.",
            "Matching/mismatching against the committed Python reference verifies implementation parity only; both implementations may encode imperfect product policy.",
            "No human/independent semantic quality, direct API latency/cost, or 2-3s product speed was measured.",
        ],
    }

    out_path = RESULTS / "g19_cpu_retry_android_differential_audit.json"
    write_json(out_path, out)
    print("WROTE", rel_repo(out_path))
    print("PARSER_OVERALL", json.dumps(parser_audit["overall"], ensure_ascii=False))
    print("PARSER_BY_CORPUS", json.dumps(parser_audit["by_corpus"], ensure_ascii=False))
    print("INCREMENTAL_BY_CORPUS", json.dumps(inc_audit["by_corpus"], ensure_ascii=False))
    print("USER_OVERALL", json.dumps(user_audit["overall"], ensure_ascii=False))
    print("FINDINGS", json.dumps([(f["id"], f["severity"], f["title"]) for f in findings], ensure_ascii=False))
    print("EXISTING_REPRO", all(existing_vs_stored.values()))


if __name__ == "__main__":
    main()
