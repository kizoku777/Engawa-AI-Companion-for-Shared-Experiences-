# ANTIGRAVITY_HANDOFF — Stage A7 独立評価・統合検証

- 状態: 独立評価は **UNVALIDATED / UNVERIFIED**。既存サイクルでAntigravity Neonの独立評価プロバイダセッションが開けず、記録済みの評価はDeepSeek系フォールバック/ルール評価であり**独立評価として扱わない**。
- 本A7の評価区分:
  - 実施済み: 決定論的ルール評価（`results/a7_metrics.json`, `results/a7_extra.json`）、host JVMパーサ一致（`results/android_runtime_parity.json`）、Colab T4 GPU学習（`results/gpu/`）。
  - 未実施: 人間ブラインド評価（0名）、独立モデルJudge、Android実機/エミュレータE2E、直接DeepSeek API TTFT/full/usage/請求。
- 依頼事項（Antigravity Neon）:
  1. `data/human_blind_sheet.csv` と非公開キー `data/human_blind_key.json` を用いたブラインド評価（評価者はキーを見ない）。100点配点: 自然な日本語20 / 掛け合い・面白さ25（1人モードはユーザー対話・実況の面白さ25）/ テンポ20 / 画面整合15 / 人格10 / 関係性・記憶10。1人/2人別、方式名・モデル名非表示、複数評価者、平均と一致度を記録。
  2. 独立Judgeとして、実DeepSeek生成と失敗事例（`FAILURE_CASES.json`）を固定ルーブリックで再評価。自己評価・同一モデル評価は独立と記さない。
  3. Android統合候補（`ANDROID_INTEGRATION_HANDOFF.md`）のビルド・instrumented test・実機スモーク。PSD18表情・`T3ExpressionBridge`回帰、割込み処理≤100ms、通常発言間隔150–600ms、レイテンシ/メモリ/温度/電池/60fpsを実測。
  4. 実機E2E確認まで速度・品質の達成を確定しない（T3 wall・仮想シミュレーション・host JVMを実機/API実測として扱わない）。
- 予算・禁止事項: 直接有料DeepSeek APIは別途承認まで0回/$0、追加課金・CU購入なし、GPU累積上限80 CU/残高30 CU予備、main統合・公開・既定ON・PSD改修・Irodori TTS禁止。学習利用はOpenCode Go/DeepSeek条件確認まで保留、A6データは権利確認まで保留。
- 引継ぎ資産: `stage_a7/` 全体（`scripts/`, `data/`, `results/`, `android/`, 必須レポート）。GPUモデル: `results/gpu/`。Android候補: `stage_a7/android/`。
