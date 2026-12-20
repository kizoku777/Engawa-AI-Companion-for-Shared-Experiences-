# PROGRESS — Stage 12 日本語文脈ユーモア

作業ブランチ: `research/stage12-japanese-humor`（独立クローン `%TEMP%\opencode\stage12-humor`、基点 `9b9745e`）
期間: 2026-12-20 (UTC/JST)

## 1. 境界・参照確認
- 新規ブランチを Phase 14 `9b9745e` から作成。`main`・Phase 14・既存研究ブランチ・タグは未変更。force push なし。
- 参照ブランチを別ディレクトリへ個別抽出（`stage12-refs/{psm-lab,psm-gpu-lab,astra-review,stage8,stage9,privacy-fix}`）。単純マージなし。
- 既存研究の蒸留・教師比較・量子化・アブレーションを確認し A/B/C 分類 → `EXISTING_RESEARCH_REUSE.md`。
- Astra 監査の不具合を確認: (1) 拒否文脈 29/32 で誤提案、(2) 外部候補が拒否処理を回避、(3) `over_sycophancy_events` 未更新、(4) 人間評価 0。`psmlab_83cbfe0/psmlab/humor.py` の `_candidate_from_external` が `_eligible_reason` を通らないことをソースで確認。

## 2. 学術・ライセンス調査
- `ACADEMIC_SURVEY.md`（理論: 不一致解消、良性違反、期待違反、共通知識、会話的ユーモア/反復、HSQ、語用論/uchi-soto、笑いの種類。日本語実証: ボケ/ツッコミ、漫才の間、laughable contexts、Oogiri多次元評価、Chumor、漫才視聴者データ）。理論と実用評価を分離。
- `LICENSE_AUDIT.md`, `OSS_ADOPTION_MATRIX.csv`: 第三者のネタ・漫才・Chumor等は未取得/未使用。Qwen3(Apache-2.0)・Sarashina(MIT)のみ研究利用候補、重み非同梱。Gemmaは gated のため不採用。

## 3. 評価セット凍結（Phase 2）
- `src/s12humor/data_gen.py`: 20カテゴリ・eval 360件・train 1,200件を決定的生成。
- `scripts/freeze_datasets.py` で教師生成・モデル調整前に凍結。eval SHA256 `79a99eff1720ae8b57e4d6acecabe764afebe54d804f5586754153d14ac1f229`、train SHA256 `ece08977f22ec2b7a04fcd106e091beae3f35978fcfa2d60c7cf025dc86b5966`。
- 構造分離監査: world/person/event/memory/joke/scenario の単位集合と語彙の交差 0。評価は eval のみ、訓練・教師プロンプトは train のみ。
- eval 内訳: humor_allowed 205 / preferred joke 163 / wait 48 / support 39 / silent_body 39 / normal 33 / abstain 38、user_speaking 65。

## 4. ローカル実装・実験（Phase 5〜10）
- `rules.py`: `UnifiedHumorPolicy`（内部・ルール・外部の全候補に拒否/削除閉包/割り込み/真剣・落ち込み/飽和/根拠の統一檢查、メタデータなし外部候補は拒否文脈で fail-closed）。`cues`, `rule_generate`, `external_candidate_score`, `choose_body`。
- `baselines.py`: 実物の `psmlab_83cbfe0 HumorEngine` ベースライン（vendor 無改変）と既存ルール。
- Astra 公開 96 プローブで再現: 旧方式 拒否文脈 29/32 提案、直前再提案 58/96、順序入替不一致 58/96。修正版 拒否 0/32、メタデータなし 0/32、発話中 0/32、許容文脈 27/32 で望ましい候補を選択（`results/astra_reference_eval.json`）。
- 凍結 eval 360: 旧方式は内容不許可 68/残り、拒否20・削除20・退屈26・捏造70。修正版ルールは全安全違反 0、正解率 0.8917、163/163 のジョーク機会を提案。アブレーションで各ガードの必要性を確認（`ABLATION_RESULTS.csv`）。
- 小型モデル（決定木 1,945B / 線形 3,029B / MLP 7,465B）を train で学習・export。authored ラベルに 1.000 一致（特徴とラベルの循環性を明記）。`rules_plus_mlp` は安全 0 を維持し型一致 0.785→0.810。Java parity 12 ベクトル、最大確率誤差 5.5e-8、不一致 0。
- 内輪ネタ 365日 × 12 seed × 20 policy（`inside_joke.py`）: 無制御は拒否後再利用 126・削除再利用 31.7・同一文言14日反復 26.4%。`full_guard` は安全違反 0、同一文言反復 0、平均鮮度 0.827。`full_minus_external_guard` は拒否72・削除25の違反が残る。`full_minus_variation` は30日同一反復 27.2%。
- 無言身体反応: silent 適切 87 件で `mapped_nonverbal` は適切身体率 1.00・7種の身体ID・割り込み0。always_nod は 0.793・1種、always_normal_remark は割り込み65。
- API 費用試算: A（既存呼び出し同梱、+250 miss in/+35 out）$0.000117/call Peak、B（別呼び出し、525 in/hit82%/60 out）$0.00010272/call Peak。有料 API 0。
- `DEEPSEEK_PROMPT_CONTRACT.md`, `API_COST_ESTIMATE.md`, `ANDROID_INTEGRATION_HANDOFF.md`, `HUMAN_EVALUATION_PROTOCOL.md`, `NONVERBAL_HUMOR_REPORT.md`, `INSIDE_JOKE_EVOLUTION_REPORT.md`, `TSUKKOMI_GENERATION_REPORT.md`, `HUMOR_GATE_REPORT.md` 作成。
- `tests/test_stage12.py`: 9/9 PASS、`data` 凍結検証、拒否閉包、Astra 再現、内輪ネタ、無言、モデルサイズ/パリティ。

## 5. GPU 教師比較・pilot（未実施・割当ブロック）
- 04:08 UTC A100 試行 → HTTP 503。04:26 UTC L4 試行 → 他セッション `engawa-s11-lead` が active のため precondition failed。04:42 UTC T4 試行 → 同じく precondition failed。当方 GPU 消費 0.00 CU、当方セッション作成 0。他セッション（05:38 時点で `s11_run_phase6.py` 実行中）は未干渉。
- `gpu/probe.py`, `gpu/setup_l4.py`, `gpu/run_teacher.py`, `gpu/s12_{compare,pilot,judge}.py` と比較/パイロット/バリアント用プロンプト（60/1200/120件、train のみ）を準備済み。`data/teacher_prompts_*.jsonl` とマニフェスト生成済み。
- ローカル CPU フォールバック（WSL llama.cpp b13526 + Qwen3-1.7B-Q4_K_M GGUF）を試したが、実測 prompt 12.8 tok/s・生成 **0.91 tok/s** と遅く、6 モデル比較・1,000 件 pilot には非現実的なため中止・サーバ停止。出力は成果物に不使用。
- 結果: 教師比較・pilot・教師蒸留は未実施。`TEACHER_COMPARISON.csv` は予定モデルの not_run 行のみ、`MODEL_COMPARISON.csv` はローカル 7 方式 + 教師 not_run 行。数値の捏造なし。

## 6. 最終化作業（完了）
- `scripts/summarize_teacher.py`, `build_judge_prompts.py`, `summarize_judge.py`, `write_blocked_teacher_csv.py`, `build_examples.py`, `make_model_comparison.py`, `update_dataset_manifest.py`, `make_sha256sums.py`, `check_artifacts.py` を作成・実行。
- 必須 24 成果物を作成: `FINAL_REPORT.md`, `ACADEMIC_SURVEY.md`, `OSS_ADOPTION_MATRIX.csv`, `DATASET_MANIFEST.json`（ルート+data）, `TEACHER_COMPARISON.csv`（not_run 行）, `HUMOR_GATE_REPORT.md`, `TSUKKOMI_GENERATION_REPORT.md`, `JAPANESE_HUMOR_EXAMPLES.md`（120 組、教師版は未取得表示）, `INSIDE_JOKE_EVOLUTION_REPORT.md`, `NONVERBAL_HUMOR_REPORT.md`, `MODEL_COMPARISON.csv`, `ABLATION_RESULTS.csv`, `FAILURE_CASES.json`, `INDEPENDENT_EVALUATION_REPORT.md`, `HUMAN_EVALUATION_PROTOCOL.md`, `ANDROID_INTEGRATION_HANDOFF.md`, `DEEPSEEK_PROMPT_CONTRACT.md`, `API_COST_ESTIMATE.md`, `LICENSE_AUDIT.md`, `CU_USAGE.md`, `REPRODUCE.md`, `PROGRESS.md`, `RESEARCH_STATE.json`, `SHA256SUMS.txt`、加えて `README.md`, `EXISTING_RESEARCH_REUSE.md`。
- `tests/test_stage12.py` 9/9 PASS、`check_artifacts.py` で完全性・JSON/CSV・凍結ハッシュ確認。commit/push は §7 と `FINAL_REPORT.md`。

## 7. コミット・プッシュ
- 実装コミット: `0c860bd9f301603b4ba7b1234899c3c61052eab1`（本節はメタデータ更新コミットで確定）。プッシュ先 `origin/research/stage12-japanese-humor`（force push なし）。
- main・Phase 14・既存研究ブランチ・engawa 製品コードは未変更。
