# Merge Blockers & Consolidation Sequence（マージブロッカー一覧と統合手順）

- **監査日:** 2026-12-20（JST）
- **対象スナップショット:**
  - `origin/main`: `11cde2aa40a8d704476943e2fb327fc50b7ea2eb`
  - **PR #28** (`integration/phase18-memory-intelligence`, OPEN, CLEAN, CI PASS): `5524fbd2d0953cc578f60ce85ecb89a4301d449f`
  - **PR #27** (`integration/phase18-character-experience`, OPEN Draft, CLEAN, CI PASS): `8b0f46e8bf840d03a6449138d7768ce03d000f79`
  - **PR #25** (`integration/phase17-shared-experience`, OPEN Draft, **DIRTY/CONFLICTING**, CI 未実行): `01068d3f17dfd66e904c7fce713a6dddcd48cbc1`
  - **PR #23** (`integration/unified-engawa-experience`, OPEN Draft, **DIRTY/CONFLICTING**, CI FAILED): `a2437698e9cc7d968a668637cd7ba2af2eda8dc9`

---

## 1. P0 ブロッカー（解消するまで `main` への統合・公開判定を行ってはならない）

### MB-P0-01：`MuseOverlay.evaluate()` の `autonomous()` 早期リターンによる Phase 16 統合中枢の完全バイパス
- **該当箇所:** `origin/main` (`11cde2a`) `engawa/app/src/main/java/dev/muse/plus/MuseOverlay.java:426, 3026-3035, 3087-3132` および `AutonomyHost.java`
- **事実:** `Ai.DEFAULT_MODE = DEVICE`（`Ai.java:31`）であり、`legacyCompanion` を明示 ON にしない限り `MuseOverlay.autonomous()` は **通常モード（`device` および `deepseek` の両方）で常に `true`**。そのため `evaluate()` は 3035 行で即 return し、以下の機能が通常本番経路で **一度も実行されない**:
  - `UnifiedExperienceController`（3105 行）
  - `UnifiedPerceptionRouter`（2992 行）
  - `UnifiedEscalationRouter`（2977 行）
  - `SpontaneousEmbodiedRouter`（2964 行）
  - `SpontaneousSpeechIntegration.observe()`（3091 行）
- **解除条件:** Phase 19 統合ブランチにて、単一契約オーケストレーション（`UnifiedExperienceController` + `SpontaneousSpeechIntegration`）を `AutonomyHost` 経路へ接続し、通常モード（`device` / `deepseek`）で発火する回帰テストを通過させること。

### MB-P0-02：記憶・振り返り・ユーモアのランタイム書込み経路欠損（Read-Only / Dead Writer）
- **該当箇所:**
  - `origin/main` (`11cde2a`): `ReflectionIntegration.reflect(...)`（呼出元 **0 件**）、`UnifiedMemoryLedger.putDerived(...)`（未呼出の `ReflectionIntegration.reflect:225` からのみ呼出）、`HumorIntegration.recordUse` / `onFeedback` / `onExplicitReject`（呼出元 **0 件**）。
  - `PR #28` (`5524fbd`): `MemoryCognitionBridge`（呼出元 **0 件**）、`SharedExperienceMemory.record*`（呼出元 **0 件**）、`Phase18Flags` 6 件中 5 件がランタイム未参照。
- **事実:** 読み出しコードと単体/計測テストは存在するが、実アプリ稼働中に構造化記憶・構造化振り返り・冗談の使用履歴やユーザー拒否を書き込む経路が存在しない。
- **解除条件:** PR #28 の schema v6 を正本としたうえで、`AutonomyHost` / `ChatPanel` / `MuseOverlay` から明示的なオプトイン書込みフックとユーザー拒否フックを接続すること（PR #25 の `AutonomyHost` 接続位置を参考にするが重複クラスは持ち込まない）。

### MB-P0-03：PR #23 のプライバシー回帰修正（`PrivacySanitizer.addCardFindings` 電話番号直後 PAN 再スキャン）の消失リスク
- **該当箇所:** `PR #23` (`a243769`) `engawa/app/src/main/java/dev/engawa/policy/PrivacySanitizer.java:245-272`（`UNI-FIX-02`） vs `origin/main` (`11cde2a`) / `PR #27` (`8b0f46e`) / `PR #28` (`5524fbd`)
- **事実:** `main`・PR #27・PR #28 には未だ旧 `while (m.find())` ループが残っており、`"090-1234-5678 4111 1111 1111 1111"` のように電話番号直後にクレジットカード番号が続く文字列でカード番号を見逃す。PR #23 をそのままクローズすると High 相当のプライバシー修正が消失する。
- **解除条件:** `PrivacySanitizer.addCardFindings` の 1 文字前進再スキャン修正と対応回帰テストを `main` 系（Phase 19 統合ブランチ）へチェリーピックしたうえで PR #23 をクローズすること。

### MB-P0-04：PR #25 の直接マージ禁止と `PersonalityEvolution` の消失防止
- **該当箇所:** `PR #25` (`01068d3`, `integration/phase17-shared-experience`)
- **事実:** PR #25 は PR #24 マージ前の分岐であり、`main` と競合（`DIRTY`）、PR #28 と **20 ファイル競合**、PR #27 と **5 ファイル競合**、`Engawa APK` CI 未通過、さらに 6 サブシステム（ユーモア・振り返り・発話調停・予算・フラグ・記憶 v6）を全面重複実装している。**直接マージは厳禁**。一方で、PR #25 の **`PersonalityEvolution.java`**（キャラクター自身の境界付き好み/意見/好奇心/余韻/5 次元関係性、削除可逆）は `main` にも PR #28 にも存在しない唯一無二の実装である。
- **解除条件:** PR #25 は直接マージせず、`PersonalityEvolution` と `AutonomyHost` 書込みシームのみを PR #28 schema v6 上へクリーン移植した後、PR #25 をクローズすること。

### MB-P0-05：月 500 円予算契約の既定未適用および残予算ハードコード（`0.8`）
- **該当箇所:**
  - `origin/main` (`11cde2a`) `UsageBudget.java:100-101` / `MainActivity.java:1287`（既定 `monthlyBudgetCents=1000` = **\$10 ≈ ¥1,500〜¥1,615/月**）
  - `origin/main` (`11cde2a`) `MuseOverlay.java:2981`（`.budgetRemainingFraction(0.8)` 固定値）
  - `origin/main` (`11cde2a`) `ApiUsage.java:27`（`JPY_PER_USD = 150.0` 固定、2026-12 実勢 161.5 に対し 7.7% 過小）
- **事実:** 既定設定のまま DeepSeek を利用すると月 500 円契約の約 3 倍まで消費可能であり、エスカレーション判定も実残予算を見ない。
- **解除条件:** 月 500 円契約に沿った既定上限・保守為替レート（例: 165 JPY/USD）・実残予算連携を適用し、実 DeepSeek API 請求との突合を完了すること。

### MB-P0-06：第一段階目標「YouTube・X・Web 内容理解 90% 以上」未達・Android 未移植・実機/人間評価未実施
- **該当箇所:** `research/social-web-understanding-stage2` (`57f0497`), `research/stage14-practical-mobile-screen` (`af68ccf`)
- **事実:** 研究ブランチ最良値でも意味内容理解（`important_points` 網羅率）は **60.13%**・未根拠率 **25.42%** であり、かつ Method C 自体が Android に未移植（`D`）。Motorola edge 40 実機評価・人間評価・実 API 計測がいずれも 0 件。
- **解除条件:** Social-Web Stage 2 の決定的ルール（Method C）を `UnifiedPerceptionRouter` へ移植し、Motorola edge 40 実機（YouTube / X / Chrome 計 90 場面以上）の人間採点で内容理解 ≥ 90%・未根拠 ≤ 5% を実証すること。

### MB-P0-07：`QUALITY_FREEZE.md` ガバナンス矛盾の未解消
- **該当箇所:** `origin/main` (`11cde2a`) `QUALITY_FREEZE.md`
- **事実:** `QUALITY_FREEZE.md` は現在も「Issue #21 未マージ」「新機能・schema v6・UI 変更凍結」と記述したままだが、既に PR #22 (`2c83d36`) と PR #24 (`11cde2a`) が `main` へマージ済であり、PR #28 は schema v6 を含み、PR #27 は縁側/吹き出し/オンボーディング UX を含む。ドキュメントと実運用が矛盾している。
- **解除条件:** オーナーの明示承認により `QUALITY_FREEZE.md` を現状（Issue #21 済・Phase 18/19 統合作業の許可範囲・公開リリース凍結の継続）へ更新すること。

---

## 2. P1 ブロッカー（Phase 19 統合完了・実機受入前までに修正すべき項目）

| ID | 問題 | 該当ファイル・コミット | 対応内容 |
|---|---|---|---|
| **MB-P1-01** | `Stage11AcousticGate` の `audioAvailable(false)` / `vadFrame()` 未連携と死コード `AcousticEventStateMachine.java` の重複 | `main` (`11cde2a`) `MuseOverlay.java:1738`, `UnifiedPerceptionRouter.java:64`, `AcousticEventStateMachine.java` | 死コード `AcousticEventStateMachine.java` を整理し、単一インスタンスの `Stage11AcousticGate` へ `PlaybackService` の音声可否と `SileroVad` 状態を連携する。 |
| **MB-P1-02** | 開発者フラグ 40 件超の分散・UI 不在（`Phase16Flags`, `Phase18Flags`, `CharacterAnimationFlags` の 0 UI 参照） | `main`, PR #27, PR #28 | 単一フラグ台帳へ整理し、デバッグ診断ダンプおよび単一検証プリセットを用意（通常ユーザー設定は増やさない）。未接続の `Phase18Flags` 5 件を整理。 |
| **MB-P1-03** | 公開用永続リリース署名鍵による `0.5.1-preview` → `0.6` 実機インプレース更新未検証 | 全ブランチ（CI は使い捨て鍵のみ） | オーナー管理下の正規リリース鍵で `0.5.1-preview` からの実機インプレース更新を確認。 |
| **MB-P1-04** | PR #27 と PR #28 の `README.md` / `README.en.md` 文書競合 | PR #27 (`8b0f46e`), PR #28 (`5524fbd`) | Java ソース競合は **0 件**。README 2 ファイルのみマージ時に統合解決すればよい。 |

---

## 3. P2 クリーンアップ項目（品質・保守性向上）

| ID | 問題 | 該当箇所 | 対応内容 |
|---|---|---|---|
| **MB-P2-01** | `main/java` の 0 呼出クラス（`AudioVideoClock`, `NarrativeEventProfile`, `PerceptionModelAcceptance`, `Stage7ModelPolicy`, `InMemoryStore`）および PR #27 の 0 呼出 V2 参照クラス（`EngawaCharacterRenderer`, `CharacterAnimationPhase14Adapter`） | `main` (`11cde2a`), PR #27 (`8b0f46e`) | テスト専用クラスを `src/test` へ移設し、本番 DEX の誤認・肥大化を防止する。 |
| **MB-P2-02** | `MASTER_INTEGRATION_MATRIX.csv` の過大記載修正（例: R12 `AcousticEventStateMachine` 統合済、Phase 16 統合経路が本番実行可能と読める記述） | `main` (`11cde2a`) `engawa/MASTER_INTEGRATION_MATRIX.csv` | 本監査の `MISSING_FEATURES_MATRIX.csv` に合わせて実態へ是正する。 |

---

## 4. 推奨する安全な PR 統合順序（Phase 19 統合ロードマップ）

以下の順序で進めることで、**コンフリクトを最小化しつつ全研究成果を失わず統合できる**。

1. **Step 0（ガバナンス承認）:** オーナーが `QUALITY_FREEZE.md` を更新し、Phase 18/19 の統合受入を明示許可する（公開リリース凍結は実機受入完了まで維持）。
2. **Step 1（PR #28 マージ — `5524fbd`）:** 現在 `CLEAN/MERGEABLE` かつ CI 全 3 ジョブ PASS。schema v6（`derived_memories`, `derived_sources`, `deletion_tombstones`, `SqliteMemorySearch`）を `main` の記憶正本として確定させる。
3. **Step 2（PR #27 リベース＆マージ — `8b0f46e`）:** PR #28 と **Java ファイル競合 0 件**（`README.md` / `README.en.md` のみ解決）。`.gitattributes` + LF 正規化キャラクターパック + Stage 4 実 Canvas + 縁側/吹き出し/オンボーディング UX + API 35 フィクスチャ修正を合流させる。
4. **Step 3（Phase 19 統合ブランチ `integration/phase19-core-consolidation` 作成）:** Step 2 完了後の `main` を基点に、以下のみをクリーンに実施する（**既存 PR #25 / #23 はマージしない**）:
   - PR #23 (`a243769`) から `PrivacySanitizer.addCardFindings` 修正（`UNI-FIX-02`）＋回帰テストをチェリーピック。
   - PR #25 (`01068d3`) から **`PersonalityEvolution`** を PR #28 schema v6 上へ単独移植。
   - **`AutonomyHost`** へ `UnifiedExperienceController`・`UnifiedPerceptionRouter`・`UnifiedEscalationRouter`・`SpontaneousSpeechIntegration`・`SharedExperienceMemory` 書込み・`ReflectionIntegration.reflect`・`HumorIntegration.recordUse/onExplicitReject` を一本化接続（`MuseOverlay:3026` のバイパスおよび `:2981` の固定 `0.8` 残予算を解消）。
   - `Stage11AcousticGate` の `audioAvailable`/`vadFrame` 連携と `AcousticEventStateMachine` 重複整理。
   - Social-Web Stage 2 Method C の決定的ルール（プラットフォーム分類・帰属・タイトル/要点抽出）を `UnifiedPerceptionRouter` へ移植。
   - 予算既定値（月 500 円契約・保守為替 ≥ 165 JPY/USD）の統一と開発者フラグ整理。
5. **Step 4（旧 PR の整理）:** Step 3 のチェリーピック完了を確認した後、**PR #23** と **PR #25** を「統合・置換済」としてクローズする。
6. **Step 5（最終受入・Motorola edge 40 実機評価）:** `FINAL_DEVICE_TEST_PLAN.md` に従い 30/60/120 分実機試験＋人間採点（YouTube/X/Web 90% 理解）＋少額実 API 請求突合を完了し、合格後にのみ既定有効化・公開判断を行う。
