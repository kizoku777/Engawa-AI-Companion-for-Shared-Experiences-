#!/usr/bin/env python3
"""Build Phase 17 experience comparison / Japanese examples / integration matrix from replay evidence.

All inputs are deterministic mock/rule replay outputs produced by Phase17ExperienceReplayTest
(engawa/phase17_evidence/experience_replay.json). No real LLM output and no human evaluation are claimed.
"""
from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

ENGAWA = Path(__file__).resolve().parents[2]
EVIDENCE = ENGAWA / "phase17_evidence"
REPLAY = EVIDENCE / "experience_replay.json"


def load():
    return json.loads(REPLAY.read_text(encoding="utf-8"))


def build_experience_md(d):
    meta = d["meta"]
    pairs = d["pairs"]
    modes = d["modes"]
    channels = Counter(p["improved_channel"] for p in pairs)
    lines = []
    lines.append("# Phase 17 経験比較レポート（A 旧製品 / B Phase16 記憶のみ / C 記憶+反省 / D 記憶+ユーモア / E Phase17 統合）\n")
    lines.append("- **重要:** 本比較の全発話は `Phase17ExperienceReplayTest` が生成した**決定論的モック/ルール出力**です。**実際の LLM 出力ではなく**、有料 API 呼び出しは **0 回**、人間評価は **未実施（0 名）**です。面白さ・自然さ・関係性の質を合格と主張しません。")
    lines.append("- **シナリオ:** 9 種（X の面白い投稿、X の意見対立、YouTube 科学解説、ゲーム実況、記事関連ニュース、台湾・中国語コンテンツ、技術記事・論文、真剣な勉強、長い静かな鑑賞）。")
    lines.append(f"- **旧 vs 改善ペア:** {meta['pair_count']} 組（改善発話が非空 {meta['nonblank_improved_count']} 組、意図的沈黙 {meta['silent_count']} 組）。`phase17_evidence/experience_pairs.csv` と `experience_replay.json` に全件保存。")
    lines.append("- **モード定義:** A=旧製品相当（汎用感想・説明口調のモック）、B=Phase16 記憶検索のみ（想起はするが新しい発話選択なし）、C=B+構造化反省、D=B+日本語ユーモア、E=Phase17 統合（記憶+反省+ユーモア+内輪ネタ+発話/身体アービトレーション）。")
    lines.append("- **理解度スコアについて:** 下表の understanding はシナリオ設計上の固定モック値（0〜1）であり、LLM 評価や人間評価の実測値ではありません。recall/reflection/joke/speech/silent/body はモック再生内の件数です。\n")
    lines.append("## 1. シナリオ別モード比較（モック再生の件数）\n")
    lines.append("| シナリオ | モード | understanding(モック) | memory_recall | reflection | joke_choice | speech | silent | body_reaction |")
    lines.append("| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    order = ["A_old_product", "B_phase16_memory", "C_memory_reflection", "D_memory_humor", "E_phase17_integrated"]
    labels = {p["scenario"]: p["scenario_label"] for p in pairs}
    for sc in modes:
        for m in order:
            v = modes[sc][m]
            lines.append(f"| {labels.get(sc, sc)} | {m} | {v['understanding']:.2f} | {v['memory_recall']} | {v['reflection']} | {v['joke_choice']} | {v['speech']} | {v['silent']} | {v['body_reaction']} |")
    lines.append("\n- 読み方: B は記憶想起のみで発話は旧製品のまま。C/D は各機能単体。E は統合アービトレーションで、ユーモア/内輪ネタ/反省/沈黙・身体反応を文脈で選ぶ。")
    lines.append("- E の発話チャネル内訳（全 63 ペア）: " + "、".join(f"{k}={v}" for k, v in sorted(channels.items())) + "。")
    lines.append("- 勉強・静かな鑑賞・動画解説・利用者発話中は、E が意図的に沈黙または身体反応を選ぶ件数を含みます（無理に話し続けない）。\n")
    lines.append("## 2. シナリオ別の代表ペア（旧製品モック → Phase17 統合モック）\n")
    shown = set()
    for p in pairs:
        key = (p["scenario"], p["improved_channel"])
        if key in shown:
            continue
        shown.add(key)
        lines.append(f"- **{p['scenario_label']} / {p['variant']} ({p['improved_channel']}, body={p['body_reaction']})**")
        lines.append(f"  - 旧: {p['old_utterance']}")
        lines.append(f"  - 改善: {p['improved_utterance'] or '（沈黙: 音声なし・身体/静かな見守り）'}")
        if len(shown) >= 24:
            break
    lines.append("\n## 3. 検証上の限界\n")
    lines.append("- 実 LLM（DeepSeek）の品質・レイテンシ・コストは未評価（有料 API 0 回）。")
    lines.append("- ユーモアの面白さ、発話の自然さ、内輪ネタの関係性への効果は人間評価が必要であり、本レポートは主張しない。")
    lines.append("- モード比較は合成シナリオの決定論的再生であり、実ユーザー・実画面・実配信での分布を代表しない。")
    lines.append("- 改善発話は日本語テンプレート/ルールと構造化仮説の組み合わせで、実 LLM 出力より単調になりやすい。")
    lines.append("- 全件のペアとメタデータは `phase17_evidence/experience_replay.json`（mock=true, real_llm=false, human_evaluation=false）を参照。\n")
    return "\n".join(lines)


def build_examples_md(d):
    pairs = d["pairs"]
    lines = []
    lines.append("# 日本語会話例（Phase 17・旧 vs 改善ペア）\n")
    lines.append("- **注意:** すべて決定論的モック/ルール再生の出力で、実際の LLM 出力ではなく、面白さ・自然さの人間評価も未実施です。")
    lines.append(f"- 合計 {len(pairs)} ペア（改善発話が非空 {d['meta']['nonblank_improved_count']}、意図的沈黙 {d['meta']['silent_count']}）。CSV: `phase17_evidence/experience_pairs.csv`。\n")
    lines.append("| # | シナリオ | 旧製品（モック） | Phase17 統合（モック） | チャネル | 身体反応 |")
    lines.append("| ---: | --- | --- | --- | --- | --- |")
    for i, p in enumerate(pairs, 1):
        imp = p["improved_utterance"].replace("|", "｜")
        if not imp:
            imp = "（沈黙：静かな見守り）"
        old = p["old_utterance"].replace("|", "｜")
        lines.append(f"| {i} | {p['scenario_label']} / {p['variant']} | {old} | {imp} | {p['improved_channel']} | {p['body_reaction']} |")
    lines.append("\n## 代表例（抜粋）\n")
    picks = [p for p in pairs if p["improved_channel"] in ("INSIDE_JOKE", "JOKE_TSUKKOMI", "SPONTANEOUS_REFLECTION", "SILENT_BODY_REACTION")]
    seen = set()
    n = 0
    for p in picks:
        k = (p["scenario"], p["improved_channel"])
        if k in seen:
            continue
        seen.add(k)
        lines.append(f"- **{p['scenario_label']} / {p['variant']}**")
        lines.append(f"  - 旧: {p['old_utterance']}")
        lines.append(f"  - 改善: {p['improved_utterance'] or '（沈黙・身体反応: ' + p['body_reaction'] + '）'}（{p['improved_channel']}）")
        n += 1
        if n >= 12:
            break
    lines.append("\n- 内輪ネタは「根拠となる記憶がある時だけ」短く触れ、明示拒否・削除後は再利用しません。")
    lines.append("- ユーモア候補は統一安全ガード（拒否・削除・深刻/ distress・発話中・攻撃的表現・根拠なしの内輪ネタ参照）を通ったものだけが発話に進みます。")
    lines.append("- 静かな勉強・長い静かな鑑賞・動画解説では、無理に話さず沈黙・身体反応を選ぶ例を含みます。\n")
    return "\n".join(lines)


def build_matrix():
    rows = [
        ("P17-0", "Phase 0 統合", "Phase15.1 と Phase16 を新ブランチへ統合し、Issue #21 修正・schema v6・SQLite 検索・保持・削除を維持", "integration/phase17-shared-experience に 650a21b と 1c6428e をマージ。競合は PrivacySanitizer(MyNumber 文脈判定) と CompanionMemory(ABSTAIN/LEGACY 定数) を両立", "git merge b6c2e28 / 3ccf448", "done", "baseline JVM 652 tests pass; Phase16 schema 8/8, kill/restart, privacy 12/12, runtime 28/28 再実行 PASS", "main は未変更"),
        ("P17-1a", "共有体験記憶", "8 種の記憶型分類（X投稿/YouTube/ニュース・ブログ/技術記事/勉強・読書/アニメ/ゲーム実況/利用者会話）", "SharedExperienceMemory.Type/classify/fromObservation", "AutonomyHost.step -> Phase17Coordinator.optIn -> SharedExperienceMemory.record", "done (opt-in only)", "Phase17PureIntegrationTest.sharedExperienceClassifiesEightTypes...; Phase17DeviceTest.optInWrites...", "実 LLM による自動分類は未使用（ルール分類）"),
        ("P17-1b", "共有体験記憶", "Phase16 SQLite を実際の会話・反省経路へ接続（巨大新 DB なし）", "Store.addDetailed(kind=episode, work_key, event_key) + Store.searchMemories + noteRetrievals", "AutonomyHost.step / AutonomyHost.model.think / ChatPanel.request", "done (opt-in only)", "Phase17DeviceTest.optInWrites... (real SQLite index + retrieval_count)", "entries は dedupe と同意フラグで有界"),
        ("P17-1c", "共有体験記憶", "閲覧は同意ではない（viewing != endorsement）", "Experience.endorsement=false 固定。閲覧回数から嗜好を更新しない", "SharedExperienceMemory / Phase17Coordinator", "done", "sharedExperienceClassifiesEightTypes...; personality tests", "明示反応・反省のみが自分の意見/余韻へ限定的に影響"),
        ("P17-1d", "共有体験記憶", "関連する時だけ検索・未知語は棄権", "SharedExperienceMemory.recall: 空/短いクエリは空、lexical hit のみ、現在ティックの記憶を除外", "Phase17Coordinator.optIn / promptContext / chatPromptContext", "done (opt-in only)", "Phase17DeviceTest (relevant recall=1, unknown=0); soak unknownHits==0", "語彙検索のため表記ゆれ・同義語は限界"),
        ("P17-2a", "自律反省", "TruthMaintenanceLayer / NarrativeUnderstanding / WorldModelSession / ReflectionTiming / 構造化仮説の統合", "Phase17Coordinator が CognitiveCompanion.ingest(Ev) で Truth/Narrative/Occ へ供給し、WorldModelSession.promptContext/eventCount を参照、ReflectionTiming で発話を制御。StructuredReflection が仮説・支持/反証・不確実性を管理", "AutonomyHost.step -> Phase17Coordinator.optIn -> reflection; MuseOverlay.worldModelForPhase17 -> WorldModelSession", "done (opt-in only)", "Phase17PureIntegrationTest reflection tests; Phase17DeviceTest.optInReflection... (derived reflection + truth summary + personality)", "DeepSeek による反省委譲は未使用（0 有料 API）"),
        ("P17-2b", "自律反省", "未来証拠拒否・冪等・共起/因果分離・反証・削除再計算", "StructuredReflection.addEvidence(atMs>now reject), reflect() recompute from evidence, explicitCausal only", "Phase17Coordinator.reflection", "done", "Phase17PureIntegrationTest.reflectionRejectsFuture... / reflectionDetects...", "因果の意味理解は限定（明示語のみ）"),
        ("P17-2c", "自律反省", "発話価値判断（筋書き復唱・一般感想・未来リーク・捏造の拒否）", "StructuredReflection.decideSpeech: generic/plot_recap/future_leak/no_evidence/length/context_suppressed", "Phase17Coordinator -> SpeechArbitration", "done", "Phase17PureIntegrationTest.reflectionSpeechValueRejects...", "ヒューリスティックで実 LLM 評価なし"),
        ("P17-3a", "人格進化", "ユーザー適応とキャラクター自身の嗜好・意見・好奇心・余韻・再考・関係性の分離", "PersonalityEvolution: baseline traits/prefs, ownOpinions, userPreferences, userObserved, afterglow, relationship dims", "Phase17Coordinator reflection/user turn -> character_event derived rows", "done (opt-in only)", "Phase17PureIntegrationTest.personalitySeparates...; Phase17DeviceTest.optInReflection...", "人格変化は合成指標のみ、人間評価なし"),
        ("P17-3b", "人格進化", "有界・可逆・反迎合（経験 1 回 ±0.06/ドリフト ±0.30、圧力累計 ±0.04、ユーザー発言は自分嗜好を書き換えない）", "applyExperience/applyTraitExperience/applyUserPressure/observeUserStatement/forgetEvidence replay", "Phase17Coordinator", "done", "Phase17PureIntegrationTest.personalityEvolutionIsBounded...", "event sourcing は derived_memories の text JSON を使用"),
        ("P17-3c", "人格進化", "閲覧数だけから嗜好を作らない・不在で関係劣化させない", "endorsement=false, 閲覧回数未使用, onAbsence no-op, relationship evidence only", "PersonalityEvolution / Phase17Coordinator", "done", "Phase17PureIntegrationTest.personalitySeparatesAfterglow...", "実ユーザー長期データなし"),
        ("P17-4a", "日本語ユーモア", "Stage12 UnifiedHumorPolicy 準拠の統一安全ガード（内部記憶/ルール/外部/LLM 候補すべて）", "JapaneseHumor.unifiedCandidateCheck: hard gates, explicit_rejection persistent, deleted closure, negative feedback, grounding, attack/explain/length/link", "Phase17Coordinator -> JapaneseHumor.decideWithStrategy", "done (opt-in only)", "Phase17PureIntegrationTest.humorUnifiedGuardBlocks...; Phase17DeviceTest rejection/deletion", "Stage12 Python の全ルール移植ではなく主要規則の Java 実装"),
        ("P17-4b", "日本語ユーモア", "短いツッコミ・予想外・矛盾・誇張・比喩・言葉遊び・軽い皮肉・共有体験ジョーク・無言ツッコミ", "JapaneseHumor.ruleGenerate/chooseBody/bodyFor (53 shipped animation ids only)", "Phase17Coordinator -> SpeechArbitration", "done", "Phase17PureIntegrationTest.humorHardGatesAndInsideJokeRules; experience replay channels", "面白さの人間評価なし"),
        ("P17-4c", "日本語ユーモア", "A LLM のみ / B ルール / C ルール+小型判定 / D ルール+小型+DeepSeek の比較と生成/判断分離", "JapaneseHumor.decideWithStrategy + smallJudgeScore + selectExternal; D の teacher 候補は明示許可時のみ", "JapaneseHumor.decideWithStrategy C/D -> TinyHumorJudge (Stage12 linear_authored@481528d); product uses C (DeepSeek humor pref default false)", "done (mock harness)", "Phase17PureIntegrationTest.humorStrategies... / existingStage12TinyHumorJudgeIsUsedByStrategiesCAndD", "D の DeepSeek はモック候補のみ・実 API 0 回"),
        ("P17-4d", "日本語ユーモア", "既存経路への追加 API 呼び出しなし・外部候補にも統一ガード", "Phase17 は Ai.run を呼ばない。Phase17Coordinator は legacy 外部発話を unifiedCandidateCheck で拒否可能", "Phase17Coordinator.optIn (legacyVetoed)", "done (opt-in only)", "Phase17DeviceTest; Phase17PureIntegrationTest source wiring", "opt-in 時のみ外部発話の差し替えが起こり得る"),
        ("P17-5a", "内輪ネタ", "ライフサイクル candidate/forming/mature/saturated/dormant/rediscovered/rejected/deleted", "InsideJokeStateMachine seed/consider/markUsed/feedback/advance/deleteSource/reject", "Phase17Coordinator.optIn -> derived kind=inside_joke / inside_joke_rejection", "done (opt-in only)", "Phase17PureIntegrationTest.insideJokeLifecycle...; Phase17DeviceTest.insideJokePersists...", "実会話での長期定着は未検証"),
        ("P17-5b", "内輪ネタ", "鮮度の時間/使用変化・連投防止・明示拒否の永続・削除メモリからの復活禁止", "freshness(), 7d cooldown, 14d dormancy, 21d saturated rest, explicit rejection sets, deleted terms, Store cascade + generation reload", "InsideJokeStateMachine / Phase17Coordinator.persistJokeState/reloadState / Store.delete", "done", "Pure lifecycle tests + DeviceTest + Phase17DeletionRestartDeviceTest (kill/restart)", "削除は Store の派生連鎖に依存（協調的制御）"),
        ("P17-6a", "発話・身体仲裁", "通常会話/自発反省/ジョーク・ツッコミ/内輪ネタ/無言身体反応/静かな観察の仲裁", "SpeechArbitration.arbitrate + actionFor; withChannel maps to existing Decision actions/animation ids", "AutonomyHost.step -> Phase17Coordinator.optIn -> Stage.perform", "done (opt-in only)", "Phase17PureIntegrationTest.speechArbitration...; experience replay channels; Phase17DeviceTest", "bubbleBusy はホスト側で false 固定（performDecision の既存ガードと併用）"),
        ("P17-6b", "発話・身体仲裁", "動画解説・利用者発話・集中（勉強/読書）・緊迫/深刻・静か設定での抑制", "SpeechArbitration hard gates + Phase17Coordinator flags (mediaDialogue/explanation/focused/tense/serious/preferSilent)", "AutonomyHost.step / MuseOverlay observation", "done (opt-in only)", "Phase17PureIntegrationTest.speechArbitration...; replay serious_study silent 7/7, youtube explanation silent", "深刻判定はキーワード/フラグベース"),
        ("P17-6c", "発話・身体仲裁", "既存 LEGACY 既定を維持し SHADOW と明示検証オプトインを追加。既定で新機能を有効化しない", "Phase17Flags: release/unknown -> LEGACY; debug only shadow / on+phase17ExplicitOptIn; SHADOW は数値カウンタのみで書き込みなし", "Phase17Flags / Phase17Coordinator.process", "done", "Phase17PureIntegrationTest.flagsFailClosed...; Phase17DeviceTest legacyDefault/shadowMode; source wiring test", "リリースビルドは常に LEGACY"),
        ("P17-7a", "DeepSeek 予算", "Ai/DeepSeekProtocol 再利用・deepseek-flash・月 500 円以内（2h/日×30日=60h）・入力/画像/出力/推論/キャッシュ/FX を含む", "Phase17Budget.defaultPlan/costYen/canSpend (ApiUsage.FLASH_PEAK/OFF_PEAK, JPY_PER_USD=150, 20% buffer)", "Phase17Budget (optional D/humor gate); existing Ai single-flight/reserve/settle/usage log/consent unchanged", "done (0 paid calls)", "Phase17PureIntegrationTest.budget*; Phase17DeviceTest.budgetGate...; API_BUDGET_REPORT.md", "FX 固定 150 円/ドル・実カード手数料/税は未モデル化"),
        ("P17-7b", "DeepSeek 予算", "端末内処理優先・必要時のみ送信・0 有料 API 呼び出し", "記憶検索/重要度/反省候補/ユーモア判断/発話・沈黙/感情・身体は端末内。Phase17 から Ai.run 追加呼び出しなし", "Phase17Coordinator (no Ai import)", "done", "all tests with 0 network; Phase17Budget report; no DeepSeek eval", "実 DeepSeek 品質評価は未実施"),
        ("P17-8", "経験比較", "同意済み再生で A-E 比較・9 シナリオ・旧 vs 改善 50 組以上・mock と実 LLM を明確に分離", "Phase17ExperienceReplayTest -> experience_replay.json / experience_pairs.csv -> tools/phase17/build_phase17_reports.py -> EXPERIENCE_COMPARISON.md / JAPANESE_CONVERSATION_EXAMPLES.md", "JVM test + generated docs", "done (mock only)", "63 pairs (52 nonblank improved, 11 silent); meta mock_only=true, real_llm_calls=0, human_evaluation=false", "面白さ・自然さの主張なし、実 LLM 出力なし"),
        ("P17-9a", "検証", "JVM 650 テスト以上", "既存 652 + Phase17 新規 18 = 670", "gradlew :app:testDebugUnitTest", "done", "127 classes / 670 tests / 0 failures / 0 errors / 0 skipped", "JVM は Robolectric ではなく純 JVM 単体 + 既存テスト"),
        ("P17-9b", "検証", "Android 15 全回帰・Phase16 v6 移行・kill/restart・削除伝播", "Phase17DeviceTest 6, Phase17DeletionRestartDeviceTest 2(opt-in), Phase16 schema 8, Phase16 kill 2, full suite", "Dedicated AVD EngawaP17 (emulator-5596)", "done", "full suite OK (97 tests, 283.106s); Phase16 schema 8/8; Phase17 kill phase1 crash -> phase2 OK; Phase16 kill phase2 OK", "専用エミュレーターのみ。他セッションのエミュレーターには未接続"),
        ("P17-9c", "検証", "12 privacy probes / 25 fault probes", "Phase15 適応プローブを読み取り専用参照ブランチから一時展開して実行", "python run_privacy_probes.py / run_replay_suite.py", "done", "privacy 12/12 PASS; runtime 28 tests / 25 fault probes PASS (f627f68)", "参照研究ブランチは変更なし"),
        ("P17-9d", "検証", "lint 0 errors / APK build / 30 分以上専用エミュレーター連続運転・storage/index 境界", "lintDebug, assembleDebug, assembleDebugAndroidTest, compileReleaseJavaWithJavac, Phase17SoakDeviceTest(31 min)", "Gradle + emulator-5596", "done (soak result in REGRESSION_REPORT.md)", "JVM/lint/build logs; soak log phase17_evidence/phase17_soak.log", "soak は合成データ・エミュレーター"),
        ("P17-DEP", "依存・非統合", "Colab Social & Web Understanding / Antigravity animation UX は未統合（完了後接続）", "コード・学習モデル・他セッション成果物は取り込んでいない", "n/a", "not integrated (as required)", "research references read-only only", "完了後に別タスクで接続"),
        ("P17-DELIV", "成果物", "必須 17 文書 + 日英 README 更新", "engawa/ 配下の各レポート、REPRODUCE、PROGRESS、RESEARCH_STATE、root README.md / README.en.md / engawa/README.md", "docs + tools/phase17", "done", "本書群と phase17_evidence/", "最終コミット SHA は PROGRESS/RESEARCH_STATE 参照"),
    ]
    path = ENGAWA / "MASTER_INTEGRATION_MATRIX.csv"
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "area", "requirement", "implementation", "active_execution_path", "status", "verification_evidence", "limitations"])
        for r in rows:
            w.writerow(r)
    return len(rows)


def main():
    d = load()
    (ENGAWA / "EXPERIENCE_COMPARISON.md").write_text(build_experience_md(d), encoding="utf-8")
    (ENGAWA / "JAPANESE_CONVERSATION_EXAMPLES.md").write_text(build_examples_md(d), encoding="utf-8")
    n = build_matrix()
    summary = {
        "pair_count": d["meta"]["pair_count"],
        "nonblank_improved_count": d["meta"]["nonblank_improved_count"],
        "silent_count": d["meta"]["silent_count"],
        "scenario_count": d["meta"]["scenario_count"],
        "channels": dict(Counter(p["improved_channel"] for p in d["pairs"])),
        "matrix_rows": n,
        "mock_only": True,
        "real_llm_calls": 0,
        "human_evaluation": False,
    }
    (EVIDENCE / "experience_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote EXPERIENCE_COMPARISON.md, JAPANESE_CONVERSATION_EXAMPLES.md, MASTER_INTEGRATION_MATRIX.csv", summary)


if __name__ == "__main__":
    main()
