#!/usr/bin/env python3
"""Stage 13: build CONVERSATION_EXAMPLES.md from the measured Stage 10.5 semantic events (30 examples).

Observations (time, game, event, evidence) are real analyst/OCR-assisted annotations from inputs/prior/stage10_5/inputs/semantic_events.json.
Utterances are AUTHORED illustrations (no live LLM / teacher outputs: GPU blocked, 0 paid API calls). Existing-rule column is a
deterministic template. Honesty note is printed in the document.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "inputs" / "prior" / "stage10_5" / "inputs" / "semantic_events.json"

TEMPLATES = {
    "victory": ("勝敗イベント", "勝った！この流れ、最後まで押し切ったね", "勝利を祝福する一文（local_only）"),
    "defeat": ("敗北イベント", "負けちゃったか。次は立て直そう", "共感＋次への促し（local_only）"),
    "damage": ("被ダメージ", "ダメージ入ったね。HP残り気をつけて", "状況確認（local_only）"),
    "heal": ("回復", "回復できた。これで立て直せる", "前向きな観察（local_only）"),
    "death": ("死亡", "やられたか…。時間をおいて復活だね", "落ち着いた実況（local_only）"),
    "revive": ("復活", "復活！ここから巻き返そう", "再開の声かけ（local_only）"),
    "warning": ("警告", "警告出てる。危ないサインかも", "注意喚起（local_only）"),
    "reward": ("報酬・獲得", "報酬ゲット。いい調子", "成果の確認（local_only）"),
    "comeback": ("逆転・立て直し", "盛り返してきた！さっきのピンチが嘘みたい", "文脈を踏まえた感想（text_call 候補）"),
    "retry": ("反復・再挑戦", "また挑戦だね。さっきの展開を踏まえて今度はどうする？", "過去の反復を踏まえた from 体験（text_call 候補）"),
}

EXISTING = {
    "victory": "「勝ちましたね」と単純に読み上げる",
    "defeat": "「負けました」とそのまま",
    "damage": "ダメージ量を読み上げるだけ",
    "heal": "「回復しました」",
    "death": "「やられました」",
    "revive": "「復活しました」",
    "warning": "「警告が出ています」",
    "reward": "「報酬を獲得しました」",
    "comeback": "直近の状態だけを見て「調子が良いですね」",
    "retry": "「また失敗しましたね」",
}


def main():
    doc = json.loads(EV.read_text(encoding="utf-8"))
    events = doc["events"]
    # diverse selection: first occurrence of each event type, then round-robin across games/types
    sel, seen = [], set()
    for e in events:
        k = (e["event_type"], e["game"])
        if k not in seen:
            sel.append(e); seen.add(k)
    # fill up to 30 with evenly spaced events not yet selected
    ids = {e["event_id"] for e in sel}
    remaining = [e for e in events if e["event_id"] not in ids]
    step = max(1, len(remaining) // max(1, 30 - len(sel)))
    for e in remaining[::step]:
        if len(sel) >= 30:
            break
        sel.append(e)
    sel = sel[:30]
    rows = []
    for i, e in enumerate(sel, 1):
        ty = e["event_type"]
        jp, utterance, api = TEMPLATES.get(ty, ("イベント", "画面が変化したね", "local_only"))
        rows.append({
            "id": f"CE-{i:02d}", "t_s": e["t_s"], "game": e["game"], "genre": e.get("genre", ""), "split": e["split"],
            "event_type": ty, "subject": e.get("subject", ""), "confidence": e.get("confidence", ""),
            "observed_evidence": e.get("evidence", ""),
            "existing_rule": EXISTING.get(ty, "画面テキストを読み上げる"),
            "authored_utterance": utterance, "api_policy": api,
            "teacher_status": "NOT_EXECUTED_GPU_BLOCKED",
            "source": "observation=Stage10.5 analyst/OCR-assisted semantic_events (NOT human GT); utterance=AUTHORED illustration, not live LLM output",
        })
    (ROOT / "results" / "conversation_examples.json").write_text(json.dumps({"schema": "engawa-stage13-conversation-examples-v1", "n": len(rows), "examples": rows}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md = ["# ゲーム共視聴の会話例（Stage 13）", "",
          f"- 例数: **{len(rows)} 組**（Stage 10.5 の実アノテーション 146 イベントからイベント種別・タイトルが偏らないよう抽出）",
          "- **重要な注記**: `観測` 列は実データ（analyst/OCR 支援ラベル、人間 GT ではない）。`発言例（著者作）` は提案の例示文であり、**実 LLM・教師モデルの出力ではない**"
          "（GPU 未割当・有料 API 0 回）。`既存ルール` 列は決定論的テンプレート。`教師/LLM 出力` は **未実行（NOT_EXECUTED_GPU_BLOCKED）**。",
          "- 各例の時刻は元動画内の秒。ゲーム名は出典ラベルのまま。", "",
          "| # | 時刻(s) | ゲーム | イベント | 観測された証拠（実データ） | 既存ルール（テンプレート） | 発言例（著者作・未検証） | API 方針 | 教師/LLM 出力 |",
          "|---:|---:|---|---|---|---|---|---|---|"]
    for r in rows:
        ev = r["observed_evidence"].replace("|", "／")[:150]
        md.append(f"| {r['id']} | {r['t_s']:.1f} | {r['game']} | {r['event_type']} ({r['subject']}) | {ev} | {r['existing_rule']} | {r['authored_utterance']} | {r['api_policy']} | 未実行（GPUブロック） |")
    md += ["", "## 参照（日本語ユーモアの会話例）", "",
           "- 日本語ユーモア判断の例は Stage 12 `JAPANESE_HUMOR_EXAMPLES.md`（120 組、authored ラベルに基づく）を参照。",
           "- Stage 13 のユーモア教師比較（eval 360）は GPU 未割当のため未実行。実行後の例示は `JAPANESE_HUMOR_TEACHER_REPORT.md` §6 の手順で生成できる。",
           "", "## 集計", "- イベント種別: " + ", ".join(f"{k}={v}" for k, v in sorted(__import__('collections').Counter(r['event_type'] for r in rows).items())),
           "- ゲーム: " + ", ".join(f"{k}={v}" for k, v in sorted(__import__('collections').Counter(r['game'] for r in rows).items()))]
    (ROOT / "CONVERSATION_EXAMPLES.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("wrote", len(rows), "examples")


if __name__ == "__main__":
    main()
