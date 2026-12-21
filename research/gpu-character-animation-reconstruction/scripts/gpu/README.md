# GPU実行パイプライン（準備済み・実GPU未実行）

最終試行: 2026-12-21 23:45 JST — 認証済みColab CLI（WSL Ubuntu: `/home/sou/.local/bin/colab --auth adc`）で
A100×2回・L4×7回を試行したが、すべてバックエンド HTTP 503（容量不足）でセッション未作成。
CU残高 271.46 → 271.46（消費0.00）、`Active assignments: 0`、`No active sessions found on server.`。
したがって **本ディレクトリのスクリプトはGPU上では未実行**であり、GPU生成物・品質改善の証拠はまだ存在しない。

## 構成

| ファイル | 実行場所 | 役割 |
| --- | --- | --- |
| `itako_ctl.py` | ローカル(Windows) | WSL経由Colab CLI操作: `upload` / `exec` / `launch` / `check` / `wait` / `download` / `usage` / `sessions` |
| `colab_launch.py`, `colab_jobcheck.py` | Colab VM | バックグラウンドジョブ起動（ログ・rc記録）と状態確認 |
| `probe.py` | Colab VM | GPU名/VRAM/RAM/ディスク/PyTorch/diffusers等の確認 |
| `prep_ref.py` | Colab VM | 基準原画SHA-256検証（`27a28d62830c237a4646fa19433df3ce76455de91f713b8126c0f2fbe4be8eaa`）と白背景RGB生成 |
| `setup_qwen.py` | Colab VM | diffusers(main)/transformers/accelerate/gguf/bitsandbytes等導入、Qwen-Image-Edit-2511 base（transformer以外）+ unsloth Q4_K_M GGUF（Apache-2.0）取得、revision記録 |
| `qwen_pilot.py` | Colab VM | Qwen-Image-Edit-2511（QwenImageEditPlusPipeline + GGUF Q4_K_M, model CPU offload）で6基本原画プロンプトを生成。`ITK_ITEMS`/`ITK_LIMIT`/`ITK_RES`で制御 |
| `sam2_parts.py` | Colab VM | transformers経由 `facebook/sam2.1-hiera-large` で27パーツの候補マスク（各3候補・スコア付き）を生成 |
| `setup_wan.py` | Colab VM | `Wan-AI/Wan2.2-TI2V-5B-Diffusers`（Apache-2.0, 34.2GB）取得、revision記録 |
| `wan_pilot.py` | Colab VM | `WanImageToVideoPipeline` で待機/呼吸・首傾げ・笑い・驚き・無言ツッコミの5 pilot（512×512, 49frames, 24fps, 30steps, seed42）＋全フレームPNG/metadata出力 |
| `local_composite.py` | ローカル | Qwen出力1024→512 RGBA化（白背景境界flood-fill）、表情編集は顔マスク合成、比較ボード生成 |
| `build_parts.py` | ローカル | SAM2候補+色/ROI補正で可視パーツを排他分割、透過PNG/切り抜き、hidden_fill（cv2.inpaint Telea）、再合成ピクセル一致検査、メタデータ/ボード生成 |
| `make_video_assets.py` | ローカル | Wanフレームの白背景マット→透過PNG連番・アニメWebP・WebP圧縮QA、既存Engawa素材（同一512px・同一背景）との左右比較MP4生成 |

## 実行順序（GPU取得後）

```powershell
cd C:\Users\junca\.t3\worktrees\engawa-dev\engawa-gpu-character-animation-reconstruction
$ctl = "python -X utf8 research\gpu-character-animation-reconstruction\scripts\gpu\itako_ctl.py"
$S = "engawa-itako-gpu"

# 0. 開始前確認（残高≥30+予算、他セッションなし、A100優先/L4可）
wsl -d Ubuntu -- /home/sou/.local/bin/colab --auth adc usage
wsl -d Ubuntu -- /home/sou/.local/bin/colab --auth adc sessions
wsl -d Ubuntu -- /home/sou/.local/bin/colab --auth adc new -s $S --gpu A100   # 503なら L4 を有界リトライ

# 1. 基準原画アップロードと検証
wsl -d Ubuntu -- /home/sou/.local/bin/colab --auth adc upload --session $S `
  "/mnt/c/Users/junca/.t3/worktrees/engawa-dev/engawa-gpu-character-animation-reconstruction/engawa/app/src/main/assets/characters/itako/textures/idle.webp" /content/itako/ref/idle.webp
$g = "C:\Users\junca\AppData\Local\Temp\opencode\itako_gpu"
foreach($f in @('probe.py','prep_ref.py','setup_qwen.py','qwen_pilot.py','sam2_parts.py','setup_wan.py','wan_pilot.py','colab_launch.py','colab_jobcheck.py')){ Copy-Item -Force "research\gpu-character-animation-reconstruction\scripts\gpu\$f" "$g\$f" }
Invoke-Expression "$ctl exec --file $g\probe.py --timeout 120"
Invoke-Expression "$ctl exec --file $g\prep_ref.py --timeout 120"

# 2. Qwen-Image-Edit-2511 セットアップ（10〜20分目安）
Invoke-Expression "$ctl launch --cmd-json '[''python'',''/content/itako/scripts/setup_qwen.py'']' --log /content/itako/logs/setup_qwen.log"
```
※ VM側の `/content/itako/scripts/` へ各スクリプトを `colab upload --session $S <local> /content/itako/scripts/<name>` で配置してから起動する。
`itako_ctl.py launch --wait` で完了待ち・ログ確認可。

3. `qwen_pilot.py` を1件（例: `ITK_LIMIT=1` または `ITK_ITEMS` で自然な微笑みのみ）先行実行し、1枚あたり秒数・VRAM・出力を確認 → 6種本実行（seed42、必要なら追加seed）。出力を `colab download` でローカルへ取得。
4. `local_composite.py --raw-dir <raw> --ref <idle.webp> --out <out>` で512 RGBA候補・マスク合成・比較ボード作成。目視でデザイン固定仕様に照合し、逸脱を不採用記録。
5. `sam2_parts.py` 実行→ `parts_sam2/` を取得→ `build_parts.py --sam2-dir <parts_sam2> --ref <idle.webp> --out <parts_out>` → `PARTS_BOARD.png` と `recomposite_check` を目視/数値確認（必要なら `SELECTION` で候補差し替え）。
6. Qwenモデル削除でディスク確保後、`setup_wan.py` → `wan_pilot.py`（まず1本 `ITK_VIDEO_LIMIT=1` で時間確認）→ フレーム取得→ `make_video_assets.py`。
7. 終了時に `colab stop -s $S`、`sessions`/`usage` を確認し `CU_USAGE.md` に実使用CUと停止確認を追記。成果物・manifest・SHA256SUMSを更新して research ブランチへ commit/push（mainへマージしない）。

## モデル・ライセンス（確認済み）

- `Qwen/Qwen-Image-Edit-2511`: Apache-2.0, gated=false（57.7GB全量のうちtransformer以外16.7GB + `unsloth/Qwen-Image-Edit-2511-GGUF` Q4_K_M 12.8GB を使用。GGUFはdiffusers形式キー `transformer_blocks.*` を確認済み）
- `facebook/sam2.1-hiera-large`: Apache-2.0
- `Wan-AI/Wan2.2-TI2V-5B-Diffusers`: Apache-2.0（34.2GB、L4 24GBではmodel CPU offload必須）
- FLUX.1-Kontext-devは非商用・gatedのため不使用。Lightning等の蒸留LoRAも不使用。

## 未検証のリスク（実GPU未実行のため）

- `QwenImageTransformer2DModel.from_single_file(GGUF)` の引数/キー変換、`enable_model_cpu_offload` でのL4 24GB内VRAMピーク、1枚あたり生成時間は実測未確認。
- `Sam2Processor` の入力ネスト形状・候補マスク品質は実測未確認（`build_parts.py` の `SELECTION` で補正前提）。
- `WanImageToVideoPipeline` のTI2V-5B I2V実行・L4での生成時間/VRAMは実測未確認（512×512 49framesで計画）。
- 初回実行時は各ジョブを短い`ITK_LIMIT`で速度・VRAMを確認し、pilot 3CU上限を超えないこと。
