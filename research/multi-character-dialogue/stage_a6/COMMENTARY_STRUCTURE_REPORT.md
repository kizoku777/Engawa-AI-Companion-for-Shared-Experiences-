# COMMENTARY_STRUCTURE_REPORT — Stage A6 Phase 3

人間制作実況の会話構造を、発話色・時刻・弱ラベルで集計した。ラベルはルールベースの代理指標であり人間GTではない。

## 発話役割（弱ラベル）
| 役割 | 件数 |
|---|---|
| 状況説明 | 3505 |
| 反論 | 324 |
| 実況 | 258 |
| ツッコミ | 194 |
| 感想 | 124 |
| 提案 | 106 |
| ボケ | 83 |
| 回想 | 80 |
| 驚き | 67 |
| 話題転換 | 64 |
| 冗談への返答 | 41 |
| 共感 | 33 |
| 相槌 | 21 |

## 感情カテゴリ（弱ラベル）
| 感情 | 件数 |
|---|---|
| neutral | 4633 |
| surprise | 79 |
| anger | 77 |
| joy | 70 |
| sad | 22 |
| laugh | 19 |

- 笑い cue 率: 0.4%、疑問文率: 7.0%、話題転換率: 4.5%、未来情報 cue を含む行: 1.3%
- 話者交代率・1分当たり発話行数・字幕表示時間・発話間隔は `results/dataset_stats.json` の video_stats を参照。

## 動画別構造
| ID | split | genre | 話者 | 行数 | 行/分 | 話者交代率 | 平均文字数 | VAD遅延ms | 発話被覆 |
|---|---|---|---|---|---|---|---|---|---|
| oPwhyT8b6I8 | train | management_simulation | white_unknown | 43 | 5.54 | 0.0 | 15.79 | 90.2 | 0.8231 |
| psKdvJKWUHs | test | management_simulation | dual_color | 208 | 24.15 | 0.4686 | 11.49 | 14.0 | 0.7964 |
| EWjUl2cm1co | train | management_simulation | dual_color | 261 | 24.81 | 0.5308 | 12.61 | 77.0 | 0.7874 |
| Fbiketllu88 | train | management_simulation | dual_color | 237 | 22.95 | 0.5127 | 13.73 | -55.1 | 0.8022 |
| 0Xpq9eZfnxg | val | management_simulation | dual_color | 346 | 27.53 | 0.3884 | 10.01 | None | None |
| QMtiPZ_ot9g | train | strategy | white_unknown | 24 | 4.86 | 0.0 | 17.88 | None | None |
| q3gE4kI3GB0 | train | daily_life_simulation | dual_color | 212 | 20.2 | 0.5403 | 12.46 | -6.8 | 0.8035 |
| 8eHNpstJP-w | train | survival | dual_color | 404 | 27.24 | 0.4045 | 11.42 | -35.5 | 0.7678 |
| t99U0-3CSNc | train | survival | dual_color | 242 | 26.48 | 0.4523 | 10.44 | -11.9 | 0.7593 |
| Cj3bLyb2C9s | train | survival | dual_color | 363 | 29.01 | 0.4475 | 10.06 | -50.4 | 0.7692 |
| iJ-bmTmmxTc | train | survival | dual_color | 458 | 26.91 | 0.3545 | 10.01 | -157.4 | 0.7797 |
| 1yqbPc1bCt0 | test | exploration | dual_color | 194 | 20.24 | 0.5337 | 11.14 | -96.9 | 0.7587 |
| z0eBUnt9FcM | train | exploration | dual_color | 204 | 22.76 | 0.532 | 13.27 | -117.7 | 0.808 |
| ac568blycuk | train | action | dual_color | 212 | 25.78 | 0.4834 | 11.98 | -19.6 | 0.7832 |
| 8rIG4OOcGg4 | test | action | dual_color | 240 | 25.05 | 0.5188 | 13.28 | 60.6 | 0.7686 |
| pKQsEZNpGDY | train | strategy | dual_color | 193 | 20.5 | 0.4583 | 13.35 | -5.4 | 0.8048 |
| EBWiiEJ34DQ | val | strategy | dual_color | 150 | 17.27 | 0.4832 | 13.49 | -304.4 | 0.8252 |
| OvwpAx5hG4s | train | puzzle | dual_color | 236 | 26.53 | 0.5617 | 11.61 | -45.8 | 0.7986 |
| gbnDUTGH5uU | train | puzzle | dual_color | 434 | 28.84 | 0.5589 | 9.5 | -380.3 | 0.7885 |
| Fgt-RHCKiCo | val | puzzle | dual_color | 239 | 24.39 | 0.5126 | 11.91 | -93.4 | 0.7829 |

## 観測と限界
- 未OCRの旧動画3本のstyle列は生成時の古いsummary形式のため unknown だが、色分け（G/P）は検出済みで modern 相当（可視化監査で確認）。
- 人気ゲーム実況の字幕は主に2話者（緑/ピンク）で、話者交代率は約47〜53%。白字幕の旧2本は話者色を判定できない。
- 統計は弱ラベル/OCR代理指標であり、人間GTや完全な発話区間ラベルではない。
- パイロット処理時間は6〜10並列実行時の実測（CPU共有の影響を含む）。単独実行に近い初期3並列では 474〜641 秒/本（約1倍速）。
