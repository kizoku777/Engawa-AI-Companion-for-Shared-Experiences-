# PERFORMANCE_REPORT — 性能・容量・実機評価の現状

更新: 2026-12-21

## 1. 今回実施したCPU作業（実測）

環境: Windows、Python 3.15.2、Pillow 13.0.0、numpy 2.5.5、imageio-ffmpeg 0.8.2（ローカルffmpegバイナリ）。GPUなし。

- `REFERENCE_BOARD.png`: 1800×1240 PNG（既存512px素材の監査ボード）。
- `DESIGN_COMPARISON.png`: 1600×960 PNG（既存原画と既存ポーズの比較ベースライン）。
- `IDLE_DEMO.mp4`: 512×512、30fps、10秒、H.264 baseline確認用（CPU生成）。
- `RIG_COMPARISON.mp4`: 1024×512、30fps、8秒（左=既存、右=簡易CPUアフィン参考。新規リグではない）。
- `ANIMATION_COMPARISON.mp4`: 512×512、24fps、約8.8秒。
- `EMOTION_COMPARISON.mp4`: 512×512、24fps、約14.4秒。
- `HUMOR_DEMO.mp4`: 512×512、24fps、8秒。

※ 上記はすべて既存512pxアセットのCPUベースラインであり、GPU生成・新規リグの性能ではない。動画サイズは各37〜120KB程度（H.264 CRF 26〜27）。

## 2. 未実施の必須評価（実機性能として報告しない）

- Motorola edge 40実機: 描画p50/p95/p99、初回ロード時間、RAM使用量、フレーム落ち、長時間再生（30/60/120分）、電池・発熱。
- 512/768/1024px、12/24/30/60fps、補間有無、PNG/WebP連番/Animated WebP/スプライトシート/独立パーツ再生の比較。
- 追加素材容量5/10/20/30MBでの画質・圧縮率・メモリ比較。
- GPU生成素材・新規独立パーツが存在しないため、これらを用いた性能測定は不能。

## 3. 既存研究の参考値（再測定なし）

Stage 4研究ブランチ（`research/character-visual-consistency-stage4`）は既存512px素材のCanvas描画について、Edge 60fpsソフトウェア描画p50/p95等の測定、Java 2時間の頂点計算・GC評価、接地/jerk改善を報告している。本ブランチはそれらを再実行・再測定しておらず、数値を自研究の成果として流用しない。

## 4. 次回評価計画

GPU素材制作後、同一背景・同一サイズ・同一イベント・同一再生条件でA〜E方式を比較し、実機Motorola edge 40で上記指標を測定する。実機未検証の値を実機性能として報告しない。
