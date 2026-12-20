# Android 統合引き継ぎ（本研究成果物）

- 状態: **統合候補なし（GPU 未確保・教師未実行・蒸留前提未確認）**。本ブランチは研究のみで、`main`・`engawa/` 製品コード・アセット・既存研究を変更していない。
- 新規追加モデル: **0 件 / 0 bytes**（`models/README.md`）。教師重み（Glimmer 30B GGUF、Nemotron 8B BF16）は Android にも repo にも載せない。

## 1. 現行 Engawa 側の再利用点（変更不要）

- 画面取得: `SocialWebScreenEngine` / `UnifiedPerceptionRouter` / `ScreenChangeAnalyzer` / OCR（ML Kit / RapidOCR 研究）/ AX 可視行
- 記憶: Phase 16/18 schema v6 `Store`（entries / derived_memories / deletion_tombstones / 検索索引）、同意・削除伝播、tombstone 復活防止
- 発話・身体: `UnifiedHumorPolicy` + `TinyHumorModel`（Stage 12 由来）+ `SpontaneousEmbodiedRouter` + 既存 53 アニメーション ID
- 予算: `UnifiedBudgetGuard` / `UnifiedEscalationRouter` / `ApiCostGate` / `UsageBudget`
- 未来遮断: `EventTimeline` / `NarrativeUnderstanding` の `availableAt <= now`、削除済み・拒否済み話題の除外

## 2. 再利用可能な研究コード（CPU・GPU 非依存）

| ファイル | 用途 |
|---|---|
| `scripts/freeze_prior_inputs.py` | 既存研究入力の凍結監査（SHA 付き） |
| `scripts/build_glimmer_pilot.py` / `build_nemotron_pilot.py` | 入力と参照を分離した評価セット生成 |
| `scripts/evaluate_glimmer.py` / `evaluate_nemotron.py` | 画面/動画/選択確率の評価、校正、安全違反集計 |
| `data/pilot/*.jsonl` / `*_references.json` | 凍結評価セット（画像・動画本体は非保存） |
| `tests/test_pilot_integrity.py` | 漏洩防止・未来遮断・マニフェスト検証 |

## 3. 将来、小型候補を Android に引き継ぐ場合の必須条件

1. 教師が既存ベースラインを calib/test で明確に上回る（本研究の事前基準）こと。上回らなければ積まない。
2. 追加モデル合計 10MB 前後（上限 20MB）で、容量別精度（1/5/10/20MB）と INT8 量子化差分を `CAPACITY_ACCURACY_TRADEOFF.csv` に記録。
3. 決定論的ガードは従来 Java 実装を維持し、学習モデルは候補生成/注釈のみ。拒否・削除・同意・予算・保護画面・注入隔離を学習モデルで置換しない。
4. 推論は GPU/デスクトップ値ではなく Motorola edge 40 等の実機で p95 10ms 以下を目標に別途計測（未計測を達成と書かない）。
5. 重み・特徴量抽出・量子化・モデル契約テストを追加し、JVM/Android 計器テスト、削除再起動、プライバシープローブを回帰させない。
6. 実 API 評価なしに API 削減率・月額費用を主張しない。既定 LEGACY/オプトイン OFF を維持し、公開・既定 ON はオーナー承認。

## 4. 次の実機・統合タスク（未着手）

- A100 確保後に `REPRODUCE.md` の §3–§6 を実行し、教師比較の採否を確定する。
- 画面理解の有望軸が出た場合: 既存 `SocialWebScreenEngine` のルール出力 + 新規小型モデルの Hybrid を検討（単独置換しない）。
- 判断軸が出た場合: `UnifiedHumorPolicy` / `UnifiedEscalationRouter` / ContextCompiler の shadow 評価から開始し、guard 違反 0 を回帰テストで固定する。
- 実機検証、人間ラベル評価、DeepSeek API 実請求検証は別承認。
