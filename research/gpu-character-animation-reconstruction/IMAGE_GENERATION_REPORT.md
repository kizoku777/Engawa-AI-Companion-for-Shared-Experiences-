# IMAGE_GENERATION_REPORT — GPU画像編集モデル調査と実行状況

更新: 2026-12-21  
モデル: `opencode-go/deepseek-v4.1-flash`（研究管理）  
GPU利用: **未実行 / 0.00 CU**（本セッションにColab接続なし）

## 1. 環境確認結果（実行前監査）

- Colabブラウザ: 未接続（`browser.tabs.list`: `connected=false`, tabs=0）。Colab CLI/gcloudなし。
- ローカルGPU: `nvidia-smi` なし。Win32_VideoControllerは **AMD Radeon(TM) 760M Graphics / 2GB** のみ。CUDAデバイスなし。
- ローカルRAM: 約14.5GB総量（空き約3.5GB）。ディスク空き約72GB。Python 3.15.2、`torch 2.16.0+cpu`、`diffusers`なし。
- 結論: A100/L4/T4のいずれも利用不可。大型画像編集モデルのローカルCPU実行はRAM・時間・要件上不適切と判断し、**モデル取得・推論を実行していない**。CU残高・稼働中Colabセッションも確認不能だった。

## 2. 候補モデルの要件・ライセンス（公式情報確認済み）

| 候補 | 公式情報 | ライセンス | 備考 |
| --- | --- | --- | --- |
| Qwen-Image-Edit-2511 (`Qwen/Qwen-Image-Edit-2511`) | Hugging Face公開、diffusers `QwenImageEditPlusPipeline`、image-to-image | **Apache-2.0**（Hugging Face API/README確認） | 第一候補。gated=false。編集・参照一貫性に有望 |
| FLUX.1-Kontext-dev (`black-forest-labs/FLUX.1-Kontext-dev`) | Hugging Face、`FluxKontextPipeline` | **FLUX.1-dev Non-Commercial License**（license_name=`flux-1-dev-non-commercial-license`、gated=auto、要同意） | 非商用限定・gated。利用条件と商用利用不可を確認してから使う。未同意・未取得 |
| SDXL + ControlNet + IP-Adapter | `stabilityai/stable-diffusion-xl-base-1.0`（OpenRAIL++-M）、ControlNet（Apache-2.0）、IP-Adapter（Apache-2.0） | 複合。OpenRAIL++-Mの利用制限あり | 成熟・低VRAM寄りだが、一致制御に別途チューニングが必要。未取得・未実行 |
| その他 | 公開済み・参照画像対応モデルを追加候補とする | 個別確認必須 | 未検討のモデルを無断導入しない |

## 3. GPU実行計画（未実行・再開用）

- 必要メモリ目安（定量実測ではなく計画値）: Qwen-Image-Edit-2511はbfloat16/量子化でVRAM 24GB級（L4 24GB以上を想定）、FLUX.1-Kontext-devも同級。SDXL+ControlNet+IP-AdapterはVRAM 16〜24GB級を想定。A100 40/80GB優先、確保できなければL4 24GB。T4 16GBは軽量マスク・前処理限定。
- 実行順: 1モデルずつ順次評価し、大型モデルの同時常駐禁止。まずQwen-Image-Edit-2511で基準原画+同一姿勢/表情/解像度・複数seedの部分編集、次にSDXL+ControlNet+IP-Adapter、予算内でFLUX.1-Kontext-dev（非商用条件確認後）を比較。各方式3〜5seed、マスク編集とフル生成を比較。
- 初期pilot上限3CU、総上限15CU（提案値、オーナー未承認超過禁止）、最低30CU予備残高維持。開始前にCU残高・他担当セッション・GPU名/VRAM・RAM/ディスク・モデル必要メモリを確認し、自分のセッションのみ終了時に停止する。
- スクリプト骨子: [`scripts/colab_gpu_pipeline.py`](scripts/colab_gpu_pipeline.py)（未実行。dry-runで計画のみ確認可能）。

## 4. 今回制作した比較物（GPU生成ではない）

- [REFERENCE_BOARD.png](REFERENCE_BOARD.png): 既存 `idle.webp`、実測パレット、既存表情12点。
- [DESIGN_COMPARISON.png](DESIGN_COMPARISON.png): 既存基準原画と既存ポーズ6点の監査ボード。**GPU編集候補との比較ではない**。
- 既存原画の不変条件下で `REFERENCE_BOARD.png`/`DESIGN_COMPARISON.png` を生成（Pillow、CPU）。原本の変更・新規デザイン・画像生成は行っていない。

## 5. 判定

- **未達**: 基本原画6種、画像編集比較、1024px原画候補はGPU未実行のため未制作。
- 次回はColabブラウザ/API接続を確保後、上記計画とCU上限を守って `scripts/colab_gpu_pipeline.py` を実行し、同一基準原画に対するQwen/SDXL/FLUX比較を保存する。画像類似度は補助、最終判定は目視（顔・瞳・狐耳・髪飾り・服装・頭身・線画）で行う。
