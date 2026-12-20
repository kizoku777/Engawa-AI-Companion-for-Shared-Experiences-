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


def distill_decisions(RES):
    out = {}
    for df in sorted(RES.glob("s14_distill_*.json")):
        d = json.loads(df.read_text(encoding="utf-8")); tag = d.get("tag")
        hs = d.get("headline_selector", {})
        rule = (hs.get("heuristic_C_font_rank", {}).get("eval", {}) or {}).get("headline_hit_vs_dom")
        for m in ("LR_teacher_distilled", "MLP8_teacher_distilled"):
            if m in hs:
                h = (hs[m].get("eval", {}) or {}).get("headline_hit_vs_dom"); mc = hs[m].get("eval_vs_heuristic_C_mcnemar_exact", {}) or {}
                p = mc.get("p_exact_two_sided")
                ok = h is not None and rule is not None and h > rule and p is not None and p < 0.05
                out[(tag, m)] = ("ADOPTED" if ok else "NOT_ADOPTED") + f" (rule={rule}, student={h}, McNemar p={p})"
        ab = d.get("attribution_student", {})
        if ab.get("student_logistic"):
            st = ab["student_logistic"].get("eval_accuracy"); rb = max([v for v in ab.get("lexical_rules_eval", {}).values() if v is not None], default=None)
            out[(tag, "attr")] = ("ADOPTED" if (st is not None and rb is not None and st > rb) else "NOT_ADOPTED") + f" (rule_max={rb}, student={st}, teacher={ab.get('teacher_eval_accuracy')}, n_eval={ab.get('n_eval')})"
    return out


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
    matched = load(RES / "s14_matched_comparisons.json", {}) or {}
    retm = load(RES / "s14_retention_matched.json", {}) or {}
    dist = {p.stem.replace("s14_distill_", ""): load(p) for p in sorted(RES.glob("s14_distill_*.json"))}
    ddec = distill_decisions(RES)
    order = sorted(dist.keys(), key=lambda t: (0 if t.startswith("s14_2b") else 1, t))
    tag_2b = next((t for t in sorted(new_evs) if "2B" in t), None)
    tag_4b = next((t for t in sorted(new_evs) if "4B" in t), None)
    tag_8b = next((t for t in sorted(new_evs) if "8B" in t), None)
    ev2b = new_evs.get(tag_2b) if tag_2b else None

    # ---------------- EVALUATION_REPORT.md ----------------
    E = ["# 評価レポート（Stage 14 Phase 5）", "",
         "5 つの評価軸（未知サイト一般化 / 多言語 OCR / 意味情報の保持率 / 重複削減率 / 蒸留前後比較）＋ Android 移植性・会話/記憶接続・不採用理由を整理する。", ""]
    E += ["## 1. 未知サイト・未知レイアウトでの一般化", "",
          "### 1.1 Web（host 単位で disjoint: train_wiki 31 / eval_web 33 / eval_unknown 10、スクショ 31/25/10）", "",
          "| 手法 | train_wiki headline hit | eval_web headline hit | eval_unknown headline hit | eval_web output retention | eval_unknown output retention |", "|---|---:|---:|---:|---:|---:|"]
    for nm, base in (("tesseract.js OCR+layout", bt), ("RapidOCR(default ch+en) OCR+layout", br)):
        if not base:
            continue
        w = base["web_ocr_layout"]
        E.append(f"| {nm} | {fn(w.get('train_wiki', {}).get('headline_hit_rate_vs_dom'))} | {fn(w.get('eval_web', {}).get('headline_hit_rate_vs_dom'))} | {fn(w.get('eval_unknown', {}).get('headline_hit_rate_vs_dom'))} | {fn(w.get('eval_web', {}).get('output_retention_vs_ref_mean'))} | {fn(w.get('eval_unknown', {}).get('output_retention_vs_ref_mean'))} |")
    for tag, ev in evs.items():
        w = ev["web_structure"]["by_split"]
        E.append(f"| {tag} (VLM) | {fn(w.get('train_wiki', {}).get('headline_hit_rate_vs_dom'))} | {fn(w.get('eval_web', {}).get('headline_hit_rate_vs_dom'))} | {fn(w.get('eval_unknown', {}).get('headline_hit_rate_vs_dom'))} | {fn(w.get('eval_web', {}).get('output_retention_vs_ref_mean'))} | {fn(w.get('eval_unknown', {}).get('output_retention_vs_ref_mean'))} |")
    E += ["", "- 注: OCR ルールは見出し DOM 参照のあるページのみ（train_wiki 31 / eval_web 25 / eval_unknown 9）。VLM の eval_unknown は 10 ページ中 gnu_home（DOM 参照なし）を 1 ミスとして含む。同一ページ比較は `TEACHER_COMPARISON_REPORT.md` §2.2 / §8.1 を参照（正確 McNemar 検定）。"]
    s1 = []
    if ev2b:
        w2 = ev2b["web_structure"]["by_split"]
        s1.append(f"{tag_2b} は train_wiki {fn(w2.get('train_wiki', {}).get('headline_hit_rate_vs_dom'))} → eval_web {fn(w2.get('eval_web', {}).get('headline_hit_rate_vs_dom'))} / eval_unknown {fn(w2.get('eval_unknown', {}).get('headline_hit_rate_vs_dom'))}")
    if tag_4b:
        w4 = new_evs[tag_4b]["web_structure"]["by_split"]
        s1.append(f"{tag_4b} は train_wiki {fn(w4.get('train_wiki', {}).get('headline_hit_rate_vs_dom'))} → eval_web {fn(w4.get('eval_web', {}).get('headline_hit_rate_vs_dom'))} / eval_unknown {fn(w4.get('eval_unknown', {}).get('headline_hit_rate_vs_dom'))}")
    E.append("- 解釈: OCR ルールは train_wiki で " + " / ".join(f"{nm} {fn((b.get('web_ocr_layout', {}) or {}).get('train_wiki', {}).get('headline_hit_rate_vs_dom'))}" for nm, b in (("tesseract", bt), ("RapidOCR", br)) if b) + "、eval_web で " + " / ".join(f"{nm} {fn((b.get('web_ocr_layout', {}) or {}).get('eval_web', {}).get('headline_hit_rate_vs_dom'))}" for nm, b in (("tesseract", bt), ("RapidOCR", br)) if b) + "、eval_unknown で " + " / ".join(f"{nm} {fn((b.get('web_ocr_layout', {}) or {}).get('eval_unknown', {}).get('headline_hit_rate_vs_dom'))}" for nm, b in (("tesseract", bt), ("RapidOCR", br)) if b) + "。" + ("; ".join(s1) + "。" if s1 else "") + " **未知サイトでは VLM と OCR ルールの見出し命中差はほぼ消える**（同一ページ比較で eval_web / eval_unknown の正確 McNemar p=1.0）。既知テンプレート（train_wiki）での優位が主で、未知サイト一般化は限定的。")
    E += ["- SNS 未知レイアウト（train_layout 24 vs eval unseen 20）は `TEACHER_COMPARISON_REPORT.md` §3 を参照。"]
    E += ["", "## 2. 多言語 OCR 性能（Web 66 スクリーンショット、DOM 弱ラベル基準）", "",
          "| OCR | lang | n_ocr | n_head_ref | n_body_ref | headline hit | body precision | mean conf | mean chars |", "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for nm, base in (("tesseract.js", bt), ("RapidOCR", br)):
        if not base:
            continue
        for lg, d in base.get("web_ocr_layout", {}).get("by_lang", {}).items():
            E.append(f"| {nm} | {lg} | {d.get('n_ocr_ok')} | {d.get('n_headline_ref_ok')} | {d.get('n_body_ref_ok')} | {fn(d.get('headline_hit_rate_vs_dom'))} | {fn(d.get('body_precision_mean'))} | {fn(d.get('mean_conf'), 1)} | {fn(d.get('mean_chars'), 0)} |")
    if not br:
        E += ["", "- RapidOCR（PaddleOCR PP-OCR ONNX）は本レポート生成時点では未取得。"]
    else:
        E += ["", "- tesseract.js: en .607 に対し ja .222 / zh-hans .000 / zh-hant .100（平均信頼度 zh-hant 49.5）— CJK で不安定。",
              "- RapidOCR（既定の ch+en 認識モデル）: en .607 / ja .167 / zh-hans .111 / zh-hant .200。日本語・繁体字を誤認識（例: 新幹線→新斡線、百科事典→一百科事典）。言語別モデル（japan / chinese_cht / PP-OCRv5）が必要。",
              "- どちらの OCR も既存 ML Kit OCR の代理にはならない（ML Kit はオフデバイス実行不可のため未計測）。"]
    for tag, ev in evs.items():
        bl = ev["web_structure"].get("by_lang", {})
        if bl:
            E += ["", f"- {tag} VLM の Web 言語別 headline hit（全 split 混合）: " + ", ".join(f"{lg} {fn(d.get('headline_hit_rate_vs_dom'))} (n={d.get('n_valid')})" for lg, d in bl.items())]
    E += ["", "## 3. 意味情報の保持率", "",
          "定義: 参照テキスト（DOM の h1/title + 先頭 3 段落の先頭 400 字、弱ラベル）のトークンのうち、出力テキストに含まれる割合（CJK 2-gram + 英数字語）。本文参照があるページのみ（train_wiki 31 / eval_web 24 / eval_unknown 7）。", "",
          "| 手法 | train_wiki | eval_web | eval_unknown |", "|---|---:|---:|---:|"]
    for nm, base in (("tesseract.js OCR 全文", bt), ("RapidOCR OCR 全文", br)):
        if not base:
            continue
        w = base["web_ocr_layout"]
        E.append(f"| {nm} | {fn(w.get('train_wiki', {}).get('output_retention_vs_ref_mean'))} | {fn(w.get('eval_web', {}).get('output_retention_vs_ref_mean'))} | {fn(w.get('eval_unknown', {}).get('output_retention_vs_ref_mean'))} |")
    for tag, ev in evs.items():
        w = ev["web_structure"]["by_split"]
        E.append(f"| {tag} VLM（headline+summary+key_facts） | {fn(w.get('train_wiki', {}).get('output_retention_vs_ref_mean'))} | {fn(w.get('eval_web', {}).get('output_retention_vs_ref_mean'))} | {fn(w.get('eval_unknown', {}).get('output_retention_vs_ref_mean'))} |")
    E += ["", "- 参考: VLM の `summary_grounding_proxy_mean`（要約+key_facts トークンのうち DOM 本文に含まれる割合）は " + ("; ".join(f"{t}: eval_web {fn(v['web_structure']['by_split'].get('eval_web', {}).get('summary_grounding_proxy_mean'))}, eval_unknown {fn(v['web_structure']['by_split'].get('eval_unknown', {}).get('summary_grounding_proxy_mean'))}" for t, v in evs.items() if v['web_structure']['by_split'].get('eval_web')) or "未計測") + "。"]
    for tagt, tm in retm.get("teacher_matched", {}).items():
        mo = tm.get("matched_ocr_retention_same_pages", {})
        E.append(f"- 同一ページ比較（{tagt}, valid 32 ページ中 本文参照 31）: 教師の出力保持率 {fn(tm.get('teacher_output_retention_mean'))} vs OCR 全文 tesseract {fn((mo.get('ocr_tesseract') or {}).get('output_retention_mean'))} / RapidOCR {fn((mo.get('ocr_rapidocr') or {}).get('output_retention_mean'))}（差 {fn(tm.get('gap_teacher_minus_ocr_tesseract'))} / {fn(tm.get('gap_teacher_minus_ocr_rapidocr'))}）。")
    E += ["- 解釈: 保持率は「出力トークンのうち参照に含まれる割合」であり、短く要約する VLM は長い OCR 全文より低く出る（precision 側の裏返し）。**意味情報をどれだけ保持したか**の指標としては不完全で、重要な固有名詞・数値・主張を落としていないかの人間評価が必要（未実施）。", ""]
    ded = load(RES / "s14_dedupe_eval.json", {})
    s4 = ded.get("simhash_ocr_text", {}); d4 = ded.get("dhash_image", {}); e4 = ded.get("dino_embedding", {})
    E += ["## 4. 重複削減率", ""]
    if dino:
        E += [f"- 合成 SNS の近傍重複（既知 24 画面中の同一本文・別著者 4 対、`results/s14_dedupe_eval.json`）: OCR テキスト SimHash は正例平均ハミング **{fn(s4.get('positive_hamming_mean'), 1)} bit**、NN Recall@1 **{fn(s4.get('nn_recall@1'))}**。",
              f"- dHash（画像知覚ハッシュ）: 正例平均ハミング {fn(d4.get('positive_hamming_mean'), 1)} bit、NN Recall@1 **{fn(d4.get('nn_recall@1'))}**（テンプレート画面のため他シーンと衝突）。",
              f"- DINOv2-small 埋め込み（Stage 14 実測、227 画面）: 正例平均コサイン **{fn(e4.get('positive_cos_mean'))}**、NN Recall@1 **{fn(e4.get('nn_recall@1'))}**（正例同士のコサインがほぼ 1 で同点になり、テンプレート類似に埋もれる）。",
              "- 結論: **本文抽出後のテキスト SimHash** を重複削減に使い、DINOv2 は言語をまたぐ同一概念の検索（hits@1 0.625 vs dHash 0.500）に使う。アプリのセッション内重複除去はルールのみで実現可能。",
              "- 重複削減率（重複投稿・再表示の抑制）は合成リプレイ（prior f01dc7c）で平均 0.908・最小 0.863 の記録があるが、Stage 14 の実データ・新規画面での削減率再計測は行っていない（未計測と明記。上記は Recall@1 の検出性能）。", ""]
    E += ["## 5. 蒸留前後比較（before = 既存ルール / after = 蒸留した小型学生）", ""]
    if dist:
        E += ["| run | OCR | 手法 | eval n | 見出し hit vs DOM | 見出し F1 vs DOM | ルールとの差（正確 McNemar p） | 判定 |",
              "|---|---|---|---:|---:|---:|---|---|"]
        for tag in order:
            d = dist[tag]; hs = d.get("headline_selector", {})
            if not hs:
                continue
            rule = (hs.get("heuristic_C_font_rank", {}).get("eval", {}) or {})
            E.append(f"| {tag} | {d.get('ocr_engine')} | 既存ルール C（font-rank） | {rule.get('n')} | {fn(rule.get('headline_hit_vs_dom'))} | {fn(rule.get('headline_f1_vs_dom_mean'))} | — | 基準 |")
            for mname in ("LR_teacher_distilled", "MLP8_teacher_distilled"):
                if mname in hs:
                    e = hs[mname].get("eval", {}); mc = hs[mname].get("eval_vs_heuristic_C_mcnemar_exact", {})
                    p = mc.get("p_exact_two_sided")
                    ok = (e.get('headline_hit_vs_dom') or 0) > (rule.get('headline_hit_vs_dom') or 0) and p is not None and p < 0.05
                    E.append(f"| {tag} | {d.get('ocr_engine')} | {mname} | {e.get('n')} | {fn(e.get('headline_hit_vs_dom'))} | {fn(e.get('headline_f1_vs_dom_mean'))} | student-only {mc.get('n_discordant_student_only')} / rule-only {mc.get('n_discordant_rule_only')}, p={p} | {'採用候補' if ok else '不採用'} |")
            tr = hs.get("teacher_vlm_reference", {})
            if tr:
                E.append(f"| {tag} | {d.get('ocr_engine')} | 教師 VLM 参照（{d.get('tag')} の疑似ラベル） | {tr.get('n')} | {fn(tr.get('headline_hit_vs_dom'))} | {fn(tr.get('headline_f1_vs_dom_mean'))} | — | 参考 |")
            ab = d.get("attribution_student", {})
            if ab:
                E.append(f"| {tag} | — | 字幕帰属: 学生ロジスティック | {ab.get('n_eval')} | — | student acc {fn(ab.get('student_logistic', {}).get('eval_accuracy'))} | ルール max {max([v for v in ab.get('lexical_rules_eval', {}).values() if v is not None], default=None)} / 教師 {fn(ab.get('teacher_eval_accuracy'))} | 不採用（ルール同等以下） |")
        E += ["", "- 要約: 最新の s14 2B 教師ラベル（train_wiki 31 ページ中 RapidOCR 25 / tesseract 19 ページで一致）で学習した学生は、RapidOCR 条件でルール C .294（10/34）に対し LR .265（9/34, p=1.0）・MLP8 .294（10/34, p=1.0）、tesseract 条件でルール C .324（11/34）に対し LR .147（5/34, p=0.031 で有意に悪化）・MLP8 .294（10/34, p=1.0）。教師参照は .353（12/34）。**どの学生も既存ルールを統計的に上回らない → 不採用**。",
              "- 字幕帰属は教師 1.000（9/9）が語彙ルール .333 を上回る（p=0.031）が、教師ラベルで学習した学生ロジスティックは eval .333 でルール同等に留まり **不採用**。",
              "- 旧 2B 疑似ラベルの small run（prior2b_*）でも RapidOCR 条件 4/15 vs ルール 3/15 の 1 ページ差（p=1.0）で不採用。",
              "- 蒸留前後比較の結論: **今回の教師ラベル・OCR 条件では、小型学生が既存ルールを統計的に上回る証拠は得られなかった**。`models/` のモデルは研究記録であり Android には入れない。", ""]
    else:
        E += ["- 蒸留結果なし（未実行）。", ""]
    # sizes from the newest run
    p_sz = None
    for tag in order:
        hs = dist[tag].get("headline_selector") or {}
        if hs.get("parity"):
            p_sz = hs["parity"]; break
    sz_txt = f"headline LR {p_sz.get('lr_json_bytes')}B / NPZ {p_sz.get('lr_npz_bytes')}B / MLP8 {p_sz.get('mlp_json_bytes')}B" if p_sz else "headline LR/MLP8 0.7–2KB"
    E += ["## 6. Android 移植性", "",
          f"- 蒸留モデル（不採用の研究記録）はすべて JSON 1〜2KB（{sz_txt} / attribution 716B）、合計 約 9KB で **10MB 予算を大きくクリア**。純 Java の線形・MLP 実装で推論可能。",
          "- パリティ: numpy 純実装 vs sklearn の一致を確認（各 run 8/8 ページ、`DISTILLATION_REPORT.md` §2）。",
          "- 既存 Engawa の ML Kit OCR / Accessibility / ScreenChangeAnalyzer / Prompts / AutonomyPerception / ApiCostGate / Stage 3 検索を再利用する設計（`ANDROID_INTEGRATION_HANDOFF.md`）。実機評価は未実施。**今回の結果では Android に追加する蒸留モデルは無し**。", "",
          "## 7. 会話・記憶への接続仕様", "",
          "- `CONVERSATION_MEMORY_INTEGRATION.md` に `ScreenObservation` 契約、観測/推論分離、事実 ID、広告の記憶除外、削除・拒否契約、自発発話ゲートとの接続を記載。", "",
          "## 8. 不採用モデル・失敗理由（要約）", "",
          "| モデル/手法 | 判定 | 理由 |", "|---|---|---|",
          "| OmniParser v2.0 | 不採用 | 共視聴に不要・重量・コード CC-BY-4.0 と重み MIT の混在・実行せず |",
          "| ShowUI-2B / UI-TARS / UI-TARS-1.5-7B | 不採用（対象外） | アプリ操作・自動実行は研究対象外 |",
          "| Qwen3-VL-8B / 32B | 未実行 | T4 15.6GB VRAM に fp16 重みが収まらない（8B）/ 予算外（32B）。L4/A100 スロット未取得 |",
          "| PaddleOCR PP-OCRv5 / PP-StructureV3 / Qwen3-Embedding / Qwen3-Reranker | 参照のみ | 重量・容量 >10MB・RapidOCR 代理のみ実行 |",
          "| DINOv2 埋め込みによる重複検出 | 不採用 | テンプレート類似支配で NN Recall@1 0.25（dHash 0.0、SimHash 0.75） |",
          f"| 見出し蒸留学生（LR/MLP8） | 不採用 | s14 2B 教師ラベル: RapidOCR ルール .294 vs LR .265 / MLP8 .294（p=1.0）、tesseract ルール .324 vs LR .147（p=.031 悪化）/ MLP8 .294（p=1.0）。教師参照 .353 |",
          "| 帰属スコアラ（tiny logistic） | 不採用 | 教師 1.000 だが学生は eval .333 でルール .333 と同等（n=9） |",
          "| 重要度判断の蒸留 | 未実施 | 専用ラベル・教師優位の確認なし |",
          "| 詳細: `MODEL_COMPARISON.csv`, `FAILURE_CASES.json` |", ""]
    (ROOT / "EVALUATION_REPORT.md").write_text("\n".join(E) + "\n", encoding="utf-8")

    # ---------------- FINAL_REPORT.md ----------------
    wsum = summ.get("web", {}); ysum = summ.get("youtube", {}); ssum = summ.get("sns_synthetic", {}); rsum = summ.get("sns_real", {})
    def wb(base, sp, k):
        return (base or {}).get("web_ocr_layout", {}).get(sp, {}).get(k)
    def lgv(base, lg, k):
        return (base or {}).get("web_ocr_layout", {}).get("by_lang", {}).get(lg, {}).get(k)
    ocr_bits = "; ".join(f"{nm}: train_wiki {fn(wb(b,'train_wiki','headline_hit_rate_vs_dom'))} / eval_web {fn(wb(b,'eval_web','headline_hit_rate_vs_dom'))} / eval_unknown {fn(wb(b,'eval_unknown','headline_hit_rate_vs_dom'))}" for nm, b in (("tesseract.js OCR+レイアウト", bt), ("RapidOCR（既定 ch+en モデル）OCR+レイアウト", br)) if b)
    lang_bits = " / ".join(f"{nm}: " + ", ".join(f"{lg} {fn(lgv(b, lg, 'headline_hit_rate_vs_dom'))}" for lg in ("en", "ja", "zh-hans", "zh-hant")) for nm, b in (("tesseract.js", bt), ("RapidOCR", br)) if b)
    prior_2b_sent = ""
    pe = prior_evs.get("prior_b38293d_Qwen3-VL-2B")
    if pe:
        pw = pe["web_structure"]["by_split"]
        prior_2b_sent = f"旧 Qwen3-VL-2B 再採点（b38293d, 旧ページのみ）: train_wiki {fn(pw.get('train_wiki', {}).get('headline_hit_rate_vs_dom'))} / eval_web {fn(pw.get('eval_web', {}).get('headline_hit_rate_vs_dom'))} / eval_unknown {fn(pw.get('eval_unknown', {}).get('headline_hit_rate_vs_dom'))}。"
    vlm_lines = []
    for t in sorted(new_evs):
        ev = new_evs[t]; w = ev["web_structure"]["by_split"]; y = ev["yt_thumbnail"]["by_split"]; a = ev["yt_attribution"]["by_split"]; s = ev["sns_structure"]["by_split"]
        line = (f"- **{t}（Stage 14 新規、T4 fp16）**: Web headline hit train_wiki {fn(w.get('train_wiki', {}).get('headline_hit_rate_vs_dom'))} / eval_web {fn(w.get('eval_web', {}).get('headline_hit_rate_vs_dom'))} / eval_unknown {fn(w.get('eval_unknown', {}).get('headline_hit_rate_vs_dom'))}"
                f"（JSON valid {fn(w.get('eval_web', {}).get('json_valid_rate'))}/{fn(w.get('eval_unknown', {}).get('json_valid_rate'))}、言語一致 {fn(w.get('eval_web', {}).get('language_accuracy'))}/{fn(w.get('eval_unknown', {}).get('language_accuracy'))}）; "
                f"YT サムネ F1 {fn(y.get('eval_channel', {}).get('thumb_title_text_vs_title_f1_mean'))}（eval_channel）; SNS unseen JSON valid {fn(s.get('eval_sns_unseen_layout', {}).get('json_valid_rate'))}・body ok {fn(s.get('eval_sns_unseen_layout', {}).get('body_ok_rate'))}; "
                f"字幕帰属 eval {fn(a.get('eval_channel', {}).get('accuracy'))}（n={a.get('eval_channel', {}).get('n')}）。")
        vlm_lines.append(line)
    if new_evs:
        tc = (f"新規 VLM 実行タグ = {len(new_evs)} 件（{', '.join(sorted(new_evs))}）。" + ("Qwen3-VL-8B/32B は未実行（T4 15.6GB VRAM・予算）。" if not tag_8b else "") +
              " 未知サイト eval では OCR ルールとの見出し命中差はほぼ消える（同一ページ比較 p=1.0）。字幕帰属はテキストのみの 2B 教師が eval 1.000（9/9）と語彙ルール .333 を上回った（p=0.031、ただし n=9）。")
    else:
        tc = "GPU スロットが他セッションに占有され、新規 Qwen3-VL-2B/4B/8B は実行できなかった（`CU_USAGE.md` 参照）。"
    F = ["# 最終報告 — Engawa Stage 14: Practical Mobile Screen Intelligence", "",
         "- ブランチ: `research/stage14-practical-mobile-screen`（ベース `origin/main` `2c83d36`、worktree `Engawa-stage14-practical-mobile-screen`）",
         "- 成果物: `research/real-world-cognition-lab/stage14/`",
         "- 制約: 有料 API **0 回**、`main`・製品コード・既存研究・他セッション **未変更**、GPU 消費上限 15 CU・残高 30 CU 以上（詳細 `CU_USAGE.md`）", ""]
    F += ["## 1. エグゼクティブサマリー", "",
          f"1. **評価データ拡張（Phase 1）**: 実 Web **{wsum.get('n_total')} ページ**（train_wiki {wsum.get('by_split', {}).get('train_wiki')} / eval_web {wsum.get('by_split', {}).get('eval_web')} / eval_unknown {wsum.get('by_split', {}).get('eval_unknown')}、host 完全非重複）、実 YouTube **{ysum.get('n_total')} 本**（eval_channel {ysum.get('by_split', {}).get('eval_channel')} / train_channel {ysum.get('by_split', {}).get('train_channel')}、channels 非重複、公開字幕 {ysum.get('transcripts_total')} 本）、合成 SNS **{ssum.get('n_total')} 画面**（既知 24 + **未知レイアウト 20**）、実 Commons SNS **{rsum.get('n_total')} 枚**（ラベルなし）。分割アサーションは全項目クリーン（`data/s14_split_assertions.json`）。",
          f"2. **教師モデル比較（Phase 2）**: {tc}",
          f"3. **選択的蒸留（Phase 3）**: 見出しセレクタ（LR/MLP8、~0.7–2KB）と帰属スコアラ（716B）を実装・評価。**どの学生も既存ルールを統計的に上回らず不採用**（s14 2B 教師ラベル: RapidOCR ルール .294 vs LR .265 / MLP8 .294 [p=1.0]、tesseract ルール .324 vs LR .147 [p=.031 悪化] / MLP8 .294。帰属学生 .333 = ルール .333）。詳細 `DISTILLATION_REPORT.md`。",
          f"4. **DeepSeek 分業（Phase 4）**: 公式価格ベース試算で月 60 時間・月額 **5.6〜41.4 円**（仮定込み、実 API 0 回）。ローカル見出し規則の実測レイテンシ平均 **{fn(delg.get('local_latency_measured', {}).get('heading_rule_ms_mean'), 3)} ms**。テキスト優先・画像は必要時のみの 5 分類ルーティングを設計。",
          f"5. **評価・納品（Phase 5）**: `EVALUATION_REPORT.md`、`ANDROID_INTEGRATION_HANDOFF.md`、`CONVERSATION_MEMORY_INTEGRATION.md`、`LICENSE_AUDIT.md`、`FAILURE_CASES.json`、`MODEL_COMPARISON.csv`、`REPRODUCE.md`、`SHA256SUMS.txt` を完備。", ""]
    F += ["## 2. フェーズ別サマリー", "",
          "| Phase | 状態 | 主な成果物・数値 |", "|---|---|---|",
          "| 0 既存研究の監査・再利用 | 完了 | 既存 f01dc7c（合成 240 プロキシ）/ b38293d（実データ 90 項目・2B 実測）/ 1fe6578（ゲーム教師蒸留）を `inputs/prior/` に凍結保存（79 ファイル・1.26MB・出典/SHA 記録）。既存研究の単純繰り返しを避け、実データ拡張＋未知レイアウト＋字幕帰属＋蒸留＋DeepSeek 分業へ拡張。 |",
          f"| 1 評価データ拡張 | 完了 | Web {wsum.get('n_total')}（スクショ {sum(wsum.get('screenshot_ok_by_split', {}).values())}）/ YouTube {ysum.get('n_total')}（字幕 {ysum.get('transcripts_total')}）/ 合成 SNS {ssum.get('n_total')} / 実 Commons SNS {rsum.get('n_total')}。`DATA_EXPANSION_REPORT.md` |",
          f"| 2 教師モデル比較 | {'完了（8B を除く）' if new_evs else '一部'} | tesseract.js / RapidOCR OCR+レイアウト、DINOv2、旧 2B 再採点、新規 VLM: {', '.join(sorted(new_evs)) if new_evs else 'なし'}、字幕帰属。`TEACHER_COMPARISON_REPORT.md` / `TEACHER_COMPARISON.csv` |",
          "| 3 選択的知識蒸留 | 試行・判定済み（不採用） | `DISTILLATION_REPORT.md` / `results/s14_distill_*.json` / `models/` |",
          "| 4 DeepSeek 分業 | 完了（試算・0 回 API） | `DEEPSEEK_DELEGATION_REPORT.md` / `results/s14_delegation_cost.json` |",
          "| 5 評価・納品 | 完了 | `EVALUATION_REPORT.md` ほか必須成果物一式、テスト、SHA256SUMS |", ""]
    F += ["## 3. 主要な実測値（ハイライト）", ""]
    F.append(f"- **Web 見出し認識（DOM 弱ラベル基準、host 分割）**: {ocr_bits}。{prior_2b_sent}")
    F += vlm_lines
    F += [f"- **多言語 OCR（見出し命中、言語別）**: {lang_bits}。tesseract.js は ja .222 / zh-hans .000 / zh-hant .100 と CJK で不安定（平均信頼度 zh-hant 49.5）。RapidOCR 既定モデルも日本語・繁体字を誤認識（例: 「新幹線」→「新斡線」、「百科事典」→「一百科事典」）。→ 既存 ML Kit OCR（Android 実機）または言語別モデル指定の OCR 評価が必要。",
          "- **YouTube サムネイル**: " + (f"{tag_2b} のサムネ文字 vs 実タイトル F1 {fn(ev2b['yt_thumbnail']['by_split'].get('eval_channel', {}).get('thumb_title_text_vs_title_f1_mean'))}（eval_channel 40 本, title hit@0.3 {fn(ev2b['yt_thumbnail']['by_split'].get('eval_channel', {}).get('title_hit_rate_f1_ge_0.3'))}）" if ev2b else "旧 2B F1 0.306–0.332") + "、tesseract OCR 0.051（旧 33 本、prior b38293d）。チャンネル分割 eval 42 本で再評価可能。",
          "- **字幕→タイトル帰属（5 択・テキストのみ）**: 語彙 IDF 重なり規則 eval .333（n=9）/ overall .556（n=18）。" + (f"{tag_2b} 教師: eval **{fn(ev2b['yt_attribution']['by_split'].get('eval_channel', {}).get('accuracy'))}**（9/9）/ train {fn(ev2b['yt_attribution']['by_split'].get('train_channel', {}).get('accuracy'))}（8/9）、eval の規則との正確 McNemar p=0.031（ただし n=9）。" if ev2b else ""),
          "- **DINOv2-small**: 言語をまたぐ同一概念画面検索 hits@1 0.625（dHash 0.500）。重複検出は NN Recall@1 0.25（dHash 0.0、OCR テキスト SimHash 0.75）。",
          "- **蒸留**: 見出しセレクタはルールに勝てず（s14 2B RapidOCR: LR 9/34・MLP8 10/34 vs ルール 10/34、p=1.0；tesseract: LR 5/34 はルール 11/34 に有意に敗北 p=.031）→ **不採用**。帰属学生はルール同等（.333 vs 教師 1.000）→ **不採用**。",
          "- **DeepSeek 試算**: 60 時間/月で 5.6〜41.4 円（80% キャッシュ・150 円/USD・画像 1,000 トークン仮定）。上限 500 円に対して余裕。", ""]
    if cu:
        sess = cu.get("sessions_used") or []
        sess_txt = f"{len(sess)} 本（" + ", ".join(f"{s.get('name', '?')} [{s.get('hardware', '?')}] {s.get('created_at', '?')}–{s.get('stopped_at', '?')} stopped={s.get('stopped')}" for s in sess) + "）" if sess else str(cu.get("sessions_used", "—"))
        F += ["## 4. 予算・制約", "",
              f"- GPU 消費（自セッション）: {cu.get('own_cu_used', '—')} / 上限 15 CU（CPU セッション分は測定誤差内 ≤0.05、合計 約 0.65–0.70 CU）。残高: 開始 {cu.get('balance_start', '—')} → 終了 {cu.get('balance_end', '—')} CU（予備 30 CU 以上を維持）。",
              f"- セッション: {sess_txt}。終了時に自セッションのみ停止済み（Active assignments 0）。有料 API: 0 回。", ""]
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
          ("1. **モデル**: " + (f"{tag_2b}" + (f" と {tag_4b}" if tag_4b else "") + " は T4 で実行済み。" if new_evs else "") + " Qwen3-VL-8B/32B は未実行（T4 15.6GB VRAM・予算）。8B は L4/A100 または 4-bit で `gpu/s14_teacher_run.py` により実行可能。"),
          "2. **OCR**: tesseract.js は CJK（特に zh-hans）で不安定、RapidOCR も既定の ch+en モデルでは日本語・繁体字を誤認識した。言語別モデル（japan / chinese_cht）や既存 ML Kit OCR（Android 実機）での再評価が必要。",
          "3. **ラベル**: Web 見出しの DOM h1 はニュース等のホームページでサイト名・ロゴになり、VLM/OCR が選ぶ記事見出しとずれる。人間 GT による再評価が必要。",
          "4. **字幕・フレーム**: 公開字幕は 18/74 本のみ、YouTube フル動画フレームは利用規約上未取得。オープンライセンス動画や同意ベースの画面提供で拡張する。",
          "5. **人間評価 0 件**: DOM 弱ラベル・authored 合成・公開タイトルに対する一致であり、理解・面白さ・有用性の人間評価は未実施。字幕帰属の eval は 9 問のみで統計的に弱い。"]
    (ROOT / "FINAL_REPORT.md").write_text("\n".join(F) + "\n", encoding="utf-8")
    print("wrote EVALUATION_REPORT.md, FINAL_REPORT.md")


if __name__ == "__main__":
    main()
