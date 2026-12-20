# Colab 計算ユニット（CU）・GPU 利用記録

- 記録日: 2026-12-21（JST）
- 公式手段: WSL Ubuntu の公式 Colab CLI `/home/sou/.local/bin/colab --auth adc`（ADC 認証、CLI version 0.8.1）
- 許可 GPU: A100 40GB/80GB、H100、H200 のみ。L4/T4 へのフォールバック禁止。
- 予算: pilot 上限 3 CU、総上限 20 CU、残高 30 CU 以上を維持。研究時間は GPU 取得から最大 6 時間を目安。
- 最終状態（2026-12-21 06:45 JST）: **A100 を取得できず GPU 研究未開始（3 回のリトライが HTTP 503）・自前 GPU セッション 0・消費 CU 0.00・残高 74.39 CU・有料 API 0 回**。状態保存して停止。

## 1. 残高・使用率の確認

| 時刻 (UTC) | 残高 (CU) | Usage rate | Active assignments | sessions |
|---|---:|---:|---:|---|
| 2026-12-20 20:42Z 頃（開始時） | 74.39 | 0.00/hr | 0 | 0 |
| 2026-12-20 20:53Z（attempt 1 前） | 74.39 | 0.00/hr | 0 | 0 |
| 2026-12-20 20:57Z（attempt 1 失敗後） | 74.39 | 0.00/hr | 0 | 0 |
| 2026-12-20 21:17Z（attempt 2 開始前） | 74.39 | 0.00/hr | 0 | 0 |

## 2. A100 取得試行

| UTC 時刻 | セッション名 | コマンド | 結果 |
|---|---|---|---|
| 2026-12-20 20:53:50Z | `engawa-glimmer-pilot` | `colab --auth adc new --gpu A100 -s engawa-glimmer-pilot` | 約 3.5 分後に **HTTP 503**（A100 capacity temporarily unavailable）。セッション未作成。 |
| 2026-12-20 21:02Z 頃 | — | `colab --auth adc new --gpu H100 -s engawa-glimmer-pilot` | Backend rejected accelerator 'H100'（quota/entitlement なし）。セッション未作成。 |
| 2026-12-20 21:05Z 頃 | — | `colab --auth adc new --gpu A100 --high-mem -s engawa-glimmer-pilot` | **HTTP 503**。セッション未作成。 |
| 2026-12-20 21:17:18Z | `engawa-glimmer-pilot` | `scripts/colab_a100_retry.ps1` attempt 2/3（20 分間隔） | 21:20:41Z に **HTTP 503**。セッション未作成、20 分待機。 |
| 2026-12-20 21:40:41Z | `engawa-glimmer-pilot` | `scripts/colab_a100_retry.ps1` attempt 3/3 | 21:44:04Z に **HTTP 503**。スクリプト終了（EXHAUSTED attempts=3）。セッション未作成。 |

- 3 回の試行間隔は 20 分（attempt1→2 は 23m28s、attempt2→3 は 20m00s）。各試行は約 3m23s〜3m30s で 503 を返した。
- 最終確認（2026-12-20 21:45Z / 2026-12-21 06:45 JST）: 残高 **74.39 CU**、Usage rate **0.00/hr**、Active assignments **0**、`colab sessions` は **No active sessions**。
- 正本ログ: `logs/a100_retry.log`。12 時間の待機上限を機械的に継続することはせず（対話セッションの安全な自動再開が不可）、状態を `RESEARCH_STATE.json` に保存して停止した。A100 確保後の再開手順は `REPRODUCE.md` §2–§6。

## 3. セッション管理

- 作成した自前 GPU セッション: なし（0）。待機のためだけの runtime 維持なし。
- 他研究セッション: 開始時 0。`stop --all` や他セッション操作は一度も実施していない。
- 終了時: 自前セッションが存在しないため `colab stop -s engawa-glimmer-pilot` は不要（実行していない）。`colab sessions` で active 0 を確認済み。将来 A100 取得時は実験完了後に必ず自セッションのみ停止し `sessions`/`usage` を記録する。

## 4. 予算制約への影響

- 消費 CU: **0.00 CU**（教師推論・モデルビルド・ダウンロードはすべて未実行）。
- 残高: 74.39 CU のまま。予備 30 CU を大きく上回る。
- 有料外部 API: 0 回（DeepSeek、OpenAI 等）。Colab 以外の有料計算なし。
- ローカル CPU 作業（データ凍結、評価スクリプト、テスト、動画 16MB ダウンロード、画像準備）のみ実施。

## 5. 取得できた場合の記録テンプレート

- セッション開始 / 終了時刻、GPU 名・VRAM、CU rate、開始/終了残高、消費 CU、`sessions` 終了確認
- Glimmer GGUF / mmproj ダウンロード時刻・サイズ・SHA-256
- Nemotron モデルロード時刻・peak VRAM
- 各ジョブの開始/終了時刻と出力結果パス
- 終了時 `colab stop -s engawa-glimmer-pilot` 実行と active assignments 0 確認
