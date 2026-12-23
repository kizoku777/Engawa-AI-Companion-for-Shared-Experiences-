# DISTILLATION_REPORT — Stage A7 蒸留・学習利用の判断

- 方針: 本番会話はDeepSeek。GPUは軽量判断・制御モデルへ集中。直接有料API 0/$0。
- **DeepSeek出力からの蒸留は保留（未実施）**: `DEEPSEEK_TERMS_CHECK.md` の通り、OpenCode Go/DeepSeekの出力は研究評価・プロンプト最適化用として保存し、SFT/DPO/蒸留など学習データ利用は契約条件（学習利用可否・第三者モデル条件）確認まで保留。今回のGPU学習はDeepSeek生成文を一切使っていない。
- **A6人手実況データは保留（未使用）**: 投稿者・チャンネル・利用許諾・データ由来の再確認まで学習・追加生成に使用しない。既存A6成果は保存のみ。
- **Qwen**: 会話生成器の高速化・大規模SFT/DPOは優先外。既存Qwen研究は比較・許可範囲の軽量研究素材として保存。ローカルQwen生成器の置換を目的とした蒸留は行わない。
- **今回のGPU学習（弱ラベル蒸留の一種）**: ルールベースの判断方針を合成特徴へ適用した弱ラベルを教師として、共有MLP 14ヘッド（R1〜R14）を学習。詳細は `GPU_TRAINING_REPORT.md`。これは「製品ルール方針の小型モデル化」であり、DeepSeek教師蒸留ではない。
- **既存PSD感情表出研究との関係**: 別ブランチ `research/gpu-emotional-expression-policy`（commit `d3c87f57`、main未マージ）で教師Qwen/Swallow比較および蒸留を実施済み。教師蒸留 `teacher_mix` は弱ラベル学習 `weak_all` を下回り不採用、Method F（122.51KB）/C（104.51KB）はSHADOW候補として凍結保存。本A7ではPSD画像・モーション・製品フラグを変更していない。
- **次の蒸留判断**: (1) OpenCode Go/DeepSeekの学習利用条件を確定、(2) 独立評価（Antigravity Neon/人間ブラインド）で教師ラベル品質を確認、(3) 必要なら実DeepSeek出力から選好ペア/品質ラベルを作成し、本A7の合成弱ラベルMLPと比較、(4) 改善が確認できた場合のみ蒸留を採用。不確実時はルール＋小型MLPフォールバック。
