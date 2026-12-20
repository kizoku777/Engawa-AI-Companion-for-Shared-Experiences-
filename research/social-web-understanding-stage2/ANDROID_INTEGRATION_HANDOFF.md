# Android 統合ハンドオフ（Stage 2 実画面・追加研究）

- 状態: **研究ハンドオフのみ。製品コード・既存ブランチ・他 worktree は未変更。** 実機（Motorola edge 40 等）検証なし。自動有効化しない。
- 前回 Stage 1 の `research/social-web-understanding/ANDROID_INTEGRATION_HANDOFF.md` を基礎とし、今回の実画面・GPU 教師・OCR・記憶検索の結果を反映する。
- 前提: 既存の記憶・音声認識・OCR・発話判断・予算・プライバシー境界を**再実装しない**。OFF / SHADOW（既定）→ 承認後 DISTILLED の段階導入。

## 1. 今回の実画面研究で確定したこと
1. **既存 OCR（ML Kit）は未計測**。実機/エミュレータがないため、今回の OCR 比較は RapidOCR 1.2.3（旧） vs RapidOCR 3.10 言語別（新）のみ。旧中国語中心 rec は日本語実画面で CER 0.549 / 行 F1 0.385 と崩壊し、`japan_PP-OCRv4_rec_mobile` で CER 0.376 / 行 F1 0.674（テスト: 0.499→0.326 / 0.465→0.717）に改善した。**ML Kit を無条件に置換せず**、SHADOW で実機比較すること。
2. **言語別 OCR ルーティング**が有効: 開発分割で ja→新 japan モデル、en/zh-Hant/zh-Hans→旧モデルを選択し、全体 CER 0.3768 / 行 F1 0.6887（旧 0.4202/0.6160、新一律 0.4067/0.6614）。Android では既存 ML Kit の言語別結果・信頼度を見て、日本語低信頼時のみ別 OCR 候補を SHADOW 比較する。
3. **DOM アクセスを仮定しない**: 今回の Web/YouTube の DOM・ax_nodes はモバイルブラウザの実ページから取得したアクセシビリティ代理であり、ネイティブアプリの AccessibilityService そのものではない。Android では既存 `PerceptionIntegration` / AccessibilityService のノード（テキスト・contentDescription・bounds・clickable・heading）を入力にする。DOM がある WebView では heading/リンクを使い、ネイティブアプリでは AX＋既存 OCR に限定する。
4. **教師 VLM は帰属・逐語抽出を置換しない**: Qwen3-VL-2B は画像内容の要約・OCR 補完には有用だが、チャンネル/ハンドル帰属を落とす・英語へ言い換える・可視にない解釈を足す例があった。帰属・タイトル・ハンドル・本文は端末側 AX/OCR を正とし、VLM（および将来の DeepSeek Vision）には重要画像＋短い質問のみ送る。
5. **記憶検索**: 端末の文字/BM25 ベースはクロス言語 Hit@5 0.333 と弱く、Qwen3-Embedding-0.6B 教師は 0.769（全体 0.845、302 文書+302 クエリを 18.7 秒、VRAM 2.07GB）と大幅改善。ただし 0.6B 埋め込みは Android 常駐させず、端末は既存 Stage 3 検索＋小型軽量処理、埋め込みはオフライン/承認済みクラウド参考上限。小型 reranker（6 特徴）は hybrid に敗れ不採用（0.723 vs 0.748、クロス言語 0.051）。
6. **GPU 教師**: T4 15.6GB で Qwen3-VL-2B の OCR＋画面理解を全 302 画面で実行可能（約 12.7 秒/画面・2 プロンプト、VRAM ピーク約 4.26GB）。Qwen3-VL-4B はテスト 20 画面サブセットのみ実行（ロード 282.8 秒・20 画面 634.3 秒、VRAM ピーク 9.03GB）し、2B に対する明確な優位はなかった（同一 20 件: cat 0.750 対 0.750、attr 0.500 対 0.700、grounded 0.238 対 0.300）。8B は fp16 で T4 に収まらず未実行。ShowUI/UI-TARS/OmniParser は未実行。Android で VLM を常時動かさない。
7. **エージェント型プロンプト注入**: 前回の隔離設計を維持。実画面には注入実験は含まれていないが、Web ページ本文・コメント・画像 alt は信頼できないデータとして扱い、VLM/DeepSeek にも画像内の指示に従わないプロンプト制約を付ける。

## 2. 再利用する既存コンポーネント（未変更）
| 既存 | Stage 2 での役割 |
|---|---|
| ML Kit OCR（既存 Android） | 主 OCR。日本語低信頼時の言語別代替は SHADOW で比較してから判断。 |
| AccessibilityService / `PerceptionIntegration` | AX ノードの供給。`heading`/`clickable`/`bounds`/`contentDescription` を画面理解へ渡す。 |
| SenseVoiceSmall / Silero VAD / YAMNet | 音声・字幕・イベント。Stage 2 は実動画 ASR 未取得なので既存を再実装しない。 |
| `RuntimeBudget` | ティア別に OCR/AX/VLM 相談を制御。FULL でも常時 VLM は禁止。 |
| `SpontaneousSpeechGate` / `HybridSpontaneousSpeechPolicy` | 画面理解の変化・重要度・再訪重複を Features へ写像し、既存ゲートで IGNORE/SILENT_EMBODIED/SPEAK を決定。 |
| `SpontaneousSpeechIntegration` / `EmbodiedBody` | 発話・身体反応の既存経路。 |
| Stage 3 `EpisodicMemoryEngine` / `LightweightReranker` / `CompanionMemory` / `TruthMaintenanceLayer` | 記憶検索・保存・削除・来歴。tombstone 済み ID は検索前に除外。 |
| `PrivacySanitizer` | 画面テキスト・画像送信前の秘匿情報/保護画面フィルタ。 |
| `RuntimeBudget` / `UsageBudget` / `CallBudget` | クラウド相談のレート・トークン・予算ガード。 |

## 3. Stage 2 の画面理解モジュール契約（提案・未実装）
```
dev.engawa.socialweb (既存パッケージ構成に合わせて配置)
  RealScreenObservation : sourceId, category, languageHint, attribution, title, textLines[], ocrConf,
                          axNodes[], importantPoints[], uncertain, injectionQuarantined
  RealScreenEngine.observe(frame, budget):
      1) existing OCR + AX nodes (or WebView DOM when available)
      2) injection scan/quarantine (untrusted text)
      3) language-aware OCR routing (config; default ML Kit primary, alternative OCR SHADOW)
      4) attribution/title rules from AX/DOM; never solely from VLM
      5) compact optional student models (only if distillation_real adopted)
      6) stream dedup by (sourceId, normalized text) -> suppress revisits
  ConsultationPolicy (simulated in lab; no real DeepSeek call):
      decide device_only / text_only / one_image_text / multi_image_text / silent
```
- 発話・記憶への出力は `SpontaneousSpeechGate`/既存記憶 API 経由。画面理解が独自に発話・要約生成を完結しない。
- 実画面タイムラインで観測した再訪重複: C は初回のみ発話し、再訪 36 回で沈黙。`sourceId` は browser URL/記事/動画 ID 等から安定生成する。ネイティブアプリでは package + viewId/URL/タイトルから近似し、衝突を避ける。

## 4. 小型モデル・蒸留の条件
- **蒸留は実画面の校正分割で教師が既存ルールを上回った課題のみ**（`results/distillation_real.json` 参照）。GPU 教師（Qwen3-VL-2B）はカテゴリ・帰属・タイトルで AX ルールを上回らず、**画面理解タスクの蒸留は不採用**。一方、OCR 教師はトークン F1 で優位な場面があるが OCR は小型線形蒸留の対象外。相談必要性の teacher 挙動模倣モデルも校正分割で既存ルールに勝てず**不採用**。結果、**採用した蒸留モデルは 0 件・合計 0 bytes**（`models/` に重みなし）。実測の校正・テスト数値は `DISTILLATION_REPORT.md` を参照。
- 採用された小型モデルのみ同梱可。`scripts/distill_real.py` の特徴関数（OCR+AX テキストの BLAKE2b 512 次元ハッシュ＋18 次元ダッシュボード）を Java に厳密移植する必要がある。次元・ハッシュ・チューニングは Stage 1 の 2048 次元モデルと異なるため混同しない。
- 小型モデルの重みは合計 10MB 以下。Android 常駐は `distilled_consult` 等 1 個まで、量子化時は再校正。

## 5. RuntimeBudget・プライバシー・予算
- FULL: AX＋ML Kit OCR（＋必要なら言語別 OCR SHADOW）、重複ゲート、既存記憶検索。
- LIGHT: OCR 静的再利用（`ocrStaticReuse`）、変更領域・新規 sourceId のみ。
- MODERATE / backpressure: 解析間隔延長、重要イベントのみ。VLM/クラウド相談は特に抑制。
- SEVERE / observationPaused: 画面理解停止。
- 画像・テキストは `PrivacySanitizer` 通過後のみ。パスワード画面・DM・保護アプリは観測・送信しない。raw 動画/音声/連続フレームを DeepSeek に送らない。
- 予算ガード（`API_COST_REPORT.md`）: `deepseek-flash` 固定、**120 相談/時以下**、画像比率 ≤20%、画像 1024 tokens 上限前提、入力文章 300 tokens／出力 120 tokens 上限、月 500 円ハードキャップ（400 円警告）、高負荷時は画像→文章→端末のみ→静観へ降格。実画面 E シミュレーションは 19.6 回/時・画像 0・2160 tokens/55 分（60h 換算 44.5 円 peak、120 回/時上限で 272.1 円、240 回/時は 544.2 円で超過）。API キーは端末に置かない。実 API は別承認。

## 6. 実機検証計画（未実施）
1. **SHADOW パリティ**: 実画面 302 件の OCR/AX 特徴・カテゴリ・帰属・重要度を Python 研究結果と比較。ML Kit OCR の実測 CER/行 F1 を RapidOCR 旧/新・教師 OCR と同一参照で比較。
2. **言語別 OCR**: 日本語低信頼画面で ML Kit vs japan 専用 OCR vs VLM OCR を比較。置換は精度・速度・電池・ライセンス・サイズの合格後のみ。
3. **ネイティブ AX 収集**: X/YouTube アプリ、未知アプリの実画面を同意ベースで取得し、ブラウザ代理との差を評価（Stage 2 の最大の未検証点）。
4. **連続閲覧**（X 15 分・YouTube 15 分・Web 15 分・未知 10 分）を実機で SHADOW 記録。重複抑止・帰属・記憶検索 Hit@5・相談回数・発話抑制・電池/温度を計測。
5. **記憶検索**: Stage 3 検索＋小型 reranker と Qwen3-Embedding 参考上限を比較。削除 tombstone 後の復活 0 を再起動込みで検証。
6. **プライバシー・削除**: 保護画面・DM・認証情報が保存/送信されないこと、tombstone 後 0 復活、ログに生本文なしを確認。
7. すべて合格後にのみ、DISTILLED をユーザー同意・手動確認付きで限定有効化。自動昇格・自動研究開始はない。

## 7. 既知の未達・制約
- ネイティブ Android アプリ画面・実機性能・ML Kit 実測・実 DeepSeek API・実 TTS/人間評価は未実施。
- X は公開埋め込み 27 件のみ、SNS は Mastodon 100 件で代替。簡体字 SNS 2 件。YouTube は停止画のみで実音声/字幕なし。
- 教師 VLM は Qwen3-VL-2B が全 302 画面、Qwen3-VL-4B がテスト 20 画面サブセットのみ。8B/ShowUI/UI-TARS/OmniParser 未実行。教師の帰属・逐語性は端末 AX/OCR より弱い（`TEACHER_COMPARISON.csv` / `FAILURE_CASES.json` F11）。
- 蒸留モデルは不採用（0 件・0 bytes）のため、Android に追加する研究モデル重みは現時点でない（追加サイズ 0MB）。将来採用する場合も合計 ≤10MB・`featurize` 契約一致・PrivacySanitizer 通過を条件とする。
- 合成研究の数値（Stage 1）と実画面の数値を混同しない。
