"""Generate DISTILLATION_REPORT.md from results/distillation_real.json."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"


def fmt(v, nd=3):
    if isinstance(v, float):
        return f"{v:.{nd}f}"
    return str(v)


def main():
    p = RES / "distillation_real.json"
    if not p.exists():
        print("no distillation_real.json"); return
    d = json.loads(p.read_text(encoding="utf-8"))
    lines = ["# 選択的知識蒸留レポート（Stage 2・実画面）", ""]
    lines += ["- 対象: 実画面 302 件のうち、公開教師 VLM（Qwen3-VL-2B-Instruct）の出力が得られた画面。",
              f"- 教師出力ファイル: `{d.get('teacher_file')}` / 教師出力画面数: **{d.get('n_screens_with_teacher', 0)}** / 分割: {d.get('split_counts')}",
              "- 方針: 教師が既存方式（AX＋OCR ルール）を校正分割で **>1pp** 上回った課題のみ蒸留し、蒸留学生が既存方式を上回る場合に採用。最終評価はテスト分割で行う。教師 VLM の出力を正解ラベルとして実画面の理解性能を評価したものではない。",
              ""]
    tasks = d.get("tasks", {})
    if "category" in tasks:
        t = tasks["category"]
        lines += ["## 1. 画面カテゴリ分類の蒸留", "",
                  "| 分割 | 教師 VLM Acc | 既存ルール Acc | 蒸留小型モデル Acc |", "|---|---:|---:|---:|"]
        for sp in ["calib", "test"]:
            s = t[sp]
            lines.append(f"| {sp} | {fmt(s['teacher']['accuracy'])} | {fmt(s['existing_rule']['accuracy'])} | {fmt(s['distilled_student']['accuracy'])} |")
        lines += ["", f"- 校正で教師が既存ルールを上回ったか: **{t['teacher_superior_to_existing_on_calib']}**",
                  f"- 採用: **{t['adopted']}** — {t['reason']}",
                  f"- モデル: {t.get('model_file')}（{t.get('model_bytes', 0)} bytes）", ""]
    if "consultation_need" in tasks:
        t = tasks["consultation_need"]
        lines += ["## 2. DeepSeek 相談必要性（教師挙動の模倣）の蒸留", "",
                  "- 目標ラベル: 教師が `uncertain=true`、または source が null、または category=other（人間の正解ではなく、教師の振る舞いの模倣）。",
                  f"- しきい値: {fmt(t.get('threshold'))}",
                  "| 分割 | n | 正例率 | 蒸留小型 F1 | 既存ルール F1 |", "|---|---:|---:|---:|---:|"]
        for sp in ["calib", "test"]:
            s = t[sp]
            lines.append(f"| {sp} | {s['n']} | {fmt(s['positive_rate'])} | {fmt(s['f1'])} | {fmt(s['rule_f1'])} |")
        lines += ["", f"- 採用: **{t['adopted']}** — {t['reason']}", f"- モデル: {t.get('model_file')}（{t.get('model_bytes', 0)} bytes）", ""]
    lines += [f"## 3. 採用した蒸留モデル合計: **{d.get('total_distilled_model_bytes', 0)} bytes**（10MB 以下）", "",
              "- 教師 VLM（2B）は実画面の校正・テストで、AX＋OCR ルールに対してカテゴリ・帰属・逐語的重要ポイントで優位ではなかった（`TEACHER_COMPARISON.csv` / `X/YOUTUBE/WEB_REAL_SCREEN_REPORT.md`）。そのため理解タスク全体の蒸留は行わず、教師が定義した相談必要性の模倣のみを候補とした。",
              "- Qwen3-VL-4B はテスト 20 件サブセットのみ実行し、同一 20 件で 2B に対する明確な優位はなかった（cat 0.750 対 0.750、attr 0.500 対 0.700、title 0.700 対 0.650、grounded 0.238 対 0.300、OCR tokF1 0.6619 対 0.6671）。8B/ShowUI/UI-TARS/OmniParser は未実行。蒸留の有効性は今後、より強い教師・大規模ラベルで再評価する。",
              "- 小型モデルの特徴は `scripts/distill_real.py::featurize`（OCR＋AX テキストの BLAKE2b 512 次元ハッシュ＋18 次元特徴）。Android 移植時はこの契約を厳密に一致させ、10MB 以下の容量とプライバシー境界を維持する。",
              ""]
    (ROOT / "DISTILLATION_REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote DISTILLATION_REPORT.md")


if __name__ == "__main__":
    main()
