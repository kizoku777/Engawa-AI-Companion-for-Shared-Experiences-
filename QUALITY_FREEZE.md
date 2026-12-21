# 品質ゲート / Release freeze

**2026-12-21 JST：Phase 19 まで main 統合済み**（PR [#29](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/29)・[#33](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/33)、製品統合基点 [`38c044b`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/38c044baf6055791f667dd92d2d71b284ea43e3b)）。第一段階の実装と固定代理評価は到達。Issue [#26](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/26) の実機・人間による受入は未完了。公開凍結・実験機能の既定 OFF / LEGACY・DISTILLED 未解禁は維持。

## 許可・禁止
- P0 修正、回帰・プライバシー・予算の検証、文書整合、レビュー、オーナー許可済みの統合を PR 経由で行う。main への直接 push、force push はしない。
- 新規公開・RC・タグ、署名鍵登録・変更、公開ビルドの実験フラグ既定ON、新規通常ユーザー設定は個別承認まで保留。
- 実験機能 LEGACY 既定、SHADOW debug 限定、DISTILLED 無効。DeepSeek の500円ガードは既定有効。明示同意・撤回・削除・停止・既存回帰を維持する。
- GPU は許可済みの独立研究のみ、CU残高・他担当確認・予備30CUを維持。実有料 API は別承認。共有 worktree や他担当のエミュレーターを操作しない。

## 受入ゲート
- [x] Issue #21 回帰修正 (#22/#24)、Phase18 正本・P0修復 (#29)、Phase19・同意修復 (#33) を main へ統合。
- [x] #33 CI：debug-apk / android-tests / upgrade-from-051 成功（[run 50695173604](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50695173604)）。
- [x] #26 固定代理評価の3分野90%超。
- [ ] #26 実Android・人間採点で分野ごと90%以上、根拠と棄権も確認。
- [ ] Motorola edge 40 30/60/120分。描画・画面・再生音・電池・熱・PSS・停止・権限撤回・削除・再起動。
- [ ] 60h/月で500円以内、承認済み実API課金とガード突合（税・実為替も確認）。
- [ ] 継続署名鍵の安全な管理・署名 APK・同一鍵更新確認。[署名手順](engawa/SIGNING.md)
- [ ] オーナーの公開承認、権利確認。[権利と配布](RIGHTS_AND_DISTRIBUTION.md)

**公開・既定解禁は NO-GO。** 以前の詳細なP0修正と回帰結果は [旧品質記録](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/38c044baf6055791f667dd92d2d71b284ea43e3b/QUALITY_FREEZE.md) および [統合報告](engawa/CORE_PRODUCT_INTEGRATION_REPORT.md) に保存。
