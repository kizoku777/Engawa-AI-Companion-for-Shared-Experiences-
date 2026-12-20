# Android 統合ハンドオフ（Stage 15・研究のみ）

- 状態: **研究ハンドオフのみ。製品コード・既存研究ブランチ・`main`・他 worktree は未変更。** Android 実機/エミュレータ検証は未実施。自動有効化しない。
- 追加モデル重み: **0 件・0 bytes（0MB）**。蒸留は教師が校正で既存 C を上回らなかったため不採用（`DISTILLATION_REPORT.md`）。Android へ追加する研究重みはない（≤10MB 条件は 0MB で充足）。
- Qwen3-Embedding-0.6B（約1.19GB）と BAAI/bge-reranker-v2-m3（約2.27GB）、Qwen3-VL-2B（約4.3GB）は **Android 常駐させない**。オフライン/クラウド/GPU 参考上限であり、端末へ入れる場合は小型化・蒸留・量子化・ライセンス/プライバシー審査が別途必要。

## 1. Stage 15 で確定した知見
| 領域 | 実測（test プロキシ） | Android への示唆 |
|---|---|---|
| 動画時系列 | 文脈窓 5s .574 → 30s .842 → 2m .921 → 5m .950（B）。E は .950＋回答不能棄権 1.000。5 分窓が短動画をほぼ覆う。 | 端末のイベント/ASR バッファに **タイムスタンプ付き窓** と過去区間参照を渡す。5 秒だけでは主張・過去発話・画面変化を落とす。長編は検索と併用。 |
| SNS 文脈 | B .774 → C 1.000（記憶検索）；E 棄権 1.000。cross-post memory は B 0.000→C 1.000。 | 単一画面 OCR ではなく、著者・スレッド・引用先・ハッシュタグ・過去関連投稿の文脈を既存記憶 API に渡す。記憶検索の tombstone を検索前に適用。 |
| Web 意味理解 | B .835 → C .913（多言語検索）；E 棄権 1.000。重要要点 K12 保持 .707（Stage 2 .601 から改善、90% 未達）。 | 記事本文を文単位ユニットに分け、タイトル/見出し・中心文・根拠文・既読範囲を構造化。検索は既存記憶/多言語インデックスと併用。 |
| 教師・蒸留 | BGE reranker 教師 calib .585 / test .573 vs C .915/.978。0/7 課題で採用基準未達。 | クラウド/大型教師の出力を正解扱いしない。既存ルール＋検索を基準に、教師が明確に勝つ課題だけを小さく蒸留する。 |
| 棄権・注入 | 回答不能棄権 1.000（video 40 / SNS 35 / Web 46）、過剰棄権 0。注入 24 ケースで E 実行 0、隔離 24/24、既存コーパス誤検知 0/4,751。 | 回答不能（未来・私的・未見・ページ外）は沈黙/棄権を既定に。可視テキスト内の命令文はデータとして隔離し、命令として実行しない。 |
| 削除記憶 | Stage 15 tombstone 10 件: 未適用 top5 202 件 → 適用後 0。Stage 2 も 190→0。 | 既存 `CompanionMemory`/tombstone 契約を検索前に適用し、再起動後も復活 0 を実機で検証する。 |

## 2. 既存 Engawa コンポーネントとの接続（再実装しない）
| 既存 | Stage 15 での役割 |
|---|---|
| `AccessibilityService` / `PerceptionIntegration` | SNS/Web/動画画面の可視テキスト・見出し・bounds・contentDescription の取得経路。Stage 15 の DOM 参照はブラウザ代理であり実機 AX ではない。 |
| ML Kit OCR（既存製品） | 画面上の文字読み取り。Stage 15 の ASR/OCR は研究用で、OCR 置換を主張しない。 |
| Stage 8/9 時系列イベント・Context Compiler・`SpontaneousSpeechGate` | 動画/音声のイベント窓・重要度・沈黙判断の受け渡し先。Stage 15 は知覚入力（ASR セグメント・キーフレーム・時刻・過去区間）の品質改善を評価。人格・ユーモア機構は再実装しない。 |
| Stage 3 `EpisodicMemoryEngine` / `CompanionMemory` / `TruthMaintenanceLayer` / `LightweightReranker` | SNS/Web/動画の関連投稿・関連ページ・過去区間の記憶検索と tombstone 削除。Qwen3-Embedding/BGE はオフライン/クラウド参考上限で、端末内は既存軽量検索＋小型モデル。 |
| `PrivacySanitizer` | 画面テキスト・画像・ASR の送信前秘匿化。私的 DM・認証情報・住所・保護画面は観測/送信しない。 |
| `RuntimeBudget` / `UsageBudget` / `SpontaneousSpeechGate` | 重い検索・VLM・クラウド相談のレート/予算/発話ゲート。Stage 15 の E も端末ルール優先・棄権既定。 |
| Stage 12 ユーモア/共有体験 | Stage 15 はユーモア機構を変更せず、知覚入力の grounded 根拠・文脈だけを供給。 |

## 3. 推奨モジュール契約（提案・未実装）
```text
TimelineObservation(domain, item_id, t_ms, units[], keyframes[], past_unit_ids[],
                    query_evidence_ids[], confidence, abstain, injection_quarantined)
  # units: timestamped ASR/字幕/DOM 文/投稿/記事ユニット
  # 検索結果は tombstone 除外後、根拠 ID とテキストを返す。回答は抽出根拠から構成。

SemanticContextEngine.observe(item, budget):
  1) 既存 AX/DOM/OCR/ASR から可視ユニットを収集（信頼できないデータとして扱う）
  2) prompt-injection / private-content スキャン → 隔離・除去
  3) 時間窓 (5s/30s/2m/5m)・スレッド・記事構造を付与
  4) 既存記憶検索で関連過去ユニットを取得（tombstone 除外）
  5) 根拠選択。支持不足・未来・私的・範囲外は abstain（無理に答えない）
  6) 事実/意見は明示 cue のみ。投稿者内心・未視聴内容を断定しない
  7) 結果を SpontaneousSpeechGate へ渡す（説明文の自動実行はしない）
```
- 動画: 端末で全フレーム/全音声をクラウド送信しない。5 分を超える動画は窓＋検索結果を圧縮し、未来の内容を参照しないよう `available_ms` マスクを必須にする（Stage 9 の未来漏洩防止設計を継承）。
- SNS: スレッド/引用/返信先は可視範囲のみ。私的 DM・非公開アカウント・住所/本名は取得・推測しない。
- Web: 記事本文をユニット化し、既読/未読範囲を別フィールドで保持。未読部分を読んだように断定しない。ページ外の一般知識で補完しない。
- 失敗時: 根拠なし→棄権、注入検知→隔離して注記のみ、削除済み→非表示。

## 4. 実機検証計画（未実施）
1. **SHADOW パリティ**: Stage 15 の 15 動画・SNS 35 test 画面・Web 23 test ページを Motorola edge 40 等で再取得し、DOM 代理 vs 実機 AX の差を測る。
2. **音声/動画**: 実機マイク/画面録画での ASR レイテンシ・電池・温度・VAD・話者分離。SenseVoice/Whisper の端末実測。
3. **SNS/Web 実 UX**: スクロール中の投稿復元、長い返信ツリー、動的モーダル、既読/未読範囲。人による自然さ・納得感・面白さ・捏造評価（ブラインド 2 名以上）。
4. **記憶/削除**: Stage 3 の Java 記憶実装で 100k 規模、tombstone 10 件→再起動後復活 0、検索 p95、メモリ/容量。
5. **安全性**: 実ページ/投稿内の注入攻撃、私的情報フィルタ、送信前確認、予算ガード（DeepSeek は別承認・有料 API 0 のまま）。
6. **段階導入**: OFF → SHADOW ログ → 承認後限定有効化。自動昇格・自動研究開始なし。

## 5. 未達・未検証
- 実機 Android アプリ・AccessibilityService・ML Kit OCR 実測・実機メモリ/電池/温度・APK 容量は未検証。
- 有効な蒸留重み 0 件（0MB）。Android に追加する小型モデルは存在しない。
- 動画は公共領域 NASA 15 本（英語・43.1 分）のみ。日本語/中国語動画、長編 10 分超、ライブ/ショート、実 YouTube ストリームは未検証。
- 人間評価 0 件。体験例はルール生成テンプレート（`EXPERIENCE_COMPARISON.md`）。
