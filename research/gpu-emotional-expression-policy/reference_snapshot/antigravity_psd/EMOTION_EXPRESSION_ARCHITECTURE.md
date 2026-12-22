# 感情・認知システムとPSD立ち絵の統合アーキテクチャ（Phase B）

## 1. 設計原則

1. **既存アニメーション・描画の不変性**: `PsdTachieDrawable.java` / `PsdLayerPack.java` / `itako_layer_mapping.json` / `WebpMascot.java` には変更を加えず、**入力側アダプター（表情・タイミング選択知性）**のみを接続する。
2. **キャラクター非依存**: 意味ロール（18種、`PSD_EXPRESSION_MAPPING.json`）を介して各PSDキャラパックのプリセットキーへ解決する。別PSDキャラへはJSON差し替えのみで移行可能。
3. **追加API呼び出しゼロ**: 全判定は既存のJava信号（`Appraisal`, `OccAppraisal`, `EmotionContinuity`, `Mood`, `AutonomyEmotion`, `TruthMaintenanceLayer`, `AdaptiveProfile`, `JapaneseHumor`, `EmbodiedBody`, `BodyEvidenceGate`）と軽量な決定的ルールのみで行う。
4. **不確実時の棄権（Fail-Closed）**: 根拠不足・矛盾・認識訂正中は無理に強い感情を選ばず、静観（`normal_close`）または落ち着いた会話（`normal2_open`）へ戻す。
5. **既定OFF・段階導入**: `psdEmotionIntegration` フラグ（既定 `false`）で完全にオプトイン管理する。

## 2. 4段入力パイプライン

```mermaid
flowchart LR
  S["既存感情・認知信号\n(Appraisal / OCC / Mood /\nContinuity / Truth / Memory / Humor)"] --> C["1. Signal Collector"]
  C --> A["2. Emotion & Context Arbiter\n(強度・競合・機嫌・人格・共同記憶)"]
  A --> G["3. Speech-Gesture Consistency Guard\n(否定・引用・第三者・冗談/本気・共感保護)"]
  G --> T["4. Temporal Expression Controller\n(2段階オンセット・保持・余韻・重複抑止)"]
  T --> P["既存 PsdTachieDrawable\n(無改変・60fps足元ピボット描画)"]
```

### Stage 1: Signal Collector
- `Appraisal.Feeling`（イベント名・強度・対象entityId・理由）
- `OccAppraisal.Reading`（dominant・17感情分布・valence/arousal・confidence・payoff/hit/miss/correction）
- `EmotionContinuity.Snapshot`（10次元連続値・afterglow）
- `Mood`（長期機嫌 valence/arousal・疲労/眠気）
- `AutonomyEmotion.DriveState`（userValence・userDistress）
- `TruthMaintenanceLayer`（`confidence`, `contested`, 訂正状態）
- `AdaptiveProfile` / 人格表現幅（`persona_expressiveness`）
- `NarrativeMemory`（共同体験の好悪 `shared_history_valence`）
- 発話コンテキスト（`utterance`, `utterance_intent`, `humor_mode`, `activity`, `topic_changed`, `evidence_id`）

### Stage 2: Emotion & Context Arbiter
- **競合解消**: 単一文字列 `mood.expression()` に頼らず、主感情と副感情の `intensity × confidence` を比較。
  - `user_distress == true` の場合は最優先で共感ロール（`calm_empathy` / `calm_talk`）へ寄せる。
  - `contested == true` または `confidence < 0.45` の場合は強感情を抑え、`neutral_idle` / `calm_talk`（棄権）を返す。
- **強度階層**: `low (<0.35)` / `mid (0.35..0.72)` / `high (>=0.72)` に応じて表情を段階選択する（例: `joy` は `smile_small` ↔ `big_smile`、`surprise` は `question` ↔ `surprise` ↔ `shock_scream`）。
- **長期機嫌・共同記憶・人格の反映**:
  - 共同体験が肯定的かつ高表現人格（`persona_expressiveness >= 1.1`）なら `mid→high` の閾値を緩やかに下げる。
  - 疲労/眠気高・長期ネガティブ機嫌・控えめ人格（`<= 0.75`）ならピーク表現を1段穏やかに抑える。
- **発話を伴わない反応**: `utterance == ""` の場合、勉強・読書中は `calm_empathy`（静観）へ制限し、それ以外は低〜中強度の自然な非言語反応のみ許可する。

### Stage 3: Speech-Gesture Consistency Guard（Phase C）
詳細は [SPEECH_GESTURE_CONSISTENCY_REPORT.md](SPEECH_GESTURE_CONSISTENCY_REPORT.md)。

### Stage 4: Temporal Expression Controller（Phase D）
- `BodyEvidenceGate` と同等の `evidence_id` 重複抑止（30s TTL / 64件）。
- `topic_changed == true` で前話題の余韻・強表情を即座にリセット。
- 同一強表情の連続 `>= 3` 回時は `normal_open` / `normal_close` / `normal2_open` へ軽く逃がしてマンネリを防止。
- 2段階オンセット・保持・余韻・平常復帰の8段階タイムラインを管理。詳細は [TEMPORAL_EXPRESSION_REPORT.md](TEMPORAL_EXPRESSION_REPORT.md)。

## 3. 安全フォールバック表

| 状況 | 既存18種での安全選択（無言） | 安全選択（発話中） | 絶対に出さない表現 |
|---|---|---|---|
| 深い悲しみ・喪失・慰め | `normal2_close` | `normal2_open` | `smile_small`, `big_smile`, `wink_giggle`, `smug_cat` |
| 勉強・読書中の静観 | `normal_close` / `normal2_close` | `normal2_open` | `big_smile`, `shock_scream`, `angry_shout`, `wink_giggle` |
| 根拠不足・矛盾・認識訂正 | `normal_close` | `normal2_open` | `angry_shout`, `shock_scream`, `big_smile`, `wink_giggle` |
| 第三者感情の客観説明 | `normal_close` | `normal_open` | 強感情ピーク（`angry_shout`, `shock_scream`, `big_smile`） |
| 冗談・ツッコミの「怒り」 | `jito_tsukkomi` / `smug_cat` | `jito_tsukkomi` / `smug_cat` | 本気怒り `angry_shout`・パニック `sweat_panic` |
