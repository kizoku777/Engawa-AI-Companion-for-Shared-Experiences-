# Engawa 研究成果一覧

製品コードの正本は [main の engawa/](../engawa/) です。研究は製品への採用や実機・人間評価の成功を意味しません。最新の実装・評価・保留は [開発状況](../engawa/DEVELOPMENT_STATUS.md)、[受入基準](../engawa/SCREEN_UNDERSTANDING_ACCEPTANCE.md)、[自律開発台帳 #31](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/31) を参照してください。

## 2026-12-22 更新　掛け合いと立ち絵の研究

いずれも main 未統合。下のリンクは評価時点のコミットに固定しています。

### 複数キャラクターのゲーム実況

- [Stage A3](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/e9a630e2dcc29c90dbf317ae4f5e82f0d936f90f/research/multi-character-dialogue/stage_a3/FINAL_REPORT.md) では、二人の話者が直近の発言、未解決の質問、共有記憶を参照します。次の発言をまとめて用意し、プレイヤーの割り込みや場面転換で古くなった台詞を取り消す方法を検討しています。
- [実時間デモ](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/e9a630e2dcc29c90dbf317ae4f5e82f0d936f90f/research/multi-character-dialogue/stage_a3/GAME_COMMENTARY_REPORT.md) は Colab L4 上の Qwen3-8B（4bit）で30.35分。最初の10分は雑談、以降は自作ゲームの画素から抽出したイベントを入力。表示は発話81件・沈黙9件でした。43回の生成のうち厳密なJSONとして成功したのは16回、8回は表示できるイベントがゼロでした。保存ログの実行時には割り込みによる即時キャンセルも未対応でした。
- [A4の進捗](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/e9a630e2dcc29c90dbf317ae4f5e82f0d936f90f/research/multi-character-dialogue/AUTO_PROGRESS.md) ではストリーミング制御の再生試験とT4での実験を記録。次の検証では画面変化から最初の吹き出しまでの時間と、古い台詞が残る頻度を重視します。
- [費用の記録](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/e9a630e2dcc29c90dbf317ae4f5e82f0d936f90f/research/multi-character-dialogue/stage_a3/API_COST_REPORT.md) は有料API呼び出し0回。DeepSeekでの実際の利用料は未計測です。

### ローカルPSDと感情表現

- [Android試作](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/49dce4b527f0059b156884417437238e22b1758c/research/psd-emotional-expression-integration/ANDROID_INTEGRATION_HANDOFF.md) は端末内のPSD/ZIPとJSONの対応表を利用。既存のモーションを保ち、台詞、感情、記憶、人格から表情を選びます。
- [V2評価](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/49dce4b527f0059b156884417437238e22b1758c/research/psd-emotional-expression-integration/ABLATION_AND_INDEPENDENT_EVAL_REPORT.md) では発話意図と気分の正解ラベルを外し、合成320場面で比較。修正前の全統合方式は適合88.44%、明確な破綻3.12%。同じセットで規則を修正後、適合98.44%、明確な破綻0件。記憶・人格なしは適合93.44%でした。修正後の未知会話での性能は未確定です。
- [Android 15の検証範囲](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/49dce4b527f0059b156884417437238e22b1758c/research/psd-emotional-expression-integration/EMULATOR_VERIFICATION_REPORT.md) はインストールと起動後5秒の確認まで。実素材の取り込み、吹き出しとの同期、長時間利用と人間評価が残っています。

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

詳細は [研究履歴](../engawa/RESEARCH_HISTORY.md)、[リポジトリ索引](../engawa/REPOSITORY_INDEX.md)、[全ブランチ](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/branches/all)。独立研究のデータ・重み・評価結果はその研究ブランチに保持し、main に重複コピーしない。未採用のモデルも研究記録として保持する。
