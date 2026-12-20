# 既存研究・開発状況の監査（P0）

- 実施日: 2026-12-21（JST）
- 対象リポジトリ: `kizoku777/Engawa-AI-Companion-for-Shared-Experiences-`
- 独立研究ブランチ: `research/glimmer-nemotron-cognitive-distillation`
- 基点: `origin/main` = `3a5ba662379c3416055045b61f1ace25aedaa0bc`（監査時点）
- 成果物: `research/glimmer-nemotron-cognitive-distillation/`
- 制約: main・Android 製品コード・既存研究ブランチは未変更。有料外部 API は 0 回。開発モデルは DeepSeek V4.1 Flash 1214 を維持（本研究はユーザー指定の研究作業であり、開発モデル切替・他モデルへのフォールバックは行わない）。

## 1. 監査対象と固定参照

| 対象 | 参照 | 監査結果の要点 |
|---|---|---|
| Issue #31（自律開発台帳） | GitHub Issue #31（OPEN） | 最新監査時点で PR #33 は Draft・CI run 50676965765 は in_progress。`main` 未マージ、実機/人間評価 0、実 DeepSeek API 0。GPU 研究は「CPU 価値がある場合のみ・0 CU 予備維持・他セッション非干渉・終了時停止」と明記。 |
| PR 一覧 | #33 Draft（`t3/integrate-approved-engawa-work`）、#32 docs、#30/#25/#23 CONFLICTING、#3 | #33 に Phase19/同意ゲート/日記削除/チャット保存漏れ修正が統合候補として包含。本研究では製品へマージ・統合しない。 |
| 並行開発（Phase 14–19） | `engawa/PHASE14_INTEGRATION_REPORT.md`, `PHASE15_1_QUALITY_RECOVERY_REPORT.md`, `PHASE17_INTEGRATION_REPORT.md`, `PHASE18_CANONICAL_CONSOLIDATION_REPORT.md`, `SCREEN_UNDERSTANDING_REPORT.md`, `RESEARCH_STATE.json`, `DEVELOPMENT_STATUS.md`, branch `integration/phase19-social-web-understanding` の `SCREEN_UNDERSTANDING_ACCEPTANCE.md` | 既定 `LEGACY`、SHADOW は開発者設定。Phase19 は `SocialWebScreenEngine` を候補接続したが X 0.8357・YouTube 0.8993 で 90% 未達（Web 0.9286 はプロキシのみ）、人間ラベル/実機 0。schema v6・同意/削除/予算の決定論的ガードが正本。 |
| 自律開発 | branch `research/autonomous-engine`（`README.md`、Colab notebook） | 隔離 Python 研究環境。DeepSeek キャッシュ・同意/送信 fail-closed・予算・53 動作テスト。製品未統合。新研究では API 実呼び出し・追加課金を行わない。 |
| 研究 Stage 3–15 / 長編動画 / perception-lab / Social Web Stage 2 | 下記 §2 の各ブランチ commit | 計測済みの OCR/VLM/音響/ゲーム/ユーモア/動画時間窓/記憶検索を再利用。既済み比較は繰り返さない。 |

## 2. Stage 3–15・Social Web Stage 2 の要点と再利用判断

| 研究 | 固定 commit | 主要成果・未達 | 本研究での扱い |
|---|---|---|---|
| Perception Lab | `3058970` | 1,911 評価サンプル、視覚/聴覚/時系列融合/蒸留。模擬ゲーム/未知データで汎化不足、INT8 小型学生は別レイアウトで F1 低下。 | 既存の知見（教師単独を性能扱いしない、別レイアウト分離）を継承。再実行しない。 |
| Stage 3 連続認知 | `4d00f9d` | 長期記憶・世界モデル・時系列・Android 移植候補。合成/プロキシ中心。 | 継承のみ。新規 GPU 実験なし。 |
| Stage 4 実世界認知 | `c40e1ae` | 実作品縦貫、視聴覚融合、世界モデル、長期記憶、自発行動、蒸留容量。人間評価/実機不足。 | 既存の未達リストを参照。 |
| Stage 5 統合検証 | `6246f84` | 実作品パイプライン、保留較正、API 費用再推計。 | 保留/棄権の評価設計を参照。 |
| Stage 6 知覚学習 | `4ce1af3` | 追跡/ReID、重複音源、BGM 下 ASR、画面変化、保留 v3。 | 音響・OCR は触らず、画面意味理解の差分のみ扱う。 |
| Stage 7 マルチモーダル | `3c7b114` | 実ゲーム、フレーム選択、世界モデル、Reject V4、蒸留。 | 既存のフレーム差分/Reject の参照。 |
| Stage 8 Active Perception | `7b54684` | アクティブ視覚注意、追跡、シーングラフ、音響、ASR、融合、Android 軽量化。 | 基盤参照。Glimmer を音響認識に使わない。 |
| Stage 9 統合知覚 | `5f157e6` | 大規模教師比較、視覚/音響改善、非同期待機、Context Compiler、物語/因果、Turbo。 | `ContextCompiler`/時系列窓/未来マスクの考え方を継承。 |
| Stage 10 ゲーム理解 | `49ce508` / `cef05dd` / `1ef4d0d` | 16 動画/14 タイトル、合成 64 テンプレート、GameUI-Net 484k params（ONNX INT8 0.52 MB、CPU p95 2.89 ms）。ただし未知タイトル自然プロキシ AUROC は frame-diff 0.6846・融合 H 0.6390 で 0.80 未達。VLM 教師は GPU 未実行。 | ゲームは既存の DINOv2/フレーム差分が強い領域。Glimmer 30B の差分価値があるか小さく pilot する場合のみ GPU を使う。 |
| Stage 10.5/10.6 semantic game | `cef05dd` / `1ef4d0d` | セマンティックイベント/入力情報アブレーション。合成飽和・実ゲーム汎化不足、人間 GT なし。 | 合成結果を製品性能にしない原則を継承。 |
| Stage 11 音響 | `1982e06` | 頑健音響イベント、誤発火削減、YAMNet/SenseVoice/Silero VAD 共存、モバイル蒸留。 | 既存音響経路を再利用。本研究では音響分野を扱わない。 |
| Stage 12 日本語ユーモア | `481528d` | authored eval 360（20 カテゴリ×18）、train 1,200、eval/train 分離。既存ルール `existing_rules` acc .80278、`fixed_rules` .89167、小型 MLP/決定木/線形は authored eval で 1.000（機能が authored 信号に強く依存）。GPU 教師比較は A100 503 等で未実行。人間の面白さ評価 0。 | **再利用**: eval/train シナリオ・既存ルール/小型モデル・per-item 決定を CPU で再計算。Nemotron の humor/body 判断 pilot と、既存ガード（拒否/削除/沈黙/割り込み）維持の検証に使う。教師が既存 MLP を上回らない限り蒸留しない。 |
| Stage 13 教師蒸留 | `1fe6578` | Qwen3-VL-2B/4B はゲーム重要度 AUROC .544/.580 で DINOv2 .9269・frame-diff .7429 に大敗。蒸留不採用。ゲーム 377 ウィンドウ fixture あり。 | 再検証・重複を避ける。Glimmer 30B を回す場合も DINOv2 を明確に上回る課題があるかのみ確認。 |
| Stage 14 実用モバイル画面 | `af68ccf` | 新規 Web 74/YouTube 74/合成 SNS 44/Commons SNS 43。Qwen3-VL 2B/4B は未知サイト見出しで既存 OCR ルールに統計的優位なし（p=1.0）、字幕帰属のみ n=9 で教師優勢。選択的蒸留は全不採用・重み 0。DeepSeek 委譲費用モデル（60h/月で text 中心 5.6 円〜）は試算のみ、実 API 0。 | **再利用**: 教師比較の教訓と DeepSeek 委譲費用の前提。データは再配布せず、必要ならマニフェスト参照のみ。Glimmer 30B の未知レイアウト/見出し差分価値を Stage 2 テスト画面で確認。 |
| Stage 15 意味体験理解 | `11d09f2` | Public NASA 動画 15 本（ASR/5 kf/差分）、SNS 127、Web 73。test プロキシ回答 C/E: video .950 / SNS 1.000 / Web .913。重要情報カバレッジ K12: video 1.000 / SNS .443 / Web .707（SNS/Web は 90% 未達）。固定 seed cross encoder 教師は既存 C を上回らず蒸留 0 件。tombstone 削除復活 0・注入隔離 24/24。人間 GT 0、実 LLM 生成/捏造評価は未検証。 | **再利用**: 凍結コーパス・弱参照・既存メソッド E の per-item 記録をそのまま比較基準に使う。本研究では Glimmer の時系列入力（1fps フレーム＋ASR 字幕、未来遮断）を 2 本の最短 test 動画で pilot 評価する。既存 OCR/埋め込み/reranker の再実行はしない。 |
| Social Web Stage 1 | `f01dc7c` | 合成中心の Phase 0–10、実画面 0、GPU 教師未実行、蒸留なし。 | 最終評価に使わない。既知の失敗としてのみ参照。 |
| Social Web Stage 2 | `57f0497` | 実画面 302（X 公開埋め込み 27＋Mastodon 100、YouTube 63、Web 73、未知 39）、多言語 OCR、Qwen3-VL-2B(全302)/4B(20)、ルール C が cat .9747/attr 1.0/title .899、VLM は劣位、蒸留 0 件。Qwen3-Embedding 0.6B 記憶検索 Hit@5 .845（hybrid .748）。repo 外の一時画像 302 枚と repo 内 CC BY-SA Wikipedia 57 枚の区分あり。 | **再利用**: 凍結した `real_screens.json`/`reference_screens.json`/`real_eval.json` と、研究環境の一時スクリーンショット（権利上 repo 非同梱）で Glimmer 対既存 C を同じ test 79 画面・同じ指標で比較。 |

## 3. Phase 14–19・自律開発の統合状況

- **Phase 14/15**: 同意・予算・プライバシー・端末テスト基盤。JVM 830 件級の回帰、Android 15 エミュレータ試験、削除/再起動契約。実機 Motorola edge 40、実電池/熱、実ユーザー評価は未実施。
- **Phase 16–18**: 統一知覚ルータ、記憶 schema v6（entries/derived/tombstones/search）、構造化反省、共有体験記憶、人格進化、内輪ネタ減衰、`UnifiedHumorPolicy`/`TinyHumorModel`/`HumorStateStore`、`UnifiedBudgetGuard`。既定は LEGACY/オプトイン、`DISTILLED` 未解禁。
- **Phase 19**: `SocialWebScreenEngine` を候補実装。プロキシ JVM fixture で X 0.8357 / YouTube 0.8993 / Web 0.9286、回答不能棄権 1.000、重複 1.000。ただし実機・人間ラベル・実 API 0 で 90% 達成を主張しない。PR #33 Draft で CI pending、main 未マージ。
- **Issue #31 未完了・人間判断**: CI 結果確認、Android 計器テスト実測、実 DeepSeek API 請求整合、署名鍵、公開、既定 ON、破壊的 DB 変更はオーナー判断。本研究はこれらに触れない。
- **並行研究との重複回避**: 既存研究は OCR エンジン比較・VLM 比較・埋め込み reranker・ゲーム DINOv2・音響ゲート・Product 統合を実施済み。本研究の差分は (1) 新規教師 Muse Glimmer 1.5 30B（画像/動画時系列・画面意味・重要点）と NVIDIA Nemotron 3.5 Decision 8B（選択肢確率）の **pilot**、(2) 既存弱参照での matched 評価、(3) 決定論的ガードを置換しない判断蒸留の可否検証、(4) 独立した再現可能な小さいモデル容量比較、に限定する。

## 4. 既存方式のベースライン（凍結値・再現元）

| 課題 | 既存ベースライン | 出典 |
|---|---|---|
| Web/SNS/X/YouTube 画面理解（test 79） | Stage 2 C `category .9747 / attr 1.000 / title .8987 / important_cov .6013 / grounded .7061 / unsupported .2542` | `inputs/prior/stage2/results/real_eval.json`（`C_ax_ocr_title_rules`） |
| 画面理解 VLM 既存教師 | Stage 2 Qwen3-VL-2B は既存ルールに劣位（cat .6456 等） | 同上 |
| ゲーム重要イベント | frame-diff AUROC .7429、DINOv2 .9269、Qwen3-VL-2B .5443 / 4B .5796 | Stage 13 commit `1fe6578` |
| 時系列動画 QA（test） | Stage 15 C/E: video .950（境界・未来遮断込み）、unanswerable 棄権 1.000 | `inputs/prior/stage15/results/eval_video.json` |
| SNS/Web 意味 QA | Stage 15 C/E: SNS 1.000・Web .913（弱参照）、重要カバレッジ SNS .443・Web .707 | `inputs/prior/stage15/results/eval_*.json` |
| 日本語ユーモア判断 | Stage 12 authored eval: `existing_rules .80278`, `fixed_rules .89167`, `small_mlp 1.000`（機能近似のためほぼ天井） | `inputs/prior/stage12/results/eval_methods_authored.json` と CPU 再計算 per-item |
| 記憶削除/同意/予算 | 決定論的ゲート（fail-closed、tombstone 復活 0、予算上限） | Phase 15/16/18/19 製品・JVM 試験 |

## 5. データ・ライセンス・プライバシーの監査結果

- **Stage 15 NASA 動画 15 本**: Public Domain Mark / CC0 等（各動画メタデータに記載）。本研究では最短 test 動画 2 本（4-H_and_NASA 63.3s、SpaceToGround 97.1s）のみを再取得し、1fps フレームを一時領域に保存。raw 動画・フレームは repo に保存しない。
- **Stage 2 実画面 302 枚**: 公開ページのモバイル表示をログイン・DRM・有料壁なしで取得した既存一時資産。うち repo 同梱許諾が確認された Wikipedia 57 枚（CC BY-SA 4.0、帰属付き）のみを凍結同梱。残り 245 枚は権利・規約上 repo 非同梱とし、本研究では研究環境の一時領域から評価のみに使用し、画像本体をコミットしない（出力は予測・指標・ベクトルのみ）。
- **Stage 12/13/14/15 のラベル**: すべて authored または DOM/ASR/キーフレーム由来の弱参照。人間 GT・教師出力を正解にしていない。最終評価は弱参照であることを各レポートに明記。
- **教師モデル**: Muse Glimmer 1.5 30B は Apache-2.0（利用規約・Usage Policy あり）、NVIDIA Nemotron 3.5 Decision 8B BF16 は OpenMDW-1.1（商用/非商用可、追加条件は `LICENSE_AUDIT.md`）。教師重み・大容量ダウンロードは GitHub に保存しない。
- **禁止事項の維持**: 個人画面・DRM/有料コンテンツの新規収集なし。有料 API 呼び出し 0。他研究ブランチ/worktree/GPU セッション変更なし。

## 6. 本研究のスコープ判定（P0 結論）

1. **既知の強みは再研究しない**: OCR エンジン、埋め込み検索、音響イベント、ゲームの frame-diff/DINOv2、製品統合は既存以上の証拠がないため再実行しない。
2. **高価値の残存課題**: (a) 未知画面でのカテゴリ/帰属/見出し/重要点 grounding と未知レイアウト棄権（Phase19 の key_point 不足）、(b) 動画時系列の未来遮断と重要場面/過去文脈、(c) 日本語ユーモア・身体反応の教師比較と既存ガード維持、(d) 8 判断軸（発話/身体/沈黙、ローカル/DeepSeek/保留、記憶保存/統合/忘却/不要、冗談/ツッコミ/通常/沈黙、考察、事実/仮説/棄権、API 文脈採用/圧縮/除外、感情・アニメーション）の選択肢確率の校正・棄権・安全性、(e) 教師が既存を上回る場合のみの容量別蒸留。
3. **採否の事前基準**: 教師が既存を校正・テストの両方で明確に上回らない課題は蒸留しない。プロキシ/弱参照/ authored の差を製品性能や実機性能として報告しない。
