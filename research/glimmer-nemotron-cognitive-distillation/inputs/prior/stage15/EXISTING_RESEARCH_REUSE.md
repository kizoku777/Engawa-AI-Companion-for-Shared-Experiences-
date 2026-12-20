# 既存研究の監査・再利用（Stage 15 Phase 0）

## 1. 監査対象と固定参照
| 参照 | コミット | 監査で分かったこと | Stage 15 での扱い |
|---|---|---|---|
| `research/social-web-understanding-stage2` | `57f0497054a4c866321190989bf48015d271de26` | 実画面 302 件（SNS 127 = X 公開埋め込み 27 + Mastodon 100、YouTube 63、Web 73、未知 39）、DOM 由来参照、OCR 旧/新、Qwen3-VL-2B 全 302・4B 20 件、Qwen3-Embedding 0.6B 記憶検索 (Hit@5 .845、クロス言語 .769)、蒸留不採用 (0 weights)、体験 55 分プロキシ。 | **SNS 127 と Web 73 の参照テキスト・OCR 行・帰属/重要行を派生 fixture として再利用**（画像は Stage 15 に再同梱せず、Stage 2 の権利監査に従う）。Stage 2 の分類・OCR・教師評価は再実行しない。記憶検索の Stage 2 結果（`real_memory.json` / `real_memory_embed.json`）を `inputs/stage2/` に読み取りコピーして比較参照。 |
| `research/stage14-practical-mobile-screen` | `0360803`（worktree 読み取りのみ） | Web 74・YouTube 74・合成/Commons SNS の画面構造・見出し中心。Qwen3-VL-2B/4B、OCR、DINOv2、見出し蒸留を試し、蒸留は不採用。ラベルは DOM 弱ラベル/合成。字幕帰属の教師優位 (n=9) は小標本。 | **画面見出し・レイアウト・OCR 研究の重複を回避**するために完了済み実験は再実行せず、教訓（弱ラベル、split 完全分離、蒸留の事前基準、実機なし）を継承。Stage 14 の画像・DOM は再配布せず、DOM 本文が小さいためデータ統合は Stage 2 の参照テキストを利用。 |
| `research/social-web-understanding-indep` | `b38293d` | Stage 2 前の独立実画面研究。GPU 教師が Qwen3-VL-2B で Web 見出し/YouTube サムネイル/Commons SNS に実行、教師の強みは一部課題に限定。重要情報・カバレッジ・体験は未評価。 | 教師比較の既存知見（Qwen3-VL-2B は分類・帰属・逐語性でルールを上回らない）を参照。**新規データ取得・再評価は行わない**。 |
| `research/stage9-integrated-perception` | `5f157e6`（読み取り参照） | 時系列イベント、Gated Context Compiler、短期/長期の文脈窓、SenseVoice/Silero VAD の検討、QA/保持/未来漏洩マスク。多くは映画/合成/プロキシで、自然な長編意味理解は未達。 | **時系列窓 (5s/30s/2m/5m)、過去区間参照、未来/未見の棄権**という設計原則を再利用。Stage 9 の重み・モデル・評価データは再実行せず、コードもコピーしていない。SenseVoice/Silero VAD は Stage 15 では再実行せず faster-whisper small.en を使用（未達として明記）。 |
| `research/personality-shared-memory-gpu-lab` | `fa72c5b` | 記憶検索で model2vec/POTION 128M (256 次元, 12MB) と小型 reranker を評価。LoCoMo/LongMemEval 参照、削除リーク 0、Android 非搭載。 | **tombstone 削除契約（検索前除外・復活 0）を継承**。埋め込みモデル/reranker の採用判断を参考にし、Stage 15 では Qwen3-Embedding 0.6B と BGE cross-encoder を評価。既存の人格・ユーモア実装は再実装しない。 |
| `research/long-video-teacher-lab` 系の一時作業領域 (`lvdata`, `lv_lab`) | 参照ブランチのみ確認・データ未使用 | 別研究の長編動画教師ラボと重複し得る字幕/動画ベンチ（LoCoMo ではなく LongVideoBench/Video-MME 等）。 | **重複回避のため Stage 15 では対象外**。データ・コード・重みを一切使用せず、独自に Archive.org の NASA 公共動画から新規に 15 本を選定・取得した。 |

- Stage 2 の worktree (`sweb2-lab`) と Stage 14 の worktree は読み取りのみで、変更・削除・上書きしていない。`main`、製品コード、既存研究ブランチも未変更。
- 他セッションの GPU は操作していない。開始時 active 0 を確認し、A100/L4 の割当タイムアウト後に T4 を自セッション `s15-gpu` で確保、終了後に停止した。

## 2. 完了済み実験の再利用と再実行しないこと
- **再実行しない**:
  - Stage 2 の OCR 比較（旧 RapidOCR 1.2.3 / 新 RapidOCR 3.10 言語別 / 2x upscale）と分類・帰属・タイトル評価。
  - Stage 2 の Qwen3-VL-2B 全 302 画面、4B 20 画面の画面理解、Stage 2 の蒸留判定。
  - Stage 14 の見出し・レイアウト・OCR・DINOv2・蒸留・DeepSeek 分業試算。
  - Stage 9 の視覚/音響イベント・ゲート・映画 QA 評価。
- **新規に実施したこと（重複との差分）**:
  1. **実動画の時系列意味理解**: 公開 NASA 動画 15 本（43.1 分）を用い、ASR（timestamped segments）、キーフレーム視覚キャプション、フレーム差分、視聴位置、過去区間を統合。5s/30s/2m/5m の文脈窓を比較。静止画・OCR 中心の Stage 2/14 とは対象が異なる。
  2. **SNS の文脈・記憶・関係理解**: Stage 2 の投稿を著者グループで再分割し、投稿間関係、引用/返信先、ハッシュタグ/画像内文字、事実/意見弱ラベル、関連過去投稿検索を新規評価。
  3. **Web の主張・根拠・重要点・クロス記事検索**: 記事の要点、穴埋め実体、根拠文選択、関連ページ検索（多言語）、未見/範囲外への棄権を新規評価。重要情報カバレッジの改善を Stage 2 の .601 と比較。
  4. **Qwen3-Embedding-0.6B の新規コーパス検索 + BAAI/bge-reranker-v2-m3 cross-encoder 教師**: Stage 2 は埋め込み教師を記憶検索に使ったが、cross-encoder reranker と Stage 15 のマルチモーダル/マルチドメイン候補プールへの適用は新規。教師が校正分割で C を上回る課題が 0 だったため蒸留は不採用。
  5. **制御プロンプト注入 24 ケース + 棄権**: 抽出型パイプライン E の隔離ルールと棄権を新規評価（実 LLM 実行は未検証）。
  6. **ルール生成の体験会話例**: 実データから改善前 A / 改善後 C の 123 ペア（video 40 / SNS 40 / Web 43）を生成。LLM/TTS/人間評価ではないことを明記。

## 3. 再利用ファイルと来歴
| ファイル | 来歴 | 変更 |
|---|---|---|
| `inputs/stage2/real_memory.json` | Stage 2 commit `57f0497` `results/real_memory.json` | 無変更コピー（比較参照） |
| `inputs/stage2/real_memory_embed.json` | Stage 2 同 `results/real_memory_embed.json` | 無変更コピー（比較参照） |
| `data/sns_corpus.json` | Stage 2 `data/real_screens.json` + `data/reference_screens.json` + OCR 結果から SNS 127 件を抽出・圧縮 | 新規分割（著者グループ）・クリーン行追加 |
| `data/web_corpus.json` | Stage 2 から Web 73 件を抽出・圧縮 | 新規分割（テンプレート/言語グループ） |
| 動画 15 本 | Archive.org NASA コレクション（Public Domain Mark / CC0 / publicdomain） | 独自取得。raw メディア・音声・フレームは非同梱、メタデータ/ASR/キャプション/フレーム差分のみ `data/video_corpus.json` に保存 |
| モデル重み | Qwen3-VL-2B, Qwen3-Embedding-0.6B, BAAI/bge-reranker-v2-m3, faster-whisper small.en | すべて Colab セッションのみ、重みはリポジトリ非同梱 |

## 4. 参照した Stage 2 の既知の失敗（再発防止）
- Stage 2 の教師 VLM は画面カテゴリ (`cat .646 vs C .975`)、帰属 (`attr .633 vs 1.000`)、逐語 grounding (`grounded .250 vs .706`) でルールに劣り、教師ラベルは正解に使えない。→ Stage 15 でも教師出力を正解に使わず、教師出力は弱参照のみに分離。
- Stage 2 の体験タイムラインは 55 分のシミュレーションで、人間の自然さ・面白さ評価は 0。→ Stage 15 でも体験例はルール生成と明記し、人間評価を主張しない。
- Stage 2 の重要カバレッジは .601 で 90% 未達、未支持トークン .254。→ Stage 15 では Web の重要カバレッジを抽出型 K=12 で .707 へ改善したが、SNS .443・Web .707 で 90% は依然未達（正直に報告）。未支持トークン率は抽出型のため 0 になるが、これは生成型の捏造率を意味しない。
- データの偏り（X 実フィードなし、zh-Hans SNS 2 件、YouTube 停止画のみ）。→ Stage 15 では追加で公開 NASA 動画 15 本を導入したが、X 実フィード・ネイティブアプリ・実 YouTube 動画は依然として未取得（規約・同意・技術制約）。
