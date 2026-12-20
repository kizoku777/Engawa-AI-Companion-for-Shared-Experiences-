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
| 16:54 | 80.63 | 2.81/hr | 2 | なし | A100 再試行 → precondition failed |
| 17:01 | 80.17 | 2.81/hr | 2 | なし | A100 再試行 → precondition failed |
| 17:09 | 79.93 | 2.81/hr | 2 | なし | A100 再試行 → precondition failed（`engawa-s10.6-lead` L4 BUSY 継続） |

## 集計（最終、2026-12-20 17:09 JST 時点）

- **自セッション GPU 消費: 0.00 CU**（`engawa-s13-lead` は作成できず、GPU ジョブ 0 件。上限 30 CU / pilot 3 CU の枠内）
- **残高**: 83.59 CU（15:46 開始時）→ 79.93 CU（17:09）。減少 3.66 CU はすべて他セッション稼働による共有残高の減少で、
  自 Stage の消費ではない。**予備残高フロア 30 CU を大きく上回る。**
- **有料外部 LLM API: 0 回（$0）**。
- **停止処理**: 自セッションを作成していないため不要。他セッション（`engawa-s10.6-lead`, `engawa-sw-cpu`）には一切触れていない。

### GPU 割当試行の全記録（すべて `Allocation refused (precondition failed)`）
- A100: 15:46, 15:54, 16:07, 16:23, 16:33 頃, 16:40, 16:47, 16:54, 17:01, 17:03, 17:09（複数回）
- L4: 16:47（+ 16:23 頃）
- T4: 16:47

### 補足
- 残高が共有であるため、他セッション 2 件（L4 GPU と CPU）の稼働中は残高・rate が他者消費で動く。
  `usage rate 2.81/hr` は自消費ではない。
- 17:09 時点で他セッションの CPU セッションが idle のまま active assignment を保持しており、自セッション作成の障害になっている。
  他セッションは停止しない（指示どおり）。

## 注意

- Colab の残高・rate は共有アカウントの値であり、自 Stage の消費は「自セッション取得後の残高差」で評価する。
- 他セッション `engawa-s10.6-lead` は作業中に終了する可能性があるが、停止・干渉・メッセージ送信は一切しない。
- 最終的な停止確認（自セッション stop 後の usage/status）と残高はこのファイル末尾に追記する。
