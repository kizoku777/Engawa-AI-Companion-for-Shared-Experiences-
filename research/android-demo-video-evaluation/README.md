# Engawa Android 15 実動作デモ動画制作・評価（A〜I）

Android 15（API 35）エミュレーター `EngawaP17`（`1080×2400` 縦画面）上で、**東北イタコ PSD立ち絵18表情システム** を実際に稼働させて撮影した全9本（A〜I・動画Bは前後半2分割の計10クリップ＋無劣化結合版）の評価成果物です。

> **重要（素材・動画の扱い）**: 大容量MP4動画・スクリーンショット・生JSONLログ・再配布権限のない立ち絵PSD素材は **GitHubに一切同梱していません**。すべてローカル専用ディレクトリ（`C:\Users\junca\.gemini\antigravity\scratch\engawa-android-demo-videos\`）に保管されています。

## ドキュメント一覧

| ファイル | 内容 |
|---|---|
| [DEMO_VIDEO_REPORT.md](DEMO_VIDEO_REPORT.md) | 証拠レベル分離・A〜I実測メトリクス・G/H/Iアニメーション検証・タイムコード付き課題報告 |
| [DEMO_VIDEO_INDEX.md](DEMO_VIDEO_INDEX.md) | 全10本の無編集生MP4（計 `453.38 MB`）・動画B 5分結合版（`122.67 MB`）・キーフレーム・JSONLログ索引 |
| [REPRODUCE.md](REPRODUCE.md) | T3 CodeのGPU研究成果（A4-E2以降）更新後に同一シナリオを再撮影・比較するための再現手順 |
| [metrics/demo_metrics_summary.json](metrics/demo_metrics_summary.json) | 実測JSONLログ＋MP4プローブの機械可読集計 |
| [metrics/demo_metrics_summary.csv](metrics/demo_metrics_summary.csv) | 同上のCSV表 |
| [scripts/transcode_and_concat.py](scripts/transcode_and_concat.py) | ホスト側録画WebMの1:1 MP4変換および動画B無劣化結合スクリプト |
| [scripts/analyze_demo_logs.py](scripts/analyze_demo_logs.py) | JSONLログ・MP4解析スクリプト |

## 現在の立ち位置（証拠レベルの分離）

- **実証済み（Android 15 実動作）**: PSD 18表情の実描画、1人・2人独立の感情/表情/呼吸/まばたき制御、旧(A) vs 新(E)の同一入力並列比較（動画F）、実 `LookaheadQueue` による先読み破棄（動画C: `16`件・動画I: `6`件）、軽量メモリ動作（Java最大 `5.93 MB` / Native最大 `40.17 MB`）。
- **リプレイ／模擬**: 動画B前半（24発話）は `Qwen/Qwen3-8B`（T4 4bit float16, P50 `13.89s`）事前生成ログのリプレイ、その他は固定台本＋実制御経路。
- **未達・未実施**: リアルタイム `2–3s` 生成（T3 A4-E2待ち）、実ゲーム画面キャプチャ＋VLM/OCR認識、物理スマホ実機GPUでの `30–60 fps` 測定、人間主観評価、Irodori TTS（対象外）。
