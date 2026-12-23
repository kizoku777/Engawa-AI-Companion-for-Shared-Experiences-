# QWEN_08B_COMPARISON — Stage A8-GPU

- モデル: `Qwen/Qwen3.5-0.8B`（HF ungated、Apache-2.0。config `model_type=qwen3_5`, architecture `Qwen3_5ForConditionalGeneration`, `transformers` loader class=Qwen3_5ForCausalLM）。
- 実測: params 752.39M、重みファイル1.75GB（safetensors index 1ファイル）、fp16 VRAM 1451.40MB（ロード時）、T4で実ロード・推論成功。
- 注意: モデルはマルチモーダル系クラスとしてロードされたが、本評価はテキスト入力のみ（画像入力は使用せず、画像能力を主張しない）。Colabに `causal_conv1d` / `flash-linear-attention` が無くreference fallbackで**遅い**（1 sample score 162ms、実機/最適化環境の速度ではない）。
- 比較（同一ではないが近い凍結サブセット、n=200 IID5+OOD5状態×20=200）: constrained label logprob accuracy **34.5%**（IID 31.0% / OOD 38.0%）、ms/sample 162.20。
- Free generation（n=40, 5 tokens）: format valid **95.0%**、accuracy **47.5%**、latency 112.30ms/sample。Gemma IT zero-shotのformat valid 0.0%と対照的で、Qwenは制御トークン形式の指示追従が素地として強い。
- Gemma3-270Mとの比較: Qwen3.5-0.8Bはパラメータ約3倍・重み1.75GBでモバイル常駐には重い。精度はzero-shot constrainedでGemmaを上回らず（Qwen 34.5% vs Gemma IT 44.2%）、free生成validは高い。**Gemma 270Mはサイズ約1/3で同等〜やや上のconstrained accuracy、ただしfree形式はLoRA後改善**という結果。双方とも絶対精度は実用会話判断には不足。
- 未実施: QwenのLoRA/SFT追加学習（GPU予算/時間配分のため本サイクル未実行、次候補）、量子化、Android移植。DeepSeek出力・A6データは不使用。
