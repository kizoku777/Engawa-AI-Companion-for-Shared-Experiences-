# LATENCY_OPTIMIZATION_REPORT — Stage A7.2 Phase 8

- 大原則: **T3/OpenCode Go wall・GPUローカル・通信シミュレーション・直接DeepSeek API・Android実機E2Eを混同しない**。本レポートはT3/OpenCode実測とローカル/シミュレーションを分離し、直接API/AndroidはUNVERIFIEDと明記する。
- 目標: T0→T6 P50≤1s / T3→T7 P95≤3s / T0→T7 P95≤3s / 通常発言間隔150〜600ms / 割込み処理≤100ms。**本サイクルでは直接API/実機がないため達成判定しない**。

## 1. 実測 T3/OpenCode wall（A7.2新生成、参考）
| dataset | n | min ms | P50 ms | P95 ms | max ms |
|---|---|---|---|---|---|
| U_user_priority (61) | 61 | 13141.0 | 26596.0 | 47807.0 | 90224.0 |
| formats all (48) | 48 | 12979.0 | 23013.0 | 59951.0 | 120947.0 |
| S1 single (12) | 12 | 25959.0 | 63418.0 | 286747.0 | 286747.0 |
| T1/T2 banter (24) | 24 | 19113.0 | 33624.0 | 49287.0 | 55171.0 |
| retry H (16) | 16 | 17633.0 | 28490.0 | 56875.0 | 56875.0 |
- A7既存920行のT3 wallはP50/P95とも約14秒/24秒前後（A7レポート）。これらはCLI起動・エージェント処理・reasoning込みで、**直接DeepSeek APIのTTFTでも全生成時間でもない**。
- A7.2 U/formatはA7.1並行実行の負荷によりwallが長くなった（20〜47秒）。CPU/CLI競合の影響を分離するには直接APIまたは単独実行が必要。

## 2. CLIイベント到着プローブ（4実コール、T3/OpenCode）
| scenario | method | format | wall ms | first JSON event ms | first text event ms | last event ms |
|---|---|---|---|---|---|---|
| a7_c0001 | FMT_pipe | pipe | 21478.21 | 15724.57 | 16341.8 | 19396.15 |
| a7_c0001 | FMT_json_full | json_full | 22017.09 | 15517.97 | None | 21110.76 |
| a7_c0026 | FMT_pipe | pipe | 18639.29 | 12288.69 | 15746.83 | 17910.37 |
| a7_c0026 | FMT_json_full | json_full | 31974.1 | 19649.12 | 30261.5 | 30713.72 |
- OpenCode CLIの`--format json`はテキストイベントが終盤にまとまって到着し、token単位の逐次到着を観測できなかった（pipeでfirst text ~16s、json_full ~30s、1件はtextイベントなし扱い）。**直接APIのTTFT/streaming検証とは別物**。この経路で「最初の1文が完成したら残りを待たず表示」を実証することはできない。

## 3. ローカル構成要素の実測（ホスト）
- Android候補パーサ（host JVM OpenJDK17、Android実機ではない）: 上記形式を含む145ベクトルで一致率1.0、P50 0.0277ms / P95 0.087ms（`results/android_a72_runtime_parity.json`）。
- 増分パーサ: pipe/quote/ndjson/stream_endで**改行単位の完全発言のみ即時emit**、部分文字列はバッファ（テストPASS）。単一モードB話者拒否、ENDマーカー待ちも検証。
- 表示スケジューラ: 発言間隔 `clamp(150, 600, 120 + 12*chars)` ms（例: 20文字=360ms、100文字=600ms、空=150ms）。A7の複数行出力で表示窓P50 828ms/P95 1032ms（**表示のみ、生成/API時間を含まない**）。
- 割込み処理: ユーザー優先ArbiterはP0/P1でprefetchキャンセル判断をO(1)（Python/Javaテスト）。Android実機での割込み≤100msは未計測。

## 4. T0〜T7タイムライン（現時点の測定可否）
| 段階 | 内容 | A7.2での状態 |
|---|---|---|
| T0 | 画面変化/ユーザー入力 | シミュレーションのみ（シナリオイベント） |
| T1 | 発話必要性判断完了 | 端末Arbiter/ルールはhostテスト済み。実機処理時間は未計測 |
| T2 | 入力コンテキスト構築 | スクリプトで構築可能。実機/API実測なし |
| T3 | 生成要求開始 | OpenCode実測のwallに含まれる。直接APIは未実行 |
| T4 | 最初のトークン | 直接APIはUNVERIFIED（adapterでSSE TTFT計測可能、テストのみ） |
| T5 | 最初の有意味発言完成 | 行形式の増分パーサで理論上可能。API実測なし |
| T6 | 画面表示 | hostスケジューラで計算可能。Android実機未計測 |
| T7 | 全発言生成完了 | T3/OpenCode wall実測。直接API/Android E2E未計測 |
- したがって「2〜3秒以内」「最初の有意味発言P50≤1s」は**未達成判定（UNVERIFIED）**。T3 wallが15秒台であることは直接APIの遅さを意味しないが、直接APIが速い証明にもならない。

## 5. 実装済みの高速化候補（一部実証）
- 出力形式: 行形式(pipe/quote/ndjson/stream_end)はJSON比でoutput tokens/有効行を約2.5〜3.5分の1に削減（実測、形式成功率は別途課題）。
- 増分パーサ＋逐次表示: 完全発言単位で表示可能（hostテスト）。部分文は表示しない安全設計。
- 端末側判断: 感情・表情・モーション・表示間隔を生成出力から削減し、Arbiter/PSD既存判断へ移管（設計・候補実装、実機未検証）。
- 先読み/キャッシュ: API費用研究で破棄コストを含め試算。実APIキャッシュ/TTFTは次の承認後Pilotで測定。
- 直接API検証準備: `scripts/direct_api_adapter.py`（SSE、TTFT/first_utterance/full、usage/cache/cost、budget guard、kill switch、dry-run既定、単体テスト10/10 PASS）。有料APIは**0 calls/$0**。

## 6. 次の実験
1. 承認後Pilot1（≤10円）で直接DeepSeek API streamingのTTFT/first-utterance/full/usage/cacheを実測し、T3 wall・simulatedと分離記録。
2. Android実機（Motorola edge 40等）でArbiter/パーサ/表示スケジューラ/T3ExpressionBridgeを計測（割込み≤100ms、発言間隔150〜600ms、メモリ/電池/温度）。
3. 行形式+失敗再試行+プロンプト先頭固定で形式成功率とトークン効率を再測定し、得られた実測でT0〜T7を再構成する。
