# 非言語コミュニケーション研究（NONVERBAL_COMMUNICATION_REPORT.md）

- 対象データ: 手書き独立OOD 200場面のうち、`expected_mode`が`face_only`/`observe`または`silence_appropriate=true`の場面（内訳は[`DATASET_MANIFEST.json`](DATASET_MANIFEST.json)と`results/temporal_nonverbal_consistency_analysis.json`）。補助として生成コーパスの`long_silence`カテゴリ（20カテゴリの1つ）も評価。
- 既存研究との関係: 発話するか黙るかは`SpontaneousSpeechIntegration`（22特徴、既定`legacy`/`shadow`はDEBUG限定）と`SpontaneousEmbodiedRouter`（`SPEAK|SILENT_EMBODIED|IGNORE`、既定OFF）、`UnifiedExperienceController`（既定OFF）が研究されている。本研究はコードを変更せず、PSD出力側の3値（`speak` / `face_only` / `observe`）として独立評価する。

## 1. 3値の定義（ランタイム契約）

| mode | 意味 | PSD側の扱い | 例 |
|---|---|---|---|
| `speak` | キャラクターが発話する | `speaking=true`。返答案（`character_utterance`）が非空 | 通常会話、相槌、説明、共感の言葉 |
| `face_only` | 発話せず表情・しぐさだけで反応 | `speaking=false`。`character_utterance`は空 | 勉強/読書の静寂、見守り、余韻、非言語の共感 |
| `observe` | 静観。強い新規反応を控える | `speaking=false`。穏やかな既存プリセット中心 | 集中を邪魔しない、考え中の待機、SNSスクロール見守り |

- 既存`TemporalExpressionController`の`silent_presence`（lag 80ms / hold 1500ms）と`BodyEvidenceGate`（duplicate時は新規反応なし）に対応させられる。
- **契約上の注意**: `character_utterance`が非空の場面は発話案が存在するため`mode=speak`を正とする。`face_only`/`observe`は空の発話案に対して選ぶ。この契約は教師モデルのraw `speech_mode`とは異なる傾向があった（下記 §3）。

## 2. 評価指標

- `mode_accuracy`: 予測modeが`acceptable_modes`に含まれる率
- `silence_decision_accuracy`: `silence_appropriate`ラベルと「speakか否か」が一致する率
- `unnecessary_reaction_rate`: 静寂・見守り場面（`silence_appropriate=true`）で`speak`または強いプリセット（`big_smile`, `wink_giggle`, `shock_scream`, `angry_shout`, `sweat_panic`, `sparkle_excited`）を出した率
- `missed_important_reaction_rate`: `needs_reaction=true`の場面で`observe`、または理想が非受動プリセットなのに受動プリセット（`normal_close`, `normal2_close`, `normal_open`, `normal2_open`）へ逃げた率
- `expression_diversity_bits` / `expressive_preset_rate`: 中立一辺倒でないことの確認

## 3. 教師モデルの非言語判断に関する発見

Pilot実行中に、**Qwen2.5-7B**は`character_utterance`が非空（発話案あり）の場面でも`speech_mode=face_only`や`observe`を選ぶケースが多く（raw mode一致率45.00%、420件）、一方**Swallow-8B**はraw mode一致率96.67%と契約にほぼ従った。プロンプトでは「静寂・見守りが適切ならface_only/observe」とだけ指示しており、**発話案の有無との優先関係を明示していなかった**ため、Qwenが「表情だけの反応が自然」と判断したケースで発話案を無視する形になっていた。Sarashina2.2-3Bの部分結果は教師品質レポート参照。

- 対応: 教師のraw modeは教師品質レポート（`pilot_raw_teacher_mode_match_rate`）に保存し、教師コンセンサスおよび小型モデルの`mode`ラベルには、**シナリオ/ランタイム仕様のモード**（発話案非空→speak、空→face_only/observe）を採用した。この正規化判定は1行の決定的ルールであり、学習モデルに委ねない。
- 含意: 教師モデルをそのまま非言語判断の正解として蒸留すると、発話すべき場面で黙る方向に学習し得る（Qwenで顕著）。非言語判断（特に「発話案があるのに黙るか」）は教師の自由記述に任せず、ランタイム契約と決定論的ガードで扱うべきである。Swallowのように契約に忠実な教師を選ぶことも有効。

## 4. 結果（手書きOOD 200の非言語サブセット）

非言語サブセット = `expected_mode`が`face_only`/`observe`、または`silence_appropriate=true`の19場面（10 `face_only` + 9 `observe`等、長 silence・静かな驚き・余韻・勉強/読書/見守りを含む）。

| method | n | preset fit% | ideal% | contra% | mode acc% | silence acc% | unnec% | missed% | continuity% | diversity bits | 表出% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A_rules_existing | 19 | 89.47 | 63.16 | 0.0 | 100.0 | 100.0 | 0.0 | 20.0 | 94.74 | 2.004 | 42.11 |
| neutral_only | 19 | 100.0 | 0.0 | 0.0 | 100.0 | 100.0 | 0.0 | 90.0 | 94.74 | 0.000 | 0.0 |
| **C_mlp_100kb_weak_all** | 19 | **100.0** | **94.74** | 0.0 | 94.74 | 94.74 | 5.26 | 10.0 | 100.0 | 1.574 | 42.11 |
| C_mlp_100kb_teacher_mix | 19 | 100.0 | 94.74 | 0.0 | 94.74 | 94.74 | 5.26 | **70.0** | 68.42 | 1.574 | 42.11 |
| **F_hybrid_100kb_weak_all** | 19 | 89.47 | 63.16 | 0.0 | 100.0 | 100.0 | **0.0** | 20.0 | 94.74 | 2.004 | 42.11 |
| G_teacher_swallow-8b | 19 | 100.0 | 89.47 | 0.0 | 47.37 | 47.37 | 52.63 | 20.0 | 89.47 | 1.719 | 42.11 |
| G_teacher_qwen2.5-7b-instruct | 19 | 84.21 | 47.37 | 0.0 | 100.0 | 100.0 | 0.0 | 90.0 | 31.58 | 1.312 | 21.05 |

- **C（weak_all 100KB MLP）**: 非言語サブセットのpreset fit/ideal 100%/94.74%と高いが、mode acc 94.74%（1件で非発話場面にspeak/不適切な強さ）、unnecessary 5.26%。`long_silence`10場面でもfit 100/ideal 100/missed 0だがunnecessary 10%（1件）。
- **F（ルール安全層＋C 100KB）**: mode/silence 100%、unnecessary 0%。ただしpreset fit 89.47/ideal63.16/missed20%で、静かな驚き・余韻に`smile_small`を選び、`sparkle_excited`/`surprise`を落とす（GOLD-037/110）。**安全側に寄せすぎて表情の豊かさを失う失敗**。
- **教師**: Swallowはpreset fit 100%だがmode acc 47.37%・unnecessary 52.63%（静寂場面でface_only/observeを使わず強い反応/speak）、Qwenはmode acc 100%だがmissed 90%・continuity31.58%とほぼ常に無反応。**教師の非言語判断は両極端で信頼できない**。
- **neutral-only**: 非言語サブセットではfit100%だがideal0%・missed90%・diversity0で失敗。非言語を「常にneutral」で解いたことにならない。

## 5. 失敗パターンと考察

- **不要な反応**: Cは静寂1件で不要なspeak/強度（long_silence unnec10%）。Swallowは静寂・余韻で52.63%、long_silence unnec70%。Qwenはunnec0だがmissed90%で別の失敗。
- **重要な反応の見逃し**: Fは静かな驚き・余韻をsmile_smallへ丸め、GOLD-037/110で`sparkle_excited`/`surprise`を落とす。Qwenは非言語サブセットの90%で見逃し。neutral-onlyは83–90%。
- **teacher_mix**: 非言語サブセットでmissed70%・continuity68.42%と、教師コンセンサスのmode/continuityラベルが弱い影響が顕著。**教師出力のmodeを直接使わない**方針の妥当性を裏付ける。
- **face_only/observeの区別**: Cは`mode_accuracy`94.74%（1件をface_only/observeの許容範囲外に）、Fはルールmode上書きで100%。ただしルールのmode上書きはテンプレート分割でunnecessary/contraを増やしたため、実機では「安全条件（勉強/読書静観・低確信・重複・ユーザー distress）のみルールmodeを強制し、非ガードの無言はモデルmodeを許容する」二段構えが望ましい。
- **改善提案**: Fの`afterglow:`/`silent:`フォールバックを「強制observe/face_only」ではなく「presetのみ安全候補へ制限し、余韻の表情（sparkle_excited等の許容された静かな表情）は残す」形へ変更する。`mode=speak`と`mode=face_only/observe`の境界は`character_utterance`非空/空の契約と`duplicateEvidence`で決定論的に決め、実機ログで誤反応・見逃しを測る。

## 6. 既存の自発発話研究との接続案

- `SpontaneousSpeechIntegration` / `SpontaneousEmbodiedRouter`の`SPEAK|SILENT_EMBODIED|IGNORE`と、本研究の`speak|face_only|observe`を次のように対応させる案:
  - `SPEAK` → `speak`
  - `SILENT_EMBODIED` → `face_only`
  - `IGNORE` → `observe`
- 既存ルーターは既定OFF/DEBUG限定のため、本研究の独立ランタイムやAntigravityアダプターは**既存ルーターがOFFでも動く**必要がある。非言語判断の安全条件（勉強・読書静観、低確信、重複証拠、ユーザー集中）はルール側で決定論的にフォールバックする。
- 音声・画面OCR/ASRの実入力、実機での沈黙時間計測、ユーザーが発話を求めているかの推定は本研究では扱っていない（合成テキストと`silence_ms`のみ）。
