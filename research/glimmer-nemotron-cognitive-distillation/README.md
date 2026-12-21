# Engawa 次世代マルチモーダル知覚・認知蒸留研究

Muse Glimmer 1.5 30B と NVIDIA Nemotron 3.5 Decision 8B を教師とする、Engawa 専用の軽量知覚・認知・判断モデルの独立研究（branch `research/glimmer-nemotron-cognitive-distillation`）。

## 現在の状態（2026-12-21 14:50 JST）

- **L4 24GB pilot 完了（`pilot_completed_no_distillation`）**。A100 は HTTP 503 継続、ユーザー更新で許可された L4 で実施。消費 **2.93 CU**（74.39→71.46、rate 2.73/hr、pilot 上限 3 CU 内、残高 30 CU 以上）、有料 API **0 回**、自セッション停止済み（active 0）。
- 教師実行: Nemotron BF16 538 入力 × accuracy/throughput（0 error、L4 17.12GB VRAM）、Glimmer INT4 Q4_K+mmproj screen test 79（79/79 parsed、0 error）、video core 36（parsed 33 / parse error 3）。vision_only 20 は出力未回収で未完了。
- 結果: **Glimmer は画面・動画とも既存ルール/Stage15 E に劣後**（screen category .8861 vs .9747、attr .7848 vs 1.0、title .6329 vs .8987、coverage .4177 vs .6013; video answer .6667 vs .9167）。**Nemotron は humor 4class test .9167 vs fixed_rules .8833（p=.185, 非有意）で small_mlp 1.000 に劣後、body は calib で逆転、他軸は probes 高精度だが raw ガード逸脱各 1**。
- 蒸留: 全 8 軸で事前基準未達 → **採用 0 件・0 bytes**。容量 1/5/10/20MB 学生は未学習。Android 製品統合・実機評価・人間評価・実 API は未実施。
- 正本: [FINAL_REPORT.md](FINAL_REPORT.md), [RESEARCH_STATE.json](RESEARCH_STATE.json), [PROGRESS.md](PROGRESS.md), [CU_USAGE.md](CU_USAGE.md), [REPRODUCE.md](REPRODUCE.md)

## ファイル索引

| ファイル | 内容 |
|---|---|
| [FINAL_REPORT.md](FINAL_REPORT.md) | 最終報告（実測・目標判定・限界・再開案） |
| [EXISTING_RESEARCH_AUDIT.md](EXISTING_RESEARCH_AUDIT.md) | 既存研究 Stage 3–15 / Social Web Stage 2 / Phase 14–19 / Issue #31 監査（P0・再実行せず） |
| [DATASET_MANIFEST.json](DATASET_MANIFEST.json) | データセット・分割・弱参照・ライセンス・SHA |
| [GLIMMER_TEACHER_REPORT.md](GLIMMER_TEACHER_REPORT.md) | Glimmer 教師仕様・L4 実行・画面/動画結果 |
| [NEMOTRON_TEACHER_REPORT.md](NEMOTRON_TEACHER_REPORT.md) | Nemotron 教師仕様・8 軸結果・校正・layout 比較 |
| [SCREEN_UNDERSTANDING_REPORT.md](SCREEN_UNDERSTANDING_REPORT.md) | 画面・Web・SNS 理解（実測） |
| [TEMPORAL_REASONING_REPORT.md](TEMPORAL_REASONING_REPORT.md) | 未来遮断付き動画時系列（実測） |
| [HUMOR_DISTILLATION_REPORT.md](HUMOR_DISTILLATION_REPORT.md) | 日本語ユーモア・身体表現（実測・不採用） |
| [MEMORY_AND_REFLECTION_REPORT.md](MEMORY_AND_REFLECTION_REPORT.md) | 記憶・反省・事実/仮説（実測・不採用） |
| [API_OPTIMIZATION_REPORT.md](API_OPTIMIZATION_REPORT.md) | API 相談判断・文脈最適化（実測・probes・不採用） |
| [ANDROID_INTEGRATION_HANDOFF.md](ANDROID_INTEGRATION_HANDOFF.md) | Android への引継ぎ（追加候補なし・条件） |
| [LICENSE_AUDIT.md](LICENSE_AUDIT.md) | 教師・データ・派生物のライセンス監査 |
| [TEACHER_COMPARISON.csv](TEACHER_COMPARISON.csv) / [MODEL_COMPARISON.csv](MODEL_COMPARISON.csv) / [CAPACITY_ACCURACY_TRADEOFF.csv](CAPACITY_ACCURACY_TRADEOFF.csv) / [ABLATION_RESULTS.csv](ABLATION_RESULTS.csv) | 比較・容量・アブレーション表 |
| [FAILURE_CASES.json](FAILURE_CASES.json) | 失敗事例（parse error・誤分類・raw ガード逸脱） |
| [REPRODUCE.md](REPRODUCE.md) | L4/Colab 再現手順（A100 試行・L4 許可条件・実測コマンド） |
| [CU_USAGE.md](CU_USAGE.md) / [PROGRESS.md](PROGRESS.md) / [RESEARCH_STATE.json](RESEARCH_STATE.json) | 計算予算・進捗・機械可読状態 |
| [SHA256SUMS.txt](SHA256SUMS.txt) | 成果物チェックサム |

## ディレクトリ

- `scripts/`: 凍結、pilot 生成、Colab/L4 セットアップ・サーバー・実行、評価、表出力、チェックサム
- `tests/`: 入力漏洩・未来遮断・メトリクス単体テスト（11 件）
- `inputs/prior/`: 既存研究の凍結コピー（143 ファイル、出典 commit/SHA 付き）
- `data/pilot/`: 教師可視入力と評価参照（分離保存）
- `data/baselines/`: 既存 Stage 12 の per-item 再計算
- `licenses/`: 教師モデルのライセンス・利用規約・カード
- `models/`: 追加採用候補なし（0 bytes。既存参照は `inputs/prior/stage12/models/`）
- `results/nemotron/`: accuracy/throughput 予測・meta・eval_summary・CSV
- `results/glimmer/`: screen/video 予測・meta・eval JSON・video retry attempts
- `logs/l4_pilot/`: L4 実行ログ・server log・probe
- `logs/a100_retry.log`: A100 503 試行と L4 移行/停止記録
