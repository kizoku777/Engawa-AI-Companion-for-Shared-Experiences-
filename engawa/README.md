# Engawa — Android 導入・開発ガイド

> **main 統合済み（PR #33 merge commit `38c044b`、2026-12-21T04:36:37Z。マージ元 head `470708d`）**: PR #33 は main へマージされました（統合時 Draft 解除、`state=MERGED`）。main 最新 CI は **Engawa APK run `50729300988`**（head `38c044b`、conclusion **success**、updated 2026-12-21T04:43:56Z）で `debug-apk` / `upgrade-from-051` / `android-tests` success（Android 15 emulator-5556、**106 passed / 0 failed / 21 skipped**、screen fixture passed、periodic captions passed）。`release-signed-apk` はジョブ conclusion success だが、ログに継続署名鍵 Secrets 未登録のため作成していないと明記され、**署名 APK は未生成**（PR checks rollup では `release-signed-apk` / `eval` は skipped 表示）。統合内容は Cycle 1〜4 の承認済み成果: `t3/fix-crash-recovery-generation-fixture`（8781455、generation 行を `INSERT OR REPLACE` で永続化）、`t3/update-pr33-ci-evidence`（dd6c20f、failure 事実の記録）、`t3/socialweb-consent-context`（3f090f1、C2-F03 の `同意` BOILER 誤判定を同意UIラベル限定の `CONSENT_UI_LABEL` へ精緻化）、Phase 19 Method C 前方移植、同意ゲート、同意撤回削除、schema v6 正本記憶再利用。ローカル JDK17 全 JVM **153 suites / 852 tests / 0 failures / 0 errors / 0 skipped**、`lintDebug` 0 errors / 51 warnings、`compileDebugAndroidTestJavaWithJavac`・`assembleDebug` 成功（ローカル計装はコンパイルのみ）。Proxy 評価は Cycle 3 と同一（X 132/140=0.9429 / YouTube 131/139=0.9424 / Web 134/140=0.9571、棄権 32/32 各、再訪 84/84、合成 JVM DOM-proxy のみで実画面・人間評価・Issue #26 受入ではない）。既定は `LEGACY`・Phase 16/18/19 は debug 限定 opt-in（分類 B、既存既定経路は A）。実機 Motorola edge 40・実画面/OCR・人間ラベル/人間評価・実 DeepSeek API・有料サービス・GPU・Issue #26 正式受諾・公開/タグ・署名鍵は未実施・承認待ち（公開凍結継続）。本docs-only正本化ブランチ `t3/pr33-ci-integration-readiness` は未マージ。[main 統合状態](MAIN_MERGE_READINESS.md)・[First Milestone チェックリスト](FIRST_MILESTONE_CHECKLIST.md)・[DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md)・`quality/autonomous/cycle-4/integration-c4/` を参照。
>
> **Cycle 3 統合候補（履歴: その後 PR #33 として main `38c044b` にマージ済み）**: 独立レビュー承認済みの `t3/phase18-deletion-search-contract`（f3b5087、`Phase18ConsentWithdrawalDeviceTest` の削除対象 fixture を削除専用マーカー「撤去テスト」へ変更し、回復後/replay の検索空・削除 ID 非含有・保持対象検索可を明示検証）、`t3/fix-consent-tombstone-recovery`（bc3dbff、`Store.applyConsentScope` の DDL 定数 `TOMBSTONE_TABLE` 誤用を実テーブル名定数 `TOMBSTONE_TABLE_NAME` の分離で修正し、entry 削除後 tombstone のみの回復で日記・アーカイブ掃除を完了させる計装回帰を追加）、`t3/preserve-profile-on-forget`（57c457e、`AdaptiveProfile` の逆包含を派生ノート候補・topic 抽出ラベルに限定し、汎用語 like/slow/brief による無関係な観測・明示設定・hidden の過剰削除を防ぐ JVM 精度回帰2件を追加）を PR #33 ブランチへ `--no-ff` 統合、コンフリクトなし。ローカル JDK17 全 JVM **153 suites / 851 tests / 0 failures / 0 errors / 0 skipped**（Cycle 2 の 153/849 から +2）、`lintDebug` 0 errors / 51 warnings、`compileDebugAndroidTestJavaWithJavac` と `assembleDebug` 成功。push 後の CI **run 50690149282**（head `b91fd2818ba57a81005d7251836ad15edf037a50`、workflow Engawa APK）は **failure 確定**: `debug-apk` success、`upgrade-from-051` success、`release-signed-apk` skipped（Engawa expression eval run 50690146025 も skipped）、`android-tests` failure（127 tests = **105 passed / 1 failed / 21 skipped**）。失敗は `Phase18ConsentWithdrawalDeviceTest.crashRecoveryMarkerCompletesSameDeletionIdempotently` の `Phase18ConsentWithdrawalDeviceTest.java:604` `recovery does not advance generation expected:<1> but was:<0>` で、原因は fixture の `:533`/`:850` が未作成の `deletion_state` `generation` 行へ `UPDATE` して0行にしか作用せず `markerGeneration` が永続化されない不備（修正は Task1 対応後、Cycle 4 で修正統合し、その後 CI run 50694195391 success、当時の最新として PR #33 head `470708d` の run 50695173604 success、さらに PR #33 は main `38c044b` にマージ済み・main CI run 50729300988 success、詳細は上記 Cycle 4 参照）。実機・人間評価・実 DeepSeek API・公開・リリースは未実施、既定は `LEGACY`・Phase 19 は debug 限定 opt-in のまま、オーナー承認待ち。詳細は [DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md) と `quality/autonomous/cycle-3/integration-c3/`。

> **Cycle 2 統合候補（履歴: その後 PR #33 として main `38c044b` にマージ済み）**: 独立レビュー承認済みの `t3/chatpanel-consent-persistence`（a9cca7a、ChatPanel の `AdaptiveProfile.observeUserMessage` をローカル保存ONの明示ブロック内へ移し、OFF時は root/journal とも非永続化・ON時1回観測、同意行列テストを固有 token で隔離）、`t3/fix-consent-withdrawal-deletion`（ec9e722、NFKC 正規化照合による AdaptiveProfile の disabled/journal/cold-start 消去と Store 同意撤回・削除・回復経路の adaptation purge、Phase18/19 計装 fixture 修正）、`t3/phase18-memory-context`（c8b875b、未回収の `origin/t3-frontend` 5f173a4 から SharedExperienceMemory 重複除去・token 上限と Phase17Coordinator 行単位組み立て・JVM 回帰12件を回収）を PR #33 ブランチへ `--no-ff` 統合、コンフリクトなし。ローカル JDK21 全 JVM **153 suites / 849 tests / 0 failures / 0 errors / 0 skipped**（Cycle 1 の 152/830 から +19）、`lintDebug` 0 errors / 51 warnings、`compileDebugAndroidTestJavaWithJavac` と `assembleDebug` 成功。Android 計装テスト・`upgrade-from-051` は当時ローカル未実行で CI 確認待ち（その後 main 38c044b の CI run 50729300988 で確認済み）、実機・人間評価・実 API は未実施。詳細は [DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md) と `quality/autonomous/cycle-2/integration-c2/`。

> **Cycle 1 統合候補（履歴: その後 PR #33 として main `38c044b` にマージ済み）**: 独立レビュー承認済みの `t3/fix-phase19-ci-regressions`（JDK17/21 の CJK 境界修正と Android 計装テスト3件修正）、`t3/prevent-chat-memory-leaks`（ChatPanel ローカル保存OFF時の自動記憶保存停止と保存ON時の二重保存防止）、`t3/narrative-diary-consent-cleanup`（narrativeMemory 同意撤回時の削除対象 entry 由来日記項目・本文・adaptation の出典単位削除）を、承認済みの `t3/memory-consent-gate` と `t3/phase19-screen-understanding` を含む `t3/integrate-approved-engawa-work`（PR #33）へ統合。最新 `origin/main` `3a5ba66` 基点、マージコンフリクトなし。ローカル JVM 152 suites / 830 tests 成功（JDK21 全回帰、失敗・エラー・スキップ 0）、JDK17 対象 25 tests 成功、`lintDebug` 0 errors / 51 warnings、Android 計装テストはコンパイルのみで未実行。Phase 19 の数値は固定 DOM-proxy fixture 上の評価であり、実機・人間評価・実 API は未実施。詳細は [PROGRESS.md](PROGRESS.md)、`quality/autonomous/cycle-1/integration-c1/`、既存の `quality/autonomous/cycle-1/integration-r1/`。

> **Phase 16 統合（履歴・PR #24 として main に統合済み `11cde2a`）**: 記憶出典/削除伝播、構造化反省、統一ユーモア、身体/発話ルーター、画面音声ルーター、5段階エスカレーション、¥500/月予算ガードを接続。LEGACY・53動作・同意/削除/予算契約は維持。当時の詳細は [INTEGRATED_FEATURES_REPORT.md](INTEGRATED_FEATURES_REPORT.md)、[UNIFIED_ARCHITECTURE.md](UNIFIED_ARCHITECTURE.md)、[REGRESSION_REPORT.md](REGRESSION_REPORT.md)。PR #33 も main `38c044b` に統合済みで、[MAIN_MERGE_READINESS.md](MAIN_MERGE_READINESS.md) を参照。

Android 14 以降で動く個人向け AI コンパニオンの開発版です。Engawa は独立した Android プロジェクトで、旧プロジェクトのバックエンドには依存しません。想定端末は Motorola edge 40（Android 15、arm64）です。

> **0.6.0-dev**（main 基点 `38c044b` = PR #33 統合済み、マージ元 head `470708d`。main 最新 CI run `50729300988` success。本docs-only正本化ブランチは未マージ。2026-12-21）。[最新開発状況](DEVELOPMENT_STATUS.md)・[main 統合状態](MAIN_MERGE_READINESS.md)・[技術一覧](TECHNOLOGY.md)。以前の公開版・研究結果と区別します。

## 目次

- [APK のインストール](#apk-のインストール)
- [AI の接続設定](#ai-の接続設定)
- [実装とプライバシー](#実装とプライバシー)
- [キャラクター素材](#キャラクター素材)
- [共同鑑賞](#共同鑑賞)
- [開発・検証](#開発検証)
- [既知の制約と次の段階](#既知の制約と次の段階)

## APK のインストール

1. GitHub の Actions →「Engawa APK」の実行から Artifact（`Engawa-<版>-<コミット>`、鍵の登録前は `…-debug`）をダウンロードして展開し、`sha256sum -c` で `.sha256` と照合します。APK を Android 端末に保存し、ファイル管理アプリから開きます。0.5.1 以前からは署名が異なるため、先に記憶を JSON で書き出してからアンインストールが必要です。詳しくは [署名と APK の受け渡し](SIGNING.md)。
2. Android の指示に沿って、そのアプリからのインストールを一時的に許可します。USB デバッグを利用できる場合は `adb install -r Engawa-….apk` でもインストールできます。
3. 初回だけ、設定から AI の接続先（DeepSeek Flash など）を準備します。「お試し」は実際の感想を生成できません。「端末内のみ」は AI を使わず、生活・表情・記憶だけで一緒に過ごします。クラウドを使う場合の送信には別途同意が必要です。
4. 縁側で「一緒に過ごす」をタップします。初回は範囲、重ねて表示、ユーザー補助を確認します。再生音を使う場合は Android が都度同意を求めます。再生音を断っても画面は使えます。日本語の書き起こしと音の分類には各モデルの準備が必要です。
5. 普段のアプリを開きます。通常のアプリは個別登録不要です。以前に対象を制限していた場合だけ、設定から「以前の対象制限を解除する」で新しい範囲に同意できます。
6. キャラクターをタップして「この画面を説明して」「下にスクロールして」「次へを押して」などと入力します。操作中にもう一度タップすると中断できます。実行済みの操作は取り消せません。
7. 停止は縁側、長押し、または通知から。再起動後も縁側から再開します。

## AI の接続設定

| モード | 設定 |
| --- | --- |
| モック | オフラインで開発用の会話・観察判定・音量操作案を試せます。 |
| OpenAI 互換 | 「クラウド優先」「OpenAI 互換」を選び、例として URL に `https://api.openai.com/v1`、モデルに利用可能なモデル ID を指定します。互換 API は HTTPS のベース URL と `/chat/completions`、チャット用 SSE に対応している必要があります。 |
| Gemini | 「クラウド優先」「Gemini」を選び、URL に `https://generativelanguage.googleapis.com/v1beta`、モデルに利用可能なモデル ID を指定します。 |
| 端末内のみ | AI を呼びません。生活行動・感情・身体表現・記憶は端末内で動きます。0.6 で廃止した内蔵 Qwen の利用者はこのモードへ移行します。 |
| 外部 localhost | 同じ Android 端末で OpenAI 互換サーバーを起動し、`http://127.0.0.1:8080/v1` とサーバー上のモデル名を指定します。 |
| 自動切替 | 観察と短いテキスト要求にはローカル、長文と画像付き質問にはクラウドを選びます。実行中の通信障害をきっかけにしたクラウドへの再送はありません。 |

クラウド API キーは「クラウド API キーを登録・消去」から登録します。Android Keystore の鍵で暗号化し、登録時の API 種別とベース URL に紐付けます。接続先を変更した場合は、そのサービス用のキーを登録し直してください。クラウドへの画面・履歴・記憶の送信は既定で無効です。接続先を信頼できることを確認したうえで、必要な場合のみ送信を許可します。通常のクラウド質問では入力したメッセージと人格設定が接続先へ送信されます。「完全オフライン」をオンにすると、AI はモックまたはループバック接続に限定されます。DeepSeek Flash を選んでいる場合は AI を呼ばず、生活・表情・記憶だけが端末内で続きます。

### 内蔵 Qwen の廃止（0.6）

端末内の汎用 LLM（llama.cpp / Qwen3.5、モデルのダウンロード・管理画面、GGUF 取り込み）は 0.6 で Android アプリから取り除きました（[Issue #5](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/5) の 2026-12-16 採用方針）。

- 内蔵 Qwen を使っていた場合は、更新後に「端末内のみ」へ切り替わります。DeepSeek などのクラウド送信は自動では有効になりません。
- ダウンロード済みのモデル（`no_backup/qwen/`、最大約 3.4 GB）は、起動時の確認で「削除」を選ぶか、設定の「使われなくなった端末内AIモデルを削除」から削除できます。会話・記憶・人格・キャラクター素材・その他の設定は削除しません。
- 画像の理解は、従来どおり同意した場合だけ DeepSeek Flash Vision を使います。通信できない時の画像理解と、端末内で画像を文章化して文字だけ送る経路はなくなりました。画面の文字（OCR・アクセシビリティ）、SenseVoice、YAMNet は端末内で動きます。
- 研究用の比較（tools/eval、`ci/expression-eval.sh`）は残しています。固定した Qwen の版とハッシュは [tools/eval/qwen_models.tsv](tools/eval/qwen_models.tsv) にあります。

外部サーバーを利用する場合は「外部 localhost」を選び、従来どおり URL とモデル名を設定できます。

## 実装とプライバシー

| コンポーネント | 実装 |
| --- | --- |
| `MuseOverlay` / `ChatPanel` | ユーザー起動型の Foreground Service、移動できるボタン、下部パネル、モックと実 API、ストリーミング、読み上げと音声入力 |
| `ScreenAccess` | 同意範囲・除外リストを確認する Accessibility、対象ウィンドウ単位の撮影、パスワード・編集中の入力欄を除外、画像ハッシュ、同梱の日本語/中国語 ML Kit OCR |
| 観察 | 画面イベントを集約→静止待ち→類似画面判定→関連記憶検索→構造化判定→発言・質問・静観。評価に応じて発言の閾値を補正。観察から操作コードを呼びません。 |
| `Store` | SQLite に会話・記憶・評価を保存。会話保存は切替式。記憶の編集、重要度、同一記憶の統合、検索、JSON 入出力、AI 推定と手入力の出所表示に対応。 |
| `UsageBudget` / `ApiUsage` | DeepSeek の日額・月額上限と、API タブ用の呼び出しごとの使用量記録（数値のみ）。 |
| `Ai` / `Keys` | DeepSeek、OpenAI 互換、Gemini、外部ローカル、モック、端末内のみ。推論は直列。通信タイムアウト、HTTPS、リダイレクト禁止、Keystore。 |
| `PhoneTools` | 明示指示、会話の直接依頼を一度に1操作だけ解析。通常のボタンは押下前に確認。起動、戻る、ホーム、最近のアプリ、縦スワイプ、コピー、検索、音量、タイマー。 |
| ログ | 任意で時刻、対象アプリ、参照記憶 ID、構造化判定・スコア、行動、評価を保存。画面本文、画像、API キー、モデルの内部思考は保存対象外。 |

初回同意の範囲で観察します。金融・認証・決済などを示すパッケージ名の遮断も行いますが、アプリの用途や表示内容を完全に判定できる仕組みではありません。機密情報を扱うアプリは設定で除外してください。Android が対象ウィンドウの撮影を拒否した場合、その画面の内容は使用しません。会話・記憶を JSON に書き出した場合は、保存先での管理が必要です。

## キャラクター素材

設定の「キャラクター ZIP をインポート」から端末内の ZIP を選択できます。ZIP の直下に `manifest.json` と PNG を置いてください。ファイル名には英数字、ハイフン、アンダースコアを使用します。通常表情の `idle` は必須です。

```json
{"expressions":{"idle":"idle.png","happy":"happy.png","sad":"sad.png","surprise":"surprise.png","think":"think.png","sleep":"sleep.png"},"animations":{"pet":[{"expression":"happy","ms":400},{"expression":"idle","ms":200}],"surprise":[{"expression":"surprise","ms":600}]}}
```

`animations` は省略可能で、`pet`、`win`、`surprise`、`sad`、`interesting`、`sleep`、`tea`、`read`、`rest` を指定できます。各フレームは定義済み表情と表示時間（100〜2000 ms）を指定し、最大16フレーム・合計10秒です。読み込めない ZIP は既存の素材を維持します。インポートした画像は端末内に保存され、常駐を再開すると反映されます。素材の利用条件は使用者が確認してください。ZIP 内のディレクトリには対応していません。

目や口を個別に合成するには、`manifest.json` に `"layers":{"blink":"eyes_closed.png","talk_small":"mouth_small.png","talk_large":"mouth_large.png"}` を追加します。すべての表情とレイヤーを同じサイズのキャンバスで作り、目と口の PNG では変更箇所以外を透明にします。

512px WebP の標準素材と既存53動作は統合済み。旧形式ZIPインポートの互換性は維持しますが、Stage4/V2の新メッシュ仕様はまだ製品に統合されていません。素材の権利は [権利と配布](../RIGHTS_AND_DISTRIBUTION.md) を確認してください。

OSS 基盤比較・採用した移植部分・第三者ライセンスの詳細は [OSS_RESEARCH.md](OSS_RESEARCH.md) を参照してください。

設定の「キャラクターの生活」で、サイズ・透明度・生活行動の頻度を調整できます。日常の動作は端末内の状態機械が決めます。詳しくは [生活システム](LIFE_SYSTEM.md)、[共同鑑賞](CO_VIEWING_SYSTEM.md)、[OSS 依存関係](OSS_DEPENDENCIES.md) を参照してください。

「休憩時にキャラクターが画面端で少し移動する」を有効にすると、画面端に置いたキャラクターが待機から休憩へ移る際に位置を少し調整します。
## 共同鑑賞

共同体験の活動モードは手動で指定できます。「自動」では、観察 AI が返す活動分類を確信度80以上の場合に限り、その観察の無言反応と記憶候補に使用します。分類は推定であり、映像や音声を実際に理解できたことを保証しません。「ゲーム・動画中は無言の反応を優先」は初期オフで、判定が不確実なら静観します。

字幕などがアクセシビリティに表示されない場合は、「ゲーム・動画の画面文字と変化を定期取得」を有効にしてください。許可したアプリの画面を間欠的に取得し、読み取れた文字を次回の観察判定に使います。この設定は初期オフです。

設定で「DeepSeek Flash を設定」を開き、APIキーと予算を登録します。画面の文字・再生音の認識文・履歴・記憶の共有と、画面画像の共有は別々に同意してください。画像は初期オフです。Androidの権限と観察同意後は「一緒に過ごす」で開始します。完全オフライン設定は優先されます。

下部の「API」タブで、DeepSeek の推定費用（円）、今日の使用額、月末の予測、呼び出し回数、キャッシュヒット率、日別の費用、用途別の割合を月ごとに確認できます。金額は応答の使用量と公表単価、1 USD = 150円から計算した推定で、公式の請求額ではありません。使用量が返らなかった呼び出しは費用不明として扱います。

Phase 15基点には許可された再生音、SenseVoice、YAMNet、イベント駆動の認知処理が含まれます。Stage8/9/10の新規モデル重みは非同梱です。

## 開発・検証

必要環境は JDK 21（CIと同じ環境を推奨。Javaソース互換17、Gradle 8.10.2。JDK27は使用しない）、Android SDK 35、Build Tools 35.0.0 です。0.6 から NDK と CMake は不要です。

```bash
cd engawa
./gradlew :app:testDebugUnitTest :app:lintDebug :app:assembleDebug
# API 34+ の実機またはエミュレーターが接続済みの場合
./gradlew :app:connectedDebugAndroidTest
```

APK の出力先は `app/build/outputs/apk/debug/app-debug.apk` です。GitHub Actions のワークフローは、専用ブランチへの push、対象ファイルの変更を含む PR、または手動実行でビルドします。Actions の該当実行ページにある `Engawa-debug` の Artifact ZIP を展開すると APK を取得できます。デバッグ署名はビルド環境によって異なるため、異なる署名の APK を上書きインストールできない場合があります。必要な記憶を JSON に書き出してから既存版を削除してください。

通常の CI は単体テストと Android の回帰テストを実行します。最新の実行結果は [PROGRESS.md](PROGRESS.md) と [DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md) を参照してください。現在の main 最新 CI は PR #33 統合後の Engawa APK run `50729300988`（head `38c044b`、`debug-apk` / `upgrade-from-051` / `android-tests` success、`android-tests` 106 passed / 0 failed / 21 skipped、`release-signed-apk` はジョブ success だが鍵未登録のため署名 APK 未生成）です。ローカル検証は JDK17 全 JVM 153 suites / 852 tests / 0 failures / 0 errors / 0 skipped、lint 0 errors / 51 warnings、`compileDebugAndroidTestJavaWithJavac` 成功（コンパイルのみ）です。実機・実画面 OCR・人間評価・実 API は未実施です。[main 統合状態](MAIN_MERGE_READINESS.md)・[First Milestone チェックリスト](FIRST_MILESTONE_CHECKLIST.md) を参照。

画面観察の端末試験には専用の別アプリが必要です。`./gradlew -p tests/screen-fixture assembleDebug` で作成した APK をテスト端末にインストールし、Engawa のアクセシビリティサービスを有効にしたうえで `ScreenObservationTest` を実行してください。前提条件を満たさない場合、このテストはスキップされます。画面と AI 応答はテスト用であり、実ゲームや実 AI の理解精度を示すものではありません。
独立したエミュレーターでは `-e rebindFixtureService true` で、アプリのインストール後に Engawa のアクセシビリティサービスを有効化できます。他のサービスが有効な環境では、設定を維持したまま試験失敗を報告します。

モックモードでは、試験画面に `【模擬勝利】` がある場合に限りゲームの無言リアクションを返します。これは固定された試験用データであり、実ゲームの勝利認識ではありません。

## 既知の制約と次の段階

- 画像の理解は DeepSeek Flash Vision（同意時のみ）に依存します。通信できない時は OCR と画面構造だけを使います。Motorola edge 40 実機の速度・メモリ・発熱の測定は未実施です。
- 画面取得は Accessibility のウィンドウ撮影です。MediaProjection、画面動画、バックグラウンドでの永続キャプチャは未実装です。
- 観察の判断概要は短い分類とスコアを記録します。`remember` の候補は設定で許可した場合にパネルに表示し、ユーザーが選んだ候補だけを AI 推測として保存します。
- ボタン押下・対象欄へのテキスト入力や、送信・購入・削除・アカウント変更は実行対象外です。操作確認では Android のバックグラウンド起動制限や対象アプリ側の条件も適用されます。
- 標準素材53動作は統合済み。連続メッシュ描画、追加研究の大規模記憶・音声・ユーモアの候補は未統合です。
- 次の段階は Motorola 実機での長時間計測、v3 の反応と実 DeepSeek 応答の確認、継続利用する署名の決定、記憶候補のレビュー画面、ジェスチャー操作の対象検証強化です。


## 関連資料

[プロジェクト概要](../README.md) · [署名と APK の受け渡し](SIGNING.md) · [キャラクター仕様](CHARACTER_SPEC.md) · [開発記録](PROGRESS.md) · [ロードマップ](ENGAWA_ROADMAP.md) · [権利と配布](../RIGHTS_AND_DISTRIBUTION.md)
### 作品ごとの物語記憶（試験版）

設定で「鑑賞作品名・話数」を入力し「作品ごとの物語記憶を端末に保存」をオンにすると、登場人物・関係・出来事・未解決の疑問・感想を作品単位で端末に残し、翌日以降の再開や後の話数で参照します。推測は推測として保存し、見ていない場面や現在位置より先の内容は AI に渡しません。確認・削除は設定の「物語記憶と関係性の確認・削除」から行います。詳しくは [共同鑑賞](CO_VIEWING_SYSTEM.md) と [記憶技術の調査](MEMORY_RESEARCH.md) を参照してください。Phase 15 時点ではデータベースを schema v5 に更新しましたが（削除世代と永続回復）、現在の main（PR #29 `3a5ba66`）は schema v6 正本記憶へ更新済みです。

### 共同体験の日記と生活サポート（試験版）

設定 →「生活サポートと日記」で使います。「共同体験の日記を書く」をオンにすると、翌日に前の日の日記を、記録された出来事・感想・予想・利用時間の合計だけから東北イタコの言葉で書きます。日記画面で検索・訂正・削除でき、訂正した日は自動で書き直しません。作品や記憶を削除すると、そこから書いた文も消えます。

生活サポートは段階（オフ／控えめ／標準／しっかり）と就寝の目安を選び、「利用状況へのアクセスを許可」で Android の使用状況へのアクセスを許可すると動きます。利用時間は端末内だけで集計し、AI を呼びません。夜更かし、長時間の動画やゲーム、勉強中の脱線、休憩不足に声をかけ、勉強や目標の達成を褒めます。1日の回数と間隔に上限があり、「今日はもう注意しないで」と話すとその日は控えます。「明日は休み」で就寝の目安を1時間遅らせ、試験前の勉強は応援に変えます。詳しくは `.kiro/specs/daily-life/` を参照してください。

### 自発的な発言の判断と開発者向けの確認（試験版）

観察は端末内で画面と再生音の変化を判定し、意味のある出来事があった場合だけ AI に相談します。変化のない画面、利用者が話している間、再生音の会話中は話しません。AI の呼び出しは設定の「観察 AI の呼び出し上限（回/時）」で制限できます（既定40）。設定 → デバッグ情報 → 「AI の判断トレース」で判断の理由と回数を確認できます。詳しくは [共同鑑賞](CO_VIEWING_SYSTEM.md) を参照してください。

0.6 からは、この判断を自律人格エンジン v3 が行います（次節）。

### 自律人格エンジン v3（0.6、試験版）

研究ブランチで評価した v3（知覚・注意、思考と発話の分離、感情・欲求、意見、関心、話題生成、会話の流れ、行動選択、記憶と内省）を端末内の Java に移植しました。画面・音響イベント・活動の種類から、話す・身振りだけで反応する・お茶や休憩を始める・黙っている、を自分で選びます。53 種類の動作から選んだ動作は MascotTrack が再生します。

- **端末内のみ・通信できない時**：AI を呼ばず、表情・身振り・生活行動と、記憶や関心から作る定型の話題で反応します。
- **DeepSeek あり**：意味のある場面だけ AI に相談します（API タブの「自発的な会話」「画面・状況理解」「記憶・内省」に記録）。送信許可・画像送信の同意・予算上限・1時間の呼び出し上限は従来どおりです。
- **保存**：気分・関心・意見などは端末に保存し、常駐を止めても続きます。画面由来の文は「作品ごとの物語記憶を保存する」がオンの時だけ、ユーザーの入力文は「会話を端末に保存する」がオンの時だけ保存します。作品を削除するとエンジンの記憶からも消えます。
- **静かに過ごす**：自発的な発言を身振りだけにします。
- **以前の動きに戻す**：開発者設定「旧来の発話判断（0.5）を使う」。お試し（モック）モードも従来の判断を使います。

研究版との状態遷移の一致と、実機で未確認の点は [Phase 8 報告](PHASE8_REPORT.md) にあります。

記憶の編集画面では「この記憶を AI に渡さない」で削除せずに無効化できます。AI が作った記憶には「AI の推測」と確信度が表示され、AI にも推測として渡します。記憶画面の上部には、アプリ別に一緒に過ごした回数（関係性記憶）が表示され、消去できます。この版はデータベースを更新するため、以前の版に戻す場合は先に記憶を JSON で書き出してください。

評価方法と誤認例は [音声評価](AUDIO_EVALUATION.md) にあります。ビルド初回は curl で検証済み AAR を取得します。APK とデータのバックアップを確保してから更新してください。GitHub Actions の一時署名鍵は過去版と異なる場合があります。

## 統合認知ブランチの試し方

1. 設定の「キャラクターの詳細」で「小さな身振りの頻度」を100にする。「身体の動きの大きさ」と「感情表現の強さ」は別に調整できる。発話頻度は上がらない。
2. 常駐中にデバッグでゲーム勝利、敗北、視線、うなずき、音楽に揺れるを試す。仮表示でも動作し、目・耳・髪を部位ごとに動かすには対応 ZIP が必要。[素材仕様](CHARACTER_SPEC.md) を参照。
3. 再生音分類を使う場合だけ、設定の「共同体験」で YAMNet を取得して有効にする。初回約4.1 MB、分類時はオフラインで動作する。文字起こしには別途 SenseVoice が必要。ゲーム・動画の定期取得は任意。
4. 画面参照、観察、許可アプリを設定し、Android の再生音取得許可を与える。録音禁止アプリでは利用できない。外部への送信を避ける場合はモデル取得後に完全オフラインを有効にし、再生音の文脈共有をオフにする。音への視線反応には API キーは不要。
5. [評価と限界](AUDIO_EVALUATION.md)、[行動調停](CO_VIEWING_SYSTEM.md)、[開発状況](PROGRESS.md) を確認。LiteRT-LM と llama.cpp は研究用の比較試験のみ。0.6 から Android アプリは端末内 LLM を含まない。

### 個人用キャラクターを組み込む場合（既存互換方式）

engawa から、提供された ZIP と未作成の作業用ディレクトリを指定する。素材と生成した個人用 APK を公開しない。通常のビルドでは既存 PNG インポートと代替表示を利用できる。

```sh
python3 tools/stage-mascot.py "$HOME/engawa-webp512.zip" "$HOME/engawa-private"
./gradlew -PengawaPrivateAssets="$HOME/engawa-private" :app:testDebugUnitTest :app:lintDebug :app:assembleDebug
```

重ねて表示する権限を許可し、常駐を開始する。PNG 設定済みなら「キャラクター素材」で「取り込んだ PNG より内蔵 WebP を優先」を有効にする。会話パネルを閉じて「デバッグ情報」から動作を選択。観察は対象アプリを許可した場合のみ。連敗後の反応を試す場合はゲームモードで作品名を指定する。端末のホームを対象に含める場合も画面情報の共有範囲を先に確認する。画面端での位置調整は任意。


## Phase 12–15 の追加・運用注意

Phase 12–15 の追加・運用注意（履歴）: Phase 12 embodied、Phase 13認知、Phase 14 SHADOW・特徴量処理、Phase 15削除回復を統合した基点です。既定LEGACY、SHADOWデバッグ限定、DISTILLEDは封印。新しい挙動を実機・人手評価なしに有効化しないでください。PII検出は代表パターンであり、ユーザー入力の生保存・エクスポートは残ります。Phase 15 時点の schema は v5 でしたが、現在の main（PR #29 `3a5ba66`）は schema v6 正本記憶（`entries` / `derived_memories` / `deletion_tombstones`）へ更新済みで、PR #33 は schema 変更なしで再利用しています。[プライバシー報告](PRIVACY_HARDENING_REPORT.md)、[永続化報告](PERSISTENCE_RECOVERY_REPORT.md) を参照。旧リリースの v0.5.1-preview は互換試験のため保持。最新開発コードとは別です。


---

## Phase 18 — Long-Term Shared Memory Integration（PR #29 として main `3a5ba66` に統合済み。以下は履歴）

Branch `integration/phase18-canonical-memory` (PR #29; base `main` `11cde2a`, before-repair head `f046236`, P0 repair `233b0cc`); PR #29 merged into main as `3a5ba66`.
Schema v6 is the single memory ledger (`UnifiedMemoryLedger` delegates to Store v6; legacy narrative ledger
migrated once); durable SQLite postings/BM25 search; structured shared-experience memory
(`SharedExperienceMemory`); memory-grounded reflection/humor bridge (`MemoryCognitionBridge`); opt-in
cited context ≤3 items / 240 tokens gated by debug-only default-OFF `Phase18Flags`. P0 repair adds the canonical
`AutonomyHost` runtime path (unified controller, memory/reflection/humor/rejection writers, shared acoustic gate),
the PR #23 `PrivacySanitizer` phone→card rescan fix, 500-yen budget defaults (303 cents, 165 JPY/USD, always-on
DeepSeek guard, live remaining fraction), preserved `PersonalityEvolution`, and updated `QUALITY_FREEZE.md`.
No paid API/GPU/human evaluation/physical device/release/main merge by this docs task. PR #33 was merged to main as
`38c044b` (merge source head `470708d`; main CI run `50729300988` success), which adds the
Phase 19 Method C forward port and consent gate/withdrawal deletion on top of this schema v6 memory.
The docs-only reconciliation branch `t3/pr33-ci-integration-readiness` remains unmerged.
Reports: [CORE_PRODUCT_INTEGRATION_REPORT.md](CORE_PRODUCT_INTEGRATION_REPORT.md),
[SCHEMA_MIGRATION_REPORT.md](SCHEMA_MIGRATION_REPORT.md), [SHARED_EXPERIENCE_MEMORY_REPORT.md](SHARED_EXPERIENCE_MEMORY_REPORT.md),
[REFLECTION_AND_HUMOR_COMPARISON.md](REFLECTION_AND_HUMOR_COMPARISON.md), [MEMORY_INTEGRATION_REPORT.md](MEMORY_INTEGRATION_REPORT.md),
[API_BUDGET_REPORT.md](API_BUDGET_REPORT.md), [REGRESSION_REPORT.md](REGRESSION_REPORT.md), [FAILURE_CASES.json](FAILURE_CASES.json),
[REPRODUCE.md](REPRODUCE.md), and `quality/phase18/` (P0 evidence in `quality/phase18/p0-repair/`).
