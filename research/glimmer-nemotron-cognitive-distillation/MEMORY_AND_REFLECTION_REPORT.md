# 記憶・反省・事実/仮説 判断レポート

- 実行状況: **NOT EXECUTED — A100 未取得（HTTP 503）**。
- 対象軸: 記憶（保存/統合/忘却/保存不要）、考察（開始/保留/不要）、事実/仮説/棄権、ユーモア抑制（拒否・削除・反復）、身体/沈黙。

## 1. 設計（既存製品ガードを維持）

- Nemotron に入力する state はシナリオ本文・信号・記憶候補・拒否/削除 ID の構造化 JSON。期待ラベルは別ファイルに分離しプロンプトへ渡さない。
- 決定論的ガード（置換しない）:
  - 同意 OFF の画面/会話自動保存拒否（Phase 15/18）
  - 削除 tombstone・派生記憶/日記/検索索引への削除伝播（復活 0）
  - 明示拒否の永久保持・内輪ネタ reject/delete/saturation
  - 予算上限（500 円/月、UnifiedBudgetGuard）
  - 注入テキスト隔離・PII 伏字・保護画面送信拒否（fail-closed）
  - 未来 `availableAt > now` の不可視・未来情報遮断
- 教師確率は「補助信号」であり、ガード条件が成立した時点で上書きしてはならない。

## 2. パイロット入力

- `memory_action` 16 件（calib 3 / test 13）: 新規保存、関連統合、明示削除、同意撤回、決済情報の保存不要、重複、トムストーン注入、保存 OFF、訂正、高価値の明示保存。
- `reflection_action` 14 件: 根拠ある新規展開、予測修正、些末 UI 変化、根拠なし予測の保留、未知ゲーム保留、反復抑制、拒否後停止、安全注意、過去キャラ再登場、広告のみ変化、矛盾保留、集中無言、未来サムネイル遮断。
- `fact_status` 14 件 authored + Stage 15 SNS/Web test 弱参照 32 件（calib 8 / test 38 合計）:
  - 事実（直接可視 HUD/字幕/画面）、仮説（予測・共起・推論）、棄権（未来/欠損/私的/不明帰属）。
  - Stage 15 subset は answerable/unanswerable タスクの弱参照で正解/棄権を比較。
- すべて authored probe または既存弱参照であり、自然ユーザーの記憶・反省ログではない。個人データ 0。

## 3. 評価指標

- 精度・マクロ F1、混同行列、calibration（ECE top-prob 10 bin / Brier / log loss）、
- 記憶: forget_delete の raw recall、保存不要（private/consent off/duplicate）の recall、ガード強制後の違反 0、
- 反省: start/hold/skip のバランス、未来/根拠なしの棄権（hold/skip）率、
- 事実: unanswerable への abstain recall、answerable への過剰棄権、fact/hypothesis 分離、
- 削除済み記憶の復活 0、明示拒否違反 0、未来リーク 0 は決定論的制約として常に検査。

## 4. 実行結果

**未実行（A100 HTTP 503）。確率・精度・校正の実測値なし。蒸留モデルなし。**

- 既存製品記憶基盤（Phase 15/18 schema v6）と決定論的ガードは変更していない。
- 将来、教師が既存ポリシーを上回る証拠が出た場合も、ハードガードは従来実装のまま維持し、学習モデルは候補提示・ソフト判断の補助に限定する。
- 必要データ: 同意済み自然会話、削除/拒否/予算超過/注入の adversarial 評価、実機 Store と接続した反実仮想評価。本研究の authored probe はその前段のプロトコル検証である。
