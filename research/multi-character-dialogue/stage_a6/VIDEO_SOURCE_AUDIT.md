# VIDEO_SOURCE_AUDIT — Stage A6 (さくよう / @sakuyou)

- 監査日: 2026-12-23 JST
- 対象: 公開 YouTube チャンネル `https://www.youtube.com/@sakuyou`（channel_id `UCmUZv71jJwIqer1aTEbJFmg`）
- 調査手段: yt-dlp OSS による公開メタデータ列挙のみ（動画・音声本体、非公開/会員限定コンテンツの取得・回避は行わない）。
- メタデータ生データ: `stage_a6/data/raw_meta/channel_videos.json`, `channel_playlists.json`, `channel_shorts.json`, `members_only_ids.json`。集計は `stage_a6/results/channel_audit.json`。

## 1. チャンネル規模（公開メタデータ集計）

| 区分 | 本数 | 総時間 | 備考 |
|---|---:|---:|---|
| チャンネル Videos タブ列挙 | 1,018 | 303.64 h | `availability=subscriber_only` を含む |
| **公開視聴可能**（`subscriber_only` を除外） | **856** | **277.26 h** | 本研究の母集団 |
| メンバー限定（`subscriber_only`） | 162 | 26.38 h | 公開データから除外。取得試行・回避なし |
| 公開の総集編候補（タイトルに総集編/まとめ等） | 59 | 104.62 h | 個別動画との重複のため学習から除外 |
| 公開・非総集編 | 797 | 172.64 h | 個別エピソード候補 |
| Shorts タブ列挙 | 215 | — | 母集団外（縦型クリップ） |
| プレイリスト | 91 | — | シリーズ/ゲーム別のグループ情報として利用 |

- 公開動画の長さ: 中央値 10.75 分、平均 19.43 分。
- 重複タイトル: 3 グループ・6 本を検出（同名別アップロードの可能性）。学習時は動画 ID とタイトル正規化の両方で重複を除外する。
- 主なゲーム/シリーズ（公開動画タイトルの括弧トークン上位）: ゆっくり実況(254), 7 Days to Die(79), worldbox/ワールドボックス(67), 総集編(46), Heartsofiron4(44), UEBS2(44), ボイロ実況(34), hydroneer(16), Mount & Blade II: Bannerlord(14), Worldbox(13), ワールドボックス(13), Vampire Survivors(12), The Escapists 2(10), Planet Coaster 2(10), Poly Bridge 3(10), Escape from Duckov(9), Ranch Simulator(9), GTA5(8)
- ジャンル傾向: 経営・シミュレーション、サバイバル、探索、ストラテジー、パズル、アクション、日常/生活シミュレーション。
- 話者構成: チャンネル説明は「ぼすちゃんと茜ちゃん」。公開動画のタグには `紲星あかり` / `琴葉茜` / `ボイロ実況` が含まれる。
  - 2022 年以降の多くの動画では、字幕が緑フィル / ピンク（マゼンタ）フィルの 2 色に分かれ、発話者交代と一致する（パイロット抽出で実測）。
  - 2021 年の一部動画は白文字＋黒縁取りの字幕で色分けがない（パイロットで白字幕スタイルを検出）。

## 2. パイロット 20 本（公開・非総集編・7ジャンル）

合計 20 本 / 3.54 時間。会員限定 (subscriber_only)・総集編・Shorts は除外。

| # | 動画ID | 時間 | ジャンル | サブジャンル | タイトル |
|---:|---|---:|---|---|---|
| 1 | `oPwhyT8b6I8` | 8m01s | management_simulation | strategy/management | 【EU4】モスクワ植民をアメリカ大陸でやりたいの【ボイロ実況】 |
| 2 | `psKdvJKWUHs` | 8m54s | management_simulation | management/theme-park | たった１つでも完璧なプールを作れば たくさんの人が訪れるはず【Planet Coaster 2】 |
| 3 | `EWjUl2cm1co` | 10m47s | management_simulation | management/automation | ネコに全部任せれば 工場を完全自動化できるはず【ニャーファクトリー】 |
| 4 | `Fbiketllu88` | 10m43s | management_simulation | management/card-shop | トレカを10倍の値段で売りつければ 最高に儲かるはず【TCG Card Shop Simulator】 |
| 5 | `0Xpq9eZfnxg` | 12m54s | management_simulation | management/mining-sandbox | 膨大な金を直接お店に届ければ 不労所得になるはず【Hydroneer】 |
| 6 | `QMtiPZ_ot9g` | 6m16s | strategy | grand-strategy | 【Hoi4】オースト｢ラ｣リアでも二重帝国りたい【ボイロ実況】 |
| 7 | `q3gE4kI3GB0` | 10m46s | daily_life_simulation | ranch/life-sim | 最悪のミスで100羽の鶏が全滅しても 大金持ちになれるはず【Ranch Simulator】 |
| 8 | `8eHNpstJP-w` | 15m07s | survival | base-defense/survival | 人様の地下に完璧な拠点を作れば 安全に迎撃できるはず【7 Days to Die】 |
| 9 | `t99U0-3CSNc` | 9m23s | survival | open-world/survival | 確実に負ける島でも 隅々まで探索すれば生存できるはず【SCUM】 |
| 10 | `Cj3bLyb2C9s` | 12m45s | survival | dungeon-crawler/roguelike | 難攻不落なダンジョンも 達人なら踏破出来るはず【Barony】 |
| 11 | `iJ-bmTmmxTc` | 17m18s | survival | driving/exploration/survival | 壊れかけの車でも改造すれば 世界の果てに行けるはず【The Long Drive】 |
| 12 | `1yqbPc1bCt0` | 9m50s | exploration | underwater-survival/exploration | 最高の宇宙船を0から作れば 惑星から抜け出せるはず【Subnautica】 |
| 13 | `z0eBUnt9FcM` | 9m11s | exploration | planet-terraforming/exploration | 未来技術をめちゃくちゃ駆使すれば きっと緑化できたはず【planetcrafter】【ゆっくり実況】 |
| 14 | `ac568blycuk` | 8m15s | action | roguelite/action | 【Vampire Survivors】1歩も動かずクリアを目指す！【ボイロ実況】 |
| 15 | `8rIG4OOcGg4` | 9m51s | action | tactical-action/exploration | 最後まで逃げ切れば 真の自由が手に入るはず【Escape from Duckov】 |
| 16 | `pKQsEZNpGDY` | 9m27s | strategy | mass-battle/strategy | 機械化された兵隊なら 最強の軍隊相手でも勝てるはず【UEBS2】【ゆっくり実況】 |
| 17 | `EBWiiEJ34DQ` | 8m46s | strategy | god-sim/strategy | どんな人でも4000人集めれば神にも勝てるはず【worldbox/ワールドボックス】【ゆっくり実況】 |
| 18 | `OvwpAx5hG4s` | 9m09s | puzzle | physics-bridge-puzzle | 見た目だけ頑張って作れば どんな場所でも渡れるはず【Poly Bridge 3】 |
| 19 | `gbnDUTGH5uU` | 15m05s | puzzle | physics-destruction-puzzle | 【ABRISS】物理演算に特化しすぎでは？【ボイロ実況】 |
| 20 | `Fgt-RHCKiCo` | 10m08s | puzzle | prison-escape-planning/strategy | 何度捕まっても 完璧な計画なら脱獄出来るはず【The Escapists 2】 |

### 選定基準
- 公開動画のみ。2 人以上の掛け合いが豊富な動画を優先し、1 人実況・古い字幕スタイルも比較対象として含める。
- 経営シミュレーション / サバイバル / 探索 / アクション / 戦略 / パズル / 日常・生活シミュレーションを網羅。
- 各動画は異なるゲームタイトル（20 タイトル）とし、後段の未知ゲーム評価でゲーム/シリーズ単位の分割を可能にする。
- 総集編候補 59 本（公開分）は個別動画の再編集・重複を含むため学習・評価対象から除外し、重複検出は動画 ID + タイトル正規化 + 音声/字幕類似で行う。

## 3. 処理前の推定と実測（Phase 2 で更新）
- パイロット 20 本の実処理時間・OCR 件数・字幕抽出精度・話者識別精度・CU 消費は `VIDEO_PROCESSING_REPORT.md` と `results/pilot_processing_metrics.json` に実測値を記載する。
- 初期のローカル実測では 1 本 10 分動画の字幕変化検出は約 10〜15 秒、OCR は変化行のみ（約 100〜250 行）に対して PaddleOCR 日本語 CPU で行う。

## 4. 制約・注意
- メタデータは 2026-12-23 時点の公開情報。公開状態・タイトルは将来変化しうる。
- 動画本数・時間はチャンネル Videos タブの列挙に基づく。非公開・削除済み・メンバー限定は含めない（`subscriber_only` は除外）。
- 字幕は VOICEROID 等の音声を人間が編集したものではなく、動画編集者が画面に表示したテロップを対象とする。音声の全文字起こしは標準としない。
