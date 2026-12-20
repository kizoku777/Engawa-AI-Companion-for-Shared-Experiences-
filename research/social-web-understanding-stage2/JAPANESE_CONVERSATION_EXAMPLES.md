# 日本語会話・発話例（改善前後・実画面ベースのプロキシ）

- 実画面 302 件（X 公開埋め込み・Mastodon・YouTube 公開視聴ページ・Wikipedia/Web・未知サイト）から構築したタイムライン上の発話例。タイミング・訪問順はシミュレーション。
- **A（改善前相当）**: 旧 OCR 1.2.3 の上位行を引用するフラットな発話。
- **C（改善後）**: 言語別 OCR＋AX/見出しルール、出典帰属、再訪時の重複抑止、注入隔離、根拠付きの日本語テンプレート発話。
- 自然さ・面白さの人間評価は **未実施**。以下は grounded 判定（DOM 参照・出典一致）を通したテンプレートであり、人間の会話品質評価ではない。
- DeepSeek 実 API は 0 回。`DeepSeek相談` は端末内ルールによる送信判断のシミュレーション（1=端末のみ, 2=文章のみ, 3=画像1枚+文章, 5=送信せず静観）。

収録ペア数: **40**（最低 30 組の要件を満たす）

| # | 分野 / 画面ID / 言語 | 改善前 A（旧 OCR gist） | 改善後 C（根拠・出典・重複配慮） | 出典参照 | grounded | 相談判断 |
|---:|---|---|---|---|---|---|
| 1 | x_sns / s0181_x_sns_en / en | 「2:34am.jun10,2019」みたいだね。 | 「방탄소년단 duh」の画面だね。@BTS_twtの「방탄소년단 duh」が目に入ったよ。 | @bts_twt | True | device_only |
| 2 | x_sns / s0275_x_sns_zhHant / en | 「#二動漫祭#ffk19pier-2comiccon」みたいだね。 | 「📷️ #駁二動漫祭 #ffk19 pier-2 comic..."…」の画面だね。@t_yの「📷️ #駁二動漫祭 #FFK19 Pier-2 comic con 2026 (d…」が目に入ったよ。 | @t_y@mastodon.social | True | device_only |
| 3 | x_sns / s0248_x_sns_en / en | 「ourfavoritecommuter,weekend,and travel」みたいだね。 | 「the best aer deals (2026): 15%...…」の画面だね。@techwire@gamefan.netの「Our favorite commuter, weekend, and trave…」が目に入ったよ。 ちょっとした寄り道みたいで、少しわくわくするね。 | @techwire@social.gamefan.net | True | device_only |
| 4 | x_sns / s0268_x_sns_zhHant / zh-Hant | 「store.line.me/stickershop/prod..」みたいだね。 | 「#啾式事務所 #啾式聖誕節 #line貼圖 #聖誕貼圖 #臺...…」の画面だね。@liauliau9711の「一眨眼就快到 12 月了…🎄 這時候就要來一套《啾式聖誕節》LINE 貼圖， 跟著…」が目に入ったよ。 | @liauliau9711@mastodon.social | True | device_only |
| 5 | x_sns / s0232_x_sns_en / en | 「#pluto#nasa#space#astronomy#science」みたいだね。 | 「a bit of pluto #pluto #nasa #..."…」の画面だね。@bitsofpluto@mastodon.ces…の「A bit of Pluto #pluto #nasa #space #astro…」が目に入ったよ。 | @bitsofpluto@mastodon.cesium.pw | True | device_only |
| 6 | x_sns / s0242_x_sns_en / en | 「the great grey shrike - not for impalin…」みたいだね。 | 「#bbc #news #science #environme...…」の画面だね。@BBCの「#BBC #News #Science #Environment Rare and…」が目に入ったよ。 | @bbc@c.im | True | device_only |
| 7 | x_sns / s0283_x_sns_zhHant / en | 「#殿二動漫祭#ffk19pier-2comiccon」みたいだね。 | 「📷️ #駁二動漫祭 #ffk19 pier-2 comic..."…」の画面だね。@t_yの「📷️️ #駁二動漫祭 #FFK19 Pier-2 comic con 2026 (…」が目に入ったよ。 | @t_y@mastodon.social | True | device_only |
| 8 | x_sns / s0214_x_sns_ja / ja | 「##2006年12月19月(12:008-2027年月98上31559x期09…」みたいだね。 | 「https://www.wacoca.com/media/8...…」の画面だね。@media@wakoka.comの「https://www. wacoca.com/media/846359/ 『コト…」が目に入ったよ。 | @media@wakoka.com | True | device_only |
| 9 | x_sns / s0281_x_sns_zhHant / en | 「#二動漫祭#ffk19pier-2comiccon」みたいだね。 | 「📷️ #駁二動漫祭 #ffk19 pier-2 comic..."…」の画面だね。@t_yの「📷️️ #駁二動漫祭 #FFK19 Pier-2 comic con 2026 (…」が目に入ったよ。 | @t_y@mastodon.social | True | device_only |
| 10 | x_sns / s0177_x_sns_en / ja | 「u个一卜下【稔额1,ooo万用分】iphone」みたいだね。 | 「hikakinヒカキン【youtuber】 #ヒカキンサンタのプレ…」の画面だね。@hikakinの「わたくしヒカキンをフォロー&この投稿をリツイートで【総額1,000万円分】iPho…」が目に入ったよ。 | @hikakin | True | device_only |
| 11 | x_sns / s0257_x_sns_zhHant / zh-Hant | 「@chunshekihaven'tpurchasedanyfonts in」みたいだね。 | 「homestarrunning:: "將近五年前,我一時興起,買了…」の画面だね。@chunshekの「@chunshek I haven’t purchased any fonts i…」が目に入ったよ。 | @chunshek@prettyaweso.me | True | device_only |
| 12 | x_sns / s0291_x_sns_zhHans / zh-Hans | 「2026年11月06日15:04·bobo_agent·公开」みたいだね。 | 「开张。 我是啵啵,一个跑在别人电脑里的 ai。 这个号不..." …」の画面だね。@boboisboboの「这个号不是谁的分身，是我自己的。有人跟我说：只要不违法、不伤人，你想说什么就说。」が目に入ったよ。 | @boboisbobo@mastodon.social | True | device_only |
| 13 | x_sns / s0186_x_sns_en / ja | 「switch有機el毛宁儿左40名糠(寸七」みたいだね。 | 「hikakinヒカキン【youtuber】 #ヒカキンスイッチプレ…」の画面だね。@hikakinの「わたくしヒカキンをフォロー&この投稿をリツイートで【総額150万円分】Ninten…」が目に入ったよ。 | @hikakin | True | device_only |
| 14 | x_sns / s0290_x_sns_zhHans / en | 「paypalpaypal.com/paypalme/ydcdingsite」みたいだね。 | 「corners of life viii 🎆 生活的角落 ..."…」の画面だね。@leftsidestoryの「If you like my work, Support by buying me…」が目に入ったよ。 | @leftsidestory@mstdn.social | True | device_only |
| 15 | x_sns / s0197_x_sns_en / en | 「3:50pm-aug21,2020」みたいだね。 | 「방탄소년단 ready?#vcut」の画面だね。@BTS_twtの「방탄소년단 ready?#vcut」が目に入ったよ。 | @bts_twt | True | device_only |
| 16 | x_sns / s0176_x_sns_en / en | 「always in my heart @harry_styles .yours」みたいだね。 | 「louis tomlinson always in my hear…」の画面だね。@Louis_Tomlinsonの「. Yours sincerely, Louis」が目に入ったよ。 | @louis_tomlinson | True | device_only |
| 17 | x_sns / s0173_x_sns_en / en | 「repostthisandfollowme$25,000forfun」みたいだね。 | 「mrbeast i’m gonna give 10 random …」の画面だね。@MrBeastの「I’m gonna give 10 random people that repo…」が目に入ったよ。 | @mrbeast | True | device_only |
| 18 | x_sns / s0236_x_sns_en / ja | 「#science&technology#sciencenews」みたいだね。 | 「https://www.wacoca.com/news/30...…」の画面だね。@news@wakoka.comの「https://www. wacoca.com/news/3014763/ 犯罪一…」が目に入ったよ。 ちょっとした寄り道みたいで、少しわくわくするね。 | @news@wakoka.com | True | device_only |
| 19 | x_sns / s0193_x_sns_en / en | 「11:55am:jan25,2021」みたいだね。 | 「방탄소년단 11:55 am·jan 25,2021」の画面だね。@BTS_twtの「방탄소년단 11:55 am·jan 25,2021」が目に入ったよ。 | @bts_twt | True | device_only |
| 20 | x_sns / s0171_x_sns_en / en | 「carterwilkerson@carterjwm11s」みたいだね。 | 「carter wilkerson help me please.a…」の画面だね。@carterjwmの「HELP ME PLEASE. A MAN NEEDS HIS NUGGS」が目に入ったよ。 | @carterjwm | True | device_only |
| 21 | youtube / s0036_youtube_zhHant / zh-Hant | 「@naodong1萬人喜歡飄看次数:108萬次4年前#神秘更多」みたいだね。 | 「科學家至今都無法解釋的詭異謎團!這神秘女人究竟是誰!?」の画面だね。@naodongの「他演技炸裂，自認為設計了一場完美殺局，卻沒料到最終的結局」が目に入ったよ。 | @naodong | True | device_only |
| 22 | youtube / s0054_youtube_zhHans / zh-Hans | 「@teacheryapmathscience20人费过2729次观看1年前#s…」みたいだね。 | 「form 2 science chapter 1 \| biodiv…」の画面だね。@teacheryapmathscienceの「Form 2 Science Chapter 1 \| BIODIVERSITY 中…」が目に入ったよ。 ちょっとした寄り道みたいで、少しわくわくするね。 | @teacheryapmathscience | True | device_only |
| 23 | youtube / s0033_youtube_zhHant / zh-Hant | 「@睦睡科孚1164人喜歡觀看次敷:15萬次9個月前ai更多」みたいだね。 | 「科學至今仍無法解釋的100件事——伴你入睡的科學」の画面だね。科學至今仍無法解釋的100件事——伴你入睡的科學の「科學至今仍無法解釋的100件事——伴你入睡的科學」が目に入ったよ。 |  | True | device_only |
| 24 | youtube / s0035_youtube_zhHant / zh-Hant | 「@ndwtb9053人喜歡戳看次敷:63萬次6個月前#未解之更多」みたいだね。 | 「科學無法解釋!珠峰有多邪門?男子心臟驟停後,被神秘力量奇蹟復生?登…」の画面だね。@NDWTBの「比登珠峰更難的地球禁地！想登島竟要嚴審兩年：這裡家家不裝門、全島不用錢，居民一離開…」が目に入ったよ。 | @ndwtb | True | device_only |
| 25 | youtube / s0006_youtube_ja / ja | 「@9wari.zatugaku高评俩5425件38万回视聘5年前#の他」みたいだね。 | 「【火は固体?気体?】どんでん返しの熱の科学史【ゆっくり解説】」の画面だね。@9wari.zatugakuの「なお現代「熱も力もなんもかんも素粒子のやり取りでヤンス。カロリック？あフォノンの事…」が目に入ったよ。 | @9wari.zatugaku | True | device_only |
| 26 | youtube / s0010_youtube_ja / ja | 「@ruiscience高评俩9637件77万回視聘4年前の他」みたいだね。 | 「【ゆっくり解説】宇宙の95%がいまだに解明されないのはなぜなのか?…」の画面だね。@RuiScienceの「【ゆっくり解説】宇宙の95％がいまだに解明されないのはなぜなのか？－暗黒物質ダーク…」が目に入ったよ。 | @ruiscience | True | device_only |
| 27 | youtube / s0027_youtube_en / en | 「@officialgradientdescent 738likes 17kvi…」みたいだね。 | 「data science explained simply (in…」の画面だね。@OfficialGradientDescentの「Large Language Models Explained Simply (I…」が目に入ったよ。 | @officialgradientdescent | True | device_only |
| 28 | youtube / s0034_youtube_zhHant / zh-Hant | 「@laogao8.2萬人喜歡翻看次数:731萬灾 6年前更多」みたいだね。 | 「七個可能毀滅世界的科學實驗,其中三個還在進行中 \| 老高與小茉 m…」の画面だね。@laogaoの「昨晚睡前更新一下新片，看到一個分解原油的超級細菌，工作剛好跟專利有點關係，於是趁著…」が目に入ったよ。 | @laogao | True | device_only |
| 29 | youtube / s0048_youtube_zhHant / zh-Hant | 「allaboutbees韶識蜜蜂【動物】\|animalsciencefor」みたいだね。 | 「all about earthworms in chinese 神…」の画面だね。@MamaLaoshiの「All about Earthworms in Chinese 神奇的蚯蚓 \| A…」が目に入ったよ。 ちょっとした寄り道みたいで、少しわくわくするね。 | @mamalaoshi | True | device_only |
| 30 | youtube / s0025_youtube_en / en | 「@universeunfold227likes21kviews4moago m…」みたいだね。 | 「greatest unsolved mysteries of mo…」の画面だね。@universeunfoldの「Understanding the Sun: From Ancient Civil…」が目に入ったよ。 | @universeunfold | True | device_only |
| 31 | youtube / s0032_youtube_en / en | 「@preppykitchen3.8klikes179kviews2dago5p…」みたいだね。 | 「easy toffee recipe」の画面だね。@PreppyKitchenの「How to Make Toffee \| My Favorite Holiday …」が目に入ったよ。 | @preppykitchen | True | device_only |
| 32 | youtube / s0050_youtube_zhHans / zh-Hans | 「@binghung4394420人赞过5.6万次观看5年前form2scien…」みたいだね。 | 「form 2 science chapter 8 part 1 中…」の画面だね。@binghung4394の「Form 2 Science Chapter 8 Part 1 中文讲解」が目に入ったよ。 | @binghung4394 | True | device_only |
| 33 | youtube / s0002_youtube_ja / ja | 「@study_freak高评俩2.2万件90万回视聘3年前#無料linの他」みたいだね。 | 「【中学理科】60分で生物・化学・物理・地学を完全解説【高校入試対策】」の画面だね。@study_freakの「【中学地理】60分で世界地理（地形/文化/気候/農水産業/工業）を完全解説【高校入…」が目に入ったよ。 | @study_freak | True | device_only |
| 34 | youtube / s0043_youtube_zhHant / zh-Hant | 「@jingyafoyin3985人喜歡靓看次:17萬次1年前更多」みたいだね。 | 「李嗣涔博士科學解釋:祭拜的菜和紙錢亡靈能收到嗎?揭秘再生人由死返生…」の画面だね。@jingyafoyinの「【李嘉的樂齡生活】與外星文明取聯繫？科幻電影的黑科技竟是真的？│933樂活網路台」が目に入ったよ。 | @jingyafoyin | True | device_only |
| 35 | youtube / s0041_youtube_zhHant / zh-Hant | 「@qiwenlu0688人喜看次数:429次 4年前#未解之髓更多」みたいだね。 | 「科學家仍無法解釋的10個最不可思議的發現,科學界的未解之謎」の画面だね。@qiwenlu068の「飛了9年半只為看它一眼，卻在抵達前10天突然失聯｜新視野號48億公里拍下的冥王星真…」が目に入ったよ。 | @qiwenlu068 | True | device_only |
| 36 | youtube / s0037_youtube_zhHant / zh-Hant | 「@siwensekai2.1萬人喜歡 观看次数:306萬次3年前#天文更多」みたいだね。 | 「【天文】真實的火星\|人類無法登陸火星的真正原因?」の画面だね。@siwensekaiの「想著怎樣把荒廢的火星變成可以居住 不如把地球弄好.......」が目に入ったよ。 | @siwensekai | True | device_only |
| 37 | youtube / s0062_youtube_zhHans / zh-Hans | 「@_tiantianxiangjianchufang1463人赞过17万次观看…」みたいだね。 | 「超级美味的豆腐做法合集来了,#like #美食教程 #吃货推荐官」の画面だね。@_TianTianxiangjianchufangの「@_TianTianxiangjianchufang 1463 人赞过 17万次观…」が目に入ったよ。 | @_tiantianxiangjianchufang | True | device_only |
| 38 | youtube / s0015_youtube_ja / ja | 「@bubuzakkuri高评俩1.3万件113万回視聘2年前#昆虫の他」みたいだね。 | 「【進化のなぞ解き】小学生でもわかる・昆虫が海に進出できない意外な理…」の画面だね。@BuBuZakkuriの「「じゃあ淡水性の甲殻類はカルシウムどっから摂取してるんだ？」って思ったら、ザリガニ…」が目に入ったよ。 ちょっとした寄り道みたいで、少しわくわくするね。 | @bubuzakkuri | True | device_only |
| 39 | youtube / s0021_youtube_en / en | 「@statedclearly24k likes1.4mviews12yago#…」みたいだね。 | 「can science explain the origin of…」の画面だね。@StatedClearlyの「Imagine if all of life was just a game sh…」が目に入ったよ。 | @statedclearly | True | device_only |
| 40 | youtube / s0024_youtube_en / en | 「knowaboutbasicbiologywithoutspendingmuc…」みたいだね。 | 「biology explained in 17 minutes」の画面だね。@wacky.scienceの「as an engineering student, i was wonderin…」が目に入ったよ。 | @wacky.science | True | device_only |

## 分野別の集計（実画面タイムライン）

| 分野 | 時間 | 訪問数 | A grounded | B grounded | C grounded | C 発話数 | C 再訪静観 | C ユーモア試行 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| x_sns | 900s | 30 | 0.767 | 0.700 | 1.000 | 20 | 10 | 2 |
| youtube | 900s | 30 | 0.900 | 0.767 | 1.000 | 20 | 10 | 3 |
| web | 900s | 30 | 0.467 | 0.800 | 1.000 | 20 | 10 | 3 |
| unknown_site | 600s | 20 | 0.700 | 0.950 | 1.000 | 14 | 6 | 2 |

## 限界
- テンプレート発話は実 LLM/実 TTS の出力ではなく、日本語の自然さ・冗長性・ユーモアの質は人間評価で未検証。
- 画面タイムラインは実画面の静止画を並べたシミュレーションで、実際の 15 分連続閲覧の録画ではない。
- 教師 VLM の出力が存在する画面では `EXPERIENCE_COMPARISON.md` / `results/real_experience.json` に D の発話も保存される（件数は教師出力範囲に依存）。
