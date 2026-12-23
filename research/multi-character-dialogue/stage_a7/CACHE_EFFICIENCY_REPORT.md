# CACHE_EFFICIENCY_REPORT — Stage A7

- OpenCode Go step_finishのcache read/write実測合計: cache_read=360960 tokens、cache_write=0 tokens（全方式合計、パイロット）。
- 各callは独立セッション（履歴混入防止）だが、固定system/agent指示・共通プレフィックスによりprovider側のprefix cache readが観測された方式がある（方式別の`cache_read_total`は `results/a7_metrics.json`）。
- 直接DeepSeek APIのcontext caching / prompt cachingは**未検証（BLOCKED）**。実キャッシュヒット率はusage取得後にのみ実測扱いとする。
- 設計案: 固定prefix（人格・出力形式・共通ルール）→動的情報（画面/HUD/履歴/記憶/ユーザー発言）を後方配置し、履歴は安定追記する。今回のプロンプトは方式別指示を末尾に置いており、本番では固定部分と動的部分を明確に分離してキャッシュ効率を上げる。
- 注意: T3/OpenCode Goのcache readは直接APIのキャッシュ割引・請求削減を保証しない。料金効果は直接API実測までUNVERIFIED。
