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


MARKER = "<!-- PHASE17_EXPERIENCE_COMPARISON -->"


def main():
    d = load()
    generated = build_experience_md(d)
    comp = ENGAWA / "EXPERIENCE_COMPARISON.md"
    existing = comp.read_text(encoding="utf-8") if comp.exists() else ""
    if MARKER in existing:
        prefix = existing.split(MARKER, 1)[0].rstrip() + "\n\n" + MARKER + "\n\n"
    else:
        prefix = (existing.rstrip() + "\n\n---\n\n" if existing.strip() else "") + MARKER + "\n\n"
    comp.write_text(prefix + generated, encoding="utf-8")
    (ENGAWA / "JAPANESE_CONVERSATION_EXAMPLES.md").write_text(build_examples_md(d), encoding="utf-8")
    summary = {
        "pair_count": d["meta"]["pair_count"],
        "nonblank_improved_count": d["meta"]["nonblank_improved_count"],
        "silent_count": d["meta"]["silent_count"],
        "scenario_count": d["meta"]["scenario_count"],
        "channels": dict(Counter(p["improved_channel"] for p in d["pairs"])),
        "mock_only": True,
        "real_llm_calls": 0,
        "human_evaluation": False,
    }
    (EVIDENCE / "experience_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote EXPERIENCE_COMPARISON.md (Phase 17 section), JAPANESE_CONVERSATION_EXAMPLES.md", summary)


if __name__ == "__main__":
    main()
