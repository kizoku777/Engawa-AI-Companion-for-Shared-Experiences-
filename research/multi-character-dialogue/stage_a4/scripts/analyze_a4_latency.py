#!/usr/bin/env python3
"""Render A4 latency/E2 GPU run artifacts into a readable markdown report."""
from __future__ import annotations
import argparse
import json
from pathlib import Path


def load_json(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def fmt_ms(v):
    if v is None:
        return "-"
    return f"{float(v):.0f}"


def fmt_pct(v):
    if v is None:
        return "-"
    return f"{float(v) * 100:.1f}%"


def analyze_latency_dir(d: Path) -> str:
    s = load_json(d / "summary.json")
    if not s:
        return f"### {d.name}\n\nsummary.json が見つかりません。\n"
    ov = s.get("overall", {})
    meta = s.get("meta", {})
    t = s.get("targets", {})
    first_p50 = (ov.get("first_meaningful_ms") or {}).get("p50")
    full_p95 = (ov.get("full_generation_ms") or {}).get("p95")
    full_p50 = (ov.get("full_generation_ms") or {}).get("p50")
    full_p99 = (ov.get("full_generation_ms") or {}).get("p99")
    full2 = ov.get("full_under_2000ms_rate")
    full3 = ov.get("full_under_3000ms_rate")
    lines = []
    lines.append(f"### {d.name}\n")
    lines.append(f"- model: `{meta.get('model')}` / GPU: `{meta.get('gpu')}` / dtype: `{meta.get('dtype')}` / 4bit={meta.get('load_4bit')} / prefix_cache={meta.get('use_prefix_cache')}")
    lines.append(f"- load={meta.get('load_seconds')}s, wall={meta.get('wall_seconds')}s, completed={meta.get('completed')}, requests={ov.get('n')}, failures={ov.get('failures')}, timeouts={ov.get('timeouts')}, strict_success={fmt_pct(ov.get('strict_success_rate'))}")
    lines.append(f"- **First meaningful P50: {fmt_ms(first_p50)} ms** (target ≤ {t.get('first_meaningful_p50_ms')} ms: {'PASS' if first_p50 is not None and first_p50 <= t.get('first_meaningful_p50_ms', 1000) else 'FAIL'})")
    lines.append(f"- **Full generation P50/P95/P99: {fmt_ms(full_p50)} / {fmt_ms(full_p95)} / {fmt_ms(full_p99)} ms** (target P95 ≤ {t.get('full_generation_p95_ms')} ms: {'PASS' if full_p95 is not None and full_p95 <= t.get('full_generation_p95_ms', 3000) else 'FAIL'}; stretch ≤ {t.get('full_generation_stretch_p95_ms')} ms)")
    lines.append(f"- ≤2s rate: {fmt_pct(full2)} / ≤3s rate: {fmt_pct(full3)} / gap within 150–600ms: {fmt_pct(ov.get('gap_within_150_600_rate'))}")
    lines.append(f"- component P50 ms: preprocess={fmt_ms(ov.get('client_ms_p50'))}, prefill={fmt_ms(ov.get('prefill_ms_p50'))}, decode={fmt_ms(ov.get('decode_ms_p50'))}, parse={fmt_ms(ov.get('parse_ms_p50'))}, display_schedule={fmt_ms(ov.get('display_schedule_ms_p50'))}, decode tok/s={ov.get('decode_tok_per_sec_p50')}")
    lines.append(f"- quality heuristics: screen_grounded={fmt_pct(ov.get('screen_grounded_rate'))}, repetition_flag={fmt_pct(ov.get('repetition_flag_rate'))}, user_reply={fmt_pct(ov.get('user_reply_heuristic_rate'))}, mean_chars={ov.get('mean_chars')}")
    so = s.get("overall_success_only")
    if so:
        lines.append(f"- success-only: n={so.get('n')}, first P50={fmt_ms((so.get('first_meaningful_ms') or {}).get('p50'))}ms, full P95={fmt_ms((so.get('full_generation_ms') or {}).get('p95'))}ms")
    warm = meta.get("prefix_warmup")
    if warm:
        lines.append(f"- prefix warmup: `{json.dumps(warm, ensure_ascii=False)}`")
    lines.append("")
    lines.append("| cap | fmt | mode | n | fail | timeout | first P50 | full P50 | full P95 | ≤3s | gap target | screen | repeat | user reply |")
    lines.append("|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for key, c in sorted(s.get("by_config", {}).items()):
        parts = dict(kv.split("=", 1) for kv in key.split("|") if "=" in kv)
        lines.append(
            f"| {parts.get('cap')} | {parts.get('fmt')} | {parts.get('mode')} | {c.get('n')} | {c.get('failures')} | {c.get('timeouts')} | "
            f"{fmt_ms((c.get('first_meaningful_ms') or {}).get('p50'))} | {fmt_ms((c.get('full_generation_ms') or {}).get('p50'))} | {fmt_ms((c.get('full_generation_ms') or {}).get('p95'))} | "
            f"{fmt_pct(c.get('full_under_3000ms_rate'))} | {fmt_pct(c.get('gap_within_150_600_rate'))} | {fmt_pct(c.get('screen_grounded_rate'))} | {fmt_pct(c.get('repetition_flag_rate'))} | {fmt_pct(c.get('user_reply_heuristic_rate'))} |"
        )
    lines.append("")
    return "\n".join(lines)


def analyze_g18_dir(d: Path) -> str | None:
    sv = load_json(d / "screen_verdict.json")
    ev = load_json(d / "expand_verdict.json")
    e2v = load_json(d / "e2_verdict.json")
    if not sv and not ev and not e2v:
        return None
    lines = [f"### {d.name} (G18 staged)\n"]
    if sv:
        lines.append(f"- experiment: `{sv.get('experiment_id')}` / selected_model: `{sv.get('selected_model')}` / verdict: `{sv.get('selected_verdict')}` / next: `{sv.get('next_action')}`")
        lines.append(f"- prereg sha256: `{sv.get('preregistration_sha256')}`")
        for a in sv.get("attempts", []):
            m = a.get("metrics") or {}
            lines.append(
                f"- attempt `{a.get('model')}`: verdict=`{a.get('verdict')}` evidence=`{a.get('research_evidence')}` "
                f"n={m.get('n')} fail_rate={m.get('failure_rate')} strict_success={m.get('strict_success_rate')} "
                f"first_P50={fmt_ms(m.get('first_meaningful_p50_ms'))}ms full_P95={fmt_ms(m.get('full_generation_p95_ms'))}ms "
                f"gap={fmt_pct(m.get('display_gap_within_150_600_rate'))} grounded={fmt_pct(m.get('screen_grounded_rate'))} "
                f"repeat={fmt_pct(m.get('repetition_flag_rate'))} user_reply={fmt_pct(m.get('user_reply_heuristic_rate'))}"
            )
    if ev:
        e = ev.get("best_config") or {}
        lines.append(f"- expand: verdict=`{ev.get('verdict')}` best_config=`cap{e.get('cap')}|{e.get('format')}|{e.get('mode')}` full_P95={fmt_ms(e.get('full_generation_p95_ms'))}ms evidence=`{ev.get('research_evidence')}`")
    if e2v:
        lines.append(f"- e2: verdict=`{e2v.get('verdict')}` winner=`{e2v.get('winner_method')}` provisional=`{e2v.get('provisional')}` evidence=`{e2v.get('research_evidence')}`")
    # attempt sub-summaries (blind review counts, smoke abort etc.)
    for sp in sorted(d.glob("attempt_*/summary.json")):
        s = load_json(sp) or {}
        em = s.get("evaluation") or {}
        meta = s.get("meta") or {}
        lines.append(f"  - {sp.parent.name}: verdict={em.get('verdict')} completed={em.get('completed_requests')} smoke_fail={em.get('smoke_failures')} smoke_aborted={em.get('smoke_aborted')} wall={meta.get('wall_seconds')}s meta_research_evidence={meta.get('research_evidence')}")
    lines.append("")
    return "\n".join(lines)


def analyze_e2_dir(d: Path) -> str:
    s = load_json(d / "summary.json")
    if not s:
        return f"### {d.name}\n\nsummary.json が見つかりません。\n"
    meta = s.get("meta", {})
    lines = [f"### {d.name}\n"]
    lines.append(f"- model: `{meta.get('model')}` / GPU: `{meta.get('gpu')}` / dtype: `{meta.get('dtype')}` / wall={meta.get('wall_seconds')}s / completed={meta.get('completed')}")
    lines.append("")
    lines.append("| method | n | calls | tokens | method success | timeout | first meaningful P50 | first visible P50 | full gen P95 | silence mean | stale selection | interrupt P50/max | user resp P50/P95 | stale discard | wasted tok | gap target | screen | repeat |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|")
    for m, c in sorted(s.get("by_method", {}).items()):
        lines.append(
            f"| {m} | {c.get('n')} | {c.get('calls_mean')} | {c.get('tokens_total_mean')} | {fmt_pct(c.get('method_success_rate'))} | {fmt_pct(c.get('timeout_rate'))} | "
            f"{fmt_ms(c.get('first_meaningful_p50_ms'))} | {fmt_ms(c.get('first_visible_p50_ms'))} | {fmt_ms(c.get('full_generation_p95_ms'))} | "
            f"{fmt_ms(c.get('mean_inter_utterance_silence_ms'))} | {fmt_pct(c.get('stale_selection_rate'))} | "
            f"{fmt_ms(c.get('interrupt_processing_p50_ms'))}/{fmt_ms(c.get('interrupt_processing_max_ms'))} | "
            f"{fmt_ms(c.get('user_response_from_interrupt_p50_ms'))}/{fmt_ms(c.get('user_response_from_interrupt_p95_ms'))} | "
            f"{fmt_pct(c.get('stale_discard_rate_mean'))} | {c.get('wasted_tokens_after_event_mean')} | {fmt_pct(c.get('gap_within_150_600_rate'))} | {fmt_pct(c.get('screen_grounded_rate'))} | {fmt_pct(c.get('repetition_flag_rate'))} |"
        )
    lines.append("")
    return "\n".join(lines)


def analyze_judge_dir(d: Path) -> str:
    s = load_json(d / "summary.json")
    if not s:
        return f"### {d.name}\n\nsummary.json が見つかりません。\n"
    meta = s.get("meta", {})
    lines = [f"### {d.name}\n"]
    lines.append(f"- judge model: `{meta.get('model')}` / GPU: `{meta.get('gpu')}` / dtype: `{meta.get('dtype')}` / samples={meta.get('samples_judged')} / parse_rate={fmt_pct((s.get('overall') or {}).get('parse_rate'))} / tokens={meta.get('tokens_total')}")
    lines.append(f"- 注: 補助OSS Judge（Qwen2.5-3B）であり、最終的な独立/人間評価の代替ではない。")
    lines.append("")
    lines.append("| model | config | n | natural | interest | screen_fit | user_reply | repetition_low | completeness | overall |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for k, c in sorted(s.get("by_config", {}).items()):
        parts = k.split("|", 1)
        model = parts[0]; cfg = parts[1] if len(parts) > 1 else ""
        lines.append(f"| {model} | {cfg} | {c.get('n')} | {c.get('natural')} | {c.get('interest')} | {c.get('screen_fit')} | {c.get('user_reply')} | {c.get('repetition_low')} | {c.get('completeness')} | {c.get('overall')} |")
    if s.get("by_method"):
        lines.append("")
        lines.append("| model | e2_method | mode | n | natural | interest | screen_fit | user_reply | completeness | overall |")
        lines.append("|---|---|---|---:|---:|---:|---:|---:|---:|---:|")
        for k, c in sorted(s.get("by_method", {}).items()):
            parts = k.split("|")
            lines.append(f"| {parts[0] if len(parts)>0 else ''} | {parts[1] if len(parts)>1 else ''} | {parts[2] if len(parts)>2 else ''} | {c.get('n')} | {c.get('natural')} | {c.get('interest')} | {c.get('screen_fit')} | {c.get('user_reply')} | {c.get('completeness')} | {c.get('overall')} |")
    lines.append("")
    return "\n".join(lines)


def analyze_constrained_dir(d: Path) -> str:
    s = load_json(d / "summary.json")
    if not s:
        return f"### {d.name}\n\nsummary.json が見つかりません。\n"
    meta = s.get("meta", {})
    probe = meta.get("probe", {})
    lines = [f"### {d.name}\n"]
    lines.append(f"- model: `{meta.get('model')}` / GPU: `{meta.get('gpu')}` / dtype: `{meta.get('dtype')}` / wall={meta.get('wall_seconds')}s / completed={meta.get('completed')}")
    lines.append(f"- package probe: `{json.dumps(probe, ensure_ascii=False)[:600]}` / skipped={meta.get('backends_skipped')} / prepare_errors={meta.get('prepare_errors')}")
    lines.append("")
    lines.append("| backend | cap | mode | n | parse failure | strict success | timeout | hit cap | tokens mean | first P50 | full P50 | full P95 | mask P50 | parse P50 |")
    lines.append("|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for key, c in sorted(s.get("by_config", {}).items()):
        parts = key.split("|")
        lines.append(f"| {parts[0] if len(parts)>0 else ''} | {(parts[1] if len(parts)>1 else '').replace('cap','')} | {parts[2] if len(parts)>2 else ''} | {c.get('n')} | {fmt_pct(c.get('parse_failure_rate'))} | {fmt_pct(c.get('strict_success_rate'))} | {fmt_pct(c.get('timeout_rate'))} | {fmt_pct(c.get('hit_cap_rate'))} | {c.get('tokens_out_mean')} | {fmt_ms(c.get('first_meaningful_p50_ms'))} | {fmt_ms(c.get('full_generation_p50_ms'))} | {fmt_ms(c.get('full_generation_p95_ms'))} | {fmt_ms(c.get('mask_p50_ms'))} | {fmt_ms(c.get('parse_p50_ms'))} |")
    ref = s.get("reference_schema_fsm_prior")
    if ref:
        lines.append("")
        lines.append(f"- reference prior SchemaFsm: `{json.dumps(ref, ensure_ascii=False)}`")
    lines.append("")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    rd = Path(args.run_dir)
    out = Path(args.out) if args.out else rd / "A4_LATENCY_REPORT.md"
    parts = [f"# A4 latency/E2 GPU benchmark report ({rd.name})\n"]
    parts.append("注意: 本結果はColab GPU上のOSSモデル実測。有料DeepSeek API速度ではない。E2のイベント時刻は合成トレース、表示はルールベースで、TTS/Android実機・人間/独立Judge品質評価は含まない。\n")
    for d in sorted(rd.iterdir()):
        if not d.is_dir():
            continue
        if d.name.startswith("latency_"):
            parts.append(analyze_latency_dir(d))
        elif d.name.startswith("e2_"):
            parts.append(analyze_e2_dir(d))
        elif d.name.startswith("quality_judge"):
            parts.append(analyze_judge_dir(d))
        elif d.name.startswith("constrained_"):
            parts.append(analyze_constrained_dir(d))
        elif d.name.startswith("speculative_"):
            sp = load_json(d / "speculative_probe.json")
            if sp:
                parts.append(f"### {d.name}\n\n- status: `{sp.get('status')}` / GPU: `{sp.get('gpu')}` / policy_ok: `{sp.get('policy_ok')}`\n- frameworks: `{json.dumps(sp.get('frameworks', {}), ensure_ascii=False)}`\n- candidates: `{json.dumps([{'repo': c.get('repo'), 'license': c.get('license_now', c.get('known_license')), 'eligible': c.get('eligible')} for c in sp.get('candidates', [])], ensure_ascii=False)}`\n- suffix: `{json.dumps(sp.get('suffix_candidate', {}), ensure_ascii=False)[:500]}`\n")
        else:
            g18 = analyze_g18_dir(d)
            if g18:
                parts.append(g18)
    out.write_text("\n".join(parts), encoding="utf-8")
    print("ANALYZED", out)


if __name__ == "__main__":
    main()
