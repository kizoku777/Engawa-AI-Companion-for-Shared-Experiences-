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

## 2. GPU研究の再開手順（未実行）

1. Colabブラウザ/APIに接続し、以下を確認して `CU_USAGE.md` に記録:
   - 現在のCU残高（最低30CU予備残高を維持できるか）
   - 稼働中の他担当セッション（干渉しない）
   - GPU名・実VRAM、ホストRAM、ディスク空き
   - モデル必要メモリ（1モデルずつ順次）
   - 初期pilot上限3CU、総上限15CU（提案値、オーナー未承認超過禁止）
2. モデル利用条件を確認:
   - Qwen/Qwen-Image-Edit-2511: Apache-2.0（gated=false）
   - black-forest-labs/FLUX.1-Kontext-dev: 非商用・gated（製品利用不可、条件同意後のみ研究比較）
   - stabilityai/stable-diffusion-xl-base-1.0: OpenRAIL++-M、ControlNet/IP-Adapter: Apache-2.0
   - facebook/sam2.1-hiera-large / Wan-AI/Wan2.2-TI2V-5B: Apache-2.0
3. スクリプト骨子 `scripts/colab_gpu_pipeline.py` を確認し、`--stage image|segment|video` を1つずつ実行。既存モデル重みはGitHubへpushせず、研究保存先（Google Drive等）にマニフェスト+SHA-256で保存。
4. 生成結果を `CHARACTER_DESIGN_LOCK.md` の固定項目と照合し、目視評価・失敗フレーム記録・CU使用量追記。
5. 終了時に自分が作成したGPUセッションのみ停止し、`CU_USAGE.md` に実使用CUと停止確認を追記する。
6. 基本原画のオーナー承認前に全53動作への大量展開・製品パック有効化をしない。
