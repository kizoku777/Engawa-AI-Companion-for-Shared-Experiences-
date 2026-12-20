# Unified Engawa Experience — Roadmap

更新: 2026-12-20 / 対象ブランチ: `integration/unified-engawa-experience`（基点 `origin/main` = `147f6db`）

> **現在地:** 統合候補のコード・テスト・評価ハーネス・証跡・文書は揃ったが、**品質凍結は解除されていない**。新規統合機能はすべて既定 OFF。`main` へのマージ、公開リリース、既定有効化、署名鍵登録はすべてオーナー判断待ち。

## 1. このブランチで完了したこと

- Issue #21（Phase 15 Android 15 回帰 5 件）の修正 `39e8cb0` を `3af672f` として取り込み、Phase 15.1 の文書・証跡を `650a21b` から取り込み。
- Phase 2 記憶台帳（`MemoryLedger`）: 出典付き派生記憶、tombstone、削除連鎖、L6 pin、適応保持メタデータ、候補 500 件上限の解消。
- Phase 3 認知（`CognitionIntegration`）: 観測/仮説、支持/反証、予測/訂正、意見、経験嗜好、感情余韻、関係性次元を既存認知基盤に接続。
- Phase 4 ユーモア（`UnifiedHumorPolicy` / `TinyHumorModel` / `HumorState` / `HumorIntegration`）: 360 ケース・パリティと統一安全ガード、追加 API 呼び出しなし。
- Phase 5 知覚（`PerceptionRouter` / `AcousticEventStateMachine` / `Stage11AcousticGate`）: 5 体験ドメインのルーティングと音響状態機械（純 Java のみ、研究重み非同梱）。
- Phase 7 描画・UX: 採用済み `21ebee4` と P0 修復済み `f0780a3` を統合し、競合を解消。Java2D 実ピクセル証跡と汎用キャラクターパック仕様を同梱。
- Phase 8 予算: 60 時間/月・500 円/月の推定と優先度付きランタイムガード（既定 OFF）。
- Phase 9 評価: 5 活動 × 15 分の合成 JVM 比較ハーネスと生成ログ（実 API・実機・人間評価ではない）。
- 15 成果物（`MASTER_INTEGRATION_MATRIX.csv`, `ENABLED_FEATURES_REPORT.md`, `UNIFIED_ARCHITECTURE.md`, `MEMORY_INTEGRATION_REPORT.md`, `COGNITION_INTEGRATION_REPORT.md`, `HUMOR_INTEGRATION_REPORT.md`, `PERCEPTION_INTEGRATION_REPORT.md`, `EXPERIENCE_EVALUATION.md`, `API_BUDGET_REPORT.md`, `REGRESSION_REPORT.md`, `FAILURE_CASES.json`, `LICENSE_AUDIT.md`, `REPRODUCE.md`, `ROADMAP.md`, `README.md` / `README.en.md`）。

## 2. オーナー判断が必要なゲート（このブランチでは実施しない）

1. **品質凍結の解除**（`QUALITY_FREEZE.md`）と Issue #21 のクローズ判断。
2. **採用 UX / 描画エンジンの製品既定扱い**: `21ebee4` の既定 UX と `f0780a3` の P0 修復を、実機確認なしで公開版に含めてよいかの判断。
3. **統合フラグの既定有効化**: `unifiedMemory` / `unifiedCognition` / `unifiedHumor` / `unifiedPerception` / `unifiedBudgetGuard` は**個別に**段階評価し、オーナー承認があるまで既定 OFF を維持する（一括既定化しない）。
4. **継続署名鍵**の作成・GitHub Actions Secrets 登録、リリース署名 APK、同一鍵アップデート検証。
5. **リリース**: `main` へのマージ、バージョン/タグ付け、`0.6.0-preview` 公開。

## 3. 優先順位付きロードマップ

### P0 — 公開前の必須検証（未実施）

- [ ] **物理 Motorola edge 40 実機検証**: 起動・縦横・30/60/120 分連続稼働、電池/熱/PSS/フレーム時間、実ゲーム・YouTube・読書アプリでのオーバーレイ共存（DRM/IME 含む）。
- [ ] **Android Canvas / エミュレーターでの実描画確認**: Phase 7 ポータブル描画エンジン（Debug オプトイン）と統合後 UX を実 Canvas で確認。`f0780a3` の検証は Java2D 実ピクセルと JVM に留まる。
- [ ] **実 DeepSeek API による小規模検証**: 統合プロンプト（記憶出典・認知・ユーモア方針・知覚ルーティング）の品質、JSON 準拠、レイテンシ、実トークン/課金が推定内に収まるかを少額で確認（有料 API 0 回の制約解除後にオーナー承認で実施）。
- [ ] **人間評価**: ユーモアの面白さ・自然さ・煩わしさ、認知/記憶の信頼感、UX の主観評価（A/B、最低限の評価者数と倫理/同意手順を事前定義）。
- [ ] **実機 15 分 × 5 活動の旧 vs 統合比較**: 合成ハーネス（`UnifiedExperienceEvaluation`）を実セッションのログ・発話・描画・体感に置き換える。

### P1 — 既定化の判断材料（フラグ別）

| Flag | 既定化の前に必要な証拠 |
|---|---|
| `unifiedMemory` | 実機 10,000 行での検索遅延・PSS、実データでの tombstone/削除連鎖、`UnifiedStoreDeviceTest` の実行、バックアップ復元方針（オプトイン tombstone ガード）の製品合意 |
| `unifiedCognition` | 実 LLM でのプロンプト膨張・トークン費用、意見/嗜好/関係性のユーザー受容、誤った推測の抑制度合い |
| `unifiedHumor` | 実 LLM での面白さ・安全性（拒否/削除/真剣/割込み）、人間評価、無言身体反応の実機表示 |
| `unifiedPerception` | ML Kit OCR の言語別精度再評価、実アプリでのルーティング精度、音響ゲートの実機 RTF/電池、fail-closed の実機検証 |
| `unifiedBudgetGuard` | 実 API 使用量での 60 時間/月キャリブレーション、価格表更新、端末熱/画面消灯連携の実機検証 |

### P2 — 品質・性能・アクセシビリティ改善

- [ ] 残存 P1 UX/視覚 QA 項目の実機確認と修正（`research/character-experience-visual-qa/`, `FAILURE_CASES.json` の `UNI-OPEN-12`）。
- [ ] 200% OS フォントスケール、TalkBack 読み上げ順、コントラストの実機アクセシビリティ監査。
- [ ] 記憶台帳の JSON 走査が実機で高負荷になった場合のインデックス化（ただし schema v6 は品質凍結解除とオーナー承認が前提）。
- [ ] `UnifiedExperienceEvaluation` を実ログ再生・オフライン評価へ拡張（実 API を呼ばない範囲で）。

### P3 — 次期研究テーマ（本ブランチでは不採用）

- **音響（Stage 11）**: 研究用 student9/TinyTCN は ESC-50 由来で同梱不可、性能も目標未達。CC0/CC-BY/Apache データでの再学習と Android 実機 RTF 検証が前提。Silero VAD は既存任意ダウンロード経路の範囲で別途評価。
- **ゲーム/画面理解（Stage 13）**: DINOv2-small 教師は AUROC 0.9269 だが約 88MB で端末予算超過、蒸留線形学生は frame-diff に勝てず不採用。小型非線形学生 or 同意時のみのサーバ教師を別研究として検討。
- **SNS/Web（Social & Web）**: 実 X 画面が 0、GPU 教師未実行、見出しモデルはルールに敗北、ML Kit OCR 未再評価。ML Kit での画面構造・本文抽出・重複検出の再評価と、ライセンス確認済みの小型モデルだけを候補にする。
- **ユーモア（Stage 12/13）**: 教師比較・蒸留は GPU 未割当で未実行。現行の規則ベース + 極小 authored モデルを安全側の基準とし、実 LLM での方式 A 検証を先に行う。
- **禁止・非推奨の再試行**: 第 2 の感情エンジン、研究ラボ reranker/embedding の安易な同梱、毎観察の DeepSeek 呼び出し、オンデバイス LLM 常駐、AGPL/NC モデルの製品同梱。

## 4. このブランチの非ゴール

- `main` への直接マージ、強制プッシュ、公開リリース、タグ作成。
- 新規通常ユーザー設定 UI の追加、既定フラグの ON。
- 有料 API 呼び出し、GPU 学習、新規 Gradle 依存、DB schema v6。
- 未検証の研究モデル・重みの同梱。
