# GEMMA_FINETUNING_REPORT — Stage A8-GPU Phase G1/G2

- 対象: Gemma 3 270M ITのEngawa専用制御トークン学習（LoRA 2k / 10k、比較の短時間full-FT）。
- 評価: 同一凍結400 task samples（IID 200 + OOD 200、20タスク）。制約付きlabel logprob選択に加え、free generation（短い制御トークン）のformat validityと正解率を分離。
- 重要: 本学習は自作合成データのみ。DeepSeek生成物・A6データは学習不使用。Gemma Termsの範囲で研究。

## 1. 初回失敗と再学習（設定・原因・修正）
- 初回Part1b: fp16モデルのlogits経由lossが全step NaN（gemma語彙262,144のlogsumexpがfp16上限超過）。free_valid 0・精度はzero-shotと同一で学習不成立。成果は負の結果として保持。
- 原因の切り分け: モデル/データの日本語問題ではなく、**fp16 logitsに対するfull-vocab softmax/CEの数値オーバーフロー**。最初のログ・曲線は `logs/p1b_first_attempt.log` に保存。
- 修正: モデルforwardはlogitsを取得し、**ラベル位置（回答トークン）だけをgatherしてfloat32でcross-entropy**（`loss_from_logits`）。LoRA baseはfloat32で安定学習。再学習でlossは有限（0.82〜0.85）になり、free generation format valid 0%→100%へ改善。
- 学習曲線: `TRAINING_CURVES/gemma_lora_2k.csv`, `gemma_lora_10k.csv`, `gemma_full_ft_2k.csv`。

## 2. 実測（時間上限付き、T4）
| 方式 | steps | examples | wall s | final loss(avg10) | IID | OOD | free valid | free acc | adapter bytes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| method | steps | examples | wall_s | loss | IID | OOD | free valid | free acc | adapter bytes |
|---|---|---|---|---|---|---|---|---|---|
| LoRA 2k (fixed) | 122 | 488 | 55.06 | 0.8188 | 42.0% | 44.0% | 100.0% | 38.8% | 7632922 |
| LoRA 10k (fixed) | 170 | 680 | 75.38 | 0.8473 | 47.0% | 48.5% | 100.0% | 45.0% | 7632922 |
| Full-FT 2k (short) | 66 | 132 | 25.06 | 1.7405 | 45.0% | - | - | - | None |
- LoRA設定: r=8, lora_alpha=16, dropout=0.05, target_modules=q/k/v/o/gate/up/down_proj（7種）、task_type=CAUSAL_LM。学習可能パラメータ 1898496 / total 269996672 (0.703%)。保存アダプタ 7632922 bytes（初回NaN版と同じサイズだが再学習版を使用）。
- LoRA 2k: IID 42.0% / OOD 44.0%、freegen acc 38.8%。
- LoRA 10k: IID **47.0%** / OOD **48.5%**、freegen acc **45.0%**、free_valid 100.0%。zero-shot IT (IID 44.5%/OOD 44.0%)比でOOD +4.5pp、free format +100.0%。
- Full-FT 2k短時間: 66 steps/25s、loss 1.7405、IID 45.0%（IID先頭200のみ評価）。OODやfreegenは時間不足で未評価。**限定的比較であり本学習の結論には使わない**。
- `full_ft_2k`のOOD=0.0は評価サブセットにOODが0件だったことによる実装上の未評価値。本レポートではOOD未評価として扱う。

## 3. 方式A〜Iとの対応（今回の到達点）
- A zero-shot / B few-shot / C 教師ありLoRA追加学習 / D LoRA / E 分類ヘッド（frozen linear probe）/ F multi-task（encoder側で別実施）/ G MLP hybrid（Part2/API policy）/ H 時系列状態（GRUはA7.2成果参照） / I 確信度委譲（API policy simulation）。
- **明確に改善した点**: 修正後LoRAはfree生成の形式成功率0→100%、10kでIID/OOD accuracy・free accがzero-shotを上回った（ただし絶対値は47〜48%で低い）。分類ヘッド単体は0.415で低く、Gemma hiddenの線形分離性は弱い。
- **未達**: 99.5%形式・高精度会話判断・Gemma単体での本番会話生成。270Mモデルは長い日本語プロンプトの微妙なニュアンス（皮肉・否定・引用・長期記憶）を安定して扱えていない。

## 4. 失敗分析と次の再学習計画
- 学習は**各run 55〜75秒の時間上限**（実データ 488/680 examples、epoch換算 <1）であり、収束前。LoRA 10kが2kより良い傾向なので、学習率/epoch/バッチを増やす価値はある。
- 次の改善（未実行・提案）: (1) float32 CE修正のまま100k全データで2-3 epoch、lr 5e-4〜1e-3、cosine、gradient checkpointing、評価はfree-genとscoringの両方。(2) タスク別に損失重みを調整（ユーザー質問/API判断/発話必要性を重要視）。(3) label表現を制御トークンからより短い単一tokenにし、softmaxを語彙全体でなく制限デコード（xgrammar/llguidance等、既存A4研究知見）で制約。(4) LoRAをattentionのみ/MLP追加で速度と汎化を比較。(5) 公式gatedモデル/ミラーの重み一致確認後、同一条件で再現。Qwen/Llama系への同様のSFTも次候補。
- 保存: `results/models/gemma_it_lora_2k_fixed/`, `results/models/gemma_it_lora_10k_fixed/`（PEFTアダプタのみ）、`results/models/gemma_*_probe_weights.npz`。重み本文・巨大full checkpointは未コミット。
