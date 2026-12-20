# 既存研究の再確認・再利用・重複研究防止（Stage 3〜9 / 人格研究2ブランチ / Astra監査 / Phase 14）

本フェーズは `research/stage12-japanese-humor` を `integration/phase14-unified-companion` (`9b9745e`) から独立に作成し、以下の参照ブランチを **別ディレクトリへ個別に抽出**して読んだ（単純マージは禁止・未実施）。

| 参照 | コミット | 抽出先（別ディレクトリ） | 主な確認対象 |
| --- | --- | --- | --- |
| `research/personality-shared-memory-lab` | `83cbfe0` | `%TEMP%\opencode\stage12-refs\psm-lab\` | `psmlab/humor.py`（Astra監査対象の実装）、`inside_joke`、`simulation`、personality |
| `research/personality-shared-memory-gpu-lab` | `fa72c5b` | `%TEMP%\opencode\stage12-refs\psm-gpu-lab\` | `engawa_psm/humor.py`, `tiny_models.py`, `teacher_pilot`, `RESULTS`（CPU版）、`CU_USAGE.md` |
| `research/astra-phase15-independent-review` | `96346db` | `%TEMP%\opencode\stage12-refs\astra-review\` | 304条件（HUMOR 96 / MEMORY 96 / REFLECTION 64 / PERSONALITY 48）、`INDEPENDENT_AUDIT.md`, `HUMOR_QUALITY_REVIEW.md`, `NEXT_GPU_EXPERIMENT_PLAN.md` |
| `research/active-perception-stage8` | `7b54684` | `%TEMP%\opencode\stage12-refs\stage8\` | 視覚/音響教師比較、TCN蒸留失敗、量子化、ABLATION、T4実績 |
| `research/stage9-integrated-perception` | `5f157e6` | `%TEMP%\opencode\stage12-refs\stage9\` | DINOv2部分蒸留失敗、CLIP/SigLIP/DINOv2/VideoMAE変化教師、Qwen3-VL教師、量子化、統合評価 |
| `fix/phase14-privacy-persistence` | `a30a2b8` | `%TEMP%\opencode\stage12-refs\privacy-fix\` | 削除・プライバシー契約（参照のみ） |
| `integration/phase14-unified-companion` | `9b9745e` | 本ブランチ基点 | `SpontaneousSpeechGate`, `HybridSpontaneousSpeechPolicy`, `OccAppraisal`, `EmbodiedReactionScheduler`, `DeepSeekContextBridge` 等 |
| Phase 2 アニメーション研究 | `feature/character-animation-engine-v2` (`a4b3334`, `90c312c`) | 別セッション成果（参照のみ） | 53動作ID・10非言語ルーティン（`CHARACTER_MOTION_CATALOG.md`） |
| Stage 3〜7（real-world-cognition-lab, perception-lab） | 参照ブランチ内 | `%TEMP%\opencode\stage12-refs\stage8` 経由で確認 | Stage4 蒸留線形、Stage5 source-group CV、Stage6 CLAP→CRNN蒸留、Stage7 ReID/音響/ゲーム蒸留、量子化、ABLATION |

## 1. 既存の蒸留・教師比較・量子化・アブレーション一覧（重複確認）

| 分野 | 実施済みの内容 | 結果・教訓 | 本Stage 12での扱い |
| --- | --- | --- | --- |
| Stage 4（実世界認知） | 教師ラベルからの線形蒸留（reaction/remember）、INT8、Whisper-small/AST/CLAP 教師比較 | 線形蒸留で .722/.762（INT8 .721/.759）。独立ソースでは改善せず。実データ評価の区分を厳格化 | **A** 評価区分・教師比較の作法を再利用。同じタスクは再実験しない |
| Stage 5 | 教師v2ラベル500件の source-group CV 再評価 | 最良 .4728 で目標 .70 未達。p>n 仮説は否定 | **C** 同条件の再学習は不要 |
| Stage 6 | CLAP→軽量CRNN蒸留（8,258 params）、HGB画面変化、ゲームCNN、追跡 | クラス不均衡で精度改善とイベント精度低下が併存。蒸留は教師と同一特徴で循環しやすい | **B** 蒸留の評価設計（独立評価・安全ガード分離）だけ参考。知覚モデルは本フェーズ対象外 |
| Stage 7 | ReID学習、YOLO追跡、音響マルチタスクCRNN、ゲーム/画面変化、T4セッション | 実ゲーム・新映画で汎化限界。モデルサイズと実機制約を記録 | 再利用なし（対象外） |
| Stage 8 | 視覚: 200特徴HGB8 vs CNN vs MLP/TCN/GRU/Transformer、蒸留v1/v2。音響: Conformer、ASR、量子化。ゲームHUD CNN | **TCN蒸留v1 recall .1028 / v2 .5972 は S8-CNN .9889 に大敗**。MLP/GRU/Transformerも低性能。量子化は一部モデルで崩壊（audio, MobileNet） | **C** TCN蒸留・小型時系列蒸留・同条件のモデル比較は再実験不要 |
| Stage 9 | 視覚教師 CLIP/SigLIP/DINOv2/VideoMAE の変化検出、Qwen3-VL-4B/2B/Qwen2.5-VL-3B、S9-CNN + DINOv2部分蒸留、hard-negative、S9-CNN INT8/FP16、音響AST/CLAP蒸留、ゲート独立合成評価 | **DINOv2軟蒸留は precision/良性trigger悪化で不採用**。**CLIP/SigLIP/DINOv2/VideoMAE変化量教師は AUROC .17–.41 で不適**。Qwen3-VL-4Bは検出・棄却に有効だが型分類弱い。Qwen2.5-VL-3BはOOM。S9-CNN直接学習が最良。ゲートは DISTILLED acc .8356 / unsafe SPEAK 0 だが Phase13特徴欠損で統合時全抑制 | **A/C** 教師抽出・量子化・独立評価・安全ガードの教訓を再利用。視覚/音響の再蒸留は **C**（不要） |
| Personality Lab (`83cbfe0`) | 合成72シナリオ・テンプレート候補・代理ルーブリック、HumourEngine、内輪ネタ状態機械、OCC、personality/reflection、56テスト | 合成のみで人間評価0。**Astra監査で外部候補が拒否済み話題を迂回（拒否文脈29/32で誤提案）**、`over_sycophancy_events` 未更新 | **A** HumorEngineをベースラインとしてそのまま再利用（`baselines/psmlab_83cbfe0/`）。**B** 外部候補を含む統一拒否・削除クロージャ・内輪ネタ成長を再研究 |
| Personality GPU Lab (`fa72c5b`) | CPU Qwen3-0.6B/1.7B 15プロンプト pilot、4つの線形小型モデル（4,268B）とTSV/Java parity、特徴量設計、内輪ネタ8方針、ABLATION | A100割当拒否で大規模教師比較・1,000件生成は未実施。量子化は memory_reranker で誤差大。線形モデルは合成 proxy ラベル | **A** 小型モデルの TSV/Java parity 形式、特徴量・評価コードを再利用。**B** 日本語ユーモア教師比較・1,000件pilot・蒸留は「未実施の具体的不足」なので実施 |
| Astra 独立監査 (`96346db`) | 304公開プローブを freeze（`a08bdbf`）、Astra評価、`humor.csv`、`HUMOR_QUALITY_REVIEW.md` | 拒否文脈29/32提案、外部候補の拒否迂回、順序入替58/58反転、直後再提案58/58、面白さ人間評価0 | **A** 公開96 humor + 304マニフェストを読み取り専用で再利用。**B** 欠陥の修正と独立評価 |
| Phase 14 | `SpontaneousSpeechGate`（627 param MLP + guard）、`HybridSpontaneousSpeechPolicy`、`OccAppraisal`、`EmbodiedReactionScheduler`、`DeepSeekContextBridge`、`SpontaneousEmbodiedBridge` | 発話可否・身体反応・OCC・LLM経路の役割分担が実装済み。ユーモア判断は未接続 | **A** API・特徴量・プロンプトキャッシュ・PII redaction・コスト表を再利用。本フェーズは製品未変更で Android 仕様のみ |
| Phase 2 アニメーション研究 | 27表情・54動作定義・53動作ID・10非言語ルーティン | 非言語ユーモアの受け皿が既にある | **A** 53動作ID + 10ルーティンをそのまま参照（マージせず） |

## 2. A / B / C 分類

### A：既存成果をそのまま再利用できる
1. **Astra 公開304条件**（HUMOR 96 / MEMORY 96 / REFLECTION 64 / PERSONALITY 48）と `FROZEN.txt` の SHA256。本フェーズでは HUMOR 96 を直接評価し、304 はマニフェスト検証のみ（読み取り専用、変更しない）。
2. **`psmlab_83cbfe0` HumorEngine**（外部候補の拒否迂回を再現するベースライン）。`baselines/psmlab_83cbfe0/` に無改変で複製。
3. **小型モデルの TSV + 純Java parity 方式**（Personality GPU Lab の `TinyLinearModel.java` の考え方）。`android/TinyHumorModel.java` に拡張。
4. **Phase 14 の Java クラス群とコスト表**（`SpontaneousSpeechGate`、`HybridSpontaneousSpeechPolicy`、`DeepSeekContextBridge`、`api_cost_report.json` の価格表）。実装・変更せず仕様参照。
5. **Phase 2 の53動作ID・10ルーティン**。非言語ユーモアの出力先として再利用。
6. **安全・独立評価の原則**（教師出力を正解にしない、Astra 304 を回帰専用、human evaluation 未実施なら面白さを主張しない、ライセンス分離）。

### B：評価対象・学習データ・目的の変更により再研究する価値がある
1. **日本語文脈ユーモアの教師モデル比較**（Qwen3-1.7B/4B/8B/14B/32B + 非Qwen日本語モデル）。既存 GPU Lab は CPU 15プロンプトのみ、A100 未割当で本格比較なし。新規に 60 プロンプト比較セットと 1,200 件 pilot を用意した。
2. **日本語ユーモア判断の小型モデル蒸留**。既存は合成テンプレート proxy 72 シナリオのみ。今回は教師パイロット（1,200件）と凍結評価360件で、固定ルール・決定木・線形・MLP・ルール+MLPを比較し、安全性は決定論ゲートで担保する。
3. **外部候補を含む統一拒否・削除クロージャ**。Astra が指摘した二経路の穴を、内部・ルール・外部・LLM候補すべてに適用する単一ポリシーで修正。
4. **内輪ネタ成長の365日シミュレーション**（topic cooldown / 使用回数・鮮度 / 根拠リンク / 明示FB / 不確実性 / 変奏 / 派生要約削除）。既存は合成876イベント・12ペルソナの簡易版で、外部候補バイパスと派生要約クロージャは未検証。
5. **非言語ユーモアのタイミング・身体選択**。既存 Phase 2 は演出デモ中心で、ユーモア判断からの身体選択・無言優先の評価は未実施。
6. **DeepSeek 向け構造化コンテキストと API コスト**。通常の自発発話時に同時生成する方式と追加呼出方式を、既存の価格表で比較。

### C：既に効果が否定されており再実験不要
1. **Stage 9: DINOv2-small 陰性フレーム軟蒸留**（S8互換 precision .9412→.9057、良性 trigger 悪化）。
2. **Stage 9: CLIP/SigLIP/DINOv2/VideoMAE の変化量教師**（重要 vs 良性 AUROC .1717〜.4093、良性 trigger .87〜1.0）。
3. **Stage 8: 蒸留 TCN v1/v2**（recall .1028 / .5972 vs S8-CNN .9889）。同条件の小型時系列蒸留の再学習はしない。
4. **Stage 5: source-group CV での教師v2 p>n 再評価**（最良 .4728 で目標未達）。
5. **Stage 8/9: 量子化を無条件に全モデルへ適用**（音響・MobileNet で崩壊）。**モデルごとに実測**し、崩壊する形式は採用しない。
6. **Personality GPU Lab: 大型埋め込み model2vec 128M (512MB) の Android 同梱**（LoCoMo で lexical を超えず、サイズ超過）。再検討しない。
7. **同一教師による似た文章の大量再生成**（Astra の批判）。本フェーズは教師比較とパイロットに限定し、同一教師の無制限増殖をしない。

## 3. 本フェーズで新規に実施する最小限の実験
- 新規凍結評価セット: 360件（20カテゴリ × 18、train 1,200件と構造単位分離）。
- 教師比較: 6モデル（Qwen3 5サイズ + Sarashina 3B） × 60共通プロンプト（別途 `TEACHER_COMPARISON.csv`）。
- 教師パイロット生成: 1,200件（予算3 CU以内の範囲で実施、未完了なら正直に記録）。+ 120件の7バリアント比較データ。
- 小型モデル: decision tree / logistic regression / MLP（隠れ12）/ rule+MLP を train 1,200 で学習、frozen eval 360 で独立評価。モデルサイズは全て <100KB。
- 内輪ネタ: 365日 × 12 seed × 20 policies（本体 + アブレーション）。
- 非言語: 360件中87件の silent シナリオで4方式比較。
- これ以外の知覚・音響・視覚モデル・既存研究の再学習は行わない。
