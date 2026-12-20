# GPU / Compute Unit 使用記録（Stage 14）

- 制約: 自 Stage 14 の GPU 消費 **上限 15 CU**、アカウント残高 **30 CU 以上維持**、他担当セッションに干渉しない、終了時は **自セッションのみ停止**、有料 API 0 回。
- 結果: 自 Stage 14 消費 **約 0.65 CU**（実測残高差、上限の約 4%）／最終残高 **75.12 CU**（予備 30 CU 以上）／自セッション 2 本（CPU・T4）とも停止済み／有料 API **0 回**。
- 生データ: `results/s14_cu_summary.json`、Hugging Face / Colab ログ（ephemeral `%TEMP%/opencode/s14_gpu_out/teacher_{2b,4b}.log`）。

## 1. 残高・セッション推移（JST 2026-12-20、`colab usage` / `colab status`）

| 時刻 | 残高 (CU) | rate (CU/hr) | Active | 出来事 |
|---|---:|---:|---:|---|
| 21:01 | 77.73 | — | — | 先行タスク（indep）終了時。参考: Stage 13 終了 20:37 は 78.23 |
| 22:10–22:13 | 76.33–76.44 | 1.32 | 1 | Stage 14 作業開始。他セッション `sweb2-gpu`（T4）が稼働中。`colab new --gpu A100/L4/T4` はすべて `Allocation refused (precondition failed)` |
| 22:15:52 / 22:17:00 / 22:18:11 | 76.22 | 1.32 | 1 | 他セッションのみ（自 GPU 消費 0） |
| 22:20:05 | — | — | 2 | 自 CPU セッション `engawa-s14-cpu` 作成（RapidOCR 用 `pip install rapidocr_onnxruntime` + 184 画像実行） |
| 22:27:56 | — | — | 2 | RapidOCR 184/184 完了（397 s、平均 2.155 s/img、中央値 1.669 s/img）。出力をローカルへダウンロード |
| 22:29:12 | 76.00 | 1.40 | 2 | 自 CPU セッション停止直前 |
| 22:29:29 | 76.00 | 1.32 | 1 | `engawa-s14-cpu` 停止（他セッションは継続） |
| 22:34:10 | 75.88 | 1.32 | 1 | T4 再試行 → 拒否 |
| 22:36:43 | — | — | — | 他セッション `sweb2-gpu` が自セッション側で終了（当方は一切操作していない）。これ以降 GPU スロットが空く |
| 22:42:05 | 75.77 | 0.00 | 0 | A100 作成を試行 → 120 s でタイムアウト（セッション未作成） |
| 22:44:35 | — | — | 1 | 自 T4 セッション **`engawa-s14-lead`** 作成 READY（`gpu-t4-s-usc1a0-ig283hh8kvoo`, Tesla T4 15.6 GB, torch 2.14.1+cu130, transformers 5.24.1） |
| 22:45:16 | — | — | 1 | `s14_bundle.tgz` アップロード・展開（items 202 / images 184）・GPU 確認 |
| 22:45:27–22:47:36 | — | — | 1 | Qwen3-VL-2B 初回起動 → `build_prompt` の `str.format` バグ（JSON の `{` を解釈）で 202 件すべてエラー（load 129.1 s）。予測ファイル削除・スクリプト修正（S14-F12） |
| 22:50:17–22:58:24 | — | — | 1 | **Qwen3-VL-2B 本番**（fp16, batch 4, 再ロード 6.0 s）: 202 件, 0 errors, valid 0.8812, 481.6 s, **2.384 s/項目**, VRAM peak **4.947 GB** |
| 22:59:54–23:06:38 | — | — | 1 | 4B 予測ダウンロード後、**Qwen3-VL-4B** 起動（モデル DL 込みロード 399.3 s） |
| 23:06:38–23:16:56 | — | — | 1 | **Qwen3-VL-4B 本番**（fp16, batch 4）: 202 件, 0 errors, valid 0.9455, 618.2 s, **3.061 s/項目**, VRAM peak **9.586 GB** |
| 23:17:40 | 75.12 | 1.32 | 1 | 4B 予測・ログをダウンロード完了 |
| 23:17:47 | 75.12 | 0.00 | 0 | **`engawa-s14-lead` 停止**。`colab status`: No active sessions / Active assignments 0 |

## 2. 自 Stage 14 の消費 CU の見積もり

- 自 T4 セッション: 22:42:05（Active 0, rate 0.00, 残高 75.77）→ 23:17:40（自セッションのみ Active, 残高 75.12）の差 **0.65 CU**（セッション時間 33.2 分 ≒ 1.17–1.32 CU/hr に相当）。Qwen3-VL-2B・4B の 202 項目×2、ダウンロード・ロード、初回バグ試行（load 2 分）を含む。
- 自 CPU セッション（22:20:05–22:29:29、9.4 分）: 同時刻の残高差 76.22（22:17）→ 76.00（22:29） = 0.22 CU は、他セッション `sweb2-gpu` の rate 1.32–1.40 CU/hr × 12 分 ≒ 0.26–0.28 CU で説明でき、**自 CPU セッション分は測定誤差内（≤0.05 CU）**。
- 合計: **約 0.65–0.70 CU**（上限 15 CU の 4–5%）。残高は 75.12 CU で予備 30 CU を大きく上回る。
- 22:36:43 までの GPU 割当拒否・22:42 の A100 タイムアウトはセッション未作成のため CU 消費なし（残高は他セッション分のみ減少）。

## 3. 停止確認

- `engawa-s14-cpu`: 22:29:29 停止（`Session terminated.`）。
- `engawa-s14-lead`: 23:17:47 停止（`Session terminated.`）。
- 最終 `colab status`（23:17:52）: `No active sessions.` / `Current balance: 75.12 compute units` / `Usage rate: 0.00/hr` / `Active assignments: 0`。
- 他セッション（`sweb2-gpu`）には一切のコマンド（stop・exec・upload 等）を実行していない。

## 4. 有料 API

- **0 回（$0）**。DeepSeek API 等のクラウド有料推論は呼び出していない（`DEEPSEEK_DELEGATION_REPORT.md` は公式価格に基づく試算のみ）。
- 使用した外部サービス: Google Colab（無料枠 GPU/CPU、上記 CU）、Hugging Face Hub（公開 Qwen3-VL-2B/4B-Instruct 重み、Apache-2.0）、PyPI（rapidocr_onnxruntime）、公開 Web / YouTube / Wikimedia Commons / Wikipedia（すべて公開・許諾済みデータのみ、ログイン・制限回避なし）。
