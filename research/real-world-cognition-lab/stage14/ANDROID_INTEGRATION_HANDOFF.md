# Android 統合ハンドオフ（Stage 14）

本 Stage は研究専用で、製品コード（`engawa/`, `autonomous-engine/` 等）・`main` は変更していない。
既存 Engawa のコンポーネントを再利用し、追加するのは小さな純 Java 実装と設定のみとする。

## 1. 再利用する既存コンポーネント（再実装しない）

| 既存 | 用途 | 備考 |
|---|---|---|
| `ScreenAccess.java`（AccessibilityService） | 画面ノード・フォアグラウンド判定・ML Kit OCR 呼び出し | 方式 A（構造）と OCR の入口 |
| ML Kit `text-recognition-japanese` / `-chinese` 16.0.1 | オンデバイス OCR | 維持。研究の tesseract.js / RapidOCR は製品に載せない |
| `ScreenChangeAnalyzer.java` | 画面変化種別（STATIC/HUD/SUBTITLE/SCROLL/SCENE_CUT） | スクロール・変化検出 |
| `Prompts.java` L19 / `AutonomyPersona.java` L73 | 画面・画像・記憶は信頼できない参考データ | 注入対策の基準（維持） |
| `AutonomyPerception.java` L40–47 `INJECTION` | 画面内の注入文字列隔離 | そのまま利用 |
| `ApiCostGate.java` / `UsageBudget.java` / `CloudConsent.java` | API 呼び出し判断・予算・同意 | 5 分類ルーティングの実装先 |
| `TruthMaintenanceLayer.java` / `Rules.java` / `PerceptionRules.java` | 主張と観測の分離・維持・削除契約 | 矛盾検出トリガに利用 |
| Stage 3 検索（BM25/ハイブリッド・軽量リランカー）・`CompanionMemory` | 記憶検索・永続化 | 再実装しない |
| Phase 15 削除・同意・停止契約 | プライバシー | 維持 |

## 2. Stage 14 で追加候補となる小型モジュール（すべて 10MB 以下・純 Java 可能）

| モジュール案 | 入力 | 出力 | サイズ | 状態（研究結果に基づく） |
|---|---|---|---:|---|
| `S14LayoutRoles` | OCR 行（テキスト・bbox・信頼度） | 行ロール（headline/body/chrome）・見出し候補 | 0 MB（規則） | 採用候補。OCR エンジン（ML Kit）での再計測が必要 |
| `S14HeadlineSelector` | OCR 行の 10 特徴 | 各行の見出しスコア | <1 KB（LR）/ 2KB（MLP8） | **不採用（実測）**: site-disjoint eval 34 ページで既存ルール C を上回れず（RapidOCR ルール .294 vs LR .265 / MLP8 .294 [p=1.0]、tesseract ルール .324 vs LR .147 [p=.031 悪化] / MLP8 .294）。モデルは `models/` に研究記録としてのみ存在 |
| `S14AttrScorer` | 字幕抜粋と候補タイトルの語彙特徴 7 個 | 候補スコア | <1 KB | **不採用（実測）**: 教師（text-only Qwen3-VL-2B）は eval 1.000（9/9）だが、教師ラベル学習の tiny logistic 学生は eval .333 で語彙ルール .333 と同等（学習 9 問のみ）。必要時はテキストのみでクラウド委譲 |
| `S14BodyDedupe` | 抽出後本文 | SimHash 64bit + ハミング距離 | 0 MB | 採用候補。**本文抽出後に適用**（画面 OCR 全体は共通 chrome で誤検出） |
| `S14DelegationRouter` | ローカル確信度・矛盾フラグ・予算・同意 | local_only / text / image1 / multi_image / silent | 0 MB（規則） | 採用候補（`DEEPSEEK_DELEGATION_REPORT.md` の分業設計） |

**入れないもの**: オンデバイス VLM/LLM の常駐（Qwen3-VL 等は教師・オフライン専用）、OmniParser 同梱、RapidOCR/PaddleOCR ランタイムの追加、
独自 OCR エンジンの再実装（既存 ML Kit を維持）、tesseract.js（研究専用）、および教師に負けたモデル・既存ルール未満のモデル。

## 3. 推論フロー（端末内 → 必要時のみ DeepSeek）

```
1. ScreenAccess（Accessibilityノード）+ ML Kit OCR（または WebView DOM がある場合のみ DOM テキスト）
2. S14LayoutRoles: OCR 行から見出し・本文段落・ナビ/広告候補を分離（規則 + 採用時のみ S14HeadlineSelector）
3. S14BodyDedupe: 抽出後本文の SimHash で重複投稿・再表示・スクロール重複を抑制
4. 記憶検索: Stage 3 BM25/ハイブリッド + 軽量リランカーで関連記憶を取得（出典・時刻・削除状態を保持）
5. 注入隔離: `INJECTION` 正規表現で画面内の命令文を隔離し、記憶・プロンプトへ入れない
6. S14DelegationRouter: 確信度・矛盾・画像必要性・予算・同意から 5 分類を決定
7. DeepSeek 経路（必要時のみ）: テキスト/IP は既存 DeepSeek プロトコル、画像は同意済みの縮小画像 1 枚を基本
8. 応答・記憶: 出典と観測/推測の区別を維持し、拒否・削除契約に従って保存/削除
```

## 4. パリティ・テスト要件
- 小型モデルを採用する場合: `models/` の JSON/NPZ と同形式の純 Java 実装を用意し、パリティベクトルで最大確率差 < 0.01 を確認する（研究 Python 実装との一致）。
- 画面見出し・広告分離・注入隔離・重複除去・予算上限について、研究の `results/` と同じ指標で回帰テストを用意する。
- 既存の JVM テスト（Stage 12 等）・Android 実機テストを壊さない。製品の数値表示は DOM 弱ラベル／authored ラベルに対する研究値であり、実機の成功率として表示しない。

## 5. 統合順序（提案・未実施）
1. PR-1: ルール層のみ（LayoutRoles・BodyDedupe・DelegationRouter のフラグ OFF 既定）＋評価ログ（生テキスト送信なし）。
2. PR-2: ML Kit OCR の bbox を用いた研究再評価（tesseract.js / RapidOCR の数値をそのまま製品判断に使わない）。
3. PR-3: 教師比較・蒸留で既存ルールを上回った小型モデルのみ ON。パリティ・レイテンシ実測後に限定ロールアウト。
4. PR-4: DeepSeek 分業の SHADOW 運用（送信は既存同意・予算ゲート配下、テキスト優先）。
