# Engawa（縁側）

**日本語** | [English](README.en.md)

**AI Companion for Shared Experiences**

Android 14+ 向けの、スマートフォンでの体験を一緒に楽しむ AI コンパニオン。非公式・非商用の無料個人開発プロジェクトです。

Engawa は、質問に答えるだけの AI ではありません。許可された画面や再生音、過去の共同体験を手がかりに、キャラクターが自分から反応し、考え、話しかけ、ときには静かに寄り添うことを目指しています。

## いま開発していること

**2026年12月29日更新**　Android 14 以降向けの [v0.7.0-preview](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/releases/tag/v0.7.0-preview) から、統合した認知・記憶・画面理解・身体表現と逐次読み上げを既定で有効にしました。初回の利用許可、保存・送信の同意、利用者が明示した OFF は維持します。

### ゲームを見ながら、ふたりで掛け合う

たとえば、同じ場所で何度も失敗したら、一人が前の失敗を思い出し、もう一人が軽くツッコむ。そこでプレイヤーが話したら、用意していた続きは止めて返事をする。こんなやり取りを目指し、二人のキャラクターが画面の変化や共有した記憶をもとに、次に誰が話すか、いつ黙るかを決める仕組みを試しています。

[30分の実験](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/e9a630e2dcc29c90dbf317ae4f5e82f0d936f90f/research/multi-character-dialogue/stage_a3/GAME_COMMENTARY_REPORT.md)では、雑談と自作ゲームの実況で81件の発話と9件の沈黙を表示しました。数発言をまとめて生成するのに平均38.28秒かかり、会話に間が空きました。[次の実験](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/e9a630e2dcc29c90dbf317ae4f5e82f0d936f90f/research/multi-character-dialogue/AUTO_PROGRESS.md)では、台詞の先読みや途中からの表示、割り込み時の切り替えを検証しています。

### 台詞に合った表情を、手元の立ち絵で

「びっくりしてはいないよ」と言いながら驚いた顔をしないように、否定や引用、誰の気持ちを話しているかを考慮します。既存の動きを保ち、発言、気分、共有した記憶に応じて表情を選ぶ方針です。

[Android試作](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/49dce4b527f0059b156884417437238e22b1758c/research/psd-emotional-expression-integration/ANDROID_INTEGRATION_HANDOFF.md)では、利用者が端末上のPSDまたはZIPを読み込み、18種類の表情を使えます。対象の立ち絵素材は同梱せず、読み込み機能と感情連携は既定OFFです。[合成320場面の再評価](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/49dce4b527f0059b156884417437238e22b1758c/research/psd-emotional-expression-integration/ABLATION_AND_INDEPENDENT_EVAL_REPORT.md)で文脈適合率は98.44%。実際の会話での自然さは人による確認が残っています。

[研究結果と課題](research/README.md) · [今後の計画](engawa/ENGAWA_ROADMAP.md) · [統合候補のPR #36](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/36)

## どんな体験を目指しているか

- YouTube を一緒に見て、内容や過去の場面に合った反応をする。
- X の投稿や Web 記事を読み、気づいたことを共有したり、関連する思い出を話したりする。
- 何度も共有した出来事や内輪ネタを覚え、関係性が少しずつ育つ。
- 勉強・読書中は集中を邪魔せず、必要なときに応援する。
- 吹き出し、表情、身振り、静観を状況に合わせて使い分ける。

これらは目標と実装方針です。現在の開発版には下記の基盤を統合していますが、実際の体験品質は検証中です。

## main に統合済みの機能と検証状況

**[v0.7.0-preview](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/44) · 継続署名と統合機能の既定 ON 化**

- 端末内の共同体験、振り返り、ユーモア、状況に応じた発話と身振りを統合しました。「設定」でチャットの逐次読み上げを、「プロフィール・話し方を整える」で描画方式を切り替えられます。PSD の表情連携は自分で取り込んだ立ち絵を使う場合だけ作動します。
- 2人対話のセッション生成は有効です。通常のチャットは1人のままです。自動で2人実況を始める画面はありません。

- **製品統合:** [main](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/main) に Phase 18・19 を統合 ([#29](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/29)、[#33](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/33))。製品統合基点は [`38c044b`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/38c044baf6055791f667dd92d2d71b284ea43e3b)。
- **リポジトリ整理:** [#34](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/34)・[#35](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/35) を統合。製品と研究を分け、旧 Kiro 仕様書を現行ツリーから削除。研究成果は [research/](research/README.md) に集約・索引化。
- **実機検証 UX・描画の統合 (`main`):**
  - **UX 改善:** ダブルタップ即時画面コメント、高速画面遷移（X 等）向けオプトイン「ターボモード」、画面話題優先の会話構成、長文吹き出しのスクロール対応、表情の過密な切り替えを抑えるペースガード。
  - **画面処理コスト最適化 (`main`):** OCR/VLM 解像度分離＋モデル別パッチ整合 WebP Q75（`VisionImageEncoder`）、パン・スクロール除外・HSV カット・dHash 視覚エコー・サーマル連動（`VisionEscalationFilter`）、Text-First ルーティング＋新規テキスト差分圧縮（`ScreenTextCompressor`）、v3 既定パスを含む 2 段知覚メモ分離（`SceneMemo` / `VisionPerceptionClient`）、API タブの節約実績・キャッシュ率警告。詳細は [引き継ぎガイド](engawa/VISION_COST_OPTIMIZATION.md)。
  - **描画・素材・構造改善:** ハイブリッド 2.5D 階層リグ（`itako_hybrid_rig`：手フリー原画・独立湯呑み・ゴースト防止遷移・Android 15 Canvas 53動作個別確認 / 60fps 相当 `4.92 ms` p50）、端末内限定 PSD/ZIP 立ち絵インポーター（第三者素材は非同梱・既定安全設定）、`MuseOverlay` の補助クラス分離（`OverlayMascotBridge` / `OverlayBubbleHelper`）。
- **第一段階:** YouTube・X・Web の固定代理評価で全分野90%以上。**実機・人間による受入は未完了** ([#26](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/26))。
- **配布と安全設定**　プレリリースです。画面取得・再生音・履歴保存・外部送信の同意は個別に管理します。ターボモードや追加の視覚 API は任意です。単独の DISTILLED 発話経路と開発者診断は配布版で有効にしません。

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
| 画面・内容認識 | Accessibility、ML Kit OCR、タイトル・URL・時系列情報、Phase 19 の SocialWebScreenEngine。許可した対象で動作 |
| 音響・発話区間 | YAMNet、SenseVoice、Silero VAD、Stage 11 音響ゲート。再生音からの認識と音声出力は別の機能 |
| 長期記憶 | SQLite v6、出典付き共同体験、永続 BM25 検索、忘却・削除伝播、同意撤回・再起動回復 |
| 人格・考察・ユーモア | 根拠と反証、感情評価、振り返り、人格変化・内輪ネタ、自発発話と静観の仲裁 |
| キャラクター・UX | 53動作、交換可能なキャラクターパック、ハイブリッド 2.5D 階層リグ（既定、旧方式も選択可）、端末内限定 PSD/ZIP 立ち絵読込（素材非同梱）、ダブルタップ即時コメント、ターボモード（オプトイン）、スクロール対応吹き出し、縁側・初回案内 |
| API・プライバシー | DeepSeek、月500円予算ガード（保守為替165円/USD）、呼出前予約、機密情報処理、権限・保存同意、停止・削除 |

必要な言語推論をクラウドへ相談し、それ以外は端末側の認識・判断・検索を活用する構成です。大型の常駐 LLM は追加していません。未採用の蒸留モデルは研究記録として残しています。

ゲームの高精度認識、自然な動画・環境音理解、ユーモアの面白さ、長時間の実機動作は未確立または未検証です。**1日2時間×30日（60時間/月）で500円以内**を目標にしていますが、実請求との照合は未完了です。音声出力の新規開発は当面対象外です。

[技術構成と研究採用条件](engawa/TECHNOLOGY.md) · [現在の実行経路](engawa/ACTIVE_EXECUTION_PATHS.md)

## 試す・開発する

- **最新公開プレビュー**　[v0.7.0-preview](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/releases/tag/v0.7.0-preview)（継続署名、versionCode 7）
- **旧版をご利用の方へ**　公開 v0.6.0-preview 以前とは署名が違うため上書きできません。先に記憶を JSON で書き出してください。会話履歴・設定・API キー等は復元できません。失いたくない情報が残る場合は旧版を削除しないでください。[移行の注意点](engawa/SIGNING.md)
- **旧比較・移行基準:** [v0.5.1-preview](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/releases/tag/v0.5.1-preview)（移行検証用の旧版。古いプレビューやバックアップリリースは整理済み）
- **最新開発版:** [main](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/main) · [GitHub Actions](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions)（正式リリースではありません。署名が異なる APK を試す前に [署名・移行手順](engawa/SIGNING.md) を確認してください）
- **開発環境:** Android 14+（minSdk 34）、SDK 35、JDK 21、Gradle wrapper 8.10.2。[ビルド・導入ガイド](engawa/README.md)

### 確認済みの試験と残課題

| 検証 | 結果 |
| --- | --- |
| [製品統合 PR #33](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50695173604) | JVM／ビルド・Android回帰・0.5.1移行成功。Android 106成功・0失敗・21既存条件付きスキップ |
| [整理 PR #35](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50733197995) | debug-apk・android-tests・upgrade-from-051 全成功 |
| [整理後 main の CI](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50734115746) | debug-apk 成功。Android回帰・移行は依存取得時の Maven Central HTTP 429 で中断。再確認が必要 |
| 実機 UX・ハイブリッドリグ統合の自動検証・実描画 QA | 全 JVM 単体テスト通過（UX・ターボ・PSD 読込・ハイブリッドリグ・オーバーレイ分離を含む）、Android 15 Canvas で 53 動作個別確認および描画時間 `4.92 ms` p50（60fps 相当）を計測 |
| 実機・人間評価 | 未実施・受入未完了。Motorola edge 40 の30/60/120分評価、画面理解・描画・発熱・電池・削除復旧・予算の測定が必要 |

## リポジトリ構成

```text
engawa/                      Android 製品・テスト・開発資料
research/
  perception-lab/            知覚研究
  autonomous-engine/         自律認知研究・Colabノート
  spontaneous-speech-gate/   自発発話の評価・再現資料
  README.md                  研究成果と独立研究ブランチの索引
.github/workflows/           CI
```

研究ファイルは内容を変更せず新しい配置へ移動しました。独立研究ブランチの重み・評価・失敗記録は索引から参照でき、製品に不必要な研究資産を重複同梱しません。旧開発ブランチの削除は未実施です。

| 資料 | 内容 |
| --- | --- |
| [開発状況](engawa/DEVELOPMENT_STATUS.md) | 統合済・未検証・保留 |
| [画面処理最適化・引き継ぎ](engawa/VISION_COST_OPTIMIZATION.md) | API 使用量 85% 削減の方針・実装マップ・厳守事項（他 AI 向け） |
| [ロードマップ](engawa/ENGAWA_ROADMAP.md) | 第一段階の受入、API最適化、UX・生活／学習管理、次の研究 |
| [研究成果一覧](research/README.md) | 研究、評価資料、再現手順、固定コミット |
| [リポジトリ索引](engawa/REPOSITORY_INDEX.md) | 製品、研究、Issue・PR |
| [品質・公開条件](QUALITY_FREEZE.md) | 安全性、署名、公開ゲート |
| [自律開発台帳 #31](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/31) | 課題・失敗・引き継ぎ |
| [整理記録](REPOSITORY_MAINTENANCE.md) | 旧資料・開発ブランチの整理 |

## 安全性・権利

画面・再生音・クラウド送信・保存は、利用者が同意した範囲で扱います。機密情報検出は完全ではなく、生の入力・エクスポートにも注意が必要です。

東北イタコ © 株式会社 SSS LLC。コードと素材の条件は別です。[権利と配布](RIGHTS_AND_DISTRIBUTION.md) · [素材条件](ASSET_LICENSE.md) · [第三者ライセンス](engawa/THIRD_PARTY_NOTICES.md)
