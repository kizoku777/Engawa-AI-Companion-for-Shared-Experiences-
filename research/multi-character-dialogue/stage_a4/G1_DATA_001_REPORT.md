# G1-DATA-001 Report — 自然な日本語対話の小規模ライセンス監査済みシード

- 日付: 2026-12-22 JST
- 実行: **CPUのみ・GPU 0 CU・モデル呼び出し0・有料API 0**（データ生成・正規化・フィルタ・ハッシュ・リーク検査のみ）
- 状態: **CURATED_CPU_ONLY_PENDING_INDEPENDENT_HUMAN_REVIEW**、`g1_evidence=false`, `achieved_claim=false`, G1 RESEARCHING
- 成果物:
  - `stage_a4/data/g1_alignment_seed_source.json`（明示的ソース）
  - `stage_a4/data/g1_alignment_seeds.jsonl`（採用32件）
  - `stage_a4/data/g1_alignment_hard_negatives.jsonl`（却下10件）
  - `stage_a4/results/g1_dataset_provenance.json`（SHA-256・license・filter・leak・stats）
  - `stage_a4/scripts/g1_build_dataset.py`（再ビルド・検証スクリプト）

## 1. データセット内容

- 元文脈8件（`g1d_ctx01`–`g1d_ctx08`）×4ターン = **採用32件（SFT用ターン例）**、合計 **128発話**。
- 各文脈は未使用の場面（夜のコンビニ、古書店、カラオケ、手作りパン、家庭菜園、将棋カフェ、自転車旅、文化祭準備）で、新しいG1 16文脈・旧A3/A4文脈・G10文脈と重複しない。
- 正規化形式: `C_normal_reply_first_json_events_v1`
  - プロンプトは `run_a4_e1_teacher.build_normal_prompt` と同じ簡潔なC_normal形式（A/B persona、場面、現在画面、最新ユーザー発言、JSON指示）。
  - 出力は単一の `{"events":[...]}` JSON、各イベントはC_normalと同じ9フィールド。全32件が4発言。
  - **user発言あり16件は全件で先頭イベントが `reply_to="user"`**（明示reply-first率 **16/16 = 1.0**）。user発言なし16件に `reply_to="user"` は0。
  - 発話長: 平均28.02字、18–37字、全128発話ユニーク。

## 2. ハードネガティブ・フィルタ（事前登録分類に基づく決定論的検査）

`g1_rejection_taxonomy.json` の閾値・検出器を再利用。採用32件は全件違反0。

| カテゴリ | 却下hard-negative数 | 検出件数 |
|---|---:|---:|
| semantic_repetition（同一発話内反復・隣接高重複） | 2 | 2 |
| user_echo（user発言の鸚鵡返し） | 2 | 2 |
| fragmented_ending（文末句読点なしの途中終了） | 2 | 3 |
| example_mimicry（既知例文の完全/近傍一致） | 2 | 2 |
| prompt_meta_leakage（JSON/schema/prompt文脈のメタ漏洩） | 2 | 2 |
| **計** | **10** | — |

- 全hard negativeは期待カテゴリで確実に却下され、5カテゴリすべてが実データで発火することをテストで検証（fragmented検出3は1件が複数カテゴリにも該当）。
- 採用側は独自チェックとして「同一レコード内正規化重複なし」「全レコード横断の完全重複なし」「4–80字」「reply_to連鎖の整合」も課している。

## 3. リーク検査（保持文脈・G10一回出力・既存出力）

正規化（NFKC+空白除去）後の完全一致と**8文字連続部分文字列の共有**を全採用レコードで検査:

- 保持文脈ソース:
  - 新G1明示16文脈（`g1_c001`–`g1_c016`）
  - 旧A3/A4 `make_contexts` offsets 0/40/80/100/200/300/400 × 16文脈
  - G10文脈（git commit `d8390a2` の `g10_contexts.py`）
  - 合計 **1,564文字列**
- G10一回出力（`d8390a2:a4_g10_repair_raw.jsonl` の emitted_events）: **40文字列**
- 既存G1/A4/A3モデル出力（e1_teacher、A3 continuous/lookahead/preference_candidates）: **1,580文字列**
- 結果（32件すべて）:
  - 保持文脈との完全一致 **0**、8-gram共有 **0**、最大bigram Jaccard **0.2381**
  - G10/既存出力との完全一致 **0**、8-gram共有 **0**、最大bigram Jaccard **0.2381**
  - 保持文脈とのcontext_id重複 **0**
- 注意: 8-gram/完全一致の非共有は「コピーなし」の証拠であり、概念の完全独立までは保証しない。

## 4. ライセンス・出所・レビュー状態（正直な記載）

- データセットライセンス: **CC0-1.0**（Engawaプロジェクトによるオリジナル合成テキストのパブリックドメイン提供）。
- 第三者のソーステキスト: **なし（[]）**。既存G1文脈・G10出力・人間著作物からのコピーなし。
- 著作: **AI支援によるプロジェクト独自合成（human_authored=false）**。`opencode-go/deepseek-v4.1-flash` が2026-12-22に作成。人間著作物ではないことを明示。
- レビュー: 自動レビュー（`g1_build_dataset.py`）は全チェック通過だが、**独立した人間レビューは未完了**（`independent_human_review=false`, `status=PENDING_INDEPENDENT_HUMAN_REVIEW`）。
  - したがって **GPU SFT/DPO 実行前に、独立レビュー担当によるライセンス・日本語自然さ・保持文脈非依存の確認を必須**とする。本ターンではGPU学習を一切行っていない。
- 来歴: ソースJSON SHA-256、builder script SHA-256、taxonomy SHA-256、出力JSONL SHA-256を各レコードの `provenance` と `results/g1_dataset_provenance.json` に記録。

主要SHA-256:
- `g1_alignment_seed_source.json`: `g1_dataset_provenance.json` の `source.sha256` に記録（ビルド時に自動計算）
- `g1_alignment_seeds.jsonl`: `3316ede891ac7c94b64345c02c19d124155dafcd39164e8253c842ff316fb969`
- `g1_alignment_hard_negatives.jsonl`: `432f56f48dc4306df33ab0e12cc18c8641e4fc0ec7d467f9df8da1c66079b499`
- `g1_dataset_provenance.json`: `85ac6ecb3a7034d8cd24dac11bb844e3511296b2c74bf01808c3488dd3258586`（再実行時は `generated_jst` と自己ハッシュ以外の内容が再現）

## 5. 検証・限界・次アクション

- テスト: データ5テスト（契約、license/hash、filter全カテゴリ、leak全保持ソース、再ビルド決定性）を含む stage_a4 全48テストが pass。
- 規模はパイロット用32件に過ぎず、これだけで自然さやG1達成を主張できない。別途、独立レビュー、8BクラスLoRA（<=5 CU）またはrerank fallback、別系統judge、盲検人評価 >=2名が必要。
- G1は **RESEARCHING / passed=false / achieved=false**。
