# Engawa ロードマップ（2026-12-21）

[現在地](DEVELOPMENT_STATUS.md) · [main 統合準備](MAIN_MERGE_READINESS.md) · [First Milestone チェックリスト](FIRST_MILESTONE_CHECKLIST.md) · [研究一覧](REPOSITORY_INDEX.md)

**目的：ゲーム・アニメ・勉強・日常で一緒に見て、感じて、考えて、覚えている存在。** 認識精度と人間が感じる自然さを両立させる。設定を増やしすぎない。

> **現在地（2026-12-21）:** main は `38c044baf6055791f667dd92d2d71b284ea43e3b`（PR #33 を 2026-12-21T04:36:37Z にマージ済み、merge元 head `470708d`。親 `3a5ba66` は PR #29 Phase 18 canonical memory / schema v6 統合済み、PR #22 `2c83d36` Phase 15.1・PR #24 `11cde2a` Phase 16 を含む）。main 最新 CI は Engawa APK run `50729300988`（head `38c044b`、conclusion **success**、updated 2026-12-21T04:43:56Z）で `debug-apk` / `upgrade-from-051` / `android-tests` success（Android 15 emulator-5556、**106 passed / 0 failed / 21 skipped**、screen fixture passed、periodic captions passed）。`release-signed-apk` はジョブ success だが継続署名鍵 Secrets 未登録のため **署名 APK 未生成**。PR #33 で Phase 19 Method C 画面理解の前方移植（既定 LEGACY・release fail-closed、debug 限定 opt-in）、同意ゲート、同意撤回削除、schema v6 正本記憶再利用、C2-F03 同意 UI ラベル限定、Cycle 4 fixture 修正が main に統合済み（既存既定経路 A、debug 限定 opt-in / LEGACY 既定 B）。プロキシ参考値（X 132/140=0.9429、YouTube 131/139=0.9424、Web 134/140=0.9571、棄権 32/32 各、再訪 84/84）は固定 JVM DOM-proxy fixture のみで、実画面・人間ラベル・人間評価・実 API は未実施、Issue #26 正式受入は未達。本docs-only正本化ブランチ `t3/pr33-ci-integration-readiness` は未マージ。
>
> **品質・公開凍結（継続）:** Issue #21 回帰は修正・main 統合済み。公開リリース（0.6.0-preview 等）・タグ・署名鍵登録/変更・既定フラグ ON・公開判定はオーナーの明示判断まで凍結。実機 Motorola edge 40 30/60/120 分、実画面 Accessibility/ML Kit OCR、人間評価、実 DeepSeek API 請求突合が未実施のため公開判定は **NO-GO 継続**。新機能・UI の追加開発、未承認の研究統合、schema 変更、新規外部依存は行わない。詳細は [品質ゲート](../QUALITY_FREEZE.md)・[MAIN_MERGE_READINESS.md](MAIN_MERGE_READINESS.md)・[FIRST_MILESTONE_CHECKLIST.md](FIRST_MILESTONE_CHECKLIST.md)。

| 優先 | 作業・受入条件 |
| --- | --- |
| P0 | **PR #33 main 統合済み（`38c044b`、main CI run `50729300988` success）**: オーナーにより 2026-12-21T04:36:37Z に main マージ済み（本docs作業ではない）。残作業は本docs-only正本化ブランチ `t3/pr33-ci-integration-readiness` のレビュー・取り込み判断（別PR/直接統合、取り込み後headのCI再確認）、残ゲート（実機/人間/実API）確認、公開判断 |
| P0 | Issue #21 回帰5件は Phase 15.1（PR #22 `2c83d36`）で修正・main 統合済み。残るのは継続署名鍵登録と署名 APK・同一鍵更新、Motorola edge40 30/60/120分（実機未実施）、電池/発熱/FPS/PSS/録音許可/DRM/停止・削除・再起動・移行の実機確認、配布確認 |
| P0 | schema v6 正本記憶（`entries` / `derived_memories` / `derived_sources` / `deletion_tombstones`）は main（PR #29 `3a5ba66`）で実装・統合済み。派生要約・内輪ネタ・検索キャッシュの復活防止・同意ゲート・独立監査は PR #33（`38c044b`）の同意撤回削除・fixture 修正・main CI run `50729300988` green まで反映済み。実機での削除/再起動/移行確認は未実施 |
| P0 | **First Milestone（Issue #26 画面理解 90%）**: PR #33 で Method C を main に統合（分類 B）。固定 JVM DOM-proxy fixture では X 0.9429 / YouTube 0.9424 / Web 0.9571、棄権 32/32 各、再訪 84/84。**実画面（Accessibility + ML Kit OCR）・実データ・人間ラベル・人間評価・実 API・Issue #26 正式受入は未実施**であり、公開可・受入完了とは扱わない。残作業は [FIRST_MILESTONE_CHECKLIST.md](FIRST_MILESTONE_CHECKLIST.md) |
| P1 | ゲーム画面理解：実タイトル・ジャンル分割の独立ラベル、OCR多言語、状態機械とフレーム差分の強いbaseline、重大誤断定の保留。Stage9/10を無条件採用しない |
| P1 | 環境音：Stage11最終報告の監査、実音でprecision/recall/誤発火/min、ASR/VADとの分離・欠損ゲート |
| P1 | ユーモア：拒否・反復・文脈の安全ゲート、内輪ネタ、ツッコミのタイミング、無言表情。人間A/Bで面白さ・しつこさを検証 |
| P1 | 共同体験記憶・忘却・自発考察：独立検索・棄権、出典付き仮説と反証、小型モデルと構造化保存。大型常駐LLMを避ける |
| P1 | 表現：Animation V2 + Stage4 の製品統合は**品質・公開凍結中**（未統合ブランチ `feature/portable-character-animation` に保存）。再開時も 53 ID互換、口形優先、旧描画即時ロールバック、素材パック独立化を要件とする |
| P1 | UX：縁側背景（朝昼夕夜・雨、同じ家の連続性）、時間色・昼の変化、簡潔な初回導線、観察と送信の同意、会話吹き出しの間・読みやすさ・邪魔にならない動作。承認方針 [Issue #5](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/5) を確認。未確認のUX実装は完成としない |
| P1 | 研究候補（`research/glimmer-nemotron-cognitive-distillation` `8752da6` 等）: Glimmer/Nemotron 蒸留は A100 3 回 HTTP 503 により GPU 未取得・CU 0.00・学習/評価未実行・モデル重みなしで凍結（研究区分 E）。製品コード・既定フラグ・予算には影響させない |
| P2 | 22特徴の実分布校正、SHADOW・人手評価、必要なら再蒸留。十分な試験後のみDISTILLED段階解禁 |
| P2 | RR-03共通prefixと既存Aiの予算・single-flight経路の統合（現状は未接続 G）、実API試験は予算承認後、運用費用再測定。推定 token/費用は実請求ではない（[API_BUDGET_REPORT.md](API_BUDGET_REPORT.md)） |

### 素材交換性（次の実装要件）

キャラクターの絵・体型・耳/髪/尾などを描画コード、認知・感情・会話から分離する。安定した意味的な動作ID（既存53種）とバージョン付きmanifest、正規化座標、接地・関節・口形・レイヤー、任意部位、動作fallbackを持つ。PNG/WebP等の現行素材と将来の素材パックが互換または明示的な移行を持つこと。別素材へ変更しても認知・記憶を壊さず、素材なし/破損/不明スキーマでは既存表示に戻す。最終判断は [キャラクター仕様](CHARACTER_SPEC.md) と [動画引継ぎ](VIDEO_ANIMATION_HANDOFF.md) を参照。現時点では将来の設計要求であり、実装済みではない。

### 統合ルール

- 新規作業は最新の main から独立ブランチへ。未統合の研究は査読と個別移植を行い、研究ブランチを丸ごと製品に混ぜない。統合分類は A–G（main実行可 / 既定OFF / PR #33上（履歴・現在該当なし） / 他ブランチ / 研究 / 不採用 / 未接続）を [MASTER_INTEGRATION_MATRIX.csv](MASTER_INTEGRATION_MATRIX.csv) と [MAIN_MERGE_READINESS.md](MAIN_MERGE_READINESS.md) §5 で管理する。PR #33 統合済み成果は A/B に再分類済み。
- フラグは既定 OFF/LEGACY、通常設定不増、同意・停止・削除・予算の回帰を維持。新規依存、schema 変更、有料 API、GPU は承認なしで追加しない。実機チェック項目は [REAL_DEVICE_CHECKLIST.md](REAL_DEVICE_CHECKLIST.md)（未実施）。
- 「実装」「合成/代理評価」「エミュレーター」「物理端末」「人手評価」「公開」を区別。CI 成功（main run `50729300988` の Android 15 エミュレーター 106 passed / 0 failed / 21 skipped を含む）だけで一般利用可・実機達成・Issue #26 受入完了としない。推定 token/予算は実請求ではない。
- ソフトウェア、素材、学習データ、モデル、名称の配布条件を別々に確認。公開リリース・タグ・署名鍵・既定 ON・破壊的 DB 移行はオーナー承認待ち。
