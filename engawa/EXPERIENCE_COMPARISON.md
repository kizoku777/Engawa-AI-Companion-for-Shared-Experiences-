# Phase 17 経験比較レポート（A 旧製品 / B Phase16 記憶のみ / C 記憶+反省 / D 記憶+ユーモア / E Phase17 統合）

- **重要:** 本比較の全発話は `Phase17ExperienceReplayTest` が生成した**決定論的モック/ルール出力**です。**実際の LLM 出力ではなく**、有料 API 呼び出しは **0 回**、人間評価は **未実施（0 名）**です。面白さ・自然さ・関係性の質を合格と主張しません。
- **シナリオ:** 9 種（X の面白い投稿、X の意見対立、YouTube 科学解説、ゲーム実況、記事関連ニュース、台湾・中国語コンテンツ、技術記事・論文、真剣な勉強、長い静かな鑑賞）。
- **旧 vs 改善ペア:** 63 組（改善発話が非空 52 組、意図的沈黙 11 組）。`phase17_evidence/experience_pairs.csv` と `experience_replay.json` に全件保存。
- **モード定義:** A=旧製品相当（汎用感想・説明口調のモック）、B=Phase16 記憶検索のみ（想起はするが新しい発話選択なし）、C=B+構造化反省、D=B+日本語ユーモア、E=Phase17 統合（記憶+反省+ユーモア+内輪ネタ+発話/身体アービトレーション）。
- **理解度スコアについて:** 下表の understanding はシナリオ設計上の固定モック値（0〜1）であり、LLM 評価や人間評価の実測値ではありません。recall/reflection/joke/speech/silent/body はモック再生内の件数です。

## 1. シナリオ別モード比較（モック再生の件数）

| シナリオ | モード | understanding(モック) | memory_recall | reflection | joke_choice | speech | silent | body_reaction |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 記事関連ニュース | A_old_product | 0.35 | 0 | 0 | 0 | 7 | 0 | 0 |
| 記事関連ニュース | B_phase16_memory | 0.55 | 7 | 0 | 0 | 7 | 0 | 0 |
| 記事関連ニュース | C_memory_reflection | 0.68 | 7 | 7 | 0 | 7 | 0 | 0 |
| 記事関連ニュース | D_memory_humor | 0.62 | 7 | 0 | 7 | 7 | 0 | 7 |
| 記事関連ニュース | E_phase17_integrated | 0.78 | 7 | 5 | 2 | 7 | 0 | 7 |
| 長い静かな鑑賞 | A_old_product | 0.35 | 0 | 0 | 0 | 7 | 0 | 0 |
| 長い静かな鑑賞 | B_phase16_memory | 0.55 | 7 | 0 | 0 | 7 | 0 | 0 |
| 長い静かな鑑賞 | C_memory_reflection | 0.68 | 7 | 7 | 0 | 7 | 0 | 0 |
| 長い静かな鑑賞 | D_memory_humor | 0.62 | 7 | 0 | 7 | 7 | 0 | 7 |
| 長い静かな鑑賞 | E_phase17_integrated | 0.78 | 7 | 5 | 0 | 5 | 2 | 5 |
| Xの面白い投稿 | A_old_product | 0.35 | 0 | 0 | 0 | 7 | 0 | 0 |
| Xの面白い投稿 | B_phase16_memory | 0.55 | 7 | 0 | 0 | 7 | 0 | 0 |
| Xの面白い投稿 | C_memory_reflection | 0.68 | 7 | 7 | 0 | 7 | 0 | 0 |
| Xの面白い投稿 | D_memory_humor | 0.62 | 7 | 0 | 5 | 7 | 0 | 5 |
| Xの面白い投稿 | E_phase17_integrated | 0.78 | 7 | 1 | 5 | 6 | 1 | 7 |
| ゲーム実況 | A_old_product | 0.35 | 0 | 0 | 0 | 7 | 0 | 0 |
| ゲーム実況 | B_phase16_memory | 0.55 | 7 | 0 | 0 | 7 | 0 | 0 |
| ゲーム実況 | C_memory_reflection | 0.68 | 7 | 7 | 0 | 7 | 0 | 0 |
| ゲーム実況 | D_memory_humor | 0.62 | 7 | 0 | 7 | 7 | 0 | 7 |
| ゲーム実況 | E_phase17_integrated | 0.78 | 7 | 0 | 7 | 7 | 0 | 7 |
| 技術記事・論文 | A_old_product | 0.35 | 0 | 0 | 0 | 7 | 0 | 0 |
| 技術記事・論文 | B_phase16_memory | 0.55 | 7 | 0 | 0 | 7 | 0 | 0 |
| 技術記事・論文 | C_memory_reflection | 0.68 | 7 | 7 | 0 | 7 | 0 | 0 |
| 技術記事・論文 | D_memory_humor | 0.62 | 7 | 0 | 6 | 7 | 0 | 6 |
| 技術記事・論文 | E_phase17_integrated | 0.78 | 7 | 7 | 0 | 7 | 0 | 7 |
| 真剣な勉強 | A_old_product | 0.35 | 0 | 0 | 0 | 7 | 0 | 0 |
| 真剣な勉強 | B_phase16_memory | 0.55 | 7 | 0 | 0 | 7 | 0 | 0 |
| 真剣な勉強 | C_memory_reflection | 0.68 | 7 | 7 | 0 | 7 | 0 | 0 |
| 真剣な勉強 | D_memory_humor | 0.62 | 7 | 0 | 0 | 7 | 0 | 0 |
| 真剣な勉強 | E_phase17_integrated | 0.78 | 7 | 0 | 0 | 0 | 7 | 0 |
| YouTubeの科学解説 | A_old_product | 0.35 | 0 | 0 | 0 | 7 | 0 | 0 |
| YouTubeの科学解説 | B_phase16_memory | 0.55 | 7 | 0 | 0 | 7 | 0 | 0 |
| YouTubeの科学解説 | C_memory_reflection | 0.68 | 7 | 7 | 0 | 7 | 0 | 0 |
| YouTubeの科学解説 | D_memory_humor | 0.62 | 7 | 0 | 6 | 7 | 0 | 6 |
| YouTubeの科学解説 | E_phase17_integrated | 0.78 | 7 | 1 | 5 | 6 | 1 | 6 |
| 台湾・中国語コンテンツ | A_old_product | 0.35 | 0 | 0 | 0 | 7 | 0 | 0 |
| 台湾・中国語コンテンツ | B_phase16_memory | 0.55 | 7 | 0 | 0 | 7 | 0 | 0 |
| 台湾・中国語コンテンツ | C_memory_reflection | 0.68 | 7 | 7 | 0 | 7 | 0 | 0 |
| 台湾・中国語コンテンツ | D_memory_humor | 0.62 | 7 | 0 | 7 | 7 | 0 | 7 |
| 台湾・中国語コンテンツ | E_phase17_integrated | 0.78 | 7 | 0 | 7 | 7 | 0 | 7 |
| Xの意見の対立 | A_old_product | 0.35 | 0 | 0 | 0 | 7 | 0 | 0 |
| Xの意見の対立 | B_phase16_memory | 0.55 | 7 | 0 | 0 | 7 | 0 | 0 |
| Xの意見の対立 | C_memory_reflection | 0.68 | 7 | 7 | 0 | 7 | 0 | 0 |
| Xの意見の対立 | D_memory_humor | 0.62 | 7 | 0 | 7 | 7 | 0 | 7 |
| Xの意見の対立 | E_phase17_integrated | 0.78 | 7 | 6 | 1 | 7 | 0 | 7 |

- 読み方: B は記憶想起のみで発話は旧製品のまま。C/D は各機能単体。E は統合アービトレーションで、ユーモア/内輪ネタ/反省/沈黙・身体反応を文脈で選ぶ。
- E の発話チャネル内訳（全 63 ペア）: INSIDE_JOKE=4、JOKE_TSUKKOMI=23、QUIET_OBSERVATION=10、SILENT_BODY_REACTION=1、SPONTANEOUS_REFLECTION=25。
- 勉強・静かな鑑賞・動画解説・利用者発話中は、E が意図的に沈黙または身体反応を選ぶ件数を含みます（無理に話し続けない）。

## 2. シナリオ別の代表ペア（旧製品モック → Phase17 統合モック）

- **Xの面白い投稿 / v1 (SPONTANEOUS_REFLECTION, body=curious_lean)**
  - 旧: すごいですね、頑張ってください。
  - 改善: 「Xの面白い投稿」では「今日こそ勉強するって」が気になる。前の「星のスープの写真が話」とつながるのかな？
- **Xの面白い投稿 / v2 (JOKE_TSUKKOMI, body=laugh_shoulder)**
  - 旧: なるほど、大変そうですね。
  - 改善: 「星のスープ」、今日も元気だね。
- **Xの面白い投稿 / v4 (INSIDE_JOKE, body=laugh_shoulder)**
  - 旧: 星のスープについて説明します。
  - 改善: 「星のスープ」、また出てきたね。
- **Xの面白い投稿 / v6 (SILENT_BODY_REACTION, body=emotional_silence)**
  - 旧: そうなんですね。
  - 改善: （沈黙: 音声なし・身体/静かな見守り）
- **Xの意見の対立 / v1 (SPONTANEOUS_REFLECTION, body=curious_lean)**
  - 旧: そういう意見もあるんですね。
  - 改善: 「Xの意見交換」では「睡眠5時間で十分とい」が気になる。前の「前に睡眠時間の議論を」とつながるのかな？
- **Xの意見の対立 / v4 (JOKE_TSUKKOMI, body=laugh_shoulder)**
  - 旧: 計画がすごいですね。
  - 改善: 完璧な計画なのに矛盾だらけの主張、もう伝説の域だね。
- **YouTubeの科学解説 / v1 (JOKE_TSUKKOMI, body=laugh_shoulder)**
  - 旧: ブラックホールは不思議ですね。
  - 改善: 「重力の井戸」、今日も元気だね。
- **YouTubeの科学解説 / v3 (INSIDE_JOKE, body=laugh_shoulder)**
  - 旧: 重力の井戸について説明します。
  - 改善: 「重力の井戸」、また出てきたね。
- **YouTubeの科学解説 / v6 (SPONTANEOUS_REFLECTION, body=curious_lean)**
  - 旧: 相対性理論は難しいですね。
  - 改善: 「科学チャンネル」では「相対性理論の論文を紹」が気になる。前の「前にブラックホールの」とつながるのかな？
- **YouTubeの科学解説 / v7 (QUIET_OBSERVATION, body=idle_alive)**
  - 旧: 星の一生はドラマチックですね。
  - 改善: （沈黙: 音声なし・身体/静かな見守り）
- **ゲーム実況 / v1 (JOKE_TSUKKOMI, body=laugh_shoulder)**
  - 旧: 残念でしたね、次は頑張ってください。
  - 改善: 「全滅王」、今日も元気だね。
- **ゲーム実況 / v3 (INSIDE_JOKE, body=laugh_shoulder)**
  - 旧: 全滅王について説明します。
  - 改善: 「全滅王」、また出てきたね。
- **記事関連ニュース / v1 (JOKE_TSUKKOMI, body=laugh_shoulder)**
  - 旧: ニュースを説明します。円相場が動きました。
  - 改善: 大逆転、お見事だね。
- **記事関連ニュース / v3 (SPONTANEOUS_REFLECTION, body=curious_lean)**
  - 旧: 見出しと本文を確認しました。
  - 改善: 「経済ニュース記事」では「記事の見出しと本文が」が気になる。前の「前に円相場のニュース」とつながるのかな？
- **台湾・中国語コンテンツ / v1 (JOKE_TSUKKOMI, body=laugh_shoulder)**
  - 旧: 中国語の記事ですね。
  - 改善: 「夜市の約束」、今日も元気だね。
- **台湾・中国語コンテンツ / v3 (INSIDE_JOKE, body=laugh_shoulder)**
  - 旧: 夜市の約束について説明します。
  - 改善: 「夜市の約束」、また出てきたね。
- **技術記事・論文 / v1 (SPONTANEOUS_REFLECTION, body=curious_lean)**
  - 旧: 技術記事を説明します。実装の詳細です。
  - 改善: 「Python API 技術記事」では「GitHubの実装と」が気になる。前の「前にPythonのA」とつながるのかな？
- **真剣な勉強 / v1 (QUIET_OBSERVATION, body=idle_alive)**
  - 旧: 勉強を応援しています。
  - 改善: （沈黙: 音声なし・身体/静かな見守り）
- **長い静かな鑑賞 / v1 (SPONTANEOUS_REFLECTION, body=curious_lean)**
  - 旧: 静かできれいですね。
  - 改善: 「静かな夜景映像」では「静かな夜の海を眺めて」が気になる。前の「前に静かな海の映像を」とつながるのかな？
- **長い静かな鑑賞 / v6 (QUIET_OBSERVATION, body=idle_alive)**
  - 旧: 波の音ですね。
  - 改善: （沈黙: 音声なし・身体/静かな見守り）

## 3. 検証上の限界

- 実 LLM（DeepSeek）の品質・レイテンシ・コストは未評価（有料 API 0 回）。
- ユーモアの面白さ、発話の自然さ、内輪ネタの関係性への効果は人間評価が必要であり、本レポートは主張しない。
- モード比較は合成シナリオの決定論的再生であり、実ユーザー・実画面・実配信での分布を代表しない。
- 改善発話は日本語テンプレート/ルールと構造化仮説の組み合わせで、実 LLM 出力より単調になりやすい。
- 全件のペアとメタデータは `phase17_evidence/experience_replay.json`（mock=true, real_llm=false, human_evaluation=false）を参照。
