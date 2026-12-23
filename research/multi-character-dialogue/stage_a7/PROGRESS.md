# PROGRESS — Stage A7 DeepSeek-first研究

- 更新: 2026-12-23 JST
- ブランチ: `research/multi-character-dialogue`（main未統合、既定ONなし、製品コード未変更）
- 状態: Stage A7 実DeepSeek会話生成・評価・追加分析・GPU弱ラベル学習・Android候補検証まで完了。人間/独立評価・直接API・実機E2Eは未検証。

## 前回（パイロット96生成）からの進展
- 実DeepSeek生成: パイロット96行 → **920行**（+824、100シーン×A〜H + 追加探索I〜L 4方式）。同一隔離セッション方式、未来観測なし、失敗も保存。
- 評価: strict最良 G=75.0%、ルールスコア最良 D=70.25/100（ルール検証のみ）。失敗450件を `FAILURE_CASES.json` に保存。
- 追加分析: 自然さ・掛け合い代理・1人/2人共通エンジン・API節約シミュレーション・レイテンシ分離・長時間加速リプレイ（102.67仮想時間）を `results/a7_extra.json` に生成。
- GPU: Colab T4所有セッションで14ヘッド共有MLP 5モデル（linear / MLP 32/64/128/256）を実学習（21.02s、peak 33.11MB、**0.07 CU**、セッション停止確認）。成果物 `results/gpu/`、詳細 `GPU_TRAINING_REPORT.md`。DeepSeek出力は学習未使用（条件確認まで保留）、A6データ未使用。
- Android統合候補: 純Java厳格パーサ・表示スケジューラ・host JUnit相当テストを追加。実DeepSeek生成ベクトル 920/920 一致（host JVM）、P50 0.0065ms。`ANDROID_INTEGRATION_HANDOFF.md`。
- 自動報告/台帳: `engawa-auto-report.ts` を修正し、LIVE_STATUS/HEARTBEAT/AUTO_PROGRESS/Issue #31がGPU_RESOURCE_LEDGER・TOKEN_USAGE_LEDGERから最新値を再計算するよう変更（古いrunId/cycle/14.19CU/3.97M tokensコピーを廃止）。`engawa-autonomous-research.ts` の `RESEARCH_STATE` 予算も台帳同期に修正。LIVE_STATUSは新値（GPU 30.32/80 CU、残49.68、残高240.75、tokensは台帳値）を確認。ワークフロー構文チェックPASS。
- 予算: GPU累積 **30.32 / 80 CU**（残 49.68、所有分 23.58）、Colab残高 240.75 CU（予備30以上）、有料API 0/$0、追加CU購入なし。トークン累計はTOKEN_USAGE_LEDGER参照（A7生成分を反映）。

## 成果物（必須）
`A7_RESEARCH_PLAN.md`, `DEEPSEEK_GENERATION_REPORT.md`, `PROMPT_OPTIMIZATION_REPORT.md`, `NATURAL_DIALOGUE_REPORT.md`, `BANTER_EVALUATION_REPORT.md`, `SINGLE_DUO_ENGINE_REPORT.md`, `API_OPTIMIZATION_REPORT.md`, `LATENCY_REPORT.md`, `GPU_TRAINING_REPORT.md`, `DISTILLATION_REPORT.md`, `MODEL_COMPARISON.csv`, `LONG_SESSION_REPORT.md`, `FAILURE_CASES.json`, `ANDROID_INTEGRATION_HANDOFF.md`, `ANTIGRAVITY_HANDOFF.md`, `FINAL_REPORT.md`, `PROGRESS.md`, `RESEARCH_STATE.json`。

## 未検証・遮断（継続）
- 直接有料DeepSeek API（0 calls/$0、実費承認待ち）: TTFT/full/usage/キャッシュ/請求はUNVERIFIED。
- 人間ブラインド評価・Antigravity Neon独立評価: 未実施（UNVALIDATED）。
- Android実機/エミュレータE2E・PSD表情同期回帰: 未実施。
- OpenCode Go/DeepSeek出力の学習利用: 契約条件確認まで保留（蒸留未実施）。
- A6人手実況データ: 権利・由来確認まで保留。
