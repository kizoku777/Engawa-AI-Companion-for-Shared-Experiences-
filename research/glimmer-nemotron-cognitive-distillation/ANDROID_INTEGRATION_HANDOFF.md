# Android 統合引き継ぎ（pilot 完了・追加候補なし）

- 状態: **pilot 完了（L4 24GB 使用、消費 2.93 CU、有料 API 0、自セッション停止済み）**。教師優位が全軸で確認できず、新規蒸留モデルは **0 件・0 bytes**（`models/README.md`）。`main`・`engawa/` 製品コード・アセット・既存研究ブランチは未変更。
- 教師重み（Glimmer INT4 GGUF 15.69GB + mmproj 1.66GB、Nemotron BF16 約 17GB）は Android・repo に載せない。実測値はすべて L4 GPU のものであり Android 実機性能ではない。

## 1. 結果の要点（Android への示唆）

| 教師 | L4 実測 | 採否 |
|---|---|---|
| Glimmer 1.5 30B INT4 | 画面 test79: category .8861 / attr .7848 / title .6329 / coverage .4177（既存 C .9747/1.0/.8987/.6013）、平均 13.63s/件。動画 core36: answer .6667 / evidence .6667 / abstain 1.0 / coverage .698（同一 qid の Stage15 E .9167/.9167/1.0/.917）。parse error 3/36。 | **不採用**（既存ルール/Stage15 E に劣後。蒸留なし） |
| Nemotron Decision 8B BF16 | 538 入力 0 error、accuracy mode 全 .8086、humor 4class test .9167（fixed_rules .8833 に +3.3pp だが p=.185、small_mlp 1.0 に劣後）、body .30（calib で fixed .40 に劣後、ECE .444）、probes は高精度だが raw ガード逸脱各 1、latency .251s/件、VRAM 17.12GB。 | **不採用**（蒸留基準未達・容量候補なし） |

## 2. 再利用すべき資産（すでに repo 内・凍結）

| 資産 | パス |
|---|---|
| 教師可視入力/参照分離、未来遮断・テスト | `data/pilot/`, `tests/test_pilot_integrity.py` |
| 教師ランナー（1 件ごと追記・resume 対応） | `scripts/run_glimmer_teacher.py`, `scripts/run_nemotron_teacher.py` |
| L4/Colab 準備・起動・ジョブ制御（T4 不使用） | `scripts/colab_setup_glimmer.py`, `colab_start_glimmer_server.py`, `colab_setup_nemotron.py`, `colab_ctl.py`, `package_colab_bundle.py` |
| 評価（弱参照、対応検定、校正、ガード集計） | `scripts/evaluate_glimmer.py`, `scripts/evaluate_nemotron.py`, `results/glimmer/*_eval.json`, `results/nemotron/eval_summary.json` |
| 教師出力・ログ・表 | `results/`, `logs/l4_pilot/`, `TEACHER_COMPARISON.csv`, `MODEL_COMPARISON.csv`, `ABLATION_RESULTS.csv`, `FAILURE_CASES.json` |

## 3. 統合する場合の必須条件（今回は未達）

1. 既存 C / Stage15 E / Stage12 small_mlp / 決定論的ガードを independent/弱参照で上回る再現可能な証拠（calib/test 分離、対応検定）。上回らない軸は積まない。
2. 追加モデルは 10MB 前後（暫定上限 20MB）、1/5/10/20MB の容量別と INT8 量子化差分を実測。**今回は未学習のため容量候補なし**。
3. 決定論的ガード（同意・明示拒否・削除 tombstone・予算上限・保護画面・注入隔離・未来不可視）は従来 Java 実装を維持し、学習モデルは候補提示のみ。raw ガード逸脱が実際に各 1 件あったため特に必須。
4. 推論速度は Motorola edge 40 等の実機で p95 10ms 以下を目指し、L4 の 13.6s/0.25s を Android 性能として引用しない。
5. 実 DeepSeek API 請求・実機 SQLite/削除再起動・人間評価・プライバシー同意を別途検証。既定 LEGACY/オプトイン OFF、公開・既定 ON はオーナー承認。

## 4. 次のアクション（別予算/別承認）

- Glimmer を再試行するなら A100 80GB/BF16・高解像度・ネイティブ動画・別プロンプト（重要点抽出/Hybrid）で、既存ルールを上回る証拠を先に作る。
- Nemotron を活かすなら authored probe の高精度軸（API/context/memory）で自然/同意済みデータの校正とハードガード併用評価を実施し、humor/body は既存 small model との差が出るデータ設計に再挑戦する。
- 現時点で Android への統合コード・重み・設定変更は不要（何も追加しない）。
