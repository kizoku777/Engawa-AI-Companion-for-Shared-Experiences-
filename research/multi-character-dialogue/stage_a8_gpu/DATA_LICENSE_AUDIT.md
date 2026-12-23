# DATA_LICENSE_AUDIT — Stage A8-GPU

- 監査日: 2026-12-23 JST / ブランチ `research/a8-gpu-companion-intelligence`（`research/multi-character-dialogue` から分離、main未統合）
- 方針: 研究データ・モデルは利用条件を確認したものだけを使用。DeepSeek生成物は OpenCode Go/DeepSeek の学習利用条件確認まで**学習・蒸留・教師ラベル作成に不使用**（`stage_a7/DEEPSEEK_TERMS_CHECK.md` 継続）。A6人手実況データは投稿者・権利確認まで保留で**不使用**。

## 1. 学習・評価データ
| データ | 件数（task samples） | 出所 | ライセンス/利用条件 | 学習利用 | 備考 |
|---|---:|---|---|---|---|
| A8 self-authored synthetic Japanese companion-judgment dataset | Pilot 2,000 / Stage1 10,000 / Stage2 50,000 / Stage3 100,000 / Stage4 300,000（20タスク×状態数） | 本リポジトリ `stage_a8_gpu/scripts/a8_data.py` の決定論的生成（seeds 88001-88003） | プロジェクト自作合成データ。第三者テキスト・実ユーザー・PIIなし | 可（本A8で使用） | 実会話コーパスではない。ラベルは生成状態からの合成ラベル。OODは未見ジャンル/テンプレート |
| A8 preference pairs for reward model | train generator 6,000 pairs / eval IID 500 / eval hard-OOD 500（保存サンプル800） | 同 `a8_data.py` の自作テンプレート＋難負例変換 | プロジェクト自作合成 | 可（本A8で使用） | 難負例9種。人間の面白さラベルではない |
| A7/A7.2実DeepSeek生成（A7 920行 + A7.2 161行） | 評価参照のみ | OpenCode Go `opencode-go/deepseek-v4.1-flash` | OpenCode Go出力は研究評価・プロンプト最適化用に保存、学習/SFT/DPO/蒸留利用は条件確認まで保留 | **不使用** | A8の学習・教師ラベル・蒸留に一切使用していない |
| Stage A6 人手実況字幕・動画由来データ | 保留 | 動画投稿者・チャンネル | 権利・利用許諾・由来確認待ち | **不使用** | 動画・字幕・LoRA重みは本A8でも未使用 |
| 既存A2〜A7研究成果（合成弱ラベル・PSD研究データ等） | 参照のみ | 既存研究ブランチ | 各研究の記録に従う | 直接混入なし | A7.2/G19メトリクス等は比較参照のみ |

## 2. モデル・ランタイム
| モデル/資源 | 配布元・アクセス | ライセンス/条件 | 本A8での扱い |
|---|---|---|---|
| Gemma 3 270M / 270M IT | 公式 `google/gemma-3-270m(-it)` は HF API上 `gated=manual`。HF_TOKEN未設定のため、同一アーキテクチャの公開ミラー `unsloth/gemma-3-270m` / `unsloth/gemma-3-270m-it`（gated=False）をT4で実ロード | Gemma Terms of Use（`license:gemma` タグ、Google公式条件）。商用/研究利用条件・禁止用途・再配布条項はGemma Termsに従う。ミラーは再配布者であり、利用時は原本条件を確認する必要がある | 研究・評価・LoRA/短時間FT・量子化比較に使用。重み原本・巨大チェックポイントはリポジトリにコミットしない（LoRAアダプタ・小probeのみ保存）。製品組込み・再配布は別途条件確認 |
| Qwen3.5-0.8B (`Qwen/Qwen3.5-0.8B`) | HF ungated、T4で実ロード（詳細は `QWEN_08B_COMPARISON.md`） | Apache-2.0（HFタグ確認） | ゼロショット比較のみ。重みはコミットしない |
| `ku-nlp/deberta-v2-tiny-japanese` | HF ungated、T4で実ロード | **CC-BY-SA-4.0**（HFタグ確認） | 多タスクencoder・reward・画面接地の研究候補。派生重みを保存する場合はCC-BY-SAの表示・継承条件に注意。製品採用時はライセンス確認 |
| PyTorch / Transformers / PEFT / bitsandbytes（試行） | Colab環境提供分 | 各OSSライセンス | 実行環境のみ |
| Android SDK / AVD | ローカル `%LOCALAPPDATA%\Android\Sdk` | Google SDKライセンス | エミュレータ/ベンチマーク準備のみ（製品コード未変更） |

## 3. データ衛生・リーク防止
- 合成生成のみで、個人情報・非公開会話・認証情報・第三者著作物を入力していない。
- 学習/評価分割は状態ID・乱数種・ジャンル（train=11ジャンル、OOD=未見3ジャンル）・テンプレートfamilyを分離。`DATASET_MANIFEST.json` の `leakage_audit` でID重複0、OODジャンル重複0、制御トークン漏出0を確認。
- 未来情報・正解ラベル・教師秘密ラベルはモデル入力に含めない（タスク選択肢は明示、正解は含まない）。ラベルは状態生成器から別管理。
- A7/A6の実データ・動画・字幕・DeepSeek出力はA8学習データに混ぜていない。
- OpenAI/DeepSeek等への有料API送信は0件（$0）。本A8のGPU研究はOSSモデルのみ。

## 4. 未確認・条件付き
- Gemma Termsの再配布/製品利用詳細、ミラー重みと公式重みの一致検証（ハッシュ照合）は未実施。製品採用・再配布前に原本条件とハッシュを確認する。
- `unsloth` ミラー利用の是非（公式gated合意の代替として研究目的で使用）はオーナー/法務確認事項として記録。
- CC-BY-SA-4.0由来の学習済み重みの配布範囲は別途確認。
- 合成データのラベルは実会話の面白さ・自然さを保証しない（`FINAL_REPORT.md` の限界参照）。
