# Engawa Phase 15 UX: プライバシー・同意・削除回帰レポート

## 1. 最優先原則の遵守確認
本ブランチ（`feature/immersive-veranda-ux`）は Phase 15 プライバシー修正版（`a30a2b817def9eb6842e1ba6017395c5aeff7b8b`）を基点とし、Issue #5 の古い設計記録より最新のプライバシー修正（`PS-01`〜`PS-08`）を最優先維持した。

| 防御・契約項目 | 維持状態 | 検証結果 |
| --- | --- | --- |
| **PS-01 機密情報サニタイズ (`PrivacySanitizer`)** | 変更なし・完全維持 | 既存 `PrivacySanitizerTest` / `Phase15PrivacyIntegrationTest` 全通過 |
| **PS-02 永続削除マーカー (`deletion_state` v5) & 同期消去** | 変更なし・完全維持 | 既存 `StoreTest`（Android 15 4/4 PASS）+ JVM 全通過 |
| **PS-03 遅延書き込み世代フェンス (`clearEpoch` / `narrativeConsentEpoch`)** | 変更なし・完全維持 | 既存テスト全通過 + 吹き出し遅延表示にも `SpeechExpressionDirector.generation` フェンス追加 |
| **PS-04 `AppWipe` 段階分離 & `stopAll` 同期撤回** | 維持＋`veranda.onEmergencyStop()` 追加 | 停止時の遅延吹き出し・API 応答再表示を遮断 |
| **新規オンボーディングの同意分離 (Issue #5 §8.4)** | 新規実装（フェイルクローズ） | Step 1〜4 で `observe` / `audioContext` / `shareContext` / `deepseekImages` を絶対有効化しない。Step 5 でも `audioContext` は `observe` 必須、`deepseekImages` は `shareContext` 必須。スキップ・拒否時は全 OFF。 |
| **既存ユーザー保護・同意範囲非拡大** | 新規実装 | 既存設定/データ保持ユーザーはオンボーディング自動スキップ、既存設定値・同意範囲を一切変更しない |
| **API キー保護** | 既存 `Keys.save`（Android Keystore）再利用 | オンボーディング Step 4 でもパスワード入力マスク・`setSaveEnabled(false)`・Autofill 無効・ログ非出力・記憶非保存を維持 |
| **有料 API 呼出・外部通信** | 0 回 | 開発/テスト中すべてモック/端末内完結（接続テストもモック/オフライン時は外部通信 0 回） |
| **FLAG_SECURE 保護** | 維持 | `MainActivity`・`MuseOverlay`・履歴ダイアログの `FLAG_SECURE` を本番コードから外していない |

## 2. 回帰テスト実行結果
- **JVM 単体テスト**: 124 クラス / **660 テスト全通過**（Phase 15 既存 645 件＋新規 UX/同意分離テスト 15 件、失敗 0・エラー 0・スキップ 0）
- **Android 15 エミュレーター (`emulator-5584`)**:
  - `ConsentDeviceTest`: **PASS (1/1)**
  - `StoreTest`: **PASS (4/4)**
  - `Phase14DeviceTest`: **PASS (3/3)**
  - `ActivityTest`: **PASS (2/2)**
  - `OverlayTest`: **PASS (1/1)**
  - `UxAfterCaptureAndRegressionDeviceTest`: **PASS (1/1)**（観察拒否→`observe=false`, `shareContext=false` 確認含む）
