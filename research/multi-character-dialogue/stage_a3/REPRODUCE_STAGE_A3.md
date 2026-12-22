# REPRODUCE_STAGE_A3 — Stage A3 再現手順

- 日付: 2026-12-22 JST
- ブランチ: `research/multi-character-dialogue`
- 基準: Stage A2 commit `a99c234540043fbd2ea1735bfc6a40ebbf3228a8`（保持）
- 注意: Stage A3はPilot検証スケール。Cloud/Colab実行は無料枠のL4（4bit nf4）を使用し、有料APIは使用しない。研究用Largeモデルは端末へ搭載しない。

## 0. 前提
- Windows PowerShell + Python 3.15（numpy/scipy/scikit-learn/Pillow/opencv-python/sentence-transformers/torch/transformers）。
- Colab CLI（WSL Ubuntu、`colab --auth adc`）をGPU実行に使用。新規Colab VMごとに `pip install -q bitsandbytes` が必要。
- HFキャッシュ: `Qwen/Qwen3-8B`, `Qwen2.5-14B-Instruct`, `intfloat/multilingual-e5-small`（Apache-2.0 / Apache-2.0 / MIT）。
- 作業ディレクトリ: `research/multi-character-dialogue/stage_a3/`（以下 `cd` して実行）。

## 1. ローカル（CPU）で完結
```powershell
cd research\multi-character-dialogue\stage_a3
python -X utf8 scripts\a3_audit_baseline.py                      # Stage A2監査 → A3_BASELINE_FAILURES.json
python -X utf8 scripts\test_a3_engine.py                          # Python単体テスト 6件
python -X utf8 scripts\a3_game_env.py results\perception_a3.json  # 合成レンダリング知覚 144 frames
python -X utf8 scripts\analyze_a3.py --teacher-dir data\teacher_runs --out-dir results
$env:HF_HUB_OFFLINE="1"
python -X utf8 scripts\train_preference_a3.py --teacher-dir data\teacher_runs --out-dir results
python -X utf8 scripts\make_human_eval_a3.py --teacher-dir data\teacher_runs --out-dir human_eval
python -X utf8 scripts\make_videos_a3.py --results-dir data\realtime --out-dir videos
```

## 2. GPU: 教師生成（Colab L4, Qwen3-8B 4bit）
```bash
# ローカル → VMアップロード
python /content/install_bnb.py   # bitsandbytes install
# VM: /content に relationship_memory.py, a3_engine.py, a3_contexts.py, a3_game_env.py, run_a3_*.py を配置
python /content/run_a3_teacher.py --model Qwen/Qwen3-8B --out-dir /content/a3_out --tasks continuous,longterm,preference --load-4bit
python /content/run_a3_lookahead_retry.py --model Qwen/Qwen3-8B --out-dir /content/a3_out2 --load-4bit --n-ctx 8
python /content/run_a3_realtime_demo.py --out /content/a3_rt/realtime.jsonl --model Qwen/Qwen3-8B --minutes 30.05 --load-4bit
```
- 実時間デモは開始前に `/content/a3_rt/*` をクリアし、バックグラウンド起動。約30〜35秒/呼び出しのため、下の定期的なログdownload/keepaliveを併用。
- 旧`start_a3_teacher*.py`等は `%TEMP%\opencode\` に保存された補助起動スクリプト（リポジトリ非同梱）。

## 3. GPU: 独立Judge（Colab L4, Qwen2.5-14B-Instruct 4bit）
```bash
python /content/run_a3_judge.py --teacher-dir /content --out-dir /content/a3_out --model Qwen/Qwen2.5-14B-Instruct --load-4bit
```
- 出力 `preference_judge.jsonl` (120件) と `continuous_judge.jsonl` (32件) を `data/judge_runs/` にdownloadし、`results/` にもコピー。
- 注意: 初回実行のJudgeプロンプトはJSONスキーマ例に `"reason":"短い理由"` を含み、そのまま出力される件が多い（`PREFERENCE_LEARNING_REPORT.md` §3 に限界として記載）。再現時に理由文を修正する場合は結果が変わるため、既存スコアと混同しないこと。

## 4. Android JVM回帰
```powershell
cd engawa
$env:ANDROID_HOME="$env:LOCALAPPDATA\Android\Sdk"
.\gradlew.bat :app:testDebugUnitTest --offline --no-daemon --tests "dev.engawa.dialogue.A3ContinuousDialogueTest"
.\gradlew.bat :app:testDebugUnitTest --offline --no-daemon
# 実行後、生成された tracked SCORECARD.csv / quality/ は元に戻す
git checkout -- ..\engawa\SCORECARD.csv ..\engawa\quality
```
- 実測: A3 5 tests pass、全JVM 156 suites / 867 tests / 0 failures / 0 errors / 0 skipped。
- Python-Java網羅的一致テスト、実機/エミュレータ、実DeepSeek API、電力計測は未実施（`ANDROID_INTEGRATION_REPORT.md`）。

## 5. 注意事項
- `data/teacher_runs/lookahead.jsonl` は `data/teacher_runs2/lookahead.jsonl` と同一（初回のtruncation失敗を再計測した結果で上書き）。`data/teacher_runs2/` は再計測rawとして保持。
- `data/realtime/` は実時間30分デモの逐次downloadログ。`realtime.summary.json` があれば完了、`realtime.error.json` があれば失敗。Colabセッションが途中でreclaimされた場合は部分ログをそのまま記録し、完了を捏造しない。
- **保存済み実時間ログ（a3d, 2026-12-22）と現スクリプトの差異**: 保存ログは、表示ログの `reply_to_user` を誤キーで常にnullにした版、およびユーザー割込み時に即時replanを呼ばない版で実行された。コミット時点の `run_a3_realtime_demo.py` は (1) `reply_to_user = (shown.get("reply_to") == "user")` を正しく出力し、(2) ユーザー追加時に `replan_after_screen_change({"user_interrupt": True})` で未表示を破棄して即再生成するよう修正済み。再実行時は保存ログよりユーザー応答が改善する可能性があるが、A3の報告数値は保存ログ（旧版）に基づく。`analyze_a3_realtime.py` は旧ログの `reply_to` を生成 `raw_preview` から復元（下限値）する。
- Colabセッション終了後は `colab --auth adc stop -s <name>`、`colab --auth adc usage` で balance/active 0を確認し、`GPU_RESOURCE_LEDGER.json` / `logs/cu_usage_log.jsonl` に記録する。
- すべての生成は合成データ。人間評価（`human_eval/` の48サンプル）は未実施であり、空欄のまま保持する。
