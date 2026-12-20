# Stage 13 — GPU Teacher Distillation & Semantic Experience Understanding

`research/real-world-cognition-lab/stage13/`（ブランチ `research/stage13-teacher-distillation`、ベース `origin/main` `147f6db`）

## この Stage の位置づけ

- Stage 10.5（実ゲーム意味イベント＋教師蒸留）と Stage 12（日本語ユーモア）で **GPU 未割当のため未実行** だった教師比較を行い、
  教師が既存ベースラインを明確に上回った課題だけを選択的に蒸留する。
- 製品コード・`main`・既存研究・他セッションは変更しない。有料 API は 0 回。追加 GPU 消費上限 30 CU、予備残高 30 CU、pilot 3 CU。

## 結果の要約（詳細は `FINAL_REPORT.md`）

- **GPU は 17:24 JST に T4 を取得**（A100/L4 は HTTP 503）。17:56〜20:12 JST のホスト PC サスペンドでセッションが失効し、
  20:12 JST に再作成して残り時間で実行:
  - 既存 146 イベント＋98 負例の監査、空 JPEG 28 窓の修復、未ラベル候補 63 窓追加（**377 窓 fixture**）。
  - 4 フレーム入力上の既存ベースライン再計算（frame-diff .7429、S8-CNN .7298、S9-CNN .4235 等）。
  - **DINOv2-small 埋め込み変化教師**: held-out AUROC **0.9269**（95%CI 0.8816–0.9627、P 1.000 / R 0.538）。
  - **Qwen3-VL-2B（T4、全 377 窓）**: held-out AUROC **0.544** / P 0.769 / R 0.250 / F1 0.377、event-type 一致 6.25%、abstain 0%、候補提案 0 件
    → 既存ベースラインに大きく負けた。**Qwen3-VL-4B（T4、held-out 145 窓）**: AUROC **0.580** / P 0.933 / R 0.175 / F1 0.295 で同様に下回った。8B/32B 未実行。
  - 同 DINOv2 教師からの小型線形学生（10KB）への蒸留: **0.7433 で不採用**（frame-diff と同等、教師に遠く及ばず）。
  - 日本語ユーモア教師（Qwen3/Sarashina）は **未実行**（評価用プロンプト 360 件・ランナー・採点器は準備済み）。

## ディレクトリ

| パス | 内容 |
|---|---|
| `FINAL_REPORT.md` | 全体要約・必須成果物チェック・予算・限界 |
| `PHASE0_REUSE_AUDIT.md` | 既存資産の A/B/C 分類（再利用・条件変更・再実験禁止） |
| `GAME_SEMANTIC_UNDERSTANDING_REPORT.md` | ゲーム意味理解の監査・fixture・ベースライン・DINOv2 教師（VLM 未実行） |
| `JAPANESE_HUMOR_TEACHER_REPORT.md` | 日本語ユーモア教師比較の準備・参照値（教師未実行） |
| `DISTILLATION_REPORT.md` | DINOv2 蒸留の試行と不採用、教師未実行分の扱い |
| `CONVERSATION_EXAMPLES.md` | ゲーム共視聴の会話例 30 組（観測は実データ、発言は著者作） |
| `TEACHER_COMPARISON.csv` | 教師・ベースライン・参照値（未実行/実測/参照を status で区別） |
| `MODEL_COMPARISON.csv` | モデル別のライセンス・容量・測定状態・採用判定 |
| `ABLATION_RESULTS.csv` | 4 フレーム/2fps、DINOv2 特徴、蒸留、未実行アブレーション |
| `FAILURE_CASES.json` | 失敗・未実施・データ不具合の記録（10 件） |
| `LICENSE_AUDIT.md` | モデル・データのライセンス監査 |
| `ANDROID_INTEGRATION_HANDOFF.md` | Android 統合の提案・参照実装・未採用理由 |
| `CU_USAGE.md` | 残高観測・GPU 試行履歴・自消費 0.00 CU |
| `REPRODUCE.md` | 再現手順 |
| `RESEARCH_STATE.json` | 状態・制約・主要結果の機械可読記録 |
| `SHA256SUMS.txt` | 全成果物の SHA256 |
| `fixtures/game_windows_v13.npz` | 377 窓×4 フレーム＋メタ（42.2MB） |
| `data/humor_teacher_prompts_eval.jsonl` | 凍結 Stage 12 eval 360 の教師プロンプト |
| `results/` | 実測 JSON/CSV/NPZ |
| `models/` | 蒸留学生モデル（fp32/int8 NPZ）・パリティベクトル |
| `scripts/`, `gpu/` | 収集・評価・蒸留・教師ランナー |
| `inputs/prior/` | 再利用した Stage 10/10.5/11/12 の凍結物（113 ファイル、出典・SHA 付き） |

## 最短の確認順

1. `FINAL_REPORT.md` の「最重要の正直な注記」
2. `GAME_SEMANTIC_UNDERSTANDING_REPORT.md` §2–3（数値表）
3. `TEACHER_COMPARISON.csv` の `status` 列（NOT_EXECUTED / MEASURED_STAGE13 / REFERENCE_ONLY）
4. `CU_USAGE.md`（GPU 未取得の一次記録）
