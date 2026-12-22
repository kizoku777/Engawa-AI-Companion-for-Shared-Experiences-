# Single & Multi-Character Unified Dialogue Engine — Stage A5研究計画

- 日付: 2026-12-22 JST
- ブランチ: `research/multi-character-dialogue`
- 追加目標: G14〜G17（`GOAL_REGISTRY.json`登録済み）。既存G1〜G13・A3/A4成果は削除しない。
- 既存run: `45f1ac9e5be23fdff60b12888d0d2f30` は停止せず継続（cycle2 research-2完了→independent-eval-2実行中）。本計画は並行CPU研究として統合する。

## 1. 目的
キャラクター人数に依存しない共通会話エンジン（1人+ユーザー雑談、1人自発ゲーム実況、共同鑑賞/読書/勉強、2人掛け合い、ユーザー含む3者会話）を構築する。既存の知覚・記憶（SharedDialogueMemory/DialogueMemoryStore）・人格・関係性・画面認識・A4 prefetch controllerを再利用し、モード別の重複実装を作らない。

## 2. 共通アーキテクチャ（A5-E1実装方針）
- `speaker_roster ∈ {"single","duo","trio"}`: 状態・プロンプト・表示ポリシーは共通、話者一覧と発話権・宛先だけ差し替え。
- `single` モード:
  - ユーザー発言時は即時replan/優先応答（`reply_to="user"`）、未表示は epoch 管理で破棄。
  - 自発発話は「画面変化・ユーザー沈黙・話題の未解決」トリガ。発話量・テンポ・沈黙は状況依存（常時発話しない）。
  - 長文は1回の生成内で短い複数発言（2〜4）に分割。各発言に `display_due_ms`, `display_condition`, `priority`, `screen_anchor`, `valid_until`, `expected_duration_ms`, `emotion`, `expression`, `cancellable` を付与（必須フィールドは最小限、端末側推定可）。
  - 表示予定・先読み・確定発言を分離し、**未表示を履歴/記憶に登録しない**。
- `duo` / `trio`: 既存A3 `A3DialogueState`＋A4 prefetch controllerを共通基盤として継承。ユーザーは第三話者として割込み・宛先解決。
- 画面優先度: 最新 `perceived` observation と `world_revision` を最優先し、古い画面の `valid_until` を破棄。話題リセット/意味的反復検出（文字bigramだけでなく文埋め込み・応答意図の近さ）を追加。
- 共通軽量モデル（G16）: 自発発話判断、タイミング、先読み長、割込み、破棄、品質、画面整合、記憶検索、人格/関係/感情、疲労/反復/沈黙。1人専用/2人専用/共通学習を同一評価セットで比較。既存SpontaneousSpeechGate・画面認識・記憶研究と重複確認。

## 3. 比較実験プロトコル（G17 / A5-E2/E3）
- 同一画面・同一ユーザー発言・同一イベント系列で、条件を比較:
  1. 従来Engawa 1人モード
  2. 改良版1人モード（A5共通エンジン）
  3. 2人モード（A4共通エンジン）
- API方策4方式:
  - A 節約優先
  - B 費用と品質のバランス
  - C 体験最優先（頻繁な画面取得・再計画を許容）
  - D 費用抑制なしの研究用比較基準
- 計測: API呼び出し相当回数、入力/出力トークン、推定費用、発話開始・画面反応P50/P95/P99、ユーザー応答P50/P95、画面整合、自然さ、面白さ、親しみやすさ、人格/記憶一貫性、会話疲労、会話間隔（前発話の想定読み終わり→次発話開始）。
- 時間: 仮想10/30/60/180分と壁時計10/30/60分以上を厳密に区別。動画は実ログから再構成（30秒/5分/10分以上）。
- 評価: 独立LLM Judgeは参考、最終はブラインド人間評価を分離。自動評価のみで達成宣言しない。

## 4. 実行順（runと並行）
1. **A5-E1（CPU）**: `UnifiedDialogueController`アダプタ＋単体テスト（single/duo/trio、長文分割、ユーザー割込み、画面変化stale破棄、未表示非登録、沈黙判断）。既存A4 prefetch controllerを再利用。
2. **A5-E2（モデル/GPU確保時）**: 単一/2人比較の小規模fresh-context評価、単一モード自発発話・応答遅延・反復/画面整合の測定。
3. **G16**: 共通軽量モデル学習・蒸留・ONNX候補比較。
4. **A5-E3**: A-D方策の長時間比較、動画・ログ保存、Android軽量統合候補。
- GPU優先配分は指示の22/18/15/12/15/12/6%を基準に、実測CU効率で調整。予算は累積80 CU（現在12.90使用/残67.10、balance 258.17、予備30以上）、1B tokens（measured 3,975,149）、有料API 0/$0を維持。
