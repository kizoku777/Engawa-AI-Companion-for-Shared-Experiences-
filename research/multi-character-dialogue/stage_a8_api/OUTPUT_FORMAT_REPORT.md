# OUTPUT_FORMAT_REPORT — 直接DeepSeek API 出力形式研究（Stage A8-API）

- 対象: Vプロンプト（フル入力、stream=true、non-thinking）で4形式を同一4シーン（single2/duo2）で実測。各形式の厳格パーサ（fail-closed）と正規化パーサ（外側空白・単一コードフェンス・JSON前後の説明文・末尾ENDのみ除去し、スキーマ/話者/長さ検証は同じ）で raw / normalized 成功率を両方報告。**生の成功率と正規化後の成功率を区別**。

## 1. 形式別実測
| format | n | raw parse | normalized parse | normのみ成功 | raw error内訳 | 初回発言 P50 ms | 全生成 P50 ms | 全生成 P95 ms | cost JPY/回 | rule proxy |
|---|---|---|---|---|---|---|---|---|---|---|
| json_full | 4 | 100.0% | 100.0% | 0 | {"ok": 4} | 631.3 | 780.48 | 1064.62 | 0.0101 | 97 |
| json_compact | 4 | 100.0% | 100.0% | 0 | {"ok": 4} | 696.82 | 1184.18 | 1284.76 | 0.0124 | 93.25 |
| ndjson | 4 | 100.0% | 100.0% | 0 | {"ok": 4} | 673.16 | 1017.94 | 1135.04 | 0.0122 | 93.25 |
| pipe | 4 | 100.0% | 100.0% | 0 | {"ok": 4} | 629.83 | 858.09 | 1037.57 | 0.0100 | 97 |

- JSON full: `{"lines":[{"speaker":"A|B","text":"..."}]}`。既存Engawa/A7互換。
- Compact JSON: `{"l":[{"s":"A|B","t":"..."}]}`。短いが専用パーサ必要。
- NDJSON: 1行1JSONオブジェクト（`{"s":"A","t":"..."}`）。streamingで行単位の完成発言を早期確定しやすい。
- Pipe: `A|本文` / `B|本文`。最も短く、streaming最初の行完成が早い。ただし話者IDと本文の区切りが本文に現れない前提・パーサ厳格性が必要。
- raw error内訳は実測JSON（`results/analysis.json` の `raw_error_counts`）。

## 2. OpenCode Go（Stage A7/A7.2）で発生した問題は直接APIで解消したか
- 直接API実測（全176コール）: 空応答 0件、raw parse失敗 1件、タイムアウト 0件、APIエラー 0件。
- OpenCode Go（A7/A7.1）ではエージェント起動・システムプロンプト混入・コードフェンス/説明文・empty_output（約13–30%）が問題だった。直接APIでは**コーディングエージェント由来の説明文・システムプロンプト漏れ・起動オーバーヘッドは観測されず**、TTFTは数百ms（OpenCode Go wallは十数秒〜）。ただし**小標本であり、empty_output/JSON非遵守/話者誤り/長すぎ/途中打ち切りがゼロと保証しない**。形式別の失敗内訳は上表・`FAILURE_CASES.json`参照。
- 出力形式の推奨: 既存互換・堅牢性を優先するなら `json_full`（必要なら normalized wrapper除去のみ許容し、スキーマ修復はしない）。streaming早期表示と低トークンを優先するなら `pipe` または `ndjson` を採用し、端末側パーサをfail-closedで実装する。`json_compact`は短縮効果に対して専用スキーマ保守コストが増える。
- 感情・表情・動作・表示時間は出力に含めず端末内制御へ委譲する設計を維持（本プロンプトはspeaker/textのみ）。
- 制限: 各形式n=4の探索。形式ごとのモデル出力差・非決定性があり、確定的な優劣は言えない。プロンプト/出力形式はOpenCode Go結果と合わせて総合判断する。

