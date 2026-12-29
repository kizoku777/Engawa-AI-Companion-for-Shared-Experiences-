# 品質ゲート / Release freeze

**2026-12-29 JST · v0.7.0-preview に限る承認**　[PR #44](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/44) では、オーナー指定に基づき統合機能の既定 ON 化、関連設定の解放、継続署名と同版のプレリリース公開を対象とします。録音・画面取得・外部送信・履歴保存の同意、停止・削除と通常の予算制御を維持します。実機・人間評価を要する正式版の条件は継続します。

**過去の記録 · 2026-12-21 JST：Phase 19 まで main 統合済み**（PR [#29](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/29)・[#33](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/33)、製品統合基点 [`38c044b`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/38c044baf6055791f667dd92d2d71b284ea43e3b)）。第一段階の実装と固定代理評価は到達。Issue [#26](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/26) の実機・人間による受入は未完了。公開凍結・実験機能の既定 OFF / LEGACY・DISTILLED 未解禁は維持。

## 許可・禁止
- P0 修正、回帰・プライバシー・予算の検証、文書整合、レビュー、オーナー許可済みの統合を PR 経由で行う。main への直接 push、force push はしない。
- 今回の範囲を超える新規公開・RC・タグ、署名鍵変更、未統合の研究機能の既定変更は別途判断します。
- 発話の単独 DISTILLED 経路は無効、発話ゲート比較ログはデバッグ限定。DeepSeek の500円ガードは既定有効。明示同意・撤回・削除・停止・既存回帰を維持する。
- GPU は許可済みの独立研究のみ、CU残高・他担当確認・予備30CUを維持。実有料 API は別承認。共有 worktree や他担当のエミュレーターを操作しない。

## 受入ゲート
- [x] Issue #21 回帰修正 (#22/#24)、Phase18 正本・P0修復 (#29)、Phase19・同意修復 (#33) を main へ統合。
- [x] #33 CI：debug-apk / android-tests / upgrade-from-051 成功（[run 50695173604](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50695173604)）。
- [x] #26 固定代理評価の3分野90%超。
- [ ] #26 実Android・人間採点で分野ごと90%以上、根拠と棄権も確認。
- [ ] Motorola edge 40 30/60/120分。描画・画面・再生音・電池・熱・PSS・停止・権限撤回・削除・再起動。
- [ ] 60h/月で500円以内、承認済み実API課金とガード突合（税・実為替も確認）。
- [x] 継続署名鍵の登録、証明書 SHA-256 の固定、release APK の署名確認。
- [ ] オフライン保管・復旧と正式版の更新確認。[署名手順](engawa/SIGNING.md)
- [ ] 正式版の公開承認、権利確認。[権利と配布](RIGHTS_AND_DISTRIBUTION.md)

**正式版の公開は保留中です。** 以前の詳細なP0修正と回帰結果は [旧品質記録](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/38c044baf6055791f667dd92d2d71b284ea43e3b/QUALITY_FREEZE.md) および [統合報告](engawa/CORE_PRODUCT_INTEGRATION_REPORT.md) に保存。
