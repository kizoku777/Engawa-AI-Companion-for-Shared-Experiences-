#!/usr/bin/env python3
"""G19-ALT-001: stable-LF manifest hash repair + audit (CPU-only, no network).

Normalizes Stage A7.2 text artifacts to LF, regenerates CSV hashes in the
stage data freeze / evaluation manifests over canonical LF bytes, and verifies
all JSON/JSONL/CSV manifest hashes + JSON parseability. Does not touch
canonical parent ledgers, Stage A7 inputs, GPU, or paid API.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
RESEARCH = STAGE.parent

TEXT_EXTS = {".csv", ".json", ".jsonl", ".md", ".py", ".tsv", ".html", ".js", ".txt"}
GITATTRIBUTES = """# Stable LF line endings for Stage A7.2 text artifacts (hashed manifests).
*.csv text eol=lf
*.json text eol=lf
*.jsonl text eol=lf
*.md text eol=lf
*.py text eol=lf
*.tsv text eol=lf
*.html text eol=lf
*.js text eol=lf
"""


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def normalize_lf(root: Path) -> list[str]:
    changed = []
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in TEXT_EXTS:
            continue
        b = p.read_bytes()
        nb = b.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        if nb != b:
            p.write_bytes(nb)
            changed.append(str(p.relative_to(root)))
    ga = root / ".gitattributes"
    if not ga.exists():
        ga.write_text(GITATTRIBUTES, encoding="utf-8", newline="\n")
        changed.append(".gitattributes")
    return changed


def check_manifest_entries(base: Path, items: list[dict], kind: str) -> dict:
    matched = 0
    mismatches = []
    json_ok = 0
    json_bad = []
    for item in items:
        rel = item["path"]
        p = base / rel
        if not p.exists():
            mismatches.append({"path": rel, "error": "missing"})
            continue
        b = p.read_bytes()
        h = sha256_bytes(b)
        same = (h == item.get("sha256")) and (len(b) == item.get("bytes"))
        if same:
            matched += 1
        else:
            mismatches.append({
                "path": rel, "expected_bytes": item.get("bytes"), "actual_bytes": len(b),
                "expected_sha256": item.get("sha256"), "actual_sha256": h,
            })
            item["bytes"] = len(b)
            item["sha256"] = h
        if p.suffix.lower() in {".json", ".jsonl"}:
            try:
                if p.suffix.lower() == ".json":
                    json.loads(p.read_text(encoding="utf-8"))
                else:
                    for line in p.read_text(encoding="utf-8").splitlines():
                        if line.strip():
                            json.loads(line)
                json_ok += 1
            except Exception as e:
                json_bad.append({"path": rel, "error": f"{type(e).__name__}: {e}"})
    return {
        "kind": kind, "entries": len(items), "matched": matched,
        "mismatches_repaired": len(mismatches), "mismatch_details": mismatches[:20],
        "json_jsonl_valid": json_ok, "json_jsonl_invalid": json_bad,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--normalize", action="store_true", help="normalize stage_a7_2 text files to LF before hashing")
    ap.add_argument("--out", default=str(STAGE / "results" / "alt001_manifest_audit.json"))
    args = ap.parse_args()
    changed = normalize_lf(STAGE) if args.normalize else []
    # 1) evaluation package manifest first (paths relative to evaluation/)
    ep = STAGE / "evaluation" / "evaluation_package_manifest.json"
    em = json.loads(ep.read_text(encoding="utf-8"))
    eval_entries = [{"path": name, **meta} for name, meta in em.get("files", {}).items()]
    eval_rep = check_manifest_entries(STAGE / "evaluation", eval_entries, "evaluation_files")
    for entry in eval_entries:
        name = entry.pop("path")
        em["files"][name]["bytes"] = entry["bytes"]
        em["files"][name]["sha256"] = entry["sha256"]
    em["lf_manifest_note"] = (
        "G19-ALT-001: HUMAN_BLIND_SHEET.csv and all manifest files hashed over canonical LF bytes."
    )
    ep.write_text(json.dumps(em, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    # 2) stage data freeze manifest (inputs + outputs relative to research/multi-character-dialogue)
    # written after evaluation manifest so its hash of evaluation_package_manifest.json is stable
    dfp = STAGE / "data_freeze_manifest.json"
    df = json.loads(dfp.read_text(encoding="utf-8"))
    inputs_rep = check_manifest_entries(RESEARCH, df.get("inputs", []), "inputs")
    outputs_rep = check_manifest_entries(RESEARCH, df.get("outputs", []), "outputs")
    df["lf_manifest_note"] = (
        "G19-ALT-001: text artifacts normalized to LF; CSV manifest hashes computed over LF bytes "
        "so hashes are stable across Windows/Linux checkouts."
    )
    dfp.write_text(json.dumps(df, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    # 3) enumerate CSV/JSON/JSONL under stage_a7_2 for LF / parse audit
    csv_files = []
    for p in sorted(STAGE.rglob("*.csv")):
        b = p.read_bytes()
        csv_files.append({
            "path": str(p.relative_to(STAGE)), "bytes": len(b),
            "cr_count": b.count(b"\r"), "sha256": sha256_bytes(b),
        })
    json_files = sorted(str(p.relative_to(STAGE)) for p in STAGE.rglob("*.json"))
    jsonl_files = sorted(str(p.relative_to(STAGE)) for p in STAGE.rglob("*.jsonl"))
    report = {
        "schema": "engawa-a72-alt001-manifest-audit-v1",
        "experiment": "G19-ALT-001",
        "normalized_files": changed,
        "data_freeze_manifest": {"inputs": inputs_rep, "outputs": outputs_rep},
        "evaluation_package_manifest": eval_rep,
        "csv_files": csv_files,
        "csv_all_lf": all(f["cr_count"] == 0 for f in csv_files),
        "json_files": json_files,
        "jsonl_files": jsonl_files,
        "canonical_parent_ledgers_modified": False,
        "paid_api_calls": 0,
        "gpu_cu": 0.0,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    ok = (
        not inputs_rep["mismatches_repaired"] and not outputs_rep["mismatches_repaired"]
        and not eval_rep["mismatches_repaired"]
        and not inputs_rep["json_jsonl_invalid"] and not outputs_rep["json_jsonl_invalid"]
        and not eval_rep["json_jsonl_invalid"] and report["csv_all_lf"]
    )
    print("ALT001_MANIFEST_AUDIT", json.dumps({
        "ok": ok, "normalized_files": len(changed),
        "inputs_matched": f"{inputs_rep['matched']}/{inputs_rep['entries']}",
        "outputs_matched": f"{outputs_rep['matched']}/{outputs_rep['entries']}",
        "eval_matched": f"{eval_rep['matched']}/{eval_rep['entries']}",
        "csv_all_lf": report["csv_all_lf"],
        "mismatches_repaired": [inputs_rep["mismatches_repaired"], outputs_rep["mismatches_repaired"], eval_rep["mismatches_repaired"]],
        "json_invalid": [inputs_rep["json_jsonl_invalid"], outputs_rep["json_jsonl_invalid"], eval_rep["json_jsonl_invalid"]],
    }, ensure_ascii=False))
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
