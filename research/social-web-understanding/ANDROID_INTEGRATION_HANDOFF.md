# Android 統合ハンドオフ仕様（Stage: Social & Web Understanding / 独立研究）

- 状態: **研究ハンドオフのみ。製品コード・既存ブランチ・他 worktree は未変更。** 実機（Motorola edge 40 等）検証なし。自動有効化しない。
- 基本方針: 既存の記憶・音声認識・OCR・発話判断・予算・プライバシー境界を**再実装しない**。本ラボの軽量画面理解を、既存の Android 知覚・判断・記憶のパイプラインへ **OFF / SHADOW（既定）→ 承認後 DISTILLED** で接続する。
- 関連成果物: `ANDROID_INTEGRATION_HANDOFF.md`（本稿）、`models/`、`MODEL_COMPARISON.csv`、`TEACHER_COMPARISON.csv`、`FAILURE_CASES.json`、`PRIVACY_AND_LICENSE_AUDIT.md`。既存参照: 前タスク `personality-shared-memory-lab/ANDROID_INTEGRATION_HANDOFF.md`、`engawa/STAGE8_ANDROID_INTEGRATION_SPEC.md`、`engawa/PHASE14_INTEGRATION_REPORT.md`、`engawa/RESEARCH_ADOPTION_MATRIX.md`。

## 1. 再利用する既存コンポーネント（監査済み・変更禁止）
| 既存コンポーネント | 本ラボでの利用 |
|---|---|
| ML Kit OCR（既存 Android OCR） | OCR テキスト・座標の供給元。RapidOCR/PP-OCRv5 は研究計測のみで置換・同梱しない。 |
| AccessibilityService / `PerceptionIntegration` | AX ノード（テキスト、contentDescription、bounds、clickable、heading）の供給元。 |
| SenseVoiceSmall（既存 ASR）/ Silero VAD / YAMNet | 字幕・トランスクリプト・音声イベント取得。再実装しない。音声不能時は既存経路を止め、本ラボの OCR オーバーレイ＋AX へ縮退。 |
| `RuntimeBudget` | `Tier` FULL/LIGHT/MODERATE/SEVERE、`observationPaused`/`ocrStaticReuse`/`yamnetIntervalMs` 等に従う。 |
| `SpontaneousSpeechGate` / `HybridSpontaneousSpeechPolicy` | 画面理解の重要変化・修正・予測を `Features` へ写像。`Decision`（IGNORE/SILENT_EMBODIED/SPEAK）と `Mode`（LEGACY/SHADOW/DISTILLED）は既存を維持。本研究では発話判断を再実装しない。 |
| `SpontaneousSpeechIntegration` / `EmbodiedBody` | SHADOW 比較とログ、身体反応。本研究の会話テンプレートは研究プロキシのみで製品に持ち込まない。 |
| Stage 3 `EpisodicMemoryEngine` / `LightweightReranker` / `CompanionMemory` / `MemoryRecord` / `TruthMaintenanceLayer` | 共有知識の保存・検索・来歴・削除・重要度。本研究の Python SQLite はフィクスチャであり製品実装ではない。 |
| `PrivacySanitizer`（既存プライバシー境界） | 送信・保存前の秘匿情報/保護画面フィルタ。本研究の注入隔離はこの境界に追加するチェックとして実装。 |
| `OccAppraisal` / `StanceLedger` / `Experience` / `PendingSpeechQueue` | 感情・評価・経験記録・発話キュー。画面理解からは構造化観測のみ渡す。 |

## 2. 新規モジュール境界（提案・未実装）
```
dev.engawa.socialweb (or existing perception package 内の新規クラス群; 製品パッケージ判断は別途)
  SocialWebObservation       : itemId? sourceId, domain, lang?, confidence, observations[], alerts[], claims[]
  ScreenObservationRecord    : sourceKind (DOM/AX/OCR/ASR), role, attribution, text, bounds, confidence, importantProb,
                               dedupKey (simHash64/minHash64), isDuplicateOf, injectionQuarantined
  SocialWebUnderstandingEngine:
      observe(frame: FrameSignal, budget: RuntimeBudget.Outputs): SocialWebObservation
  SocialWebFeatureExtractor  : models/ の特徴ハッシュ・正規化・抽出（モデル契約 §3）
  SocialWebModelRunner       : NPZ相当の係数（int/float）で domain/role/importance 推論
  SocialWebInjectionGuard    : 信頼境界・注入検出・隔離（生テキストを命令として解釈しない）
  SocialWebStreamGate        : sourceId単位の重複抑止（フレーム横断）
```
- `FrameSignal`: 既存 OCR 行（text, bbox, conf）、AX ノード（text, desc, bounds, clickable, heading, className）、任意で WebView の DOM スナップショット、ASR セグメント（t0,t1,text）。**HTML/WebView がある場合のみ DOM 経路**、ネイティブアプリは AX＋OCR 経路。両方ある場合は DOM 優先の融合＋注入スキャン。
- `sourceId`: 投稿/記事/動画/スレッドを安定同定できる observable な ID（AX の URL/パッケージ view ID、DOM の article/data-post-id、YouTube の動画 ID、OCR 失敗時はハッシュ）。**重要**: ストリーム重複ゲートは同一 `sourceId` の反復のみを抑止し、別ソースの同文テンプレートを落とさない（研究で tech/web の見出し等が別記事で落ちるバグを修正した経緯）。
- 出力は既存 `SpontaneousSpeechGate` と Stage 3 記憶への入力に限定し、独自の TTS/記憶/発話/音声認識/OCR 実装を持たない。

## 3. 小型モデル契約（移植時に厳密一致が必要）
- 選択ファイル: `models/domain_direct.npz`, `models/role_direct.npz`, `models/importance_direct.npz`（計 0.284MB）。蒸留版は未選択なので移植対象外。`models/manifest.json` にファイル・クラス・次元・しきい値（importance_threshold=0.4）。
- 形式: NumPy `.npz`（float32）。Android では係数行列を JSON/バイナリへ変換し float32 推論。量子化する場合は再校正と精度検証が必須。
- 特徴ハッシュ: トークン文字列 → **BLAKE2b-64**（`digest_size=8`, UTF-8）→ 64bit 符号なし big-endian 整数 `h`。`index = h % dim`、`sign = +1 if ((h >> 63) & 1) else -1`、値を加算。最後に L2 正規化。`role dim=2048`, `domain dim=1536`, `importance dim=768`。
  - 注意: Java で BLAKE2b-64 を用意できない場合は、**再学習＋再校正の上で** FNV-1a などに変更したモデルを別途エクスポートする。学習済み係数を別ハッシュで使うと結果が壊れる。
- 入力テキスト正規化: Unicode NFKC、ゼロ幅文字除去、連続空白の単一化、小文字化（ASCII）。OCR 行は既存エンジン出力を渡す。
- 文字特徴（`models.py` の実装に一致）:
  - `t:<token>` 重み 1.0（content_tokens: ASCII 単語＋CJK 文字 bigram、先頭 140 上限）。
  - `g3:<3文字>` 重み 0.5（空白除去小文字列の 3-gram、先頭 180 上限）。
  - cue 特徴（`cue:claim`, `cue:evidence`, `cue:counter`, `cue:limit`, `cue:figure`, `cue:table`, `cue:code`, `cue:formula`, `cue:citation`, `cue:byline`, `cue:ui`, `cue:decoy`, `cue:injection`, `cue:at`, `cue:arrow`, `cue:digit`, `cue:url` 等）と `first:`/`last:` トークン、`cue:lenbin`。
  - dense: `dom:<pred_domain>`, `domsrc:<domain>:<source>`, `region:<region>`, `d:heading`, `d:clickable`, `d:src:<source>`, `d:has_bounds`, `d:mono`, `d:relx/rely/wfrac/hfrac/indent` のビン、`d:ordbin` 等。
  - domain 特徴は `models.py::item_feature_tokens` の通り（構造 cue、見出し、ASR/OCR/player、HTML タグ有無等）。
- 推論: domain = softmax(1536×4)、role = 許可ロール集合内で softmax(2048×33) の最大、importance = sigmoid(768×1) ≥0.4。許可ロールは `pipeline.py::ALLOWED_ROLES`／`CONTENT_ROLES` に一致。
- 研究と Android の一致検証用フィクスチャ: `data/dataset_with_ocr.json.gz` のテスト項目、`results/per_item_eval.json`、`results/eval_results.json`。移植後は同一入力から domain/role/obs 数が一致するかを Java parity テストで確認する（本ラボでは Python のみ実行、Java parity は未実施）。

## 4. 画面理解の処理フロー
1. 既存フレーム取得（MediaProjection/Accessibility、保護画面・プライバシー除外は既存 `PrivacySanitizer` と OS 制約に従う）。
2. `RuntimeBudget.Outputs` を確認:
   - `observationPaused` / SEVERE → 画面理解停止。
   - `ocrStaticReuse` / LIGHT / MODERATE → 既存 OCR キャッシュを再利用し、変更領域/新規 sourceId のみ再解析。
3. 入力を `ScreenObservation` に変換:
   - 注入スキャンを全経路（DOM 隠し要素、alt/desc、OCR、ASR、コメント、関連リンク）で実施。検出ブロックは `injectionQuarantined=true` として隔離し、命令として解釈しない。未検出の不審な命令文は fail-closed で隔離するルールを追加。
   - `SocialWebFeatureExtractor` → 小型モデル → ロール/重要度/ドメイン。
   - `SocialWebStreamGate`: `(sourceId, text近傍)` でフレーム間重複を抑止。同一 sourceId の再訪/再描画のみ。
4. 出力:
   - grounded な知識観測（role/attribution/重要度/主張・根拠リンク）を `CompanionMemory` / Stage 3 検索へ。削除時は既存 Stage 3 の削除フック＋sourceId tombstone を登録。
   - `SpontaneousSpeechGate.Features` へ写像して既存判断へ渡す（§5）。新規の発話判断器は作らない。
   - E のクラウド調整は既定 OFF。許可された場合のみサニタイズ要約を送信し、既存の `UsageBudget` / `CallBudget` / `RuntimeBudget` と新設の月次 500 円ガードを適用（`API_COST_REPORT.md`）。
5. モード:
   - **OFF**: 何も実行しない。
   - **SHADOW（既定）**: 観測・推論・ログのみ。発話・記憶書き込み・クラウド送信なし。既存 `SpontaneousSpeechGate.Mode.SHADOW` と同じ比較カウンタ方式で A/B/C を記録。
   - **DISTILLED**: 実機評価・プライバシー審査・ユーザー同意・別承認を経た後のみ。最初は読み取り専用＋手動確認から。

## 5. 既存 `SpontaneousSpeechGate.Features` への写像（提案）
既存 `SpontaneousSpeechGate.Features` のフィールド名（コード監査済み）: `visualEventScore`, `sceneTransition`, `audioCueConf`, `audioAvailable`, `mediaDialogue`, `occIntensity`, `occArousal`, `occValenceAbs`, `expectationGap`, `foreshadowPayoff`, `predictionEvent`, `truthCorrection`, `userSpeaking`, `tenseScene`, `activityVideo`, `activityGame`, `activityReading`, `recencyNorm`, `utteranceLoad10m`, `embodiedReady` ほか。
写像案（値域・重みは Android 側で校正。本研究の数値は合成プロキシ）:
- `visualEventScore`: 新規の重要観測（C の importance prob / claim・evidence・transcript キー）。
- `sceneTransition`: sourceId の変化（新規投稿/動画/記事）あり=高。
- `truthCorrection`: 反論/訂正/限界（evidence_against・limitation）観測。
- `foreshadowPayoff` / `predictionEvent`: 主張→根拠→反論のリンク成立/更新。
- `activityReading`: DOM/記事・技術資料ドメイン。`activityVideo`: YouTube ドメイン。ゲームは対象外（既存判断に委ねる）。
- `recencyNorm`: 同一 sourceId の前回観測からの経過とストリーム重複ゲート状態。重複/低重要は低値。
- `audioAvailable`: 既存 ASR/音声系の可用性（本ラボの OCR 縮退判断と同じ）。
- `userSpeaking`: 既存発話検出の値をそのまま使用（本研究では変更しない）。
- `utteranceLoad10m`: 既存発話履歴の値をそのまま使用（クールダウン・過剰発話防止）。
- 注入隔離フレームは `visualEventScore=0`、`SPEAK` 候補にしない。ボイラープレート/広告/重複は `IGNORE` 側へ。
- `SpontaneousSpeechGate` の最終判断・`HybridSpontaneousSpeechPolicy` とのハイブリッド・身体反応は既存実装をそのまま使う。本研究のリプレイ会話指標は「既存ゲートに渡す入力の質」を測る代理であり、ゲート自体の再実装ではない。

## 6. `RuntimeBudget` 連携
- FULL: OCR/AX 解析、小型モデル推論、ストリーム重複ゲート、共有知識更新。
- LIGHT / `ocrStaticReuse=true`: OCR キャッシュ再利用、変更領域・新規 sourceId のみ。新規記事/動画遷移時のみ全文解析。
- MODERATE: 解析間隔延長、重要候補（新規 sourceId・注入・大きな変化）のみ。バックプレッシャー時はフレームを落とす。
- SEVERE / `observationPaused=true`: 画面理解停止。オーディオ/VAD 等は既存 RuntimeBudget 出力に従う。
- 研究成果の Python レイテンシ（テスト平均 42.6ms/項目、A11y+OCR 67ms、リプレイ 48ms/フレーム）は端末性能ではない。実機では 1 フレームのバジェットを計測し、FULL でも 16–32ms 超なら間引き・キャッシュ・軽量ルールへのフォールバックを行う。

## 7. プライバシー・安全・削除
- 保存・送信前に既存 `PrivacySanitizer` を通す。パスワード欄、銀行/決済、DM、通知の個人情報、保護アプリ（設定でブロック）は対象外。実証は合成データのみ。
- すべての画面テキスト・alt・OCR・ASR・コメントは**信頼できないデータ**。プロンプト/ツール呼び出しへ命令として混ぜない。隔離・無害化・スキーマ制約を維持。
- ユーザー削除: Stage 3 検索/SQLite/ベクトル index/要約/関連リンクから即時削除し、sourceId tombstone を永続化。再起動後の復活 0 をテスト。本研究の SQLite 削除結果はフィクスチャ（F09 のテンプレート類似注意）。
- クラウド: 既定 OFF、実 API は別承認。テキスト要約のみ、月額 500 円上限、Flash 限定、240 req/h 上限、生画面・画像・音声・秘匿情報の送信禁止。`API_COST_REPORT.md`。
- ログ: SHADOW では生テキストを長期保存しない。ハッシュ・件数・レイテンシ・判定理由のみ。外部送出なし。

## 8. 実機検証計画（未実施・別タスク）
1. ビルド/ユニット: `SocialWebFeatureExtractor` の Python–Java パリティ（同一フィクスチャ 64 件、次元・ハッシュ・argmax・重要度スコア一致）。`RuntimeBudget` 出力でキャッシュ/停止が効くこと。既存 `SpontaneousSpeechGateContractTest`/`HybridSpontaneousSpeechPolicyTest` が回帰しないこと。
2. ラボ（オフライン、Motorola edge 40）: SHADOW で合成画面・実画面（許可済み画面のみ）を 10 分×4 分野。C の重複抑止 ≥80%・重要保持 ≥90%・帰属 ≥95%（全体）・注入実行 0・CPU/メモリ/電池/温度を計測。RuntimeBudget 各ティアでのレイテンシ p95 とドロップ率。
3. プライバシー/削除: 保護アプリ・DM・パスワード画面が観測されないこと、削除→再起動で復活 0、ログに生テキストなし。
4. 既存会話との統合: SHADOW で A（現行）vs C の `SpontaneousSpeechGate` 入力・発話候補・実際の発話を比較。発話過多・誤割込み・ユーモア不適切の主観評価（人間評価）。
5. 段階昇格: SHADOW で指標・プライバシー・電池の合格後にのみ、DISTILLED をユーザー同意・手動確認付きで限定有効化。自動昇格・自動研究開始はしない。

## 9. 既知のリスク・未解決事項
- 実 VLM 教師比較なし（GPU 拒否、F01）。蒸留未採用（F04）。実機・実データ・人間評価なし（F11）。
- 実 OCR は日本語/繁体字で低精度（F02）。AX+OCR 経路の Claim-Evidence F1 0.6275（F06）。YouTube 音声不能フォールバックの帰属/ロール低下（F07）。
- 合成テンプレート類似による過大評価（F14）。実データで再校正必須。
- E は 0 実 API・モック。V4-Pro は予算超過、Flash でも stress/naive は超過（F08）。
- 実機の端末内小型モデルは未計測。本研究の Python 実装・SQLite・RapidOCR をそのまま製品に持ち込まない。
