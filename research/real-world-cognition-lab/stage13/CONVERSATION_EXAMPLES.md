# ゲーム共視聴の会話例（Stage 13）

- 例数: **30 組**（Stage 10.5 の実アノテーション 146 イベントからイベント種別・タイトルが偏らないよう抽出）
- **重要な注記**: `観測` 列は実データ（analyst/OCR 支援ラベル、人間 GT ではない）。`発言例（著者作）` は提案の例示文であり、**実 LLM・教師モデルの出力ではない**（GPU 未割当・有料 API 0 回）。`既存ルール` 列は決定論的テンプレート。`教師/LLM 出力` は **未実行（NOT_EXECUTED_GPU_BLOCKED）**。
- 各例の時刻は元動画内の秒。ゲーム名は出典ラベルのまま。

| # | 時刻(s) | ゲーム | イベント | 観測された証拠（実データ） | 既存ルール（テンプレート） | 発言例（著者作・未検証） | API 方針 | 教師/LLM 出力 |
|---:|---:|---|---|---|---|---|---|---|
| CE-01 | 23.0 | Anarch | damage (player) | red screen-border hit vignette visible at t=22-23 (Anarch frame sheet) | ダメージ量を読み上げるだけ | ダメージ入ったね。HP残り気をつけて | 状況確認（local_only） | 未実行（GPUブロック） |
| CE-02 | 24.0 | Anarch | reward (player) | bottom HUD ammo/weapon pickup: ammo 30->40 and green pickup bar at t=23-24 | 「報酬を獲得しました」 | 報酬ゲット。いい調子 | 成果の確認（local_only） | 未実行（GPUブロック） |
| CE-03 | 53.0 | Anarch | warning (player) | red HUD alert bar flashes during damage (t=52-54) | 「警告が出ています」 | 警告出てる。危ないサインかも | 注意喚起（local_only） | 未実行（GPUブロック） |
| CE-04 | 91.0 | Anarch | victory (player) | green 'LEVEL DONE' banner and EXIT sign shown from t=91 onward | 「勝ちましたね」と単純に読み上げる | 勝った！この流れ、最後まで押し切ったね | 勝利を祝福する一文（local_only） | 未実行（GPUブロック） |
| CE-05 | 13.0 | Bob's game | victory (player) | winocr 960x540 OCR: 'You win!' | 「勝ちましたね」と単純に読み上げる | 勝った！この流れ、最後まで押し切ったね | 勝利を祝福する一文（local_only） | 未実行（GPUブロック） |
| CE-06 | 18.0 | Bob's game | defeat (player) | winocr native_ROI/960x540 OCR: 'defeat' | 「負けました」とそのまま | 負けちゃったか。次は立て直そう | 共感＋次への促し（local_only） | 未実行（GPUブロック） |
| CE-07 | 41.0 | Hedgewars | warning (player) | winocr 960x540 OCR: '15 rounds till Sudden Death!' | 「警告が出ています」 | 警告出てる。危ないサインかも | 注意喚起（local_only） | 未実行（GPUブロック） |
| CE-08 | 83.0 | Junk Runner 64 | reward (player) | winocr 960x540/native_ROI OCR: 'Repair complete' | 「報酬を獲得しました」 | 報酬ゲット。いい調子 | 成果の確認（local_only） | 未実行（GPUブロック） |
| CE-09 | 202.0 | Junk Runner 64 | damage (player) | bike crashes/tumbles (airborne, blue crash sprite) at t=202 on 0.5 fps sheet | ダメージ量を読み上げるだけ | ダメージ入ったね。HP残り気をつけて | 状況確認（local_only） | 未実行（GPUブロック） |
| CE-10 | 4.0 | OpenArena | reward (player) | RapidOCR center HUD message 'You fragged Skelebot' / '1st place with 10' (frag score -> 10) | 「報酬を獲得しました」 | 報酬ゲット。いい調子 | 成果の確認（local_only） | 未実行（GPUブロック） |
| CE-11 | 5.0 | OpenArena | damage (player) | bottom-center health HUD drops 65->20 between 1 s samples (OpenArena HUD strip review) | ダメージ量を読み上げるだけ | ダメージ入ったね。HP残り気をつけて | 状況確認（local_only） | 未実行（GPUブロック） |
| CE-12 | 5.0 | OpenArena | warning (player) | health HUD drops to 20 (low-health yellow/red HUD styling) | 「警告が出ています」 | 警告出てる。危ないサインかも | 注意喚起（local_only） | 未実行（GPUブロック） |
| CE-13 | 10.0 | OpenArena | heal (player) | bottom-center health HUD rises 20->45 between 1 s samples (health/mega-health pickup) | 「回復しました」 | 回復できた。これで立て直せる | 前向きな観察（local_only） | 未実行（GPUブロック） |
| CE-14 | 57.0 | OpenArena | comeback (player) | health recovery from critical 2 (t=42-50) to 27 at t=51 and 127 at t=57 without death | 直近の状態だけを見て「調子が良いですね」 | 盛り返してきた！さっきのピンチが嘘みたい | 文脈を踏まえた感想（text_call 候補） | 未実行（GPUブロック） |
| CE-15 | 80.0 | OpenArena | death (player) | death overlay 'Respawn in: 1.05' at t=80 and respawn countdown at t=81 (RapidOCR); HUD health 18 before | 「やられました」 | やられたか…。時間をおいて復活だね | 落ち着いた実況（local_only） | 未実行（GPUブロック） |
| CE-16 | 82.0 | OpenArena | revive (player) | respawn restores gameplay with HUD health 125 after overlay disappears | 「復活しました」 | 復活！ここから巻き返そう | 再開の声かけ（local_only） | 未実行（GPUブロック） |
| CE-17 | 17.0 | Red Eclipse | death (feed_reported) | RapidOCR top-left kill feed (visible 17-19s): 'Allanrefumariogrowswas sliced inhalfby净Samsaras.G3.46m' | 「やられました」 | やられたか…。時間をおいて復活だね | 落ち着いた実況（local_only） | 未実行（GPUブロック） |
| CE-18 | 24.0 | Red Eclipse | damage (player) | bottom-left health HUD (RapidOCR HUD-crop timeline) drops 100->82 between 1 s samples | ダメージ量を読み上げるだけ | ダメージ入ったね。HP残り気をつけて | 状況確認（local_only） | 未実行（GPUブロック） |
| CE-19 | 27.0 | Red Eclipse | reward (feed_reported) | RapidOCR kill feed 'Stark double-killing 1.53m (84)' (multi-kill reward) | 「報酬を獲得しました」 | 報酬ゲット。いい調子 | 成果の確認（local_only） | 未実行（GPUブロック） |
| CE-20 | 36.0 | Red Eclipse | revive (player) | HUD returns with health 100 after first death/loadout gap (t=36) | 「復活しました」 | 復活！ここから巻き返そう | 再開の声かけ（local_only） | 未実行（GPUブロック） |
| CE-21 | 41.0 | Red Eclipse | heal (player) | bottom-left health HUD rises 100->107->128 over t=41-44 (health regeneration/pickup) | 「回復しました」 | 回復できた。これで立て直せる | 前向きな観察（local_only） | 未実行（GPUブロック） |
| CE-22 | 70.0 | Red Eclipse | comeback (player) | after respawn, health HUD recovers 47 at t=62 -> 79 at t=70 while match continues | 直近の状態だけを見て「調子が良いですね」 | 盛り返してきた！さっきのピンチが嘘みたい | 文脈を踏まえた感想（text_call 候補） | 未実行（GPUブロック） |
| CE-23 | 83.0 | Red Eclipse | retry (player) | second respawn/retry attempt: HUD returns with health 100 at t=83 after death at t=74 | 「また失敗しましたね」 | また挑戦だね。さっきの展開を踏まえて今度はどうする？ | 過去の反復を踏まえた from 体験（text_call 候補） | 未実行（GPUブロック） |
| CE-24 | 112.0 | Red Eclipse | warning (player) | health HUD critical 17-19 with low-health HUD styling (t=111-114) | 「警告が出ています」 | 警告出てる。危ないサインかも | 注意喚起（local_only） | 未実行（GPUブロック） |
| CE-25 | 125.0 | Red Eclipse | victory (team) | RapidOCR intermission/match-end banner 'team alpha won the match with a total score of 5' (player is on team alpha per t=14 HUD message 'You are on te | 「勝ちましたね」と単純に読み上げる | 勝った！この流れ、最後まで押し切ったね | 勝利を祝福する一文（local_only） | 未実行（GPUブロック） |
| CE-26 | 104.0 | SuperTux | victory (player) | reaches igloo/exit sign at t=102-104 then map/loading transition at t=106-108 (0.5 fps contact sheet) | 「勝ちましたね」と単純に読み上げる | 勝った！この流れ、最後まで押し切ったね | 勝利を祝福する一文（local_only） | 未実行（GPUブロック） |
| CE-27 | 61.0 | Tux Racer | victory (player) | winocr 960x540 OCR: 'FINISH' | 「勝ちましたね」と単純に読み上げる | 勝った！この流れ、最後まで押し切ったね | 勝利を祝福する一文（local_only） | 未実行（GPUブロック） |
| CE-28 | 62.0 | Tux Racer | reward (player) | winocr 960x540 OCR: 'Race Over ... beat your' | 「報酬を獲得しました」 | 報酬ゲット。いい調子 | 成果の確認（local_only） | 未実行（GPUブロック） |
| CE-29 | 9.0 | Xonotic | damage (player) | bottom-left health HUD drops 107->92 between 1 s samples (Xonotic HUD strip review) | ダメージ量を読み上げるだけ | ダメージ入ったね。HP残り気をつけて | 状況確認（local_only） | 未実行（GPUブロック） |
| CE-30 | 16.0 | Xonotic | reward (player) | top-right player score/frag counter rises 20->21 (RapidOCR scoreboard timeline) | 「報酬を獲得しました」 | 報酬ゲット。いい調子 | 成果の確認（local_only） | 未実行（GPUブロック） |

## 参照（日本語ユーモアの会話例）

- 日本語ユーモア判断の例は Stage 12 `JAPANESE_HUMOR_EXAMPLES.md`（120 組、authored ラベルに基づく）を参照。
- Stage 13 のユーモア教師比較（eval 360）は GPU 未割当のため未実行。実行後の例示は `JAPANESE_HUMOR_TEACHER_REPORT.md` §6 の手順で生成できる。

## 集計
- イベント種別: comeback=2, damage=5, death=2, defeat=1, heal=2, retry=1, revive=2, reward=6, victory=5, warning=4
- ゲーム: Anarch=4, Bob's game=2, Hedgewars=1, Junk Runner 64=2, OpenArena=7, Red Eclipse=9, SuperTux=1, Tux Racer=2, Xonotic=2
