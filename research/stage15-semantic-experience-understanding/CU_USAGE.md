# Colab CU 使用レポート（Stage 15）

- アカウント: `--auth adc`（無料枠）、有料 API **0 回**。
- GPU 予算: 総上限 35 CU、pilot 上限 3 CU、最低残高 30 CU。
- 最終確認: **2026-12-20 15:16:49 UTC**（`results/colab_usage_final.txt`）
- 最終残高: **74.39 CU**、rate **0.00 CU/hr**、active assignments **0**、`No active sessions found on server.`

## 1. 上限遵守
| 制約 | 上限 | 実績 | 判定 |
|---|---:|---:|---|
| pilot 追加消費 | 3 CU | **0.73 CU**（開始時 75.12 → 最終 74.39） | 遵守 |
| 総追加消費 | 35 CU | **0.73 CU** | 遵守 |
| 最低予備残高 | 30 CU | **74.39 CU** | 遵守 |
| 有料 API | 0 回 | **0 回** | 遵守 |
| 他セッション | 操作しない | 開始時 active 0。A100/L4 の自セッション試行のみ、他セッション操作なし | 遵守 |

## 2. 割当・時系列（UTC）
| 時刻 | 残高 CU | rate | active | 出来事 |
|---|---:|---:|---:|---|
| 14:18:18 | 75.12 | 0.00 | 0 | 開始前確認。`No active sessions found on server.` |
| 14:38:12 | 75.12 | 0.00 | 0 | `s15-gpu` を **A100** で作成試行 → 80 秒 timeout（割当得られず、課金なし） |
| 14:39:41 | 75.12 | 0.00 | 0 | **L4** で再試行 → 80 秒 timeout（割当得られず、課金なし） |
| 14:41:09 | 75.12 | 1.32 | 1 | **T4 READY**（`s15-gpu`, gpu-t4-s-usw1b1-3hxgoqvsrzeuk） |
| 14:43–14:50 | — | 1.32 | 1 | T4 で faster-whisper small.en ASR（23 WAV、46.1s）、Qwen3-VL-2B キーフレーム 75 枚キャプション（227.9s） |
| 15:05:19 | 74.61 | 1.32 | 1 | Qwen3-Embedding-0.6B 実行後（docs 31.2s、queries 7.4s、VRAM 5.46GB） |
| 15:10:10 | 74.50 | 1.32 | 1 | BAAI/bge-reranker-v2-m3 実行後（7,217 ペア、scoring 28.5s、ロード込み 96.5s、VRAM 2.34GB） |
| 15:16:49 | 74.39 | 0.00 | **0** | `colab stop -s s15-gpu` → Session terminated。sessions なし。rate 0。 |

- 差額 75.12 − 74.39 = **0.73 CU**。T4 稼働は 14:41:09–15:16:49（約 35 分 40 秒）。推論の実時間は ASR 46.1s、視覚キャプション 227.9s、埋め込み 52.0s、reranker 96.5s（ロード含む）。
- A100/L4 の失敗試行は課金なし。CPU セッションは作成していない。
- 他担当・他研究のセッション（開始時に active 0、以前観測した `engawa-s14-lead` 等）は一切操作・停止していない。

## 3. 実行内容
| 実行 | モデル/処理 | 出力 | 備考 |
|---|---|---|---|
| ASR | faster-whisper small.en fp16 (CTranslate2), CUDA 12 libs | `results/...` ではなく `data/video_corpus.json` に統合 | 23 WAV（57.8 分音声）を 46.1s。numpy WAV 入力、VAD off。 |
| 視覚キャプション | Qwen3-VL-2B-Instruct fp16 | 75 キャプションを `data/video_corpus.json` に統合 | VRAM 約 4.3GB、2–3 秒/枚（ロード込み 227.9s） |
| Dense retrieval | Qwen3-Embedding-0.6B fp16 | `results/dense_topk.json`（2,194 docs + 1,320 queries、top20） | VRAM 5.46GB、重み・埋め込み非同梱 |
| Cross-encoder teacher | BAAI/bge-reranker-v2-m3 fp16 | `results/rerank_scores.json`（7,217 ペア） | VRAM 2.34GB、蒸留不採用 |

## 4. 注意
- 実 DeepSeek API・有料クラウド API は 0 回。将来利用する場合は別承認・予算ガードが必要。
- 他 GPU セッションを停止して枠を空ける操作は禁止。割当拒否時に無限再試行しない。
- 自セッションは終了済み、active 0。追加の自動研究・再実行は行っていない。
