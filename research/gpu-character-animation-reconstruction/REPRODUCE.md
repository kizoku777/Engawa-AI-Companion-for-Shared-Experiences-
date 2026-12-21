# REPRODUCE — 再現手順とGPU再開手順

更新: 2026-12-21

## 1. CPUベースライン成果物の再生成（実行済み）

前提: Python 3、Pillow、numpy、imageio-ffmpeg（ローカルffmpegバイナリを含む）。既存素材は無改変。

```powershell
cd C:\Users\junca\.t3\worktrees\engawa-dev\engawa-gpu-character-animation-reconstruction
python -X utf8 research\gpu-character-animation-reconstruction\scripts\generate_baseline_assets.py
```

このスクリプトは:
- `REFERENCE_BOARD.png` / `DESIGN_COMPARISON.png` / `COLOR_PALETTE.json` / `CHARACTER_GEOMETRY.json` を生成
- 既存 `itako` 512px素材から `IDLE_DEMO.mp4` / `RIG_COMPARISON.mp4` / `ANIMATION_COMPARISON.mp4` / `EMOTION_COMPARISON.mp4` / `HUMOR_DEMO.mp4` をCPUで生成
- 参照元 `engawa/app/src/main/assets/characters/itako/textures/idle.webp` のSHA-256は `27a28d62830c237a4646fa19433df3ce76455de91f713b8126c0f2fbe4be8eaa`

生成物のハッシュは `SHA256SUMS.txt`、一覧は `ANIMATION_ASSET_MANIFEST.json` を参照。

## 2. GPU研究の再開手順（2026-12-21 23:45 JST: CLI確認済み・GPU割当HTTP 503で未実行）

認証済みColab CLI: WSL Ubuntu `/home/sou/.local/bin/colab --auth adc`（ADC認証）。
2026-12-21 23:06〜23:45 JSTにライブ確認: 残高 **271.46 CU**、Usage rate 0.00/hr、Active assignments 0、稼働中セッション0。A100×2回・L4×7回の `new` はすべて **HTTP 503（容量不足）** でセッション未作成、CU消費0.00。詳細は `CU_USAGE.md`、コマンドと準備済みスクリプトは `scripts/gpu/README.md`。

1. 開始前確認（残高≥30+予算、他担当セッションなし）:
   ```powershell
   wsl -d Ubuntu -- /home/sou/.local/bin/colab --auth adc usage
   wsl -d Ubuntu -- /home/sou/.local/bin/colab --auth adc sessions
   ```
2. 独自セッション取得（A100優先、L4 24GB可、有界リトライ。503継続なら状態保存して停止。T4・有料API・外部GPU購入・追加課金なし）:
   ```powershell
   wsl -d Ubuntu -- /home/sou/.local/bin/colab --auth adc new -s engawa-itako-gpu --gpu A100
   wsl -d Ubuntu -- /home/sou/.local/bin/colab --auth adc new -s engawa-itako-gpu --gpu L4
   ```
3. `scripts/gpu/README.md` の手順で順次実行（モデルは1つずつ、初期pilot上限3CU・総上限15CU・予備≥30CU維持）:
   - `probe.py` でGPU名/VRAM/RAM/ディスク確認
   - `prep_ref.py` で基準原画SHA-256検証（`27a28d62830c237a4646fa19433df3ce76455de91f713b8126c0f2fbe4be8eaa`）と白背景RGB生成
   - `setup_qwen.py` → `qwen_pilot.py`（Qwen-Image-Edit-2511、Apache-2.0、Q4_K_M GGUF transformer + base、`ITK_LIMIT=1`で速度/VRAM確認後に6種）→ `local_composite.py`
   - `sam2_parts.py`（facebook/sam2.1-hiera-large, Apache-2.0）→ `build_parts.py`（排他分割・hidden fill・再合成一致検査）
   - Qwen重み削除でディスク確保 → `setup_wan.py` → `wan_pilot.py`（Wan2.2-TI2V-5B-Diffusers, Apache-2.0, まず1本）→ `make_video_assets.py`（マット・アニメWebP・既存Engawa比較MP4）
4. 生成結果を `CHARACTER_DESIGN_LOCK.md` の固定項目と照合し、目視評価・失敗フレーム記録・CU使用量追記。デザイン逸脱の大きい候補は不採用。
5. 終了時に自分のGPUセッションのみ `colab stop -s engawa-itako-gpu` で停止し、`sessions`/`usage` を確認して `CU_USAGE.md` に実使用CUと停止確認を追記する。
6. 基本原画のオーナー承認前に全53動作への大量展開・製品パック有効化をしない。モデル重みはGitHubへpushしない。

旧骨子 `scripts/colab_gpu_pipeline.py`（dry-runのみ）は計画確認用として残す。実際の実行スクリプトは `scripts/gpu/` を使用する。
