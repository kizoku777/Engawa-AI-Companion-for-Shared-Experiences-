# OSS_TECHNOLOGY_AUDIT — Stage A7.1 技術・ライセンス監査（2026-12-23 JST）

- 目的: 音声ターンテイキング、全二重対話、評価手法、ストリーミング動画・自発実況、超小型モデルの候補について、**一次情報（GitHub REST API / Hugging Face API / 公式README・論文）**でライセンスと利用条件を確認し、Engawaのテキスト会話（吹き出し・PSD非言語表現）への適用可能性を切り分ける。
- 確認方法: GitHub REST API `license` フィールド（`api.github.com/repos/<owner>/<repo>`）と Hugging Face API `cardData.license` / `gated`（`huggingface.co/api/models/<id>`）、論文・READMEの記述を2026-12-23 JSTに取得。**確認済み**は一次情報でライセンスが明示されているもの、**未確認**はライセンスファイルなし・情報源間の矛盾・成果物未公開のもの。法的助言ではない。
- 重要: 本監査では外部コード・重み・データセットをダウンロード・コピー・再配布・学習利用していない。商用/研究利用の最終判断は利用規約の原文確認と必要なら法務確認が必要。音声入力・TTSはEngawaの現行スコープ外であり、**音声モデルの実測性能をテキスト会話の性能として扱わない**。

## 1. 総括表

| 候補 | 種別 | 一次URL | コード | 重み・データ | 商用/再配布の注意 | Engawaでの扱い | 確認 |
|---|---|---|---|---|---|---|---|
| **MaAI** (Kyoto Univ.) | 音声ターンテイキング/相槌/頷き (VAP) | https://github.com/MaAI-Kyoto/MaAI | **MIT**（GitHub API） | モデルはチェックポイント毎に異なる（README: 各モデル/README・HFに従う）。`maai-kyoto/vap_jp_kyoto` は **MIT**（HF API）。一部はCC BY-NC-ND 4.0との第三者集計あり。Mimi encoderはCC BY 4.0、CPCは元プロジェクト準拠 | コードMITでも重みは非商用・改変不可の場合あり。チェックポイント単位で要確認 | 音声専用。テキスト吹き出し制御への直接利用は不可。**「次に誰が話すか」の予測概念のみ参考**。デプロイ・コード流用なし | コード/一部重み確認済み、全チェックポイントは未確認 |
| **VAP / VAP-Realtime** (KTH / inokoj) | 音声Voice Activity Projection | https://github.com/ErikEkstedt/VoiceActivityProjection · https://github.com/inokoj/VAP-Realtime | **MIT**（両repo GitHub API） | VAP-Realtime README: assetの学習済みモデルは**学術目的のみ**、CPCは元ライセンス。ErikEkstedt/VAPの重み個別条件は未確認 | 研究目的の重みあり。商用・再配布は要確認 | 音声専用。研究上のターン境界定義（shift/hold/backchannel）の概念的参照のみ。実装なし | コード確認済み、重み条件は一部未確認 |
| **DuplexCascade** (SB Intuitions) | 全二重ASR-LLM-TTS、VAD-free、micro-turn、制御トークン | https://github.com/sbintuitions/DuplexCascade · https://huggingface.co/sbintuitions/DuplexCascade | **MIT**（GitHub API） | HFモデル **MIT**（gated=auto, EU disallowed, base Qwen2-7B-Instruct） | 重みはgated・地域制限。ASR/TTS部品のライセンスは別途要確認 | **micro-turnと制御トークン（待機/応答/相槌）の設計思想**はテキスト会話のプロンプト/状態機械に参考。ASR/TTS込みで7Bのため端末内には不適。実装なし | 確認済み |
| **LoopSpeech** (FreedomIntelligence) | 全二重音声のSelf-Listening、再生済み音声のフィードバック、中断後アンカリング | https://github.com/FreedomIntelligence/LoopSpeech · arXiv:2609.05592 | **ライセンスなし**（GitHub API `license=null`、リポジトリはREADME+画像のみ） | コード・モデル・データは「未公開（will be added）」 | ライセンス不明。コード/成果物の利用・再配布不可として扱う | **「実際に再生・表示された分だけを会話履歴として扱い、中断後は表示済みを基準に復帰する」概念**がA7.1 Priority 5と一致。本A7.1の状態機械は独立実装であり、LoopSpeechのコード・データは未使用 | 未確認（ライセンスなし・未公開） |
| **Full-Duplex-Bench** | 全二重対話評価ベンチマーク v1.0–v3.0 | https://github.com/DanielLin94144/Full-Duplex-Bench | **CC BY-NC 4.0**（README/第三者集計。GitHub APIはNOASSERTION） | repo LICENSEはコード+自データに適用。v1.0 synthetic/v1.5はdataset READMEでMITと記載されるが**矛盾あり**。CANDORサブセットはCANDOR Corpus License（ゲート・再配布禁止）、ICCは原リリース条件 | 商用不可（CC BY-NC 4.0）。データの再配布不可。矛盾のため商用利用は著者確認必須 | ベンチマークデータは未使用・未取得。**ターン/割込み/バックチャネルの評価軸の参考のみ**。テキスト吹き出しの指標を直接流用しない | コード:確認済み、データ区分:一部矛盾・未確認 |
| **RULERS (LabRAI/Rulers)** | ルーブリック固定・証拠付きLLM評価、キャリブレーション | https://github.com/LabRAI/Rulers · arXiv:2601.08654 | **MIT**（GitHub API） | 論文・コード。外部課金APIは不使用 | MIT。ただし本A7.1は有料API禁止・API0回のため実行せず、**評価設計の概念のみ採用** | 採点基準の事前固定、根拠引用の機械検証、スコア分布キャリブレーションをJUDGE_META_EVALUATIONの設計方針に反映。コード未使用 | 確認済み |
| **RULER (NVIDIA/RULER)** | 長コンテキストLLMベンチマーク（別物） | https://github.com/NVIDIA/RULER | Apache-2.0（第三者集計・lm-eval-harness README記載） | 合成ベンチマーク生成 | 評価タスクが長文検索で本件と異なる | **RULERSと混同しない**。採用なし | 参考確認のみ |
| **PoLL** (Cohere) | 複数小型LLMのパネル評価 | https://arxiv.org/abs/2404.18796 | **公式コードなし**（第三者集計でLicense Unknown） | 論文（arXiv non-exclusive license） | ライセンス不明のため実装流用しない | **単一Judge偏りを避けるため異種モデルパネル/多数決の概念**を設計に記録。実LLM Judgeは本A7.1で無効/未実施 | 未確認（コードなし） |
| **G-Eval** | LLMによるNLG評価（CoT/フォーム/確率重み付き） | https://github.com/nlpyang/geval · arXiv:2303.16634 | **MIT**（GitHub API） | 論文はCC BY-NC-ND 4.0、コードはMIT | 有料API・GPT-4評価は未使用 | **評価手順の明示とスコア分布バイアス検査**の概念参考。コード未使用 | 確認済み |
| **VideoLLM-online** (ShowLab) | ストリーミング動画LLM | https://github.com/showlab/videollm-online · https://huggingface.co/chenjoya/videollm-online-8b-v1plus | **Apache-2.0**（GitHub API） | HFアダプタは **MIT**（gated=auto）だが base `meta-llama/Llama-3-8B-Instruct` のLlama 3ライセンスが適用 | 重みはゲート付き・base条件あり。8Bで端末内不適 | チャンク入力・ストリーミング応答の概念参考。実画面OCR/動画入力は本A7.1対象外で未実装 | 確認済み（base条件は要確認） |
| **MMDuet** | Video-Text Duet対話（発話タイミング） | https://github.com/yellow-binary-tree/MMDuet · https://huggingface.co/wangyueqian/MMDuet | **MIT**（GitHub API） | HFアダプタ **MIT**、base `lmms-lab/llava-onevision-qwen2-7b-ov` の条件あり。学習データMMDuetITはShot2Story等の混在で個別条件 | 7B級。データは混在ライセンス | 自発発話の「黙る/話す」形式と時系列評価の参考。モデル・データ未使用 | コード/重み確認済み、データ詳細は未確認 |
| **MMDuet2** | マルチターンRLによる自発対話 | https://github.com/yellow-binary-tree/MMDuet2 · https://huggingface.co/wangyueqian/MMDuet2 | **Apache-2.0**（GitHub API） | HF重み **qwen-research**（Qwen2.5-VL-3B系、約4.07Bパラメータ・BF16約8.1GB） | **研究ライセンス**。3B級でも端末内非現実的 | 「NO REPLY」による応答/沈黙判断とPAUC報酬の概念参考。実装なし | コード/重み確認済み |
| **Proact-VL** (Microsoft等) | 自発的リアルタイム映像コンパニオン | https://github.com/microsoft/AnthropomorphicIntelligence (Proact-VL/) · https://huggingface.co/oaaoaa/proactvl_base_liveccbase | **MIT**（親repo GitHub API） | HFチェックポイント **CC BY-NC 4.0**、カード明記:「academic research only / commercial use strictly prohibited / no redistribution」 | **研究・非商用限定、再配布禁止** | 単独/複数話者/ガイダンスの自発実況タスク設計・評価の参考。重み・データ未使用 | 確認済み |
| **LiveCC** (ShowLab) | ストリーミング音声転写による実況VideoLLM | https://github.com/showlab/livecc · https://huggingface.co/chenjoya/LiveCC-7B-Instruct | **ライセンスファイルなし**（GitHub API `license=null`） | HF重み **Apache-2.0**（8.29B BF16）。学習データ `Live-CC-5M` は学術・教育目的限定 | コードのライセンス不明。データは研究限定。8Bで端末内不適 | 実況のチャンク生成・評価の概念参考。コード/重み/データ未使用 | コード:未確認、重み:確認済み |
| **Gemma-3-270M** | 超小型テキストLLM | https://huggingface.co/google/gemma-3-270m | — | **Gemma Terms of Use**（custom, `license: gemma`, **gated=manual**）。268,098,176 params、BF16約536MB | OSIオープンソースではない。禁止用途・再配布時の条約継承等の条件あり。商用は条件付き可 | 次段の端末内候補。**本A7.1では重み未取得・実機未計測**（gated同意が必要） | 確認済み（利用条件の法的評価は未実施） |
| **Qwen3.5-0.8B** | 超小型マルチモーダルLLM（text/image/video） | https://huggingface.co/Qwen/Qwen3.5-0.8B | — | **Apache-2.0**（LICENSEファイル確認、gated=false）。873,438,784 params、BF16約1.75GB、262K context | Apache-2.0。ただし0.8B級は端末内で数十億パラメータより大きく、実機速度・RAMは未検証 | 端末内/小型サーバ候補。**本A7.1では重み未取得・実機未計測** | 確認済み |

## 2. 技術的示唆（Engawaへの適用判断）

### 2.1 音声ターンテイキング（MaAI / VAP / DuplexCascade / LoopSpeech / Full-Duplex-Bench）
- すべて**音声入出力前提**。Engawaはテキスト（ユーザー入力・画面観測・吹き出し表示）であり、音響特徴やVADは存在しないため、モデル・ベンチマークデータをそのまま適用しない。
- 転用可能なのは次の**概念**のみ:
  1. **micro-turn**（DuplexCascade）: 長い1ターンを細切れに分割して待機/応答/相槌の制御トークンを判断する考え方 → A7.1の動的発言数・中断復帰で「即答1〜2個、落ち着いた時2〜4個、静かなら0個」として反映。
  2. **played/displayed speech grounding**（LoopSpeech）: 生成済みだが未再生・未表示のテキストを「言ったこと」にしない → Priority 5の状態機械（未表示発言は履歴・記憶に入れない、部分表示は表示済み接頭辞のみ確定）として独立実装。LoopSpeechはコード未公開・ライセンスなしのため**概念参照のみ**。
  3. **ターンイベント評価軸**（Full-Duplex-Bench）: 割込み応答遅延、バックチャネル、ターン交代。ただしデータ・コードはCC BY-NC 4.0/独自条件のため再利用せず、自前の**シミュレーション評価**（TURN_TAKING_REPORT）のみ実施。
- MaAIのVAP日本語チェックポイントは`maai-kyoto/vap_jp_kyoto`がMITだが、他チェックポイントは非商用/改変不可を含むため、将来採用する場合もチェックポイント固定とライセンス記録が必須。**本A7.1では音声TTS/Irodoriを含め実装しない**。

### 2.2 評価・Judge手法（RULERS / PoLL / G-Eval）
- **RULERS**: ルーブリックを事前固定し（ハッシュ）、根拠引用を機械検証可能にし、キャリブレーションを分離する設計は、A7.1の`JUDGE_META_EVALUATION.md`に設計原則として反映。コードはMITだが実行せず。有料API禁止・直接DeepSeek API0回の制約下で外部Judgeは使わない。
- **PoLL**: 単一Judgeの自己選好バイアスを避けるため、異種モデルパネル＋多数決の概念を記録。ただしPoLL公式コードはなくライセンス不明、本A7.1では利用可能な独立Judge（Antigravity Neon）が未接続のため**実施不能（UNVALIDATED）**。
- **G-Eval**: CoT/フォーム/確率重み付けは参照したが、GPT-4評価は有料APIかつコード利用なし。ルール評価の既知バイアス検査と、Judge出力の分散・順序効果・長さ効果のメタ検査を自前で実施（JUDGE_META_EVALUATION.md）。
- 結論: 既存の**決定論的ルール評価**は高速・再現可能だが人間品質の代理ではない。Judgeメタ評価では「ルール指標の構成妥当性・感度・バイアス」を検証し、**人間/Antigravity独立評価の代替にはならない**と明記する。

### 2.3 ストリーミング動画・自発実況（VideoLLM-online / MMDuet / MMDuet2 / Proact-VL / LiveCC）
- いずれも7B〜8B級（MMDuet2は約3B/4B）で、**Android端末内の軽量判断モデル（数十KB〜数百MB）とは別階層**。Proact-VL重みはCC BY-NC 4.0（学術研究限定・再配布禁止）、MMDuet2重みはQwen Research、LiveCCコードはライセンス未確認、VideoLLM-online/MMDuetはbaseモデル条件あり。
- 転用可能な概念: 観測をチャンク化し、**「今話すか黙るか」を明示的に決める**こと、未来情報を与えず現在までの観測のみで応答すること、自発実況の評価を「タイミング・内容・過剰発話」で分けること。A7.1の動的発言数・画面接地・自発発話ゲートの設計に反映。
- 実画面OCR・動画入力は未実装・未検証。GPU追加実験はregistryにPENDING登録されるまで行わない。7B級モデルの端末内推論は非現実的であり、比較候補から除外する（クラウド/サーバ側の参考研究としてのみ記録）。

### 2.4 超小型モデル（Gemma-3-270M / Qwen3.5-0.8B）
- **Gemma-3-270M**: 268M params、BF16約536MB、Gemma独自規約・gated manual。商用条件付き可だがOSIライセンスではない。端末内では既存`mlp_h64`（29.82KB）の約1.8万倍の重みサイズ。
- **Qwen3.5-0.8B**: 873M params、BF16約1.75GB、Apache-2.0・非ゲート、テキスト/画像/動画対応。0.8B級でもAndroid常駐には依然大きく、量子化・実行ランタイム（ONNX/llama.cpp等）と実機RAM/発熱/電池の検証が必須。
- 本A7.1では**重みをダウンロード・ロードしていない**。比較は既存CPU/GPU実測（規則・MLP h64/h128・GPU学習済み重みサイズ/レイテンシ）＋文献スペックの階層整理に限定し、**実機速度・日本語会話能力の主張はしない**（ON_DEVICE_MICRO_MODEL_REPORT.md参照）。

## 3. ライセンス上の未確認事項（次に確認する人へ）
1. MaAIの全チェックポイント個別ライセンス（特に`jp`非kyoto、`en`、`ch`、`tri`）、およびMaAI-Synth等派生リポジトリ。
2. VAP-Realtime `asset/` の学習済み重みが「学術目的のみ」の範囲（研究内利用の可否、商用/製品利用の禁止範囲）。
3. Full-Duplex-Benchのデータ区分の矛盾（repo LICENSE=CC BY-NC 4.0 vs dataset README=v1.0 synthetic/v1.5 MIT）とICC/CANDOR条件。**商用や再配布を伴う利用は著者への確認が必要**。
4. LiveCCリポジトリのコードライセンス（LICENSEファイルなし）および学習データ（学術・教育目的限定）の境界。
5. MMDuet2重みのQwen Research License原文（研究利用の範囲・商用可否）、MMDuetのbase Llava-OneVision-Qwen2-7B条件、VideoLLM-onlineのLlama-3 base条件。
6. Proact-VL重みのCC BY-NC 4.0ゲート条件（学術研究限定・商用禁止・再配布禁止）を超える利用の可否。
7. Gemma Terms of Useの再配布・派生物条項（本監査は条件付き商用可とする第三者説明に依拠。厳密な法的判断は未実施）。
8. PoLLに対応する公式実装・ライセンス（確認時点で公式コードなし）。

## 4. 一次情報取得ログ（2026-12-23 JST）
- GitHub API `license.spdx_id`: MaAI-Kyoto/MaAI=MIT、sbintuitions/DuplexCascade=MIT、DanielLin94144/Full-Duplex-Bench=NOASSERTION(Other)、ErikEkstedt/VoiceActivityProjection=MIT、inokoj/VAP-Realtime=MIT、showlab/videollm-online=Apache-2.0、yellow-binary-tree/MMDuet=MIT、yellow-binary-tree/MMDuet2=Apache-2.0、nlpyang/geval=MIT、LabRAI/Rulers=MIT、microsoft/AnthropomorphicIntelligence=MIT、showlab/livecc=null、FreedomIntelligence/LoopSpeech=null。
- Hugging Face API `cardData.license` / `gated`: sbintuitions/DuplexCascade=mit(auto, EU disallowed)、chenjoya/videollm-online-8b-v1plus=mit(auto; base Llama-3-8B-Instruct)、wangyueqian/MMDuet=mit(false; base llava-onevision-qwen2-7b-ov)、wangyueqian/MMDuet2=qwen-research(false; Qwen2.5-VL-3B系)、chenjoya/LiveCC-7B-Instruct=apache-2.0(false)、oaaoaa/proactvl_base_liveccbase=cc-by-nc-4.0(auto; academic-only/no redistribution)、google/gemma-3-270m=gemma(manual)、Qwen/Qwen3.5-0.8B=apache-2.0(false)、maai-kyoto/vap_jp_kyoto=mit(false)。
- 参照した公式/一次ページ: 各GitHub README、arXiv:2404.18796 (PoLL)、arXiv:2303.16634 / ACL Anthology EMNLP 2023 (G-Eval)、arXiv:2601.08654 (Rulers)、arXiv:2603.09180 (DuplexCascade)、arXiv:2609.05592 (LoopSpeech)、arXiv:2411.17991 (MMDuet)、arXiv:2512.06810 (MMDuet2)、arXiv:2603.03447 (Proact-VL)、arXiv:2406.11816 (VideoLLM-online)、HF model cards。
