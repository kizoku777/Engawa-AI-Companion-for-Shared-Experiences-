# Engawa 開発状況（2026-12-29 JST）

## v0.7.0-preview

[PR #44](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/44) で統合済みの認知・身体表現、Phase 16〜19、マルチキャラ対話の呼び出し口、チャットの逐次読み上げを既定で有効化しました。利用者が保存した OFF、プライバシー設定と予算制御は維持します。通常チャットは1人で応答します。立ち絵の感情連携には利用者が選んだ PSD パックが必要です。

versionCode 7 の公開用 APK はリリース構成でビルドし、[継続署名](SIGNING.md) を使います。旧公開版の一時鍵からの上書きはできません。下記には以前の版の検証記録も含みます。

**2026-12-25 JST：Phase 19・実機 UX・ハイブリッド 2.5D リグ・画面処理コスト最適化（Phase 1・2）を `main` 統合済み**（製品統合基点 [`38c044b`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/38c044baf6055791f667dd92d2d71b284ea43e3b)、公開プレビュー `v0.6.0-preview` / `v0.5.1-preview`）。文章生成・感情制御はほぼ完成に近いと判断されているため変更せず、API 使用量の約 85% を占める画面処理を重点最適化しています。詳細は [**画面処理 API コスト最適化 実装・引き継ぎガイド**](VISION_COST_OPTIMIZATION.md) を参照してください。

## 2026-12-25 の `main` 統合

| コミット | 内容 | 状況 |
| --- | --- | --- |
| `d02b7b56` | PR #38 を保持したうえで UX（ダブルタップ即時コメント・ターボモード・画面話題優先・長文吹き出しスクロール）・ハイブリッド 2.5D リグ（`itako_hybrid_rig`）・端末内限定 PSD/ZIP 立ち絵読込を統合 | 統合済み |
| `36de4dbe` | 画面処理最適化 Phase 1（OCR/VLM 解像度分離＋パッチ整合 WebP Q75、`VisionEscalationFilter`、`SceneMemo` / `SceneMemoCache`、`VisionPerceptionClient`、`OverlayTest` 修復） | [CI #51748447125](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/51748447125) 全 4 ジョブ成功 |
| 最新統合 | 画面処理最適化 Phase 2（v3 既定パス `AutonomyHost` 接続、`ScreenTextCompressor` による Text-First＋差分圧縮、API タブの節約実績・キャッシュ率 `<80%` 警告、[引き継ぎガイド](VISION_COST_OPTIMIZATION.md)） | ローカル全検証・CI 確認対象 |

## 2026-12-22 の変更と開発中の機能

| 対象 | 現時点 | 残る確認 |
| --- | --- | --- |
| [Draft PR #36](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/36) | 電話番号のマスキング、直近5秒〜5分の画面情報、同じ作品の記憶を優先する検索を改善。候補版のAndroid CIは109成功・21スキップ | レビューと統合判断 |
| [二人の掛け合い](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/e9a630e2dcc29c90dbf317ae4f5e82f0d936f90f/research/multi-character-dialogue/stage_a3/GAME_COMMENTARY_REPORT.md) | 雑談と自作ゲームによる実時間デモを完走 | 応答待ち、割り込み、自然さ、実API費用 |
| [PSD立ち絵](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/49dce4b527f0059b156884417437238e22b1758c/research/psd-emotional-expression-integration/EMULATOR_VERIFICATION_REPORT.md) | 端末内取り込み・感情連携を研究ブランチで試作。Android 15で起動確認 | 素材選択から表示までの実機確認、会話との一致 |

製品コードの一部は PR #39 で統合しました。[研究結果と評価の限界](../research/README.md)を参照。

## 統合済み
- #22/#24：品質・プライバシー・認知基盤。
- #29：SQLite v6 の単一正本、人格・反省・ユーモア、身体・素材パック・UX、実行経路と予算の P0 修復。
- #33：Phase 19 の X/YouTube/Web 内容理解、同意付き保存・日記出典削除・tombstone 回復・コンテキスト上限の修復。

## 検証
- [PR #33 CI](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50695173604)：debug-apk / android-tests / upgrade-from-051 成功、Android 106 passed / 0 failed / 21 既存条件付き skip。
- [main 統合 CI](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50729300988)：最新ジョブ状態は Actions で確認。
- 固定代理評価：X 94.29%、YouTube 94.24%、Web 95.71%。根拠・棄権・要点の詳細は [受入報告](SCREEN_UNDERSTANDING_ACCEPTANCE.md)。
- 予算ガードは500円/月、保守為替165円/USD。実請求・実機・人間評価は未実施。

## 第一段階の残作業
1. Motorola edge 40 で各分野100以上の実場面、回答不能30以上を固定、評価者採点で毎分野90%以上を確認（[#26](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/26)）。
2. 30/60/120分の実機稼働、画面/再生音/描画/電池/発熱/停止/削除/再起動。
3. 承認された少額実APIと請求突合、署名鍵のオフライン保管確認、正式版の権利・公開判断。

## 継続研究・計画
ゲームの未知タイトル認識、自然な動画/環境音理解、主観的ユーモア品質は未確立。Glimmer/Nemotron 教師研究は別ブランチで管理し、成果が検証されるまで搭載しない。生活・学習管理のカスタム指示は [#5](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/5) の次期UX要件（第一段階完了条件には含めない）。

[現在の索引](REPOSITORY_INDEX.md) · [ロードマップ](ENGAWA_ROADMAP.md) · [自律開発台帳](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/31) · [詳細な履歴](PROGRESS.md) · [整理前の状態記録](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/38c044baf6055791f667dd92d2d71b284ea43e3b/engawa/DEVELOPMENT_STATUS.md)
