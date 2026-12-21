# FINAL_REPORT — Engawa GPU Character & Animation Reconstruction

更新: 2026-12-21 23:45 JST
ブランチ: `research/gpu-character-animation-reconstruction`（基点 `origin/main` `0c02739`）
モデル: `opencode-go/deepseek-v4.1-flash`
**CU使用: 0.00 / GPU生成: 未実行（GPU割当HTTP 503・セッション未作成）**

## 1. 結論（先に事実）

本研究のGPU必須部分（画像編集モデルによる基本原画制作、SAM2パーツ分割、Wan2.2 Image-to-Video、外部リグ比較用の新規素材）は、**認証済みColab CLIでA100×2回・L4×7回の割当を試行したが、すべてバックエンドHTTP 503（容量不足）でセッションを作成できず実行していない**。ライブ確認ではCU残高 **271.46 CU**、Usage rate 0.00/hr、Active assignments 0、稼働中セッション0（他担当セッションなし）。ローカルにNVIDIA GPUもない（AMD Radeon 760M 2GB、torch CPUのみ、diffusersなし）。23:45 JST時点で残高271.46のまま（消費0.00 CU）、停止対象セッションなし。指示「GPUを取得できない場合は状態保存して停止する。CPUによる代替研究を大量に行わない」に従い、GPU生成をCPUで代替せず状態を保存して停止した。

GPU実行用パイプラインは `scripts/gpu/` に準備済み（[README](scripts/gpu/README.md)）: Qwen-Image-Edit-2511（Apache-2.0、Q4_K_M GGUF transformer + base encoder/VAE）、SAM2.1 hiera-large（Apache-2.0）、Wan2.2-TI2V-5B Diffusers（Apache-2.0）、およびローカルのマスク合成/パーツ排他分割・再合成検査/マット・アニメWebP・既存版比較MP4生成。**実GPUでは未実行**（生成時間・VRAMピーク・出力画質は未検証）。

そのため、**GPU生成素材・新規リグ・目視で明確な品質向上を確認できるGPU比較映像は未完成**である。これは失敗として明記し、ベースラインCPU動画をGPU成果と偽装しない。

## 2. 完了したCPU成果

### デザイン固定・参照
- [CHARACTER_DESIGN_LOCK.md](CHARACTER_DESIGN_LOCK.md): 既存 `itako/textures/idle.webp` を基準原画に固定（SHA-256 `27a28d62830c237a4646fa19433df3ce76455de91f713b8126c0f2fbe4be8eaa`）、顔・瞳・髪・狐耳・服装・配色・頭身・画風の変更禁止を明記。
- [REFERENCE_BOARD.png](REFERENCE_BOARD.png): 基準原画＋実測パレット＋既存表情12点の参照ボード（原本無改変）。
- [COLOR_PALETTE.json](COLOR_PALETTE.json): `idle.webp` 実測ドミナント色（alpha>128、4bit量子化）＋既存rig宣言色。
- [CHARACTER_GEOMETRY.json](CHARACTER_GEOMETRY.json): 既存 `rig.json` の關節・狐耳・顔アンカー・描画順・limits/springsと実測alpha bbox（146..445, 56..487 / center 295.5, 271.5）。
- [DESIGN_COMPARISON.png](DESIGN_COMPARISON.png): 基準原画と既存ポーズの監査ベースライン（GPU画像編集候補との比較ではない）。

### 実行可能なCPUベースライン映像（既存512px素材のみ）
- [IDLE_DEMO.mp4](IDLE_DEMO.mp4)（10秒/30fps/512×512）
- [RIG_COMPARISON.mp4](RIG_COMPARISON.mp4)（8秒/30fps/1024×512、右側は簡易CPUアフィン参考であり新規リグではない）
- [ANIMATION_COMPARISON.mp4](ANIMATION_COMPARISON.mp4)（既存ポーズ8点）
- [EMOTION_COMPARISON.mp4](EMOTION_COMPARISON.mp4)（既存表情18点）
- [HUMOR_DEMO.mp4](HUMOR_DEMO.mp4)（既存表情8点）

各動画内に「CPU baseline / GPU・新規リグ未実行」を明記。既存素材の上書き・削除なし。

### 調査・設計・監査文書
- [IMAGE_GENERATION_REPORT.md](IMAGE_GENERATION_REPORT.md): Qwen-Image-Edit-2511（Apache-2.0、gated=false）、FLUX.1-Kontext-dev（FLUX.1-dev Non-Commercial License、gated=auto）、SDXL+ControlNet+IP-Adapter（OpenRAIL++-M + Apache-2.0）の要件・比較条件・実行計画。GPU未実行を明記。
- [PART_SEGMENTATION_REPORT.md](PART_SEGMENTATION_REPORT.md): 既存パックのパーツ資産監査（表情27/ポーズ38/レイヤー18/直下20、一部重複・全身レイヤー問題）、SAM2（Apache-2.0）による分割・Inpainting計画。未実行を明記。
- [VIDEO_GENERATION_REPORT.md](VIDEO_GENERATION_REPORT.md): Wan2.2-TI2V-5B（Apache-2.0）計画、I2V優先動作、未実行を明記。
- [TEMPORAL_CONSISTENCY_REPORT.md](TEMPORAL_CONSISTENCY_REPORT.md): フレーム検査計画、GPU生成動画0本を明記。
- [RENDERER_COMPARISON.md](RENDERER_COMPARISON.md): A現行 / B既存エンジン+独立パーツ / C Inochi2D・Live2D型リグ / D GPU事前生成動画 / Eハイブリッドの比較。Eを有望候補として設計。
- [EXTERNAL_TECHNOLOGY_REPORT.md](EXTERNAL_TECHNOLOGY_REPORT.md): Inochi2D/Inochi Creator（BSD-2-Clause）、Live2D（プロプライエタリ）、Rive Android（MIT）、Spine（プロプライエタリ）、Godot（MIT）の公式確認。
- [LICENSE_AUDIT.md](LICENSE_AUDIT.md): モデル・外部技術・既存キャラクター素材（SSS LLC権利、非公式・非商用二次創作）の監査。
- [ANDROID_INTEGRATION_HANDOFF.md](ANDROID_INTEGRATION_HANDOFF.md): 既存 `CHARACTER_PACK_SPEC.md` schema 1.0・既存53動作・LEGACYフォールバックを維持するハイブリッド統合設計。API呼び出し増加なし。
- [CHARACTER_PACK_CANDIDATE.md](CHARACTER_PACK_CANDIDATE.md): 次段階のパック候補構成案（新規GPU素材未制作のため実パックではない）。
- [PERFORMANCE_REPORT.md](PERFORMANCE_REPORT.md): CPU作業の実測と、実機性能未検証の明記。
- [CU_USAGE.md](CU_USAGE.md): ライブ確認（残高271.46 CU・他セッション0）、A100/L4 HTTP 503試行ログ、0.00 CU・セッション未作成・停止対象なしの記録。
- [FAILURE_CASES.json](FAILURE_CASES.json): GCA-F001〜F008（Colab CLI接続済みだがGPU割当HTTP 503、ローカルGPUなし、未実行工程、ライセンス制約、ベースライン限界）。
- `scripts/gpu/`: GPU実行用パイプライン一式（[README](scripts/gpu/README.md)、実GPU未実行）。
- [REPRODUCE.md](REPRODUCE.md): CPU再生成コマンドとGPU再開手順。
- [ANTIGRAVITY_ART_QA_HANDOFF.md](ANTIGRAVITY_ART_QA_HANDOFF.md): 美術品質・描画品質確認をAntigravityへ引き継ぐためのチェックリストと現状サマリー。

## 3. 既存研究の参照（重複回避）

- `research/character-visual-consistency-stage4`（基準原画 `idle.webp`、既存不具合・残存課題 S4-RES-01〜03、接地/狐耳/スプリング/口パク保護、HUMAN_AB_EVALUATION.html）を参照。再実行・上書きなし。
- `feature/portable-character-animation`（`CHARACTER_PACK_SPEC.md` schema 1.0、`CharacterPackLoader`、`itako`/`aurora_pixel` パック仕様）を参照。コード変更なし。
- `research/character-experience-visual-qa`、`integration/phase18-character-experience` を参照。
- 既存53動作・既存パック・既存原画・他担当worktree（`feature/real-device-ux-turbo-anim` の未コミット変更を含む）は一切変更していない。

## 4. 未達・次回再開時の優先事項

1. **Colab A100以上/L4 24GBを再取得**（`colab --auth adc usage/sessions`で残高・他セッション確認後、A100優先/L4可を有界試行。503継続なら再度状態保存して停止。pilot≤3CU・総≤15CU・予備≥30CU維持）。
2. `scripts/gpu/setup_qwen.py` → `qwen_pilot.py` を1件ベンチマーク後に6種（湯呑みなし基本姿勢、自然な微笑み、首傾げ、身を乗り出す、手を使ったツッコミ、大笑い）を複数seed・マスク合成で比較。FLUX.1-Kontext-devは非商用・gatedのため製品候補から除外。蒸留LoRA不使用。
3. SAM2.1で顔・瞳・まぶた・眉・口・前髪・横髪・後ろ髪・狐耳・髪飾り・首・胴体・腕・手・小物を分割・Inpaintingし、透過原本＋関節/描画順/マスクを保存。原画との再合成差分を目視検査。
4. Wan2.2-TI2V-5Bで待機・瞬き/視線・首傾げ・微笑み・無言ツッコミ等3〜5動作のpilot生成、フレーム単位で同一性・破綻検査。破綻は不採用。
5. 1024px原本→512/768/1024、WebP/PNG連番/スプライト/独立パーツ、容量5/10/20/30MB、fps12/24/30/60を比較し、Motorola edge 40実機で性能・電池・発熱を測定。
6. オーナーによる基本原画承認後に主要動作へ段階展開。全53動作の大量生成は成功条件にしない。
7. Antigravityへ [ANTIGRAVITY_ART_QA_HANDOFF.md](ANTIGRAVITY_ART_QA_HANDOFF.md) と参照ボード・ベースライン動画を渡し、美術品質・描画品質を確認。

## 5. 品質・制約の遵守

- 既存デザインを新規作成していない。既存原画・既存素材は無改変・無削除。
- 有料生成API 0回、追加課金 0円、外部GPU購入なし、モデル重みのGitHub pushなし。
- 既存の他担当GPU/Colabセッションへの干渉なし。自分のGPUセッションなし。
- 品質向上・GPU生成・実機性能について、未検証の値を成果として主張していない。


## 6. ???????????????2026-12-22 JST?

GPU????????????????????????????????? [expert-pipeline/EXPERT_PIPELINE_REPORT.md](expert-pipeline/EXPERT_PIPELINE_REPORT.md)?

- **See-through ??????**?HF Space?MIT???ZeroGPU???? `idle.webp`????????768px/seed42?????20????PSD?????141.3????PSD???????????????????????26px???`-l/-r`???????????????????????????????????????????PSD??????? vs ?? MAE 5.35 / PSNR 23.17dB?????? `topwear` ???????????????????
- **Anime2.5DRig**?MIT???????????PSD????????20???/????11??768?768???????????????????????????8?????WebM?VP9 alpha????????????????????????Engawa????????????MP4 8??????????????/??????????blink/happy/laugh_big/surprise/pout????????????????????
- **PNGAL**?Apache-2.0?????????????PSD???????????????????WebM/MP4/GIF/Spritesheet+JSON/??TXT/PSD???????Qwen Image Edit 2511?????RIFE??NVIDIA CUDA+ComfyUI???????????UI/API? `comfy_offline` / ??????????????????GPU??????????
- **Character Pack??**: schema 1.0?? `itako_expert_pipeline` ?????????????11 files, 6 textures, 6 expressions, 59 motions, 2 ears?????? `aurora_pixel` ??????????????????9 files, 4 textures, 4 expressions, 15 motions, 0 ears??????????????????main????
- **????**: ??????????????????????????????????????/??????????????????????????????????????????????????????????????
