# SCREEN_GROUNDING_REPORT — Stage A8-GPU Phase G5

- 目的: Stage A7の画面接地評価が文字列一致依存・デコイ画面で誤ヒット（既存研究報告の36.1%は参照値）だった問題に対し、OCR/HUD/画面変化/ゲームイベント/履歴/記憶/候補発言を統合した意味的一致判断を学習・評価。
- A8タスク T08_utterance_grounded: 状態（画面OCR+HUD+変化+履歴+記憶+候補発言）から候補が現在画面と整合するか YES/NO を判定。学習は合成生成のみ（未来イベントなし、T08ラベルは状態生成の `screen_match` から）。OODは未見3ジャンル＋未見テンプレートfamily。
- 結果（凍結評価、IID 25状態+OOD 25状態）:
  - Encoder多タスクモデル: n=50, accuracy **60.0%**, matched_accuracy 100.0%, **decoy_false_hit_rate 100.0%** (matched_n=30, decoy_n=20)。
  - キーワード/画面語一致baseline: n=50, accuracy 66.0%, matched_accuracy 43.3%, **decoy_false_hit_rate 0.0%**。
- **重大な失敗と再学習**: 多タスクencoderはmatched 100%と引き換えに**decoy false hit 100%（20/20でYES）**という識別崩壊を起こした。class-balanced専用T08モデル（5,000状態、balanced batch、2542 steps/40,672 samples/85s、`screen_grounding_binary.pt`）で再学習した結果: overall 44.5%、matched 49.1%、**decoy false hit 60.6%**（matched_n=106, decoy_n=94）。keyword baselineはaccuracy 69.0%/matched 41.5%/decoy 0.0%。
- 解釈: 再学習でdecoy全肯定は解消したが、**encoderの意味接地はまだkeyword baselineに総合精度で負けており、A8データ/OODでは画面理解課題を解決できていない**。既存36.1%は別プロトコルの参照値で、A8は同じ凍結評価で失敗と再学習結果を記録したもの。**単純な文字列一致でもなく、過剰なYES予測でもないルール+encoderハイブリッド/追加データ・損失設計が必要**。モデルを採用せず、失敗を保持する。
- 失敗例・限界: `FAILURE_CASES.json`（screen_grounding）、OOD未見ジャンルでの誤判定、HUD/OCR欠落、デコイ画面の意味的もっともらしさ。A8の合成画面テキストは実OCR誤認識ノイズや画像入力（Gemma 270Mはvisionなし）を含んでいない。
- 次: 実OCR/HUDログ（権利・PII確認後）、画面差分・時間経過（数秒前の反応か）、二重反応検出、API画像送信必要性（T10/CPD）を統合したhard decoy評価。Gemma/Qwen visionは本A8では未使用。
