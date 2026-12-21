# Expert Pipeline Report — See-through / Anime2.5DRig / PNGAL

更新: 2026-12-22 JST
ブランチ: `research/gpu-character-animation-reconstruction`（既存研究ブランチを再利用）
基準原画: `engawa/app/src/main/assets/characters/itako/textures/idle.webp`（SHA-256 `27a28d62830c237a4646fa19433df3ce76455de91f713b8126c0f2fbe4be8eaa`、無改変）
main・既存キャラクター素材・既存53動作は未変更。本ディレクトリは**オーナー確認前の試作候補**であり、製品パックへ未適用。

## 1. 結論（先に事実）

- 既存の専門技術を直接使用し、**See-through公式無料オンラインデモ**で原画1枚から**20レイヤーPSDを実取得**した。欠損・ノイズ・シルエット逸脱を目視/数値検査し、既存原画の画素だけを使って赤い髪飾りを復元、キャラクター輪郭を正本に一致させた修正版PSDを作成した。
- **Anime2.5DRig（MIT、ローカル実行・外部送信なし）**でPSDを実際に自動リギング（20パーツ/揺れもの11本、768×768）し、**待機・瞬き・呼吸・首傾げ・喜び・驚き・呆れ・笑いの8種類**を実録画した。透明アルファ付きWebM（VP9 alpha）8本、代表スチル、コンタクトシート、現行Engawa既存パックとの比較MP4 8本＋まとめ動画を制作した。
- **PNGAL**はローカルサーバーを実起動し、固定PSDの読み込み・アニメーションプレビュー・**出力機能**（高品質WebM/MP4、WebM、GIF、Spritesheet+JSON、設定TXT、PSD）を実ファイルで検証した。**素材生成（Qwen Image Edit 2511）と補間（RIFE）**はNVIDIA CUDA+ComfyUI+専用セットアップが必要で、本機（AMD Radeon 760M 2GB、CUDAなし）では実行不能。UI/APIが未起動を正しく検出し fail-closed することを実測した（RIFE API: HTTP400 `comfy_offline`、status: `comfyOnline=false, rifeReady=false, faceGenerationModels=[]`）。GPU推論を実行したとは主張しない。
- **既存Character Pack schema 1.0への変換スクリプト**を確立し、候補パック `itako_expert_pipeline` が既存オフライン検証器で合格（schema 1.0 / 11 files / 6 textures / 6 expressions / 59 motions / 2 ears）。別キャラクター `aurora_pixel` をテンプレートにした汎用変換テストも合格（9 files / 4 textures / 4 expressions / 15 motions / 0 ears）。
- 品質は正直に評価する: **頭傾げ・呼吸・髪物理の連続運動と透明出力は強み**。一方、既存パックの手描き「驚き」「大笑い」表現は依然として表現力が高く、本試作の表情は既存表情画の再利用で追随した段階であり、**既存素材を自動的に置き換えられる品質ではない**。オーナーへ実物（比較ボード/動画）を提示して判断を得るまでmainへ統合しない。

## 2. 利用条件・ライセンス確認（外部アップロード前）

| 対象 | ライセンス/条件 | 確認・扱い |
| --- | --- | --- |
| See-through 本体 (`shitagaki-lab/see-through`) | **Apache-2.0**（GitHub API確認） | 研究・商用利用可。学習/蒸留は行わず推論デモのみ使用 |
| See-throughオンラインデモ (`24yearsold/see-through-demo`) | Space card **MIT**、ZeroGPU無料枠 | 公式README記載の無料デモ。Space `app.py` を確認: 入力画像は一時ディレクトリへ保存し `finally` で削除、出力PSD/ギャラリーのみ返却。匿名無料枠で1回実行（141.3秒）。有料API・課金なし |
| Stretchy Studio (`MangoLion/stretchystudio`) | **MIT**（Apache-2.0等の混入なしをpackage.json/licenseで確認） | 今回はAnime2.5DRigを採用（どちらか一方でよい要件）。Stretchy Studioは調査のみ |
| Anime2.5DRig (`852wa/Anime2.5DRig`) | **MIT**（ag-psd MIT、MediaPipe FaceMesh Apache-2.0同梱） | ローカルclone（commit `7ddbd9943ea3152561b3dc8348fd752c850f3e95`）をローカルHTTPサーバーで実行。PSD処理はブラウザ内、外部アップロードなし |
| PNGAL (`1mm-module/PNGAL`) | リポジトリ `LICENSE` / `NOTICE` は **Apache-2.0**（README_EN記載、Copyright 2026 1mm-module）。GitHub APIの自動判定は NOASSERTION | ローカルclone（commit `7a00caec16e8e9d6734f3ee5264118f44aec157c`）をローカル実行。Qwen/RIFEモデルは未取得・GPU推論未実行 |
| 原画 `itako/textures/idle.webp` | 既存`ASSET_LICENSE.md`/`LICENSE.md`: 東北イタコ権利は株式会社SSS LLC、Engawaは非公式・非商用・無料二次創作 | 原本は無改変・読み取り専用。公式デモへのアップロードは非商用研究の分割処理1回のみで、公開配布・再配布はしていない。モデル重み・外部サービスへの恒久保存なし |
| 既存表情素材 (`blink.webp` 等) | 同上（既存パック内の正本素材） | 表情差分レイヤーの抽出元として読み取り専用で利用。新規キャラクター絵の生成・改変はしていない |

## 3. See-through 実行とPSD検査

### 3.1 実行条件（実測）

- 入力: 正本 `idle.webp` を白背景に合成した 512×512 RGB（SHA-256一致確認済み）。
- 設定: resolution **768**、seed **42**、`tblr_split=True`、Space revision `1353d30ff7d150c8eba6c8037dc8694151e85498`、実行時間 **141.3秒**、匿名無料枠。
- 取得物: [itako_seethrough_raw.psd](see_through/itako_seethrough_raw.psd) 8,673,966 bytes、デモギャラリー24レイヤー（[gallery_from_demo](see_through/gallery_from_demo/)）、[seethrough_demo_result.json](see_through/seethrough_demo_result.json)。

### 3.2 生PSDの目視・数値検査で判明したこと

- PSDは768×768 RGBA、ピクセルレイヤー20枚（`back hair`, `headwear`, `footwear`, `topwear`, `handwear-l`, `handwear-r`, `face`, `nose`, `mouth`, `ears-l`, `eyewhite-r`, `eyewhite-l`, `ears-r`, `irides-l`, `eyebrow-l`, `eyelash-l`, `irides-r`, `eyebrow-r`, `eyelash-r`, `front hair`）。デモギャラリーは24種あったが空/微小ノイズのみの層（`objects`, `bottomwear`, `neck`等）はPSDに実レイヤーとして入っていない。
- **良好な点**: 前髪・後ろ髪・顔ベース・左右目（白目/瞳/まつ毛/眉）・狐耳・上半身/服・袖/手・足・蝶ネクタイが分離され、後ろ髪の隠れ中心部、前髪下の顔、小物背後の胴体などがInpaintingされていた。描画順（下→上）で合成すると元絵とほぼ同等の見た目になる（[raw_layers_board.png](see_through/psd_inspection/raw_layers_board.png)、[raw_clean_composite_white.png](see_through/psd_inspection/raw_clean_composite_white.png)）。
- **欠損1: 赤い髪飾り（左右の赤玉）が完全に欠落**。`objects`/`earwear`は空で、合成すると赤玉が消え、背後の髪が塗り直されていた（[red_ornaments_missing_ref_top_psd_bottom.png](see_through/psd_inspection/red_ornaments_missing_ref_top_psd_bottom.png)）。→ 正本 `idle.webp` の画素だけを使って2円形マスクで復元し、`headwear`へ統合・最前面へ移動。
- **欠損2: 低アルファのノイズ粉塵**が全画面に散在（例: mouth層 alpha>0 31,934px 中 alpha>128 625px）。→ alpha<16 を0、連結成分50px未満を除去。`nose`は実体なし（最大23pxのノイズのみ）のため削除。
- **描画順/リーギング互換の不整合**: `tblr_split=True` の `irides-l/r`, `eyewhite-l/r`, `eyelash-l/r`, `eyebrow-l/r`, `ears-l/r`, `handwear-l/r` は、Anime2.5DRigの命名正規化（`squash()`がハイフン除去のみで `-l/-r` を分離しない）では未認識だった。→ PSD修正時に左右を正規名（`irides`, `eyewhite`, `eyelash`, `eyebrow`, `ears`, `handwear`）へ統合し、Anime2.5DRig側の左右自動分離機能を使う形へ変換（生PSDは無加工で保存）。
- **デザイン逸脱: 頭頂の髪の盛り上がりが正本より約26px（512換算）高く生成**されていた（[top_compare.png](see_through/psd_inspection/top_hair_silhouette_compare_ref_left_psd_right.png)）。→ 全レイヤーのアルファを正本 `idle.webp` のシルエット（768へ拡縮）でクリップ。修正後アルファbboxは `[218,82,668,731]` で正本 `[217,82,668,731]` と一致（1px差）。
- **既知の構造的限界**: 湯呑みが独立した小物レイヤーではなく `topwear` に焼き込まれた。今回の8動作（頭・顔・胴の微小運動）では破綻しないが、腕を大きく動かすリグや湯呑みを置く動作には別途マスクInpainting分離が必要。

### 3.3 修正版PSDと指標

- [itako_seethrough_fixed_masked.psd](see_through/itako_seethrough_fixed_masked.psd)（正規化・ノイズ除去・赤玉復元・正本シルエットクリップ済み、13レイヤー）
- 指標（[psd_fix_metrics.json](see_through/psd_fix_metrics.json)）: 修正後 vs 正本 白背景合成 **MAE 5.35 / PSNR 23.17dB**（ノイズ除去のみの生合成は MAE 6.15 / PSNR 21.89）。シルエットは一致するが、See-throughの拡散再描画による内部の線・塗りの微差は残る（ピクセル完全一致ではない）。デザイン要素（顔・瞳・髪色・狐耳・着物・配色）の変更は目視で確認されず。

### 3.4 高品質表情レイヤー（既存正本素材の再利用）

See-through標準PSDだけではAnime2.5DRigの汎用`eye_close`/`mouth_open`が簡素な線画になり、既存パックの表情品質に劣った。そこで既存パックの正本表情画像（`blink.webp`, `happy.webp`, `laugh_big.webp`, `surprise.webp`, `pout.webp`）から、変更画素のみを768座標へ1.5倍拡縮して特徴レイヤー化し、表情別PSDバリアントを生成した（[psd_variants](see_through/psd_variants/)、[variants_meta.json](see_through/psd_variants/variants_meta.json)）。新規キャラクター絵の生成ではなく、既存正本画の顔差分の再利用であり、デザイン変更はない。

| バリアント | `eye_close` | `mouth_open` | `mouth_close` | 用途 |
| --- | --- | --- | --- | --- |
| `itako_blink.psd` | blink.webp | なし | idle原画口 | 待機・瞬き・呼吸・首傾げ |
| `itako_joy.psd` | happy.webp | happy.webp口 | idle原画口 | 喜び |
| `itako_laugh.psd` | happy.webp | laugh_big.webp口 | idle原画口 | 笑い |
| `itako_surprise.psd` | blink.webp | surprise.webp口 | idle原画口 | 驚き |
| `itako_tsukkomi.psd` | blink.webp | なし | pout.webp口 | 呆れ |

## 4. Anime2.5DRig による実アニメーション（8種）

### 4.1 実行方法

- ローカルcloneを `python -m http.server` で配信し、Playwright経由でヘッドレスEdge（ANGLE D3D11、AMD Radeon 760M実GPU）を操作。モデル・PSDは外部送信なし。実アプリのWebGLレンダラー・自動リグ・髪物理・内蔵PNG/WebM録画機能を使用。
- 自動リグ結果: `20パーツ / 揺れもの11本を自動リグ / 768×768px`、前髪5房・後髪6房、顔・白目・瞳・まつ毛・閉じ目・眉・開き口・閉じ口を認識（[anime25d_loaded_screenshot.png](anime25drig/anime25d_loaded_screenshot.png)）。録画は透明背景・VP9 alpha WebM・768×768。
- 動きはパラメータを`requestAnimationFrame`で連続駆動（0.12〜0.35秒のsmoothstepブレンド、フレーム画像の差分切替ではない）。髪物理は常時ON。各3秒、seed/駆動式/自動トグルは [anime25d_clips_meta.json](anime25drig/anime25d_clips_meta.json) に記録。

### 4.2 8種の試作結果（実測）

| ID | 動作 | 実フレーム数 | 実効fps | 終了-開始MAE | 内容 |
| --- | --- | ---: | ---: | ---: | --- |
| 01_idle | 待機 | 104 | 34.7 | 4.60 | 自動アイドル・瞬き・髪物理 |
| 02_blink | 瞬き | 170 | 56.7 | 8.29 | 既存blink閉じ目へクロスフェード＋微待機 |
| 03_breathing | 呼吸 | 164 | 54.7 | 8.71 | 胴・胸・頭・前髪の3秒周期呼吸＋自動瞬き |
| 04_head_tilt | 首傾げ | 150 | 50.0 | 5.34 | 首Z回転0→0.62→0＋体・前髪追従・髪物理 |
| 05_joy | 喜び | 157 | 52.3 | 10.41 | 既存happy閉じ目＋笑み口、0.75秒バウンス＋1.5秒揺れ |
| 06_surprise | 驚き | 174 | 58.0 | 6.34 | 既存surprise口、眉上げ・瞳縮小・上方向ジョルト＋減衰 |
| 07_tsukkomi | 呆れ | 150 | 50.0 | 2.26 | 既存pout口＋半目・眉下げ・0.85秒首振り |
| 08_laugh | 笑い | 150 | 50.0 | 6.72 | 既存happy目＋laugh_big口、体・胸バウンス＋口形微変 |

- 各WebM: [anime25drig/clips/](anime25drig/clips/)（例 `01_idle/01_idle.webm`）。代表スチル: [anime25drig/stills/](anime25drig/stills/)。コンタクトシート: 各クリップフォルダ `contact_sheet.png`。表情ピーク比較: [face_peak_board.png](anime25drig/face_peak_board.png)。
- フレーム数はMediaRecorderの実測値。最初の1本は初期化の影響で34.7fps、他は50〜58fps。24fps比較動画へ再サンプリングしている。
- 終了-開始MAEが大きいクリップ（呼吸・喜び・瞬き）は髪物理が3秒で完全に収束しないため。ループ素材にする場合は末尾クロスフェードまたは収束待ちが必要（品質上の残課題）。

## 5. 現行Engawaとの比較動画・評価

- 比較動画（1024×512、24fps、各3秒、同一512pxパネル・同一背景・同一キャラクター位置）: [comparisons/](comparisons/) の `compare_01_idle.mp4` 〜 `compare_08_laugh.mp4`、まとめ [EXPERT_8ACTIONS_COMPARISON.mp4](comparisons/EXPERT_8ACTIONS_COMPARISON.mp4)、ボード [EXPERT_COMPARISON_BOARD.png](comparisons/EXPERT_COMPARISON_BOARD.png)、スチル [comparisons/stills/](comparisons/stills/)。左=A 現行Engawa既存512pxパック（既存素材、傾げ/呼吸は既存ベースラインの簡易変形）、右=B See-through PSD＋Anime2.5DRig。
- **デザイン一貫性**: 顔・瞳・髪・狐耳・着物・配色は既存正本から変更なし。右側もシルエット・位置・サイズを正本に一致させた。赤玉復元・ノイズ除去済み。フレーム目視で二重顔・首切断・目の貫通・髪の重複は確認されなかった。
- **時間方向**: フレーム画像のパラパラ切替ではなく、パラメータ連続変化＋メッシュ変形＋髪物理。頭傾げ・呼吸・待機では髪の追従と微小運動が自然で、現行静止画ベースより生命感が高い。透明WebMで背景透過も保持。
- **既存版との比較（正直な評価）**:
  - 優位: 首傾げ・呼吸・髪 sway の連続運動、頭・胴・目・口の独立制御、透過動画書き出し、外部送信なしのローカル完結。
  - 劣位/課題: 既存パックの手描き「驚き」（白目丸目）や「大笑い」の表現力には表情単体では及ばない。本試作は既存表情画の再利用で品質を確保した段階で、表情バリエーションは6種に限定。湯呑みが胴体に固定。大きな腕/ポーズ動作は未対応。ループ接続は未完成。
- **採用判断**: 品質条件を満たす補助技術（特に頭・髪の連続運動、比較用透過素材）として有望だが、既存素材の置き換えにはオーナーによる実物承認と、表情専用レイヤーの美術調整（PNGAL/Qwenまたは手描き）が必要。低品質素材を製品パックへ無理に採用しない。

## 6. PNGAL 検証（出力は実検証、GPU生成/補間は未実行）

- 実行: ローカルcloneの `pipeline_server.py` をPython venvで起動（port 7866）。固定PSDをWeb UIへ入力。
  - 読込: `12/12 レイヤーをPSDから12枚読み込み`、`PSDレイヤーと顔差分1件を読み込みました`、Layer Editor利用可能、プレビュー描画正常（[pngal_loaded_screenshot.png](pngal/pngal_loaded_screenshot.png)）。トップ画面に「ComfyUIが起動していません」と表示。
- **出力機能（すべて実ファイル生成）**（[pngal/pngal_export_results.json](pngal/pngal_export_results.json)、[pngal/outputs/](pngal/outputs/)）:
  - 高品質WebM: 1,488,753 bytes（サーバーエンコード）
  - 高品質MP4: 983,599 bytes（サーバーエンコード）
  - 通常WebM: 2,248,222 bytes（ブラウザMediaRecorder、同名のため最終保存は通常版）
  - GIF: 2,527,913 bytes
  - Spritesheet+JSON ZIP: 36,124,921 bytes（72フレーム512×512@24fps 3秒、`pngal_animation.json`、Unity/Godot README、17.75MBスプライトシートPNG。ZIP全フレームは容量のため未コミット、メタデータ・シート画像・READMEを抽出保存）
  - 顔差分付きPSD: 1,785,345 bytes / 設定TXT: 31,051 bytes
  - サーバーencode API直接検証: HTTP200、`opencv-VP90`でWebM生成成功。
- **素材生成（Qwen Image Edit 2511）**: `status`で`qwenProfiles.fp8.ready=false`, `gguf.ready=false`, `faceGenerationModels=[]`。UIの生成ボタンは無効・ComfyUIオフライン表示。APIへダミー送信するとサーバーログで400/500（ComfyUI未起動のため、20秒クライアントタイムアウト）。モデル重み未取得・VRAM不足（NVIDIA CUDA必要、プロファイル1/2/3で12/24GB VRAM・60〜90GiB空き）のため**実生成は未実行**。
- **補間（RIFE）**: `status`で`rifeReady=false`, `rifeNodesReady=false`, `rifeModels=[]`。`/api/pipeline/comfy-rife-face-frames`へ実POSTし、HTTP400 `{"code":"comfy_offline", ... "ComfyUIが起動していないか、PNGALから接続できません。"}`を確認（[pngal_capability_probe.json](pngal/pngal_capability_probe.json)）。RIFEワークフローJSON `workflows/PNGAL_rife_face_interpolation_api.json` とモデル（`rife_v4.25.safetensors` 22.7MB）は配布物に含まれるが、ComfyUI/NVIDIA GPUが本機にないため**実補間は未実行**。素材生成・補間を実施したと偽らない。
- 参考: 既存正本表情から作った`eye_open/eye_close/mouth_open/mouth_close`レイヤーをPNGAL PSDへ含めれば、RIFEブレンド対象として利用可能な設計（Anime2.5DRig用バリアントPSDが同等の特徴レイヤーを持つ）。

## 7. Character Pack 変換

- スクリプト: [scripts/convert_to_character_pack.py](scripts/convert_to_character_pack.py)。既存パック（読み取り専用）をテンプレートに、8動作クリップのピークフレームから6表情テクスチャ（512×512 RGBA WebP、各約39KB）を生成し、`rig.json`/`expressions.json`/`motions.json`/`LICENSE.md`/`manifest.json`をschema 1.0で出力。`engawa/tools/character_pack/rehash_pack.py`でハッシュ再計算、`validate_pack.py`で検証。
- 候補パック: [character_pack_candidate/itako_expert_pipeline/](character_pack_candidate/itako_expert_pipeline/)
  - 検証結果: **OK — schema 1.0, 11 files, 6 textures, 6 expressions, 59 motions, 2 ears**（既存53動作＋新規プロトタイプ動作 `blink`,`breathing`,`head_tilt`,`joy`,`tsukkomi`、既存感情トークンは6表情へのエイリアスで全解決）。合計サイズは16MiB上限を大きく下回る。
  - 注: 既存パックへは未設置（`engawa/app/src/main/assets/characters/`は無変更）。schema 1.0は動画/GIFを含めないため、パックには静止WebP表情を格納し、動画は別成果物（WebM/MP4）として保持。
- 汎用性テスト（別キャラ）: `aurora_pixel`をテンプレートに既存4テクスチャをWebP化して変換 → **OK — schema 1.0, 9 files, 4 textures, 4 expressions, 15 motions, 0 ears**（[character_pack_candidate/aurora_pipeline_test/](character_pack_candidate/aurora_pipeline_test/)）。同じ変換工程が別キャラクターに適用可能であることを確認。

## 8. 他キャラクターへの再利用手順（実装済みスクリプト）

1. **権利・外部送信条件を確認**し、対象キャラクターの透明/白背景PNGを用意（非正方形はSee-through側でパディング）。
2. `python scripts/seethrough_online.py --input <char.png> --out <dir> --resolution 768 --seed 42` → 公式無料デモでPSD取得（`tblr_split`は必要時のみ。`--tblr-split`指定時は`fix_seethrough_psd.py`が自動で左右統合）。
3. `python scripts/fix_seethrough_psd.py --raw-psd <raw.psd> --ref <canonical_texture> --out-dir <dir> [--restore-ornaments 0]` → ノイズ除去・正本シルエットクリップ・（itakoは）赤玉復元。別キャラの装飾復元座標はスクリプト内の設定を変更。
4. Anime2.5DRigをローカルcloneし `python -m http.server` で起動。キャラクターの既存表情素材がある場合は `scripts/build_psd_variants.py` の表情マッピングを対象キャラ用に設定して表情バリアントPSDを作成（無い場合は修正版PSDのみで汎用差分を使用）。
5. `python scripts/run_anime25d_clips.py --variants-dir <dir> --out <clips_dir>` で8動作を透明WebM録画（表情・駆動式は`CLIPS`設定をキャラに合わせ調整）。
6. `python scripts/make_expert_comparisons.py --clips-dir <clips_dir> --assets <existing_pack_dir> --out <cmp_dir>` で現行既存パックと同条件比較動画を生成。
7. `python scripts/convert_to_character_pack.py --base-pack <existing_pack_dir> --clips-dir <clips_dir> --out <pack_dir> --character-id <id>` → `validate_pack.py <pack_dir>` で合格確認。オーナー提示前にmain/既存assetsへ入れない。

## 9. 制約・未検証・次工程

- 蒸留・新規モデル学習・教師モデル生成は未実施。有料API・追加課金・外部GPU購入なし。
- GPU必須のPNGAL Qwen素材生成/RIFE補間は本機にNVIDIA CUDAがないため未実行。実行するにはNVIDIA 12GB+（プロファイル1/3）または24GB（2）と空き60〜90GiBが必要。
- 湯呑みの小物分離、腕/手の大きなポーズ動作、表情バリエーション拡大、ループ用の物理収束、Android実機表示・容量・熱評価は未完了。
- 次工程（オーナー承認後）: (a) 湯呑みをマスクInpaintingで独立小物化、(b) 既存表情画から`eye_close`/`mouth_close`バリエーションを増やし手描き品質へ調整、(c) 比較動画を実機/大画面で確認し採用クリップを決定、(d) 承認済みクリップのみCharacter Pack候補・Android素材へ段階展開。
