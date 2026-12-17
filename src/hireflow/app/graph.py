import logging
from langchain_core.runnables import RunnableConfig
from langchain_openai import ChatOpenAI
from langfuse import get_client
from langgraph.graph import StateGraph, START, END
from langgraph.types import interrupt, Command
from pydantic import BaseModel
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from hireflow.app.config import settings
from hireflow.app.db import hybrid_retrieve
from hireflow.app.evaluator import evaluate_and_log_to_langfuse
from hireflow.app.state import (
    HireFlowState,
    CandidateEvaluation,
    InterviewPacket,
    ScheduledInvite,
)
from hireflow.app.tools import fetch_github_profile, send_interview_invite

logger = logging.getLogger("hireflow.graph")

def get_next_interview_slots(count: int, tz_name: str = "Asia/Kolkata") -> list[str]:
    """
    Deterministically generates `count` staggered 1-hour interview slots starting
    at 10:00 AM on the next business day (skips Saturday/Sunday).

    Example (if today is Thursday Dec 17, 2026 and count=2):
      -> ["2026-12-18T10:00:00+05:30", "2026-12-18T11:00:00+05:30"]
    """
    tz = ZoneInfo(tz_name)
    # Start from tomorrow at 10:00 AM local time
    slot = (datetime.now(tz) + timedelta(days=1)).replace(
        hour=10, minute=0, second=0, microsecond=0
    )

    # If tomorrow is Saturday (5) or Sunday (6), advance to Monday
    while slot.weekday() >= 5:
        slot += timedelta(days=1)

    slots = []
    for _ in range(count):
        slots.append(slot.isoformat())
        slot += timedelta(hours=1)
        # If we pass 5:00 PM (17:00), roll over to next business day at 10:00 AM
        if slot.hour >= 17:
            slot = (slot + timedelta(days=1)).replace(hour=10, minute=0)
            while slot.weekday() >= 5:
                slot += timedelta(days=1)

    return slots


def get_llm() -> ChatOpenAI:
    return ChatOpenAI(
        model=settings.llm_model,
        api_key=settings.llm_api_key,
        base_url=settings.llm_base_url,
        temperature=0,
        max_tokens=settings.llm_max_tokens,
    )


class ParsedJD(BaseModel):
    role_title: str
    must_have_skills: list[str]
    nice_to_have_skills: list[str]
    seniority: str


# NODE 1: Intake & JD Parser Agent
async def parse_jd_node(state: HireFlowState) -> dict:
    """Converts unstructured Job Description text into clean JSON requirements."""
    logger.info("[parse_jd] Parsing JD for job_id=%s", state["job_id"])
    llm = get_llm().with_structured_output(ParsedJD)
    parsed = await llm.ainvoke(
            f"""Extract structured hiring requirements from this Job Description.
            CRITICAL: Keep alternative options grouped together using 'OR' inside a single item
            (e.g., 'Java (Spring Boot/Quarkus) OR Python (FastAPI) OR Go',
            'Apache Kafka OR RabbitMQ OR IBM MQ'). Never split OR-options into separate must-have items.
    
            JOB DESCRIPTION:
            {state['job_description']}"""
        )
    # Only returns the key it wants to update in HireFlowState
    return {"jd_structured": parsed.model_dump()}



# NODE 2: Resume Screening Agent (RAG + Scoring + Inline Judge)
async def screen_candidates_node(state: HireFlowState, config: RunnableConfig) -> dict:
    """
    For each candidate:
    1. Queries Qdrant Hybrid RAG using the parsed JD skills.
    2. Evaluates the candidate with mandatory chunk_id citations.
    3. Runs the LLM-as-a-Judge and logs scores to Langfuse.
    """
    logger.info("[screen_candidates] Screening %d candidates", len(state["candidates"]))
    llm = get_llm().with_structured_output(CandidateEvaluation)
    evaluations = []
    # Pull the deterministic Langfuse trace_id passed from FastAPI
    trace_id = config.get("configurable", {}).get("langfuse_trace_id", "")

    for cand in state["candidates"]:
        query = f"{state['jd_structured']['role_title']} {' '.join(state['jd_structured']['must_have_skills'])}"
        rubric_chunks = hybrid_retrieve(job_id=state["job_id"], query=query, top_k=6)

        rubric_context = "\n".join(
            [f"[chunk_id={c['chunk_id']} | source={c['source_name']}]: {c['content']}" for c in rubric_chunks]
        )

        # result = await llm.ainvoke(
        #     f"""Evaluate this candidate against the Job Requirements and Company Rubric.
        #     You MUST cite exact chunk_id and source_name from the rubric in your citations.
        #     JOB REQUIREMENTS: {state['jd_structured']}
        #     COMPANY RUBRIC:\n{rubric_context}
        #     CANDIDATE: ID={cand['candidate_id']} | Name={cand['name']} | Email={cand['email']}
        #     RESUME: {cand['resume_text']}"""
        # )

        result = await llm.ainvoke(
            f"""Evaluate this candidate against the Job Requirements and Company Rubric.

            CALIBRATION RULES (RUBRIC-BE-006, 0-100 integer):
            - Satisfying ANY ONE option in an 'OR' group (e.g., Java OR Python OR Go;
              Kafka OR RabbitMQ OR IBM MQ) gives FULL credit. Do NOT deduct points for
              unlisted alternative languages or brokers.
            - Do NOT penalize missing public GitHub profiles (GITHUB-001) or career breaks (COMPLIANCE-002).
            - 90-100 (strong_yes): Meets ALL 4 mandatory pillars (4+ yrs backend, one primary backend stack,
              relational DB, one message broker) PLUS 2+ L5 depth signals (module ownership, 3rd-party
              integration with retries/idempotency, observability, or automated testing). Do not hesitate
              to score 92-97 when these are clearly present.
            - 75-89 (yes): Meets ALL 4 mandatory pillars with minor gaps in secondary areas
              (e.g., concise resume omitting observability or 3rd-party integrations).
            - 50-74 (maybe): Missing a mandatory pillar (e.g., 2-3.5 yrs exp, MongoDB without relational DB,
              no message broker, or DevOps/Data role with limited app coding).
            - 0-49 (no): Frontend-only, manual QA, or non-backend analyst disqualifiers.

            STRICT CITATION RULE:
            - Copy the exact `chunk_id` UUID string verbatim from `[chunk_id=...]` below.
            - Complete `strengths`, `gaps`, `citations`, and `scoring_rationale` BEFORE setting `score`.

            JOB REQUIREMENTS: {state['jd_structured']}
            COMPANY RUBRIC:\n{rubric_context}
            CANDIDATE: ID={cand['candidate_id']} | Name={cand['name']} | Email={cand['email']}
            RESUME: {cand['resume_text']}"""
        )


        ev_dict = result.model_dump()
        evaluations.append(ev_dict)

        await evaluate_and_log_to_langfuse(
            trace_id=trace_id,
            candidate_name=cand["name"],
            resume_text=cand["resume_text"],
            retrieved_chunks=rubric_chunks,
            evaluation=ev_dict,
        )

    if settings.langfuse_public_key:
        get_client().flush()  # Ensure scores are sent before the graph pauses

    return {"evaluations": evaluations}


# NODE 3: Human-in-the-Loop (HITL) Approval Gate
def hitl_shortlist_node(state: HireFlowState) -> Command:
    """
    INTERVIEW GOLD:
    - interrupt() pauses the graph and saves the entire state to PostgreSQL.
    - When /workflows/resume is called later with Command(resume=...), LangGraph
      re-runs this node from line 1, and interrupt() immediately returns the human's payload.
    - Because it re-runs on resume, this node is kept PURE (no emails sent here!).
    """
    logger.info("[hitl_shortlist] Pausing workflow at HITL gate")
    decision = interrupt({
        "type": "shortlist_approval",
        "message": "Review candidate evaluations and return approved_candidate_ids.",
        "evaluations": state["evaluations"],
    })
    approved_ids = decision.get("approved_candidate_ids", [])

    if not approved_ids:
        # Short-circuit cleanly to END if recruiter rejected everyone
        return Command(goto=END, update={"approved_candidate_ids": []})

    # Dynamic Parallel Fan-Out: launch BOTH worker agents simultaneously
    return Command(
        goto=["prep_interviews", "draft_schedules"],
        update={"approved_candidate_ids": approved_ids},
    )


# NODE 4a: Interview Prep Agent (Runs in parallel with 4b)
async def prep_interviews_node(state: HireFlowState) -> dict:
    """Fetches GitHub repos (with graceful fallback on error) and writes technical questions."""
    llm = get_llm().with_structured_output(InterviewPacket)
    packets, errors = [], []

    for cand in state["candidates"]:
        if cand["candidate_id"] not in state["approved_candidate_ids"]:
            continue
        try:
            gh_data = await fetch_github_profile(cand.get("github_username", ""))
        except Exception as e:
            # Graceful degradation: log the error, don't crash the workflow
            logger.warning("[prep_interviews] GitHub failed for %s: %s", cand["name"], e)
            gh_data = {"repos": []}
            errors.append(f"GitHub fetch failed for {cand['name']}: {e}")

        packet = await llm.ainvoke(
            f"""Create 3 tailored technical interview questions and GitHub highlights.
            Candidate ID: {cand['candidate_id']}
            Role: {state['jd_structured']}
            Resume: {cand['resume_text']}
            GitHub Data: {gh_data}"""
        )
        packets.append(packet.model_dump())

    return {"interview_packets": packets, "errors": errors}


# NODE 4b: Scheduling Agent (Runs in parallel with 4a with Dynamic Staggered Slots)
async def draft_schedules_node(state: HireFlowState) -> dict:
    """Drafts personalized interview invites with dynamic, non-overlapping ISO slots."""
    approved_candidates = [
        cand for cand in state["candidates"]
        if cand["candidate_id"] in state["approved_candidate_ids"]
    ]
    if not approved_candidates:
        return {"scheduled_invites": []}

    # Generate 1 unique future business-day slot per approved candidate
    dynamic_slots = get_next_interview_slots(len(approved_candidates))
    llm = get_llm().with_structured_output(ScheduledInvite)
    invites = []

    for cand, slot_iso in zip(approved_candidates, dynamic_slots):
        invite = await llm.ainvoke(
            f"""Draft a concise interview invite email for {cand['name']} ({cand['email']}).
            Candidate ID: {cand['candidate_id']}
            Role: {state['jd_structured']['role_title']}
            Proposed Slot: {slot_iso}
            Set status to 'draft'."""
        )
        invites.append(invite.model_dump())

    return {"scheduled_invites": invites}


# NODE 5: Execution Agent (Runs after 4b)
async def execute_invites_node(state: HireFlowState) -> dict:
    """Dispatches the drafted invites via Google Calendar + Gmail."""
    sent_invites = []
    for inv in state["scheduled_invites"]:
        res = await send_interview_invite(
            email=inv["email"],
            subject=inv["email_subject"],
            body=inv["email_body"],
            slot_iso=inv["proposed_slot_iso"],
        )
        inv_copy = dict(inv)
        inv_copy["status"] = res["status"]
        sent_invites.append(inv_copy)
    return {"scheduled_invites": sent_invites}


def build_hireflow_graph(checkpointer):
    """Wires all nodes, edges, and the Postgres checkpointer into a runnable StateGraph."""
    builder = StateGraph(HireFlowState)

    builder.add_node("parse_jd", parse_jd_node)
    builder.add_node("screen_candidates", screen_candidates_node)
    builder.add_node("hitl_shortlist", hitl_shortlist_node)
    builder.add_node("prep_interviews", prep_interviews_node)
    builder.add_node("draft_schedules", draft_schedules_node)
    builder.add_node("execute_invites", execute_invites_node)

    builder.add_edge(START, "parse_jd")
    builder.add_edge("parse_jd", "screen_candidates")
    builder.add_edge("screen_candidates", "hitl_shortlist")
    # Note: hitl_shortlist has NO static outgoing edge because it uses Command(goto=...)
    builder.add_edge("draft_schedules", "execute_invites")
    builder.add_edge("prep_interviews", END)
    builder.add_edge("execute_invites", END)

    return builder.compile(checkpointer=checkpointer)
