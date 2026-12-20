# Engawa Phase 1: 縁側の背景・環境演出レポート

## 1. 採用方針（Issue #5 §2 / §10 継承）
- **一つの家・同じ庭・同じ構図の維持**: 既存の構図固定 5 枚 WebP（`assets/veranda/veranda_{morning,day,evening,night,rain}.webp`、各 756×1344）を再利用し、新規第三者素材・動画ファイルは追加していない。時間帯による別空間への移動演出は不採用。
- **端末内完結**: 実天候 API・位置情報・背景演出用の有料 API 呼出はすべて **0 回**。

## 2. 実装モジュールと環境モデル
- [`VerandaEnvironment.java`](app/src/main/java/dev/muse/plus/VerandaEnvironment.java)（純 Java / JVM 単体テスト完備）
  - **時刻連動**: 朝 `06:00–10:00` / 昼 `10:00–16:00` / 夕 `16:00–19:00` / 夜 `19:00–06:00`（`VerandaScene.computeBlend` 互換維持＋ライブ切替時約 3.0 秒の穏やかなクロスフェード）。
  - **4 季節演出**（現地暦月ベース、地域差のある積雪等を保証せず穏やかな空気感で表現）:
    - 春（3–5月）: 新緑の空気感・桜の花びら・柔らかな木漏れ日
    - 夏（6–8月）: 濃い緑の色調・夏の雲・高い太陽角度と木漏れ日・夜の蛍増加
    - 秋（9–11月）: 紅葉の色調・舞う落ち葉（もみじ/いちょう調）・傾いた金色の日差し
    - 冬（12–2月）: 澄んだ冷涼な空と空気のきらめき・湯気の視認性上昇・星と月（蛍なし）
  - **アプリ内天候・風**: `CLEAR` / `BREEZY` / `CLOUDY` / `RAIN` / `AFTER_RAIN` を現地日付×3時間ブロック（0..7）の決定論ハッシュで選択。**会話・タブ切替・アプリ復帰で再抽選しない**。雨の次ブロックでは自然に「雨上がり」へ移行する。手動トグル `verandaRain` による雨固定も維持。
- [`VerandaScene.java`](app/src/main/java/dev/muse/plus/VerandaScene.java)
  - 静止画＋少数の軽量 2D Canvas レイヤー合成: 流れる雲、季節角度の日差し / 夜の月と星、縁側端の草木の風揺れ、湯気（季節/時間帯連動）、池の波紋、風鈴の光と揺れ、雨粒＋**軒下の水滴**、雨上がりのしずく。
  - **軽量描画・省電力連携**: 通常 20 fps（50 ms）、`RuntimeBudget.Tier.LIGHT` 15 fps（66 ms）、`MODERATE` 8 fps（120 ms）、`SEVERE`/省電力 3 fps（333 ms）、アニメーション軽減設定時は静止同期（0 ms）。非表示・画面消灯・停止時はタイマーを即時停止し、復帰時に現在時刻と環境へ再同期。キャラクター描画周期（`Veranda.tick`）とは完全独立。

## 3. 検証結果
- `VerandaSceneTest`（既存 3 件）＋ `ImmersiveVerandaUxTest`（4 季節・3 時間ブロック安定性・`RuntimeBudget`/省電力/アニメーション軽減テスト）全通過。
- Android 15 エミュレーター（`emulator-5584`, 1080×2400 / 420dpi）にて朝・昼空・昼桜・夕・夜・雨・春夏秋冬の計 10 画面を実描画確認（`AFTER_SCREENSHOTS/after_01〜07_*.png`）。
- 残課題: 実機 Motorola edge 40（ハードウェア GPU Canvas）での実 FPS・電池消費・30 分連続表示の発熱測定は未実施（`PERFORMANCE_REPORT.md` 参照）。
