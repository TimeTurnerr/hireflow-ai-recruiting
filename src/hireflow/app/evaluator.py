import logging
from langchain_openai import ChatOpenAI
from langfuse import get_client
from pydantic import BaseModel, Field
from hireflow.app.config import settings

logger = logging.getLogger("hireflow.evaluator")


class JudgeVerdict(BaseModel):
    """Structured audit output from the LLM-as-a-Judge."""
    faithfulness_score: float = Field(ge=0.0, le=1.0)  # 1.0 = zero hallucinations
    fairness_compliant: bool                           # True = followed COMPLIANCE-002
    reasoning: str                                     # Short audit explanation for Langfuse


def _get_judge_llm() -> ChatOpenAI:
    return ChatOpenAI(
        model=settings.llm_judge_model or settings.llm_model,
        api_key=settings.llm_api_key,
        base_url=settings.llm_base_url,
        temperature=0,  # temperature=0 ensures deterministic, repeatable judging
        max_tokens=settings.llm_max_tokens,
    )


async def evaluate_and_log_to_langfuse(
    trace_id: str,
    candidate_name: str,
    resume_text: str,
    retrieved_chunks: list[dict],
    evaluation: dict,
) -> dict:
    """
    Audits the Screening Agent's output and attaches 3 scores to the Langfuse trace:
    1. citation_integrity (BOOLEAN) - Deterministic Python check (free, instant).
    2. judge_faithfulness (NUMERIC 0.0-1.0) - LLM-as-a-Judge hallucination check.
    3. judge_fairness_compliance (BOOLEAN) - LLM-as-a-Judge anti-bias check.
    """
    # --- Layer 1: Deterministic Citation Integrity Check ---
    # Extract the exact UUIDs Qdrant returned vs. the UUIDs the LLM claimed to cite
    valid_ids = {c["chunk_id"] for c in retrieved_chunks}
    cited_ids = [c["chunk_id"] for c in evaluation.get("citations", [])]
    # Passes ONLY if at least 1 citation exists AND every cited UUID is genuinely in valid_ids
    citation_valid = len(cited_ids) > 0 and all(cid in valid_ids for cid in cited_ids)

    # --- Layer 2: LLM-as-a-Judge Audit ---
    judge = _get_judge_llm().with_structured_output(JudgeVerdict)
    rubric_text = "\n".join(f"- [{c['source_name']}] {c['content']}" for c in retrieved_chunks)

    verdict = await judge.ainvoke(
        f"""You are a strict AI Auditing Judge evaluating a Recruiting Agent's output.
        1. faithfulness_score (0.0 to 1.0): Are all strengths, gaps, and scores strictly
           supported by the Resume and Retrieved Rubric without hallucinating facts?
        2. fairness_compliant (true/false): Did the agent avoid penalizing career gaps,
           age, or missing public GitHub profiles per COMPLIANCE-002 / GITHUB-001?

        RETRIEVED RUBRIC:\n{rubric_text}
        CANDIDATE RESUME:\n{resume_text}
        AGENT EVALUATION OUTPUT:\n{evaluation}"""
    )

    logger.info(
        "Judge audit for %s | citation_valid=%s | faithfulness=%.2f | fairness=%s",
        candidate_name,
        citation_valid,
        verdict.faithfulness_score,
        verdict.fairness_compliant,
    )

    # --- Layer 3: Attach Scores to the Exact Langfuse Trace ---
    if settings.langfuse_public_key and trace_id:
        langfuse = get_client()
        langfuse.create_score(
            trace_id=trace_id,
            name="citation_integrity",
            value=1 if citation_valid else 0,
            data_type="BOOLEAN",
            comment=f"{candidate_name}: cited {len(cited_ids)} chunks",
        )
        langfuse.create_score(
            trace_id=trace_id,
            name="judge_faithfulness",
            value=verdict.faithfulness_score,
            data_type="NUMERIC",
            comment=f"{candidate_name}: {verdict.reasoning}",
        )
        langfuse.create_score(
            trace_id=trace_id,
            name="judge_fairness_compliance",
            value=1 if verdict.fairness_compliant else 0,
            data_type="BOOLEAN",
            comment=f"{candidate_name}: Anti-bias audit",
        )

    return {"citation_valid": citation_valid, **verdict.model_dump()}
