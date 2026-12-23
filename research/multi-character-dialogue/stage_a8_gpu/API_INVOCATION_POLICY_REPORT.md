# API_INVOCATION_POLICY_REPORT — Stage A8-GPU Phase G6

- 目的: 既存の固定4発言・動的バッチ・共有MLPの比較に対し、DeBERTa-tiny encoderの20ヘッド予測（T10 API必要・T11推奨発言数・T04ユーザー直接質問等）でAPI呼び出しと発言数を制御する方式を、実測予測・A7.2実測token回帰・公式価格ベースで評価（**シミュレーション**）。
- 入力: `results/encoder_predictions.json`（50 eval状態×20タスク=1000予測、うちT10/T04/T11等を使用）。対象はA8凍結evalの50状態。true T04=YESの状態を「明示的ユーザー質問」とし、T10ゲートがAPIを呼ぶかでカバレッジを算出。**カバレッジはAPI呼び出しの有無であり、実際のDeepSeek応答品質は未検証**。
- Tokenモデル: Stage A7.2実測回帰 `tokens = 1368.6 + 137.5 × lines`（n_fit=n/a、A7実測920行由来）。T11予測batchを0-8にclamp。
- ベースライン: 常時API呼び出し固定4発言 = calls 50/50、tokens 95930.0、call_rate 100.0%。

## 実測予測に基づくゲート（fallback閾値スイープ）
| policy | calls/50 | call_rate | call削減 | tokens | token削減 | explicit question API coverage | fallback calls |
|---|---|---|---|---|---|---|---|
| encoder_gate_plus_fallback_conf_lt_0.55 | 11 | 0.22 | 78.0% | 16567.1 | 82.7% | 25.0% | 5 |
| encoder_gate_plus_fallback_conf_lt_0.60 | 50 | 1.0 | 0.0% | 75305.0 | 21.5% | 100.0% | 44 |
| encoder_gate_plus_fallback_conf_lt_0.65 | 50 | 1.0 | 0.0% | 75305.0 | 21.5% | 100.0% | 44 |
| encoder_gate_plus_fallback_conf_lt_0.70 | 50 | 1.0 | 0.0% | 75305.0 | 21.5% | 100.0% | 44 |
| encoder_gate_plus_fallback_conf_lt_0.75 | 50 | 1.0 | 0.0% | 75305.0 | 21.5% | 100.0% | 44 |
| encoder_gate_plus_fallback_conf_lt_0.80 | 50 | 1.0 | 0.0% | 75305.0 | 21.5% | 100.0% | 44 |
| encoder_gate_plus_fallback_conf_lt_0.85 | 50 | 1.0 | 0.0% | 75305.0 | 21.5% | 100.0% | 44 |
| encoder_gate_plus_fallback_conf_lt_0.90 | 50 | 1.0 | 0.0% | 75305.0 | 21.5% | 100.0% | 44 |

- 学習ゲート単体（T10予測CALLのみ）: calls 6/50（削減 88.0%）、tokens削減 90.6%、明示質問APIカバレッジ 8.3%。
- 98%カバレッジ条件を満たす選択ポリシー: `encoder_gate_plus_fallback_conf_lt_0.60`、call削減 **0.0%**、token削減 **21.5%**、明示質問APIカバレッジ **100.0%**。
- 目標判定（シミュレーション）: calls≥50%削減=False, tokens≥30%削減=False, explicit question coverage≥98%=True。
- **失敗要因**: 現encoderのT10 API必要精度は50%（学習ログ/Part2）で、T04直接質問も76%にとどまる。信頼度が全状態で0.60未満になるため閾値fallbackは全callとなり、call削減0%・token削減はT11予測batchの効果21.5%のみ。**AP節約目標（call50%減・token30%減）は現モデルでは未達**。より精度の高いAPI判断モデル、重要イベント/ユーザー質問の高recall保証、キャッシュ/先読みを含む統合評価が必要。
- 既存方式との比較: 固定4発言は単純だが無駄呼び出しが多い。動的batch+gateは削減率を大幅に上げるが、**モデルの誤判定がそのまま応答漏れ・重要イベント見逃しになる**。本シミュレーションはカバレッジ(API呼び出し)を測るもので、応答内容・会話品質・実API遅延・実課金は未検証。
- 費用削減: A7.2のシミュレーション（30h/cache50/off-peak）でbatch4系はcost約67-69%削減、lookahead込み約55-60%、端末ゲート併用はさらに小さい。本A8のpolicy simulationは**費用だけでなく明示質問カバレッジを損なわない**ことを条件にしている。
- 推奨: T10/T04/T06を高recallに校正した上で、低信頼はAPIへフォールバック。T10のfalse negative（CALLを見逃す）とT04のrecallを重点監視。Androidではencoderの軽量版（量子化/ONNX）で実機検証する。未実施: 実ユーザー3者会話、実画面割込み、DeepSeek API実測。
