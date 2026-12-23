#!/usr/bin/env python3
"""Export A7.2 format/new-prompt vectors and user-priority cases for Android host-JVM tests."""
from __future__ import annotations
import base64
import json
from pathlib import Path
import a72_core as C
import prompts_a72 as P
import a72_user_arbiter as U

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = ROOT / "data"


def b64(s):
    return base64.b64encode((s or "").encode("utf-8")).decode("ascii")


def main():
    scs_format = C.load_scenarios(str(DATA / "scenarios_a72_format.jsonl"))
    scs_user = C.load_scenarios(str(DATA / "scenarios_a72_user.jsonl"))
    scs = C.load_scenarios()
    all_scs = {**scs, **scs_format, **scs_user}
    rows = []
    for r in C.load_jsonl(DATA / "deepseek_formats.jsonl"):
        if not r.get("scenario_id") or not r.get("method"):
            continue
        rows.append(("fmt", r, all_scs.get(r["scenario_id"]), P.FORMAT_PARSE.get(r["method"], "json_full")))
    for fn in ["deepseek_user_priority.jsonl", "deepseek_single.jsonl", "deepseek_banter.jsonl"]:
        for r in C.load_jsonl(DATA / fn):
            if not r.get("scenario_id") or not r.get("method"):
                continue
            rows.append(("json", r, all_scs.get(r["scenario_id"]), "json_full"))
    # latest unique per (scenario, method) keeping fmt identity
    latest = {}
    for tag, r, sc, fmt in rows:
        if sc:
            latest[(r["scenario_id"], r["method"], fmt)] = (tag, r, sc, fmt)
    out = []
    for (sid, m, fmt), (tag, r, sc, fmt) in sorted(latest.items()):
        raw = r.get("assistant_text") or ""
        p = P.parse_output(raw, sc["mode"], fmt)
        ok = bool(p.get("strict_parse")) and not bool(r.get("timed_out"))
        lines = p.get("lines", []) if ok else []
        out.append((f"{sid}|{m}", sc["mode"], fmt, b64(raw), "1" if ok else "0", b64(json.dumps(lines, ensure_ascii=False))))
    p = DATA / "android_a72_parser_vectors.tsv"
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        for row in out:
            f.write("\t".join(row) + "\n")
    # user arbiter cases
    arb = U.UserTurnArbiter()
    lines = []
    for c in C.load_user_priority_cases():
        d = arb.decide(c["user_utterance"])
        lines.append("\t".join([c["case_id"], b64(c["user_utterance"]), c["expected_type"], d.user_type, c["priority"], d.priority,
                                d.action, "1" if d.respond_required else "0", "1" if d.cancel_prefetch else "0",
                                str(d.max_lines), "1" if d.stop_conversation else "0", "1" if d.suppress_api_call else "0"]))
    (DATA / "android_a72_user_cases.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("ANDROID_A72_VECTORS", json.dumps({"vectors": len(out), "strict": sum(1 for x in out if x[4] == "1"),
                                            "formats": sorted({x[2] for x in out}), "user_cases": len(lines)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
