# Evaluation report

- Output: `output.csv` (37 rows; requests: 37)
- File-level checks: PASS
- Verdicts: PASS 34, WARN 3, FAIL 0
- Mean claim-support ratio (numbers in rationale/findings traceable to tool data): 0.910
- Allocations deviating from the deterministic rule baseline: 2
- Accuracy vs expected (37 cases): allocation exact 35/37, mean pair F1 0.964, unallocated match 35/37, comparison status match 35/37, creative presence match 37/37, mean evidence recall 0.352

## Most common issues

- 1 x reasoning: numbers not traceable to tool data: [#.#, #.#, #.#]
- 1 x evidence: unknown source ids: ['ad#limit#']
- 1 x evidence: funded ad#@scope# without citing its reports

## Per-case verdicts

Columns: verdict, evidence (tools called), reasoning, decision, notes. PASS = schema, evidence, reasoning and decision checks all clean; WARN = soft evidence/reasoning issue or (samples) allocation differs from the worked plan; FAIL = schema or hard constraint violation.

| case_id | verdict | evidence | reasoning | decision | notes |
|---|---|---|---|---|---|
| case_01 | PASS | ok (get_brief, compare_variants, inspect_creative, check_constraints) | ok | ok | exact=True F1=1.0 cmp=False ev_recall=0.615; visible completed test(s) ['ab-test_01'] not analyzed |
| case_02 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.308 |
| case_03 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.2; derived/untraced numbers: [76.0, 115.0] |
| case_04 | PASS | ok (get_brief, compare_variants, inspect_creative, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.24 |
| case_05 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.28 |
| case_06 | PASS | ok (get_brief, compare_variants, query_performance, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.238; derived/untraced numbers: [1.3, 105.0, 81.0, 94.0] |
| case_07 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.333; derived/untraced numbers: [26.0, 28.0] |
| case_08 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.167; request mentions a test but no comparison was given |
| case_09 | PASS | ok (get_brief, compare_variants, inspect_creative, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.304 |
| case_10 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.238 |
| case_11 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.318; derived/untraced numbers: [12.0] |
| case_12 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.524 |
| case_13 | WARN | ok (get_brief, compare_variants, check_constraints) | numbers not traceable to tool data: [105.0, 112.0, 57.0] | ok | exact=True F1=1.0 cmp=True ev_recall=0.238 |
| case_14 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.231 |
| case_15 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.19 |
| case_16 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.304 |
| case_17 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.333 |
| case_18 | PASS | ok (get_brief, compare_variants, query_performance, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.238; derived/untraced numbers: [92.31, 92.86] |
| case_19 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.333; derived/untraced numbers: [10.0] |
| case_20 | PASS | ok (get_brief, compare_variants, query_performance, inspect_creative, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.36; derived/untraced numbers: [34.62, 54.05] |
| case_21 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.238; derived/untraced numbers: [4.12, 4.44] |
| case_22 | PASS | ok (get_brief, compare_variants, query_performance, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.304 |
| case_23 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.2 |
| case_24 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.273; request mentions a test but no comparison was given |
| case_25 | WARN | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=False F1=0.0 cmp=True ev_recall=0.15; derived/untraced numbers: [46.0, 92.0]; allocation deviates from the deterministic rule baseline (check rationale justifies it) |
| case_26 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.435 |
| case_27 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.333; derived/untraced numbers: [578.0, 494.0] |
| case_28 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.333; request mentions a test but no comparison was given; derived/untraced numbers: [9.52] |
| case_29 | PASS | ok (get_brief, compare_variants, query_performance, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.238; derived/untraced numbers: [36.0] |
| case_30 | PASS | ok (get_brief, compare_variants, inspect_creative, check_constraints) | ok | ok | exact=True F1=1.0 cmp=False ev_recall=0.217 |
| case_31 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.429 |
| case_32 | PASS | ok (get_brief, compare_variants, inspect_creative, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.818; derived/untraced numbers: [6.0] |
| case_33 | PASS | ok (get_brief, compare_variants, inspect_creative, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.625 |
| case_34 | PASS | ok (get_brief, compare_variants, inspect_creative, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.625; available_for_test_usd differs from budget minus rollout |
| case_35 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.5 |
| case_636 | WARN | unknown source ids: ['ad_limit_69']; funded ad_187@scope_327 without citing its reports | ok | ok | exact=False F1=0.667 cmp=True ev_recall=0.6; available_for_test_usd differs from budget minus rollout; derived/untraced numbers: [50.0]; allocation deviates from the deterministic rule baseline (check rationale justifies it) |
| case_637 | PASS | ok (get_brief, compare_variants, check_constraints, inspect_creative) | ok | ok | exact=True F1=1.0 cmp=True ev_recall=0.7; derived/untraced numbers: [10.0, 15.0] |
