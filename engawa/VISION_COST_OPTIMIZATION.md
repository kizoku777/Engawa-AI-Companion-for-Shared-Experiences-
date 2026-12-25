# 画面処理 API コスト最適化 実装・引き継ぎガイド（2026-12-25 JST）

このドキュメントは、他の AI エージェントおよび開発者が **「何を方針に、何をやって、何を実装したのか」** を即座に把握し、誤って方針を壊したり重複実装したりしないための引き継ぎ正本です。

---

## 1. 開発方針（Why & Scope Guard）

- **開発方針（補足：既定テンポと予算ガード分離）:** 2026-12-25 時点の標準モード（既定）は **「軽快テンポ＋月 500 円予算ガード ON」**（静止待ち `1.0s` / 観察下限 `10s` / 最短発言間隔 `12s` / 画面優先）を採用。オプトインのターボモード（`0.65s` / 最短 `6s` / 日額・月額上限バイパス）は引き続き既定 OFF のまま維持。
- **最優先課題:** 既存の API 使用量の **約 85%** が画面処理（画像送信・全文テキスト送信・過剰な VLM エスカレーション）に集中していたため、**画面処理パイプラインのみを重点的に最適化**。
- **意図的に触っていない領域（変更禁止の理由）:**
  - 文章生成プロンプト・人格（`PersonalityPromptAssembler`, `AutonomyPersona`, `Commentary`）
  - 感情制御・立ち絵表情（`ExpressionPaceGuard`, `MoodEngine`, `EmbodiedBody`, `PsdTachie*`）
  - ハイブリッド 2.5D アニメーション（`Stage4CharacterRenderer`, `itako_hybrid_rig`）
  - → ユーザー評価で「文章生成と感情制御はすでにほぼ完成に近い」と判断されており、画面処理のコスト・遅延・発熱対策に集中する方針。
- **セキュリティ・プライバシー・配布衛生:**
  - `offline`, `shareContext`, `observe`, `observeVision`, `deepseekImages`/`cloudVision`, `Rules.confidential(...)`, `Rules.endpoint(...)`（HTTPS のみ・リダイレクト禁止）の fail-closed 制約を維持。
  - アプリ切替・画面オフ・全削除時は全フィルタ状態・メモキャッシュ・既読行セットを即時クリア。
  - 公開リポジトリ・公開 APK に第三者の立ち絵素材（`psd_tachie_bundled`, `*.psd`）は一切同梱しない。

---

## 2. 実施履歴（`main` 直統合コミット）

| コミット | 内容 | 検証結果 |
| --- | --- | --- |
| `d02b7b56` | `origin/main`（PR #38 2026-12-22 更新）を保持しつつ、UX・ターボモード・ローカル PSD 読込・ハイブリッド 2.5D リグ・README 更新を統合 | JVM 単体・Lint・APK 成功。Android CI で `OverlayTest` 1 件のみ失敗 |
| `36de4dbe` | **画面処理最適化 Phase 1:** OCR/VLM 解像度分離＋パッチ整合 WebP Q75、`VisionEscalationFilter`、`SceneMemo` / `SceneMemoCache`、`VisionPerceptionClient`、`Keys.saveScoped`/`readScoped`、`ApiUsage` 単価表追加、設定ダイアログ、`OverlayTest` 修復 | [CI #51748447125](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/51748447125) **全 4 ジョブ成功（オールグリーン）** |
| `7c98652a` | **画面処理最適化 Phase 2:** ①v3 既定パス（`AutonomyHost`）へのフィルタ＆2 段視覚分離の接続、②Text-First ルーティング＋新規テキスト差分圧縮（`ScreenTextCompressor`）、③API タブでの画面コスト割合・キャッシュ率警告・節約統計の可視化、④本ドキュメント作成 | [CI #51751555868](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/51751555868) **全 4 ジョブ成功** |
| `c3527e23` | **軽快デフォルト＋予算ガード分離:** 標準テンポを静止待ち `1.0s` / 観察下限 `10s` / 最短発言 `12s` / 予算ガード ON へ刷新（ターボモードは `0.65s` / `6s` / 上限バイパスのまま維持） | ローカル全検証・CI 確認対象 |
| `688c8550` | **画面処理最適化 Phase 3（P2 完了）:** `VisionCompositeBuilder` による適応的 2×2 グリッド結合（アクション・動画で同トークン代 4 倍時間文脈）＋OCR 低信頼度領域のオンデマンド ROI 拡大（DeepSeek は `Full+ZOOM` 1 枚合成、Qwen 等は小 ROI 別添）、設定トグル・API タブ統計 | ローカル全検証・CI 確認対象 |
| （本コミット） | **画面処理最適化 Phase 3 仕上げ:** ①`Full+ZOOM` 合成時の ROI アスペクト比維持（`fitCenteredRect` 中央レターボックス）、②通常モード（10 秒間隔）でゲーム・動画の 2×2 グリッドが発火するよう許容スパン `45s` 対応、③`ChatPanel` の細部質問（`isDetailQuery`）から `userDetailQuery`＋上下方向 ROI 連動を配線 | ローカル全検証・CI で検証 |

---

## 3. 実装マップ（ファイル・設定キー・責務）

### 新規クラス（`engawa/app/src/main/java/dev/muse/plus/`）

| クラス | 役割 | 主な設計ポイント |
| --- | --- | --- |
| `VisionImageEncoder.java` | OCR 用画像とクラウド VLM 送信画像の分離・パッチ整合・WebP Q75 変換 | DeepSeek 42px 整合＋最小面積 `>= 295,936 px`（`~544×544`、自動拡大回避）＆長辺 `<= 798 px` → **182〜196 tok**。Qwen 32px（`640×288`=182 tok）、Claude 28px、OpenAI 32px×1.2、Gemini low（280 tok）対応 |
| `VisionEscalationFilter.java` | クラウド送信前の端末内フィルタ・予算ガバナー（純 Java） | DRM 黒画面検知、64-bit dHash リング（12 件・ハミング距離 ≤ 6）による視覚エコー再利用、1D 輝度投影相互相関によるカメラパン/スクロール除外、反復 UI の EMA 自動減衰マスク、64 ビン HSV Bhattacharyya ツイン比較カット検知、1 時間スライディング上限（残 30% 未満で閾値・クールダウン強化）、`PowerManager` サーマル連動 |
| `SceneMemo.java` | Stage 1 視覚メモの不変データモデル（純 Java） | 中立な観察事実と `uncertain_or_occluded`（断定禁止）を分離。Markdown コードフェンス・破損 JSON を安全にパース |
| `SceneMemoCache.java` | 動的 TTL 付き視覚メモキャッシュ＋エコー引き当て（純 Java） | 戦闘 `6s` / 動画・メニュー `15s` / SNS・Web `45s` / DRM 黒画面 `0s`（即時破棄）。視覚エコー再利用 `120s` |
| `VisionPerceptionClient.java` | Stage 1 中立視覚要約クライアント（画像→`SceneMemo` JSON） | 人格ゼロ固定プレフィックス `NEUTRAL_SYSTEM_PROMPT`（**1,024 tok 以上**で Qwen/Claude/DeepSeek キャッシュ下限を突破）、思考モード明示 OFF（`enable_thinking: false` / `thinking: disabled`）、`max_tokens: 180`、別枠 Keystore キー管理、DeepSeek/OpenAI 両形式のキャッシュヒット数パース |
| `ScreenTextCompressor.java` | Text-First ルーティング＋新規テキスト差分圧縮（純 Java） | X/SNS・ブラウザ・読書・勉強で十分かつ OCR 信頼度良好（`>= 0.65`）な文字（`>= 45` 字）がある場合は**画像送信をスキップ**。動画・ゲーム・画像投稿候補（`< 45` 字）・OCR 低信頼度・ダブルタップ時は画像を許可。時計/電池/ナビボタン等の定型語を除去し、直近 64 行の既読行を除外して最大 `550` 文字の新規差分だけ抽出 |
| `VisionCompositeBuilder.java` | P2 適応的 2×2 グリッド結合＋OCR 低信頼度 ROI 拡大 | 動画・ゲーム等の高動き時のみ 4 枚の `<=384px` サムネイルを連番 `1-4`・2px 黒枠付きで 1 枚合成（同トークン代で時間文脈 4 倍）。OCR 信頼度 `< 0.65` や字幕/HUD 帯欠落時のみ原寸 ROI 拡大（DeepSeek は `Full+ZOOM` 合成、Qwen/OpenAI/Claude は小 ROI 別添）。`scaled` 単一解放ガード＆アプリ切替・黒画面・破棄時即時 `recycle()` |

### 変更した既存ファイル

| ファイル | 変更内容 |
| --- | --- |
| `ScreenAccess.java` | 非 `bufferReuse` 時も OCR ビットマップを長辺 `1280px` 以下に制限。64×36 バッファを `VisualStats` と `VisionEscalationFilter.Fingerprint` で共有（追加 Bitmap 割り当てゼロ）。クラウド画像のみ `VisionImageEncoder.encode(...)` で WebP Q75 化 |
| `DeepSeekProtocol.java` / `Ai.java` | `VisionImageEncoder.toImageUrl`/`mimeType`/`rawBase64` を経由し、`data:image/webp;base64,...` と旧 raw base64 の両互換を維持。`guardEstInput` の WebP トークン見積りを現実値へ補正（`UnifiedBudgetGuard.IMAGE_TOKENS = 1024L` の互換定数は維持） |
| `Keys.java` | 既存メイン API キーを上書きしない `saveScoped` / `readScoped`（`encryptedVisionKey` / `visionKeyEndpoint`）を追加 |
| `ApiUsage.java` | `qwen3.7-flash` / `3.5` / `3.8`、`claude-haiku-5-5`、`gpt-6-luna` の参照単価定数を追加（既存 `deepseek-flash` と未知モデルのフォールバック単価は不変） |
| `MuseOverlay.java` | `OverlayTest` の `label.performClick()` 互換修正。`observeScreen()` / `requestScreenCommentary()` / `evaluate()` / **v3 既定パス `rememberFrame()` → `autonomy.observe(...)`** の全経路へフィルタ・Text-First・差分圧縮・2 段視覚分離を統合。`resetScene()` / `discardStaleState()` / `prepareForWipe()` で全キャッシュをクリア |
| `AutonomyHost.java` | v3 `think` リクエストの画面優先ヘッダで `ScreenTextCompressor.compressStateless(...)` を使用し、4,500 字のナビ文字混入を防止 |
| `MainActivity.java` | 設定の **「画面処理のコスト最適化（2段VLM分離）」** ダイアログ（`visionTwoStage` / `visionTextFirst` / 視覚プロバイダー / URL / モデル / 専用キー / 節約統計）。下部 **「API」タブ** に画面処理コスト最適化カード（画面費用割合・キャッシュ率 `<80%` 警告・設定状況・稼働中の節約統計・設定ショートカット）を追加 |
| `ScreenVisionOptimizationTest.java` | 上記 6 新規クラスの純 Java 単体テスト（13 テストケース規模） |

### SharedPreferences / Keystore キー一覧

- `visionTwoStage`（boolean, 既定 `false`）：2 段視覚メモ分離 ON/OFF
- `visionTextFirst`（boolean, 既定 `true`）：X/Web/読書/勉強での Text-First 画像スキップ ON/OFF
- `visionAdaptiveGrid`（boolean, 既定 `true`）：アクション・動画向け適応的 2×2 グリッド結合 ON/OFF
- `visionOnDemandRoi`（boolean, 既定 `true`）：OCR 低信頼度領域・字幕/HUD 帯のオンデマンド ROI 拡大 ON/OFF
- `visionProvider`（`"same"` | `"qwen"` | `"openai_compat"`, 既定 `"same"`）
- `visionUrl`（既定 Qwen: `https://dashscope-intl.aliyuncs.com/compatible-mode/v1`）
- `visionModel`（既定 Qwen: `qwen3.7-flash`）
- `encryptedVisionKey` / `visionKeyEndpoint`：Android Keystore 暗号化による視覚専用 API キー（メイン API キーとは別枠）

---

## 4. 他の AI が守るべき制約・落とし穴

1. **`OverlayTest#overlayBubbleOpensChatAndServiceStops`:** スクロール吹き出し内の `suggestion`（`TextView`）の `OnClickListener` を絶対に外さないこと。
2. **`VisionPerceptionClient.NEUTRAL_SYSTEM_PROMPT`:** キャラクター口調・現在時刻・アプリ名・動的状態を入れないこと。また **1,024 トークン以上**を維持すること（Qwen/Claude/DeepSeek キャッシュ下限）。
3. **`VisionPerceptionClient` の `Handler` 初期化:** 純 JVM 単体テストで `Looper.getMainLooper()` が未モックのため、静的フィールドではなく `postMain(...)` の遅延初期化を維持すること。
4. **`VisionImageEncoder.computeDeepSeek`:** 1:1 画像も含め最小面積 `>= 295,936 px`（`546×546` 等）かつ長辺 `<= 798 px` を維持すること（これ未満はサーバー側自動拡大でコスト増）。
5. **ベンチマーク JSON/CSV の誤コミット注意:** `:app:testDebugUnitTest` 実行後に `engawa/SCORECARD.csv` や `engawa/quality/...` がローカル計測値・改行差分で汚れるため、`git add` 時は必ず対象ファイルを明示指定し、それらは `git checkout --` で戻すこと。
6. **Windows ローカル Gradle:** `:app:testDebugUnitTest` と `:app:lintDebug` は同時実行せず分けると、`PrivacySanitizerTest#detectionFalsePositiveAndLatencyMetrics` の CPU 競合による偽陽性を防げる。

---

## 5. 残課題・次に着手できる候補

1. **適応的 2×2 グリッド結合 ＋ OCR 低信頼度 ROI 切り出し（P2）:** ✅ 完了（`VisionCompositeBuilder.java`）
2. **実機検証と請求突合（[Issue #26](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/26)）**
   - 最適化済みコードで個人用実機検証 APK をビルドし、Motorola edge 40 上で API タブの画面コスト割合・キャッシュ率・発熱・電池・体感テンポを実測。
3. **複数キャラ掛け合い・文脈 18 表情連携（研究ブランチ）**
   - 画面処理コストが十分下がった後に、研究ブランチの成果を `main` へ段階統合。
