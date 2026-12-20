# Stage 15 — Semantic Experience Understanding

Engawa の YouTube（動画時系列）・X/SNS（文脈）・Web（意味理解）を、画面分類ではなく内容理解・時系列文脈・重要情報・記憶検索・選択的蒸留・棄権/注入耐性の観点で研究した独立 Stage。

- ブランチ: `research/stage15-semantic-experience-understanding`
- 基点: `origin/main` `11cde2aa40a8d704476943e2fb327fc50b7ea2eb`（worktree `stage15-lab`）
- 参照: Stage 2 `57f0497` / Stage 14 `0360803` / indep `b38293d` / Stage 9 `5f157e6` / personality-shared-memory-gpu-lab `fa72c5b`（読み取り参照、変更なし）
- 有料 API **0 回**。GPU は T4 のみ **0.73 CU**（残高 74.39、active 0）。実機・人間評価は未実施。

## 主要結果（すべて弱参照プロキシ）
| test | video | SNS | Web |
|---|---:|---:|---:|
| 回答可能 + 不能 | 101 + 40 | 159 + 35 | 103 + 46 |
| A Stage2 gist | .099 | .484 | .291 |
| B 文脈統合（video は 5m 窓） | .950 | .774 | .835 |
| **C B + 記憶検索** | .950 | **1.000** | **.913** |
| **E C + 棄権/注入隔離**（棄権率 / 過剰棄権） | .950（1.000 / 0） | 1.000（1.000 / 0） | .913（1.000 / 0） |
| 重要要点カバレッジ（K=12） | 1.000 | .443 | .707（Stage2 .601 から改善） |

- 文脈窓 ablation（video）: 5s .574 → 30s .842 → 2m .921 → 5m .950。
- 教師 BAAI/bge-reranker-v2-m3 は calib .585 / test .573 で C（.915 / .978）を上回らず、**蒸留不採用（0 モデル・0 bytes）**。D = C、E = C + ルール棄権/隔離。
- 削除 tombstone: 未適用 202 → 適用後 **0**。注入 24 合成ケース: E 実行 0、隔離 24/24。実 LLM の注入耐性は未検証。
- 未達: SNS/Web の重要情報カバレッジ 90%、人間評価、実機、生成型の低捏造、長編動画（>5 分窓）の記憶検索優位。詳細は `FINAL_REPORT.md` / `FAILURE_CASES.json`。

## 必須成果物
`FINAL_REPORT.md` / `EXISTING_RESEARCH_REUSE.md` / `YOUTUBE_TEMPORAL_UNDERSTANDING_REPORT.md` / `X_CONTEXT_UNDERSTANDING_REPORT.md` / `WEB_SEMANTIC_UNDERSTANDING_REPORT.md` / `TEACHER_COMPARISON.csv` / `MODEL_COMPARISON.csv` / `ABLATION_RESULTS.csv` / `DISTILLATION_REPORT.md` / `MEMORY_RETRIEVAL_REPORT.md` / `EXPERIENCE_COMPARISON.md` / `ANDROID_INTEGRATION_HANDOFF.md` / `FAILURE_CASES.json` / `LICENSE_AUDIT.md` / `CU_USAGE.md` / `REPRODUCE.md` / `PROGRESS.md` / `RESEARCH_STATE.json` / `SHA256SUMS.txt`

## 構成
- `data/`: 動画/SNS/Web コーパス、弱参照ベンチマーク、検索/rerank リクエスト、分割検証、ソースマニフェスト
- `inputs/stage2/`: Stage 2 記憶検索結果の読み取りコピー
- `results/`: 評価 JSON、dense/rerank スコア、蒸留判定、カバレッジ、削除、注入、体験例、Colab 利用記録
- `scripts/`: データ構築・ベンチマーク・手法・評価・レポート生成、`scripts/colab/` に GPU 実行スクリプト
- `fixtures/`: 追加の権利上保存可能 fixture があれば配置（本 Stage は主に `data/` と `inputs/` に保存）
- `models/`: 蒸留モデルは不採用のため重みなし（`README.md` のみ）
- `tests/test_stage15.py`: データ件数・split リーク・最低問数・削除/注入/成果物の検証

## 制約
- ラベルはすべてプログラム弱参照で、人間ラベル・教師自己ラベルを正解に使っていない。数値はプロキシ評価であり、人間の意味理解・会話品質・実機性能ではない。
- 動画は YouTube 実ストリームではなく Archive.org の公共領域/CC0 NASA 動画 15 本（英語、43.1 分）。X は公開埋め込み 27＋Mastodon 100。Web は Stage 2 の 73 ページ（test は zh-Hans Wiki＋docs に偏る）。
- モデル重み・raw 動画/音声/画像は非同梱。ライセンスは `LICENSE_AUDIT.md`。自動開始・製品コード変更なし。
