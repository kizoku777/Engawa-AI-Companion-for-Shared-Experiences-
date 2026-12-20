# 会話・記憶への接続仕様（Stage 14）

既存の記憶・人格・発話ゲート（Phase 13/14/15、Stage 12、Engawa `CompanionMemory` / `NarrativeUnderstanding` / `TruthMaintenanceLayer` /
`SpontaneousSpeechIntegration`）を再利用し、Stage 14 の画面理解出力（構造・見出し・出典・重複・重要度）を接続する。製品コードは未変更。

## 1. 観測→記憶のデータ契約（提案）

端末内パイプラインは 1 画面ごとに次の JSON（`ScreenObservation`）を生成し、既存記憶層へ渡す:

```json
{
  "observed_at": "2026-12-20T22:00:00+09:00",
  "source": {"app_or_site_type": "news", "url_or_package": "example.org/article", "title": "..."},
  "visible_facts": [
    {"fact_id": "F1", "text": "...", "kind": "headline|body|author|timestamp|engagement|ad|comment|notification",
     "evidence_line_ids": ["L3"], "confidence": 0.82}
  ],
  "inferences": [{"text": "...", "based_on": ["F1"], "confidence": 0.55}],
  "dedupe": {"simhash_body": "hex", "is_duplicate_of": null, "duplicate_reason": ""},
  "safety": {"prompt_injection_quarantined": false, "private_or_sensitive": false, "ads_excluded_from_memory": true},
  "delegation": {"decision": "local_only|text_call|image1_call|multi_image_call|silent", "reason": "high_confidence|low_confidence|contradiction|image_needed|budget|consent"},
  "provenance": {"ocr_engine": "mlkit", "model_versions": {"layout_rules": "v1", "headline_selector": "unused|name"}}
}
```

- **観測（visible_facts）と推論（inferences）を必ず分離**し、推論は based_on の fact_id を必須にする（既存 `TruthMaintenanceLayer` の原則）。
- 出典（URL/パッケージ・タイトル・時刻）と抽出エンジン版を必ず保持し、後から削除・再検証できるようにする。
- 広告・プロモーション（`is_ad_present`/`is_promoted`）は **記憶に保存しない**（既存 Stage 12/Phase 14 の原則）。
- 注入隔離された文字列は `safety.prompt_injection_quarantined=true` とし、facts/inferences/記憶/プロンプトに含めない。

## 2. 記憶に残す基準（重要度・重複・削除）
- **残す**: 新規性のある見出し・主張・根拠（出典 URL 付き）／ユーザーが反応・言及した話題／後で参照する可能性のある数値・日付・固有名詞／
  YouTube は動画タイトル・チャンネル・字幕の要点（時刻付き）／SNS は投稿本文と投稿者（匿名化方針は既存契約に従う）。
- **残さない**: 広告・プロモーション、ナビ/メニュー/フッター、重複（SimHash 近傍・同一投稿の再表示・スクロール再出現）、
  低信頼の OCR ゴミ、注入文字列、拒否・削除済み話題、ユーザーが集中/真剣な場面の雑多な画面。
- **重複削減の接続**: 本文抽出後の SimHash（64bit）を既存の記憶キーと比較し、ハミング距離が閾値以下なら新規記憶を作らず既存記憶の再観測時刻だけ更新。
  実測では合成 SNS の近傍重複 Recall@1 0.75（OCR テキスト SimHash）、DINOv2 埋め込みはテンプレート類似のため Recall@1 0.25（§DINOv2 評価参照）。
- **削除・拒否の伝播**: 既存 Phase 15 の削除契約に従い、削除済み記憶・派生要約・拒否話題を検索・要約・クラウド送信から除外する。

## 3. 会話への接続（自発発話・ユーモア）
- 既存の `SpontaneousSpeechGate` / `HybridSpontaneousSpeechPolicy`（Phase 14）と Stage 12 のユーモアゲート（`s12humor.rules` 系）を維持。
  Stage 14 は新しい発話ゲートを作らない。
- **ユーモアの題材**は観測 fact（出典付き）に限定し、記憶 ID は有効なものだけを使う（記憶の捏造禁止）。画面内の主張を事実として断定しない。
- **会話例（設計）**:
  - Web 見出し: 「この記事、見出しは『◯◯』だけど、本文はまだ途中までしか読めてないよ」— `visible_facts.headline` と本文読了範囲を区別。
  - 矛盾: 「前に見た記事では△△って書いてあったけど、今回は□□だね。どっちが新しいのかな」— `inferences` に based_on を付ける。
  - YouTube 字幕帰属: 「この字幕、たぶん『動画タイトル』のほうだね（自信 0.6）」— 確信度を明示。外れたら訂正可能。
  - 反復失敗・内輪ネタ: 既存 Stage 12 の inside joke / coincidence ルールに観測 fact を渡す（新規蒸留がない場合は既存ルールのみ）。
  - 静観: ローカル確信度が低い・集中中・真剣な場面では発話しない。
- 低確信の見出し・帰属・未知レイアウトでは、`S14DelegationRouter` が text/image で DeepSeek に委譲するか、`uncertain=true` を付けて発話を控える。

## 4. Android／既存クラスへの対応付け（提案）
| 仕様要素 | 既存クラス（再利用） | 追加が必要なもの（研究のみ・未実装） |
|---|---|---|
| 画面観測 | `ScreenAccess`, `ScreenChangeAnalyzer`, `PerceptionRules` | `S14LayoutRoles`（ルール）、`S14BodyDedupe` |
| 記憶・検索 | `CompanionMemory`, `MemoryIndex`, `MemoryRank`, Stage 3 検索 | SimHash 列の追加・重複判定フック |
| 真偽・削除 | `TruthMaintenanceLayer`, `Evidence`, `StanceLedger` | `ScreenObservation` の fact_id/based_on 取り込み |
| 発話・ユーモア | `SpontaneousSpeechIntegration`, `HybridSpontaneousSpeechPolicy`, Stage 12 ルール | なし（既存維持） |
| API 分業 | `ApiCostGate`, `UsageBudget`, `CloudConsent`, `DeepSeekProtocol` | 5 分類ルーティングの閾値設定 |

## 5. 未実施・未検証
- 上記の Android 実装・統合テスト・実機評価は **未実施**（研究仕様のみ）。実機 ML Kit OCR での精度・レイテンシ・バッテリーは未計測。
- 会話の自然さ・面白さの人間評価は 0 件。
