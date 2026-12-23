# ANDROID_INTEGRATION_HANDOFF — Stage A7.2

- 役割分担: T3 Code側=会話エンジン/発話判断/先読み/パーサ/状態管理/軽量モデル/API最適化/評価基盤。Antigravity側=Androidアプリ接続/PSD立ち絵/T3ExpressionBridge/吹き出し/エミュレータ/APKビルド/動画/実機評価。**PSD画像・モーション曲線・製品コード・既定ON・main統合は変更していない**。
- 既存保持資産: 東北イタコPSD立ち絵18表情、`PsdTachieDrawable`/`WebpMascot`、`T3ExpressionBridge`（IC-001、`research/psd-emotional-expression-integration` `ac9f888`）、`LookaheadQueue`、`SemanticDeltaReplanner`、`MultiSpeakerStreamParser`、`A3StreamingDialogueParser`、`SpontaneousSpeechGate`/`HybridSpontaneousSpeechPolicy`、PSD感情研究Method F（122.51KB、SHADOW候補・未採用）。

## 本サイクルのAndroid統合候補（research配下・純Java）
- `android/src/dev/muse/research/dialogue/A7DialogueParser.java`: A7 JSON完全パーサ（fail-closed、元コード再利用）
- `android/src/dev/muse/research/dialogue/A72FormatParser.java` + `MiniJson.java`: json_full / json_compact / ndjson / pipe / quote / stream_end の厳格パーサ（最大4発言、singleはAのみ、trim後空/60文字超拒否）
- `android/src/dev/muse/research/dialogue/A72IncrementalParser.java`: 行形式の増分パーサ。改行で**完全発言のみ**を即emit、部分文字はバッファし非表示。ENDマーカー/単一B拒否/NDJSON対応。
- `android/src/dev/muse/research/dialogue/A72UserArbiter.java`: ユーザー発言15種→P0〜P6優先度・action・prefetch cancel・最大文数・停止要求ack・ambient ignore（他人会話/ゲーム音声/動画台詞は応答しない、誤認識はclarifyのみ）。
- `android/src/dev/muse/research/dialogue/A7DisplayScheduler.java`: 確定発言の表示間隔 `clamp(150,600,120+12*chars)` ms、先読み破棄（semanticDelta>0.5 or userInterrupt）、表示済み発言の表情遡及変更なし。
- `android/src/dev/muse/research/dialogue/A72CandidateRuntimeTest.java`: host-JVM検証・ベンチマーク。

## 検証結果（host JVM OpenJDK17、**Android実機ではない**）
- パーサ一致: **145/145**（一致率 100.0%）、strict 97/97、形式別 {"json_full": "105/105", "json_compact": "8/8", "ndjson": "8/8", "pipe": "8/8", "quote": "8/8", "stream_end": "8/8"}。
- host-JVM パーサ時間: P50 0.0277 ms / P95 0.087 ms（batch計測、実機/フレーム時間ではない）。
- 増分ストリーミング: partial buffered=True, first complete=True, single B reject=True, END marker=True。
- ユーザーArbiter: 45制御ケースで分類 **45/45**、決定 **45/45**。停止P0 2/2 ack（実DeepSeek U生成でもstrict内2/2了解）。ambient 3件は生成前抑制。
- スケジューラ: gap_bounds=True, plan=True, cancel=True。
- 成果物: `results/android_a72_runtime_parity.json`, `data/android_a72_parser_vectors.tsv`（実生成145ベクトル）, `data/android_a72_user_cases.tsv`。

## 統合契約（既存クラス未変更）
1. 入力は `MultiSpeakerStreamParser` と互換の話者A/B・テキスト。singleはAのみ。ユーザー発言は**生成モデルに代弁させず**、入力イベントとしてArbiterへ渡す。
2. ArbiterがP0/P1を検出したら `LookaheadQueue` の未確定先読みをキャンセルし、最初の確定発言でユーザーへ直接応答（停止は1文ack）。ambientはAPI呼び出し自体を抑制。`SemanticDeltaReplanner` は強い画面変化/ユーザー割込みで破棄・再計画。
3. 確定表示された発言のみ `T3ExpressionBridge`（IC-001）へ渡して表情・しぐさを同期。話者別に独立感情・人格状態。破棄先読みでは表情・状態を変更しない。生成出力から感情/表情/モーション/間隔を毎回生成しない（端末判断へ移管）。
4. 端末側判断モデル: A7/A7.2 MLP候補（`stage_a7_2/results/gpu/models/shared_mlp_h64_50k.pt` 約31KB float32、on-device 36特徴でOOD83%前後）は研究候補。Androidでは純Java/ONNX等へ移植し、実機でレイテンシ/メモリ/電池/温度を測るまで採用しない。GRU時系列（52.5KB）は比較候補。PSD Method F（122.51KB）は非言語判断のSHADOW候補維持。
5. `SpontaneousSpeechGate`/`HybridSpontaneousSpeechPolicy` は端末発話必要性ゲートとして残し、R12 API Invocation/R4 Speech Timingと接続予定（未実装）。

## Antigravity側の次作業・実機試験項目
- 候補クラスをAndroidリサーチモジュールとしてビルド・instrumented testへ移植（依存追加なし、純Java）。
- デモ/動画（証拠区分を明示）: 1人ゲーム実況10分 / 2人ゲーム実況10分 / ユーザー割込み5分 / 記憶・人格雑談5分 / 画面急変反応5分 / API節約方式比較5分。固定台本・事前生成・T3経由リアルタイム・直接API・エミュレータ・実機を区別。現時点では撮影なし。
- 実機（Motorola edge 40等）計測: 割込み処理≤100ms、通常発言間隔150〜600ms、T0→T6/T7、パーサ/Arbiter CPU、メモリ、発熱、電池、60fps、PSD18表情回帰、`T3ExpressionBridge`回帰、先読み破棄時の表情不変。
- 制約: 有料APIは別途承認まで0/$0、追加CU購入・main統合・公開リリース・既定ON・PSD改修・Irodori TTSなし。DeepSeek出力の学習利用は規約確認まで保留、A6データは権利確認まで保留。

## G18 / A4-E2 host-JVM??????????
- ????????????????????????`A72IncrementalParser.flush()`????pipe????stream_end END?????????`A72CandidateRuntimeTest`???: parser 145/145?strict 97/97?user 45/45?scheduler PASS?`incremental_eof_flush_ok=true`?`incremental_eof_flush_stream_end_ok=true`?host-JVM parser P50 0.0229ms / P95 0.0705ms?
- CPU replay?`A4_E2_REPLAY_01.json`??host Python???????CPU???A7 920? client total P50/P95/P99 0.020/0.043/0.066ms??Android???????100ms?????150-600ms?T0-T7???/?????UNVERIFIED?
