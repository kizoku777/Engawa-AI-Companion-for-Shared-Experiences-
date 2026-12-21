# A2-1 教師モデル選定レポート

- 実施日: 2026-12-22 JST
- 実行環境: Google Colab L4 22.03 GiB、`torch 2.14.1+cu130`、`transformers 5.24.1`、bitsandbytes 4bit nf4（`bnb_4bit_compute_dtype=bfloat16`）
- スクリプト: `stage_a2/scripts/teacher_pilot.py`、生データ: `stage_a2/teacher/pilot_*/`
- ライセンス: 候補は Apache-2.0 / MIT / gated を HF API で確認（`stage_a2/LICENSE_AUDIT.md`）。**Gemma-3 は gated manual のため不採用**。

## 1. パイロット実測（12場面 × 2〜3候補、日本語二人掛け合いのJSON生成）

| モデル / 設定 | ライセンス | 量子化 | batch | samples | 構造化(JSON)成功率 | 生成 tok/s | peak VRAM | 読み込み秒 | 所見 |
|---|---|---|---:|---:|---:|---:|---:|---:|---|
| Qwen/Qwen2.5-7B-Instruct | Apache-2.0 | 4bit nf4 | 6 | 24 | **0.125** | 71.5 | 5.87 GB | 12.4 | 崩れたJSON・英語混入が多発。日本語の掛け合い品質も不安定。 |
| Qwen/Qwen2.5-7B-Instruct | Apache-2.0 | bf16 | 3 | 24 | **0.208** | 35.0 | 14.37 GB | 8.5 | 4bitより多少改善するが崩れ・引用符不整合が残る。速度も半減。 |
| Qwen/Qwen3-8B | Apache-2.0 | 4bit nf4 | 6 | 24 | 0.833 | 59.8 | 6.48 GB | 66.6* | 口語的でテンポのある掛け合い。構造化はまずまず。 |
| Qwen/Qwen3-8B | Apache-2.0 | 4bit nf4 | 24 | 36 | **0.972** | **129.4** | 7.77 GB | 11.4 | バッチ拡大で速度・構造化とも大幅改善。人格・ツッコミの反応が自然。 |
| Qwen/Qwen2.5-14B-Instruct | Apache-2.0 | 4bit nf4 | 16 | 36 | 0.778 | 64.2 | 11.35 GB | 174.9 | 日本語は破綻少ないが説明口調・丁寧調に寄り、掛け合いの軽さが弱い。速度・成功率も劣位。 |

\* 初回モデルダウンロード待ちを含む。tok/s は生成時間あたりの出力トークン。VRAM は `torch.cuda.max_memory_allocated()`。

- **バッチ依存の注意**: 同一 Qwen3-8B でも batch 6 と 24 で成功率・速度が大きく異なった（プロンプト/サンプリング/カーネル条件の差）。教師比較は同時点の pilot 条件として記録し、本生成では実測の良かった batch 48（後述の本番実測 ~163〜179 tok/s、成功率 93〜98%）を採用した。
- **本番生成での実測** (`stage_a2/data/teacher_gen.metrics.jsonl`): Qwen3-8B 4bit、batch 48、max_new_tokens 190、temperature 0.85, top_p 0.95、peak VRAM 約11.4GB、169〜179 tok/s。入力トークン・出力トークンは別集計（`TOKEN_USAGE_LEDGER.json`）。

## 2. 品質所見（サンプル目視、人間GTではない）

- **Qwen3-8B 4bit**: 「やったー！なんとか倒せた！」「前回三連敗だったよね？」など短い反応・ツッコミが機能。bad条件では意図通りの鸚鵡返し・機械的交互・説明口調も生成できた。一方で人称の揺れ（俺/私）、軽い事実矛盾、時々の不自然なメタ発言は残る（品質フィルタ・失敗分析対象）。
- **Qwen2.5-14B-Instruct 4bit**: 丁寧で無難な会話になりやすく、ゲーム実況の軽快な掛け合い・ボケ/ツッコミの強度が弱い。14B の容量を活かした品質優位は、少なくとも本プロンプト・4bit条件では確認できなかった。
- **Qwen2.5-7B-Instruct**: JSON崩れ・英語混入が多く、教師として不適。

## 3. 効率（CU・トークン）

- L4 の実測課金レートは 2.73 CU/hr（`colab usage`）。1 CU ≒ 1318.7 秒相当。
- 概算トークン/CU（測定 tok/s × 1318.7、バッチ条件込みの参考値）: Qwen3-8B b24 **約170,600 tok/CU**、Qwen2.5-14B b16 約84,700 tok/CU、Qwen2.5-7B 4bit b6 約94,300 tok/CU、同 bf16 b3 約46,200 tok/CU。
- 品質・速度・VRAM・ライセンスの総合で **Qwen3-8B 4bit を教師に採用**。最大モデル（14B/30B候補）を選ぶ方針は採らない。
- **独立評価用 Judge** には教師と別系列の **Qwen2.5-14B-Instruct 4bit** を採用（合成/LLM評価であり人間GTではない。`stage_a2/scripts/teacher_judge.py`）。

## 4. 未実施・制約
- Qwen3-14B、Qwen3-30B-A3B-Instruct-2507 は HF メタデータ確認のみ（未実行）。
- 量子化は 4bit nf4 のみ。AWQ/GPTQ や vLLM 連続バッチは未比較。
- 生成品質の最終判断は人間評価未実施（`human_eval/human_scoring_sheet.csv` に空欄で用意）。
- 教師出力の蒸留・生成データ利用は Apache-2.0 の範囲で行うが、法的最終確認はオーナー承認事項。
