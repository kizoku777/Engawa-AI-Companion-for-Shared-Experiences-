#!/usr/bin/env python3
"""A4 dialogue state variant: concise banter-first prompt + stricter near-duplicate guard.

Inherits A3 state engine; does not modify stage_a3 artifacts.
"""
from __future__ import annotations
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, "/content")
try:
    A3_DIR = (HERE.parents[1] if len(HERE.parents) > 1 else HERE) / "stage_a3" / "scripts"
except Exception:
    A3_DIR = Path("/content")
if A3_DIR.exists():
    sys.path.insert(0, str(A3_DIR))
sys.path.insert(0, "/content")
import a3_engine as E


class A4DialogueState(E.A3DialogueState):
    """A3 state with compact, banter-focused prompt and stronger repetition guard."""

    def build_prompt(self, n_events: int, start_hint: str | None = None, include_undisplayed: bool = True, extra_instruction: str = "") -> str:
        query = " ".join([
            str(self.current_topic or ""),
            str(self.screen_state.get("event_desc", "")),
            str(self.latest_user.get("text", "") if self.latest_user else ""),
            self.persona_a,
            self.persona_b,
        ])
        mem_entries = self.memory_entries(query, limit=4)
        mem_lines = [f"- [{e.id}] {e.text}" for e in mem_entries] or ["- なし"]
        rel = self.relationship_dict()
        hist_lines = []
        for i, h in enumerate(self.history[-8:]):
            idx = max(0, len(self.history) - 8) + i
            sp = h.get("speaker"); tx = h.get("text"); kd = h.get("kind"); emo = h.get("emotion")
            hist_lines.append(f"{idx}: {sp} ({kd or 'main'}/{emo or 'unknown'}): {tx}")
        if not hist_lines:
            hist_lines.append("- まだ会話履歴はない")
        change_lines = [f"- {c.get('event')}: {c.get('desc')}" for c in list(self.recent_screen_changes)[-2:]] or ["- 変化なし"]
        unresolved_lines = [f"- {u.get('kind')} (by {u.get('speaker')}): {u.get('text')}" for u in self.unresolved[-3:]] or ["- なし"]
        undisp_lines = [f"- {u.get('speaker')} ({u.get('kind')}): {u.get('text')}" for u in self.undisplayed[-4:]] or ["- なし"]
        forbidden = list(dict.fromkeys(
            [E.norm_text(h["text"]) for h in self.history if h.get("text")][-10:]
            + [E.norm_text(u["text"]) for u in self.undisplayed if u.get("text")]
        ))
        latest_user = self.latest_user.get("text") if self.latest_user and not self.latest_user.get("resolved") else None
        if start_hint is None:
            import hashlib
            h = int(hashlib.sha256((self.context_id + "|" + str(self.screen_state.get("event", ""))).encode()).hexdigest()[:8], 16)
            start_hint = "B" if (h % 2 == 0 or "危" in str(self.screen_state.get("event_desc", "")) or "警告" in str(self.screen_state.get("event_desc", ""))) else "A"
        lines = [
            "【キャラクター】",
            f"A: {self.persona_a}",
            f"B: {self.persona_b}",
            "【関係性】",
            json.dumps(rel, ensure_ascii=False),
            "【現在の画面】",
            json.dumps(self.screen_state, ensure_ascii=False),
            "【画面変化】", *change_lines,
            "【話題】", str(self.current_topic),
            "【共有記憶（使う場合のみmemory_idsにID記載。捏造禁止）】", *mem_lines,
            "【直近履歴（行番号付き）】", *hist_lines,
            "【未解決】", *unresolved_lines,
            "【ユーザー最新発言】", (latest_user if latest_user else "なし"),
        ]
        if latest_user:
            lines += [
                "【最優先: ユーザー応答】",
                f"- 最初の1発言以上で「{latest_user}」に直接答える。reply_to=\"user\" を必ず付ける。",
                "- 分からないことは推測で捏造せず短く認める。",
            ]
        lines += [
            "【直前の表示】", (f"{self.history[-1]['speaker']}: {self.history[-1]['text']}" if self.history else "なし"),
            "【未表示の先読み（重複禁止）】", *undisp_lines,
            "【重複禁止リスト】", (" / ".join(forbidden[:14]) if forbidden else "なし"),
            "【生成条件】",
            f"- 最大{n_events}発言（または必要な沈黙）。現在の話題・画面・履歴に基づく。未来の画面イベントは捏造しない。",
            "- 重要: 直前の台詞や履歴・重複禁止リストを言い換えて繰り返さない。同じ話題は新しい具体例・視点・ボケ・ツッコミで一段進める。",
            "- 説明口調・状況の復唱・メタ発言を避け、1発言は目安20〜45字で簡潔に。",
            "- 各発言は直前の発言に具体的に反応する（ボケ・ツッコミ・質問・共感・反論・新しい提案のいずれか）。",
            "- 独自の具体物・角度を1つ入れ、新鮮さを出す。定型の相づち連発は避ける。",
            "- 機械的A→B交互を強制しない。B先行・同話者連続・短い相づち・沈黙可（沈黙は本当に間が必要な時のみ）。",
            f"- 自然な開始役の目安: {start_hint}（不自然ならもう一方でもよい）。発言比率を50:50に固定しない。",
            "- speakerはA/B、沈黙は speaker=\"SILENCE\", kind=\"silence\", text=\"\"。",
            "- kind候補はボケ/ツッコミ/質問/観察/共感/反論/冗談反応など自然な日本語ラベル可（例: boke, tsukkomi, question, observation, joke_react, disagree, agree, backchannel, silence）。",
            "- emotion/stanceは短い英小文字ラベル、reply_toは履歴行番号(整数)または\"user\"またはnull。",
            "- timing_msは100..3000の整数またはnull、validity_conditionは画面変化で無効になる短い条件。",
            "- 出力はJSONオブジェクトのみ（説明・コードフェンスなし）: {\"events\":[{\"speaker\":\"A\",\"kind\":\"boke\",\"text\":\"...\",\"emotion\":\"amused\",\"stance\":\"add\",\"reply_to\":null,\"timing_ms\":400,\"memory_ids\":[],\"validity_condition\":\"話題が変わったら無効\"}]}",
        ]
        if extra_instruction:
            lines.append("- 追加条件: " + extra_instruction)
        return "\n".join(lines)

    def apply_generated(self, events: list[dict], gen_id: int | None = None):
        self.generation_id = int(gen_id if gen_id is not None else self.generation_id + 1)
        recent_texts = [h.get("text", "") for h in self.history[-10:] if h.get("text")]
        recent_texts += [u.get("text", "") for u in self.undisplayed if u.get("text")]
        seen_norm = {E.norm_text(t) for t in recent_texts}
        accepted = []
        for e in events:
            e = dict(e)
            e["generation_id"] = self.generation_id
            e["world_revision"] = self.world_revision
            if e.get("speaker") == "SILENCE" or e.get("kind") == "silence":
                e["text"] = ""
                e["speaker"] = "SILENCE"
                e["kind"] = "silence"
                e["scheduled_gap_ms"] = E.scheduled_display_ms("", "silence")
                accepted.append(e); continue
            nt = E.norm_text(e.get("text", ""))
            if not nt:
                continue
            if e.get("text") in E.FORBIDDEN_EXAMPLE_LINES:
                self.stats["rejected_example"] += 1; continue
            dup = nt in seen_norm
            if not dup and len(nt) >= 8:
                dup = any(E.char_overlap(e.get("text", ""), t) >= 0.80 for t in recent_texts if len(t) >= 8)
            if dup:
                self.stats["rejected_duplicate"] += 1; continue
            e["scheduled_gap_ms"] = E.scheduled_display_ms(e.get("text", ""), e.get("kind") or "main", e.get("emotion"))
            accepted.append(e); seen_norm.add(nt); recent_texts.append(e.get("text", ""))
        self.undisplayed.extend(accepted)
        self.stats["generated"] += len(accepted)
        return accepted
