# UPSTREAM_REPRODUCTION_REPORT — Stage A2 OSS-First

- 日付: 2026-12-22 JST
- 固定取得先: 作業用一時ディレクトリに clone した `CyberAgentAILab/TalkMatrix@f107b967c3`, `ecruhue/DialogLab@78194340a1`, `sotopia-lab/sotopia@a0aaafb440`, `sotopia-lab/sotopia-pi@245fa7bbfc`, `showlab/livecc@fdaa91e088`, `showlab/VideoLLM-online@3da6322172`, `thu-coai/CharacterBench@66c113cf3c`, `getzep/graphiti@2019b9229f`, `argilla-io/distilabel@313fac85b1`。
- ライセンス・来歴は `PRIOR_RESEARCH_CROSSWALK.md`, `OSS_TECHNOLOGY_MATRIX.md`, `LICENSE_AUDIT.md` を参照。

## 1. 実際に上流コードを実行したもの

### 1.1 TalkMatrix (MIT) — objective 関数を import して実行
- 実行: `stage_a2/scripts/talkmatrix_repro.py`（`sys.path.insert(0, TalkMatrix)` の上で `from src.optimization import object_functions as upstream_of`）
- 呼び出した上流関数: `func_content_diversity`, `func_style_diversity`, `func_style_consistency_ref`, `func_content_consistency_background`, `func_content_consistency_ref`
- 実行内容: 教師生成の多ターン二人掛け合い候補 178件（4ペア×4場面×最大12候補）から、上流4目的（SD/SC/CD/CC）を greedy coordinate ascent で最大化。単一候補、random 20回平均、whole-conversation品質追加、軽量蒸留学生選択と比較。
- 結果: `stage_a2/results/talkmatrix/talkmatrix_results.json`。sum: single 0.6736 → TalkMatrix greedy **0.7848**（+16.5%）、品質logit平均は 0.8337→0.8165 とわずかに低下。品質追加型は品質logit平均 **1.0586** だが sum 0.6763。詳細 `TALKMATRIX_EXPERIMENTS.md`。
- 上流からの変更点: 埋め込みは上流デフォルトの `sbintuitions/sarashina-embedding-v1-1b`（ライセンス未記載）を避け、`StyleDistance/mstyledistance` (MIT) + `cl-nagoya/ruri-v3-30m` (Apache-2.0)。マトリクスは単一話者台詞ではなく二人掛け合いへ拡張。上流 Optuna/JAX/LLM-judge は未実行。

### 1.2 Distilabel (Apache-2.0) — 上流 Pipeline を実行
- 実行: `stage_a2/scripts/distilabel_filter_pipeline.py`（PyPI `distilabel==1.5.3`）
- `from distilabel.pipeline import Pipeline`, `LoadDataFromDicts`, `Step` を使い、`A2DialogueFilterStep` を `load >> filt` で接続して `pipeline.run(use_cache=False)` を実行。
- 実行結果（最終データの train 先頭500件でスモーク、`stage_a2/results/distilabel_filter.json`）: total 500、kept 499（`too_short` 1件除去）、keep_rate 0.998。ローカルに保存した全フィルタ結果 `results/distilabel_filtered_rows.jsonl`。
- 注: `__future__` annotations があると Distilabel の `StepInput` 型検査が文字列注釈を解決できず失敗したため、当該スクリプトのみ future import を外した（上流の動作要件を確認）。有料 LLM は使わず、自作 Step で決定的フィルタを実行。

### 1.3 DialogLab (MIT) — 上流コード監査 + ローカル概念再現
- 監査ファイル: `server/agent.js`, `server/conversationmemory.js`, `server/verificationAPI.js`。
- 上流 Node アプリ本体は API キー（OpenAI/Gemini）と RPM アバター規約のため未起動。
- ローカル再現: `generate_extras.py` で Qwen3-8B に非交互・相づち・割込み・沈黙・timing_ms を含む96会話を生成（初回 truncation → max_new_tokens 420 で再生成、65件有効）。`dialoglab_experiment.py` でパターン率・発話タイプ・timing 分布・次話者予測・再生タイミングシミュレーションを評価。詳細 `DIALOGLAB_EXPERIMENTS.md`。

### 1.4 Sotopia / Sotopia-π (MIT / Apache-2.0) — コード監査 + オフライン代替評価
- 上流コード・README を監査（OpenAI API・Redis・GPT-4・LLaMA-Factory が必要なため未実行）。
- 代替: `sotopia_experiment.py` で教師生成3,892会話（good 2,682）の関係性ステージ・記憶/内輪ネタ/意見対立/訂正/沈黙マーカー・ペルソナドリフトを評価し、既存 Engawa `SharedDialogueMemory` の削除/同意/tombstone/lookahead破棄を確認。詳細 `SOTOPIA_EXPERIMENTS.md`, `RELATIONSHIP_LEARNING_REPORT.md`。

## 2. 監査・調査のみ（未実行）で、実行と誤認しないもの
| 上流 | 理由 | 記録 |
|---|---|---|
| LiveCC | リポジトリに LICENSE なし（GitHub API license=None）。HFモデルは Apache-2.0 だがコード利用不可扱い。 | `LIVECC_EXPERIMENTS.md`, `LICENSE_AUDIT.md` |
| VideoLLM-online | 重み gated:auto、ベース Llama-3 ライセンス確認要、flash-attn/大容量。 | 同上 |
| CharacterBench / CharacterJudge | リポジトリ・HFモデルともライセンス未記載。 | `LICENSE_AUDIT.md` |
| vLLM / SGLang | Windows/Python3.15 で実行環境なし。生成は transformers 4bit。 | `OSS_TECHNOLOGY_MATRIX.md` |
| TRL | PyPI 1.20.0 を導入・import 確認したが SFT/DPO 本番学習は未実施。 | 同上 |
| Project AIRI / Graphiti | 既存 Engawa 研究で Java/SQLite へ移植済み（6/7）。重複再開発せず参照・再利用のみ。 | `PRIOR_RESEARCH_CROSSWALK.md` |
| SillyTavern | AGPL-3.0 のためコード未使用。 | 同上 |

## 3. 再現コマンド
`stage_a2/REPRODUCE_STAGE_A2.md` の §5〜§6 に、上流 clone・TalkMatrix import・DialogLab適応・Distilabel 実行コマンドを記載。

## 4. 結論
- 上流コードを実際に実行したのは TalkMatrix (objective 関数 import) と Distilabel (Pipeline)、および DialogLab/Sotopia のローカル概念再現。LiveCC/VideoLLM-online/CharacterBench/TRL/vLLM/SGLang は監査・導入確認に留まり、未実行を明記。
- これら未実行領域は `handoffs/HANDOFF_NEON_A2.md` に引継ぎ、完了扱いにしない。
