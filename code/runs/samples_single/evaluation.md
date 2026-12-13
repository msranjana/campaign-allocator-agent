# Evaluation report

- Output: `output.csv` (8 rows; requests: 37)
- File-level checks: FAIL - 29 request case_ids missing
- Verdicts: PASS 7, WARN 1, FAIL 0
- Mean claim-support ratio (numbers in rationale/findings traceable to tool data): 0.938
- Allocations deviating from the deterministic rule baseline: 1
- Accuracy vs expected (8 cases): allocation exact 7/8, mean pair F1 0.875, unallocated match 8/8, comparison status match 7/8, creative presence match 8/8, mean evidence recall 0.924

## Per-case verdicts

Columns: verdict, evidence (tools called), reasoning, decision, notes. PASS = schema, evidence, reasoning and decision checks all clean; WARN = soft evidence/reasoning issue or (samples) allocation differs from the worked plan; FAIL = schema or hard constraint violation.

| case_id | verdict | evidence | reasoning | decision | notes |
|---|---|---|---|---|---|
| case_01 | PASS | ok (get_brief, compare_variants, inspect_creative) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.846; derived/untraced numbers: [7.0] |
| case_02 | PASS | ok (get_brief, compare_variants, query_performance) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.923 |
| case_03 | PASS | ok (get_brief, compare_variants) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.92; derived/untraced numbers: [8.7] |
| case_04 | WARN | ok (get_brief, compare_variants) | ok | ok | exact=False F1=0.0 cmp=False ev_recall=0.92; allocation deviates from the deterministic rule baseline (check rationale justifies it) |
| case_05 | PASS | ok (get_brief, compare_variants) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.92 |
| case_06 | PASS | ok (get_brief, compare_variants, query_performance) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=1.0; derived/untraced numbers: [1.3, 105.0, 81.0] |
| case_07 | PASS | ok (get_brief, compare_variants, query_performance) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.905; derived/untraced numbers: [26.0, 28.0] |
| case_08 | PASS | ok (get_brief, compare_variants) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.958; request mentions a test but no comparison was given |
