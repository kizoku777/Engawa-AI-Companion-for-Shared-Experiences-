# OSS_REPRODUCTION_MATRIX — Stage A4 OSS-First監査（2026-12-22）

- 監査方法: GitHub API `repos/{owner}/{repo}` を2026-12-22に実照会し、license/default_branch/archived/pushed_atを記録（`oss_repo_audit_20261222.json`）。コード・重み・データ・生成物・蒸留許可は別監査。
- 段階: L0存在/出典、L1論文/コード/ライセンス確認、L2上流環境構築、L3公式実装実行、L4独立ベンチ再現、L5 Engawa適応実験、L6既存方式比較、L7 Android軽量化/統合候補。
- 注意: 以下は **L0/L1の実照会結果** が中心。L2以降を未実行のまま「再現済み」と書かない。arXiv IDはTLS検証失敗のため独立確認未了（未検証仮説として扱う）。

## 1. GitHub候補のライセンス実測（2026-12-22）
| 候補 | GitHub license (API) | pushed_at | 現段階 | 判定・制約 |
|---|---|---|---|---|
| `showlab/livecc` | **None**（LICENSEなし） | 2025-10-29 | L0/L1監査のみ | コード利用不可扱い（Stage A2同様）。重み/コードのライセンス分離。 |
| `showlab/videollm-online` | Apache-2.0 | 2025-11-26 | L0/L1監査のみ | 重みはgated/Llama系の別確認要。 |
| `AnthropomorphicIntelligence/Proact-VL` | **404 Not Found** | - | L0未確認 | リポジトリ名/所有者を再確認。未検証仮説。 |
| `MaAI-Kyoto/MaAI` | MIT | 2026-11-28 | L0/L1監査 | ターン制御・間合い候補。 |
| `ErikEkstedt/VoiceActivityProjection` | MIT | 2024-05-29 | L0/L1監査 | VAP候補。 |
| `pipecat-ai/smart-turn` | BSD-2-Clause | 2026-11-09 | L0/L1監査 | ターン終了判定候補。 |
| `livekit/agents` | Apache-2.0 | 2026-12-22 | L0/L1監査 | エージェント基盤・発話制御候補。 |
| `sbintuitions/DuplexCascade` | MIT | 2026-03-24 | L0/L1監査 | full-duplex候補。 |
| `FreedomIntelligence/LoopSpeech` | **None** | 2026-08-24 | L0/L1監査のみ | コード利用不可扱い。 |
| `Soul-AILab/SoulX-Duplug` | Apache-2.0 | 2026-07-17 | L0/L1監査 | 発話分割/相槌候補。 |
| `llm-jp/kaburi-tts` | Apache-2.0 | 2026-09-09 | L0/L1監査 | TTS本体ではなく発話分割/相槌スケジューリングの参照に限定。 |
| `sarulab-speech/DuplexChat` | **NOASSERTION** | 2026-07-05 | L0/L1監査のみ | ライセンス原文確認まで学習・蒸留不使用。 |
| `takamichi-lab/Multi-e-SportsCommentaryDataset` | MIT | 2026-12-05 | L0/L1監査 | 実況データセット候補。音声/動画権利は別確認。 |
| `llm-jp/full-duplex-bench-ja` | Apache-2.0 | 2026-12-16 | L0/L1監査 | 日本語full-duplex評価候補。 |
| `DanielLin94144/Full-Duplex-Bench` | **NOASSERTION** | 2026-11-21 | L0/L1監査のみ | ライセンス原文確認まで不使用。 |
| `moeru-ai/airi` | MIT | 2026-12-22 | L0/L1監査 | AIコンパニオン実装参照。 |
| `Open-LLM-VTuber/Open-LLM-VTuber` | **NOASSERTION** | 2026-05-15 | L0/L1監査のみ | ライセンス原文確認まで不使用。 |
| `FORIFOR/jev-vtuber-studio` | MIT | 2026-10-19 | L0/L1監査 | VTuber実装参照。 |

- 既存Engawa研究との関係: `showlab/livecc` コード不可・`VideoLLM-online` 未実行・`CharacterBench/Judge` ライセンス未記載はStage A2/A3から継続して不採用/監査のみ。Stage A2のTalkMatrix (MIT)・Distilabel (Apache-2.0) 上流実行結果は保持。Sotopia/DialogLabは概念再現のみ。
- 未確認の論文ID: `2606.13322`, `2603.02655`, `2512.14085`, `2609.07200`, `2611.24086`, `2510.18014` はarXiv API照会が証明書検証エラーで失敗したため、**未独立確認**。重複候補・誤IDの可能性を含めL0から再確認する。
- 次段（L2–L5候補、要実行）: `MaAI-Kyoto/MaAI`, `pipecat-ai/smart-turn`, `llm-jp/full-duplex-bench-ja`, `takamichi-lab/Multi-e-SportsCommentaryDataset`, `moeru-ai/airi`, `FORIFOR/jev-vtuber-studio`。各上流のREADME/LICENSE原文・必要依存・データ許諾を確認後、CPU可能なものから小規模再現する。GPU/データ利用許諾不明なものは学習に使わない。
- 再現コマンド例: `python -X utf8 research/multi-character-dialogue/scripts/../ -c ...`（個別上流スクリプトは次段で追加）。証跡: `oss_repo_audit_20261222.json`、`UPSTREAM_EXECUTION_REPORT.md`。
