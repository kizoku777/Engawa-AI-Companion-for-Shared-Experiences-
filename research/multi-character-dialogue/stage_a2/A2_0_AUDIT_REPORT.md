# A2-0 Stage A 独立監査レポート

- 対象: Stage A `research/multi-character-dialogue` (`7af0417af0a36014837e0b8879abf4941d20d0b1`)
- 監査スクリプト: `stage_a2/scripts/a2_audit_stage_a.py`
- 生データ: `stage_a2/results/stage_a_audit.json`
- 実施日: 2026-12-22 JST
- 注意: Stage A 成果物は変更していない。以下は A2 での修正方針と再評価方針である。

## 1. 監査結果サマリ

| 項目 | Stage A 状態 | 監査結果 | 重大度 | A2 での対応 |
|---|---|---|---:|---|
| データ分割・グループ漏洩 | train 1337 / dev 509 / test 554、group=topic\|pair、overlap 0、全16scenario全split、future_leaks 0、deleted_memory_leaks 0 | 数値上は漏洩なし | 低 | A2 でも context_id グループ分割・未来遮断・削除済みID混入0を再検証。 |
| authored oracle 過剰適合 | ラベルが42特徴量の決定式 | **重大**。scenario のみの多数決でも test 正解率 **0.796**。高精度は oracle 模倣能力を測っており、実会話能力ではない。 | 高 | A2-2 で教師LMの実日本語会話生成へ移行。A2-3 は本文のみを入力とする。A2-6 は教師由来の実テキスト/制御データで再蒸留。 |
| 特徴量→ラベルの循環 | 学生入力特徴量と oracle ラベルが同一生成式 | **重大**。特徴量から正解が直接計算可能な構造。 | 高 | A2 の品質モデルは本文（文字列）・文埋め込み・Cross-encoder のみ。ラベルは teacher 生成条件/独立Judgeで、同一特徴量から作らない。 |
| McNemar 方向・件数 | `model_metrics.json` に `rule_only_correct`/`mlp_only_correct` が**入れ替わって保存**されていた | **修正**。turn_control: MLPのみ正解 **162**、ruleのみ正解 **19**（差143）。lookahead_replanning: MLPのみ **192**、ruleのみ **11**（差181）。p値は対称検定のため不変（turn `1.79e-29`, replan `7.57e-44`）。 | 中 | A2 レポートでは正しい向きで表記。Stage A JSON はベースライン保存のため書き換えず、`stage_a_audit.json` に訂正を記録。 |
| 既存ルール近似と実装の差 | Stage A の rule は5クラス・10特徴量の Python heuristic | **重大**。実際の Engawa `SpontaneousSpeechGate` は22特徴量・3クラス・蒸留MLP＋決定論的ガード（`research/spontaneous-speech-gate/weights.json`）。Stage A の数値は実 Engawa ベースライン性能ではない。 | 高 | A2 の比較表で「Stage A 簡易ルール」と「実 SpontaneousSpeechGate」を別物として明記。実装への誤用を禁止。 |
| 容量削減率と速度の混同 | ONNX 12〜22KB、INT8 2.15x/1.79x はサイズ・圧縮率。レイテンシ未計測 | **注意**。サイズ≠実機速度。監査でローカルCPUマイクロベンチ追加: FP32 0.1009ms / INT8 0.2705ms（64バッチ、デスクトップCPUのみ、Android実測ではない）。 | 中 | A2-8 はローカルCPU計測と Android未計測を分離。ONNX変換成功を実機成功と扱わない。 |
| 模擬実況の定型文依存 | `simulate_stage_a.LINES` は 33 テンプレート（平均11.3文字）のみ | **重大**。自然言語生成の証拠にならない。 | 高 | A2-5 で教師LMによる実画面/イベント駆動の日本語生成へ移行し、旧テンプレートは比較対象/ベースラインに限定。 |
| 人間評価・独立評価 | 人間GT 0、LLM Judge 0、fake SSE シミュレーションのみ | 未検証 | 高 | A2 で独立Judge（Qwen2.5-14B）と人間評価用未記入シートを作成。人間評価済みとは主張しない。 |

## 2. 再評価の実施方針（A2 で実際に適用）

1. **データ**: Qwen3-8B (Apache-2.0) による実日本語対話生成。good条件（balanced/creative）と意図的bad条件（不自然・冗長・鸚鵡返し・機械的交互・面白くない等）を含み、parse失敗は失敗分析へ隔離。
2. **リーク防止**: `context_id` 単位の hash グループ分割（80/10/10）。全variantを同一splitに固定。test は最終評価まで封印。`train/dev/test` グループ重複0を自動検査。
3. **重複除去**: 正規化テキストの exact hash と MinHash LSH 近似重複（同条件内）を除去。bad/good 間の近似重複は別途カウント。
4. **品質モデル**: surface text rules / TF-IDF linear / engineered features / ruri・e5 embeddings / small transformer fine-tune / Cross-encoder / pairwise RankNet / teacher judge distillation。ラベルは生成条件（good/bad）と独立Judgeスコアのみで、入力は本文（＋文脈テキスト）に限定。
5. **統計**: dev で閾値・モデル選択、sealed test は最終1回のみ。McNemar は n01/n10 の向きを明示して正しく計算。ブートストラップCIも併記。
6. **実況**: 自作レンダリングゲーム（6ジャンル）＋HUD OCR近似/理想イベントを分離。5方式（sequential/fixed batch/screen-aware batch/lookahead/lookahead+distilled replan）を比較し、加速仮想シミュレーションと実時間30分試験を区別。
7. **Android**: ONNX変換/サイズ/ローカルCPU時間を Android実機性能と混同しない。debug限定・既定OFFのまま、実機未計測を明記。

## 3. 制約・残課題
- Stage A `model_metrics.json` の McNemar ラベル入れ替えはベースライン保存のため未修正。参照時は本レポートの訂正値を使うこと。
- ローカルCPUマイクロベンチは Windows デスクトップ CPU の結果であり、Android 端末・実アプリの性能ではない。
- 監査はコード/成果物の再計算・再実行に基づくが、Stage A の全GPU実験を再実行したものではない（成果物の整合性検証）。独立した第三者監査は Antigravity Neon 引継ぎ対象。
