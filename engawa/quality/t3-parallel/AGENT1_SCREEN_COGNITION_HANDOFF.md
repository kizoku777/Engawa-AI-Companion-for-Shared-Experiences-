# Agent 1 画面理解・認知担当 ハンドオフ（Phase 19）

- 役割: Agent 1「画面理解・認知担当」。Phase 19 の YouTube / X / Web 意味内容理解を、Stage 15 の時間文脈・記憶検索知見で改善し、PR #30 の CI 失敗を根本修正する。
- 使用モデル: `opencode/deepseek-v4.1-flash-free`（DeepSeek V4.1 Flash 1214 Free）。GPT-6.3 Astra は不使用。
- 作業 worktree: `C:\Users\junca\.t3\worktrees\engawa-dev\engawa-t3-backend-5f467fad8fda1664`
- ブランチ: `engawa/t3-backend`（`git switch -C engawa/t3-backend origin/integration/phase19-social-web-understanding`）
- 開始 SHA: `6708c257b6cf87ab6c0b1a36514e1d9e3122b54c`（基点 `origin/integration/phase19-social-web-understanding`）
- 作業開始時点: `git status --short` は空。`main`・他 worktree・他ブランチは変更しない。
- 実装開始前の状態: 本ファイル作成時点では製品コード・テスト・fixture は未変更。以下の Phase 0 事実を確定してから実装に入る。

## 1. Phase 0: 独立評価・監査（実装前）

### 1.1 PR #30 CI 失敗のローカル再現と根本原因
- CI 定義: `.github/workflows/engawa-android.yml` の `debug-apk` は `actions/setup-java@v5` で **Temurin JDK 21** を入れ、`engawa` で `./gradlew :app:testDebugUnitTest :app:lintDebug :app:assembleDebug` を実行する。
- ローカル既定 JDK は Microsoft OpenJDK 17.0.20.1。JDK 17 では `Phase19SocialWebTest` は 10/10 成功し、CI 失敗が再現しなかった。
- ローカルの Gradle 管理 JDK `C:\Users\junca\.gradle\jdks\eclipse_adoptium-21-amd64-windows.2`（Temurin 21.0.7）を `JAVA_HOME` にして同テストを `--rerun-tasks` で実行し、CI と同一の 2 件失敗を再現した。
  - `xDistinguishesAuthorQuoteReplyAdThreadContextAndDuplicates`: line 131 `QUOTE` ロール断言が失敗。
  - `webDistinguishesHeadingBodyAdRelatedClaimsEvidenceAndReadRange`: line 190 `RELATED` ロール断言が失敗。
  - 結果: 10 tests, 2 failed（JDK 17 では 10/10 成功）。再現ログは作業外の一時領域 `C:\Users\junca\AppData\Local\Temp\opencode\p19-repro-jdk21.log`。
- 根本原因: `SocialWebScreenEngine.java` の L159, L162, L163, L166, L167 にある `\b`。JDK 19 以降は `\b` が ASCII 語境界に変更され、CJK トークン（`関連記事`・`返信先`・`引用元` 等）の直後に置かれた `\b` は、後続が空白・句読点・文字列末端（いずれも ASCII 非語文字）だと成立しなくなる。JDK 17 の Unicode 語境界では CJK が語文字だったため成立していた。英語・CJK 双方で意図しない過剰一致を避ける明示的前読みへ置換し、回帰テストを追加する。テストの削除・skip・断言緩和・fixture 改ざんでは隠さない。

### 1.2 Phase 19 評価資産の独立確認（改善前ベースライン）
- 対象: `engawa/quality/phase19/SCORECARD.csv`, `scorecard.json`, `DATASET_MANIFEST.json`, `legacy_vs_phase19.json`, `EXPERIENCE_COMPARISON.generated.json`、評価器 `Phase19ScreenUnderstandingEvaluation.java`、fixture `app/src/test/resources/phase19/screen_understanding_eval.json`、fixture 生成器 `tools/phase19/build_screen_eval_fixture.py`。
- fixture: 588,069 bytes、SHA-256 `0ab0c487ead4ea93f3a312bb1db238df5c2567217114f8e9aa5b48e7864cd2f1`。Stage 2 の実画面 DOM プロキシ AX + 研究 OCR から 84 画面（各ドメイン 28）を選び、回答可能 420 問・回答不能 96 問。参照ラベルは **DOM 由来の弱参照**であり人間 GT ではない。fixture の期待値・弱参照ラベルは改ざんしない。
- 評価種別: JVM の製品エンジン（`SocialWebScreenEngine` / `UnifiedPerceptionRouter`）によるオフライン評価。**ネイティブ Android の Accessibility/ML Kit、実機、人間評価、実 API ではない**。`evaluation_kind` に明記済み。
- 改善前スコア（JDK 17 で確認、fixture 正本は不変）:
  - `x_sns`: answerable **0.8357**（key_point 0.6071 = 34/56、title 0.9643、その他 1.0）、unanswerable abstain **1.0000**（32問）。
  - `youtube`: answerable **0.8993**（key_point 0.7455 = 41/55、その他 1.0）、unanswerable abstain **1.0000**（32問）。
  - `web`: answerable **0.9286**（key_point 0.8214 = 46/56、その他 1.0）、unanswerable abstain **1.0000**（32問）。
  - `all_domains_90pct_each = false`。revisit suppression: Phase 19 84/84 = 1.0、Phase 16 LEGACY 0/84。consultation distribution: 84 件すべて `DEVICE_ONLY`（base 画面）。
- 失敗 40 件の内訳: x_sns key_point 22 + title 1、youtube key_point 14、web key_point 3。失敗例の大半は、DOM 弱参照の `important_lines` にタイムスタンプ・ハンドル・閲覧数/いいね数・「nothing else has been added...」・共有 UI・OCR 結合崩れなどのメタ/UI 行が含まれる一方、製品エンジンが契約どおりそれらを META/NAV/RELATED 等へ分離し、本文の要点を返したことによる。弱参照を正解扱いしてメタ行を要点へ戻すことはしない。実際に本文の抽出・順位付け・記事/投稿ユニット・根拠対応で改善可能な失敗を分離して扱う。

### 1.3 Stage 15 研究の読み取り（他ブランチは読み取りのみ）
- 出典: `origin/research/stage15-semantic-experience-understanding` の `research/stage15-semantic-experience-understanding/{X_CONTEXT_UNDERSTANDING_REPORT,YOUTUBE_TEMPORAL_UNDERSTANDING_REPORT,WEB_SEMANTIC_UNDERSTANDING_REPORT,MEMORY_RETRIEVAL_REPORT,ANDROID_INTEGRATION_HANDOFF,FINAL_REPORT}.md`。コード・重みは変更・同梱しない。
- 動画: 文脈窓 5s .574 → 30s .842 → 2m .921 → 5m .950。タイムスタンプ付き窓・過去区間参照・`available_ms`・未来/範囲外の棄権が有効。長尺は検索併用。
- SNS: 単一画面 OCR でなく著者・スレッド・引用先・ハッシュタグ・過去関連投稿の文脈。記憶検索は **tombstone を検索前に適用**。cross-post memory は B 0.000 → C 1.000。失敗時棄権 1.000。
- Web: 記事本文を文/段落ユニットに分け、タイトル・見出し・中心文・根拠文・既読範囲を分離。多言語の語彙+h足りる範囲のローカル検索。重要カバレッジ K12 は Stage 2 .601 → .707 で 90% 未達（正直に未達のまま）。
- 安全・棄権: 入力テキストは信頼できないデータ。注入・PII・私有/認証情報・未来/範囲外は隔離または棄権。追加モデル重みは 0 bytes（蒸留・大型 reranker 不採用）。端末に追加モデルを常駐させない。
- 本ブランチ（PR #30）は **Store v5 / Phase 16 派生台帳**であり、v6 canonical memory（PR #29 系）は存在しない。Stage 15 の記憶検索接続は既存 `Store` / `CompanionMemory` / `UnifiedMemoryLedger` / `UnifiedMemoryIntegration` の公開 API 範囲で実装し、v6 接続は handoff の契約提案に分離する。既存 SQLite 記憶基盤の再実装・並列記憶・新規 DB スキーマは作らない。

## 2. 対象ファイルと非対象ファイル

### 編集対象（予定）
- `engawa/app/src/main/java/dev/muse/plus/SocialWebScreenEngine.java`
- `engawa/app/src/main/java/dev/muse/plus/SocialWebExperienceBridge.java`
- `engawa/app/src/main/java/dev/muse/plus/Phase19Flags.java`（必要時のみ。原則は触らない）
- `engawa/app/src/test/java/dev/muse/plus/Phase19SocialWebTest.java`
- `engawa/app/src/test/java/dev/muse/plus/Phase19ScreenUnderstandingEvaluation.java`
- 必要な新規純 Java ヘルパー（`dev.muse.plus` 配下、Stage 15 時間文脈・根拠・検索アダプタ等。固有名で 1 クラス 1 責務）
- 追加テスト（`dev.muse.plus` 配下）および必要な独立評価ケース
- `engawa/quality/phase19/*`（評価器が生成する scorecard 等。改善後スコアを正直に反映）
- `engawa/quality/t3-parallel/AGENT1_SCREEN_COGNITION_HANDOFF.md`（本ファイル）
- 必要時のみ `engawa/tools/phase19/*`（fixture 期待値そのものは変更しない）

### 編集禁止
`UnifiedPerceptionRouter.java`, `UnifiedExperienceController.java`, `MuseOverlay.java`, `ScreenAccess.java`, `Store.java`, `CompanionMemory.java`, `SharedExperienceMemory.java`, `UnifiedMemoryLedger.java`, `AutonomyHost.java`, `Phase17*`, `Phase18*`, `MemoryCognitionBridge.java`, `README*`, `PROGRESS.md`, `DEVELOPMENT_STATUS.md`, `MASTER_INTEGRATION_MATRIX.csv`, `RESEARCH_STATE.json`, `API_BUDGET_REPORT.md`, `QUALITY_FREEZE.md`、他 worktree。
既存 fixture `screen_understanding_eval.json` の期待値は改ざん禁止（ハッシュ維持）。共通 I/F 変更が必要になれば実装せず handoff に差分案を記載する。既存 SQLite v5 記憶基盤を再実装・並列記憶を作らない。

## 3. 検証計画
1. JDK 21（Temurin 21.0.7）で `Phase19SocialWebTest` を `--offline --no-daemon --rerun-tasks --console=plain` 実行し、CI 再現失敗の解消と全追加テスト成功を確認。
2. JDK 17（既定）でも同じく `--rerun-tasks` で実行し、両 JDK で一致することを確認。
3. 評価器を実行して `quality/phase19` を再生成し、改善前後を同じ fixture・同じ proxy 条件で比較。改善していない指標・弱参照ラベルの汚染・実機未検証を隠さない。必要なら独立評価ケース（別テスト）を追加し、弱参照/実機未検証を明記。
4. 実 API 呼び出し 0、エミュレータ不使用、JVM テスト限定。有料 API・新規モデル学習/ダウンロード・新規外部依存なし。
5. 変更を論理コミットに分割し、`git push -u origin engawa/t3-backend`（force push 禁止、main への push/merge 禁止）。終了 SHA・変更ファイル・テスト実結果・scorecard 前後を本ファイルと最終報告に記録。

## 4. リスクと対策
- **JDK 間の正規表現差**: `\b` を ASCII 固定の明示的前読みへ置換し、JDK 17/21 の両方で英語の部分語（例 relatedness / quotation）に過剰一致しないこと、CJK 末尾・句読点・コロンで一致することをテスト。
- **fixture 過学習**: 期待値は変更せず、汎用の役割分離・時間窓・記事/投稿ユニット・根拠ID・棄権のルールとして実装。固有名・画面ID・特定文字列への特例は禁止。独立評価ケースで別入力の挙動を確認。
- **弱参照の汚染**: メタ/UI 行を key_point に戻すと score は上がるが製品契約違反。上がった指標が何に由来するかを failure examples とともに正直に報告。
- **tombstone と検索**: 既存 `UnifiedMemoryLedger.liveDerived` は tombstone を除外する。検索アダプタでは削除 ID/ハッシュを検索前に判定・除外し、削除後復活 0 をテスト。既存 API の内部変更はしない。
- **v5 と v6 の差**: 本ブランチに v6 canonical memory が無いため、v6 接続は提案/アダプタ境界のみに留め、存在しない型やテーブルへ依存しない。
- **安全な棄権**: 将来/範囲外・欠損・支持不足・注入・PII は推測で補わず棄権/隔離。既存 `PrivacySanitizer` / `Rules.redact` / `AutonomyPerception` を再利用し、新規 PII 判定器を乱造しない。
- **相談ポリシー**: 高確信は DEVICE_ONLY、重複は SILENT、低確信/長文のみ制限付き相談。120/h 上限・既存 consent/budget ゲートは維持し、テストで確認。相談削減のためだけに誤答を許さない。
- **API・モデル追加禁止**: すべて純 Java ローカル。新規依存・重みなし。

## 5. 実装内容（完了）

### 5.1 PR #30 CI 失敗の根本修正
- `SocialWebScreenEngine.java` の `TIME_AMPM`, `RELATED_HEADER`, `RELATED_LINE`, `REPLY_CUE`, `QUOTE_CUE` から `\b` を除去し、CJK 後は明示的な終端/区切り先読み、英語は ASCII 非語文字先読みに変更。JDK 17/21 で同一挙動。
- `Phase19SocialWebTest` に CJK の返信/引用/関連ヘッダ（コロン付き含む）と英語部分語の過剰一致防止テストを追加。

### 5.2 意味理解・重要点・時間文脈・棄権
- 新規 `Stage15TemporalContext.java`（純 Java、追加重み 0・追加依存 0）:
  - Stage 15 の時間窓 5s / 30s / 2m / 5m、5 分超での文脈リセット判定、タイムスタンプの動画長・視聴範囲チェック。
  - 記事/投稿ユニットの実質性判定（URL のみ、ハッシュタグ/ハンドルのみ、時刻のみを要点から除外）、文分割ユニット、compact 重複除去、行 ID による根拠照合。
- `SocialWebScreenEngine.java`:
  - 要点候補は注入行・意味のない単位を除外し、重複除去と実質長（URL/タグ/ハンドルを除く長さ）で順位付け。タイトルと行 ID は維持。
  - 注入行と既知動画長を超える時刻行は `META` として隔離し、本文・要点・主張・記憶・スレッド文脈へ混入させない（`sw_injection_quarantined`, `sw_time_out_of_range`）。
  - 主張文は文単位ヘルパー経由。前回観測との差から `sw_temporal_window=5s|30s|2m|5m`、5 分超の蓄積リセット `sw_temporal_context_reset` を記録。
  - 高確信は `DEVICE_ONLY`、重複は `SILENT` を維持。オフライン/端末限定モードの低確信・長文は `SILENT`（`offline_or_device_only_no_cloud`）とし、120 回/時の相談枠を消費しない。
  - YouTube/Web の利用者向け画面外 UI 文言（`Share on Mastodon`, `Expand this post`, `Show this thread`, `nothing else has been added to the conversation yet.`）をナビ/クロームとして分離。
- `SocialWebExperienceBridge.java`:
  - 要点・主張は観測行 ID に行が存在し注入でない場合のみプロンプト/反応/記憶に使用。
  - `uncertain`（帰属・内容・出典不足）では `localReaction` と `memorySummary` を棄権（空）し、プロンプトに確信不足を明記。
  - 既存 `Store.relatedCandidates(query)` と `Store.narrative()` / Phase 16 ledger を使う `memoryRecallHint` を追加（新規 DB/スキーマ/並列記憶なし）。

### 5.3 Stage 15 記憶検索アダプタ（v5 既存 API 範囲）
- 新規 `Stage15MemorySearchAdapter.java`: `Store` 行 JSON（`id, kind, body, source, weight, updated, confidence, disabled`）と `NarrativeMemory.Persistence` の ledger を受け取り、**検索・スコアリング前に tombstone を適用**（削除 source id、削除テキストハッシュ、無効行、注入行を除外）。`UnifiedMemoryLedger.liveDerived` の live 派生記録も出典付きで統合し、同一本文は重複排除。結果は `Rules.redact` 済み、根拠に `entry:<id>` 等を付与。
- 空クエリは想起しない。v6 canonical memory は本ブランチに存在しないため実装せず、以下を統合担当への契約提案とする:
  - 既存アダプタ境界に `TombstoneOracle { boolean isSourceDeleted(String); boolean isTextHashDeleted(String); }` と `CandidateProvider { List<Candidates> liveRows(query, work); List<Derived> liveDerived(now); }` を置き、v6 側は tombstone を検索前に `isSourceDeleted/isTextHashDeleted` で除外する実装を差し込む（v5 は既存 `UnifiedMemoryLedger.isSourceDeleted/isTextDeleted/liveDerived` で充足）。
  - v6 の `available_ms` / 時間窓検索は `Stage15TemporalContext.windowFor/timestampInBounds` を境界判定に再利用する。新規スキーマや重み追加は不要。

## 6. テスト実結果（実測）
- JDK 21（Temurin 21.0.7、`--offline --no-daemon --rerun-tasks --console=plain`）:
  - `Phase19SocialWebTest` 13 件 + `Phase19Stage15CognitionTest` 3 件 = **16 tests / 0 failures / 0 errors / 0 skipped**。
  - 修正前は JDK 21 で `Phase19SocialWebTest` 10 件中 2 件失敗（line 131 QUOTE / line 190 RELATED）。JDK 21 で解消確認。
- JDK 17（Microsoft OpenJDK 17.0.20.1）: 同 16 件 **0 failures / 0 errors / 0 skipped**。
- 全 JVM テスト（JDK 17、`--rerun-tasks`）: **133 suites / 703 tests / 0 failures / 0 errors / 0 skipped**。
- 実 API 呼び出し 0 回、エミュレータ未使用、fixture 改ざん・テスト削除/skip/断言緩和なし。実テスト XML と評価再生成物は `engawa/quality/t3-parallel/agent1/` に保存（共通 `engawa/quality/phase19/*` の追跡ファイルは HEAD のまま）。

## 7. 評価スコア改善前後（JVM プロキシ、同じ fixture・同じ条件）
| ドメイン | 改善前 answerable | 改善後 answerable | 改善前後の key_point | unanswerable 棄権 |
|---|---:|---:|---:|---:|
| x_sns | 0.8357 | 0.8357 | 0.6071 (34/56) 同一 | 1.0000 |
| youtube | 0.8993 | **0.9137**（+0.0144） | 0.7455 (41/55) → **0.7818 (43/55)** | 1.0000 |
| web | 0.9286 | 0.9286 | 0.8214 (46/56) 同一（内訳で一部入替） | 1.0000 |
- `all_domains_90pct_each = false` のまま。revisit suppression は Phase19 84/84=1.0（Phase16 LEGACY 0/84）。base 画面 84 件の相談分布は全件 `DEVICE_ONLY`。
- **誇張しない注記**: fixture は Stage 2 の DOM 弱参照＋研究 OCR であり、人間 GT/実機/実 API ではない。残る key_point 失敗の大半は、弱参照 `important_lines` にタイムスタンプ・著者ハンドル・閲覧/いいね数・空スレッド通知・OCR 崩れが混入している一方、製品エンジンが契約どおりメタ/UI を分離したことによる。弱参照に合わせてメタ行を要点へ戻す改ざんはしていない。YouTube の +2 件は要点ユニットの実質性・重複・実質長順位付けによるもので、特定画面・ID の特例ではない。Web の同率は要点ユニット選択変更による成功/失敗の入替を含む。

## 8. 未解決事項・統合担当への提案
- 90% 目標は未達（スコアは上記のとおり正直に記録）。残りは弱参照ラベルの汚染が主因であり、人間ラベル付き held-out セットと実機 AX/ML Kit 取得での再評価が必要。
- PR #30 は `main`（3a5ba66、PR #29 マージ後）と CONFLICTING。競合解消・Phase 20 統合は本担当では実施せず統合担当へ委ねる（`main` は未変更）。
- v6 canonical memory（PR #29）は本ブランチに無いため、上記アダプタ契約提案を統合担当が v6 実装へ接続する必要がある。既存 `Store`/`CompanionMemory`/`UnifiedMemoryLedger`/`UnifiedMemoryIntegration` は未変更。
- ネイティブ Android（AccessibilityService/ML Kit）。実機・エミュレータ検証、実 DeepSeek API、有料 API、新規モデル/重みは一切実施していない。

## 9. 完了時メタ情報
- 終了時使用モデル: `opencode-go/deepseek-v4.1-flash`（DeepSeek V4.1 Flash 1214 / OpenCode Go 契約内利用枠）
- 開始 SHA: `6708c257b6cf87ab6c0b1a36514e1d9e3122b54c`
- 変更ファイル:
  - `engawa/app/src/main/java/dev/muse/plus/SocialWebScreenEngine.java`
  - `engawa/app/src/main/java/dev/muse/plus/SocialWebExperienceBridge.java`
  - `engawa/app/src/main/java/dev/muse/plus/Stage15TemporalContext.java`（新規）
  - `engawa/app/src/main/java/dev/muse/plus/Stage15MemorySearchAdapter.java`（新規）
  - `engawa/app/src/test/java/dev/muse/plus/Phase19SocialWebTest.java`
  - `engawa/app/src/test/java/dev/muse/plus/Phase19Stage15CognitionTest.java`（新規）
  - `engawa/quality/t3-parallel/AGENT1_SCREEN_COGNITION_HANDOFF.md`
  - `engawa/quality/t3-parallel/agent1/`（新規検証記録・再生成スコア）
- push 先: `origin/engawa/t3-backend`（force push なし。最終コミット SHA は最終報告を参照）
