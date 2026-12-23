# FINAL_REPORT — Stage A7 DeepSeek-first 会話知能・GPU研究

- 日付: 2026-12-23 JST、ブランチ: `research/multi-character-dialogue`（**main未統合**、製品コード・既定ON・PSD改修・Irodori TTSなし）
- 方針: 本番会話モデル=DeepSeek。T3/OpenCode Go `opencode-go/deepseek-v4.1-flash` の隔離セッションで実際の日本語会話を生成・評価。GPUは端末内の軽量判断・制御モデルへ集中。直接有料DeepSeek APIは **0 calls / $0**。
- 生成結果: 完了、920行（100シーン×A〜H + I〜L探索4方式）、計測トークン 1653888、失敗 450件保存。strict最良 **G**=75.0%、ルールスコア最良 **D**=70.25/100。
- 共通エンジン: 1人/2人とも同一スキーマ・厳格パーサ・ルール評価。モード別実測・既存Lookahead/T3ExpressionBridge/PSDとの接続契約を整理（`SINGLE_DUO_ENGINE_REPORT.md`, `ANDROID_INTEGRATION_HANDOFF.md`）。
- API節約: 実測トークン + バッチ/キャッシュ/記憶圧縮/端末ゲートのシミュレーション（`API_OPTIMIZATION_REPORT.md`）。ユーザー質問・重要イベントを保護。公式価格（2026-12-23取得）と計算式を記録。実請求・直接APIキャッシュは未検証。
- 高速化: T3/OpenCode wall timeは実測したが直接API速度ではない。直接API TTFT/full・Android E2Eは **UNVERIFIED**。目標2〜3秒は達成未確定。
- GPU: Tesla T4で共有MLP 14ヘッド5モデルを実学習（21.02s、peak 33.11MB、**0.07 CU**、セッション停止確認）。mlp_h64（29.82KB float32、7,633 params）が小容量で良好（合成弱ラベルOOD平均精度 88.3%）。DeepSeek出力の教師蒸留は契約条件確認まで未実施（`DISTILLATION_REPORT.md`）。
- 長時間: 11ジャンル×2モード×10/30/60/180分、累積 **102.67 仮想時間**を加速リプレイ（`LONG_SESSION_REPORT.md`）。実時間・実機ではない。
- Android候補: 純Java厳格パーサ/表示スケジューラを作成、実DeepSeek生成ベクトル 920/920 一致（host JVM、P50 0.0065ms）。実機E2Eは未実施。
- 自律報告workflow修正: auto-reportとautonomous-researchの台帳同期・最新runId/cycle/GPU/token再計算を実装、構文チェックPASS、LIVE_STATUS更新確認。
- 予算: GPU累積 **30.32 / 80 CU**（残 49.68 CU）、Colab残高 **240.75 CU**（予備30以上）、有料API 0/$0、追加CU購入なし。研究トークン累計は台帳参照（上限1,000,000,000）。

## 検証区分（正直な記録）
- 実施・検証済み: 実DeepSeek生成（OpenCode Go隔離）、ルール評価、実測usage/wall time、実GPU学習（T4）、host JVMパーサ一致、加速シミュレーション。
- 未実施/遮断（UNVERIFIED/UNVALIDATED）: 直接有料DeepSeek API（TTFT/full/usage/cache/cost/課金）、人間ブラインド評価、Antigravity Neon独立評価、Android実機/エミュレータE2E・PSD表情回帰、OpenCode Go/DeepSeek出力の学習利用、A6人手データ。
- ルール評価は人間評価ではない。T3 wall time・仮想時間・host JVMを直接API/実機の実測として扱わない。

## 必須成果物
`A7_RESEARCH_PLAN.md`, `DEEPSEEK_GENERATION_REPORT.md`, `PROMPT_OPTIMIZATION_REPORT.md`, `NATURAL_DIALOGUE_REPORT.md`, `BANTER_EVALUATION_REPORT.md`, `SINGLE_DUO_ENGINE_REPORT.md`, `API_OPTIMIZATION_REPORT.md`, `LATENCY_REPORT.md`, `GPU_TRAINING_REPORT.md`, `DISTILLATION_REPORT.md`, `MODEL_COMPARISON.csv`, `LONG_SESSION_REPORT.md`, `FAILURE_CASES.json`, `ANDROID_INTEGRATION_HANDOFF.md`, `ANTIGRAVITY_HANDOFF.md`, `FINAL_REPORT.md`, `PROGRESS.md`, `RESEARCH_STATE.json`。再現スクリプト/データ/ログ/モデルは `scripts/`, `data/`, `results/`, `android/` に保存。

## 次の優先
1. 別途承認後の直接DeepSeek API計測（TTFT/全完了/usage/キャッシュ/請求）とキャッシュ戦略検証。
2. 人間ブラインド評価・Antigravity Neon独立評価。
3. 学習利用条件確認後の実DeepSeekラベル蒸留/選好学習の比較。
4. Android実機E2E・PSD18表情/`T3ExpressionBridge`回帰・割込み/表示間隔/電池/温度。
5. strict parse改善（先頭JSON指示・single話者固定・再試行）と100シーンA〜L再比較。
