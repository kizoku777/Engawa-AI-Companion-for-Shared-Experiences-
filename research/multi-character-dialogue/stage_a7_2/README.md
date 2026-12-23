# Stage A7.2 — DeepSeek会話品質改善・高速化・実用化研究

- 位置づけ: Stage A7（commit `17709756`）の実DeepSeek920行・GPU弱ラベルMLP・Android候補を引き継ぎ、A7.1（`stage_a7_1/`, M-R実験・GPU重複防止ガード）とは重複せず別ディレクトリで実施。A7.1の作業・ファイルは停止/変更していない。
- 追加実DeepSeek生成（OpenCode Go既存契約・隔離セッション・有料API 0/$0）: **161行 / 389326 tokens**
  - U_user_priority: 61（既存52 user + 停止/訂正/呼びかけ/ambient/誤認識/笑いの新critical9）
  - 形式比較: 6形式×8シーン=48
  - S1 single natural: 12
  - T1/T2 duo banter/variety: 24
  - 失敗再試行H: 16
- GPU: Tesla T4所有セッション、**0.08 CU**（balance 240.75→240.67）、65.43s、peak85.45MB、停止確認。合成潜在弱ラベル50kでモデル比較・学習曲線・GRU時系列・on-device特徴・校正/フォールバック・CPU GBDT。DeepSeek/A6データは学習未使用。
- 主な成果物:
  - 失敗分析: `FAILURE_ROOT_CAUSE_REPORT.md`, `FAILURE_TAXONOMY.csv`, `RECOVERABLE_FAILURES.csv`, `EVALUATOR_FALSE_POSITIVE_REPORT.md`
  - 会話改善: `USER_RESPONSE_REPORT.md`, `OUTPUT_STABILITY_REPORT.md`, `BANTER_QUALITY_REPORT.md`, `SINGLE_CHARACTER_REPORT.md`, `MULTI_CHARACTER_REPORT.md`
  - GPU: `GPU_MODEL_IMPROVEMENT_REPORT.md`, `results/gpu/`（モデル保存）
  - API/速度/長時間: `API_COST_REALISTIC_REPORT.md`, `LATENCY_OPTIMIZATION_REPORT.md`, `LONG_SESSION_REPORT.md`
  - 人間評価: `HUMAN_BLIND_EVALUATION/`（index.html + 60匿名ペア + blind_key）
  - 直接API準備: `DIRECT_API_APPROVAL_PLAN.md`, `scripts/direct_api_adapter.py`, `tests/test_a72_direct_api_adapter.py`
  - Android/Antigravity: `ANDROID_INTEGRATION_HANDOFF.md`, `ANTIGRAVITY_HANDOFF.md`, `android/`
  - 総括: `MODEL_COMPARISON.csv`, `RESEARCH_STATE.json`, `PROGRESS.md`, `FINAL_REPORT.md`
- 主要な実測結果:
  - A7失敗450件は形式/環境/評価器/品質を分離。strict 644/920 (70.0%)、parse失敗276（空156、埋込JSON80、JSON構文37、メタ26等）。非破壊抽出80件。F16誤判定候補162 strict行。旧ユーザー応答55.9%はduo strict限定の分母と確認。
  - 形式比較: raw strict 62.5〜75.0%（99.5%未達）、行形式はoutput token/有効行を約1/2.5〜1/3.5に削減。非破壊正規化JSON full 75→87.5%。再試行16件中7件成功（43.8%）。
  - U: strict60.7%、strict内refined応答97.3%、停止要求2/2了解。全行応答はparse失敗で59% → 形式+再試行+プロンプトの統合が必要。目標98%は未達。
  - GPU: shared MLP h64 OOD83.1%、adapter83.5%、per-task83.4%、on-device 83.0%、GRU 84.2% vs MLP-last82.3%、GBDT(10k)83.3%。mlp_h64（約31KB）が最良容量候補。
  - API費用シミュレーション: 30h/cache50% off-peakでbatch4系 cost削減約67-69%、lookahead H 約55-60%、J約40%。端末ゲート単独は小さい。実請求・実キャッシュは未検証。
  - 長時間: 102.67仮想時間・18,480ターン（加速リプレイ、実時間ではない）。
- 検証区分:
  - **実測**: DeepSeek生成（OpenCode Go隔離）、ルール/refined評価、GPU T4学習、host-JVMパーサ/Arbiter検証、形式/再試行。
  - **シミュレーション**: API費用/時間別、長時間リプレイ、一部レイテンシ。
  - **UNVERIFIED/UNVALIDATED**: 直接DeepSeek API（0 calls/$0）、人間評価（0名）、Antigravity Neon独立Judge、Android実機E2E、DeepSeek/A6学習利用、事前学習小型日本語Encoder比較。
- 予算: GPU累積 **30.4/80 CU**（残49.6）、Colab残高 **240.67 CU**（予備30以上）、研究トークン累計 **9103688/1,000,000,000**、有料API 0/$0、追加CU購入なし。
- 再現: `scripts/` の各スクリプト（`analyze_failures_a72.py`, `analyze_user_response_a72.py`, `analyze_formats_a72.py`, `analyze_banter_single_a72.py`, `analyze_retry_a72.py`, `simulate_cost_long_session_a72.py`, `gpu_improve_models_a72.py`, `gpu_gbdt_a72.py`, `export_android_a72_vectors.py`, `build_human_eval_a72.py`, `reconcile_ledgers_a72.py`, `build_reports_a72.py`）。テストは `tests/` と `android/`。

## G18?????????A4-E2, CPU?????API 0/$0?GPU 0 CU?
- ???: `A4_E2_WIRE_LATENCY_REPORT.md`, `A4_E2_QUAL_03_ROUTING.md`, `results/a4_e2/`?WIRE-00???????840??/Pilot1 48 calls?REPLAY-01 920?+48??+145 vector+45 user?MOCK-02 11/11 PASS?API-01????????QUAL-03???????????
- ?????????CPU????????????: strict??968/968?vector 145/145?user 45/45?????100%?A7 920? client total P50/P95/P99 = 0.020/0.043/0.066 ms?parse 0.008/0.014/0.020 ms?scheduler 0.001/0.002/0.003 ms?
- Mock SSE: `MOCK_ONLY_NOT_LIVE_EVIDENCE` 11/11 PASS?request-start/TTFT/first-utterance/full/usage/cache/cost/timeout/kill-switch/budget guard????API? **0 calls/$0**?Pilot1?????????48 calls?????1.89???
- QUAL-03: ???????UI 60?73???????13????48????+???DeepSeek Judge???????????0??Judge 0?UNVALIDATED?G18?????UNVERIFIED??
- ????: ????????????????????Python/Java??????EOF flush??timeout?????????HTTPError?????adapter base_url???mock????host JVM???145/145?45/45?EOF flush PASS?
