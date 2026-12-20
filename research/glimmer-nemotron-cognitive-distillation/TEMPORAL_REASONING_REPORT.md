# 時系列・動画理解パイロットレポート

- 実行状況: **NOT EXECUTED — A100 未取得（HTTP 503）**。
- 目的: Glimmer 1.5 30B を、ネイティブ動画入力が使えない A100 40GB 環境で「cutoff 以下の時系列順キーフレーム + 字幕 + 可視テキスト」の代替入力として評価し、既存 Stage 15 の意味・時系列理解と比較する。

## 1. 対象と未来遮断

- Stage 15 test 動画 2 本: `4-H_and_NASA`（63.3s, Public Domain/CC0 NASA）、`SpaceToGround`（97.1s, 同）。raw 動画は repo 非同梱、`scripts/prepare_pilot_assets.py` で再取得し 1fps フレーム 160 枚を一時生成（取得済み）。
- 検証問題 65 件（事前登録 core 36 件）:
  - current_topic 16、claim_evidence 14、visual_frame 10、past_connection 5、unanswerable_future 8、unanswerable_absent 8、odd_one_out 4。
- 入力は cutoff 以下のフレーム時刻のみ、字幕は `start <= cutoff` のセグメントのみ。未来字幕・未来フレーム・キーフレームキャプション・gold は教師に渡さない（`tests/test_pilot_integrity.py` で検証）。
- 字幕は Stage 15 の既存 ASR（faster-whisper small.en）メタデータを再利用。音響イベント認識に Glimmer は使わない。

## 2. 予測・評価

- 出力 JSON: `{abstain, answer, evidence_ids, confidence, reason_code}`。
- 評価（`scripts/evaluate_glimmer.py --kind video`）:
  - answerable: answer token coverage ≥0.5（Stage 15 互換）、evidence overlap、弱参照。
  - unanswerable: abstain recall、幻覚率、answerable への過剰棄権。
  - 同一 qid の Stage 15 メソッド E（best C 構成）・A/B/C の凍結 per-item 記録と matched 比較。
- 弱参照の限界: ASR タイムスタンプとキーフレームキャプション由来であり、人間の重要場面/因果判断 GT ではない。Stage 15 報告の test 数値（video answer .950, abstain 1.000）と混同しない。

## 3. 実行結果

**未実行（A100 HTTP 503）。精度・未来リーク率・応答時間の実測値なし。**

- Glimmer video core 36 件: 未実行
- 残り 29 件: 未実行
- 蒸留: 行わない（教師優位未確認）

## 4. 将来の評価課題

- ネイティブ動画/音声トラックを含む実視聴ログでの長期時系列（30/60 分）、伏線回収、過去区間想起、重要イベント選択。
- 未来情報遮断の実 LLM 実行でのリーク率（本 pilot は入力段階の遮断を検証。生成文への未来混入は追加評価が必要）。
- ゲーム・アニメは既存権利と Stage 13 DINOv2（AUROC .9269）が強いため、Glimmer 単独の差分価値が出る場合に限る。
