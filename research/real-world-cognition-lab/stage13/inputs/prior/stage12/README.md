# Stage 12 — Japanese Contextual Humor and Shared Inside Jokes

`research/stage12-japanese-humor`（基点 `integration/phase14-unified-companion` `9b9745e`）。日本語の文脈依存ユーモア・ツッコミ・内輪ネタ・非言語反応を研究する独立研究ブランチ。**Android 製品本体・main・既存研究ブランチ・Phase 14 は未変更**。有料外部 LLM API 呼び出し 0、個人データ・封印評価データ 0。

## 必須成果物（24点）

| ファイル | 内容 |
| --- | --- |
| [FINAL_REPORT.md](FINAL_REPORT.md) | 最終報告（実装・数値・未達・GPU/CU・引き渡し） |
| [ACADEMIC_SURVEY.md](ACADEMIC_SURVEY.md) | 学術・理論・日本語ユーモア・評価手法・ライセンス調査 |
| [OSS_ADOPTION_MATRIX.csv](OSS_ADOPTION_MATRIX.csv) | モデル・データ・ライブラリ・ツールの採否マトリクス |
| [DATASET_MANIFEST.json](DATASET_MANIFEST.json) | 凍結データセット・プロンプト・ハッシュ・分離監査 |
| [TEACHER_COMPARISON.csv](TEACHER_COMPARISON.csv) | 教師モデル比較（Qwen3 5サイズ + Sarashina 3B） |
| [HUMOR_GATE_REPORT.md](HUMOR_GATE_REPORT.md) | ユーモア判断・統一安全ゲート・Astra不具合修正・蒸留判定 |
| [TSUKKOMI_GENERATION_REPORT.md](TSUKKOMI_GENERATION_REPORT.md) | ツッコミ生成経路・バリアント比較・DeepSeek契約 |
| [JAPANESE_HUMOR_EXAMPLES.md](JAPANESE_HUMOR_EXAMPLES.md) | 合成日本語会話例 120 組（初期版/改善版/教師版/普通/無言） |
| [INSIDE_JOKE_EVOLUTION_REPORT.md](INSIDE_JOKE_EVOLUTION_REPORT.md) | 内輪ネタ状態機械・365日シミュレーション・統一拒否/削除 |
| [NONVERBAL_HUMOR_REPORT.md](NONVERBAL_HUMOR_REPORT.md) | 無言身体反応（既存53動作 + Phase 2 ルーティン参照） |
| [MODEL_COMPARISON.csv](MODEL_COMPARISON.csv) | ルール・小型モデル・教師モデルの比較 |
| [ABLATION_RESULTS.csv](ABLATION_RESULTS.csv) | 安全ガード・内輪ネタ方針のアブレーション |
| [FAILURE_CASES.json](FAILURE_CASES.json) | 検証済み失敗・拒否・既知限界・未実施 |
| [INDEPENDENT_EVALUATION_REPORT.md](INDEPENDENT_EVALUATION_REPORT.md) | 凍結評価・Astra参照・独立評価結果 |
| [HUMAN_EVALUATION_PROTOCOL.md](HUMAN_EVALUATION_PROTOCOL.md) | 人間評価プロトコル（未実施・設計のみ） |
| [ANDROID_INTEGRATION_HANDOFF.md](ANDROID_INTEGRATION_HANDOFF.md) | Phase 15 向け Android 統合仕様（製品未変更） |
| [DEEPSEEK_PROMPT_CONTRACT.md](DEEPSEEK_PROMPT_CONTRACT.md) | DeepSeek への短い構造化コンテキスト・出力契約 |
| [API_COST_ESTIMATE.md](API_COST_ESTIMATE.md) | オフライン API 費用試算（実 API 呼び出し 0） |
| [LICENSE_AUDIT.md](LICENSE_AUDIT.md) | ライセンス・プライバシー監査 |
| [CU_USAGE.md](CU_USAGE.md) | GPU/CU 使用記録・予算・セッション停止 |
| [REPRODUCE.md](REPRODUCE.md) | 再現手順 |
| [PROGRESS.md](PROGRESS.md) | 作業ログ |
| [RESEARCH_STATE.json](RESEARCH_STATE.json) | 機械可読状態サマリ |
| [SHA256SUMS.txt](SHA256SUMS.txt) | 主要成果物の SHA256 |

追加: [EXISTING_RESEARCH_REUSE.md](EXISTING_RESEARCH_REUSE.md)（既存研究の A/B/C 分類・重複防止）、`src/s12humor/`、`scripts/`、`gpu/`、`data/`、`models/`、`results/`、`tests/`、`android/TinyHumorModel.java`、`external/astra_304/`、`baselines/psmlab_83cbfe0/`。

## 重要な前提（過大評価しない）
- **人間評価は 0 名**。面白さ・自然さは人間に評価されていない。ルーブリック・教師比較・盲検ペア比較はすべて代理評価。
- 凍結 eval 360 件のラベルは **著者設計の合成判断ラベル**。学習モデルの authored ラベル 100% は入力特徴との循環性を含む。
- Android 実機・製品統合・実 DeepSeek API・実機 FPS は未検証。
- 教師生成の有無・GPU 割当状況は `CU_USAGE.md`, `FINAL_REPORT.md`, `TEACHER_COMPARISON.csv` を参照（他セッションが GPU を占有している間は割当を繰り返さない）。
