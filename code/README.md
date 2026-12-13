# "Are the Campaigns Working?" — budget-allocation agent

An LLM agent that reads each marketing request, pulls evidence through deterministic tools, and writes one
`output.csv` row per case (allocations, decision metrics, creative recommendations, comparisons, evidence refs,
rationale).

## Reproduce

```bash
pip install -r code/requirements.txt
cp code/.env.example code/.env        # fill in LLM_BASE_URL / LLM_API_KEY / LLM_MODEL
py code/main.py --workers 1           # all 500 requests -> ./output.csv (traces in code/runs/full/cases/)
py code/evaluation/main.py            # evaluator -> code/evaluation/evaluation.md
py code/evaluation/usage_report.py    # tokens and cost -> code/evaluation/usage_report.md
```

`py` is the Windows launcher; use `python` elsewhere. The contents of `code.zip` are this `code/` folder: unzip
it into `code/` of the challenge checkout, so that `dataset/` sits next to it.

**Coverage of the submitted run.** The submitted `output.csv` has **39 of the 500** scored requests. The run used
`gemini-2.5-flash` through Google's OpenAI-compatible endpoint on the free tier, with one worker. After 39 cases it
hit the tier's daily cap of 500 requests per day per model (about 4.9 LLM calls per case). We did not fill or
hand-write the missing rows. The same command finishes the remaining cases on resume: finished cases are cached in
`code/runs/full/cases/`, and the code stops cleanly when a daily quota is exhausted. With a paid key or more quota
it completes in about 20 minutes with `--workers 8`.

Useful flags for `main.py`:
- `--samples`: the 37 sample requests, written to `code/runs/samples/`.
- `--provider anthropic --model claude-sonnet-5-5` (or `claude-haiku-5-5`): the native Anthropic path.
- `--workers N`, `--cases case_01,case_02`, `--force`.

Runs resume after a crash: every finished case is saved as `runs/<run>/cases/<case_id>.json` (the row plus the
full trace) and is skipped on the next run. The CSV is always rebuilt from those files.

## Design

| Layer | Who decides | What |
|---|---|---|
| `agent/data.py` | deterministic | Loads SQLite tables and requests. Applies the `as_of` cutoff (latest report on or before it; a later report is invisible). Handles pending/null/zero denominators. Pools deliveries into per-(ad, scope) primary and secondary metrics. Applies ad limits by `effective_on`. |
| `agent/tools.py` | deterministic | Tools: `get_brief`, `query_performance` (incl. peers, funnel), `compare_variants` (candidate table with fundability reasons, low-sample / pending / hidden-after-cutoff flags, A/B tests visible at as_of, video segments, a greedy `suggested_fill`), `inspect_creative` (vision), `check_constraints` (budget, scope caps, ad limits, eligibility, guardrail). |
| `agent/vision.py` | VLM | Image, or video frames sampled with OpenCV. Called only when the model judges a creative could change the decision. Cached by `media_path`. |
| `agent/llm.py`, `agent/llm_openai.py` | LLM | Manual tool-use loop ending in `submit_plan`. The LLM chooses allocations, creative recommendations, analyzed or proposed tests, and the rationale (including what would change the plan). |
| `agent/schema.py` | pydantic | Validates the submitted plan. `check_constraints` and an unknown-ID check run next. On any failure the model is told the errors and retries once. If both attempts fail, the fallback is the whole budget unallocated. |
| `finalize()` | deterministic | Writes `decision_metrics_json` for every eligible pair, attaches the evidence refs behind those metrics, and computes `unallocated_budget_usd = budget − rollout allocations`. |

Rules the prompt enforces:
- Optimise the client's primary metric, never clicks.
- Fund only pairs whose guardrail is confirmed and passing, using the request's operator.
- Leave unsupported spend unallocated.
- Keep test money out of `allocations`.
- Propose a test, with a decision rule plus cost and deadline fit, when evidence is weak or a creative change is recommended.

## Evaluator (`code/evaluation/main.py`)

One command, with no LLM calls. It writes one verdict per case.
- **File:** header, UTF-8, LF line endings, case coverage, no duplicates.
- **Schema:** every JSON column parses and has the required keys.
- **Evidence retrieved:** the agent called `get_brief` and `compare_variants`. Every cited ID exists, is visible at
  `as_of` and belongs to the case. Funded pairs cite their own reports.
- **Claims backed by tool data:** numbers in the rationale and findings are matched against numbers in the tool
  outputs. Decision metrics are recomputed independently.
- **Constraints respected:** `check_constraints` is rerun on the final allocations, and the unallocated amount
  must reconcile.
- **Sample accuracy** (`--samples`, against `dataset/sample_output.csv`): exact allocation, pair F1, USD error,
  unallocated match, comparison-status match, creative-presence match, and evidence recall.

Sample results after one fix round (Gemini 2.5 Flash, 37 cases):
- 36 PASS / 1 WARN / 0 FAIL.
- Allocation exact on 36/37; unallocated match 37/37.
- Evidence recall 0.89; claim support 0.93.

## Notes

- The LLM output is not deterministic. Rerunning with `--force` can change rationale wording and, rarely, a
  borderline test proposal. The deterministic layer keeps the numbers and constraints stable.
- Secrets live only in `code/.env`, which is git-ignored and excluded from the package.
