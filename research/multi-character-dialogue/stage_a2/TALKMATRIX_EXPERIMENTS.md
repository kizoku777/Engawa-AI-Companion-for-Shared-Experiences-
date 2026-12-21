# TALKMATRIX_EXPERIMENTS — OSS上流再現と多ターン掛け合いへの拡張

- 上流: `CyberAgentAILab/TalkMatrix` commit `f107b967c3`、MIT
- 使用した上流コード: `src/optimization/object_functions.py` を **直接 import**（`func_content_diversity`, `func_style_diversity`, `func_style_consistency_ref`, `func_content_consistency_background`, `func_content_consistency_ref`）
- 実行スクリプト: `stage_a2/scripts/talkmatrix_repro.py`
- 結果: `stage_a2/results/talkmatrix/talkmatrix_results.json`、選択結果 `selection_*.jsonl`
- 埋め込み: style = `StyleDistance/mstyledistance` (MIT、上流デフォルト)、content = `cl-nagoya/ruri-v3-30m` (Apache-2.0)。上流デフォルトの `sbintuitions/sarashina-embedding-v1-1b` はHFメタデータ上ライセンス未記載のため不採用。
- 注意: 上流オリジナルの master JSON（3歴史上人物×4盤面）ではなく、教師生成の**複数ターン二人掛け合い**候補に対する拡張実験。上流の LLM-as-a-judge / Optuna 最適化 / visualizer は未実行。

## 1. マトリクス設計（多ターン拡張）
- 行 = 「キャラクター」= ペアの人格ユニット 4組（`pair01, pair03, pair06, pair07`）
- 列 = 場面 4種（`casual, game_action, game_exploration, game_puzzle`）
- 各セル = teacher生成の good 会話候補（最大12件、重複除去後）。complete cells 16、候補総数 **178**。
- 参照埋め込み: ペアの style/background 参照 = ペア人格記述、場面 content 参照 = 場面・出来事記述。
- 上流4目的（SD: 状況多様性、SC: 状況一貫性、CD: 内容多様性、CC: 内容一貫性）をそのまま利用し、単一セルの台詞ではなく会話全体の埋め込みで評価。greedy coordinate ascent により各セルの候補を1つ選択。

## 2. 比較結果（同じ16セル・178候補から選択）

| 方式 | 説明 | SD | SC | CD | CC | **sum (上流目的)** | TF-IDF品質logit平均 | ルール品質平均 | surface Jaccard平均 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Random (20回平均) | 無作為選択 | 0.1541 | 0.2443 | 0.1112 | 0.1558 | 0.6654 | - | - | - |
| **B. 人格プロンプトのみ相当** | 各セルの先頭候補（persona-conditioned） | 0.1511 | 0.2480 | 0.1147 | 0.1597 | 0.6736 | 0.8337 | 0.8026 | 0.1141 |
| **C. TalkMatrix 上流greedy** | 上流4目的の和を最大化 | **0.1677** | **0.2752** | **0.1655** | **0.1765** | **0.7848** | 0.8165 | 0.7750 | 0.1001 |
| **D. 会話全体品質を追加した拡張版** | 上流sum + 0.5 * セル内TF-IDF品質z平均 | 0.1491 | 0.2507 | 0.1154 | 0.1610 | 0.6763 | **1.0586** | 0.7766 | 0.1173 |
| **E. 軽量蒸留学生のみ** | 21特徴ルール+TF-IDF Ridgeでセル内最良候補を選択 | 0.1507 | 0.2467 | 0.0785 | 0.1407 | 0.6166 | 0.9763 | **0.8307** | **0.1190** |

### 解釈（正直な評価）
- **C** は上流目的（多様性・一貫性）を大きく改善（sum 0.6736→0.7848、+16.5%）が、生成品質logit平均はわずかに低下（0.8337→0.8165）。上流目的は「構造的多様性・一貫性」であり「面白さ」と同一でないことを示す。
- **D** は会話品質を最優先し、TF-IDF品質平均 1.0586（最大）。ただし上流目的 sum は単一候補とほぼ同等（0.6763）で、多様性・一貫性とのトレードオフ。
- **E** は軽量蒸留モデルでルール品質・surface多様性は高いが、上流目的は低い（0.6166）。蒸留学生は品質検出寄りで TalkMatrix の構造目的を代替できない。
- Random平均は単一候補と同等。
- 重要な限界: 品質logitは「意図的bad条件」に対する分類器のgood logitであり、good同士の人間的な面白さの順位ではない。人間評価は未実施。
- **A. 通常LLM生成（人格プロンプトなし）** は `gen_nopersona.jsonl` に32会話を別途生成したが、マトリクス4×4セルへの対応付け・独立評価が未完了のため、本表の選択比較には未投入（捏造を避けるため数値なし）。

## 3. 人格差別化テスト（名前・語尾・明示的口癖を除く）
`stage_a2/models/a2_redistill/redistill_social_memory.json` より:
- 発話単位の話者 A/B 識別（グループ分割 dev/test、TF-IDF char1-3 + logistic）:
  - 通常: dev acc **0.7303** / test acc **0.7336**（chance 0.50）
  - 語尾・代名詞等の表層マーカーをマスク: dev **0.7291** / test **0.7319**
  - → 語尾・代名詞だけに依存せず、内容・反応の違いから話者をかなり識別可能（ただし教師が人物設定を条件にした生成であることによる交絡あり）。
- ペア（10クラス）識別: dev acc 0.4794（ちょうど0.1の約4.8倍）、test acc 0.5757、マスク後 dev 0.4897。
- ペア内A/B差は「名前・口癖を除いても」ある程度保たれるが、これは「人格の一貫性が人間にとって魅力的」である証明ではない。感情・関心・ユーモアの独自性の評価は未実施。

## 4. 再現と未完了項目
- 再現: `python stage_a2/scripts/talkmatrix_repro.py --data-dir stage_a2/data/a2_dataset --talkmatrix-dir <TalkMatrix clone> --out stage_a2/results/talkmatrix`
- 未実施: 上流 master example の完全実行（Qwen3-1.7B/CALM3 + JAX/Optuna + LLM judge）、D/E の人間ブラインド評価、A の同一マトリクス比較、人物ペルソナを単一話者発話へ分解した本来の TalkMatrix 形式での再評価。Neon引継ぎ対象。
