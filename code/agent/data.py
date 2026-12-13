"""Deterministic data layer: loads the kickoff SQLite files and CSVs once, then
answers every question with the `as_of` cutoff applied.

Nothing here knows the expected answers. It only does joins, date filtering,
pending/null handling and metric arithmetic, so the LLM never has to do math
on raw rows.
"""
from __future__ import annotations

import csv
import sqlite3
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "dataset"

LOW_SAMPLE_DENOMINATOR = 20  # flag secondary rates built on fewer reviewed units
LOW_SAMPLE_OUTCOMES = 10     # flag primary metrics built on few outcomes


def _rows(db: str, table: str) -> list[dict[str, Any]]:
    con = sqlite3.connect(DATASET / f"{db}.sqlite")
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(f'select * from "{table}"')]
    finally:
        con.close()


def r2(x: float | None) -> float | None:
    return None if x is None else round(float(x), 2)


def meets(value: float | None, op: str, limit: float) -> bool | None:
    if value is None:
        return None
    if op == "<=":
        return value <= limit + 1e-9
    if op == ">=":
        return value >= limit - 1e-9
    if op == "<":
        return value < limit
    if op == ">":
        return value > limit
    raise ValueError(f"unknown operator {op}")


class DataStore:
    def __init__(self, dataset: Path = DATASET):
        self.dataset = dataset
        self.scopes = {r["scope_id"]: r for r in _rows("case_scopes", "case_scopes")}
        self.ads = {r["ad_id"]: r for r in _rows("ads", "ads")}
        self.deliveries = {r["delivery_id"]: r for r in _rows("delivery_report", "delivery_report")}
        self.outcomes = defaultdict(list)
        for r in _rows("outcome_reports", "outcome_reports"):
            self.outcomes[r["delivery_id"]].append(r)
        self.secondary = defaultdict(list)
        for r in _rows("secondary_reports", "secondary_reports"):
            self.secondary[r["delivery_id"]].append(r)
        self.segments = defaultdict(list)
        for r in _rows("video_segment_metrics", "video_segment_metrics"):
            self.segments[r["delivery_id"]].append(r)
        self.ab = _rows("ab_tests", "ab_tests")
        self.limits = defaultdict(list)
        for r in _rows("ad_limits", "ad_limits"):
            self.limits[(r["scope_id"], r["ad_id"])].append(r)

        self.scopes_by_case = defaultdict(list)
        for s in self.scopes.values():
            if s["case_id"]:
                self.scopes_by_case[s["case_id"]].append(s)
        self.deliveries_by_scope = defaultdict(list)
        for d in self.deliveries.values():
            self.deliveries_by_scope[d["scope_id"]].append(d)
        self.requests: dict[str, dict] = {}
        for name in ("marketing_requests.csv", "sample_marketing_requests.csv"):
            p = dataset / name
            if p.exists():
                with p.open(encoding="utf-8", newline="") as f:
                    for r in csv.DictReader(f):
                        self.requests[r["case_id"]] = r
        self._brief_files = {p.stem: p for p in (dataset / "campaign_briefs").glob("*.md")}

    def known_ids(self) -> set[str]:
        if not hasattr(self, "_known"):
            ids = set(self.scopes) | set(self.ads) | set(self.deliveries) | set(self.requests)
            ids |= {r["campaign_id"] for r in self.requests.values()}
            for group, key in ((self.outcomes, "report_id"), (self.secondary, "report_id"),
                               (self.segments, "segment_report_id")):
                for reps in group.values():
                    ids |= {r[key] for r in reps}
            for reps in self.limits.values():
                ids |= {r["limit_id"] for r in reps}
            ids |= {r["comparison_id"] for r in self.ab}
            self._known = ids
        return self._known

    # ---------- request / brief ----------
    def request(self, case_id: str) -> dict:
        r = dict(self.requests[case_id])
        for k in ("budget_usd", "outcome_value_usd", "incentive_cost_usd", "secondary_limit_pct"):
            r[k] = float(r[k]) if r.get(k) not in (None, "") else None
        return r

    def brief_text(self, campaign_id: str) -> str:
        for p in self._brief_files.values():
            txt = p.read_text(encoding="utf-8")
            if f"`{campaign_id}`" in txt:
                return txt
        return ""

    # ---------- as_of helpers ----------
    @staticmethod
    def _latest_visible(reports: list[dict], as_of: str) -> dict | None:
        vis = [r for r in reports if r["reported_on"] <= as_of]
        return max(vis, key=lambda r: r["reported_on"]) if vis else None

    def outcome_status(self, delivery_id: str, event: str, as_of: str) -> dict:
        reps = [r for r in self.outcomes.get(delivery_id, []) if r["event"] == event]
        latest = self._latest_visible(reps, as_of)
        hidden = [r["report_id"] for r in reps if r["reported_on"] > as_of]
        if latest is None:
            return {"status": "unavailable", "count": None, "report_id": None,
                    "note": "no report visible by as_of", "hidden_after_cutoff": hidden}
        if latest["count"] is None:
            return {"status": "pending", "count": None, "report_id": latest["report_id"],
                    "settles_on": latest["settles_on"], "hidden_after_cutoff": hidden,
                    "measurement_definition": latest["measurement_definition"]}
        return {"status": "confirmed", "count": latest["count"], "report_id": latest["report_id"],
                "reported_on": latest["reported_on"], "hidden_after_cutoff": hidden,
                "measurement_definition": latest["measurement_definition"]}

    def secondary_status(self, delivery_id: str, metric: str, as_of: str) -> dict:
        reps = [r for r in self.secondary.get(delivery_id, []) if r["metric"] == metric]
        latest = self._latest_visible(reps, as_of)
        hidden = [r["report_id"] for r in reps if r["reported_on"] > as_of]
        if latest is None:
            return {"status": "unavailable", "numerator": None, "denominator": None,
                    "report_id": None, "note": "no report visible by as_of", "hidden_after_cutoff": hidden}
        base = {"report_id": latest["report_id"], "denominator": latest["denominator"],
                "window_days": latest["window_days"], "reported_on": latest["reported_on"],
                "hidden_after_cutoff": hidden}
        if latest["numerator"] is None:
            return {**base, "status": "pending", "numerator": None, "settles_on": latest["settles_on"]}
        if not latest["denominator"]:
            return {**base, "status": "unavailable", "numerator": latest["numerator"],
                    "note": "zero denominator"}
        return {**base, "status": "confirmed", "numerator": latest["numerator"]}

    def applicable_limit(self, scope_id: str, ad_id: str, as_of: str) -> dict | None:
        """Latest ad limit reported by as_of. Limits effective after as_of are returned
        separately by `limits_view` as information, not applied."""
        reps = [r for r in self.limits.get((scope_id, ad_id), [])
                if r["reported_on"] <= as_of and r["effective_on"] <= as_of]
        return max(reps, key=lambda r: (r["effective_on"], r["reported_on"])) if reps else None

    def limits_view(self, scope_id: str, ad_id: str, as_of: str) -> list[dict]:
        out = []
        for r in self.limits.get((scope_id, ad_id), []):
            if r["reported_on"] > as_of:
                continue
            out.append({**r, "in_effect_at_as_of": r["effective_on"] <= as_of})
        return sorted(out, key=lambda r: r["effective_on"])

    # ---------- per-case views ----------
    def case_deliveries(self, case_id: str, as_of: str) -> list[dict]:
        out = []
        for s in self.scopes_by_case.get(case_id, []):
            for d in self.deliveries_by_scope.get(s["scope_id"], []):
                if d["delivery_date"] <= as_of:
                    out.append(d)
        return out

    def primary_value(self, objective: str, spend: float, outcomes: int | None,
                      value_per_outcome: float | None, incentive: float | None) -> tuple[float | None, str]:
        if outcomes is None:
            return None, "USD" if objective != "max_confirmed_outcomes" else "count"
        if objective == "cost_per_outcome":
            return (r2(spend / outcomes) if outcomes else None), "USD"
        if objective == "max_confirmed_outcomes":
            return outcomes, "count"
        if objective == "net_value":
            if value_per_outcome is None:
                return None, "USD"
            unit_net = value_per_outcome - (incentive or 0.0)
            return r2(outcomes * unit_net - spend), "USD"
        raise ValueError(objective)

    def pair_metrics(self, req: dict, scope_id: str, ad_id: str, delivery_ids: list[str],
                     value_per_outcome: float | None = None) -> dict:
        """Pool every visible delivery of one ad in one scope."""
        as_of = req["as_of"]
        spend = 0.0
        outcomes = 0
        num = den = 0
        p_status = s_status = "confirmed"
        refs: list[str] = []
        flags: list[str] = []
        pend_settle: list[str] = []
        for did in delivery_ids:
            d = self.deliveries[did]
            spend += d["spend_usd"]
            o = self.outcome_status(did, req["success_event"], as_of)
            if o["report_id"]:
                refs.append(o["report_id"])
            if o["status"] == "confirmed":
                outcomes += o["count"]
            else:
                p_status = "pending" if o["status"] == "pending" and p_status != "unavailable" else o["status"]
            s = self.secondary_status(did, req["secondary_metric"], as_of)
            if s["report_id"]:
                refs.append(s["report_id"])
            if s["status"] == "confirmed":
                num += s["numerator"]
                den += s["denominator"]
            else:
                if s["status"] == "pending":
                    pend_settle.append(s.get("settles_on") or "")
                s_status = "pending" if s["status"] == "pending" and s_status != "unavailable" else s["status"]
        if len(delivery_ids) > 1:
            flags.append(f"pooled {len(delivery_ids)} deliveries")
        vpo = value_per_outcome if value_per_outcome is not None else req.get("outcome_value_usd")
        pv, unit = self.primary_value(req["objective"], spend,
                                      outcomes if p_status == "confirmed" else None,
                                      vpo, req.get("incentive_cost_usd"))
        if p_status == "confirmed" and pv is None and req["objective"] != "max_confirmed_outcomes":
            p_status_out = "unavailable"
            flags.append("primary undefined (zero outcomes or missing unit value)")
        else:
            p_status_out = p_status
        sv = r2(100.0 * num / den) if (s_status == "confirmed" and den) else None
        if s_status == "confirmed" and not den:
            s_status = "unavailable"
        limit = req["secondary_limit_pct"]
        op = req["secondary_operator"]
        if s_status == "confirmed" and den < LOW_SAMPLE_DENOMINATOR:
            flags.append(f"low sample: secondary denominator {den} < {LOW_SAMPLE_DENOMINATOR}")
        if p_status == "confirmed" and outcomes < LOW_SAMPLE_OUTCOMES:
            flags.append(f"low sample: {outcomes} outcomes < {LOW_SAMPLE_OUTCOMES}")
        row = {
            "ad_variant_id": ad_id,
            "scope": {"scope_id": scope_id},
            "spend_usd": r2(spend),
            "qualifying_outcomes": outcomes if p_status == "confirmed" else None,
            "primary": {"name": req["objective"], "value": pv, "unit": unit, "status": p_status_out},
            "secondary": {"name": req["secondary_metric"], "value": sv, "unit": "percent",
                          "status": s_status, "operator": op, "limit": limit,
                          "meets_limit": meets(sv, op, limit) if s_status == "confirmed" else None,
                          "numerator": num if s_status == "confirmed" else None,
                          "denominator": den if s_status == "confirmed" else None},
        }
        extra = {"delivery_ids": delivery_ids, "source_ids": refs, "flags": flags}
        if pend_settle:
            extra["secondary_settles_on"] = sorted(x for x in pend_settle if x)
        if req["objective"] == "cost_per_outcome" and p_status == "confirmed" and spend:
            extra["outcomes_per_100_usd"] = r2(100 * outcomes / spend)
        if req["objective"] == "net_value" and pv is not None and spend:
            extra["net_per_usd_spend"] = r2(pv / spend)
        if req["objective"] == "max_confirmed_outcomes" and spend and p_status == "confirmed":
            extra["outcomes_per_usd"] = round(outcomes / spend, 4)
            extra["cost_per_outcome_usd"] = r2(spend / outcomes) if outcomes else None
        return {"metric": row, **extra}
