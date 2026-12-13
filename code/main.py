"""Campaign allocation agent - entry point.

    py code/main.py                         # all 500 scored requests -> ./output.csv
    py code/main.py --samples               # 37 sample requests -> code/runs/samples/output.csv
    py code/main.py --model claude-haiku-5-5 --workers 8

Per-case results and traces are cached in <run-dir>/cases/<case_id>.json, so a
crashed run resumes where it stopped (use --force to recompute).
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

from agent.data import DATASET, DataStore  # noqa: E402
from agent.schema import OUTPUT_COLUMNS  # noqa: E402


def load_env() -> None:
    env = HERE / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def jdump(x) -> str:
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


def write_csv(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(OUTPUT_COLUMNS)
        for r in rows:
            w.writerow([r["case_id"], jdump(r["allocations"]), r["unallocated_budget_usd"],
                        jdump(r["decision_metrics"]), jdump(r["creative_recommendations"]),
                        jdump(r["comparisons"]), jdump(r["evidence_refs"]),
                        " ".join(r["rationale"].split())])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=str(DATASET / "marketing_requests.csv"))
    ap.add_argument("--output", default=None, help="CSV path (default ./output.csv, or run-dir/output.csv for --samples)")
    ap.add_argument("--run-dir", default=None)
    ap.add_argument("--samples", action="store_true", help="run dataset/sample_marketing_requests.csv")
    ap.add_argument("--provider", default="openrouter", choices=["openrouter", "anthropic"],
                    help="openrouter = any OpenAI-compatible endpoint from LLM_BASE_URL/LLM_API_KEY")
    ap.add_argument("--model", default=None,
                    help="default: LLM_MODEL or anthropic/claude-haiku-5.5 (openrouter); claude-sonnet-5-5 (anthropic)")
    ap.add_argument("--effort", default="medium", choices=["low", "medium", "high", "xhigh", "max"])
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--mode", default="single", choices=["single", "loop"],
                    help="single: get_brief + compare_variants are prefetched in code and constraints are "
                         "checked on submit, so most cases need one LLM call; loop: the model calls every tool")
    ap.add_argument("--cases", default=None, help="comma-separated case ids to run")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--force", action="store_true", help="ignore cached per-case results")
    args = ap.parse_args()

    if args.samples:
        args.input = str(DATASET / "sample_marketing_requests.csv")
    run_dir = Path(args.run_dir) if args.run_dir else HERE / "runs" / ("samples" if args.samples else "full")
    out_csv = Path(args.output) if args.output else (run_dir / "output.csv" if args.samples else ROOT / "output.csv")
    (run_dir / "cases").mkdir(parents=True, exist_ok=True)

    with open(args.input, encoding="utf-8", newline="") as f:
        case_ids = [r["case_id"] for r in csv.DictReader(f)]
    todo = case_ids
    if args.cases:
        want = set(args.cases.split(","))
        todo = [c for c in case_ids if c in want]
    if args.limit:
        todo = todo[: args.limit]

    load_env()
    from agent.llm import AnthropicVisionCaller, Usage, run_case
    from agent.vision import Vision

    store = DataStore()
    usage = Usage()
    if args.provider == "anthropic":
        import anthropic
        args.model = args.model or "claude-sonnet-5-5"
        client = anthropic.Anthropic(max_retries=6, timeout=600)
        caller = AnthropicVisionCaller(client, args.model, usage)
        runner = run_case
    else:
        import openai

        from agent.llm_openai import OpenAIVisionCaller, run_case_openai
        args.model = args.model or os.environ.get("LLM_MODEL") or "anthropic/claude-haiku-5.5"
        client = openai.OpenAI(base_url=os.environ.get("LLM_BASE_URL", "https://openrouter.ai/api/v1"),
                               api_key=os.environ["LLM_API_KEY"], max_retries=6, timeout=600)
        caller = OpenAIVisionCaller(client, args.model, usage)
        runner = run_case_openai
    vision = Vision(caller, HERE / "cache" / "vision" / args.model.replace("/", "_"))

    def path_for(cid: str) -> Path:
        return run_dir / "cases" / f"{cid}.json"

    pending = [c for c in todo if args.force or not path_for(c).exists()]
    print(f"{len(todo)} cases selected, {len(todo) - len(pending)} cached, {len(pending)} to run "
          f"with {args.model} (mode={args.mode}, effort={args.effort}, workers={args.workers})", flush=True)

    t0 = time.time()
    failures = 0

    quota_hit = threading.Event()  # daily quota exhausted: stop starting new cases

    def work(cid: str) -> str:
        if quota_hit.is_set():
            raise RuntimeError("skipped: daily quota exhausted")
        res = runner(client, store, cid, args.model, args.effort, usage, vision, mode=args.mode)
        path_for(cid).write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        return f"{cid} cost=${res['trace']['cost_usd']:.4f} err={res['trace']['error']}"

    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(work, c): c for c in pending}
        for i, fut in enumerate(as_completed(futs), 1):
            cid = futs[fut]
            try:
                print(f"[{i}/{len(pending)}] {fut.result()}", flush=True)
            except Exception as e:
                failures += 1
                if "PerDay" in str(e):
                    if not quota_hit.is_set():
                        print(f"[{i}/{len(pending)}] {cid} daily quota exhausted; stopping (resume later)", flush=True)
                    quota_hit.set()
                    continue
                if quota_hit.is_set():
                    continue
                print(f"[{i}/{len(pending)}] {cid} FAILED {type(e).__name__}: {e}", flush=True)
                traceback.print_exc()

    # Write the CSV from every cached case in input order.
    rows, missing = [], []
    for cid in case_ids:
        p = path_for(cid)
        if p.exists():
            rows.append(json.loads(p.read_text(encoding="utf-8"))["row"])
        else:
            missing.append(cid)
    write_csv(rows, out_csv)
    print(f"wrote {len(rows)} rows to {out_csv} in {time.time() - t0:.0f}s; missing={len(missing)} failures={failures}")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
