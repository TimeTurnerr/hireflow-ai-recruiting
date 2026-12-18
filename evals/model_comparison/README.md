# Screening Model Comparison (2026-12-18)

Same harness for every model: 20-case dataset, per-candidate hybrid RAG, RUBRIC-BE-006
policy calibration, judge pinned to `gpt-4o-mini` (DeepEval faithfulness), `--max-tokens 8192`.
Cost = screening tokens × OpenRouter list price on the run date (judge cost excluded, identical for all).

| Screening model | Rec. accuracy | Score band | Citation integrity | Faithfulness | Policy coverage* | Latency / candidate | Tokens in / out | Cost per 1,000 candidates |
|---|---|---|---|---|---|---|---|---|
| **`openai/gpt-4o-mini`** (default) | **100%** | **100%** | **100%** | **0.89** | 63.6% | **11.9s** | 78k / 12k | **≈ $0.93** |
| `deepseek/deepseek-v4.1-flash` | 100% | 100% | 100% | 0.86 | 72.7% | 19.3s | 80k / 62k | ≈ $1.69 |
| `anthropic/claude-haiku-5.5` | 100% | 95% | 95% | 0.89 | **75.8%** | 13.2s | 151k / 41k | ≈ $1.79 |
| `openai/gpt-6-luna` | 95% | 90% | 100% | 0.89 | 72.7% | 15.7s | 81k / 29k | ≈ $1.14 |

\* informational, not a pass/fail gate.

## Takeaways
- **Cheaper list prices did not mean cheaper runs.** The newer models spend output tokens on
  reasoning (2.5–5× more output), so `gpt-4o-mini` was the cheapest *and* fastest per candidate.
- Quality is close to saturated on this 20-case set: three of the four models hit 100% recommendation
  accuracy. The set cannot strongly separate models; a larger/harder held-out set is needed for that.
- Newer models cited more of the required policies (higher policy coverage), which is a real advantage
  for auditability.
- Bias caveat: the calibration rules were developed while iterating with `gpt-4o-mini`, which favours it.
  Each model ran once; individual cases can flip between runs.

Decision: keep `gpt-4o-mini` as the default; switching is one env var (`LLM_MODEL`), and reasoning models
need `LLM_MAX_TOKENS` ≥ 8192. Reproduce with:
`uv run --env-file .env python evals/run_evals.py --model <model> --judge-model gpt-4o-mini --max-tokens 8192 --output <file>`
