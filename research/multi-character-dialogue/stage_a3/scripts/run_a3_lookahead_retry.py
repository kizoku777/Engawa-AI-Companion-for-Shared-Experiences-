#!/usr/bin/env python3
"""Re-run lookahead schemes A-G with sufficient max_new_tokens to avoid JSON truncation (8 contexts, 12+ schemes)."""
from __future__ import annotations
import argparse, json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import a3_engine as E
from a3_contexts import make_contexts, context_split
from run_a3_teacher import Teacher, state_from_ctx, append_record, load_jsonl


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3-8B")
    ap.add_argument("--out-dir", default="/content/a3_out2")
    ap.add_argument("--load-4bit", action="store_true")
    ap.add_argument("--n-ctx", type=int, default=8)
    args = ap.parse_args()
    od = Path(args.out_dir); od.mkdir(parents=True, exist_ok=True)
    out = od / "lookahead.jsonl"; done_file = od / "lookahead.done"
    if done_file.exists():
        print("LOOKAHEAD_RETRY_ALREADY_DONE", flush=True); return
    teacher = Teacher(args.model, load_4bit=args.load_4bit)
    ctxs = make_contexts(args.n_ctx, offset=40)
    schemes = [("A_1", 1), ("B_2", 2), ("C_4", 4), ("D_6", 6), ("E_8", 8), ("F_variable", None), ("G_variable_replan", None)]
    t0 = time.time()
    for scheme, n_fixed in schemes:
        prompts = []; metas = []
        for ctx in ctxs:
            st = state_from_ctx(ctx)
            n = n_fixed if n_fixed is not None else (6 if float(st.screen_state.get("tension", 3)) >= 7 else 4)
            prompts.append(st.build_prompt(n)); metas.append((ctx, n))
        max_new = int(min(1700, 160 + n * 150)) if n_fixed is not None else 1300
        gen = teacher.generate(prompts, max_new_tokens=max_new, temperature=0.85, batch_size=8)
        for (ctx, n), g in zip(metas, gen):
            events, pmeta = E.parse_events(g["raw"])
            rec = {"scheme": scheme, "context_id": ctx["context_id"], "split": context_split(ctx["context_id"]),
                   "requested_n": n, "parsed": events, "parse_meta": pmeta, "raw": g["raw"][:6000],
                   "tokens_in": g["tokens_in"], "tokens_out": g["tokens_out"], "seconds": g["batch_seconds"], "max_new_tokens": max_new,
                   "context_event": ctx["events"][0], "context_events_future": ctx["events"][1:]}
            append_record(out, rec)
        print("LOOKAHEAD_RETRY", scheme, "done", round(time.time() - t0, 1), flush=True)
    done_file.write_text("done\n", encoding="utf-8")
    print("LOOKAHEAD_RETRY_DONE", round(time.time() - t0, 1), flush=True)


if __name__ == "__main__":
    main()
