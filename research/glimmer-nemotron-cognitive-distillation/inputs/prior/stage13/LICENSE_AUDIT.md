# Stage 13 ライセンス監査（LICENSE_AUDIT）

- 監査日: 2026-12-20。研究記録であり法的意見ではない。
- 有料 API 呼び出し: **0 回**。
- 生動画・生画像はリポジトリにコミットしていない（`inputs/prior/` の凍結データと、派生特徴・小モデル・fixture のみ）。

## 1. 本 Stage で実行・保存したモデル／データ

| 対象 | 用途 | ライセンス（2026-12-20 確認） | 出典・確認方法 | リポジトリ保存物 |
|---|---|---|---|---|
| `Qwen/Qwen3-VL-4B-Instruct`（4.44B） | ゲーム held-out 145 窓の VLM 教師（T4 fp16、簡潔プロンプト、2026-12-20 20:27–20:34 JST 実行） | **apache-2.0** | HF API `cardData.license` | 予測 JSONL `results/teacher_pred_Qwen3-VL-4B.jsonl`（出力のみ。重みは保存せず） |
| `Qwen/Qwen3-VL-2B-Instruct`（2.13B） | ゲーム 377 窓の VLM 教師（T4 fp16、簡潔プロンプト、2026-12-20 20:13–20:26 JST 実行） | **apache-2.0** | HF API `cardData.license` | 予測 JSONL `results/teacher_pred_Qwen3-VL-2B.jsonl`（出力のみ。重みは保存せず） |
| `facebook/dinov2-small`（22.1M） | ゲーム 4 フレームの埋め込み変化教師（CPU 実行） | **apache-2.0** | HF API `cardData.license` | 埋め込み特徴 `results/game_dino_features.npz`（派生特徴）・評価 JSON |
| `intfloat/multilingual-e5-small` | （social-web 側で使用。Stage 13 では未使用） | MIT | HF API | — |
| Stage 10 S8-CNN / S9-CNN / GameUI-Net 重み | 4 フレーム上の比較ベースライン | プロジェクト内研究成果（Stage 9/10 由来の自前学習重み） | 元 worktree との SHA256 一致確認 | `inputs/prior/stage10/weights/*.pt`（331KB/1.96MB/1.97MB） |
| `simulator.py`（Stage 10） | synthetic_onset 窓の生成元コード（参照） | プロジェクト内 | 元 worktree と SHA256 一致 | `inputs/prior/stage10/scripts/simulator.py` |
| `game_windows_v13.npz`（377 窓×4 JPEG） | 凍結 fixture | 下記 §2 の動画ライセンスに従う（派生フレーム） | `fixtures/game_windows_v13_manifest.json` に元動画・SHA を記録 | `fixtures/` に保存（42.2MB） |
| `inputs/prior/`（Stage 10/10.5/11/12 の文書・データ・コード・Stage12 小型モデル） | 再利用 | 各 Stage のライセンスに従う（Stage 12 小型モデルはプロジェクト内、Qwen/Sarashina はコード/MIT） | `PRIOR_REFERENCE_MANIFEST.json`・元 Stage の LICENSE_AUDIT | `inputs/prior/`（113 ファイル） |
| 教師プロンプト用 eval 360 (`data/humor_teacher_prompts_eval.jsonl`) | Stage 12 凍結 eval シナリオから生成した**入力のみ**のプロンプト | プロジェクト内（Stage 12 作成） | FREEZE.json SHA256 一致 | `data/` に保存（832KB） |

## 2. データ（ゲーム動画・注釈）のライセンス

`inputs/prior/stage10/LICENSE_AUDIT.md` および Stage 10.5 の記録に従う（原動画はコミットせず、一時キャッシュのみ）。
- 再利用 13 動画（Stage 8/9 記録）: SuperTux (GPL), Hedgewars (GPLv2), Minetest/Luanti (映像 CC BY-SA 4.0), 0 A.D. (CC BY-SA 3.0/4.0),
  SuperTuxKart (CC BY-SA 4.0), Xonotic (GPLv3), OpenArena (GPLv3), Tux Racer (GPL), Red Eclipse (CC BY 3.0), Gigalomania (GPLv2), Anarch (Public domain)。
- 新規 3 動画（Stage 10 で Wikimedia Commons の `extmetadata` を確認）: Bob's game puzzle (CC BY-SA 4.0), Piano Tiles 12 (CC BY-SA 4.0),
  Junk Runner 64 (MIT)。
- 合成クリップ: 自前 `simulator.py` で生成。フォントは Noto Sans CJK JP（SIL OFL 1.1）をレンダリングに使用（フォントファイル自体は未コミット）。
- 注意: fixture の JPEG フレームは CC BY-SA / CC BY / GPL / PD 動画の派生であり、**研究目的・出典表示・同一条件での共有**を前提とする。
  製品（Android アプリ）へ同梱しない。商用利用時は各動画の原ライセンスを再確認すること。
- ラベル: analyst/OCR 支援のフレーム確認ラベル（人間 GT ではない）。候補窓は未ラベル。synthetic_onset は合成ラベル。

## 3. 参照のみ／未実行のモデル

| モデル | ライセンス | 状態 | 備考 |
|---|---|---|---|
| Qwen/Qwen3-VL-2B-Instruct | apache-2.0 | **実行済み**（T4、377 窓） | HF API 確認。モデル重みはコミットせず出力のみ保存 |
| Qwen/Qwen3-VL-4B-Instruct | apache-2.0 | **実行済み（held-out 145 窓）** | HF API 確認。train_title 含む全 377 窓は未実行 |
| Qwen/Qwen3-VL-8B/32B-Instruct | apache-2.0 | 未実行 | HF API 確認 |
| Qwen/Qwen3-4B/8B/14B/32B | apache-2.0 | 未実行（GPU ブロック） | 日本語ユーモア教師候補 |
| sbintuitions/sarashina2.2-3b-instruct-v0.1 | MIT | 未実行（GPU ブロック） | HF API 確認 |
| Qwen3-Embedding / Reranker | apache-2.0 | 未実行 | 参照 |
| Stage 12 の小型モデル・評価器 | プロジェクト内 | 参照（再学習なし） | `inputs/prior/stage12/` |

## 4. 有料 API・製品コード

- 有料外部 LLM API（DeepSeek など）: **0 回**。Astra 等の過去参照値は引用のみ。
- 製品コード（`autonomous-engine/`, `engawa/`, Android アプリ）・`main`・既存研究ブランチ: **変更なし**。
- 他セッションのファイル・Colab セッション: **未変更・未停止**。

## 5. 残るリスク

- 元動画のライセンス表示は Wikimedia Commons/Stage 8 の記録に依存し、権利者による変更やゲーム本体アセットの別ライセンスの可能性がある。
- DINOv2 埋め込み特徴（`game_dino_features.npz`）は元画像の派生的表現であり、元動画のライセンスを継承するものとして扱う。
- 研究記録であり、法的な最終判断ではない。
