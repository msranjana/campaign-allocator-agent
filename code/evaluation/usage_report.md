# Usage report

Run directory: `code/runs/full`  
Requests: **39** of 500 scored requests (agent errors / fallbacks: 0)  
Providers: openai-compatible  
Models: gemini-2.5-flash  

Pricing: Gemini 2.5 Flash was used on the Google AI free tier, so the billed cost is $0. Costs below are what the endpoint reported (or the price table in `agent/llm.py` / `agent/llm_openai.py` for paid models).

## Totals by model and call kind

| model | kind | calls | input tokens | output tokens | cached input read | cost USD |
|---|---|---:|---:|---:|---:|---:|
| gemini-2.5-flash | planner | 191 | 642,598 | 30,433 | 504,202 | 0.0000 |
| gemini-2.5-flash | vision | 40 | 149,484 | 10,473 | 9,509 | 0.0000 |
| **total** | | **231** | **792,082** | **40,906** | **513,711** | **0.0000** |

## Per-request averages (planner calls)

| metric | mean | median | max |
|---|---:|---:|---:|
| LLM calls | 4.9 | 5.0 | 9.0 |
| input tokens | 16,477 | 16,147 | 28,967 |
| output tokens | 780 | 653 | 1,659 |
| cost USD | 0.00000 | 0.00000 | 0.00000 |
| wall seconds | 32.7 | 17.0 | 140.0 |

inspect_creative tool calls: 45 (vision model calls: 40; repeats served from the media_path cache).
Vision calls are counted once per cached asset; some assets may first have been inspected during the sample runs.

Earlier development runs (37 samples: a partial Claude Haiku 5.5 run via OpenRouter, then two Gemini runs) are not included above; the Haiku sample cases cost $0.002-$0.0054 each.
