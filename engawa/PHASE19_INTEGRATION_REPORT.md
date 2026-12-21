# Phase 19 — Social & Web 画面理解の最新 main 前方移植・統合レポート

- **担当:** cycle 1 / 担当 2（Issue #26 / P1 / Agent 1 画面理解・認知・知覚）
- **ブランチ:** `t3/phase19-screen-understanding`（基点 `origin/main` = `3a5ba66` / PR #29 Phase 18 canonical memory 統合済み）
- **実装モデル:** `opencode-go/deepseek-v4.1-flash` 固定
- **制約:** 有料 API 0 回、GPU なし、新規外部依存 0、新規通常ユーザー設定 0、新規 DB テーブル/列/schema 変更 0、`Store.java` / `SharedExperienceMemory.java` 変更なし
- **注意:** 本レポートの数値は **固定オフライン JVM DOM-proxy fixture 上のプロキシ評価** であり、実機 Motorola edge 40・実画面 Accessibility/ML Kit OCR・実データ・人間ラベル/人間評価・実 DeepSeek API 請求の達成ではない。Issue #26 の正式受入完了や公開可を主張しない。

> **最新状態（2026-12-21、round 2 レビュー反映）:** PR #33 `t3/integrate-approved-engawa-work` は 2026-12-21T04:36:37Z に **main へ MERGED**（merge commit `38c044baf6055791f667dd92d2d71b284ea43e3b`、merge元 head `470708dc9fe14332a14daa6cfc8ad8c8ca8f2ed4`。PR は `state=MERGED`, `isDraft=false`）。main 最新 CI は **Engawa APK run 50729300988**（head `38c044b`、conclusion success、updated 2026-12-21T04:43:56Z）で `debug-apk` / `upgrade-from-051` / `android-tests` success（Android 15 emulator-5556、**106 passed / 0 failed / 21 skipped**、screen fixture passed、periodic captions passed）。`release-signed-apk` はジョブ success だが継続署名鍵 Secrets 未登録のため **署名 APK 未生成**（PR checks rollup では `release-signed-apk` / `eval` は skipped 表示）。マージ前履歴: PR #33 head `470708d` の run `50695173604` は success、別 workflow `eval` run `50695169754` skipped。ローカル JDK17 全 JVM **153 suites / 852 tests / 0 failures / 0 errors / 0 skipped**、`lintDebug` 0 errors / 51 warnings、`assembleDebug`・`compileDebugAndroidTestJavaWithJavac` 成功（ローカル計装はコンパイルのみ）。プロキシ参考値は X 132/140=0.9429、YouTube 131/139=0.9424、Web 134/140=0.9571、棄権 32/32 各、再訪 84/84 のまま（固定 JVM DOM-proxy fixture のみ）。**実機 Motorola edge 40・実画面/OCR・人間ラベル/人間評価・実 DeepSeek API・Issue #26 正式受入は未実施（0件）**。以下 §1〜§6 は初回前方移植時の履歴であり、最新の受入状況は [SCREEN_UNDERSTANDING_ACCEPTANCE.md](SCREEN_UNDERSTANDING_ACCEPTANCE.md)・[FIRST_MILESTONE_CHECKLIST.md](FIRST_MILESTONE_CHECKLIST.md)・[MAIN_MERGE_READINESS.md](MAIN_MERGE_READINESS.md) を参照。
>
> **Cycle 1〜4 での更新:** Cycle 1 で `t3/fix-phase19-ci-regressions`（CJK cue 境界の JDK17/21 修正と計装テスト修正）および `t3/narrative-diary-consent-cleanup`（`Store.applyConsentScope` の画面観測・派生・索引・ミラー・日記/adaptation 出典単位削除）を統合。Cycle 2 で同意撤回 adaptation purge・Phase 18 memory context 回収、Cycle 3 で fixture/TOMBSTONE/逆包含精度修正、Cycle 4 で fixture generation 行修正・CI 証跡・C2-F03 同意 UI ラベル限定（`CONSENT_UI_LABEL`）を統合し、PR #33 として main `38c044b` にマージされた。Method C は main 上の分類 B（debug 限定 opt-in / LEGACY 既定）。本docs-only正本化ブランチ `t3/pr33-ci-integration-readiness` は未マージ。

## 1. PR #30 成果の前方移植（再実装なし）

PR #30（`origin/integration/phase19-social-web-understanding` / 基点 `11cde2a`）の Method C 成果を、最新 main `3a5ba66` に前方移植した。

- そのまま再利用/移植:
  - `Phase19Flags`（LEGACY 既定、release は常に LEGACY へ fail-closed、SHADOW は数値/短コード診断のみ、EXPLICIT_OPT_IN は debug + 明示同意時のみ）
  - `SocialWebScreenEngine`（Stage 2 C 構成 + Stage 14 ルールの純 Java エンジン）
  - `SocialWebExperienceBridge`（フレーム変換・プロンプトヒント・ローカル発話・記憶要約）
  - `ScreenAccess` の構造化 AX ノード / ML Kit OCR 行 / タイトル / URL 候補（既存 OCR を再利用、新規 OCR/ASR なし。既存 Frame コンストラクタ互換維持）
  - `UnifiedPerceptionRouter` の Phase 19 入力/Plan 拡張、`UnifiedExperienceController` の `screen_understanding` ローカル発話と相談ポリシーによる API 抑止
  - 固定評価 fixture `screen_understanding_eval.json`（X 140 / YouTube 139 / Web 140 回答可能、回答不能 各 32）と評価器
- main 差分への適応:
  - PR #30 が触っていた `Store.java` は編集せず、最新 main の **schema v6 正本記憶** を再利用するよう `SocialWebExperienceBridge` を変更。
  - `MuseOverlay` は PR #29 で `UnifiedExperienceController` を持たないため、Phase 19 の実行は `AutonomyHost` の正本 v3 経路へ統合（重複コントローラなし）。
  - `UnifiedPerceptionRouter` の共有 `Stage11AcousticGate` コンストラクタ、`UnifiedExperienceController` の `humorResult` 経路は維持。

## 2. 正本記憶・AutonomyHost 統合

- `UnifiedPerceptionRouter.Plan` に Phase 19 の Observation を付与し、`UnifiedExperienceController` が `screen_understanding` の根拠付きローカル発話または SILENT/IGNORE を返す。DEVICE_ONLY/SILENT 相談では既存エスカレーションの API 呼び出しを追加で抑止する（制限方向のみ）。
- `AutonomyHost` の単一 v3 経路（`MuseOverlay` → `AutomationHost.observe` → `step` → `unifiedDecision`）へ Phase 19 を接続:
  - **LEGACY:** 既存コードパス不変（`Plan.socialWeb()` 非付与、記憶書込みなし）。
  - **SHADOW:** 専用 `phase19Shadow` エンジンで観測し `Phase19Flags` の数値/短コードカウンタのみ更新。判断・記憶・予算・API・身体・DecisionTrace を変更せず書込み 0。
  - **EXPLICIT_OPT_IN:** debug + 明示同意時のみ unified 経路を有効化（Phase 16 `EXPERIENCE` フラグが OFF でも Phase 19 単独で動作）。`observe` 同意 + `narrativeMemory` 同意 + 許可アプリ + 非重複観察のときだけ、既存 `Store.addDetailedAt`（schema v6 既存 API）で正本記憶へ保存:
    - `kind=episode`, **`source=screen19`**, **`event_key=shared:<kind>:obs_*`**（例 `shared:web:obs_...` / `shared:video:obs_...`）
    - 要約は最大 900 字程度で、**カテゴリ・言語・欠損フィールド・出典・読了/視聴範囲・要点/主張の出典 ID** を含む。広告・ナビ・コメント・関連記事・生 handle は含めない。
    - 同一イベントキーは冪等、10 秒後再訪はエンジンで重複抑制され記憶されない。
    - `SharedExperienceMemory.recall` が解釈できる `shared:<kind>:` 名前空間に揃え、Store の `delete` / `deleteWorkEntries` 連鎖（派生・tombstone・検索索引）に乗る。
- 同意撤回:
  - Phase 19 行は `source=screen19` かつ `event_key=shared:<kind>:obs_*` として識別可能（他タスクの Store 同意撤回削除対象契約に整合）。
  - `MuseOverlay.clearNarrativeConsent()` から `SocialWebExperienceBridge.forgetScreenMemories` を呼び、ライブ UI 経路では `Store.delete` 連鎖で削除する。
  - **未解決:** 編集対象外の `Store.java` の `withdrawNarrativeConsent()` 自体は本ブランチ時点で `shared:*` / `source=screen19` 行を削除しない（並行 Store 担当の契約待ち）。`Store.java` は変更していない。

### 2.1 レビュー指摘（cycle 1 round 1）修正

- **タイトル経路の PII/注入隔離:** `ScreenAccess.captureLayout` は window title を `Rules.redact` で PII 除去し、`SocialWebScreenEngine.observe` は pageTitle/windowTitle を AX/OCR 行と同じ `rawOf`（`AutonomyPerception.sanitize` + `Rules.redact` + handle 匿名化）に通してから title/attribution/claims/要約/発話へ使用する。タイトル由来の注入は `injectedAny` に反映され `injectionQuarantined=true` / `sw_injection_quarantined` になる。`localReaction` / `promptHint` / `memorySummary` の出力にも `Rules.redact` を適用し、生 PII・生 handle・注入文が発話/DecisionTrace/記憶に出ないことを JVM テストで確認した。
- **画面観察同意ゲートの fail-closed:** `SocialWebScreenEngine.observe` は `Input.observe=false` で空の `blockedObservation`（content なし、`Consult.SILENT`、`sw_consent_denied`）を返し、title/URL も読まない。`UnifiedPerceptionRouter.plan` は `in.observeAllowed=false`（または構造化入力の `observe=false`）で Phase 19 を起動せず `socialWebActive=false` / `socialWeb=null` / `phase19_consent_required` / cloudText・cloudImage false とし、`SocialWebExperienceBridge` の promptHint/localReaction/memorySummary は同意拒否 Observation で空を返す。Controller も `screen_understanding` 発話・API 呼び出しを行わないことを JVM テストで確認した。

## 3. key_point 抽出改善

`SocialWebScreenEngine` に決定的な重要行選択ルールを追加・調整した（捏造・補完なし、逐語行のみ、棄権床維持）。

1. `MAX_LINES` を 60 → 120 に拡張し、AX ノードが多い画面でも後段の既存 OCR 行が切り捨てられないようにした。
2. OCR 重複除去 `duplicatedOcr` を「長さが同程度」の重複に限定し、AX の短い1ノードを含むだけの長い複合 OCR 行（著者一覧・日時・フッター等）を誤削除しないようにした。
3. 重要行スコア `importantScore` を追加: 長さ（160 字上限）に役割ボーナス（HEADING/DIALOGUE/SUBTITLE/BODY）、OCR 補正、純ハッシュタグ羅列・単調ノイズへの減点。Mastodon メタ行・YouTube 視聴回数行は役割ベースで本文から分離したまま、逐語観察行としてのみ扱う。
4. `isDuplicatePoint` でタイトル・重複 AX エコー・包含断片を畳み込み、最大 8 要点で多様性を確保。
5. 多言語（ja/en/zh-Hant/zh-Hans）判定・URL/タイトル正規化・handle 匿名化・注入隔離・PII redact は既存ルールを維持。

## 4. プロキシ評価結果（改善前後）

固定 fixture（84 画面、回答可能 X 140 / YouTube 139 / Web 140、回答不能 各 32）を製品クラス `UnifiedPerceptionRouter` / `SocialWebScreenEngine` で評価。**実機・人間評価・実 API ではない。**

| 分野 | 改善前 (PR #30) | 改善後 | 正答率 | 回答不能棄権 | 改善前 key_point | 改善後 key_point |
|---|---:|---:|---:|---:|---:|---:|
| X / SNS | 117/140 (0.8357) | **132/140** | **0.9429** | 32/32 = 1.0000 | 34/56 (0.6071) | **49/56 (0.8750)** |
| YouTube | 125/139 (0.8993) | **131/139** | **0.9424** | 32/32 = 1.0000 | 41/55 (0.7455) | **47/55 (0.8545)** |
| Web | 130/140 (0.9286) | **134/140** | **0.9571** | 32/32 = 1.0000 | 46/56 (0.8214) | **50/56 (0.8929)** |
| 3 分野同時 90% | 未達 | **プロキシ達成** | — | — | — | — |

- 再訪重複抑制: Phase 19 **84/84 = 1.0000**（Phase 16 LEGACY 0/84）。
- 旧 Phase 16 LEGACY 同一問題正答率: X 0.4429 / YouTube 0.4820 / Web 0.4357（悪化なし）。
- 分野別言語別（改善後）:
  - X: ja 35/35, en 52/60 (0.8667), zh-Hant 35/35, zh-Hans 10/10
  - YouTube: ja 35/35, en 34/34, zh-Hant 28/35 (0.8000), zh-Hans 34/35 (0.9714)
  - Web: ja 30/35 (0.8571), en 35/35, zh-Hant 34/35, zh-Hans 35/35
- 分野別 type 別（改善後）:
  - X: category 1.0000 / attribution 1.0000 / title 0.9643 / key_point 0.8750
  - YouTube: category 1.0000 / attribution 1.0000 / title 1.0000 / key_point 0.8545
  - Web: category 1.0000 / attribution 1.0000 / title 1.0000 / key_point 0.8929
- 失敗例 22 件を `scorecard.json` の `answerable_failure_examples` に保持。残存失敗は主に weak-reference 側のノイズ（X のタイムスタンプ行、Mastodon の「会話未追加」行、YouTube の視聴回数/生 handle 参照、日本語 OCR の破損参照）で、捏造で埋めず棄権/未一致のまま記録した。
- 証跡: `engawa/SCORECARD.csv`、`engawa/quality/autonomous/cycle-1/agent-2/phase19/{scorecard.json,SCORECARD.csv,legacy_vs_phase19.json,EXPERIENCE_COMPARISON.generated.json}`

## 5. 検証実行（正確な件数）

- JVM 全回帰: `.\gradlew.bat --offline --no-daemon :app:testDebugUnitTest`
  - **151 suites / 818 tests / 0 failures / 0 errors / 0 skipped**
  - うち `Phase19SocialWebTest`: **13 tests / 0 failures**（round 1 修正のタイトル PII/注入隔離・observe 同意 fail-closed テスト 2 件を含む）
- `:app:compileDebugAndroidTestJavaWithJavac`: 成功（`Phase19SocialWebDeviceTest` の2テストを含む。コンパイルのみ）
- `:app:compileReleaseJavaWithJavac`: 成功（release は Phase19Flags が常に LEGACY へ解決）
- Android 計装テスト実行: **未実施**。サイクル指示「Android エミュレーターは使わない」に従い、専用 AVD / 実機での `connectedDebugAndroidTest` は実行していない（`unresolved` に申し送り）。
- 有料 API 0 回、GPU なし、新規依存 0。

## 6. 未解決・統合担当への申し送り（初回前方移植時点の記録。最新は §7）

1. **Android 計装テスト未実行（初回時点）:** `Phase19SocialWebDeviceTest` はコンパイル済み。その後 Cycle 1 以降で計装 fixture を修正し、PR #33 マージ前 run `50695173604` および main マージ後 run `50729300988` の `android-tests`（Android 15 エミュレーター、106 passed / 0 failed / 21 skipped）で成功を確認した。ただし**実機 Motorola edge 40 では未実行**であり、実機で ON の実 v3 経路保存・`Store.delete`/`deleteWorkEntries`/同意撤回・SHADOW 書込み 0 を確認する必要がある。
2. **Store 同意撤回の直接契約（更新済み）:** 初回時点の未解決事項は Cycle 1 の `t3/narrative-diary-consent-cleanup`（`67eddca`）および Cycle 2/3/4 の修正により PR #33 で解消済み。`Store.applyConsentScope` が `source=screen19` / `shared:<kind>:obs_*` 行と派生・索引・ミラー・日記/adaptation を削除し、CI エミュレーター `android-tests` で確認済み。実機での確認は未実施。
3. **実機・人間・実 API 未実施（継続）:** Motorola edge 40、実画面 Accessibility/ML Kit OCR、実データ・人間ラベル/人間評価、実 DeepSeek API 請求突合は 0 件。プロキシ参考値（X 0.9429 / YouTube 0.9424 / Web 0.9571、棄権 32/32 各、再訪 84/84）を Issue #26 正式受入や公開可とみなさない。
4. **残存プロキシ失敗 22 件（継続）:** weak-reference ノイズ（タイムスタンプ/視聴回数/破損 OCR 参照）が中心。人間評価データでの再測定が必要。
5. **ネイティブ Android 抽出品質（継続）:** 実 Accessibility ツリー・ML Kit OCR 行・ブラウザ URL 候補の取得率は実機未計測。
6. **C2-F03 同意 UI 判定の限界（継続）:** `CONSENT_UI_LABEL` は 40 文字以下の全体一致ラベルを対象とする形状ヒューリスティックで、実画面バナー表現の網羅は未検証。同意含有本文・見出しは content として保持するよう修正済み（`Phase19SocialWebTest` 15 tests）。

## 7. Cycle 4 / PR #33 統合結果（2026-12-21）

- **PR 状態:** PR #33 `t3/integrate-approved-engawa-work` は **MERGED**（mergedAt `2026-12-21T04:36:37Z`、merge commit `38c044baf6055791f667dd92d2d71b284ea43e3b`、merge元 head `470708dc9fe14332a14daa6cfc8ad8c8ca8f2ed4`、`isDraft=false`、base `main`）。main の現在地は `38c044b`（親 `3a5ba66`）。main 上では Phase 19 Method C は分類 **B**（debug 限定 opt-in / 既定 `LEGACY`、release fail-closed）。
- **main 最新 CI:** Engawa APK run `50729300988`（head `38c044b`、conclusion success、updated 2026-12-21T04:43:56Z）: `debug-apk` success（156539250012）、`upgrade-from-051` success（156539249979）、`android-tests` success（156539249745、Android 15 `emulator-5556`、106 passed / 0 failed / 21 skipped、screen fixture passed、periodic captions passed）、`release-signed-apk` はジョブ success（156540463641）だが継続署名鍵 Secrets 未登録のため **署名 APK 未生成**（PR checks rollup では `release-signed-apk` / `eval` は skipped 表示）。
- **マージ前履歴:** Engawa APK run `50695173604`（head `470708d`、conclusion success、updated 2026-12-20T23:39:25Z）: `debug-apk` success（156431191114）、`upgrade-from-051` success（156431191312）、`android-tests` success（156431191350、106 passed / 0 failed / 21 skipped）、`release-signed-apk` skipped（156432454944）。別 workflow `Engawa expression eval` run `50695169754`（同 head）は skipped。前回 run `50694195391`（head `17bc98f`）も success。旧 failure run `50690149282`（head `b91fd28`、android-tests 127 tests = 105 passed / 1 failed / 21 skipped、line604）は fixture 修正 `8781455` 統合後に解消。
- **ローカル検証（Cycle 4、JDK17 OpenJDK 17.0.20.1 Microsoft、`--offline --no-daemon --rerun-tasks`）:** 全 JVM **153 suites / 852 tests / 0 failures / 0 errors / 0 skipped**（`Phase19SocialWebTest` 15/15）、`lintDebug` 0 errors / 51 warnings、`assembleDebug` success（APK 113,749,293 bytes、SHA-256 `0A29B48C40C005DB3AE769F600BF525B0631D6B418BCA4AC24D79A0720B1EF47`）、`compileDebugAndroidTestJavaWithJavac` success（コンパイルのみ）。ローカル `connectedDebugAndroidTest`・`upgrade-from-051` は未実行（エミュレーター未使用・実機なし）。
- **プロキシ参考値:** X 132/140 = 0.9429、YouTube 131/139 = 0.9424、Web 134/140 = 0.9571、棄権 32/32 各、再訪 84/84（固定 JVM DOM-proxy fixture のみ。実画面・人間評価・実 API・Issue #26 受入ではない）。証跡: `quality/autonomous/cycle-4/integration-c4/verification.md`、`quality/autonomous/cycle-4/agent-3/proxy-scorecard-after.json`、`engawa/SCORECARD.csv`、`engawa/quality/autonomous/cycle-1/agent-2/phase19/scorecard.json`。
- **有料 API 0 回・GPU なし・新規依存 0・schema 変更 0。** 実機・実画面/OCR・人間評価・実 API・署名鍵/公開リリースは未実施またはオーナー承認待ち。本docs-only正本化ブランチ `t3/pr33-ci-integration-readiness` は未マージ。
