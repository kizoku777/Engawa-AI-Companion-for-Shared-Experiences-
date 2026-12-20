# Engawa

**日本語** | [English](README.en.md)

**AI Companion for Shared Experiences**

ゲームで逆転した瞬間、一緒に喜ぶ。物語が進んだときに、以前の予想を思い出す。勉強中は静かに寄り添う。

Engawa（縁側）は、スマートフォンで毎日の体験を共有する Android 向け AI コンパニオンです。質問への返答だけでなく、状況に合わせて会話・表情・身振り・静観を選ぶことを目指しています。
**0.6.0-dev · Android 14+ · 2026-12-21**  
[PR #29](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/29) を [main `3a5ba66`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/3a5ba662379c3416055045b61f1ace25aedaa0bc) に統合しました。公開版は引き続き **v0.5.1-preview** です。0.6 の公開は[凍結中](QUALITY_FREEZE.md)です。

## 今できることと検証中の機能

| 領域 | main の状態 |
|---|---|
| 画面と再生音 | 許可された画面の文字・字幕・画面変化を観察。再生音の取得可否と発話区間を Stage 11 の音響判定に反映 |
| 共有記憶 | SQLite v6 に保存先を統一。BM25 検索、出典の追跡、元の記憶から派生したデータの削除に対応 |
| 会話と身体反応 | AutonomyHost で発話・無言の反応・静観を調停。既定は LEGACY。振り返り、人格変化、内輪ネタなどの実験機能はデバッグ限定・既定 OFF |
| 見た目 | 53 動作に加え、交換式キャラクターパック、Canvas 描画、縁側、初回案内の変更を統合。実機での見え方は評価待ち |
| DeepSeek | 送信前に費用を予約し、応答後に精算。既定月額上限は 3.03 USD（165 円/USD 換算で約 500 円）。実請求との照合は未実施 |

## 次の目標

[PR #30](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/30) の画面理解は main 未統合です。[第一段階の目標](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/26)は YouTube・X・Web の内容理解を**各分野で 90% 以上**にすることです。実機と人手による評価は残っています。

## 検証結果

PR #29 の JVM テストは 805 件成功。Android 15 エミュレーターは 93 件成功・失敗 0 件・既存の任意試験 21 件スキップ。lint はエラー 0 件・警告 51 件です。

[統合報告](engawa/CORE_PRODUCT_INTEGRATION_REPORT.md) · [実行経路](engawa/ACTIVE_EXECUTION_PATHS.md) · [予算](engawa/API_BUDGET_REPORT.md) · [統合後の CI](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50651939410)

## 試す・開発する

- [公開プレビュー v0.5.1-preview](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/releases/tag/v0.5.1-preview)：**旧版**。Phase 15 の修正は含まれません。最新開発版と混同しないでください。
- [GitHub Actions](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions)：開発版のビルド結果と期間限定 Artifact。公開 Release とは別です。
- [Android 導入・開発ガイド](engawa/README.md) · [署名と移行](engawa/SIGNING.md)
- JDK 21、Android SDK 35、Gradle Wrapper 8.10.2（Java ソース互換17）。
- 旧APKと署名が異なる場合、上書きできません。アンインストール前にバックアップと復元範囲を確認してください。

## 研究・開発資料

| 資料 | 内容 |
| --- | --- |
| [技術ガイド](engawa/TECHNOLOGY.md) | 認識・記憶・発話・描画・安全性・API |
| [リポジトリ索引](engawa/REPOSITORY_INDEX.md) | ブランチと固定コミット、採用・保留・不採用 |
| [開発状況](engawa/DEVELOPMENT_STATUS.md) | 現在の基点、検証、残る不具合、費用 |
| [ロードマップ](engawa/ENGAWA_ROADMAP.md) | 次に統合する領域、UX・素材交換方針 |
| [更新記録](engawa/PROGRESS.md) | Phaseごとの履歴 |
| [Phase 15.1 品質回復レポート](engawa/PHASE15_1_QUALITY_RECOVERY_REPORT.md) | Issue #21 の原因・修正・検証証跡・残るゲート |
| [Phase 15.1 再現手順](engawa/REPRODUCE_PHASE15_1.md) / [失敗事例](engawa/FAILURE_CASES_PHASE15_1.json) / [回復マトリクス](engawa/QUALITY_RECOVERY_MATRIX.csv) | 専用エミュレーター検証の再現と証跡 |
| [実機評価チェックリスト](engawa/PHASE15_1_REAL_DEVICE_CHECKLIST.md) | Motorola edge 40 向け・未実施 |
| [リポジトリ整理記録](REPOSITORY_MAINTENANCE.md) | main統合、PR・Release整理、CI |
| [権利・配布](RIGHTS_AND_DISTRIBUTION.md) / [素材条件](ASSET_LICENSE.md) | コードとキャラクター素材の条件を分離 |

## 安全性・権利

画面・音声・クラウド送信はそれぞれ許可された範囲に限定します。保存する情報の管理、停止、削除を用意していますが、機密情報検出は完全ではありません。ユーザーが入力した保存データとエクスポートは生の情報を含み得ます。利用者は対象アプリ、送信範囲、API 予算を確認してください。

東北イタコ © 株式会社 SSS LLC。非公式の非商用・無料二次創作です。コードのライセンスはキャラクター素材の再利用許諾ではありません。VOICEVOX等の将来候補、モデル、データ、名称についても採用・配布前に個別条件を確認します。
