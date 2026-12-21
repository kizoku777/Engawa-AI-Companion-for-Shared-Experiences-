# 時系列・動画理解パイロットレポート（実測・L4 pilot）

- 実行状況: **完了（Glimmer 1.5 30B INT4 Q4_K + mmproj、L4 24GB、Stage 15 test 2 動画 core 36 問）**。
- 入力: `4-H_and_NASA`（63.3s）/`SpaceToGround`（97.1s）の 1fps フレームを cutoff 以下だけ提示し、同時刻以前の ASR 字幕を時系列で添付。未来フレーム・未来字幕・キャプション・正解は遮断（単体テストで検証）。ネイティブ動画/音声/OCR は使わない。
- 参照: Stage 15 の ASR/キーフレーム由来弱参照（人間 GT 0）。同一 qid の Stage 15 メソッド E 記録と対応比較。

## 1. 結果

| 指標 | Glimmer core36 | Stage15 E（同一 qid） |
|---|---:|---:|
| answer accuracy | .6667 | **.9167** |
| evidence accuracy | .6667 | .9167 |
| attr/evidence | .6667 | .9167 |
| important coverage | .6979 | .9167 |
| unanswerable abstain recall | 1.000（12/12） | 1.000 |
| hallucination rate unanswerable | 0.000 | 0.000 |
| over-abstention answerable | .125 | .000 |
| parse error（最終 unique） | 3/36 | — |

タスク別: `past_connection` 3/3、`odd_one_out` 3/3、`claim_evidence` .833（6）、`current_topic` .667（6）、`visual_frame` **.167**（6、evidence 0）、`unanswerable_future`/`unanswerable_absent` は各 6/6 棄権。**既存 E を明確に下回り、蒸留不採用**。

## 2. 実行・未来遮断・失敗

- 実行: 再開後 34 件（既に成功した 2 件はローカル保存から再利用）で平均 10.31s/件（p95 14.42s）。初回 max_tokens 140 で parse error 多発 → 240 で再試行し、unique 36 件中 parsed 33・parse error 3。再試行前後は `video_core_retry_attempts.jsonl` に保存。
- 未来遮断: 入力生成時点で `frame_seconds <= cutoff` と `segment.start <= cutoff` を強制（テストで全件検証）。unanswerable 12 件は全件 abstain（未来/欠損への幻覚 0）。ただし LLM のオフスクリーン捏造を実動画で測った評価ではなく、入力遮断の遵守が主証跡。
- 主な失敗: `visual_frame` で映像のみから重要な視覚内容・根拠を答えられず 1/6。`current_topic`/`claim_evidence` でも短い answer の弱トークンカバレッジ不足。parse error 3 件は未回答扱い（評価で abstention 方向に倒れる）。
- 限界: test 2 本の短編 NASA 動画・core 36 のみ。全 65 問・他動画/calib/OOD・長編 30/60 分・ネイティブ動画・音声トラックは未評価。L4 の数値を Android 性能として扱わない。
