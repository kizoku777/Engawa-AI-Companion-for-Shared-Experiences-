# PART_SEGMENTATION_REPORT — 独立パーツ分割の監査と実行状況

更新: 2026-12-21  
GPU/SAM2: **未実行**（Colab/GPU利用不可、0.00 CU）

## 1. 既存パックのパーツ資産監査

対象: `engawa/app/src/main/assets/characters/itako/`（512×512 RGBA WebP）

- 既存テクスチャ数: 表情27、ポーズ38、レイヤー18、直下テクスチャ20（一部重複ファイルを含む。既存研究 Stage 4 の全数監査では重複・誤梱包レイヤーを指摘済み）。
- 既存 `rig.json` の描画順: `torso, ears, head, bangs, brows, eyes, mouth`。`face.preserveOriginalFace=true`、`irisTexture=expressions/curious`、耳は左右2パーツ（bounds/pivotあり）。
- 既存 `textures/layers/` には `eyes_normal`, `pupil_left/right`, `blink`, `smile_eyes`, `surprise_eyes`, `angry_brow`, `ear_up/down`, `arm_up/wave`, `body_lean_*`, `hair_sway_*`, `talk_small/large`, `tear_eyes` 等があるが、Stage 4 監査のとおり一部は全身画像・重複・白縁を含み、そのまま独立パーツとして使える保証はない。
- 既存素材は無改変・削除せず、監査対象としてのみ参照した。

## 2. 要求された独立パーツとの差分

要求: 顔基礎、白目、左右瞳、上/下まぶた、まつげ、眉、口、頬、涙、前髪、左右横髪、後ろ髪、狐耳、髪飾り、首、胴体、肩、上腕、前腕、手、服可動部、湯呑み・本等。
現状: `itako` は主に **512pxの表情・ポーズ・一部レイヤーの合成テクスチャ** であり、上記すべての独立透過PNG原本・関節座標・描画順・マスクは未整備。

## 3. 予定していた分割手法（未実行）

- SAM 2.1 (`facebook/sam2.1-hiera-large`, Hugging Face API: license=apache-2.0, gated=false; リポジトリ `facebookresearch/sam2` Apache-2.0) によるマスク候補生成と比較。
- 隠れた領域（後ろ髪、腕の付け根、首、耳の裏等）はマスク付きInpaintingで補完。
- 手動補正、レイヤー再合成による基準原画との差分検査（SSIM/目視）、二重描画検査（目・瞳・まつげの重複禁止）。
- 透過PNG原本＋ `ANIMATION_ASSET_MANIFEST.json` への位置/関節/描画順/マスク記録。

## 4. 実行結果と制約

- SAM 2 / 画像編集モデルはGPU必須（VRAM 24GB級を想定）で、本環境にはColab接続・NVIDIA GPUがないため**分割・Inpainting・新規独立パーツ制作は未実行**。
- 既存レイヤーの単純コピーを新規パーツと偽装しない。既存 `layers/` は参考資料とし、二重描画・白縁リスクを記録した。
- 次回Colab環境で [`scripts/colab_gpu_pipeline.py`](scripts/colab_gpu_pipeline.py) の `--stage segment` を実行し、まず顔・瞳・狐耳・前髪・胴体・手/腕の主要パーツを原画に一致するSHA-256管理で切り出す。
