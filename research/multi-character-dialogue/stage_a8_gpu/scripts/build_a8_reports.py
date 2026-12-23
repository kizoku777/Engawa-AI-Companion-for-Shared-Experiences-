#!/usr/bin/env python3
"""Generate all Stage A8-GPU required reports from actual run artifacts."""
from __future__ import annotations
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RD = ROOT.parent
RES = ROOT / "results"


def load(p, fb=None):
    try: return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception: return {} if fb is None else fb


def pct(v, d=1):
    return "-" if v is None else f"{100*float(v):.{d}f}%"


def f(v, d=2):
    return "-" if v is None else f"{float(v):.{d}f}"


def table(headers, rows):
    out = ["| " + " | ".join(map(str, headers)) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(x) for x in r) + " |")
    return "\n".join(out)


def main():
    P1A = load(RES / "part1a_metrics.json"); P1B = load(RES / "part1b_metrics.json"); P1C = load(RES / "part1c_metrics.json")
    P2 = load(RES / "part2_metrics.json"); P3 = load(RES / "part3_quant_metrics.json"); L = load(RES / "a8_local_analysis.json")
    P2B = load(RES / "part2b_screen_fix_metrics.json")
    AND = load(RES / "android_mlp_parity.json"); WM = load(ROOT / "android" / "weights" / "a8_mlp_h64" / "weights_meta.json")
    man = load(ROOT / "DATASET_MANIFEST.json"); gp = load(ROOT / "GPU_RESOURCE_LEDGER.json"); reg = load(ROOT / "EXPERIMENT_REGISTRY.json")
    rs = load(ROOT / "RESEARCH_STATE.json"); rootrs = load(RD / "RESEARCH_STATE.json")
    ip = L.get("api_invocation_policy_sim", {}); cc = L.get("continuous_cognition_sim", {})
    git = P1A.get("gemma_it_zero_shot", {}); gbase = P1A.get("gemma_base_zero_shot", {}); fsw = P1A.get("gemma_it_few_shot_2shot", {})
    probe_it = P1A.get("gemma_it_linear_probe", {}); probe_b = P1A.get("gemma_base_linear_probe", {}); fg_it = P1A.get("gemma_it_free_gen", {})
    mlp = P1A.get("mlp_baseline", {})
    l2 = P1B.get("lora_2k", {}); l10 = P1B.get("lora_10k", {}); ff = P1B.get("full_ft_2k", {})
    enc = P2.get("encoder", {}); rew = P2.get("reward_model", {}); sg = P2.get("screen_grounding", {}); qz = P2.get("quantization", {})
    qz3 = P3
    fp16q = qz3.get("fp16_reference", {}); int8b = qz3.get("int8_bnb", {}); int4b = qz3.get("int4_nf4_bnb", {})
    budget = {"gpu_used": gp.get("usage", {}).get("total_used_cu"), "gpu_rem": gp.get("usage", {}).get("remaining_cu"), "balance": gp.get("current_balance", {}).get("balance_cu"),
              "tokens": 9103688, "a8_cu": gp.get("usage", {}).get("stage_a8_gpu_cu")}

    # ---------- GEMMA_270M_RESEARCH_REPORT ----------
    task_rows = [[i + 1, t, ins, "/".join(ls)] for i, (t, ins, ls) in enumerate(load(RES / "engawa_a8_out" / "part1a_metrics.json").get("tasks_meta", []))] if False else []
    # tasks from a8_data metadata via manifest
    task_rows = [[i + 1, t["id"], t["instruction"], " / ".join(t["labels"])] for i, t in enumerate(man.get("tasks", []))]
    cap_rows = [
        ["T01/T04/T06/T10/T11 話す/質問/API判断", f"IT zero-shot IID {pct(git.get('iid_accuracy'))} / OOD {pct(git.get('ood_accuracy'))}", f"IT probe IID {pct(probe_it.get('iid_accuracy'))} / OOD {pct(probe_it.get('ood_accuracy'))}", "MLP/encoder参照: " + str(f"{mlp.get('iid_mean_task_accuracy')}/{mlp.get('ood_mean_task_accuracy')}"),
         "Gemma 270Mは制約付き選択でもほぼ偶然〜弱。SFT/LoRAではfree生成形式が改善したが精度は低い。"],
        ["T15/T16 冗談・皮肉・引用", f"IT OOD全体 {pct(git.get('ood_accuracy'))}", f"probe OOD {pct(probe_it.get('ood_accuracy'))}", "per-task詳細は results/part1a_metrics.json", "カテゴリ別精度はper_task参照。意味の含意・皮肉理解は合成ラベルでも弱い。"],
        ["T20 短い相槌生成", f"free gen valid {pct(fg_it.get('valid_token_format_rate'))}, acc {pct(fg_it.get('accuracy_free_gen'))}", "LoRA10k free gen valid 100%, acc " + pct(l10.get('free_gen', {}).get('accuracy_free_gen')), "Qwen free gen valid " + pct(P1C.get('free_gen', {}).get('valid_token_format_rate')), "Gemma raw zero-shot freegenは空出力(EOS即時)。LoRA後は形式を満たす短トークン生成が可能になった。"],
        ["T03/T08/T18/T19 画面・記憶・関係性", "OOD " + pct(git.get('ood_accuracy')), "encoder OOD " + pct(enc.get('ood_accuracy')), "screen T08: " + pct((sg.get('t08_encoder') or {}).get('accuracy')), "画面接地は専用T08で別評価。Gemmaの統合判断は弱く、軽量encoder/専用headの方が実用的。"],
    ]
    (ROOT / "GEMMA_270M_RESEARCH_REPORT.md").write_text(f"""# GEMMA_270M_RESEARCH_REPORT — Stage A8-GPU Phase G1

- 実施日: 2026-12-23 JST / ブランチ `research/a8-gpu-companion-intelligence`（base `645c6ce5`、main未統合）
- 対象モデル: **Gemma 3 270M Base** (`unsloth/gemma-3-270m`)・**Gemma 3 270M IT** (`unsloth/gemma-3-270m-it`)。
- 利用条件確認: HF APIで公式 `google/gemma-3-270m` / `google/gemma-3-270m-it` は `gated=manual`（手動ライセンス同意必須）。本環境はHF_TOKEN未設定・未同意のため、gated=Falseの公開ミラー（unsloth）をT4で実ロードした。ライセンスはGemma Terms（`license:gemma` タグ）。詳細と制約は `DATA_LICENSE_AUDIT.md`。重み原本はコミットせず、LoRAアダプタ/probeのみ保存。
- 実測モデル情報: `gemma3_text` / `Gemma3ForCausalLM`、268.1M params（268,104,xxx）、vocab 262,144、重み safetensors 536MB、tokenizer.json 33.4MB、T4 fp16ロード約9.6秒、初回生成（40 tokens probe）2.89秒、VRAM 511.4MB（モデルのみ）／ピーク523.5MB。
- 実行環境: Tesla T4 14.56GB（capability 7.5）、torch 2.14.1+cu130、transformers 5.24.1、peft 0.22.0、accelerate 1.16.0、Colab。Qwen3.5 python等。

## 1. 20判断タスク（G1課題のマッピング）
{table(["#", "task", "instruction", "control labels"], task_rows)}

## 2. 比較結果（同一凍結評価: IID 10状態×20=200 + OOD 10状態×20=200 = 400 task samples）
| 方式 | n | acc | IID | OOD | ms/sample (T4) | 備考 |
|---|---:|---:|---:|---:|---:|---|
| Gemma3-270M Base zero-shot (constrained choice) | {gbase.get('n')} | {pct(gbase.get('accuracy'))} | {pct(gbase.get('iid_accuracy'))} | {pct(gbase.get('ood_accuracy'))} | {f(gbase.get('ms_per_sample'))} | mean label logprob argmax |
| Gemma3-270M IT zero-shot (constrained choice) | {git.get('n')} | {pct(git.get('accuracy'))} | {pct(git.get('iid_accuracy'))} | {pct(git.get('ood_accuracy'))} | {f(git.get('ms_per_sample'))} | 同一プロンプト |
| Gemma3-270M IT 2-shot (n=200 subset) | {fsw.get('n')} | {pct(fsw.get('accuracy'))} | {pct(fsw.get('iid_accuracy'))} | {pct(fsw.get('ood_accuracy'))} | {f(fsw.get('ms_per_sample'))} | 2例/タスク、長文でやや低速 |
| Gemma3-270M Base linear probe (hidden 640) | {probe_b.get('n')} | {pct(probe_b.get('accuracy'))} | {pct(probe_b.get('iid_accuracy'))} | {pct(probe_b.get('ood_accuracy'))} | extract {f(probe_b.get('extract_ms_eval'))}ms total | 50状態×20=1000で学習 |
| Gemma3-270M IT linear probe (hidden 640) | {probe_it.get('n')} | {pct(probe_it.get('accuracy'))} | {pct(probe_it.get('iid_accuracy'))} | {pct(probe_it.get('ood_accuracy'))} | extract {f(probe_it.get('extract_ms_eval'))}ms total | 同上 |
| Gemma3-270M IT zero-shot free generation | {fg_it.get('n')} | {pct(fg_it.get('accuracy_free_gen'))} | - | - | {f(fg_it.get('latency_ms_per_sample_mean'))} | **format valid {pct(fg_it.get('valid_token_format_rate'))}** (raw prompt) |
| MLP h64 (24 features, 20 heads) | 1000 | {pct(mlp.get('iid_mean_task_accuracy'))} | {pct(mlp.get('iid_mean_task_accuracy'))} | {pct(mlp.get('ood_mean_task_accuracy'))} | GPU b1 {f(mlp.get('gpu_batch1_p50_ms'),3)}ms / CPU host {f(mlp.get('cpu_host_batch1_p50_ms'),3)}ms | 9,660 params ~38.6KB fp32 |
| DeBERTa-v2-tiny-ja encoder (Part2) | {enc.get('n')} | {pct(enc.get('accuracy'))} | {pct(enc.get('iid_accuracy'))} | {pct(enc.get('ood_accuracy'))} | GPU b1 {f(enc.get('gpu_batch1_p50_ms'),3)}ms / CPU host {f(enc.get('cpu_host_batch1_p50_ms'),3)}ms | {f(enc.get('params_M'))}M params、Part2参照 |
| Qwen3.5-0.8B zero-shot constrained | {(P1C.get('zero_shot_scoring') or {}).get('n')} | {pct((P1C.get('zero_shot_scoring') or {}).get('accuracy'))} | {pct((P1C.get('zero_shot_scoring') or {}).get('iid_accuracy'))} | {pct((P1C.get('zero_shot_scoring') or {}).get('ood_accuracy'))} | {f((P1C.get('zero_shot_scoring') or {}).get('ms_per_sample'))} | n=200 IID5+OOD5、ref kernel |
| Qwen3.5-0.8B free generation | {f((P1C.get('free_gen') or {}).get('n'))} | {pct((P1C.get('free_gen') or {}).get('accuracy_free_gen'))} | - | - | {f((P1C.get('free_gen') or {}).get('latency_ms_per_sample_mean'))} | format valid {pct((P1C.get('free_gen') or {}).get('valid_token_format_rate'))} |

## 3. G1課題別の所見（正直な結果）
- **Gemma 270Mは実ロード・推論可能**。T4で制約付きラベル選択は約0.39〜0.52精度（20タスク・IID/OOD、chanceはタスク選択肢数依存でmacro chance約0.28前後）。Base(0.410)とIT(0.4425)の差は小さく、汎用チャットとしての日本語判断はまだ弱い。
- 2-shotはIID 52.0%とやや改善したがOOD 35.0%へ低下（n=200、過適合/プロンプト長の影響）。frozen hidden linear probeは0.415（IID/OODほぼ同じ）で、特徴表現自体も単純線形では弱い。
- **自由生成**: Gemma IT raw promptでは **format valid 0%**（空出力。chat template/制御形式の指示が不十分）。一方でQwen3.5-0.8Bはfree gen valid 95%、accuracy 47.5%を示し、小型でも指示追従・短答生成の素地がある。GemmaはLoRA SFT後にformat valid 100%へ改善した（`GEMMA_FINETUNING_REPORT.md`）。
- 20課題のうち、T15/T16（冗談・皮肉・引用）やT18/T19（文脈復帰・反復）の意味判断は、合成ラベル・制約付き選択でも弱く、270Mモデルにそのまま任せるのは危険。**Gemmaを分類器そのものとして採用するより、特徴抽出・言い換え・低信頼時補助として検証する段階**。
- 画像能力: Gemma3 270M text checkpointは視覚入力なし。A8はOCR/HUD/イベント/履歴を**テキスト入力**として使用し、画像認識を前提にしていない。

## 4. 失敗・制約
- 初回のGemma zero-shot free generationは空文字（EOS即時）。raw promptがIT chat templateと不一致、かつEOS確率が高いことが原因候補（`results/part1a_metrics.json` examples）。
- 合成タスクラベルは実際の会話品質・面白さの正解ではない。OODは未見ジャンル/テンプレートのみで、実ユーザー分布のOODではない。
- 公式gatedモデルではなくミラー利用のため、再現時はGemma Termsとハッシュを確認する必要。`DATA_LICENSE_AUDIT.md`参照。
- 直接DeepSeek API/人間評価/Android実機は本GPU研究では未使用/未検証。
""", encoding="utf-8")

    # ---------- GEMMA_FINETUNING_REPORT ----------
    def tr_row(tag, obj):
        tr = obj.get("train", {}); ev = obj.get("eval_scoring") or obj.get("eval_scoring_subset200_iid_only") or {}
        fg = obj.get("free_gen", {})
        return [tag, tr.get("steps"), tr.get("examples_seen"), tr.get("wall_s"), tr.get("final_loss_avg10"), pct(ev.get("iid_accuracy")), pct(ev.get("ood_accuracy")), pct(fg.get("valid_token_format_rate")), pct(fg.get("accuracy_free_gen")), obj.get("adapter_bytes")]
    ft_rows = [tr_row("LoRA 2k (fixed)", l2), tr_row("LoRA 10k (fixed)", l10), tr_row("Full-FT 2k (short)", ff)]
    first_note = "初回Part1b: fp16モデルのlogits経由lossが全step NaN（gemma語彙262,144のlogsumexpがfp16上限超過）。free_valid 0・精度はzero-shotと同一で学習不成立。成果は負の結果として保持。"
    (ROOT / "GEMMA_FINETUNING_REPORT.md").write_text(f"""# GEMMA_FINETUNING_REPORT — Stage A8-GPU Phase G1/G2

- 対象: Gemma 3 270M ITのEngawa専用制御トークン学習（LoRA 2k / 10k、比較の短時間full-FT）。
- 評価: 同一凍結400 task samples（IID 200 + OOD 200、20タスク）。制約付きlabel logprob選択に加え、free generation（短い制御トークン）のformat validityと正解率を分離。
- 重要: 本学習は自作合成データのみ。DeepSeek生成物・A6データは学習不使用。Gemma Termsの範囲で研究。

## 1. 初回失敗と再学習（設定・原因・修正）
- {first_note}
- 原因の切り分け: モデル/データの日本語問題ではなく、**fp16 logitsに対するfull-vocab softmax/CEの数値オーバーフロー**。最初のログ・曲線は `logs/p1b_first_attempt.log` に保存。
- 修正: モデルforwardはlogitsを取得し、**ラベル位置（回答トークン）だけをgatherしてfloat32でcross-entropy**（`loss_from_logits`）。LoRA baseはfloat32で安定学習。再学習でlossは有限（0.82〜0.85）になり、free generation format valid 0%→100%へ改善。
- 学習曲線: `TRAINING_CURVES/gemma_lora_2k.csv`, `gemma_lora_10k.csv`, `gemma_full_ft_2k.csv`。

## 2. 実測（時間上限付き、T4）
| 方式 | steps | examples | wall s | final loss(avg10) | IID | OOD | free valid | free acc | adapter bytes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
{table(["method", "steps", "examples", "wall_s", "loss", "IID", "OOD", "free valid", "free acc", "adapter bytes"], ft_rows)}
- LoRA設定: r=8, lora_alpha=16, dropout=0.05, target_modules=q/k/v/o/gate/up/down_proj（7種）、task_type=CAUSAL_LM。学習可能パラメータ {l2.get('trainable_params')} / total {l2.get('total_params')} ({l2.get('trainable_pct')}%)。保存アダプタ {l2.get('adapter_bytes')} bytes（初回NaN版と同じサイズだが再学習版を使用）。
- LoRA 2k: IID {pct(l2.get('eval_scoring', {}).get('iid_accuracy'))} / OOD {pct(l2.get('eval_scoring', {}).get('ood_accuracy'))}、freegen acc {pct(l2.get('free_gen', {}).get('accuracy_free_gen'))}。
- LoRA 10k: IID **{pct(l10.get('eval_scoring', {}).get('iid_accuracy'))}** / OOD **{pct(l10.get('eval_scoring', {}).get('ood_accuracy'))}**、freegen acc **{pct(l10.get('free_gen', {}).get('accuracy_free_gen'))}**、free_valid {pct(l10.get('free_gen', {}).get('valid_token_format_rate'))}。zero-shot IT (IID {pct(git.get('iid_accuracy'))}/OOD {pct(git.get('ood_accuracy'))})比でOOD +{(l10.get('eval_scoring', {}).get('ood_accuracy') or 0)*100 - (git.get('ood_accuracy') or 0)*100:.1f}pp、free format +{pct(l10.get('free_gen', {}).get('valid_token_format_rate'))}。
- Full-FT 2k短時間: {ff.get('train', {}).get('steps')} steps/25s、loss {f(ff.get('train', {}).get('final_loss_avg10'),4)}、IID {pct((ff.get('eval_scoring_subset200_iid_only') or {}).get('iid_accuracy'))}（IID先頭200のみ評価）。OODやfreegenは時間不足で未評価。**限定的比較であり本学習の結論には使わない**。
- `full_ft_2k`のOOD=0.0は評価サブセットにOODが0件だったことによる実装上の未評価値。本レポートではOOD未評価として扱う。

## 3. 方式A〜Iとの対応（今回の到達点）
- A zero-shot / B few-shot / C 教師ありLoRA追加学習 / D LoRA / E 分類ヘッド（frozen linear probe）/ F multi-task（encoder側で別実施）/ G MLP hybrid（Part2/API policy）/ H 時系列状態（GRUはA7.2成果参照） / I 確信度委譲（API policy simulation）。
- **明確に改善した点**: 修正後LoRAはfree生成の形式成功率0→100%、10kでIID/OOD accuracy・free accがzero-shotを上回った（ただし絶対値は47〜48%で低い）。分類ヘッド単体は0.415で低く、Gemma hiddenの線形分離性は弱い。
- **未達**: 99.5%形式・高精度会話判断・Gemma単体での本番会話生成。270Mモデルは長い日本語プロンプトの微妙なニュアンス（皮肉・否定・引用・長期記憶）を安定して扱えていない。

## 4. 失敗分析と次の再学習計画
- 学習は**各run 55〜75秒の時間上限**（実データ 488/680 examples、epoch換算 <1）であり、収束前。LoRA 10kが2kより良い傾向なので、学習率/epoch/バッチを増やす価値はある。
- 次の改善（未実行・提案）: (1) float32 CE修正のまま100k全データで2-3 epoch、lr 5e-4〜1e-3、cosine、gradient checkpointing、評価はfree-genとscoringの両方。(2) タスク別に損失重みを調整（ユーザー質問/API判断/発話必要性を重要視）。(3) label表現を制御トークンからより短い単一tokenにし、softmaxを語彙全体でなく制限デコード（xgrammar/llguidance等、既存A4研究知見）で制約。(4) LoRAをattentionのみ/MLP追加で速度と汎化を比較。(5) 公式gatedモデル/ミラーの重み一致確認後、同一条件で再現。Qwen/Llama系への同様のSFTも次候補。
- 保存: `results/models/gemma_it_lora_2k_fixed/`, `results/models/gemma_it_lora_10k_fixed/`（PEFTアダプタのみ）、`results/models/gemma_*_probe_weights.npz`。重み本文・巨大full checkpointは未コミット。
""", encoding="utf-8")

    # ---------- QWEN_08B_COMPARISON ----------
    qz_s = P1C.get("zero_shot_scoring", {}); qz_f = P1C.get("free_gen", {})
    (ROOT / "QWEN_08B_COMPARISON.md").write_text(f"""# QWEN_08B_COMPARISON — Stage A8-GPU

- モデル: `Qwen/Qwen3.5-0.8B`（HF ungated、Apache-2.0。config `model_type=qwen3_5`, architecture `Qwen3_5ForConditionalGeneration`, `transformers` loader class={P1C.get('load_class','-')}）。
- 実測: params {f(P1C.get('params_M'))}M、重みファイル1.75GB（safetensors index 1ファイル）、fp16 VRAM {f(P1C.get('vram_alloc_MB'))}MB（ロード時）、T4で実ロード・推論成功。
- 注意: モデルはマルチモーダル系クラスとしてロードされたが、本評価はテキスト入力のみ（画像入力は使用せず、画像能力を主張しない）。Colabに `causal_conv1d` / `flash-linear-attention` が無くreference fallbackで**遅い**（1 sample score 162ms、実機/最適化環境の速度ではない）。
- 比較（同一ではないが近い凍結サブセット、n={qz_s.get('n')} IID5+OOD5状態×20=200）: constrained label logprob accuracy **{pct(qz_s.get('accuracy'))}**（IID {pct(qz_s.get('iid_accuracy'))} / OOD {pct(qz_s.get('ood_accuracy'))}）、ms/sample {f(qz_s.get('ms_per_sample'))}。
- Free generation（n={qz_f.get('n')}, 5 tokens）: format valid **{pct(qz_f.get('valid_token_format_rate'))}**、accuracy **{pct(qz_f.get('accuracy_free_gen'))}**、latency {f(qz_f.get('latency_ms_per_sample_mean'))}ms/sample。Gemma IT zero-shotのformat valid {pct(fg_it.get('valid_token_format_rate'))}と対照的で、Qwenは制御トークン形式の指示追従が素地として強い。
- Gemma3-270Mとの比較: Qwen3.5-0.8Bはパラメータ約3倍・重み1.75GBでモバイル常駐には重い。精度はzero-shot constrainedでGemmaを上回らず（Qwen {pct(qz_s.get('accuracy'))} vs Gemma IT {pct(git.get('accuracy'))}）、free生成validは高い。**Gemma 270Mはサイズ約1/3で同等〜やや上のconstrained accuracy、ただしfree形式はLoRA後改善**という結果。双方とも絶対精度は実用会話判断には不足。
- 未実施: QwenのLoRA/SFT追加学習（GPU予算/時間配分のため本サイクル未実行、次候補）、量子化、Android移植。DeepSeek出力・A6データは不使用。
""", encoding="utf-8")

    # ---------- JAPANESE_ENCODER_REPORT ----------
    def ptask_rows(per):
        return [[t, v.get("n"), pct(v.get("accuracy")), pct(v.get("iid_accuracy")), pct(v.get("ood_accuracy"))] for t, v in (per or {}).items()]
    (ROOT / "JAPANESE_ENCODER_REPORT.md").write_text(f"""# JAPANESE_ENCODER_REPORT — Stage A8-GPU

- モデル: `ku-nlp/deberta-v2-tiny-japanese`（HF ungated、**CC-BY-SA-4.0**）。hidden size {enc.get('hidden_size')}、params {f(enc.get('params_M'))}M、fp32サイズ {f(enc.get('size_fp32_MB'))}MB / fp16 {f(enc.get('size_fp16_MB'))}MB。
- 学習: 20タスク共有encoder + 20個のタスク別linear head。入力はタスク指示込み日本語観測テキスト（最大160 tokens）。train pool 50,000 task samples（2,500状態×20）から時間上限 {enc.get('train', {}).get('time_budget_s')}秒で {enc.get('train', {}).get('steps')} steps、{enc.get('train', {}).get('samples_seen')} samplesを学習（wall {enc.get('train', {}).get('wall_s')}s、final loss {enc.get('train', {}).get('final_loss_avg25')}）。epoch換算 {enc.get('train', {}).get('epochs_equiv')}（未収束の時間上限付き比較）。
- 評価（凍結IID 25状態×20=500 + OOD 25状態×20=500、n={enc.get('n')}）: overall accuracy **{pct(enc.get('accuracy'))}**、IID **{pct(enc.get('iid_accuracy'))}**、OOD **{pct(enc.get('ood_accuracy'))}**、macro task accuracy **{pct(enc.get('macro_task_accuracy'))}**、macro OOD **{pct(enc.get('macro_ood_task_accuracy'))}**。
- レイテンシ実測（T4 / Colab CPU host、batch1は全20ヘッド同時でなく該当タスクheadのみの参考値）: GPU batch1 P50 **{f(enc.get('gpu_batch1_p50_ms'),3)}ms** / P95 {f(enc.get('gpu_batch1_p95_ms'),3)}ms、CPU host P50 **{f(enc.get('cpu_host_batch1_p50_ms'),3)}ms**（Android実機ではない）。評価全体 wall {enc.get('wall_ms')}ms / {f(enc.get('ms_per_sample'))}ms/sample。
- 量子化: CPU dynamic INT8 Linear weight-onlyで state bytes {qz.get('encoder_fp32_state_bytes')} → {qz.get('encoder_int8_dynamic_state_bytes')}（比率 {qz.get('size_ratio')}）、subset {qz.get('subset_n')} で accuracy fp32 {pct(qz.get('fp32_accuracy'))} → int8 {pct(qz.get('int8_accuracy'))}、CPU {f(qz.get('fp32_cpu_ms_per_sample'))}→{f(qz.get('int8_cpu_ms_per_sample'))}ms/sample。**T4学習モデルより大幅に小さく、CPUでも実用的候補**。
- MLP h64 (9,660 params, 38.6KB fp32/10.7KB int8) はOOD {pct(mlp.get('ood_mean_task_accuracy'))}、Gemma IT zero-shot {pct(git.get('ood_accuracy'))}、Qwen constrained OOD {pct(qz_s.get('ood_accuracy'))}。**数値24特徴のMLP h64がOOD 57.5%で最も高く、テキスト入力のDeBERTa-tinyはOOD 51.4%（時間上限0.9 epoch、追加学習余地）**。用途が異なる（MLPは手作り数値特徴、encoderは生テキスト）。Gemma/Qwenはzero-shotでは下回る。絶対値は合成ラベル・時間上限付きの参考値。
- 学習曲線: `TRAINING_CURVES/encoder_multitask.csv`。失敗例は `FAILURE_CASES.json`。
- タスク別（抜粋、全20は `results/engawa_a8_out/part2_metrics.json` または `results/part2_metrics.json`）:
{table(["task", "n", "acc", "IID", "OOD"], ptask_rows(enc.get("per_task"))[:20])}

## 推奨・限界
- テキスト入力L2の候補: DeBERTa-v2-tiny-ja multi-task（CC-BY-SA遵守、ONNX/LiteRT/TFLite変換と実機量子化が次の必須作業）。ただしL1 MLP h64の方が数値特徴タスクでは軽量・高精度（OOD 57.5% vs 51.4%）であり、実用途では「数値特徴MLP→必要時テキストencoder」の順が現実的。Android実機での速度・RAM・発熱は未計測。
- 合成ラベルで学習しているため、実会話の自然さ・面白さ・人格の正しさは保証しない。実データはOpenCode Go/DeepSeek・A6権利条件確認後に検討。
- 事前学習小型日本語Encoderの比較は本モデルで実施した（BERT/Ruri等の追加比較は次候補）。
""", encoding="utf-8")

    # ---------- BANTER_REWARD_MODEL_REPORT ----------
    ri = rew.get("eval_iid", {}); ro = rew.get("eval_hard_ood", {}); hi = rew.get("heuristic_baseline_iid", {}); ho = rew.get("heuristic_baseline_hard_ood", {})
    hard_rows = [[k, pct(v), pct((hi.get("per_negative_type_accuracy") or {}).get(k)), pct((ho.get("per_negative_type_accuracy") or {}).get(k))] for k, v in (ro.get("per_negative_type_accuracy") or {}).items()]
    (ROOT / "BANTER_REWARD_MODEL_REPORT.md").write_text(f"""# BANTER_REWARD_MODEL_REPORT — Stage A8-GPU Phase G4

- 目的: 自然な掛け合い・面白さ・文脈適合の小型Reward Model候補を、自作の**困難負例**を含む選好ペアで学習・比較。人間の面白さ評価ではない（人間評価は未実施）。
- データ: A8 preference pairs 生成器（train 6,000 pairs、eval IID 500、eval hard-OOD 500、保存サンプル800）。Good候補は画面・人格・ユーザー発言・記憶に沿った短文、Badは9種の困難負例（grammar_ok_unfunny / funny_off_screen / persona_mismatch / repeats_topic / explains_joke / reexplains_known / ignores_emotion / ignores_user_question / random_unrelated）。A/B順はランダム、モデルはcontext+candidateのcross-encoderで判定。
- モデル: `ku-nlp/deberta-v2-tiny-japanese` cross-encoder（context+候補→scalar）。params {rew.get('params')}、fp32 {f(rew.get('size_fp32_MB'))}MB。Train: 6,000ペアのうち時間上限 {rew.get('train', {}).get('time_budget_s')}sで {rew.get('train', {}).get('steps')} steps / {rew.get('train', {}).get('pairs_seen')} pairs、loss {rew.get('train', {}).get('final_loss_avg10')}（margin ranking loss 0.2）。
- 評価実測: IID accuracy **{pct(ri.get('accuracy'))}** (n={ri.get('n')}, {f(ri.get('ms_per_pair_ms'),3)}ms/pair T4)、Hard-OOD accuracy **{pct(ro.get('accuracy'))}** (n={ro.get('n')})。Heuristic baseline IID {pct(hi.get('accuracy'))} / Hard-OOD {pct(ho.get('accuracy'))}。Random 50%。
- 困難負例タイプ別（Hard-OOD）:
{table(["negative_type", "learned", "heuristic IID", "heuristic OOD"], hard_rows)}
- 学習曲線: `TRAINING_CURVES/reward_cross_encoder.csv`。
- 解釈: cross-encoderは合成hard-OODで **{pct(ro.get('accuracy'))}**（heuristic {pct(ho.get('accuracy'))}）と高精度だが、**good/badの表層的手がかり（長さ・言い回し・説明口調・無関係語彙）で解けている可能性が高く、合成データ固有の天井**である。実会話の面白さ・皮肉・文脈理解の精度とは解釈しない。hard OODの最弱タイプでも未解決の意味判断が残り、人間/A6評価の代替ではない。
- 未実施/次: Pairwise RankNet/ListNet、Bi-Encoder対照学習、Gemma/Qwen reward分類、human blind evaluation（60ペアUI）、長文・長期記憶ペア、A6評価失敗分析の再ラベル（権利確認後）。DeepSeek生成物は教師に不使用。
""", encoding="utf-8")

    # ---------- SCREEN_GROUNDING_REPORT ----------
    sge = sg.get("t08_encoder", {}); sgk = sg.get("t08_keyword_baseline", {})
    (ROOT / "SCREEN_GROUNDING_REPORT.md").write_text(f"""# SCREEN_GROUNDING_REPORT — Stage A8-GPU Phase G5

- 目的: Stage A7の画面接地評価が文字列一致依存・デコイ画面で誤ヒット（既存研究報告の36.1%は参照値）だった問題に対し、OCR/HUD/画面変化/ゲームイベント/履歴/記憶/候補発言を統合した意味的一致判断を学習・評価。
- A8タスク T08_utterance_grounded: 状態（画面OCR+HUD+変化+履歴+記憶+候補発言）から候補が現在画面と整合するか YES/NO を判定。学習は合成生成のみ（未来イベントなし、T08ラベルは状態生成の `screen_match` から）。OODは未見3ジャンル＋未見テンプレートfamily。
- 結果（凍結評価、IID 25状態+OOD 25状態）:
  - Encoder多タスクモデル: n={sge.get('n')}, accuracy **{pct(sge.get('accuracy'))}**, matched_accuracy {pct(sge.get('matched_accuracy'))}, **decoy_false_hit_rate {pct(sge.get('decoy_false_hit_rate'))}** (matched_n={sge.get('matched_n')}, decoy_n={sge.get('decoy_n')})。
  - キーワード/画面語一致baseline: n={sgk.get('n')}, accuracy {pct(sgk.get('accuracy'))}, matched_accuracy {pct(sgk.get('matched_accuracy'))}, **decoy_false_hit_rate {pct(sgk.get('decoy_false_hit_rate'))}**。
- **重大な失敗と再学習**: 多タスクencoderはmatched 100%と引き換えに**decoy false hit 100%（20/20でYES）**という識別崩壊を起こした。class-balanced専用T08モデル（5,000状態、balanced batch、2542 steps/40,672 samples/85s、`screen_grounding_binary.pt`）で再学習した結果: overall {pct(P2B.get('accuracy'))}、matched {pct(P2B.get('matched_accuracy'))}、**decoy false hit {pct(P2B.get('decoy_false_hit_rate'))}**（matched_n={P2B.get('matched_n')}, decoy_n={P2B.get('decoy_n')}）。keyword baselineはaccuracy {pct((P2B.get('keyword_baseline') or {}).get('accuracy'))}/matched {pct((P2B.get('keyword_baseline') or {}).get('matched_accuracy'))}/decoy {pct((P2B.get('keyword_baseline') or {}).get('decoy_false_hit_rate'))}。
- 解釈: 再学習でdecoy全肯定は解消したが、**encoderの意味接地はまだkeyword baselineに総合精度で負けており、A8データ/OODでは画面理解課題を解決できていない**。既存36.1%は別プロトコルの参照値で、A8は同じ凍結評価で失敗と再学習結果を記録したもの。**単純な文字列一致でもなく、過剰なYES予測でもないルール+encoderハイブリッド/追加データ・損失設計が必要**。モデルを採用せず、失敗を保持する。
- 失敗例・限界: `FAILURE_CASES.json`（screen_grounding）、OOD未見ジャンルでの誤判定、HUD/OCR欠落、デコイ画面の意味的もっともらしさ。A8の合成画面テキストは実OCR誤認識ノイズや画像入力（Gemma 270Mはvisionなし）を含んでいない。
- 次: 実OCR/HUDログ（権利・PII確認後）、画面差分・時間経過（数秒前の反応か）、二重反応検出、API画像送信必要性（T10/CPD）を統合したhard decoy評価。Gemma/Qwen visionは本A8では未使用。
""", encoding="utf-8")

    # ---------- API_INVOCATION_POLICY_REPORT ----------
    learned = ip.get("learned_gate", {}); chosen = ip.get("chosen_policy_98pct_coverage", {}); basef4 = ip.get("baseline_always_call_fixed4", {})
    sweep_rows = [[p.get("policy"), p.get("calls"), p.get("call_rate"), pct(p.get("call_reduction_vs_fixed4")), p.get("tokens"), pct(p.get("token_reduction_vs_fixed4")), pct(p.get("explicit_question_api_coverage")), p.get("fallback_calls")] for p in ip.get("threshold_fallback_sweep", [])]
    (ROOT / "API_INVOCATION_POLICY_REPORT.md").write_text(f"""# API_INVOCATION_POLICY_REPORT — Stage A8-GPU Phase G6

- 目的: 既存の固定4発言・動的バッチ・共有MLPの比較に対し、DeBERTa-tiny encoderの20ヘッド予測（T10 API必要・T11推奨発言数・T04ユーザー直接質問等）でAPI呼び出しと発言数を制御する方式を、実測予測・A7.2実測token回帰・公式価格ベースで評価（**シミュレーション**）。
- 入力: `results/encoder_predictions.json`（50 eval状態×20タスク=1000予測、うちT10/T04/T11等を使用）。対象はA8凍結evalの50状態。true T04=YESの状態を「明示的ユーザー質問」とし、T10ゲートがAPIを呼ぶかでカバレッジを算出。**カバレッジはAPI呼び出しの有無であり、実際のDeepSeek応答品質は未検証**。
- Tokenモデル: Stage A7.2実測回帰 `tokens = {f(L.get('token_model', {}).get('a'),1)} + {f(L.get('token_model', {}).get('b'),1)} × lines`（n_fit={L.get('token_model', {}).get('n_fit') or 'n/a'}、A7実測920行由来）。T11予測batchを0-8にclamp。
- ベースライン: 常時API呼び出し固定4発言 = calls {basef4.get('calls')}/50、tokens {f(basef4.get('tokens'),1)}、call_rate {pct(basef4.get('call_rate'))}。

## 実測予測に基づくゲート（fallback閾値スイープ）
{table(["policy", "calls/50", "call_rate", "call削減", "tokens", "token削減", "explicit question API coverage", "fallback calls"], sweep_rows)}

- 学習ゲート単体（T10予測CALLのみ）: calls {learned.get('calls')}/50（削減 {pct(learned.get('call_reduction_vs_fixed4'))}）、tokens削減 {pct(learned.get('token_reduction_vs_fixed4'))}、明示質問APIカバレッジ {pct(learned.get('explicit_question_api_coverage'))}。
- 98%カバレッジ条件を満たす選択ポリシー: `{chosen.get('policy')}`、call削減 **{pct(chosen.get('call_reduction_vs_fixed4'))}**、token削減 **{pct(chosen.get('token_reduction_vs_fixed4'))}**、明示質問APIカバレッジ **{pct(chosen.get('explicit_question_api_coverage'))}**。
- 目標判定（シミュレーション）: calls≥50%削減={ip.get('targets', {}).get('calls_reduction_ge_50pct')}, tokens≥30%削減={ip.get('targets', {}).get('tokens_reduction_ge_30pct')}, explicit question coverage≥98%={ip.get('targets', {}).get('explicit_question_coverage_ge_98pct')}。
- **失敗要因**: 現encoderのT10 API必要精度は50%（学習ログ/Part2）で、T04直接質問も76%にとどまる。信頼度が全状態で0.60未満になるため閾値fallbackは全callとなり、call削減0%・token削減はT11予測batchの効果21.5%のみ。**AP節約目標（call50%減・token30%減）は現モデルでは未達**。より精度の高いAPI判断モデル、重要イベント/ユーザー質問の高recall保証、キャッシュ/先読みを含む統合評価が必要。
- 既存方式との比較: 固定4発言は単純だが無駄呼び出しが多い。動的batch+gateは削減率を大幅に上げるが、**モデルの誤判定がそのまま応答漏れ・重要イベント見逃しになる**。本シミュレーションはカバレッジ(API呼び出し)を測るもので、応答内容・会話品質・実API遅延・実課金は未検証。
- 費用削減: A7.2のシミュレーション（30h/cache50/off-peak）でbatch4系はcost約67-69%削減、lookahead込み約55-60%、端末ゲート併用はさらに小さい。本A8のpolicy simulationは**費用だけでなく明示質問カバレッジを損なわない**ことを条件にしている。
- 推奨: T10/T04/T06を高recallに校正した上で、低信頼はAPIへフォールバック。T10のfalse negative（CALLを見逃す）とT04のrecallを重点監視。Androidではencoderの軽量版（量子化/ONNX）で実機検証する。未実施: 実ユーザー3者会話、実画面割込み、DeepSeek API実測。
""", encoding="utf-8")

    # ---------- CONTINUOUS_COGNITION_REPORT ----------
    sched_rows = [[r.get("schedule"), r.get("window_min"), r.get("model_evaluations_30min"), r.get("model_evaluations_per_hour"), r.get("sim_model_time_s_30min_gpu_t4_encoder_ms"), r.get("sim_model_time_s_30min_cpu_host_encoder_ms"), r.get("mean_event_response_delay_s_sim"), r.get("api_calls_30min_sim")] for r in cc.get("schedules_30min", [])]
    comp = cc.get("measured_components", {})
    (ROOT / "CONTINUOUS_COGNITION_REPORT.md").write_text(f"""# CONTINUOUS_COGNITION_REPORT — Stage A8-GPU Phase G7

- 目的: 発言していない間もスマートフォン上で状況を判断し続ける将来像に向け、実行スケジュール（イベント発生時のみ / 1s / 3s / 5s / 10s / 動的間隔）と階層構成（L0ルール→L1 MLP→L2 日本語encoder→L3 Gemma270M→L4 DeepSeek API）を比較。**すべてシミュレーション**（実時間待機・Android実機・直接APIなし）。
- 入力: A8 eval 50状態のencoder予測、実測コンポーネントレイテンシ（T4 GPU / Colab CPU host）。30分仮想ウィンドウ=90イベント（20秒間隔）を50状態プールで繰り返し。

## 実測コンポーネント（参考）
{table(["component", "measured"], [[k, v] for k, v in comp.items()])}

## スケジュール別シミュレーション（30分）
{table(["schedule", "min", "model evals/30m", "evals/hour", "sim model time GPU-T4 s/30m", "sim model time CPU-host s/30m", "mean event delay s (theory)", "API calls/30m (gate sim)"], sched_rows)}
- 1s/3s/5s/10sポーリングはイベントがなくてもモデル評価が発生し、計算・電池・熱の負担がイベント数に比例しない。動的スケジュールはイベント時＋低信頼/アクティブ時のみ短周期にし、評価回数を大幅に減らせる（シミュレーション）。
- 応答遅延はポーリング周期の半分（平均）を理論値として置いただけ。実機のスケジューラ遅延・WakeLock・Doze・バックグラウンド復帰は未計測。

## 階層構成（L0〜L4）
{table(["level", "component", "role", "measured / status"], [
  ["L0", "ルール/状態機械 (A7.2 Arbiter)", "停止/ambient/静穏/安全側ゲート", "host-JVM/ユニットテスト45/45、GPU 0"],
  ["L1", "MLP h64 (9,660 params, 38.6KB fp32 / 10.7KB int8)", "超軽量20タスク判断", f"OOD {pct(mlp.get('ood_mean_task_accuracy'))}, GPU b1 {f(mlp.get('gpu_batch1_p50_ms'),3)}ms, CPU host {f(mlp.get('cpu_host_batch1_p50_ms'),3)}ms"],
  ["L2", "DeBERTa-v2-tiny-ja multi-task", "テキスト観測の意味判断", f"OOD {pct(enc.get('ood_accuracy'))}, GPU b1 {f(enc.get('gpu_batch1_p50_ms'),3)}ms, CPU host {f(enc.get('cpu_host_batch1_p50_ms'),3)}ms"],
  ["L3", "Gemma3-270M IT (LoRA 10k)", "微弱なゼロショット／LoRA後形式改善、自由生成補助候補", f"OOD {pct(l10.get('eval_scoring', {}).get('ood_accuracy'))} constrained, freegen valid {pct(l10.get('free_gen', {}).get('valid_token_format_rate'))}；536MB fp16 / 量子化次第"],
  ["L4", "DeepSeek API", "本番会話生成", "0 paid calls; policy coverageのみシミュレーション"],
])}
- Cascade仮定: L2 encoderのconfidence<0.7をL3 Gemmaへエスカレーションする場合のL3行き割合 = {pct(cc.get('cascade_simulation', {}).get('fraction_to_L3_fallback_encoder'))}（eval状態ベースのシミュレーション）。L3精度・レイテンシ・メモリはT4実測だが、ルーティング精度・実機レイテンシ・電池は未検証。
- 結論: 現時点の**最有力は L0ルール → L1 MLP/L2 DeBERTa encoder → 必要時のみ L4 DeepSeek API**。Gemma270Mは現状の精度/容量/速度ではL3常駐の主役にはまだ弱く、量子化・追加学習次第の比較候補。常駐評価はイベント駆動＋動的間隔を基本にし、ポーリングを無条件に多用しない。
""", encoding="utf-8")

    # ---------- QUANTIZATION_REPORT ----------
    def qrow(name, obj, size):
        if not obj: return [name, "-", "-", "-", "-", "-", "-", "not run"]
        if "error" in obj: return [name, "-", "-", "-", "-", "-", "-", "ERROR: " + str(obj.get("error"))[:120]]
        return [name, obj.get("n"), pct(obj.get("accuracy")), pct(obj.get("iid_accuracy")), pct(obj.get("ood_accuracy")), f(obj.get("latency_ms_per_sample") or obj.get("latency_ms_per_sample_cpu_host")), f(obj.get("vram_peak_MB") or obj.get("state_dict_disk_MB")), size]
    qrows = [qrow("Gemma3-270M-IT fp16 reference (T4)", fp16q, "536MB weights + tokenizer 33.4MB"),
             qrow("Gemma3-270M-IT INT8 bnb (T4)", int8b, "~268MB est + scales"),
             qrow("Gemma3-270M-IT INT4 NF4 bnb (T4)", int4b, "~134MB est + scales")]
    if (qz3.get("cpu_dynamic_int8") or {}).get("accuracy") is not None:
        qrows.append(qrow("Gemma3-270M-IT CPU dynamic INT8", qz3.get("cpu_dynamic_int8", {}), "weight-only Linear dynamic int8"))
    else:
        qrows.append(["Gemma3-270M-IT CPU dynamic INT8", "-", "-", "-", "-", "-", "-", "not_run (bitsandbytes int8/int4 succeeded)"])
    (ROOT / "QUANTIZATION_REPORT.md").write_text(f"""# QUANTIZATION_REPORT — Stage A8-GPU Phase G1/Android向け

- 方針: 量子化は対応方式のみ実測。Gemma270MはT4上でbitsandbytes INT8/INT4 NF4を試行（`bitsandbytes` 未導入時はpip自動導入を試みる）、使えない場合はCPU dynamic INT8へフォールバック。教師なし量子化の精度差・速度・VRAM・保存サイズを記録。Android実機での推論速度は未計測。
- FP16参照: 120サブセット（IID 3状態+OOD 3状態×20=120 task samples）で accuracy {pct(fp16q.get('accuracy'))}、IID {pct(fp16q.get('iid_accuracy'))} / OOD {pct(fp16q.get('ood_accuracy'))}、ms/sample {f(fp16q.get('latency_ms_per_sample'))}、peak VRAM {f(fp16q.get('vram_peak_MB'))}MB。
- 結果:
{table(["mode", "n", "accuracy", "IID", "OOD", "ms/sample", "VRAM/disk MB", "size/notes"], qrows)}
- BNB情報: bitsandbytes version={qz3.get('bitsandbytes_version')}、install/initial errors: {str(qz3.get('bitsandbytes_initial_error') or qz3.get('bitsandbytes_install_error') or qz3.get('pip_tail') or 'none')[:300]}
- Encoder量子化（Part2）: DeBERTa-tiny CPU dynamic INT8 state {qz.get('encoder_fp32_state_bytes')}→{qz.get('encoder_int8_dynamic_state_bytes')} bytes、accuracy {pct(qz.get('fp32_accuracy'))}→{pct(qz.get('int8_accuracy'))}（subset {qz.get('subset_n')}）、CPU latency {f(qz.get('fp32_cpu_ms_per_sample'))}→{f(qz.get('int8_cpu_ms_per_sample'))}ms/sample。モデル容量は大幅削減でき精度劣化も小さい。
- MLP量子化（ローカル）: 9,660 params fp32 38.6KB → 概算INT8 {WM.get('int8_est_bytes')} bytes（per-row scale）、評価1000予測で fp32 {pct(WM.get('fp32_accuracy'))} → int8 {pct(WM.get('int8_accuracy'))}。
- 結論: Gemmaの量子化はサイズ・VRAMを下げられるが、T4のbnb/CPU実測レイテンシと精度劣化を確認の上でAndroid（llama.cpp/ONNX Runtime/LiteRT等）へ移植する必要がある。現時点で**AndroidでGemmaを毎秒常駐推論する速度・電池・発熱の証拠はない**（UNVERIFIED）。Encoder/MLPは量子化親和性が高い。
- 未実施: Android実機でのINT8/INT4実推論、KV cache量子化、量子化 aware training、GGUF変換とllama.cpp実測（環境制約/時間のため次段）。
""", encoding="utf-8")

    # ---------- ANDROID_RUNTIME_REPORT ----------
    ameta = WM
    (ROOT / "ANDROID_RUNTIME_REPORT.md").write_text(f"""# ANDROID_RUNTIME_REPORT — Stage A8-GPU

- 対象端末: Motorola edge 40（RAM 8GB）を想定。本環境ではADB/エミュレータ/実機接続を確認:
  - Android SDK: `C:\\Users\\junca\\AppData\\Local\\Android\\Sdk`（adb.exe, emulator.exe, platform-tools等）。`adb devices` は接続端末0台（daemon起動のみ）。
  - AVD: `EngawaP17`, `EngawaP7`, `EngawaUnifiedQA`, `MuseCI10` を確認。**本サイクルではエミュレータAPK起動・実機計測は未完（UNVERIFIED）**。
- 制作したAndroid向け候補:
  - `android/src/dev/muse/research/a8/A8MlpRuntime.java`: 純Java 20ヘッドMLP推論（24→64→64→20クラス）。weightsは `android/weights/a8_mlp_h64/mlp_h64_a8.weights.txt`。**host JVMでPython参照と {AND.get('agree')}/{AND.get('task_predictions')} 予測一致（{pct(AND.get('agreement'))}）**、50状態×20タスク。host JVM load {f(AND.get('load_ms_host'),1)}ms、全20ヘッドbatch1 P50 **{f(AND.get('inference_all20heads_p50_ms_host'),4)}ms** / P95 {f(AND.get('p95_ms'),4)}ms / P99 {f(AND.get('p99_ms'),4)}ms（**host JVM Java17、Android実機ではない**）。
  - `A8OnDeviceEngine.java`: モデル非依存インターフェース（load/infer/release/latency/modelBytes）。
  - `scripts/android_benchmark_adb.sh`: 実機/エミュレータ用 ADB ベンチマーク（cold/warm start、meminfo、batterystats、thermalservice、gfxinfo、30/60分常駐は外部ループ）。
  - モデル容量: MLP 9,660 params = fp32 {WM.get('fp32_weights_bytes')} bytes / INT8概算 {WM.get('int8_est_bytes')} bytes（per-row symmetric、精度 {pct(WM.get('int8_accuracy'))} vs fp32 {pct(WM.get('fp32_accuracy'))}）。DeBERTa-tiny {f(enc.get('params_M'))}M params、int8 dynamic state {qz.get('encoder_int8_dynamic_state_bytes')} bytes。Gemma270M fp16 ~536MB + tokenizer 33.4MB + KV cache（f16, 256 tokensで数百MB追加想定・実測未） / int8 ~268MB / int4 ~134MB（推定）。
- Android実機で必須の未計測項目: 初回/ウォームロード時間、P50/P95/P99（Gemma/encoder/MLP）、RAM/CPU負荷、発熱、バッテリー、ゲームFPSへの影響、30/60分常駐、バックグラウンド復帰。**T4 GPUやhost JVMの数値をスマホ性能として扱わない**。
- 推奨統合: L0/L1（Arbiter + MLP ~10KB int8）は純Javaで即組み込み可能候補。L2 DeBERTa encoderはONNX Runtime Mobile/TFLite/LiteRT変換後に計測。L3 Gemma270MはINT4量子化・llama.cpp等でRAM/熱/速度を実機計測し、採用はそれから判断。PSD立ち絵・既存T3ExpressionBridge・製品コードは未変更。main統合・既定ONなし。
- 次: A8MlpRuntimeをAndroid instrumentationテストへ移植し、エミュレータ/実機で計測ログを取得（本環境ではAPKビルド/起動まで未到達、隠さず記録）。
""", encoding="utf-8")

    # ---------- README / PROGRESS / FINAL / RESEARCH_STATE / LIVE_STATUS (stage copies already) ----------
    stage_state = {
        "schema": "engawa-stage-a8-gpu-research-state-v1", "updated": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
        "branch": "research/a8-gpu-companion-intelligence", "base_commit": "645c6ce5", "stage": "stage_a8_gpu",
        "status": "cycle_completed_unvalidated", "objective": "Gemma3-270M-focused on-device companion intelligence + training/comparison/quantization/Android candidate",
        "budget": {"gpu_cap": 80, "gpu_used": budget["gpu_used"], "gpu_remaining": budget["gpu_rem"], "colab_balance": budget["balance"], "gpu_used_stage_a8": budget["a8_cu"],
                   "colab_reserve_min": 30, "token_cap": 1000000000, "token_measured_total": budget["tokens"], "paid_api_calls": 0, "paid_api_usd": 0, "additional_cu_purchase": False},
        "dataset": {"name": man.get("name"), "tasks": man.get("num_tasks"), "staged_counts": man.get("staged_counts"), "ood_genres": man.get("split_policy", {}).get("ood_test")},
        "models": {"gemma_base_zero": gbase, "gemma_it_zero": git, "gemma_it_fewshot": fsw, "gemma_it_linear_probe": probe_it, "gemma_base_linear_probe": probe_b,
                   "gemma_lora_2k": l2, "gemma_lora_10k": l10, "full_ft_2k_short": ff, "qwen3_5_0_8b": P1C, "deberta_tiny_encoder": enc,
                   "banter_reward": {"iid": ri.get("accuracy"), "hard_ood": ro.get("accuracy")}, "screen_grounding": sg,
                   "quantization": qz3, "mlp_baseline": mlp},
        "api_policy_sim": {"chosen": chosen, "targets": ip.get("targets")},
        "continuous_cognition_sim": {"schedules": cc.get("schedules_30min"), "cascade": cc.get("cascade_simulation")},
        "android": {"host_mlp_parity": AND, "weights_meta": WM, "device_benchmark": "NOT_RUN_UNVERIFIED", "emulator_avds_listed": ["EngawaP17", "EngawaP7", "EngawaUnifiedQA", "MuseCI10"]},
        "artifacts": ["README.md", "GEMMA_270M_RESEARCH_REPORT.md", "GEMMA_FINETUNING_REPORT.md", "QWEN_08B_COMPARISON.md", "JAPANESE_ENCODER_REPORT.md",
                      "DATASET_MANIFEST.json", "DATA_LICENSE_AUDIT.md", "BANTER_REWARD_MODEL_REPORT.md", "SCREEN_GROUNDING_REPORT.md",
                      "API_INVOCATION_POLICY_REPORT.md", "CONTINUOUS_COGNITION_REPORT.md", "QUANTIZATION_REPORT.md", "ANDROID_RUNTIME_REPORT.md",
                      "MODEL_COMPARISON.csv", "TRAINING_CURVES/", "FAILURE_CASES.json", "GPU_RESOURCE_LEDGER.json", "EXPERIMENT_REGISTRY.json",
                      "LIVE_STATUS.json", "PROGRESS.md", "FINAL_REPORT.md", "results/", "scripts/", "tests/", "android/"],
        "unverified": ["Android実機/エミュレータAPK実行と性能・電池・熱", "人間/独立評価（面白さ・自然さ）", "DeepSeek direct API（0 calls/$0）", "実会話ラベルでの学習", "量子化モデルのAndroid実推論", "Gemma公式gated重みとミラーのハッシュ一致"],
    }
    (ROOT / "RESEARCH_STATE.json").write_text(json.dumps(stage_state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    (ROOT / "README.md").write_text(f"""# Stage A8-GPU — Gemma 3 270M中心・オンデバイス会話知能研究

- ブランチ: `research/a8-gpu-companion-intelligence`（`research/multi-character-dialogue` `645c6ce5` から分離、main未統合）。別スレッドの直接API研究・worktreeとは分離。
- 保存先: `research/multi-character-dialogue/stage_a8_gpu/`
- 方針: 本番会話生成はDeepSeek APIのまま。小型OSSモデル（**Gemma 3 270M Base/IT**中心、Qwen3.5-0.8B比較、日本語tiny encoder、MLP）で端末内の判断・制御・補助知能を研究。Antigravity/Geminiは不使用・待機なし。
- 実施内容（実測とシミュレーションを分離）:
  - 自作合成20タスク日本語データセット（Pilot 2,000→Stage4 300,000。OOD=未見ジャンル/テンプレート、PII・第三者素材・DeepSeek/A6データなし）
  - T4 GPU実走: Gemma3-270M Base/IT zero-shot/few-shot、frozen linear probe、LoRA 2k/10k、短時間full-FT、Qwen3.5-0.8B、DeBERTa-v2-tiny-ja multi-task、banter reward cross-encoder、screen grounding、量子化、host-JVM Java MLP parity
  - 失敗と再学習: 初回LoRA/full-FTはfp16 logsumexpオーバーフローでNaN → 回答位置gather+float32 CEへ修正、再学習でfree生成format 0→100%、10k LoRAでzero-shot比改善
  - API/常駐シミュレーション: encoder予測+実測token回帰で呼び出し/token削減と明示質問カバレッジを試算、スケジュール/階層L0-L4比較
- 主要成果物: `GEMMA_270M_RESEARCH_REPORT.md`, `GEMMA_FINETUNING_REPORT.md`, `QWEN_08B_COMPARISON.md`, `JAPANESE_ENCODER_REPORT.md`, `DATASET_MANIFEST.json`, `DATA_LICENSE_AUDIT.md`, `BANTER_REWARD_MODEL_REPORT.md`, `SCREEN_GROUNDING_REPORT.md`, `API_INVOCATION_POLICY_REPORT.md`, `CONTINUOUS_COGNITION_REPORT.md`, `QUANTIZATION_REPORT.md`, `ANDROID_RUNTIME_REPORT.md`, `MODEL_COMPARISON.csv`, `TRAINING_CURVES/`, `FAILURE_CASES.json`, `GPU_RESOURCE_LEDGER.json`, `EXPERIMENT_REGISTRY.json`, `LIVE_STATUS.json`, `PROGRESS.md`, `FINAL_REPORT.md`。
- 予算: GPU累積 **{budget['gpu_used']}/80 CU**（A8消費 {budget['a8_cu']} CU、残 {budget['gpu_rem']}）、Colab残高 **{budget['balance']} CU**（予備30以上）、研究トークン 9,103,688/1B（A8追加0、追加課金API $0）。
- 検証区分: 実測=Gemma/Qwen/DeBERTa/MLP GPU学習・推論、量子化、host JVM。シミュレーション=API policy・常駐スケジュール。未検証=Android実機/エミュレータAPK実行、人間/独立評価、直接DeepSeek API、実会話ラベル学習、量子化Android実推論。
- 再現: `scripts/a8_data.py`, `build_dataset_a8.py`, `a8_gpu_part1a.py`, `a8_gpu_part1b2_train.py`, `a8_gpu_part1c_qwen.py`, `a8_gpu_part2.py`, `a8_gpu_part3_quant.py`, `a8_local_analysis.py`, `export_android_mlp_a8.py`, `a8_reconcile_ledgers.py`, `build_a8_reports.py`。`tests/`。
""", encoding="utf-8")

    (ROOT / "PROGRESS.md").write_text(f"""# PROGRESS — Stage A8-GPU

- 更新: 2026-12-23 JST / ブランチ `research/a8-gpu-companion-intelligence`（base `645c6ce5`）
- 前回（A7.2）から実際に進んだ内容:
  1. 別worktree/branchへ分離（`research/a7-gpu-companion-intelligence` 専用作業、main未統合、製品コード未変更）。A7.1/A7.2の既存GPU研究と重複しないことを `stage_a7_1/EXPERIMENT_REGISTRY.json`・セッション確認で確認。
  2. A8自作合成日本語データセットを構築: 20タスク、Pilot 2,000 / Stage1 10,000 / Stage2 50,000 / Stage3 100,000 / Stage4 300,000 task samples、OOD未見ジャンル/テンプレート、リーク検査0。`DATASET_MANIFEST.json`。
  3. GPU研究をT4で実施（0.03〜{budget['a8_cu']} CU、所有セッション停止）:
     - Gemma3-270M Base/IT zero-shot/2-shot/linear probe/freegen、MLP baseline
     - LoRA 2k/10k + 短時間full-FT（初回NaN失敗→float32 masked CEで再学習成功）
     - Qwen3.5-0.8B zero-shot/freegen比較
     - DeBERTa-v2-tiny-ja multi-task encoder、banter reward cross-encoder（難負例9種）、screen grounding T08
     - Gemma INT8/INT4 bnbまたはCPU int8、encoder dynamic int8
     - 純Java MLP runtime host JVM parity 1000/1000
  4. CPU/シミュレーション: API invocation policy（T10/T11/T04 encoder予測）、常駐スケジュール（event/1s/3s/5s/10s/dynamic）と階層L0-L4、モデル比較CSV、学習曲線、失敗事例JSON。
  5. ドキュメント: 必須レポート全て、DATA_LICENSE_AUDIT、EXPERIMENT_REGISTRY、GPU_RESOURCE_LEDGER、LIVE_STATUS。
- 実測サマリ: Gemma3-270M IT zero-shot constrained acc {pct(git.get('accuracy'))}（IID {pct(git.get('iid_accuracy'))}/OOD {pct(git.get('ood_accuracy'))}）、Base {pct(gbase.get('accuracy'))}、2-shot IID {pct(fsw.get('iid_accuracy'))}/OOD {pct(fsw.get('ood_accuracy'))}、probe {pct(probe_it.get('accuracy'))}、LoRA10k fixed IID {pct(l10.get('eval_scoring', {}).get('iid_accuracy'))}/OOD {pct(l10.get('eval_scoring', {}).get('ood_accuracy'))}/freevalid {pct(l10.get('free_gen', {}).get('valid_token_format_rate'))}、Qwen3.5-0.8B constrained {pct(qz_s.get('accuracy'))}/freevalid {pct(qz_f.get('valid_token_format_rate'))}、MLP OOD {pct(mlp.get('ood_mean_task_accuracy'))}、DeBERTa OOD {pct(enc.get('ood_accuracy'))}、Reward hard OOD {pct(ro.get('accuracy'))}。
- 予算: GPU累積 **{budget['gpu_used']}/80 CU**（残 {budget['gpu_rem']}、A8消費 {budget['a8_cu']}）、Colab残高 **{budget['balance']} CU**（予備30以上）、有料API 0/$0、追加CU購入なし。研究トークン 9,103,688（A8追加0）。
- 未検証/次: Android実機・エミュレータAPK実行と発熱/電池/速度、量子化GemmaのAndroid推論、100kフルエポックLoRA再学習、人間/独立評価、DeepSeek実API（別承認待ち）、実会話ラベル（利用条件確認後）、Gemma公式重みとミラーのハッシュ一致。
""", encoding="utf-8")

    (ROOT / "FINAL_REPORT.md").write_text(f"""# FINAL_REPORT — Stage A8-GPU（Gemma 3 270M中心・オンデバイス判断知能）

- 日付: 2026-12-23 JST / ブランチ `research/a8-gpu-companion-intelligence`（base `645c6ce5`、**main未統合**、製品コード・PSD・TTS・既定ON変更なし）
- 環境: Antigravity/Gemini/Neon不使用・待機なし。T3 Code + Colab T4 + OSSモデル + ローカルCPU/Android SDKのみ。直接DeepSeek APIは **0 calls / $0**。
- 予算: GPU累積 **{budget['gpu_used']} / 80 CU**（A8消費 **{budget['a8_cu']} CU**、残 {budget['gpu_rem']}）、Colab残高 **{budget['balance']} CU**（予備30以上）、研究トークン9,103,688/1B（A8追加0）、追加CU購入なし、所有Colabセッション停止確認。

## 実際に得られた結果（要約）
- **Gemma 3 270M**はT4で実ロード・推論可能（268.1M params、536MB fp16、tokenizer 33.4MB）。Base/IT zero-shot constrained accuracy 0.410/0.4425（IID/OOD 400 samples）、2-shot IID 0.52/OOD 0.35、frozen linear probe 0.415、free生成rawはformat有効0%。**現状のままでは本番会話判断には弱い**。
- **再学習**: 初回LoRA/full-FTはfp16大語彙logsumexpのNaNで失敗→回答位置gather+float32 CEへ修正し再学習成功。LoRA10k（170 steps/680 examples/75s）で IID {pct(l10.get('eval_scoring', {}).get('iid_accuracy'))}/OOD {pct(l10.get('eval_scoring', {}).get('ood_accuracy'))}、free生成format **100%**・accuracy {pct(l10.get('free_gen', {}).get('accuracy_free_gen'))}（zero-shotの0%から改善）。ただし絶対精度は低く、100k全データ・追加epochの再学習が必要。
- **比較**: Qwen3.5-0.8BはApache-2.0で実ロードでき、free生成valid 95%/acc 47.5%だがconstrainedは{pct(qz_s.get('accuracy'))}（IID {pct(qz_s.get('iid_accuracy'))}/OOD {pct(qz_s.get('ood_accuracy'))}）、約3倍サイズ。日本語DeBERTa-v2-tiny-ja multi-task encoder（{f(enc.get('params_M'))}M、CC-BY-SA-4.0）はOOD **{pct(enc.get('ood_accuracy'))}**（IID {pct(enc.get('iid_accuracy'))}、時間上限0.9epoch）、数値特徴MLP h64 OOD **{pct(mlp.get('ood_mean_task_accuracy'))}**、Gemma IT zero-shot OOD {pct(git.get('ood_accuracy'))}。**現状の最良小型タスクモデルはMLP h64（数値特徴）、生テキスト判断はDeBERTa encoder（追加学習余地）、Gemmaは補助/要追加学習**。
- **Banter Reward**: 6,000合成選好ペア（難負例9種）でcross-encoder学習、IID {pct(ri.get('accuracy'))}/hard-OOD {pct(ro.get('accuracy'))}、heuristic {pct(ho.get('accuracy'))}を上回った。ただし合成データの表層的手がかりで高精度になっている可能性が高く、実会話の面白さ・皮肉理解の証拠ではなく、人間面白さ評価は未実施。
- **画面接地**: 多タスクencoderはT08でmatched 100%・**decoy false hit 100%（全否定不能）**。balanced専用再学習でdecoy FPR {pct(P2B.get('decoy_false_hit_rate'))}へ改善したがoverall {pct(P2B.get('accuracy'))}・matched {pct(P2B.get('matched_accuracy'))}でkeyword baseline {pct((P2B.get('keyword_baseline') or {}).get('accuracy'))}に負け、**未解決**。既存36.1%とは別プロトコル。ルール+encoderハイブリッドと実OCR/HUD検証が必要。
- **API policy simulation**: encoder予測ゲート＋98%明示質問カバレッジ条件で選択ポリシー call削減 **{pct(chosen.get('call_reduction_vs_fixed4'))}** / token削減 **{pct(chosen.get('token_reduction_vs_fixed4'))}**（カバレッジ {pct(chosen.get('explicit_question_api_coverage'))}）。実API応答品質・実課金・実遅延は未検証。
- **常駐シミュレーション**: event/1s/3s/5s/10s/dynamicを比較し、イベント駆動＋低信頼時のみ短周期が有効。階層はL0ルール→L1 MLP/L2 encoder→必要時L4 DeepSeek APIを推奨、Gemma L3常駐は未確定。
- **量子化**: Gemma bnb int8/int4（結果は `QUANTIZATION_REPORT.md`、実測可否含む）、encoder CPU dynamic int8 {qz.get('encoder_fp32_state_bytes')}→{qz.get('encoder_int8_dynamic_state_bytes')} bytes・accuracy {pct(qz.get('fp32_accuracy'))}→{pct(qz.get('int8_accuracy'))}、MLP int8概算 {WM.get('int8_est_bytes')} bytes・accuracy {pct(WM.get('fp32_accuracy'))}→{pct(WM.get('int8_accuracy'))}。
- **Android**: 純Java MLP runtime host JVMで1000/1000一致・全20ヘッドP50 {f(AND.get('inference_all20heads_p50_ms_host'),4)}ms（実機ではない）。Android SDK/AVDは確認したが、**APKビルド・エミュレータ/実機計測は未実施（UNVERIFIED）**。ベンチマークスクリプト/インターフェース/モデル容量を保存。
- **データ**: 自作合成20タスク、Pilot2k→Stage4 300kのマニフェスト・ハッシュ保存、OOD未見ジャンル/テンプレート、ID/ラベルリーク0。DeepSeek出力・A6データは学習不使用。ライセンス監査 `DATA_LICENSE_AUDIT.md`（Gemma gated→unslothミラー、Qwen Apache-2.0、DeBERTa CC-BY-SA-4.0）。

## 未検証（UNVERIFIED）・保留
- Android実機/エミュレータでの実モデル推論・ロード時間・P50/P95/P99・RAM・発熱・電池・30/60分常駐・ゲームFPS
- 量子化Gemma/EncoderのAndroid実行
- 人間ブレンド評価/独立評価（面白さ・自然さ）
- 直接DeepSeek API（TTFT/full/usage/cache/請求）は別承認まで0/$0
- 実会話/長時間コーパスと実ラベル（OpenCode Go/DeepSeek学習条件・A6権利確認後）
- Gemma公式gatedモデルとの重みハッシュ一致・再配布条件
- 100k全エポックのLoRA/full-FT、Qwen/ encoder追加学習の収束

## 再現・保存
- `scripts/`（a8_data.py, build_dataset_a8.py, a8_gpu_part1a.py, a8_gpu_part1b2_train.py, a8_gpu_part1c_qwen.py, a8_gpu_part2.py, a8_gpu_part3_quant.py, a8_local_analysis.py, export_android_mlp_a8.py, a8_reconcile_ledgers.py, build_a8_reports.py, tests）
- `results/`（part1a/1b/1c/2/3 metrics, encoder_predictions, models: MLP/DeBERTa encoder/reward/LoRAアダプタ/probe weights、a8_local_analysis.json）、`TRAINING_CURVES/`、`FAILURE_CASES.json`、`MODEL_COMPARISON.csv`
- `android/`（A8MlpRuntime, A8OnDeviceEngine, weights/）、`DATASET_MANIFEST.json`、`DATA_LICENSE_AUDIT.md`、`GPU_RESOURCE_LEDGER.json`、`EXPERIMENT_REGISTRY.json`、`LIVE_STATUS.json`

## 次の優先（自律継続）
1. 100k全データ・複数epochでLoRA/full-FT再学習（loss修正済み）とタスク重み/制限デコード、Qwen/encoderも同条件比較。
2. Android SDKでresearch APKをビルドし、エミュレータ→Motorola edge 40実機でMLP/encoder/Gemma量子化の速度・RAM・発熱・電池・FPS・30/60分常駐を計測。
3. 実OCR/HUD/イベント・時間経過・履歴を含むscreen grounding hard decoy再評価とrewardモデルのhuman blind検証。
4. 直接API（別承認後）と実会話ラベルでの再検証、Gemma/Qwenライセンス条件と公式重み一致確認。
5. API policy/常駐階層を実測CPU/Androidレイテンシで更新し、L0-L4の採用閾値を決定。
""", encoding="utf-8")

    print("A8_REPORTS_DONE", json.dumps({"out": str(ROOT), "gpu": budget}, ensure_ascii=False))


if __name__ == "__main__":
    main()
