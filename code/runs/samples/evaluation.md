# Evaluation report

- Output: `output.csv` (37 rows; requests: 37)
- File-level checks: PASS
- Verdicts: PASS 36, WARN 1, FAIL 0
- Mean claim-support ratio (numbers in rationale/findings traceable to tool data): 0.930
- Allocations deviating from the deterministic rule baseline: 1
- Accuracy vs expected (37 cases): allocation exact 36/37, mean pair F1 0.973, unallocated match 37/37, comparison status match 34/37, creative presence match 36/37, mean evidence recall 0.887

## Per-case verdicts

Columns: verdict, evidence (tools called), reasoning, decision, notes. PASS = schema, evidence, reasoning and decision checks all clean; WARN = soft evidence/reasoning issue or (samples) allocation differs from the worked plan; FAIL = schema or hard constraint violation.

| case_id | verdict | evidence | reasoning | decision | notes |
|---|---|---|---|---|---|
| case_01 | PASS | ok (get_brief, compare_variants, inspect_creative, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.846; derived/untraced numbers: [7.0] |
| case_02 | PASS | ok (get_brief, compare_variants, query_performance, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.923 |
| case_03 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=1.0 |
| case_04 | WARN | ok (get_brief, compare_variants, inspect_creative, check_constraints) | ok | ok | exact=False F1=0.0 cmp=False ev_recall=0.92; allocation deviates from the deterministic rule baseline (check rationale justifies it) |
| case_05 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=1.0 |
| case_06 | PASS | ok (get_brief, compare_variants, query_performance, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=1.0; derived/untraced numbers: [1.3, 37.0, 105.0, 81.0] |
| case_07 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.905; derived/untraced numbers: [26.0, 28.0] |
| case_08 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.958; request mentions a test but no comparison was given |
| case_09 | PASS | ok (get_brief, compare_variants, inspect_creative, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.826 |
| case_10 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.905 |
| case_11 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.864; derived/untraced numbers: [12.0] |
| case_12 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.905 |
| case_13 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.905; derived/untraced numbers: [22.0] |
| case_14 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.885 |
| case_15 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.952 |
| case_16 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.87 |
| case_17 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.815 |
| case_18 | PASS | ok (get_brief, compare_variants, query_performance, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.905; derived/untraced numbers: [92.31, 92.86] |
| case_19 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.905; derived/untraced numbers: [10.0] |
| case_20 | PASS | ok (get_brief, compare_variants, query_performance, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=1.0; derived/untraced numbers: [34.62, 54.05, 87.0] |
| case_21 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.905; derived/untraced numbers: [4.12, 4.44] |
| case_22 | PASS | ok (get_brief, compare_variants, query_performance, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.826 |
| case_23 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.92 |
| case_24 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.864; request mentions a test but no comparison was given |
| case_25 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=1.0; derived/untraced numbers: [46.0, 92.0] |
| case_26 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.87 |
| case_27 | PASS | ok (get_brief, compare_variants, query_performance, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.905 |
| case_28 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=False ev_recall=0.905; derived/untraced numbers: [9.52] |
| case_29 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.952 |
| case_30 | PASS | ok (get_brief, compare_variants, inspect_creative, check_constraints) | ok | ok | exact=True F1=1.0 cmp=False ev_recall=0.826 |
| case_31 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.905 |
| case_32 | PASS | ok (get_brief, compare_variants, inspect_creative, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=1.0; available_for_test_usd differs from budget minus rollout; derived/untraced numbers: [6.0] |
| case_33 | PASS | ok (get_brief, compare_variants, query_performance, inspect_creative, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.625 |
| case_34 | PASS | ok (get_brief, compare_variants, inspect_creative, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.875; available_for_test_usd differs from budget minus rollout |
| case_35 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.667 |
| case_636 | PASS | ok (get_brief, compare_variants, inspect_creative, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.8; derived/untraced numbers: [10.0, 50.0] |
| case_637 | PASS | ok (get_brief, compare_variants, check_constraints, inspect_creative) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.7; derived/untraced numbers: [10.0, 50.0] |
