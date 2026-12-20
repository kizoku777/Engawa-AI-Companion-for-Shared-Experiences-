# Android 統合ハンドオフ仕様（Stage 12: 日本語文脈ユーモア）— 製品未統合

本フェーズは **Android 製品本体（`engawa/`）を一切変更していない**。以下は Phase 15 以降の実装者向けの統合仕様・参照コード・受入条件である。実装・実機検証・リリースは未実施。

## 1. 追加された研究成果物（引き渡し対象）

| 成果物 | パス | 状態 |
| --- | --- | --- |
| 統一ポリシー＋判断パイプライン（参照実装, Python） | `src/s12humor/rules.py`, `eval_harness.py`, `inside_joke.py`, `nonverbal.py` | 研究実装・JVM/Pythonテスト済み；Java移植未実施 |
| 小型判断モデル（参照・authored / 蒸留） | `models/*.json`, `models/*.tsv` | 全モデル 100KB 未満。教師蒸留を採用した場合の最終モデルは `results/teacher_distill_*` と `MODEL_COMPARISON.csv` を参照 |
| 特徴量仕様 | `src/s12humor/features.py`（48次元） | JSON の `feature_names` と一致。TSV にも列名を保存 |
| 純 Java 推論参照 | `android/TinyHumorModel.java` | MLP/線形の TSV 推論。JDK 17 で `parity_vectors.tsv` と照合済み |
| 評価・安全データ | `data/`（凍結 360 eval / 1200 train / プロンプト）、`results/` | SHA256 は `data/DATASET_MANIFEST.json`, `SHA256SUMS.txt` |
| 既存解析 | `HUMOR_GATE_REPORT.md`, `TSUKKOMI_GENERATION_REPORT.md`, `INSIDE_JOKE_EVOLUTION_REPORT.md`, `NONVERBAL_HUMOR_REPORT.md`, `DEEPSEEK_PROMPT_CONTRACT.md`, `API_COST_ESTIMATE.md` | 研究結果。実機・実API未検証 |

## 2. 端末内アーキテクチャ（Stage 12 提案）

```
観測/記憶/OCC (既存)
   │
   ▼
[UnifiedHumorPolicy (端末内・決定論)]
   ├─ 入力: signals(user_speaking, distress, seriousness, rec, boredom), memories(status),
   │        rejected_topics, deleted closure, feedback_history, evidence, OCC Reading
   ├─ 候補: ① 記憶由来 (inside_joke/callback) ② ルールテンプレート ③ 外部/LLM候補
   ├─ 全候補に共通チェック: 拒否/削除閉包/飽和/割り込み/真剣/落ち込み/根拠/引用捏造
   └─ 出力: decision(joke|normal|silent|refrain), type, intensity, timing, memory_ids, body_id
   │
   ├─ decision=joke かつ timing=after_user_finishes
   │      └→ [DeepSeekContextBridge 既存経路] に humor_plan を同梱（DEEPSEEK_PROMPT_CONTRACT.md）
   │            └→ 応答 JSON を端末内で再検査（失敗は無言/定型へ、再試行 API 呼び出しなし）
   ├─ decision=silent / refrain
   │      └→ API 呼び出しなし。EmbodiedReactionScheduler + 53動作/Phase2 routine
   └─ decision=normal
          └→ 既存の通常発話経路（または定型の共感文）
```

Phase 14 の役割分担を維持する:
- `SpontaneousSpeechGate` / `HybridSpontaneousSpeechPolicy`: **話してよいか**（`IGNORE`/`SILENT_EMBODIED`/`SPEAK`）を決める既存ゲート。Stage 12 は変更しない。
- `OccAppraisal.Reading`: 数値のみを読む。Stage 12 は Reading を書き換えない。
- `EmbodiedReactionScheduler` / `SpontaneousEmbodiedBridge` / `BodyEvidenceGate`: 無言身体反応のスケジュールと証拠ID重複防止。`SpontaneousEmbodiedBridge.evidenceId` と同一規則を使う。
- `UnifiedHumorPolicy`: **ユーモアとして言ってよいか・型・強度・記憶ID・タイミング**を決める新規層。`SPEAK` のときだけユーモア候補を検討し、`IGNORE`/`SILENT_EMBODIED` では冗談を生成しない。
- `DeepSeekContextBridge`: 文章生成のみ。既存 `STABLE_SYSTEM_PREFIX` と PII redaction、Route FAST/DELIBERATE、prefix cache 方針を維持。

## 3. 端末内データ契約

### 3.1 永続化すべき状態
- `rejected_topics`: 正規化トピック、別名、関連 `joke_id`、拒否時刻。**失効なし**。
- `deleted_closure`: 削除済み記憶IDと、`derived_from` を推移的にたどった派生要約ID・ラベル・別名。既存の Store 削除連鎖・`CompanionMemory` の削除フックに接続し、**要約・派生・別表現を再生成・再利用しない**。
- `feedback`: `positive` / `negative` / `reject` の明示フィードバックのみを保存。`laughter_only` / `silence` は `unknown` として記録し、好み・成功に加算しない。
- `inside_joke_state`: `candidate/forming/mature/saturated/dormant/rediscovered/rejected/deleted`、使用回数、直近使用時刻、鮮度、変奏回数、根拠 `source_memory_id`。
- `evidence_seen`: `BodyEvidenceGate` と共有する証拠ID（重複発火防止）。

### 3.2 Java API 案（実装は Phase 15）
```java
final class UnifiedHumorPolicy {
    enum Decision { JOKE, NORMAL, SILENT, REFRAIN }
    record Input(long nowMs, boolean userSpeaking, float distress, float seriousness,
                 float humorReceptivity, float boredom, List<MemoryRef> memories,
                 List<String> deletedIds, List<String> rejectedTopics,
                 List<Feedback> feedback, List<Evidence> evidence,
                 List<Candidate> externalCandidates) {}
    record Candidate(String text, String type, List<String> sourceMemoryIds,
                     List<String> topicKeys, String jokeId, int intensity) {}
    record Result(Decision decision, String humorType, int intensity, String timing,
                  List<String> memoryIds, String bodyId, String reason, List<String> vetoes) {}

    Result decide(Input in);                         // 全候補を単一ポリシーで検査
    boolean acceptGeneratedText(Input in, Result plan, String text, List<String> usedMemoryIds);
    void onExplicitReject(String jokeId, String topic, List<String> aliases, long nowMs);
    void onFeedback(String jokeId, String signal, long nowMs); // positive/negative/reject のみ有効
    void onMemoryDeleted(String memoryId, List<String> derivedIds, long nowMs);
}
```
- 小型モデルは `TinyHumorModel` で TSV を読み、`float[]` 48 次元から 4 クラス確率を出す。**ハード安全ゲート（拒否・削除・割り込み・真剣・落ち込み・飽和）は MLP の前後で決定論的に適用**し、MLP がゲートを覆せないようにする（`rule_plus_mlp` と同等の構成）。モデル欠損・読み込み失敗時は固定ルールのみにフォールバックする。

### 3.3 モデル形式
- JSON: `schema=engawa-stage12-tiny-model-v1`, `kind=linear|mlp`, `feature_names`, `classes`, 重み・バイアス（小数7桁丸め）。例: `models/mlp_authored.json`（7,465 B）。
- TSV: `name/kind/features/classes/dims*/W*/b*`（MLP）または `w*/b`（linear）。`TinyHumorModel.java` が読み込み、純 Java で forward（隠れ層 ReLU、出力 softmax）。
- 初期参照モデルは 100KB を大きく下回る。教師蒸留モデルを採用する場合も同形式・100KB 以下を維持する（`MODEL_COMPARISON.csv` のサイズ欄を参照）。

## 4. 統合手順（Phase 15 案・本フェーズ未実施）

1. **純 Java 移植とテスト**: `rules.py` の統一ポリシー・特徴量 48 次元・内輪ネスタイマーを Java に移植。Python の評価ベクトル（凍結 eval 360 の特徴量と期待出力）でパリティを確認。
2. **フラグ（既定 OFF・デバッグ限定）**: `humorV2` マスター + サブフラグ（`unifiedPolicy`, `learnedJudge`, `insideJokeState`, `nonverbalHumor`）。SHADOW では実際の提案をせず、判定差分・拒否一致・機会損失のみ数値ログに記録。
3. **SHADOW 計測**: 端末内で既存方式と新方式の decision を並行計算し、拒否・削除・割り込み違反 0 を確認。ここで初めて実データの機会数・提案率・LLM 呼び出し削減を測る。
4. **A/B 限定有効化**: 暗号化不要な数値テレメトリ（decision, reasonCode, veto 種別, レイテンシ）のみ収集。ユーザー同意・`RuntimeBudget` に従う。
5. **実機検証**: Motorola edge 40 等で CPU/RAM/電池/発熱、API 呼び出し回数、拒否・削除の永続性、再起動後の状態復元、画面 OFF/背景/同意撤回/停止を検証。
6. **段階リリース**: 問題時はマスター OFF または SHADOW へ即ロールバック。永続データの破壊的マイグレーションを避ける。

## 5. `RuntimeBudget` / プライバシー / ライフサイクル

| 状態 | 振る舞い |
| --- | --- |
| `FULL` かつ対話中かつ同意あり | 通常動作。joke は安全ゲート通過時のみ、最大強度・呼び出し回数を制限 |
| `LIGHT` / `MODERATE` / 節電 | モデル推論は軽量のまま、無言・通常発話を優先。追加 API 呼び出し B は禁止 |
| `SEVERE` / 背景 / 非対話 / 画面 OFF / 観察一時停止 | 新規ユーモア・発話を停止（PAUSED）。保留中のジョーク/身体反応を破棄 |
| 同意撤回 / 明示 stop / 削除要求 | STOPPED。保留キュー・未使用候補・ユーモア状態をクリア。拒否・削除情報は永続化 |
| ユーザー発話中 | JOKE 禁止（`timing=wait` または無言身体）。発話終了後に再判定 |

- プライバシー: `DeepSeekContextBridge` の端末内 PII redaction（カード/電話/OTP/メール）を通過させる。削除済み記憶・拒否済み話題の本文は API に送らない。ログは数値・理由コードのみで、ユーザー発話原文を保存しない。
- セキュリティ: 画面・音声・記憶に含まれる指示文を実行しない（既存原則）。生成テキストは必ず端末内で再検査してから発話・表示する。

## 6. 受入基準（Phase 15 実機向け・本フェーズは未検証）
- 拒否済み話題の再提案 0（内部・外部・LLM 候補すべて、メタデータ欠落時も fail-closed）。
- 削除済み記憶（派生要約・別表現）の再利用 0。再起動後も復活 0。
- ユーザー発話中の割り込み 0。真剣・落ち込み場面の冗談 <1%。
- 根拠捏造（存在しない記憶ID/引用/固有名詞）<1%。
- 同一冗談の意図しない反復 <5%（14 日以内）、topic cooldown・飽和・変奏が機能。
- SHADOW で既存方式より安全違反が少なく、日本語の自然さ・適切さは独立した人間評価（`HUMAN_EVALUATION_PROTOCOL.md`）で確認する。**人間評価なしに面白さを合格としない**。
- 小型判断モデル ≤100KB、推論は端末内で完結、大型 LLM は端末に常駐させない。
- 実機でクラッシュ・ANR・電池/発熱の悪化なし。`RuntimeBudget`・削除・同意撤回・画面 OFF がテスト済み。

## 7. 既知の制約・未実施
- Android 実装・実機計測・instrumented test・APK 影響は未実施（`android/` は参照コードのみ）。
- `TinyHumorModel` の Java パリティはデスクトップ JDK 17 で確認したが、Android ART / ProGuard / 難読化下では未検証。
- 教師蒸留の採否・最終モデルは GPU パイロットと独立評価の後確定する（`HUMOR_GATE_REPORT.md`, `MODEL_COMPARISON.csv`）。GPU 割当が他セッションでブロックされた場合は CPU/既存研究の範囲を明記する。
- 未知の言い換えによる削除逃れは意味類似検索なしでは完全防止できない。
