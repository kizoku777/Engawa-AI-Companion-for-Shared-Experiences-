# Engawa PSD感情表出・会話整合性・非言語判断 GPU研究

- ブランチ: `research/gpu-emotional-expression-policy`（`origin/main` = `0c02739` から独立作成、**main未統合**）
- スコープ: PSD立ち絵（既存18プリセット・既存18モーション）に対する**入力側の感情・表情・しぐさ・非言語判断**の研究。画像生成、描画品質、Live2D/リギング、HeliumのPSDアニメーション曲線の変更は行わない。
- 製品コード・Antigravity作業領域は**変更していない**。成果物は本ディレクトリ配下の研究物・独立Android試作・再現スクリプトのみ。
- 有料API・追加課金・外部GPU購入は0。GPUはColab無料枠のT4 16GB（4bit量子化）を使用し、L4はHTTP 503で確保できなかったためT4へフォールバックした。CU使用は [`CU_USAGE.md`](CU_USAGE.md) を参照（上限30CU、実消費4.24CU）。
- **主要結果（手書き独立OOD 200、著者参照ラベル）**: 既存ルールAはpreset fit 83.5%/理想67.0%/破綻3.0%。弱ラベル学習の`C_mlp_100kb_weak_all`（104.51KB）は96.0%/83.0%/0.5%、`F_hybrid_100kb_weak_all`（ルール安全層込み122.51KB）は96.0%/81.0%/破綻0.0%/unnecessary 0.0%/pair感度50%。教師蒸留`teacher_mix`はweak_allを下回り不採用、教師Swallowは85.0%/48.5%、Qwenは75.0%/39.0%。**採用候補はF 100KB（安全重視・条件付き）またはC 100KB（表現重視）**。詳細は [`INDEPENDENT_EVALUATION.md`](INDEPENDENT_EVALUATION.md) と [`DISTILLATION_REPORT.md`](DISTILLATION_REPORT.md)。

## 1. 研究の中心課題と成果物

| 課題 | 成果物 |
|---|---|
| 既存感情・認知・PSD実装の監査、再利用/休眠/既定OFFの区分 | [`EXISTING_RESEARCH_AUDIT.md`](EXISTING_RESEARCH_AUDIT.md) |
| 既存18プリセット・モーション・制御パラメータの正確な契約 | [`PSD_RUNTIME_INTERFACE.md`](PSD_RUNTIME_INTERFACE.md) |
| 教師候補モデルの比較（Qwen2.5-7B / Swallow-8B / Sarashina2.2-3B） | [`TEACHER_MODEL_COMPARISON.md`](TEACHER_MODEL_COMPARISON.md) |
| 教師品質・一致/不一致・コンセンサス・人間確認待ち | [`TEACHER_QUALITY_REPORT.md`](TEACHER_QUALITY_REPORT.md) |
| 6,025場面データセット（train/dev/test_id/test_ood_extra/手書きOOD 200） | [`DATASET_MANIFEST.json`](DATASET_MANIFEST.json) |
| 発話内容と表情・しぐさの整合性（皮肉・否定・引用・第三者・本音/建前） | [`SPEECH_GESTURE_CONSISTENCY_REPORT.md`](SPEECH_GESTURE_CONSISTENCY_REPORT.md) |
| 人格・記憶・関係性の寄与とablation（E_lite/E_full同点原因の検証含む） | [`PERSONALITY_MEMORY_ABLATION.md`](PERSONALITY_MEMORY_ABLATION.md) |
| 感情の時間的連続性・余韻・重複抑制・反復疲れ | [`TEMPORAL_EXPRESSION_REPORT.md`](TEMPORAL_EXPRESSION_REPORT.md) |
| 非言語コミュニケーション（speak / face_only / observe） | [`NONVERBAL_COMMUNICATION_REPORT.md`](NONVERBAL_COMMUNICATION_REPORT.md) |
| 小型モデル比較（A–G、100KB/1MB/5MB/10MB、蒸留成否） | [`DISTILLATION_REPORT.md`](DISTILLATION_REPORT.md)、[`MODEL_COMPARISON.csv`](MODEL_COMPARISON.csv) |
| 独立評価（手書きOOD 200、失敗事例、教師/自動/人間/実機の区別） | [`INDEPENDENT_EVALUATION.md`](INDEPENDENT_EVALUATION.md)、[`FAILURE_CASES.json`](FAILURE_CASES.json) |
| Android独立推論試作・JVMパリティ・ホスト遅延 | [`ANDROID_RUNTIME_REPORT.md`](ANDROID_RUNTIME_REPORT.md)、[`android/`](android/) |
| Antigravityへの引継ぎ（製品未統合・既定OFF・安全境界） | [`ANTIGRAVITY_INTEGRATION_HANDOFF.md`](ANTIGRAVITY_INTEGRATION_HANDOFF.md) |
| GPU使用量・再現手順・状態 | [`CU_USAGE.md`](CU_USAGE.md)、[`notebooks/engawa_psd_emotion_policy_colab.ipynb`](notebooks/engawa_psd_emotion_policy_colab.ipynb)、[`PROGRESS.md`](PROGRESS.md)、[`RESEARCH_STATE.json`](RESEARCH_STATE.json) |

## 2. データ設計（リーク防止）

- 合計 **6,025場面**:
  - `train` 4,200（20カテゴリ、家族単位で分割）
  - `dev` 707
  - `test_id` 707（未見family、弱テンプレートラベル）
  - `test_ood_extra` 211（未見family、弱テンプレートラベル）
  - `test_ood` 200（**研究開始後に別途手書きしたOOD参照ラベル**。テンプレート・教師ラベルから独立）
- 生成コーパスは20カテゴリ（日常会話、大学生活、物理・数学の勉強、アニメ共同鑑賞、ゲーム実況、SNS、YouTube、読書、雑談、ユーモア、伏線回収、共同体験、感情会話、長時間の無言、認識ミス/訂正、皮肉・遠回し、否定・引用、人格、記憶、時系列）を網羅。各familyは7つの人格/関係性/疲労プロファイル×3文脈に展開し、`family_id`と`sequence_id`は分割をまたがない。
- 教師入力ファイルは **ラベル列を完全に除去**（`data/teacher_inputs_*.jsonl`）。実ユーザーの非公開会話・PII・画面OCR/ASR生データは使用せず、すべて新規作成の合成日本語。
- 正解は3種を明確に区別:
  1. `author_gold`: 手書きOOD 200の参照ラベル（人間被験者評価ではない）
  2. `weak_template`: 生成テンプレート由来の弱ラベル（train/dev/test_id/test_ood_extra）
  3. `teacher_consensus`: 複数オープンウェイト教師の一致/優先順位によるラベル（trainの蒸留用。goldの評価には使わない）

## 3. 実験方式（A–G）

| ID | 方式 | 実装・容量 | 追加API |
|---|---|---|---:|
| A | Antigravity既存ルール | 語用論ガード＋OCC/Mood＋Memory/Persona＋Temporalの凍結移植（約18KB） | 0 |
| B | 決定木・GBDT | HistGradientBoosting（100KB/1MB設定、char TF-IDF＋疎特徴） | 0 |
| C | 軽量MLP | hashed char n-gram + 151次元Android特徴、int8量子化 100KB/1MB/5MB/10MB | 0 |
| D | GRU・時系列 | EmbeddingBag(hashed n-gram)+GRU+多頭、int8 100KB/1MB/5MB/10MB | 0 |
| E | 小型日本語テキストエンコーダー | `bluolightning/bert-tiny-japanese-char` (Apache-2.0, 4層256hidden) fine-tune、int8約5MB/fp16約9MB | 0 |
| F | 既存ルール＋小型モデル | 安全条件はAへfallback、非ガード時はC、devで閾値決定 | 0 |
| G | 高性能教師モデル | パイロット品質で選んだQwen2.5-7BまたはSwallow-8B（gold 200で独立評価） | 0（オフライン教師） |

- すべてAndroid取得可能な特徴のみ（`scripts/features.py`、`android/.../EmotionPolicyRuntime.java` で同一実装）。ラベル・教師専用情報・シナリオIDは入力に使わない。
- 出力は **既存18プリセット** + 対応する既存motion。存在しない表情・モーション・深い悲しみ専用差分等は生成しない。
- 不確実・認識訂正・競合・重複・ユーザー困窮・勉強/読書静観では、既存の決定論的ルール/安全fallbackを優先する。プライバシー・同意・削除・拒否・予算のガードは学習モデルで置換しない。

## 4. 再現方法（要約）

```powershell
# 1. データ再生成
python research/gpu-emotional-expression-policy/scripts/build_dataset.py
python research/gpu-emotional-expression-policy/scripts/build_gold_eval.py
python research/gpu-emotional-expression-policy/scripts/prepare_splits.py
python research/gpu-emotional-expression-policy/scripts/prepare_extra_teacher_inputs.py

# 2. Colab GPU（T4 16GB, 4bit）
#    notebooks/engawa_psd_emotion_policy_colab.ipynb の手順を実行
#    - 教師: pilot 420（Qwen2.5-7B / Swallow-8B / Sarashina2.2-3B部分）
#            gold 200 + expanded 600（Qwen2.5-7B / Swallow-8B）
#            Sarashina 80（品質確認）
#    - 蒸留: C MLP / B GBDT / D GRU / E BERT
# 3. ローカル評価
python research/gpu-emotional-expression-policy/scripts/build_teacher_labels.py
python research/gpu-emotional-expression-policy/scripts/evaluate_all.py --g-teacher qwen2.5-7b-instruct
python research/gpu-emotional-expression-policy/scripts/run_analysis.py
python research/gpu-emotional-expression-policy/scripts/ablation_runtime.py --model-dir models/...
python research/gpu-emotional-expression-policy/scripts/verify_java_parity.py models/...
python research/gpu-emotional-expression-policy/scripts/build_manifest.py
```

詳細なColab手順・GPU予算・成果物の生数値は上記各レポートを参照。

## 5. 重要な限界（先に明記）

1. **人間評価は未実施**。`test_ood` 200は著者作成の参照ラベル、`human_review_queue.json` は人間確認待ちのサンプルであり、人間による主観評価の代わりではない。
2. **実機Android評価は未実施**。JVMホストでのパリティ・遅延・モデルサイズのみ。端末CPU/メモリ/発熱/バッテリーは未計測。
3. **データは合成**。日本語テンプレート＋手書きシナリオであり、実ユーザーの自然発話分布・長期記憶・音声/視覚入力を代表しない。
4. **教師は正解ではない**。教師間の不一致・JSON違反・存在しないプリセットの混入を保存し、コンセンサスは「正解」ではなく蒸留用の弱教師信号として扱う。
5. **T4 16GB制約**。大型モデル（22B級等）やbf16 7B/8Bは採用せず、4bit NF4量子化・batch 4/8で比較した。L4/A100は本研究時点で確保できなかった。
6. **lightweightモデルが既存ルールを上回らない場合、無理に蒸留モデルを採用しない**。最終推奨は [`DISTILLATION_REPORT.md`](DISTILLATION_REPORT.md) と [`INDEPENDENT_EVALUATION.md`](INDEPENDENT_EVALUATION.md) の結果に基づく。
