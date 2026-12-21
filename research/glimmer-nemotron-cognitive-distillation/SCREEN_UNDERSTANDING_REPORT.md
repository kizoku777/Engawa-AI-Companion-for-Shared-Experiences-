# 画面・Web・SNS 意味理解レポート（実測・L4 pilot）

- 実行状況: **完了（Glimmer 1.5 30B INT4 Q4_K + mmproj、L4 24GB、Stage 2 test 79）**。parse error 0、有料 API 0。
- 参照: Stage 2 DOM 由来弱参照（人間 GT 0）。既存 C/Qwen3-VL-2B は commit `57f0497` の凍結結果と同一画面 ID で対応比較。

## 1. 結果サマリー

| 方法 | category | attribution | title | important_coverage | grounded | unsupported |
|---|---:|---:|---:|---:|---:|---:|
| 既存 C（AX+OCR+title ルール） | .9747 | 1.0000 | .8987 | .6013 | .7061 | .2542 |
| Glimmer 1.5 30B INT4（本 pilot） | **.8861** | **.7848** | **.6329** | **.4177** | .6835 | .2833（対応 74 件 .2631） |

- 差: category -8.86pp（McNemar p=.0156）、attribution -21.52pp（p=1.5e-5）、title -26.58pp（p=1.9e-5）、important_coverage -18.35pp（bootstrap 95%CI [-.269, -.101]）。**既存ルールを統計的に下回り、教師優位なし → 蒸留不採用**。
- 実行: 79/79 parsed、平均 13.63s/件（p95 18.45s）。初回 220 token で parse error が出たためプロンプト簡潔化・340 token で再実行。uncertain 率 .0127。

## 2. 分野・言語別の挙動

- カテゴリ別:
  - YouTube n=19: category/attr/title 1.0/**.842**/1.0、coverage .526、grounded .596、unsupported .402（abstention ref missing 3）。
  - Web n=17: 1.0/**.353**/1.0、coverage **.103**、grounded .608、unsupported .311。帰属（記事/サイト名）で誤り、重要点も参考行と重なりにくい。
  - X/SNS n=32: 1.0/1.0/** .281**、coverage .477、grounded .729、unsupported .232。X 埋め込みは title 参照が弱く、モデルが投稿本文を title として扱えない画面が多い。
  - 未知サイト n=11: category **.182**、title .455、attr .727、coverage .545、grounded .818、unsupported .186。未知レイアウトで sns/youtube/web の誤分類が最多。
- 言語別:
  - ja n=17: category .765 / title .471 / grounded .980 / unsupported **.037**。
  - en n=35: category .971 / title .657 / grounded **.352** / unsupported **.554**。
  - zh-Hans n=11: category .818 / title .818 / grounded 1.0 / unsupported .032。
  - zh-Hant n=16: category .875 / title .625 / grounded .875 / unsupported .127。
  - **重要**: en の unsupported が高いのは抽出点が UI/メタ行を含み参照/OCR evidence と語彙一致しにくいため。弱参照の重要行に UI ノイズが残ることも coverage 低下に寄与（Stage 2 監査と同じ限界）。数値を人間の理解度と解釈しない。

## 3. 失敗原因（`FAILURE_CASES.json` にも収録）

1. 可視行に UI/メタ（高評価・視聴回数・コメント数等）が多く、短い重要点がメタに寄る。
2. 未知サイトで category を sns/youtube/web に誤分類（11 中 9 誤り）。
3. Web の attribution を記事帰属ではなくサイト/一般語にする。
4. X 埋め込みの title 欠落・本文先頭依存。
5. 画面外・未来情報は与えていないが、OCR/AX 行にない語を生成したケースは unsupported として検出。

## 4. 判定・次への条件

- 90% 目標は **未達**（既存プロキシでも X/YouTube 未達、本 Glimmer はさらに低い）。単独置換せず、既存ルールとの Hybrid・重要点抽出専用プロンプト・学習/校正データの改善を別予算で検証する。
- vision_only 20 件 ablation は実行開始したが pilot 予算/session 停止までに出力未回収（`logs/l4_pilot/glimmer_vision_only.log` 部分ログのみ）。**ablation 値は報告しない**。
- L4/INT4/448px/768 image tokens の結果であり、BF16・高解像度・人間評価・Android 実機は未検証。
