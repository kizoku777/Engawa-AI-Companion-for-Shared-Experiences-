# DYNAMIC_BATCH_POLICY_REPORT — 動的発言数・API呼び出し・GPUポリシー（Stage A7.1）

- 目的: ユーザー質問・重要画面変化を犠牲にせず、API呼び出し回数・トークン・推定費用を削減する動的ポリシーを、実DeepSeek生成の分布に基づいて設計・**シミュレーション**した。**直接API実請求・実時間・実品質の検証ではない**（paid API 0/$0、T3/OpenCode wall timeはAPI速度ではない）。
- 100シーンの状況分布: user=52 / important=14 / calm=31 / quiet=3（合計100）。
- シミュレーション: N=2000ターン、seed固定、同一ターン列と同一の呼び出し結果列を全ポリシーに適用（ブートストラップは実測行から）。失敗時は最大1再試行（失敗コストも計上）。

## 1. ポリシー定義
| 状況 | 発言数/呼び出し | 動作 |
|---|---|---|
| ユーザー発言 | 即時1〜2、最優先 | 先読みバッファを破棄して即時呼び出し。ユーザー向け余剰は保守的に破棄（別variantでは最大3保持） |
| 重要画面変化 | 即時1〜2 | 古い先読みを破棄して呼び出し。余剰は新シーン用に最大3キュー |
| 落ち着いた雑談 | 2〜4をバッチ | キューがあれば消費、無ければ呼び出して余剰をキュー（最大3） |
| 静かな場面（変化なし・ユーザーなし） | 0 | 端末ゲートでAPI呼び出しを抑制（バッファは破棄） |
- 呼び出しモデル: 実測行のstrict/非strictをブートストラップ。費用は公式価格スナップショット（入力全量cache miss、reasoningを出力に加算）の保守的仮定で算出。**実請求額ではない**。
- `dynamic_batch` はユーザーターンの余剰を破棄（話し過ぎ・ユーザー発話中の割込みリスクを避ける保守版）、`dynamic_batch_keep_user_extras` はユーザー余剰を最大3保持する積極版。

## 2. シミュレーション結果（抜粋: A/D/H/Q/R）
| method | policy | calls | calls/turn | tokens | tokens/turn | cost off-peak USD(推定) | displayed lines | 即時応答率 | 破棄行率 |
|---|---|---|---|---|---|---|---|---|---|
| A | always_call | 2000 | 1.0 | 3597015 | 1798.5 | 0.926075 | 1793 | 89.9% | 0.0% |
| A | dynamic_batch | 1669 | 0.8345 | 3010454 | 1505.2 | 0.776127 | 1759 | 89.0% | 67.7% |
| A | dynamic_batch_keep_user_extras | 1386 | 0.693 | 2492759 | 1246.4 | 0.644286 | 1790 | 89.6% | 60.5% |
| D | always_call | 2000 | 1.0 | 3568458 | 1784.2 | 0.88366 | 1871 | 92.8% | 0.0% |
| D | dynamic_batch | 1661 | 0.8305 | 2961473 | 1480.7 | 0.733001 | 1837 | 93.6% | 68.8% |
| D | dynamic_batch_keep_user_extras | 1358 | 0.679 | 2409799 | 1204.9 | 0.593899 | 1856 | 93.9% | 61.5% |
| H | always_call | 2000 | 1.0 | 3280569 | 1640.3 | 0.865044 | 1757 | 87.4% | 0.0% |
| H | dynamic_batch | 1716 | 0.858 | 2809932 | 1405.0 | 0.74263 | 1731 | 88.1% | 55.5% |
| H | dynamic_batch_keep_user_extras | 1455 | 0.7275 | 2381132 | 1190.6 | 0.628889 | 1762 | 87.6% | 46.5% |
| Q | always_call | 2000 | 1.0 | 2846758 | 1423.4 | 0.752757 | 1729 | 86.6% | 0.0% |
| Q | dynamic_batch | 1689 | 0.8445 | 2415721 | 1207.9 | 0.640419 | 1704 | 86.8% | 66.5% |
| Q | dynamic_batch_keep_user_extras | 1388 | 0.694 | 1977560 | 988.8 | 0.525539 | 1752 | 87.0% | 58.4% |
| R | always_call | 2000 | 1.0 | 2815386 | 1407.7 | 0.744909 | 1802 | 90.7% | 0.0% |
| R | dynamic_batch | 1729 | 0.8645 | 2431860 | 1215.9 | 0.643576 | 1762 | 89.2% | 48.5% |
| R | dynamic_batch_keep_user_extras | 1515 | 0.7575 | 2139207 | 1069.6 | 0.56613 | 1784 | 90.1% | 40.8% |

## 3. always_call比の削減率
| method | policy | call削減 | token削減 | 推定cost削減 | 即時応答率(always) | 即時応答率(dynamic) |
|---|---|---|---|---|---|---|
| D | dynamic_batch | 16.95% | 17.01% | 17.05% | 92.8% | 93.6% |
| D | dynamic_batch_keep_user_extras | 32.1% | 32.47% | 32.79% | 92.8% | 93.9% |
| H | dynamic_batch | 14.2% | 14.35% | 14.15% | 87.4% | 88.1% |
| H | dynamic_batch_keep_user_extras | 27.25% | 27.42% | 27.3% | 87.4% | 87.6% |
| Q | dynamic_batch | 15.55% | 15.14% | 14.92% | 86.6% | 86.8% |
| Q | dynamic_batch_keep_user_extras | 30.6% | 30.53% | 30.18% | 86.6% | 87.0% |
| R | dynamic_batch | 13.55% | 13.62% | 13.6% | 90.7% | 89.2% |
| R | dynamic_batch_keep_user_extras | 24.25% | 24.02% | 24.0% | 90.7% | 90.1% |

- 静的ゲートだけ（quiet抑制）は empirical quiet=3% のため小さい。バッチ/キュー併用で**呼び出し・トークン・推定費用を約15〜35%削減**（ユーザー余剰を保持する積極版ほど大きいが、割込み・発話過多のリスクと引き換え）。
- **プロンプト切替（H→Q）の推定**: 入力トークン削減 **12.21%**、総トークン削減 **11.63%**、推定費用削減 **10.9%**、strict率差 **-0.03**。これは実測行の平均だが、OpenCode Goのusageはマルチステップ/キャッシュで分散が大きく（`INPUT_TOKEN_OPTIMIZATION.md`）、直接APIでの再検証が必要。

### プロンプト/実測コスト（補助）
| method | rows | strict率 | input平均 | 総tokens平均 | 1回推定cost off-peak USD | 有効100行あたりtokens |
|---|---|---|---|---|---|---|
| A | 100 | 69.0% | 1364.1 | 1817.5 | 0.00047665 | 72123.0 |
| D | 100 | 74.0% | 1344.8 | 1722.7 | 0.00042844 | 61524.3 |
| H | 100 | 66.0% | 1251.9 | 1671.9 | 0.00043978 | 100115.0 |
| Q | 100 | 63.0% | 1099.1 | 1477.4 | 0.00039183 | 67459.4 |
| R | 100 | 69.0% | 1112.4 | 1464.2 | 0.00037792 | 96326.3 |

## 4. 静かなターン比率の感度
| 仮定するquiet比率 | 呼び出し削減率（ゲートのみ） | 備考 |
|---|---|---|
| 0.1 | 10.0 | hypothetical quiet-turn fraction; empirical 100-scene fraction is 0.0300 |
| 0.2 | 20.0 | hypothetical quiet-turn fraction; empirical 100-scene fraction is 0.0300 |
| 0.4 | 40.0 | hypothetical quiet-turn fraction; empirical 100-scene fraction is 0.0300 |
| 0.6 | 60.0 | hypothetical quiet-turn fraction; empirical 100-scene fraction is 0.0300 |

## 5. GPUポリシー
- オンラインGPU呼び出し: **0**。理由: All runtime gates (user priority, quiet suppression, important-change check, batch/queue decisions) are deterministic rules on observable features. No online cloud GPU call is permitted.
- A7 T4の弱ラベルR14 Dynamic Batch: A7 T4 weak-label R14 4-class: rule 68.4% vs mlp_h64 65.5% (fallback 68.9%, coverage 45.6%); learned head did not improve over rule on this task.
- 端末候補: rule-first; optional mlp_h64 (29.82KB) only if a future registered experiment shows benefit on real labels and device latency budget; not deployed.
- 将来のGPU実験: Must be registered as unique PENDING in stage_a7_1/EXPERIMENT_REGISTRY.json before scout/worker may allocate GPU; COMPLETED experiments cannot be auto-reclaimed.

## 6. 推奨と限界
- 既定: 決定論的ルールゲート（ユーザー/重要イベント保護）+ バッチ/キュー。プロンプトはQ（compact）を費用優先候補、品質優先はD/Hを候補とし、**人間評価なしに最終決定しない**。
- ユーザー余剰保持は積極variantとして別プロンプト/キャンセルテストの後でのみ採用。
- 限界: 実測分布に基づくシミュレーション。モデルが「1〜2発言」指示に従う前提をコスト削減に置かない。表示タイミング内の失効は `conversation_recovery.json`、直接APIの実測は別途承認後（UNVERIFIED）。
- 成果物: `stage_a7_1/results/dynamic_batch_policy.json`, `stage_a7_1/scripts/eval_dynamic_batch_policy.py`

