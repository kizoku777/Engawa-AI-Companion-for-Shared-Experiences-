# 最終報告 — Engawa Stage 14: Practical Mobile Screen Intelligence

- ブランチ: `research/stage14-practical-mobile-screen`（ベース `origin/main` `2c83d36`、worktree `Engawa-stage14-practical-mobile-screen`）
- 成果物: `research/real-world-cognition-lab/stage14/`
- 制約: 有料 API **0 回**、`main`・製品コード・既存研究・他セッション **未変更**、GPU 消費上限 15 CU・残高 30 CU 以上（詳細 `CU_USAGE.md`）

## 1. エグゼクティブサマリー

1. **評価データ拡張（Phase 1）**: 実 Web **74 ページ**（train_wiki 31 / eval_web 33 / eval_unknown 10、host 完全非重複）、実 YouTube **74 本**（eval_channel 42 / train_channel 32、channels 非重複、公開字幕 18 本）、合成 SNS **44 画面**（既知 24 + **未知レイアウト 20**）、実 Commons SNS **43 枚**（ラベルなし）。分割アサーションは全項目クリーン（`data/s14_split_assertions.json`）。
2. **教師モデル比較（Phase 2）**: 新規 VLM 実行タグ = 0 件（**GPU スロットが他セッションに占有され、新規の Qwen3-VL-2B/4B/8B と RapidOCR は実行できなかった** — `CU_USAGE.md` 参照）。旧 b38293d の Qwen3-VL-2B 予測を Stage 14 split で再採点（PRIOR_RUN_REREFERENCED）: Web headline hit は train_wiki 0.875 / eval_web 0.300 / eval_unknown 0.333、サムネイル文字 F1 0.306–0.332（tesseract OCR 0.051 を大きく上回る）。tesseract OCR+レイアウトは eval_web 0.080 / eval_unknown 0.200。RapidOCR は 未取得。
3. **選択的蒸留（Phase 3）**: 見出しセレクタ（LR 672B / MLP8 2,017B）と帰属スコアラ（<1KB）を実装・評価。採用判定は `DISTILLATION_REPORT.md` 参照（eval で既存ルールを上回った場合のみ採用）。
4. **DeepSeek 分業（Phase 4）**: 公式価格ベース試算で月 60 時間・月額 **5.6〜41.4 円**（仮定込み、実 API 0 回）。ローカル見出し規則の実測レイテンシ平均 **0.213 ms**。テキスト優先・画像は必要時のみの 5 分類ルーティングを設計。
5. **評価・納品（Phase 5）**: `EVALUATION_REPORT.md`、`ANDROID_INTEGRATION_HANDOFF.md`、`CONVERSATION_MEMORY_INTEGRATION.md`、`LICENSE_AUDIT.md`、`FAILURE_CASES.json`、`MODEL_COMPARISON.csv`、`REPRODUCE.md`、`SHA256SUMS.txt` を完備。

## 2. フェーズ別サマリー

| Phase | 状態 | 主な成果物・数値 |
|---|---|---|
| 0 既存研究の監査・再利用 | 完了 | 既存 f01dc7c（合成 240 プロキシ）/ b38293d（実データ 90 項目・2B 実測）/ 1fe6578（ゲーム教師蒸留）を `inputs/prior/` に凍結保存（79 ファイル・1.26MB・出典/SHA 記録）。既存研究の単純繰り返しを避け、実データ拡張＋未知レイアウト＋字幕帰属＋蒸留＋DeepSeek 分業へ拡張。 |
| 1 評価データ拡張 | 完了 | Web 74（スクショ 66）/ YouTube 74（字幕 18）/ 合成 SNS 44 / 実 Commons SNS 43。`DATA_EXPANSION_REPORT.md` |
| 2 教師モデル比較 | 一部（prior 2B 参照のみ・新規 GPU 実行はブロック） | tesseract OCR+レイアウト、DINOv2、旧 2B 再採点。`TEACHER_COMPARISON_REPORT.md` / `TEACHER_COMPARISON.csv` |
| 3 選択的知識蒸留 | 試行・判定済み | `DISTILLATION_REPORT.md` / `results/s14_distill_*.json` / `models/` |
| 4 DeepSeek 分業 | 完了（試算・0 回 API） | `DEEPSEEK_DELEGATION_REPORT.md` / `results/s14_delegation_cost.json` |
| 5 評価・納品 | 完了 | `EVALUATION_REPORT.md` ほか必須成果物一式、テスト、SHA256SUMS |

## 3. 主要な実測値（ハイライト）

- **Web 見出し認識（DOM 弱ラベル基準）**: tesseract.js OCR+レイアウト: train_wiki 0.129 / eval_web 0.080 / eval_unknown 0.200。旧 Qwen3-VL-2B: 0.875 / 0.300 / 0.333（既知テンプレート依存を示す）。
- **多言語 OCR**: tesseract.js の見出し命中は en 0.276 に対し ja 0.000 / zh-Hans 0.000 / zh-Hant 0.000（平均信頼度 zh-Hant 49.5）。→ 既存 ML Kit OCR または RapidOCR/PaddleOCR の評価が必要。
- **YouTube サムネイル**: 旧 Qwen3-VL-2B のサムネ文字 vs 実タイトル F1 0.306–0.332（tesseract OCR 0.051）。チャンネル分割 eval 42 本で再評価可能な体制。
- **字幕→タイトル帰属（5 択）**: 語彙 IDF 重なり規則: eval_channel 0.333（n=9）/ overall 0.556（n=18）。最短タイトル prior 0.222。
- **DINOv2-small**: 言語をまたぐ同一概念画面検索 hits@1 0.625（dHash 0.500）。重複検出は NN Recall@1 0.25（テンプレート類似が支配的、SimHash 0.75 に劣る）。
- **DeepSeek 試算**: 60 時間/月で 5.6〜41.4 円（80% キャッシュ・150 円/USD・画像 1,000 トークン仮定）。上限 500 円に対して余裕。

## 4. 予算・制約

- CU の最終値は `CU_USAGE.md` を参照。

## 5. 必須成果物チェック

| 成果物 | パス |
|---|---|
| 最終報告 | `FINAL_REPORT.md` |
| データ拡張 | `DATA_EXPANSION_REPORT.md`, `data/s14_dataset_manifest.json`, `data/s14_split_assertions.json` |
| 教師比較 | `TEACHER_COMPARISON_REPORT.md`, `TEACHER_COMPARISON.csv` |
| 蒸留 | `DISTILLATION_REPORT.md`, `results/s14_distill_*.json`, `models/` |
| DeepSeek 分業 | `DEEPSEEK_DELEGATION_REPORT.md`, `results/s14_delegation_cost.json` |
| 評価 | `EVALUATION_REPORT.md` |
| モデル比較・不採用理由 | `MODEL_COMPARISON.csv`, `FAILURE_CASES.json` |
| Android・会話/記憶 | `ANDROID_INTEGRATION_HANDOFF.md`, `CONVERSATION_MEMORY_INTEGRATION.md` |
| ライセンス | `LICENSE_AUDIT.md` |
| 再現・状態 | `REPRODUCE.md`, `RESEARCH_STATE.json`, `CU_USAGE.md`, `SHA256SUMS.txt` |

## 6. 限界と次の一手

1. **GPU ブロック（該当する場合）**: 他セッション `sweb2-gpu` が T4 を占有し続けたため、新規 Qwen3-VL-2B/4B/8B・RapidOCR は実行できなかった。`gpu/s14_teacher_run.py`・`s14_rapidocr_run.py`・`s14_bundle.tgz` は準備済みで、空き次第実行可能。
2. **OCR**: tesseract.js は CJK で実用にならない。既存 ML Kit OCR（Android 実機）と RapidOCR/PaddleOCR の多言語比較が必須。
3. **字幕・フレーム**: 公開字幕は 18/74 本のみ、YouTube フル動画フレームは利用規約上未取得。オープンライセンス動画や同意ベースの画面提供で拡張する。
4. **人間評価 0 件**: DOM 弱ラベル・authored 合成・公開タイトルに対する一致であり、理解・面白さ・有用性の人間評価は未実施。
5. **字幕帰属の eval は 9 問のみ**で統計的に弱い。
