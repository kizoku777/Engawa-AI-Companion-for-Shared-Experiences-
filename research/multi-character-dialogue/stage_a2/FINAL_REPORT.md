# FINAL_REPORT — Engawa Stage A2（OSS-First 追加指示込み）

- 実施日: 2026-12-22 JST
- ブランチ: `research/multi-character-dialogue` / Stage A ベースライン `7af0417af0a36014837e0b8879abf4941d20d0b1`（Stage A 成果物は保存・未変更）
- 有料API: **0回 / $0**（追加購入なし）、main未マージ、公開リリースなし、Androidはdebug限定・既定OFF
- 独立監査: **未実施**（`handoff_required=true`、`handoffs/HANDOFF_NEON_A2*.md`）。人間評価は未実施（評価シートは空欄）。

## 1. エグゼクティブサマリ（正直な達成範囲）
- **実行したこと**: Stage A監査、OSS教師パイロット比較（Qwen2.5-7B/14B, Qwen3-8B）、Colab L4での実日本語会話 **4,032件**生成（有効3,892、train/dev/test 3,134/388/370、group重複0）、独立Judge **Qwen2.5-14B 180件**（合成）、本文ベース14品質モデル比較（sealed test 370）、人格・関係性・記憶選択・削除蒸留、TalkMatrix上流objective import実行、Distilabel上流Pipeline実行、DialogLab/Sotopiaローカル再現、自作レンダリング6ジャンルによる動的実況（5方式・加速仮想10h＋実時間30分）、再蒸留（quality/replan/memory ONNX）、自動反復3サイクル、Android debug opt-in品質学生＋全JVM回帰 **862 tests / 0 failed**、比較動画・長尺デモ、台帳・引継書。
- **未達・未実施（重要）**:
  - 会話生成規模は候補 **10,000件に未達（4,032件で終了）**。本実験5万・拡張10万〜30万は未実施。時間枠・セッション制約による。
  - 人間評価・実機Android計測（推論時間/メモリ/電力）、実API課金検証、実SQLite再起動削除、実画面/ASRは未実施。
  - 品質ラベルは教師のgood/bad生成条件であり、**人間の「面白さ」GTではない**。good同士の選好・面白さ順位は未学習。
  - 機能ターン制御の再蒸留は交互発話で飽和し改善を証明できず不採用。マルチタスク/時系列モデル、TRL本番学習、実機量子化は未実施。
  - LiveCC/VideoLLM-online/CharacterBench/TRL本番/vLLM/SGLangは監査・導入確認に留まり未実行。TalkMatrix上流フルシナリオ・LLM judgeは未実行。
- **CU/トークン**: Colab L4?????2.73 CU/h???271.07 CU??? **263.18 CU**?**??7.89 CU**???50CU???30CU???????????: `sessions` ???`usage` balance 263.18 / rate 0.00/hr / active assignments 0????? 2,381,931 tok / ?? 619,622 tok???Judge???????????????epoch?? 413,191 tok???dev/test 40,782/39,146 tok????3.41M tokens?10?????????????????????????????API 0?/$0?。詳細 `GPU_RESOURCE_LEDGER.json`, `TOKEN_USAGE_LEDGER.json`。50CU上限・30CU予備は遵守。

## 2. A2-0 Stage A 独立監査（`A2_0_AUDIT_REPORT.md`）
- データ漏洩・未来漏洩・削除漏出は数値上0。
- **McNemar件数の向きがStage A JSONで逆**だった: turn MLP-only 162 / rule-only 19（p=1.79e-29）、replan MLP-only 192 / rule-only 11（p=7.57e-44）。p値は対称のため不変。A2では正しい向きで記載し、Stage Aファイルは保存。
- authored oracle は同一42特徴からラベル決定（scenario多数決のみで test acc 0.796）→ 過剰適合・循環。実会話能力ではない。
- Stage A rule は簡易Python近似で、実 Engawa `SpontaneousSpeechGate`（22特徴・3クラスMLP＋ガード）とは別物。
- 模擬実況は33テンプレート（平均11.3文字）依存。容量(ONNX KB/INT8圧縮率)と実速度を混同していた（ローカルCPU計測 FP32 0.101ms vs INT8 0.271ms/64batch、Android未計測）。

## 3. A2-1 教師選定（`A2_1_TEACHER_SELECTION.md`）
| モデル | 量子化/batch | JSON成功率 | tok/s | peak VRAM | 判定 |
|---|---|---:|---:|---:|---|
| Qwen2.5-7B-Instruct | 4bit/6 | 0.125 | 71.5 | 5.87GB | 崩れ・英語混入で不採用 |
| Qwen2.5-7B-Instruct | bf16/3 | 0.208 | 35.0 | 14.37GB | 不採用 |
| Qwen3-8B | 4bit/6 | 0.833 | 59.8 | 6.48GB | 候補 |
| **Qwen3-8B** | **4bit/24** | **0.972** | **129.4** | **7.77GB** | **採用**（本生成batch48で約160〜179 tok/s、parse 93〜98%） |
| Qwen2.5-14B-Instruct | 4bit/16 | 0.778 | 64.2 | 11.35GB | 丁寧調・低速で不採用（独立Judgeに採用） |
- すべてApache-2.0。Gemma-3はgated manualのため不採用。ライセンス不明(sarashina 등)は不使用。

## 4. A2-2 データ（`JAPANESE_DIALOGUE_DATASET_CARD.md`）
- 教師生成 4,032件、parse成功 3,895(96.6%)、exact重複1・near重複2除去、有効 **3,892**（train 3,134 / dev 388 / test 370）。20シナリオ・10ペア・4関係性・day 1〜180・共有記憶、good 2/3・bad 1/3（8スタイル）。
- グループ(context_id)重複 0、全splitに20シナリオ・10ペア、削除/未来漏洩テスト設計。parse失敗137は隔離。
- 付随: unseen 360(352有効)、DialogLabターン 96(65有効、非交互率89.2%)、no-persona 32、replan教師ラベル576、独立Judge180。
- 限界: 10k/50k/拡張未達。good条件にも不適切・矛盾・人称揺れが混入。安全性/人間レビューなし。

## 5. A2-3 品質モデル・独立評価（`DIALOGUE_EVALUATION_REPORT.md`）
- 本文のみ入力（ラベル特徴なし）。devで選択、sealed test(n=370)は1回評価。
- **sealed test**: rule acc 0.8405 / pairwise 0.7888 / AUC 0.7900、TF-IDF logreg 0.8811 / 0.9310 / 0.9116、21特徴logreg 0.9486 / 0.9828 / 0.9789、e5-MLP 0.8865 / 0.9655 / 0.9539、ruri30m fine-tune **0.9703 / 0.9914 / 0.9890**、pairwise RankNet **0.9676 / 0.9957 / 0.9938**、Cross-encoder zero-shot 0.6541 / 0.4440 / 0.4540（不採用）。
- 独立Judge Qwen2.5-14B（180/180 parse）: good 3.479 vs bad 2.857（p=3.39e-7、good>bad率0.5575）。次元別 banter_fun 2.624 vs 1.952 など。Judge蒸留は train120→dev60 で Spearman 0.467（21特徴）/0.447(e5)/0.258(ruri)。
- 注意: 高精度は意図的bad条件の検出寄り。good同士の面白さ・人間GTは未評価。`human_eval/human_scoring_sheet.csv` 40件は空欄。

## 6. A2-4 人格・関係性（`CHARACTER_PERSONALITY_REPORT.md`, `RELATIONSHIP_LEARNING_REPORT.md`, `SOTOPIA_EXPERIMENTS.md`）
- 発話者A/B識別 test 0.7336（語尾・代名詞マスク後0.7319）、ペア識別 test 0.5757（chance0.10）、関係性4段階 test 0.3919（chance0.25）。
- 記憶選択（6択）test: MLP recall@1 **0.6063** / recall@4 **0.7795** / MRR 0.6972（ルールdev 0.4328）。
- 内輪ネタ場面の内輪語率1.000 vs 雑談0.000。意見対立0.940、訂正0.993、沈黙0.971、削除回避マーカー0.657。
- 既存Engawa `SharedDialogueMemory` で削除により派生2件・lookahead 1件破棄・再出現0。新規記憶DBなし。
- 関係性の発展・長期的ドリフトは弱い証拠のみ（別ペアcos 0.941 vs 同一ペア0.966）。「自然に発展した」とは主張しない。

## 7. A2-5 動的ゲーム実況（`MULTI_CHARACTER_COMMENTARY_REPORT.md`, `LATENCY_AND_API_OPTIMIZATION_REPORT.md`）
- 自作レンダリング6ジャンル（action/strategy/exploration/puzzle/narrative/unpredictable）＋HUD画素OCR（平均conf 0.9995、イベント一致120/120、人工画面限定）。理想イベント条件とレンダリング画面条件を分離。
- **加速仮想10時間**（6ジャンル×5方式×20分、合計600イベント、教師呼び出しバッチ化）: sequential は反応P50 0.361s・stale 0%、fixed_batch はP50 98.5s・stale 100%、screen_aware_batch P50 59.9s・stale 100%、lookahead_stream 0.480s・キャッシュhit 17/120、lookahead_distilled_replan 0.493s・キャッシュhit 3/120・抑制117。API換算proxy 0.76〜0.96円/仮想時間（実際のAPI費用0円）。
- レンダリング画面 sequential 2時間仮想: 120イベント、parse 1.0、画面整合proxy 0.4153（理想0.3700）、OCR conf 0.9995。
- **実時間30分連続**（壁時計）: ???????? **29.65?**?1779.1s?222/225?????642?????parse 0.9907???????P50 3.583s/P95 7.293s?API proxy 2.22??30.0?????????2??????Colab VM?????summary/??30????????????????????29.65?????????**30???????????????????** 10??????? `videos/commentary_10min_continuous_demo.mp4`?620???????????
- 比較動画: `videos/compare_stageA_template_vs_A2_teacher_30s.mp4`、`before_stageA_template_action_60s.mp4`、`after_A2_sequential_action_60s.mp4`、`after_A2_lookahead_distilled_replan_action_60s.mp4`、`commentary_10min_continuous_demo.mp4`（後述）。旧テンプレート vs 新教師生成、TTSなし。

## 8. A2-6 再蒸留（`DISTILLATION_REPORT.md`）
- Replan: dense MLP dev 0.8472 / **test 0.8194（macro F1 0.8054）** vs rule 0.3889、ONNX 14,144 bytes。A2-5方式Eの制御に使用。
- Quality: 上記。研究用RankNet/fine-tune＋軽量21特徴学生（ONNX 10,138 bytes、Android参照移植）。
- Memory ranker MLP ONNX 2,019 bytes、test recall@1 0.6063。
- Turn control: 通常データは交互発話99.8%で飽和（rule 0.9984 = MLP 0.9984）。非交互65会話ではTF-IDF logistic test 0.6875 < 交互rule 0.8047。→改善証明なし、不採用。
- 未実施: マルチタスク、時系列、TRL本番、実機量子化、未知ペルソナ分類の完全評価。

## 9. A2-7 自動反復（`A2_7_AUTO_ITERATION_REPORT.md`）
- dev_iter/fresh_devのみ（test非使用）。feature_mlp: dev_iter 0.9690→0.9922→0.9961、fresh_dev 0.9462→0.9538→0.9538で飽和停止。dev_iter過適合を確認し、無意味な反復を停止。
- 失敗例・カテゴリを `results/auto_iterate/failures_cycle*.json` に保存。新規データ生成を伴う能動学習ループは未実装。

## 10. OSS-First 再現（`PRIOR_RESEARCH_CROSSWALK.md`, `OSS_TECHNOLOGY_MATRIX.md`, `UPSTREAM_REPRODUCTION_REPORT.md`）
- **TalkMatrix** (MIT): 上流 `object_functions` をimport実行、多ターン掛け合い16セル178候補。上流greedy sum 0.6736→**0.7848**、品質logit平均 0.8337→0.8165。品質追加型は品質logit 1.0586/sum 0.6763。軽量蒸留学生は品質0.9763/sum 0.6166。トレードオフを明記。
- **Distilabel** (Apache-2.0): 上流 `Pipeline`/`LoadDataFromDicts`/`Step` 実行（train先頭500、499 kept、too_short 1）。
- **DialogLab** (MIT): 上流コード監査＋ローカルターン生成/制御再現（非交互89.2%、backchannel 19.5%、interrupt 8.1%、timing p50 250ms/p95 1200ms）。次話者予測は交互ルールに劣位。
- **Sotopia/Sotopia-π**: コード監査＋オフライン代替評価（上流API/Redis未実行）。
- **LiveCC/VideoLLM-online**: ライセンス/gated/重量依存のため未実行。CharacterBench/Judgeはライセンス未記載で不使用。vLLM/SGLang/TRLは監査・導入確認のみ（TRL本番学習なし）。Graphiti/AIRIは既存Engawa移植済みを再利用し重複開発せず。

## 11. A2-8 Android統合（`ANDROID_INTEGRATION_REPORT.md`）
- `DialogueQualityStudent.java`（21特徴ロジスティック、純Java）＋`MultiCharacterDialogueController.enableDebugQualityStudent`/`offerLookaheadGroupIfQuality`（既定OFF、無効時既存挙動不変）。
- JVM: `MultiCharacterDialogueTest` 8件、`MultiCharacterPrototypeWiringTest` 2件、**全JVM回帰 155 suites / 862 tests / 0 failed / 0 errors / 0 skipped（BUILD SUCCESSFUL 2m37s）**。tracked生成物は元に戻し差分なし。
- 実機計測・電力・実SQLite削除再起動・ASR/TTSは**未実施**。ONNXは研究用でAPK未搭載。大規模教師/埋め込みは端末へ入れない。

## 12. 計算資源・トークン・費用
- GPU/CU: ??271.07 CU???263.18 CU??? **7.89 CU** / ??50 CU???263.18 CU???30 CU???????? `active 0 / rate 0.00/hr / sessions none`???? `GPU_RESOURCE_LEDGER.json`?`logs/cu_usage_log.jsonl`?A100?HTTP 503???L4 22.03GB???????????
- ????????????????: ?? **2,381,931** / ?? **619,622**??????Qwen3-8B 4,032??????1,650,408 / ??458,804?main???unique token ID???1,084 / ??3,434??????unseen/turn/no-persona???186,388/??76,046?replan???????142,338/??16,138???Judge???????111,706/??12,036?????291,091/??56,598?virtual+rendered+realtime??????? `TOKEN_USAGE_LEDGER.json`?
- ?????????: train corpus 3,134????323,735 tokens?unique, Qwen tokenizer??neural fine-tune?ruri-v3-30m?2,000??2epoch???? **413,191** tokens????????????split????403,663 tokens??? dev 388????40,782 tokens / test 370????39,146 tokens?sealed test??1????????? **?3.41M tokens**?10??????????????????????????
- API proxy??: ????cache-miss $0.15/1M???$0.60/1M?165?/USD???????? **?120.3?**??????? **0?**???API 0???`API_COST_REPORT.md` ???
- ?????: Colab??????2?????2.6????2???32???????????????1???realtime??/??summary?????2???????JSONL?45???????????29.65?????CU????????????????????
- 有料API 0回/$0、追加購入なし。1Bトークン目標は上限目安であり達成目的にしていない（実使用ははるかに少なく、失敗・無意味な反復で消費しない方針）。

## 13. 成果物一覧・再現
- 再現: `REPRODUCE_STAGE_A2.md`
- ドキュメント: 本ファイル、`PRIOR_RESEARCH_CROSSWALK.md`, `OSS_TECHNOLOGY_MATRIX.md`, `UPSTREAM_REPRODUCTION_REPORT.md`, `LICENSE_AUDIT.md`, `A2_0_AUDIT_REPORT.md`, `A2_1_TEACHER_SELECTION.md`, `DIALOGUE_EVALUATION_REPORT.md`, `JAPANESE_DIALOGUE_DATASET_CARD.md`, `TALKMATRIX_EXPERIMENTS.md`, `DIALOGLAB_EXPERIMENTS.md`, `SOTOPIA_EXPERIMENTS.md`, `LIVECC_EXPERIMENTS.md`, `CHARACTER_PERSONALITY_REPORT.md`, `RELATIONSHIP_LEARNING_REPORT.md`, `DISTILLATION_REPORT.md`, `A2_7_AUTO_ITERATION_REPORT.md`, `MULTI_CHARACTER_COMMENTARY_REPORT.md`, `LATENCY_AND_API_OPTIMIZATION_REPORT.md`, `ANDROID_INTEGRATION_REPORT.md`, `PROGRESS.md`, `RESEARCH_STATE_A2.json`, `GPU_RESOURCE_LEDGER.json`, `TOKEN_USAGE_LEDGER.json`, `SHA256SUMS.txt`
- コード: `scripts/*.py`, Android `DialogueQualityStudent.java` + controller/test変更
- データ/モデル/結果/動画/ログ: `data/`, `models/`, `results/`, `videos/`, `logs/`, `human_eval/`, `handoffs/`

## 14. 未完了・オーナー判断・Neon引継ぎ
- 実機Android（推論時間/メモリ/電力/発熱）、実API課金検証、人間評価、Neon独立監査は未実施。
- 10k/50k/拡張データ、good同士の面白さ選好、実画面OCR/LiveCC系、実時間ネットワーク遅延、TRL本番学習、端末量子化は将来課題。
- mainマージ・既定ON・公開リリース・大規模モデル/外部サービス追加はオーナー承認待ち。`handoff_required=true` を維持する。
