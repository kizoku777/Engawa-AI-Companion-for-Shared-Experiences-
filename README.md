# Engawa（縁側）

**日本語** | [English](README.en.md)

**AI Companion for Shared Experiences** — Android 14+ / 非公式・非商用・無料の個人開発

動画を一緒に見て、面白い投稿に反応し、過去の共同体験を思い出す。勉強中は静かに寄り添う。Engawa は会話だけでなく、画面・許可された再生音・記憶を手がかりに、吹き出し・表情・身振り・静観を選ぶ AI コンパニオンです。

> **2026-12-21 JST：Phase 19 まで main 統合済み**（PR [#29](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/29)・[#33](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/33)、製品統合基点 [`38c044b`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/38c044baf6055791f667dd92d2d71b284ea43e3b)）。第一段階の実装と固定代理評価は到達。Issue [#26](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/26) の実機・人間による受入は未完了。公開凍結・実験機能の既定 OFF / LEGACY・DISTILLED 未解禁は維持。

## 第一段階：YouTube・X・Web 理解

| 分野 | 回答可能な固定代理評価 | 目標 |
| --- | ---: | ---: |
| YouTube | 131/139（94.24%） | 90% |
| X / SNS | 132/140（94.29%） | 90% |
| Web | 134/140（95.71%） | 90% |

各分野の回答不能棄権は32/32。**DOM 等の代理 fixture に対する数値で、実際の Android 画面の理解率ではありません。** 要点抽出は X 87.50%、YouTube 85.45%、Web 89.29% と改善余地があります。出典: [受入契約](engawa/SCREEN_UNDERSTANDING_ACCEPTANCE.md)、[SCORECARD](engawa/SCORECARD.csv)。

## 現在の機能

| 領域 | main の状態 |
| --- | --- |
| 画面理解 | Accessibility / ML Kit OCR・タイトル・URL・時系列の判断、Phase 19 の内容認識経路を統合。新経路はデバッグ限定オプトイン |
| 音響 | YAMNet・SenseVoice・VAD、Stage 11 音響ゲート。自然な動画音声理解・環境音認識の実機精度は未確認 |
| 記憶 | SQLite v6・出典付き共同体験・永続検索・忘却・削除伝播・同意撤回・復旧 |
| 認知・ユーモア | 根拠と反証、振り返り、人格変化、内輪ネタ、安全ガード、発話と無言反応の調停。新機能は既定 OFF |
| キャラクター・UX | 既存53動作、素材パック交換、描画・縁側・オンボーディング改善を統合。実機描画と主観評価は未完 |
| 費用・安全 | DeepSeek の月500円ガード（保守為替165円/USD）、呼出前予約・同意・停止・削除。60時間/月の実請求は未突合 |

ゲームの高精度認識と人間にとってのユーモアの面白さは未達・未検証。教師比較で勝てなかったモデルは搭載していません。音声出力の新規開発は当面対象外です。

## 開発版を試す・検証する

- 公開旧版：[v0.5.1-preview](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/releases/tag/v0.5.1-preview)（最新の修正を含まない）。
- 最新開発版：[`main`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/main) / [Actions のビルド](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions)。正式版ではありません。署名が違う場合はバックアップと復元範囲を確認してください。
- [統合 PR #33 の CI](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50695173604)：debug/JVM、Android 回帰、0.5.1 移行成功。Android 106成功・0失敗・21既存の条件付きスキップ。実機とは区別します。
- [Android 導入・開発ガイド](engawa/README.md) / [署名・移行](engawa/SIGNING.md) / [実機チェックリスト](engawa/REAL_DEVICE_CHECKLIST.md)

## 開発者向け（迷ったらここ）

| 資料 | 内容 |
| --- | --- |
| [開発状況](engawa/DEVELOPMENT_STATUS.md) | 現在の完成・保留・検証状況 |
| [ロードマップ](engawa/ENGAWA_ROADMAP.md) | 第一段階の残作業と次の優先順位 |
| [技術構成](engawa/TECHNOLOGY.md) | 端末認識・認知・記憶・身体・API |
| [リポジトリ索引](engawa/REPOSITORY_INDEX.md) | main・研究・旧ブランチ・PR/Issue の案内 |
| [品質・公開条件](QUALITY_FREEZE.md) | 安全性、署名、実機、公開ゲート |
| [自律開発台帳 #31](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/31) | 継続作業、失敗、引き継ぎ |
| [研究成果一覧](research/README.md) | 研究・学習モデル・評価資料の参照先 |
| [整理記録](REPOSITORY_MAINTENANCE.md) | 旧開発資料と整理方針 |

## 安全性・権利

画面・再生音・クラウド送信・保存は同意した範囲だけ。機密情報検出は完全ではなく、生の入力・エクスポートにも注意が必要です。東北イタコ © 株式会社 SSS LLC。コードと素材の条件は別です。[権利と配布](RIGHTS_AND_DISTRIBUTION.md) / [素材条件](ASSET_LICENSE.md)。
