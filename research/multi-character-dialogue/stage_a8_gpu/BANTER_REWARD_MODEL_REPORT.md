# BANTER_REWARD_MODEL_REPORT — Stage A8-GPU Phase G4

- 目的: 自然な掛け合い・面白さ・文脈適合の小型Reward Model候補を、自作の**困難負例**を含む選好ペアで学習・比較。人間の面白さ評価ではない（人間評価は未実施）。
- データ: A8 preference pairs 生成器（train 6,000 pairs、eval IID 500、eval hard-OOD 500、保存サンプル800）。Good候補は画面・人格・ユーザー発言・記憶に沿った短文、Badは9種の困難負例（grammar_ok_unfunny / funny_off_screen / persona_mismatch / repeats_topic / explains_joke / reexplains_known / ignores_emotion / ignores_user_question / random_unrelated）。A/B順はランダム、モデルはcontext+candidateのcross-encoderで判定。
- モデル: `ku-nlp/deberta-v2-tiny-japanese` cross-encoder（context+候補→scalar）。params 7689025、fp32 29.30MB。Train: 6,000ペアのうち時間上限 70sで 2244 steps / 17952 pairs、loss 0.0064（margin ranking loss 0.2）。
- 評価実測: IID accuracy **99.8%** (n=500, 0.825ms/pair T4)、Hard-OOD accuracy **99.6%** (n=500)。Heuristic baseline IID 93.4% / Hard-OOD 92.0%。Random 50%。
- 困難負例タイプ別（Hard-OOD）:
| negative_type | learned | heuristic IID | heuristic OOD |
|---|---|---|---|
| explains_joke | 100.0% | 100.0% | 100.0% |
| funny_off_screen | 96.4% | 100.0% | 100.0% |
| grammar_ok_unfunny | 100.0% | 59.3% | 48.2% |
| ignores_emotion | 100.0% | 97.0% | 100.0% |
| ignores_user_question | 100.0% | 100.0% | 100.0% |
| persona_mismatch | 100.0% | 100.0% | 100.0% |
| random_unrelated | 100.0% | 83.9% | 80.0% |
| reexplains_known | 100.0% | 100.0% | 100.0% |
| repeats_topic | 100.0% | 100.0% | 100.0% |
- 学習曲線: `TRAINING_CURVES/reward_cross_encoder.csv`。
- 解釈: cross-encoderは合成hard-OODで **99.6%**（heuristic 92.0%）と高精度だが、**good/badの表層的手がかり（長さ・言い回し・説明口調・無関係語彙）で解けている可能性が高く、合成データ固有の天井**である。実会話の面白さ・皮肉・文脈理解の精度とは解釈しない。hard OODの最弱タイプでも未解決の意味判断が残り、人間/A6評価の代替ではない。
- 未実施/次: Pairwise RankNet/ListNet、Bi-Encoder対照学習、Gemma/Qwen reward分類、human blind evaluation（60ペアUI）、長文・長期記憶ペア、A6評価失敗分析の再ラベル（権利確認後）。DeepSeek生成物は教師に不使用。
