# Engawa（縁側）

**日本語** | [English](README.en.md)

**AI Companion for Shared Experiences**

Android 14+ 向けの、スマートフォンでの体験を一緒に楽しむ AI コンパニオン。非公式・非商用の無料個人開発プロジェクトです。

Engawa は、質問に答えるだけの AI ではありません。許可された画面や再生音、過去の共同体験を手がかりに、キャラクターが自分から反応し、考え、話しかけ、ときには静かに寄り添うことを目指しています。

## どんな体験を目指しているか

- YouTube を一緒に見て、内容や過去の場面に合った反応をする。
- X の投稿や Web 記事を読み、気づいたことを共有したり、関連する思い出を話したりする。
- 何度も共有した出来事や内輪ネタを覚え、関係性が少しずつ育つ。
- 勉強・読書中は集中を邪魔せず、必要なときに応援する。
- 吹き出し、表情、身振り、静観を状況に合わせて使い分ける。

これらは目標と実装方針です。現在の開発版には下記の基盤を統合していますが、実際の体験品質は検証中です。

## 現在の開発状況

**2026-12-23 JST · 0.6.0-dev / Phase 19 統合済み（＋独立研究ブランチで PSD立ち絵感情統合・Android 15 デモ動画評価を進行中）**

- **製品統合:** [main](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/main) に Phase 18・19 を統合 ([#29](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/29)、[#33](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/33))。製品統合基点は [`38c044b`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/38c044baf6055791f667dd92d2d71b284ea43e3b)。
- **PSD立ち絵・感情統合研究（独立ブランチ・main未統合）:** VOICEROID実況のような PSD 立ち絵（ローカル読み込み方式・Git/APK非同梱）と既存感情・認知システムの統合を実施（[`research/psd-emotional-expression-integration`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/psd-emotional-expression-integration)）。独立評価320場面で文脈適合 `98.44%`・破綻 `0.00%`、Android 15 エミュレーター31分連続動作を確認。
- **Android 15 実動作デモ動画評価（独立ブランチ・main未統合）:** 東北イタコ PSD 18表情の1人・2人独立制御・旧(A) vs 新(E)並列比較・先読み破棄（計22件）を Android 15 エミュレーターで全9本（A〜I・生MP4計 `453.38 MB`）実録画・評価（[レポート](research/android-demo-video-evaluation/DEMO_VIDEO_REPORT.md)・[索引](research/android-demo-video-evaluation/DEMO_VIDEO_INDEX.md)・[再現手順](research/android-demo-video-evaluation/REPRODUCE.md)）。動画B前半は T4 GPU（`Qwen/Qwen3-8B`, P50 `13.89s`）生成ログのリプレイ、その他は模擬台本＋実制御経路であり、**実機GPU・リアルタイム2〜3秒生成・人間主観評価・音声（TTS）は未達／未実施**。
- **リポジトリ整理:** [#34](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/34)・[#35](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/35) を統合。製品と研究を分け、旧 Kiro 仕様書を現行ツリーから削除。研究成果は [research/](research/README.md) に集約・索引化。
- **第一段階:** YouTube・X・Web の固定代理評価で全分野90%以上。**実機・人間による受入は未完了** ([#26](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/26))。
- **公開状態:** 現在も開発版。新規公開凍結、実験機能の既定 OFF / LEGACY、DISTILLED 未解禁を維持。

### 第一段階の評価

| 分野 | 回答可能な固定代理評価 | 要点抽出 | 目標 |
| --- | ---: | ---: | ---: |
| YouTube | 131/139（94.24%） | 85.45% | 90% |
| X / SNS | 132/140（94.29%） | 87.50% | 90% |
| Web | 134/140（95.71%） | 89.29% | 90% |

回答不能ケースの棄権は各分野 32/32。これらは DOM 等を用いた固定代理評価であり、**実際の Android 画面の理解率や人間による採点ではありません**。要点抽出も引き続き改善対象です。

[受入基準](engawa/SCREEN_UNDERSTANDING_ACCEPTANCE.md) · [評価データ](engawa/SCORECARD.csv)

## 機能と採用技術

| 機能 | 統合済みの技術・実装 |
| --- | --- |
| 画面・内容認識 | Accessibility、ML Kit OCR、タイトル・URL・時系列情報、Phase 19 の SocialWebScreenEngine。新しい理解経路はデバッグ限定オプトイン |
| 音響・発話区間 | YAMNet、SenseVoice、Silero VAD、Stage 11 音響ゲート。再生音からの認識と音声出力は別の機能 |
| 長期記憶 | SQLite v6、出典付き共同体験、永続 BM25 検索、忘却・削除伝播、同意撤回・再起動回復 |
| 人格・考察・ユーモア | 根拠と反証、感情評価、振り返り、人格変化・内輪ネタ、自発発話と静観の仲裁。新機能は実験的・既定 OFF |
| キャラクター・UX | 53動作、素材を交換できるキャラクターパック、Canvas 描画、縁側・吹き出し・初回案内 |
| API・プライバシー | DeepSeek、月500円予算ガード（保守為替165円/USD）、呼出前予約、機密情報処理、権限・保存同意、停止・削除 |

必要な言語推論をクラウドへ相談し、それ以外は端末側の認識・判断・検索を活用する構成です。大型の常駐 LLM は追加していません。未採用の蒸留モデルは研究記録として残しています。

ゲームの高精度認識、自然な動画・環境音理解、ユーモアの面白さ、長時間の実機動作は未確立または未検証です。**1日2時間×30日（60時間/月）で500円以内**を目標にしていますが、実請求との照合は未完了です。音声出力の新規開発は当面対象外です。

[技術構成と研究採用条件](engawa/TECHNOLOGY.md) · [現在の実行経路](engawa/ACTIVE_EXECUTION_PATHS.md)

## 試す・開発する

- **旧公開版:** [v0.5.1-preview](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/releases/tag/v0.5.1-preview)。最新の統合・修正を含まない旧版です。
- **最新開発版:** [main](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/main) · [GitHub Actions](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions)。正式な新規リリースではありません。署名が異なる APK を試す前に [署名・移行手順](engawa/SIGNING.md) を確認してください。
- **開発環境:** Android 14+（minSdk 34）、SDK 35、JDK 21、Gradle wrapper 8.10.2。[ビルド・導入ガイド](engawa/README.md)

### 確認済みの試験と残課題

| 検証 | 結果 |
| --- | --- |
| [製品統合 PR #33](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50695173604) | JVM／ビルド・Android回帰・0.5.1移行成功。Android 106成功・0失敗・21既存条件付きスキップ |
| [整理 PR #35](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50733197995) | debug-apk・android-tests・upgrade-from-051 全成功 |
| [整理後 main の CI](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50734115746) | debug-apk 成功。Android回帰・移行は依存取得時の Maven Central HTTP 429 で中断。再確認が必要 |
| 実機・人間評価 | 未実施・受入未完了。Motorola edge 40 の30/60/120分評価、画面理解・描画・発熱・電池・削除復旧・予算の測定が必要 |

## リポジトリ構成

```text
engawa/                      Android 製品・テスト・開発資料
research/
  perception-lab/            知覚研究
  autonomous-engine/         自律認知研究・Colabノート
  spontaneous-speech-gate/   自発発話の評価・再現資料
  psd-emotional-expression-integration/  PSD立ち絵×感情・認知統合研究（独立ブランチ）
  android-demo-video-evaluation/         Android 15 実動作デモ動画評価 A〜I（独立ブランチ）
  README.md                  研究成果と独立研究ブランチの索引
.github/workflows/           CI
```

研究ファイルは内容を変更せず新しい配置へ移動しました。独立研究ブランチの重み・評価・失敗記録は索引から参照でき、製品に不必要な研究資産を重複同梱しません。旧開発ブランチの削除は未実施です。

| 資料 | 内容 |
| --- | --- |
| [開発状況](engawa/DEVELOPMENT_STATUS.md) | 統合済・未検証・保留 |
| [ロードマップ](engawa/ENGAWA_ROADMAP.md) | 第一段階の受入、API最適化、UX・生活／学習管理、次の研究 |
| [研究成果一覧](research/README.md) | 研究、評価資料、再現手順、固定コミット |
| [リポジトリ索引](engawa/REPOSITORY_INDEX.md) | 製品、研究、Issue・PR |
| [品質・公開条件](QUALITY_FREEZE.md) | 安全性、署名、公開ゲート |
| [自律開発台帳 #31](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/31) | 課題・失敗・引き継ぎ |
| [整理記録](REPOSITORY_MAINTENANCE.md) | 旧資料・開発ブランチの整理 |

## 安全性・権利

画面・再生音・クラウド送信・保存は、利用者が同意した範囲で扱います。機密情報検出は完全ではなく、生の入力・エクスポートにも注意が必要です。

東北イタコ © 株式会社 SSS LLC。コードと素材の条件は別です。[権利と配布](RIGHTS_AND_DISTRIBUTION.md) · [素材条件](ASSET_LICENSE.md) · [第三者ライセンス](engawa/THIRD_PARTY_NOTICES.md)
