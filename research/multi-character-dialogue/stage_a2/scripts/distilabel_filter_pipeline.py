#!/usr/bin/env python3
"""Run upstream Distilabel (Apache-2.0, argilla-io/distilabel) pipeline over actual A2 teacher data.
Custom Step encodes our parse/dedup/quality-filter rules; executes via Distilabel Pipeline.
"""
import argparse, hashlib, json, re
from pathlib import Path
from typing import Any, Dict, Generator, List
from distilabel.pipeline import Pipeline
from distilabel.steps import LoadDataFromDicts, Step, StepInput


def norm(s: str) -> str:
    return re.sub(r"[\s\u3000]+", "", s)


class A2DialogueFilterStep(Step):
    name: str = "engawa_a2_dialogue_filter"

    @property
    def inputs(self) -> List[str]:
        return ["id", "condition", "dialogue_text", "is_good", "bad_style"]

    @property
    def outputs(self) -> List[str]:
        return ["filtered_text", "keep", "reason", "text_sha256"]

    def process(self, inputs: StepInput) -> Generator[List[Dict[str, Any]], None, None]:
        for row in inputs:
            t = row["dialogue_text"]; n = norm(t)
            reasons = []
            if len(n) < 12: reasons.append("too_short")
            if len(n) > 900: reasons.append("too_long")
            if re.search(r"(JSON|生成してください|条件:|説明:)", t): reasons.append("meta_prompt_leak")
            lines = t.split("\n")
            if len(lines) < 2: reasons.append("too_few_lines")
            row["keep"] = len(reasons) == 0
            row["reason"] = ",".join(reasons) if reasons else "ok"
            row["text_sha256"] = hashlib.sha256(n.encode()).hexdigest()
            row["filtered_text"] = n
        yield inputs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=200)
    args = ap.parse_args()
    rows = []
    for l in open(args.input, encoding="utf-8"):
        if l.strip():
            d = json.loads(l)
            rows.append({"id": d["id"], "condition": d["condition"], "dialogue_text": d["dialogue_text"],
                         "is_good": bool(d["is_good"]), "bad_style": d.get("bad_style") or ""})
            if len(rows) >= args.limit: break
    with Pipeline(name="engawa_a2_distilabel_filter", description="A2 teacher dialogue parse/filter step via Distilabel") as pipeline:
        load = LoadDataFromDicts(name="load_a2_rows", data=rows, batch_size=64)
        filt = A2DialogueFilterStep()
        load >> filt
    distiset = pipeline.run(parameters={}, use_cache=False)
    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    kept = 0; total = 0; reasons = {}
    all_rows = []
    for split_name, split_data in distiset.items():
        ds = split_data["default"]["train"] if "default" in split_data else split_data["train"]
        for i in range(len(ds)):
            r = {k: ds[i][k] for k in ds.column_names}
            all_rows.append(r); total += 1
            if r["keep"]: kept += 1
            reasons[r["reason"]] = reasons.get(r["reason"], 0) + 1
    summary = {"pipeline": "distilabel", "distilabel_version": "1.5.3", "input": args.input, "total": total, "kept": kept,
               "keep_rate": round(kept / max(1, total), 4), "reason_counts": reasons,
               "note": "Runs upstream Distilabel Pipeline/Step orchestration with local deterministic filter; no API calls."}
    (out).write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out.parent / "distilabel_filtered_rows.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in all_rows) + "\n", encoding="utf-8")
    print("DISTILABEL_DONE", json.dumps(summary, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
