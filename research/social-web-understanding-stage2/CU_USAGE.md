# Colab CU 使用レポート（Stage 2）

- アカウント: `--auth adc`（無料枠、有料 API 0 回）
- 最終確認: **2026-12-20 13:43:23 UTC**（`results/colab_usage_final.txt` / `results/colab_sessions_final.txt`）
- 最終残高: **75.77 compute units**
- 最終 rate / active assignments: **0.00 CU/hr / 0**
- 最終セッション一覧: **No active sessions found on server.**

## 1. 上限・制約の遵守
| 制約 | 上限 | 実績 | 判定 |
|---|---:|---:|---|
| 初期 pilot 追加消費 | 3 CU | **1.96 CU**（T4 開始時 77.73 → 最終 75.77） | 遵守 |
| 総追加消費 | 25 CU | **1.96 CU** | 遵守 |
| 最低予備残高 | 30 CU | **75.77 CU** | 遵守 |
| GPU 最大作業時間 | 5 時間 | T4 稼働 約1時間32分（12:04–13:36 UTC 頃）。全体も約3時間以内 | 遵守 |
| 有料 API | 0 回 | **0 回**（DeepSeek・その他とも） | 遵守 |
| 他 GPU セッション | 停止・干渉しない | 一切操作せず（終了を待ったのみ） | 遵守 |

- 消費量は「T4 取得直後の最初の記録残高 77.73 CU」から「停止後の最終残高 75.77 CU」の差 **1.96 CU**。取得前の正確な残高記録はないため、取得直後のスナップショットを開始基準とした。pilot 上限 3 CU 以内。
- レートは観測された範囲で最大 1.40 CU/hr（12:35–13:25 UTC 頃）。T4 は A100/L4 の割当タイムアウト後に取得した。
- A100 / L4 の試行は割当が得られず消費なし（課金は割当後のみ）。CPU セッションは無料枠で GPU CU 消費なし。

## 2. GPU / CPU セッションの時系列（UTC）
| 時刻 (UTC) | 残高 CU | レート CU/hr | active | 出来事 |
|---|---:|---:|---:|---|
| 12:04 頃 | 77.73（取得直後基準） | — | 1 | 他セッション終了後に T4 `sweb2-gpu` を取得。Qwen3-VL-2B モデルロード・パイロット 32 画面開始 |
| 12:32:35 | 77.22 | 1.32 | 1 | 2B フル 302 画面実行中（57 件完了） |
| 12:46:21 | 76.88 | 1.32 | 1 | 2B 114 件完了。並行 CPU OCR/日本語 upscale は別 CPU セッション（無料） |
| 12:55:25 | 76.66 | 1.32 | 1 | 2B 164 件完了 |
| 13:04:16 | 76.55 | 1.32 | 1 | 2B 212 件完了 |
| 13:11:55 | 76.33 | 1.32 | 1 | 2B 245 件完了 |
| 13:18:16 | 76.22 | 1.32 | 1 | 2B 273 件完了 |
| 13:22:45 | 76.11 | 1.40 | 2 | 2B 291 件完了 |
| 13:25:34 | 76.00 | 1.40 | 2 | 2B 302 件完了（finished=True, elapsed 3839.6s）。4B 20 件サブセット起動・モデルロード開始 |
| 13:30:55 | 75.88 | 1.32 | 1 | 4B ロード完了（282.8s, VRAM alloc 8.88GB, peak 9.03GB） |
| 13:36:30 | 75.77 | 1.32 | 1 | 4B 20 件完了（finished=True, elapsed 634.3s）。`colab stop -s sweb2-gpu` で停止 |
| 13:43:23 | **75.77** | **0.00** | **0** | `colab sessions`: No active sessions found on server. |

- このほか 12:20–12:25 UTC 頃に `/content/sweb2_teacher_qwen3vl_2b.json` が 32 件パイロットからフル実行へ継続更新された（逐次保存、resume=true）。

## 3. セッション操作の記録
- 自セッション:
  - `sweb2-cpu`（CPU, RapidOCR 1.2.3 旧）: 停止済み
  - `sweb2-cpu2`（CPU, RapidOCR 3.10.1 言語別）: 停止済み
  - `sweb2-cpu3`（CPU, 日本語 2x upscale 追加検証）: 停止済み
  - `sweb2-gpu`（T4, Qwen3-VL-2B 全 302 画面 / Qwen3-VL-4B 20 画面 / Qwen3-Embedding-0.6B）: 13:36 UTC 停止済み
- 他者/他研究の GPU セッション（観測名: `engawa-s10.6-lead` → `engawa-s13-lead` → `engawa-sweb-lead`）は 12:04 までに終了するのを待っただけで、停止・exec・変更は一切行っていない。CPU セッション `engawa-s14-cpu` も同様に不干渉。
- 作業完了時点で自セッションはすべて停止し、`colab sessions` は active 0。

## 4. 実行内容と成果物
- CPU OCR:
  - 旧 RapidOCR 1.2.3: 302 画面 962.2s → `results/ocr_old_rapidocr123.json`
  - 新 RapidOCR 3.10.1 言語別: 302 画面 1,567.4s → `results/ocr_modern_rapidocr310.json`
  - 日本語 2x Lanczos upscale 追加検証: 76 画面 167.5s → `results/ocr_ja_upscale2x.json`
- T4 GPU:
  - Qwen3-VL-2B-Instruct: 302 画面 ×（OCR 転記＋画面理解 JSON）、ロード 6.5–59s、全体 3,839.6s、VRAM ピーク約 4.26GB → `results/teacher_qwen3vl_2b.json`
  - Qwen3-VL-4B-Instruct: テスト 20 画面サブセット ×（OCR＋画面理解）、ロード 282.8s、全体 634.3s、VRAM ピーク 9.03GB → `results/teacher_qwen3vl_4b.json`
  - Qwen3-Embedding-0.6B: 記憶検索 302 文書＋302 クエリのエンコード 18.7s、VRAM 2.07GB → `results/real_memory_embed.json` / `results/real_memory_embed_results.json`
- モデル重みはすべて Colab セッション内のみで、リポジトリには同梱しない。出力 JSON・評価結果・実行スクリプト（`scripts/colab/`）・設定（`configs/`）を保存。

## 5. 再実行・課金防止の注意
- 将来再実行する場合は、まず `colab usage` で残高を確認し、A100→L4→T4 の順に割当を試す。割当拒否時に無限再試行せず、本レポートと `REPRODUCE.md` の手順で停止・報告する。
- 有料外部 API（DeepSeek その他）は 0 回のまま。使う場合は別途承認が必要。
- 他 GPU セッションを停止して枠を空ける操作は禁止。自分のセッションのみ停止する。
