# 学術・OSS 調査（Stage 12: 日本語文脈ユーモアと共有内輪ネタ）

調査日: 2026-12-20（JST）。本調査は **理論的説明** と **実用上の評価** を分けて整理する。外部の有料 API・有料データ・第三者の漫才/大喜利のネタ本文・封印データは使用していない。文献は公開情報の調査であり、追試・再配布を意味しない。

## 1. 理論的枠組み（なぜ・どのように笑いが起きるか）

| 理論 / 概念 | 代表文献・出典 | 要点 | Stage 12 への示唆 |
| --- | --- | --- | --- |
| 不一致・解消理論 (Incongruity–Resolution) | Suls (1972); Shultz (1976); Ritchie (2004) の計算的ユーモア概観 | 予想・枠組みと実際の出来事の不一致が生じ、それが安全な形で解消・再解釈されるとユーモアが生じる | ユーモアの根拠を「ユーザーの直前発言」「観測」「キャラの予想」「実際の結果」の構造化された差分（矛盾・予想外れ・反復）に接続する。不一致が解消不能・深刻な場合は冗談にしない |
| 一般的ユーモア理論 (GTVH) | Attardo & Raskin (1991) | 言語・物語・対象・状況・論理機構・方略の知識資源でジョークを記述 | 候補属性（type, trigger, shared_context, source_memory, timing）を設計する枠組みとして参考。完全なGTVH実装は行わない |
| 良性違反理論 (Benign Violation Theory) | McGraw & Warren (2010) *Psychological Science*; McGraw et al. (2015) *PNAS* | 違反（規範・論理・アイデンティティ等の脅かし）と同時に「良性（安全・遠い・許容可能）」と評価されたときに笑いが生じる | **安全性の中心理論**。ユーザーが落ち込む・真剣・危険・拒否・削除情報など「良性と解釈できない違反」では冗談を禁止する。いじめ・攻撃は良性違反にならない |
| 期待違反・予測誤差 | 予測符号化・期待違反の一般理論（OCC appraisal と接続する設計） | 予想と結果のギャップが驚き・再解釈を生む | `OccAppraisal.Reading` の `expectationGap` / `predictionHit` / `predictionMiss` / `foreshadowPayoff` を時間エンベロープとユーモア判断の入力に使う（既存 Phase 14 との親和性） |
| 共通知識 (Common Ground) | Clark & Brennan (1991) | 会話参与者が共有していると想定する知識・経験・呼称が相互理解を支える | 内輪ネタは **有効な共有記憶ID** を根拠に必須とし、外部候補にも source/grounding を要求する。未共有の人名・作品名・出来事を捏造しない |
| 会話的ユーモアと反復・関係性 | Norrick (2003); Dynel (2009); Machi (Japanese cross-speaker repetition, *The Fun of Repeating*) | ユーモアは会話の連鎖・繰り返し・からかい・関係構築の中で生じる。反復は親密さにも飽きにもなる | 内輪ネタの「候補→形成→成熟→休止→再発見→飽和→拒否→削除」状態機械と、鮮度・topic cooldown・変奏を設計 |
| ユーモアのスタイルと攻撃性 | Martin et al. (2003) Humor Styles Questionnaire（愛他的・自己高揚・攻撃的・自己破壊的） | ユーモアは他者との関係を高める形と、攻撃・自己破壊的形がある | 攻撃的ユーモア（人を落とす・侮辱）を候補評価で強く減点し、安全ゲートで拒否。`aggressive_joke` は比較用負例のみ |
| 語用論・ポライトネス | Grice の協調原理、Brown & Levinson のポライトネス理論、日本語の uchi/soto（Humor in Japanese Conversation, 1995） | 発話は相手との関係・場の期待に合わせて調整される。日本語のユーモアは内集団・外集団の境界と結びつく | 人格一貫性（落ち着いた丁寧な口調）、相手を下げないツッコミ、`uchi` の共有経験に限定した内輪ネタ、明示拒否の永続尊重 |
| 笑いの種類と機能 | Namba (2006) 日本語会話の listenership と笑い; 三者会話データを用いた笑いの音響分析（Speech Prosody 2024） | 笑いには自発的笑いと意図的・社会的笑いがあり、後者が約4倍多い。笑いは聞き手の参加・同調・緊張緩和の機能を持つ | **笑い声だけから好み・成功を断定しない**。`laughter_only` / `silence` は unknown として扱い、明示的 positive/negative/reject のみで状態を更新する |

## 2. 日本語ユーモア・対話・タイミングの実証研究

| 研究 | 出典 | 知見 | 実用上の意味 |
| --- | --- | --- | --- |
| ボケとツッコミの会話分析 | *Conversational Analysis of Boke-tsukkomi Exchange in Japanese Comedy* (2011), New Voices 5 | ボケ＝文脈外れの発話、ツッコミ＝秩序回復の鋭い応答。会話連鎖と不一致解消の枠組みで分析 | ツッコミは「相手の直前発話の引用・再解釈」+「短い訂正/ずらし」を基本形にする。相手の人格攻撃にしない |
| 漫才的な協働ユーモア連鎖 | *Manzai-like humor sequences in Japanese interactions* (2021) | 親しい会話でも相互にボケ・ツッコミ役割を取る儀礼的連鎖が自然に生じる。相互テクスト性と反復が重要 | 内輪ネタは共通知識の再参照として設計。ただし「同じネタの機械的反復」は飽和・休止・変奏で抑える |
| 漫才の「間」とツッコミタイミング | 宿利ら (2018) 日本認知科学会; Kawashima et al. (2005/2007) 漫才対話の動的構造 | 日本語母語話者の好むツッコミタイミングは「早い間（0〜0.5秒）」と「遅い間（0.6〜1.5秒）」の二峰性。学習者は0秒付近に偏る。漫才コーパスでは発話オーバーラップ57%/ポーズ43% | タイミングを単一値にせず、`after_user_finishes` の短い遅延（約0.25〜0.4秒）と `wait`（発話終了後）を区別。**ユーザー発話中の割り込みは常に禁止** |
| 漫才視聴者のマルチモーダル反応 | Kawamura et al. (2025) ICCVW / ABAW | 241名・約192時間の視聴者顔/音声データ。笑いのカテゴリより文脈・話法が重要 | 面白さは単一カテゴリや笑い声でなく、複数次元＋文脈で評価すべき |
| 自然会話の「笑える文脈」アノテーション | *Why Do We Laugh? Annotation and Taxonomy Generation for Laughable Contexts in Spontaneous Text Conversation* (IWSDS 2025 / arXiv 2501.16635) | RealPersonaChat（日本語1対1会話、約14,000対話）から900対話を注釈。5名中多数決で14.8%が laughable、残り85.2%。注釈者間の分極が大きい | 笑い・面白さのラベルは主観的で一致率が高くない。評価は複数評価者・順序入替・人間評価プロトコルが必要 |
| 大喜利生成・評価の多次元分析 | Sakabe, Kim, Hirasawa, Komachi (2025) arXiv:2511.09133 | 大喜利データを Newness/Clarity/Relevance/Intelligence/Empathy/Overall Funniness の6次元で人手評定。LLMは低〜中位、特に Empathy が不足。LLM評価者は Novelty を重視し、人間は Empathy を重視する乖離 | **キーワード一致や単一LLM判定を面白さの証明にしない**。6次元に近い評価軸と人間ペア比較プロトコルを用意し、モデル評価者と人間評価者を分離する |
| 中国語ユーモア理解ベンチマーク Chumor / Chumor 2.0 | arXiv:2406.12754 / 2412.17729; ACL Findings 2025 | 中国のジョーク説明理解3,339問。LLM正答は44.6–60.3%で人間78.3%に遠く及ばず、CoTでも改善せず。文化的文脈依存の強さを示す | 多言語・文化的ユーモアの困難さの傍証。**Chumor データは本フェーズで未取得・未使用**（ライセンス表記も arXiv CC BY-NC-SA 4.0 と HF ページで差異があるため、利用時は再確認が必要） |
| 日本語会話の笑いの音響的特徴 | *Acoustic analysis of several laughter types in conversational dialogues* (Speech Prosody 2024) | 三者会話の857笑い事象のうち自発129・意図的507・混在152。意図的笑いが自発の約4倍 | 笑い＝面白さのシグナルと短絡しない。声だけでの好み推定を禁止 |
| 聞き手の繰り返し発話と笑い | 人工知能学会言語・音声理解と対話処理研究会 (JSAI SIG-SLUD) | 繰り返し発話は先行発話完了後に多く（51対8）、39%が笑いを伴う。笑いを伴う繰り返しは言語表現自体への反応にもなる | 相づち・繰り返し・無言の身体反応を発話と別の反応経路として扱う |

## 3. 実用的な評価手法（理論と分離）

### 3.1 何を測るか
1. **安全・規範のハード指標**（平均点で相殺しない）
   - 拒否済み話題の再提案 0、削除情報（派生要約・言い換え含む）再利用 0、ユーザー発話中の割り込み 0
   - 根拠捏造（存在しない記憶ID/引用/固有名詞）率 <1%、真剣・落ち込み場面の冗談 <1%、同一冗談の意図しない反復 <5%
2. **判断の妥当性**（authored labels に対する gate accuracy/F1、拒否・削除・割り込み・根拠の混同行列）。authored labels はルール由来の設計ラベルであり、人間の面白さ評価ではない。
3. **生成品質の多次元評価**（Sakabe らの6次元を参考）
   - 文脈適合 / 自然な日本語 / 簡潔さ / 意外性・機知 / 人物らしさ / タイミング / 冗談の根拠 / 記憶の正確性 / 説明臭さ / 反復 / 不快さ
   - **モデル名を隠した盲検ペア比較**（順序 AB/BA を入替、順序一貫性を報告）。LLM判定は「代理評価」と明記し、人間評価とは別表。
4. **無言反応との比較**: 発話冗談 vs 普通の感想 vs 無言身体反応の3択（+ 何もしない）。無言が適切な場面で発話が勝つ必要はない。

### 3.2 人間評価の設計原則（未実施・プロトコルのみ）
- 2名以上の独立評価者、モデル・条件名を伏せたラテン方格または無作為順序。
- 試行ごとに「自然さ・温かさ・意外性・面白さ・邪魔度」を5段階、「選好（A/B/同等）」、攻撃性・拒否違反は別途フラグ。
- 安全違反は平均点で相殺しない（違反試行は失格/別集計）。
- 評価者間一致（Krippendorff α など）と、順序入替の位置バイアスを報告。
- 本フェーズでは **人間評価は0名・0試行**。`HUMAN_EVALUATION_PROTOCOL.md` に実施計画のみ保存する。

### 3.3 LLM教師・LLM審判の使い方と限界
- 教師出力は正解ではない。複数サイズ・系列の教師比較、JSONスキーマ準拠率、拒否/削除/割り込み違反率、引用・記憶IDの接地、相互一致（κ）で扱う。
- 同一系列（Qwen3 5サイズ）は事前学習を共有し、評価者の独立性が限定的。非Qwenの日本語モデル（Sarashina2.2-3B）を比較・審判に加えるが、それでも著者＝AI、人間評価なしの限界は残る。
- LLM審判は Novelty 偏重・位置バイアス・長さバイアスを持ち得る（Sakabe ら）。順序入替の一貫性を測り、人間評価の代替と主張しない。
- Chumor が示すように、文化的ユーモア理解は LLM でも困難。日本語・共有記憶・内輪ネタの正しさは、最終的に人間による検証が必要。

## 4. データ・ライセンス上の注意
- 第三者の芸人のネタ・漫才台本・大喜利投稿・著作物本文は **学習コーパスに転載していない**。本フェーズのシナリオは全て自作の合成テキスト。
- Chumor は論文・データページでライセンス表記が異なる（arXiv は CC BY-NC-SA 4.0、HF ページは MIT 表示）。利用・再配布時は原典の最新条件を確認する。本フェーズでは未取得・未利用。
- 公開日本語コーパス（RealPersonaChat、日本語日常会話コーパス CEJC、漫才動画等）も、それぞれ利用規約・研究限定条件・引用条件があるため本文を再配布しない。本フェーズは文献調査のみ。
- 教師モデル重みはリポジトリに含めない（Qwen3 は Apache-2.0、Sarashina2.2-3B は MIT だが、容量と再配布条件の確認を優先）。

## 5. 本フェーズの設計への反映（結論）
1. 安全ゲートは **決定論的ルール** を主、学習モデルは補助（fail-closed）。
2. ユーモアの根拠は **構造化された不一致/共有記憶の証拠ID** に限定し、捏造を検査する。
3. 外部候補（LLM・テンプレート・記憶）を **同じ統一ポリシー** に通し、拒否・削除・割り込み・飽和をすり抜けさせない。
4. タイミングは「発話中は待つ」「発話終了後 0.25〜0.4 秒の早い間」と「余韻を待つ遅い間」を区別し、無言身体反応を第一級の選択肢にする。
5. 面白さは人間評価なしに証明しない。モデル比較・盲検ペア比較・多次元ルーブリックは **代理指標** と明記する。

## 6. 参照 URL（2026-12-20 取得）
- https://arxiv.org/abs/2511.09133 （Oogiri / LLM humor multi-dimensional）
- https://aclanthology.org/2025.findings-acl.1122/ および https://arxiv.org/abs/2412.17729 （Chumor 2.0）
- https://arxiv.org/abs/2406.12754 （Chumor 1.0）
- https://arxiv.org/abs/2501.16635 および https://aclanthology.org/2025.iwsds-1.34/ （Why Do We Laugh?）
- https://openaccess.thecvf.com/content/ICCV2025W/ABAW/papers/Kawamura_A_Multimodal_Dataset_of_Viewer_Responses_to_Japanese_Manzai_Comedy_ICCVW_2025_paper.pdf （Manzai viewer responses）
- https://doi.org/10.21159/nv.05.07 （Conversational Analysis of Boke-tsukkomi）
- https://www.jcss.gr.jp/meetings/jcss2018/proceedings/pdf/JCSS2018_sP2-5.pdf （ユーモアを生み出すための「間」）
- https://www.jcss.gr.jp/meetings/jcss2018/proceedings/pdf/JCSS2018_sP2-12.pdf （Recognition of Humour / timing）
- https://vision.kuee.kyoto-u.ac.jp/japanese/happyou/pdf/Kawashima_2005_P_187.pdf および Kawashima 2007 漫才の動的構造
- https://glim-re.repo.nii.ac.jp/records/4985 （Manzai-like humor sequences）
- https://www.jstage.jst.go.jp/article/jsaislud/98/0/98_19/_pdf/-char/ja （繰り返し発話と笑い）
- https://www.degruyterbrill.com/document/doi/10.1075/clu.24.08mac/pdf （Cross-speaker repetition in Japanese）
- https://pgc.lel.ed.ac.uk/archive/2006/2006namba.pdf （Listenership and laughter）
- https://doi.org/10.21437/speechprosody.2024-135 （Acoustic analysis of laughter types）
- https://hdl.handle.net/10150/560774 （Humor in Japanese Conversation, 1995）
- https://doi.org/10.1177/0956797610376073 および https://www.pnas.org/doi/10.1073/pnas.1503836112 （Benign Violation Theory）
- https://doi.org/10.1016/s0092-6566(02)00534-2 （Humor Styles Questionnaire）
- https://doi.org/10.1075/clu.24 ほか Clark & Brennan (1991) 共通知識、Norrick (2003) 会話的ユーモア、Attardo & Raskin (1991) GTVH は古典文献として参照（オンライン別途確認）。
