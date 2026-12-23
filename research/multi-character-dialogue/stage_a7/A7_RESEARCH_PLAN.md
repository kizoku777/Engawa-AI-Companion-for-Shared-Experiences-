# A7_RESEARCH_PLAN — Stage A7 DeepSeek-first会話知能・GPU研究

- 期間: 2026-12-23 JST（最新指令準拠）
- ブランチ: `research/multi-character-dialogue` / 作業領域 `research/multi-character-dialogue/stage_a7/`
- 方針: `../DEEPSEEK_FIRST_RESEARCH_POLICY.md`。本番会話モデルはDeepSeek、T3/OpenCode Go `opencode-go/deepseek-v4.1-flash` を実会話生成・プロンプト研究の主役にする。GPUは端末内の軽量判断・制御モデル（M1〜M9 / R1〜R14）へ集中。Qwen会話生成器の高速化・大規模SFT/DPOは優先外（既存成果は保存・比較参照のみ）。
- 利用条件: `DEEPSEEK_TERMS_CHECK.md`。OpenCode Go出力は研究評価・プロンプト最適化用に保存し、SFT/DPO/蒸留の学習利用は契約条件確認まで保留。A6人手実況データは権利確認まで保留（本学習に未使用）。
- 予算: 研究トークン累計上限 1,000,000,000 / GPU累計上限 80 CU / Colab最低残高 30 CU / 追加課金・有料外部API 0 / 追加CU購入なし。研究トークン上限は有料API枠ではない。

## フェーズと成果物
| Phase | 内容 | 実装・成果物 | 状態（本サイクル） |
|---|---|---|---|
| A7-1 | 日本語会話生成研究（100シーン、single/duo、9+ジャンル、観測情報のみ、未来情報なし） | `scripts/scenarios_a7.py`, `generate_deepseek.py`, `data/scenarios_a7.jsonl`, 実生成 `deepseek_raw.jsonl` | 完了: 920行 / 800目標、1653888 tokens実測 |
| A7-2 | ボイスロイド実況型の掛け合い（ボケ/ツッコミ/相槌/皮肉/話題転換/中断復帰） | `prompts_a7.py` E/K/L、`BANTER_EVALUATION_REPORT.md`、`FAILURE_CASES.json` | ルール・語彙代理評価を実施（人間/独立評価はUNVERIFIED） |
| A7-3 | 1人・2人共通会話エンジン（同一スキーマ・同一評価・MODE1〜5設計） | `SINGLE_DUO_ENGINE_REPORT.md`, `prompts_a7.py`（singleはA固定/duoはA・B）, `FAILURE_CASES.json` | 共通パーサ/評価を実装、モード別実測を比較。Android実機UNVERIFIED |
| A7-4 | プロンプト最適化 A〜L | `prompts_a7.py`, `PROMPT_OPTIMIZATION_REPORT.md` | A〜H 100シーン + I〜L探索（4方式） |
| A7-5 | API節約（1/2/3/4/6/8一括、動的、先読み+再計画、キャッシュ、記憶圧縮、端末ゲート） | `analyze_a7_extra.py`, `API_OPTIMIZATION_REPORT.md` | 実測トークン + シミュレーション。直接API請求はUNVERIFIED |
| A7-6 | 高速化（streaming/compact/NDJSON/custom、TTFT/full/interrupt分離） | `LATENCY_REPORT.md` | T3/OpenCode wall実測のみ。直接API TTFT/full・Android E2EはUNVERIFIED |
| A7-7 | GPU軽量モデル学習 M1〜M9/R1〜R14 | `scripts/gpu_train_m1_m9.py`, `results/gpu/`, `GPU_TRAINING_REPORT.md`, `DISTILLATION_REPORT.md` | Tesla T4 / 21.02s / peak 33.11MB / 5 models、消費0.07 CU、5モデル保存 |
| 長時間 | 10/30/60/180分、累積100時間相当の加速リプレイ | `analyze_a7_extra.py`, `LONG_SESSION_REPORT.md` | 102.67仮想時間を加速シミュレーション（実時間・実機ではない） |
| 統合 | Android統合候補・引継ぎ | `android/`, `ANDROID_INTEGRATION_HANDOFF.md`, `ANTIGRAVITY_HANDOFF.md`, `results/android_runtime_parity.json` | 純Javaパーサ/表示スケジューラ候補とhost-JVM一致検証。実機テスト未実施 |

## 評価の区別（固定）
1. T3/OpenCode Go wall time（エージェント起動・セッション込み）: 実測。**直接DeepSeek API速度ではない**。
2. GPUローカル学習: Colab T4実測（`results/gpu/gpu_metrics.json`）。推論CPU時間はColabホストでありAndroid実機ではない。
3. 通信遅延込みシミュレーション: 仮説値のみ。速度達成の根拠にしない。
4. 直接DeepSeek API: **0回/$0、UNVERIFIED/BLOCKED**（別途実費承認まで）。
5. Android実機E2E: **UNVERIFIED**（host JVMのみ）。
- 品質評価はルール検証のみ。人間ブラインド評価・独立Judge（Antigravity Neonは利用不能）はUNVERIFIED。固定テンプレート生成をDeepSeek生成として扱わない。

## 受入基準
- 会話生成: 実DeepSeek出力の厳格JSON成功率・画面接地・ユーザー応答・反復/破綻・テンポ・人格/関係性/記憶を方式別に計測し、失敗を保存。
- API節約: 品質劣化を隠さず呼び出し/トークン削減を測定・シミュレーション。明示質問・重要イベントを無視する節約は不採用。
- 高速化: 2〜3秒目標は直接API/実機計測までUNVERIFIEDと明記。
- GPU: 複数モデル・複数seed/容量を比較し、不確実時ルールフォールバック。GPUは所有セッションのみ、完了即停止、CU台帳更新。
- 統合: PSD画像・モーション曲線・製品コード・既定ON・main統合を変更しない。
