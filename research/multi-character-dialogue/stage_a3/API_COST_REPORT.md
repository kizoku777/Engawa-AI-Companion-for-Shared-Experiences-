# API_COST_REPORT — Stage A3（有料API 0回 / $0）

- 日付: 2026-12-22 JST
- ブランチ: `research/multi-character-dialogue`
- 方針: 実運用は DeepSeek API（有料）＋端末内軽量処理。研究段階のA3は**有料APIを一切呼ばず**、許容OSSモデルをColab L4/local GPU/CPUで実行した。有料APIのコスト・キャッシュ・レート制限に関する実測は未実施。

## 1. 有料API利用実績
| 項目 | 件数 | 金額 |
|---|---:|---:|
| DeepSeek API（本番/研究） | **0回** | **$0** |
| OpenAI / Anthropic / Gemini 等の有料API | **0回** | **$0** |
| 有料画像/音声/TTS API（Irodori TTS含む） | **0回** | **$0** |
| 合計 | **0回** | **$0** |

- 全生成・評価は `Qwen/Qwen3-8B`（Apache-2.0）と `Qwen2.5-14B-Instruct`（Apache-2.0）をColab L4上で4bit推論。選好埋め込みは `intfloat/multilingual-e5-small`（MIT）をローカルCPU。
- Colab無料枠の計算資源（compute units）を使用。GPU/CU消費は `GPU_RESOURCE_LEDGER.json` / `logs/cu_usage_log.jsonl` に記録。残高30 CU以上を維持。

## 2. トークン概要（詳細は `TOKEN_USAGE_LEDGER.json`）
- A3教師生成（4タスク合計）: 入力 **342,350 tok**、出力 **104,704 tok**（input/outputを分離）。
- A3独立Judge: 120選好候補+32連続会話を採点（judgeスクリプトはトークン数集計を出力していないため、プロンプト長からの概算または未計測として別記。推測値を実測と混同しない）。
- 30分実時間デモ（完了、壁時計30.35分・43 call）: 入力 **91,688 tok** / 出力 **21,663 tok**（合計113,351 tok）。`data/realtime/realtime.jsonl` の生成ログから集計し `TOKEN_USAGE_LEDGER.json` に記録。
- 学習（preference ranker）はCPUで追加の有料APIなし。

## 3. API呼び出し削減・コスト設計（シミュレーション）
- `STREAMING_LOOKAHEAD_REPORT.md` のオフラインスケジュールシミュレーション（8コンテキスト、90秒、5画面変化、実生成イベントを使用）:
  - 1発言/呼び出し A_1: 128 calls、出力14,720 tok
  - 可変長 F_variable: 29 calls（**-77.3%**）、出力14,182 tok
  - 可変長+replan G: 35 calls（**-72.7%**）、出力17,477 tok（A2 replan学生の過剰再生成でFより増）
- 一定間隔API頻度（Gの実測平均出力トークン≈505/呼び出しから計算した**計算値**、実API呼び出しではない）:
  - 4回/分: 120 calls/30分、約60,624 出力tok
  - 6回/分: 180 calls、約90,936 tok
  - 10回/分: 300 calls、約151,560 tok
  - 15回/分: 450 calls、約227,340 tok
- イベント駆動（実時間30分デモ）の実測は `GAME_COMMENTARY_REPORT.md` / 完了後の `TOKEN_USAGE_LEDGER.json` を参照。
- これらの削減率は**呼び出し回数・出力トークンの代理指標**であり、DeepSeekの実際の料金・キャッシュ・遅延でのコスト削減は未検証。旧「毎分2回・月額500円」目標は研究目標から外している。

## 4. コスト面のリスク・注意
- 実DeepSeek API導入時は、プロンプト長（連続会話PilotでD_continuousの入力は73,082 tok、C_normalは19,629 tokで約3.7倍）がコストを押し上げる。履歴/記憶/画面状態の圧縮・プロンプトキャッシュ・先読みバッチが必須。
- 選好ランカーは端末軽量モデルを想定しているが、実APIサーバー側への組込み・レイテンシ・コスト効果は未測定。
- 有料APIを使った検証は予算承認・APIキー管理が必要なため、Neon/オーナー引継ぎ事項。$0を超える支出は発生していない。
