# NEGATIVE_RESULTS — Stage A3/A4で保存すべき負の結果

- 独立Judge総合 D_continuous **3.25 vs C_normal 3.50**（n=16、合成Judge）: 状態エンジンが面白さ・新鮮さで既存プロンプトに負けた。
- 実時間A3: 平均ユーザー応答遅延 **36.89秒**、最大 **99.17秒**、stale前回発言最大4件。
- 実時間A3: ゲーム実況の **85.71%** が「靴下・鍵・宝庫・ドア」語彙ループ、画面関連語は **9.52%**。
- strict JSON成功 16/43、fragment回収19、0パース8（ゲーム5発言要求）。生成が壁時計の90%を占有（平均38.28秒/call）。
- 例文模倣は0%達成だが、言い換え反復・意味的ループは残存。
- 選好学習 e5_pairwise test acc 0.706 は小標本（34ペア/7ctx）、Judge理由「短い理由」複写96/120、人間GTなし。過大解釈禁止。
- 長期関係はday30 -0.021の非単調を著者イベントスケジュールで作ったのみで、対話からの創発学習ではない。day180で1ペア0発言、内輪ネタ言及1/3。
- Judge/teacher: teacher JSON truncation多数、Judgeトークン未計測、A2 replan学生はA3イベントで過剰再生成。
- A4-E1 GPU試行: T4 batch12 OOM、T4 bf16 compute極端に遅い（>4分/batch）、L4割当hung。**0出力・0.36 CU消費**。結果を捏造しない。
- CPU run 518250: Antigravity evaluator起動失敗、fallback evaluator 20分timeout→停止、台帳未更新。prod run 45f1 cycle1: research-1 90分timeout、fallback worktree git失敗、eval fallback FAIL；cycle2でA4-RT CPUリプレイ実行中。
- 未実施/BLOCKED: 大規模生成、SFT/LoRA/DPO、実機、人間評価、実DeepSeek API、Neon独立監査、実OSS L2+再現。
