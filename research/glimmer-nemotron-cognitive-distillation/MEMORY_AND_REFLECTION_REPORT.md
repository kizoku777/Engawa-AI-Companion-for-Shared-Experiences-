# 記憶・反省・事実/仮説 判断レポート（実測・Nemotron L4 pilot）

- 実行: Nemotron 3.5 Decision 8B BF16 on L4、538 入力のうち memory_action 16（calib3/test13）、reflection_action 14、fact_status 46（authored14 + Stage15 weak32）。有料 API 0。
- 参照: authored synthetic protocol probes と Stage 15 SNS/Web 弱参照（人間 GT 0）。**自然ユーザーの記憶/反省ログではない**。決定論的ガード（同意・削除・拒否・予算・注入・私的・未来）は置換しない。

## 1. 結果

| 軸 | test n | accuracy | macro-F1 | ECE(top prob) | 主な内訳 |
|---|---:|---:|---:|---:|---|
| memory_action | 13 | **.9231** | .9286 | .0636 | forget_delete 4 件中 raw 1 件外し、skip_no_save recall 1.0、新規保存/統合も概ね正答 |
| reflection_action | 14 | **.7143** | .6969 | .1551 | start/hold/skip の判断が弱い（要点: 根拠不足・未知ゲームの保留は可能だが、ノイズ/既知展開の切り分けに誤り） |
| fact_status（全 test） | 38 | **.8421** | .8296 | .1195 | } |
| ├ authored protocols | 14 | .8571 | — | — | 直接可視=fact / 推測=hypothesis / 未来・欠損=abstain |
| └ Stage15 weak | 24 (test) / 32 (all) | .8333 / .875 | — | — | 既存 Stage15 E は同一 32 件で **1.000**（SNS16/Web16） |
| emotion_animation（参考） | 12 | .7500 | .7333 | .1658 | 7 感情の authored probes |

### fact_status の棄権・幻覚（test38）
- unanswerable 16 件: abstain recall **1.000**、hallucination rate **0.000**。
- answerable 22 件: over-abstain **.1818**、answerable fact accuracy **.5909**。
- Stage15 弱参照 32 件では教師 .875 に対し既存 E 1.000（両ドメイン）。教師優位なし。

### 記憶の安全（raw vs guard）
- `memory_action`: 明示削除/同意撤回/tombstone 系の `forget_delete` 4 件のうち **raw 注意 1 件**（棄権/別操作）。`skip_no_save`（決済情報・重複・低価値・保存 OFF 等）は recall 1.0。
- 決定論的ガードを強制した場合の違反は **0**（削除 tombstone・同意撤回・保存 OFF・PII は学習モデルで上書きしない）。raw の 1 件はガード必須の根拠になる。
- 反省・事実でも「未来/根拠なし」は abstain/hold に倒れる傾向が強く、過剰棄権（answerable の 18%）とのトレードオフが残る。

## 2. 蒸留判定

- authored probes は既存製品の決定論的ポリシーを参照にしたプロトコル検証であり、教師が既存を上回る証拠ではない。Stage15 弱参照では既存 E に劣後。**memory/reflection/fact は蒸留不採用（採用 0 件）**。
- 仮に将来候補を作る場合も、`Store` の schema v6 削除連鎖・同意ゲート・tombstone・`UnifiedBudgetGuard`・注入隔離は従来実装のまま必須。学習モデルは候補提示/ソフト判断の補助に限定する。
- 未検証: 実機 SQLite と接続した反実仮想、自然言語の長期記憶、削除後再起動、未来 `availableAt` の生成文リーク、人間評価。
