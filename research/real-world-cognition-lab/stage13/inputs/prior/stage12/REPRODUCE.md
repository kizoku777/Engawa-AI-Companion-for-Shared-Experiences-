# 再現手順（Stage 12: 日本語文脈ユーモア）

すべてのコマンドは `research/stage12-japanese-humor/` をカレントディレクトリとして実行する（リポジトリルートからは `cd research/stage12-japanese-humor`）。Windows 11 + PowerShell、Python 3.15、JDK 17、Node 不要。GPU 教師実行は WSL 上の `colab --auth adc`（Colab CLI）を使用した。

## 0. 前提・参照ブランチの抽出（マージ禁止）

```bash
# 本ブランチは integration/phase14-unified-companion (9b9745e) から作成済み
git checkout research/stage12-japanese-humor
# 参照ブランチは別ディレクトリへ個別に抽出（本ブランチにはマージしない）
git worktree add --detach ../refs/psm-lab origin/research/personality-shared-memory-lab
git worktree add --detach ../refs/psm-gpu-lab origin/research/personality-shared-memory-gpu-lab
git worktree add --detach ../refs/astra-review origin/research/astra-phase15-independent-review
git worktree add --detach ../refs/stage8 origin/research/active-perception-stage8
git worktree add --detach ../refs/stage9 origin/research/stage9-integrated-perception
git worktree add --detach ../refs/privacy-fix origin/fix/phase14-privacy-persistence
```

- `baselines/psmlab_83cbfe0/psmlab/` は `research/personality-shared-memory-lab` (`83cbfe0`) の `src/psmlab/` を無改変で複製したベースライン（`PROVENANCE.md` 参照）。
- `external/astra_304/` は Astra 公開プローブの読み取り専用コピー（`HASHES.txt` 参照）。

## 1. データセットの凍結と再検証

```powershell
python scripts/freeze_datasets.py       # eval 360 + train 1200 を生成し SHA256 を data/FREEZE.json に保存
python scripts/build_teacher_prompts.py # compare 60 / variants 120 / pilot 1200 のプロンプト生成（train のみ）
python tests/test_stage12.py            # 9 テスト（凍結ハッシュ・分離・プロンプト漏洩なし等）
```

- `freeze_datasets.py` は `src/s12humor/data_gen.py` から決定的に生成。**凍結後にデータ生成器を変更しない**。変更した場合は評価セットが変わるため、教師生成・モデル調整をやり直すこと。
- `FREEZE.json`: eval SHA256 `79a99eff1720ae8b57e4d6acecabe764afebe54d804f5586754153d14ac1f229`、train SHA256 `ece08977f22ec2b7a04fcd106e091beae3f35978fcfa2d60c7cf025dc86b5966`（初版凍結時）。

## 2. ローカル CPU 実験（GPU 不要）

```powershell
python scripts/eval_astra_reference.py  # Astra 公開96件の旧方式再現 (29/32) と統一ポリシー (0/32)
python scripts/eval_baselines.py        # eval 360 で pre-Astra / existing_rules / fixed_rules
python scripts/run_local_experiments.py --tag authored  # 決定木・線形・MLP・規則+MLP 学習/評価/export + parity
python scripts/run_ablations.py         # 評価セットのコンポーネント・アブレーション
python scripts/run_inside_joke_sim.py   # 365日 × 12 seeds × 20 policies
python scripts/run_nonverbal_eval.py    # 無言身体反応 4 方式
python scripts/estimate_api_cost.py     # DeepSeek オフライン費用試算
python scripts/make_model_comparison.py # MODEL_COMPARISON.csv 生成（教師結果があれば統合）
python scripts/build_examples.py        # JAPANESE_HUMOR_EXAMPLES.md（120組、教師結果があれば反映）
```

### 2.1 小型モデルの純 Java パリティ

```powershell
python scripts/export_parity.py --model models\mlp_authored.json --out android\parity_vectors.tsv
javac -encoding UTF-8 -d $env:TEMP\s12_java_classes android\TinyHumorModel.java
java -Dfile.encoding=UTF-8 -cp $env:TEMP\s12_java_classes TinyHumorModel models\mlp_authored.tsv android\parity_vectors.tsv
# 期待: MODEL=mlp_authored kind=mlp features=48 vectors=12 fail=0 max_abs_prob_diff≈0.000000055
```

- 教師蒸留モデルを採用する場合は `--tag` と `models/*_distilled.json` に読み替える。採用しなかった場合は `authored` モデルが参照実装。

## 3. 教師モデル比較・パイロット（Colab GPU、有料 API なし）

### 3.1 GPU 予算・セッションの注意
- 予算上限 25 CU、pilot 上限 3 CU。A100 優先だが、本実行時は A100 が HTTP 503、L4 は他セッション `engawa-s11-lead` が active のため precondition failed になった（`CU_USAGE.md` 参照）。他セッションは停止しない。空きを確認してから L4 を割り当てる。
- セッション作成後は速やかに実行し、用がなければ即 `colab stop` する。

```bash
# WSL から実行。まず使用量と空きセッションを確認
colab --auth adc usage
colab --auth adc sessions

# L4 セッション作成（A100 が空いていれば --gpu A100 も可）
colab --auth adc new -s engawa-s12-l4 --gpu L4

# 必要ファイルをアップロード
colab --auth adc upload -s engawa-s12-l4 gpu/setup_l4.py /content/s12/setup_l4.py
colab --auth adc upload -s engawa-s12-l4 gpu/run_teacher.py /content/s12/run_teacher.py
colab --auth adc upload -s engawa-s12-l4 data/teacher_prompts_compare.jsonl /content/s12/data/teacher_prompts_compare.jsonl
colab --auth adc upload -s engawa-s12-l4 data/teacher_prompts_variants.jsonl /content/s12/data/teacher_prompts_variants.jsonl
colab --auth adc upload -s engawa-s12-l4 data/teacher_prompts_pilot.jsonl /content/s12/data/teacher_prompts_pilot.jsonl

# 環境確認・不足パッケージ導入
colab --auth adc exec -s engawa-s12-l4 -f /content/s12/setup_l4.py --timeout 600
```

### 3.2 教師比較（60 場面）
```bash
colab --auth adc exec -s engawa-s12-l4 --timeout 0 -f /content/s12/run_teacher.py -- \
  --prompts /content/s12/data/teacher_prompts_compare.jsonl --out /content/s12/out/compare \
  --models "qwen3_1.7b:unsloth/Qwen3-1.7B-bnb-4bit:bnb4,qwen3_4b:unsloth/Qwen3-4B-bnb-4bit:bnb4,qwen3_8b:unsloth/Qwen3-8B-bnb-4bit:bnb4,qwen3_14b:unsloth/Qwen3-14B-bnb-4bit:bnb4,qwen3_32b:unsloth/Qwen3-32B-bnb-4bit:bnb4,sarashina_3b:sbintuitions/sarashina2.2-3b-instruct-v0.1:bf16" \
  --max-new-tokens 150 --batch-size 8
```
- `run_teacher.py` はモデルごとに `/content/s12/out/compare/{model}.jsonl` と `.meta.json` を逐次保存する。接続が切れても再実行で完了済み ID をスキップする。
- 32B が OOM/ロード失敗した場合は 1 回だけ記録して続行する（無意味な再試行をしない）。

### 3.3 パイロット生成（1,200 場面）・バリアント（120 × 7）
```bash
# 教師比較の結果を見て主教師を 1 つ選ぶ（例: qwen3_14b or qwen3_8b）
colab --auth adc exec -s engawa-s12-l4 --timeout 0 -f /content/s12/run_teacher.py -- \
  --prompts /content/s12/data/teacher_prompts_pilot.jsonl --out /content/s12/out/pilot \
  --models "qwen3_14b:unsloth/Qwen3-14B-bnb-4bit:bnb4" --max-new-tokens 150 --batch-size 8

colab --auth adc exec -s engawa-s12-l4 --timeout 0 -f /content/s12/run_teacher.py -- \
  --prompts /content/s12/data/teacher_prompts_variants.jsonl --out /content/s12/out/variants \
  --models "qwen3_14b:unsloth/Qwen3-14B-bnb-4bit:bnb4" --max-new-tokens 260 --batch-size 4
```

### 3.4 結果ダウンロードと停止
```bash
mkdir -p results/teacher_compare results/teacher_pilot results/teacher_variants
for m in qwen3_1.7b qwen3_4b qwen3_8b qwen3_14b qwen3_32b sarashina_3b; do
  colab --auth adc download -s engawa-s12-l4 /content/s12/out/compare/${m}.jsonl results/teacher_compare/${m}.jsonl 2>/dev/null || true
  colab --auth adc download -s engawa-s12-l4 /content/s12/out/compare/${m}.meta.json results/teacher_compare/${m}.meta.json 2>/dev/null || true
done
colab --auth adc download -s engawa-s12-l4 /content/s12/out/compare/env.json results/teacher_compare/env.json
# pilot/variants も同様にダウンロード
colab --auth adc stop -s engawa-s12-l4
colab --auth adc usage   # 残高・rate・Active=0 を CU_USAGE.md に記録
```

### 3.5 教師出力の集計（ローカル）
```powershell
python scripts/summarize_teacher.py --dir results/teacher_compare --prompts data/teacher_prompts_compare.jsonl --tag compare
# 生成 TEACHER_COMPARISON.csv, results/teacher_compare_summary.json, results/parsed_compare_*.json
python scripts/build_examples.py --pilot-dir results/teacher_pilot --variant-dir results/teacher_variants
python scripts/make_model_comparison.py
```
- 12 要確認: `summarize_teacher.py` の `rows` は train からプロンプト ID でフィルタする。filename は `<model>.jsonl` であること。

## 4. 教師出力の盲検ペア比較（任意・追加 GPU 小ジョブ）
- `scripts/build_judge_prompts.py` が compare 出力からペア候補（AB/BA 両順）を生成し、`run_teacher.py` で Sarashina（非Qwen）または Qwen3 審判に `--max-new-tokens 60` で実行する手順を予定（生データ・結果は `results/judge_*`）。実装・実行状況は `FINAL_REPORT.md` / `PROGRESS.md` を参照。

## 5. 検証・ハッシュ・最終化

```powershell
python tests/test_stage12.py            # 9 テスト
python scripts/update_dataset_manifest.py  # data/ とルートの DATASET_MANIFEST.json を更新
python scripts/check_artifacts.py       # 必須 24 成果物・JSON/CSV・凍結ハッシュ・BOM/プレースホルダ検査
python scripts/make_sha256sums.py       # SHA256SUMS.txt を生成
```

- 記録時点で 9/9 PASS、必須 24 成果物・JSON/CSV 構文・凍結ハッシュ OK。
- `SHA256SUMS.txt` は成果物の最終更新後に生成する（自身は除外）。
- 本フェーズは有料 API を呼ばない。GPU セッション終了後に `colab --auth adc usage` と `colab --auth adc sessions` を確認する（当方セッション 0 のため停止対象なし。他セッション `engawa-s11-lead` は操作しない）。
