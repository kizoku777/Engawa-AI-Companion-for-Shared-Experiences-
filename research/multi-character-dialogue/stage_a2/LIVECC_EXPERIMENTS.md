# LIVECC_EXPERIMENTS — LiveCC / VideoLLM-online 監査とストリーミング実況設計

- 実施日: 2026-12-22 JST
- 状態: `handoff_required`。上流コード・設計は監査したが、重みによる実況実行は行っていない（虚偽の実行報告を避けるため明記）。

## 1. ライセンス・実行可否
| 対象 | 確認結果 | 実行判断 |
|---|---|---|
| `showlab/livecc` (commit `fdaa91e088`) | GitHub API license=None、リポジトリに LICENSE ファイルなし。README にコードライセンス記載なし。 | **コード未実行・未コピー**（ライセンス不明のため不採用）。 |
| `chenjoya/LiveCC-7B-Instruct` | HF cardData license=apache-2.0、gated=False。 | 重みは実行せず。コード側ライセンスが明確になれば再検討可。 |
| `showlab/VideoLLM-online` (commit `3da6322172`) | Apache-2.0（コード）。 | コード監査のみ。 |
| `chenjoya/videollm-online-8b-v1plus` | gated: auto、license=MIT 表記、ベースは Meta Llama-3-8B-Instruct（Llama コミュニティライセンス・ゲート）。 | 重み未ダウンロード・未実行。ゲート承認と Llama ライセンス確認が必要。 |

## 2. 上流から確認した設計（参考にした点）
- **LiveCC** (`inference.md`): fps=2、initial 6 frames / streaming 2 frames、`livecc-utils` の `prepare_multiturn_multimodal_inputs_for_generation`、`get_smart_resized_clip`、streaming EOS、`liger_kernel` 適用。ストリーミング動画を一定間隔で追加し、LLM の past_key_values を再利用して逐次コメントを生成する設計。
- **VideoLLM-online** (`README.md` / `demo/` / `models/`): オンライン映像ストリームで発話を proactive に更新、streaming EOS loss、動画エンコード・LLM 転送・生成の非同期並列化、2FPS/384px/sigLIP 表現。学習には Ego4D 由来の合成ストリーミング対話を使用（Ego4D のライセンス・利用規約は別途確認要）。
- これらから本研究の A2-5 設計へ取り入れた考え方: (1) 画面変化の重要度に応じて発話を出す/出さない、(2) 先読みと割り込み時の破棄・再計画、(3) 未来の画面情報を学生に入れない、(4) 実時間・加速シミュレーション・固定リプレイを区別する。

## 3. 代替として実際に実行した A2-5 環境
- **自作レンダリングゲーム** `stage_a2/scripts/game_env.py`: 6ジャンル（action/strategy/exploration/puzzle/narrative/unpredictable）、960×540、PILで画面・HUD・イベントを生成。OSSゲーム映像・既存作品は不使用。
- **Engawa近似の画面知覚**: 画素差分・ヒストグラム変化・HUD（等幅ASCII）の画素テンプレートOCR。レンダリング画像に対してOCR文字正答率1.00を確認（同フォント・人工画面に限定。実画面・既存Engawa ML Kit経路の性能ではない）。
- **実況生成**: Qwen3-8B (Apache-2.0) 4bit による二人掛け合い。5方式（sequential / fixed_batch / screen_aware_batch / lookahead_stream / lookahead + distilled replan）を、理想イベント条件とレンダリング画面OCR条件で比較。
- **動画**: `game_env.write_episode_video()` で自作ゲーム画面＋吹き出し（話者・emotion・テキスト）をレンダリング。TTS は追加しない。
- 詳細・数値: `MULTI_CHARACTER_COMMENTARY_REPORT.md`, `LATENCY_AND_API_OPTIMIZATION_REPORT.md`, `stage_a2/results/commentary_*`.

## 4. 未実施（Neon引継ぎ）
- LiveCC / VideoLLM-online の実モデル推論、実動画（10分以上）での比較。
- 上流 `livecc-utils` の実行、`liger_kernel`/flash-attn 環境構築。
- Qwen3-VL-2B（ローカルキャッシュ済み、Apache-2.0）による実画面説明の本格評価。※既存 Engawa perception 研究で Qwen3-VL-2B/4B はゲーム重要度・未知画面で既存 OCR/ルールに劣位と報告済み（`research/perception-lab`）。再利用時は再比較を避け、差分のみ検証する。
- 重い映像モデルを端末へ搭載せず、既存 Engawa 認知モデルまたは軽量学生へ知識移す設計の実機検証。
