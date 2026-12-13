"""Agent loop: manual tool-use loop on the Messages API with full trace logging,
pydantic validation of the submitted plan (one retry), and token accounting."""
from __future__ import annotations

import json
import threading
import time
from collections import defaultdict
from typing import Any

import anthropic
from pydantic import ValidationError

from .data import DataStore, r2
from .prompts import SYSTEM_PROMPT, prefetched_message, user_message
from .schema import SubmittedPlan, inline_schema
from .tools import TOOL_SPECS, Toolbox, compact, dispatch

# USD per million tokens: input, output, cache write (5m), cache read.
PRICES = {
    "claude-sonnet-5-5": {"in": 2.00, "out": 10.00, "cw": 2.50, "cr": 0.10},
    "claude-haiku-5-5": {"in": 0.10, "out": 0.50, "cw": 0.125, "cr": 0.01},
    "claude-opus-5-5": {"in": 4.00, "out": 20.00, "cw": 5.00, "cr": 0.20},
}

SUBMIT_TOOL = {
    "name": "submit_plan",
    "description": "Submit the final campaign plan for this case. Call exactly once, after check_constraints.",
    "input_schema": inline_schema(SubmittedPlan),
}

MAX_TURNS = 12


class Usage:
    def __init__(self):
        self.lock = threading.Lock()
        self.by_model: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))

    @staticmethod
    def record(model: str, u: Any, kind: str) -> dict:
        return {"model": model, "kind": kind,
                "input_tokens": u.input_tokens or 0, "output_tokens": u.output_tokens or 0,
                "cache_creation_input_tokens": getattr(u, "cache_creation_input_tokens", 0) or 0,
                "cache_read_input_tokens": getattr(u, "cache_read_input_tokens", 0) or 0}

    def add(self, model: str, u: Any, kind: str = "planner") -> dict:
        rec = self.record(model, u, kind)
        rec["cost_usd"] = cost_usd(model, rec)
        return self.add_rec(rec)

    def add_rec(self, rec: dict) -> dict:
        model, kind = rec["model"], rec["kind"]
        with self.lock:
            agg = self.by_model[model]
            agg["calls"] += 1
            agg[f"calls_{kind}"] += 1
            for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"):
                agg[k] += rec[k]
        return rec


def cost_usd(model: str, rec: dict) -> float:
    p = PRICES.get(model)
    if not p:
        return 0.0
    return (rec["input_tokens"] * p["in"] + rec["output_tokens"] * p["out"]
            + rec["cache_creation_input_tokens"] * p["cw"] + rec["cache_read_input_tokens"] * p["cr"]) / 1e6


class AnthropicVisionCaller:
    def __init__(self, client, model: str, usage: "Usage"):
        self.client, self.model, self.usage = client, model, usage

    def __call__(self, blocks: list[dict]) -> tuple[str, dict]:
        resp = self.client.messages.create(model=self.model, max_tokens=2000, output_config={"effort": "low"},
                                           messages=[{"role": "user", "content": blocks}])
        rec = self.usage.add(self.model, resp.usage, kind="vision")
        return "".join(b.text for b in resp.content if b.type == "text"), rec


def _block_dump(b: Any) -> dict:
    d = b.model_dump(exclude_none=True) if hasattr(b, "model_dump") else dict(b)
    return d


def finalize(tb: Toolbox, plan: SubmittedPlan) -> dict:
    """Turn a validated plan into an output row. Decision metrics and the
    unallocated amount are computed deterministically from tool data."""
    table = tb.candidate_table()
    metrics = []
    for r in table:
        if not r["scope_eligible"]:
            continue
        m = json.loads(json.dumps(r["metric"]))
        for k in ("numerator", "denominator"):
            m["secondary"].pop(k, None)
        metrics.append(m)
    refs = [e.model_dump() for e in plan.evidence_refs]
    seen = {e["source_id"] for e in refs}

    def add(sid: str | None, detail: str) -> None:
        if sid and sid not in seen:
            seen.add(sid)
            refs.append({"source_id": sid, "detail": detail})

    add(tb.case_id, f"Budget ${tb.req['budget_usd']:g}; {tb.req['secondary_metric']} "
                    f"{tb.req['secondary_operator']} {tb.req['secondary_limit_pct']:g}%; evidence cutoff {tb.req['as_of']}")
    for r in table:
        if not r["scope_eligible"]:
            continue
        m = r["metric"]
        ad, sid = m["ad_variant_id"], m["scope"]["scope_id"]
        add(sid, f"Eligible scope, cap ${r['scope_cap_usd']:g}" if r["scope_cap_usd"] is not None else "Eligible scope")
        if r.get("ad_limit_id"):
            add(r["ad_limit_id"], f"{ad} in {sid} limited to ${r['ad_limit_usd']:g}")
        p, s = m["primary"], m["secondary"]
        for src in r["source_ids"]:
            if src.startswith("outcome-report"):
                add(src, f"{ad} in {sid}: {m['qualifying_outcomes']} qualifying outcomes on ${m['spend_usd']:g}"
                    if p["status"] == "confirmed" else f"{ad} in {sid}: outcome {p['status']}")
            elif src.startswith("secondary-report"):
                add(src, f"{ad} in {sid}: {s['name']} {s['numerator']}/{s['denominator']} = {s['value']}%"
                    if s["status"] == "confirmed" else f"{ad} in {sid}: {s['name']} {s['status']} at as_of")
    allocs = [a.model_dump() for a in plan.allocations if a.allocation_usd > 0]
    for a in allocs:
        a["allocation_usd"] = int(a["allocation_usd"]) if float(a["allocation_usd"]).is_integer() else r2(a["allocation_usd"])
    budget = tb.req["budget_usd"] or 0.0
    un = budget - sum(a["allocation_usd"] for a in allocs)
    un = int(round(un)) if abs(un - round(un)) < 1e-9 else r2(un)
    return {
        "case_id": tb.case_id,
        "allocations": allocs,
        "unallocated_budget_usd": un,
        "decision_metrics": metrics,
        "creative_recommendations": [c.model_dump(exclude_none=True) for c in plan.creative_recommendations],
        "comparisons": [c.model_dump(exclude_none=False) | {} for c in plan.comparisons],
        "evidence_refs": refs,
        "rationale": plan.rationale.strip(),
    }


def validate_ids(tb: Toolbox, plan: SubmittedPlan) -> None:
    known = tb.s.known_ids()
    bad = [e.source_id for e in plan.evidence_refs if e.source_id not in known]
    bad += [c.source_id for c in plan.creative_recommendations if c.source_id and c.source_id not in known]
    bad += [c.comparison_id for c in plan.comparisons if c.comparison_id and c.comparison_id not in known]
    if bad:
        raise ValueError(f"unknown source ids {bad}: use ids exactly as returned by the tools")


SINGLE_CALL_TOOLS = {"compare_variants", "query_performance", "inspect_creative"}


def prefetch(tb: Toolbox) -> tuple[str, dict]:
    """Single-call mode: run the two always-needed tools in code and return the first user
    message plus a trace turn recording their outputs (so evidence checks still see them)."""
    brief = dispatch(tb, "get_brief", {})
    variants = dispatch(tb, "compare_variants", {})
    msg = prefetched_message(tb.req, compact(brief), compact(variants))
    turn = {"turn": "prefetch", "tool_results": [
        {"tool": "get_brief", "input": {}, "output": brief},
        {"tool": "compare_variants", "input": {}, "output": variants}]}
    return msg, turn


def _clean_comparison(c: dict) -> dict:
    keep_null = {"comparison_id"}
    return {k: v for k, v in c.items() if v is not None or k in keep_null}


def run_case(client: anthropic.Anthropic, store: DataStore, case_id: str, model: str, effort: str,
             usage: Usage, vision=None, mode: str = "loop") -> dict:
    tb = Toolbox(store, case_id, vision=vision)
    req = tb.req
    trace: dict[str, Any] = {"case_id": case_id, "model": model, "effort": effort, "mode": mode,
                             "started": time.strftime("%Y-%m-%dT%H:%M:%S"), "turns": [], "usage": []}
    if mode == "single":
        first, pre_turn = prefetch(tb)
        trace["turns"].append(pre_turn)
        tools = [t for t in TOOL_SPECS if t["name"] in SINGLE_CALL_TOOLS] + [SUBMIT_TOOL]
    else:
        first = user_message(req)
        tools = TOOL_SPECS + [SUBMIT_TOOL]
    messages: list[dict] = [{"role": "user", "content": first}]
    retries_left = 1
    final: dict | None = None
    error: str | None = None
    for turn in range(MAX_TURNS + 2):
        resp = client.messages.create(
            model=model, max_tokens=16000,
            system=[{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],
            tools=tools, messages=messages, cache_control={"type": "ephemeral"},
            output_config={"effort": effort},
        )
        rec = usage.add(model, resp.usage, "planner")
        trace["usage"].append(rec)
        content = [_block_dump(b) for b in resp.content]
        trace["turns"].append({"turn": turn, "stop_reason": resp.stop_reason,
                               "assistant": [c for c in content if c.get("type") != "thinking"]})
        messages.append({"role": "assistant", "content": resp.content})
        if resp.stop_reason == "refusal":
            error = "model refusal"
            break
        uses = [b for b in resp.content if b.type == "tool_use"]
        if not uses:
            messages.append({"role": "user", "content": "Call submit_plan with the complete plan now."})
            trace["turns"][-1]["nudge"] = True
            continue
        results = []
        for b in uses:
            if b.name == "submit_plan":
                try:
                    plan = SubmittedPlan.model_validate(b.input)
                    validate_ids(tb, plan)
                    chk = tb.check_constraints([a.model_dump() for a in plan.allocations])
                    if not chk["ok"]:
                        raise ValueError("constraint violations: " + "; ".join(chk["violations"]))
                    final = finalize(tb, plan)
                    final["comparisons"] = [_clean_comparison(c) for c in final["comparisons"]]
                    results.append({"type": "tool_result", "tool_use_id": b.id, "content": "accepted"})
                except (ValidationError, ValueError) as e:
                    msg = str(e)[:3000]
                    trace["turns"][-1].setdefault("submit_errors", []).append(msg)
                    if retries_left > 0:
                        retries_left -= 1
                        results.append({"type": "tool_result", "tool_use_id": b.id, "is_error": True,
                                        "content": f"Plan rejected, fix and call submit_plan again: {msg}"})
                    else:
                        error = f"submit_plan failed after retry: {msg}"
                        results.append({"type": "tool_result", "tool_use_id": b.id, "is_error": True, "content": msg})
                continue
            try:
                out = dispatch(tb, b.name, dict(b.input))
                payload = compact(out)
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": payload})
                trace["turns"][-1].setdefault("tool_results", []).append(
                    {"tool": b.name, "input": b.input, "output": out})
            except Exception as e:  # tool bug -> tell the model, keep going
                results.append({"type": "tool_result", "tool_use_id": b.id, "is_error": True,
                                "content": f"{type(e).__name__}: {e}"})
                trace["turns"][-1].setdefault("tool_errors", []).append(f"{b.name}: {e}")
        messages.append({"role": "user", "content": results})
        if final is not None or error is not None:
            break
        if turn == MAX_TURNS - 1:
            messages.append({"role": "user", "content": "Turn limit reached. Call submit_plan now."})
    if final is None:
        # Honest fallback: fund nothing rather than guess.
        error = error or "no valid plan submitted"
        plan = SubmittedPlan(allocations=[], evidence_refs=[{"source_id": case_id, "detail": "request row"}],
                             rationale=f"No plan could be validated ({error}); the full budget is left unallocated.")
        final = finalize(tb, plan)
    trace["tool_calls"] = tb.calls
    trace["error"] = error
    trace["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    trace["cost_usd"] = round(sum(r.get("cost_usd", 0.0) for r in trace["usage"]), 6)
    return {"row": final, "trace": trace}
