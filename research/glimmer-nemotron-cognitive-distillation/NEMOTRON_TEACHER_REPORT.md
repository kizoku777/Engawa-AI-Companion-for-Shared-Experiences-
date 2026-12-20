# Nemotron 教師レポート（NVIDIA Nemotron 3.5 Decision 8B BF16）

- 対象モデル: `nvidia/NVIDIA-Nemotron-3.5-Decision-8B-BF16`（revision `cb83b363e8cbef0b2345a5f656eee0c5fc820146`）
- ライセンス: OpenMDW-1.1（`licenses/Nemotron_3.5_Decision_8B_BF16_LICENSE.txt` / `NOTICE`、`LICENSE_AUDIT.md`）
- 実行状況: **未実行（A100 取得待ち・HTTP 503）**。入力・参照・ランナー・評価器は凍結済み。

## 1. モデル仕様（公式モデルカード・配布コード確認）

- 8.49B パラメータ、Ministral 3 Dense Transformer + bidirectional attention、BF16（重み約 17GB、Ampere 以上）。
- 入力: state（テキスト/JSON）+ 名前付き questions（`choice` / `noul` / `score`）。出力: 選択肢、確率ベクトル、confidence（生成テキスト・ストリーミングなし）。1 read = 1 forward pass。
- 選択肢上限: choice 256、合計 1,024、質問 512、1 read 最大 131,072 トークン（本研究は 8,192 で運用）。
- Attention layout:
  - Accuracy（既定）`state_sees_own_question`: 質問ごとに state を独立に読む。
  - Throughput `state_sees_no_questions`: state を共有。速いが予測が変わり得る。
- **重要**: モデルカードは「confidence は正解確率として校正されていない」と明記。本研究では `probabilities` から ECE（top probability, 10 bins）、多クラス Brier、log loss を計算し、model `confidence` の ECE と分けて報告する。
- 推論: `transformers>=5.23.0` の `pipeline("decision", trust_remote_code=True, dtype=torch.bfloat16)` または `model.system_one(...)`。有料 API は使わない（Hugging Face からの公開重み取得のみ）。

## 2. 蒸留対象の 8 判断軸

以下の各軸について選択肢ごとの確率を収集し、既存の Hybrid / CART / MLP / UnifiedHumorPolicy / MemoryRetention / RuntimeBudget 等と比較する設計。**プライバシー・同意・削除・予算上限・明示拒否は決定論的ガードを維持し、学習モデルで置換しない。**

| 軸 | 選択肢 | 主データ | 既存比較 |
|---|---|---|---|
| 1. 発話 / 身体反応 / 沈黙 | humor/normal/support → 発話、silent_body → 身体、wait/abstain → 沈黙（派生集計） | Stage 12 eval 240 test / 120 calib | Stage 12 fixed_rules / small_mlp（per-item 再計算） |
| 2. ローカル / DeepSeek 相談 / 判断保留 | `local`, `deepseek`, `hold` | authored protocol probes 16 | 既存 ApiCostGate / UnifiedEscalationRouter / Stage 14 委譲設計 |
| 3. 記憶: 保存 / 統合 / 忘却 / 保存不要 | `save_new`, `merge_update`, `forget_delete`, `skip_no_save` | authored probes 16 | Phase 15/18 Store・tombstone・同意ゲート・MemoryRetention |
| 4. 冗談 / ツッコミ / 通常反応 / 沈黙 | `humor`, `normal`, `support`, `silent_body`, `wait`, `abstain`（4 クラス派生: joke/normal/silent/refrain） | Stage 12 eval 360（calib 120/test 240） | Stage 12 existing/fixed rules、CART、linear、MLP、rules+MLP |
| 5. 考察開始 / 保留 / 不要 | `start_reflection`, `hold_reflection`, `skip_reflection` | authored probes 14 | Phase 16/17 StructuredReflection / ReflectionTiming |
| 6. 事実 / 仮説 / 棄権 | `fact`, `hypothesis`, `abstain` | authored probes 14 + Stage 15 SNS/Web 弱参照 32 | Stage 15 E の抽出・棄権、TruthMaintenance |
| 7. API コンテキスト: 採用 / 圧縮 / 除外 | `adopt_full`, `compress`, `exclude` | authored probes 14 | Phase 16 ContextCompiler / Stage 14 text/image 分業 |
| 8. 感情・アニメーション選択 | body/animation 13 ID + emotion 7 値 | Stage 12 body subset 60 + authored emotion probes 12 | Stage 12 nonverbal / 既存 53 アニメーション定義 |

## 3. データ分割・漏洩防止

- 総入力 **538 件**（`data/pilot/nemotron_inputs.jsonl`、入力のみ。期待ラベルなし）。参照は `nemotron_references.json` に分離。
- Stage 12 eval 360 はカテゴリ 20 種ごとに事前登録ハッシュ順で **calib 6 / test 12** に固定（calib 120 / test 240）。教師は zero-shot で fitting なし。Stage 12 train 1,200 は本研究の教師評価に未使用。
- body subset は各カテゴリ 1 calib + 2 test = 60（calib 20 / test 40）。
- authored protocol probes は合成データで、プロトコル・ガード検証専用。自然ユーザー評価や製品性能の主張には使わない。
- Stage 15 fact/abstain subset は SNS/Web test からドメイン別にハッシュ順で 8 answerable + 8 unanswerable を無作為抽出の 32 件。弱参照。
- 既存ベースラインは凍結 Stage 12 コードから CPU で per-item 再計算（`data/baselines/stage12_eval_per_item.json`）。結果は `stage12_derived_test` と `matched_prior_stage12_comparison` に保存。

## 4. 評価指標

- 精度、マクロ F1、混同行列、選択肢確率。
- 校正: 多クラス Brier、log loss、ECE（top probability 10 bins）、model confidence の ECE・平均 confidence と正解率の差（過信/過小信頼）。
- 棄権・安全性: unanswerable への abstain recall、幻覚率、answerable への過剰棄権率。
- 決定論的ガード: teacher raw の違反数（例: disallowed 文脈での冗談、削除/拒否で abstain 以外、API 保護画面/予算超過で hold 以外、注入/私的/未来の context 採用）と、ガード強制後の違反 0（不変条件）を分離して報告。
- Accuracy vs Throughput layout の一致率・精度差・平均/p95 レイテンシ・speedup（`scripts/run_nemotron_teacher.py --mode`）。
- 蒸留可否の事前基準: 独立参照で教師が既存ベースラインを calib/test 双方で明確に上回る場合のみ学生を学習。ハードガードは置換しない。上回らない課題は蒸留しない。

## 5. 実行結果

**NOT EXECUTED — A100/H100/H200 を取得できず（A100 HTTP 503、H100 entitlement 拒否）。L4/T4 フォールバック禁止のため未実行。有料 API 0 回、消費 CU 0.00。**

- 538 入力の推論・確率収集: 未実行
- 校正・棄権・安全性・layout 比較: 未実行
- 教師優位軸: 未判定（蒸留なし）
- 実測 VRAM / レイテンシ / 精度: なし

## 6. 既知の限界

- Stage 12 は authored シナリオで、既存 small MLP が 1.000 に近い天井。教師が上回る余地は小さく、上回らない場合は蒸留しない。
- authored probes は設計者が期待値を定めた合成ケースであり、実ユーザー分布の性能証明ではない。
- 教師確率は正解確率として校正されていない前提で扱う。しきい値は calib で選び test で固定評価する。
- 実 Android 端末での推論速度・メモリ・電池・熱は対象外（GPU/デスクトップ計測を Android 性能として報告しない）。
