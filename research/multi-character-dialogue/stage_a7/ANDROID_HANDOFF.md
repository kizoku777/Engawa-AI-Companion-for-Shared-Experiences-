# ANDROID_HANDOFF — Stage A7

- 保持する既存Android資産（変更しない）: 東北イタコPSD立ち絵18表情、`PsdTachieDrawable`/`WebpMascot`、`T3ExpressionBridge`（IC-001, `research/psd-emotional-expression-integration` `ac9f888`, main未マージ）、`SpontaneousSpeechGate`/`HybridSpontaneousSpeechPolicy`、`LookaheadQueue`、`SemanticDeltaReplanner`、`MultiSpeakerStreamParser`、`A3StreamingDialogueParser`。
- 共通会話エンジン接続契約（IC-001）: 話者別独立感情状態、**確定表示された発言のみ**表情・しぐさ同期、破棄先読みでは変更しない、相手発言への無言反応可、過剰切替防止（hold/lag/abstain）、追加APIなし。PSD画像・モーション曲線は改修しない。
- Stage A7での生成経路: T3/OpenCode Go DeepSeekで取得した会話を保存・評価。Android実機/エミュレータ・直接API・TTS（Irodori TTS対象外）は未接続。
- デモA〜Gの準備状況:
  - A 1人実況 / B 2人実況: DeepSeek実生成サンプルは `results/SAMPLE_DIALOGUES.md` に保存（固定台本ではない）。Androidデモ動画は未制作。
  - C ユーザー割込み / D 急展開: 音声・実時間UI未検証。既存LookaheadQueue/SemanticDeltaReplannerで将来検証可能。
  - E 日常雑談: 日常/静かな場面の生成サンプルあり。
  - F 旧方式vs新方式 / G 最高品質vsAPI節約: 既存A4-LAT-001/002のローカルQwen結果と本A7 DeepSeek結果を比較可能。動画は未制作。
- 証拠区分の明示（動画/デモ時）: 固定台本 / DeepSeek事前生成リプレイ / T3経由リアルタイム生成 / 直接APIリアルタイム生成 / エミュレータ / 物理スマホ。今回の品質評価では固定台本を使用しない。
- Antigravity Neonへの引継ぎ: 独立評価、Android統合スモーク、PSD18表情・T3ExpressionBridge回帰、`MultiSpeakerStreamParser`互換パーサ検証、実機（Motorola edge 40）での速度・メモリ・温度・電池・60fps確認。有料API検証は別途予算承認まで行わない。
- 制約: mainマージ・公開リリース・APK公開・既定ONは別途承認。A6の人手実況データは権利確認まで保留。
