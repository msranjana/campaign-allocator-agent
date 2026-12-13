"""Agent tools. Every tool is deterministic except inspect_creative (vision).

Tools return plain JSON-serialisable dicts. The LLM decides; these functions
retrieve, filter by as_of, compute, and validate.
"""
from __future__ import annotations

import json
from collections import defaultdict
from typing import Any, Callable

from .data import DataStore, meets, r2

RANK_KEYS = {
    # objective -> (extra field or metric path, descending?)
    "cost_per_outcome": ("cpo", False),
    "max_confirmed_outcomes": ("outcomes_per_usd", True),
    "net_value": ("net_per_usd_spend", True),
}


class Toolbox:
    def __init__(self, store: DataStore, case_id: str, vision: Callable[..., dict] | None = None):
        self.s = store
        self.case_id = case_id
        self.req = store.request(case_id)
        self.vision = vision
        self.calls: list[dict] = []  # evidence log for the evaluator
        self.value_overrides: dict[str, float] = {}

    # ------------------------------------------------------------------ get_brief
    def get_brief(self) -> dict:
        req = self.req
        scopes = []
        for sc in sorted(self.s.scopes_by_case.get(self.case_id, []), key=lambda x: x["scope_id"]):
            scopes.append({k: sc[k] for k in ("scope_id", "country", "region", "audience", "platform",
                                              "channel", "device", "os", "language", "age_band",
                                              "eligible", "max_spend_usd")})
        ads_campaign, ads_peer = [], []
        for ad in self.s.ads.values():
            if ad["campaign_id"] != req["campaign_id"]:
                continue
            item = {k: ad[k] for k in ("ad_id", "brand", "ad_copy", "cta", "media_path")}
            (ads_campaign if ad["ad_source"] == "campaign" else ads_peer).append(item)
        return {
            "request": req,
            "brief_markdown": self.s.brief_text(req["campaign_id"]),
            "case_scopes": scopes,
            "campaign_ads": sorted(ads_campaign, key=lambda a: a["ad_id"]),
            "peer_ads": sorted(ads_peer, key=lambda a: a["ad_id"]),
            "note": "Only scopes with eligible=1 can be funded; max_spend_usd is the scope cap. "
                    "Evidence after as_of is invisible.",
        }

    # ------------------------------------------------------------ query_performance
    def query_performance(self, scope_id: str | None = None, ad_id: str | None = None,
                          include_peers: bool = False) -> dict:
        as_of = self.req["as_of"]
        rows = []
        dels = self.s.case_deliveries(self.case_id, as_of)
        if include_peers:
            peer_ads = {a for a, ad in self.s.ads.items()
                        if ad["campaign_id"] == self.req["campaign_id"] and ad["ad_source"] == "peer"}
            dels += [d for d in self.s.deliveries.values()
                     if d["ad_id"] in peer_ads and d["delivery_date"] <= as_of]
        hidden_deliveries = [d["delivery_id"] for sc in self.s.scopes_by_case.get(self.case_id, [])
                             for d in self.s.deliveries_by_scope.get(sc["scope_id"], [])
                             if d["delivery_date"] > as_of]
        for d in sorted(dels, key=lambda x: x["delivery_id"]):
            if scope_id and d["scope_id"] != scope_id:
                continue
            if ad_id and d["ad_id"] != ad_id:
                continue
            outs = [o for o in self.s.outcomes.get(d["delivery_id"], []) if o["reported_on"] <= as_of]
            secs = [o for o in self.s.secondary.get(d["delivery_id"], []) if o["reported_on"] <= as_of]
            sc = self.s.scopes[d["scope_id"]]
            rows.append({
                **d,
                "ctr_pct": r2(100 * d["clicks"] / d["impressions"]) if d["impressions"] else None,
                "scope_summary": f'{sc["region"]} | {sc["audience"]} | {sc["platform"]}/{sc["os"]} | lang={sc["language"]} | eligible={sc["eligible"]}',
                "is_peer": self.s.ads[d["ad_id"]]["ad_source"] == "peer",
                "success_event_result": self.s.outcome_status(d["delivery_id"], self.req["success_event"], as_of),
                "secondary_result": self.s.secondary_status(d["delivery_id"], self.req["secondary_metric"], as_of),
                "all_visible_outcome_reports": outs,
                "all_visible_secondary_reports": secs,
            })
        return {"as_of": as_of, "deliveries": rows,
                "deliveries_after_as_of_ignored": hidden_deliveries}

    # -------------------------------------------------------------- compare_variants
    def _pairs(self) -> dict[tuple[str, str], list[str]]:
        pairs: dict[tuple[str, str], list[str]] = defaultdict(list)
        for d in self.s.case_deliveries(self.case_id, self.req["as_of"]):
            if self.s.ads.get(d["ad_id"], {}).get("ad_source") != "campaign":
                continue
            pairs[(d["scope_id"], d["ad_id"])].append(d["delivery_id"])
        return pairs

    def candidate_table(self) -> list[dict]:
        req = self.req
        out = []
        for (scope_id, ad_id), dids in sorted(self._pairs().items()):
            sc = self.s.scopes[scope_id]
            pm = self.s.pair_metrics(req, scope_id, ad_id, sorted(dids), self.value_overrides.get(ad_id))
            m = pm["metric"]
            lim = self.s.applicable_limit(scope_id, ad_id, req["as_of"])
            ad_cap = None
            if lim is not None:
                if lim["max_spend_usd"] is not None:
                    ad_cap = lim["max_spend_usd"]
                elif lim["remaining_capacity"] is not None and m["qualifying_outcomes"]:
                    ad_cap = r2(lim["remaining_capacity"] * m["spend_usd"] / m["qualifying_outcomes"])
                    pm["flags"].append("ad cap derived from remaining_capacity x observed cost per outcome")
            reasons = []
            if not sc["eligible"]:
                reasons.append("scope not eligible")
            if m["primary"]["status"] != "confirmed" or m["primary"]["value"] is None:
                reasons.append(f"primary {m['primary']['status']}")
            if m["secondary"]["status"] != "confirmed":
                reasons.append(f"secondary {m['secondary']['status']}")
            elif m["secondary"]["meets_limit"] is False:
                reasons.append("secondary misses limit")
            if ad_cap is not None and ad_cap <= 0:
                reasons.append(f"ad limit is $0 ({lim['reason']})")
            if req["objective"] == "net_value" and m["primary"]["value"] is not None and m["primary"]["value"] <= 0:
                reasons.append("non-positive net value")
            cpo = r2(m["spend_usd"] / m["qualifying_outcomes"]) if m["qualifying_outcomes"] else None
            out.append({
                **pm,
                "scope_eligible": bool(sc["eligible"]),
                "scope_cap_usd": sc["max_spend_usd"],
                "ad_limit_usd": ad_cap,
                "ad_limit_id": lim["limit_id"] if lim else None,
                "ad_limits_seen": self.s.limits_view(scope_id, ad_id, req["as_of"]),
                "cpo": cpo,
                "fundable": not reasons,
                "not_fundable_because": reasons,
            })
        return out

    def _rank_value(self, row: dict) -> float:
        key, desc = RANK_KEYS[self.req["objective"]]
        v = row["cpo"] if key == "cpo" else row.get(key)
        if v is None:
            return float("inf")
        return -v if desc else v

    def suggested_fill(self, table: list[dict]) -> dict:
        budget = self.req["budget_usd"] or 0.0
        remaining = budget
        scope_left: dict[str, float] = {}
        steps = []
        fundable = sorted([r for r in table if r["fundable"]], key=self._rank_value)
        for r in fundable:
            sid = r["metric"]["scope"]["scope_id"]
            ad = r["metric"]["ad_variant_id"]
            scope_left.setdefault(sid, r["scope_cap_usd"] if r["scope_cap_usd"] is not None else float("inf"))
            cap = min(scope_left[sid], r["ad_limit_usd"] if r["ad_limit_usd"] is not None else float("inf"), remaining)
            amt = round(max(cap, 0.0), 2)
            if amt <= 0:
                continue
            steps.append({"ad_variant_id": ad, "scope": {"scope_id": sid}, "allocation_usd": amt,
                          "why": f"rank by {self.req['objective']}; bound by "
                                 + ("ad limit" if r["ad_limit_usd"] is not None and amt == r["ad_limit_usd"]
                                    else "scope cap" if amt == scope_left[sid] else "budget")})
            scope_left[sid] -= amt
            remaining -= amt
            if remaining <= 0:
                break
        return {"allocations": steps, "unallocated_budget_usd": r2(remaining),
                "method": "Greedy baseline: fundable pairs only (eligible scope, confirmed primary, "
                          "secondary confirmed and meeting limit, ad limit > 0), best objective first, "
                          "each bounded by ad limit, remaining scope cap and remaining budget. "
                          "Adjust if the request text closes a market, changes unit values, or otherwise "
                          "changes the rules."}

    def ab_tests(self) -> list[dict]:
        as_of = self.req["as_of"]
        case_dids = {d["delivery_id"] for sc in self.s.scopes_by_case.get(self.case_id, [])
                     for d in self.s.deliveries_by_scope.get(sc["scope_id"], [])}
        comps: dict[str, list[dict]] = defaultdict(list)
        for r in self.s.ab:
            comps[r["comparison_id"]].append(r)
        out = []
        for cid, rows in sorted(comps.items()):
            if not any(r["delivery_id"] in case_dids for r in rows):
                continue
            visible = all(r["reported_on"] <= as_of for r in rows)
            arms: dict[str, list[dict]] = defaultdict(list)
            for r in rows:
                arms[r["arm_id"]].append(r)
            arm_out = []
            for arm_id, ar in sorted(arms.items()):
                dids = sorted(r["delivery_id"] for r in ar)
                d0 = self.s.deliveries[dids[0]]
                pm = self.s.pair_metrics(self.req, d0["scope_id"], d0["ad_id"], dids,
                                         self.value_overrides.get(d0["ad_id"])) if visible else None
                arm_out.append({"arm_id": arm_id, "delivery_ids": dids, "ad_id": d0["ad_id"],
                                "scope_id": d0["scope_id"],
                                "assignment_method": ar[0]["assignment_method"],
                                "changed_element": ar[0]["changed_element"],
                                "held_fixed": ar[0]["held_fixed"],
                                "result": pm["metric"] if pm else None,
                                "source_ids": pm["source_ids"] if pm else []})
            out.append({"comparison_id": cid, "reported_on": max(r["reported_on"] for r in rows),
                        "visible_at_as_of": visible, "arms": arm_out,
                        "note": None if visible else "comparison completes after as_of: do not use its result"})
        return out

    def video_segments(self) -> list[dict]:
        as_of = self.req["as_of"]
        out = []
        for d in self.s.case_deliveries(self.case_id, as_of):
            segs = [g for g in self.s.segments.get(d["delivery_id"], []) if g["reported_on"] <= as_of]
            for g in sorted(segs, key=lambda g: g["segment_start_ms"]):
                out.append({**g, "ad_id": d["ad_id"], "scope_id": d["scope_id"],
                            "window": f'{g["segment_start_ms"]/1000:.3f}s-{g["segment_end_ms"]/1000:.3f}s',
                            "retention_pct": r2(100 * g["playbacks_at_end"] / g["playbacks_at_start"]) if g["playbacks_at_start"] else None,
                            "cta_clicks_per_100_playbacks_at_start": r2(100 * g["cta_clicks"] / g["playbacks_at_start"]) if g["playbacks_at_start"] and g["cta_clicks"] is not None else None})
        return out

    def compare_variants(self, value_per_outcome_by_ad: dict[str, float] | None = None) -> dict:
        if value_per_outcome_by_ad:
            self.value_overrides.update({k: float(v) for k, v in value_per_outcome_by_ad.items()})
        table = self.candidate_table()
        return {
            "objective": self.req["objective"],
            "secondary_rule": f'{self.req["secondary_metric"]} {self.req["secondary_operator"]} {self.req["secondary_limit_pct"]}%',
            "budget_usd": self.req["budget_usd"],
            "value_per_outcome_used": self.value_overrides or self.req.get("outcome_value_usd"),
            "candidates": table,
            "suggested_fill": self.suggested_fill(table),
            "ab_tests": self.ab_tests(),
            "video_segments": self.video_segments(),
        }

    # ------------------------------------------------------------- inspect_creative
    def inspect_creative(self, ad_id: str, question: str | None = None) -> dict:
        ad = self.s.ads.get(ad_id)
        if not ad:
            return {"error": f"unknown ad_id {ad_id}"}
        base = {k: ad[k] for k in ("ad_id", "brand", "ad_source", "ad_copy", "cta", "media_path")}
        if self.vision is None or not ad["media_path"]:
            return {**base, "vision": None}
        return {**base, "vision": self.vision(ad["media_path"], ad.get("ad_copy") or "")}

    # ------------------------------------------------------------ check_constraints
    def check_constraints(self, allocations: list[dict]) -> dict:
        req = self.req
        table = {(r["metric"]["scope"]["scope_id"], r["metric"]["ad_variant_id"]): r for r in self.candidate_table()}
        violations, warnings = [], []
        scope_tot: dict[str, float] = defaultdict(float)
        pair_tot: dict[tuple[str, str], float] = defaultdict(float)
        total = 0.0
        for a in allocations:
            sid = (a.get("scope") or {}).get("scope_id") or a.get("scope_id")
            ad = a.get("ad_variant_id")
            amt = float(a.get("allocation_usd") or 0)
            total += amt
            sc = self.s.scopes.get(sid)
            if amt < 0:
                violations.append(f"{ad}@{sid}: negative amount")
            if sc is None or sc["case_id"] != self.case_id:
                violations.append(f"{ad}@{sid}: scope is not one of this case's scopes")
                continue
            if not sc["eligible"]:
                violations.append(f"{ad}@{sid}: scope is not eligible")
            adrow = self.s.ads.get(ad)
            if adrow is None or adrow["campaign_id"] != req["campaign_id"] or adrow["ad_source"] != "campaign":
                violations.append(f"{ad}@{sid}: not a campaign ad of {req['campaign_id']}")
            scope_tot[sid] += amt
            pair_tot[(sid, ad)] += amt
            row = table.get((sid, ad))
            if row is None:
                warnings.append(f"{ad}@{sid}: no delivery evidence for this ad in this scope by as_of")
            else:
                sec = row["metric"]["secondary"]
                if sec["status"] != "confirmed":
                    violations.append(f"{ad}@{sid}: secondary metric is {sec['status']} at as_of (unsupported spend)")
                elif sec["meets_limit"] is False:
                    violations.append(f"{ad}@{sid}: secondary {sec['value']}% fails {sec['operator']} {sec['limit']}%")
                if row["metric"]["primary"]["status"] != "confirmed":
                    violations.append(f"{ad}@{sid}: primary metric is {row['metric']['primary']['status']}")
        for sid, t in scope_tot.items():
            cap = self.s.scopes[sid]["max_spend_usd"] if sid in self.s.scopes else None
            if cap is not None and t > cap + 1e-6:
                violations.append(f"{sid}: total {t} exceeds scope cap {cap}")
        for (sid, ad), t in pair_tot.items():
            row = table.get((sid, ad))
            lim = row["ad_limit_usd"] if row else None
            if lim is not None and t > lim + 1e-6:
                violations.append(f"{ad}@{sid}: {t} exceeds ad limit {lim}")
        budget = req["budget_usd"] or 0.0
        if total > budget + 1e-6:
            violations.append(f"total {r2(total)} exceeds budget {budget}")
        return {"ok": not violations, "violations": violations, "warnings": warnings,
                "total_allocated_usd": r2(total), "unallocated_budget_usd": r2(budget - total)}


TOOL_SPECS: list[dict[str, Any]] = [
    {"name": "get_brief",
     "description": "Get the request row (budget, objective, success_event, secondary limit, as_of, deadline), "
                    "the campaign brief, this case's scopes (eligibility and scope caps) and the campaign and peer ads "
                    "with their copy and CTA. Call this first.",
     "input_schema": {"type": "object", "properties": {}, "additionalProperties": False}},
    {"name": "query_performance",
     "description": "Raw delivery-level evidence visible at as_of: impressions, clicks, spend, every visible funnel/outcome "
                    "report (with measurement definitions) and secondary report, plus the success_event and secondary "
                    "status per delivery. Optional filters. Set include_peers to see peer-brand deliveries.",
     "input_schema": {"type": "object", "properties": {
         "scope_id": {"type": "string"}, "ad_id": {"type": "string"},
         "include_peers": {"type": "boolean"}}, "additionalProperties": False}},
    {"name": "compare_variants",
     "description": "Deterministic comparison for this case: one row per (ad, scope) pooling visible deliveries, with "
                    "primary metric for the client's objective, secondary rate vs limit, statuses (confirmed/pending/"
                    "unavailable), low-sample and pooling flags, scope cap and ad limit, fundable flag with reasons, a "
                    "greedy suggested_fill baseline, completed A/B tests with per-arm results, and video segment "
                    "engagement. If the request states per-ad unit values (net_value), pass them in "
                    "value_per_outcome_by_ad.",
     "input_schema": {"type": "object", "properties": {
         "value_per_outcome_by_ad": {"type": "object", "additionalProperties": {"type": "number"},
                                     "description": "e.g. {\"ad_09\": 22, \"ad_11\": 25}"}},
         "additionalProperties": False}},
    {"name": "inspect_creative",
     "description": "Look at an ad's actual creative: copy, CTA and a vision description of the image or video frames "
                    "with timestamps. Use only when a creative detail could change what you fund or test.",
     "input_schema": {"type": "object", "properties": {"ad_id": {"type": "string"}},
                      "required": ["ad_id"], "additionalProperties": False}},
    {"name": "check_constraints",
     "description": "Validate a draft allocation list against eligibility, scope caps, ad limits, budget and the "
                    "secondary limit. Returns violations and the unallocated budget.",
     "input_schema": {"type": "object", "properties": {"allocations": {"type": "array", "items": {
         "type": "object", "properties": {
             "ad_variant_id": {"type": "string"},
             "scope": {"type": "object", "properties": {"scope_id": {"type": "string"}}, "required": ["scope_id"]},
             "allocation_usd": {"type": "number"}},
         "required": ["ad_variant_id", "scope", "allocation_usd"]}}},
         "required": ["allocations"], "additionalProperties": False}},
]


def dispatch(tb: Toolbox, name: str, args: dict) -> dict:
    fn = {
        "get_brief": lambda a: tb.get_brief(),
        "query_performance": lambda a: tb.query_performance(a.get("scope_id"), a.get("ad_id"), bool(a.get("include_peers"))),
        "compare_variants": lambda a: tb.compare_variants(a.get("value_per_outcome_by_ad")),
        "inspect_creative": lambda a: tb.inspect_creative(a["ad_id"]),
        "check_constraints": lambda a: tb.check_constraints(a["allocations"]),
    }.get(name)
    if fn is None:
        return {"error": f"unknown tool {name}"}
    res = fn(args)
    tb.calls.append({"tool": name, "args": args})
    return res


def compact(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), default=str)
