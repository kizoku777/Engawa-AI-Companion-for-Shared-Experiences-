# CONVERSATION_RECOVERY_REPORT — 中断復帰・表示整合の状態機械（Stage A7.1）

- 実装: `stage_a7_1/scripts/dialogue_state_machine.py`（10状態: GENERATING, GENERATED, QUEUED, DISPLAYING, DISPLAYED, PARTIALLY_DISPLAYED, CANCELLED, EXPIRED, WAITING_USER, INTERRUPTED）。
- 単体テスト: `test_dialogue_state_machine.py` **8/8 PASS**。実DeepSeek生成の最新ユニーク行 **1520 件**をイベントリプレイ（重複無視 41）。ホストCPUのみで、API/TTS/Android実機は未使用。
- リプレイ結果: **7946 ケース中 7946 成功 / 0 失敗（100.0%）**。

## 1. 保証と検証ケース
| case | tested | passed | failed | pass rate |
|---|---|---|---|---|
| full_display | 1060 | 1060 | 0 | 100.0% |
| screen_change_after_first | 1060 | 1060 | 0 | 100.0% |
| user_interrupt_partial | 1060 | 1060 | 0 | 100.0% |
| duo_single_speaker_cancel | 526 | 526 | 0 | 100.0% |
| waiting_user_priority | 1060 | 1060 | 0 | 100.0% |
| stale_late_result | 1060 | 1060 | 0 | 100.0% |
| ttl_expiry | 1060 | 1060 | 0 | 100.0% |
| waiting_question_ttl | 1060 | 1060 | 0 | 100.0% |

- **未表示非記憶**: 未表示（QUEUED/GENERATED等）の発言は `displayed_history` / `memory_committed` に入らない。表示前にキャンセルした場合も空のまま。
- **表示済み保持**: 画面変化・キャンセル・ユーザー割込みでDISPLAYEDは削除されない。
- **部分表示**: `update_partial(chars)` 後の `cancel_partial/interrupt_user` は**実際に表示された接頭辞のみ**を `displayed_history` に `partial=true` で確定し、隠れた末尾を記憶に入れない（同じ部分表示の二重登録なし）。
- **遅延結果無視**: 古いgeneration_id・キャンセル済みgeneration・古いworld_revisionの結果は `late_result=True` / `submit_generated=[]`。
- **2人モード片方キャンセル**: Bキャンセル後もAの未表示はQUEUEDのまま表示可能。singleモードはA以外を拒否。
- **ユーザー質問優先**: `ask_user(uid)` でWAITING_USERを立て、`display_next` はその質問だけを返す。他方の自発発言はブロック。応答/取消/TTL超過で待機解除。
- **TTL**: 未表示は既定8000ms超過でEXPIRED、表示済みは不変。
- **話題復帰**: `interrupt_user` は最後に実際に表示された文（部分表示時は表示済み接頭辞）を `interrupted_topic` に保存し、`should_resume_topic()` で参照可能。

## 2. 連続ターン・シミュレーションと性能
- 連続10ターン×2モード（3ターンごとに重要画面変化で未表示を破棄）: single turns=10 displayed=21 violations=0 / duo turns=10 displayed=28 violations=0。
- ホストPythonイベント処理時間（7946ケース）: P50 **0.0414 ms** / P95 **0.0945 ms** / mean 0.0479 ms。**Pythonホストのオーバーヘッドのみで、Android実機レイテンシではない**。
- 表示間隔の候補式は既存A7候補 `clamp(150, 600, 120+12*chars)` ms（`TURN_TAKING_REPORT.md`に実測分布のシミュレーション）。実機での表示・割込み≤100msは未検証。

## 3. 限界・未検証
- イベントは合成・決定論的（実ユーザー割込みログ・実TTS再生完了イベントではない）。実際の音声再生・TTS・画面フレームは未使用。
- 状態機械は研究用Python実装。Android移植（`A71DialogueStateMachine`）とinstrumented test・Motorola edge 40実機E2Eは未実施（`ANDROID_INTEGRATION_HANDOFF.md`）。
- 参照概念: LoopSpeechの「実際に再生・表示された分だけを履歴にする」考え方は独立実装の設計参考。LoopSpeechリポジトリはライセンスなし・コード未公開のため未使用（`OSS_TECHNOLOGY_AUDIT.md`）。
- 成果物: `stage_a7_1/results/conversation_recovery.json`, `stage_a7_1/scripts/dialogue_state_machine.py`, `test_dialogue_state_machine.py`

