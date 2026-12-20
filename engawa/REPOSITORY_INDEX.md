# リポジトリ・研究索引（2026-12-20）

[現行README](../README.md) · [技術ガイド](TECHNOLOGY.md) · [開発状況](DEVELOPMENT_STATUS.md) · [Phase 15.1 品質回復](PHASE15_1_QUALITY_RECOVERY_REPORT.md)

> **2026-12-20 品質修復:** Issue #21 の Android 15 回帰5件は `fix/phase15-release-reliability` で修正・検証済み（main 未マージ）。研究・新機能・UI・アニメーション候補は引き続き凍結・非統合。全研究成果の索引は下記のまま保持し、製品採用とは区別する。

## ブランチ運用

- **main**：製品・ドキュメントの単一入口。Phase15安全性修正を基準とする。旧main・製品基点・研究履歴を保全する。
- **feature / integration / fix**：個別実装と統合検証。旧PRを順に再マージしない。最新mainから新しい作業ブランチを切る。
- **research / audit / lab**：研究・第三者監査・旧比較試験の再現根拠。mainへ一括マージせず、必要な成果を選抜して統合する。
- 収集時点のブランチは 96 本。作業競合、タグ・成果物、固有研究コミットの喪失を避けるため削除しない。以下の全件一覧は棚卸し時の発見結果であり、全ブランチの固有差分の査読完了を意味しない。

## 主要な現在地（固定コミット）

| 状態 | ブランチ・固定成果 | 要点 |
| --- | --- | --- |
| 製品基準 | [fix/phase14-privacy-persistence](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/a30a2b817def9eb6842e1ba6017395c5aeff7b8b) (`a30a2b8`) | Phase15：645 JVM、12 privacy/25 fault、kill/restart。既定LEGACY。 |
| 品質修復（レビュー待ち・main未マージ） | [fix/phase15-release-reliability](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/39e8cb0) (`39e8cb0`、基点 `147f6db`) | Issue #21 の5件根本修正。JVM 647、Android 15 全回帰64成功/0失敗/10既存skip、privacy 12/12、fault 25/25、kill/restart、31分ソーク。署名・実機・mainマージ・公開は未実施（[レポート](PHASE15_1_QUALITY_RECOVERY_REPORT.md)）。 |
| 先行統合 | [integration/phase14-unified-companion](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/9b9745e) (`9b9745e`) | 623 JVM、24 emulator、Hybrid候補・SHADOW |
| 研究・移植済みの一部 | [feature/spontaneous-speech-policy-distillation](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/5f7cd87) (`5f7cd87`) | 独立合成F1 .8325、SHADOW契約、候補は未解禁 |
| 研究・仕様 | [feature/stage8-android-integration-spec](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/71f58df) (`71f58df`) | 33モデル変換物等の採否・22特徴写像 |
| 独立監査 | [research/continuous-independent-audit](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/505e3eb) (`505e3eb`) | 13件、High3はPhase15で再現プローブ修正 |
| 独立監査 | [research/runtime-reliability-replay](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/23bd0be) (`23bd0be`) | 23/25→Phase15修正後25/25 |
| 独立監査 | [research/astra-phase15-independent-review](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/96346db) (`96346db`) | 304合成場面、記憶・ユーモア・人格の問題発見 |
| 候補・CPU研究 | [research/personality-shared-memory-lab](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/83cbfe0) (`83cbfe0`) | 階層記憶・忘却・内輪ネタ・考察・人格、合成評価 |
| 候補・CPU研究 | [research/personality-shared-memory-gpu-lab](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/fa72c5b) (`fa72c5b`) | GPU割当不可、大型教師未実施。CPU pilot＋小型モデル |
| 研究完遂・精度重大未達 | [research/active-perception-stage8](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/7b54684) (`7b54684`) | 統合6/6 run、低recall/高誤発火 |
| 研究完遂・一部目標達成 | [research/stage9-integrated-perception](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/5f157e6) (`5f157e6`) | 12目標中5達成・1部分・6未達、L4 5.38CU |
| 研究完遂・汎化未達 | [research/stage10-game-understanding](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/49ce508) (`49ce508`) | 未知タイトルでframe-diffが最良、GPU割当不可 |
| 進行中・最終未確認 | [research/stage11-acoustic-understanding](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/c928a17) (`c928a17`) | 取得時点Phase1、最終成果待ち |
| 候補・合成研究 | [research/stage12-japanese-humor](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/481528d) (`481528d`) | 日本語ユーモアの候補・拒否/反復ガード、人間評価なし |
| 連続描画候補 | [feature/character-animation-engine-v2](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/90c312c) (`90c312c`) | 664 JVM報告、ブラウザ試作、基点はPhase14。Phase15未統合 |
| 連続描画候補 | [research/character-visual-consistency-stage4](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/4b6988a) (`4b6988a`) | 4,508実描画フレーム、7問題修正、Android未移植 |
| 未統合・凍結 | [feature/portable-character-animation](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/5b66cfe) (`5b66cfe`) | Stage4 Method G + V2 パック描画の研究候補。品質修復中は製品非統合・凍結保持（パック素材/ツールはAPK非同梱） |

参考：Phase12 `b7cb0f6`（553 JVM、身体性と30分エミュレータ）、Phase13 `7058105`（認知初版）、`4e84057` / `eb378c5`（並列統合）、Phase14は後者から重複排除・校正、Phase15はその後のプライバシー修正。旧評価タグを改変しない。

## リリース運用

公開一覧で確認した旧版：v0.3.1-preview、v0.4.0-preview、v0.5.0-preview、v0.5.1-preview。最後の v0.5.1-preview（`1bf2881`）は旧版からのアップグレード試験がAPKを取得するため必ず保持する。旧3件はRelease削除対象として合意済み。削除操作は実行結果を別途確認し、Gitタグ/コード/歴史成果を保持。新たな0.6リリースの公開は署名・実機・権利条件の確認後。

## 全ブランチ棚卸し

| ブランチ | 区分 |
| --- | --- |
| [`audit/cognition-b88d60d-20261218`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/audit/cognition-b88d60d-20261218) | 独立研究・監査履歴（採用は個別判断） |
| [`audit/cognition-stage2-b88d60d`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/audit/cognition-stage2-b88d60d) | 独立研究・監査履歴（採用は個別判断） |
| [`audit/cognition-stage3-independent`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/audit/cognition-stage3-independent) | 独立研究・監査履歴（採用は個別判断） |
| [`chore/engawa-branding`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/chore/engawa-branding) | 開発系列・履歴（固有差分は個別検査） |
| [`docs/engawa-overview-20261220`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/docs/engawa-overview-20261220) | 過去文書スナップショット |
| [`feature/character-animation-engine`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/feature/character-animation-engine) | 開発系列・履歴（固有差分は個別検査） |
| [`feature/character-animation-engine-v2`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/feature/character-animation-engine-v2) | 連続描画候補 |
| [`feature/character-life`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/feature/character-life) | 開発系列・履歴（固有差分は個別検査） |
| [`feature/companion-intelligence`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/feature/companion-intelligence) | 開発系列・履歴（固有差分は個別検査） |
| [`feature/daily-life`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/feature/daily-life) | 開発系列・履歴（固有差分は個別検査） |
| [`feature/deepseek-vision`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/feature/deepseek-vision) | 開発系列・履歴（固有差分は個別検査） |
| [`feature/engawa-veranda`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/feature/engawa-veranda) | 開発系列・履歴（固有差分は個別検査） |
| [`feature/experience-lab`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/feature/experience-lab) | 開発系列・履歴（固有差分は個別検査） |
| [`feature/integrated-cognition`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/feature/integrated-cognition) | 開発系列・履歴（固有差分は個別検査） |
| [`feature/judgement-and-stability`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/feature/judgement-and-stability) | 開発系列・履歴（固有差分は個別検査） |
| [`feature/narrative-memory`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/feature/narrative-memory) | 開発系列・履歴（固有差分は個別検査） |
| [`feature/one-tap`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/feature/one-tap) | 開発系列・履歴（固有差分は個別検査） |
| [`feature/perception-integration`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/feature/perception-integration) | 開発系列・履歴（固有差分は個別検査） |
| [`feature/phase8-autonomous-engine`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/feature/phase8-autonomous-engine) | 開発系列・履歴（固有差分は個別検査） |
| [`feature/phase8-integration`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/feature/phase8-integration) | 開発系列・履歴（固有差分は個別検査） |
| [`feature/phase8-memory`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/feature/phase8-memory) | 開発系列・履歴（固有差分は個別検査） |
| [`feature/phase9-cognition`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/feature/phase9-cognition) | 開発系列・履歴（固有差分は個別検査） |
| [`feature/phase10-integrated-companion`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/feature/phase10-integrated-companion) | 開発系列・履歴（固有差分は個別検査） |
| [`feature/phase11-research-integration`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/feature/phase11-research-integration) | 開発系列・履歴（固有差分は個別検査） |
| [`feature/phase12-personal-companion`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/feature/phase12-personal-companion) | 開発系列・履歴（固有差分は個別検査） |
| [`feature/phase13-cognitive-companion`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/feature/phase13-cognitive-companion) | 開発系列・履歴（固有差分は個別検査） |
| [`feature/quiet-company`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/feature/quiet-company) | 開発系列・履歴（固有差分は個別検査） |
| [`feature/shared-audio`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/feature/shared-audio) | 開発系列・履歴（固有差分は個別検査） |
| [`feature/shared-life`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/feature/shared-life) | 開発系列・履歴（固有差分は個別検査） |
| [`feature/spontaneous-speech-policy-distillation`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/feature/spontaneous-speech-policy-distillation) | 研究・移植済みの一部 |
| [`feature/stage8-android-integration-spec`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/feature/stage8-android-integration-spec) | 研究・仕様 |
| [`feature/visual-ui-overhaul`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/feature/visual-ui-overhaul) | 開発系列・履歴（固有差分は個別検査） |
| [`feature/webp-mascot`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/feature/webp-mascot) | 開発系列・履歴（固有差分は個別検査） |
| [`fix/phase14-privacy-persistence`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/fix/phase14-privacy-persistence) | 製品基準 |
| [`integration/engawa-experience`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/integration/engawa-experience) | 開発系列・履歴（固有差分は個別検査） |
| [`integration/phase13-embodied-speech-gate`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/integration/phase13-embodied-speech-gate) | 開発系列・履歴（固有差分は個別検査） |
| [`integration/phase13-embodied-speech-gate-2`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/integration/phase13-embodied-speech-gate-2) | 開発系列・履歴（固有差分は個別検査） |
| [`integration/phase14-unified-companion`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/integration/phase14-unified-companion) | 先行統合 |
| [`integration/veranda-shared-life`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/integration/veranda-shared-life) | 開発系列・履歴（固有差分は個別検査） |
| [`lab/check-upgrade`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/lab/check-upgrade) | 旧比較・CI・配布試験（保全） |
| [`lab/deepseek-check`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/lab/deepseek-check) | 旧比較・CI・配布試験（保全） |
| [`lab/engawa-signing`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/lab/engawa-signing) | 旧比較・CI・配布試験（保全） |
| [`lab/publish-040`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/lab/publish-040) | 旧比較・CI・配布試験（保全） |
| [`lab/publish-050`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/lab/publish-050) | 旧比較・CI・配布試験（保全） |
| [`lab/publish-051`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/lab/publish-051) | 旧比較・CI・配布試験（保全） |
| [`lab/rapid-control`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/lab/rapid-control) | 旧比較・CI・配布試験（保全） |
| [`lab/rapid-visual`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/lab/rapid-visual) | 旧比較・CI・配布試験（保全） |
| [`lab/run-after`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/lab/run-after) | 旧比較・CI・配布試験（保全） |
| [`lab/run-before`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/lab/run-before) | 旧比較・CI・配布試験（保全） |
| [`lab/run-before2`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/lab/run-before2) | 旧比較・CI・配布試験（保全） |
| [`lab/run-fast`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/lab/run-fast) | 旧比較・CI・配布試験（保全） |
| [`lab/run-grounded`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/lab/run-grounded) | 旧比較・CI・配布試験（保全） |
| [`lab/run-grounded-small`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/lab/run-grounded-small) | 旧比較・CI・配布試験（保全） |
| [`lab/run-opinion`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/lab/run-opinion) | 旧比較・CI・配布試験（保全） |
| [`lab/run-personal`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/lab/run-personal) | 旧比較・CI・配布試験（保全） |
| [`lab/run-recheck`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/lab/run-recheck) | 旧比較・CI・配布試験（保全） |
| [`lab/run-reference`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/lab/run-reference) | 旧比較・CI・配布試験（保全） |
| [`lab/run-scene`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/lab/run-scene) | 旧比較・CI・配布試験（保全） |
| [`lab/run-viewer`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/lab/run-viewer) | 旧比較・CI・配布試験（保全） |
| [`main`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/main) | 製品・案内 |
| [`prototype/pc-companion-bridge`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/prototype/pc-companion-bridge) | 別プロトタイプ・未採用 |
| [`research/active-perception-stage8`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/active-perception-stage8) | 研究完遂・精度重大未達 |
| [`research/android-runtime-efficiency`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/android-runtime-efficiency) | 独立研究・監査履歴（採用は個別判断） |
| [`research/astra-phase15-independent-review`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/astra-phase15-independent-review) | 独立監査 |
| [`research/autonomous-engine`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/autonomous-engine) | 独立研究・監査履歴（採用は個別判断） |
| [`research/character-visual-consistency-lab`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/character-visual-consistency-lab) | 独立研究・監査履歴（採用は個別判断） |
| [`research/character-visual-consistency-stage2`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/character-visual-consistency-stage2) | 独立研究・監査履歴（採用は個別判断） |
| [`research/character-visual-consistency-stage3`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/character-visual-consistency-stage3) | 独立研究・監査履歴（採用は個別判断） |
| [`research/character-visual-consistency-stage4`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/character-visual-consistency-stage4) | 連続描画候補 |
| [`research/cognitive-context-compiler`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/cognitive-context-compiler) | 独立研究・監査履歴（採用は個別判断） |
| [`research/cognitive-intelligence-lab`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/cognitive-intelligence-lab) | 独立研究・監査履歴（採用は個別判断） |
| [`research/continuous-cognition-lab`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/continuous-cognition-lab) | 独立研究・監査履歴（採用は個別判断） |
| [`research/continuous-cognition-stage2`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/continuous-cognition-stage2) | 独立研究・監査履歴（採用は個別判断） |
| [`research/continuous-cognition-stage3`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/continuous-cognition-stage3) | 独立研究・監査履歴（採用は個別判断） |
| [`research/continuous-independent-audit`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/continuous-independent-audit) | 独立監査 |
| [`research/dynamic-world-belief-lab`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/dynamic-world-belief-lab) | 独立研究・監査履歴（採用は個別判断） |
| [`research/embodied-intelligence-lab`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/embodied-intelligence-lab) | 独立研究・監査履歴（採用は個別判断） |
| [`research/end-to-end-experience-lab`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/end-to-end-experience-lab) | 独立研究・監査履歴（採用は個別判断） |
| [`research/episodic-memory-relationship`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/episodic-memory-relationship) | 独立研究・監査履歴（採用は個別判断） |
| [`research/episodic-memory-stage2`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/episodic-memory-stage2) | 独立研究・監査履歴（採用は個別判断） |
| [`research/independent-quality-lab`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/independent-quality-lab) | 独立研究・監査履歴（採用は個別判断） |
| [`research/integrated-real-world-stage5`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/integrated-real-world-stage5) | 独立研究・監査履歴（採用は個別判断） |
| [`research/long-video-teacher-lab`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/long-video-teacher-lab) | 独立研究・監査履歴（採用は個別判断） |
| [`research/multimodal-stage7`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/multimodal-stage7) | 独立研究・監査履歴（採用は個別判断） |
| [`research/perception-lab`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/perception-lab) | 独立研究・監査履歴（採用は個別判断） |
| [`research/perception-stage6`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/perception-stage6) | 独立研究・監査履歴（採用は個別判断） |
| [`research/personality-conversation-lab`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/personality-conversation-lab) | 独立研究・監査履歴（採用は個別判断） |
| [`research/personality-shared-memory-gpu-lab`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/personality-shared-memory-gpu-lab) | 候補・CPU研究 |
| [`research/personality-shared-memory-lab`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/personality-shared-memory-lab) | 候補・CPU研究 |
| [`research/phase7-restore`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/phase7-restore) | 独立研究・監査履歴（採用は個別判断） |
| [`research/real-world-cognition-stage4`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/real-world-cognition-stage4) | 独立研究・監査履歴（採用は個別判断） |
| [`research/runtime-reliability-replay`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/runtime-reliability-replay) | 独立監査 |
| [`research/stage9-integrated-perception`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/stage9-integrated-perception) | 研究完遂・一部目標達成 |
| [`research/stage10-game-understanding`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/stage10-game-understanding) | 研究完遂・汎化未達 |
| [`research/stage11-acoustic-understanding`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/stage11-acoustic-understanding) | 進行中・最終未確認 |
| [`research/stage12-japanese-humor`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/research/stage12-japanese-humor) | 候補・合成研究 |

## 参照情報

[旧 main のPR依存関係](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/4a61653882805e7526fa840fd94554c04d16cf7c/engawa/DEVELOPMENT_STATUS.md) · [過去研究メモ](RESEARCH_HISTORY.md) · [ライブPR一覧](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pulls) · [Issue一覧](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues) · [リリース一覧](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/releases)。
