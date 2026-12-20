# Engawa Phase 2: 時間帯とUI配色の統一レポート

## 1. Issue #5 §8.2 採用パレットの完全準拠
[`TimeTheme.java`](app/src/main/java/dev/muse/plus/TimeTheme.java) に Issue #5 §8.2 の 5 パレットをそのまま実装し、[`Ui.java`](app/src/main/java/dev/muse/plus/Ui.java)・[`UsageChart.java`](app/src/main/java/dev/muse/plus/UsageChart.java)・[`Composer.java`](app/src/main/java/dev/muse/plus/Composer.java)・[`ChatPanel.java`](app/src/main/java/dev/muse/plus/ChatPanel.java)・[`MainActivity.java`](app/src/main/java/dev/muse/plus/MainActivity.java)・[`Veranda.java`](app/src/main/java/dev/muse/plus/Veranda.java)・[`MuseOverlay.java`](app/src/main/java/dev/muse/plus/MuseOverlay.java) の全 5 タブとオーバーレイへ統一適用した。

| 現地時間帯 | テーマ名 | 背景 | カード | アクセント | 補助色 | 文字 | 装飾色 | 夜間ダーク |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 06:00–10:00 | 若葉と生成り | `#F4F0E7` | `#FFFDF7` | `#829B7C` | `#DCE5D7` | `#414B3E` | `#B49A7C` | いいえ |
| 10:00–16:00 (昼1) | 空色と白雲 | `#ECF3F7` | `#FBFDFF` | `#7C9FB5` | `#D8E8F0` | `#3D5466` | `#C0C9D7` | いいえ |
| 10:00–16:00 (昼2) | 桜と白磁 | `#FAF1F0` | `#FFFBF9` | `#BB8993` | `#EFDDE0` | `#654D55` | `#D9C3AF` | いいえ |
| 16:00–19:00 | 蜂蜜と木漏れ日 | `#F5EADC` | `#FFFAEF` | `#B48D58` | `#EBD8B9` | `#624C35` | `#B79B84` | いいえ |
| 19:00–翌06:00 | 月夜と藤色 | `#222532` | `#303442` | `#AD9FCB` | `#414052` | `#E6E1EF` | `#6E6887` | **はい** |

## 2. 昼 2 テーマの日替わり 50/50 選択と安定保持
- `TimeTheme.daySlotForDate(LocalDate)` は現地暦日 `epochDay` の SplitMix64 ミキシングで `DAY_SKY` / `DAY_SAKURA` を等確率選択（400 日連続検証で両者とも約 50% を自動検証済み）。
- `TimeTheme.stableDaySlot(date, prefs)` が `(uxDayThemeDate, uxDayThemeVariant)` を保存するため、同じ現地日付内では**再起動・タブ移動・アプリ復帰のいずれも再抽選しない**。

## 3. 時刻・日付・タイムゾーン変更と状態保持
- `MainActivity` の `onResume`〜`onPause` 間で `ACTION_TIME_TICK` / `ACTION_TIME_CHANGED` / `ACTION_TIMEZONE_CHANGED` / `ACTION_DATE_CHANGED` を受信し、`syncTimeTheme(false)` を実行。
- 縁側画面では `veranda.refreshTheme()` により背景・吹き出し・入力欄・ヒント・観察状態ピル・下部 5 タブを**ビュー再生成なしで直接更新**するため、入力途中の文章や会話状態・スクロール位置を失わない。
- `applySystemBarAppearance(night)` により夜間はライトアイコン、昼間はダークアイコンへシステムバーを同期し、下部ナビバー領域の白帯も解消した。

## 4. コントラスト・夜間眩しさ検証（JVM 自動検証）
- 全 5 テーマ × 8 組の色ペア（`text/bg`, `text/card`, `muted/card`, `accentInk/card`, `accentInk/accentSoft`, `accentOnFill/accent`, `danger/card`, `danger/dangerSoft`）すべてで **WCAG 2.1 AA（≥ 4.5:1）** を単体テストで強制検証済み。
- 夜テーマの相対輝度は背景 `< 0.05`、カード `< 0.06` に抑え、改善前（`before_04_veranda_night.png`, `before_11_settings_tab.png`）の夜間眩しさを解消した（`after_05_night_veranda.png`, `after_05b〜05e_night_*.png` にて実描画確認済み）。
- Android 15 目視検査で発見した夜間ダークモードの `Switch` / `CheckBox` / プロフィールカード静的色残存を修正し、再撮影にて完全解消を確認。
