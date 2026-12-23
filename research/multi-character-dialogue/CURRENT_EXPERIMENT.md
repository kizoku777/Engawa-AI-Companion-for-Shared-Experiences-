# CURRENT_EXPERIMENT — Stage A7.2 DeepSeek会話品質改善・高速化・実用化（2026-12-23T12:48:49+09:00）

## 実施した研究（実測 / シミュレーション分離）
- A7 920行のルール失敗450件をF01〜F17に多ラベル分類: strict 644/920 (70.0%)、parse失敗276（空156/F02埋込JSON80/F05メタ26等）、非破壊正規化で80件復元可能、F16評価誤判定候補162件。旧「ユーザー応答55.9%」は**duoかつstrict限定**の分母であったことを確認（全体legacy 43.8%、strict限定legacy 60.9%、refined strict限定96.8%）。
- 追加実DeepSeek生成（OpenCode Go隔離、有料API 0/$0）: ユーザー優先U 61行（新規critical 9種含む）、形式比較6形式×8シーン=48行、1人S1 12行、2人T1/T2 24行、失敗再試行H 16行。計161行・389326 tokens。
  - 形式: 全形式raw strict 62.5〜75.0%（99.5%目標は未達）。line形式は出力トークン/有効行が少ない（quote 20.0、ndjson 18.5、pipe 25.6 vs JSON full 67.6）。非破壊正規化はJSON full 75%→87.5%（1件）。
  - ユーザー優先: U strict 60.7%中のrefined応答97.3%（strict内）; ただし形式失敗で全行応答は59.0%。停止要求2/2了解、呼びかけ応答、critical 9件のarbiter制御テスト45/45。
  - 1人/掛け合い: S1はstrict50%・proxy95 vs 既存97.2（改善未確認）、T2 proxy72.5 vs 既存69.7（小幅）、T1 70.2。人間評価未実施。
  - 再試行: 失敗16件中 success 7件（詳細 `results/retry_analysis.json`）。
- GPU（Tesla T4所有セッション、0.08 CU、65.43s、peak85.45MB、停止確認）: 合成潜在弱ラベル50kでshared MLP h64 OOD83.09%、per-task83.41%、adapter83.48%、on-device feature subset83.03%、GRU時系列84.16%（MLP-last82.33%）、GBDT(10k)83.29%。scaling 5k→100k。モデル保存 `stage_a7_2/results/gpu/models/`。DeepSeek/A6データは学習未使用。
- API費用・長時間: 25,000行? ではなく実測分布+公式価格(2026-12-23取得)で10/30/60/90/150h単・2人をシミュレーション（30h/cache50%でbatch系 cost削減約67-69%、先読み込み約55-60%、J約40%、端末ゲート単独は小さい）。102.67仮想時間・18,480ターンの加速リプレイ（実時間/実機/APIではない）。
- 人間評価UI: `HUMAN_BLIND_EVALUATION/index.html`（匿名A/B、吹き出し再生、優先選択、6観点任意評価、自由記述、localStorage中断再開、JSON/CSV出力）。ペア数は `results/human_eval_manifest.json`。評価者未実施。
- 直接API: `scripts/direct_api_adapter.py`（dry-run既定、budget guard/kill switch、SSE streaming、TTFT/first-utterance/full、usage/cache/cost、テストPASS）。`DIRECT_API_APPROVAL_PLAN.md` にPilot1≤10円/Pilot2≤30円/Pilot3≤100円を準備。有料API 0/$0。
- Android統合候補: 純Java形式パーサ/増分パーサ/ユーザー優先Arbiter/表示スケジューラとhost-JVM検証（`results/android_a72_runtime_parity.json`）。実機E2E未実施。

## 予算（台帳実測）
- GPU累積: **30.4 / 80 CU**（残 49.6、予備30以上、balance 240.67 CU、active 0、sessionsなし）。有料API 0/$0、追加CU購入なし。
- 研究トークン: **9103688 / 1,000,000,000**（A7.2追加 389326、残 990896312）。stream probe 4 callsは未計測のため除外。

## 未検証・保留
- 直接DeepSeek API実測（TTFT/full/usage/cache/請求）、人間評価、独立Judge（Antigravity Neon）、Android実機E2E、DeepSeek出力の学習利用（規約確認まで保留）、A6データ（権利確認まで保留）。
- 99.5%形式成功率・98%明示質問応答率は**未達**（現状raw形式62.5-75%、U strict内97.3%）。次段は形式+再試行+プロンプト改善の反復と人間/独立評価。
