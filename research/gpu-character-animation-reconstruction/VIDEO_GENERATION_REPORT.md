# VIDEO_GENERATION_REPORT — GPU Image-to-Video 評価状況

更新: 2026-12-21  
GPU利用: **未実行 / 0.00 CU**

## 1. 候補モデルとライセンス

| 候補 | ライセンス（公式確認） | 備考 |
| --- | --- | --- |
| Wan2.2-TI2V-5B (`Wan-AI/Wan2.2-TI2V-5B`, `Wan-Video/Wan2.2`) | **Apache-2.0**（Hugging Face API license=apache-2.0, gated=false、GitHub License.txt Apache-2.0） | 第一候補。Image-to-Video。GPU要件・VRAMは実行環境で確認必要 |
| その他公開Image-to-Video | 個別確認必須 | ライセンス・GPU予算適合モデルのみ候補。無断で導入しない |

有料生成API・追加課金・外部GPU購入は禁止。A100以上優先、L4 24GB可、T4は軽量処理限定。

## 2. 実行計画（未実行）

- 基準原画またはオーナー承認済み基本原画を入力に、キャラクター位置・カメラ固定、背景・服装変更禁止で短いpilot映像を生成。
- 優先3〜5動作: 通常待機・呼吸、瞬き・視線、首傾げ、嬉しそうな微笑み、無言のツッコミ等（要求15動作は段階展開）。
- 待機5〜10秒、個別反応1〜4秒。初期pilot上限3CU、総上限15CU（提案値・オーナー承認なしで超過禁止）、30CU予備残高維持。自分のセッションのみ終了時停止。
- 生成後はフレーム単位で顔一致・瞳/髪飾り消失・服装変化・耳/手の数・輪郭ちらつき・身体/背景移動を検査。破綻は補間でごまかさず不採用。

## 3. 今回制作した映像（GPU生成ではない）

以下は既存 `itako` 512pxアセットをCPU（Pillow + imageio-ffmpegのローカルffmpeg）で再構成した**ベースライン確認用デモ**であり、GPU生成動画・新規リグ・品質向上の証拠ではない。各動画内にもその旨を明記している。

- `IDLE_DEMO.mp4`: 既存 `idle.webp` と `blink.webp` の10秒・30fps・512×512ベースライン。
- `RIG_COMPARISON.mp4`: 左=既存テクスチャ（A）、右=簡易CPUアフィンによる参考ベースライン（**新規リグではない**）。
- `ANIMATION_COMPARISON.mp4`: 既存ポーズ8点のベースライン切替。
- `EMOTION_COMPARISON.mp4`: 既存表情18点のベースライン切替。
- `HUMOR_DEMO.mp4`: 既存表情8点のベースライン切替。

## 4. 結果・未達

- **未達**: Wan2.2等によるI2V pilot、GPU生成比較映像、背景透過の時系列処理、ループ化、非整合姿勢の接続検証は未実施。
- `TEMPORAL_CONSISTENCY_REPORT.md` の検査指標はGPU生成後用の計画であり、既存ベースライン動画へ適用した品質評価値ではない。
- 次回はColab接続後に `scripts/colab_gpu_pipeline.py --stage video` を実行し、pilot結果を本レポートへ追記する。
