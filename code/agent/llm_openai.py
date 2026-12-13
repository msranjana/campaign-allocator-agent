"""OpenAI-compatible provider (OpenRouter by default). Same tools, same
validation and finalisation as the Anthropic path; only the wire format differs.

Config (code/.env or environment): LLM_BASE_URL, LLM_API_KEY, LLM_MODEL.
"""
from __future__ import annotations

import json
import re
import time
from typing import Any

from pydantic import ValidationError

from .data import DataStore
from .llm import (MAX_TURNS, SINGLE_CALL_TOOLS, SUBMIT_TOOL, Usage, _clean_comparison, finalize, prefetch,
                  validate_ids)
from .prompts import SYSTEM_PROMPT, user_message
from .schema import SubmittedPlan
from .tools import TOOL_SPECS, Toolbox, compact, dispatch

# Fallback USD per 1M tokens when the provider does not return a cost.
OR_PRICES = {
    "anthropic/claude-haiku-5.5": {"in": 0.10, "out": 0.50, "cr": 0.01},
    "anthropic/claude-sonnet-5.5": {"in": 2.00, "out": 10.00, "cr": 0.10},
}


def is_openrouter(client) -> bool:
    return "openrouter.ai" in str(client.base_url)


def provider_extras(client, effort: str | None = None) -> dict:
    """OpenRouter accepts usage accounting and a unified reasoning knob; other
    OpenAI-compatible endpoints (e.g. Gemini) get the standard reasoning_effort only."""
    if is_openrouter(client):
        body: dict = {"usage": {"include": True}}
        if effort:
            body["reasoning"] = {"effort": effort}
        return {"extra_body": body}
    return {"reasoning_effort": effort if effort in ("low", "medium", "high") else "medium"} if effort else {}


def create_with_backoff(client, **kw):
    """Retry temporary refusals with a wait: OpenRouter's 402 in-flight budget, per-minute
    429 rate limits (honouring the server's retry delay) and 503 overload. A per-day quota
    429 is raised so the run stops and can be resumed later."""
    import openai
    for attempt in range(12):
        try:
            return client.chat.completions.create(**kw)
        except openai.APIStatusError as e:
            body = str(getattr(e, "body", "")) + str(e)
            last = attempt >= 11
            if e.status_code == 402 and "in_flight" in body and not last:
                time.sleep(15 * (attempt + 1))
                continue
            if e.status_code == 429 and "PerDay" not in body and not last:
                m = re.search(r"retry in ([0-9.]+)s", body) or re.search(r"'retryDelay': '([0-9.]+)s'", body)
                time.sleep((float(m.group(1)) if m else 30.0) + 2.0)
                continue
            if e.status_code in (500, 502, 503, 504) and not last:
                time.sleep(20 * (attempt + 1))
                continue
            raise


def oa_tools(names: set[str] | None = None) -> list[dict]:
    specs = [t for t in TOOL_SPECS if names is None or t["name"] in names] + [SUBMIT_TOOL]
    return [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                              "parameters": t["input_schema"]}}
            for t in specs]


def usage_rec(model: str, u: Any, kind: str) -> dict:
    d = u.model_dump() if hasattr(u, "model_dump") else dict(u or {})
    cached = ((d.get("prompt_tokens_details") or {}).get("cached_tokens")) or 0
    write = ((d.get("prompt_tokens_details") or {}).get("cache_write_tokens")) or 0
    prompt = d.get("prompt_tokens") or 0
    rec = {"model": model, "kind": kind,
           "input_tokens": max(prompt - cached - write, 0), "output_tokens": d.get("completion_tokens") or 0,
           "cache_creation_input_tokens": write, "cache_read_input_tokens": cached}
    if d.get("cost") is not None:
        rec["cost_usd"] = float(d["cost"])
    else:
        p = OR_PRICES.get(model)
        if p:
            rec["cost_usd"] = (rec["input_tokens"] * p["in"] + write * p["in"] * 1.25
                               + cached * p["cr"] + rec["output_tokens"] * p["out"]) / 1e6
    return rec


class OpenAIVisionCaller:
    """Adapter so agent.vision.Vision can call an OpenAI-compatible endpoint."""

    def __init__(self, client, model: str, usage: Usage):
        self.client, self.model, self.usage = client, model, usage

    def __call__(self, blocks: list[dict]) -> tuple[str, dict]:
        parts = []
        for b in blocks:
            if b["type"] == "text":
                parts.append({"type": "text", "text": b["text"]})
            else:
                parts.append({"type": "image_url", "image_url": {
                    "url": f"data:{b['source']['media_type']};base64,{b['source']['data']}"}})
        resp = create_with_backoff(
            self.client, model=self.model, max_tokens=2000, messages=[{"role": "user", "content": parts}],
            **provider_extras(self.client))
        rec = usage_rec(self.model, resp.usage, "vision")
        self.usage.add_rec(rec)
        return resp.choices[0].message.content or "", rec


def run_case_openai(client, store: DataStore, case_id: str, model: str, effort: str,
                    usage: Usage, vision=None, mode: str = "loop") -> dict:
    tb = Toolbox(store, case_id, vision=vision)
    req = tb.req
    pre_turn = None
    if mode == "single":
        first, pre_turn = prefetch(tb)
        tools = oa_tools(SINGLE_CALL_TOOLS)
    else:
        first = user_message(req)
        tools = oa_tools()
    system = ([{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}]
              if is_openrouter(client) else SYSTEM_PROMPT)
    messages: list[dict] = [
        {"role": "system", "content": system},
        {"role": "user", "content": first},
    ]
    trace: dict[str, Any] = {"case_id": case_id, "provider": "openai-compatible", "model": model,
                             "effort": effort, "mode": mode, "started": time.strftime("%Y-%m-%dT%H:%M:%S"),
                             "turns": [pre_turn] if pre_turn else [], "usage": []}
    retries_left = 1
    final: dict | None = None
    error: str | None = None
    for turn in range(MAX_TURNS + 2):
        resp = create_with_backoff(
            client, model=model, max_tokens=6000, messages=messages, tools=tools, tool_choice="auto",
            **provider_extras(client, effort))
        rec = usage_rec(model, resp.usage, "planner")
        usage.add_rec(rec)
        trace["usage"].append(rec)
        msg = resp.choices[0].message
        finish = resp.choices[0].finish_reason
        calls = msg.tool_calls or []
        trace["turns"].append({"turn": turn, "stop_reason": finish, "assistant": {
            "content": msg.content,
            "tool_calls": [{"id": c.id, "name": c.function.name, "arguments": c.function.arguments} for c in calls]}})
        amsg: dict[str, Any] = {"role": "assistant", "content": msg.content or ""}
        if calls:
            # Echo calls verbatim: some providers attach required extra fields
            # (Gemini's extra_content.google.thought_signature) that must round-trip.
            amsg["tool_calls"] = [c.model_dump(exclude_none=True) for c in calls]
        messages.append(amsg)
        if not calls:
            messages.append({"role": "user", "content": "Call submit_plan with the complete plan now."})
            trace["turns"][-1]["nudge"] = True
            continue
        for c in calls:
            try:
                args = json.loads(c.function.arguments or "{}")
            except json.JSONDecodeError as e:
                messages.append({"role": "tool", "tool_call_id": c.id, "content": f"Invalid JSON arguments: {e}"})
                continue
            if c.function.name == "submit_plan":
                try:
                    plan = SubmittedPlan.model_validate(args)
                    validate_ids(tb, plan)
                    chk = tb.check_constraints([a.model_dump() for a in plan.allocations])
                    if not chk["ok"]:
                        raise ValueError("constraint violations: " + "; ".join(chk["violations"]))
                    final = finalize(tb, plan)
                    final["comparisons"] = [_clean_comparison(x) for x in final["comparisons"]]
                    messages.append({"role": "tool", "tool_call_id": c.id, "content": "accepted"})
                except (ValidationError, ValueError) as e:
                    m = str(e)[:3000]
                    trace["turns"][-1].setdefault("submit_errors", []).append(m)
                    if retries_left > 0:
                        retries_left -= 1
                        messages.append({"role": "tool", "tool_call_id": c.id,
                                         "content": f"Plan rejected, fix and call submit_plan again: {m}"})
                    else:
                        error = f"submit_plan failed after retry: {m}"
                        messages.append({"role": "tool", "tool_call_id": c.id, "content": m})
                continue
            try:
                out = dispatch(tb, c.function.name, args)
                messages.append({"role": "tool", "tool_call_id": c.id, "content": compact(out)})
                trace["turns"][-1].setdefault("tool_results", []).append(
                    {"tool": c.function.name, "input": args, "output": out})
            except Exception as e:
                messages.append({"role": "tool", "tool_call_id": c.id, "content": f"{type(e).__name__}: {e}"})
                trace["turns"][-1].setdefault("tool_errors", []).append(f"{c.function.name}: {e}")
        if final is not None or error is not None:
            break
        if turn == MAX_TURNS - 1:
            messages.append({"role": "user", "content": "Turn limit reached. Call submit_plan now."})
    if final is None:
        error = error or "no valid plan submitted"
        plan = SubmittedPlan(allocations=[], evidence_refs=[{"source_id": case_id, "detail": "request row"}],
                             rationale=f"No plan could be validated ({error}); the full budget is left unallocated.")
        final = finalize(tb, plan)
    trace["tool_calls"] = tb.calls
    trace["error"] = error
    trace["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    trace["cost_usd"] = round(sum(r.get("cost_usd", 0.0) for r in trace["usage"]), 6)
    return {"row": final, "trace": trace}
