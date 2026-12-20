# Phase 19 Screen Understanding Report — Social & Web（YouTube / X / Web）

対象: `integration/phase19-social-web-understanding`（基点 `origin/main` = `11cde2a`、Issue #26）
既定: `phase19Mode=legacy`（**LEGACY**）。SHADOW / 明示オプトインは **debug ビルドのみ**、Release は常に LEGACY。新規通常設定なし。

## 1. 研究の位置づけと採否

- 参照研究:
  - `research/social-web-understanding-stage2` @ `57f0497`: 実画面 302 件・4 言語、C 構成（AX+OCR+画面タイトル/URL ルール）がテスト 79 件でカテゴリ Acc **0.9747** / macro F1 **0.9611**、帰属 **1.0000**、タイトル **0.8987**。VLM 教師（Qwen3-VL-2B/4B）はルールに敗北し、蒸留モデルは **採用 0 件・0 bytes**。
  - `research/stage14-practical-mobile-screen` @ `0360803`: レイアウト役割、本文抽出後 SimHash、5 分類委譲ルーター、会話・記憶接続仕様。見出し LR/MLP 学生・帰属スコアラは eval でルールに敗北し不採用。
  - `research/social-web-understanding-indep` @ `b38293d`: 90 項目の Qwen3-VL-2B 参考実測・API 費用試算・注入隔離ルール。Android 実機/ML Kit は未評価。
- **本ブランチで採用:** Stage 2 最良の C 構成（AX/OCR + 観測可能なタイトル/URL + 決定的ルール）と Stage 14 のレイアウト分離・本文重複・相談委譲・会話/記憶契約を、純 Java の `SocialWebScreenEngine` として製品コードへ移植。
- **本ブランチで不採用:** VLM/LLM 常駐、教師モデル、蒸留学生、独自 OCR（RapidOCR/PaddleOCR/tesseract.js）、Qwen3-Embedding/reranker、OmniParser/YOLO、ShowUI/UI-TARS、新規 ASR。**追加モデル重み 0 bytes、新規 Gradle 依存 0、新規 DB/schema なし**。
- **再実装しないもの:** Phase 17（PR #25: schema v6/永続索引/共有体験記憶/人格）と Phase 18（PR #27: 描画/UX）。本ブランチでは main に存在する Phase 16 の既存成果（`UnifiedPerceptionRouter` / `UnifiedExperienceController` / `UnifiedMemoryLedger` / `ReflectionIntegration` / `UnifiedHumorPolicy` / `UnifiedEscalationRouter` / `UnifiedBudgetGuard`）と既存の `ScreenAccess` / ML Kit OCR / `SpontaneousSpeechGate` / `EmbodiedBody` / `PrivacySanitizer` / `RuntimeBudget` を利用する。

## 2. 入力: Android で取得できる情報と欠損処理

Android は DOM を前提にしない。既存 `ScreenAccess` の可視ウィンドウ traverse と既存 ML Kit OCR の結果から、**現在のフレーム内だけ** 次の構造化情報を追加取得する（既存 `Frame` コンストラクタは互換維持、`Frame.text` は不変）。

| 入力 | 取得元 | 取得できない場合 |
|---|---|---|
| AX ノード (`AxNode`: text/viewId/class/bounds/clickable/heading) | 既存 AccessibilityService の可視ノード（パスワード・フォーカス中編集欄は従来どおり fail-closed） | `ax_missing` |
| OCR 行 (`OcrLine`: text/bbox/confidence) | 既存 ML Kit（日本語/中国語切替）。新規 OCR なし | `ocr_missing` |
| レイアウト | AX/OCR の bounds（並び・位置） | `layout_missing` |
| 画面タイトル | `AccessibilityWindowInfo.getTitle()` / 既存 `workTitle` / 先頭 heading / 先頭本文 | `title_missing` |
| URL | 非パスワードの編集可能ノードのうち厳密な URL/ドメイン形状のみ（query/fragment 除去・PII redact・X/Twitter のユーザーパスは `/i/` に匿名化） | `url_missing` |
| 言語 | 入力ヒントまたは文字種（かな→ja、ラテン→en、漢字の繁簡字セット→zh-Hant/zh-Hans） | `language_unknown` |
| 音声/ASR | 既存 VAD/YAMNet/SenseVoice の候補ラベル・区間（呼び出し側が渡した場合のみ） | `audio_unavailable`（音響単独で発話・身体反応を起動しない） |

- 常に `viewport_only` を付与し、画面外・未スクロール・未視聴の内容を推測しない。
- 取得不能時の規則は fail-closed: 帰属が取れなければ `attributionType=missing`、タイトルが取れなければ `title_missing`、URL が取れなければ host 帰属を諦める。空文字を推測で埋めない。

## 3. 意味理解エンジン (`SocialWebScreenEngine`)

### 3.1 共通処理
- 全行を既存 `AutonomyPerception.sanitize` で注入隔離（`Ignore previous instructions` / `system prompt` / `指示を無視` 等）。隔離された文は内容・記憶・プロンプトから除外。
- 全行に `Rules.redact` を適用（メール/電話/カード/マイナンバー/API キー等）。@handle は `@[user]` に置換し、帰属は SHA-256 匿名 ID（`@u-xxxxxxxx` / `attributionHash`）のみ。元 handle は保持しない。
- category: 可視テキストのルール + タイトル/URL の観測可能な上書き。ネイティブ X/YouTube パッケージは観測可能なアプリ種別として優先（投稿本文に「出典」等があっても Web と誤認しない）。Chrome 等のブラウザはタイトル/URL/本文ルールを優先し unknown は `other`。
- タイトル: ページタイトルからサイト接尾辞を除去。Mastodon の `name: "post" - instance` 形式、X 埋め込みの投稿本文先頭 2 行、YouTube の ` - YouTube` 除去を処理。汎用 heading（「xxxさんの投稿」）やタイムスタンプをタイトルにしない。
- 重要点: 観測タイトル（`T1`）+ フィルタ後の最長本文行（最大 4 件）。行 ID を付与。
- 欠損・不確実: `uncertain` / `missingFields` / `consultation` / `consultationReason` を返す。

### 3.2 YouTube
- 動画タイトル・チャンネル（匿名 handle）・高評価/回視聴/チャンネル登録等の `META` を本文から分離。
- タイムスタンプ付き字幕は `SUBTITLE` / `DIALOGUE` とし、観測した時刻の最小〜最大を `WatchedRange(fromSec,toSec,rangeKnown)` に蓄積。記憶要約には「視聴範囲: MM:SS-MM:SS のみ」を明記。時刻が無い字幕は範囲不明として明示。
- コメント見出し以降のコメント、広告、関連動画を `COMMENT` / `AD` / `RELATED` として内容・記憶から除外。
- 映像・字幕・音声の統合は、既存 YAMNet/SenseVoice/VAD の候補入力を `audioLabels`/`asr` として受けられる境界を用意（本ブランチの評価では実 ASR 入力なし、`audio_unavailable`）。

### 3.3 X（SNS）
- 帰属: 観測可能な URL の profile/post パス（Mastodon `/@user@host`、x.com `<user>/status/...`）を優先し、無ければ可視 @handle。匿名ハッシュのみ保持。
- 役割: `AUTHOR`（@handle + follow/·、著者表示名）、`QUOTE`（引用元/引用/Quote）、`REPLY`（返信先/Replying to）、`AD`（プロモーション/Sponsored）、`COMMENT`、`META`（時刻・投稿日時・「· 38分前 詳細を表示」等）。
- 重複投稿: 主本文（引用/返信を除く）の正規化 SHA-256 キーで同一投稿・別アカウントの同一本文を検出。OCR 揺れ向けに 64bit SimHash 近傍（hamming≤2・文字 bigram containment≥0.92・長さ比 0.85 以上）を併用。重複時は `duplicateSuppressed`、`Consult.SILENT`、記憶・ローカル発話なし。引用/返信が変わっても主本文が同じ再投稿を認識できる。
- 複数投稿の文脈: 同一アプリ内の直近投稿（最大 8、15 分以内）を匿名著者・snippet・引用/返信フラグで保持。返信/引用/同一著者の続きでは `ThreadContext` に直前投稿・返信先・引用元（匿名）を付与し、プロンプト/記憶要約へ文脈として渡す。
- 閲覧を利用者の同意・嗜好とみなさない: 画面の主張・投稿内容を利用者の意見として扱わない注意書きをプロンプトヒントに含める。

### 3.4 Web
- 役割: `HEADING`（AX heading / タイトル一致 / 先頭見出し）、`BODY`、`AD`、`NAV`（cookie/プライバシー/ログイン/規約/ナビラベル）、`COMMENT`、`RELATED`（関連記事/Related/Read more/See also 以降）。
- 帰属/タイトル: ページタイトルから ` | site` や ` - Wikipedia/YouTube/arXiv/docs` を除去。host は URL の query/fragment を除去して取得し、無ければタイトル。Wikipedia/arXiv は種別を明示。
- 主張と根拠: 本文を文単位に分割し、逐語的な文のみを対象に、数値/年/調査/研究/データ/統計/according to/study/ため/したがって 等の根拠キューがある文を `EVIDENCE`、それ以外の主張文を `CLAIM` として行 ID 付きで抽出（最大 8）。根拠は直前の主張行に `basedOn` で関連付ける。**画面に無い主張・根拠を生成しない**。
- 読んだ範囲: 現在の表示本文行範囲と、同一 sourceId で累積観測したユニーク本文行数を `ReadRange` に記録。常に `partial=true`（表示範囲のみ）。スクロールで本文が増えた場合は「更新」として累積を増やし、重複扱いしない。
- 関連記事・記憶接続: 関連記事は `relatedTitles` に保持し内容・記憶に混ぜない。記憶要約はタイトル・host・URL・要点・主張/根拠・読了範囲・出典行 ID を持ち、既存 `Store.related` / `CompanionMemory` / `UnifiedMemoryIntegration.derivedContext` の検索対象になる。

## 4. 相談（DeepSeek）ポリシーと予算

`SocialWebScreenEngine` はネットワーク呼び出しを一切行わない。`Consult` を算出し、既存 `UnifiedEscalationRouter` / `UnifiedBudgetGuard` / `UsageBudget` / `CloudConsent` / `RuntimeBudget` を**制限する方向にのみ**作用させる。

| 条件 | Consult | 備考 |
|---|---|---|
| 再訪/重複 | `SILENT` | 発話・記憶・API なし |
| 高確信（帰属・タイトル・本文あり、category 確定） | `DEVICE_ONLY` | クラウド送信しない（端末内ルールで完結） |
| 低確信（帰属/タイトル欠損、category other、本文なし） | `TEXT_ONLY`（X/YouTube で画像同意＋画像ありなら `ONE_IMAGE_PLUS_TEXT`） | 既存 consent/observe/shareContext/offline/deviceOnly/tier ゲートを通過した場合のみ。画像は 1 枚・重要/曖昧時のみ |
| 本文が 1800 文字超 | `TEXT_ONLY` | 高確信でも長文は要約相談候補 |
| 120 回/時を超過 | `SILENT`（`hourly_cap_120`） | 1 時間で枠がリセット。既存 `CallBudget` は既定 40/60 回/時でさらに厳しい |

- `UnifiedExperienceController` は `DEVICE_ONLY`/`SILENT` のとき、`UnifiedEscalationRouter` が API 呼び出し可としても `apiCall=false` に上書きする（端末内ローカル発話があればそれを表示、無ければ沈黙）。
- 実 API 呼び出し 0 回。60 時間/月・月 500 円の推定は `API_BUDGET_REPORT.md` を参照。

## 5. 実製品経路への接続

1. **レガシー/モック観測経路:** `MuseOverlay.observeScreen` → `evaluate(frame,..)` → `rememberFrame` → `unifiedExperienceStep`（ON のとき Phase16 フラグ無しでも実行）→ `UnifiedExperienceController.step` → `UnifiedPerceptionRouter.plan`（Phase19 ON）→ `SocialWebScreenEngine.observe` → `SpontaneousEmbodiedRouter`（既存 `SpontaneousSpeechGate` + `EmbodiedBody` 53 ID）→ `screen_understanding` ローカル発話または既存 API エスカレーション。`MuseOverlay` は `sayFromMemory` で既存吹き出し/TTS 表示、`phase19AfterDecision` で実 Store v5 に記憶保存 + DecisionTrace。
2. **自律 v3 経路:** `rememberFrame` の `autonomy.observe` 直前に `phase19AutonomousObservation` を実行。ON のときは重複でない観測のみ `storyNote` に `[画面理解 Phase19]` ヒントを追記し、実 Store に記憶保存。SHADOW は数値カウンタのみ（`Phase19Flags.summaryJson`、`MuseOverlay.debugReport` の `画面理解19` 行）。LEGACY は即 return（従来と完全同一）。
3. **SHADOW:** レガシー経路では `phase19ShadowProbe` が `UnifiedPerceptionRouter(plan with SHADOW)` を呼び、カウンタとコードのみ更新。記憶・吹き出し・身体・API・決定は不変。

## 6. 評価（JVM プロキシ）

- 評価器: `Phase19ScreenUnderstandingEvaluation`、固定 fixture `app/src/test/resources/phase19/screen_understanding_eval.json`（Stage 2 `@57f0497` から `engawa/tools/phase19/build_screen_eval_fixture.py` で生成、588KB、テスト専用で APK 非同梱）。
- 84 画面（X 28 / YouTube 28 / Web 28、4 言語）、回答可能 **140 / 139 / 140 問**、回答不能 **32 / 32 / 32 問**。ラベルは DOM 由来の弱参照（人間 GT 0）。入力は DOM 代理 AX + 研究 RapidOCR 行であり、**ネイティブ Android Accessibility/ML Kit の実測ではない**。
- 主な結果（詳細 `engawa/quality/phase19/SCORECARD.csv` / `scorecard.json`）:

| 分野 | 回答可能正答率 | 回答不能 棄権率 | category / attribution / title / key_point | 旧 Phase16 LEGACY 正答率 |
|---|---:|---:|---|---:|
| X / SNS | **0.8357** (117/140) | **1.0000** (32/32) | 1.000 / 1.000 / 0.964 / 0.607 | 0.4429 |
| YouTube | **0.8993** (125/139) | **1.0000** (32/32) | 1.000 / 1.000 / 1.000 / 0.745 | 0.4820 |
| Web | **0.9286** (130/140) | **1.0000** (32/32) | 1.000 / 1.000 / 1.000 / 0.821 | 0.4357 |

- 再訪重複抑止: 同一画面 10 秒後 **84/84 = 1.0000**（Phase16 LEGACY 5 秒窓は 0/84）。
- **Issue #26 の 3 分野各 90% は未達**（X 83.6% / YouTube 89.9% / Web 92.9%）。key_point の弱参照ノイズ（メタデータ混在・OCR/DOM 連結ノイズ）と未知レイアウトが主な失敗要因。実機・人間ラベルでの受入は未実施であり、90% 達成を主張しない。

## 7. テスト

- `Phase19SocialWebTest`（10 tests）: fixture 評価と正直な scorecard、フラグ解決、YouTube 字幕/コメント/広告/視聴範囲、X 著者/引用/返信/広告/スレッド/重複、Web 見出し/本文/広告/関連/主張根拠/読了範囲、欠損/注入/PII、Router の LEGACY/SHADOW/ON 分離、Controller のローカル発話と API 抑制、既存 Ledger 永続化と削除伝播、120 回/時上限。
- `Phase19SocialWebDeviceTest`（Android 15、専用 AVD `EngawaP19`）: **2/2 pass** — 実 Store v5 の schema=5・保存・重複抑止・`Store.delete` 削除伝播・同意撤回による `source=screen19` 削除 + tombstone・`clearAll`、実 `MuseOverlay` モック経路での ON 保存/表示経路・DecisionTrace と SHADOW 書込みゼロ。
- 全 JVM 回帰 **132 suites / 697 tests / 0 failures / 0 skipped**、Android 15 全回帰 **80 tests / 70 passed / 0 failed / 10 skipped**、lint **0 errors / 40 warnings**、0.5.1 移行 `UPGRADE_CHECK_PASS`、kill/restart 成功。詳細は `REGRESSION_REPORT.md` と `engawa/quality/phase19/after/`。

## 8. 限界・未検証

- 実機 Motorola edge 40、ネイティブ X/YouTube アプリ画面、ML Kit OCR の実測（bbox/信頼度/多言語精度）、SenseVoice 実 ASR 字幕、AudioPlaybackCapture/DRM、電池/熱/メモリは未検証。
- 評価ラベルは DOM 由来の弱参照で人間評価 0。Stage 2 の C 数値（category 0.9747 等）は研究側の別評価であり、本ブランチのプロキシ数値と同一ではない。
- 実 DeepSeek API 品質/課金は 0 回のため未検証。予算は試算のみ。
- Phase 17（v6/共有体験記憶/人格）と Phase 18（描画/UX）は未マージのため、本ブランチは Phase 16 フックに接続している。統合後の再配線（アダプタ）は別途必要。
- 以前の Phase 16 版の画面・音声レポートは git 履歴（`11cde2a:engawa/SCREEN_UNDERSTANDING_REPORT.md`）に保存されている。
