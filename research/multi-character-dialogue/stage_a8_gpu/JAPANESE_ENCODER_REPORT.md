# JAPANESE_ENCODER_REPORT — Stage A8-GPU

- モデル: `ku-nlp/deberta-v2-tiny-japanese`（HF ungated、**CC-BY-SA-4.0**）。hidden size 192、params 7.70M、fp32サイズ 29.40MB / fp16 14.70MB。
- 学習: 20タスク共有encoder + 20個のタスク別linear head。入力はタスク指示込み日本語観測テキスト（最大160 tokens）。train pool 50,000 task samples（2,500状態×20）から時間上限 95秒で 1412 steps、45184 samplesを学習（wall 96.36s、final loss 0.8931）。epoch換算 0.904（未収束の時間上限付き比較）。
- 評価（凍結IID 25状態×20=500 + OOD 25状態×20=500、n=1000）: overall accuracy **53.6%**、IID **55.8%**、OOD **51.4%**、macro task accuracy **53.6%**、macro OOD **51.4%**。
- レイテンシ実測（T4 / Colab CPU host、batch1は全20ヘッド同時でなく該当タスクheadのみの参考値）: GPU batch1 P50 **9.226ms** / P95 13.345ms、CPU host P50 **19.346ms**（Android実機ではない）。評価全体 wall 1347.1ms / 1.30ms/sample。
- 量子化: CPU dynamic INT8 Linear weight-onlyで state bytes 30840981 → 26855507（比率 0.871）、subset 60 で accuracy fp32 51.7% → int8 51.7%、CPU 14.32→16.75ms/sample。**T4学習モデルより大幅に小さく、CPUでも実用的候補**。
- MLP h64 (9,660 params, 38.6KB fp32/10.7KB int8) はOOD 57.5%、Gemma IT zero-shot 44.0%、Qwen constrained OOD 38.0%。**数値24特徴のMLP h64がOOD 57.5%で最も高く、テキスト入力のDeBERTa-tinyはOOD 51.4%（時間上限0.9 epoch、追加学習余地）**。用途が異なる（MLPは手作り数値特徴、encoderは生テキスト）。Gemma/Qwenはzero-shotでは下回る。絶対値は合成ラベル・時間上限付きの参考値。
- 学習曲線: `TRAINING_CURVES/encoder_multitask.csv`。失敗例は `FAILURE_CASES.json`。
- タスク別（抜粋、全20は `results/engawa_a8_out/part2_metrics.json` または `results/part2_metrics.json`）:
| task | n | acc | IID | OOD |
|---|---|---|---|---|
| T01_speak_now | 50 | 48.0% | 56.0% | 40.0% |
| T02_observe_silent | 50 | 46.0% | 52.0% | 40.0% |
| T03_nonverbal_only | 50 | 86.0% | 88.0% | 84.0% |
| T04_user_direct_question | 50 | 76.0% | 64.0% | 88.0% |
| T05_user_type | 50 | 20.0% | 20.0% | 20.0% |
| T06_backchannel_or_interrupt | 50 | 24.0% | 28.0% | 20.0% |
| T07_screen_important | 50 | 56.0% | 76.0% | 36.0% |
| T08_utterance_grounded | 50 | 60.0% | 64.0% | 56.0% |
| T09_lookahead_valid | 50 | 60.0% | 72.0% | 48.0% |
| T10_api_call_needed | 50 | 50.0% | 44.0% | 56.0% |
| T11_batch_size | 50 | 54.0% | 48.0% | 60.0% |
| T12_memory_use | 50 | 96.0% | 96.0% | 96.0% |
| T13_memory_relevance | 50 | 50.0% | 40.0% | 60.0% |
| T14_emotion_consistency | 50 | 66.0% | 76.0% | 56.0% |
| T15_joke_or_serious | 50 | 52.0% | 52.0% | 52.0% |
| T16_sarcasm_or_quote | 50 | 38.0% | 24.0% | 52.0% |
| T17_persona_fit | 50 | 66.0% | 76.0% | 56.0% |
| T18_return_to_topic | 50 | 44.0% | 52.0% | 36.0% |
| T19_repetition | 50 | 66.0% | 76.0% | 56.0% |
| T20_reaction_type | 50 | 14.0% | 12.0% | 16.0% |

## 推奨・限界
- テキスト入力L2の候補: DeBERTa-v2-tiny-ja multi-task（CC-BY-SA遵守、ONNX/LiteRT/TFLite変換と実機量子化が次の必須作業）。ただしL1 MLP h64の方が数値特徴タスクでは軽量・高精度（OOD 57.5% vs 51.4%）であり、実用途では「数値特徴MLP→必要時テキストencoder」の順が現実的。Android実機での速度・RAM・発熱は未計測。
- 合成ラベルで学習しているため、実会話の自然さ・面白さ・人格の正しさは保証しない。実データはOpenCode Go/DeepSeek・A6権利条件確認後に検討。
- 事前学習小型日本語Encoderの比較は本モデルで実施した（BERT/Ruri等の追加比較は次候補）。
