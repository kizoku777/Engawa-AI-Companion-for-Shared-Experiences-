# FINAL_REPORT — Stage A8-GPU（Gemma 3 270M中心・オンデバイス判断知能）

- 日付: 2026-12-23 JST / ブランチ `research/a8-gpu-companion-intelligence`（base `645c6ce5`、**main未統合**、製品コード・PSD・TTS・既定ON変更なし）
- 環境: Antigravity/Gemini/Neon不使用・待機なし。T3 Code + Colab T4 + OSSモデル + ローカルCPU/Android SDKのみ。直接DeepSeek APIは **0 calls / $0**。
- 予算: GPU累積 **30.85 / 80 CU**（A8消費 **0.45 CU**、残 49.15）、Colab残高 **240.22 CU**（予備30以上）、研究トークン9,103,688/1B（A8追加0）、追加CU購入なし、所有Colabセッション停止確認。

## 実際に得られた結果（要約）
- **Gemma 3 270M**はT4で実ロード・推論可能（268.1M params、536MB fp16、tokenizer 33.4MB）。Base/IT zero-shot constrained accuracy 0.410/0.4425（IID/OOD 400 samples）、2-shot IID 0.52/OOD 0.35、frozen linear probe 0.415、free生成rawはformat有効0%。**現状のままでは本番会話判断には弱い**。
- **再学習**: 初回LoRA/full-FTはfp16大語彙logsumexpのNaNで失敗→回答位置gather+float32 CEへ修正し再学習成功。LoRA10k（170 steps/680 examples/75s）で IID 47.0%/OOD 48.5%、free生成format **100%**・accuracy 45.0%（zero-shotの0%から改善）。ただし絶対精度は低く、100k全データ・追加epochの再学習が必要。
- **比較**: Qwen3.5-0.8BはApache-2.0で実ロードでき、free生成valid 95%/acc 47.5%だがconstrainedは34.5%（IID 31.0%/OOD 38.0%）、約3倍サイズ。日本語DeBERTa-v2-tiny-ja multi-task encoder（7.70M、CC-BY-SA-4.0）はOOD **51.4%**（IID 55.8%、時間上限0.9epoch）、数値特徴MLP h64 OOD **57.5%**、Gemma IT zero-shot OOD 44.0%。**現状の最良小型タスクモデルはMLP h64（数値特徴）、生テキスト判断はDeBERTa encoder（追加学習余地）、Gemmaは補助/要追加学習**。
- **Banter Reward**: 6,000合成選好ペア（難負例9種）でcross-encoder学習、IID 99.8%/hard-OOD 99.6%、heuristic 92.0%を上回った。ただし合成データの表層的手がかりで高精度になっている可能性が高く、実会話の面白さ・皮肉理解の証拠ではなく、人間面白さ評価は未実施。
- **画面接地**: 多タスクencoderはT08でmatched 100%・**decoy false hit 100%（全否定不能）**。balanced専用再学習でdecoy FPR 60.6%へ改善したがoverall 44.5%・matched 49.1%でkeyword baseline 69.0%に負け、**未解決**。既存36.1%とは別プロトコル。ルール+encoderハイブリッドと実OCR/HUD検証が必要。
- **API policy simulation**: encoder予測ゲート＋98%明示質問カバレッジ条件で選択ポリシー call削減 **0.0%** / token削減 **21.5%**（カバレッジ 100.0%）。実API応答品質・実課金・実遅延は未検証。
- **常駐シミュレーション**: event/1s/3s/5s/10s/dynamicを比較し、イベント駆動＋低信頼時のみ短周期が有効。階層はL0ルール→L1 MLP/L2 encoder→必要時L4 DeepSeek APIを推奨、Gemma L3常駐は未確定。
- **量子化**: Gemma bnb int8/int4（結果は `QUANTIZATION_REPORT.md`、実測可否含む）、encoder CPU dynamic int8 30840981→26855507 bytes・accuracy 51.7%→51.7%、MLP int8概算 10736 bytes・accuracy 61.7%→61.6%。
- **Android**: 純Java MLP runtime host JVMで1000/1000一致・全20ヘッドP50 0.0088ms（実機ではない）。Android SDK/AVDは確認したが、**APKビルド・エミュレータ/実機計測は未実施（UNVERIFIED）**。ベンチマークスクリプト/インターフェース/モデル容量を保存。
- **データ**: 自作合成20タスク、Pilot2k→Stage4 300kのマニフェスト・ハッシュ保存、OOD未見ジャンル/テンプレート、ID/ラベルリーク0。DeepSeek出力・A6データは学習不使用。ライセンス監査 `DATA_LICENSE_AUDIT.md`（Gemma gated→unslothミラー、Qwen Apache-2.0、DeBERTa CC-BY-SA-4.0）。

## 未検証（UNVERIFIED）・保留
- Android実機/エミュレータでの実モデル推論・ロード時間・P50/P95/P99・RAM・発熱・電池・30/60分常駐・ゲームFPS
- 量子化Gemma/EncoderのAndroid実行
- 人間ブレンド評価/独立評価（面白さ・自然さ）
- 直接DeepSeek API（TTFT/full/usage/cache/請求）は別承認まで0/$0
- 実会話/長時間コーパスと実ラベル（OpenCode Go/DeepSeek学習条件・A6権利確認後）
- Gemma公式gatedモデルとの重みハッシュ一致・再配布条件
- 100k全エポックのLoRA/full-FT、Qwen/ encoder追加学習の収束

## 再現・保存
- `scripts/`（a8_data.py, build_dataset_a8.py, a8_gpu_part1a.py, a8_gpu_part1b2_train.py, a8_gpu_part1c_qwen.py, a8_gpu_part2.py, a8_gpu_part3_quant.py, a8_local_analysis.py, export_android_mlp_a8.py, a8_reconcile_ledgers.py, build_a8_reports.py, tests）
- `results/`（part1a/1b/1c/2/3 metrics, encoder_predictions, models: MLP/DeBERTa encoder/reward/LoRAアダプタ/probe weights、a8_local_analysis.json）、`TRAINING_CURVES/`、`FAILURE_CASES.json`、`MODEL_COMPARISON.csv`
- `android/`（A8MlpRuntime, A8OnDeviceEngine, weights/）、`DATASET_MANIFEST.json`、`DATA_LICENSE_AUDIT.md`、`GPU_RESOURCE_LEDGER.json`、`EXPERIMENT_REGISTRY.json`、`LIVE_STATUS.json`

## 次の優先（自律継続）
1. 100k全データ・複数epochでLoRA/full-FT再学習（loss修正済み）とタスク重み/制限デコード、Qwen/encoderも同条件比較。
2. Android SDKでresearch APKをビルドし、エミュレータ→Motorola edge 40実機でMLP/encoder/Gemma量子化の速度・RAM・発熱・電池・FPS・30/60分常駐を計測。
3. 実OCR/HUD/イベント・時間経過・履歴を含むscreen grounding hard decoy再評価とrewardモデルのhuman blind検証。
4. 直接API（別承認後）と実会話ラベルでの再検証、Gemma/Qwenライセンス条件と公式重み一致確認。
5. API policy/常駐階層を実測CPU/Androidレイテンシで更新し、L0-L4の採用閾値を決定。
