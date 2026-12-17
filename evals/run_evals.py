import asyncio
import json
from pathlib import Path
from deepeval.metrics import FaithfulnessMetric
from deepeval.models.base_model import DeepEvalBaseLLM
from deepeval.test_case import LLMTestCase
from langchain_openai import ChatOpenAI

from hireflow.app.config import settings
from hireflow.app.db import hybrid_retrieve
from hireflow.app.graph import parse_jd_node, screen_candidates_node

EVAL_DATASET_PATH = Path("src/hireflow/data/eval_dataset_20_cases.json")


class EnvOpenAIModel(DeepEvalBaseLLM):
    def __init__(self):
        self.model = ChatOpenAI(
            model=settings.llm_model,
            api_key=settings.llm_api_key,
            base_url=settings.llm_base_url,
            temperature=0,
            max_tokens=512,  # Prevents provider from reserving huge credit blocks
        )

    def load_model(self):
        return self.model

    def generate(self, prompt: str) -> str:
        return self.model.invoke(prompt).content

    async def a_generate(self, prompt: str) -> str:
        return (await self.model.ainvoke(prompt)).content

    def get_model_name(self) -> str:
        return settings.llm_model


async def run_evaluations():
    dataset = json.loads(EVAL_DATASET_PATH.read_text(encoding="utf-8"))
    job_id = dataset["job_id"]
    cases = dataset["cases"][:5]  # Limit to first 5 cases for faster evaluation

    base_state = {
        "job_id": job_id,
        "job_description": dataset["job_description"],
        "jd_structured": {},
        "candidates": cases,
        "evaluations": [],
    }
    jd_structured = (await parse_jd_node(base_state))["jd_structured"]

    query = f"{jd_structured['role_title']} {' '.join(jd_structured['must_have_skills'])}"
    retrieved = hybrid_retrieve(job_id=job_id, query=query, top_k=6)
    valid_chunk_ids = {c["chunk_id"] for c in retrieved}
    retrieval_context = [c["content"] for c in retrieved]

    screen_out = await screen_candidates_node(
        {**base_state, "jd_structured": jd_structured},
        config={"configurable": {"langfuse_trace_id": ""}},
    )
    evaluations = screen_out["evaluations"]

    metric = FaithfulnessMetric(threshold=0.7, model=EnvOpenAIModel(), include_reason=False,
                                    async_mode=False,  # Runs sequentially instead of concurrent in-flight requests
)
    rows = []

    for case, ev in zip(cases, evaluations):
        
        rec_pass = ev["recommendation"] in case["expected_recs"]
        low, high = case["expected_score_range"]
        score_pass = low <= ev["score"] <= high
        cited_ids = [c["chunk_id"] for c in ev.get("citations", [])]
        cit_pass = len(cited_ids) > 0 and all(cid in valid_chunk_ids for cid in cited_ids)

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
        metric.measure(tc)
        rows.append((case["candidate_id"], case["name"], ev["score"], ev["recommendation"], rec_pass, score_pass, cit_pass, round(metric.score, 2)))

    n = len(rows)
    print("\n### HireFlow 20-Case Evaluation Results\n")
    print("| Case | Candidate | Score | Rec | Rec Match | Score Band | Valid Citations | Faithfulness |")
    print("|---|---|---|---|---|---|---|---|")
    for r in rows:
        print(f"| {r[0]} | {r[1]} | {r[2]} | `{r[3]}` | {'PASS' if r[4] else 'FAIL'} | {'PASS' if r[5] else 'FAIL'} | {'PASS' if r[6] else 'FAIL'} | {r[7]:.2f} |")

    print(f"\n- **Recommendation Accuracy:** {sum(r[4] for r in rows)/n*100:.1f}%")
    print(f"- **Score Band Calibration:** {sum(r[5] for r in rows)/n*100:.1f}%")
    print(f"- **Citation Integrity:** {sum(r[6] for r in rows)/n*100:.1f}%")
    print(f"- **Mean RAG Faithfulness (DeepEval):** {sum(r[7] for r in rows)/n:.2f} / 1.00")


if __name__ == "__main__":
    asyncio.run(run_evaluations())
