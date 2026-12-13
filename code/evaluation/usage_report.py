"""Build evaluation/usage_report.md from a run's per-case traces plus the vision cache.

    py code/evaluation/usage_report.py                 # code/runs/full -> code/evaluation/usage_report.md
    py code/evaluation/usage_report.py --run-dir code/runs/samples --out code/runs/samples/usage_report.md

Planner usage comes from trace["usage"] (one record per LLM call). Vision calls are cached
per media_path and their usage record is stored in the cache file, so each asset is counted
once, whichever run first looked at it.
"""
from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
CODE = HERE.parent


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", default=str(CODE / "runs" / "full"))
    ap.add_argument("--out", default=str(HERE / "usage_report.md"))
    args = ap.parse_args()
    run_dir = Path(args.run_dir)

    traces = [json.loads(p.read_text(encoding="utf-8"))["trace"] for p in sorted((run_dir / "cases").glob("*.json"))]
    if not traces:
        raise SystemExit(f"no traces in {run_dir / 'cases'}")
    models = sorted({t.get("model") for t in traces})
    providers = sorted({t.get("provider") for t in traces})

    agg = defaultdict(lambda: {"calls": 0, "in": 0, "out": 0, "cache_read": 0, "cache_write": 0, "cost": 0.0})
    per_case_calls, per_case_in, per_case_out, per_case_cost, wall = [], [], [], [], []
    errors = 0
    for t in traces:
        c_calls = c_in = c_out = 0
        for u in t.get("usage", []):
            a = agg[(u.get("model"), u.get("kind", "planner"))]
            a["calls"] += 1
            a["in"] += u.get("input_tokens", 0) or 0
            a["out"] += u.get("output_tokens", 0) or 0
            a["cache_read"] += u.get("cache_read_input_tokens", 0) or 0
            a["cache_write"] += u.get("cache_creation_input_tokens", 0) or 0
            a["cost"] += u.get("cost_usd", 0.0) or 0.0
            c_calls += 1
            c_in += u.get("input_tokens", 0) or 0
            c_out += u.get("output_tokens", 0) or 0
        per_case_calls.append(c_calls)
        per_case_in.append(c_in)
        per_case_out.append(c_out)
        per_case_cost.append(t.get("cost_usd", 0.0) or 0.0)
        errors += bool(t.get("error"))
        try:
            from datetime import datetime
            wall.append((datetime.fromisoformat(t["finished"]) - datetime.fromisoformat(t["started"])).total_seconds())
        except Exception:
            pass

    vision_files = []
    for m in models:
        vdir = CODE / "cache" / "vision" / str(m).replace("/", "_")
        vision_files += sorted(vdir.glob("*.json")) if vdir.exists() else []
    for p in vision_files:
        rec = json.loads(p.read_text(encoding="utf-8")).get("usage") or {}
        a = agg[(rec.get("model", "?"), "vision")]
        a["calls"] += 1
        a["in"] += rec.get("input_tokens", 0) or 0
        a["out"] += rec.get("output_tokens", 0) or 0
        a["cache_read"] += rec.get("cache_read_input_tokens", 0) or 0
        a["cost"] += rec.get("cost_usd", 0.0) or 0.0

    tot = {k: sum(a[k] for a in agg.values()) for k in ("calls", "in", "out", "cache_read", "cost")}
    n = len(traces)
    req_csv = CODE.parent / "dataset" / "marketing_requests.csv"
    total_requests = sum(1 for _ in req_csv.open(encoding="utf-8")) - 1 if req_csv.exists() else "?"
    inspect_calls = sum(1 for t in traces for c in t.get("tool_calls", []) if (c.get("tool") or c.get("name")) == "inspect_creative")

    L = [
        "# Usage report",
        "",
        f"Run directory: `{(run_dir.resolve().relative_to(CODE.parent) if run_dir.resolve().is_relative_to(CODE.parent) else run_dir).as_posix()}`  ",
        f"Requests: **{n}** of {total_requests} scored requests (agent errors / fallbacks: {errors})  ",
        f"Providers: {', '.join(map(str, providers))}  ",
        f"Models: {', '.join(map(str, models))}  ",
        "",
        "Pricing: Gemini 2.5 Flash was used on the Google AI free tier, so the billed cost is $0. "
        "Costs below are what the endpoint reported (or the price table in `agent/llm.py` / `agent/llm_openai.py` for paid models).",
        "",
        "## Totals by model and call kind",
        "",
        "| model | kind | calls | input tokens | output tokens | cached input read | cost USD |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for (m, k), a in sorted(agg.items(), key=lambda x: (str(x[0][0]), x[0][1])):
        L.append(f"| {m} | {k} | {a['calls']:,} | {a['in']:,} | {a['out']:,} | {a['cache_read']:,} | {a['cost']:.4f} |")
    L.append(f"| **total** | | **{tot['calls']:,}** | **{tot['in']:,}** | **{tot['out']:,}** | **{tot['cache_read']:,}** | **{tot['cost']:.4f}** |")
    L += [
        "",
        "## Per-request averages (planner calls)",
        "",
        "| metric | mean | median | max |",
        "|---|---:|---:|---:|",
    ]
    for name, xs, fmt in [("LLM calls", per_case_calls, "{:.1f}"), ("input tokens", per_case_in, "{:,.0f}"),
                          ("output tokens", per_case_out, "{:,.0f}"), ("cost USD", per_case_cost, "{:.5f}"),
                          ("wall seconds", wall, "{:.1f}")]:
        if xs:
            L.append(f"| {name} | {fmt.format(statistics.mean(xs))} | {fmt.format(statistics.median(xs))} | {fmt.format(max(xs))} |")
    L += [
        "",
        f"inspect_creative tool calls: {inspect_calls} (vision model calls: {len(vision_files)}; repeats served from the media_path cache).",
        "Vision calls are counted once per cached asset; some assets may first have been inspected during the sample runs.",
        "",
        "Earlier development runs (37 samples: a partial Claude Haiku 5.5 run via OpenRouter, then two Gemini runs) are not included above; "
        "the Haiku sample cases cost $0.002-$0.0054 each.",
        "",
    ]
    Path(args.out).write_text("\n".join(L), encoding="utf-8", newline="\n")
    print(f"wrote {args.out}: {n} requests, {tot['calls']} calls, {tot['in']:,} in / {tot['out']:,} out, ${tot['cost']:.4f}")


if __name__ == "__main__":
    main()
