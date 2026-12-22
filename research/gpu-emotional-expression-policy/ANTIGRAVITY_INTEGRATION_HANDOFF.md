# Antigravity統合ハンドオフ（ANTIGRAVITY_INTEGRATION_HANDOFF.md）

- 対象ブランチ: `research/gpu-emotional-expression-policy`（`origin/main` `0c02739` から独立、**main未統合**）
- 本ブランチは **Android製品コードを変更していない**。`engawa/` 配下、Antigravity worktree（`research/psd-emotional-expression-integration`）、`PsdTachieDrawable` / `PsdLayerPack` / `itako_layer_mapping.json` は読み取り専用参照のみ。
- 本ハンドオフは「Antigravityが製品/統合worktreeへ取り込むための契約と手順」であり、製品への自動適用ではない。

## 1. 渡すもの（研究物）

| パス | 内容 |
|---|---|
| `android/src/dev/muse/research/emotionpolicy/` | 純Javaの独立推論試作（`EmotionPolicyRuntime`, `PolicyInput`, `PolicyDecision`, `FeatureConstants`, CLI, 契約テスト）。ネットワーク・画像・Android依存なし |
| `android/README.md` | 試作のコンパイル・読み込み・安全境界 |
| `models/` | 学習済み軽量モデル（採用候補のEPM1 int8 `model.bin` + `runtime.txt` + `meta.json`）。**第一候補は Method F: `models/weak_all/mlp_100kb`（104.51KB）＋既存ルール安全層（約18KB、合計122.51KB）**。gold 200でfit 96.0%/理想81.0%/破綻0.0%/unnecessary 0.0%/abstain recall 100%/pair ideal 60%・sensitivity 50%。純MLP代替は`C_mlp_100kb_weak_all`（fit 96.0%/理想83.0%/破綻0.5%/missed 4.71%）。教師蒸留`teacher_mix`、GRU、BERT、GBDT、大容量MLPは不採用（[`DISTILLATION_REPORT.md`](DISTILLATION_REPORT.md)） |
| `data/gold_eval_ood.jsonl` | 手書き独立OOD 200場面（参照ラベル・教師未使用） |
| `data/scenarios_all.jsonl` | 6,025場面（train/dev/test_id/test_ood_extra/test_ood） |
| `data/teacher_consensus.jsonl` | 教師コンセンサス（蒸留用。gold評価の正解には使わない） |
| `scripts/` | 特徴量抽出・教師プロンプト・評価・ablation・Javaパリティ検証 |
| `MODEL_COMPARISON.csv`, `INDEPENDENT_EVALUATION.md`, `FAILURE_CASES.json` | 方式A–Gの独立評価と失敗事例 |

## 2. 統合時の推奨構成（Method F採用時）

```
[既存のプライバシー・同意・削除・拒否・予算ガード（決定論）]  ← 常に最優先。学習モデルで置換しない
        │
        ▼
[既存 Antigravity: PsdEmotionExpressionAdapter]
  ├─ SpeechGestureConsistencyGuard（否定・引用・第三者・皮肉・困窮共感・勉強静観・低確信fallback）
  ├─ TemporalExpressionController（BodyEvidenceGate重複抑止・soft landing・topic reset・反復疲れ）
  └─ 安全条件（duplicateEvidence / contested / confidence<0.45 / userDistress / 勉強・読書静観 / 認識訂正）
        │
        ├─ 安全条件に該当 → 既存ルールの Decision（preset/motion/phase/lag/hold/abstained）をそのまま使用
        │
        └─ 非ガード（通常の雑談・喜び・驚き・好奇心・ユーモア等）
                → EmotionPolicyRuntime.predict(PolicyInput) で既存18プリセットの1つを取得
                → 既存の TemporalExpressionController に通して lag/hold/dedup を適用
                → PsdTachieDrawable.update(...) へ preset キーと speaking(flag) を渡す
```

- **gesture（motion）は必ずプリセットから導出**する（`FeatureConstants.motionOf(preset)` / `itako_layer_mapping.json` の `motion`）。ランタイムが任意のモーションを別指定しない。
- `PolicyDecision.mode` の使い方:
  - `speak`: 既存どおり発話。`speaking=true`、口パク/発話連動は既存経路。
  - `face_only`: 発話せず表情のみ。`speaking=false`、`character_utterance` は空。
  - `observe`: 静観。`speaking=false`、強い表情・新規反応を避け、`normal2_close`/`normal_close`/`sleepy_calm` 等。
- **ランタイム契約の注意**: キャラクター発話案が非空の場面では実質的に発話があるため、`mode` は `speak` として扱う。`face_only`/`observe` は発話案が空の場面でのみ使う（教師出力のraw modeはこの契約とずれる傾向があったため、教師のmodeをそのまま実行しない）。
- `confidence`/`abstained` は補助シグナル。`abstained=true` または安全条件該当時は、強い感情プリセットを避け、既存の穏やかなプリセット（`normal2_open` / `normal2_close` / `normal_open`）へフォールバックする。
- **既定OFF**: Antigravity既存の `psdEmotionIntegration`（既定`false`）配下でのみ動作させる。新規フラグを追加する場合も既定`false`、DEBUG限定の検証を経る。本ブランチでは製品へのフック追加を行っていない。

## 3. 入力マッピング（既存Engawa → PolicyInput）

| PolicyInput | 既存Engawaの供給元（研究時点） | 未取得・既定OFF時の扱い |
|---|---|---|
| `activity` | 既存の活動/シーン判定（雑談/ゲーム/アニメ/勉強/読書/SNS/YouTube/大学/通学/家事） | 空なら空（one-hot全ゼロ） |
| `situation`, `userUtterance`, `characterUtterance` | 現在の会話文脈・発話候補（生成済み返答案） | 空可。`characterUtterance`非空なら`mode=speak` |
| `personaExpressiveness` | `AdaptiveProfile` / キャラ設定（calm 0.65 / standard 1.0 / lively 1.35 等） | 既定1.0 |
| `familiarity`, `sharedHistoryValence`, `sharedHistoryNote` | `NarrativeMemory` / Bond / 共有体験要約 | 既定0.5 / 0.0 / 空 |
| `moodValence/Arousal/Energy/Sleepiness` | `Mood` / `MiruEmotionDynamics` / `EmotionContinuity` / `AutonomyEmotion` | 既定値（valence0, arousal0.3, energy0.6, sleepiness0.2） |
| `occDominant`, `occIntensity`, `occSecondaryIntensity` | `OccAppraisal`（`cognitiveCompanion`+`cognitiveAppraisal`。既定OFF） | 既定`neutral`/0.3/0.0。OCCが無効でもテキスト特徴とmoodで推論可能。不確実ならルールfallback |
| `continuityAfterglow` | `EmotionContinuity` | 既定0.0 |
| `confidence`, `contested` | `TruthMaintenanceLayer` / 認識確信度 | 既定0.88 / false。低確信・競合はルールfallback |
| `topicChanged` | 既存トピック追跡 | 既定false |
| `userDistress` | 既存の困窮/共感判定・`AutonomyEmotion` | 既定false。trueならルール共感保護 |
| `humorMode`, `humorSerious` | `JapaneseHumor` / 文脈判定 | 既定`none` / false |
| `prevPreset`, `prevRepeatCount` | 直前に描画したプリセット・連続回数 | 既定`normal_close` / 0 |
| `duplicateEvidence` | `BodyEvidenceGate` / evidence id | 既定false。trueなら重複抑止 |
| `silenceMs` | 無言時間計測 | 既定0 |

※ 既存の`AutonomyEmotion`や`AdaptiveProfile`等は既定OFF/実験扱いのため、**それらが無効でも動く**構成（テキスト＋mood＋previous preset＋既定値）を必須とする。Method Fはそのための安全網。

## 4. モデル資産の配置（Antigravity側で実施する場合）

1. 採用モデルの `model.bin` と `runtime.txt` を、製品/統合worktreeの例 `engawa/app/src/main/assets/emotion_policy/` へコピーする（**本ブランチでは未実施**）。
2. `EmotionPolicyRuntime.load(assets.open("emotion_policy/runtime.txt"), assets.open("emotion_policy/model.bin"))` をApplication起動時または初回opt-in時にロードする。
3. モデルサイズ・SHA-256は `meta.json` と [`MODEL_COMPARISON.csv`](MODEL_COMPARISON.csv) を確認する。大きなBERT/GRUを製品へ入れる場合は先にTFLite/ONNX変換・実機計測が必要（本研究ではAndroid実機未計測）。
4. 画像・PSD/WebPは同梱しない。モデルもテキスト/数値のみ。

## 5. 受入テスト（Antigravity側で追加すべきもの）

1. **既存ガードの非回帰**: プライバシー・同意・削除・拒否・予算・停止の決定論的テストが、`psdEmotionIntegration` OFF/ONの両方で不変であること。
2. **既存Antigravity 360/320場面**: 既存`PsdEmotionExpressionAdapterTest`が通ること（本研究の独立評価とは別に回帰確認）。
3. **新規OOD 200**: `data/gold_eval_ood.jsonl` を既存アダプター＋モデルへ通し、`MODEL_COMPARISON.csv` の推奨方式の数値と大きく乖離しないこと（実機/JVM差の確認）。
4. **18プリセット制約**: 出力`preset`が18キー以外にならないこと、`gesture`がプリセット→motion対応と一致すること。`normal_close`など既存プリセットのみで深い悲しみを表現し、新規プリセットを要求しないこと。
5. **非言語モード**: `characterUtterance`非空→`speak`、空＋静寂/勉強/読書/見守り→`face_only`/`observe` の安全動作。`unnecessary_reaction`/`missed_reaction` の失敗例をログへ保存。
6. **実機計測**: ARM64端末でp50/p95/p99レイテンシ、メモリ、発熱、バッテリー、60fps描画への影響を測定（**本研究では未実施**）。
7. **視覚回帰**: 既存Helium PSD立ち絵の18プリセット・モーション曲線・足元ピボットが変わらないこと（本研究は描画コードを変更していない）。
8. **ロールバック**: 問題発生時に`psdEmotionIntegration`を`false`へ戻すだけで既存`WebpMascot`/PSD単純リゾルバへ復帰できること。

## 6. 未解決・Antigravityと協議すべき点

- **モデル採用判断**: 小型モデルが既存ルールを上回るか、容量・遅延・安全性のトレードオフを含めた最終推奨は [`DISTILLATION_REPORT.md`](DISTILLATION_REPORT.md) / [`INDEPENDENT_EVALUATION.md`](INDEPENDENT_EVALUATION.md) を参照。既存ルールを上回らない場合は無理に蒸留モデルを採用しない。
- **OCC/記憶/人格の既定OFF問題**: `cognitiveCompanion`や`adaptationEnabled`が既定OFFのため、実運用では`occDominant`や記憶特徴が既定値になり得る。Method Fのルールfallbackと、テキストのみ特徴での性能低下を実機ログで確認する必要がある。
- **教師`speech_mode`バイアス**: Qwen2.5-7Bは発話案がある場面でも`face_only`を選びやすかった（Pilot raw mode一致45.0%）。Swallow-8Bは96.67%と契約に忠実。教師のraw modeを直接実行時判断に使わず、シナリオ/ランタイム仕様のmode契約（発話案非空→speak）を優先する。
- **キャラクターパック互換**: 本研究の出力は`itako_layer_mapping.json`の18プリセットキーに固定。別PSDパックでも同じ18キー（または明示的対応表）を提供する必要がある。`PSD_EXPRESSION_MAPPING.json`の意味ロール→プリセット対応を維持する。
- **評価の独立性**: `test_ood`は著者参照ラベル、教師評価は教師判断であり、人間評価・実機評価ではない。リリース判断前にAntigravity側で盲検human review（`data/human_review_queue.json`）と実機テストを実施することを推奨する。
- **再配布条件**: Qwen2.5-7B (Apache-2.0)、Swallow (Llama 3.1 community license)、Sarashina2.2-3B (MIT) の出力を保存している。モデル重み自体は本リポジトリに含めていない（BERT-tiny-ja由来のMethod Eを保存する場合はApache-2.0の出典・ライセンス表記を維持）。
