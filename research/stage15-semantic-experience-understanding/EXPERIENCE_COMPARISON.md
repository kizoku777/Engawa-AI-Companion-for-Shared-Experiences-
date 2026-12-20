# 体験比較（Stage 15・実画面/実動画ベースのルール生成会話例）

- **生成方法**: すべて `generator=rule_template` の決定論的テンプレート。LLM・TTS・DeepSeek API は不使用（有料 API 0 回）。
- **評価**: 人間による自然さ・面白さ・有用性の評価は未実施。`grounded_proxy=True` は改善版 C が選択した根拠テキストを引用していることを示すプロキシで、会話品質の人間評価ではない。
- **比較**: 旧版 A（Stage 2 相当の OCR/メタデータ gist、文脈・記憶・再訪抑止なし） vs 改善版 C（時系列/スレッド/ページ文脈＋根拠選択＋記憶検索＋再訪抑止）。

## 件数サマリー

| 分野 | ペア数 | 種類内訳 |
|---|---:|---|
| video | 40 | content_reaction:18, contextual_humor_attempt:3, past_recall:6, revisit_suppression:6, spontaneous_observation:7 |
| sns | 40 | content_reaction:22, contextual_humor_attempt:4, past_recall:4, revisit_suppression:6, spontaneous_observation:4 |
| web | 43 | content_reaction:16, contextual_humor_attempt:5, past_recall:8, revisit_suppression:6, spontaneous_observation:8 |

## 例（各分野から抜粋・全件は `results/experience_examples.json`）

### video（40 組）

| # | 種類 | 旧版 A | 改善版 C | 根拠（C） |
|---:|---|---|---|---|
| 1 | spontaneous_observation | 4-H and NASA. Listen as astronaut and former 4-H member Peggy Whitson talks about NASA, 4-H and STE… | t=2s の画面には The image is a static graphic with a plain gray background. It featur… が見えるよ。ナレーションでは Hi, I'm astronaut Peggy Whitson. とも言っていたね。 | The image is a static graphic with a plain gray background. It features the logos and names of two organizations: USDA (United States Department of A… |
| 2 | contextual_humor_attempt | Space To Ground. Space to Ground - Current Episode Download Options: High Definition 720p MP4 (6.3 … | 「Space To Ground」の t=0s 付近では、Welcome to Space to Ground, I'm Catherine McLaurin. と説明しているね。 画面には The image is a graphic with a light gray background… が見えるよ。 なんだか楽しそうで、こちらまで少しわくわくするね。 | Welcome to Space to Ground, I'm Catherine McLaurin. |
| 3 | contextual_humor_attempt | Space To Ground. Space to Ground - Current Episode Download Options: High Definition 720p MP4 (6.3 … | 「Space To Ground」の t=53s 付近では、food in space during deep space exploration missions. と説明しているね。 画面には The image shows a close-up of a small, yellowish, g… が見えるよ。 なんだか楽しそうで、こちらまで少しわくわくするね。 | food in space during deep space exploration missions. |
| 4 | contextual_humor_attempt | Space To Ground. Space to Ground - Current Episode Download Options: High Definition 720p MP4 (6.3 … | 「Space To Ground」の t=73s 付近では、food in space during deep space exploration missions. と説明しているね。 画面には The image is a split-screen from a NASA public vide… が見えるよ。 なんだか楽しそうで、こちらまで少しわくわくするね。 | food in space during deep space exploration missions. |
| 5 | content_reaction | 4-H and NASA. Listen as astronaut and former 4-H member Peggy Whitson talks about NASA, 4-H and STE… | 「4-H and NASA」の t=32s 付近では、As a member of 4-H, I completed numerous hands-on projects and most i… と説明しているね。 画面には The image is a layered, translucent shot of a group… が見えるよ。 | As a member of 4-H, I completed numerous hands-on projects and most importantly for me, a very |
| 6 | content_reaction | 4-H and NASA. Listen as astronaut and former 4-H member Peggy Whitson talks about NASA, 4-H and STE… | 「4-H and NASA」の t=0s 付近では、Hi, I'm astronaut Peggy Whitson. と説明しているね。 画面には The image is a static graphic with a plain gray bac… が見えるよ。 | Hi, I'm astronaut Peggy Whitson. |
| 7 | content_reaction | over to the port zena side of the Destiny lab, and then to the forward end cone of the | 「NASA SpaceX Demo-2 Mission Animat…」の t=30s 付近では、over to the port zena side of the Destiny lab, and then to the forwar… と説明しているね。 画面には The scene is set during a sunset or sunrise, with a… が見えるよ。 | over to the port zena side of the Destiny lab, and then to the forward end cone of the |
| 8 | past_recall | NASA SpaceX Demo-2 Mission Animation. An animation of NASA's SpaceX Demo-2 mission which will carry… | 「NASA SpaceX Demo-2 Mission Animat…」の t=120s 付近では、Stage separation confirmed. と説明しているね。 さっきの場面で出てきた言葉ともつながっているよ。 | Stage separation confirmed. |
| 9 | spontaneous_observation | 4-H and NASA. Listen as astronaut and former 4-H member Peggy Whitson talks about NASA, 4-H and STE… | t=16s の画面には The image is a studio shot with a person standing in front of a backd… が見えるよ。ナレーションでは Hi, I'm astronaut Peggy Whitson. とも言っていたね。 | The image is a studio shot with a person standing in front of a backdrop of Earth from space. The person is Peggy Whitson, an astronaut and 4-H alum,… |
| 10 | content_reaction | 4-H and NASA. Listen as astronaut and former 4-H member Peggy Whitson talks about NASA, 4-H and STE… | 「4-H and NASA」の t=38s 付近では、shy kid, was learning that I was able to do public speaking. と説明しているね。 画面には The image is a layered, translucent shot of a group… が見えるよ。 | shy kid, was learning that I was able to do public speaking. |
| 11 | content_reaction | 4-H and NASA. Listen as astronaut and former 4-H member Peggy Whitson talks about NASA, 4-H and STE… | 「4-H and NASA」の t=12s 付近では、As a member of 4-H, I completed numerous hands-on projects and most i… と説明しているね。 画面には The image is a studio shot with a person standing i… が見えるよ。 | As a member of 4-H, I completed numerous hands-on projects and most importantly for me, a very |
| 12 | content_reaction | used in flight, used in blindage go | 「Space Shuttle Launch and Landing …」の t=30s 付近では、the skills to lead for a lifetime, including as commander on the Inte… と説明しているね。 画面には The image is a nighttime shot of a large, dark buil… が見えるよ。 | the skills to lead for a lifetime, including as commander on the International Space Station. |

### sns（40 組）

| # | 種類 | 旧版 A | 改善版 C | 根拠（C） |
|---:|---|---|---|---|
| 1 | contextual_humor_attempt | @bts_twt BTS Savage Love J #SavageLoveRemix 방탄소년단 | @bts_twt の投稿は、Savage Love J #SavageLoveRemix が要点だね。出典は @bts_twt。 なんだか明るい話題で、見ているこちらも少し楽しくなるね。 | Savage Love J #SavageLoveRemix |
| 2 | contextual_humor_attempt | @bts_twt BTS Savage Love J #SavageLoveRemix 방탄소년단 | @bts_twt の投稿は、Savage Love J #SavageLoveRemix が要点だね。出典は @bts_twt。 なんだか明るい話題で、見ているこちらも少し楽しくなるね。 | @bts_twt |
| 3 | contextual_humor_attempt | @bts_twt BTS Savage Love J #SavageLoveRemix 방탄소년단 | @bts_twt の投稿は、Savage Love J #SavageLoveRemix が要点だね。出典は @bts_twt。 なんだか明るい話題で、見ているこちらも少し楽しくなるね。 | #savageloveremix |
| 4 | contextual_humor_attempt | new_topic | @bts_twt の投稿は、Savage Love J #SavageLoveRemix が要点だね。出典は @bts_twt。 なんだか明るい話題で、見ているこちらも少し楽しくなるね。 | teamwork makes the dream work ! Savage Love J #SavageLoveRemix |
| 5 | content_reaction | @bts_twt BFY3A BTS Never Not | @bts_twt の投稿は、방탄소년단 が要点だね。出典は @bts_twt。 | @bts_twt |
| 6 | past_recall | @bitsontape@privacysafe.social Bits On Tape @bitsontape The best bytes of #science & #tech across | @bitsontape@privacysafe.social の投稿は、"Brilliant Computer Chip Diné Weaving が要点だね。出典は @bitsontape@privacysafe.social。 前に見た関連投稿（3 件）と同じ話題・概念だよ。 | Brilliant Computer Chip Diné Weaving 台積電擬美國德州建多座ai晶圓廠特朗普: |
| 7 | content_reaction | fact | @earthalerts@mastodon.social の投稿は、Dec 20,2026, 07:43 PM · Alerts • Public が要点だね。出典は @earthalerts@mastodon.social。 これは事実として述べられているね。 | 🔗earthquake.usgs.gov/earthquake |
| 8 | content_reaction | @bts_twt BTS This is just... F# | @bts_twt の投稿は、#우리아미상받았네 が要点だね。出典は @bts_twt。 | #우리아미상받았네 |
| 9 | content_reaction | @bts_twt BFY3A BTS Never Not | @bts_twt の投稿は、방탄소년단 が要点だね。出典は @bts_twt。 | 방탄소년단 |
| 10 | content_reaction | @bts_twt BFY3A BTS Never Not | @bts_twt の投稿は、방탄소년단 が要点だね。出典は @bts_twt。 | 방탄소년단 |
| 11 | content_reaction | @bts_twt BTS @Harry_Styles 방탄소년단 | @bts_twt の投稿は @harry_styles とのやり取り・言及だね。要点は 방탄소년단。 | 방탄소년단 @bts_twt·follow @harry_styles watch on x 3:48 pm·nov 20,2021 2.8m reply copy link to post read 160.8k replies x BTS @BTS_twt· Follow @Harry_Sty… |
| 12 | content_reaction | new_topic | @bts_twt の投稿は、방탄소년단 が要点だね。出典は @bts_twt。 | 방탄소년단 방탄소년단 |

### web（43 組）

| # | 種類 | 旧版 A | 改善版 C | 根拠（C） |
|---:|---|---|---|---|
| 1 | contextual_humor_attempt | 菜系 - 维基百科,自由的百科全书 维基百科discord、irc、line、qq及telegram 等各平台交流群欢迎大家加入。 | 「菜系 - 维基百科,自由的百科全书」は 维基百科discord、irc、line、qq及telegram “料理”重定向至此,您可能想寻找页面烹饪或菜肴。 菜系,又称料理,是指一种在… が要点だね。 なんだか物語や寄り道みたいで、少しわくわくするね。 | 维基百科discord、irc、line、qq及telegram “料理”重定向至此,您可能想寻找页面烹饪或菜肴。 菜系,又称料理,是指一种在食材、烹调技巧及菜肴 统、习俗与食材互相结合,方能创造属于该地区独有 |
| 2 | contextual_humor_attempt | 菜系 - 维基百科,自由的百科全书 维基百科discord、irc、line、qq及telegram 等各平台交流群欢迎大家加入。 | 「菜系 - 维基百科,自由的百科全书」は 理是基于该地区的食材与当地烹饪方式而准 が要点だね。 根拠は「理是基于该地区的食材与当地烹饪方式而准」だよ。 なんだか物語や寄り道みたいで、少しわくわくするね。 | 理是基于该地区的食材与当地烹饪方式而准 |
| 3 | content_reaction | json — json encoder and decoder — python 3.15.3 documentation 3.15.3 documentation»the python stand… | 「json — json encoder and decoder — python 3.…」は python are objects.in json,an object refers to any data が要点だね。 根拠は「python are objects.in json,an object refers to any data」だよ。 | python are objects.in json,an object refers to any data |
| 4 | spontaneous_observation | json — json encoder and decoder — python 3.15.3 documentation 3.15.3 documentation»the python stand… | 「json — json encoder and decoder — python 3.…」は json(javascript object notation),specified by rfc 7159 が要点だね。 根拠は「json(javascript object notation),specified by rfc 7159」だよ。 空白に入る具体的な値まで画面の本文で確認できるよ。 | json(javascript object notation),specified by rfc 7159 |
| 5 | past_recall | 台湾 - 维基百科,自由的百科全书 中文维基百科facebook粉丝专页正式上线,邀 位於西太平洋的東亞島嶼,現今中華民國的主要國土 | 「台湾 - 维基百科,自由的百科全书」は json: 3.15.3 documentation»python标准库»互联网数据处理 / json: 3.15.3 documentati… が要点だね。 前に見た関連ページ（json: 3.15.3 documentation»python标准库»互联网数据处理 / json: 3.15…）と同じ概念だね。 | json: 3.15.3 documentation»python标准库»互联网数据处理 / json: 3.15.3 documentation»python標準ライブラリ»インタ |
| 6 | content_reaction | json — json encoder and decoder — python 3.15.3 documentation 3.15.3 documentation»the python stand… | 「json — json encoder and decoder — python 3.…」は 3.15.3 documentation»the python standard library» internet data handlin… が要点だね。 | 3.15.3 documentation»the python standard library» internet data handling»json—json encoder and json—json encoder and python are objects.in json,an ob… |
| 7 | content_reaction | json — json encoder and decoder — python 3.15.3 documentation 3.15.3 documentation»the python stand… | 「json — json encoder and decoder — python 3.…」は internet data handling»json—json encoder and が要点だね。 根拠は「internet data handling»json—json encoder and」だよ。 | internet data handling»json—json encoder and |
| 8 | spontaneous_observation | json — json encoder and decoder — python 3.15.3 documentation 3.15.3 documentation»the python stand… | 「json — json encoder and decoder — python 3.…」は (which obsoletes rfc 4627)and by ecma-404,is a が要点だね。 根拠は「(which obsoletes rfc 4627)and by ecma-404,is a」だよ。 空白に入る具体的な値まで画面の本文で確認できるよ。 | (which obsoletes rfc 4627)and by ecma-404,is a |
| 9 | past_recall | 台湾 - 维基百科,自由的百科全书 中文维基百科facebook粉丝专页正式上线,邀 位於西太平洋的東亞島嶼,現今中華民國的主要國土 | 「台湾 - 维基百科,自由的百科全书」は javascript: 面向开发者的web技术javascript / javascript: ウェブjavascript が要点だね。 前に見た関連ページ（javascript: 面向开发者的web技术javascript / javascript: ウェブjavasc…）と同じ概念だね。 | javascript: 面向开发者的web技术javascript / javascript: ウェブjavascript |
| 10 | content_reaction | javascript web javascript javascript(js)is a lightweight interpreted(or just-in-time | 「javascript」は web javascript javascript(js)is a lightweight interpreted(or just-in-ti… が要点だね。 | web javascript javascript(js)is a lightweight interpreted(or just-in-time acrobat.javascript is a prototype-based, the standards for javascript are t… |
| 11 | content_reaction | javascript web javascript javascript(js)is a lightweight interpreted(or just-in-time | 「javascript」は (javascript functions store their source text and が要点だね。 根拠は「(javascript functions store their source text and」だよ。 | (javascript functions store their source text and |
| 12 | spontaneous_observation | json — json encoder and decoder — python 3.15.3 documentation 3.15.3 documentation»the python stand… | 「json — json encoder and decoder — python 3.…」は >>>json.dumps(['foo',{'bar':('baz',none,1.0,2)} が要点だね。 根拠は「>>>json.dumps(['foo',{'bar':('baz',none,1.0,2)}」だよ。 空白に入る具体的な値まで画面の本文で確認できるよ。 | >>>json.dumps(['foo',{'bar':('baz',none,1.0,2)} |

## 限界
- 例は実データから抽出したテキストへのテンプレート発話であり、実会話・音声・表情・間合いの品質ではない。
- ユーモア試行は明示的な light cue と安全条件（敏感話題除外）を満たす場合のみ付与したルール生成であり、面白さの保証ではない。
- 想起（past_recall）は C の検索・時系列選択が関連根拠を返した例に限定した。
