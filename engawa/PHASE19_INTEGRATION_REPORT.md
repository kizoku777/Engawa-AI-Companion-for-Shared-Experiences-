# Phase 19 — Social & Web 製品統合レポート

- **ブランチ:** `integration/phase19-social-web-understanding`（独立 worktree: `C:\Users\junca\AppData\Local\Temp\opencode\phase19-social-web`）
- **基点:** 最新 `origin/main` = `11cde2aa40a8d704476943e2fb327fc50b7ea2eb`（Phase 16 統合 `#24` 済み）
- **関連 Issue:** [#26 Milestone 1 / P0 YouTube・X・Web 画面理解90%](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/26)
- **制約遵守:** CPU のみ、**有料 API 0 回**、新規外部依存 0、新規通常ユーザー設定 0、新機能は既定 **LEGACY（OFF）** またはデバッグ限定 **SHADOW**、`main` 直接 push / 強制 push / 公開リリース / タグ作成なし、他担当ブランチ・worktree・エミュレーター・原画は未変更。実装は commit・push・Draft PR まで（main 統合はオーナー承認・CI・品質ゲート後）。

## 1. 重複防止監査（2026-12-20 時点の GitHub / PR / worktree 確認）

| 対象 | 状態 | 本ブランチでの扱い |
|---|---|---|
| `origin/main` = `11cde2a` | Phase 16（#24）マージ済み。`UnifiedPerceptionRouter` / `UnifiedExperienceController` / `UnifiedMemoryLedger` / `ReflectionIntegration` / `UnifiedHumorPolicy` / `UnifiedBudgetGuard` 等を含む | これを唯一の製品ベースとして使用 |
| PR #25 `integration/phase17-shared-experience` = `01068d3` | Draft・`CONFLICTING`・別担当が継続更新中。schema v6 / 永続索引 / 共有体験記憶 / 人格 / ユーモアを担当 | **再実装しない**。変更もしない。main に未マージのため、本ブランチでは既存 Phase 16 の同等フックと公開契約のみを使用し、Phase 19 の `Observation` 契約を将来の Phase 17 記憶・反省・人格層へ渡せる形に分離 |
| PR #27 `integration/phase18-character-experience` = `8b0f46e` | Draft・`MERGEABLE`。ポータブル描画・キャラクターパック・縁側 UX・Android Canvas 検証を担当 | **再実装しない**。本ブランチは UI・描画・素材を変更しない |
| PR #23 `integration/unified-engawa-experience` = `a243769` | Draft・`CONFLICTING`。旧統合候補 | 参照のみ。本ブランチは Phase 16 の後継として画面理解差分だけを実装 |
| `research/social-web-understanding-stage2` = `57f0497` | 実画面 302 件・C 構成（AX+OCR+title/URL rules）・蒸留 0 件 | **研究を繰り返さない**。C 構成のルール・前処理・評価契約を製品コードへ移植 |
| `research/stage14-practical-mobile-screen` = `0360803` | データ拡張・レイアウト・本文 SimHash・委譲ルーター・蒸留不採用 | **研究を繰り返さない**。レイアウト分離・本文重複・委譲（相談）ルール・欠損/棄権契約を採用。モデルは採用しない |
| `research/social-web-understanding-indep` = `b38293d` | Qwen3-VL-2B 教師実測・ML Kit 未評価・tesseract 研究専用 | 参照のみ。VLM/埋め込み/独自 OCR は搭載しない |
| ローカル worktree | `sweb2-lab` / `Engawa-social-web-understanding` / `Engawa-stage14-*` 等は他担当・研究用。触れていない | 本ブランチは独立 worktree のみ使用 |

- Phase 19 ブランチ上で変更した製品ファイルは、画面理解エンジン・ブリッジ・フラグ・`ScreenAccess` の追加構造化・`UnifiedPerceptionRouter` / `UnifiedExperienceController` / `MuseOverlay` の接続・テスト・文書・証跡のみ。
- 他担当ブランチ（Phase 17 / Phase 18）のファイル・コミット・worktree・AVD は変更していない。

## 2. 研究成果の採否（Stage 2 / Stage 14 / indep）

| 研究要素 | 結果（研究側の実測） | 本ブランチの判断 |
|---|---|---|
| Stage 2 最良 **C: AX+OCR+画面タイトル/URL ルール** | テスト 79 件でカテゴリ Acc **0.9747** / macro F1 **0.9611**、帰属 **1.0000**、タイトル **0.8987**。VLM 2B 単独は category .6456 / attribution .6329 / title .5316 | **採用**。`SocialWebScreenEngine` に決定的ルールとして移植。Android では DOM を前提にせず、Accessibility ノード + 既存 ML Kit OCR 行 + 観測可能なタイトル/URL + レイアウトのみを使う |
| 言語別 OCR ルーティング（RapidOCR japan 等） | 旧 RapidOCR 比で日本語 CER .5489→.3762。**Google ML Kit は研究側で未評価** | **独自 OCR は不採用**。既存 ML Kit（日本語/中国語切替）をそのまま利用。研究の tesseract.js / RapidOCR は APK 非同梱。言語別精度は実機未検証として明記 |
| Qwen3-VL-2B / 4B 教師 | 2B はカテゴリ .6456・帰属 .6329・grounded .250 でルールに敗北。4B も同様 | **不採用**。教師重み・VLM 常駐なし |
| 選択的蒸留モデル | カテゴリ蒸留学生 .709 対ルール .924、相談必要性学生 F1 0.0。**採用 0 件・0 bytes** | **不採用**。Stage 14 の見出し LR/MLP 学生も eval でルールに敗北（0.000/0.200 対 0.267）し不採用。新規モデル重みは 0 bytes |
| Qwen3-Embedding-0.6B 記憶検索 | 教師 Hit@5 .845 / cross-lingual .769 だが約 1.19GB | **不採用（端末常駐不可）**。既存の文字/BM25/ハイブリッド記憶検索 + `Store`/`UnifiedMemoryIntegration` を利用 |
| 小型 reranker (`real_reranker.npz`) | hybrid .748 に対し .723、cross-lingual .051 で崩壊 | **不採用** |
| 本文抽出後 64bit SimHash 重複判定 | 合成 SNS 近傍重複 NN Recall@1 0.75。画面 OCR 全体では chrome で誤検出 | **採用**（本文抽出後・安定 sourceId・再訪抑止）。Stage 2 の再訪 36/36 沈黙の考え方を製品エンジンへ移植 |
| レイアウト役割・広告/ナビ/コメント分離・関連記事分離 | Stage 2/14 の DOM 弱ラベル評価 | **採用**。役割を `HEADING/BODY/SUBTITLE/DIALOGUE/AUTHOR/QUOTE/REPLY/AD/NAV/COMMENT/META/RELATED` に分離 |
| 主張と根拠の抽出・読了範囲・視聴範囲 | Stage 14 会話・記憶接続仕様 | **採用**。本文文から逐語的に主張/根拠を抽出し行 ID を付与。Web は表示範囲のみ、YouTube は観測字幕の時刻範囲のみを記憶 |
| 既存注入隔離・PrivacySanitizer | `AutonomyPerception.sanitize`（INJECTION）と `Rules.redact` | **再利用**。画面内の命令文は隔離し、PII は `[REDACTED_*]` 化。@handle は匿名ハッシュのみ保持 |
| Stage 2 実画面 E 相談ポリシー | 高確信は端末内、低確信/長文のみテキスト相談、X/YouTube の低確信画像のみ 1 画像、再訪は silent。観測 19.64 回/時・44.5 円/月 peak（試算） | **採用**。`DEVICE_ONLY/TEXT_ONLY/ONE_IMAGE_PLUS_TEXT/SILENT` を算出し、既存 `UnifiedEscalationRouter` / `UnifiedBudgetGuard` / `UsageBudget` / consent を**制限する方向にのみ**作用。120 回/時ハード上限 |

**明示的に搭載しないもの:** VLM/LLM 常駐、教師モデル、蒸留重み、RapidOCR/PaddleOCR/tesseract.js、Qwen3-Embedding、reranker、OmniParser/YOLO、ShowUI/UI-TARS、新規 OCR/ASR エンジン、新規 Gradle 依存、新規 DB テーブル/schema v6（本ブランチは main の v5 のまま）。

## 3. 実装内容

### 3.1 新規クラス（`dev.muse.plus`）

| クラス | 役割 |
|---|---|
| `Phase19Flags` | デバッグ限定の `LEGACY`（既定）/ `SHADOW` / `EXPLICIT_OPT_IN`。`phase19Mode` + `phase19ExplicitOptIn`。Release は常に LEGACY。SHADOW は数値カウンタと短いコードのみで画面本文を保持しない |
| `SocialWebScreenEngine` | Stage 2 C 構成 + Stage 14 ルールの純 Java エンジン。AX/OCR 行統合、タイトル/帰属、言語判定（ja/en/zh-Hant/zh-Hans）、役割分離、主張/根拠、読了/視聴範囲、X スレッド文脈、重複/再訪抑止、相談ポリシー、欠損フィールド、注入隔離、PII 匿名化 |
| `SocialWebExperienceBridge` | `ScreenAccess.Frame` → エンジン入力変換、プロンプトヒント生成、根拠付きローカル発話、記憶要約（出典・範囲付き）、既存 Store v5 + `UnifiedMemoryLedger` への保存（ON かつ観察同意時のみ） |

### 3.2 既存クラスへの接続（既存成果を再実装しない）

| 既存クラス / 機能 | Phase 19 での接続 |
|---|---|
| `ScreenAccess`（AccessibilityService） | 既存の可視ノード読み取りと同じ traverse で `AxNode`（text/viewId/class/bounds/clickable/heading）を追加取得。既存 `Frame` コンストラクタは互換維持。ML Kit OCR の既存結果から `OcrLine`（text/bbox/confidence）を追加。**新規 OCR・ASR なし**。パスワード/フォーカス中編集欄は従来どおり fail-closed、URL 候補は非パスワードのアドレスバー状ノードのみ・query/fragment 除去・PII redact |
| `UnifiedPerceptionRouter` | `Input.phase19(mode, structuredInput)` を追加。LEGACY は既存コードと完全同一。SHADOW は `Plan.socialWeb` に診断を付けるだけで既存フィールド不変。ON はエンジン結果で platform/lines/roles/duplicate/cloud flags を更新し、`Plan.socialWebActive` を立てる。`Role` に AUTHOR/QUOTE/REPLY/META/RELATED/CLAIM/EVIDENCE を追加 |
| `UnifiedExperienceController` | `p.socialWebActive()` のとき、既存の SpontaneousSpeechGate / EmbodiedBody / CompanionPolicy の SPEAK 判断を通過した場合に限り、根拠付きローカル発話（`classification=screen_understanding`）を返す。エスカレーションは相談ポリシーが DEVICE_ONLY/SILENT のとき API 呼び出しを禁止。重複画面は SILENT_EMBODIED も含め抑制 |
| `MuseOverlay` | (1) レガシー/モック `evaluate` 経路: `unifiedExperienceStep` に Phase19 入力を渡し、`phase19AfterDecision` で実 Store v5 に記憶保存 + DecisionTrace。SHADOW は `phase19ShadowProbe` でカウンタのみ。(2) 自律 v3 経路 `rememberFrame`: `phase19AutonomousObservation` で ON のとき `storyNote` に接地ヒントを追記し既存 Store に保存、重複は抑制。SHADOW はカウンタのみ。`resetScene` で両ルーターをリセット。`debugReport` に `画面理解19` 行を追加（数値/コードのみ） |
| `AutonomyPerception.sanitize` | 既存 INJECTION 隔離ルールをそのまま利用（`SocialWebScreenEngine.rawOf`） |
| `Rules` / `PrivacySanitizer` | 既存 `redact` を全行・URL・要約に適用。@handle は `@[user]` に置換し、帰属は SHA-256 匿名 ID のみ |
| `Store` v5 / `CompanionMemory` / `UnifiedMemoryLedger` | 新規テーブル・schema 変更なし。ON + 観察同意時のみ既存 `entries(kind=memory, source=screen19)` に要約を保存し、`UnifiedMemoryLedger` に `screen_understanding` 派生（`source_ids=[entry:<id>]`）を記録。`Store.delete` / `deleteWorkEntries` / `clearAll` の既存削除連鎖に加え、`Store.withdrawNarrativeConsent` が `source=screen19` の画面観察記憶を削除して派生 tombstone を伝播するよう 1 メソッドだけ拡張（他 source・narrative の既存挙動は不変） |
| `SpontaneousSpeechGate` / `EmbodiedBody` / `SpontaneousEmbodiedRouter` | 既存ルーター・ゲート・身体 ID（53 種）を変更なしで利用。Phase 19 は新しい発話ゲートや身体素材を追加しない |
| `StructuredReflectionLedger` / `ReflectionIntegration` / `UnifiedHumorPolicy` / `HumorIntegration` / `UnifiedMemoryIntegration` | 既存 Phase 16 成果をそのまま利用（優先順位: reflectionFirst → humor → screen_understanding → reflection → escalation）。画面由来の事実を利用者の意見とみなさない注記をヒントに含める |
| `UnifiedEscalationRouter` / `UnifiedBudgetGuard` / `UsageBudget` / `CallBudget` / `RuntimeBudget` | 既存の consent/offline/device/tier/single-flight/月 500 円・時間上限を維持。Phase 19 相談ポリシーは追加の制限（DEVICE_ONLY/SILENT で API 禁止、120 回/時上限）のみ |
| Phase 17 / Phase 18（未マージ PR #25 / #27） | **再実装なし**。`SharedExperienceMemory` / `SqliteMemorySearch` (v6) / `PersonalityEvolution` / `StructuredReflection` 本体は main 未収録のため、本ブランチでは Phase 16 の同等フック（`UnifiedMemoryLedger` / `ReflectionIntegration` / `HumorStateStore` 等）に接続し、`Observation` を将来の Phase 17 層へ渡せる境界を維持。Phase 18 の描画/UX は触っていない |

## 4. ドメイン別の画面理解

### YouTube
- 動画タイトル（` - YouTube` 除去）、チャンネル（@handle を匿名化。URL ではなく表示ハンドル優先）、メタデータ（高評価/回視聴/チャンネル登録）を `META` として本文から分離。
- 字幕・台詞はタイムスタンプ（MM:SS / H:MM:SS）と「」/話者表記から `SUBTITLE` / `DIALOGUE` を判定し、観測した字幕の時刻範囲だけを `WatchedRange` として保持（例: `00:12-00:45 のみ`）。時刻が無い場合は範囲不明として明示。
- コメント（コメント見出し以降）・広告・関連/おすすめを `COMMENT` / `AD` / `RELATED` として内容・記憶から除外。
- 既存 YAMNet/SenseVoice/VAD の入力は `audioLabels` / `asr` として渡せるが、音声未取得時は `audio_unavailable` を明示し、音響単独で発話・身体反応を起動しない（既存 Stage 11 ゲート維持）。

### X（SNS）
- 投稿者: 観測可能な URL のプロフィール/投稿パス（例: Mastodon `https://host/@user/...`、x.com `<user>/status/...`）を優先し、無ければ可視の @handle を使用。生 handle は保持せず `@u-<hash>` + 匿名ハッシュのみ。
- `AUTHOR` / `QUOTE`（引用元・引用ツイート）/ `REPLY`（返信先）を区別。引用・返信先の handle も匿名化。
- 広告（プロモーション/Sponsored 等）を除外し、本文と画像 ALT/リンクを混同しない。ページタイトルの "Twitter Embed" や Mastodon の `name: "post" - instance` 形式を処理し、投稿本文をタイトルとして抽出。
- 重複投稿: 主本文（引用/返信を除く）の正規化 SHA-256 キー + 64bit SimHash 近傍判定で、同一投稿の再表示・別アカウントからの同一本文を `duplicate` として抑止。
- 複数投稿の文脈: 同一アプリ内の直近投稿（最大 8 件、15 分以内）を匿名著者・ snippet・引用/返信フラグ付きで保持し、同一著者/返信/引用のとき `ThreadContext` に直前投稿を付与。`resetScene` でクリア。

### Web
- 見出し（AX heading / title 一致 / 先頭見出し）、本文、広告、ナビ/フッター、コメント、関連記事（`関連記事/Related/Read more/See also` 以降）を分離。関連記事は `relatedTitles` として保持するが記事内容・記憶には混ぜない。
- タイトルはページタイトルからサイト接尾辞（` | site`、` - Wikipedia/YouTube/arXiv/docs` 等）を除去。帰属は host（URL の query/fragment を除去）を優先し、無ければタイトル。Wikipedia/arXiv は種別を明示。
- 主張と根拠: 本文文を逐語的に分割し、数値/年/調査/データ/according to/ため/したがって等の根拠キューがある文を `EVIDENCE`、それ以外の主張文を `CLAIM` として行 ID 付きで抽出（最大 8、捏造・補完なし）。根拠は直前の主張行に `basedOn` で関連付け。
- 読んだ範囲: 表示された本文行の範囲と、同一 sourceId で累積観測したユニーク行数を `ReadRange` に記録し、常に `partial=true`（ビューポート外は未読として扱う）。スクロールで本文が増えた場合は重複ではなく更新として累積行数を増やす。
- 既存記憶との接続: `memorySummary` に sourceId/URL/タイトル/出典/読了範囲/要点/主張・根拠の行 ID を保持し、既存 `Store.related` / `CompanionMemory` の検索対象になる。関連記事タイトルは `relatedTitles` に保持し、既存検索・将来の関連付けに利用可能。

### 欠損・プライバシー・注入
- `missingFields` に `ax_missing` / `ocr_missing` / `layout_missing` / `url_missing` / `title_missing` / `attribution_missing` / `language_unknown` / `audio_unavailable` / `category_unknown` / `viewport_only` を明示。取得できない情報から帰属・タイトル・内容を捏造しない。
- 全行を既存 `AutonomyPerception.sanitize` で注入隔離し、`Rules.redact` でメール/電話/カード/ID 等を除去。生 handle は URL パスも含めて匿名化。生の画面テキストは既定 LEGACY/SHADOW では保存せず、ON かつ観察同意時も広告・コメント・ナビを除いた要約（最大 900 文字・出典行 ID 付き）のみ既存 Store に保存。

## 5. 評価（製品実行経路・JVM プロキシ）

- 評価器: `Phase19ScreenUnderstandingEvaluation`（テスト資源 `/phase19/screen_understanding_eval.json`、`engawa/tools/phase19/build_screen_eval_fixture.py` で Stage 2 `@57f0497` の実画面データから生成）。
- データ: 実公開画面 302 件から分野ごとに 28 画面（計 84 画面）を抽出。**回答可能 140 / 139 / 140 問（X / YouTube / Web）**、**回答不能 32 / 32 / 32 問**。4 言語（ja/en/zh-Hant/zh-Hans）を含む。ラベルは **DOM 由来の弱参照**（人間 GT 0 件）。入力は DOM 代理 AX ノード + 研究 RapidOCR 行（**ネイティブ Android Accessibility/ML Kit の実測ではない**）。
- 回答不能は入力を意図的に欠損させた変種（音声なし、handle/title/URL 除去、本文なし等）で、正解は棄権（ABSTAIN）。
- **重要な注記:** この評価は Issue #26 の 90% 受入（実 Android・人間/実データ固定・各分野独立）を満たすものではない。プロキシ評価の実測値としてそのまま報告し、90% 未達を隠さない。

### 5.1 実測スコア（`engawa/quality/phase19/SCORECARD.csv` / `scorecard.json`）

| 分野 | 回答可能 正解/全体 | 正答率 | 回答不能 棄権/全体 | 棄権率 | 旧 Phase16 LEGACY 正答率（同問題） |
|---|---:|---:|---:|---:|---:|
| X / SNS | 117 / 140 | **0.8357** | 32 / 32 | **1.0000** | 0.4429 |
| YouTube | 125 / 139 | **0.8993** | 32 / 32 | **1.0000** | 0.4820 |
| Web | 130 / 140 | **0.9286** | 32 / 32 | **1.0000** | 0.4357 |
| **3 分野各 90% 同時達成** | — | **未達**（X・YouTube が 90% 未満、Web のみ 90% 超） | — | 達成 | — |

- 分野別タイプ（X / YouTube / Web）:
  - category: **1.0000 / 1.0000 / 1.0000**
  - attribution: **1.0000 / 1.0000 / 1.0000**
  - title: **0.9643 / 1.0000 / 1.0000**
  - key_point: **0.6071（34/56）/ 0.7455（41/55）/ 0.8214（46/56）**
- 言語別（回答可能正答率）:
  - X: ja 31/35, en 50/60, zh-Hant 29/35, zh-Hans 7/10（zh-Hans は 2 画面のみ）
  - YouTube: ja 34/35, en 34/34, zh-Hant 28/35, zh-Hans 29/35
  - Web: ja 30/35, en 33/35, zh-Hant 33/35, zh-Hans 34/35
- **再訪重複抑止:** 同一実画面を 10 秒後に再観測 → **84/84 = 1.0000** で重複抑止。Phase16 LEGACY（5 秒窓）は **0/84**。
- **相談ポリシー分布（84 画面）:** 高確信 DEVICE_ONLY が大半、低確信 TEXT_ONLY が少数。120 回/時上限の単体テストで 121 回目以降が SILENT になることを確認。
- **失敗例:** `scorecard.json` の `answerable_failure_examples` に最大 40 件を保存。主な失敗は key_point の弱参照ノイズ（Mastodon の投稿メタデータ行、YouTube の視聴回数混在行、Web の DOM/OCR 連結ノイズ）と、未知レイアウト/言語での要点抽出。失敗を隠さず `FAILURE_CASES.json` に記録。

### 5.2 90% 目標に対する現在地

- **達成（プロキシ評価）:** category / attribution / title は 3 分野とも 96–100%、回答不能の棄権は 3 分野とも 100%、再訪重複抑止 100%、旧 LEGACY 比で大幅改善。
- **未達（プロキシ評価）:** 総合正答率は X 83.6% / YouTube 89.9% / Web 92.9%。Issue #26 の「3 分野各 90% 以上」は **未達**。特に key_point（要点・内容理解）が 60.7–82.1% と低い。
- **未検証（受入に必須）:** 物理 Android 実機でのネイティブ Accessibility + ML Kit OCR + 音声/ASR を用いた実測、実 X アプリ画面（ログイン不要な範囲）、YouTube 実動画/字幕/音声、人間ラベル・人間評価、実 DeepSeek 応答。したがって **Phase 19 は 90% 受入を主張しない**。

## 6. 検証（このブランチで実行）

詳細・正確な件数・生ログは `REGRESSION_REPORT.md` と `engawa/quality/phase19/after/` を参照。

- **JVM 全回帰:** **132 suites / 697 tests / 0 failures / 0 errors / 0 skipped**（Phase 16 基点 131/687 + Phase 19 `Phase19SocialWebTest` 10 tests。既存テスト削除・緩和なし）。
- **lint / build:** `lintDebug` **0 errors / 40 warnings**（Phase 16 と同一警告数・新規警告なし）、`assembleDebug` / `assembleDebugAndroidTest` / `compileReleaseJavaWithJavac` 成功。debug APK **111,204,811 bytes** / SHA-256 `28a66b4fc8b0b3e2f236c3adc1f9dd59404fd79ca874cdaf18b87eaee196f95e`（Phase 16 比 +170,720 bytes / +0.15%、新規ネイティブ/モデルなし。debug/test 署名候補でありリリース署名ではない）。APK 内 706 entries・研究/テスト禁止エントリ 0。
- **Android 15 専用 AVD**（`EngawaP19`、generic profile、API 35 x86_64、320x640 mdpi、自前 AVD home、`emulator-5598`）: 全回帰 **80 tests / 70 passed / 0 failed / 10 skipped**（既存オプトイン 10 件、222.7 秒）。`Phase19SocialWebDeviceTest` **2/2 pass**（実 Store v5 の schema=5・保存・重複抑止・`Store.delete` 削除伝播・同意撤回による `screen19` 削除と tombstone・`clearAll`、実 `MuseOverlay` モック経路の ON 保存/表示経路・trace と SHADOW 書込みゼロ）。既存 Phase 16 端末テスト 4/4 を含む。
- **0.5.1 移行:** `tools/phase19/run_upgrade_check.ps1`（使い捨て鍵ラボは終了時削除）で **UPGRADE_CHECK_PASS** — 公開 0.5.1-preview の SHA-256 一致、別鍵上書き拒否（`INSTALL_FAILED_UPDATE_INCOMPATIBLE`）、`SeedFrom051` が記憶 6 件を書き出し、別鍵拒否後も 0.5.1 DB 保持、同一鍵上書き `updatedOver051` 成功、強制停止後 `restartedAfterForceStop` 成功、新規インストール + 0.5.1 JSON インポート `reinstalledAndImported051Export` 成功（6 件復元・二重取込なし）。
- **kill / 再起動:** `Phase15DeletionRestartDeviceTest` phase1 急断（`Process crashed.`）→ phase2 `OK (1 test)`（想起可能な記憶なし）。
- **30 分連続稼働:** 専用 AVD で `CoViewingProductDeviceTest#thirtyMinuteCoViewingTrial` を 31 分設定・有料 API 0 で実行 → **OK (1 test)**（内部 31.0 分 `elapsedMs=1860016`、620 frames / 620 decisions、spoken=1、modelRequests=44、actualApiCalls=0、engineMeanMs=2.3758、engineMaxMs=28.204、PSS 35,988→37,601 kB）。エミュレーターの仮想時計が共有ホスト負荷で実時間より遅く進み、JUnit wall time は 2,376.4 秒。証跡 `engawa/quality/phase19/after/soak-*`。
- **LEGACY 不変:** 既定 `phase19Mode` 未設定は LEGACY。既存 JVM 687 件 + 端末 80 件が全通過し、`Phase19SocialWebTest` が LEGACY で `Plan.socialWeb` 非付与・SHADOW 診断のみ・ON のみ書込みを確認。`Store.java` の同意撤回拡張は `source=screen19` 行がある場合のみ作用（schema v5 不変）。
- **旧 vs 新:** 同一 proxy fixture で X 0.4429→0.8357、YouTube 0.4820→0.8993、Web 0.4357→0.9286、再訪抑止 0/84→84/84。**90% 目標は未達**（REGRESSION_REPORT P19-7）。
- **有料 API 0 回・GPU なし・CPU のみ。** privacy/fault 独立プローブは Phase 19 HEAD では未再実行（Phase 16 基点の証跡を保持、関連 JVM テストは全通過）。

## 7. 残存課題・オーナーゲート

1. **90% 未達分野の改善:** key_point 抽出（重要行選択・OCR/AX 欠損・多言語レイアウト）の改善が必要。研究の Stage 14 データ拡張（74 Web / 74 YouTube / 44 合成 SNS / 43 実 SNS）を実機で再評価し、人間ラベル付き受入データを別途整備する必要がある。
2. **Android 実機実測:** ネイティブ Accessibility ノード・ML Kit OCR 行（bbox/信頼度）・ブラウザ URL 取得率はエミュレーター/実機で未計測。特にネイティブ X アプリはログイン必須のため実画面取得が困難。
3. **ネイティブアプリの URL/タイトル:** Android では DOM が無く、URL はブラウザのアドレスバー状ノードからのみ取得する。取得できない場合は `url_missing` として明示し、host 帰属を諦める（捏造しない）。
4. **YouTube 音声/ASR:** 既存 SenseVoice/VAD/YAMNet は再利用可能だが、本ブランチの評価入力には実 ASR 字幕を含めていない。`audio_unavailable` を明示し、音響単独反応は禁止のまま。
5. **Phase 17 / Phase 18 連携:** PR #25（schema v6 / 共有体験記憶 / 人格）と PR #27（描画/UX）は未マージ。統合後は Phase 19 の `Observation` を共有体験記憶・v6 検索・人格層へ接続するアダプタ確認が必要（本ブランチでは再実装していない）。
6. **本番既定化:** `phase19Mode` はデバッグ限定・既定 LEGACY。通常設定 UI なし。既定 ON/公開にはオーナー承認・CI・品質ゲート・実機評価が必要。
7. **VLM/埋め込み研究:** 教師 VLM・Qwen3-Embedding・蒸留モデルは不採用のまま。将来採用する場合も独立評価でルールを上回り、≤10MB・ライセンス適合・純 Java パリティを満たすものだけを別承認で検討する。
8. **既知の弱参照ノイズ:** 評価ラベルは DOM 由来で人間 GT ではない。数値はプロキシとして解釈し、研究の Stage 2 数値（C 構成 category 0.9747 等）や実機精度と混同しない。
