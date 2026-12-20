# 既存研究の棚卸しと再利用マトリクス（PRIOR_RESEARCH_REUSE）

- 目的: Stage 11 の重複研究を避け、既存成果を **A: そのまま再利用 / B: 条件変更により再研究価値あり / C: 既に効果否定済み・同一条件は再実験不要** に分類する。
- 方針: **直接利用 / アルゴリズム応用 / 知識蒸留 / 新規学習** を区別して記載。同一条件の再学習は禁止。
- 調査日: 2026-12-20 (JST)。参照はすべて読み取り専用（既存ブランチ・worktreeの変更なし）。

## 1. 参照した既存研究と一次資料

| 研究 | 参照ブランチ / commit | 主な一次資料 | 音響関連の要点 |
|---|---|---|---|
| Stage 7 | `research/real-world-audio-stage7` 系（`Engawa-research-stage7`） | `MULTI_SOURCE_AUDIO_REPORT.md`, `DISTILLATION_REPORT.md`, `FINAL_REPORT.md` | AST/CLAP教師ヘッド、Conformer-lite clean .615 / mix .470、event P .447 / R .518 / onset .454s。BEATs/PANNs/YAMNet比較は未実施、FSD/AudioSet等は未使用。 |
| Stage 8 | `research/active-perception-stage8` `7b54684`（`Engawa-active-perception-stage8`） | `AUDIO_EVENT_REPORT.md`, `results/audio/audio_s8.json`, `audio_eval_data.npz`, `weights/audio/s8_audio_student_mtl.pt`, `gpu/s8_audio.py` | ESC-50 folds1-2 train / fold3 val / folds4-5 test、seed607 test mix 285（2源 −10〜20dB×6 + 3源60）、seed608 val mix 300、FSD50K CC0/CC-BY 5,576（dev 400 val / 残 train / eval 2,300 test、seed808/818）。Student MTL Conformer 597,706 params (2.37MB): clean top1 .6275, mix default .4368, event P .3962 / R .5 / onset .471s / FA 20.08/min, FSD mAP .2356, unknown .6247。**蒸留TCNは失敗**（同一条件再実験禁止）。 |
| Stage 9 | `research/stage9-integrated-perception` `5f157e6`（`Engawa-stage9-integrated-perception`） | `FINAL_REPORT.md`, `END_TO_END_REPORT.md`, `FAILURE_ANALYSIS.md`, `results/phase4/audio_s9.json`, `results/integrated/integrated_s9.json`, `weights/phase4/s9_audio_student_improved.pt`, `gpu/s9_phase4_audio.py` | 改良生徒 (597,706 params): clean top1 .6913, mix default .4253, mix global-thr .4595, calibrated event val P .4028 / R .6091 / F1 .4849 / onset .543s / FA 23.92/min, test event P .3511 / R .5222 / onset .454s / FA 25.56/min。FSD mAP .2552。ECE .0681→.0323。unknown AUROC .6495（proto .6996）。latency 3.69ms。 Stage 9統合（15/30/60分, 4.5s/10s window）: 音響 Recall 0/.167/.125、window FA 23.5/23.7/23.0/min、重要保持 .608（visual .986 / OCR .958 / **audio .090**）。→ **音響イベント検出が最大のボトルネック**。 |
| Perception Lab | `research/perception-lab` `3058970`（`feature/perception-integration` 系; worktree `phase14-privacy-fix` / `psm-gpu-lab`） | `PERCEPTION_LAB_REPORT.md`, `MODEL_COMPARISON.md`, `AUDIO_BENCHMARK.csv`(40行), `LICENSE_AUDIT.md`, `DATASET_AUDIT.md`, `ANDROID_PERCEPTION_HANDOFF.md`, `phase3_audio_metrics.json`, `phase5_distill_metrics.json`, scripts | 下記 §2 の各数値。A100-80GB実測・Drive機密チェックポイントは研究限定。Demucs不採用、Silero VAD v5採用推奨、YAMNet Androidベースライン維持、CLAP上位教師、distilled neural gates は多様データ不足で standalone 置換不可。 |
| 人格研究ラボ 2ブランチ | `research/personality-shared-memory-lab`, `research/personality-shared-memory-gpu-lab`（`fa72c5b`） | `FINAL_REPORT.md`, `DISTILLATION_REPORT.md`, `OSS_ADOPTION_MATRIX.csv`, `ANDROID_INTEGRATION_HANDOFF.md` | 記憶・人格・内省が中心で音響イベント研究の重複なし。蒸留方法論・失敗分析・「既存監査→OSS採用→限定GPU」の運用手順のみ再利用。 |
| Phase 14 統合 | `integration/phase14-unified-companion` `9b9745e`, `fix/phase14-privacy-persistence` `a30a2b8` | `engawa/PHASE14_INTEGRATION_REPORT.md`, `STAGE9_INTEGRATION_HANDOFF.md`, `engawa/tools/audio/evaluate.py` | `Stage8GateSignals` は `audio_available<0.5` で音響寄与を0にする契約。Stage 9音響は統合でボトルネック（重要保持 .090）。ただし fix ブランチの Phase14 final_eval は `.5672/.5008` vs DISTILLED/MLP .8540/.8520 / Hybrid .8724 等（視覚・統合系の別評価、音響イベント検出そのものではない）。 |
| Astra 独立監査 | `research/astra-phase15-independent-review` `96346db`（`Audit/engawa-audit` 系） | `FINAL_REPORT.md`, `FAILURE_CASES.json`, `ADOPTION_MATRIX.csv`, `NEXT_GPU_EXPERIMENT_PLAN.md` | 小型CPU教師は大型教師の代替にならない、停止・封印条件、ライセンス・再配布の厳格運用を確認。音響イベントの直接知見は薄く、Stage 11では運用制約の参照に留める。 |
| Stage 10 | `research/stage10-game-understanding`（作業中、`a30a2b8` 起点） | `research/real-world-cognition-lab/stage10/` | 結果未確認・作業中。完成を待たず、利用可能な視覚結果が出た場合のみ読み取り専用で `AUDIO_VISUAL_FUSION_REPORT.md` に引用。 |

## 2. Perception Lab の既存音響測定値（再利用する数値）

| 項目 | YAMNet / 既存 | 教師・比較対象 | 参照ファイル |
|---|---|---|---|
| ESC-50 8クラス実効果音 (ID/OOD) | YAMNet TFLite macro-F1 **.906/.808**（10ms CPU） | AST-AudioSet **.904/.875**（26ms GPU, 383MB）; CLAP-general ZeroShot **.966/.946**（74–85ms GPU, 786MB） | `AUDIO_BENCHMARK.csv`, `MODEL_COMPARISON.md` |
| Multi-speaker VAD (`clean` BGM+3dB) | Engawa SoundWindow(-49dB): turn gap **1.00→0.20** | Silero VAD v5: **1.00→1.00**, precision .965/.960, recall .663/.580, macro-F1 .655/.597, 190–200ms | 同上 |
| ASR non-speech hallucination stress | SenseVoice noVAD 46.7%, Whisper-large-v3-turbo noVAD 100% | Silero VAD v5 gate **6.7%** | 同上 |
| Emotion (RAVDESS ID/OOD) | SenseVoice emotion tag **.177/.078**（事実扱い禁止） | Qwen2-Audio-7B **.909/.864**; CLAP zero-shot .154/.364 | 同上 |
| 既存ASR (FLEURS clean JA/EN/ZH) | SenseVoice int8 ja CER .103 / en WER .092 / zh CER .057 | Whisper-large-v3-turbo .050/.063/.047; BGM 0dB SenseVoice .088 → Demucs+.106（悪化） | 同上 |
| Phase 5 蒸留 (Android観測可能31dim×4) | PureJava_YAMNet_HardOnly 10,443 params: test_id .282±.104 / OOD .596±.123, Imp-F1 .497/.826 | KD alpha .55: test_id **.336±.167** / OOD **.662±.028**, Imp-F1 .898, CritErr .000; 15.6KB INT8 TFLite exported ID .841/OOD .745 (s42); MobileNetV3-s 32d .349 ID/.451 OOD | `phase5_distill_metrics.json`, `MODEL_COMPARISON.md` |
| Multimodal fusion 5-seed (並びに参考) | Rule .406/.421; Vision-only .529/.469; Audio-only .278/.358; Concat .336/.536 | TCN .625/.638; CrossAttention .597/.655 (abstain 1.00); Qwen3-VL+CLAP .545/.623 (CritErr .000) | `MODEL_COMPARISON.md` |

- 重要な傾向: **大規模教師は clean では強いが、混合・低SNR・イベント境界では大きく落ちる**（Stage 9 AST mix F1 .503 / CLAP .497、val閾値調整後 .632/.583）。教師の「クリップ分類」精度をそのままイベント検出性能とみなさない。
- Perception Lab の教訓: 1ゲーム（ESC-50 CC-BY-NC素材混入の simulated_game_aux）だけで学習した蒸留ゲートは cross-palette で不安定（.336±.167）。**Stage 11では多様な実録音混合で学習・評価し、単一ゲーム依存の再学習はしない。**

## 3. A/B/C 分類マトリクス

### A. そのまま再利用（直接利用 / 既存成果の引用・再評価）

| ID | 対象 | 再利用方法 | 根拠・備考 |
|---|---|---|---|
| A1 | **YAMNet TFLite** (`yamnet.tflite`, Apache-2.0) | すべての条件の強ベースライン。生スコア(521)とEngawa 12グループを使用 | 既存Android資産。10ms CPU、4.1MB。新モデルが優れなければYAMNet維持でよい |
| A2 | **Silero VAD v5 ONNX** (MIT, 2.2MB) | VAD・発話区間・話者交代検出の基本ゲート。`sherpa-onnx` 既存AARで動く設計を踏襲 | Perception Lab・Phase14でBGM+3dBでも turn gap 1.00、ASRハルシネーション 46.7%→6.7%の実測。Stage 11では追加でヒステリシス/状態機械/会話タイミングを評価 |
| A3 | **ESC-50 / FSD50K 分割プロトコルとマニフェスト** | ESC-50 folds1-2/3/4-5、FSD50K dev 3,276→val400/train2876・eval2,300 test、`inputs/fsd50k_selected_manifest.csv` のSHA-256/URL/license列 | Stage 8/9と同一の音源単位分割。テスト混合物はテストプールのみから生成 |
| A4 | **Stage 8/9 Conformer-lite 既存生徒** (597,706 params, 2.37MB) | 既存重みを**再学習せず**評価し、新規蒸留生徒・YAMNetとの比較基準にする | Stage 9 mix/event数値は再利用。同一条件の再学習はしない |
| A5 | **SenseVoiceSmall int8 (sherpa-onnx)** | VADゲート付きASR共存評価（CER/WER・ハルシネーション率） | Perception Labで`language="auto"`推奨、VADなし46.7%ハルシネーション。Stage 11では混合BGM下でのゲート効果を再確認 |
| A6 | **既存失敗分析・ライセンス監査の枠組み** | `LICENSE_AUDIT.md` のコード/重み/データ分離、研究限定素材の扱い、Drive一時退避・Git非コミット原則 | 既存の厳格運用を踏襲 |
| A7 | **Stage 9統合結果（15/30/60分 traces）** | 音響がボトルネックである証拠（audio重要保持 .090、Recall 0–.125、FA ~23/min）として引用。音声欠落時縮退の設計根拠 | 読み取り専用。実映像の再評価はしない |
| A8 | **`Stage8GateSignals` 縮退契約** (`audio_available<0.5` で音響寄与0) | 融合ゲート縮退テストの仕様として再利用 | Phase 14実装の仕様確認。Stage 11で契約テストを追加 |
| A9 | **YAMNet 12グループ / 重要度語彙・SALIENT_AUDIO** | 既存Androidのカテゴリ写像を参照し、Stage 11の18→重要度写像と比較 | `baseline_engawa.py` の `YAMNET_GROUPS`。実装互換性のため維持 |

### B. 条件変更により再研究価値あり（アルゴリズム応用 / 新規評価・新規学習）

| ID | 対象 | 何を変えて再研究するか | Stage 11での実施 |
|---|---|---|---|
| B1 | **大規模音響教師（AST / CLAP / PANNs / BEATs）** | 従来はクリップ分類・埋め込み抽出中心。**フレーム/イベント検出器として**、発生・終了時刻、音量変化、背景音、重複、未知音、ECEで比較。教師優位を実測してから蒸留 | Phase 3 (`AUDIO_TEACHER_COMPARISON.csv`)。AST/CLAPはゼロから同条件の何度も再学習せず、公開教師の推論/線形ヘッド評価に限定 |
| B2 | **誤発火削減 A〜J** | Stage 9は単純な閾値+簡単な平滑化のみ。**イベント単位1:1評価**で、クラス別閾値/平滑化/ヒステリシス/状態機械/イベント統合/背景モデル/適応閾値/TCN・GRU/融合を同一プロトコルで比較 | Phase 4 (`ABLATION_RESULTS.csv`, `FALSE_TRIGGER_ANALYSIS.md`)。閾値は val で選択し test 1回評価。クラス別閾値・全抑制の参考行を併記 |
| B3 | **連続BGM vs 突発イベントの分離** | 従来の混合 stress は5秒クリップ内SWAP。**長時間BGM連続区間**の誤発火/min と突発イベントの onset MAE を分離評価 | Phase 4 / Phase 8。BGM-only 60s区間・連続セッション |
| B4 | **重要度分類と未知音棄権・校正** | 従来は8クラス限定・unknown AUROCのみ。危険/警告/歓声/拍手/泣き/笑い/叫び/衝突/爆発/足音/会話/音楽/無音/未知の重要度写像、ECE、abstain を評価。音響から内心を断定しない | Phase 5 (`AUDIO_VISUAL_FUSION_REPORT.md`, `MODEL_COMPARISON.csv`)。win/lose実音は不在のため**未検証**と明記 |
| B5 | **会話タイミング・話者交代・割り込み禁止** | Perception Labはターン間隙検出のみ。Stage 11では発話開始/終了、短い間/長い間、話者交代、ユーザー/ゲーム/キャラクター発話の区別不能時の unknown 棄権、発話直前再確認まで評価 | Phase 6 (`CONVERSATION_TIMING_REPORT.md`)。Silero VAD + 状態機械 vs SoundWindow相当。チャネル情報なし条件を明示 |
| B6 | **台湾華語・日本語・英語ASR共存** | 従来はFLEURS ja/en/zh + BGM。Stage 11では**台湾華語TTS（合成音声、CC-BY-SA-4.0）**を補助に、VADゲートとイベント検出を同時稼働させたASR品質維持を確認 | Phase 6。合成音声であることを明記。実機Android制約は未検証欄へ |
| B7 | **モバイル蒸留（≤10MB）** | 1ゲーム・ESC-50混入の旧生徒ではなく、**ESC-50/FSD50K由来の多様な混合音**で背景抑制+時系列イベント化を含む小型モデル（線形/小型CNN/小型TCN/MobileNet系）を比較。YAMNet再利用が勝てば新モデル不要 | Phase 7。教師優位の実測後のみ蒸留。総サイズ≤10MB目標、ホストCPU実測、実機未検証。学習データはESC-50(非商用)を含むため**研究限定**と明記 |
| B8 | **音声×視覚・字幕の融合** | Stage 9は統合トレースのみ。Stage 11では音響イベント検出を改善し、**音響欠落時に視覚系が誤動作しない**融合ゲート契約・conflict abstentionを合成シナリオ＋Stage 9引用で評価 | Phase 5。Stage 10完成待ちしない。合成シナリオであることを明記 |
| B9 | **30/60/120分 連続試験** | Stage 8/9の窓ベース（4.5s/10sスケジュール）評価ではなく、**イベント単位1:1・時間連続のテストタイムライン**で Recall/Precision/FA/MAE/重複率/未知棄権/ASR維持を目標付きで評価 | Phase 8 (`CONTINUOUS_AUDIO_REPORT.md`)。未達も報告 |
| B10 | **教師・モデルライセンス分離の再監査** | 新規候補（PANNs/PaSST/BEATs/AudioMAE/EfficientAT/pyannote/Open-Unmix等）をコード・重み・データの3層で確認 | `OSS_AUDIO_SURVEY.md`, `LICENSE_AUDIT.md`。調査のみのモデルは「未測定」と明記 |

### C. 効果否定済み・同一条件は再実験不要（C）

| ID | 対象 | 既存の否定結果 | Stage 11の扱い |
|---|---|---|---|
| C1 | **Demucs `htdemucs` によるASR前音源分離** | Perception Lab: 0dB BGM で SenseVoice CER .088→.106 に**悪化**、Whisper .076→.078でほぼ無変化、+180–253ms GPU・600MB。 | 再実験しない。軽量分離は調査のみ（音響イベント検出の前段に必須とはしない） |
| C2 | **Stage 8 蒸留TCN** | 同一条件の蒸留TCNは失敗（Stage 8記録）。 | 同一条件の再学習禁止。Phase 4-I は「軽量時系列器を**教師出力/スコア上**で比較」に限定し、旧TCNの焼き直しをしない |
| C3 | **Stage 9 DINOv2 部分蒸留 / CLIP・SigLIP・VideoMAE 変化検出** | 視覚系の既存蒸留・変化検出は検証済み/失敗済み（Stage 9・Perception Lab）。 | 視覚研究は再実験しない。Stage 11は音響に集中 |
| C4 | **SenseVoice感情タグを事実として使う** | RAVDESS OOD macro-F1 .078（ID .177）。 | 感情タグを事実扱いしない。音響のみから内心を断定しない |
| C5 | **単一ゲーム学習の distilled neural gate を本番置換** | cross-palette test_id .336±.167、MobileNetV3-s PCA-32 .349 ID/.451 OOD。 | 単一ゲーム/単一素材依存の再学習をしない。Stage 11はテスト/学習splitを分離した多様混合で評価 |
| C6 | **YOLO11 / Ultralytics (AGPL-3.0) のAndroid採用** | ライセンス不適合。 | 不採用継続。音響分野でもAGPLモデルを持ち込まない |
| C7 | **オンデバイス汎用LLM再導入・毎フレームクラウドAPI呼び出し** | Phase 8/Issue #18で明示拒否。 | 実施しない（有料API 0回）。小型音響モデル + 既存端末ASR/VADに限定 |
| C8 | **Qwen3-VL等の素朴な複数フレーム連結プロンプト** | フレームブリードで distractor FP .000→.167。 | 視覚再研究対象外。融合時は時刻付き明示フレーム等の既存教訓に従う |
| C9 | **SigLIP2-base-384 / 2層GRU(高次元無圧縮) の視覚・融合採用** | SigLIP2はDINOv2/Qwen3-VLに劣後、GRUは過学習（ID .151/OOD .313）。 | 再実験しない |
| C10 | **音源分離の無条件導入** | C1に同じ。 | 分離は「必要が実測で示された場合のみ」とし、Stage 11では主線にしない |

## 4. Stage 11 が新規に取り組む差分（要約）

1. **イベント検出としての音響理解**: クリップ分類ではなく、連続音響中の onset/offset・重複・背景分離をイベント単位1:1で評価する。
2. **誤発火削減の体系比較 A〜J**: 同一データ・同一マッチングで、閾値/平滑化/ヒステリシス/状態機械/統合/背景モデル/適応閾値/時系列器/融合を分離評価する。
3. **重要度・未知音・校正**: 重要イベントの Precision/Recall と unknown 棄権、ECE を同時に追う。内心断定はしない。
4. **会話タイミング・ASR共存**: Silero VAD v5 + 状態機械で、発話境界・話者交代・割り込み禁止・再確認を評価し、SenseVoice ASR の品質維持を混合音響下で確認する（台湾華語はTTS補助）。
5. **≤10MBモバイル蒸留の現実解**: 既存Stage 9生徒・YAMNet・新規小型モデル（線形/小型CNN/小型TCN）を、背景抑制+時系列イベント化込みで比較し、YAMNet再利用が優れば「新モデル不要」と結論する。
6. **30/60/120分連続混合音響**: 制御イベントGT付きの長時間テストで、目標値（Recall/Precision ≥.80、FA ≤2/min、長期≤.5/min、onset MAE ≤.40s、重複≤5%）に対する到達度を正直に測る。

## 5. 成果物への反映ルール
- 各レポートで「直接利用（A）」「アルゴリズム応用（B）」「知識蒸留」「新規学習」を明記する。
- 数値は必ず出典（既存研究の数値か、Stage 11実測か）を分ける。既存数値の再掲を自研究の新規実測として書かない。
- 未測定・ライセンス不明・実機未検証は `未検証` / `未測定` と明記する（例: EfficientAT入手不可、pyannote gated、AudioMAE CC-BY-NC、win/lose実音不在、Android実機未検証）。
