# 進捗ログ

すべて JST 基準（UTC 併記箇所あり）。

## 2026-12-21 06:20 JST（開始〜待機中）

### 完了
- リポジトリ状態・main（`3a5ba66`）・Issue #31・PR 一覧（#33 Draft、#32 docs、#30/#25/#23 conflicting）・並行研究/Phase 14–19 の監査を実施し、`EXISTING_RESEARCH_AUDIT.md` を作成。
- 研究ブランチ `research/glimmer-nemotron-cognitive-distillation` を `origin/main` から独立 worktree に作成。main・製品コード・既存研究ブランチ・他 worktree は未変更。
- 既存研究の凍結コピー 143 ファイル（Stage 2/12/13/14/15 の入力・参照・既存結果・コード）を `inputs/prior/` に保存し、SHA-256 マニフェストを生成。
- 教師可視入力と参照を分離した pilot データを作成:
  - Glimmer screen: 302 画面（train 168 / calib 55 / test 79; test は x_sns 32, youtube 19, web 17, unknown_site 11; ja/en/zh-Hant/zh-Hans）
  - Glimmer video: Stage 15 test 動画 2 本（4-H_and_NASA 63.3s、SpaceToGround 97.1s）の 65 問、事前登録 core 36 問
  - Nemotron: 538 入力（Stage 12 eval 360、body subset 60、authored protocol probes 86、Stage 15 fact/abstain subset 32）
- 既存 Stage 12 ベースラインの per-item 決定を凍結コードから CPU 再計算（fixed_rules acc4 .8917、body top-1 .2778、small_mlp acc4 1.000 等）。
- NASA 短編 2 本を再取得し 1fps フレーム 160 枚を一時領域に生成（repo 非同梱）。Stage 2 一時画像 302 枚の SHA-256 は 302/302 一致。
- 再現用コード、Colab セットアップ/起動/評価スクリプト、単体テスト 11 件を作成し全件成功。
- ライセンス全文・モデルカード・利用条件を `licenses/` に保存し `LICENSE_AUDIT.md` を作成。
- 教師モデル用 Colab バンドル（コード 7.2MB、動画/frames 19.5MB、画面画像 20.0MB、任意 s14-data 26.6MB）を作成。

### GPU 待機・障害
- CU 開始残高 74.39 CU、usage 0.00/hr、active 0。
- `engawa-glimmer-pilot` で A100 確保を試行:
  - 2026-12-20 20:53:50–20:57:18 UTC（attempt 1/3）: HTTP 503（A100 capacity unavailable）。セッション未作成。
  - 2026-12-20 21:02Z 頃: H100 試行 -> アカウントの quota/entitlement で拒否。
  - 2026-12-20 21:05Z 頃: A100 --high-mem 試行 -> HTTP 503。
  - 2026-12-20 21:17:18–21:20:41 UTC（attempt 2/3、20 分後）: HTTP 503。
  - 2026-12-20 21:40:41–21:44:04 UTC（attempt 3/3、20 分後）: HTTP 503。スクリプト EXHAUSTED、セッション未作成。
- L4/T4 へのフォールバックは行っていない。GPU 研究（教師推論・蒸留学習）は未開始。
- 再試行は軽量スクリプト `scripts/colab_a100_retry.ps1`（20 分間隔、最大 3 回）のみで、待機中の LLM 推論は行っていない。他セッションへの干渉なし。
- 最終確認（21:45Z / 06:45 JST）: 残高 74.39 CU、Usage rate 0.00/hr、Active assignments 0、sessions なし、消費 CU 0.00、有料 API 0 回。ログは `logs/a100_retry.log`。

### 次の作業（A100 確保後）
1. Colab にバンドルをアップロードし bootstrap。
2. Nemotron BF16 を accuracy/throughput で 538 入力に実行。
3. Glimmer 1.5 30B 公式 INT4 GGUF + llama.cpp CUDA を準備し、screen test 79（full、余力で vision_only ablation）と video core 36 を実行。
4. 結果を回収・評価し、CU 使用を記録して自セッションを停止。
5. 教師優位が確認された軸のみ容量別蒸留候補を検討。結果を各レポート/CSV に反映し commit/push/Issue #31 追記。

### 現在の状態
**`blocked_gpu_unavailable`（3 回の A100 リトライが HTTP 503、GPU 研究未開始・0 CU・有料 API 0 回）。状態保存して停止。**
A100 確保後の再開は `REPRODUCE.md` §2–§6 の通り。バックグラウンドの GPU セッション・再試行プロセスは残していない。

### 2026-12-21 06:45 JST（ブロック確定・成果物確定）
- 最終テスト 11 件成功、全必須成果物を作成、`scripts/make_checksums.py` / `verify_sums.py` で SHA-256 を検証。
- 教師出力・評価ベクトル・採用候補モデルは未生成（0 bytes・捏造なし）。`results/README.md` と `models/README.md` に状態を明記。
- commit / push / Issue #31 追記 / remote SHA 一致確認を実施（結果は最終回答と Issue #31 を参照）。
