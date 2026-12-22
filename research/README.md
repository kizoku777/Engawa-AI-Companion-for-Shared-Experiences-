# Engawa 研究成果一覧

製品コードの正本は [main の engawa/](../engawa/) です。研究は製品への採用や実機・人間評価の成功を意味しません。最新の実装・評価・保留は [開発状況](../engawa/DEVELOPMENT_STATUS.md)、[受入基準](../engawa/SCREEN_UNDERSTANDING_ACCEPTANCE.md)、[自律開発台帳 #31](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/31) を参照してください。

## main に置く研究資料

| 分野 | 成果物 |
| --- | --- |
| 知覚研究 | [perception-lab/](perception-lab/) |
| 自律エンジン | [autonomous-engine/](autonomous-engine/) — [Colab ノートブック](autonomous-engine/notebooks/engawa_autonomous_engine_colab.ipynb)。実験全体: [固定研究コミット](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/c312ee42806d412f05c0827b656fb08cf7183aff) |
| 自発発話ゲート | [spontaneous-speech-gate/](spontaneous-speech-gate/) — [評価](spontaneous-speech-gate/ADOPTION_EVALUATION_REPORT.md)、[再現手順](spontaneous-speech-gate/REPRODUCE.md)、[ハッシュ](spontaneous-speech-gate/SHA256SUMS.txt) |

### 移動後の再現方法

旧 `autonomous-engine/research/autonomous-engine/` と `spontaneous-speech-gate/` を、この `research/` 直下へ移動した。両方の研究ツリーはバイト単位で保持しているため、保存済み評価文書の旧パス表記もそのままである。現在の main から発話ゲートの評価を実行する場合は以下の場所へ移動する（既存 Python 環境・依存は元の再現手順に従う）。

```sh
cd research/spontaneous-speech-gate
python -m unittest discover -s evaluation -p "test_*.py" -v
python evaluation/run_all.py
```

Phase 14 評価ツールは新しいパスを参照する。自律エンジンの研究版 CI は独立研究ブランチの固定コミットを対象とするため変更しない。

## 独立研究ブランチ（固定コミット）

| 分野 | 主な成果 |
| --- | --- |
| 知覚・統合 | [Stage 8](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/7b54684a029d8328b1d730e8ad4a90430cd20ead) / [Stage 9](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/5f157e66d038604e240fdb4d7784d78fe73b2b2c) / [Stage 11 音響](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/1982e0654845d1060439ae1b522c7f50585e5aba) |
| ゲーム理解 | [Stage 10](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/49ce508fc8160b7fcc71752c81117032ec36a24e) / [Stage 10.6](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/1ef4d0d6a30035414ad252c5b254f993da6dccb8) / [Stage 13](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/1fe657842744f77f732b604014f74573f6ad57f3) |
| YouTube・X・Web | [Social/Web Stage 2](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/57f0497054a4c866321190989bf48015d271de26) / [Stage 14](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/af68ccfd19a18fad19790e15ffe33b9396c7e875) / [Stage 15](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/11d09f29699569bfa6390f10826c65078073b22e) |
| 記憶・人格・ユーモア | [共同記憶・人格](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/fa72c5ba7417c2420c35fb9ece9719c6fb4006a8) / [日本語ユーモア](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/481528d1171b97f808e30360b10c8709e6b83cac) / [独立研究監査](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/96346db37eda55df47478f1d707601c7a9d336a8) |
| キャラクター・UX | [Stage 4](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/4b6988a2e7729c2baf5d30d47ee335bb7a397134) / [実描画QA](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/2d8694bc4f4ed5b54b4a0eea9b87905d8e4511c4) |
| 教師モデル | [Glimmer/Nemotron（GPU待ちで未実行）](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/8752da69b68fdc51c150277544507919980119b3) |
| 統合監査 | [独立統合受入監査](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/87a2fd0c6638d011316b5feef523ace2fa4caf0a) |
| PSD立ち絵・感情統合 | [research/psd-emotional-expression-integration](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/ac9f888)（V2独立評価 `fit=98.44%`・`contra=0.00%`・Android 15 31分連続動作検証、`T3ExpressionBridge` 整備） |
| Android 15 デモ動画評価 | [android-demo-video-evaluation/](android-demo-video-evaluation/)（[レポート](android-demo-video-evaluation/DEMO_VIDEO_REPORT.md)・[索引](android-demo-video-evaluation/DEMO_VIDEO_INDEX.md)・[再現手順](android-demo-video-evaluation/REPRODUCE.md) — 全9本 A〜I 実録画・証拠レベル別評価・タイムコード課題報告） |

詳細は [研究履歴](../engawa/RESEARCH_HISTORY.md)、[リポジトリ索引](../engawa/REPOSITORY_INDEX.md)、[全ブランチ](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/branches/all)。独立研究のデータ・重み・評価結果はその研究ブランチに保持し、main に重複コピーしない。未採用のモデルも研究記録として保持する。
