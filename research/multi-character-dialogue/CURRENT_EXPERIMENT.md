# CURRENT_EXPERIMENT — Stage A7 DeepSeek-First（2026-12-23 11:24 JST）

## 方針転換
- 本番会話モデルは **DeepSeek**。会話生成研究は T3/OpenCode Go `opencode-go/deepseek-v4.1-flash` を中心に実施（`DEEPSEEK_FIRST_RESEARCH_POLICY.md`）。
- Qwenは対照・オフライン評価・軽量モデル研究に限定。GPUはM1〜M9の端末内軽量判断・制御モデルへ集中。直接DeepSeek APIは別途実費承認まで **0回/$0**。
- A6人手実況データは対象不一致（78moco→さくよう）の権利確認まで追加収集・学習・製品採用を保留。PSD感情GPU研究は凍結（Antigravity引継ぎのみ）。

## 実行中・完了
- 新workflow run **`d73bb3bd6ec7b61975017443c3a1a7b7`**（v4, Stage A7優先プロンプト更新済み, allowGpu=false, goalIds G19/G18/G1/G2/G14-G17）を開始。
- Stage A7生成基盤: `stage_a7/scripts/scenarios_a7.py`（100シーン、single/duo、観測のみ・未来なし）、`prompts_a7.py`（A〜H + 厳格JSONパーサ）、`generate_deepseek.py`（clean temp workspace、tools拒否、毎回新規セッション、入出力・tokens・wall記録）、`evaluate_a7.py`（ルール評価）、`make_human_sheet.py`、`build_reports_a7.py`。
- **パイロット実測: 12シーン×A〜H=96生成完了**（OpenCode Go実測232,427 tokens、clean isolated sessions）。
  - strict parse 58/96（60.4%）、timeout 8/96、空出力・JSON外メタ出力あり。
  - ルールスコア: D=63.42 > G=61.92 > E=57.67 > A=57.17 > B=54.75 > H=54.42 > F=50.42 > C=39.50。
  - 2人モード: D/G/Hがstrict 83.3%・both speakers 83.3%・スコア約77〜80。1人モード: A=82.0 / B=77.17。
  - 実生成サンプル: `stage_a7/results/SAMPLE_DIALOGUES.md`（固定台本なし）。
  - 失敗: 空出力、コードフェンス、メタ要約（「やったこと/残っていること」）、DSML断片、単独モードB混入。
- パイロット失敗の再試行（timeout 120s）→ **100シーン全A〜Hの拡張生成をバックグラウンド実行中**。完了後に評価・全レポートを更新する。
- 必須レポート16種は `stage_a7/` に生成済み（現時点はパイロット数値。`DEEPSEEK_EXPERIMENT_REPORT.md`, `FINAL_REPORT.md` 等）。

## 予算・GPU（実測・統合済み）
- Colab残高 **240.82 CU**（予備30以上）、rate 0.00/hr、active 0、sessionsなし。
- 累積GPU **30.25 / 80 CU**（同時利用込み保守値）、残 **49.75 CU**（所有分23.51 CU）。
- 夜間のA4-LAT-002重複実行（7回、06:09〜09:56）で6.49 CU・1,244,586 tokを浪費したため、scout/workerを停止し台帳へ計上。再発防止（完了時自動pause/plan変更）が必要。
- 計測トークン累積（A7 pilotまで）**5,965,151 / 1,000,000,000**（A4重複分含む）。有料API 0/$0、追加CU購入なし、Irodori TTSなし、mainマージなし。

## 未検証・BLOCKED
- 直接DeepSeek API latency/usage/cache/料金/Android E2E: 別途承認までBLOCKED（T3/OpenCode wall timeは直接API速度ではない）。
- 人間ブレンド評価（シート `stage_a7/data/human_blind_sheet.csv` 22項目、キー別管理）、独立Judge（Antigravity Neon）: 未実施（UNVERIFIED）。
- 実画面OCR/エミュレータ/物理Motorola edge 40、実時間10/30/60/180分試験、GPU M1〜M9新規学習: 未実施。
- OpenCode Go/DeepSeek出力の学習利用条件: `stage_a7/DEEPSEEK_TERMS_CHECK.md` の通り研究利用のみ、学習利用は契約確認まで保留。

## 次
1. 100シーン全A〜H生成の完了・再評価・レポート更新（パイロットから拡張）。
2. 失敗対策（空出力/メタ出力/コードフェンス/話者混入、agent promptのツール言及除去、`#low` variant比較）と再生成。
3. Phase5 API節約シミュレーション（実測logsから呼び出し/トークン/料金仮説）、直接API承認申請準備。
4. GPU M1〜M9軽量判断モデルの既存ベースライン比較・採用判断（所有GPU時のみ、完了即停止）。
5. Android/Antigravity引継ぎ（PSD・T3ExpressionBridge・LookaheadQueue・MultiSpeakerStreamParser維持）。
