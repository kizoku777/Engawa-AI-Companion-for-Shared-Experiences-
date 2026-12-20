# Engawa — Independent Integration Acceptance Audit Report

- **監査実施日:** 2026-12-20（JST）
- **監査ブランチ:** `research/core-product-acceptance-audit`（独立 worktree 上で実施。製品コード・`main`・他担当ブランチ無変更）
- **実行制約遵守:** GPU 0 回 / 有料 API 0 回 / 新規実装・モデル学習・UI 制作 0 件 / 既存成果の静的コード呼出経路監査（call-graph forensics）＋固定コミット時点の公開報告書検証。

---

## 0. エグゼクティブ・サマリーと総合判定

### 総合判定
- **公開リリース / 既定有効化（Go/No-Go）:** **NO-GO（不可）**
- **第一段階目標（YouTube・X・Web 内容理解 90% 以上 / 月 60h・500 円）:** **未達（NOT ACHIEVED）**
- **Phase 19 統合ブランチへの前進（Conditional Go）:** **条件付き可** — `QUALITY_FREEZE.md` 更新後、クリーンな **PR #28 → PR #27** を順にマージし、Phase 19 統合ブランチで **P0 ブロッカー 7 件**（特に `AutonomyHost` バイパス修正、ランタイム書込み接続、PR #23 プライバシー修正と PR #25 `PersonalityEvolution` の選択抽出、月 500 円既定整合、Social-Web Stage 2 ルール移植）を解消したうえで、Motorola edge 40 実機評価を実施すること。

### 今回の独立監査で新たに特定した最重要構造欠陥（コード呼出経路の直接証拠）
1. **`MuseOverlay.evaluate()` の `autonomous()` 早期リターンによる Phase 16 統合中枢の完全バイパス（CRITICAL / `F`）**
   - `Ai.DEFAULT_MODE = DEVICE`（`Ai.java:31`）のため、通常本番モード（`device`・`deepseek` の両方）で `MuseOverlay.autonomous()`（`MuseOverlay.java:426`）は **常に `true`**。
   - `MuseOverlay.evaluate()` は 3026–3035 行で `if (autonomous()) return;` するため、3087 行以降の **`SpontaneousSpeechIntegration`** および 3105 行の **`UnifiedExperienceController`（配下の `UnifiedPerceptionRouter`・`UnifiedEscalationRouter`・`SpontaneousEmbodiedRouter`）は通常稼働で一度も実行されない**。`AutonomyHost.java` に Phase 16 統合コードの参照は **0 件**。
2. **記憶・振り返り・ユーモアのランタイム書込み経路欠損（HIGH / `F`）**
   - `main` (`11cde2a`) では `ReflectionIntegration.reflect()`・`UnifiedMemoryLedger.putDerived()`（実呼出）・`HumorIntegration.recordUse/onFeedback/onExplicitReject` のランタイム呼出元が **0 件**。
   - PR #28 (`5524fbd`) でも `MemoryCognitionBridge`（呼出 0 件）・`SharedExperienceMemory.record*`（呼出 0 件）・`Phase18Flags` 6 件中 5 件がランタイム未接続。テストでは 100% 通過するが、実稼働で台帳へ書き込まれない。
3. **既存修正・固有成果の消失リスク（HIGH / `F`・`C`）**
   - Superseded 扱いの PR #23 (`a243769`) にのみ存在する **`PrivacySanitizer.addCardFindings` 電話番号直後 PAN 再スキャン修正（`UNI-FIX-02`）** が `main`・PR #27・PR #28 のいずれにも未反映（`"090-1234-5678 4111 1111 1111 1111"` を見逃す）。
   - 競合 PR #25 (`01068d3`) は直接マージ厳禁（6 サブシステム重複・20 ファイル競合）だが、**`PersonalityEvolution.java`**（キャラクター自身の境界付き好み/意見/好奇心/余韻/5 次元関係性、削除可逆）は `main` にも PR #28 にも存在しない唯一資産であり、無造作にクローズすると消失する。
4. **月 500 円予算契約の既定未適用と残予算ハードコード（HIGH / `A`・`F`）**
   - `main` 既定の `UsageBudget` は **`monthlyBudgetCents=1000`（\$10 ≈ ¥1,500〜¥1,615/月）** で、目標 ¥500 の **約 3 倍**。
   - `UnifiedBudgetGuard`（¥500 上限）は既定 OFF・UI トグルなし・為替 150.0 円固定（2026-12 実勢 161.5 円比 7.7% 過小）。さらに `MuseOverlay.java:2981` はエスカレーション判定へ `.budgetRemainingFraction(0.8)` をハードコードしている。
5. **第一段階「YouTube・X・Web 内容理解 90% 以上」は意味理解 60.13% で未達、かつ Android 未移植（CRITICAL / `D`）**
   - `social-web-understanding-stage2` (`57f0497`) の 97.47% は **代理 DOM ラベル上のプラットフォーム分類精度** であり、意味的内容理解（`important_points` 網羅率）は **60.13%**、未根拠トークン率 **25.42%**。しかも Method C 自体が Java 未移植で、Motorola edge 40 実機評価・人間評価・実 API 課金検証はすべて **0 件**。

---

## 1. 監査対象のスナップショット固定（2026-12-20 23:50 JST 時点）

未完成・オープン PR は固定コミット時点で評価し、途中経過を最終結果として扱わない。

| ブランチ / PR | 状態（スナップショット時点） | 固定コミット SHA | CI / マージ状態 | 監査上の位置づけ |
|---|---|---|---|---|
| `origin/main` | 基準ブランチ（Phase 16 マージ済） | `11cde2aa40a8d704476943e2fb327fc50b7ea2eb` | マージ済（JVM 687 PASS / Emulator 68/0/10） | 現行ベースライン |
| **PR #28** (`integration/phase18-memory-intelligence`) | OPEN (Ready) | `5524fbd2d0953cc578f60ce85ecb89a4301d449f` | **CLEAN / CI `50636498939` 3/3 PASS** | schema v6 記憶・検索正本候補（書込み配線は未完） |
| **PR #27** (`integration/phase18-character-experience`) | OPEN (Draft) | `8b0f46e8bf840d03a6449138d7768ce03d000f79` | **CLEAN / CI `50633136027` 3/3 PASS** | キャラクター・UX 正本候補（PR #28 と Java 競合 0） |
| **PR #25** (`integration/phase17-shared-experience`) | OPEN (Draft) | `01068d3f17dfd66e904c7fce713a6dddcd48cbc1` | **DIRTY / 競合 / APK CI 未実行** | 直接マージ不可（`PersonalityEvolution` と書込み位置のみ抽出対象） |
| **PR #23** (`integration/unified-engawa-experience`) | OPEN (Draft) | `a2437698e9cc7d968a668637cd7ba2af2eda8dc9` | **DIRTY / CI `50626290006` FAILED** | 置換済（`PrivacySanitizer.addCardFindings` 修正のみ救出後にクローズ） |
| `integration/core-product-consolidation` / Phase 19 ブランチ | **未存在**（`git ls-remote` 確認済） | — | — | 本監査の推奨手順に基づき今後作成 |
| 主要研究ブランチ（読取専用参照） | 固定研究ブランチ | `57f0497` (Social-Web Stage 2), `af68ccf` (Stage 14), `1fe6578` (Stage 13), `481528d` (Stage 12), `1982e06` (Stage 11), `4b6988a` (Visual Stage 4) | 完了研究 | 代理評価・不採用判断の正本 |

---

## 2. 統合漏れ監査サマリー（詳細: `MISSING_FEATURES_MATRIX.csv`）

全 39 項目をソースコードの実呼出経路ベースで分類した結果（クラスやモデルファイルの存在のみでは `A`/`B` と判定しない）：

| 状態コード | 分類定義 | 件数 | 主な該当項目 |
|---|---|---:|---|
| **A** | `main` で実行可能（本番既定経路で稼働） | **11** | `AutonomyHost` v3 基盤、Phase 15.1 プライバシー基礎、RuntimeBudget/最適化、`Store` v5＋`EpisodicMemoryEngine` ミラー、Stage 2 線形リランカ、`WorldModelSession`/OCC、Phase 11 反射、`ScreenAccess`、既存音響基盤（Silero/YAMNet/SenseVoice）、LEGACY 53 動作、旧 `UsageBudget`（\$10 既定） |
| **B** | `main` に実装済みだが既定 OFF（本番接続あり） | **3** | `EmbodiedBody`（B/HYBRID、v3 経路に正規接続）、`Hgb7Shadow`（shadow 比較）、`UnifiedBudgetGuard`（`Ai.java` 接続済、ただし UI なし・残高 0.8 固定問題あり） |
| **C** | 未統合 PR に存在 | **9** | PR #28 schema v6・`SqliteMemorySearch`、PR #27 Stage 4 実 Canvas・キャラクターパック・縁側/吹き出し/オンボーディング UX、PR #25 固有 `PersonalityEvolution` および重複スタック 5 件 |
| **D** | 研究成果のみ（Android 未移植） | **3** | **Social-Web Stage 2 Method C（YouTube/X/Web 分類・要点抽出）**、Stage 2 GPU クロスリンガル埋込上限（1.19GB）、Stage 9 `student9` 音響検出器（CC-BY-NC 非商用） |
| **E** | 不採用 | **2** | Stage 13/14 選択的 VLM 蒸留（0 件採用、`Stage9ModelContract` は常時 fallback）、Stage 11 `TinyTCNStudent`（240KB INT8、F1 0.300 で不採用） |
| **F** | **統合過程で消失または未接続** | **11** | **`UnifiedExperienceController`/`SpontaneousEmbodiedRouter`/`UnifiedEscalationRouter` の `autonomous()` バイパス**、**`SpontaneousSpeechIntegration` バイパス**、**`UnifiedPerceptionRouter` バイパス**、**`ReflectionIntegration.reflect` 書込 0 件**、**`UnifiedMemoryLedger.putDerived` 書込 0 件**、**`HumorIntegration` 学習/拒否書込 0 件**、**PR #28 `SharedExperienceMemory` 書込 & `MemoryCognitionBridge` 0 件**、**PR #23 `PrivacySanitizer.addCardFindings` 修正の未反映**、**死コード `AcousticEventStateMachine`＋`Stage11AcousticGate` の `audioAvailable`/`vadFrame` 未連携**、**`QUALITY_FREEZE.md` 矛盾**、**0 呼出本番クラス 5 件** |
| **合計** | | **39** | |

---

## 3. 11 サブシステム重複監査サマリー（詳細: `DUPLICATE_IMPLEMENTATIONS.json`）

| ID | サブシステム | 重大度 | 監査で確認された重複・多経路リスク | 正本（Canonical Owner） |
|---|---|---|---|---|
| DUP-01 | 記憶データベース | **HIGH** | `main` で既に 3 層（`engawa.db` v5 + `episodic_memory.db` + `narrative` JSON 台帳）、PR #25 と PR #28 で schema v6 が 20 ファイル衝突 | **PR #28 `Store` schema v6**（JSON 台帳を移行廃止） |
| DUP-02 | 記憶検索 | **HIGH** | `Store.related` (newest-500, 0/34) + `NarrativeRecall` + `EpisodicMemoryEngine` + `UnifiedMemoryIntegration` + PR #28 `SqliteMemorySearch` の 5 経路並存 | **PR #28 `SqliteMemorySearch`**（`CompanionMemory` 配下へ一本化） |
| DUP-03 | 人格・感情状態 | MEDIUM | `Mood`/`Appraisal`・`WorldModelSession`/OCC・`RelationshipProfile`・PR #25 `PersonalityEvolution`・PR #27 `EmotionDynamics` の連携設計 | `WorldModelSession`/OCC（短期）＋ **PR #25 抽出 `PersonalityEvolution`**（長期） |
| DUP-04 | 自発的考察 | **HIGH** | Phase 11 `worldModelReflect` (稼働中) vs Phase 16 `ReflectionIntegration` (書込 0) vs PR #28 `MemoryCognitionBridge` (呼出 0) vs PR #25 `StructuredReflection` (重複) | **`ReflectionIntegration` + schema v6**（Phase 11 と単一 `ReflectionTiming` へ統合） |
| DUP-05 | ユーモア・内輪ネタ | **HIGH** | `main` `UnifiedHumorPolicy`/`TinyHumorModel` (読取専用) vs PR #25 `JapaneseHumor`/`TinyHumorJudge`/`InsideJokeStateMachine` (完全重複) | **`main` `UnifiedHumorPolicy` + `TinyHumorModel` + `HumorStateStore`** |
| DUP-06 | 発話判断 | **CRITICAL** | 4 つの発話経路（`AutonomyHost`・旧 `evaluate()`/`UnifiedExperienceController`・Phase 11 反射・`maybeSpontaneousMemory`）が並存し、統合調停器が v3 本番でバイパス | **`AutonomyHost` ＋ 統合接続済 `UnifiedExperienceController`**（単一契約） |
| DUP-07 | 画面認識 | **HIGH** | `ScreenAccess` 稼働中、`UnifiedPerceptionRouter` はバイパス＋契約のみ、Social-Web Stage 2 Method C は Python 研究止まり | **`ScreenAccess` + `UnifiedPerceptionRouter`（Method C ルール移植済）** |
| DUP-08 | 音響認識 | MEDIUM | `AcousticEventStateMachine.java`（0 呼出の死コード）と `Stage11AcousticGate.java`（2 箇所に別インスタンス、`audioAvailable`/`vadFrame` 未連携）が並存 | **`PlaybackService` + `SileroVad` + 単一 `Stage11AcousticGate`** |
| DUP-09 | アニメーション制御 | MEDIUM | `WebpMascot` / `EmbodiedBody` / `PortableCharacterController` (PR #27) に加え、PR #27 内に 0 呼出 V2 参照クラス 2 件残存 | **`EmbodiedBody` → `WebpMascot` (LEGACY) / `PortableCharacterController` (Stage 4)** |
| DUP-10 | API 予算制御 | **HIGH** | `UsageBudget` (\$10/月 既定 ON) + `UnifiedBudgetGuard` (¥500/月 既定 OFF) + PR #25 `Phase17Budget` の 3 重構造、かつ残予算 0.8 固定 | **`UnifiedBudgetGuard` + `UsageBudget` 単一台帳化（¥500 既定・為替 ≥165）** |
| DUP-11 | 開発者フラグ | **HIGH** | 40 件超のフラグが 7 クラス以上へ分散（`Phase16Flags` 10 件・`CharacterAnimationFlags` 7 件に UI なし、`Phase18Flags` 6 件中 5 件未使用、PR #25 `Phase17Flags` 重複） | **単一デバッグフラグ台帳（通常ユーザー設定は不増）** |

---

## 4. 第一段階の完成条件および最終受入試験の要点

- **第一段階完成条件（詳細: `FIRST_MILESTONE_CHECKLIST.md`）:**
  - 分類精度（代理 DOM 97.47%、未移植）と意味理解精度（**60.13%**、未根拠 **25.42%**）を明確に分離した結果、**90% 目標は明確に未達**。
  - 月 60 時間・500 円契約は、`main` 既定の上限超過（約 ¥1,500〜¥1,615）・為替 150 円固定・残高 0.8 固定・実 API 0 回の 4 点により **未保証**。
- **マージブロッカーと統合手順（詳細: `MERGE_BLOCKERS.md`）:**
  - P0 ブロッカー 7 件・P1 4 件・P2 2 件を定義。**PR #28 → PR #27 → Phase 19 統合ブランチ（PR #23 プライバシー修正＋PR #25 `PersonalityEvolution` 抽出＋`AutonomyHost` 配線＋Method C 移植＋予算統一）→ PR #23/#25 クローズ** の安全手順を提示。
- **最終受入試験計画（詳細: `FINAL_DEVICE_TEST_PLAN.md`）:**
  - 既存の JVM 687+ テスト・プライバシープローブ 12/12・リプレイ/障害注入 28/28・CI エミュレーター試験を再利用し、重複研究を行わず **Motorola edge 40 実機 30 分 / 60 分 / 120 分チェックリスト** と **90 場面実アプリ人間採点プロトコル** を整備。

---

## 5. 成果物一覧（`research/core-product-acceptance-audit/`）

1. `INTEGRATION_ACCEPTANCE_REPORT.md` — 本統合受入監査レポート
2. `MISSING_FEATURES_MATRIX.csv` — 全 39 機能の A〜F 統合状態マトリクス
3. `DUPLICATE_IMPLEMENTATIONS.json` — 11 サブシステム重複監査 JSON
4. `FIRST_MILESTONE_CHECKLIST.md` — 第一段階 90% 目標・月 60h/500 円予算契約監査
5. `FINAL_DEVICE_TEST_PLAN.md` — Motorola edge 40 30/60/120 分最終受入試験計画
6. `MERGE_BLOCKERS.md` — P0/P1/P2 マージブロッカーと安全統合手順
7. `PROGRESS.md` — 監査作業ログ・固定 SHA・制約遵守証跡
