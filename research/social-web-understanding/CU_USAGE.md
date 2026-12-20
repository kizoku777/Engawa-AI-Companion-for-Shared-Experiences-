# CU 使用管理（social-web-understanding）

## 制約（ユーザー指示）

- 追加消費上限: **20 CU** / 初期 pilot 上限: **3 CU** / 最低予備残高: **30 CU** / 有料外部 API: **0 回**
- GPU 優先順位: **A100 → L4 → T4** / 最大作業時間 5 時間 / 他 Colab セッションへ干渉しない

## 観測ログ（共有残高・usage rate・active assignments・自セッション）

| 日時 (JST) | 残高 CU | usage rate | Active | 自セッション | メモ |
|---|---:|---:|---:|---|---|
| 16:23 | 82.02 | 2.73/hr | 1 | なし | 開始時。`engawa-s10.6-lead`(L4, BUSY) が GPU を占有 |
| 16:37 | 81.34 | 2.81/hr | 2 | なし | 他セッションの CPU セッション `engawa-sw-cpu` が参加 |
| 16:47 | 80.87 | 2.81/hr | 2 | なし | A100 作成 → precondition failed |
| 16:54 | 80.63 | 2.81/hr | 2 | なし | A100 作成 → precondition failed |
| 17:01 | 80.17 | 2.81/hr | 2 | なし | L4・T4 も precondition failed（`engawa-s10.6-lead` BUSY 継続） |
| （最終追記） | | | | | |

## GPU 割当の試行履歴

| 試行時刻 (JST) | リクエスト | 結果 |
|---|---|---|
| 16:23–16:33 頃 | `colab new -s engawa-s13-lead --gpu A100`（Stage 13 側で複数回） | Allocation refused (precondition failed) |
| 16:47 | A100 / L4 / T4（3 種すべて） | すべて Allocation refused (precondition failed) |
| 17:03 | A100 | Allocation refused (precondition failed) |

- 原因: 他セッション 2 件が active assignments を占有（`engawa-s10.6-lead` L4 BUSY、`engawa-sw-cpu` CPU）。
  他セッションは停止・干渉していない。
- **自セッションは 1 度も作成されていない → 自 GPU 消費 0.00 CU・GPU ジョブ 0 件。**

## 集計（最終）

- **追加 GPU 消費（自セッション）: 0.00 CU**（上限 20 CU / pilot 3 CU 以内）
- 残高は共有のため他セッション稼働で減少（83.59 → 約 80 CU）。自 Stage の消費ではない。
- 予備残高フロア 30 CU: 最終残高は 30 CU を大きく上回る（`RESEARCH_STATE.json` 参照）。
- 有料外部 LLM API: **0 回（$0）**。DeepSeek の金額はすべて公式価格に基づく試算（`API_COST_REPORT.md`）。
- 自セッション停止処理: 作成していないため不要（他セッションは一切停止していない）。
