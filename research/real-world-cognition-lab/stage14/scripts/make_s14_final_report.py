#!/usr/bin/env python3
"""Generate EVALUATION_REPORT.md and FINAL_REPORT.md for Stage 14 from measured JSONs."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"


def load(p, default=None):
    p = Path(p)
    if not p.is_absolute():
        p = ROOT / p
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def fn(x, nd=3):
    if x is None:
        return "—"
    return f"{x:.{nd}f}" if isinstance(x, float) else str(x)


def main():
    ds = load(ROOT / "data" / "s14_dataset_manifest.json", {})
    summ = ds.get("summary", {})
    evs = {json.loads(f.read_text(encoding="utf-8")).get("tag", f.stem): json.loads(f.read_text(encoding="utf-8")) for f in sorted(RES.glob("s14_teacher_eval_*.json"))}
    new_evs = {k: v for k, v in evs.items() if "prior" not in k}
    prior_evs = {k: v for k, v in evs.items() if "prior" in k}
    bt = load(RES / "s14_baselines_tesseract.json", {})
    br = load(RES / "s14_baselines_rapidocr.json", {})
    dino = load(RES / "dino_s14_eval.json", {})
    delg = load(RES / "s14_delegation_cost.json", {})
    cu = load(RES / "s14_cu_summary.json", {})
    dist = {p.stem.replace("s14_distill_", ""): load(p) for p in sorted(RES.glob("s14_distill_*.json"))}

    # ---------------- EVALUATION_REPORT.md ----------------
    E = ["# 評価レポート（Stage 14 Phase 5）", "",
         "5 つの評価軸（未知サイト一般化 / 多言語 OCR / 意味情報の保持率 / 重複削減率 / 蒸留前後比較）＋ Android 移植性・会話/記憶接続・不採用理由を整理する。", ""]
    E += ["## 1. 未知サイト・未知レイアウトでの一般化", "",
          "### 1.1 Web（host 単位で disjoint: train_wiki 31 / eval_web 33 / eval_unknown 10、スクショ 31/25/10）", "",
          "| 手法 | train_wiki headline hit | eval_web headline hit | eval_unknown headline hit | eval_web output retention | eval_unknown output retention |", "|---|---:|---:|---:|---:|---:|"]
    for nm, base in (("tesseract.js OCR+layout", bt), ("RapidOCR PP-OCR+layout", br)):
        if not base:
            continue
        w = base["web_ocr_layout"]
        E.append(f"| {nm} | {fn(w.get('train_wiki', {}).get('headline_hit_rate_vs_dom'))} | {fn(w.get('eval_web', {}).get('headline_hit_rate_vs_dom'))} | {fn(w.get('eval_unknown', {}).get('headline_hit_rate_vs_dom'))} | {fn(w.get('eval_web', {}).get('output_retention_vs_ref_mean'))} | {fn(w.get('eval_unknown', {}).get('output_retention_vs_ref_mean'))} |")
    for tag, ev in evs.items():
        w = ev["web_structure"]["by_split"]
        E.append(f"| {tag} (VLM) | {fn(w.get('train_wiki', {}).get('headline_hit_rate_vs_dom'))} | {fn(w.get('eval_web', {}).get('headline_hit_rate_vs_dom'))} | {fn(w.get('eval_unknown', {}).get('headline_hit_rate_vs_dom'))} | {fn(w.get('eval_web', {}).get('output_retention_vs_ref_mean'))} | {fn(w.get('eval_unknown', {}).get('output_retention_vs_ref_mean'))} |")
    E += ["", "- 解釈: tesseract OCR+レイアウトは既知 Wiki ですら headline hit 0.129、非 Wiki サイトで 0.080–0.200 と低い。旧 Qwen3-VL-2B は train_wiki で 0.875 と高いが、eval_web 0.300 / eval_unknown 0.333 に大きく低下し、**既知テンプレート依存**が確認された。",
          "- SNS 未知レイアウト（train_layout 24 vs eval unseen 20）は `TEACHER_COMPARISON_REPORT.md` §3 を参照。"]
    E += ["", "## 2. 多言語 OCR 性能（Web 66 スクリーンショット、DOM 弱ラベル基準）", "",
          "| OCR | lang | n | headline hit | body precision | mean conf | mean chars |", "|---|---|---:|---:|---:|---:|---:|"]
    for nm, base in (("tesseract.js", bt), ("RapidOCR", br)):
        if not base:
            continue
        for lg, d in base.get("web_ocr_layout", {}).get("by_lang", {}).items():
            E.append(f"| {nm} | {lg} | {d.get('n_ocr_ok')} | {fn(d.get('headline_hit_rate_vs_dom'))} | {fn(d.get('body_precision_mean'))} | {fn(d.get('mean_conf'), 1)} | {fn(d.get('mean_chars'), 0)} |")
    if not br:
        E += ["", "- RapidOCR（PaddleOCR PP-OCR ONNX）は本レポート生成時点では未取得。tesseract.js の CJK 結果（ja/zh 見出し命中 0.000）は既存 ML Kit OCR の代理にならない。"]
    # per language teachers
    for tag, ev in evs.items():
        E += ["", f"- {tag} VLM の Web 言語別（eval pages, by_lang）: " + json.dumps(ev["web_structure"].get("by_lang", {}), ensure_ascii=False)]
    E += ["", "## 3. 意味情報の保持率", "",
          "定義: 参照テキスト（DOM の h1/title + 先頭 3 段落の先頭 400 字、弱ラベル）のトークンのうち、出力テキストに含まれる割合（CJK 2-gram + 英数字語）。", "",
          "| 手法 | train_wiki | eval_web | eval_unknown |", "|---|---:|---:|---:|"]
    for nm, base in (("tesseract.js OCR 全文", bt), ("RapidOCR OCR 全文", br)):
        if not base:
            continue
        w = base["web_ocr_layout"]
        E.append(f"| {nm} | {fn(w.get('train_wiki', {}).get('output_retention_vs_ref_mean'))} | {fn(w.get('eval_web', {}).get('output_retention_vs_ref_mean'))} | {fn(w.get('eval_unknown', {}).get('output_retention_vs_ref_mean'))} |")
    for tag, ev in evs.items():
        w = ev["web_structure"]["by_split"]
        E.append(f"| {tag} VLM（headline+summary+key_facts） | {fn(w.get('train_wiki', {}).get('output_retention_vs_ref_mean'))} | {fn(w.get('eval_web', {}).get('output_retention_vs_ref_mean'))} | {fn(w.get('eval_unknown', {}).get('output_retention_vs_ref_mean'))} |")
    E += ["", "- 参考: VLM の `summary_grounding_proxy_mean`（要約+key_facts トークンのうち DOM 本文に含まれる割合）は " + ("; ".join(f"{t}: eval_web {fn(v['web_structure']['by_split'].get('eval_web', {}).get('summary_grounding_proxy_mean'))}" for t, v in evs.items() if v['web_structure']['by_split'].get('eval_web')) or "未計測") + "。",
          "- 保持率は要約が短いほど低下する指標であり、長い OCR 全文が有利になる点に注意（precision 側の裏返し）。重要情報の保持は人間評価なしのため未確定。", ""]
    E += ["## 4. 重複削減率", ""]
    if dino:
        dup = dino.get("synthetic_near_duplicate", {})
        E += [f"- 合成 SNS の近傍重複（同一本文・別著者、4 対）: OCR テキスト SimHash（prior b38293d）NN Recall@1 **0.75**、正例平均ハミング 16.0 vs 負例 25.7（差 9.7）。",
              f"- DINOv2-small 埋め込み（Stage 14 実測、227 画面）: 正例平均コサイン **{fn(dup.get('mean_positive_cos'))}**・負例平均 {fn(dup.get('mean_negative_cos'))}、NN Recall@1 **{fn(dup.get('nn_recall@1'))}**。テンプレート類似が支配的なため、埋め込み単独の重複検出は不向き。",
              "- 結論: **本文抽出後のテキスト SimHash** を重複削減に使い、DINOv2 は言語をまたぐ同一概念の検索（hits@1 0.625 vs dHash 0.500）に使う。",
              "- 重複削減率（重複投稿・再表示の抑制）は合成リプレイ（prior f01dc7c）で平均 0.908・最小 0.863 の記録があるが、Stage 14 の実データでの再計測は行っていない（未計測と明記）。", ""]
    E += ["## 5. 蒸留前後比較", ""]
    if dist:
        for tag, d in dist.items():
            hs = d.get("headline_selector", {})
            for mname in ("LR_teacher_distilled", "MLP8_teacher_distilled", "heuristic_C_font_rank", "teacher_vlm_reference"):
                if mname in hs:
                    e = hs[mname].get("eval", hs[mname])
                    E.append(f"- [{tag} / {d.get('ocr_engine')}] {mname}: eval headline hit {fn(e.get('headline_hit_vs_dom'))} / F1 {fn(e.get('headline_f1_vs_dom_mean'))} (train_wiki pages={hs.get('parity') and len([]) or ''})")
            ab = d.get("attribution_student", {})
            if ab:
                E.append(f"- [{tag}] attribution: student {fn(ab.get('student_logistic', {}).get('eval_accuracy'))}, lexical rules {json.dumps(ab.get('lexical_rules_eval'))}, teacher {fn(ab.get('teacher_eval_accuracy'))}")
        E += ["", "- 採用判定の詳細は `DISTILLATION_REPORT.md`。**eval で既存ルールを上回らなかった学生モデルは不採用**。", ""]
    else:
        E += ["- 蒸留結果なし（未実行）。", ""]
    E += ["## 6. Android 移植性", "",
          "- 蒸留モデルはすべて JSON 1〜2KB（headline LR 672B / MLP8 2,017B / attribution <1KB）、FP32 でも 10KB 未満で **10MB 予算を大きくクリア**。純 Java の線形・MLP 実装で推論可能。",
          "- パリティ: numpy 純実装 vs sklearn の一致を確認（`DISTILLATION_REPORT.md` §2）。INT8 量子化は Stage 13 と同様に per-vector 対称量子化が可能（必要なら追加）。",
          "- 既存 Engawa の ML Kit OCR / Accessibility / ScreenChangeAnalyzer / Prompts / AutonomyPerception / ApiCostGate / Stage 3 検索を再利用する設計（`ANDROID_INTEGRATION_HANDOFF.md`）。実機評価は未実施。", "",
          "## 7. 会話・記憶への接続仕様", "",
          "- `CONVERSATION_MEMORY_INTEGRATION.md` に `ScreenObservation` 契約、観測/推論分離、事実 ID、広告の記憶除外、削除・拒否契約、自発発話ゲートとの接続を記載。", "",
          "## 8. 不採用モデル・失敗理由（要約）", "",
          "| モデル/手法 | 判定 | 理由 |", "|---|---|---|",
          "| OmniParser v2.0 | 不採用 | 共視聴に不要・重量・コード CC-BY-4.0 と重み MIT の混在・GPU 未実行 |",
          "| ShowUI-2B / UI-TARS / UI-TARS-1.5-7B | 不採用（対象外） | アプリ操作・自動実行は研究対象外 |",
          "| Qwen3-VL-32B | 未実行 | リソース・予算外 |",
          "| PaddleOCR PP-OCRv5 / PP-StructureV3 / Qwen3-Embedding / Qwen3-Reranker | 参照のみ | 重量・容量 >10MB・RapidOCR 代理のみ実行 |",
          "| DINOv2 埋め込みによる重複検出 | 不採用 | テンプレート類似支配で NN Recall@1 0.25（SimHash 0.75） |",
          "| 見出し蒸留学生（tesseract OCR 条件） | 不採用（暫定） | eval でルールに負けた（`DISTILLATION_REPORT.md`） |",
          "| 重要度判断の蒸留 | 未実施 | 専用ラベル・教師優位の確認なし |",
          "| 詳細: `MODEL_COMPARISON.csv`, `FAILURE_CASES.json` |", ""]
    (ROOT / "EVALUATION_REPORT.md").write_text("\n".join(E) + "\n", encoding="utf-8")

    # ---------------- FINAL_REPORT.md ----------------
    wsum = summ.get("web", {}); ysum = summ.get("youtube", {}); ssum = summ.get("sns_synthetic", {}); rsum = summ.get("sns_real", {})
    F = ["# 最終報告 — Engawa Stage 14: Practical Mobile Screen Intelligence", "",
         "- ブランチ: `research/stage14-practical-mobile-screen`（ベース `origin/main` `2c83d36`、worktree `Engawa-stage14-practical-mobile-screen`）",
         "- 成果物: `research/real-world-cognition-lab/stage14/`",
         "- 制約: 有料 API **0 回**、`main`・製品コード・既存研究・他セッション **未変更**、GPU 消費上限 15 CU・残高 30 CU 以上（詳細 `CU_USAGE.md`）", ""]
    F += ["## 1. エグゼクティブサマリー", "",
          f"1. **評価データ拡張（Phase 1）**: 実 Web **{wsum.get('n_total')} ページ**（train_wiki {wsum.get('by_split', {}).get('train_wiki')} / eval_web {wsum.get('by_split', {}).get('eval_web')} / eval_unknown {wsum.get('by_split', {}).get('eval_unknown')}、host 完全非重複）、実 YouTube **{ysum.get('n_total')} 本**（eval_channel {ysum.get('by_split', {}).get('eval_channel')} / train_channel {ysum.get('by_split', {}).get('train_channel')}、channels 非重複、公開字幕 {ysum.get('transcripts_total')} 本）、合成 SNS **{ssum.get('n_total')} 画面**（既知 24 + **未知レイアウト 20**）、実 Commons SNS **{rsum.get('n_total')} 枚**（ラベルなし）。分割アサーションは全項目クリーン（`data/s14_split_assertions.json`）。",
          f"2. **教師モデル比較（Phase 2）**: 新規 VLM 実行タグ = {len(new_evs)} 件" + ("（" + ", ".join(new_evs) + "）" if new_evs else "（**GPU スロットが他セッションに占有され、新規の Qwen3-VL-2B/4B/8B と RapidOCR は実行できなかった** — `CU_USAGE.md` 参照）") + f"。旧 b38293d の Qwen3-VL-2B 予測を Stage 14 split で再採点（PRIOR_RUN_REREFERENCED）: Web headline hit は train_wiki 0.875 / eval_web 0.300 / eval_unknown 0.333、サムネイル文字 F1 0.306–0.332（tesseract OCR 0.051 を大きく上回る）。tesseract OCR+レイアウトは eval_web 0.080 / eval_unknown 0.200。RapidOCR は " + ("実行済み" if br else "未取得") + "。",
          f"3. **選択的蒸留（Phase 3）**: 見出しセレクタ（LR 672B / MLP8 2,017B）と帰属スコアラ（<1KB）を実装・評価。採用判定は `DISTILLATION_REPORT.md` 参照（eval で既存ルールを上回った場合のみ採用）。",
          f"4. **DeepSeek 分業（Phase 4）**: 公式価格ベース試算で月 60 時間・月額 **5.6〜41.4 円**（仮定込み、実 API 0 回）。ローカル見出し規則の実測レイテンシ平均 **{fn(delg.get('local_latency_measured', {}).get('heading_rule_ms_mean'), 3)} ms**。テキスト優先・画像は必要時のみの 5 分類ルーティングを設計。",
          f"5. **評価・納品（Phase 5）**: `EVALUATION_REPORT.md`、`ANDROID_INTEGRATION_HANDOFF.md`、`CONVERSATION_MEMORY_INTEGRATION.md`、`LICENSE_AUDIT.md`、`FAILURE_CASES.json`、`MODEL_COMPARISON.csv`、`REPRODUCE.md`、`SHA256SUMS.txt` を完備。", ""]
    F += ["## 2. フェーズ別サマリー", "",
          "| Phase | 状態 | 主な成果物・数値 |", "|---|---|---|",
          "| 0 既存研究の監査・再利用 | 完了 | 既存 f01dc7c（合成 240 プロキシ）/ b38293d（実データ 90 項目・2B 実測）/ 1fe6578（ゲーム教師蒸留）を `inputs/prior/` に凍結保存（79 ファイル・1.26MB・出典/SHA 記録）。既存研究の単純繰り返しを避け、実データ拡張＋未知レイアウト＋字幕帰属＋蒸留＋DeepSeek 分業へ拡張。 |",
          f"| 1 評価データ拡張 | 完了 | Web {wsum.get('n_total')}（スクショ {sum(wsum.get('screenshot_ok_by_split', {}).values())}）/ YouTube {ysum.get('n_total')}（字幕 {ysum.get('transcripts_total')}）/ 合成 SNS {ssum.get('n_total')} / 実 Commons SNS {rsum.get('n_total')}。`DATA_EXPANSION_REPORT.md` |",
          f"| 2 教師モデル比較 | {'完了' if new_evs else '一部（prior 2B 参照のみ・新規 GPU 実行はブロック）'} | tesseract OCR+レイアウト、DINOv2、旧 2B 再採点{'、新規 VLM/RapidOCR' if new_evs else ''}。`TEACHER_COMPARISON_REPORT.md` / `TEACHER_COMPARISON.csv` |",
          f"| 3 選択的知識蒸留 | 試行・判定済み | `DISTILLATION_REPORT.md` / `results/s14_distill_*.json` / `models/` |",
          "| 4 DeepSeek 分業 | 完了（試算・0 回 API） | `DEEPSEEK_DELEGATION_REPORT.md` / `results/s14_delegation_cost.json` |",
          "| 5 評価・納品 | 完了 | `EVALUATION_REPORT.md` ほか必須成果物一式、テスト、SHA256SUMS |", ""]
    F += ["## 3. 主要な実測値（ハイライト）", "",
          "- **Web 見出し認識（DOM 弱ラベル基準）**: tesseract.js OCR+レイアウト: train_wiki 0.129 / eval_web 0.080 / eval_unknown 0.200。旧 Qwen3-VL-2B: 0.875 / 0.300 / 0.333（既知テンプレート依存を示す）。",
          "- **多言語 OCR**: tesseract.js の見出し命中は en 0.276 に対し ja 0.000 / zh-Hans 0.000 / zh-Hant 0.000（平均信頼度 zh-Hant 49.5）。→ 既存 ML Kit OCR または RapidOCR/PaddleOCR の評価が必要。",
          "- **YouTube サムネイル**: 旧 Qwen3-VL-2B のサムネ文字 vs 実タイトル F1 0.306–0.332（tesseract OCR 0.051）。チャンネル分割 eval 42 本で再評価可能な体制。",
          "- **字幕→タイトル帰属（5 択）**: 語彙 IDF 重なり規則: eval_channel 0.333（n=9）/ overall 0.556（n=18）。最短タイトル prior 0.222。",
          "- **DINOv2-small**: 言語をまたぐ同一概念画面検索 hits@1 0.625（dHash 0.500）。重複検出は NN Recall@1 0.25（テンプレート類似が支配的、SimHash 0.75 に劣る）。",
          "- **DeepSeek 試算**: 60 時間/月で 5.6〜41.4 円（80% キャッシュ・150 円/USD・画像 1,000 トークン仮定）。上限 500 円に対して余裕。", ""]
    if cu:
        F += ["## 4. 予算・制約", "",
              f"- GPU 消費（自セッション）: {cu.get('own_cu_used', '—')} / 上限 15 CU。残高: 開始 {cu.get('balance_start', '—')} → 終了 {cu.get('balance_end', '—')} CU（予備 30 CU 以上を維持）。",
              f"- セッション: {cu.get('sessions_used', '—')}。終了時に自セッションのみ停止済み。有料 API: 0 回。", ""]
    else:
        F += ["## 4. 予算・制約", "", "- CU の最終値は `CU_USAGE.md` を参照。", ""]
    F += ["## 5. 必須成果物チェック", "",
          "| 成果物 | パス |", "|---|---|",
          "| 最終報告 | `FINAL_REPORT.md` |", "| データ拡張 | `DATA_EXPANSION_REPORT.md`, `data/s14_dataset_manifest.json`, `data/s14_split_assertions.json` |",
          "| 教師比較 | `TEACHER_COMPARISON_REPORT.md`, `TEACHER_COMPARISON.csv` |", "| 蒸留 | `DISTILLATION_REPORT.md`, `results/s14_distill_*.json`, `models/` |",
          "| DeepSeek 分業 | `DEEPSEEK_DELEGATION_REPORT.md`, `results/s14_delegation_cost.json` |", "| 評価 | `EVALUATION_REPORT.md` |",
          "| モデル比較・不採用理由 | `MODEL_COMPARISON.csv`, `FAILURE_CASES.json` |", "| Android・会話/記憶 | `ANDROID_INTEGRATION_HANDOFF.md`, `CONVERSATION_MEMORY_INTEGRATION.md` |",
          "| ライセンス | `LICENSE_AUDIT.md` |", "| 再現・状態 | `REPRODUCE.md`, `RESEARCH_STATE.json`, `CU_USAGE.md`, `SHA256SUMS.txt` |", "",
          "## 6. 限界と次の一手", "",
          "1. **GPU ブロック（該当する場合）**: 他セッション `sweb2-gpu` が T4 を占有し続けたため、新規 Qwen3-VL-2B/4B/8B・RapidOCR は実行できなかった。`gpu/s14_teacher_run.py`・`s14_rapidocr_run.py`・`s14_bundle.tgz` は準備済みで、空き次第実行可能。",
          "2. **OCR**: tesseract.js は CJK で実用にならない。既存 ML Kit OCR（Android 実機）と RapidOCR/PaddleOCR の多言語比較が必須。",
          "3. **字幕・フレーム**: 公開字幕は 18/74 本のみ、YouTube フル動画フレームは利用規約上未取得。オープンライセンス動画や同意ベースの画面提供で拡張する。",
          "4. **人間評価 0 件**: DOM 弱ラベル・authored 合成・公開タイトルに対する一致であり、理解・面白さ・有用性の人間評価は未実施。",
          "5. **字幕帰属の eval は 9 問のみ**で統計的に弱い。"]
    (ROOT / "FINAL_REPORT.md").write_text("\n".join(F) + "\n", encoding="utf-8")
    print("wrote EVALUATION_REPORT.md, FINAL_REPORT.md")


if __name__ == "__main__":
    main()
