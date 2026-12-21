# Colab 計算ユニット（CU）・GPU 利用記録

- 記録日: 2026-12-21（JST）
- 公式手段: WSL Ubuntu の公式 Colab CLI 0.8.1 `/home/sou/.local/bin/colab --auth adc`（ADC 認証）
- GPU 方針の更新: 初回は A100/H100/H200 のみだったが、ユーザー指示により **優先順 A100 80GB/H100+ → A100 40GB → L4 24GB**、**L4 使用許可**、**T4 フォールバック禁止** に変更。本研究は A100 不調のため L4 で実施。
- 予算: pilot 上限 **3 CU**、総上限 20 CU、最低残高 **30 CU** 維持。
- **最終結果: L4 セッション 1 回、消費 2.93 CU（pilot 上限内）、残高 71.46 CU（≥30）、有料 API 0 回。自セッション停止済み、active 0、usage rate 0.00/hr。**

## 1. 残高・消費の推移

| 時刻 (JST / UTC) | 残高 (CU) | Usage rate | Active | 備考 |
|---|---:|---:|---:|---|
| 2026-12-21 12:53 JST / 03:53Z | 74.39 | 0.00/hr | 0 | 再開開始時 |
| 2026-12-21 13:12–13:16 JST / 04:12–04:16Z | 74.39 | 0.00/hr | 0 | A100 retry attempt 1/3 が HTTP 503（L4 許可後に停止） |
| 2026-12-21 13:24 JST 頃 / 04:24Z | 74.39 | 2.73/hr | 1 | **L4 セッション `engawa-glimmer-pilot-l4` 作成成功**（L4 23.66GB, sm89, 252GB free, 12 vCPU） |
| 2026-12-21 13:30:35 JST / 04:30:35Z | 74.18 | 2.73/hr | 1 | 開始約 6 分時点 |
| 2026-12-21 13:37 JST / 04:37Z | 73.96 | 2.73/hr | 1 | |
| 2026-12-21 13:42 JST / 04:42Z | 73.73 | 2.73/hr | 1 | llama.cpp CUDA ビルド・GGUF 取得完了 |
| 2026-12-21 13:45:38 JST | 73.51 | 2.73/hr | 1 | Glimmer server 起動後、screen 開始前 |
| 2026-12-21 13:52:02 JST | 73.28 | 2.73/hr | 1 | |
| 2026-12-21 14:00:13 JST | 72.82 | 2.73/hr | 1 | |
| 2026-12-21 14:07:39 JST | 72.59 | 2.73/hr | 1 | |
| 2026-12-21 14:08:53 JST | 72.59 | 2.73/hr | 1 | |
| 2026-12-21 14:16:23 JST | 72.14 | 2.73/hr | 1 | vision_only 開始前 |
| 2026-12-21 14:19:07 JST | 71.91 | 2.73/hr | 1 | vision_only 12/20 時点 |
| 2026-12-21 14:32:12 JST 頃 | **71.46** | 2.73/hr | 1→0 | **`colab stop -s engawa-glimmer-pilot-l4` 実行、Session terminated** |
| 2026-12-21 14:32:12 JST（停止直後確認） | **71.46** | **0.00/hr** | **0** | `colab sessions`: No active sessions found |
| 2026-12-21 14:47 頃（最終確認） | 71.46 | 0.00/hr | 0 | 追加消費なし |

- **消費 CU = 74.39 − 71.46 = 2.93 CU**（pilot 上限 3.00 CU 以内、総上限 20 CU 以内）。残高 71.46 CU は最低残高 30 CU を 41.46 CU 上回る。
- セッション作成〜停止の経過は約 67 分（2.73 CU/hr × 1.12h ≈ 3.06 だが、実請求差分は 2.93 CU。ダッシュボード/使用量の粒度と記録時刻差を含む）。**pilot 上限を超える前に停止**し、追加セッションは作成していない。

## 2. A100 試行（L4 許可前）

初回ターン（2026-12-20 UTC）および再開直前に A100 を試行し、すべて HTTP 503（A100 capacity unavailable）だった。H100 はアカウントの quota/entitlement で拒否、A100 --high-mem も HTTP 503。消費 CU は 0（セッション未作成）。

| UTC | アクション | 結果 |
|---|---|---|
| 2026-12-20 20:53:50–20:57:18Z | A100 attempt 1 | HTTP 503・セッション未作成 |
| 2026-12-20 21:17:18–21:20:41Z | A100 attempt 2 | HTTP 503 |
| 2026-12-20 21:40:41–21:44:04Z | A100 attempt 3 | HTTP 503 |
| 2026-12-21 03:53:39Z | A100 manual resume | HTTP 503 |
| 2026-12-21 04:12:32–04:15:59Z | A100 resume retry batch 1/3 | HTTP 503（L4 許可を受け以降の A100 待機を停止） |

ログ: `logs/a100_retry.log`。

## 3. L4 セッション内の実行記録（UTC / JST）

| 処理 | 時刻 (UTC / JST) | 備考 |
|---|---|---|
| L4 作成・bootstrap | 04:26:04–04:26:09Z / 13:26 JST | GPU NVIDIA L4, VRAM 23.66GB, cap (8,9), CUDA true |
| Glimmer llama.cpp CUDA build + 公式 GGUF 取得 | 04:28:38–04:41:36Z / 13:28:38–13:41:36 JST | build 373 objects、main 15.69GB + mmproj 1.66GB SHA 検証、約 13 分 |
| Nemotron 依存準備 | 04:27–04:28Z | transformers 5.27.1, torch 2.14.1+cu130, CUDA 13.0 |
| Nemotron accuracy 538 | 04:30:35–04:32:11Z 頃（meta 13:32:11–13:34:26 JST） | 0 errors, peak VRAM 17.12GB, load 67.2s, mean 0.251s/item |
| Nemotron throughput 538 | 13:36:02–13:38:24 JST | 0 errors, cached load 14.0s, mean 0.264s/item |
| Glimmer server 起動 | 13:42:59–13:43:55 JST | port 8080 使用中→8090、load 56.1s、ctx 8192, image max tokens 768 |
| Glimmer screen probe + 再実行 | probe 14:?? / 本実行 13:47:59–14:05:56 JST | 79/79 parsed, 0 errors, mean 13.63s |
| Glimmer video core 初回→再開 | 14:06 頃–14:14:42 JST | max_tokens 140 parse error → 240 で再試行、unique 36、33 parsed / 3 parse error、再開分 34 件 mean 10.31s |
| Glimmer vision_only 20 | 14:16:21–14:21 頃開始 | 12/20 時点ログまで確認、session 停止までに出力未回収（未完了） |
| セッション停止 | 14:32:12 JST | `colab stop` 後 active 0 / rate 0 / sessions なし |

## 4. 教師の順次実行・セッション管理

- **同時常駐なし**: Nemotron 推論（終了 13:38:24 JST）を完了後、Glimmer モデルロード/サーバー起動（13:42:59）を実施。Glimmer setup のビルド/ダウンロードは CPU/ディスク処理でモデルは VRAM に載せていない。
- 自前 GPU セッションは `engawa-glimmer-pilot-l4` のみ。他セッションは開始時/終了時とも 0、`stop --all` は不使用。
- 有料外部 API: 0 回。追加課金なし。教師重み・GGUF・画像/動画本体は GitHub 非同梱（一時 VM 領域のみ、停止で消滅）。

## 5. 制約遵守チェック

- [x] A100 取得不可時に L4 許可へ従った（T4 へのフォールバックなし）
- [x] pilot 上限 3 CU 以内（2.93 CU）で停止
- [x] 総上限 20 CU 以内（2.93 CU）
- [x] 最低残高 30 CU 以上（残高 71.46 CU）
- [x] 終了時に自セッションのみ停止、`colab sessions` / `usage` で active 0・rate 0 を確認
- [x] 有料 API 0 回、Astra 未使用、他研究・製品コード未変更
