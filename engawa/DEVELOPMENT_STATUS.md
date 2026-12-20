# Engawa 開発状況（2026-12-20）

[トップ](../README.md) · [技術](TECHNOLOGY.md) · [全ブランチ](REPOSITORY_INDEX.md) · [次の作業](ENGAWA_ROADMAP.md)

> **品質修復フェーズ**：Issue #21の全回帰5件を最優先に修正。新機能・UI・研究成果統合・公開は凍結中。[品質ゲート](../QUALITY_FREEZE.md)。

## 製品の基準と配布

| 区分 | 固定コミット・状態 |
| --- | --- |
| 開発版 | 0.6.0-dev / Phase 15 [a30a2b8](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/a30a2b817def9eb6842e1ba6017395c5aeff7b8b) |
| 先行統合 | Phase 14 [9b9745e](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/9b9745e96f0a9539ba8987e569b0092eb11f888f) |
| 旧公開版 | [v0.5.1-preview](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/releases/tag/v0.5.1-preview)（1bf2881、Phase 15 ではない） |
| 旧 main 文書の履歴 | [4a61653](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/4a61653882805e7526fa840fd94554c04d16cf7c) |
| 配布 | 開発APKはActions Artifact。安定リリース、継続署名鍵の登録・実機移行成功は未確認 |

## 検証の区別

| 対象 | 基点の報告結果 |
| --- | --- |
| JVM | 123クラス、645/645、失敗・エラー・スキップ0（Phase 14の623を維持＋22） |
| lint / build | 0 errors、40 warnings。debug/AndroidTest assemble・release Java compile 成功 |
| APK | debug 110,671,858 B、SHA256 `1df94a257639bcddae92eb374dc5d49ce152adf0e663fc19205e54373b961f3d`（基点のローカル成果。現行コミットの再生成物ではない） |
| 再現プローブ | 12/12プライバシー、25/25 fault probes、28/28評価テスト |
| エミュレーター | 専用 Android15 で kill/restart 回復1件・Phase14回帰3件成功。旧Phase14の24件は別基点 |
| 仮想時間 | 24h 17,280イベント・72h 51,840イベント、違反0の契約試験。実時間ではない |
| 実機 | Motorola edge 40 の30/60/120分、発熱・電池・FPS・PSS・音声・人間評価は未実施 |

根拠：[プライバシー](PRIVACY_HARDENING_REPORT.md)、[永続化](PERSISTENCE_RECOVERY_REPORT.md)、[回帰表](PRIVACY_REGRESSION_MATRIX.csv)、[再現手順](REPRODUCE_PRIVACY_FIX.md)、[Phase14統合](PHASE14_INTEGRATION_REPORT.md)。本整理では既存製品コードを変更せず、上記基点の報告と追加の GitHub CI を区別する。

## main統合後の CI（同日追記）

[run 50588679530](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50588679530)：debug APK（JVM/lint含む）、0.5.1からの移行ジョブ成功。継続署名ジョブは鍵未登録で署名APK生成なし。Android 15 全端末回帰 59 passed / 5 failed / 10 skipped。NarrativeTest 1件、Phase11MemoryStage2DeviceTest 1件、StoreTest 3件に失敗。原因は未確定で [Issue #21](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/21) に記録。製品コードは Phase15 基点と同一で、最新mainの全回帰は未達。0.6公開は保留。

## 重要事項

- PS-01/02/03：代表的なPII検出、削除マーカーの永続化と世代ガードで独立プローブの残存不具合を修正。PS-05/06ほかにも対処。ただし非JPローカル電話形式・曖昧な数字・画像等の取りこぼし、ユーザー入力の生保存/エクスポート、フラッシュの完全消去は保証しない。
- schema v5。将来の安定 work_key/source_ids、派生記憶・内輪ネタ・埋め込み・嗜好への削除伝播は [契約](PHASE15_MEMORY_DELETION_CONTRACT.md) の段階。schema v6 未実装。
- 既定 LEGACY、SHADOW は開発者設定（比較のみ）、DISTILLED 未解禁。研究候補のAPI削減率を現在の請求額に適用しない。
- Stage 8/9 CNN、HGB8、GameUI-Net、Stage12ユーモア候補、階層記憶モデル、Stage4連続メッシュ描画は非同梱/未統合。既存画面変化・OCR・ASR/音響で動く。
- RR-03：DeepSeekContextBridge は実送信未接続。既存 Ai のペルソナprefix、single-flight、予算予約・精算の経路を維持する。
- 月額試算は仮定・既存価格表での参考（Astra独立監査の1日3h/30日：LEGACY 166円、50%キャッシュ102円；Phase15候補144円/88円）。実料金、現在の単価・トークン・キャッシュ実測ではない。
- 継続署名、実機電力/熱、統合人間評価、ライセンス配布条件、ASR/OCRの多言語実データ検証が公開前の課題。

## 過去版と関連PR

過去の個別PRは当時の差分証拠であり、順に再マージすべき作業リストではない。最新の製品統合に含まれる変更と、まだ別の研究候補を混ぜないこと。古いPR・タグ・研究ブランチを履歴として保持し、[索引](REPOSITORY_INDEX.md)を入口にする。旧mainの詳細なPR依存表は [旧文書](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/4a61653882805e7526fa840fd94554c04d16cf7c/engawa/DEVELOPMENT_STATUS.md) に保存されている。
