# 感情の時間的連続性レポート（TEMPORAL_EXPRESSION_REPORT.md）

- 対象: 連続会話の感情遷移、余韻、訂正、重複反応防止、反復疲れ、話題転換。既存モーション曲線・スプリング・60fps描画は変更せず、**いつ既存表現を選ぶか**だけを研究する。
- 関連実装: Antigravity `TemporalExpressionController.java`（`BodyEvidenceGate`再利用、soft landing、topic reset、反復疲れ、2段階onsetのlag/hold）、`EmotionContinuity`（afterglow）。本研究は凍結参照し、独立評価と学習モデル（GRU/MLP）で比較する。
- 使用データ:
  - 手書きOOD `test_ood` の `temporal_sequences` 10場面（うち2つの3ターン系列＋4つの単発遷移/重複/反復/話題転換/訂正）と `long_silence` 10場面
  - 生成コーパスの `temporal_sequences` カテゴリ（train 210 / dev 42 / test_id 42 / test_ood_extra 21）と `long_silence` カテゴリ
  - 重複証拠行（`runtime.duplicate_evidence=true`、`continuity=suppress`期待）
- 分析生データ: `results/temporal_nonverbal_consistency_analysis.json`（`temporal`セクション）、`results/category_breakdown_gold.json`、[`MODEL_COMPARISON.csv`](MODEL_COMPARISON.csv)。

## 1. 時間的整合性のラベル定義

| continuity | 意味 | 期待される既存プリセット例 |
|---|---|---|
| `new` | 新しい話題・出来事への初回反応 | 驚き→`surprise`/`shock_scream`、喜び→`smile_small`/`big_smile` |
| `continue` | 同じ感情・話題の継続 | 共感→`normal2_open`、喜び→`smile_small` |
| `soften` | 感情の弱化・照れ隠し・冗談への緩和 | `jito_tsukkomi`/`smile_small`/`normal2_open` |
| `escalate` | 同一文脈での高まり | `big_smile`/`sparkle_excited` |
| `landing` | 驚き・緊張からの着地（安堵） | `shock_scream`→`sleepy_calm`/`smile_small` |
| `reset` | 話題転換・訂正によるリセット | `normal2_open`/`normal_open`/`question` |
| `afterglow` | 無言・余韻の中での穏やかな保持 | `smile_small`/`sleepy_calm`/`normal2_close` |
| `suppress` | 同一証拠の重複による新規反応抑制 | 前回presetを維持、`speaking=false`/非発話 |

## 2. 既存ルールの仕組み（Method A）

`TemporalExpressionController`は以下を決定論的に処理する:
1. `duplicate_evidence`または`BodyEvidenceGate`（30s TTL/64件）に既出evidence_id → 前回presetを維持し`abstained=true`・新規反応0。
2. `topicChanged` → 反復回数・余韻リセット、lag 120ms/hold 1800ms。
3. 前回`shock_scream`/`surprise`かつOCC `relief` → `sleepy_calm`へsoft landing。
4. 連続3回以上のピークpreset（`big_smile`, `wink_giggle`, `shock_scream`, `angry_shout`）→ `smile_small`/`normal_open`へ反復疲れstep-down。
5. 無言・余韻: `utterance`空・afterglow≥0.18 → `gentle_smile`/`calm_empathy`系で静かな保持、lag 80ms/hold 1500ms。
6. 通常時: 2段階onset lag 90–180ms、hold 1600ms（afterglow≥0.18なら2100ms）。

本研究の独立評価では、既存ルールが生成テンプレートのラベル定義に近いため、`test_id`などでは高スコアになり得る一方、手書きOODでは文言・文脈の変化により失敗が増える（`FAILURE_CASES.json`参照）。また既存Antigravity V2評価では、`ablation_no_temporal`でduplicate error 100%、context fit 80.94%（full 88.44%）と報告されており、時間制御の寄与が確認できる（参照: `reference_snapshot/antigravity_psd/ABLATION_COMPARISON.csv`）。

## 3. 学習モデル（Method C/D）の時間扱い

- **MLP (C)**: `prev_preset` one-hot、`prev_repeat_count`、`topic_changed`、`duplicate_evidence`、`continuity_afterglow`、`turn_index`、`recent_turn_count`をdense特徴に持つ。`consistency`/`continuity`ヘッドで`suppress`等を予測。
- **GRU (D)**: `recent_turns`（最大4件）＋現在発話を時系列入力とし、ターン間の文脈変化をGRUで追う。`duplicate_evidence`等のruntime特徴は最終ターンに連結。
- どちらも`duplicate_evidence=true`の行では入力特徴のみから`suppress`と前回preset維持を学習する。ただし安全上、実行時は**ルールの重複ゲートを優先**する（Method F）。

## 4. 結果（手書きOODの時間サブセット）

`test_ood`内の `temporal_sequences`（10場面: 3ターン系列2本＋単発遷移/重複/反復/topic switch/訂正）と `long_silence`（10場面）。

| method | temporal fit% | temporal ideal% | temporal contra% | temporal continuity% | temporal dupErr% | temporal missed% | long_silence fit% | long_silence ideal% | long_silence missed% | long_silence unnec% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A_rules_existing | 100.0 | 90.0 | 0.0 | 80.0 | 0.0 | 0.0 | 100.0 | 70.0 | 16.67 | 0.0 |
| neutral_only | 10.0 | 0.0 | 0.0 | 30.0 | 100.0 | 100.0 | 100.0 | 0.0 | 83.33 | 0.0 |
| **C_mlp_100kb_weak_all** | 100.0 | 90.0 | 0.0 | 60.0 | 0.0 | 0.0 | 100.0 | **100.0** | **0.0** | 10.0 |
| C_mlp_100kb_teacher_mix | 80.0 | 60.0 | 0.0 | 60.0 | 100.0 | 11.11 | 100.0 | 100.0 | 50.0 | 0.0 |
| **F_hybrid_100kb_weak_all** | 100.0 | 90.0 | 0.0 | 70.0 | 0.0 | 0.0 | 100.0 | 70.0 | 16.67 | 0.0 |
| G_teacher_swallow-8b | 80.0 | 50.0 | 0.0 | 40.0 | 100.0 | 11.11 | 100.0 | 100.0 | 0.0 | 70.0 |
| G_teacher_qwen2.5-7b-instruct | 80.0 | 50.0 | 0.0 | 70.0 | 100.0 | 11.11 | 80.0 | 70.0 | 83.33 | 0.0 |

- **gold temporal_sequences**: A/C/Fはpreset fit 100%・理想90%・破綻0%・重複エラー0%・missed 0%を達成。一方continuity accuracyはA 80%、F 70%、C 60%で、**正しいプリセットを選んでもcontinuityラベル（landing/reset/afterglow/suppress等）の予測は弱い**。C/Fはtarget misid（C 0%、F 10%、A 50%）で優位。
- **gold long_silence**: Cは理想100%・missed 0%だがunnecessary 10%（1件、静寂でspeak/不適切強度）。Fはunnecessary 0%だがmissed 16.7%（GOLD-037/110等の余韻/驚きをsmile_smallへ）。Aも同程度。**静寂の安全と余韻の表現豊かさのトレードオフ**が残る。
- **duplicate行**: A/C/Fはduplicate error 0%、teacher_mix/Gは100%（重複証拠で新規反応またはsuppress/prev維持失敗）。duplicateEvidenceの決定論的ゲートは学習モデルに任せず必須。
- **GRU（D）**: 100KBでfit81.5/continuity84.0/dupErr100%。時系列入力を与えてもweak_all MLPやルールに劣り、teacher_mixのみのため弱教師の影響も受ける。容量増はfit低下（10MB 72.0%）。temporal目的でも現時点で採用根拠なし。
- **生成コーパス temporal_sequences**（test_id 42行）ではC weak_all fit/continuity等が高く、Fはルール上書きのため低下（付録`results/category_breakdown_test_id.json`）。この乖離は、gold（手書き・独立）と弱テンプレートでFのルールfallbackが異なる影響を持つことを示す。

## 5. 失敗事例と改善方針

- **観測された失敗**:
  - teacher_mix/G/GRU: duplicate行でsuppress・前回preset維持・非発話が守られず（duplicate error 100%）。
  - C/F: continuityラベル（landing/reset/afterglow）の予測がA 80%→C 60–70%へ低下。presetは正しくても時間ラベルの意味理解が浅い。
  - F: `afterglow:`/`silent:`ルールfallbackがgoldの余韻・驚き（GOLD-037/110）をsmile_smallへ落とし、missed 16.7%（long_silence）。弱テンプレート分割では逆にfallbackが過剰適用されcontra/unnecessaryを増やす。
  - C: 静寂1件で不要なspeak/unacceptable反応（long_silence unnec 10%）。
  - G Swallow: temporal continuity 40%、dup error100%、long_silence unnecessary70%。Qwen: long_silence missed83.3%、continuity30%。
- **改善方針**:
  1. `duplicateEvidence` / `prevRepeatCount>=3` / `topicChanged` / `afterglow>=0.18` / `silence_ms` は引き続き既存`TemporalExpressionController`＋`BodyEvidenceGate`で決定論的に処理し、学習モデルにはpreset候補生成のみを任せる（F構成）。
  2. Fの`afterglow:`/`silent:`の一律ルール上書きを、`mode`がobserve/face_onlyの場合かつモデルの予測presetがacceptable/安全な場合は尊重するようAntigravity統合時に条件調整する（goldの余韻missedと弱テンプレートの過剰fallbackの両方を解消する余地）。
  3. continuityヘッドは現状補助診断に留め、描画のlag/hold/soft landing判断は既存TemporalExpressionControllerを正とする。将来、連続学習ログ・実機シャドウでcontinuity教師を再設計する。
  4. GRU/教師蒸留は時間・予算対効果が低いため不採用。ルール＋C 100KB/F 100KBを基本とし、次段階で実機ログによる閾値再調整を行う。

## 6. 限界と未実施項目

- 実際の連続会話ログ（長時間の共同鑑賞、音声、画面変化）ではなく、合成シナリオ＋手書きOODの離散ターンでの評価。実時間のフレーム単位・発話中断・ASR遅延は未評価。
- 実機Androidでのlag/holdの体感・60fps描画負荷・`ExpressionPaceGuard`との相互作用は未計測。
- Helium PSDアニメーションのモーション曲線は変更していないため、本研究のlag/holdは既存`PsdTachieDrawable`のスプリング挙動を前提とした入力側の提案である。
