# Stage A7 — DeepSeek-First Real-Time Companion Research

- 方針: `../DEEPSEEK_FIRST_RESEARCH_POLICY.md`（本番会話モデルはDeepSeek。T3/OpenCode Go `opencode-go/deepseek-v4.1-flash` を会話生成研究に使用。GPUは軽量判断・制御モデルへ。直接有料APIは別途承認まで0回。）
- 生成経路: `scripts/generate_deepseek.py` が **clean temp workspace + tools deny + dedicated agent + fresh session** でOpenCode Go DeepSeekを呼び出す。入力は `scenarios_a7.jsonl` の観測情報のみ（未来イベントなし）。
- シーン: `scripts/scenarios_a7.py` が100シーン（single/duo、9+ジャンル、ユーザー割込み、静かな場面）を決定的に生成。
- 方式: `scripts/prompts_a7.py` の A〜H（A既存スタイル / B短文 / C人格関係 / D画面イベント / E掛け合い・ユーモア / F共有記憶 / G動的複数発話 / H最適組合せ）。出力は `{"lines":[{"speaker":"A|B","text":"..."}]}` の厳格JSON。
- 評価: `scripts/evaluate_a7.py`（strict parse、意味的完結、画面接地、ユーザー応答、反復、ルールスコア、line数、投入トークン、T3/OpenCode wall time）。**ルール評価は人間評価ではなく、T3 wall timeは直接DeepSeek API速度ではない。**
- 成果物: `data/`（生成本文・メタ）、`results/`（`a7_metrics.json`, `MODEL_COMPARISON.csv`, `FAILURE_CASES.json`, `SAMPLE_DIALOGUES.md`）、必須レポート群（本ディレクトリ直下）。
- 実行例:
  - `python -X utf8 scripts/scenarios_a7.py`
  - `python -X utf8 scripts/generate_deepseek.py --limit 12 --methods A,B,C,D,E,F,G,H --workers 6 --timeout 75 --out data/deepseek_pilot12.jsonl --meta data/deepseek_pilot12_meta.json`
  - `python -X utf8 scripts/evaluate_a7.py --raw data/deepseek_pilot12.jsonl`
- 制約: OpenCode Go出力は研究成果のみ。学習データ利用は規約確認まで保留。直接API課金・追加CU購入なし。A6データは権利確認まで保留。
