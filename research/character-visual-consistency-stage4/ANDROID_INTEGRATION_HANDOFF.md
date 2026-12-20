# Phase 10: Android 統合ハンドオフ仕様 (`ANDROID_INTEGRATION_HANDOFF.md`)

本仕様は、Stage 4 研究ブランチ `research/character-visual-consistency-stage4` で実証した改善アルゴリズム（Method G: 接地メッシュ＋真の狐耳関節＋jerk制約スプリング＋原画保持顔合成）を、**Phase 15 で Android 製品本体（Motorola edge 40 想定）へ安全に接続するための設計図**である。本研究ブランチ内では `engawa/` 本体コードを一切変更していない。

---

## 1. 接続先モジュール一覧（10 コンポーネント）

| 既存クラス（Phase 14 / V2） | 役割 | Stage 4 改善版との接続方法 | 競合・注意点 |
|---|---|---|---|
| `EmbodiedBody` | 53 動作の調停・HYBRID（余韻・複合系列） | `CharacterAnimationPhase14Adapter` 経由で `actionId` と `afterglow` を受信。正面安全 41 定義は Stage 4 連続リグ、遮蔽/横顔/画面端 13 定義は `PASSTHROUGH_ORIGINAL` で従来 `WebpMascot` 描画へフォールバック | 53 動作 ID は 1 件も削除・改名しない |
| `EmbodiedReactionScheduler` | 反応頻度・クールダウン調停 | `SILENT_EMBODIED` 過多防止の提示前スロットル（20s 間隔 / 同一ヒント 60s ロック）出力をそのまま受領 | 同一動作連続発火時でも Stage 4 の微細 variation で機械的反復を抑止 |
| `SpontaneousEmbodiedBridge` | 蒸留発話ゲート `EmbodiedHint` 変換 | `ATTENTIVE_TENSE` / `NOD_LISTENING` / `QUIET_EMPATHY` / `SURPRISE_GLANCE` を Stage 4 の耳・視線・眉・首かしげチャネルへ直接供給 | 発話なしの無言気配が耳・視線・呼吸で明確に伝わる |
| `EmotionDynamics` (`dev.engawa.anim`) | 6 段階感情時間モデル（20 シナリオ） | `CharacterRigState` 側のスプリングを Stage 4 の **加速度・jerk 制約付き臨界減衰スプリング (`ConstrainedSpring`)** へ置換 | `emotionPower` の 1.0 超を `softClampPower` で圧縮し目・口はみ出しを防止 |
| `CharacterAnimationPhase14Adapter` | 既存モジュールと描画リグの独立アダプタ | 既存公開 API は維持し、内部リグを Stage 4 仕様へアップグレード | **通常ユーザー設定は不増**。既存 `CharacterAnimationFlags`（debug 限定・release は常に `LEGACY`）を踏襲 |
| `OccAppraisal` | OCC 数値感情評価 | `OccAppraisal.Reading` の数値を変更せず `triggerEmotionFromOcc` へ入力 | 既存テスト契約を 100% 維持 |
| `Voice` / `ItakoVoice` | 発話口パク（`talk_small` / `talk_large`） | `mouthOpenEffective = max(rawH, speech * 9.5)` の口パク保護を最優先レイヤーに保持 | 緊急割込み・感情切替中でも発話口欠落 **0 件** を維持 |
| `RuntimeBudget` | 端末発熱・節電・休止制御 | `LOW_POWER` 時は狐耳メッシュ更新を 1/2 間引き（30fps 相当）・二次揺れ 0.55 倍、`PAUSED`/`STOPPED` 時は時刻凍結 | `Stage4AndroidPerfBench` で `lowPower` 時の CPU 時間 −45%（1.47µs）を確認済み |
| `MuseOverlay` | 常駐オーバーレイサービス | `CharacterAnimationFlags.mode(store) == V2`（Phase 15 では Stage 4 相当）時のみ `AndroidCanvasAdapter` 経由で `EngawaCharacterRenderer` を呼出 | OFF 時（既定）は 100% 既存の `WebpMascot` 描画経路へ即ロールバック |
| `WebpMascot` | 既存 WebP ビットマップ描画 | `PASSTHROUGH_ORIGINAL` ポーズ（茶器・本・手遮蔽・横顔・画面端）の正本描画器として継続利用 | 既存ビットマップのアルファ・デフリンジは初期化時にメモリキャッシュ上で非破壊適用（元 WebP は無改変） |

---

## 2. Android `Canvas` への移植設計（追加ライブラリ 0 bytes）

1. **`CanvasAdapter` 拡張メソッド（2 メソッド追加のみ）**:
   - `void drawBitmapMesh(String assetKey, int meshW, int meshH, float[] verts)` → `android.graphics.Canvas.drawBitmapMesh(bitmap, meshW, meshH, verts, 0, null, 0, paint)` に 1 対 1 対応（OS 標準・ハードウェアアクセラレーション対応）。
   - `void drawPartBitmap(String partKey)` → 起動時に `idle.webp` から 1 回だけ生成するオフスクリーン `Bitmap` パーツキャッシュ（`torso`, `headNoEars`, `leftEar`, `rightEar` の 4 枚＝合計約 4 MiB ARGB_8888、または実効矩形クロップで約 1.4 MiB）を描画。
2. **ゼロ GC アロケーション設計**:
   - `torsoVerts`（50 floats）、`earLVerts`（18 floats）、`earRVerts`（18 floats）、`Path` / `Paint` / `LinearGradient` はすべてレンダラー初期化時に事前確保して毎フレーム再利用（`Stage4AndroidPerfBench` で 2 時間・432,000 フレーム走行時の GC 発生 1 回を確認済み）。
3. **既存ファイルとの競合箇所**:
   - `engawa/app/src/main/java/dev/engawa/anim/CharacterRigState.java`（制約付きスプリング導入・`softClampPower`）
   - `engawa/app/src/main/java/dev/engawa/anim/CanvasAdapter.java`（`drawBitmapMesh` 追加）
   - `engawa/app/src/main/java/dev/engawa/anim/EngawaCharacterRenderer.java`（接地 4×4 胴体メッシュ・真の狐耳 `(242,134)/(354,132)`・単一前髪・テーパーまつげ実装）
   - `engawa/app/src/main/java/dev/muse/plus/MuseOverlay.java`（フラグ分岐配線のみ最小差分）

---

## 3. Phase 15 統合時の必須テスト・ロールバック基準

- **JVM テスト**: 既存 664 テスト全通過＋53×53 遷移 jerk 回帰（`highJerk(>45,000) == 0`）＋メッシュ反転 0 件＋口パク保護 0 欠落。
- **実機テスト（Motorola edge 40 必須）**: 30 分および 2 時間連続常駐で、実フレーム時間 p95 < 8ms（60fps）/ < 16ms（30fps）、PSS 増加 < 15 MB、サーマルスロットリングなし、人間ブラインド A/B（`HUMAN_AB_EVALUATION.html`）で V2 以上の評点を確認。
- **即時ロールバック**: `CharacterAnimationFlags.PREF_V2` を `false` に戻すだけで 100% 現行 `WebpMascot` へ復帰。release ビルドは Phase 15 実機合格まで `LEGACY` 強制（fail-closed）。
