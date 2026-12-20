# UX_QUALITY_REPORT — Phase 17 UX 最終調整・Android 15 実画面検証レポート（2026-12-20）

- **対象ブランチ:** `integration/unified-engawa-experience`
- **検証環境:** 自前専用 Android 15 エミュレーター（`EngawaUnifiedQA`, `1080×2400`, `emulator-5598`）
- **実行テスト:** `UxAfterCaptureAndRegressionDeviceTest` **`OK (1 test)`**（106.38 s、30 画面再撮影）、`ImmersiveVerandaUxTest`（JVM 15 件 PASS）、全回帰 `OK (81 tests)` 内でも成功。
- **通常設定項目の増減:** **0 件増加**（設定項目数を増やさず、既存 UI の視認性・操作性・同期品質のみを調整）。

---

## 1. Phase 17 で実施した UX 最終調整と Before/After 確認

既存の採用済み縁側デザイン方針（`21ebee4` の 4 時間帯テーマ・和紙配色・季節/雨演出・5 タブ構成・安全優先オンボーディング）を完全に維持したまま、独立 QA で指摘されていた実用上の細部 3 点を修正し、Android 15 エミュレーターで再撮影・目視比較しました。

| 対象領域 | 修正前（`21ebee4` 撮影画面） | Phase 17 修正内容 | Android 15 実画面目視確認 |
|---|---|---|---|
| **初回起動 Step 3 / Step 5（スクロール切れ・改行）** | Step 3 下部の「常駐キャラクターの大きさ」付近が画面端で途切れ、下に項目があることが分かりにくかった。Step 5 の吹き出しに「ますわ。」の孤立改行が発生。 | `OnboardingView.java`: `cardScroll` に常時表示スクロールバー（`setScrollbarFadingEnabled(false)`）＋上下フェードエッジ＋下部 `24dp` パディングを追加。Step 5 の案内文を自然な改行位置へ調整。 | `board_android15_ux_verification.png` 上段で確認：スクロールバーが視認でき、「記憶・ネタバレ防止・生活サポート（任意）」まで明確に到達可能。Step 5 吹き出しの孤立改行解消。 |
| **初回起動 Step 4（API 予算表示の明確化）** | 2 つの数値欄（`100` / `1000`）に「1日 / 1か月」の見出しラベルと円換算・月 60 時間目標の目安が不足していた。 | `OnboardingView.java`: 「1日の上限（セント）」「1か月の上限（セント）」の明示ラベル列を追加し、**「目安：月60時間の共同鑑賞で 500円/月 目標（100セント≒約150円・330セント≒約500円）」** を併記。 | `board_android15_ux_verification.png` 上段右で確認：日次・月次の単位と 500 円/月目標の換算が一目で理解できるレイアウト。 |
| **縁側吹き出しと表情の同期** | `Veranda` で驚き（`! びっくり`）やツッコミ（`! ちょっと！`）の吹き出し表示中も、キャラクター表情が通常の微笑みのまま変化しないケースがあった。 | `Veranda.java`: `bubbleExpressionOverride` と `bubbleEmotionFace(SpeechBubbleStyle.Emotion)` を追加し、`showPreviewBubble()` / `say()` / `hideBubble()` と `tick` ループで `SURPRISE` / `TSUKKOMI` / `JOY` / `INSIGHT` / `SAD` / `URGENT` の表情を自動同期（消去時に解除）。 | `board_android15_ux_verification.png` 中段右・下段左で確認：`SURPRISE` 吹き出しで驚き顔、`TSUKKOMI` 吹き出しでツッコミ/得意顔へ正しく同期。 |

---

## 2. 重点項目の Android 15 実画面確認まとめ

| 項目 | 検証結果（Android 15 `1080×2400` 実測） |
|---|---|
| **縁側背景とキャラクターの接地・一体感** | 縁側可視領域 **86.08%**（下部ドック 334 px）、キャラクター表示枠 734×734 px（面積比 **20.79%**）。足元の二重接地影（`VerandaScene`）により草履が木板へ自然に接地。 |
| **朝・昼・夕方・夜の環境演出** | 朝（`01`）・昼青空（`02`）・昼桜（`03`）・夕方（`04`）・夜（`05`）・雨（`06`）・春夏秋冬（`07`）すべて破綻なし。夜間ダークテーマの設定スイッチ文字コントラストも視認性良好。 |
| **吹き出しの形・色・位置・画面遮蔽対策** | オーバーレイ吹き出しは画面幅 **54% 上限**＋コンパクト行数＋タップ全文展開で、ゲーム・YouTube・X 閲覧時の字幕や主要操作を極力妨害しない設計（`MuseOverlay`＋`SpeechBubbleStyle`）。 |
| **API 予算表示（月 60 時間・500 円目標）** | オンボーディング Step 4 と設定の DeepSeek ダイアログ双方に日次/月次米セント表記＋円換算目安を明示。推定コスト（[API_BUDGET_REPORT.md](API_BUDGET_REPORT.md)）は 136–243 円/月（75% キャッシュ時 154 円/月、実請求は未計測）。 |
| **VerandaScene 実描画負荷（Android 15 ソフトウェア Canvas）** | `after_metrics.txt`: mean **53.073 ms**, p95 **60.852 ms**, max **75.971 ms**, PSS **131,316 kB**（ソフトウェア SwiftShader のフルスクリーン 1080×2400 再描画）。 |

---

## 3. 未検証項目（実機・人間評価）

- 物理 Motorola edge 40 での実 GPU 描画 FPS・電池・長時間視聴時の視認性・実ゲーム/YouTube/X/DRM/IME との実共存。
- OS フォントサイズ 200%・狭小画面実機・TalkBack 読み上げ順の包括監査。
- 人間評価者による主観的な読みやすさ・煩わしさ・親しみやすさ評価（0 名・未実施）。

### 証跡
- `engawa/quality/phase17/boards/board_android15_ux_verification.png`（Before/After 16 画面比較ボード・目視確認済み）
- `engawa/quality/phase17/raw_ux/ux_after/after_metrics.txt`（ローカル再撮影ログ）
