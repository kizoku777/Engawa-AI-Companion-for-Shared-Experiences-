# 再現手順（Glimmer 1.5 30B / Nemotron 3.5 Decision 8B pilot）

## 0. 制約・更新された GPU 方針（2026-12-21）

- 対象: `kizoku777/Engawa-AI-Companion-for-Shared-Experiences-`、研究ブランチ `research/glimmer-nemotron-cognitive-distillation`（基点 `origin/main` `3a5ba662379c3416055045b61f1ace25aedaa0bc`）。
- 成果物ルート: `research/glimmer-nemotron-cognitive-distillation/`。
- 変更禁止: `main`、`engawa/` 製品コード、既存研究ブランチ、他担当 worktree、他 GPU セッション、凍結済み P0 入力。
- 有料外部 API 0 回（DeepSeek 含む）。追加課金・Astra 使用禁止。開発モデルは DeepSeek V4.1 Flash 1214 維持。
- GPU 優先順位（ユーザー更新）: **1. A100 80GB / H100 以上 → 2. A100 40GB → 3. L4 24GB**。A100 以上が取れない場合は L4 で研究開始可。**T4 フォールバック禁止**。A100 は前回/再開時に HTTP 503 が継続したため L4 を使用した。
- L4 条件: Glimmer は公式 INT4 GGUF + mmproj、llama.cpp の merged PR #35153 対応確認、コンテキスト 8K（4K〜8K）、batch 1、draft なし、動画はキーフレーム+字幕+OCR。Nemotron は BF16 優先。両教師を同時常駐させない。pilot 上限 **3 CU**、総上限 20 CU、最低残高 30 CU。終了時に自分のみ停止。
- 実績: L4 1 セッション、消費 2.93 CU、残高 71.46 CU、終了 `sessions` active 0、rate 0。

## 1. ローカル準備（P0 完了済み・通常は再実行不要）

既存の commit `8752da69` に凍結済みの `inputs/prior/`、`data/pilot/`、`data/baselines/` が含まれる。P0 監査・データ生成は繰り返さず、再確認したい場合のみ実行:

```powershell
$r = "C:\Users\junca\.t3\worktrees\engawa-dev\research-glimmer-nemotron"
cd "$r\research\glimmer-nemotron-cognitive-distillation"
python scripts\freeze_prior_inputs.py          # 既存研究を凍結（通常不要、143 files）
python scripts\build_glimmer_pilot.py          # 入力と参照分離（通常不要）
python scripts\build_nemotron_pilot.py         # Nemotron 538 入力 + optional train pool
python scripts\run_prior_stage12_per_item.py   # 既存 Stage12 per-item CPU 再計算
python scripts\prepare_pilot_assets.py         # NASA 2 動画 + 1fps frames（一時領域、repo 非同梱）
python scripts\write_dataset_manifest.py
python -m unittest discover -s tests -p "test_*.py" -v   # 11 tests
```

- Stage 2 一時画像 302 枚（`%TEMP%\opencode\sweb2_shots`）は既存研究の一時資産で repo 非同梱。SHA-256 は 302/302 検証済み。許諾確認済み Wikipedia 57 枚のみ `inputs/prior/stage2/fixtures/real_screens_allowed/` に同梱。
- 画像が無い環境では screen test79 の完全再現はできない（実施済み結果は `results/glimmer/` に保存）。
- `prepare_pilot_assets.py` の既定 assets dir は `%TEMP%\opencode\gl_assets`。

## 2. Colab 公式 CLI・L4 セッション取得

WSL Ubuntu の公式 Colab CLI（`/home/sou/.local/bin/colab --auth adc`、2026-12-21 時点 0.8.1）。開始時に `usage` / `sessions` を確認し、`active=0` と残高 30 CU 以上を確認。A100 が取れない場合のユーザー許可済み手順:

```powershell
wsl -d Ubuntu -- /home/sou/.local/bin/colab --auth adc usage
wsl -d Ubuntu -- /home/sou/.local/bin/colab --auth adc sessions
wsl -d Ubuntu -- /home/sou/.local/bin/colab --auth adc new --gpu A100 -s engawa-glimmer-pilot   # 503 なら
wsl -d Ubuntu -- /home/sou/.local/bin/colab --auth adc new --gpu L4 -s engawa-glimmer-pilot-l4
```

- 本研究は A100 5 回試行（すべて 503、H100 は entitlement 拒否、high-mem も 503）の後、L4 23.66GB を確保。**T4 は使用しない**。
- 取得後: `colab usage` で rate/残高を記録（L4 は 2.73 CU/hr）。VRAM 23.66GB、CUDA true、12 vCPU、disk 252GB。セッション開始から 3 CU 以内（約 65 分）を目安に pilot を完遂し、超過前に停止する。

## 3. バンドル作成・アップロード・展開（実際に使った手順）

```powershell
python scripts\package_colab_bundle.py   # gl_research_bundle.zip / gl_assets.zip / sweb2_shots.zip（任意 s14-data.zip）
# 生成先: %TEMP%\opencode\gl_bundle
# colab_ctl は WSL パスへ変換して upload/exec する
python scripts\colab_ctl.py --session engawa-glimmer-pilot-l4 upload
python scripts\colab_ctl.py --session engawa-glimmer-pilot-l4 bootstrap
```

- アップロードは `gl_research_bundle.zip`（約 7.5MB）、`gl_assets.zip`（約 19.5MB）、`sweb2_shots.zip`（約 20MB）。bootstrap で `/content/gl/research/glimmer-nemotron-cognitive-distillation`、`/content/gl_assets/{frames_1fps,videos}`、`/content/gl_assets/sweb2_shots` に展開。
- **注意**: 初回の `colab_ctl.py` は Windows パスを WSL にそのまま渡して失敗したため `wsl_path()` 変換を修正済み。2026-12-21 の実行では修正版を使用。

## 4. Nemotron 3.5 Decision 8B BF16（先に実行）

L4 では 17.12GB peak VRAM で動作。**Glimmer モデルをロードする前に実行**し、終了後にプロセス終了で VRAM を解放（別プロセス実行、常駐させない）。

```powershell
# 1) 依存準備（transformers >=5.23; 実行時 5.27.1, torch 2.14.1+cu130）
python scripts\colab_ctl.py --session engawa-glimmer-pilot-l4 launch --cmd-b64 <base64(["python","/content/gl/research/glimmer-nemotron-cognitive-distillation/scripts/colab_setup_nemotron.py"])> --log /content/gl/logs/setup_nemotron.log --wait
# 2) accuracy mode 538 入力（1 件ごとに JSONL flush、再開は成功済み item をスキップ）
python scripts\colab_ctl.py --session engawa-glimmer-pilot-l4 launch --cmd-b64 <base64(["python","/content/gl/research/glimmer-nemotron-cognitive-distillation/scripts/run_nemotron_teacher.py","--mode","accuracy","--output","/content/gl/research/glimmer-nemotron-cognitive-distillation/results/nemotron/accuracy_predictions.jsonl"])> --log /content/gl/logs/nemotron_accuracy.log --wait
# 3) throughput mode 538 入力（state_sees_no_questions）
python scripts\colab_ctl.py --session engawa-glimmer-pilot-l4 launch --cmd-b64 <base64(["python","/content/gl/research/glimmer-nemotron-cognitive-distillation/scripts/run_nemotron_teacher.py","--mode","throughput","--output","/content/gl/research/glimmer-nemotron-cognitive-distillation/results/nemotron/throughput_predictions.jsonl"])> --log /content/gl/logs/nemotron_throughput.log --wait
```

- 実行結果: 各 538/538 成功、accuracy 135.14s（mean 0.251s）/ throughput 142.04s（mean 0.264s）。初回 load 67.17s、キャッシュ後 14.02s。
- 予期しない中断時: 同じ `--output` で再実行すると `answers_ok=true` の item をスキップして再開（通信切断/ランタイム消失対応）。

## 5. Glimmer 1.5 30B（公式 INT4 GGUF + llama.cpp CUDA、L4 24GB）

```powershell
# 1) llama.cpp CUDA build（PR #35153 merged master）+ 公式 GGUF/mmproj 並列取得・SHA 検証（約 13 分）
python scripts\colab_ctl.py --session engawa-glimmer-pilot-l4 launch --cmd-b64 <base64(["python","/content/gl/research/glimmer-nemotron-cognitive-distillation/scripts/colab_setup_glimmer.py"])> --log /content/gl/logs/setup_glimmer.log --wait
# 2) server 起動（port 8090, ctx 8192, image-max-tokens 768, batch 1, draft なし）
python scripts\colab_ctl.py --session engawa-glimmer-pilot-l4 launch --cmd-b64 <base64(["python","/content/gl/research/glimmer-nemotron-cognitive-distillation/scripts/colab_start_glimmer_server.py"])> --log /content/gl/logs/start_server.log --wait
# 3) screen test 79（full: image + visible AX/OCR lines）
python scripts\colab_ctl.py --session engawa-glimmer-pilot-l4 launch --cmd-b64 <base64(["python","/content/gl/research/glimmer-nemotron-cognitive-distillation/scripts/run_glimmer_teacher.py","--kind","screen","--split","test","--assets-dir","/content/gl_assets","--stage2-shots-dir","/content/gl_assets/sweb2_shots","--endpoint","http://127.0.0.1:8090/v1","--max-tokens","340","--output","/content/gl/research/glimmer-nemotron-cognitive-distillation/results/glimmer/screen_predictions.jsonl"])> --log /content/gl/logs/glimmer_screen.log --wait
# 4) video test core 36（1fps frames t<=cutoff + ASR字幕, future blind）
python scripts\colab_ctl.py --session engawa-glimmer-pilot-l4 launch --cmd-b64 <base64(["python","/content/gl/research/glimmer-nemotron-cognitive-distillation/scripts/run_glimmer_teacher.py","--kind","video","--pilot-core","--assets-dir","/content/gl_assets","--endpoint","http://127.0.0.1:8090/v1","--max-tokens","240","--output","/content/gl/research/glimmer-nemotron-cognitive-distillation/results/glimmer/video_core_predictions.jsonl"])> --log /content/gl/logs/glimmer_video.log --wait
```

- メモ: 実務では PowerShell のクォート欠けを避けるため `colab_ctl.py launch --cmd-b64 <base64>` を使う（`--cmd-json` は Windows で引用符が落ちる）。`colab_ctl.py --session ... check --log ...` でログ末尾を確認できるが、重いビルド/推論中は `colab download` でログファイルのみ取得すると安定した。
- 実行で遭遇した調整:
  - port 8080 は使用中 → server を **8090** に変更。
  - 最初の screen プロンプト（max_tokens 220, 4 points）は日本語で truncation parse error → 重要点 2–3 個・簡潔 JSON 指示、max_tokens 340、失敗 item 再試行（成功済みのみスキップ）に修正。
  - video は max_tokens 140 で parse error → 240 で再試行。初回失敗 8 件のうち最終的に 3 件は parse_error のまま（`video_core_retry_attempts.jsonl` に旧試行を保存、canonical 36 件に整理）。
  - `vision_only` 20 件は試行したが、pilot 予算/セッション停止までに結果未回収（部分ログ `logs/l4_pilot/glimmer_vision_only.log` のみ）。**再現する場合は別予算で `--prompt-mode vision_only --limit 20` を実行し、評価器に `--vision-only` を渡す。**
- モデル: `Muse-Glimmer-1.5-30B-INT4-Q4_K.gguf`（15,686,273,440 B, SHA-256 `ded20b3bb3e98b9872a53e6e4c59b4b2e4c77d793c9559ac5c534d415addeb91`）+ `mmproj-Muse-Glimmer-1.5-30B-INT4.gguf`（1,664,293,760 B, SHA-256 `7b7ccaf0d05732d42c6c41add16616086cffdf426c7c55b9460db82429da2827`）。重みは repo 非同梱。
- server 設定: `-m ... --mmproj ... --host 127.0.0.1 --port 8090 -ngl 999 -fa on -c 8192 --parallel 1 --image-max-tokens 768 --jinja`。実測 load 56.1s、L4 23.66GB。

## 6. 結果回収・評価・停止（CPU）

```powershell
# 各 job の出力を colab download でローカル results/ に取得後:
python scripts\evaluate_nemotron.py --accuracy results\nemotron\accuracy_predictions.jsonl --throughput results\nemotron\throughput_predictions.jsonl --output results\nemotron\eval_summary.json --rows-csv results\nemotron\predictions_eval.csv
python scripts\evaluate_glimmer.py --kind screen --predictions results\glimmer\screen_predictions.jsonl --output results\glimmer\screen_eval.json
# canonical video_core_predictions.jsonl（unique 36）を先に作り、評価:
python scripts\evaluate_glimmer.py --kind video --predictions results\glimmer\video_core_predictions.jsonl --output results\glimmer\video_eval.json
python scripts\export_tables.py
python scripts\write_dataset_manifest.py
python scripts\make_checksums.py
python scripts\verify_sums.py
python -m unittest discover -s tests -p "test_*.py" -v
```

- 評価は CPU のみ。教師出力を参照ラベルに使わない。弱参照/合成/authored の区分は各 eval JSON・レポートに明記。
- **セッション停止（必須）**:
```powershell
wsl -d Ubuntu -- /home/sou/.local/bin/colab --auth adc stop -s engawa-glimmer-pilot-l4
wsl -d Ubuntu -- /home/sou/.local/bin/colab --auth adc sessions
wsl -d Ubuntu -- /home/sou/.local/bin/colab --auth adc usage
```
実績: 14:32:12 JST に停止、active 0、rate 0.00/hr、残高 71.46 CU（消費 2.93 CU）。停止後に GPU セッション・バックグラウンド GPU プロセスを残さない。

## 7. 再現上の注意

- 実際の実行ログは `logs/l4_pilot/`、A100 試行は `logs/a100_retry.log`。`results/` の meta に model/revision/latency/token 使用量が入る。
- `results/glimmer/video_core_retry_attempts.jsonl` は初回 parse_error 試行の記録で、評価対象は canonical `video_core_predictions.jsonl`（unique 36、parsed 33 / parse_error 3）。
- `vision_only` ablation は未完了であり、`ABLATION_RESULTS.csv` に INCOMPLETE_SESSION_STOPPED として記録。数値を捏造しない。
- 有料 API 0 回、追加課金なし。L4/T4/Astra/他セッション操作なし（L4 のみ許可済み）。
