import argparse
import asyncio
import json
import re
import time
from datetime import date
from pathlib import Path
from unittest.mock import AsyncMock, patch
from deepeval.metrics import FaithfulnessMetric
from deepeval.models.base_model import DeepEvalBaseLLM
from deepeval.test_case import LLMTestCase
from langchain_core.callbacks import get_usage_metadata_callback
from langchain_openai import ChatOpenAI

from hireflow.app.config import settings
from hireflow.app.evaluator import citations_are_grounded
from hireflow.app.graph import parse_jd_node, retrieve_rubric_for_candidate, screen_candidates_node

EVAL_DATASET_PATH = Path("src/hireflow/data/eval_dataset_20_cases.json")
RESULTS_PATH = Path("evals/results.md")
POLICY_ID_RE = re.compile(r"\b(?:RUBRIC-[A-Z]+-\d{3}|GITHUB-\d{3}|COMPLIANCE-\d{3}|CULTURE-\d{3})\b")


class EnvOpenAIModel(DeepEvalBaseLLM):
    def __init__(self):
        self.model = ChatOpenAI(
            model=settings.llm_judge_model or settings.llm_model,
            api_key=settings.llm_api_key,
            base_url=settings.llm_base_url,
            temperature=0,
            max_tokens=settings.llm_max_tokens,  # bounded credit reservation, room for judge JSON
        )

    def load_model(self):
        return self.model

    def generate(self, prompt: str) -> str:
        return self.model.invoke(prompt).content

    async def a_generate(self, prompt: str) -> str:
        return (await self.model.ainvoke(prompt)).content

    def get_model_name(self) -> str:
        return settings.llm_judge_model or settings.llm_model


async def run_evaluations(limit: int | None = None, output: Path = RESULTS_PATH):
    dataset = json.loads(EVAL_DATASET_PATH.read_text(encoding="utf-8"))
    job_id = dataset["job_id"]
    cases = dataset["cases"][:limit] if limit else dataset["cases"]
    print(f"Running {len(cases)} of {len(dataset['cases'])} cases against job_id={job_id}")

    base_state = {
        "job_id": job_id,
        "job_description": dataset["job_description"],
        "jd_structured": {},
        "candidates": cases,
        "evaluations": [],
    }
    jd_structured = (await parse_jd_node(base_state))["jd_structured"]


    # Time and meter ONLY the screening step (judge calls happen later, outside this block).
    started = time.perf_counter()
    # The in-graph Langfuse judge is stubbed here: DeepEval scores faithfulness below, and this
    # keeps the latency/token numbers measuring the screening model alone.
    with get_usage_metadata_callback() as usage_cb, patch(
        "hireflow.app.graph.evaluate_and_log_to_langfuse", new=AsyncMock(return_value={})
    ):
        screen_out = await screen_candidates_node(
            {**base_state, "jd_structured": jd_structured},
            config={"configurable": {"langfuse_trace_id": ""}},
        )
    screen_seconds = time.perf_counter() - started
    tokens_in = sum(u.get("input_tokens", 0) for u in usage_cb.usage_metadata.values())
    tokens_out = sum(u.get("output_tokens", 0) for u in usage_cb.usage_metadata.values())
    evaluations = screen_out["evaluations"]

    metric = FaithfulnessMetric(threshold=0.7, model=EnvOpenAIModel(), include_reason=False,
                                    async_mode=False,  # Runs sequentially instead of concurrent in-flight requests
)
    rows = []
    cit_totals = {"total": 0, "verbatim": 0, "reattributed": 0, "unsupported": 0}

    for case, ev in zip(cases, evaluations):
        # Same deterministic per-candidate retrieval the screening node used.
        retrieved = retrieve_rubric_for_candidate(job_id, jd_structured, case["resume_text"])
        retrieval_context = [c["content"] for c in retrieved]
        chunk_policies = {c["chunk_id"]: set(POLICY_ID_RE.findall(c["content"])) for c in retrieved}

        rec_pass = ev["recommendation"] in case["expected_recs"]
        low, high = case["expected_score_range"]
        score_pass = low <= ev["score"] <= high
        cited_ids = [c["chunk_id"] for c in ev.get("citations", [])]
        audit = ev.get("citation_audit", {})
        cit_pass = audit.get("unsupported", 0) == 0 and citations_are_grounded(ev.get("citations", []), retrieved)
        for k in cit_totals:
            cit_totals[k] += audit.get(k, 0)

        # Policy coverage (informational): which of the case's must-cite policy IDs
        # appear in the content of the chunks the model actually cited.
        cited_policies = set().union(*(chunk_policies.get(cid, set()) for cid in cited_ids)) if cited_ids else set()
        must = set(case.get("must_cite_policies", []))
        covered = must & cited_policies

        if not (rec_pass and score_pass):
            print(f"DEBUG {case['candidate_id']}: gaps={ev.get('gaps', [])} | rationale={ev.get('scoring_rationale', '')}")

        tc = LLMTestCase(
            input=f"Evaluate {case['name']}: {case['resume_text']}",
            actual_output=(
                f"Rec: {ev['recommendation']} ({ev['score']}). "
                f"Strengths: {', '.join(ev['strengths'])}. Gaps: {', '.join(ev['gaps'])}."
            ),
            retrieval_context=retrieval_context + [f"CANDIDATE RESUME:\n{case['resume_text']}"],
        )
        try:
            metric.measure(tc)
            faith = round(metric.score, 2)
        except Exception as exc:  # keep the benchmark running if the judge call fails
            print(f"WARN faithfulness failed for {case['candidate_id']}: {exc}")
            faith = None
        rows.append({
            "id": case["candidate_id"], "name": case["name"], "edge": case.get("edge_case_type", ""),
            "score": ev["score"], "expected": f"{low}-{high}", "rec": ev["recommendation"],
            "rec_pass": rec_pass, "score_pass": score_pass, "cit_pass": cit_pass,
            "policy": f"{len(covered)}/{len(must)}", "covered": len(covered), "must": len(must),
            "faith": faith,
        })
        print(f"  {case['candidate_id']}: score={ev['score']} rec={ev['recommendation']} faith={faith}")

    n = len(rows)
    pf = lambda b: "PASS" if b else "FAIL"
    faiths = [r["faith"] for r in rows if r["faith"] is not None]
    total_must = sum(r["must"] for r in rows)
    lines = [
        f"### HireFlow {n}-Case Evaluation Results",
        "",
        f"_Screening model: `{settings.llm_model}` · Judge: `{settings.llm_judge_model or settings.llm_model}` · "
        f"Date: {date.today().isoformat()} · Dataset: `{EVAL_DATASET_PATH.name}`_",
        "",
        "| Case | Candidate | Edge case | Score (expected) | Rec | Rec Match | Score Band | Valid Citations | Policy Coverage | Faithfulness |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        faith = f"{r['faith']:.2f}" if r["faith"] is not None else "n/a"
        lines.append(
            f"| {r['id']} | {r['name']} | {r['edge']} | {r['score']} ({r['expected']}) | `{r['rec']}` | "
            f"{pf(r['rec_pass'])} | {pf(r['score_pass'])} | {pf(r['cit_pass'])} | {r['policy']} | {faith} |"
        )
    lines += [
        "",
        f"- **Recommendation Accuracy:** {sum(r['rec_pass'] for r in rows)/n*100:.1f}%",
        f"- **Score Band Calibration:** {sum(r['score_pass'] for r in rows)/n*100:.1f}%",
        f"- **Citation Integrity:** {sum(r['cit_pass'] for r in rows)/n*100:.1f}%",
        f"- **Citation audit (raw model output):** {cit_totals['verbatim']}/{cit_totals['total']} quotes verbatim "
        f"from the cited chunk, {cit_totals['reattributed']} re-attributed to the correct chunk, "
        f"{cit_totals['unsupported']} unsupported (dropped)",
        f"- **Must-Cite Policy Coverage:** {sum(r['covered'] for r in rows)/total_must*100 if total_must else 0:.1f}% (informational)",
        f"- **Mean RAG Faithfulness (DeepEval):** {sum(faiths)/len(faiths) if faiths else 0:.2f} / 1.00"
        + (f" ({n - len(faiths)} case(s) not scored)" if len(faiths) < n else ""),
        f"- **Screening latency:** {screen_seconds / n:.1f}s per candidate ({screen_seconds:.0f}s total)",
        f"- **Screening tokens:** {tokens_in:,} in / {tokens_out:,} out"
        + ("" if tokens_in else " (provider did not report usage)"),
    ]
    report = "\n".join(lines) + "\n"
    print("\n" + report)
    output.write_text(report, encoding="utf-8")
    print(f"Saved results to {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run the HireFlow screening benchmark.")
    parser.add_argument("--limit", type=int, default=None, help="Only run the first N cases (default: all).")
    parser.add_argument("--output", type=Path, default=RESULTS_PATH, help="Markdown results file.")
    parser.add_argument("--model", help="Override the screening model (LLM_MODEL) for this run.")
    parser.add_argument("--judge-model", help="Override the judge model (LLM_JUDGE_MODEL) for this run.")
    parser.add_argument("--max-tokens", type=int,
                        help="Override LLM_MAX_TOKENS (reasoning models need more headroom).")
    args = parser.parse_args()
    if args.max_tokens:
        settings.llm_max_tokens = args.max_tokens
    if args.model:
        settings.llm_model = args.model
    if args.judge_model:
        settings.llm_judge_model = args.judge_model
    asyncio.run(run_evaluations(limit=args.limit, output=args.output))
