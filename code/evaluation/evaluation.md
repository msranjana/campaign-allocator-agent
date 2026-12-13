# Evaluation report

- Output: `output.csv` (39 rows; requests: 500)
- File-level checks: FAIL - 461 request case_ids missing
- Verdicts: PASS 38, WARN 1, FAIL 0
- Mean claim-support ratio (numbers in rationale/findings traceable to tool data): 0.931
- Allocations deviating from the deterministic rule baseline: 5

## Most common issues

- 1 x reasoning: numbers not traceable to tool data: [#.#, #.#, #.#]

## Per-case verdicts

Columns: verdict, evidence (tools called), reasoning, decision, notes. PASS = schema, evidence, reasoning and decision checks all clean; WARN = soft evidence/reasoning issue or (samples) allocation differs from the worked plan; FAIL = schema or hard constraint violation.

| case_id | verdict | evidence | reasoning | decision | notes |
|---|---|---|---|---|---|
| case_36 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok |  |
| case_37 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | derived/untraced numbers: [98.0, 7.0] |
| case_38 | PASS | ok (get_brief, compare_variants, inspect_creative, check_constraints) | ok | ok |  |
| case_41 | PASS | ok (get_brief, compare_variants, inspect_creative, check_constraints) | ok | ok |  |
| case_43 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok |  |
| case_44 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok |  |
| case_46 | PASS | ok (get_brief, compare_variants, query_performance, check_constraints) | ok | ok |  |
| case_47 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok |  |
| case_48 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | derived/untraced numbers: [56.0] |
| case_49 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok |  |
| case_50 | PASS | ok (get_brief, compare_variants, inspect_creative, query_performance, check_constraints) | ok | ok | derived/untraced numbers: [50.0] |
| case_52 | PASS | ok (get_brief, compare_variants, inspect_creative, check_constraints) | ok | ok |  |
| case_54 | PASS | ok (get_brief, compare_variants, inspect_creative, check_constraints) | ok | ok | derived/untraced numbers: [41.0, 11.0, 42.0, 7.0]; allocation deviates from the deterministic rule baseline (check rationale justifies it) |
| case_55 | PASS | ok (get_brief, compare_variants, inspect_creative, check_constraints) | ok | ok |  |
| case_57 | WARN | ok (get_brief, compare_variants, query_performance, check_constraints) | numbers not traceable to tool data: [1967.0, 1084.0, 1085.0] | ok |  |
| case_58 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok |  |
| case_59 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | derived/untraced numbers: [46.65, 21.0, 26.0, 28.0] |
| case_60 | PASS | ok (get_brief, compare_variants, check_constraints, inspect_creative) | ok | ok |  |
| case_61 | PASS | ok (get_brief, compare_variants, inspect_creative, check_constraints) | ok | ok | allocation deviates from the deterministic rule baseline (check rationale justifies it) |
| case_62 | PASS | ok (get_brief, compare_variants, query_performance, check_constraints) | ok | ok |  |
| case_63 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok | derived/untraced numbers: [9.0, 15.0]; allocation deviates from the deterministic rule baseline (check rationale justifies it) |
| case_64 | PASS | ok (get_brief, compare_variants, inspect_creative, check_constraints) | ok | ok | allocation deviates from the deterministic rule baseline (check rationale justifies it) |
| case_65 | PASS | ok (get_brief, compare_variants, query_performance, check_constraints) | ok | ok |  |
| case_67 | PASS | ok (get_brief, compare_variants, query_performance, check_constraints) | ok | ok |  |
| case_68 | PASS | ok (get_brief, compare_variants, query_performance, inspect_creative, check_constraints) | ok | ok |  |
| case_70 | PASS | ok (get_brief, compare_variants, check_constraints, inspect_creative) | ok | ok |  |
| case_71 | PASS | ok (get_brief, compare_variants, inspect_creative, check_constraints) | ok | ok | available_for_test_usd differs from budget minus rollout |
| case_72 | PASS | ok (get_brief, compare_variants, query_performance, inspect_creative, check_constraints) | ok | ok | available_for_test_usd differs from budget minus rollout; derived/untraced numbers: [2.51] |
| case_73 | PASS | ok (get_brief, compare_variants, query_performance, check_constraints) | ok | ok | derived/untraced numbers: [1988.0, 1099.0] |
| case_74 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok |  |
| case_75 | PASS | ok (get_brief, compare_variants, inspect_creative, check_constraints) | ok | ok |  |
| case_76 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok |  |
| case_77 | PASS | ok (get_brief, compare_variants, inspect_creative, check_constraints) | ok | ok | derived/untraced numbers: [77.0] |
| case_78 | PASS | ok (get_brief, compare_variants, inspect_creative, check_constraints) | ok | ok |  |
| case_80 | PASS | ok (get_brief, compare_variants, inspect_creative, check_constraints) | ok | ok |  |
| case_81 | PASS | ok (get_brief, compare_variants, check_constraints) | ok | ok |  |
| case_82 | PASS | ok (get_brief, compare_variants, check_constraints, inspect_creative, query_performance) | ok | ok | available_for_test_usd differs from budget minus rollout; allocation deviates from the deterministic rule baseline (check rationale justifies it) |
| case_83 | PASS | ok (get_brief, compare_variants, query_performance, inspect_creative, check_constraints) | ok | ok | request mentions a test but no comparison was given; derived/untraced numbers: [22.0, 27.0] |
| case_85 | PASS | ok (get_brief, compare_variants, check_constraints, inspect_creative) | ok | ok | derived/untraced numbers: [7.0, 22.0] |
