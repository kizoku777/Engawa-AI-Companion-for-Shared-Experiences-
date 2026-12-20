# Stage 14 — Practical Mobile Screen Intelligence

`research/real-world-cognition-lab/stage14/`（ブランチ `research/stage14-practical-mobile-screen`、ベース `origin/main` `2c83d36`）

## 目的

YouTube・X・ネットサーフィンについて、スマートフォン向けの実用的な画面理解を改善する。既存研究の繰り返しは禁止し、
既存の **Qwen3-VL-2B の成功部分**（Web 見出し認識、YouTube サムネイル文字抽出）を起点に、評価データ拡張 → 教師モデル比較 →
教師が既存手法を上回った課題のみ選択的蒸留 → DeepSeek との分業 → 評価・納品 を行う。

制約: GPU 消費上限 15 CU・アカウント残高 30 CU 以上維持・他担当セッションに干渉しない・終了時は自セッションのみ停止・
中間結果は定期保存・`main`／製品コード変更禁止・有料 API 0 回。

## 結果の要約（詳細は `FINAL_REPORT.md`）

- **データ拡張（実データと合成を分離・リークなしを機械検査）**:
  - 実 Web **74 ページ**（train_wiki 31 / eval_web 33 / eval_unknown 10、ホスト完全 disjoint、日英繁簡、スクリーンショット 66）
  - 実 YouTube **74 本**（eval_channel 42 / train_channel 32、チャンネル完全 disjoint、公開字幕 18 本）
  - 合成 SNS **44 画面**（既知レイアウト 24 = train_layout、**未知 5 シーン 20 = eval_sns_unseen_layout**）+ 実 Commons SNS **43 枚**（ラベルなし）
  - 字幕→タイトル帰属 5 択タスク（18 問：eval 9 / train 9）
- **CPU ベースライン実測**: tesseract.js OCR+レイアウトの見出し命中は eval_web 0.080 / eval_unknown 0.200（en 0.276、ja・zh 0.000）。
  語彙帰属は eval 0.333 / 全体 0.556。DINOv2 埋め込みは言語越え同一概念検索 hits@1 0.625（dHash 0.50）だが、重複検出は NN Recall@1 0.25（テンプレート類似が支配的）。
- **教師比較**: GPU スロットが他セッションに占有されたため、**新規の Qwen3-VL-2B/4B/8B・RapidOCR の実行は実施可否を含め `FINAL_REPORT.md` / `CU_USAGE.md` を参照**。
  旧研究 b38293d の Qwen3-VL-2B 予測（旧 90 項目）を Stage 14 の split で再採点した参照値を収録（`PRIOR_RUN_REREFERENCED`）。
- **選択的蒸留**: 見出しセレクタ（LR / MLP8、<2KB）と帰属スコアラ（<1KB）を実装。**eval で既存ルールを上回った場合のみ採用**する基準で判定（`DISTILLATION_REPORT.md`）。
- **DeepSeek 分業**: 公式価格ベースの試算で月 60 時間・月額 5.6〜41.4 円（仮定込み）。実 API 0 回。ローカル見出し規則の実測レイテンシ平均 0.213 ms。

## ディレクトリ構成

| パス | 内容 |
|---|---|
| `FINAL_REPORT.md` | 全体要約・必須チェック・予算・限界 |
| `DATA_EXPANSION_REPORT.md` | Phase 1: データ拡張・分割・リーク検査 |
| `TEACHER_COMPARISON_REPORT.md` | Phase 2: 教師比較（画面構造 / 内容理解 / 重要度を分離） |
| `TEACHER_COMPARISON.csv` | 教師・ベースライン・参照値の一覧 |
| `DISTILLATION_REPORT.md` | Phase 3: 選択的蒸留と採用判定 |
| `DEEPSEEK_DELEGATION_REPORT.md` | Phase 4: 分業・レイテンシ・トークン・費用試算 |
| `EVALUATION_REPORT.md` | Phase 5: 未知サイト汎化・多言語 OCR・保持率・重複削減・蒸留前後・Android 移植性 |
| `MODEL_COMPARISON.csv` | モデル別ライセンス・容量・測定状態・採用/不採用理由 |
| `ANDROID_INTEGRATION_HANDOFF.md` | Android 統合ハンドオフ（再利用・追加候補・入れる/入れない） |
| `CONVERSATION_MEMORY_INTEGRATION.md` | 会話・記憶への接続仕様 |
| `LICENSE_AUDIT.md` | OSS・学習データ・重みのライセンス監査 |
| `FAILURE_CASES.json` | 失敗・未実施・限界の記録 |
| `CU_USAGE.md` | 残高・GPU 試行・自セッション消費（停止確認） |
| `REPRODUCE.md` | 再現手順 |
| `RESEARCH_STATE.json` | 状態・制約・主要結果 |
| `SHA256SUMS.txt` | 全成果物のチェックサム |
| `data/` | `s14_dataset_manifest.json`, `s14_split_assertions.json`, `s14_teacher_items_manifest.json`, `s14_attribution_labels.json`, 取得マニフェスト |
| `results/` | 実測 JSON/CSV（`s14_teacher_eval_*`, `s14_baselines_*`, `dino_s14_eval.json`, `s14_distill_*`, `s14_delegation_cost.json`, `s14_retention_matched.json` 等） |
| `models/` | 蒸留した小型モデル（LR/MLP JSON・NPZ、attribution scorer JSON） |
| `scripts/` | 収集・OCR・データセット構築・評価・蒸留・レポート生成 |
| `gpu/` | Colab GPU 用ランナー（`s14_teacher_run.py`, `s14_rapidocr_run.py`, `s14_colab_setup.py`） |
| `inputs/prior/` | 参照した既存研究成果（f01dc7c, b38293d, 1fe6578）の凍結コピー＋マニフェスト |
| `tests/` | 一貫性テスト |
