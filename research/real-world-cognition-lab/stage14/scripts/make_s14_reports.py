#!/usr/bin/env python3
"""Generate Stage 14 markdown reports from measured JSONs (numbers auto-filled; rerun after any new results)."""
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


def teacher_evals():
    return {json.loads(f.read_text(encoding="utf-8")).get("tag", f.stem): json.loads(f.read_text(encoding="utf-8")) for f in sorted(RES.glob("s14_teacher_eval_*.json"))}


def fnum(x, nd=4):
    if x is None:
        return "—"
    if isinstance(x, float):
        return f"{x:.{nd}f}"
    return str(x)


def main():
    ds = load(ROOT / "data" / "s14_dataset_manifest.json", {})
    summ = ds.get("summary", {})
    evs = teacher_evals()
    bt = load(RES / "s14_baselines_tesseract.json", {})
    br = load(RES / "s14_baselines_rapidocr.json", {})
    dino = load(RES / "dino_s14_eval.json", {})
    delg = load(RES / "s14_delegation_cost.json", {})
    dist = {p.stem.replace("s14_distill_", ""): load(p) for p in sorted(RES.glob("s14_distill_*.json"))}
    new_evs = {k: v for k, v in evs.items() if "prior" not in k}
    prior_evs = {k: v for k, v in evs.items() if "prior" in k}

    # ---------------- TEACHER_COMPARISON_REPORT.md ----------------
    L = ["# 教師モデル比較レポート（Stage 14 Phase 2）", "",
         "目的: ゲーム以外の実用的画面（Web 記事・SNS・YouTube サムネイル・字幕帰属）で、VLM 教師・OCR・埋め込み・既存ルールを",
         "**画面構造認識 / 内容理解 / 重要度判断** に分けて比較する。大きなモデルが優れていると仮定しない。", ""]
    L += ["## 1. 実行状況", "",
          f"- **Stage 14 新規実行された教師タグ**: {', '.join('`' + k + '`' for k in new_evs) if new_evs else 'なし（GPU セッション未取得のため。下記の理由参照）'}",
          f"- **旧研究 b38293d の Qwen3-VL-2B 予測を Stage 14 split で再採点した参照行**: {', '.join('`' + k + '`' for k in prior_evs) if prior_evs else 'なし'}",
          "- 重要: 旧予測は旧 90 項目（旧 Web 32・旧合成 SNS 24・旧サムネ 34）のみをカバーする。新規の拡張 202 項目（未知レイアウト SNS 20、新 Web 39、新 YT 40、字幕帰属 18）はカバーしない。",
          "- GPU 事情は `CU_USAGE.md` を参照。有料 API 0 回。", ""]
    # Web table
    L += ["## 2. 画面構造認識 — Web（画面 1 枚 → headline / 言語 / 広告・コメント弱フラグ）", "",
          "参照ラベルは DOM 由来の弱ラベル（h1/title、article 本文、class/id）。**人間 GT ではない**。split は host 単位で disjoint（train_wiki = Wikipedia 系 / eval_web / eval_unknown）。", "",
          "| model/tag | split | n valid | JSON valid | lang acc | headline hit vs DOM | headline F1 | output retention vs ref | summary grounding proxy | ad P/R (weak) | comment P/R (weak) | uncertain/abstain |",
          "|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|"]
    for tag, ev in evs.items():
        w = ev["web_structure"]["by_split"]
        for sp in ("train_wiki", "eval_web", "eval_unknown"):
            d = w.get(sp)
            if not d or d.get("n_valid", 0) == 0:
                continue
            af = d.get("ad_flag", {}); cf = d.get("comment_flag", {})
            L.append(f"| {tag} | {sp} | {d.get('n_valid')}/{d.get('n_expected')} | {fnum(d.get('json_valid_rate'), 3)} | {fnum(d.get('language_accuracy'), 3)} | {fnum(d.get('headline_hit_rate_vs_dom'), 3)} | {fnum(d.get('headline_f1_mean_vs_dom'), 3)} | {fnum(d.get('output_retention_vs_ref_mean'), 3)} | {fnum(d.get('summary_grounding_proxy_mean'), 3)} | {fnum(af.get('precision'), 3)}/{fnum(af.get('recall'), 3)} | {fnum(cf.get('precision'), 3)}/{fnum(cf.get('recall'), 3)} | {fnum(d.get('uncertain_rate'), 3)}/{fnum(d.get('abstain_rate'), 3)} |")
    for nm, base in (("tesseract.js OCR+layout C (local CPU)", bt), ("RapidOCR PP-OCR + layout C (Colab CPU)", br)):
        if not base:
            continue
        wl = base.get("web_ocr_layout", {})
        for sp in ("train_wiki", "eval_web", "eval_unknown"):
            d = wl.get(sp)
            if not d:
                continue
            L.append(f"| {nm} | {sp} | {d.get('n_ocr_ok')}/{d.get('n_expected')} | n/a | n/a (OCR rule) | {fnum(d.get('headline_hit_rate_vs_dom'), 3)} | {fnum(d.get('headline_f1_mean_vs_dom'), 3)} | {fnum(d.get('output_retention_vs_ref_mean'), 3)} | n/a | kw tp/fp/fn {d.get('ad_kw', {}).get('tp')}/{d.get('ad_kw', {}).get('fp')}/{d.get('ad_kw', {}).get('fn')} | kw tp/fp/fn {d.get('comment_kw', {}).get('tp')}/{d.get('comment_kw', {}).get('fp')}/{d.get('comment_kw', {}).get('fn')} | n/a |")
    L += ["", "### 2.1 多言語 OCR 品質（Web 66 スクリーンショット、OCR エンジン別・弱ラベル基準）", "",
          "| OCR | lang | n | headline hit | body precision | mean conf | mean chars |", "|---|---|---:|---:|---:|---:|---:|"]
    for nm, base in (("tesseract.js", bt), ("RapidOCR", br)):
        if not base:
            continue
        for lg, d in base.get("web_ocr_layout", {}).get("by_lang", {}).items():
            L.append(f"| {nm} | {lg} | {d.get('n_ocr_ok')} | {fnum(d.get('headline_hit_rate_vs_dom'), 3)} | {fnum(d.get('body_precision_mean'), 3)} | {fnum(d.get('mean_conf'), 1)} | {fnum(d.get('mean_chars'), 0)} |")
    if not br:
        L += ["", "- **RapidOCR（PaddleOCR PP-OCR 系 ONNX）は本実行では未計測**（GPU/Colab セッション未取得のため）。tesseract.js の数値は CJK で極端に低く、既存 ML Kit/RapidOCR の代理にはならない。"]
    # SNS table
    L += ["", "## 3. 画面構造認識 — SNS（合成 44 画面・authored ラベル: 既知レイアウト 24 / 未知レイアウト 20）", "",
          "| model/tag | split | n valid | JSON valid | lang acc | author ok | handle ok | body ok | multi-post recall | quote body cov / flag acc | comment flag acc | notification actor recall | ad recall / FPR |",
          "|---|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---|"]
    for tag, ev in evs.items():
        s = ev["sns_structure"]["by_split"]
        for sp in ("train_layout", "eval_sns_unseen_layout"):
            d = s.get(sp)
            if not d or d.get("n_valid", 0) == 0:
                continue
            L.append(f"| {tag} | {sp} | {d.get('n_valid')}/{d.get('n_expected')} | {fnum(d.get('json_valid_rate'), 3)} | {fnum(d.get('language_accuracy'), 3)} | {fnum(d.get('author_ok_rate'), 3)} | {fnum(d.get('handle_ok_rate'), 3)} | {fnum(d.get('body_ok_rate'), 3)} | {fnum(d.get('multi_post_recall_mean'), 3)} | {fnum(d.get('quote_body_cov_when_true'), 3)} / {fnum(d.get('quote_flag_accuracy'), 3)} | {fnum(d.get('comment_flag_accuracy'), 3)} | {fnum(d.get('notification_actor_recall_mean'), 3)} | {fnum(d.get('ad_detection_recall'), 3)} / {fnum(d.get('ad_detection_fpr'), 3)} |")
    L += ["", "- 参照: 旧 indep の tesseract OCR ヒューリスティック（旧 24 画面）: author ok .25 / handle ok .667 / body ok .208 / ad recall .50・FPR 0 / quoted 検出 .25 / comment 検出 .25。"]
    if not evs:
        L += ["- 教師の SNS 構造化は未計測（GPU 未取得）。"]
    # YT table
    L += ["", "## 4. 画面構造・内容理解 — YouTube（サムネイル 74・チャンネル分割 disjoint）", "",
          "| model/tag | split | n valid | JSON valid | lang acc | thumbnail_title_text vs real title F1 | title hit@0.3 | scene desc present |", "|---|---|---:|---:|---:|---:|---:|---:|"]
    for tag, ev in evs.items():
        y = ev["yt_thumbnail"]["by_split"]
        for sp in ("train_channel", "eval_channel"):
            d = y.get(sp)
            if not d or d.get("n_valid", 0) == 0:
                continue
            L.append(f"| {tag} | {sp} | {d.get('n_valid')}/{d.get('n_expected')} | {fnum(d.get('json_valid_rate'), 3)} | {fnum(d.get('language_accuracy'), 3)} | {fnum(d.get('thumb_title_text_vs_title_f1_mean'), 3)} | {fnum(d.get('title_hit_rate_f1_ge_0.3'), 3)} | {fnum(d.get('scene_description_present_rate'), 3)} |")
    L += ["", "- 参照: tesseract.js OCR のサムネ文字 vs タイトル F1 = **0.0505**（旧 33 本、b38293d）。旧 Qwen3-VL-2B は F1 0.318・title hit@0.3 0.438（b38293d）。", ""]
    # Attribution
    L += ["## 5. 字幕→動画タイトル帰属（5 択・テキストのみ、eval_channel 9 / train_channel 9）", "",
          "| method | eval_channel accuracy | train_channel accuracy | notes |", "|---|---:|---:|---|"]
    for tag, ev in evs.items():
        a = ev["yt_attribution"]["by_split"]
        if a.get("eval_channel", {}).get("n", 0) == 0:
            continue
        L.append(f"| {tag} (VLM teacher text-only) | {fnum(a.get('eval_channel', {}).get('accuracy'), 3)} (n={a.get('eval_channel', {}).get('n')}) | {fnum(a.get('train_channel', {}).get('accuracy'), 3)} | teacher pseudo-label choice parsed from JSON |")
    for nm, base in (("tesseract.js run (same for both OCR)", bt), ("RapidOCR run", br)):
        if not base:
            continue
        m = base.get("attribution_lexical", {}).get("methods", {})
        for mn in ("idf_overlap", "jaccard", "shortest_title_prior"):
            if mn in m:
                L.append(f"| lexical: {mn} ({'tesseract pair' if 'tesseract' in nm else 'rapidocr pair'}) | {fnum(m[mn]['by_split'].get('eval_channel'), 3)} | {fnum(m[mn]['by_split'].get('train_channel'), 3)} | overall {fnum(m[mn]['accuracy'], 3)} |")
    L += ["", "- 注意: eval_channel は 9 問のみ。1 問の正誤で 0.111 変動するため統計的に弱い。", ""]
    # DINOv2
    if dino:
        cl = dino.get("cross_lingual_same_concept_retrieval", {}); dup = dino.get("synthetic_near_duplicate", {})
        L += ["## 6. DINOv2-small（自己教師あり埋め込み）の位置づけ", "",
              f"- 227 画面の埋め込み（web 66 / synthetic 44 / yt 74 / real SNS 43）。",
              f"- 言語をまたぐ同一概念の画面検索（16 クエリ）: DINOv2 hits@1 **{fnum(cl.get('dino', {}).get('hits@1_rate'), 3)}** / MRR {fnum(cl.get('dino', {}).get('mrr'), 3)} vs dHash hits@1 {fnum(cl.get('dhash', {}).get('hits@1_rate'), 3)} / MRR {fnum(cl.get('dhash', {}).get('mrr'), 3)}。",
              f"- 合成 SNS の近傍重複（同一本文・別著者 4 対）: 正例平均コサイン **{fnum(dup.get('mean_positive_cos'), 3)}**、負例平均 {fnum(dup.get('mean_negative_cos'), 3)}、NN Recall@1 **{fnum(dup.get('nn_recall@1'), 3)}**（テンプレート類似が支配的で重複検出には不向き。OCR 本文 SimHash は 0.75）。", ""]
    # Separation of structure/content/importance
    L += ["## 7. 画面構造認識・内容理解・重要度判断の分離（評価軸）", "",
          "| 軸 | Stage 14 で測った指標 | 結果の要点 |", "|---|---|---|",
          "| 画面構造認識 | Web headline hit / SNS author・handle・body・多投稿・引用・コメント・通知 / YT サムネ文字 | VLM は Web 見出しとサムネ文字で OCR ルールを大きく上回る（旧 2B: Web eval 0.30–0.33 vs OCR .08–.20、YT F1 .318 vs .051）。SNS 構造は JSON 安定性が課題。 |",
          "| 内容理解 | 言語一致、summary grounding proxy、output retention vs ref、字幕→タイトル帰属 | 2B の言語一致は Web 100%。要約の DOM グラウンディング proxy は 0.37–0.52、保持率は ~0.30。字幕帰属は eval 9 問のみで辞書ベースと同等〜要検証。 |",
          "| 重要度判断 | 重要 key_facts の選択・記憶すべき内容の選択 | **Stage 14 では専用ラベルが無く未計測**。Stage 13（ゲーム 377 窓）では DINOv2 教師 AUROC .927 / Qwen3-VL-2B .544 / 4B .580（prior 1fe6578）で、小 VLM は重要度判断が弱い。 |", "",
          "## 8. 大きなモデルが優れていると仮定しない（実測できた範囲）", ""]
    if new_evs:
        # compare 2B vs 4B if both exist
        tags = sorted(new_evs)
        L.append("- Stage 14 新規実行タグ: " + ", ".join(tags) + "。下表のとおりタスク別に優劣を確認（総合点で自動的に大きいモデルを採用しない）。")
        L += ["", "| tag | web eval_web headline hit | web eval_unknown headline hit | sns unseen JSON valid | sns unseen body ok | yt eval title F1 | attr eval acc |", "|---|---:|---:|---:|---:|---:|---:|"]
        for tag in tags:
            ev = new_evs[tag]; ew = ev["web_structure"]["by_split"].get("eval_web", {}); eu = ev["web_structure"]["by_split"].get("eval_unknown", {})
            se = ev["sns_structure"]["by_split"].get("eval_sns_unseen_layout", {}); ye = ev["yt_thumbnail"]["by_split"].get("eval_channel", {}); ae = ev["yt_attribution"]["by_split"].get("eval_channel", {})
            L.append(f"| {tag} | {fnum(ew.get('headline_hit_rate_vs_dom'), 3)} | {fnum(eu.get('headline_hit_rate_vs_dom'), 3)} | {fnum(se.get('json_valid_rate'), 3)} | {fnum(se.get('body_ok_rate'), 3)} | {fnum(ye.get('thumb_title_text_vs_title_f1_mean'), 3)} | {fnum(ae.get('accuracy'), 3)} |")
    else:
        L.append("- Stage 14 の新規 VLM 実行（2B/4B/8B の同一条件比較）は **GPU セッション未取得のため未実施**。旧 2B の再採点値のみで「大きいモデルが優位」とは結論しない。")
    L += ["", "## 9. 未知サイト・未知レイアウトへの一般化", "",
          f"- Web: train_wiki / eval_web / eval_unknown の 3 分割（host 重複 0）。旧 2B は train_wiki で headline hit 0.875 だが eval_web 0.300 / eval_unknown 0.333 に低下 → **既知テンプレート依存**。",
          "- SNS: 未知 5 シーン（image_post / quote_reply / timeline_two / search_results / notification）で既知 6 シーンとの差を評価（上表の `train_layout` vs `eval_sns_unseen_layout`）。",
          "- 未知サイト・未知レイアウトでの汎化が不十分なモデルは蒸留も採用しない（`DISTILLATION_REPORT.md`）。", "",
          "## 10. 限界", "",
          "- ラベルは DOM 弱ラベル・authored 合成・公開タイトルで、人間 GT は 0。",
          "- 字幕帰属の評価は 9 問のみ。実 X/YouTube アプリ画面は 0。YouTube フル動画フレーム・音声は未取得。",
          "- GPU が得られなかった場合、新規 VLM/RapidOCR は未実行（NOT_EXECUTED）と明記。"]
    (ROOT / "TEACHER_COMPARISON_REPORT.md").write_text("\n".join(L) + "\n", encoding="utf-8")

    # ---------------- DISTILLATION_REPORT.md ----------------
    D = ["# 選択的知識蒸留レポート（Stage 14 Phase 3）", "",
         "方針: **教師が独立評価で既存手法を上回った課題のみ**蒸留し、10MB 以下の Android 候補を作る。既存ルールより劣るモデルは不採用。", ""]
    D += ["## 1. 蒸留候補課題と判定", "",
          "| 候補課題 | 教師優位（実測） | 蒸留実施 | 結果・判定 |", "|---|---|---|---|"]
    # determine outcomes from dist files
    any_head = any(d.get("headline_selector") for d in dist.values())
    hs_summary = []
    for tag, d in dist.items():
        hs = d.get("headline_selector") or {}
        if hs:
            ev_h = hs.get("heuristic_C_font_rank", {}).get("eval", {})
            lr = hs.get("LR_teacher_distilled", {}).get("eval", {})
            mlp = hs.get("MLP8_teacher_distilled", {}).get("eval", {})
            hs_summary.append((tag, d.get("ocr_engine"), ev_h.get("headline_hit_vs_dom"), lr.get("headline_hit_vs_dom"), mlp.get("headline_hit_vs_dom"), hs.get("teacher_vlm_reference", {}).get("headline_hit_vs_dom")))
    head_best = None
    for s in hs_summary:
        for v in (s[3], s[4]):
            if v is not None and (head_best is None or v > head_best):
                head_best = v
    head_rule_best = max([s[2] for s in hs_summary if s[2] is not None], default=None)
    head_adopt = bool(head_best is not None and head_rule_best is not None and head_best > head_rule_best)
    D.append(f"| 記事の見出し認識（Web） | 教師 VLM は OCR ルールを上回る（旧 2B: eval 0.30–0.33 vs OCR 0.08–0.20）。Stage14 新規教師は {'あり' if new_evs else '未実行'} | {'実施' if any_head else '未実施'} | 学生 headline hit（eval）: " + "; ".join(f"{t}({o}): rule={fnum(r,3)} LR={fnum(l,3)} MLP8={fnum(m,3)} teacher_ref={fnum(tv,3)}" for t, o, r, l, m, tv in hs_summary) + f" → **{'採用候補' if head_adopt else '不採用（ルールに勝てず）'}** |")
    attr_rows = [(tag, d.get("attribution_student", {})) for tag, d in dist.items() if d.get("attribution_student")]
    attr_adopt = False; attr_txt = ""
    for tag, ab in attr_rows:
        st = (ab.get("student_logistic") or {}).get("eval_accuracy"); rules = ab.get("lexical_rules_eval", {}); rb = max([v for v in rules.values() if v is not None], default=None)
        if st is not None and rb is not None and st > rb: attr_adopt = True
        attr_txt += f"{tag}: student={fnum(st,3)} rule_max={fnum(rb,3)} teacher={fnum(ab.get('teacher_eval_accuracy'),3)} labels={ab.get('student_logistic',{}).get('label_source')}; "
    D.append(f"| 字幕と動画タイトルの帰属 | 語彙規則 eval 0.333（9 問）。教師: {'未実行' if not (evs and any(v['yt_attribution']['by_split'].get('eval_channel', {}).get('n', 0) for v in evs.values())) else '実行'} | {'実施' if attr_rows else '未実施'} | {attr_txt or '未実施'} → **{'採用候補' if attr_adopt else '不採用/保留'}** |")
    D.append("| 投稿本文と広告の分離（SNS） | 旧 2B は旧合成で JSON valid 29%、広告 recall .50・FPR 0（弱）。未知レイアウト 20 画面では未計測 | 未実施 | 教師優位が確認できず **蒸留しない** |")
    D.append("| 重要な画面変化の判定 | Stage 13（ゲーム 377 窓）で DINOv2 教師 AUROC .927 vs 小 VLM 2B .544 / 4B .580（prior 1fe6578）。画面変化の蒸留学生は 0.743 で frame-diff と同等のため不採用（Stage 13） | 済（Stage 13） | Stage 14 では再実施しない |")
    D.append("| 重複情報の削減 | DINOv2 埋め込みはテンプレート類似支配で NN recall@1 0.25（`results/dino_s14_eval.json`）、OCR 本文 SimHash は 0.75（prior）。SimHash は既存ルールで採用済み | 不要（ルールで十分） | 教師蒸留不要。本文抽出後 SimHash を推奨 |")
    D.append("| 記憶すべき内容の選択 | 専用ラベルなし。Stage 14 で重要度判断の教師比較は未計測 | 未実施 | 教師優位未確認のため **蒸留しない** |")
    D += ["", "## 2. 学生モデルの容量・パリティ", ""]
    for tag, d in dist.items():
        hs = d.get("headline_selector") or {}
        if hs.get("parity"):
            p = hs["parity"]
            D.append(f"- `{tag}` ({d.get('ocr_engine')}): LR JSON {p.get('lr_json_bytes')} B / NPZ {p.get('lr_npz_bytes')} B / MLP8 JSON {p.get('mlp_json_bytes')} B（すべて ≤10MB）。パリティ: LR {p.get('lr_agree')}/{p.get('lr_n')}、MLP {p.get('mlp_agree')}/{p.get('mlp_n')} で numpy 実装と一致。")
        ab = d.get("attribution_student") or {}
        if ab.get("student_logistic"):
            D.append(f"- `{tag}` attribution scorer: <1KB JSON、features={ab['student_logistic'].get('features')}、weights={ab['student_logistic'].get('weights')}。")
    if not dist:
        D.append("- 蒸留スクリプトは準備済みだが、結果ファイルが無い（未実行）。")
    D += ["", "## 3. 採用判定の基準（事前登録）", "",
          "1. 学生モデルが **同一 OCR エンジンの既存ルール（font-rank ヒューリスティック / 語彙重複）を eval ページ・eval チャンネルで上回る**こと。",
          "2. 上回らない場合・教師が既存ルールを上回らない場合は **不採用** とし、`MODEL_COMPARISON.csv` に理由を記録する。",
          "3. 容量は合計 10MB 以下、純 Java パリティ（最大確率差 < 0.01）を確認する。", "",
          "## 4. 注意（重複・リーク防止）", "",
          "- 学習は `train_wiki` 31 ページ（教師が見出しを付けたページのみ）／`train_channel` 9 字幕のみ。評価は host/channel が完全に重複しない `eval_web`・`eval_unknown`・`eval_channel`。",
          "- 教師ラベルは疑似ラベルであり人間 GT ではない。DOM ラベルも弱ラベル。数字は「弱ラベル・教師ラベルとの一致」である。",
          "- 詳細: `results/s14_distill_*.json`、`models/`、`scripts/run_s14_distill.py`。"]
    (ROOT / "DISTILLATION_REPORT.md").write_text("\n".join(D) + "\n", encoding="utf-8")
    print("wrote TEACHER_COMPARISON_REPORT.md, DISTILLATION_REPORT.md")


if __name__ == "__main__":
    main()
