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
  9. **G19-ALT-002/003 最小プレーン行プロトコル pilot（事前登録済み・実DeepSeek 8行で早期停止）**: 24固定シーン×2プロトコル（P0_plain_lines / P1_labeled_lines、他はJSONなし）を隔離OpenCode Goで直列実行。最初の8試行（4 paired scenes×P0/P1）で empty_output 3 + meta_leak 1 = 4/8 = 50.0% ≥ 50% の事前登録早期停止に該当し、残り40行は実行せず停止。strict 4/8（P0 2/4, P1 2/4）、paired 7/8ゲートは fail-closed 2/8（4/8シーン未実行）、proxy/トークン効率条件も一部未達のため**ゲートFAIL・プロンプトのみの形式反復は停止**（負の結果を保存）。measured tokens 17,494（input 12,489 + output 244 + reasoning 4,761、cache_read 46,848は別掲）、8試行すべて失敗/空出力込みで計測。有料API 0/$0、GPU 0 CU、人間評価0、独立Judge 0。詳細 `PROTOCOL_PILOT_REPORT.md`, `results/protocol_pilot_results.json`。
- 実測と推定の区別: 実DeepSeek生成（A7.2 161行 + protocol pilot 8行、追加406,820 tokens）/ルール・refined評価/GPU/host JVM/再試行は実測。API費用・時間別・長時間・一部レイテンシはシミュレーション。直接API/人間/独立Judge/Android実機/学習利用はUNVERIFIED/保留。T3/OpenCode CLI wallは直接API TTFT/2-3秒目標ではない。
- 予算: GPU 30.4/80 CU（残49.6）、Colab残高240.67 CU（予備30以上）、研究トークン9121182/1B（A7.2追加406820、うちprotocol pilot 17494）、有料API 0/$0、追加CU購入なし。所有Colabセッション停止確認。
- 次: プロンプトのみの形式反復は事前登録ゲートで停止。別途ゲートされた作業のみ: 人間評価パッケージ修復・評価（0名）、非DeepSeek独立Judge（0件）、オーナー承認後の直接APIレイテンシ/費用実測（0 calls/$0）、Android実機E2E（未実施）。
