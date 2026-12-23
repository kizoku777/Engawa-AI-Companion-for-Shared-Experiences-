# DIRECT_API_FINAL_REPORT — Stage A8-API 直接DeepSeek API 実証実験（最終報告）

- 日付: 2026-12-23 JST。ブランチ: `research/a8-deepseek-api-pilot`（`research/multi-character-dialogue` から分離）。main未統合・公開なし。Antigravityは未使用（トークン枯渇のため）。研究実行環境はT3 Code + PC Python。GPUスレッドとは別worktree/ブランチで実施し、既存研究・負の結果を保全。
- 承認: 今回に限り直接DeepSeek APIを**絶対上限¥10**で許可。実際の使用は **176 calls、usage計算 $0.01677960 / ¥2.7116（会計レート161.6）、保守ガード ¥2.8525（170円/USD）**。絶対上限¥10・実行枠¥8.5を一度も超過せず、未決済予約0、追加予算・追加API・追加CU購入なし。
- モデル: `deepseek-flash`（DeepSeek-V4.1-Flash-1214）、non-thinking（`thinking.type=disabled`）、直接 `https://api.deepseek.com/chat/completions`。公式価格（2026-12-23取得）: off-peak hit $0.003/1M・miss $0.15/1M・output $0.60/1M、peakは倍（USD/JPY観測約161.6、ガード170）。APIキー・残高画面・個人情報は成果物に含めない。
- 実施: 事前確認（モデル一覧・残高利用可否）、予算ガードのモック12テスト、クライアント/パーサのモック7テスト、スモーク2件、プロンプト比較108件、発言数24件、出力形式16件、キャッシュ12件、思考比較2件、短時間実況シミュレーション6件（初回のローカル表示ループ不具合分6件は破棄せず台帳計上し、修正版6件を再実施。実況関連は合計12コール）。**すべて自作合成シナリオのみ送信、実ユーザー情報なし**。

## 1. 最初の質問への回答（実測に基づく）
1. **最初の発言は何秒で表示できるか**: V（フル入力JSON streaming）の初回有意味発言（完成行基準）P50 **797.67 ms** / P95 1134.99 ms、Y（圧縮入力streaming）P50 **667.29 ms**。TTFTは約494.52msだが、1秒成功判定は完成発言で行った。**PC direct API・non-thinking・off-peak**での値。
2. **4発言は何秒で生成できるか**: 目標4発言条件（pipe streaming）の全生成 P50 **1270.92 ms** / P95 **1433.54 ms**（n=4、厳密4行遵守率 100.0%）。共有8シーンのV全生成 P50 969.1ms / P95 1364.11ms。
3. **全生成2〜3秒以内は現実的か**: 観測範囲では **P95 3秒以内は達成**（V 1364.11ms、Y 1226.88ms）。2秒以内も V 100.0% / Y 100.0% の割合で達成したが、**小標本・PC・off-peak中心のため、ピーク時間/モバイル回線/6発言/Android実機での保証ではない**。
4. **1時間あたり何円かかるか**: 実測1コール平均費用（V, 会計161.6）は single ¥0.0209 / duo ¥0.0234。10回/分・1時間（600コール）の外挿: **1人 ¥12.546 / 2人 ¥14.058**（off-peak・テキスト観測のみ・キャッシュ実測率使用、`REAL_API_COST_REPORT.md`/`MONTHLY_COST_SIMULATION.csv`）。ピークは約2倍。画像入力は未計測のため完全料金ではない。
5. **1人と2人で料金はどれだけ異なるか**: 1コール平均で duo/single 比は約 **1.12倍**（V: single ¥0.0209 vs duo ¥0.0234、Y: single ¥0.0151 vs duo ¥0.0156）。差は主に出力トークン・人格B/関係性の入力・発言数に由来。
6. **毎分10〜20回のAPI利用は現実的か**: 10回/分=6秒間隔、20回/分=3秒間隔。実測全生成はP95で約1364.11ms（V）/約1226.88ms（Y）と間隔より十分短く、sequential呼び出しでも成立する観測。レート制限・タイムアウトは0件（全176件）。ただし**同時実行数・持続負荷・ピーク時間・モバイル回線は未検証**であり、本番ではレート制限/再試行/バックオフ/予算上限が必要。
7. **API節約効果はどれだけあったか**: 実測ベース: 入力圧縮 Y は V 比で平均input 818.6→547.2 tokens、平均費用 ¥0.0167→¥0.0095/回（キャッシュヒット率の差も含む実測）。pipe最小出力 W は JSON V 比 平均費用 ¥0.0167→¥0.0099/回（実測、キャッシュ・出力トークン差を含む）。キャッシュ実験条件では stable 640/4418 input tokens（stable集計28.2%、changed 0%、2ターン目以降128 tokens/turnが一貫ヒット）で1回あたり節約は約¥0.0025。全実験合計では cache hit 45,951/118,476 input tokens（38.8%、主に共通system/prefix）。イベント駆動/自動先読みの頻度削減は `MONTHLY_COST_SIMULATION.csv` に仮定付きで外挿（10回/分・1h比で event-driven/auto-prefetch の費用削減）。固定prefix維持・入力圧縮・先読み選別・動的発言数が有効候補。
8. **OpenCode Go固有の問題は解消したか**: 直接APIではコーディングエージェント起動・システムプロンプト/説明文混入・コードフェンス混入は観測されず、TTFTは数百ms（OpenCode Go wallは十数秒）。空応答 0件、parse失敗 1件、タイムアウト 0件（全176コール）。**小標本のため「完全解消」とは断定しない**。日本語文字化けは 0件。
9. **最も自然で高速だった方式は何か**: 速度最速は **W**（初回発言P50 639.08ms）、全生成最速は **X**（P50 808.14ms）。ルール代理品質最良は **D**（99.25）。**人間による自然さ・面白さ評価は未実施**のため、「最も自然」は断定せず、実測の速度・parse・rule proxy・費用の総合では **V/Y（統合・圧縮・streaming）と W（pipe最小出力）** が有力候補。詳細は `PROMPT_COMPARISON.md` / `OUTPUT_FORMAT_REPORT.md`。
10. **本番Android統合に進める状態か**: **PC直接APIの速度・費用・usage実測は良好で、次段のAndroid統合検証へ進める状態**。ただし、(a) 人間評価・独立評価、(b) Android実機/エミュレータE2E・表示/割込み/PSD回帰・電池/温度、(c) APIキー保護/バックエンド/利用規約、(d) 本番予算/レート制御、(e) 画像入力・キャッシュ実測の追加確認が未完了。**本番リリース可・main統合可とは言わない**。

## 2. 予算・台帳・安全
- 絶対上限¥10.00、実使用可能枠¥8.50（安全余裕¥1.50）、FXガード170.0円/USD、会計161.6円/USD。`API_BUDGET_LEDGER.json` に全予約・確定・usage・費用・保守計上を記録。**リセットなし・累積**。残り実使用可能枠 ¥5.6475（絶対上限まで¥7.1475）。
- 実測合計: input 118,476、cache hit 45,951、cache miss 72,525、completion 9,605（reasoning 10 含む）。全176コール（うちbudget_stopped 0）。実請求額は未照合、API残高・キーは非公開。
- 出力の保存: `REAL_TOKEN_USAGE.csv`, `data/raw_calls.jsonl`, `FAILURE_CASES.json`, `SAMPLE_DIALOGUES.md` に人間確認可能な形で保存。**DeepSeek生成物の学習利用は契約条件確認まで保留**。A6人手データは未使用。
- 既存資産保全: Stage A7/A7.1/A7.2は変更せず再利用のみ。重複GPU実験なし・GPU未使用。追加CU購入・有料サービス・追加予算なし。研究ブランチへcommit/pushし、Issue #31へ公開可能な範囲で報告する。

## 3. 成果物
- レポート: `DIRECT_API_FINAL_REPORT.md`, `REAL_LATENCY_REPORT.md`, `REAL_API_COST_REPORT.md`, `CACHE_HIT_REPORT.md`, `PROMPT_COMPARISON.md`, `OUTPUT_FORMAT_REPORT.md`, `SINGLE_DUO_COMPARISON.md`, `SAMPLE_DIALOGUES.md`, `GPU_RESEARCH_HANDOFF.md`, `ANDROID_INTEGRATION_HANDOFF.md`, `REPRODUCE.md`, `README.md`
- データ: `REAL_TOKEN_USAGE.csv`, `MONTHLY_COST_SIMULATION.csv`, `API_BUDGET_LEDGER.json`, `FAILURE_CASES.json`, `data/scenarios_a8.jsonl`, `data/raw_calls.jsonl`, `data/pricing_20261223.json`, `results/*.json`, `results/*.csv`
- スクリプト/テスト: `scripts/*.py`, `tests/test_budget_guard.py`（12 PASS）, `tests/test_direct_api_a8.py`（7 PASS）

