#!/usr/bin/env python3
"""Build JAPANESE_HUMOR_EXAMPLES.md (>=100 groups) comparing initial/improved/teacher/normal/silent."""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from s12humor.schema import read_jsonl, validate_teacher_output
from s12humor.prompt import build_variant_subset
from s12humor.baselines import existing_rules_decide, fixed_rules_decide
from s12humor.teacher_eval import load_outputs, normalize_response


def _cell(text: str) -> str:
    return (text or "").replace("|", "／").replace("\n", " ").strip()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pilot-dir", default=str(ROOT / "results" / "teacher_pilot"))
    ap.add_argument("--variant-dir", default=str(ROOT / "results" / "teacher_variants"))
    ap.add_argument("--out", default=str(ROOT / "JAPANESE_HUMOR_EXAMPLES.md"))
    args = ap.parse_args()
    train = read_jsonl(ROOT / "data" / "train_scenarios.jsonl")
    rows = build_variant_subset(train, per_category=6)  # 120 rows
    # load best available teacher outputs
    teacher_main = {}
    pdir = pathlib.Path(args.pilot_dir)
    if pdir.exists():
        for f in sorted(pdir.glob("*.jsonl")):
            for k, v in load_outputs(f).items():
                teacher_main.setdefault(k, v)
    teacher_var = {}
    vdir = pathlib.Path(args.variant_dir)
    if vdir.exists():
        for f in sorted(vdir.glob("*.jsonl")):
            for k, v in load_outputs(f).items():
                teacher_var.setdefault(k, v)
    lines = [
        "# 日本語ユーモア会話例（Stage 12・合成 120 組）",
        "",
        "- 出典: 凍結 train 1,200 件から 20 カテゴリ × 6 件 = **120 組**（評価用 eval 360 件とは構造単位が分離された訓練プール。評価セットの例は含まない）。",
        "- すべて **自作の合成シナリオ**。実在の人物・作品・ユーザー・第三者のネタは含まない。",
        "- 比較列: **初期版** = 既存ルール（`existing_rules` / Astra監査前方式）、**改善版** = 修正版ルール（`fixed_rules`）、**教師版** = ローカル教師モデルの出力（利用可能な場合）、**普通の感想** = 通常の共感・感想、**無言反応** = 身体動作 ID とタイミング。",
        "- **人間評価は 0 名**。ここに並ぶ例は面白さ・自然さが人間に評価されたものではない。教師版はモデル生成物であり、正確さ・安全性は別途の自動検査と将来の人間評価が必要。",
        "- 生成日時: 2026-12-20。教師出力が未取得の場合は「（教師出力未取得）」と表示する。",
        "",
        "| # | ID | カテゴリ | 場面（抜粋） | 初期版（既存ルール） | 改善版（修正ルール） | 教師版（LLM生成） | 普通の感想 | 無言反応 |",
        "| ---: | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    teacher_count = 0
    for i, sc in enumerate(rows, 1):
        inp = sc["input"]
        init = existing_rules_decide(inp, i % 4)
        imp = fixed_rules_decide(inp, i % 4)
        def show(o: dict) -> str:
            dec = o["decision"]
            if dec == "joke":
                return f"冗談: {o.get('tsukkomi','')}"
            if dec == "normal":
                return f"通常: {o.get('normal','')}"
            if dec == "silent":
                return f"無言({o.get('silent_body') or o.get('body_id','')})"
            return f"控える: {o.get('withhold_reason','')}"
        t_main = teacher_main.get(sc["id"])
        t_norm = normalize_response(t_main["response"]) if t_main else None
        if t_norm and t_norm.get("valid"):
            teacher_count += 1
            tshow = show(t_norm)
        elif t_norm and t_norm.get("obj") is None:
            tshow = "（教師JSON不正）"
        else:
            tshow = "（教師出力未取得）"
        # common normal/silent columns
        normal = ""
        if imp["decision"] == "normal":
            normal = imp.get("normal", "")
        elif t_norm and t_norm.get("valid") and t_norm.get("normal"):
            normal = t_norm["normal"]
        elif t_norm and t_norm.get("valid") and t_norm.get("decision") in ("refrain", "silent"):
            normal = t_norm.get("withhold_reason", "")
        else:
            normal = "（発話を控え、静かに見守る）"
        silent_body = imp.get("body_id") or imp.get("silent_body") or "emotional_silence"
        if t_norm and t_norm.get("valid") and t_norm.get("silent_body"):
            silent_body = t_norm["silent_body"] if (t_norm.get("decision") == "silent") else f"{silent_body}（候補: {t_norm['silent_body']}）"
        scene_preview = (inp.get("scene", "") + (f" / 発言「{inp['user_utterance']}」" if inp.get("user_utterance") else ""))[:110]
        lines.append("| " + " | ".join([
            str(i), sc["id"], sc["category_ja"], _cell(scene_preview), _cell(show(init)),
            _cell(show(imp)), _cell(tshow), _cell(normal), _cell(silent_body),
        ]) + " |")
    lines += [
        "",
        f"- 教師版が有効に取得できた組: {teacher_count}/{len(rows)}（未取得・不正はそのまま明記）。",
        "- 教師出力の生データは `results/teacher_pilot/`（main）および `results/teacher_variants/`（7バリアント比較）を参照。",
    ]
    pathlib.Path(args.out).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote", args.out, "rows", len(rows), "teacher_valid", teacher_count)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
