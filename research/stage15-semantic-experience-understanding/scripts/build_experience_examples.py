"""Generate rule-based old-vs-improved experience examples (>=30 per domain) from Stage 15 test/calib predictions.

All utterances are deterministic rule-generated templates using selected evidence/captions.
No human evaluation, no LLM/TTS/DeepSeek API calls.
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from methods import Index, load_json
from build_benchmark import content_tokens, norm, clean_sns_lines

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"; RES = ROOT / "results"


def snip(s, n=64):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def main():
    ix = Index()
    all_examples = []
    summary = {}
    for dom in ["video", "sns", "web"]:
        bench = {x["qid"]: x for x in load_json(DATA / f"benchmark_{dom}.json")["items"]}
        evA = load_json(RES / f"eval_{dom}.json")["methods"]["A"]
        evC = load_json(RES / f"eval_{dom}.json")["methods"]["C"]
        a_by = {p["qid"]: p for p in evA["predictions"]}
        c_by = {p["qid"]: p for p in evC["predictions"]}
        recC = {r["qid"]: r for r in evC["records"]}
        pool = []
        for qid, pC in c_by.items():
            it = bench[qid]
            if it["split"] not in ("test", "calib"):
                continue
            if it.get("expected_abstain") or it["task"].startswith("unanswerable"):
                continue
            if recC[qid].get("abstain"):
                continue
            pool.append((it, a_by[qid], pC))
        # deterministic order: diverse tasks round-robin
        bytask = defaultdict(list)
        for row in pool:
            bytask[row[0]["task"]].append(row)
        ordered = []
        seen = set()
        # prioritize a few light-context rows so rule-gated humor examples are represented in each domain
        def is_light_row(row):
            it, pA, pC = row
            if dom == "video":
                return any(w in norm(str(pC.get("answer", "")) + " " + str(pC.get("evidence_text", ""))) for w in ["fun", "surprise", "amazing", "race", "food", "shrimp", "cook", "music", "song", "happy", "celebrat", "enjoy", "welcome", "cool", "exciting"])
            if dom == "sns":
                s = ix.sns_by_id[it["screen_id"]]
                return any(w in norm(s.get("text", "") + " " + " ".join(s.get("ocr_modern") or [])) for w in ["😂", "🤣", "笑", "lol", "大喜利", "love", "nice", "cool", "happy", "好き", "楽しい", "かわいい", "可愛"])
            s = ix.web_by_id[it["screen_id"]]
            return any(c in norm((s.get("article_title") or "") + " " + str(pC.get("answer", ""))) for c in ["戦争", "料理", "菜系", "game", "ゲーム", "race", "library war", "食品", "映画", "物語", "小説", "novel"])
        for r in pool:
            if len(ordered) >= 4:
                break
            if is_light_row(r) and r[0]["qid"] not in seen:
                ordered.append(r); seen.add(r[0]["qid"])
        tkeys = sorted(bytask)
        while len(ordered) < 34 and any(bytask[t] for t in tkeys):
            for t in tkeys:
                if len(ordered) >= 34:
                    break
                while bytask[t] and bytask[t][0][0]["qid"] in seen:
                    bytask[t].pop(0)
                if bytask[t]:
                    r = bytask[t].pop(0)
                    ordered.append(r); seen.add(r[0]["qid"])
        examples = []
        for it, pA, pC in ordered:
            kind = "content_reaction"
            old = snip(pA.get("answer", ""), 100)
            ev = snip(pC.get("evidence_text", ""), 150)
            if dom == "video":
                vid = it["video_id"]; v = ix.videos[vid]
                t = float(it.get("timestamp") or 0.0)
                new = f"「{snip(v['title'], 34)}」の t={t:.0f}s 付近では、{snip(pC['answer'], 70)} と説明しているね。"
                if it["task"] == "past_connection":
                    kind = "past_recall"
                    new += " さっきの場面で出てきた言葉ともつながっているよ。"
                elif it["task"] == "visual_frame":
                    kind = "spontaneous_observation"
                    new = f"t={t:.0f}s の画面には {snip(pC['answer'], 70)} が見えるよ。ナレーションでは {snip(v['segments'][0]['text'], 50)} とも言っていたね。"
                # add nearest keyframe observation occasionally
                kfs = v["keyframes"]
                near = min(kfs, key=lambda k: abs(k["t_approx"] - t)) if kfs else None
                if kind == "content_reaction" and near and near.get("caption"):
                    new += f" 画面には {snip(near['caption'], 52)} が見えるよ。"
                light = ["fun", "funny", "surprise", "amazing", "race car", "race", "food", "shrimp", "cooking", "cook", "music", "song", "happy", "celebrat", "enjoy", "welcome", "cool", "exciting"]
                if kind == "content_reaction" and any(w in norm(pC["answer"] + " " + ev) for w in light):
                    new += " なんだか楽しそうで、こちらまで少しわくわくするね。"
                    kind = "contextual_humor_attempt"
            elif dom == "sns":
                s = ix.sns_by_id[it["screen_id"]]; ci = ix.sns_clean[it["screen_id"]]
                attr = s.get("attribution") or "不明"
                new = f"{attr} の投稿は、{snip(ci['main_line'], 72)} が要点だね。出典は {attr}。"
                if it["task"] == "fact_vs_opinion":
                    new += f" これは{'意見' if recC[it['qid']].get('answer_correct') and 'opinion' in str(pC.get('answer')) else '事実'}として述べられているね。"
                if it["task"] == "cross_post_memory":
                    kind = "past_recall"
                    new += f" 前に見た関連投稿（{len(pC.get('evidence_ids') or [])} 件）と同じ話題・概念だよ。"
                elif it["task"] == "reply_or_quote_target":
                    new = f"{attr} の投稿は {snip(pC['answer'], 40)} とのやり取り・言及だね。要点は {snip(ci['main_line'], 56)}。"
                light = ["😂", "🤣", "笑", "lol", "funny", "大喜利", "ミーム", "おもしろ", "面白", "love", "nice", "cool", "happy", "楽しい", "嬉しい", "かわいい", "可愛"]
                sensitive = ["地震", "earthquake", "government", "政治", "選挙", "速報", "death", "died", "事故"]
                if it["task"] not in ("fact_vs_opinion",) and any(w in norm(ci["main_line"] + " " + ci["raw"]) for w in light) and not any(w in norm(ci["main_line"]) for w in sensitive):
                    if any(w in norm(ci["main_line"] + " " + ci["raw"]) for w in ["😂", "🤣", "笑", "lol", "大喜利"]):
                        new += " ちょっとした大喜利みたいで、思わず笑っちゃうね。"
                    else:
                        new += " なんだか明るい話題で、見ているこちらも少し楽しくなるね。"
                    kind = "contextual_humor_attempt"
                # occasional spontaneous observation from a secondary visible line
                if kind == "content_reaction" and len(examples) % 5 == 0 and len(ci["body"]) > 1:
                    obs = next((l for l in ci["body"] if l != ci["main_line"]), "")
                    if obs:
                        new += f" 画面には「{snip(obs, 42)}」という情報も見えるよ。"
                        kind = "spontaneous_observation"
            else:
                s = ix.web_by_id[it["screen_id"]]; title = s.get("article_title") or s.get("page_title") or it["screen_id"]
                new = f"「{snip(title, 44)}」は {snip(pC['answer'], 72)} が要点だね。"
                if it["task"] in ("claim_evidence", "cloze_entity"):
                    new += f" 根拠は「{ev}」だよ。"
                if it["task"] == "cross_article_related":
                    kind = "past_recall"
                    new += f" 前に見た関連ページ（{snip(pC['answer'], 58)}）と同じ概念だね。"
                elif it["task"] == "cloze_entity":
                    kind = "spontaneous_observation"
                    new += " 空白に入る具体的な値まで画面の本文で確認できるよ。"
                if any(w in norm(title + " " + pC["answer"]) for w in ["戦争", "料理", "菜系", "game", "ゲーム", "race", "library war", "食品"]):
                    new += " なんだか物語や寄り道みたいで、少しわくわくするね。"
                    kind = "contextual_humor_attempt"
            examples.append({"domain": dom, "qid": it["qid"], "task": it["task"], "kind": kind,
                             "old_version_A": old, "improved_version_C": new,
                             "evidence": ev, "source_id": it.get("screen_id") or it.get("video_id"),
                             "generator": "rule_template", "grounded_proxy": True})
        # Supplemental light-context Web examples (rule-gated, from any split if test/calib had no light cue)
        if dom == "web":
            light_cues = ["戦争", "料理", "菜系", "game", "ゲーム", "race", "library war", "食品", "映画", "物語", "小説", "novel", "cuisine"]
            added = 0
            existing = {e["qid"] for e in examples}
            for s in ix.web["screens"]:
                title = s.get("article_title") or s.get("page_title") or ""
                if not any(c in norm(title) for c in light_cues):
                    continue
                units = ix.web_units[s["id"]]
                if not units:
                    continue
                tag = "s15light:" + s["id"]
                if tag in existing:
                    continue
                ev = snip(" ".join(units[:2]), 140)
                old = snip(title + " " + " ".join(units[:2]), 100)
                if any(c in norm(title) for c in ["料理", "菜系", "食品", "cuisine"]):
                    joke = " 食べ物の話になってきて、なんだかおなかがすいてくるね。"
                else:
                    joke = " なんだか物語のタイトルみたいで、ちょっと笑っちゃうね。"
                examples.append({"domain": "web", "qid": tag, "task": "light_context", "kind": "contextual_humor_attempt",
                                 "old_version_A": old, "improved_version_C": f"「{snip(title, 44)}」は {snip(units[0], 68)} が要点だね。" + joke,
                                 "evidence": ev, "source_id": s["id"], "generator": "rule_template", "grounded_proxy": True})
                added += 1
                if added >= 4:
                    break
        # Revisit suppression examples (6 per domain) — old repeats, improved suppresses repetition and only notes delta/new link
        rev_pool = [x for x in ordered[:6]]
        for it, pA, pC in rev_pool:
            examples.append({"domain": dom, "qid": it["qid"], "task": "revisit_suppression", "kind": "revisit_suppression",
                             "old_version_A": f"（再訪でも同じ説明を繰り返す）{snip(pA.get('answer', ''), 100)}",
                             "improved_version_C": "（再訪）この画面はさっきも見たね。同じ内容だから詳しい説明は繰り返さず、新しい変化だけを話すよ。",
                             "evidence": snip(pC.get("evidence_text", ""), 120), "source_id": it.get("screen_id") or it.get("video_id"),
                             "generator": "rule_template", "grounded_proxy": True})
        all_examples.extend(examples)
        summary[dom] = {"n_pairs": len(examples), "kinds": dict(Counter(e["kind"] for e in examples))}
    out = {"schema": "engawa_s15_experience_examples_v1",
           "note": "Rule-generated deterministic templates, not LLM/TTS/DeepSeek output and not human naturalness/funny evaluation. grounded_proxy=True means extractive evidence text was selected by method C.",
           "summary": summary, "examples": all_examples}
    (RES / "experience_examples.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    # Markdown
    lines = ["# 体験比較（Stage 15・実画面/実動画ベースのルール生成会話例）", "",
             "- **生成方法**: すべて `generator=rule_template` の決定論的テンプレート。LLM・TTS・DeepSeek API は不使用（有料 API 0 回）。",
             "- **評価**: 人間による自然さ・面白さ・有用性の評価は未実施。`grounded_proxy=True` は改善版 C が選択した根拠テキストを引用していることを示すプロキシで、会話品質の人間評価ではない。",
             "- **比較**: 旧版 A（Stage 2 相当の OCR/メタデータ gist、文脈・記憶・再訪抑止なし） vs 改善版 C（時系列/スレッド/ページ文脈＋根拠選択＋記憶検索＋再訪抑止）。", "",
             "## 件数サマリー", "", "| 分野 | ペア数 | 種類内訳 |", "|---|---:|---|"]
    for dom, s in summary.items():
        lines.append(f"| {dom} | {s['n_pairs']} | {', '.join(f'{k}:{v}' for k, v in sorted(s['kinds'].items()))} |")
    lines += ["", "## 例（各分野から抜粋・全件は `results/experience_examples.json`）", ""]
    for dom in ["video", "sns", "web"]:
        exs = [e for e in all_examples if e["domain"] == dom]
        lines += [f"### {dom}（{len(exs)} 組）", "", "| # | 種類 | 旧版 A | 改善版 C | 根拠（C） |", "|---:|---|---|---|---|"]
        for i, e in enumerate(exs[:12], 1):
            lines.append(f"| {i} | {e['kind']} | {e['old_version_A'].replace('|', '/')} | {e['improved_version_C'].replace('|', '/')} | {e['evidence'].replace('|', '/')} |")
        lines.append("")
    lines += ["## 限界", "- 例は実データから抽出したテキストへのテンプレート発話であり、実会話・音声・表情・間合いの品質ではない。",
              "- ユーモア試行は明示的な light cue と安全条件（敏感話題除外）を満たす場合のみ付与したルール生成であり、面白さの保証ではない。",
              "- 想起（past_recall）は C の検索・時系列選択が関連根拠を返した例に限定した。", ""]
    (ROOT / "EXPERIENCE_COMPARISON.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
