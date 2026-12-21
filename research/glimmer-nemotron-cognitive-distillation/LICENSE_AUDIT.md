# ライセンス・利用条件・プライバシー監査

- 監査日: 2026-12-21（JST）
- 監査範囲: 本研究で利用する教師モデル、凍結データ、派生物（教師出力・評価ベクトル・小型候補モデル）、コード。
- 注記: 法的助言ではない。公開・配布・商用利用の最終判断はオーナーおよび必要なら専門家が行う。本研究では main・製品コード・既存研究を変更しない。

## 1. 教師モデル

### 1.1 Muse Glimmer 1.5 30B（Meta）

| 項目 | 内容 |
|---|---|
| 利用したリポジトリ | `meta-models/Muse-Glimmer-1.5-30B`（revision `4bc2b4050e6e7ea0d989131dbe55d7eb5b1a72aa`）で配布条件を確認。A100 では公式推奨の量子化 `meta-models/Muse-Glimmer-1.5-30B-GGUF`（revision `916bf4e6737f6e99751310a7d4c569f21da516aa`）の `INT4-Q4_K` + `mmproj` を候補とする。 |
| ライセンス | Apache License 2.0（モデルカード・LICENSE）。加えて Muse Glimmer Usage Policy が適用。 |
| 利用条件 | 商用・研究利用可。禁止用途（違法、暴力/武器、詐欺/偽情報、なりすまし、第三者の権利侵害、安全制限回避等）を遵守。18 歳未満向け単独提供なし。出力・派生モデルは Apache-2.0 に従い利用・配布可能（NOTICE/ライセンス/変更表示を保持）。利用規約の全文を `licenses/Muse_Glimmer_1.5_*.md` / `*LICENSE.txt` に保存。 |
| 蒸留・合成データ | モデルカードの Intended Use に synthetic data generation / LLM-as-a-judge evaluation が明記されており、研究用教師出力と小型学生の学習に利用可能。ただし出力をそのまま正解・製品性能の根拠にしない。 |
| 入力制約 | 画像・動画・テキスト対応。音声入力は非対応。1M コンテキストは最初から確保せず、8K–32K の範囲で実測調整する。 |
| 重みの保管 | 重み（GGUF 15.7GB + mmproj 1.7GB 等）は GitHub に保存しない。Colab VM の一時領域のみ。取得元 URL・サイズ・SHA-256 を `RESEARCH_STATE.json` と `CU_USAGE.md` に記録。 |
| 注意 | Q4_K/INT4 は BF16 と挙動差があり得る。BF16 は 59.6GB で 40GB A100 に載らないため、A100 40GB では公式 INT4 を優先し、品質差を「BF16 実測」と混同しない。 |

### 1.2 NVIDIA Nemotron 3.5 Decision 8B BF16

| 項目 | 内容 |
|---|---|
| 利用したリポジトリ | `nvidia/NVIDIA-Nemotron-3.5-Decision-8B-BF16`（revision `cb83b363e8cbef0b2345a5f656eee0c5fc820146`）。 |
| ライセンス | OpenMDW License Agreement version 1.1（OpenMDW-1.1）。`licenses/Nemotron_3.5_Decision_8B_BF16_LICENSE.txt` に全文保存。 |
| 利用条件 | 商用・非商用可、著作権・特許・データベース等の権利について無償許諾。Model Materials を配布する場合は OpenMDW-1.1 の写しと著作権・出所表示（`NOTICE` 等）を保持。特許/著作権訴訟を提起すると許諾が終了する条項あり。出力（選択肢・確率）の利用・改変・共有には追加制約を課さないと明記。 |
| 上流出所 | `NOTICE` 記載: 派生元 `nvidia/Nemotron-Labs-Diffusion-8B`（NVIDIA Nemotron Open Model License）、`mistralai/Ministral-3-8B-Instruct-2512-BF16`（Apache-2.0）。本研究では重みを再配布しない。 |
| 用途 | 選択肢ごとの確率を教師信号として収集。BF16 優先。Fast/Accurate（本モデルでは attention layout: accuracy=`state_sees_own_question`、throughput=`state_sees_no_questions`）の品質・速度・校正を比較する。 |
| 注意 | モデルカードは「confidence は正解確率として校正されていない」と明記。本研究では確率ベクトルから ECE/Brier/NLL を実測し、モデル confidence と分けて報告する。 |

## 2. データ・素材

| データ | 出所・来歴 | ライセンス/規約 | 取扱い |
|---|---|---|---|
| Stage 15 動画 15 本（コーパスメタデータ） | Archive.org NASA コレクション、Stage 15 commit `11d09f2` | 各動画 Public Domain Mark / CC0 等（`video_corpus.json` に記録） | メタデータのみ凍結。pilot 用に最短 test 2 本（4-H_and_NASA / SpaceToGround）だけ再取得し、一時領域で 1fps フレーム生成。raw 動画・フレームは repo 非同梱。 |
| Stage 15 SNS 127 / Web 73 / benchmark | Stage 2 実画面の公開 DOM/OCR 由来参照から抽出、commit `11d09f2` | 公開ページ/投稿の規約・DOM 派生物。画像本体は Stage 15 に非同梱 | 参照テキスト・弱参照のみ凍結。人間 GT ではない。 |
| Stage 2 実画面 302 | 公開モバイルページの既存一時キャプチャ、commit `57f0497` | 権利・規約に従い、repo には許諾確認済み Wikipedia 57 枚（CC BY-SA 4.0、`ATTRIBUTION.md` 付き）のみ。残り 245 枚は一時領域のみで評価し、画像本体は出力・コミットしない | `inputs/prior/stage2/fixtures/real_screens_allowed/` に 57 枚と帰属を凍結。一時画像使用時は SHA-256 を評価出力に記録。 |
| Stage 12 日本語ユーモア | authored シナリオ 1,200 train / 360 eval、commit `481528d` | 研究用に作成された合成 authored データ（実ユーザー個人データなし） | JSON/モデル/ソースを凍結。面白さの人間 GT ではない。 |
| Stage 13 ゲーム fixture | 377 windows×4 frames、commit `1fe6578`（42MB） | 研究用 fixture。元動画ライセンスは Stage 13 `LICENSE_AUDIT.md` に従う | 本リポジトリには複製せず、必要時のみ元コミットから取得。 |
| Stage 14 マニフェスト/結果 | commit `af68ccf` | 画面画像は再配布せず、マニフェスト/結果のみ参照 | 凍結は JSON/MD のみ。 |
| 本研究の教師出力・評価結果 | Glimmer / Nemotron の推論結果（公開データ・合成データのみ） | モデル出力の利用条件に従う。教師出力は正解ではなく教師信号・弱参照 | `results/` に保存。画像・動画・教師重みは含めない。 |

## 3. プライバシー・同意・安全性

- 新規の個人画面・私的メッセージ・ログイン必須画面・DRM/有料コンテンツは収集していない。既存研究の公開画面参照と公開 NASA 動画のみを利用。
- 決定論的ガード（同意、明示拒否、削除 tombstone、未来遮断、予算上限、PII 伏字、保護画面の送信拒否）は教師モデル・小型学生で置き換えない。教師の選択肢確率は補助信号であり、ガード違反時は強制却下・保留を優先する。
- 音声認識に Glimmer を使わない。音響分野は既存 YAMNet / SenseVoice / Silero VAD / Stage 11 を再利用する。
- 有料 API（DeepSeek を含む）は 0 回。DeepSeek 相談判断は確率収集と費用試算の研究対象であり、実際の API 呼び出し・課金は行わない。
- 小型学生の学習・評価は、個人データではなく凍結した公開/合成/弱参照データと教師信号のみで行う。候補モデルの重みを公開する場合も、学習データ・教師出力の来歴とライセンス表示を添付する。

## 4. コード・依存

- 新規コードは研究ディレクトリ内のみ。既存リポジトリのコード・素材・研究ブランチを改変しない。
- 利用を想定する OSS: `transformers`（Apache-2.0）、`accelerate`（Apache-2.0）、`safetensors`（Apache-2.0）、`llama.cpp`（MIT、ローカルビルドのみ）、`rapidfuzz`（MIT）、`scikit-learn`（BSD-3-Clause、CPU 評価のみ）、`torch`（BSD-3-Clause）、`Pillow`（HPND）、`requests`（Apache-2.0）。いずれも重み・バイナリを repo に同梱しない。
- 既存研究コードの参照コピーは来歴（commit/パス/SHA-256）を `inputs/prior/PRIOR_MANIFEST.json` に記録し、再配布条件に注意する。

## 5. 実行後の追記（2026-12-21 14:32 JST）

- ユーザー更新により **L4 24GB の研究利用が許可**された（優先順位 A100 80GB/H100+ → A100 40GB → L4。T4 禁止）。L4 上で Glimmer 公式 INT4 Q4_K GGUF（Apache-2.0 + Usage Policy）と Nemotron BF16（OpenMDW-1.1）を実行した。ライセンス条件は GPU 種別で変わらず、L4 実行も同じ条件に従う。
- 教師出力（`results/nemotron/*`, `results/glimmer/*`）は教師信号・弱参照として保存。モデル出力の利用条件に従い、参照データの権利を侵害する画像/動画本体は保存・コミットしていない。
- 蒸留学生は 0 件（教師優位未確認）。採用候補重みの配布がないため派生物ライセンス表示の追加対象なし。教師重み（GGUF/mmproj/BF16 safetensors）は Colab VM の一時領域のみで、セッション停止により削除され、GitHub に含めない。
- 実行 A100 試行・L4 使用の記録は `CU_USAGE.md`、`logs/a100_retry.log`、`logs/l4_pilot/` に保存。有料 API 0 回。

## 6. 判定

- 教師モデルの研究利用・出力収集・蒸留研究は、上記ライセンス範囲で実施可能と判断する（法的助言ではない）。
- **製品統合・公開・既定有効化は本監査の対象外**であり、別途オーナー承認・法務/プライバシー確認・実機検証を必要とする。
- 教師重み・大容量データ・権利未確認画像は GitHub に含めない。
