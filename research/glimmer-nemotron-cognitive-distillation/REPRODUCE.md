# 再現手順（Muse Glimmer 1.5 30B / Nemotron 3.5 Decision 8B pilot）

## 0. 前提・制約

- 対象リポジトリ: `kizoku777/Engawa-AI-Companion-for-Shared-Experiences-`
- 研究ブランチ: `research/glimmer-nemotron-cognitive-distillation`（基点 `origin/main` `3a5ba662379c3416055045b61f1ace25aedaa0bc`）
- 成果物ルート: `research/glimmer-nemotron-cognitive-distillation/`
- 変更禁止: `main`、`engawa/` 製品コード、既存研究ブランチ、他担当 worktree、他 GPU セッション。
- 有料外部 API 呼び出し: **0 回**（DeepSeek を含む）。追加課金なし。
- 開発モデル: DeepSeek V4.1 Flash 1214 を維持（他モデルへのフォールバック禁止）。教師モデルは Colab 上でのみ実行。
- GPU 制約: **A100 40/80GB、H100、H200 のみ**。L4/T4 へのフォールバック禁止。A100 取得不可時は GPU 研究を開始せず状態保存して停止する。
- 教師の同時常駐禁止（原則）。本手順は Nemotron → 停止/解放 → Glimmer server 起動の順に実行する。
- 教師重み・大容量動画/画像は GitHub に保存しない。

## 1. ローカル準備（CPU・無料）

```powershell
$r = "C:\Users\junca\.t3\worktrees\engawa-dev\research-glimmer-nemotron"
cd "$r\research\glimmer-nemotron-cognitive-distillation"

# 既存研究の凍結コピー（git show のみ、元ブランチ未変更）
python scripts\freeze_prior_inputs.py

# pilot 入力と参照の分離生成（teacher-visible inputs / evaluator-only references）
python scripts\build_glimmer_pilot.py
python scripts\build_nemotron_pilot.py

# 既存 Stage 12 ベースラインの per-item 決定を CPU で再計算（凍結コード使用）
python scripts\run_prior_stage12_per_item.py

# 公開 NASA 短編 2 本と 1fps フレーム（一時領域、repo 非同梱）
python scripts\prepare_pilot_assets.py

# マニフェスト生成
python scripts\write_dataset_manifest.py

# ユニットテスト
python -m unittest discover -s tests -p "test_*.py" -v
```

- Stage 2 の一時スクリーンショット 302 枚（`%TEMP%\opencode\sweb2_shots`）は既存研究の一時資産で、repo には 57 枚の CC BY-SA Wikipedia 画面と帰属のみ同梱。研究環境に 302 枚が存在する場合、`real_screens.json` の SHA-256 と照合して使う（本研究の実測では 302/302 一致）。
- 302 枚がない環境では Stage 2 test 79 画面の評価ができない。57 枚のみの範囲で部分再現する場合は `--stage2-allowed-dir` と入力の存在確認が必要（主要評価は 79 画面を対象とするため、その場合は未再現と明記する）。

## 2. Colab A100/H100/H200 の取得（公式 CLI のみ）

WSL Ubuntu の公式 Colab CLI（`/home/sou/.local/bin/colab --auth adc`）を使う。開始時・終了時に `usage` / `sessions` を確認。

```powershell
wsl -d Ubuntu -- /home/sou/.local/bin/colab --auth adc usage
wsl -d Ubuntu -- /home/sou/.local/bin/colab --auth adc sessions
# 例: A100 取得（15–30分間隔で再試行、最大12時間、レート/割当制限を尊重）
powershell -NoProfile -File scripts\colab_a100_retry.ps1 -MaxAttempts 3 -IntervalSeconds 1200
```

- 取得できた場合のみ次へ進む。L4/T4 へ切り替えない。他の既存セッションを停止・変更しない。
- 起動後: VRAM/RAM/ディスク/CUDA/CU 残高・消費速度を `nvidia-smi`・torch・`colab usage` で記録。
- GPU 取得から最大 6 時間を研究時間の目安。pilot 上限 3 CU、総上限 20 CU、残高 30 CU 以上を維持。上限超過前に評価保存して停止。
- 終了時は自分のセッションのみ `colab stop -s engawa-glimmer-pilot` で停止し、`sessions`/`usage` を確認。

## 3. Colab へのアップロードと展開

```powershell
python scripts\package_colab_bundle.py
# 生成先: %TEMP%\opencode\gl_bundle\{gl_research_bundle.zip, gl_assets.zip, sweb2_shots.zip, s14-data.zip(optional)}
wsl -d Ubuntu -- /home/sou/.local/bin/colab --auth adc upload "$env:TEMP\opencode\gl_bundle\gl_research_bundle.zip" /content/gl_research_bundle.zip --session engawa-glimmer-pilot
wsl -d Ubuntu -- /home/sou/.local/bin/colab --auth adc upload "$env:TEMP\opencode\gl_bundle\gl_assets.zip" /content/gl_assets.zip --session engawa-glimmer-pilot
wsl -d Ubuntu -- /home/sou/.local/bin/colab --auth adc upload "$env:TEMP\opencode\gl_bundle\sweb2_shots.zip" /content/sweb2_shots.zip --session engawa-glimmer-pilot
wsl -d Ubuntu -- /home/sou/.local/bin/colab --auth adc exec --session engawa-glimmer-pilot --file /mnt/c/Users/junca/.t3/worktrees/engawa-dev/research-glimmer-nemotron/research/glimmer-nemotron-cognitive-distillation/scripts/colab_bootstrap.py
```

## 4. Nemotron 3.5 Decision 8B BF16（先に実行）

```powershell
# 依存準備（Transformers >= 5.23）
# colab_launch.py を colab exec で実行し、setup_nemotron を detached 起動（GL_LOG でログ指定）
# 完了後 accuracy mode（全 538 入力）
python scripts\run_nemotron_teacher.py --mode accuracy --output results/nemotron/accuracy_predictions.jsonl
# 必要なら throughput mode（state_sees_no_questions 比較）
python scripts\run_nemotron_teacher.py --mode throughput --output results/nemotron/throughput_predictions.jsonl
```

- BF16、`trust_remote_code=True`、A100/H100/H200 のみ。終了後はプロセス終了で GPU を解放（`torch.cuda.empty_cache()` / 別プロセス実行）。
- 出力は選択肢・確率・confidence・入力トークン数・レイテンシを `results/nemotron/*_predictions.jsonl` と `*_meta.json` に保存。

## 5. Glimmer 1.5 30B（公式 INT4 GGUF + llama.cpp）

```powershell
# build llama.cpp CUDA + official GGUF/mmproj ダウンロード（並列）
# colab_setup_glimmer.py を detached 起動
# 完了確認後、llama-server 起動
# colab_start_glimmer_server.py を detached 起動
# screen test 79（prompt_mode full）
python scripts\run_glimmer_teacher.py --kind screen --split test --assets-dir /content/gl_assets --stage2-shots-dir /content/gl_assets/sweb2_shots --endpoint http://127.0.0.1:8080/v1 --output results/glimmer/screen_predictions.jsonl
# 余力があれば vision_only 20 件 ablation
python scripts\run_glimmer_teacher.py --kind screen --split test --limit 20 --prompt-mode vision_only --assets-dir /content/gl_assets --stage2-shots-dir /content/gl_assets/sweb2_shots --endpoint http://127.0.0.1:8080/v1 --output results/glimmer/screen_vision_only_predictions.jsonl
# video pilot core 36 件（1fps frames t<=cutoff + ASR字幕、未来遮断）
python scripts\run_glimmer_teacher.py --kind video --pilot-core --assets-dir /content/gl_assets --endpoint http://127.0.0.1:8080/v1 --output results/glimmer/video_core_predictions.jsonl
# 終了後に llama-server を停止
kill $(cat /content/gl/logs/llama_server.pid)
```

- モデル: `Muse-Glimmer-1.5-30B-INT4-Q4_K.gguf`（15,686,273,440 B, SHA-256 `ded20b3bb3e98b9872a53e6e4c59b4b2e4c77d793c9559ac5c534d415addeb91`）+ `mmproj-Muse-Glimmer-1.5-30B-INT4.gguf`（1,664,293,760 B, SHA-256 `7b7ccaf0d05732d42c6c41add16616086cffdf426c7c55b9460db82429da2827`）。BF16 は 59.6GB のため A100 40GB では使わない。
- 画像は最大辺 448px JPEG に縮小、コンテキスト 8192、画像最大トークン 1024、temperature 0/seed 42、reasoning_effort low で固定（メタに記録）。
- 生成本文と使用画像パス/SHA は結果 JSONL にのみ記録し、画像本体は保存・コミットしない。

## 6. 結果回収・CPU 評価

```powershell
# Colab 側で結果を zip 化 → colab download → ローカルに展開
python scripts\evaluate_glimmer.py --kind screen --predictions results\glimmer\screen_predictions.jsonl [--vision-only results\glimmer\screen_vision_only_predictions.jsonl] --output results\glimmer\screen_eval.json
python scripts\evaluate_glimmer.py --kind video --predictions results\glimmer\video_core_predictions.jsonl --output results\glimmer\video_eval.json
python scripts\evaluate_nemotron.py --accuracy results\nemotron\accuracy_predictions.jsonl [--throughput results\nemotron\throughput_predictions.jsonl] --output results\nemotron\eval_summary.json --rows-csv results\nemotron\predictions_eval.csv
```

- 閾値・指標・既存ベースライン比較は CPU のみ。教師出力は評価参照（正解）に使わない。
- GPU が確保できなかった場合: ここで停止し、`RESEARCH_STATE.json`、`CU_USAGE.md`、`FINAL_REPORT.md` に「A100 503 で未実行・0 CU」を記録する。将来 A100 確保後に §3–§6 をそのまま再開できる状態を保持する。
- 注意: 本ファイルのコマンドは実行環境のパス・セッション名に合わせる。実行結果の有無は `RESEARCH_STATE.json` と `PROGRESS.md` が正本。
