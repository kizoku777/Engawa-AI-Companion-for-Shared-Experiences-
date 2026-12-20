# Enabled Features Report — Unified Engawa Experience

更新: 2026-12-20 / 対象ブランチ: `integration/unified-engawa-experience`
基点: `origin/main` `147f6db` / Phase 1 fix cherry-pick `39e8cb0` → `3af672f` / Phase 7 merges `21ebee4`, `f0780a3` (`5b66cfe`)

> このレポートは「何が既定で有効か」「何がオプトインか」「何が未検証か」を分離する。品質凍結解除・本番有効化・公開はオーナー判断であり、このブランチでは行っていない。

## 1. 既定で有効なもの（existing product baseline + Phase 1 fix + adopted UX）

| 機能 | 既定状態 | 根拠・条件 |
|---|---|---|
| Phase 15 記憶・削除世代・tombstone・同意撤回・起動回復 | 有効 | `Store` schema v5 / `CompanionMemory` / `PrivacySanitizer`。Issue #21 の修正 `3af672f` を含む |
| 通常チャット・観察・記憶検索（legacy 経路） | 有効 | 既存 `Ai` / `CompanionMemory`（`memorySearchMode=legacy`）/ `MemoryArchive` / `Rules`。`Store.related` は最新500件制限を廃止し全記憶行（最大10,000件）を候補にする |
| 自発発話ゲート | **LEGACY 既定** | `SpontaneousSpeechIntegration`。SHADOW は debug ビルドの開発者設定のみ。DISTILLED は設定から到達不能 |
| 身体性 v3 / 既存53動作 / EmbodiedBody | 既存設定どおり | `bodyLegacyExpression` 等の既存フラグ既定を変更していない |
| 採用済み縁側・吹き出し・オンボーディング UX (`21ebee4`) | 有効 | Issue #5 採用デザインとして統合。`TimeTheme` / `VerandaEnvironment` / `OnboardingView` / `SpeechBubbleStyle` / `SpeechExpressionDirector`。新規の通常ユーザー設定は増やしていない |
| 吹き出しトーン同期・幅上限・接地影・予算表示の品質修復 (`f0780a3` Phase 6) | 有効 | `MuseOverlay` / `Veranda` / `MainActivity`。既存の縁側デザイン方針を維持 |
| プライバシーサニタイザのカード境界修正 | 有効 | `PrivacySanitizer.CARD_CANDIDATE`。電話番号の直後に続くカード番号が部分一致で取り残される不具合を修正（回帰テスト追加） |
| Phase 2-5 の削除・tombstone・出典契約（無効時も安全側） | 有効 | `Store.delete` / `deleteWorkEntries` が `MemoryLedger` の ID/hash tombstone と派生削除を記録。`deleteWork`/`clearAll`/同意撤回で連鎖清掃。新機能フラグ OFF でも既存の削除動作を弱めない |

## 2. 既定 OFF の統合候補（個別オプトイン）

すべて `UnifiedFeatureFlags` の `SharedPreferences` boolean。**既定値はすべて `false`**。通常設定 UI は追加していない（オプトイン評価は開発者・検証用）。

| Flag キー | 機能 | 実行経路 | 既定 | 有効化条件 / 注意 |
|---|---|---|---|---|
| `unifiedMemory` | 出典付き派生記憶、共有体験要約、内輪ネタ派生リンク、L6 pin、適応的忘却メタデータ、hash tombstone によるインポート復活防止 | `MemoryLedger` / `Store.refreshDerivedLedger` / `CompanionMemory.promptContext`（+3件まで）/ `Store.importMemories` | **OFF** | ON にしても DB schema・既存検索既定バックエンドは不変。`StoryGraph` digest の階層検索は既存 `NarrativeRecall.Options.hierarchy` が別途必要（既定 false のまま） |
| `unifiedCognition` | 観測/仮説/支持/反証/予測/訂正、キャラクター自身の意見、経験嗜好、感情余韻、関係性次元をプロンプトへ | `CognitionIntegration` → `MuseOverlay` の世界モデル文脈 / `ChatPanel` の文脈 | **OFF** | `cognitiveCompanion` が OFF でも記憶台帳側の意見・嗜好・感情・関係性は表示可能。`cognitiveCompanion` と併用すると Truth/Narrative も統合表示 |
| `unifiedHumor` | Stage 12 統一安全ガード、短いツッコミ、不整合への反応、内輪ネタ、反復抑制、話題クールダウン、無言身体反応、LLM 出力再検査ヒント | `UnifiedHumorPolicy` / `HumorState` / `TinyHumorModel` / `HumorIntegration` → `MuseOverlay`・`ChatPanel` の既存プロンプト文脈 | **OFF** | 追加 API 呼び出しは行わない。既存 DeepSeek 呼び出しの文脈に短い `[ユーモア方針]` を載せるだけ。ON でも拒否・削除・割込み・真剣/落ち込みはハード拒否 |
| `unifiedPerception` | X/YouTube/Web/アニメ/勉強・読書のドメイン別ルーティング（画像/テキスト/端末内）、同意・画面消灯・熱・オフラインの fail-closed、Stage 11 音響後処理 | `PerceptionRouter` → `MuseOverlay.evaluate` の画像送信判定 / `Stage11AcousticGate` → `MuseOverlay.acoustic` | **OFF** | 既存 `Ai` / `DeepSeekProtocol` / `ML Kit OCR` / Accessibility / SenseVoice / Silero / YAMNet / ScreenChangeAnalyzer を再利用。新しいモデル重みは非同梱 |
| `unifiedBudgetGuard` | 60時間/月・500円上限の推定と、残予算に応じた低重要度自動呼び出しの抑制 | `UsageBudget.reserveFor` ← `Ai.online` の予約直前 | **OFF** | ON のとき既存日額/月額上限を 500 円/月・500/30 円/日以下に切り詰める。オフライン・同意撤回・画面消灯・SEVERE 熱は従来どおり先に拒否 |
| `unifiedExperience` | 予約のみ（ランタイムでは未使用） | なし | **OFF** | Phase 9 評価は JVM の `UnifiedExperienceEvaluation` で実施。ランタイム自動発話には接続しない |

### オプトイン方法（検証用の例）

通常 UI は追加していない。検証端末のアプリ専用 SharedPreferences（`muse`）にキーを設定するか、テストから `UnifiedFeatureFlags.set(store, UnifiedFeatureFlags.MEMORY, true)` を呼ぶ。設定変更後は次回の `Store`/機能呼び出しから反映される。**実機でのオプトイン評価・既定有効化は未実施**。

## 3. 統合した Phase 7 成果（表示・UX）

| 成果 | ソース | 既定への影響 | 検証レベル |
|---|---|---|---|
| Stage 4 + V2 ポータブルキャラクター描画、ポータブルパック (`itako`, `aurora_pixel`) | `5b66cfe` + `f0780a3` | 描画エンジンは **OFF**（Debug 開発者設定のみ、Release は LEGACY に fail-closed）。ポータブルパック資産は同梱 | 実ピクセル Java2D ボード・18感情・36秒 GIF/MP4（`research/portable-character-visual-recovery/`）、JVM 回帰。**Android Canvas/実機は未検証** |
| P0 6件修復（二重顔、描画順序、左右変形、首切断・二重耳、キャラ交換破綻、感情初期化・余韻） | `f0780a3` | 上記エンジン内。既定 OFF のため LEGACY 表示は不変 | 修正前後 PNG 比較・実描画回帰テスト。Android 実 Canvas は未検証 |
| 縁側環境・時間テーマ・6段階オンボーディング・吹き出しスタイル・非言語演出 | `21ebee4` | 採用済み UX として有効 | Android 15 スクリーンショット・UX 端末テスト・JVM テスト（`ImmersiveVerandaUxTest` 等）。実機・人間評価は未実施 |
| 品質監査指摘の一部修正（吹き出しトーン同期、54% 幅上限、二重接地影、昼背景コントラスト、予算設定のスクロール・単位表記） | `f0780a3` Phase 6 + 本ブランチでのマージ解決 | 有効 | JVM テスト・レイアウトコード確認。実機見た目は未再検証 |

### 同梱物とサイズ

- 新規同梱: `assets/humor/mlp_authored.tsv` (約 9 KB), `assets/humor/linear_authored.tsv` (約 3 KB) — Stage 12 合成 authored ラベルの研究由来モデル。外部重み・有料モデル・大規模教師は非同梱。
- Phase 7 統合により `assets/characters/itako/`（既存 `webp512` の複製 103 枚 + JSON）と `assets/characters/aurora_pixel/`（Pillow 生成のテスト画像 4 枚）が同梱される。既存 `assets/engawa/` 原画は未変更。
- `acoustic` の Stage 11 成果は純 Java コードのみで重みなし。Stage 9/10/11 の学習モデル、Stage 12 教師モデル、Social/Web の VLM/埋め込みモデルは非同梱。
- 具体的な APK サイズ・SHA-256・同梱監査は `REGRESSION_REPORT.md` と `engawa/quality/unified/` を参照。

## 4. 有効化していないもの（明示）

- **既定有効化していない:** `unifiedMemory` / `unifiedCognition` / `unifiedHumor` / `unifiedPerception` / `unifiedBudgetGuard`、SHADOW 自発ゲート、DISTILLED 自発ゲート、Stage 4 ポータブル描画（Release 不可）、大型教師モデル、追加 API 呼び出し、新規通常設定項目。
- **本番・公開向けに未承認:** 品質凍結解除、`main` へのマージ、`0.6.0-preview` 公開、署名鍵登録・署名 APK、Motorola edge 40 実機検証。
- **既定 ON の UX (`21ebee4`) について:** オーナー採用済み Issue #5 デザインとして統合したが、Android 15 エミュレーターと JVM の範囲であり、実機での視認性・200% フォント・電池/熱・人間主観評価は未検証である。
