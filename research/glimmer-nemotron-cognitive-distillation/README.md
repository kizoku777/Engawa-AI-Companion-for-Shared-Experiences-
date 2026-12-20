# Engawa 次世代マルチモーダル知覚・認知蒸留研究

Muse Glimmer 1.5 30B と NVIDIA Nemotron 3.5 Decision 8B を教師とする、Engawa 専用の軽量知覚・認知・判断モデルの独立研究（branch `research/glimmer-nemotron-cognitive-distillation`）。

## 現在の状態（2026-12-21 06:45 JST）

- **A100 を 3 回リトライしたが HTTP 503 で取得できず、GPU 研究は未開始（状態保存して停止）**。教師推論・蒸留は未実行、消費 CU 0.00、有料 API 0 回、残高 74.39 CU。
- P0 既存研究監査、データ凍結、未来遮断/参照分離、評価ランナー、Colab セットアップ、単体テスト 11 件は完了。
- A100 が確保できたら [REPRODUCE.md](REPRODUCE.md) の §2–§6 を実行する。L4/T4 フォールバックは禁止。
- 正本: [FINAL_REPORT.md](FINAL_REPORT.md), [RESEARCH_STATE.json](RESEARCH_STATE.json), [PROGRESS.md](PROGRESS.md), [CU_USAGE.md](CU_USAGE.md), `logs/a100_retry.log`

## ファイル索引

| ファイル | 内容 |
|---|---|
| [FINAL_REPORT.md](FINAL_REPORT.md) | 最終報告（現時点の結論・目標判定・再開手順） |
| [EXISTING_RESEARCH_AUDIT.md](EXISTING_RESEARCH_AUDIT.md) | 既存研究 Stage 3–15 / Social Web Stage 2 / Phase 14–19 / Issue #31 監査 |
| [DATASET_MANIFEST.json](DATASET_MANIFEST.json) | データセット・分割・弱参照・ライセンス・SHA |
| [GLIMMER_TEACHER_REPORT.md](GLIMMER_TEACHER_REPORT.md) | Glimmer 教師仕様・プロンプト・評価設計 |
| [NEMOTRON_TEACHER_REPORT.md](NEMOTRON_TEACHER_REPORT.md) | Nemotron 教師仕様・8 判断軸・校正/安全性設計 |
| [SCREEN_UNDERSTANDING_REPORT.md](SCREEN_UNDERSTANDING_REPORT.md) | 画面・Web・SNS 理解 |
| [TEMPORAL_REASONING_REPORT.md](TEMPORAL_REASONING_REPORT.md) | 未来遮断付き動画時系列 |
| [HUMOR_DISTILLATION_REPORT.md](HUMOR_DISTILLATION_REPORT.md) | 日本語ユーモア・身体表現 |
| [MEMORY_AND_REFLECTION_REPORT.md](MEMORY_AND_REFLECTION_REPORT.md) | 記憶・反省・事実/仮説 |
| [API_OPTIMIZATION_REPORT.md](API_OPTIMIZATION_REPORT.md) | API 相談判断・文脈最適化 |
| [ANDROID_INTEGRATION_HANDOFF.md](ANDROID_INTEGRATION_HANDOFF.md) | Android への引継ぎ条件 |
| [LICENSE_AUDIT.md](LICENSE_AUDIT.md) | 教師・データ・派生物のライセンス監査 |
| [TEACHER_COMPARISON.csv](TEACHER_COMPARISON.csv) / [MODEL_COMPARISON.csv](MODEL_COMPARISON.csv) / [CAPACITY_ACCURACY_TRADEOFF.csv](CAPACITY_ACCURACY_TRADEOFF.csv) / [ABLATION_RESULTS.csv](ABLATION_RESULTS.csv) | 比較・容量・アブレーション表 |
| [FAILURE_CASES.json](FAILURE_CASES.json) | 失敗事例・GPU blocker |
| [REPRODUCE.md](REPRODUCE.md) | 再現手順 |
| [CU_USAGE.md](CU_USAGE.md) / [PROGRESS.md](PROGRESS.md) / [RESEARCH_STATE.json](RESEARCH_STATE.json) | 計算予算・進捗・状態 |
| [SHA256SUMS.txt](SHA256SUMS.txt) | 成果物チェックサム |

## ディレクトリ

- `scripts/`: 凍結、pilot 生成、Colab セットアップ/サーバー/実行、評価、表出力、チェックサム
- `tests/`: 入力漏洩・未来遮断・メトリクス単体テスト
- `inputs/prior/`: 既存研究の凍結コピー（143 ファイル、出典 commit/SHA 付き）
- `data/pilot/`: 教師可視入力と評価参照（分離保存）
- `data/baselines/`: 既存 Stage 12 の per-item 再計算
- `licenses/`: 教師モデルのライセンス・利用規約・カード
- `models/`: 現時点で追加候補なし（0 bytes）
- `results/`: 実行後に教師出力・評価結果を保存（現時点は未実行）
