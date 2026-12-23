# ANDROID_INTEGRATION_HANDOFF — Stage A7.1（研究候補・未統合）

- 目的: Stage A7のAndroid研究候補（strict JSONパーサ・表示スケジューラ）に、A7.1の**発話状態機械・中断復帰・画面接地・動的発言数ポリシー・軽量判断モデル**を安全に接続するための契約。製品コード・既存Androidクラス・PSD18表情・画像/モーション曲線・既定ONフラグ・main統合は**変更しない**。
- 状態: Python状態機械とリプレイ検証は完了（ホストCPU）。**Android実機/エミュレータE2E、PSD回帰、TTSは未実施（UNVERIFIED）**。

## 1. 既存A7候補（変更なし・そのまま利用）
- `stage_a7/android/src/dev/muse/research/dialogue/A7DialogueParser.java`: fail-closed厳格JSONパーサ（コードフェンス/修復なし、最大4発言、singleはAのみ、キー一致、空/60文字超拒否）。`prompts_a7.parse_output` と同等。
- `stage_a7/android/src/dev/muse/research/dialogue/A7DisplayScheduler.java`: 表示間隔 `clamp(150,600,120+12*chars)` ms、先読み破棄条件 `semanticDelta>0.5 or userInterrupt`、表示確定済みは遡って表情変更しない。
- `stage_a7/android/src/dev/muse/research/dialogue/A7CandidateRuntimeTest.java`: host JVM検証。A7時点でパーサ一致 **920/920**（strict 644/644）、host JVMパーサ P50 0.0065ms / P95 0.0183ms、scheduler境界/計画/キャンセルPASS。**Android実機値ではない**。
- `stage_a7/results/android_runtime_parity.json` に記録。

## 2. A7.1新規: 発話状態機械（移植仕様）
- 参照実装: `stage_a7_1/scripts/dialogue_state_machine.py`、単体テスト `stage_a7_1/scripts/test_dialogue_state_machine.py`（**8/8 PASS**）。実DeepSeek出力A–R全行のイベントリプレイ結果は `stage_a7_1/results/conversation_recovery.json`（`recovery_totals` 参照）。
- 状態（10）: `GENERATING`, `GENERATED`, `QUEUED`, `DISPLAYING`, `DISPLAYED`, `PARTIALLY_DISPLAYED`, `CANCELLED`, `EXPIRED`, `WAITING_USER`, `INTERRUPTED`。
- 保証（Android移植でも必須）:
  1. **未表示の発言は履歴・記憶に入れない**: `GENERATING/GENERATED/QUEUED/WAITING_USER` は `displayed_history` にも `memory_committed` にも入らない。
  2. **表示済みは消さない**: `DISPLAYED` は画面変化・キャンセル・割込みで削除しない。
  3. **部分表示は表示済み接頭辞のみ確定**: `displayed_chars` までを `PARTIALLY_DISPLAYED` として `displayed_history` に記録（`partial=true`）。隠れた末尾は記憶・履歴に入れない。同じ部分表示を二重登録しない。
  4. **古い結果の無視**: `generation_id < generation_epoch`、キャンセル済みgeneration、`world_revision` 不一致の遅延結果は表示・履歴に入れない。
  5. **2人モードの片方キャンセル**: `cancel_generation(gen, speaker="B")` はBの未表示のみ取消し、Aの未表示/表示済みを保持。singleモードはA以外を拒否。
  6. **画面変化**: `screen_change(important=true)` は旧world_revisionの未表示先読みのみ `EXPIRED`。表示済み/部分表示は保持。重要変化で `WAITING_USER` の対象が消えた場合は待機解除。
  7. **ユーザー質問優先**: `ask_user(uid)` は `WAITING_USER` を立て、`display_next` はその質問だけを表示（他の自発発言をブロック）。応答/取消/期限切れで待機解除。
  8. **TTL**: 未表示発言は `ttl_ms`（既定8000ms）超過で `EXPIRED`。表示済みは期限切れにしない。
  9. **中断復帰**: `interrupt_user` は未表示先読みを取消し、最後に実際に表示された発言（部分表示時は表示済み接頭辞）を `interrupted_topic` として保存。`user_reply` 後も参照可能。**生成済みだが未表示の文を「言ったこと」にしない**（LoopSpeechの再生済み grounded 概念と整合、ただしコード未使用）。
- 既存Androidクラスとの対応案（新規研究モジュールとして追加し、既存は変更しない）:
  - `A71DialogueStateMachine.java`（新規）: 上記状態・遷移・snapshotを移植。`A7DialogueParser.DialogueLine` を入力に、`A7DisplayScheduler` の `gapForText` で表示タイミングを決定。
  - `LookaheadQueue` / `SemanticDeltaReplanner`: 重要変化・ユーザー割込みで `screen_change(true)` / `cancel_generation` / `interrupt_user` を呼ぶ。破棄された未表示文は表情・記憶に影響しない。
  - `T3ExpressionBridge`（IC-001）: **`finish_display` で完全表示が確定した発言のみ**を表情・しぐさ同期のトリガーにする。部分表示・破棄・未表示では表情を変更しない。PSD Method F/CはSHADOW候補のままで、本A7.1では再学習・統合・素材変更をしない。
  - `SpontaneousSpeechGate` / `HybridSpontaneousSpeechPolicy`: 端末側の「静かな場面で呼ばない/間隔制御」ゲートとして、A7.1の quiet/no-change/no-user 抑制と接続する（未実装）。ユーザー発言・重要画面変化は絶対に抑制しない。
  - 通知/表示: `dialogue_state_machine` の `WAITING_USER` や `CANCELLED` をUIに反映。赤い警告等の重要イベントでは未表示先読みを即破棄。

## 3. A7.1の画面接地・動的発言数・判断モデル契約
- 画面接地: A7.1の監査（`SCREEN_GROUNDING_REPORT.md`）は**ルール代理指標がデタラメ画面（decoy）でも約33%誤ヒットし得る**ことを示した。Android側では「観測テキストに含まれる具体的キーワード/HUD数値/変化語」の一致を要求し、曖昧な一般語だけの一致で grounded と表示しない。実画像OCR・実画面ピクセルは未検証（`A7`候補の合成知覚のみ）。
- 動的発言数: `TURN_TAKING_REPORT.md` / `CONVERSATION_RECOVERY_REPORT.md` / `DYNAMIC_BATCH_POLICY_REPORT.md` のポリシー表に従い、ユーザー発言時は即時1〜2発言、重要変化時は1〜2発言、落ち着いた雑談は2〜4発言、静かで変化なしは端末ゲートで0発言（API呼び出し抑制）を候補とする。**モデルが指示通り1〜2発言に従うかは実測で検証していない**（A–Rの実測は自由生成の分布）。
- 軽量判断モデル: 既定は決定論的ルール。`mlp_h64`（29.82KB、weak-label、ホストCPU NumPy P50 0.245ms）はSHADOW候補。Gemma-3-270M / Qwen3.5-0.8Bは未取得・未実測・ライセンス条件未確定のため**移植しない**。端末内速度・RAM・発熱・電池は全て未計測（`ON_DEVICE_MICRO_MODEL_REPORT.md`）。
- 音声ターンテイキング（MaAI/VAP/DuplexCascade）は**テキスト吹き出しには直接適用しない**。micro-turn/制御トークン/再生済み grounding の概念のみ参考（`OSS_TECHNOLOGY_AUDIT.md`）。Irodori TTSは範囲外。

## 4. 検証タスク（Antigravity / Android担当へ）
1. `A71DialogueStateMachine` を研究モジュールとして追加し、`test_dialogue_state_machine.py` の8ケースと実DeepSeekリプレイ（`results/conversation_recovery.json`、A–R全行）をhost JVMで再現する。一致率100%を確認。
2. `A7CandidateRuntimeTest` をJUnit/instrumented testへ拡張: strict parser 920/920ベース+新M–R行、状態機械8ケース、画面変化/ユーザー割込み時の未表示破棄・表示済み保持・部分表示接頭辞記憶。
3. `T3ExpressionBridge` スモーク: 完全表示のみ表情同期、先読み破棄で表情不変、割込み処理≤100ms、通常発言間隔150–600msを**実機**で計測。
4. 実機（Motorola edge 40等）: レイテンシ、メモリ、発熱、電池、60fps回帰、PSD18表情回帰、SQLite記憶の削除・再起動、画面OCR/接地。証拠区分（固定台本/事前生成DeepSeekリプレイ/T3経由/直接API/エミュレータ/実機）をUI/ログに明示。
5. 直接DeepSeek APIの実接続は**別途承認まで禁止（0 calls/$0）**。T3/OpenCode Goを製品実行時の迂回APIとして使わない。

## 5. 制約・未解決
- mainマージ・公開リリース・APK公開・既定ON・PSD改修・Irodori TTS禁止。
- OpenCode Go/DeepSeek出力の学習利用は条件確認まで保留。A6人手データは権利確認まで保留。
- 実機E2E・PSD回帰・直接API速度/費用/キャッシュは **UNVERIFIED**。ルール評価・ホストCPU・host JVM・シミュレーションを実機/API実測として記載しない。
