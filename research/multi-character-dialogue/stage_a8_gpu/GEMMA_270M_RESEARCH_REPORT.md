# GEMMA_270M_RESEARCH_REPORT — Stage A8-GPU Phase G1

- 実施日: 2026-12-23 JST / ブランチ `research/a8-gpu-companion-intelligence`（base `645c6ce5`、main未統合）
- 対象モデル: **Gemma 3 270M Base** (`unsloth/gemma-3-270m`)・**Gemma 3 270M IT** (`unsloth/gemma-3-270m-it`)。
- 利用条件確認: HF APIで公式 `google/gemma-3-270m` / `google/gemma-3-270m-it` は `gated=manual`（手動ライセンス同意必須）。本環境はHF_TOKEN未設定・未同意のため、gated=Falseの公開ミラー（unsloth）をT4で実ロードした。ライセンスはGemma Terms（`license:gemma` タグ）。詳細と制約は `DATA_LICENSE_AUDIT.md`。重み原本はコミットせず、LoRAアダプタ/probeのみ保存。
- 実測モデル情報: `gemma3_text` / `Gemma3ForCausalLM`、268.1M params（268,104,xxx）、vocab 262,144、重み safetensors 536MB、tokenizer.json 33.4MB、T4 fp16ロード約9.6秒、初回生成（40 tokens probe）2.89秒、VRAM 511.4MB（モデルのみ）／ピーク523.5MB。
- 実行環境: Tesla T4 14.56GB（capability 7.5）、torch 2.14.1+cu130、transformers 5.24.1、peft 0.22.0、accelerate 1.16.0、Colab。Qwen3.5 python等。

## 1. 20判断タスク（G1課題のマッピング）
| # | task | instruction | control labels |
|---|---|---|---|
| 1 | T01_speak_now | 今、キャラクターは話すべきか？ SPEAK か SILENT で答えよ。 | SPEAK / SILENT |
| 2 | T02_observe_silent | 行動は SPEAK / REACT / SILENT のどれか？ | SPEAK / REACT / SILENT |
| 3 | T03_nonverbal_only | 表情・しぐさだけの非言語反応が適切か？ REACT か NONE で答えよ。 | REACT / NONE |
| 4 | T04_user_direct_question | ユーザーはキャラクターへ直接質問・呼びかけをしているか？ YES か NO。 | YES / NO |
| 5 | T05_user_type | ユーザー発言の種別を direct_question / self_talk / backchannel / ambient / stop_request / correction から選べ。 | direct_question / self_talk / backchannel / ambient / stop_request / correction |
| 6 | T06_backchannel_or_interrupt | ユーザー発言は BACKCHANNEL / INTERRUPT / NONE のどれか？ | BACKCHANNEL / INTERRUPT / NONE |
| 7 | T07_screen_important | 今の画面変化は重要か？ YES か NO。 | YES / NO |
| 8 | T08_utterance_grounded | 候補発言は現在の画面・出来事に整合しているか？ YES か NO。 | YES / NO |
| 9 | T09_lookahead_valid | 保留中の先読み発言はまだ有効か？ KEEP か CANCEL。 | KEEP / CANCEL |
| 10 | T10_api_call_needed | 今、DeepSeek APIの新規呼び出しが必要か？ CALL か NO_CALL。 | CALL / NO_CALL |
| 11 | T11_batch_size | 今回のAPIで生成する推奨発言数は 0/1/2/3/4/6/8 のどれか？ | 0 / 1 / 2 / 3 / 4 / 6 / 8 |
| 12 | T12_memory_use | 共有記憶を今回の発言に使うべきか？ USE か NO_USE。 | USE / NO_USE |
| 13 | T13_memory_relevance | 提示した記憶の関連性は HIGH / LOW / NONE のどれか？ | HIGH / LOW / NONE |
| 14 | T14_emotion_consistency | 候補発言は現在の感情状態と整合しているか？ CONSISTENT か INCONSISTENT。 | CONSISTENT / INCONSISTENT |
| 15 | T15_joke_or_serious | 候補発言は JOKE / SERIOUS / UNSURE のどれか？ | JOKE / SERIOUS / UNSURE |
| 16 | T16_sarcasm_or_quote | 候補発言の表現は LITERAL / SARCASM / NEGATION / QUOTE のどれか？ | LITERAL / SARCASM / NEGATION / QUOTE |
| 17 | T17_persona_fit | 候補発言はキャラクターの人格・口調に合うか？ FIT か UNFIT。 | FIT / UNFIT |
| 18 | T18_return_to_topic | 割込み後に元の話題へ戻すべきか？ RETURN / STAY / NONE。 | RETURN / STAY / NONE |
| 19 | T19_repetition | 候補発言は同じ話題・同じ表現の繰り返しか？ REPEAT か NEW。 | REPEAT / NEW |
| 20 | T20_reaction_type | 最も適切な短い相槌の型は SURPRISE / AGREE / EMPATHY / TEASE / QUESTION / CALM のどれか？ | SURPRISE / AGREE / EMPATHY / TEASE / QUESTION / CALM |

## 2. 比較結果（同一凍結評価: IID 10状態×20=200 + OOD 10状態×20=200 = 400 task samples）
| 方式 | n | acc | IID | OOD | ms/sample (T4) | 備考 |
|---|---:|---:|---:|---:|---:|---|
| Gemma3-270M Base zero-shot (constrained choice) | 400 | 41.0% | 42.5% | 39.5% | 39.10 | mean label logprob argmax |
| Gemma3-270M IT zero-shot (constrained choice) | 400 | 44.2% | 44.5% | 44.0% | 39.40 | 同一プロンプト |
| Gemma3-270M IT 2-shot (n=200 subset) | 200 | 43.5% | 52.0% | 35.0% | 66.60 | 2例/タスク、長文でやや低速 |
| Gemma3-270M Base linear probe (hidden 640) | None | 41.5% | 45.0% | 38.0% | extract 3031.60ms total | 50状態×20=1000で学習 |
| Gemma3-270M IT linear probe (hidden 640) | None | 41.5% | 45.0% | 38.0% | extract 2966.50ms total | 同上 |
| Gemma3-270M IT zero-shot free generation | 80 | 0.0% | - | - | 56.40 | **format valid 0.0%** (raw prompt) |
| MLP h64 (24 features, 20 heads) | 1000 | 62.5% | 62.5% | 57.5% | GPU b1 0.583ms / CPU host 0.236ms | 9,660 params ~38.6KB fp32 |
| DeBERTa-v2-tiny-ja encoder (Part2) | 1000 | 53.6% | 55.8% | 51.4% | GPU b1 9.226ms / CPU host 19.346ms | 7.70M params、Part2参照 |
| Qwen3.5-0.8B zero-shot constrained | 200 | 34.5% | 31.0% | 38.0% | 162.20 | n=200 IID5+OOD5、ref kernel |
| Qwen3.5-0.8B free generation | 40.00 | 47.5% | - | - | 112.30 | format valid 95.0% |

## 3. G1課題別の所見（正直な結果）
- **Gemma 270Mは実ロード・推論可能**。T4で制約付きラベル選択は約0.39〜0.52精度（20タスク・IID/OOD、chanceはタスク選択肢数依存でmacro chance約0.28前後）。Base(0.410)とIT(0.4425)の差は小さく、汎用チャットとしての日本語判断はまだ弱い。
- 2-shotはIID 52.0%とやや改善したがOOD 35.0%へ低下（n=200、過適合/プロンプト長の影響）。frozen hidden linear probeは0.415（IID/OODほぼ同じ）で、特徴表現自体も単純線形では弱い。
- **自由生成**: Gemma IT raw promptでは **format valid 0%**（空出力。chat template/制御形式の指示が不十分）。一方でQwen3.5-0.8Bはfree gen valid 95%、accuracy 47.5%を示し、小型でも指示追従・短答生成の素地がある。GemmaはLoRA SFT後にformat valid 100%へ改善した（`GEMMA_FINETUNING_REPORT.md`）。
- 20課題のうち、T15/T16（冗談・皮肉・引用）やT18/T19（文脈復帰・反復）の意味判断は、合成ラベル・制約付き選択でも弱く、270Mモデルにそのまま任せるのは危険。**Gemmaを分類器そのものとして採用するより、特徴抽出・言い換え・低信頼時補助として検証する段階**。
- 画像能力: Gemma3 270M text checkpointは視覚入力なし。A8はOCR/HUD/イベント/履歴を**テキスト入力**として使用し、画像認識を前提にしていない。

## 4. 失敗・制約
- 初回のGemma zero-shot free generationは空文字（EOS即時）。raw promptがIT chat templateと不一致、かつEOS確率が高いことが原因候補（`results/part1a_metrics.json` examples）。
- 合成タスクラベルは実際の会話品質・面白さの正解ではない。OODは未見ジャンル/テンプレートのみで、実ユーザー分布のOODではない。
- 公式gatedモデルではなくミラー利用のため、再現時はGemma Termsとハッシュを確認する必要。`DATA_LICENSE_AUDIT.md`参照。
- 直接DeepSeek API/人間評価/Android実機は本GPU研究では未使用/未検証。
