# PROGRESS — Stage A6 Human-Authored Game Commentary Learning

- 開始: 2026-12-23 00:03 JST（Stage A6、ブランチ `research/multi-character-dialogue`、他研究は停止せず）
- 保存先: `research/multi-character-dialogue/stage_a6/`
- 研究エージェント使用モデル: `opencode-go/deepseek-v4.1-flash`（OpenCode Go）
- 有料API: 0 calls / $0（維持）。新規モデル重み購入なし。

## 完了した作業
- [x] Phase 0: 既存研究・負の結果・A2〜A4資産・`engawa-autonomous-research.ts`・Colab運用を確認。
- [x] Phase 1: チャンネル公開メタデータ監査（列挙1,018本、公開856本/277.26h、会員限定162本除外、公開総集編59本除外、Shorts215、プレイリスト91）。パイロット公開20本/3.54hを7ジャンルで選定（`VIDEO_SOURCE_AUDIT.md`, `LICENSE_AUDIT.md`）。
- [x] Phase 2: 全20本の字幕抽出成功。4fps字幕帯検出＋色パレット/白縁・黒縁フィルタ＋PaddleOCR日本語CPU。合計OCR 5,367回、有効行4,900（重複統合後）。話者色 G/P（18本）・白字幕 W（2本）。音声energy VADを18本で補助計測。15秒キーフレーム850枚・HUD OCR 133フレーム（字幕帯除外、2分間隔）。AI視覚スポット監査12件（話者色12/12、文字完全一致10/12、文字精度約98.5%）。
- [x] Phase 3/4: 会話データセット構築（4,900発話、train14動画/3,523行、test3動画/642行、val3動画/735行）。ゲーム単位split、漏れ0。役割/感情/話題転換/ユーモア/未来リーク弱ラベル付与。HUD OCRは非空わずか8.2%（限界として記録）。`DATASET_CARD.md`, `COMMENTARY_STRUCTURE_REPORT.md`。
- [x] Phase 5/6 GPU学習（Colab T4 15.64GB、Qwen/Qwen3-1.7B fp16、LoRA r16/alpha32、SFT各120steps、DPO60steps）:
  - A=base, B=synthetic SFT, C=human SFT, D=mix SFT, E=D+DPO。未知3ゲームで各36サンプル生成。
  - 自動指標: B/C/D/E は未来情報cue率0%（A13.9%）、Cは短文化（平均5.97字）、Dは反復8.2%、Eは反復11.3%・P95 3.51秒で劣化。
  - LLM Judge（Qwen2.5-3B、proxy、人間評価ではない、24/条件）: A54.90, B49.29, C47.29, D55.08, E54.48。D-A差+0.19点（SD11.9、12勝11敗）で有意な改善なし。
  - GPU使用: T4のみ（G4/A100/L4は75秒以内にREADYにならず失敗）。最初のT4はアイドルでセッション喪失（0.42 CU消費）。再取得後はトレーニング/評価/判定を連続実行。
- [x] Phase 7 軽量モデル: 5タスクを学習・評価・ONNX出力（CPU遅延 p50 0.02〜0.06ms、モデル合計約11MB）。結果は弱い/負: banterランカー pair acc 0.60〜0.61（弱い正）、humor/topicはMLPが多数派に潰れlogisticもF1低い、grounding AUC 0.51〜0.52（ランダム）、timing R²≤0・沈黙F1≤0.11。製品採用は未推奨（`DISTILLATION_REPORT.md`）。
- [x] Phase 8 模擬実況: 自作未学習シミュレータ（灯台島の開拓）で10分（A/D/E）・30分（A/D）比較を完了。`results/sim_metrics.json` と `results/simulation/` に記録。
  - 10分: A n=113 平均32.82字・4gram反復0.02%・イベント接地96.5%・speaker prefix leak 97.4%・P95 1.72秒 / D n=113 10.75字・0.82%・61.1%・prefix leak 0%・P95 1.63秒 / E n=113 24.51字・5.54%・92.0%・P95 3.30秒（「あああ…」反復劣化）。
  - 30分: A n=336 31.29字・0.24%・接地90.2%・prefix leak 99.1% / D n=336 10.15字・0.66%・接地64.6%・prefix leak 0%。SFTは話者prefix漏れを97-99%→0%に減らし短文化したが、イベント接地率はAより低め。Eは反復劣化。
- [x] レポート最終更新（`FINAL_REPORT.md` ほか全必須Markdown）、`GPU_RESOURCE_LEDGER.json`（T4・CU累計2.50・残高250.14）、`TOKEN_USAGE_LEDGER.json`（学習345,406 tokens、eval 1,864、sim 17,496）更新済み。
- [x] Colabセッション停止・sessions空・rate 0.00/hr を確認。他研究セッションは停止・変更していない。
- [x] Issue #31 要約報告・研究ブランチへ `stage_a6/` のみコミット・push（実施記録は下記）。

## 主要な負の結果・制約
- 人間評価は未実施。LLM Judge/弱ラベルは人間GTではない。
- OCR誤り（特に360p・白字幕旧2本の低再現率）、HUD OCRの疎さ、BGM混在VADの不確かさ。
- SFT/DPOは小規模pilot。DPOのrejectedは不一致文で弱い選好ペア。Eは劣化。
- 学習プロンプトはHUD OCR完了前にバンドル作成したため画面HUDが空。
- 実DeepSeek API・実機Android・2-3秒E2Eは未検証。

## 更新履歴
- 2026-12-23 00:03 JST: 研究開始。
- 2026-12-23 01:12 JST: パイロット抽出・VAD・主要スクリプト実装。
- 2026-12-23 02:25 JST: 全20本の字幕抽出完了。
- 2026-12-23 03:00 JST: フルデータでGPU学習・LLM Judge完了、軽量モデル完了、Phase 8 10分模擬実況完了、30分比較実行中。
- 2026-12-23 03:22 JST: Phase 8 30分比較完了、sim_metrics/ledger/全レポート最終更新、Colab停止確認。stage_a6完了。
- 最終状態: **Stage A6 全Phase完了**。主要結論は「D-A差+0.19点（SD11.9）で有意な改善なし、軽量モデルはほぼ負の結果、E(DPO)は反復劣化」。次実験は100本規模での再検証（結果は各レポート参照）。主要未解決はGPUを必要とする大規模SFT/DPOと実機/実API E2Eの検証。
