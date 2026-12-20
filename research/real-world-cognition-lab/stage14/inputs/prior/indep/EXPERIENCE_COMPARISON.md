# 連続閲覧セッションの共同体験比較（Phase 10）

## 1. 比較した方式
| 方式 | 内容 | 今回の扱い |
|---|---|---|
| 現行方式 | Engawa 既存の決定論的ルール（画面テキストのキーワード・OCRゲート・Stage 12 型ルールテンプレート） | ルールテンプレートで実測（判断は決定論的） |
| 新方式 | ローカル画面構造化（OCR+レイアウト+重複除去+BM25/埋め込み検索+記憶）＋必要な時だけ DeepSeek へテキスト/画像送信 | CPUで測れる部品は実測（`web_structure_eval`, `youtube_eval`, `retrieval_injection_eval`）、発話生成は**著者作例示**で未検証 |
| 教師モデル参考上限 | Qwen3-VL-2B/4B/8B 等の VLM 教師 | **未計測（GPU割当ブロック）** |

## 2. セッション設計（計 55 分想定、36 例）
| セッション | 想定時間 | 例数 | 主な実データ |
|---|---:|---:|---|
| X（SNS） | 15分 | 9 | 合成X画面24（著者作・ラベル付き）+ 公開Commons SNSスクリーンショット |
| YouTube | 15分 | 9 | 公開YouTube 34本（メタデータ・サムネイルOCR・公開字幕18本） |
| ネットサーフィン | 15分 | 9 | 実Web 35ページ（ja/en/zh-Hans/zh-Hant） |
| 未知サイト・アプリ | 10分 | 9 | 実Webの unknown 区分 + 合成X |

## 3. 実測できた指標（CPU）
| 指標 | 実測値 | 出典ファイル |
|---|---|---|
| Web 本文抽出 B(OCRのみ) token F1 / C(OCR+レイアウト) token F1（DOM本文参照） | 0.0741 → 0.0735 | results/web_structure_eval.json |
| Web 見出し top-1 命中率 B / C | 0.0 → 0.2759 | 同上 |
| YouTube タイトル↔サムネOCR 一貫性 / 字幕→動画検索 Recall@1 | `results/youtube_eval.json` 参照 | results/youtube_eval.json |
| 重複除去（合成SNS SimHash 近傍検索） | `results/sns_eval.json` 参照 | results/sns_eval.json |
| Web 多言語概念マッチ（BM25 vs 埋め込み） | `results/retrieval_injection_eval.json` 参照 | results/retrieval_injection_eval.json |
| 画面内プロンプト注入ルールの隔離率（ルール単体） | `results/retrieval_injection_eval.json` 参照 | 同上 |
| API相談判断の分布（36例の設計判断） | text_call=10, local_only=25, abstain_local=1 | results/experience_sessions.json |
| 月額API費用試算（2h/日×30日） | 重めの想定でも約70円/月（80%キャッシュヒット時）、キャッシュ無し約103円/月 | results/api_cost_scenarios.json |

## 4. 未計測（GPU・LLM・人間評価が必要）
- 内容理解正答率・情報の帰属精度・重要情報保持・会話の深さ・自発発話の適切さ・面白さ: **人間評価 0 件・教師未実行のため未計測**。
- 誤認識・捏造率: ルールベースの引用グラウンディング検査のみ設計（実LLM出力なしのため測定不能）。
- 教師モデルの参考上限: **未計測**。

## 5. 結論（正直な要約）
- ローカル側の部品（OCR構造化・重複除去・多言語検索・注入隔離ルール・APIコスト試算）は実データで計測できた。
- 「新方式が現行方式より良い共同体験を生む」という主張は、**実LLM生成・教師比較・人間評価がいずれも未実施のため未証明**。
- 具体的な発言例 36 組は `JAPANESE_CONVERSATION_EXAMPLES.md` に保存したが、新方式の列は著者作の例示である。
