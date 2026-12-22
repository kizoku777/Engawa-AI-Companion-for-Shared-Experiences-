# Engawa 開発状況（2026-12-21 JST）

**2026-12-21 JST：Phase 19 まで main 統合済み**（PR [#29](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/29)・[#33](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/33)、製品統合基点 [`38c044b`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/38c044baf6055791f667dd92d2d71b284ea43e3b)）。第一段階の実装と固定代理評価は到達。Issue [#26](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/26) の実機・人間による受入は未完了。公開凍結・実験機能の既定 OFF / LEGACY・DISTILLED 未解禁は維持。

## 2026-12-22 の変更と開発中の機能

| 対象 | 現時点 | 残る確認 |
| --- | --- | --- |
| [Draft PR #36](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/36) | 電話番号のマスキング、直近5秒〜5分の画面情報、同じ作品の記憶を優先する検索を改善。候補版のAndroid CIは109成功・21スキップ | レビューと統合判断 |
| [二人の掛け合い](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/e9a630e2dcc29c90dbf317ae4f5e82f0d936f90f/research/multi-character-dialogue/stage_a3/GAME_COMMENTARY_REPORT.md) | 雑談と自作ゲームによる実時間デモを完走 | 応答待ち、割り込み、自然さ、実API費用 |
| [PSD立ち絵](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/49dce4b527f0059b156884417437238e22b1758c/research/psd-emotional-expression-integration/EMULATOR_VERIFICATION_REPORT.md) | 端末内取り込み・感情連携を研究ブランチで試作。Android 15で起動確認 | 素材選択から表示までの実機確認、会話との一致 |

いずれも main 未統合。[研究結果と評価の限界](../research/README.md)を参照。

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
3. 承認された少額実APIと請求突合、継続署名・移行・権利・公開判断。

## 継続研究・計画
ゲームの未知タイトル認識、自然な動画/環境音理解、主観的ユーモア品質は未確立。Glimmer/Nemotron 教師研究は別ブランチで管理し、成果が検証されるまで搭載しない。生活・学習管理のカスタム指示は [#5](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/5) の次期UX要件（第一段階完了条件には含めない）。

[現在の索引](REPOSITORY_INDEX.md) · [ロードマップ](ENGAWA_ROADMAP.md) · [自律開発台帳](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/31) · [詳細な履歴](PROGRESS.md) · [整理前の状態記録](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/38c044baf6055791f667dd92d2d71b284ea43e3b/engawa/DEVELOPMENT_STATUS.md)
