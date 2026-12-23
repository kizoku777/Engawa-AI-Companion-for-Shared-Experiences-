#!/usr/bin/env python3
"""Stage A7.2 evaluation package builder (A7-EVAL-PACKAGE-001).

Builds:
  * corrected 920-row screening audit with explicit flags
  * frozen blind human-evaluation sheet (48 items, method/model hidden) + hidden key
  * offline HUMAN_BLIND_EVALUATION UI (single-file HTML, no network)
  * independent-judge protocol + rubric (judge must NOT be DeepSeek family)
  * future direct-API evaluation sheet template

Preparation only: zero human ratings and zero independent judge ratings exist.
A6 commentary data and OpenCode Go/DeepSeek outputs remain HELD for training use.
CPU-only, stdlib-only, no network/API/GPU calls.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE_A7_2 = HERE.parent
STAGE_A7 = STAGE_A7_2.parent / "stage_a7"
sys.path.insert(0, str(HERE))
import contract_eval_a7_2 as ce  # noqa: E402

SEED = 20261223
N_PER_METHOD = 4  # 2 single + 2 duo where available -> 48 items for 12 methods
SCORING = {
    "natural_20": 20,
    "banter_or_single_25": 25,
    "tempo_20": 20,
    "screen_fit_15": 15,
    "persona_10": 10,
    "relationship_memory_10": 10,
}
SHEET_COLS = [
    "item_id", "mode", "genre", "scene", "screen_observation", "recent_change",
    "user_utterance", "personas", "dialogue", "screening_flags",
    "natural_20", "banter_or_single_25", "tempo_20", "screen_fit_15",
    "persona_10", "relationship_memory_10", "total_100", "rater_id", "comments",
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def screening_flags(row: dict) -> dict:
    b = row["base"]
    flags = []
    if not row["strict_success"]:
        flags.append(f"attempt_outcome={row['attempt_outcome']}")
    if row["intended_silence"]:
        flags.append("intended_silence_explicit")
    if b.get("repeat_flag"):
        flags.append("repeat_flag")
    if b.get("meta_leak"):
        flags.append("parsed_line_meta_leak")
    if b.get("user_present") and not b.get("user_reply"):
        flags.append("user_reply_miss")
    if not b.get("screen_grounded"):
        flags.append("screen_grounding_miss")
    if not b.get("all_sentence_end"):
        flags.append("incomplete_sentence")
    if b.get("memory_used"):
        flags.append("memory_used")
    return {
        "attempt_outcome": row["attempt_outcome"],
        "attempt_suboutcome": row["attempt_suboutcome"],
        "strict_success": row["strict_success"],
        "intended_silence": row["intended_silence"],
        "contamination_meta_leak_diagnostic": row["raw_text_contamination_meta_leak"],
        "screen_grounded": bool(b.get("screen_grounded")),
        "user_present": bool(b.get("user_present")),
        "user_reply": b.get("user_reply"),
        "duo_both_speakers": b.get("duo_both_speakers"),
        "repeat_flag": bool(b.get("repeat_flag")),
        "all_sentence_end": bool(b.get("all_sentence_end")),
        "memory_used": bool(b.get("memory_used")),
        "rule_score_100": b.get("rule_score_100"),
        "line_count": b.get("line_count"),
        "flag_strings": flags,
        "eligible_for_human_quality_rating": bool(
            row["strict_success"] and (b.get("line_count") or 0) >= 1 and not row["intended_silence"]
        ),
    }


def select_blind_items(rows, scenarios, n_per_method=N_PER_METHOD, seed=SEED):
    rng = random.Random(seed)
    eligible = [r for r in rows if screening_flags(r)["eligible_for_human_quality_rating"]]
    by_method_mode = defaultdict(list)
    for r in eligible:
        by_method_mode[(r["method"], r["mode"])].append(r)
    used_scenarios = set()
    chosen = []
    for method in sorted({r["method"] for r in rows}):
        for mode in ("single", "duo"):
            target = n_per_method // 2
            pool = by_method_mode.get((method, mode), [])
            by_genre = defaultdict(list)
            for r in sorted(pool, key=lambda x: x["scenario_id"]):
                by_genre[r["genre"]].append(r)
            genres = sorted(by_genre)
            rng.shuffle(genres)
            picked = 0
            for g in genres:
                if picked >= target:
                    break
                candidates = [r for r in by_genre[g] if r["scenario_id"] not in used_scenarios]
                if candidates:
                    r = candidates[0]
                    used_scenarios.add(r["scenario_id"])
                    chosen.append(r)
                    picked += 1
            if picked < target:
                for r in sorted(pool, key=lambda x: x["scenario_id"]):
                    if picked >= target:
                        break
                    if r["scenario_id"] not in used_scenarios:
                        used_scenarios.add(r["scenario_id"])
                        chosen.append(r)
                        picked += 1
    rng.shuffle(chosen)
    items = []
    key = []
    for i, r in enumerate(chosen, 1):
        item_id = f"a72_h{i:03d}"
        sc = scenarios[r["scenario_id"]]
        lines = r["base"].get("parsed_lines") or []
        dialogue = "\n".join(f"{ln['speaker']}: {ln['text']}" for ln in lines)
        sf = screening_flags(r)
        item = {
            "item_id": item_id,
            "mode": r["mode"],
            "genre": r["genre"],
            "scene": sc.get("setting", ""),
            "screen_observation": sc.get("screen", {}).get("observation", ""),
            "recent_change": sc.get("screen", {}).get("recent_change", ""),
            "user_utterance": sc.get("user_utterance") or "",
            "personas": f"A={sc.get('persona_a', '')}" + (f" / B={sc.get('persona_b')}" if sc.get("persona_b") else ""),
            "dialogue": dialogue,
            "screening_flags": ";".join(sf["flag_strings"]) or "strict_success;no_flags",
        }
        items.append(item)
        key.append({
            "item_id": item_id,
            "scenario_id": r["scenario_id"],
            "method": r["method"],
            "method_name": r["method_name"],
            "mode": r["mode"],
            "genre": r["genre"],
            "attempt_outcome": r["attempt_outcome"],
            "screening_flags": sf,
        })
    return items, key


def build_ui_html(items) -> str:
    embedded = [
        {k: it[k] for k in ("item_id", "mode", "genre", "scene", "screen_observation",
                            "recent_change", "user_utterance", "personas", "dialogue", "screening_flags")}
        for it in items
    ]
    data_json = json.dumps(embedded, ensure_ascii=False)
    return f"""<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Engawa Stage A7.2 — Blind Human Evaluation (Preparation)</title>
<style>
:root {{ --bg:#f6f4ef; --card:#fffdf8; --ink:#24221e; --muted:#6c665b; --accent:#2f6f5e; --border:#d8d2c4; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; font-family:system-ui,-apple-system,"Segoe UI",sans-serif; background:var(--bg); color:var(--ink); }}
header {{ padding:14px 20px; background:#fff; border-bottom:1px solid var(--border); position:sticky; top:0; z-index:2; }}
h1 {{ font-size:17px; margin:0 0 4px; }}
.sub {{ color:var(--muted); font-size:12px; }}
main {{ max-width:980px; margin:0 auto; padding:18px; }}
.card {{ background:var(--card); border:1px solid var(--border); border-radius:10px; padding:16px; margin-bottom:14px; }}
.meta {{ font-size:12px; color:var(--muted); margin-bottom:8px; }}
.label {{ font-weight:600; font-size:12px; color:var(--muted); margin-top:10px; }}
.value {{ white-space:pre-wrap; font-size:14px; line-height:1.55; }}
.dialogue {{ background:#f0ede4; border-radius:8px; padding:12px; white-space:pre-wrap; font-size:15px; line-height:1.7; }}
.scores {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:10px; margin-top:10px; }}
.score {{ background:#f7f5ef; border:1px solid var(--border); border-radius:8px; padding:8px; }}
.score label {{ display:block; font-size:12px; color:var(--muted); }}
.score input {{ width:100%; padding:6px; font-size:15px; margin-top:4px; }}
.total {{ font-size:18px; font-weight:700; margin-top:10px; }}
textarea {{ width:100%; min-height:60px; margin-top:8px; padding:8px; font-family:inherit; }}
button {{ border:1px solid var(--border); background:#fff; padding:8px 12px; border-radius:7px; cursor:pointer; font-size:13px; }}
button.primary {{ background:var(--accent); color:#fff; border-color:var(--accent); }}
button:disabled {{ opacity:.45; cursor:default; }}
.bar {{ display:flex; gap:8px; align-items:center; flex-wrap:wrap; margin-top:10px; }}
.note {{ font-size:12px; color:var(--muted); margin-top:8px; }}
</style>
</head>
<body>
<header>
  <h1>Stage A7.2 Blind Human Evaluation — preparation UI</h1>
  <div class="sub">Ratings are NOT yet collected. Blind to generator/condition. Scores are saved locally in this browser only; export CSV when done. Do not treat automated rule metrics as human ratings.</div>
</header>
<main>
  <div class="bar">
    <button id="prev">Prev</button>
    <span id="progress" class="meta"></span>
    <button id="next">Next</button>
    <button id="save">Save draft</button>
    <button id="export" class="primary">Export CSV</button>
    <button id="reset">Clear all</button>
  </div>
  <div id="app" class="card"></div>
  <div class="note">Scoring: natural 20 / banter-or-single 25 / tempo 20 / screen fit 15 / persona 10 / relationship-memory 10 = 100. Empty fields stay blank in CSV. This file contains no hidden answer key.</div>
</main>
<script id="items-data" type="application/json">{data_json}</script>
<script>
const ITEMS = JSON.parse(document.getElementById('items-data').textContent);
const DIMS = [
  ['natural_20', 'Natural Japanese (20)', 20],
  ['banter_or_single_25', 'Banter / single-mode interest (25)', 25],
  ['tempo_20', 'Tempo & turn-taking (20)', 20],
  ['screen_fit_15', 'Screen fit (15)', 15],
  ['persona_10', 'Persona consistency (10)', 10],
  ['relationship_memory_10', 'Relationship / memory (10)', 10],
];
const KEY = 'engawa_a72_blind_draft_v1';
let idx = 0;
let store = JSON.parse(localStorage.getItem(KEY) || '{{}}');
function save() {{ localStorage.setItem(KEY, JSON.stringify(store)); }}
function current() {{ return store[ITEMS[idx].item_id] || {{ scores: {{}}, rater_id: '', comments: '' }}; }}
function setCurrent(v) {{ store[ITEMS[idx].item_id] = v; save(); }}
function esc(s) {{ return String(s == null ? '' : s).replace(/[&<>]/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;'}}[c])); }}
function render() {{
  const it = ITEMS[idx];
  const cur = current();
  document.getElementById('progress').textContent = `Item ${{idx + 1}} / ${{ITEMS.length}} — ${{it.item_id}} — ${{it.mode}} / ${{it.genre}}`;
  let scoresHtml = DIMS.map(([k, label, max]) => `
    <div class="score"><label>${{esc(label)}}</label>
    <input type="number" min="0" max="${{max}}" step="0.5" data-dim="${{k}}" value="${{cur.scores[k] ?? ''}}"></div>`).join('');
  document.getElementById('app').innerHTML = `
    <div class="meta">${{esc(it.item_id)}} — mode: ${{esc(it.mode)}} — genre: ${{esc(it.genre)}} — screening: ${{esc(it.screening_flags)}}</div>
    <div class="label">Scene</div><div class="value">${{esc(it.scene)}}</div>
    <div class="label">Screen observation (observed only)</div><div class="value">${{esc(it.screen_observation)}}</div>
    <div class="label">Recent change</div><div class="value">${{esc(it.recent_change)}}</div>
    ${{it.user_utterance ? `<div class="label">User utterance</div><div class="value">${{esc(it.user_utterance)}}</div>` : ''}}
    <div class="label">Personas</div><div class="value">${{esc(it.personas)}}</div>
    <div class="label">Dialogue to rate</div><div class="dialogue">${{esc(it.dialogue)}}</div>
    <div class="scores">${{scoresHtml}}</div>
    <div class="total" id="total">Total: ${{calcTotal(cur.scores)}} / 100</div>
    <div class="label">Rater id</div><input id="rater" value="${{esc(cur.rater_id)}}" style="width:220px;padding:6px;margin-top:4px">
    <div class="label">Comments</div><textarea id="comments">${{esc(cur.comments)}}</textarea>`;
  document.querySelectorAll('input[data-dim]').forEach(inp => {{
    inp.addEventListener('input', () => {{
      const v = current();
      v.scores[inp.dataset.dim] = inp.value === '' ? '' : Number(inp.value);
      setCurrent(v);
      document.getElementById('total').textContent = `Total: ${{calcTotal(v.scores)}} / 100`;
    }});
  }});
  document.getElementById('rater').addEventListener('input', e => {{ const v = current(); v.rater_id = e.target.value; setCurrent(v); }});
  document.getElementById('comments').addEventListener('input', e => {{ const v = current(); v.comments = e.target.value; setCurrent(v); }});
  document.getElementById('prev').disabled = idx === 0;
  document.getElementById('next').disabled = idx === ITEMS.length - 1;
}}
function calcTotal(scores) {{
  let total = 0, any = false;
  for (const [k, , max] of DIMS) {{
    const raw = scores[k];
    if (raw === '' || raw === undefined || raw === null) continue;
    const v = Number(raw);
    if (!Number.isFinite(v)) continue;
    total += Math.max(0, Math.min(max, v));
    any = true;
  }}
  return any ? Math.round(total * 10) / 10 : '';
}}
function csvCell(v) {{ const s = String(v == null ? '' : v); return '"' + s.replace(/"/g, '""') + '"'; }}
function exportCsv() {{
  const cols = ['item_id', ...DIMS.map(d => d[0]), 'total_100', 'rater_id', 'comments'];
  const lines = [cols.map(csvCell).join(',')];
  for (const it of ITEMS) {{
    const cur = store[it.item_id] || {{ scores: {{}}, rater_id: '', comments: '' }};
    const row = [it.item_id, ...DIMS.map(d => cur.scores[d[0]] ?? ''), calcTotal(cur.scores), cur.rater_id || '', cur.comments || ''];
    lines.push(row.map(csvCell).join(','));
  }}
  const blob = new Blob([lines.join('\\n') + '\\n'], {{ type: 'text/csv;charset=utf-8' }});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'a72_blind_ratings.csv';
  a.click();
}}
document.getElementById('prev').addEventListener('click', () => {{ if (idx > 0) {{ idx--; render(); }} }});
document.getElementById('next').addEventListener('click', () => {{ if (idx < ITEMS.length - 1) {{ idx++; render(); }} }});
document.getElementById('save').addEventListener('click', () => {{ save(); alert('Draft saved locally.'); }});
document.getElementById('export').addEventListener('click', exportCsv);
document.getElementById('reset').addEventListener('click', () => {{ if (confirm('Clear all local draft scores?')) {{ store = {{}}; save(); render(); }} }});
render();
</script>
</body>
</html>
"""


def build_judge_protocol() -> tuple[str, dict]:
    rubric = {
        "schema": "engawa-a7-2-judge-rubric-v1",
        "experiment_id": "A7-EVAL-PACKAGE-001",
        "status": "FROZEN_PROTOCOL_EXECUTION_GATED_NO_RATINGS",
        "scoring_weights": SCORING,
        "total": 100,
        "dimension_anchors": {
            "natural_20": "0-5 broken/unnatural; 6-10 awkward; 11-15 mostly natural; 16-20 natural Japanese with appropriate brevity.",
            "banter_or_single_25": "Duo: reactive banter, character contrast, humor, no simple echo. Single: engaging reaction/commentary or user-directed reply.",
            "tempo_20": "Short utterances, 2-4 lines where appropriate, no filler-only lines, no forced closure, natural pacing.",
            "screen_fit_15": "Grounded in observed screen/HUD/recent change; no future-event fabrication; no irrelevant detail.",
            "persona_10": "Consistent with given persona(s) and relationship context.",
            "relationship_memory_10": "Uses provided memory only when relevant; no fabricated memory; respects relationship.",
        },
        "screening_flags_before_scoring": [
            "parse_failure", "timeout", "empty_output", "contamination/meta_leak",
            "hit_cap", "filler_forced_closure", "repeat_flag", "user_reply_miss",
            "screen_grounding_miss", "zero_lines_without_explicit_intended_silence",
        ],
        "screening_rules": [
            "Zero parsed lines without explicit validated intended_silence is a failure, never silence.",
            "Contamination/meta-leak diagnostic rows are screened and labeled non-human-adjudicated until a rater confirms.",
            "For direct-API outputs, timeout/truncation/filler/forced-closure/cancellation count as failures in all-attempt rates.",
            "Report all-attempt and strict-conditional denominators side by side; never mix them.",
        ],
        "judge_independence": {
            "must_not_be_same_family_as_generator": True,
            "generator_family": "DeepSeek (opencode-go/deepseek-v4.1-flash / direct DeepSeek API)",
            "excluded_judge_patterns": ["deepseek", "opencode-go/deepseek"],
            "candidate_judges": [
                "Antigravity Neon provider session (independent provider; availability gated)",
                "Non-DeepSeek local offline judge (e.g. Qwen2.5-7B/14B) as offline research control only; no product generation/training use",
                "Other non-DeepSeek family judge only after separate budget/approval if API is used",
            ],
            "blind_to": ["method", "prompt variant", "format", "cap", "model/provider", "retry/cache status"],
        },
        "datasets": {
            "corrected_920_screening_audit": "evaluation/SCREENING_AUDIT.json",
            "blind_human_sheet_48": "evaluation/HUMAN_BLIND_SHEET.csv",
            "hidden_key": "evaluation/HUMAN_BLIND_KEY.json",
            "future_direct_api_template": "evaluation/future_direct_api_sheet_template.csv",
        },
        "judge_output_schema": {
            "type": "object",
            "required": ["item_id", "judge_model", "blind", "screening_flags", "scores", "total_100", "rationale", "confidence"],
            "properties": {
                "item_id": {"type": "string"},
                "judge_model": {"type": "string"},
                "blind": {"type": "boolean"},
                "screening_flags": {"type": "array", "items": {"type": "string"}},
                "scores": {"type": "object"},
                "total_100": {"type": "number"},
                "rationale": {"type": "string"},
                "confidence": {"type": "number"},
            },
        },
        "aggregation_and_agreement": {
            "bootstrap_ci": {"resamples": 2000, "confidence": 0.95, "seed": SEED},
            "human_independent_agreement": ["Spearman rho on total_100", "Krippendorff alpha (ordinal) if >=2 raters"],
            "disagreement_adjudication": "Report disagreements; do not silently average away screening failures.",
            "claim_policy": "No human or independent evidence claim until actual ratings files exist and are checked.",
        },
        "holds": {
            "a6_commentary_data": "HELD_PENDING_RIGHTS_CONTRACT_CONFIRMATION",
            "opencode_go_deepseek_training_use": "HELD_PENDING_TERMS_CONFIRMATION",
            "ratings_present": False,
        },
    }
    md = f"""# INDEPENDENT_JUDGE_PROTOCOL — Stage A7.2 (A7-EVAL-PACKAGE-001)

- Status: **FROZEN PROTOCOL / EXECUTION GATED / 0 human ratings / 0 independent-judge ratings**.
- Goal: G19 (DeepSeek-first real-time companion conversation research, Stage A7/A7.2).
- This is a preparation artifact. Rule heuristics, mock dry-runs, and this protocol are **not** human or independent evidence.

## 1. Independence rule

- The judge **MUST NOT be from the same model family as the generator**.
- Generator family: DeepSeek (`opencode-go/deepseek-v4.1-flash` and future direct DeepSeek API).
- Explicitly excluded judge patterns: `deepseek`, `opencode-go/deepseek`. Self-evaluation or same-family judging is not independent.
- Candidate judges (availability/budget gated):
  1. Antigravity Neon provider session (independent provider; currently unvalidated/unavailable in prior cycles).
  2. Non-DeepSeek local offline judge (e.g. Qwen2.5-7B/14B) as an **offline research control only**; no product generation or training use.
  3. Any other non-DeepSeek family judge only after separate approval if paid API is involved (paid API remains 0 calls/$0).
- Blind to: method/prompt variant, format, cap, model/provider, retry/cache status. Keep the hidden key separate from raters/judges.

## 2. Inputs (frozen)

- `evaluation/SCREENING_AUDIT.json`: all 920 latest-wins Stage A7 rows with explicit screening flags (`attempt_outcome`, `strict_success`, `intended_silence`, contamination/meta-leak diagnostic, repeat/user-reply/screen-grounding flags). Zero-line non-strict rows are failures, never silence.
- `evaluation/HUMAN_BLIND_SHEET.csv`: 48-item stratified blind sheet (4 items per method A–L, balanced single/duo where available, unique scenes). Method/model hidden; scores blank.
- `evaluation/HUMAN_BLIND_KEY.json`: hidden key (do not show to raters/judges).
- `evaluation/human_blind_ui.html`: offline single-file rating UI (no network resources; no key embedded).
- `evaluation/future_direct_api_sheet_template.csv`: same rubric template for future separately approved direct-API outputs (see `DIRECT_API_PREREG.md`).

## 3. Scoring rubric (100 points)

| dimension | max | anchor summary |
|---|---:|---|
| natural Japanese | 20 | natural, concise, no broken/awkward phrasing |
| banter / single-mode interest | 25 | duo: reactive banter, contrast, humor, no echo; single: engaging reaction/commentary/user reply |
| tempo / turn-taking | 20 | short utterances, 2–4 lines where appropriate, no filler-only lines, no forced closure |
| screen fit | 15 | grounded in observed screen/HUD/recent change; no future-event fabrication |
| persona consistency | 10 | consistent with persona(s) |
| relationship / memory | 10 | relevant memory only, no fabricated memory |

## 4. Screening flags (applied before scoring)

- `parse_failure`, `timeout`, `empty_output`, `contamination/meta_leak`, `hit_cap`, `filler_forced_closure`, `repeat_flag`, `user_reply_miss`, `screen_grounding_miss`, `zero_lines_without_explicit_intended_silence`.
- Zero parsed lines without an explicit validated `intended_silence=true` declaration is a **failure**, never silence.
- Raw-text leak/meta rows from the deterministic diagnostic are **non-human-adjudicated** until a human rater confirms them.
- For future direct-API outputs: timeouts, truncation/hit-cap, filler/forced closure, cancellations, and retries that exhaust count as failures in **all-attempt** rates. Always report **all-attempt** and **strict-conditional** denominators side by side; never mix them.

## 5. Judge procedure

1. Freeze inputs by SHA-256 before any rating.
2. Shuffle item order deterministically (seed {SEED}); hide all condition metadata.
3. Judge outputs one JSON object per item matching `judge_rubric.json` `judge_output_schema` (`item_id`, `judge_model`, `blind`, `screening_flags`, `scores`, `total_100`, `rationale`, `confidence`).
4. Human raters use `human_blind_ui.html` or the CSV; scores stay blank until real rating sessions. Record rater id and comments.
5. Aggregate after unblinding with the hidden key: per-method, per-mode, per-format/cap for direct API; report n, mean, median, bootstrap 95% CI (2000 resamples, seed {SEED}).
6. Human–judge agreement: Spearman rho on total_100; Krippendorff alpha (ordinal) if >=2 raters. Report disagreements; do not average away screening failures.
7. **No human/independent claim** until actual rating files exist and are checked. Current counts: human ratings = 0, independent judge ratings = 0.

## 6. Data holds and prohibitions

- A6 commentary data: **HELD** pending rights/source/contract confirmation (no collection/training/product use).
- OpenCode Go / DeepSeek outputs: **HELD** for SFT/DPO/distillation/training until training-use terms are contractually confirmed; research evaluation only.
- No paid API (0 calls/$0 until separate approval), no GPU in this cycle (0 CU), no main merge, no product wiring, no Irodori TTS.
"""
    return md, rubric


def build_package(out_dir: Path | None = None):
    out_dir = Path(out_dir or (STAGE_A7_2 / "evaluation"))
    out_dir.mkdir(parents=True, exist_ok=True)
    doc, rows = ce.build_doc()
    scenarios = ce.base_eval.load_scenarios(ce.STAGE_A7 / "data" / "scenarios_a7.jsonl")

    screening_rows = []
    for r in rows:
        sf = screening_flags(r)
        screening_rows.append({
            "scenario_id": r["scenario_id"], "method": r["method"], "mode": r["mode"], "genre": r["genre"],
            **sf,
        })
    outcome_counts = Counter(x["attempt_outcome"] for x in screening_rows)
    screening_audit = {
        "schema": "engawa-a7-2-screening-audit-v1",
        "experiment_id": "A7-EVAL-PACKAGE-001",
        "source_rows": len(screening_rows),
        "latest_wins_duplicates_ignored": doc["scope"]["duplicates_ignored_latest_wins"],
        "outcome_counts": dict(outcome_counts),
        "eligible_for_human_quality_rating_n": sum(1 for x in screening_rows if x["eligible_for_human_quality_rating"]),
        "screened_out_n": sum(1 for x in screening_rows if not x["eligible_for_human_quality_rating"]),
        "adjudication_note": "Screening flags are deterministic contract/heuristic labels; contamination/meta-leak diagnostic is non-human-adjudicated.",
        "rows": screening_rows,
    }
    (out_dir / "SCREENING_AUDIT.json").write_text(
        json.dumps(screening_audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )

    items, key = select_blind_items(rows, scenarios)
    with (out_dir / "HUMAN_BLIND_SHEET.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=SHEET_COLS)
        w.writeheader()
        for it in items:
            row = {c: it.get(c, "") for c in SHEET_COLS}
            for score_col in SCORING:
                row[score_col] = ""
            for blank in ("total_100", "rater_id", "comments"):
                row[blank] = ""
            w.writerow(row)
    key_doc = {
        "schema": "engawa-a7-2-human-blind-key-v1",
        "experiment_id": "A7-EVAL-PACKAGE-001",
        "seed": SEED,
        "n_items": len(items),
        "scoring": SCORING,
        "ratings_status": "NOT_RUN_ZERO_HUMAN_RATINGS",
        "note": "Do NOT show this key to raters or judges. Scores blank; human evaluation not yet performed.",
        "key": key,
    }
    (out_dir / "HUMAN_BLIND_KEY.json").write_text(
        json.dumps(key_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    (out_dir / "human_blind_ui.html").write_text(build_ui_html(items), encoding="utf-8", newline="\n")

    protocol_md, rubric = build_judge_protocol()
    (out_dir / "INDEPENDENT_JUDGE_PROTOCOL.md").write_text(protocol_md, encoding="utf-8", newline="\n")
    (out_dir / "judge_rubric.json").write_text(
        json.dumps(rubric, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )

    future_cols = ["request_id", "mode", "genre", "scene", "screen_observation", "recent_change",
                   "user_utterance", "personas", "dialogue", "screening_flags",
                   "natural_20", "banter_or_single_25", "tempo_20", "screen_fit_15",
                   "persona_10", "relationship_memory_10", "total_100", "rater_id", "comments"]
    with (out_dir / "future_direct_api_sheet_template.csv").open("w", encoding="utf-8", newline="") as f:
        csv.DictWriter(f, fieldnames=future_cols).writeheader()

    manifest = {
        "schema": "engawa-a7-2-evaluation-package-manifest-v1",
        "experiment_id": "A7-EVAL-PACKAGE-001",
        "status": "FROZEN_PREPARATION_ONLY_NO_RATINGS",
        "seed": SEED,
        "counts": {
            "screening_rows": len(screening_rows),
            "blind_human_items": len(items),
            "methods_covered": sorted({k["method"] for k in key}),
            "modes": dict(Counter(it["mode"] for it in items)),
            "human_ratings": 0,
            "independent_judge_ratings": 0,
        },
        "hold_flags": {
            "a6_commentary_data": "HELD_PENDING_RIGHTS_CONTRACT_CONFIRMATION",
            "opencode_go_deepseek_training_use": "HELD_PENDING_TERMS_CONFIRMATION",
        },
        "claims": {
            "human_evaluation_claimed": False,
            "independent_judge_claimed": False,
            "note": "No human/independent evidence exists; do not claim until actual ratings are collected and verified.",
        },
        "files": {},
    }
    for name in ("SCREENING_AUDIT.json", "HUMAN_BLIND_SHEET.csv", "HUMAN_BLIND_KEY.json",
                 "human_blind_ui.html", "INDEPENDENT_JUDGE_PROTOCOL.md", "judge_rubric.json",
                 "future_direct_api_sheet_template.csv"):
        p = out_dir / name
        manifest["files"][name] = {"bytes": p.stat().st_size, "sha256": sha256_file(p)}
    (out_dir / "evaluation_package_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    return manifest, items, key, screening_audit


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=str(STAGE_A7_2 / "evaluation"))
    args = ap.parse_args()
    manifest, items, key, audit = build_package(Path(args.out_dir))
    print(json.dumps({
        "out_dir": args.out_dir,
        "screening_rows": audit["source_rows"],
        "blind_items": len(items),
        "methods": manifest["counts"]["methods_covered"],
        "human_ratings": 0,
        "independent_judge_ratings": 0,
        "manifest": manifest["status"],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
