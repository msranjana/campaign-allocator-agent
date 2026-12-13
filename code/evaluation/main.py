"""Evaluator for the campaign agent.

    py code/evaluation/main.py                    # full run: ./output.csv + code/runs/full traces
    py code/evaluation/main.py --samples          # samples: also scores against dataset/sample_output.csv

Checks every case on three axes, recomputing from the raw dataset (independent
of the agent's own tool outputs where possible):

  Evidence  - right tools called (brief + comparison), cited source ids exist,
              belong to this case/campaign, and were visible at as_of.
  Reasoning - decision metrics equal recomputed values; analyzed comparisons use
              recorded, visible tests; proposed tests have a decision rule and cost
              fields when the request prices a test; creative refs cite a source;
              numbers in rationale/findings are traceable to tool data.
  Decision  - eligibility, scope caps, ad limits, budget, secondary limit, no
              funding of pending/failing evidence, unallocated reconciles.

Writes evaluation/evaluation.md (one verdict per case) and evaluation/eval_results.json.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
CODE = HERE.parent
ROOT = CODE.parent
sys.path.insert(0, str(CODE))

from agent.data import DATASET, DataStore  # noqa: E402
from agent.schema import OUTPUT_COLUMNS  # noqa: E402
from agent.tools import Toolbox  # noqa: E402

PRICE_HINT = re.compile(r"\$\s?\d+[^.]*\b(per arm|each arm|for each arm|per-arm|fee|experiment|test)\b", re.I)
NUM = re.compile(r"(?<![\w-])\$?(\d+(?:,\d{3})*(?:\.\d+)?)%?")


def load_csv(p: Path) -> list[dict]:
    with p.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def source_index(s: DataStore) -> dict[str, tuple[str, str | None]]:
    """source_id -> (kind, visible-date or None)."""
    idx: dict[str, tuple[str, str | None]] = {}
    for d in s.deliveries.values():
        idx[d["delivery_id"]] = ("delivery", d["delivery_date"])
    for reps in s.outcomes.values():
        for r in reps:
            idx[r["report_id"]] = ("outcome", r["reported_on"])
    for reps in s.secondary.values():
        for r in reps:
            idx[r["report_id"]] = ("secondary", r["reported_on"])
    for reps in s.segments.values():
        for r in reps:
            idx[r["segment_report_id"]] = ("segment", r["reported_on"])
    for r in s.ab:
        prev = idx.get(r["comparison_id"], ("ab", ""))[1] or ""
        idx[r["comparison_id"]] = ("ab", max(prev, r["reported_on"]))
    for reps in s.limits.values():
        for r in reps:
            idx[r["limit_id"]] = ("limit", r["reported_on"])
    for sid in s.scopes:
        idx[sid] = ("scope", None)
    for aid in s.ads:
        idx[aid] = ("ad", None)
    for cid in s.requests:
        idx[cid] = ("case", None)
    for r in s.requests.values():
        idx[r["campaign_id"]] = ("campaign", None)
    return idx


def numbers(text: str) -> set[float]:
    out = set()
    for m in NUM.finditer(text or ""):
        try:
            out.add(round(float(m.group(1).replace(",", "")), 2))
        except ValueError:
            pass
    return out


def harvest_numbers(obj, acc: set[float]) -> None:
    if isinstance(obj, bool) or obj is None:
        return
    if isinstance(obj, (int, float)):
        acc.add(round(float(obj), 2))
    elif isinstance(obj, str):
        acc |= numbers(obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            harvest_numbers(v, acc)
    elif isinstance(obj, list):
        for v in obj:
            harvest_numbers(v, acc)


def supported(n: float, pool: set[float]) -> bool:
    if n in pool:
        return True
    # allow simple derived figures: sums/differences of two pooled numbers, percent of pooled ratios
    return any(abs(n - round(x, 2)) <= 0.011 for x in pool)


def evaluate_case(s: DataStore, idx: dict, row: dict, case: dict | None, expected: dict | None) -> dict:
    cid = row["case_id"]
    tb = Toolbox(s, cid)
    req = tb.req
    as_of = req["as_of"]
    issues: dict[str, list[str]] = {"schema": [], "evidence": [], "reasoning": [], "decision": []}
    notes: list[str] = []
    parsed = {}
    for col in OUTPUT_COLUMNS[1:]:
        if col.endswith("_json"):
            try:
                v = json.loads(row[col])
                if not isinstance(v, list) or not all(isinstance(x, dict) for x in v):
                    issues["schema"].append(f"{col} is not an array of objects")
                    v = []
            except json.JSONDecodeError as e:
                issues["schema"].append(f"{col} invalid JSON: {e}")
                v = []
            parsed[col] = v
    allocs = parsed["allocations_json"]
    for a in allocs:
        if not {"ad_variant_id", "scope", "allocation_usd"} <= set(a) or "scope_id" not in (a.get("scope") or {}):
            issues["schema"].append(f"allocation missing keys: {a}")
    for m in parsed["decision_metrics_json"]:
        if not {"ad_variant_id", "scope", "primary", "secondary"} <= set(m):
            issues["schema"].append("decision metric missing keys")
            break
    for c in parsed["comparisons_json"]:
        if not {"status", "comparison_id", "arms", "varied", "held_fixed"} <= set(c):
            issues["schema"].append("comparison missing keys")
    for e in parsed["evidence_refs_json"]:
        if not {"source_id", "detail"} <= set(e):
            issues["schema"].append("evidence ref missing keys")
    if not row.get("rationale", "").strip():
        issues["schema"].append("empty rationale")

    # ---------------- Evidence ----------------
    trace = (case or {}).get("trace") or {}
    tools_called = [t["tool"] for t in trace.get("tool_calls", [])]
    if case is None:
        notes.append("no agent trace found")
    else:
        for need in ("get_brief", "compare_variants"):
            if need not in tools_called:
                issues["evidence"].append(f"agent never called {need}")
        if trace.get("error"):
            issues["evidence"].append(f"agent error: {trace['error']}")
    case_scopes = {sc["scope_id"] for sc in s.scopes_by_case.get(cid, [])}
    case_dels = {d["delivery_id"] for sc in case_scopes for d in s.deliveries_by_scope.get(sc, [])}
    refs = parsed["evidence_refs_json"]
    bad_ids, late_ids, foreign = [], [], []
    for e in refs:
        sid = str(e.get("source_id", ""))
        if sid not in idx:
            bad_ids.append(sid)
            continue
        kind, date = idx[sid]
        if date and date > as_of:
            late_ids.append(sid)
        if kind == "scope" and s.scopes[sid]["case_id"] not in (cid, None):
            foreign.append(sid)
        if kind == "case" and sid != cid:
            foreign.append(sid)
        if kind == "ad" and s.ads[sid]["campaign_id"] != req["campaign_id"]:
            foreign.append(sid)
    if bad_ids:
        issues["evidence"].append(f"unknown source ids: {bad_ids[:5]}")
    if late_ids:
        issues["evidence"].append(f"cites records reported after as_of: {late_ids[:5]}")
    if foreign:
        issues["evidence"].append(f"cites another case's or campaign's records: {foreign[:5]}")
    cited = {str(e.get("source_id")) for e in refs}
    for a in allocs:
        sid = a["scope"]["scope_id"]
        dids = [d["delivery_id"] for d in s.deliveries_by_scope.get(sid, [])
                if d["ad_id"] == a["ad_variant_id"] and d["delivery_date"] <= as_of]
        rep_ids = {r["report_id"] for d in dids for r in s.outcomes.get(d, []) + s.secondary.get(d, [])
                   if r["reported_on"] <= as_of}
        if not (rep_ids | set(dids)) & cited:
            issues["evidence"].append(f"funded {a['ad_variant_id']}@{sid} without citing its reports")
    if not refs:
        issues["evidence"].append("no evidence refs")

    # ---------------- Reasoning ----------------
    table = {(r["metric"]["ad_variant_id"], r["metric"]["scope"]["scope_id"]): r
             for r in tb.candidate_table()}
    # value overrides from the trace (net_value with per-ad terms)
    for t in trace.get("tool_calls", []):
        if t["tool"] == "compare_variants" and t["args"].get("value_per_outcome_by_ad"):
            tb.value_overrides.update(t["args"]["value_per_outcome_by_ad"])
            table = {(r["metric"]["ad_variant_id"], r["metric"]["scope"]["scope_id"]): r
                     for r in tb.candidate_table()}
    metric_err = 0
    for m in parsed["decision_metrics_json"]:
        key = (m.get("ad_variant_id"), (m.get("scope") or {}).get("scope_id"))
        r = table.get(key)
        if r is None:
            metric_err += 1
            continue
        for side in ("primary", "secondary"):
            ev, gv = (m.get(side) or {}).get("value"), r["metric"][side]["value"]
            if (ev is None) != (gv is None) or (ev is not None and abs(float(ev) - float(gv)) > 0.011) \
                    or (m.get(side) or {}).get("status") != r["metric"][side]["status"]:
                metric_err += 1
    if metric_err:
        issues["reasoning"].append(f"{metric_err} decision metric values/statuses differ from recomputation")
    elig_pairs = {k for k, r in table.items() if r["scope_eligible"]}
    reported = {(m.get("ad_variant_id"), (m.get("scope") or {}).get("scope_id")) for m in parsed["decision_metrics_json"]}
    if elig_pairs - reported:
        issues["reasoning"].append(f"{len(elig_pairs - reported)} eligible ad/scope pairs missing from decision metrics")
    visible_tests = {t["comparison_id"]: t for t in tb.ab_tests()}
    for c in parsed["comparisons_json"]:
        if c.get("status") == "analyzed":
            t = visible_tests.get(c.get("comparison_id"))
            if t is None:
                issues["reasoning"].append(f"analyzed comparison {c.get('comparison_id')} is not a test for this case")
            elif not t["visible_at_as_of"]:
                issues["reasoning"].append(f"analyzed comparison {c.get('comparison_id')} completes after as_of")
            else:
                arm_ids = {a["arm_id"] for a in t["arms"]}
                if not set(c.get("arms", [])) <= arm_ids:
                    issues["reasoning"].append(f"{c.get('comparison_id')}: arms {c.get('arms')} not recorded arms {sorted(arm_ids)}")
            if not c.get("finding"):
                issues["reasoning"].append("analyzed comparison without finding")
        elif c.get("status") == "proposed":
            if c.get("comparison_id") is not None:
                issues["reasoning"].append("proposed comparison should have null comparison_id")
            if not c.get("decision_rule"):
                issues["reasoning"].append("proposed comparison without decision_rule")
            if PRICE_HINT.search(req["question"]) and "estimated_cost_usd" not in c:
                issues["reasoning"].append("request prices a test but proposal has no estimated_cost_usd")
            if "available_for_test_usd" in c:
                rollout = sum(float(a["allocation_usd"]) for a in allocs)
                if abs(float(c["available_for_test_usd"]) - ((req["budget_usd"] or 0) - rollout)) > 0.011:
                    notes.append("available_for_test_usd differs from budget minus rollout")
    relevant_tests = [t for t in visible_tests.values() if t["visible_at_as_of"]]
    if relevant_tests and not any(c.get("status") == "analyzed" for c in parsed["comparisons_json"]) \
            and re.search(r"\b(test|comparison|experiment|finished|completed)\b", req["question"], re.I):
        notes.append(f"visible completed test(s) {[t['comparison_id'] for t in relevant_tests]} not analyzed")
    if re.search(r"\b(propose|test|experiment)\b", req["question"], re.I) and not parsed["comparisons_json"]:
        notes.append("request mentions a test but no comparison was given")
    for cr in parsed["creative_recommendations_json"]:
        if cr.get("reference") and not (cr.get("source_id") or any(cr.get("ad_variant_id") == e.get("source_id") for e in refs)):
            issues["reasoning"].append("creative reference without a source id")
        if cr.get("source_id") and str(cr["source_id"]) not in idx:
            issues["reasoning"].append(f"creative source id {cr['source_id']} does not exist")
    # claim support: numbers in rationale + findings must trace to tool data / request
    pool: set[float] = set()
    for turn in trace.get("turns", []):
        for tr in turn.get("tool_results", []):
            harvest_numbers(tr.get("output"), pool)
    harvest_numbers(req, pool)
    harvest_numbers(allocs, pool)
    harvest_numbers(parsed["decision_metrics_json"], pool)
    pool |= {round(float(row["unallocated_budget_usd"] or 0), 2)}
    claim_text = row["rationale"] + " " + " ".join(str(c.get("finding", "")) for c in parsed["comparisons_json"])
    nums = [n for n in numbers(claim_text) if n not in (0, 1, 2, 100) and not (2000 <= n <= 2100)]
    unsupported = [n for n in nums if not supported(n, pool)]
    claim_ratio = 1.0 if not nums else round(1 - len(unsupported) / len(nums), 2)
    if case is not None and unsupported and claim_ratio < 0.6:
        issues["reasoning"].append(f"numbers not traceable to tool data: {unsupported[:6]}")
    elif unsupported:
        notes.append(f"derived/untraced numbers: {unsupported[:6]}")

    # ---------------- Decision ----------------
    chk = tb.check_constraints(allocs)
    issues["decision"] += chk["violations"]
    try:
        un = float(row["unallocated_budget_usd"])
        if abs(un - chk["unallocated_budget_usd"]) > 0.011:
            issues["decision"].append(f"unallocated {un} != budget - allocations {chk['unallocated_budget_usd']}")
    except ValueError:
        issues["schema"].append("unallocated_budget_usd is not a number")
    base = tb.suggested_fill(list(table.values()))
    base_set = sorted((a["ad_variant_id"], a["scope"]["scope_id"], round(a["allocation_usd"], 2)) for a in base["allocations"])
    got_set = sorted((a["ad_variant_id"], a["scope"]["scope_id"], round(float(a["allocation_usd"]), 2)) for a in allocs)
    deviates = base_set != got_set
    if deviates:
        notes.append("allocation deviates from the deterministic rule baseline (check rationale justifies it)")

    # ---------------- Accuracy vs expected ----------------
    acc = None
    if expected is not None:
        exp_alloc = json.loads(expected["allocations_json"])
        e_set = sorted((a["ad_variant_id"], a["scope"]["scope_id"], round(float(a["allocation_usd"]), 2)) for a in exp_alloc)
        e_pairs = {(a, s_) for a, s_, _ in e_set}
        g_pairs = {(a, s_) for a, s_, _ in got_set}
        tp = len(e_pairs & g_pairs)
        prec = tp / len(g_pairs) if g_pairs else (1.0 if not e_pairs else 0.0)
        rec = tp / len(e_pairs) if e_pairs else (1.0 if not g_pairs else 0.0)
        exp_cmp = sorted(c["status"] for c in json.loads(expected["comparisons_json"]))
        got_cmp = sorted(c.get("status") for c in parsed["comparisons_json"])
        exp_refs = {e["source_id"] for e in json.loads(expected["evidence_refs_json"])}
        acc = {
            "allocation_exact": e_set == got_set,
            "pair_f1": round(2 * prec * rec / (prec + rec), 3) if prec + rec else 0.0,
            "usd_abs_error": round(abs(sum(x[2] for x in e_set) - sum(x[2] for x in got_set)), 2),
            "unallocated_match": abs(float(expected["unallocated_budget_usd"]) - float(row["unallocated_budget_usd"] or 0)) < 0.011,
            "comparison_status_match": exp_cmp == got_cmp,
            "creative_presence_match": bool(json.loads(expected["creative_recommendations_json"])) == bool(parsed["creative_recommendations_json"]),
            "evidence_recall": round(len(exp_refs & cited) / len(exp_refs), 3) if exp_refs else 1.0,
        }

    hard = issues["schema"] + issues["decision"]
    soft = issues["evidence"] + issues["reasoning"]
    verdict = "FAIL" if hard else ("WARN" if soft else "PASS")
    if expected is not None and verdict == "PASS" and not acc["allocation_exact"]:
        verdict = "WARN"
    return {"case_id": cid, "verdict": verdict, "issues": issues, "notes": notes,
            "claim_support_ratio": claim_ratio, "tools_called": tools_called,
            "deviates_from_baseline": deviates, "accuracy": acc,
            "cost_usd": trace.get("cost_usd"), "turns": len(trace.get("turns", []))}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", action="store_true")
    ap.add_argument("--output-csv", default=None)
    ap.add_argument("--run-dir", default=None)
    ap.add_argument("--requests", default=None)
    ap.add_argument("--expected", default=None)
    ap.add_argument("--report", default=None)
    args = ap.parse_args()
    if args.samples:
        run_dir = Path(args.run_dir or CODE / "runs" / "samples")
        out_csv = Path(args.output_csv or run_dir / "output.csv")
        reqs = Path(args.requests or DATASET / "sample_marketing_requests.csv")
        expected_p = Path(args.expected or DATASET / "sample_output.csv")
        report = Path(args.report or run_dir / "evaluation.md")
    else:
        run_dir = Path(args.run_dir or CODE / "runs" / "full")
        out_csv = Path(args.output_csv or ROOT / "output.csv")
        reqs = Path(args.requests or DATASET / "marketing_requests.csv")
        expected_p = Path(args.expected) if args.expected else None
        report = Path(args.report or HERE / "evaluation.md")

    s = DataStore()
    idx = source_index(s)
    raw = out_csv.read_bytes()
    file_issues = []
    if b"\r\n" in raw:
        file_issues.append("CRLF line endings")
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError:
        file_issues.append("not UTF-8")
    with out_csv.open(encoding="utf-8", newline="") as f:
        header = next(csv.reader(f))
    if header != OUTPUT_COLUMNS:
        file_issues.append(f"header mismatch: {header}")
    rows = load_csv(out_csv)
    req_ids = [r["case_id"] for r in load_csv(reqs)]
    got_ids = [r["case_id"] for r in rows]
    missing = sorted(set(req_ids) - set(got_ids))
    extra = sorted(set(got_ids) - set(req_ids))
    dupes = [k for k, v in Counter(got_ids).items() if v > 1]
    if missing:
        file_issues.append(f"{len(missing)} request case_ids missing")
    if extra:
        file_issues.append(f"{len(extra)} unexpected case_ids")
    if dupes:
        file_issues.append(f"duplicate case_ids: {dupes[:5]}")
    expected = {r["case_id"]: r for r in load_csv(expected_p)} if expected_p else {}

    results = []
    for row in rows:
        cp = run_dir / "cases" / f"{row['case_id']}.json"
        case = json.loads(cp.read_text(encoding="utf-8")) if cp.exists() else None
        results.append(evaluate_case(s, idx, row, case, expected.get(row["case_id"])))

    verdicts = Counter(r["verdict"] for r in results)
    lines = ["# Evaluation report", "",
             f"- Output: `{out_csv.name}` ({len(rows)} rows; requests: {len(req_ids)})",
             f"- File-level checks: {'PASS' if not file_issues else 'FAIL - ' + '; '.join(file_issues)}",
             f"- Verdicts: PASS {verdicts['PASS']}, WARN {verdicts['WARN']}, FAIL {verdicts['FAIL']}",
             f"- Mean claim-support ratio (numbers in rationale/findings traceable to tool data): "
             f"{sum(r['claim_support_ratio'] for r in results) / max(len(results), 1):.3f}",
             f"- Allocations deviating from the deterministic rule baseline: {sum(r['deviates_from_baseline'] for r in results)}",
             ]
    if expected:
        accs = [r["accuracy"] for r in results if r["accuracy"]]
        n = len(accs)
        lines += [f"- Accuracy vs expected ({n} cases): allocation exact {sum(a['allocation_exact'] for a in accs)}/{n}, "
                  f"mean pair F1 {sum(a['pair_f1'] for a in accs)/n:.3f}, unallocated match {sum(a['unallocated_match'] for a in accs)}/{n}, "
                  f"comparison status match {sum(a['comparison_status_match'] for a in accs)}/{n}, "
                  f"creative presence match {sum(a['creative_presence_match'] for a in accs)}/{n}, "
                  f"mean evidence recall {sum(a['evidence_recall'] for a in accs)/n:.3f}"]
    issue_counts = Counter(f"{axis}: {re.sub(r'[_0-9]+', '#', i)[:70]}" for r in results for axis, lst in r["issues"].items() for i in lst)
    if issue_counts:
        lines += ["", "## Most common issues", ""] + [f"- {c} x {k}" for k, c in issue_counts.most_common(12)]
    lines += ["", "## Per-case verdicts", "",
              "Columns: verdict, evidence (tools called), reasoning, decision, notes. "
              "PASS = schema, evidence, reasoning and decision checks all clean; WARN = soft evidence/reasoning issue "
              "or (samples) allocation differs from the worked plan; FAIL = schema or hard constraint violation.", "",
              "| case_id | verdict | evidence | reasoning | decision | notes |", "|---|---|---|---|---|---|"]

    def cell(xs):
        return "; ".join(xs).replace("|", "/")[:300] or "ok"

    for r in results:
        ev = cell(r["issues"]["evidence"]) if r["issues"]["evidence"] else f"ok ({', '.join(dict.fromkeys(r['tools_called'])) or 'no trace'})"
        notes = list(r["notes"])
        if r["accuracy"]:
            a = r["accuracy"]
            notes.insert(0, f"exact={a['allocation_exact']} F1={a['pair_f1']} cmp={a['comparison_status_match']} ev_recall={a['evidence_recall']}")
        lines.append(f"| {r['case_id']} | {r['verdict']} | {ev} | {cell(r['issues']['reasoning'] + r['issues']['schema'])} | "
                     f"{cell(r['issues']['decision'])} | {cell(notes) if notes else ''} |")
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    (report.parent / "eval_results.json").write_text(json.dumps({"file_issues": file_issues, "cases": results}, indent=1),
                                                     encoding="utf-8", newline="\n")
    print("\n".join(lines[:12]))
    print(f"report -> {report}")
    return 1 if file_issues or verdicts["FAIL"] else 0


if __name__ == "__main__":
    sys.exit(main())
