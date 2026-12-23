# ANDROID_INTEGRATION_HANDOFF — Stage A8-API（PC実測→Android統合）

- 状態: **PC上の直接DeepSeek API実測まで完了。Android実機/エミュレータE2E・PSD/TTS統合は未実施（UNVERIFIED）**。製品コード・既定ON・main統合・PSD改修・TTSは変更しない。
- 証拠区分: 本A8の速度・費用・キャッシュ・形式データは **PC Windowsホスト→https://api.deepseek.com の直接API実測**。Android実機のネットワーク・UI表示・電池・温度・割込み実測ではない。実況シミュレーションはPC上の実時間streaming＋既存状態機械キューであり、Android実機デモではない。
- APIキーは安全なローカル設定（環境変数または既存のローカル secrets JSON）から読み込み、APK/リポジトリ/ログに埋め込まない。**Android本番ではAPIキーを端末に埋め込まず、承認済みバックエンド経由または安全な鍵管理を検討**（現段階では研究用PC実行のみ）。

## 1. 直接API実測からAndroid統合への契約
- モデル: `deepseek-flash`（OpenAI互換 `/chat/completions`, SSE `stream=true`, `stream_options.include_usage=true`）、**non-thinking** `thinking={"type":"disabled"}` を推奨（reasoning_tokens=0、低遅延・低費用）。JSON full/pipe/NDJSON/compact形式は `results/analysis.json` の比較参照。
- ストリーミング: SSEの `choices[0].delta.content` を増分パーサへ投入。`IncrementalParser` は完成した発言だけをemitし、部分文は表示しない。JSON fullは `"lines"` 配列内の完了オブジェクト単位、pipe/NDJSONは行単位でemit可能。raw strictパーサはfail-closed、正規化は外側wrapperのみ（必要なら）。
- 計測: T0観測入力→T1プロンプト構築→T2送信→T3応答→T4最初の本文トークン→T5最初の完成発言→T6表示可能→T7完了。実測（PC）はTTFT ~数百ms、初回発言P50 797.67–667.29ms、全生成P50 969.1ms前後。**この値をAndroid実機速度として表示しない**。
- 状態機械/スケジューラ: Stage A7.1 `dialogue_state_machine.py` の契約（未表示非記憶・表示済み保持・部分表示接頭辞のみ確定・古いgeneration/world無視・2人片方キャンセル・WAITING_USER優先・TTL・話題復帰）をAndroid `A71DialogueStateMachine` として移植し、A7 `A7DisplayScheduler` の間隔式 `clamp(150,600,120+12*chars)` と接続する。A8実況シミュレーションでの検証: violations [[], [], []]。
- ユーザー優先: ユーザー発言・停止/中断要求は最初の1文で直接応答/了解。ユーザー発言を復唱・代弁しない。画面変化時は未表示先読みを破棄し、表示済みは保持。
- 予算/誤用防止: 端末から直接APIを呼ぶ場合は必ず予算ガード（上限・reservation・kill switch・usage記録）を経由する。研究では¥10上限・安全余裕¥1.5、FX170円/USD、peak/cache-miss/max_tokens上限で予約。本番では別途費用設計・バックエンド認証・レート制限が必要。
- キャッシュ: 固定system prefix（人格・共通指示・形式・基本関係性）を不変にし、動的観測をuserメッセージへ。実測ヒット率は `CACHE_HIT_REPORT.md` を参照し、ヒットを推測で仮定しない。
- 画面接地: 実画像OCRではなくテキスト観測での検証。カメラ/画面入力は未計測であり、画像入力を含む完全料金・レイテンシとして報告しない。

## 2. 次タスク（Antigravity/Android担当）
1. `A71DialogueStateMachine` + 増分パーサ（pipe/NDJSON/JSON）をAndroid研究モジュールへ移植し、host JVM/ instrumented test。
2. Motorola edge 40等で、実Wi-Fi/モバイル回線のTTFT・初回表示・全生成・割込み・画面変化破棄・電池/温度/RAM/60fps/PSD18表情回帰を実測。証拠区分（PC/エミュレータ/実機）を明示。
3. 本番APIキー保護・バックエンド経由・利用規約（有料API・データ利用）・レート制限を確認。無断で追加予算を使わない。

