# UPSTREAM_EXECUTION_REPORT — Stage A4 OSS-First（実行と監査の分離）

- 日付: 2026-12-22 JST
- 原則: L0-L1（存在・コード・ライセンス確認）、L2-L7（構築・公式実行・独立再現・Engawa適応・比較・Android候補）を区別。**今回新規にL3以降を実行したOSSはまだない**（既存Stage A2のTalkMatrix/Distilabel実行結果のみ保持）。
- 実照会: GitHub APIで18リポジトリのlicense/default_branch/archived/pushed_atを取得（`oss_repo_audit_20261222.json`）。結果は `OSS_REPRODUCTION_MATRIX.md`。
- 利用可能候補（ライセンス明確）: MaAI-Kyoto/MaAI (MIT), ErikEkstedt/VoiceActivityProjection (MIT), pipecat-ai/smart-turn (BSD-2), livekit/agents (Apache-2.0), sbintuitions/DuplexCascade (MIT), Soul-AILab/SoulX-Duplug (Apache-2.0), llm-jp/kaburi-tts (Apache-2.0; TTS本体ではなく分割/相槌参照), llm-jp/full-duplex-bench-ja (Apache-2.0), takamichi-lab/Multi-e-SportsCommentaryDataset (MIT; データ権利は別確認), moeru-ai/airi (MIT), FORIFOR/jev-vtuber-studio (MIT), showlab/videollm-online (Apache-2.0コード、重みgated別確認)。
- 使用不可/保留: showlab/livecc (license None), FreedomIntelligence/LoopSpeech (license None), sarulab-speech/DuplexChat (NOASSERTION), Open-LLM-VTuber (NOASSERTION), DanielLin94144/Full-Duplex-Bench (NOASSERTION), AnthropomorphicIntelligence/Proact-VL (GitHub 404)。これらはコード/重み/データを学習・蒸留に不使用。
- Stage A2/A3既存実行: TalkMatrix (MIT) objective関数import実行、Distilabel (Apache-2.0) Pipeline実行、DialogLab/Sotopiaは概念再現のみ、LiveCC/CharacterBenchは監査のみ。詳細 `stage_a2/UPSTREAM_REPRODUCTION_REPORT.md`, `stage_a3/OSS_REPRODUCTION_REPORT.md`。
- 次の再現計画（L2→L5）: CPUで可能な `llm-jp/full-duplex-bench-ja` / `pipecat-ai/smart-turn` / `MaAI` / `full-duplex-bench` 系のリポジトリ構造とLICENSE原文を先に確認→依存導入→小型テスト→独立評価。GPU学習データ・音声・動画の権利は個別確認。arXiv ID 2606.13322等はAPI TLS失敗のため未独立確認。
