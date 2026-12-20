# Engawa Phase 5 & 6: 吹き出し表現・会話の間・身体連携レポート

## 1. Phase 5: 11 感情対応吹き出しと可読性・全文保持
[`SpeechBubbleStyle.java`](app/src/main/java/dev/muse/plus/SpeechBubbleStyle.java) および [`SpeechBubbleView.java`](app/src/main/java/dev/muse/plus/SpeechBubbleView.java) を実装し、縁側（`Veranda`）とオーバーレイ（`MuseOverlay`）の双方へ適用した。

- **新規 LLM 呼出 0 回**: 既存の `Mood`・`OccAppraisal`・`Together.expression`・`bubbleStyle` から 11 感情（通常 / 喜び / 驚き / 悲しみ / 困惑 / 考察 / 呆れ / ツッコミ / 恥ずかしさ / 回想 / 急ぎ）へ分類。
- **色だけに頼らない設計**: 各非通常感情に微細なキュー記号ラベル（`♪ わくわく`, `! びっくり`, `✦ 考察`, `› ちょっと！`, `↻ 思い出`, `▲ お知らせ` 等）、左端アクセントバー、角丸・枠線幅、登場ビートおよび同期身体動作を組み合わせている。
- **過度な演出の排除**: 既存オーバーレイの 42〜75 ms/文字の長いタイピング演出を廃止し、100〜260 ms の穏やかなフェード＋微移動へ置換（アニメーション軽減設定時は 0 ms 即時表示）。点滅や過度な拡大縮小は行わない。
- **読了時間最適化と無断欠落ゼロ**:
  - `readingDurationMs` により短文は 4.2〜6.5 秒で自然に閉じ、長文は文字数に応じて最大 26 秒まで延長。展開中は自動消去を一時停止。
  - 76 文字超または 4 行以上の長文ではインラインの**「全文を読む / たたむ」**ボタンおよび**「履歴」「×（閉じる）」**を表示し、生成内容を無断で改変・切り捨てない（改善前 `before_06_veranda_bubble.png` の 4 行無言省略を `after_09_bubble_insight_collapsed.png` / `expanded.png` で完全解消）。
- **全組み合わせコントラスト検証**: 11 感情 × 5 時間帯テーマ = **55 通りすべて**で WCAG 2.1 AA（≥ 4.5:1）を単体テストで検証済み。

## 2. Phase 6: 会話の間（ビート）と身体表現の独立制御
[`SpeechExpressionDirector.java`](app/src/main/java/dev/muse/plus/SpeechExpressionDirector.java) により、身体反応と吹き出し表示を独立したタイムラインで管理する。

| シナリオ | 身体即時反応 (t=0 ms) | 続行身体動作 | 吹き出し遅延 | 余韻 |
| --- | --- | --- | --- | --- |
| A. ゲームでの失敗 (`GAME_FAIL`) | `surprise` | `head_shake` (180 ms) | 240 ms（ツッコミ） | 900 ms (`happy`) |
| B. ゲームでの勝利 (`GAME_WIN`) | `win` | `laugh` (220 ms) | 90 ms（祝福） | 1200 ms (`happy`) |
| C. アニメでの伏線 (`ANIME_INSIGHT`) | `curious_lean` | `interesting` (200 ms) | 300 ms（考察） | 1100 ms (`idle`) |
| D. 感動的な場面 (`EMOTIONAL_SCENE`) | `moved` | `emotional_silence` (240 ms) | 280 ms（共感） | 1500 ms (`relaxed`) |
| E. 勉強中 (`STUDY_QUIET`) | `read` | `nod` (260 ms) | 220 ms（必要時のみ） | 600 ms (`relaxed`) |

### 安全制御と Animation V2 接続境界
- **緊急停止・割込みフェンス**: `onEmergencyStop()` および `onUserSpeaking(true)` で世代番号 `generation` を即時インクリメント。停止後に遅延到着した吹き出しや API 応答は `canDeliver` で確実に棄却され再表示されない。
- **口形競合防止**: `EmbodiedUxCue.lipsyncProtected` により音声出力中の口形優先を明示。
- **Animation V2 接続境界**: 不変 DTO `SpeechExpressionDirector.EmbodiedUxCue`（`generation`, `scenario`, `emotion`, `immediateBodyClip`, `followUpBodyClip`, `followUpBodyDelayMs`, `bubbleLeadDelayMs`, `afterglowMs`, `lipsyncProtected`, `afterglowExpression`）を定義。別担当の `feature/character-animation-engine-v2`（`CharacterAnimationPhase14Adapter`）自体は一切改修せず、将来の接続点のみ cleanly 定義した。
