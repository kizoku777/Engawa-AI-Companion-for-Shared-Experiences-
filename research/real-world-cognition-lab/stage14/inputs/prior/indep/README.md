# Engawa General Mobile Screen Understanding — `research/social-web-understanding/`

SNS・動画・ウェブ閲覧に特化した汎用画面理解の独立研究（Stage: social-web-understanding）。
`main`・製品コード・既存研究ブランチは変更しない。有料外部 LLM API 呼び出しは **0 回**。

- ブランチ: `research/social-web-understanding-indep`（ベース `9b9745e` = Phase 14 統合コミット）
  - 正規名 `research/social-web-understanding` は別セッションの worktree（`%TEMP%/opencode/social-web-understanding`、16:18 作成）が
    使用中だったため、指示「競合する作業セッションがある場合は独立 worktree を作成する」に従い独立 worktree
    `Engawa-social-web-understanding` と派生ブランチで作業した。
- 成果物ルート: `research/social-web-understanding/`
- 生データ（スクリーンショット・DOM HTML・字幕テキスト・サムネイル）は **ephemeral temp**
  （`%TEMP%/opencode/sweb-data/`）にのみ置き、リポジトリには派生的な特徴・指標・マニフェスト・ハッシュだけを保存する
  （`RIGHTS_AND_DISTRIBUTION.md` の再配布制約に従う）。

## ディレクトリ

| パス | 内容 |
|---|---|
| `FINAL_REPORT.md` | 全体要約・GPU 未実施の明記・成果と限界 |
| `SCREEN_STRUCTURE_REPORT.md` | Phase 2: 画面構造理解の比較（A〜F、実測 B/C と未実施 D/E/F） |
| `X_UNDERSTANDING_REPORT.md` | Phase 3: X/SNS 理解（実データ公開スクリーンショット + 合成 24 画面） |
| `YOUTUBE_UNDERSTANDING_REPORT.md` | Phase 4: YouTube 理解（公開メタデータ・サムネイル・字幕の実測） |
| `WEB_UNDERSTANDING_REPORT.md` | Phase 5: Web 理解（多言語実ページ・本文抽出・検索・注入耐性） |
| `TEACHER_COMPARISON.csv` | 教師モデル比較（**GPU 未割当のため VLM 行は NOT_EXECUTED**、CPU 参照値を区別して記録） |
| `DISTILLATION_REPORT.md` | Phase 7: 選択的蒸留（教師未実行のため蒸留未実施 + 弱教師あり小型モデルのみ） |
| `MODEL_COMPARISON.csv` | モデル・方式比較（実測 CPU / 未実施 GPU を明記） |
| `EXPERIENCE_COMPARISON.md` | Phase 10: 連続閲覧セッションの共同体験比較（ルールベース実測 + 未計測項目） |
| `JAPANESE_CONVERSATION_EXAMPLES.md` | 具体的発言例（≥30 組、来源を明記） |
| `API_COST_REPORT.md` | Phase 8: DeepSeek 協調方式・原価試算（実 API 0 回、公式価格ベース） |
| `ANDROID_INTEGRATION_HANDOFF.md` | Android 統合ハンドオフ |
| `PRIVACY_AND_LICENSE_AUDIT.md` | プライバシー・ライセンス監査 |
| `FAILURE_CASES.json` | 失敗・未実施・限界の記録 |
| `REPRODUCE.md` | 再現手順 |
| `CU_USAGE.md` | Colab 残高・rate・自セッション消費（0.00 CU）の記録 |
| `RESEARCH_STATE.json` | 状態・成果物・制約の機械可読記録 |
| `OSS_ADOPTION_MATRIX.csv` | Phase 1: 既存技術の採用/参照/不採用マトリクス（26 行、ライセンス確認日付き） |
| `SHA256SUMS.txt` | 成果物チェックサム |
| `data/` | 取得マニフェスト（実ページ 35、YouTube 34、合成 SNS 24、公開 Commons SNS）、教師プロンプト |
| `results/` | 実測 JSON/CSV（web_structure_eval, youtube_eval, sns_eval, retrieval_injection_eval, api_cost_scenarios, tiny_layout_model） |
| `scripts/` | 収集・OCR・評価スクリプト（すべて再実行可能） |
| `gpu/` | VLM 教師ランナー（GPU 未割当のため未実行） |
| `models/` | 小型線形モデル JSON（1 KB 未満） |

## データの現実（重要）

実データ取得は「ログイン不要・取得制限を回避しない・公開されているものだけ」に限定した。

| ドメイン | 実データ | 合成データ（別集計・実データに混ぜない） |
|---|---|---|
| Web | 公開ページ **35 ページ**（ja/en/zh-Hans/zh-Hant、Wikipedia・ニュース・技術文書・Q&A・電子書籍など）をヘッドレス Edge で撮影（成功 32） | なし |
| YouTube | 公開検索結果・oEmbed・公開サムネイル **34 本**、公開字幕が取得できたもの **18 本** | なし（フル動画フレームは未取得） |
| X / SNS | Wikimedia Commons の許諾済みスクリーンショット（Public domain / CC0 / CC-BY / CC-BY-SA のみ、上限 28） | 著者作の合成 X レイアウト画面 **24 画面**（架空アカウント、ラベル付き） |
| 未知サイト | 上記 Web のうち unknown 区分 5 ページ（gnu.org, wikidata, archive.org, simple.wikipedia, はてなブックマーク） | なし |

目標の「X 50–100 / YouTube 50–100 / Web 50–100 / 未知 30–50 場面」には **未達**（ログイン制限・スクレイピング回避禁止・
実機/エミュレータ競合のため）。不足を合成データの大量生成で埋めることはせず、実データ数を正直に記録する。

## 実行環境

- ローカル Windows CPU（Python 3.15, torch 2.16.0+cpu, transformers 5.27.1, bs4/lxml, node 26 + tesseract.js 5.1.1）
- GPU: 16:23–16:47 は他セッションが GPU を占有し precondition failed。17:14 に枠が空き A100/L4 は HTTP 503、T4 を 17:24 に取得したが
  ホスト PC サスペンド（17:56–20:12）でセッション失効。20:39 に社会/Web 用 T4 セッション `engawa-sweb-lead` を再作成し、
  Qwen3-VL-2B を 90 項目で実行（21:01 停止）。社会/Web 分の追加 GPU 消費は約 0.5 CU（残高 78.23→77.74）。有料 API 0 回。
