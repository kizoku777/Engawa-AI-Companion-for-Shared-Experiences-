# 小型判断モデルの研究・蒸留レポート（DISTILLATION_REPORT.md）

- 主指標: 手書き独立OOD 200場面（`test_ood`、`author_gold`）。補助指標として `test_id` / `test_ood_extra`（弱テンプレートラベル）、`dev` を使用。
- 生数値: [`MODEL_COMPARISON.csv`](MODEL_COMPARISON.csv)、`results/all_eval_metrics.json`、`results/training_summary.json`、各モデルの `models/.../meta.json`。
- 最終推奨と判断は本文末尾。**既存ルールを上回らない場合は無理に蒸留モデルを採用しない**方針。

## 1. 方式と特徴量（Android取得可能のみ）

入力は [`scripts/features.py`](scripts/features.py) の151次元dense特徴＋hashed char n-gram。ラベル・教師専用情報・シナリオID・分割IDは入力に使わない。

- **dense 151次元**: mood valence/arousal/energy/sleepiness、OCC intensity/secondary intensity、afterglow、confidence、silence、repeat、turn、persona expressiveness、familiarity、shared-history valence、note有無、previous turns有無、発話有無、calm/lively personaフラグ、contested/topic_changed/user_distress/duplicate/humorフラグ、activity one-hot(10)、OCC dominant one-hot(18)、prev_preset one-hot(18)、日本語キュー36種×（キャラ発話/ユーザー発話）の有無。
- **hashed char n-gram**: NFKC・小文字化・空白除去した日本語文字1–3gramをFNV-1a 32bitでハッシュ、`log1p(count)*0.35`。PythonとJavaで同一実装（`scripts/generate_java_constants.py` でキーワード表を自動生成し、`verify_java_parity.py` で一致検証）。
- 出力ヘッド: preset(18), emotion(17), target(7), mode(3), continuity(8), intensity(回帰), abstain(二値)。gestureはpreset→既存motion対応から一意に導出。

## 2. 学習データとregime

- 生成コーパス: train 4,200 / dev 707 / test_id 707 / test_ood_extra 211 / 手書きgold 200（合計6,025）。
- 教師コンセンサス: pilot 420（Qwen2.5-7B + Swallow-8B）からtrain 300、追加expanded 300（Qwen2.5-7B）を合わせ、trainの教師ラベル約600行。教師ラベルはtrain行のみ学習に使用し、dev/test/goldの教師出力は評価・教師品質分析用に隔離。
- 弱テンプレートラベル: 残りのtrain約3,600行に付与（`weak_template`）。
- 主regime `teacher_mix`: 教師ラベル行は教師コンセンサス（preset/emotion/target/continuity/intensity）、弱ラベル行はテンプレート理想プリセット等を使用。損失重みは教師行3.0、弱ラベル行0.5（`--teacher-weight 3.0 --weak-weight 0.5`）。abstainラベルはシナリオ仕様の`abstain_expected`（弱/著者ラベル由来）を全行に使用。
- 比較regime `weak_all`: 全train行を弱テンプレートラベルで学習（教師ラベル不使用）。蒸留の効果測定用。
- `mode`ラベル: 教師のraw `speech_mode`は発話案がある場面でも`face_only`を選ぶ傾向があったため、実行時契約（`character_utterance`非空→`speak`、空→シナリオのface_only/observe）をラベルに採用。教師のraw modeは教師品質レポートに別途保存。
- 損失: preset CE(重み2.0) + emotion CE(0.7) + target CE(0.5) + mode CE(0.6) + continuity CE(0.6) + intensity MSE(1.0) + abstain BCE(0.4)、AdamW lr 1.2e-3（MLP）/1.5e-3（GRU）/6e-5（BERT base）、weight decay、seed 20261222、GPUはT4 16GB。

## 3. 容量とアーキテクチャ

| 方式 | 容量タグ | 構成（目安） | 保存形式 | 備考 |
|---|---|---|---|---|
| B GBDT | 100kb / 1mb | HistGradientBoosting + char TF-IDF + dense。設定を変えて比較 | pickle | 実バイト数は設定とモデルで変動（meta実測）。Android移植は別途tree exportが必要 |
| C MLP | 100kb / 1mb / 5mb / 10mb | hashed dim × hidden: 1792×48 / 8192×96 / 16384×256 / 32768×288、1隠れ層ReLU、多頭 | EPM1 int8 `model.bin` + `runtime.txt` + `meta.json`（約100KB/0.8MB/4.3MB/9.8MB） | Android独立ランタイム実装済み・JVMパリティ検証対象 |
| D GRU | 100kb / 1mb / 5mb / 10mb | EmbeddingBag(N=2048/12288/32768/65536, E=24/64/128/144) + GRU(H=48/64/128/128) + 多頭。最大4ターン（recent_turns + current） | int8 `model_int8.npz` + `meta.json` | 実行時は先読み履歴を含む時系列入力。Android実装は未移植（必要なら選択後に移植） |
| E 小型日本語エンコーダー | int8約4.4MB / fp16約9.4MB | `bluolightning/bert-tiny-japanese-char`（4層, 256hidden, char vocab 6,144, Apache-2.0）＋dense特徴→192 MLP→多頭。max_length 128 | `model_int8.npz`, `model_fp16.pt`, `meta.json` | TFLite/ONNX化は未実施。Android実装は未移植 |
| F ルール＋小型モデル | Cの各容量 | 安全条件は既存ルールへfallback、非ガードはCの出力。devで閾値チューニング（goldは未使用） | Cのモデル＋ルール | Androidでは既存`PsdEmotionExpressionAdapter`＋本ランタイムの組合せを想定 |
| A 既存ルール | 約18KB | Antigravity `SpeechGestureConsistencyGuard` + `TemporalExpressionController` + OCC/Mood/Memory/Persona | Java/Python | 学習なし、比較基準 |
| G 教師 | 7B/8B級（オフライン） | Pilot品質で選んだQwen2.5-7BまたはSwallow-8B | モデル重みは非同梱 | 独立評価の参照。端末非搭載 |

## 4. 評価指標

- 表情適合率（予測presetがacceptableに含まれる）、理想nuance率、明確破綻率（forbiddenに該当）、しぐさ適合率（motionがacceptableに含まれる）
- 内部感情一致率、感情強度MAE、感情対象誤認率（対象がnone以外での不一致）
- mode一致率、silence判断一致率、不必要反応率（静寂・見守り場面でspeak/強いプリセット）、重要反応見逃し率（反応が必要な場面でobserve/受動neutral）
- 重複反応エラー率（duplicate_evidenceでsuppress・前回preset維持・非speakでない）
- continuity一致率、非デフォルトcontinuity一致率
- 表現多様性（presetエントロピーbits、ユニーク数、top1 share）、表出preset率、受動preset率（neutral-only戦略の失敗確認）
- 記憶・人格pair感度（goldの5 persona pairs + 5 memory pairs、計10 pairsの両方理想一致率・異なる理想選択率）
- レイテンシ p50/p95/p99（モデルにより計測環境が異なる: MLPはPython numpy参照実装、GRU/BERTはColab GPU、F/Aはルール/ホストJVM別途）、モデル容量、追加API呼び出し
- 評価種別を `automated_reference_labels` / `teacher_judgement_vs_author_labels` / （未実施）human / （未実施）real_device としてCSVに明記

## 5. 結果（手書き独立OOD `test_ood` n=200、著者参照ラベル）

### 5.1 主要方式の比較（最終）

| method | fit% | ideal% | contra% | targetMis% | continuity% | unnec% | missed% | pair ideal/sens% | diversity bits | exp% | artifact KB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A_rules_existing | 83.5 | 67.0 | 3.0 | 50.0 | 97.0 | 0.0 | 12.04 | 60 / 50 | 3.444 | 64.5 | 18.0 |
| neutral_only | 9.5 | 0.5 | 0.0 | 100.0 | 92.5 | 0.0 | 99.48 | 0 / 0 | 0.0 | 0.0 | 0.1 |
| B_gbdt_1mb_teacher_mix | 87.5 | 65.5 | 0.0 | 41.15 | 92.0 | 0.0 | 15.18 | 50 / 40 | 2.976 | 58.0 | 12988.28 |
| B_gbdt_1mb_weak_all | 28.5 | 12.0 | 8.0 | 39.58 | 96.0 | 21.05 | 17.8 | 0 / 0 | 3.272 | 70.0 | 5282.25 |
| **C_mlp_100kb_weak_all** | **96.0** | **83.0** | 0.5 | **26.04** | 92.5 | 5.26 | **4.71** | 50 / 40 | 3.241 | 67.0 | **104.51** |
| C_mlp_100kb_teacher_mix | 90.0 | 65.0 | 0.5 | 47.92 | 90.0 | 5.26 | 21.99 | 40 / 30 | 3.009 | 50.5 | 104.51 |
| C_mlp_1mb_weak_all | 93.5 | 80.5 | 1.5 | 27.08 | 92.0 | 0.0 | 5.76 | 70 / 60 | 3.300 | 67.0 | 798.54 |
| C_mlp_5mb_weak_all | 94.0 | 81.5 | 1.5 | 28.12 | 92.0 | 0.0 | 5.76 | 50 / 40 | 3.286 | 66.5 | 4159.98 |
| C_mlp_10mb_weak_all | 94.0 | 80.5 | 1.5 | 28.65 | 92.5 | 0.0 | 5.76 | 50 / 40 | 3.278 | 66.5 | 9286.67 |
| D_gru_100kb_teacher_mix | 81.5 | 55.0 | 1.0 | 50.52 | 84.0 | 31.58 | 23.56 | 30 / 20 | 2.660 | 48.0 | 94.88 |
| D_gru_10mb_teacher_mix | 72.0 | 47.0 | 1.0 | 53.12 | 88.0 | 5.26 | 33.51 | 30 / 20 | 2.210 | 37.0 | 9101.87 |
| E_bert_tiny_ja_teacher_mix | 86.0 | 59.5 | 0.5 | 53.65 | 92.5 | 5.26 | 14.66 | 10 / 0 | 2.357 | 61.0 | 4525.71（int8） |
| **F_hybrid_100kb_weak_all** | **96.0** | 81.0 | **0.0** | 33.33 | 93.0 | **0.0** | 8.38 | **60 / 50** | 3.175 | 62.5 | **122.51** |
| F_hybrid_100kb_teacher_mix | 89.5 | 66.5 | 1.0 | 48.96 | 94.5 | 0.0 | 17.28 | 50 / 40 | 3.401 | 53.5 | 122.51 |
| G_teacher_swallow-8b | 85.0 | 48.5 | 2.5 | 60.42 | 70.0 | 52.63 | 33.51 | 10 / 0 | 2.553 | 37.0 | 7–8B（端末外） |
| G_teacher_qwen2.5-7b-instruct | 75.0 | 39.0 | 1.0 | 56.77 | 54.0 | 0.0 | 35.6 | 0 / 0 | 2.881 | 39.0 | 7.62B（端末外） |

- 付随指標: F_hybrid_100kb_weak_allはemotion accuracy 63.5%、intensity MAE 0.0935、abstain recall 100%、false abstain 6.09%、unique presets 16、top1 share 29.5%、表出62.5%、Python参照実装latency p50 0.527ms / p99 0.684ms。C_mlp_100kb_weak_allはemotion 53.0%、MAE 0.1212、abstain recall 66.67%、p50 0.507ms / p99 0.664ms、unique 15、top1 22.5%。
- **容量効果**: MLPは100KB（96.0/83.0）が1MB/5MB/10MB（93.5–94.0/80.5–81.5）を上回る。容量増は改善せず、テンプレート過適合と不安定化（1MB/5MB/10MBのcontradiction 1.5%）が増える。4,200 train行・効率と端末制約から**100KBが最良**。1MBはpair sensitivity 60%と最高だが全体fit/破綻は100KBより悪い。
- **教師蒸留の効果なし**: `teacher_mix`（教師コンセンサス混在）はMLP全容量で`weak_all`を大きく下回る（例: 100KB 90.0/65.0 vs 96.0/83.0）。Fでも89.5/66.5 vs 96.0/81.0。教師ラベルが弱テンプレートと衝突し、教師の保守的・独自語彙判断が混入したため。GBDTのみteacher_mixがweak_allより良い（1MB 87.5 vs 28.5）が、MLP 100KB weak_allには遠く及ばない。**教師ラベルをそのまま蒸留に使うべきでない**。
- **GRU/BERT/GBDT**: GRUは100KBが最良（81.5/55.0）で容量増は悪化、学習時間・実装コスト対効果も低い。BERT tiny-ja（int8 4.42MB、fp16 9.42MB）は86.0/59.5、pair sensitivity 0%、abstain false 57.87%と弱く、TFLite化コストも考慮すると不採用。GBDTはteacher_mix 1MBが87.5/65.5だが実バイト12.99MBと大きく100KB目標未達、weak_allは28.5/12.0と崩壊。**A/C/Fが有力で、B/D/Eは不採用**。

### 5.2 テンプレート分布内（補助）との差

`test_id` 707（弱ラベル）と `test_ood_extra` 211（未見family・弱ラベル）では:
- C_mlp_100kb_weak_all: test_id fit 85.7%、ideal 58.1%、contra 0.6%、unnec 3.9%、missed 2.4%。test_ood_extra fit 84.8%、ideal 54.0%、contra 0.5%、unnec 0.0%、missed 1.9%。
- A_rules_existing: test_id 66.2%、44.5%理想、contra 10.9%。test_ood_extra 66.3%、44.5%理想、contra 10.4%。
- F_hybrid_100kb_weak_all: test_id 82.9%、ideal 46.2%、**contra 5.9%**、unnec 31.2%、missed 11.6%。test_ood_extra 82.5%、ideal 41.7%、contra 5.7%、unnec 40.0%。
  - Fはgoldでは安全側改善が大きいが、弱テンプレート分割ではルールfallbackの`afterglow:`/`silent:`/`study_reading_quiet`条件がモデルの繊細な表現を上書きし、かえって悪化する。**Fは安全性重視の候補であり、全分割でCを一貫して上回るとは言えない**。この乖離をAntigravity統合時のA/Bで必ず検証する（[`ANTIGRAVITY_INTEGRATION_HANDOFF.md`](ANTIGRAVITY_INTEGRATION_HANDOFF.md)）。
- dev 707: C_mlp_100kb_weak_all 97.9% fit /97.5 ideal /0 contra。ただしdevは弱ラベル分布内で、goldの独立評価とは別物。

### 5.3 学習・GPU実測

- 学習はColab T4 16GBで実行。`train_mlp_gbdt_colab.py`（MLP 8モデル + GBDT 4モデル）、`train_gru_colab.py`（GRU 4容量）、`train_bert_colab.py`（BERT tiny、8 epoch、lr1e-4）。学習開始01:00:36〜終了01:08:50 JSTの**約8.2分**、追加CUは約0.23 CU（[`CU_USAGE.md`](CU_USAGE.md)）。
- 学習サンプル: 4,200 train（うち教師ラベル約600 = Pilot train 300の2教師コンセンサス + expanded300のQwen silver、残り弱テンプレートラベル）。学習はMLP/GRU/BERTがGPU（T4）、GBDTはCPUアルゴリズム。
- モデル成果物: `models/weak_all/mlp_100kb`（採用候補、`model.bin`+`runtime.txt`+`meta.json`）、`models/weak_all/mlp_1mb`、`models/teacher_mix/{mlp_100kb,bert_tiny_ja,gru_100kb}`等の代表成果物と全設定の`predictions.jsonl`/`meta.json`を保存。非採用の大容量重みは再現スクリプトで再生成可能なためGitには保存せず、meta/predictionsは全設定分を保持（`MODEL_COMPARISON.csv`の全数値を再計算可能）。

## 6. 蒸留の可否（結論）

- **教師→小型モデルの蒸留は今回の形では採用しない**。教師コンセンサスを混ぜた`teacher_mix`は`weak_all`より大幅に低く、教師自身もgold参照ラベルに対して理想preset・pair感度・重複抑制・非言語判断で弱い（[`TEACHER_QUALITY_REPORT.md`](TEACHER_QUALITY_REPORT.md)）。「教師の出力を正解として蒸留する」方針は、本研究の厳しいPSD制約・安全設計・参照ラベルに対して逆効果だった。
- **小型モデル自体は既存ルールを上回る**。弱ラベルで学習した`C_mlp_100kb_weak_all`はMethod A比でpreset fit 83.5→96.0%、ideal 67.0→83.0%、target misid 50.0→26.04%、破綻3.0→0.5%、見逃し12.04→4.71%と改善し、104.51KB・追加API0・JVMホストp50 0.36ms（後述）で端末内実行可能。ただしcontinuity 97.0→92.5%、pair sensitivity 50→40%、diversity 3.44→3.24、unnecessary 0→5.26%とルールが上回る面もある。
- **推奨候補**:
  1. **安全性・非言語・pair重視の第一候補: Method F `weak_all` 100KB MLP + 既存ルール安全層**（122.51KB）。goldでfit 96.0%、ideal 81.0%、破綻0.0%、unnecessary 0.0%、abstain recall 100%、pair ideal 60%/sensitivity 50%。ただしテンプレート分割でのルール上書き劣化を実機A/Bで検証する条件付き。
  2. **表現の豊かさ・見逃し抑制を優先する代替: Method C `weak_all` 100KB MLP単体**（104.51KB）。gold fit 96.0%、ideal 83.0%、missed 4.71%。ただしunnecessary 5.26%、破綻0.5%が残るため、`duplicateEvidence`/低確信/静寂モードの決定論的ガードは必ず併用する。
  3. **大容量1MB/5MB/10MB、GRU、GBDT、BERT-tiny-jaは本研究の範囲では採用しない**（精度・サイズ・実装コストで劣る）。1MBはpair sensitivity 60%と高いため、将来メモリ余裕がある端末向けの比較候補にはなるが、fit/破綻/サイズで100KBに劣る。
- **重要な留保**: 本研究のgold参照ラベルは著者がテンプレート設計と整合する形で作成しており、weak_allの高スコアは「参照設計への整合」を強く反映する。実ユーザーの自然発話・実機・人間主観評価では順位が変わり得る。導入判断はAntigravityによるblind human review（`data/human_review_queue.json`）と実機評価を経て行うこと。
