# PROGRESS — Stage A7.2

- 更新: 2026-12-23 JST、ブランチ `research/multi-character-dialogue`、ベース `17709756`。A7.1は別ディレクトリで継続中（停止・改変・重複なし）。
- 今回の新規成果（前サイクルA7からの差分）:
  1. A7失敗450件の原因をF01〜F17へ多ラベル分類し、形式/環境/評価器/品質を分離（`FAILURE_ROOT_CAUSE_REPORT.md`, `FAILURE_TAXONOMY.csv`, `RECOVERABLE_FAILURES.csv`, `EVALUATOR_FALSE_POSITIVE_REPORT.md`）。非破壊抽出80件、評価器誤判定候補162 strict行、旧55.9%の分母混同を確認。
  2. 実DeepSeek追加生成 161行（U 61、形式48、S1 12、T1/T2 24、再試行16）、計 389326 tokens。ユーザー優先strict内refined応答97.3%・停止2/2、形式raw strict 62.5〜75.0%（99.5%未達）、出力トークン/行を最大約3.5分の1に削減、再試行16→7成功、S1/T1/T2は小規模で明確な改善は未確認。
  3. GPU T4所有セッション（0.08 CU、65.43s、停止確認）で弱ラベル改善研究: 50k scaling、shared h64/par-task/adapter/on-device subset、GRU時系列（84.2% vs MLP 82.3%）、GBDT(10k)83.3%、校正ECE・フォールバック検証。mlp_h64約31KBが容量最良候補、単純ルールフォールバックは逆効果、on-device 36特徴で精度ほぼ維持。
  4. API費用現実的シミュレーション（A7実測分布+2026-12-23公式価格、10/30/60/90/150h単・2人、失敗/再試行/キャッシュ/先読み破棄/履歴成長含む）：30h/cache50/off-peakでbatch4系cost削減約67〜69%、先読みH約55〜60%、J約40%。旧「約70%」をそのまま使わない。102.67仮想時間・18,480ターン長時間リプレイ。
  5. オーナー用ブラインド評価UI（`HUMAN_BLIND_EVALUATION/index.html`、60匿名ペア single30/duo30、吹き出し再生、localStorage中断再開、JSON/CSV出力）。評価者0名（未実施）。
  6. 直接API準備: `direct_api_adapter.py`（dry-run既定、budget guard/kill switch、SSE streaming/TTFT/first-utterance/full/usage/cache/cost）テスト10/10 PASS、`DIRECT_API_APPROVAL_PLAN.md`（Pilot1≤10円/2≤30円/3≤100円の理論callsと推奨上限）。有料APIは0/$0。
  7. Android統合候補: 純Java形式/増分パーサ・ユーザーArbiter・表示スケジューラ。host JVMでパーサ145/145一致、Arbiter分類/決定45/45、増分・スケジューラPASS。実機未実施。
  8. 自律workflow更新: `engawa-autonomous-research.ts` にStage A7.2優先事項・`stage_a7_2`状態読み込み・A7.1非干渉を追記、構文チェックPASS。既存auto-reportの台帳再計算は継続。
- 実測と推定の区別: 実DeepSeek生成/ルール・refined評価/GPU/host JVM/再試行は実測。API費用・時間別・長時間・一部レイテンシはシミュレーション。直接API/人間/独立Judge/Android実機/学習利用はUNVERIFIED/保留。
- 予算: GPU 30.4/80 CU（残49.6）、Colab残高240.67 CU（予備30以上）、研究トークン9103688/1B、有料API 0/$0、追加CU購入なし。所有Colabセッション停止確認。
- 次: 形式+再試行+プロンプトの反復（99.5%/98%目標）、直接API承認後Pilot、人間評価60ペア、Android実機、利用条件確認後の蒸留/実ラベル学習。

## G18 / A4-E2 wire-latency cycle (CPU-only, 0 paid API calls, 0 GPU CU)
- WIRE-00: frozen 840 primary configs (A-G, caps 24/48/64/96/128, json_min/ndjson/custom+json_full, batch 1/2/4, single/duo) and T0-T7/failure criteria; Pilot1 fixed 48 calls gated.
- REPLAY-01: 920 A7 rows + 48 format rows + 145 vectors + 45 user cases; strict equiv 968/968, vector 145/145, user 45/45, incremental 100%. Client CPU P50/P95/P99 0.020/0.043/0.066 ms (NOT generation speed). Display window P50/P95/P99 564/1008/1092 ms.
- Cap inference: cap96 hit-cap (output+reasoning) 769/920; output-only diagnostic 137/920; strict-success cap96 6.1%. Direct API reasoning/cap behavior UNVERIFIED.
- MOCK-02: local 127.0.0.1 mock SSE 11/11 PASS, paid 0 calls/$0, MOCK_ONLY_NOT_LIVE_EVIDENCE. Fixed EOF flush bug in Python/Java incremental parsers; timeout keeps partial timing; Android host-JVM 145/145, 45/45, EOF flush PASS.
- API-01: GATED_NOT_EXECUTED (48 calls, <=10 JPY, estimated worst 1.89 JPY). QUAL-03: UI 60->73 pairs, 48-item speed sheet, non-DeepSeek judge protocol; 0 raters/0 judge, UNVALIDATED.
- G18 achievement: false / UNVERIFIED (no live API).
