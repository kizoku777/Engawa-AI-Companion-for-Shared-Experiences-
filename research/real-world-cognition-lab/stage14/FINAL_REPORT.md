# 最終報告 — Engawa Stage 14: Practical Mobile Screen Intelligence

- ブランチ: `research/stage14-practical-mobile-screen`（ベース `origin/main` `2c83d36`、worktree `Engawa-stage14-practical-mobile-screen`）
- 成果物: `research/real-world-cognition-lab/stage14/`
- 制約: 有料 API **0 回**、`main`・製品コード・既存研究・他セッション **未変更**、GPU 消費上限 15 CU・残高 30 CU 以上（詳細 `CU_USAGE.md`）

## 1. エグゼクティブサマリー

1. **評価データ拡張（Phase 1）**: 実 Web **74 ページ**（train_wiki 31 / eval_web 33 / eval_unknown 10、host 完全非重複）、実 YouTube **74 本**（eval_channel 42 / train_channel 32、channels 非重複、公開字幕 18 本）、合成 SNS **44 画面**（既知 24 + **未知レイアウト 20**）、実 Commons SNS **43 枚**（ラベルなし）。分割アサーションは全項目クリーン（`data/s14_split_assertions.json`）。
2. **教師モデル比較（Phase 2）**: 新規 VLM 実行タグ = 2 件（s14_Qwen3-VL-2B, s14_Qwen3-VL-4B）。Qwen3-VL-8B/32B は未実行（T4 15.6GB VRAM・予算）。 未知サイト eval では OCR ルールとの見出し命中差はほぼ消える（同一ページ比較 p=1.0）。字幕帰属はテキストのみの 2B 教師が eval 1.000（9/9）と語彙ルール .333 を上回った（p=0.031、ただし n=9）。
3. **選択的蒸留（Phase 3）**: 見出しセレクタ（LR/MLP8、~0.7–2KB）と帰属スコアラ（716B）を実装・評価。**どの学生も既存ルールを統計的に上回らず不採用**（s14 2B 教師ラベル: RapidOCR ルール .294 vs LR .265 / MLP8 .294 [p=1.0]、tesseract ルール .324 vs LR .147 [p=.031 悪化] / MLP8 .294。帰属学生 .333 = ルール .333）。詳細 `DISTILLATION_REPORT.md`。
4. **DeepSeek 分業（Phase 4）**: 公式価格ベース試算で月 60 時間・月額 **5.6〜41.4 円**（仮定込み、実 API 0 回）。ローカル見出し規則の実測レイテンシ平均 **0.213 ms**。テキスト優先・画像は必要時のみの 5 分類ルーティングを設計。
5. **評価・納品（Phase 5）**: `EVALUATION_REPORT.md`、`ANDROID_INTEGRATION_HANDOFF.md`、`CONVERSATION_MEMORY_INTEGRATION.md`、`LICENSE_AUDIT.md`、`FAILURE_CASES.json`、`MODEL_COMPARISON.csv`、`REPRODUCE.md`、`SHA256SUMS.txt` を完備。

## 2. フェーズ別サマリー

| Phase | 状態 | 主な成果物・数値 |
|---|---|---|
| 0 既存研究の監査・再利用 | 完了 | 既存 f01dc7c（合成 240 プロキシ）/ b38293d（実データ 90 項目・2B 実測）/ 1fe6578（ゲーム教師蒸留）を `inputs/prior/` に凍結保存（79 ファイル・1.26MB・出典/SHA 記録）。既存研究の単純繰り返しを避け、実データ拡張＋未知レイアウト＋字幕帰属＋蒸留＋DeepSeek 分業へ拡張。 |
| 1 評価データ拡張 | 完了 | Web 74（スクショ 66）/ YouTube 74（字幕 18）/ 合成 SNS 44 / 実 Commons SNS 43。`DATA_EXPANSION_REPORT.md` |
| 2 教師モデル比較 | 完了（8B を除く） | tesseract.js / RapidOCR OCR+レイアウト、DINOv2、旧 2B 再採点、新規 VLM: s14_Qwen3-VL-2B, s14_Qwen3-VL-4B、字幕帰属。`TEACHER_COMPARISON_REPORT.md` / `TEACHER_COMPARISON.csv` |
| 3 選択的知識蒸留 | 試行・判定済み（不採用） | `DISTILLATION_REPORT.md` / `results/s14_distill_*.json` / `models/` |
| 4 DeepSeek 分業 | 完了（試算・0 回 API） | `DEEPSEEK_DELEGATION_REPORT.md` / `results/s14_delegation_cost.json` |
| 5 評価・納品 | 完了 | `EVALUATION_REPORT.md` ほか必須成果物一式、テスト、SHA256SUMS |

## 3. 主要な実測値（ハイライト）

- **Web 見出し認識（DOM 弱ラベル基準、host 分割）**: tesseract.js OCR+レイアウト: train_wiki 0.355 / eval_web 0.240 / eval_unknown 0.556; RapidOCR（既定 ch+en モデル）OCR+レイアウト: train_wiki 0.419 / eval_web 0.240 / eval_unknown 0.444。旧 Qwen3-VL-2B 再採点（b38293d, 旧ページのみ）: train_wiki 0.875 / eval_web 0.300 / eval_unknown 0.333。
- **s14_Qwen3-VL-2B（Stage 14 新規、T4 fp16）**: Web headline hit train_wiki 0.774 / eval_web 0.280 / eval_unknown 0.500（JSON valid 1.000/1.000、言語一致 0.960/0.800）; YT サムネ F1 0.303（eval_channel）; SNS unseen JSON valid 0.500・body ok 0.600; 字幕帰属 eval 1.000（n=9）。
- **s14_Qwen3-VL-4B（Stage 14 新規、T4 fp16）**: Web headline hit train_wiki 0.806 / eval_web 0.280 / eval_unknown 0.400（JSON valid 1.000/1.000、言語一致 0.960/0.900）; YT サムネ F1 0.240（eval_channel）; SNS unseen JSON valid 0.600・body ok 0.500; 字幕帰属 eval 0.889（n=9）。
- **多言語 OCR（見出し命中、言語別）**: tesseract.js: en 0.607, ja 0.222, zh-hans 0.000, zh-hant 0.100 / RapidOCR: en 0.607, ja 0.167, zh-hans 0.111, zh-hant 0.200。tesseract.js は ja .222 / zh-hans .000 / zh-hant .100 と CJK で不安定（平均信頼度 zh-hant 49.5）。RapidOCR 既定モデルも日本語・繁体字を誤認識（例: 「新幹線」→「新斡線」、「百科事典」→「一百科事典」）。→ 既存 ML Kit OCR（Android 実機）または言語別モデル指定の OCR 評価が必要。
- **YouTube サムネイル**: s14_Qwen3-VL-2B のサムネ文字 vs 実タイトル F1 0.303（eval_channel 40 本, title hit@0.3 0.450）、tesseract OCR 0.051（旧 33 本、prior b38293d）。チャンネル分割 eval 42 本で再評価可能。
- **字幕→タイトル帰属（5 択・テキストのみ）**: 語彙 IDF 重なり規則 eval .333（n=9）/ overall .556（n=18）。s14_Qwen3-VL-2B 教師: eval **1.000**（9/9）/ train 0.889（8/9）、eval の規則との正確 McNemar p=0.031（ただし n=9）。
- **DINOv2-small**: 言語をまたぐ同一概念画面検索 hits@1 0.625（dHash 0.500）。重複検出は NN Recall@1 0.25（dHash 0.0、OCR テキスト SimHash 0.75）。
- **蒸留**: 見出しセレクタはルールに勝てず（s14 2B RapidOCR: LR 9/34・MLP8 10/34 vs ルール 10/34、p=1.0；tesseract: LR 5/34 はルール 11/34 に有意に敗北 p=.031）→ **不採用**。帰属学生はルール同等（.333 vs 教師 1.000）→ **不採用**。
- **DeepSeek 試算**: 60 時間/月で 5.6〜41.4 円（80% キャッシュ・150 円/USD・画像 1,000 トークン仮定）。上限 500 円に対して余裕。

## 4. 予算・制約

- GPU 消費（自セッション）: 0.65 / 上限 15 CU（CPU セッション分は測定誤差内 ≤0.05、合計 約 0.65–0.70 CU）。残高: 開始 76.44 → 終了 75.12 CU（予備 30 CU 以上を維持）。
- セッション: 2 本（engawa-s14-cpu [CPU] 22:20:05 JST–22:29:29 JST stopped=True, engawa-s14-lead [T4 (gpu-t4-s-usc1a0-ig283hh8kvoo, 15.6 GB)] 22:44:35 JST–23:17:47 JST stopped=True）。終了時に自セッションのみ停止済み（Active assignments 0）。有料 API: 0 回。

## 5. 必須成果物チェック

| 成果物 | パス |
|---|---|
| 最終報告 | `FINAL_REPORT.md` |
| データ拡張 | `DATA_EXPANSION_REPORT.md`, `data/s14_dataset_manifest.json`, `data/s14_split_assertions.json` |
| 教師比較 | `TEACHER_COMPARISON_REPORT.md`, `TEACHER_COMPARISON.csv` |
| 蒸留 | `DISTILLATION_REPORT.md`, `results/s14_distill_*.json`, `models/` |
| DeepSeek 分業 | `DEEPSEEK_DELEGATION_REPORT.md`, `results/s14_delegation_cost.json` |
| 評価 | `EVALUATION_REPORT.md` |
| モデル比較・不採用理由 | `MODEL_COMPARISON.csv`, `FAILURE_CASES.json` |
| Android・会話/記憶 | `ANDROID_INTEGRATION_HANDOFF.md`, `CONVERSATION_MEMORY_INTEGRATION.md` |
| ライセンス | `LICENSE_AUDIT.md` |
| 再現・状態 | `REPRODUCE.md`, `RESEARCH_STATE.json`, `CU_USAGE.md`, `SHA256SUMS.txt` |

## 6. 限界と次の一手

1. **モデル**: s14_Qwen3-VL-2B と s14_Qwen3-VL-4B は T4 で実行済み。 Qwen3-VL-8B/32B は未実行（T4 15.6GB VRAM・予算）。8B は L4/A100 または 4-bit で `gpu/s14_teacher_run.py` により実行可能。
2. **OCR**: tesseract.js は CJK（特に zh-hans）で不安定、RapidOCR も既定の ch+en モデルでは日本語・繁体字を誤認識した。言語別モデル（japan / chinese_cht）や既存 ML Kit OCR（Android 実機）での再評価が必要。
3. **ラベル**: Web 見出しの DOM h1 はニュース等のホームページでサイト名・ロゴになり、VLM/OCR が選ぶ記事見出しとずれる。人間 GT による再評価が必要。
4. **字幕・フレーム**: 公開字幕は 18/74 本のみ、YouTube フル動画フレームは利用規約上未取得。オープンライセンス動画や同意ベースの画面提供で拡張する。
5. **人間評価 0 件**: DOM 弱ラベル・authored 合成・公開タイトルに対する一致であり、理解・面白さ・有用性の人間評価は未実施。字幕帰属の eval は 9 問のみで統計的に弱い。
