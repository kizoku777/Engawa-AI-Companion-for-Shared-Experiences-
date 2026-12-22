# Engawa Android 15 デモ動画 インデックス（DEMO_VIDEO_INDEX）

> **重要**: 大容量MP4動画・スクリーンショット・生JSONLログ・東北イタコPSD素材は著作権・容量制約のため **GitHubリポジトリに一切含めていません**。すべて下記ローカルディレクトリに保管されています。

ローカルルート:
`C:\Users\junca\.gemini\antigravity\scratch\engawa-android-demo-videos\`

## 1. 無編集生録画MP4（`raw/`・全10本・合計 `453.38 MB`）

すべて Android 15 (API 35) `EngawaP17` のホスト側 `adb emu screenrecord` 録画を 1:1 H.264/MP4（`1080×2400` 縦画面・`yuv420p`・`+faststart`・視覚編集/補間ゼロ）へ変換済み。

| ID | ファイル名 | 解像度 | 実測FPS | 尺 | 容量 | 証拠区分 |
|---|---|---:|---:|---:|---:|---|
| **A** | `raw/A_solo_game_commentary_3min.mp4` | 1080×2400 | 22.87 | 180.00s | 60.45 MB | 模擬台本 + 実Android制御・実PSD 18表情 |
| **B1** | `raw/B_part1_duo_game_commentary.mp4` | 1080×2400 | 21.22 | 157.54s | 57.76 MB | **GPU生成リプレイ** (`Qwen3-8B` T4, 24発話) + 実Android 2人制御 |
| **B2** | `raw/B_part2_duo_game_commentary.mp4` | 1080×2400 | 21.36 | 157.04s | 64.91 MB | 模擬台本（VOICEROID風掛け合い）+ 実Android 2人制御 |
| **C** | `raw/C_user_interruption_3min.mp4` | 1080×2400 | 22.71 | 179.96s | 72.26 MB | 模擬台本 + 実 `LookaheadQueue` 破棄 (`16`件) |
| **D** | `raw/D_sudden_twists_2min.mp4` | 1080×2400 | 22.19 | 127.25s | 54.53 MB | 模擬台本 + 実Android 急展開即応 |
| **E** | `raw/E_daily_chat_3min.mp4` | 1080×2400 | 20.56 | 180.00s | 40.21 MB | 模擬台本 + 実Android 日常雑談（否定・引用・共感） |
| **F** | `raw/F_old_vs_new_comparison_2min.mp4` | 1080×2400 | 20.30 | 128.00s | 50.06 MB | 同一入力での 旧(A) vs 新(E) リアルタイム並列比較 |
| **G** | `raw/G_anim_solo_idle_60s.mp4` | 1080×2400 | 19.45 | 67.75s | 9.03 MB | 実描画アニメーション監査（1人待機・遷移・足元ガイド） |
| **H** | `raw/H_anim_duo_independent_60s.mp4` | 1080×2400 | 19.56 | 66.88s | 14.23 MB | 実描画アニメーション監査（2人独立感情・非同期呼吸/瞬き） |
| **I** | `raw/I_anim_duo_banter_sync_120s.mp4` | 1080×2400 | 20.49 | 125.79s | 29.94 MB | 実描画アニメーション監査（2人連続掛け合い・破棄 `6`件） |

## 2. 無劣化結合版（`edited/`）

| ID | ファイル名 | 解像度 | 実測FPS | 尺 | 容量 | 備考 |
|---|---|---:|---:|---:|---:|---|
| **B** | `edited/B_duo_game_commentary_5min.mp4` | 1080×2400 | 21.29 | 314.58s | 122.67 MB | `B1` + `B2` を `ffmpeg -c copy` 無劣化結合（`concat_B.txt` 使用）。`02:36` 付近に1発話の重複あり。 |

## 3. 検証用キーフレーム・スクリーンショット（`screenshots/`）

- MP4から直接抽出した全10本分の検証キーフレーム:
  - `screenshots/kf_A_solo_game_commentary_3min.png`
  - `screenshots/kf_B_part1_duo_game_commentary.png`
  - `screenshots/kf_B_part2_duo_game_commentary.png`
  - `screenshots/kf_C_user_interruption_3min.png`
  - `screenshots/kf_D_sudden_twists_2min.png`
  - `screenshots/kf_E_daily_chat_3min.png`
  - `screenshots/kf_F_old_vs_new_comparison_2min.png`
  - `screenshots/kf_G_anim_solo_idle_60s.png`
  - `screenshots/kf_H_anim_duo_independent_60s.png`
  - `screenshots/kf_I_anim_duo_banter_sync_120s.png`
- 録画中に取得した各シナリオ中間キャプチャ:
  - `screenshots/<clip_name>.png`

## 4. 実行ログ（`logs/`・全10本）

- `logs/scenario_A.jsonl` (`14,050 B`)
- `logs/scenario_B.jsonl` (`12,582 B`)
- `logs/scenario_B_p2.jsonl` (`12,040 B`)
- `logs/scenario_C.jsonl` (`15,452 B`)
- `logs/scenario_D.jsonl` (`9,706 B`)
- `logs/scenario_E.jsonl` (`12,317 B`)
- `logs/scenario_F.jsonl` (`9,474 B`)
- `logs/scenario_G.jsonl` (`3,926 B`)
- `logs/scenario_H.jsonl` (`3,961 B`)
- `logs/scenario_I.jsonl` (`10,680 B`)

## 5. GitHub上の成果物（`research/android-demo-video-evaluation/`）

- [DEMO_VIDEO_REPORT.md](DEMO_VIDEO_REPORT.md) — 評価レポート・課題タイムコード
- [DEMO_VIDEO_INDEX.md](DEMO_VIDEO_INDEX.md) — 本インデックス
- [REPRODUCE.md](REPRODUCE.md) — 同一シナリオ再撮影・再評価手順
- [metrics/demo_metrics_summary.json](metrics/demo_metrics_summary.json) — 機械可読メトリクス
- [metrics/demo_metrics_summary.csv](metrics/demo_metrics_summary.csv) — 表形式メトリクス
- [scripts/transcode_and_concat.py](scripts/transcode_and_concat.py) — 1:1 MP4変換・B無劣化結合スクリプト
- [scripts/analyze_demo_logs.py](scripts/analyze_demo_logs.py) — JSONL・MP4解析スクリプト
