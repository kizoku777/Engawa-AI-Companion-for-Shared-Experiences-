# 重要度認識・未知音棄権・音声視覚融合レポート（AUDIO_VISUAL_FUSION_REPORT）— Stage 11 Phase 5

- 実行: `gpu/s11_phase5.py`（Colab L4, 2026-12-20）。結果: `results/phase5_results.json`。
- 目的: 音響イベントを**安全な重要度**へ写像し、不確実時は abstain し、画面・字幕コンテキストとの融合で誤反応を抑える。**音響のみから人物の内心・感情を断定しない**（本Phase 5では感情推定モデルを一切使用せず、SenseVoiceの感情タグも使わない）。
- 重要度の定義（観測可能な音響クラスのみ）:
  - `urgent`（危険・警告・救助）: `alarm_warning`（siren/car_horn/clock_alarm）, `danger_impact`（glass_breaking/fireworks/chainsaw/hand_saw）, `crying_baby`, `screaming`
  - `positive`（社会的肯定）: `laughter`, `applause_cheering`
  - `important` = urgent + positive（6グループ）
  - その他: `speech`, `music`, `animal`, `nature_weather`, `human_activity`, `vehicle_machine`, `footsteps`, `other`（unknown/background）
- **勝利/敗北音（win/lose jingle）**: ESC-50/FSD50Kの実クラスに存在しないため**未検証**。合成トーンでの写像ユニット確認は可能だが、実音での認識性能は本評価に含めない（FAILURE_CASES参照）。

## 1. クリーンESC-50（test 800クリップ）での重要度・校正・未知音

| モデル | taxonomy top1 (10 active) | taxonomy macro-F1 | taxonomy ECE(top1) | important AUROC | urgent AUROC | important binary P/R/F1 (@0.5) | unknown AUROC (max conf) | 90%被覆でのunknown棄却率 |
|---|---:|---:|---:|---:|---:|---|---:|---:|
| **CLAP teacher** | **.9775** | **.9671** | **.0303** | **.9951** | **.9968** | .200 / 1.000 / .333* | **.8230** | **.560** |
| **AST teacher** | .9363 | .8874 | .0557 | .9929 | .9938 | .200 / 1.000 / .333* | .8126 | .453 |
| YAMNet + linear probe | .9050 | .8636 | .2840 | .9821 | .9823 | **.874 / .869 / .872** | .6850 | .303 |
| PANNs + linear probe | .8888 | .8437 | .2405 | .9447 | .9466 | .730 / .725 / .727 | .6346 | .212 |
| Stage 9 student | .7887 | .6910 | .0547 | .9316 | .9454 | .611 / .875 / .720 | .6412 | .138 |

\* AST/CLAPの線形プローブ出力は確率が高く飽和（複数クラスが同時に高確率）で、`1-Π(1-p_c)` を0.5で閾値化すると全クリップ陽性になる。**閾値0.5のbinary F1は不適切**なので、AST/CLAPはAUROC・ECE・taxonomy top1で評価する（確率校正はクラス別温度スケーリング等が必要）。

- クリーン音響からの**重要度分類・未知音検出**は大規模教師（CLAP/AST）が強い（unknown AUROC .81–.82、taxonomy top1 .94–.98、ECE .03–.06）。特にCLAPはゼロショットでも clean ESC-50 50クラス top1 **.8912**（リニアプローブ .9463）を達成。
- 一方、**90%被覆での未知音棄却率**は最大でも CLAP .560 / AST .453 に留まる（FSD50K evalの未知音600クリップのうち約44–54%は既知クラスとして受理される）。**音響のみの未知音棄却はまだ不十分**で、abstain閾値は用途別に保守的に設定する必要がある（例: 被覆を下げて棄却率を上げる）。

## 2. イベント単位の重要度（test stressスイート、GT: important 167 / urgent 152 / positive 15）

Phase 4の各モデル最終decoder設定で評価。数値は Precision / Recall / F1 / FA per min（その群のクラス予測のみを対象）。

| モデル | important P/R/F1 (FA/min) | urgent P/R/F1 (FA/min) | positive P/R/F1 (FA/min) |
|---|---|---|---|
| **CLAP** | **.327 / .773 / .459** (3.07) | **.376 / .790 / .510** (2.30) | .118 / .600 / .198 (0.77) |
| **student9** | .481 / .371 / .419 (0.75) | .500 / .382 / .433 (0.65) | **.308 / .267 / .286** (0.10) |
| AST | .167 / .856 / .280 (8.23) | .189 / .862 / .310 (6.49) | .074 / .800 / .135 (1.74) |
| YAMNet+probe | .171 / .647 / .270 (5.91) | .187 / .651 / .291 (4.82) | .087 / .600 / .153 (1.09) |
| PANNs+probe | .047 / .707 / .087 (27.55) | .052 / .691 / .096 (21.90) | .026 / .867 / .050 (5.65) |

- 重要イベント検出は **CLAP（高再現率・中精度）と student9（高精度・低再現率）の補完関係**。positive（笑い・拍手）はGT 15件と少なく、P/Rとも低い（未解決）。
- 重要度の閾値は「危険/警告」と「社会音」で非対称に設計すべき: urgentは見逃しコストが高いので低閾値＋abstain、positiveは高閾値で誤発火を抑える。

## 3. 音声×視覚・字幕の融合シミュレーション（合成シナリオ）

- **重要な注記**: 視覚・字幕キューは**スクリプトで合成したシナリオラベル**であり、実映像フレーム・実OCR出力ではない。Stage 10は作業中のため結果を待たず、Stage 9統合結果（読み取り専用）を参考引用するに留めた。
- シナリオ: test stress 550クリップ（GT important: urgent/positive/nonimportant_event/none）。GT重要音イベントがあるシナリオでは p=0.6 で画面キュー（`WARNING`/`BOSS HP LOW`/`DANGER!`/`GAME OVER` または `VICTORY`/`CLEAR!`/`YOU WIN`/`LEVEL UP!`）を提示、うち15%は極性を逆にする誤表示。非重要シナリオでは p=0.12 で中立キュー（`PLAYING`等）、p=0.04 で偽の勝利/警告キュー。視覚のみポリシーはキーワード一致で判定。
- 融合ポリシー: 音声と視覚が同じ極性→採用。両方none→none。**衝突（片方だけ重要）→原則 abstain**、ただし音声側の重要クラス最大確率が high_conf 以上なら音声を採用（high_confはval 478シナリオで [0.5..0.9] から選択→0.5が最良）。視覚のみ重要で音声noneの衝突は abstain。
- 結果（test 550シナリオ）:

| モデル | ポリシー | Precision | Recall | F1 | 陽性予測 | abstain数 | critical errors* |
|---|---|---:|---:|---:|---:|---:|---:|
| — | 視覚のみ（合成キュー） | .949 | .204 | .336 | 97 | 0 | 52 |
| student9 | 音声のみ | .928 | .229 | .367 | 111 | 0 | 78 |
| student9 | **融合（衝突abstain）** | .928 | .229 | .367 | 111 | **58 (10.5%)** | 78 |
| yamnet | 音声のみ | .868 | .480 | .618 | 249 | 0 | 58 |
| yamnet | **融合（衝突abstain）** | .868 | .480 | .618 | 249 | **24 (4.4%)** | 58 |

\* critical errors = 誤陽性（重要でないのに陽性） + urgent GTの見逃し（陽性/abstainでない）。

- 融合の衝突シナリオ数: student9 **130件**（うち **44.6% をabstain**）、yamnet **200件**（**12.0% をabstain**）。この合成条件では視覚キューが音声の recall を伸ばすことはなく（衝突時abstain・一致時のみ採用のため）、**ハード判定は音声のみと同一、衝突時の棄権が増える**（student9で10.5%、yamnetで4.4%）。すなわち本融合は「精度を上げる」よりも「矛盾時に反応を止める安全装置」として機能する。
- 視覚のみは精度 .949 と高いが再現率 .204 と低く、単独では重要イベントの8割を取りこぼす。**音声のみも urgent見逃しが残る**（student9 critical errors 78/550）。実映像・実字幕との融合改善は未検証。
- Stage 9統合（実映画3本、15/30/60分・注入イベント）では音響の重要イベント保持率が .090（visual .986 / OCR .958）、音響Recall 0/.167/.125、音響window FA ~23/minであり、**音響イベント検出が統合の最大ボトルネック**だった（`inputs/prior/` 参照）。Stage 11のPhase 4改善（F1 .658, FA 2.2/min）でも統合目標には未達であり、実装時は音響単独での重要反応を制限し、視覚/OCR一致や高確信時のみ身体反応へ接続すべき。

## 4. 音響欠落時の縮退（ゲート契約テスト）

- Stage 8 `Stage8GateSignals` 互換の契約: `audio_available < 0.5 → 音響寄与を0`、`clamp01`、`combined = 0.5*visual + 0.5*audio_effective`。
- Python実装（`phase5_results.json` の `gate_contract`）: 6ケースすべてで `audio_off == 0.0` かつ `visual_unchanged_when_audio_missing == True` → **passed**。
- Java実装（`scripts/java/AcousticEventStateMachine.java` の `applyAudioGate` / `combineWithVisual`）: `--gate-test` 8ケースで同じ契約を検証（`tests/test_state_machine_parity.py` 内、JAVA_PARITY_OK 2/2）。
- 融合シミュレーションでも `audio_available=false` のとき `fused == visual_only`、音響由来トリガー0を確認（`audio_missing_fused_equals_visual_only=True`, `audio_missing_audio_triggered_events=0`）。
- ただしこれは**契約・ロジックの検証**であり、実機で音声キャプチャが落ちた際のAndroid側の動作は未検証。

## 5. 限界
1. 視覚・字幕キューは合成スクリプトであり、実映像・実OCR・実UI・DRM制約を反映しない。
2. 重要度ラベルは研究者が定義した音響分類からの写像であり、ユーザー主観の重要度や文脈（例: ホラー映画の悲鳴 vs 笑い声）は未検証。
3. win/lose jingle は実データ不在で未検証。笑い・拍手もGTが少なく（15件）評価が不安定。
4. 未知音棄却（90%被覆で最大56%棄却）は不十分。実運用では「未知音は反応しない」を保証できない。
5. Android実機での音響・視覚同時動作、音声欠落時の実挙動、バッテリー・サーマル制約は未検証。
