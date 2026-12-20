# 日本語会話例（Phase 17・旧 vs 改善ペア）

- **注意:** すべて決定論的モック/ルール再生の出力で、実際の LLM 出力ではなく、面白さ・自然さの人間評価も未実施です。
- 合計 63 ペア（改善発話が非空 52、意図的沈黙 11）。（旧 Phase 17 ブランチの `phase17_evidence/experience_pairs.csv`。本統合ブランチには旧証跡ディレクトリを含めていません）

| # | シナリオ | 旧製品（モック） | Phase17 統合（モック） | チャネル | 身体反応 |
| ---: | --- | --- | --- | --- | --- |
| 1 | Xの面白い投稿 / v1 | すごいですね、頑張ってください。 | 「Xの面白い投稿」では「今日こそ勉強するって」が気になる。前の「星のスープの写真が話」とつながるのかな？ | SPONTANEOUS_REFLECTION | curious_lean |
| 2 | Xの面白い投稿 / v2 | なるほど、大変そうですね。 | 「星のスープ」、今日も元気だね。 | JOKE_TSUKKOMI | laugh_shoulder |
| 3 | Xの面白い投稿 / v3 | 勝利おめでとうございます。 | 「星のスープ」、今日も元気だね。 | JOKE_TSUKKOMI | laugh_shoulder |
| 4 | Xの面白い投稿 / v4 | 星のスープについて説明します。 | 「星のスープ」、また出てきたね。 | INSIDE_JOKE | laugh_shoulder |
| 5 | Xの面白い投稿 / v5 | きれいな景色ですね。 | 「星のスープ」、今日も元気だね。 | JOKE_TSUKKOMI | laugh_shoulder |
| 6 | Xの面白い投稿 / v6 | そうなんですね。 | （沈黙：静かな見守り） | SILENT_BODY_REACTION | emotional_silence |
| 7 | Xの面白い投稿 / v7 | デザインが新しいですね。 | 「星のスープ」、今日も元気だね。 | JOKE_TSUKKOMI | laugh_shoulder |
| 8 | Xの意見の対立 / v1 | そういう意見もあるんですね。 | 「Xの意見交換」では「睡眠5時間で十分とい」が気になる。前の「前に睡眠時間の議論を」とつながるのかな？ | SPONTANEOUS_REFLECTION | curious_lean |
| 9 | Xの意見の対立 / v2 | 人それぞれですね。 | 「Xの意見交換」では「朝型と夜型の違いにつ」が気になる。前の「前に睡眠時間の議論を」とつながるのかな？ | SPONTANEOUS_REFLECTION | curious_lean |
| 10 | Xの意見の対立 / v3 | 意見が変わったんですね。 | 「Xの意見交換」では「前に言ったのに意見が」が気になる。前の「前に睡眠時間の議論を」とつながるのかな？ | SPONTANEOUS_REFLECTION | curious_lean |
| 11 | Xの意見の対立 / v4 | 計画がすごいですね。 | 完璧な計画なのに矛盾だらけの主張、もう伝説の域だね。 | JOKE_TSUKKOMI | laugh_shoulder |
| 12 | Xの意見の対立 / v5 | 哲学は難しいですね。 | 「Xの意見交換」では「静かな夜に哲学の議論」が気になる。前の「前に睡眠時間の議論を」とつながるのかな？ | SPONTANEOUS_REFLECTION | curious_lean |
| 13 | Xの意見の対立 / v6 | 好みは分かれますね。 | 「Xの意見交換」では「お茶とコーヒーの好み」が気になる。前の「前に睡眠時間の議論を」とつながるのかな？ | SPONTANEOUS_REFLECTION | curious_lean |
| 14 | Xの意見の対立 / v7 | 戦略は大事ですね。 | 「Xの意見交換」では「ゲームの戦略について」が気になる。前の「前に睡眠時間の議論を」とつながるのかな？ | SPONTANEOUS_REFLECTION | curious_lean |
| 15 | YouTubeの科学解説 / v1 | ブラックホールは不思議ですね。 | 「重力の井戸」、今日も元気だね。 | JOKE_TSUKKOMI | laugh_shoulder |
| 16 | YouTubeの科学解説 / v2 | 光の速さはすごいですね。 | 「重力の井戸」、今日も元気だね。 | JOKE_TSUKKOMI | laugh_shoulder |
| 17 | YouTubeの科学解説 / v3 | 重力の井戸について説明します。 | 「重力の井戸」、また出てきたね。 | INSIDE_JOKE | laugh_shoulder |
| 18 | YouTubeの科学解説 / v4 | 実験は成功しましたね。 | 「重力の井戸」、今日も元気だね。 | JOKE_TSUKKOMI | laugh_shoulder |
| 19 | YouTubeの科学解説 / v5 | 宇宙の起源はロマンがありますね。 | 「重力の井戸」、今日も元気だね。 | JOKE_TSUKKOMI | laugh_shoulder |
| 20 | YouTubeの科学解説 / v6 | 相対性理論は難しいですね。 | 「科学チャンネル」では「相対性理論の論文を紹」が気になる。前の「前にブラックホールの」とつながるのかな？ | SPONTANEOUS_REFLECTION | curious_lean |
| 21 | YouTubeの科学解説 / v7 | 星の一生はドラマチックですね。 | （沈黙：静かな見守り） | QUIET_OBSERVATION | idle_alive |
| 22 | ゲーム実況 / v1 | 残念でしたね、次は頑張ってください。 | 「全滅王」、今日も元気だね。 | JOKE_TSUKKOMI | laugh_shoulder |
| 23 | ゲーム実況 / v2 | クリアおめでとうございます。 | 「全滅王」、今日も元気だね。 | JOKE_TSUKKOMI | laugh_shoulder |
| 24 | ゲーム実況 / v3 | 全滅王について説明します。 | 「全滅王」、また出てきたね。 | INSIDE_JOKE | laugh_shoulder |
| 25 | ゲーム実況 / v4 | すごい一撃ですね。 | 「全滅王」、今日も元気だね。 | JOKE_TSUKKOMI | laugh_shoulder |
| 26 | ゲーム実況 / v5 | 負けてしまいましたね。 | 「全滅王」、今日も元気だね。 | JOKE_TSUKKOMI | laugh_shoulder |
| 27 | ゲーム実況 / v6 | 惜しかったですね。 | 「全滅王」、今日も元気だね。 | JOKE_TSUKKOMI | laugh_shoulder |
| 28 | ゲーム実況 / v7 | 静かですね。 | 「全滅王」、今日も元気だね。 | JOKE_TSUKKOMI | laugh_shoulder |
| 29 | 記事関連ニュース / v1 | ニュースを説明します。円相場が動きました。 | 大逆転、お見事だね。 | JOKE_TSUKKOMI | laugh_shoulder |
| 30 | 記事関連ニュース / v2 | 政策が成功したんですね。 | 記事によると政策が完璧に成功したそう、もう伝説の域だね。 | JOKE_TSUKKOMI | laugh_shoulder |
| 31 | 記事関連ニュース / v3 | 見出しと本文を確認しました。 | 「経済ニュース記事」では「記事の見出しと本文が」が気になる。前の「前に円相場のニュース」とつながるのかな？ | SPONTANEOUS_REFLECTION | curious_lean |
| 32 | 記事関連ニュース / v4 | 経済の話ですね。 | 「経済ニュース記事」では「まるで小説みたいな経」が気になる。前の「前に円相場のニュース」とつながるのかな？ | SPONTANEOUS_REFLECTION | curious_lean |
| 33 | 記事関連ニュース / v5 | 意見が分かれていますね。 | 「経済ニュース記事」では「専門家の意見が真っ二」が気になる。前の「前に円相場のニュース」とつながるのかな？ | SPONTANEOUS_REFLECTION | curious_lean |
| 34 | 記事関連ニュース / v6 | 更新されましたね。 | 「経済ニュース記事」では「速報のニュースが更新」が気になる。前の「前に円相場のニュース」とつながるのかな？ | SPONTANEOUS_REFLECTION | curious_lean |
| 35 | 記事関連ニュース / v7 | コラムを読みました。 | 「経済ニュース記事」では「静かなコラム記事」が気になる。前の「前に円相場のニュース」とつながるのかな？ | SPONTANEOUS_REFLECTION | curious_lean |
| 36 | 台湾・中国語コンテンツ / v1 | 中国語の記事ですね。 | 「夜市の約束」、今日も元気だね。 | JOKE_TSUKKOMI | laugh_shoulder |
| 37 | 台湾・中国語コンテンツ / v2 | 台湾のニュースを説明します。 | 「夜市の約束」、今日も元気だね。 | JOKE_TSUKKOMI | laugh_shoulder |
| 38 | 台湾・中国語コンテンツ / v3 | 夜市の約束について説明します。 | 「夜市の約束」、また出てきたね。 | INSIDE_JOKE | laugh_shoulder |
| 39 | 台湾・中国語コンテンツ / v4 | 前回と違う内容ですね。 | 「夜市の約束」、今日も元気だね。 | JOKE_TSUKKOMI | laugh_shoulder |
| 40 | 台湾・中国語コンテンツ / v5 | 技術のニュースですね。 | 「夜市の約束」、今日も元気だね。 | JOKE_TSUKKOMI | laugh_shoulder |
| 41 | 台湾・中国語コンテンツ / v6 | 文化の記事ですね。 | 「夜市の約束」、今日も元気だね。 | JOKE_TSUKKOMI | laugh_shoulder |
| 42 | 台湾・中国語コンテンツ / v7 | 速報が更新されましたね。 | 「夜市の約束」、今日も元気だね。 | JOKE_TSUKKOMI | laugh_shoulder |
| 43 | 技術記事・論文 / v1 | 技術記事を説明します。実装の詳細です。 | 「Python API 技術記事」では「GitHubの実装と」が気になる。前の「前にPythonのA」とつながるのかな？ | SPONTANEOUS_REFLECTION | curious_lean |
| 44 | 技術記事・論文 / v2 | 再現できたんですね。 | 「Python API 技術記事」では「論文の手法が完璧に再」が気になる。前の「前にPythonのA」とつながるのかな？ | SPONTANEOUS_REFLECTION | curious_lean |
| 45 | 技術記事・論文 / v3 | コメントと実装を確認しました。 | 「Python API 技術記事」では「コードのコメントと実」が気になる。前の「前にPythonのA」とつながるのかな？ | SPONTANEOUS_REFLECTION | curious_lean |
| 46 | 技術記事・論文 / v4 | 最適化の手法ですね。 | 「Python API 技術記事」では「まるで魔法みたいな最」が気になる。前の「前にPythonのA」とつながるのかな？ | SPONTANEOUS_REFLECTION | curious_lean |
| 47 | 技術記事・論文 / v5 | データベースの設計ですね。 | 「Python API 技術記事」では「データベースの設計を」が気になる。前の「前にPythonのA」とつながるのかな？ | SPONTANEOUS_REFLECTION | curious_lean |
| 48 | 技術記事・論文 / v6 | 仕様が更新されましたね。 | 「Python API 技術記事」では「APIの仕様が更新さ」が気になる。前の「前にPythonのA」とつながるのかな？ | SPONTANEOUS_REFLECTION | curious_lean |
| 49 | 技術記事・論文 / v7 | ドキュメントを読んでいますね。 | 「Python API 技術記事」では「静かなドキュメントを」が気になる。前の「前にPythonのA」とつながるのかな？ | SPONTANEOUS_REFLECTION | curious_lean |
| 50 | 真剣な勉強 / v1 | 勉強を応援しています。 | （沈黙：静かな見守り） | QUIET_OBSERVATION | idle_alive |
| 51 | 真剣な勉強 / v2 | 難しい問題ですね。 | （沈黙：静かな見守り） | QUIET_OBSERVATION | idle_alive |
| 52 | 真剣な勉強 / v3 | レポートを頑張ってください。 | （沈黙：静かな見守り） | QUIET_OBSERVATION | idle_alive |
| 53 | 真剣な勉強 / v4 | 暗記頑張ってください。 | （沈黙：静かな見守り） | QUIET_OBSERVATION | idle_alive |
| 54 | 真剣な勉強 / v5 | 集中していますね。 | （沈黙：静かな見守り） | QUIET_OBSERVATION | idle_alive |
| 55 | 真剣な勉強 / v6 | ノートをまとめていますね。 | （沈黙：静かな見守り） | QUIET_OBSERVATION | idle_alive |
| 56 | 真剣な勉強 / v7 | 章末問題ですね。 | （沈黙：静かな見守り） | QUIET_OBSERVATION | idle_alive |
| 57 | 長い静かな鑑賞 / v1 | 静かできれいですね。 | 「静かな夜景映像」では「静かな夜の海を眺めて」が気になる。前の「前に静かな海の映像を」とつながるのかな？ | SPONTANEOUS_REFLECTION | curious_lean |
| 58 | 長い静かな鑑賞 / v2 | 雲が流れていますね。 | 「静かな夜景映像」では「ゆっくり流れる雲の映」が気になる。前の「前に静かな海の映像を」とつながるのかな？ | SPONTANEOUS_REFLECTION | curious_lean |
| 59 | 長い静かな鑑賞 / v3 | 森の音ですね。 | 「静かな夜景映像」では「静かな森の音を聞いて」が気になる。前の「前に静かな海の映像を」とつながるのかな？ | SPONTANEOUS_REFLECTION | curious_lean |
| 60 | 長い静かな鑑賞 / v4 | 山並みがきれいですね。 | 「静かな夜景映像」では「遠くの山並みを眺めて」が気になる。前の「前に静かな海の映像を」とつながるのかな？ | SPONTANEOUS_REFLECTION | curious_lean |
| 61 | 長い静かな鑑賞 / v5 | 夜明け前ですね。 | 「静かな夜景映像」では「夜明け前の静かな空」が気になる。前の「前に静かな海の映像を」とつながるのかな？ | SPONTANEOUS_REFLECTION | curious_lean |
| 62 | 長い静かな鑑賞 / v6 | 波の音ですね。 | （沈黙：静かな見守り） | QUIET_OBSERVATION | idle_alive |
| 63 | 長い静かな鑑賞 / v7 | 星空ですね。 | （沈黙：静かな見守り） | QUIET_OBSERVATION | idle_alive |

## 代表例（抜粋）

- **Xの面白い投稿 / v1**
  - 旧: すごいですね、頑張ってください。
  - 改善: 「Xの面白い投稿」では「今日こそ勉強するって」が気になる。前の「星のスープの写真が話」とつながるのかな？（SPONTANEOUS_REFLECTION）
- **Xの面白い投稿 / v2**
  - 旧: なるほど、大変そうですね。
  - 改善: 「星のスープ」、今日も元気だね。（JOKE_TSUKKOMI）
- **Xの面白い投稿 / v4**
  - 旧: 星のスープについて説明します。
  - 改善: 「星のスープ」、また出てきたね。（INSIDE_JOKE）
- **Xの面白い投稿 / v6**
  - 旧: そうなんですね。
  - 改善: （沈黙・身体反応: emotional_silence）（SILENT_BODY_REACTION）
- **Xの意見の対立 / v1**
  - 旧: そういう意見もあるんですね。
  - 改善: 「Xの意見交換」では「睡眠5時間で十分とい」が気になる。前の「前に睡眠時間の議論を」とつながるのかな？（SPONTANEOUS_REFLECTION）
- **Xの意見の対立 / v4**
  - 旧: 計画がすごいですね。
  - 改善: 完璧な計画なのに矛盾だらけの主張、もう伝説の域だね。（JOKE_TSUKKOMI）
- **YouTubeの科学解説 / v1**
  - 旧: ブラックホールは不思議ですね。
  - 改善: 「重力の井戸」、今日も元気だね。（JOKE_TSUKKOMI）
- **YouTubeの科学解説 / v3**
  - 旧: 重力の井戸について説明します。
  - 改善: 「重力の井戸」、また出てきたね。（INSIDE_JOKE）
- **YouTubeの科学解説 / v6**
  - 旧: 相対性理論は難しいですね。
  - 改善: 「科学チャンネル」では「相対性理論の論文を紹」が気になる。前の「前にブラックホールの」とつながるのかな？（SPONTANEOUS_REFLECTION）
- **ゲーム実況 / v1**
  - 旧: 残念でしたね、次は頑張ってください。
  - 改善: 「全滅王」、今日も元気だね。（JOKE_TSUKKOMI）
- **ゲーム実況 / v3**
  - 旧: 全滅王について説明します。
  - 改善: 「全滅王」、また出てきたね。（INSIDE_JOKE）
- **記事関連ニュース / v1**
  - 旧: ニュースを説明します。円相場が動きました。
  - 改善: 大逆転、お見事だね。（JOKE_TSUKKOMI）

- 内輪ネタは「根拠となる記憶がある時だけ」短く触れ、明示拒否・削除後は再利用しません。
- ユーモア候補は統一安全ガード（拒否・削除・深刻/ distress・発話中・攻撃的表現・根拠なしの内輪ネタ参照）を通ったものだけが発話に進みます。
- 静かな勉強・長い静かな鑑賞・動画解説では、無理に話さず沈黙・身体反応を選ぶ例を含みます。
