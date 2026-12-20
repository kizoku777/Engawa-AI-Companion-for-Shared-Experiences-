# Stage 14 — Practical Mobile Screen Intelligence

`research/real-world-cognition-lab/stage14/`（ブランチ `research/stage14-practical-mobile-screen`、ベース `origin/main` `2c83d36`）

## 目的

YouTube・X・ネットサーフィンについて、スマートフォン向けの実用的な画面理解を改善する。既存研究の繰り返しは禁止。
既存の **Qwen3-VL-2B の成功部分**（Web 見出し認識・YouTube サムネイル文字抽出）を起点に、
評価データ拡張 → 教師モデル比較 → 教師が既存手法を上回った課題のみ選択的蒸留 → DeepSeek との分業 → 評価・納品 を行った。

制約: GPU 消費上限 15 CU・アカウント残高 30 CU 以上維持・他担当セッションに干渉しない・終了時は自セッションのみ停止・
中間結果は定期保存・`main`／製品コード変更禁止・有料 API 0 回。

## 結果の要約（詳細は `FINAL_REPORT.md`）

- **データ拡張（Phase 1、実データと合成を分離・リークなしを機械検査）**:
  - 実 Web **74 ページ**（train_wiki 31 / eval_web 33 / eval_unknown 10、host 完全 disjoint、日英繁簡、スクリーンショット 66）
  - 実 YouTube **74 本**（eval_channel 42 / train_channel 32、チャンネル完全 disjoint、公開字幕 18 本）
  - 合成 SNS **44 画面**（既知レイアウト 24 = train_layout、**未知 5 シーン 20 = eval_sns_unseen_layout**）+ 実 Commons SNS **43 枚**（ラベルなし）
  - 字幕→タイトル帰属 5 択タスク（18 問：eval 9 / train 9）
- **教師モデル比較（Phase 2）**:
  - **Qwen3-VL-2B（Stage 14 新規、T4 fp16、202 項目、481.6 s、0 errors、JSON valid 0.881）**: Web 見出し命中 train_wiki **.774** → eval_web **.280** / eval_unknown **.500**、
    YT サムネ F1 **.303**（eval_channel 40 本）、SNS 未知レイアウト JSON valid **.500**（body ok .600）、
    字幕→タイトル帰属（テキストのみ）**eval 1.000（9/9）**。
  - **Qwen3-VL-4B（Stage 14 新規、T4 fp16、202 項目、618.2 s、0 errors、JSON valid 0.946、VRAM peak 9.59 GB）**: Web 見出し命中 train_wiki **.806** → eval_web **.280** / eval_unknown **.400**、
    YT サムネ F1 **.240**（eval_channel 42 本）、SNS JSON valid 既知 **.875** / 未知 **.600**（既知広告 recall 1.0/FPR 0）、字幕帰属 **eval .889（8/9）**。
    **タスク別に 2B と優劣が分かれる**（4B: SNS 構造化・広告 recall・train_wiki Web 見出し / 2B: サムネ文字 F1・字幕帰属・未知 Web 見出し・要約グラウンディング）→ 大きいモデルを自動採用しない。
  - **Qwen3-VL-8B / 32B**: 未実行（T4 15.6 GB VRAM に fp16 重みが収まらない／予算外）。
  - **CPU OCR+レイアウト**: tesseract.js 見出し命中 train_wiki .355 / eval_web .240 / eval_unknown .556（見出し参照ページ基準）。
    RapidOCR（既定の ch+en 認識モデル）は .419 / .240 / .444 だが、日本語・繁体字を誤認識（新幹線→新斡線）し言語別モデルが必要。
  - **未知サイトでは VLM と OCR ルールの見出し命中差はほぼ消える**（同一ページ比較の正確 McNemar p=1.0）。
- **選択的蒸留（Phase 3）**: 見出しセレクタ（LR / MLP8、~0.7–2 KB）と帰属スコアラ（716 B）を実装。
  s14 2B 教師ラベル（train_wiki 31 ページ中 RapidOCR 25 / tesseract 19 ページで一致）で学習 → **どの学生も既存ルールを統計的に上回らず不採用**
  （RapidOCR: ルール .294 vs LR .265 / MLP8 .294、p=1.0。tesseract: ルール .324 vs LR .147 は有意に悪化 p=.031 / MLP8 .294。帰属学生 .333 = ルール .333）。
  4B 教師ラベル（28 / 20 ページ一致）でも同様に不採用（LR .206 / .147、MLP8 .294 / .206 vs ルール .294 / .324）。
- **DeepSeek 分業（Phase 4）**: 公式価格ベースの試算で月 60 時間・月額 **5.6〜41.4 円**（80% キャッシュ・150 円/USD 等の仮定込み、実 API 0 回）。
  ローカル見出し規則の実測レイテンシ平均 **0.213 ms**。テキスト優先・画像は必要時のみの 5 分類ルーティングを設計。
- **評価・納品（Phase 5）**: `EVALUATION_REPORT.md`、`ANDROID_INTEGRATION_HANDOFF.md`、`CONVERSATION_MEMORY_INTEGRATION.md`、`LICENSE_AUDIT.md`、`FAILURE_CASES.json`、`REPRODUCE.md`、`SHA256SUMS.txt` を完備。

## ディレクトリ構成

| パス | 内容 |
|---|---|
| `FINAL_REPORT.md` | 全体要約・フェーズ別サマリー・制約・限界 |
| `DATA_EXPANSION_REPORT.md` | Phase 1: データ拡張・分割・リーク検査・DOM 再取得の補足 |
| `TEACHER_COMPARISON_REPORT.md` | Phase 2: 教師比較（画面構造 / 内容理解 / 重要度を分離、同一ページ McNemar 検定） |
| `TEACHER_COMPARISON.csv` | 教師・ベースライン・蒸留学生・未実行の一覧 |
| `DISTILLATION_REPORT.md` | Phase 3: 選択的蒸留と採用判定（全モデル不採用） |
| `DEEPSEEK_DELEGATION_REPORT.md` | Phase 4: 分業・レイテンシ・トークン・費用試算 |
| `EVALUATION_REPORT.md` | Phase 5: 未知サイト汎化・多言語 OCR・保持率・重複削減・蒸留前後・Android 移植性・不採用理由 |
| `MODEL_COMPARISON.csv` | モデル別ライセンス・容量・測定状態・採用/不採用理由 |
| `ANDROID_INTEGRATION_HANDOFF.md` | Android 統合ハンドオフ（再利用・追加候補・入れる/入れない） |
| `CONVERSATION_MEMORY_INTEGRATION.md` | 会話・記憶への接続仕様（`ScreenObservation` 契約） |
| `LICENSE_AUDIT.md` | OSS・学習データ・重みのライセンス監査 |
| `FAILURE_CASES.json` | 失敗・未実施・パイプラインバグ・限界の記録（13 件） |
| `CU_USAGE.md` | 残高・GPU 試行・自セッション消費・停止確認 |
| `REPRODUCE.md` | 再現手順 |
| `RESEARCH_STATE.json` | 状態・制約・主要結果 |
| `SHA256SUMS.txt` | 全成果物のチェックサム |
| `data/` | `s14_dataset_manifest.json`, `s14_split_assertions.json`, `s14_teacher_items_manifest.json`, `s14_attribution_labels.json`, 取得マニフェスト |
| `results/` | 実測 JSON/JSONL（`s14_teacher_eval_*`, `s14_teacher_pred_*`, `s14_baselines_*`, `dino_s14_eval.json`, `s14_dedupe_eval.json`, `s14_matched_comparisons.json`, `s14_retention_matched.json`, `s14_distill_*`, `s14_delegation_cost.json` 等） |
| `models/` | 蒸留した小型モデル（**すべて不採用の研究記録**、`manifest.json` 参照） |
| `scripts/` | 収集・OCR・データセット構築・評価・蒸留・レポート生成 |
| `gpu/` | Colab GPU 用ランナー（`s14_teacher_run.py`, `s14_rapidocr_run.py`, `s14_colab_setup.py`） |
| `inputs/prior/` | 参照した既存研究成果（f01dc7c, b38293d, 1fe6578）の凍結コピー＋マニフェスト |
| `tests/` | 一貫性テスト（10 件） |
