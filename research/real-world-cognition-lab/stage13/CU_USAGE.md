# Stage 13 GPU 計算管理（CU_USAGE）

- 追加消費上限: **30 CU** / pilot 上限: **3 CU** / 予備残高フロア: **30 CU** / 有料外部 LLM API: **0 回**
- GPU 優先順位: **A100 → L4 → T4**
- 観測コマンド: `wsl -d Ubuntu -- /home/sou/.local/bin/colab --auth adc usage` / `status`
- 他セッション `engawa-s10.6-lead` は停止・干渉しない。残高は共有のため、他セッション稼働中も残高は減る。

## 残高・セッション観測ログ

| 日時 (JST) | 残高 CU | usage rate | Active | 自セッション | メモ |
|---|---:|---:|---:|---|---|
| 15:46 | 83.59 | 2.73/hr | 1 | なし | Stage 13 開始。`engawa-s10.6-lead`(L4) が active。A100 作成は precondition failed |
| 15:54 | 83.38 | 2.73/hr | 1 | なし | `engawa-s10.6-lead` L4 IDLE。A100 再試行も precondition failed |
| 16:07 | 82.47 | 2.73/hr | 1 | なし | 他セッションが BUSY（`/tmp/s106_run2b.py` 実行中）。A100 再試行も precondition failed |
| 16:23 | 81.79 | 2.73/hr | 1 | なし | A100 再試行も precondition failed（他セッション BUSY 継続） |
| 16:33–16:42 | 81.34–81.10 | 2.81/hr | 2 | なし | 他セッションに加え `engawa-sw-cpu`（CPU、他者）が出現。A100/L4/T4 すべて precondition failed |
| 16:47 | 80.87 | 2.81/hr | 2 | なし | A100→L4→T4 再試行も全滅。自セッション作成・GPU 消費は 0.00 CU |
| （追記） | | | | | |

## 集計（随時更新、最終値は末尾に確定）

- **自セッション GPU 消費**: 0.00 CU（2026-12-20 16:47 時点。GPU セッション未取得）
- **残高減少（参考）**: 83.59 → 80.87 CU（2.72 CU。すべて他セッションの稼働による共有残高の減少。自 Stage の消費ではない）
- **予備残高フロア 30 CU**: 80.87 CU で維持
- **有料 API 呼び出し**: 0 回（$0）

## 注意

- Colab の残高・rate は共有アカウントの値であり、自 Stage の消費は「自セッション取得後の残高差」で評価する。
- 他セッション `engawa-s10.6-lead` は作業中に終了する可能性があるが、停止・干渉・メッセージ送信は一切しない。
- 最終的な停止確認（自セッション stop 後の usage/status）と残高はこのファイル末尾に追記する。
