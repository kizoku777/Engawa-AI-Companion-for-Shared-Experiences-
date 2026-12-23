# FINAL_REPORT — Stage A7.2 DeepSeek会話品質改善・高速化・実用化

- 日付: 2026-12-23 JST、ブランチ `research/multi-character-dialogue`（ベースコミット `17709756`、**main未統合**、製品コード/PSD/既定ON/Irodori TTS変更なし）。A7.1作業とは非競合（別ディレクトリ、停止/初期化なし）。
- 方針: 実DeepSeek会話生成・評価・改善を中心に、GPUを軽量判断モデルへ、直接有料APIは0 calls/$0のまま準備のみ。

## 実施結果（要点）
| 領域 | 実測結果 | 状態 |
|---|---|---|
| 失敗原因分析 | A7 920行: strict 644/920(70.0%)、parse失敗276（空156/埋込JSON80/JSON構文37/メタ26等）、非破壊抽出80、F16誤判定候補162 strict行、旧55.9%はduo strict限定 | 完了（ルール/ヒューリスティック） |
| ユーザー応答 | 旧55.9%の分母混同を特定。A7全行legacy43.8%/strict内legacy60.9%/strict内refined96.8%。U実生成61行: strict60.7%、strict内refined97.3%、停止2/2了解、P1 strict内95-97%。全行はparse失敗で59%。目標98%は未達 | 実測（形式失敗が律速） |
| 出力形式安定化 | 6形式×8シーン=48実生成: raw strict 62.5〜75.0%（99.5%未達）、非破壊正規化json_full 75→87.5%、行形式はoutput/有効行を約1/2.5〜1/3.5に削減。再試行16→7成功(43.8%) | 実測・改善余地大 |
| 掛け合い/1人 | A7 proxy: banter最良K74.2、single最良B99.1（proxyは表層）。T1/T2はproxy70.2/72.5 vs 同一シーンbase69.7（小規模・有意でない）、S1はstrict50%・proxy95 vs base97.2で改善未確認 | 実測・人間評価待ち |
| GPU | T4 0.08 CU/65.43s/peak85.45MB/停止確認。shared h64 OOD83.1%、adapter83.5%、per-task83.4%、on-device83.0%、GRU時系列84.2% vs MLP-last82.3%、GBDT(10k)83.3%。model保存。合成弱ラベルのみ | 実測（合成弱ラベル） |
| API費用 | 公式価格(2026-12-23)＋A7実測分布で30h/cache50/off-peak: batch4系cost削減約67-69%、先読みH約55-60%、J約40%。10/30/60/90/150h×単/2人。実請求は未検証 | シミュレーション |
| 長時間 | 11ジャンル×2モード×10/30/60/180分、102.67仮想時間・18,480ターン加速リプレイ。ユーザー応答97-98%・先読み未使用6-8% | 加速シミュレーション |
| 人間評価UI | 匿名60ペア(single30/duo30)、吹き出し再生/150-600ms/比較ボタン/6観点/自由記述/localStorage/JSON・CSV | 準備完了・評価者0名(未実施) |
| 直接API | dry-run adapter（SSE/TTFT/first-utterance/full/usage/cache/cost/budget guard/kill switch）テスト10/10、Pilot≤10/30/100円計画 | 準備完了・0 calls/$0 |
| Android候補 | 純Java形式/増分パーサ、ユーザーArbiter、表示スケジューラ。host JVMパーサ145ベクトル一致、Arbiter45/45、増分/スケジューラPASS | host JVMのみ・実機未実施 |
| 自律workflow | autonomous-researchにA7.2優先・stage_a7_2状態・A7.1非干渉を統合、構文PASS。auto-report台帳再計算継続 | 更新済み |

## 実測 / シミュレーション / 未検証の分離
- **実測**: OpenCode Go隔離セッションのDeepSeek生成（A7 920 + A7.2 161行、追加389326 tokens）、ルール/refined評価、再試行、GPU T4学習、host-JVM Android候補検証。
- **シミュレーション**: API費用/月間時間別、長時間リプレイ、一部レイテンシ・表示間隔。
- **未検証/保留（UNVERIFIED/UNVALIDATED）**: 直接DeepSeek APIのTTFT/full/usage/cache/請求（0 calls/$0）、人間評価（0名）、Antigravity Neon独立Judge、Android実機/エミュレータE2E・PSD回帰、DeepSeek/A6データの学習利用、事前学習小型日本語Encoder比較。ルール評価・合成弱ラベル・T3 wall・host JVMを実機/API/人間の結果として扱わない。

## 予算
- GPU累積 **30.4/80 CU**（残49.6、予備30以上、balance 240.67 CU、active 0、所有セッション停止済み）。有料API 0/$0。追加CU購入なし。
- 研究トークン **9103688/1,000,000,000**（A7.2追加389326、残990896312）。stream probe 4 callsのtokensは未計測として除外（捏造しない）。

## 必須成果物（すべて保存）
`README.md`, `FAILURE_ROOT_CAUSE_REPORT.md`, `FAILURE_TAXONOMY.csv`, `RECOVERABLE_FAILURES.csv`, `EVALUATOR_FALSE_POSITIVE_REPORT.md`, `USER_RESPONSE_REPORT.md`, `OUTPUT_STABILITY_REPORT.md`, `BANTER_QUALITY_REPORT.md`, `SINGLE_CHARACTER_REPORT.md`, `MULTI_CHARACTER_REPORT.md`, `GPU_MODEL_IMPROVEMENT_REPORT.md`, `API_COST_REALISTIC_REPORT.md`, `LATENCY_OPTIMIZATION_REPORT.md`, `HUMAN_BLIND_EVALUATION/`, `MODEL_COMPARISON.csv`, `LONG_SESSION_REPORT.md`, `DIRECT_API_APPROVAL_PLAN.md`, `ANDROID_INTEGRATION_HANDOFF.md`, `ANTIGRAVITY_HANDOFF.md`, `GPU_RESOURCE_LEDGER.json`, `RESEARCH_STATE.json`, `PROGRESS.md`, `FINAL_REPORT.md`。再現スクリプト・設定・データ・ログ・モデル・テストは `scripts/`, `data/`, `results/`, `android/`, `tests/`。

## 次の優先順位
1. **Uプロンプト×行形式×失敗1回再試行×先頭固定**の統合反復で形式成功率・P1応答率を引き上げ、99.5%/98%目標を再測（現状未達）。
2. オーナー承認後の直接API Pilot1（≤10円）で、adapterを使い実TTFT/first-utterance/full/usage/cache/請求を実測し、T3 wall・シミュレーション・本番速度を分離更新。
3. 人間ブラインド評価60ペア・Antigravity Neon独立Judgeを実施し、ルール代理ではなく満足度で採否。
4. Android実機E2E（Arbiter/増分パーサ/表示スケジューラ/T3ExpressionBridge/PSD18表情回帰、割込み≤100ms・間隔150-600ms・電池/温度、6デモ証拠区分明示）。
5. 利用条件確認後の実会話ラベル蒸留・小型日本語Encoder比較、GPUモデルのAndroid移植（候補: shared_mlp_h64 約31KB / GRU52.5KB、GBDTは容量過大で保留）。

## G18 / A4-E2 addendum (CPU-only, no paid API, no GPU)
- See `A4_E2_WIRE_LATENCY_REPORT.md`. G18 remains **UNVERIFIED/achieved=false** because direct paid API is 0 calls/$0; CPU replay shows client parse/emit/scheduler/arbiter overhead <0.1ms (not generation speed). Local mock SSE validation 11/11 PASS (MOCK_ONLY_NOT_LIVE_EVIDENCE). Pilot1 plan 48 calls <=10 JPY is gated and not executed. Human/judge gate UNVALIDATED (0 raters/0 judge calls). Budgets unchanged: GPU 30.4/80 CU, tokens 9,103,688/1B, paid API $0.
