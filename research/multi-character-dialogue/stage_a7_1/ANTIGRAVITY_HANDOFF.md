# ANTIGRAVITY_HANDOFF — Stage A7.1 独立評価・統合検証

- 状態: **独立評価・人間評価・Android実機検証は UNVALIDATED / UNVERIFIED（未実施）**。A7.1の自動評価は決定論的ルール指標とホストCPUリプレイのみであり、独立評価でも人間の品質評価でもない。DeepSeek系モデルによる自己評価/フォールバックを独立評価として扱わない。

## 1. 実施済み（A7.1、証拠区分付き）
- **実DeepSeek生成**: `opencode-go/deepseek-v4.1-flash` を隔離OpenCodeセッション（ツール拒否・clean temp workspace・fresh session）で実行。A7: 100シーン×A–H + 30シーン×I–L（920 unique rows）。A7.1: 100シーン×M–R（600 rows）＋8シーンpilot（48 rows、破損pilotは negative resultとして保全）。実測トークン・wall time・strict parse・失敗は `stage_a7/data/` と `stage_a7_1/data/`、レポートは `stage_a7_1/DEEPSEEK_PROMPT_COMPARISON.md` / `stage_a7_1/results/prompt_metrics.json`。
- **ルール評価とメタ評価**: `MODEL_COMPARISON.csv`, `FAILURE_CASES.json`, `JUDGE_META_EVALUATION.md`（決定論性1.0、摂動検出、重み感度、parse支配の監査）。**人間相関は未検証**。
- **会話復帰・ターンテイキング**: `dialogue_state_machine.py`（単体テスト8/8 PASS）と実DeepSeek出力A–R全行のイベントリプレイ（`CONVERSATION_RECOVERY_REPORT.md`, `TURN_TAKING_REPORT.md`, `results/conversation_recovery.json`）。ホストCPUのみ。
- **画面接地**: 元画面 vs 差替えデコイ画面の差分監査（`SCREEN_GROUNDING_REPORT.md`, `results/screen_grounding.json`）。ルール指標の限界を明記。実画像/OCRは未検証。
- **動的バッチ/GPUポリシー**: 実測分布に基づくシミュレーション（`DYNAMIC_BATCH_POLICY_REPORT.md`, `results/dynamic_batch_policy.json`）。クラウドGPUオンライン呼び出し0、registry PENDING experimentなしでGPU取得不可。
- **軽量モデル**: A7のTesla T4 weak-label 5モデル（0.07 CU）を継承。A7.1はホストCPUで5モデル精度再現・レイテンシ再計測（`ON_DEVICE_MICRO_MODEL_REPORT.md`, `results/on_device_micro.json`）。**すべて合成弱ラベル**で、DeepSeek出力・A6データは学習未使用。
- **OSS/ライセンス監査**: `OSS_TECHNOLOGY_AUDIT.md`（MaAI, DuplexCascade, LoopSpeech, VAP, Full-Duplex-Bench, RULERS, PoLL, G-Eval, VideoLLM-online, MMDuet, MMDuet2, Proact-VL, LiveCC, Gemma-3-270M, Qwen3.5-0.8Bのコード/重み/データ条件と未確認事項）。
- **Android候補**: A7の純Javaパーサ/スケジューラ（host JVM一致920/920）+ A7.1状態機械の移植仕様（`ANDROID_INTEGRATION_HANDOFF.md`）。実機/エミュレータ未検証。

## 2. 依頼事項（独立評価者・Antigravity Neon）
1. **人間ブラインド評価**: `HUMAN_REVIEW/PROTOCOL.md` と `HUMAN_REVIEW/blind_sheet_A7_1.csv`（single 30 + duo 30、方式名非表示、スコア空欄）、非公開キー `HUMAN_REVIEW/blind_key_A7_1.json` を評価者に見せない。100点配点: 自然な日本語20 / 掛け合い・面白さ（1人モードはユーザー対話・実況の面白さ）25 / テンポ20 / 画面整合15 / 人格10 / 関係性・記憶10。複数評価者・平均・一致度（ICC/Spearman等）を記録。**現状 scores_collected=0, 評価者0**。
2. **独立Judge/評価再現**: `stage_a7_1/FAILURE_CASES.json` と実生成サンプルを固定ルーブリックで独立再評価。元データは `stage_a7/data/deepseek_raw.jsonl`, `deepseek_extension.jsonl`, `stage_a7_1/data/deepseek_mr_full.jsonl`。**LLM Judgeを使う場合も、方式名/モデル名/順序効果・長さバイアス・自己選好を検査**し、人間評価やルール評価と混同しない（PoLL/G-Eval/RULERSの概念はOSS監査参照。有料API・Antigravityの独立評価は未実施）。
3. **Android統合候補の検証**: `ANDROID_INTEGRATION_HANDOFF.md` に従い、`A71DialogueStateMachine` 移植、instrumented test、`T3ExpressionBridge`（IC-001）スモーク、割込み≤100ms・表示間隔150–600ms・レイテンシ/メモリ/温度/電池/60fps/PSD18表情回帰を実機（Motorola edge 40等）で計測。証拠区分を明示。
4. **直接DeepSeek API**: 別途承認後にのみ、TTFT/full/usage/cache/cost/請求、E2Eを実測（現在 **0 calls / $0 / BLOCKED**）。T3/OpenCode wall time・仮想時間・ホストCPUを直接API速度として扱わない。

## 3. 予算・禁止・保留
- GPU累積上限 80 CU（現在 30.40/80、残49.60。12:00時点30.32/240.75から0.08 CUのアカウント全体driftを保守加算、Stage A7.1所有GPU消費0.00）、Colab残高30 CU以上（現在240.67）、追加CU購入なし。有料API・外部有料サービス0/$0（別途承認まで）。
- mainマージ・公開リリース・既定ON・PSD画像/モーション/18表情の改修・Irodori TTS・新規キャラ素材追加・他担当セッション停止は禁止。
- **学習利用保留**: OpenCode Go/DeepSeek出力は契約上の学習利用条件確認までSFT/DPO/蒸留に使わない。A6人手コメントデータは78moco/さくよう等の権利確認まで保留。
- GPU新規実験は `stage_a7_1/EXPERIMENT_REGISTRY.json` に一意なPENDING experimentを登録してからscout/workerをresume。完了済み実験は自動claim不可。現在runnable=0、GPU active=0。

## 4. 引継ぎ資産
- `stage_a7_1/README.md`, `FINAL_REPORT.md`, `PROGRESS.md`, `RESEARCH_STATE.json`, `MODEL_COMPARISON.csv`, `FAILURE_CASES.json`, `HUMAN_REVIEW/`
- `stage_a7_1/scripts/`（評価・状態機械・registry・guard・replay・micro-model・human packet）
- `stage_a7_1/results/`（prompt_metrics, prompt_row_metrics, screen_grounding, conversation_recovery, judge_meta_eval, dynamic_batch_policy, on_device_micro）
- `stage_a7_1/data/`（deepseek_mr_full.jsonl, deepseek_mr_pilot_v2.jsonl, 破損pilot保存）
- `stage_a7/` 全体（A–L実生成、Android候補、GPUモデル、元レポート）
- ルート台帳: `GPU_RESOURCE_LEDGER.json`, `TOKEN_USAGE_LEDGER.json`, `GOAL_REGISTRY.json`, `RESEARCH_STATE.json`, `EXPERIMENT_LEDGER.json`
