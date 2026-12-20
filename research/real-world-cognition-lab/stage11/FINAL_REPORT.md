# Stage 11 最終報告書: Robust Acoustic Event Understanding（FINAL_REPORT）

- ブランチ: `research/stage11-acoustic-understanding`（起点 `origin/main` `4a61653`、独立worktree `Engawa-stage11-acoustic-understanding`）
- 成果物: `research/real-world-cognition-lab/stage11/`
- 実施日: 2026-12-20（JST）。GPU: NVIDIA L4 23,034 MiB（Colab）。ホストCPU検証・ローカル検証（Python 3.15 / JDK 17）。
- 有料API呼び出し: **0回（$0）**。既存製品・`main`・他研究ブランチは未変更。生音声/映像・大容量キャッシュはGit非追跡。
- 予算: 追加上限18 CU / pilot上限3 CU / 共通予備残高20 CU 維持。実績は `CU_USAGE.md` 参照（上限・予備内で完了）。
- すべての数値は **合成混合物・制御タイムライン上の実測**（公開実録音素材: ESC-50 / FSD50K選定 / FLEURS / 台湾華語TTS）。**実ゲーム・実アニメ音声、Android実機、AudioPlaybackCapture/DRMは未検証**。

---

## 1. エグゼクティブサマリー

### 1.1 主要な発見
1. **音響イベント検出の実用水準はまだ低い**: テスト8スイート（GT 610イベント、約67分）＋no-eventスイート（20分）という統一プロトコルで、最も良かったのは **既存Stage 9生徒(Conformer-lite)の単体**（Phase 4最終decoder: P .493 / R .349 / F1 .409 / onset .663s / 重複1.8% / FA 3.23/min / BGM-only 3.25/min）と **student9+CLAP融合**（P .714 / R .610 / F1 .658 / FA 2.22/min / 長期BGM 1.38/min / 重複0.3% / onset 1.23s）。融合は誤発火と再現率のバランスを大きく改善したが、Phase 8目標（P/R≥.80, FA≤2/min, BGM≤0.5/min, onset≤.40s, 重複≤5%）は未達。
2. **大規模教師は「クリップ分類・校正・未知音検出」に強いが「イベント検出器」ではない**: クリーンESC-50で **CLAP top1 .946**（ECE .011、未知音AUROC .823）、**AST .896**（AUROC .813）が YAMNet+線形プローブ .828 / PANNs .820 / student9 .688 を明確に上回った。しかし5秒窓のCLAP/ASTはイベント検出として使うと onset MAE 1.4–1.6s・Precision .09–.15と低く、フレーム単位の線形プローブ（PANNs/YAMNet）は時間ジッタで大量の誤発火を生む。**教師の優位性はタスク（クリップ分類 vs イベント検出）で異なる**ことを実測で示した。
3. **誤発火削減 A〜J**: 単発閾値(A: F1 .194, 重複49.6%, FA 20.1/min)に対し、**時間平滑化(C)・ヒステリシス(D: F1 .432)・onset/offset状態機械(E: onset .793s)・同一イベント統合(F)・背景モデル(G: 長期FAを4.6→2.6/minへ)・融合(J: F1 .658)**が有効。一方、**フレームF1で校正したクラス別閾値(B)は大失敗**（FA 244.7/min）、**適応閾値(H)は再現率崩壊**（R .185）、**val内学習の軽量TCN(I)は汎化せず**（F1 .250）不採用。閾値を上げて無視する全抑制（REF_all_quiet）はF1 0で論外と明記。
4. **会話タイミング**: **Silero VAD v5 (MIT, 2.2MB ONNX)** はBGM 0/+3dBでもセグメントF1 .775–.822、フレームF1 ~.90、長い間検出 .86–1.00（短い間 .50–.75）。既存 `SoundWindow(-49dB)` はBGM 0dBで seg F1 .281 に崩壊。**Silero + 状態機械 + チャネル情報（mic/playback）+ ≥0.4s静寂&0.2s再確認**で、安全ポリシーはユーザー応答機会 20/21（.952）、短い間誤トリガー0、GT発話中誤トリガー6（BGM下のVAD取りこぼし）に抑えた。音響のみでのユーザー/キャラクター発話の区別は不可能なため **unknown 棄権**。
5. **ASR共存**: SenseVoiceSmall int8 (`language=auto`) は **VADをゲートとして使いクリップ全体をデコード**すれば CER/WER を一切悪化させず（clean .1516 / BGM0dB .1689 / BGM+3dB .1801）、非音声ハルシネーションを **100% → 4.17%** に削減。区間ごとの分割デコードはCERを+1.5〜+8pt悪化させた。台湾華語は合成TTS 25クリップ（femaleのみ）のみで、CER .378は表記差を含む参考値（実話者未検証）。
6. **モバイル蒸留（Phase 7）**: 教師CLAPのイベントF1優位（+.0679 ≥ margin .02）を条件に **TinyTCNStudent（220,578 params, fp32 882KB, INT8 ONNX 239,841 B）** をKD学習したが、3,200 stepで **test F1 .300（P .331/R .274, 重複12.6%, BGM-only 9.63/min）** に留まり、既存student9（.409）・CLAP（.477）を下回った。**新規モデルは不採用**。研究パスでは既存student9再利用、商用パスでは既存YAMNet TFLite + 純Java状態機械が現実的。INT8化のパリティ（max diff .0347 / mean .00175）とホストCPU 3.92ms/clipは確認。
7. **30/60/120分連続試験（Phase 8）**: student9が最良クラス（30分 F1 .361 / P .565 / R .265 / FA .33/min / 長期FA .067/min / 重複0%、60分 F1 .183、120分 F1 .353）。CLAP 30分は F1 .396 だが onset 2.46s・重複32%・発話中FA 6.2/min・未知音棄権0%。**全モデル・全時間で目標未達**。全体FA≤2/minはstudent9/CLAPで満たすが低Recallの裏返し。長期BGM≤0.5/minは30分のみ。未知音棄権・発話中誤発火・onset・反復音Recallが未解決。

### 1.2 推奨（Android研究パス）
- **即時採用候補（許容ライセンス）**: `Silero VAD v5 ONNX (MIT, 2.2MB)` を既存 `sherpa-onnx` AARで実行し、ASR/会話の**ゲート**に使用（区間分割デコードはしない）。`AcousticEventStateMachine.java`（純Java・0B、Python<->Javaパリティ2/2）でイベント後処理と `audio_available<0.5→音響寄与0` ゲートを実装。YAMNet TFLite（Apache-2.0, 4.13MB）は既存維持。
- **研究用（要再学習・研究限定）**: Stage 9 student9（2.37MB, 597,706 params）は単体で最良の軽量イベント検出器だがESC-50 CC-BY-NC由来のため**商用不可**。商用配布前にCC0/CC-BY/Apache-2.0/自社許諾データで再学習が必要。CLAP/AST/PANNsはGPU教師として研究利用のみ（Android非搭載）。
- **安全設計**: 音響イベント単独で身体反応・自動発話をトリガーせず、**候補・保留・conflict abstain**に限定。発話中（VAD speech）は重要イベントを保留。音声キャプチャ不能時は `audio_available=false` で視覚系を不変に保つ。音響から人物の内心・感情を断定しない（重要度は観測可能クラスのみ）。

---

## 2. 既存研究の再利用（A/B/C）と本Stageの差分

詳細は `PRIOR_RESEARCH_REUSE.md`。要約:
- **A（そのまま再利用）**: YAMNet TFLite(Apache-2.0)を強ベースライン、Silero VAD v5(MIT)をVAD第一候補、ESC-50/FSD50K分割・manifest、Stage 8/9既存生徒の**再学習なし評価**、SenseVoice int8、Perception Labの評価プロトコル/数値、Stage 8ゲート縮退契約、Stage 9統合結果（音響重要保持 .090、audio Recall 0–.167、FA ~23/min）をボトルネック証拠として引用。
- **B（条件変更で再研究）**: 音響イベントの時系列検出（window教師・フレームプローブ）、イベント単位1:1評価、A〜J誤発火削減、重要度・未知音・校正、会話タイミング/ASR共存、モバイル蒸留比較、30/60/120分連続試験、音声視覚融合シミュレーション。
- **C（効果否定済み・同一条件再実験禁止）**: Demucs前段分離（再実験せず）、Stage 8蒸留TCN（同じ条件の再学習はせず、Phase 4-Iは時系列後処理器として別物を検証）、Stage 9 DINOv2部分蒸留/CLIP・SigLIP・VideoMAE変化検出（視覚は対象外）、SenseVoice感情タグの事実利用（不使用）、単一ゲーム蒸留ゲートの本番置換、YOLO/AGPL、オンデバイスLLM/毎フレームAPI、Qwen3-VL素朴複数フレーム連結。
- **知識蒸留/直接利用/新規学習の区別**: 既存student9は「直接利用（評価のみ）」、CLAP/AST/PANNsは「教師として利用（再学習せず線形プローブのみ）」、Phase 7 TinyTCNは「新規学習（教師CLAPのクリップsoft+hard frameラベルでKD）」、純Java状態機械は「アルゴリズム応用・新規実装」。

---

## 3. Phase 1: OSS音響技術調査（`OSS_AUDIO_SURVEY.md`）

- 分類を明確化: クリップ分類器（YAMNet/AST/PANNs/BEATs/PaSST/AudioMAE/EfficientAT）、ゼロショット（CLAP）、フレーム/時系列検出器（PANNs framewise、DCASE/CRNNは調査のみ）、VAD（Silero VAD/WebRTC/既存SoundWindow）、話者交代（pyannote/SpeechBrainは調査のみ）、音源分離（Demucs等）、ASR（SenseVoice/Whisper）。
- **ライセンス分離**: コード/重み/学習データを分離。実使用は YAMNet(Apache-2.0)、AST(BSD-3-Clause)、CLAP(Apache-2.0)、PANNs(repo MIT/Zenodo公式)、Silero VAD(MIT)、SenseVoice(code MIT/重み FunASR MODEL_LICENSE)。**未使用理由**: PaSST推論コードライセンス不明、AudioMAE CC BY-NC 4.0、EfficientAT入手不可(GitHub 404)、pyannote HF gated、BEATsはtorchaudio 2.11にpipelineなし、DESED/DCASEはデータソース条件未確認。
- タスク別ベースライン: YAMNet はクリップ/弱フレーム分類、Silero VAD は発話区間検出でありイベント分類器ではない、等の混同禁止を明記。

## 4. Phase 2: データ・評価スイート（`DATASET_MANIFEST.json`）

- 実取得・検証: ESC-50 **2,000 wav**（CC-BY-NC-4.0, folds 1-2 train/3 val/4-5 test）。FSD50K選定 **5,576/5,576 wav**（CC0 2,789 + CC-BY 3.0 2,787、manifest SHA-256検証、HTTP 429で96件失敗→低並列リトライで全件成功）。FLEURS test **ja 650 / en 647 / zh 945 wav**（CC-BY-4.0、各言語 先頭60 val / 次60 test、学習には不使用）。台湾華語TTS **female 25クリップ**（CC-BY-SA-4.0、合成音声・評価のみ、maleはAPI 501で未取得）。
- testスイート（合成混合、GT 610イベント / 4,000秒）: `clean_esc_test`800、`clean_fsd_unk`600（FSD evalから決定的サンプル、未知音評価）、`stress_bgm_sfx`80、`stress_bgm_warning`60、`stress_multi_overlap`80、`stress_low_volume`50、`stress_sudden`50、`stress_repeated`40、`stress_compressed`50、`stress_volume_ramp`40、`bgm_only_long`16×30s、`stress_silence_noise`24、`stress_speech_bgm`36、`stress_dialogue_proxy`24。valスイート（478クリップ）も同一生成器・別プール（ESC fold3、FSD dev-val、FLEURS val）。train mix 800（seed909、FSD背景30%）。
- **音源単位分割**: ESC fold、FSD dev/eval・manifest id、FLEURS test内でval/test発話を分離。混合はすべて同一splitプール内から生成し、学習プール素材をテスト混合物に混ぜない。
- 注意: すべて **合成混合物・制御GT** であり、人手の自然連続音アノテーションではない。実ゲーム/アニメ音声・実機音は含まない。

## 5. Phase 3: 教師モデル比較（`AUDIO_TEACHER_COMPARISON.csv`, `MODEL_COMPARISON.csv`）

### 5.1 クリーン分類・校正・未知音（ESC-50 test 800、FSD50K eval 600=未知）
| モデル | ライセンス/形態 | params | clean top1 | macro-F1 | top1 ECE | val_mix clip macro-F1 | 未知音 AUROC (max conf / −entropy) | レイテンシ（L4 GPU, batch8） |
|---|---|---:|---:|---:|---:|---:|---|---:|
| **CLAP (`larger_clap_general`)** | Apache-2.0 / window 5s | 193.9M | **.9463** | **.9442** | **.0109** | **.5325** | **.823 / .2925** | 55.0 ms/clip |
| **AST (`ast-finetuned-audioset`)** | BSD-3-Clause / window 5s | 86.2M | .8962 | .8870 | .0957 | .3937 | .813 / .3565 | 36.1 ms/clip |
| YAMNet + 521→50 linear probe | Apache-2.0 / frame | 26k (head) | .8275 | .8170 | .2071 | .1790 | .685 / .6694 | 14.9ms/5s clip (host CPU, 0.96s窓×10) |
| PANNs Cnn14 DecisionLevelMax + probe | repo MIT / framewise 100Hz | 81.8M | .8200 | .8138 | .1731 | .1784 | .635 / .764 | — |
| Stage 9 student9（既存） | 研究限定 / frame 25fps | 597.7k | .6875 | .6759 | .0686 | .4154 | .641 / .5645 | — |

- CLAPのゼロショット50クラス top1 は **.8912**（プローブ .9463）。
- **未知音 AUROC** はCLAP/ASTが .81–.82で最良だが、YAMNet/PANNs/student9は .64–.69。90%被覆での未知音棄却率は CLAP .560 / AST .453 / YAMNet .303 / student9 .138 に留まり、**未知音棄却はまだ不十分**。
- 速度: YAMNet TFLiteは0.96s窓あたり約1.49ms（5sクリップ10窓で14.9ms、ホストCPU）。L4ではPANNsが最速級（5s 12.3ms、framewise 501×527）、AST 36ms/clip、CLAP 55ms/clip（VRAMはAST 1.1GB、CLAP 2.05GB）。※ホスト・L4数値でありAndroid実機ではない。
- イベント検出性能は肩代わりしない: 標準decode（Phase 3）では CLAP F1 .248 / AST .165 / YAMNet .194 / PANNs .080 / student9 .404（FA 43.1/75.9/40.3/141.3/7.1 per min）。教師のクリーン優位とイベント検出優位は別物（Phase 4でdecoder込み再評価）。

## 6. Phase 4: 誤発火削減 A〜J（`ABLATION_RESULTS.csv`, `FALSE_TRIGGER_ANALYSIS.md`）

primary=student9（標準decode F1最良 .4043）、secondary=CLAP（次点 .2479）。test（GT 610イベント/67分 + no-event 20分）:

| 手法 | test P | test R | test F1 | onset MAE | 重複率 | FA/min | no-event FA/min | BGM-only FA/min |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A 単発閾値0.5 | .130 | .384 | .194 | .919 | 49.6% | 20.09 | 27.65 | 32.75 |
| B クラス別閾値(val frame F1) | .014 | .392 | .027 | .917 | 54.0% | 244.71 | 304.10 | 213.75 |
| C 時間平滑化(k=5,thr.55) | .296 | .352 | .322 | 1.000 | 28.6% | 6.38 | 8.90 | 12.00 |
| D ヒステリシス(hi.5/lo.05,smooth5) | **.457** | .410 | **.432** | .860 | 2.0% | 4.38 | 4.60 | 4.00 |
| E onset/offset状態機械(smooth3,min.1) | .438 | .425 | .431 | .793 | 1.5% | 4.92 | 4.95 | 4.13 |
| F 同一イベント統合(merge .9s) | .439 | .421 | .430 | .798 | 1.5% | 4.88 | 4.95 | 4.13 |
| G 背景モデル(3s中央値β.4) | .493 | .349 | .409 | **.663** | 1.8% | 3.23 | **2.60** | 3.25 |
| H 適応閾値(energy gain.6) | .511 | .185 | .272 | 1.132 | 1.7% | 1.59 | 2.80 | 5.38 |
| I 軽量TCN(56.7k params,val学習) | .158 | .602 | .250 | .750 | 22.7% | 27.78 | 25.90 | 21.13 |
| **J 融合(student9 .3 + CLAP .7, G decoder)** | **.714** | **.610** | **.658** | 1.231 | **0.3%** | **2.22** | **2.60** | **1.38** |
| REF 全抑制（禁止・参考） | .000 | .000 | .000 | – | 0% | 0 | 0 | 0 |

- 閾値スイープ（A, thr .1→.9）: Recall .744→.053、no-event FA 119→0.71/min。**上げても誤発火を消し切れずRecallが破綻**。全抑制はF1 0で不採用。
- スイート別の弱点（J融合）: 反復音 Recall **.225 (27/120)**（merge_gap .9sが近接反復を吸収）、小音量 .720、突然音 .680、BGM+SFX .563。BGM-only FA 1.38/min、無音/雑音 **6.0/min**、会話+BGM 2.92/min、dialogue proxy 3.00/min。
- 単一モデル（Phase 4デコーダ適用）: student9 F1 .409（P .493/R .349, FA 3.23/min）；CLAP F1 .477（P .354/R .730, onset 1.39s）；AST F1 .279；YAMNet .228；PANNs .086。

## 7. Phase 5: 重要度・未知音・音声視覚融合（`AUDIO_VISUAL_FUSION_REPORT.md`）

- 重要度は観測可能な音響クラスのみ（urgent: 警告/危険/泣き/叫び、positive: 笑い/拍手）。**内心・感情の断定なし**。win/lose jingleは実データ不在で未検証。
- クリーンESC-50（taxonomy 10 active）: CLAP top1 .9775 / macro-F1 .9671 / ECE .0303 / important AUROC .9951、AST .9363 / .8874 / .0557 / .9929、YAMNet .905/.864/.284、student9 .789/.691/.055。ただし線形プローブのAST/CLAPはimportant binary確率が飽和（閾値0.5でP .20/R 1.0）で、AUROC・ECEで評価すべき。
- イベント重要度（test stress、GT important 167/urgent 152/positive 15）: CLAP important P .327/R .773/F1 .459（FA 3.07/min）、student9 P .481/R .371/F1 .419（FA .75/min）、AST .280、YAMNet .270、PANNs .087。positiveは全モデル低性能（F1 .05–.29）。
- 音声×視覚融合（**合成スクリプト視覚キュー**、実映像ではない、test 550シナリオ）: 視覚のみ P .949/R .204/F1 .336。student9音声 P .928/R .229/F1 .367、衝突130件中 **44.6% abstain**（fused=audioと同一のハード判定、10.5% abstain）。YAMNet音声 P .868/R .480/F1 .618、衝突200件中12.0% abstain（fused同一、4.4% abstain）。融合は再現率を上げず、**衝突時の棄権（安全装置）を増やす**役割。Stage 9統合参照: 音響重要保持 .090（visual .986/OCR .958）、音響Recall 0/.167/.125、window FA ~23/min。
- 音響欠落ゲート: `audio_available<0.5 → audio寄与0, visual不変` をPython 6ケース・Java 8ケース（`--gate-test`）で確認、融合シミュレーションでも `fused==visual_only`・音響トリガー0。

## 8. Phase 6: 会話タイミング・VAD・ASR共存（`CONVERSATION_TIMING_REPORT.md`）

- 合成会話24本（571.2秒、114ターン、clean/BGM0/+3dB）。**Silero VAD v5** はBGM下で seg F1 .775–.822、frame F1 ~.89–.91、長い間検出 .86–1.00、短い間 .50–.75。状態機械併用でBGM+3dBの短い間検出 .70→.75、フレームPrecision +2–4pt。**SoundWindow(-49dB)** はBGM0dBで seg F1 .281（clean .894から崩壊）、短い間 .313、長い間 .214。
- barge-in: naive any-pause（Silero状態機械）はトリガー142（GT発話中48、playback中68、短い間23）。**safe user-gap（ユーザー発話後0.4s静寂+0.2s再確認）** はトリガー26、短い間0、応答機会20/21（.952）、GT発話中6（BGM下のVAD取りこぼし）、playback誤6。SoundWindow safeは誤0だが応答11/21と機会損失。
- 役割: チャネルメタデータ（mic/playback）ありならユーザー応答カバレッジ .952・playback誤0。音響のみでは unknown 棄権（応答0）。Android AudioPlaybackCapture / DRMは未検証。
- ASR共存（SenseVoice int8 `language=auto`、FLEURS 15×3言語+台湾TTS 15=60クリップ×3条件）: `noVAD` = `vad_gate_full`（clean .1516 / BGM0 .1689 / BGM+3 .1801、ja .112/en .051/zh .065 at clean）。`vad_segment` は .1693/.2374/.2626に悪化。非音声ストレス（24クリップ）: 幻覚 **100% → 4.17%**（BGM 0%、雑音0%、非音声効果音1/8）。
- 台湾華語TTS CER .3784（参考値、繁体字/簡体字表記差と合成音声の影響、実話者未検証）。

## 9. Phase 7: モバイル蒸留・モデル比較（`MODEL_COMPARISON.csv`, `ANDROID_INTEGRATION_HANDOFF.md`）

- 判定: 教師CLAPのevent F1 .4767 vs 既存最良student9 .4088（advantage **+.0679** ≥ margin .02）→ KD学習を実施（CLAPのクリップsoft+hard frameで2,200クリップ、3,200 steps）。
- **TinyTCNStudent**（220,578 params、fp32 882,312 B、INT8 ONNX **239,841 B**）: test P .331 / R .274 / **F1 .300** / onset 1.398s / 重複12.6% / FA 4.71/min / BGM-only 9.63/min。**既存student9（F1 .409）・CLAP（.477）に劣るため不採用**。INT8 ONNX量子化パリティ max diff .0347 / mean .00175、CPU 3.92ms/clip（host）、torch GPU .1ms/clip（batch16）。ONNX exportは動的batch対応（opset17）。
- 既存student9（597,706 params, 2.37MB, 研究限定）が軽量単体最良。YAMNet+521→50線形プローブ（26,100 params, ~0.1MB fp32）はAndroid既存YAMNetに載る候補だが、Phase 4 G decoderで F1 .228・FA 33/minとイベント検出は弱い（クリーン top1 .828）。
- 既存Android YAMNet 12グループヒューリスティックは引用値のみ（ESC-50 8クラス Macro-F1 .906/.808、Stage 9統合 audio Recall 0–.167 / FA ~23/min）。
- 純Java `AcousticEventStateMachine`（ソースのみ、0Bモデル）はPythonと完全パリティ（テスト2/2）。`applyAudioGate`/`combineWithVisual` で音声欠落契約を実装。
- **≤10MB目標**: どの候補もモデル合計は10MB以下（YAMNet 4.13MB、Silero VAD 2.2MB、student9 2.37MB、TinyTCN INT8 0.24MB）。ただし精度目標は未達。**YAMNet再利用はクリーン分類では強いがイベント検出はstudent9に劣る**。商用パスはYAMNet+純Java状態機械、研究パスはstudent9（将来student9再学習）を推奨。

## 10. Phase 8: 30/60/120分連続混合音響（`CONTINUOUS_AUDIO_REPORT.md`）

- 合成連続WAV（test素材のみ、60秒ブロック: event/speech/bgm_only/noise_silence/unknown）。30分=GT 49イベント/29発話/5未知、60分=93/58/10、120分=192/62/40。
- 最良は **student9**: 30分 P .565/R .265/F1 .361/onset .928s/重複0%/FA .33/min/長期FA .067/min/BGM-only 0/発話中 .52/min/未知音全クラス棄権100%・重要誤発火なし100%（n=5）。60分 F1 .183（R .140, 長期FA .897, 重複13.3%）。120分 F1 .353（R .307, 長期FA .869, 重複4.8%, BGM-only 1.19/min）。
- CLAP 30分 F1 .396（P .404/R .388, onset 2.457s, 重複32.1%, 長期FA 1.53, 発話中6.21/min, 未知音全クラス棄権0%）。AST 30分 F1 .287（onset 1.85s, 発話中15.5/min）。YAMNet F1 .148–.180（発話中6–25/min, FA 8–11/min）。PANNs F1 .077–.087（Recall .69–.90だがFA 24–30/min, 発話中79–85/min）。TinyTCN F1 .142/.172/.248。
- **全モデル・全時間で targets_all_passed=false**。FA≤2/minはstudent9/CLAPで満たすが、Recall≥.8・Precision≥.8・onset≤.4s・長期BGM≤.5/min（30分以外）・重複≤5%（60分）を満たせない。
- ASRセッション内チェックは **セッション合成の不具合（FLEURS先頭無音未トリムで文が途中で切れる）** によりCER .678と過大評価 → 証拠として不採用。ASR品質はPhase 6の管理条件（.1516→.1801、幻覚4.17%）を正とする。連続セッションASRは未検証。

## 11. 目標達成状況一覧（Phase 8, 最良候補 vs 目標）

| 目標 | 目標値 | student9 30分 | student9 60分 | student9 120分 | CLAP 30分 | 達成 |
|---|---:|---:|---:|---:|---:|---|
| 重要イベント Recall | ≥ .80 | .265 | .140 | .307 | .388 | **未達** |
| 重要イベント Precision | ≥ .80 | .565 | .265 | .416 | .404 | **未達** |
| 誤発火 | ≤ 2回/分 | 0.33 | 0.57 | 0.67 | 0.63 | 条件付き達成（低Recall） |
| 長期BGM/背景 | ≤ 0.5回/分 | 0.067 | 0.897 | 0.869 | 1.533 | 30分のみ |
| onset MAE | ≤ 0.40s | 0.928 | 0.426 | 0.559 | 2.457 | **未達** |
| 同一音多重発火率 | ≤ 5% | 0.0% | 13.3% | 4.8% | 32.1% | 30/120分のみ |
| ユーザー発話中の不要発話抑制 | 低減 | 0.52/min | 1.29/min | 0.97/min | 6.21/min | 低Recallのため評価不十分 |
| 未知音棄権 | 改善 | 100% (n=5) | 50% (n=10) | 60% (n=40) | 0% (n=5) | 不安定・不十分 |
| 既存ASR品質維持 | 維持 | Phase 6で確認（clean .1516、幻覚4.17%） | — | — | — | Phase 6管理条件のみ |

## 12. 失敗事例・限界（`FAILURE_CASES.json` 全22件）
- **モデル/デコード**: 窓教師のonsetぼけ(F01)、フレームプローブのジッタ(F02)、フレームF1校正の失敗(F03)、適応閾値の再現率崩壊(F04)、val内学習TCNの汎化不足(F05)、融合のBGM/雑音/会話誤発火(F06)、反復音Recall不足(F07)、小音量未達(F08)、未知音棄権不足(F09)、win/lose jingle未検証(F10)。
- **会話/ASR**: 短い間のBGM下検出低下(F11)、barge-in時のVAD取りこぼし(F12)、音響のみの役割判定不能(F13)、VAD区間デコードのCER悪化(F14)、VADなし幻覚100%→ゲート後も非音声効果音1/8通過(F15)、台湾華語データ制約(F16)、ASRセッション合成の不具合(F21)。
- **蒸留**: 教師優位があったが小モデルKDが既存ベースライン未達(F17)、CLAPクリップsoftラベルの時間情報欠如(F20)、TinyTCN INT8自体は量子化・速度OKだが精度不足。
- **検証・ライセンス**: Android実機・実ゲーム/アニメ音声・AudioPlaybackCapture/DRM未検証のドメインギャップ(F18)、ESC-50 CC-BY-NC由来の重み・SenseVoiceモデルライセンス制約(F19)。

## 13. 成果物一覧
必須: `FINAL_REPORT.md`（本ファイル）, `OSS_AUDIO_SURVEY.md`, `DATASET_MANIFEST.json`, `AUDIO_TEACHER_COMPARISON.csv`, `MODEL_COMPARISON.csv`, `ABLATION_RESULTS.csv`, `FALSE_TRIGGER_ANALYSIS.md`, `CONTINUOUS_AUDIO_REPORT.md`, `CONVERSATION_TIMING_REPORT.md`, `AUDIO_VISUAL_FUSION_REPORT.md`, `ANDROID_INTEGRATION_HANDOFF.md`, `LICENSE_AUDIT.md`, `FAILURE_CASES.json`, `CU_USAGE.md`, `REPRODUCE.md`, `PROGRESS.md`, `RESEARCH_STATE.json`, `SHA256SUMS.txt`。
追加: `PRIOR_RESEARCH_REUSE.md`, `RESEARCH_PLAN.md`, `results/*.json`, `gpu/*.py`, `scripts/export_csvs.py`, `scripts/gen_sha256sums.py`, `scripts/check_artifacts.py`, `scripts/java/AcousticEventStateMachine.java`, `tests/test_stage11_common.py`, `tests/test_state_machine_parity.py`, `tests/test_suite_helpers.py`, `inputs/prior/*`（既存研究参照コピー）, `weights/tiny_student_int8.onnx`（研究用・非商用、不採用成果物）。

## 14. 再現性
`REPRODUCE.md` の手順で、データ・モデルの再取得からPhase 2〜8の実行、CSV生成、テスト、SHA256検証まで再現できる。結果JSONは `results/` に保存。ユニットテストはローカルで `tests/test_stage11_common.py`（4/4）、`tests/test_state_machine_parity.py`（2/2）、`tests/test_suite_helpers.py`（2/2）が通過。`scripts/check_artifacts.py` で必須成果物・SHA256・生メディア非混入を検査する。
