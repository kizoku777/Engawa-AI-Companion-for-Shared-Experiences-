# A4-E1 実施状況・A3実時間ログのCPU診断

- 日付: 2026-12-22 JST
- ブランチ: `research/multi-character-dialogue`
- 目的: 未達目標（G1自然な日本語、G2掛け合い、G3テンポ、G5ユーザー応答、G9ゲーム実況）に対するA4最初の研究サイクル。
- 方針: 有料API 0回/$0、GPUはColabのみ・残高30 CU予備、既存成果物を変更しない（`stage_a3/`は不変、A4は `stage_a4/` 新規）。

## 1. A4-E1 GPU実験（fresh-context会話品質比較）の試行結果: BLOCKED
- 実装: `stage_a4/scripts/run_a4_e1_teacher.py`（C_normal / D_A3 / D_A4、fresh contexts offset=200）、`a4_engine.py`（簡潔バナーファースト・反復禁止プロンプト＋near-duplicate 0.80ガード）、`run_a4_e1_judge.py`（Judge v2: RUBRICの「短い理由」例を修正し user_reply を明示採点）、`analyze_a4_e1.py`、`a4_e1.py`。
- 試行1（Colab L4, session `engawa-mcd-a4e1` 作成を複数回試行）: `colab new --gpu L4` が READY にならず120〜170秒でタイムアウト（L4割当不可）。GPU未消費。
- 試行2（Colab T4 14.56GB, session `engawa-mcd-a4e1`）: セッション割当・モデルDL（Qwen3-8B 4bit）完了。最初の設定 batch_size=12 では生成時に `torch.OutOfMemoryError`（4bitでもbatch logitsがT4 14.56GBを超過）。batch_size=4, max_length=1500, n_ctx=8へ縮小して再試行したが、T4はbfloat16非対応のため4bit computeが極端に遅く、最初のバッチ（4発言要求×4プロンプト、max_new_tokens=460）に4分以上を要し、18バッチでは非現実的と判断して中断。
- GPU台帳: T4試行で **0.36 CU** 消費（残高 258.97 → 258.61）。セッションは停止済み。`usage`: balance 258.61, rate 0.00/hr, active 0, sessionsなし。
- 未産出: `e1_teacher.jsonl` / `e1_judge.jsonl` は0件（最初のバッチ完了前に停止したためトークン数は未計測・除外）。**数値結果はない**。A4-E1は `BLOCKED`（GPU L4割当不可・T4はbf16非対応で遅延）。次回はL4が利用可能な時間帯に、T4を使う場合は `bnb_4bit_compute_dtype=torch.float16` に切替えて再実行する。成果物コードと起動スクリプトは再現可能状態で保持。

## 2. 代替として実施したCPU診断（A3実時間30.35分ログ）
- スクリプト: `stage_a4/scripts/analyze_a3_realtime_diagnostics.py`
- 出力: `stage_a4/results/a3_realtime_diagnostics.json`
- 対象: A3 a3dの表示発話81件（A/B、沈黙9除外、雑談39・ゲーム実況42）。

| 指標 | 実測 |
|---|---:|
| 発話数（表示A/Bのみ） | 81（連続ペア79） |
| 連続発話の文字bigram Jaccard平均 | **0.158** |
| 連続ペアのうち類似度≥0.50 / ≥0.70 | **2 / 1** |
| 完全一致重複 | 0（正規化後ユニーク率1.000） |
| 話題語出現（全81発話） | 靴下31, 鍵26, 宝庫32, ドア45 |
| ゲーム実況42発話のうち靴下/鍵/宝庫/ドアを含む割合 | **85.71%（36/42）** |
| ゲーム実況42発話のうち画面関連語（ボス/爆発/光る/パワーアップ/敵/攻撃/HP/スコア/トラップ/宝箱/ジェム/ジャンプ/画面/爆風/アイテム/演出）を含む割合 | **9.52%（4/42）** |
| ユーザー明示応答（初回明示reply_to=userまで）n / 平均 / 中央値 / 最大 | 9 / **36.89秒** / 38.13秒 / **99.17秒** |
| 割込み前に生成されたstale発言数 n / 平均 / 最大 | 14 / 0.86 / **4** |

- 解釈:
  - 表層の完全一致重複は0だが、ゲーム時間帯の85.7%が雑談由来の「靴下・鍵・宝庫・ドア」語彙ループで占められ、画面関連語は9.5%にとどまる。**画素知覚59/59の高精度が会話の画面追従に結びついていない**ことを定量化した。
  - 連続bigram類似の上位は「鍵が靴下の中に隠されてるって、それって誰が履くの？」(0.84)など、ほぼ言い換え反復。near-duplicateガードを完全一致から0.80閾値へ強めるA4-D設計の根拠。
  - ユーザー応答は明示reply_to=userが付いた9ケースでも平均36.9秒・中央値38.1秒、最大99.2秒。stale発言が最大4件先行。ブロッキング生成＋割込み時即時replan未配線が主因と推定され、A4-E2（非ブロッキング/先読み＋即時replan）の優先度が高い。
- 注意: これらは自作レンダリングゲーム・実DeepSeek APIではないQwen3-8B 4bitの単一実行ログに対するCPU診断。人間による自然さ・面白さ評価ではない。

## 3. A4-E2 非ブロッキング先読みコントローラ試作（CPU単体テストのみ）
- 実装: `stage_a4/scripts/a4_prefetch_controller.py`
  - キュー残<=1で次バッチをバックグラウンド生成（表示中に先読み）。
  - `epoch=(world_revision, interrupt_epoch)` をキャプチャし、ユーザー割込み・画面変化でepochが変わった古いin-flight結果は**破棄**（stale_discarded）。
  - `on_user_message`: `add_user_message` 後に即時 `replan_after_screen_change(user_interrupt=True)` で未表示を破棄（保存済みA3デモの未配線を修正する設計）。
  - `on_screen_event`: 画面変化を取り込み即時replan、古い未表示のみ破棄。
  - パース0件・生成例外は1回再試行し、だめならfail-closed（イベント捏造なし）。
- 単体テスト: `stage_a4/scripts/test_a4_prefetch.py`。**6/6 pass**:
  1. キューが空でなくても先読み開始（表示中に次バッチ生成）
  2. ユーザー割込みで旧キュー破棄＋in-flight古い結果を破棄
  3. 画面変化でstale未表示破棄・keepは保持・in-flight破棄
  4. 割込み後の新revisionでfresh生成
  5. 空パース1回再試行、連続空はfail-closed
  6. 低watermark表示後に先読みトリガ
- 注意: 実モデル/GPUでのA4-E2実時間計測は未実施（A4-E1のGPU割当ブロックと同じ理由）。単体テストはモックエンジンで制御ロジックのみ検証。

## 4. 次アクション
1. L4が利用可能になったら A4-E1 を再実行（batch_size=4, max_new_tokens=460, n_ctx=8）。T4しか無い場合は `bnb_4bit_compute_dtype=torch.float16` を明示し、batch_size=2以下で小規模に実行。
2. A4-E2: 非ブロッキング先読み生成、ユーザー割込み時の即時cancel/replan、3発言compact schema、画面観察アンカーを実装した短時間実時間試験（G3/G5/G9/G10/G11）。
3. 診断結果をGOAL_REGISTRY/EXPERIMENT_LEDGER/RESEARCH_STATEとIssue #31へ反映。
