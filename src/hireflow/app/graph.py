import logging
import re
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
from hireflow.app.evaluator import evaluate_and_log_to_langfuse, ground_citations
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


SCORING_POLICY_QUERY = (
    "RUBRIC-BE-006 Scoring Guidelines Automatic Disqualifiers strong_yes yes maybe no score bands"
)


def retrieve_rubric_for_candidate(
    job_id: str, jd_structured: dict, resume_text: str, thread_id: str | None = None
) -> list[dict]:
    """
    Per-candidate hybrid retrieval. Merges three queries (deduplicated by chunk_id):
    1. Scoring-band anchor: always pulls the scoring policy (RUBRIC-BE-006) so calibration
       rules are in context for every candidate.
    2. JD query: role title + must-have skills (the core requirements).
    3. Candidate query: the resume itself, so policies relevant to THIS profile
       (career gaps, missing GitHub, frontend-only, etc.) are surfaced.
    """
    jd_query = f"{jd_structured['role_title']} {' '.join(jd_structured['must_have_skills'])}"
    candidate_query = f"{jd_structured['role_title']} candidate profile: {resume_text[:2000]}"

    merged: dict[str, dict] = {}
    for query, k in ((SCORING_POLICY_QUERY, 2), (jd_query, 5), (candidate_query, 5)):
        for chunk in hybrid_retrieve(job_id=job_id, query=query, top_k=k, thread_id=thread_id):
            merged.setdefault(chunk["chunk_id"], chunk)
    return list(merged.values())


# RUBRIC-BE-006 encoded as code: the LLM extracts evidence (PillarAssessment),
# this function maps that evidence to a score band deterministically.
DISQUALIFIER_PROFILES = {"frontend", "qa", "analyst", "non_engineering"}
ADJACENT_PROFILES = {"data_engineer", "devops_sre"}
SCORE_BANDS = {
    # name: (min, max, recommendation)
    "disqualifier": (10, 35, "no"),
    "too_junior": (20, 45, "no"),
    "keyword_stuffing": (50, 65, "maybe"),
    "partial": (50, 70, "maybe"),
    "meets_core": (75, 89, "yes"),
    # Ceiling scales with evidenced depth; 95+ is reserved for a human override.
    "meets_core_with_depth": (90, 92, "strong_yes"),
    "meets_core_with_broad_depth": (90, 94, "strong_yes"),
}


def select_score_band(assessment: dict) -> str:
    """Pure policy logic (unit-tested): which RUBRIC-BE-006 band does this evidence earn?"""
    years = float(assessment.get("years_experience", 0))
    profile = assessment.get("profile_type", "backend_engineer")
    pillars = all(
        assessment.get(k, False)
        for k in ("has_primary_backend_stack", "has_relational_db", "has_message_broker")
    )
    if profile in DISQUALIFIER_PROFILES:
        return "disqualifier"
    if profile == "new_grad" or years < 2:
        return "too_junior"
    if profile in ADJACENT_PROFILES:
        return "partial"
    if not assessment.get("has_concrete_production_evidence", False):
        return "keyword_stuffing"
    if years < 4 or not pillars:
        return "partial"
    depth = len(set(assessment.get("depth_signals", [])))
    if depth >= 3 and years >= 5:  # RUBRIC-BE-001: 5-8 yrs is the *preferred* range
        return "meets_core_with_broad_depth"
    if depth >= 2:
        return "meets_core_with_depth"
    return "meets_core"


def calibrate_score(evaluation: dict) -> dict:
    """Clamps the LLM's score into the policy band and aligns the recommendation."""
    band = select_score_band(evaluation.get("pillar_assessment", {}))
    low, high, rec = SCORE_BANDS[band]
    raw = evaluation["score"]
    calibrated = {**evaluation, "llm_raw_score": raw, "score_band": band,
                  "score": min(max(raw, low), high), "recommendation": rec}
    if calibrated["score"] != raw or rec != evaluation["recommendation"]:
        calibrated["scoring_rationale"] = (
            f"{evaluation['scoring_rationale']} [Calibrated by RUBRIC-BE-006 policy: band "
            f"'{band}' ({low}-{high}, {rec}); LLM proposed {raw}/{evaluation['recommendation']}.]"
        )
    return calibrated


_PLACEHOLDER = re.compile(r"\[(?:your|company|recruiter|insert|name|position|contact)[^\]]*\]", re.IGNORECASE)


def strip_placeholders(invite: dict) -> dict:
    """Safety net: removes template placeholders the LLM may still emit and guarantees a signature."""
    body = invite.get("email_body", "")
    lines = [ln for ln in body.splitlines() if not _PLACEHOLDER.fullmatch(ln.strip())]
    body = _PLACEHOLDER.sub("", "\n".join(lines)).rstrip()
    if settings.recruiter_name not in body:
        body += f"\n\nBest regards,\n{settings.recruiter_name}\n{settings.company_name}"
    return {**invite, "email_body": body}


def ground_github_highlights(packet: dict, gh_data: dict) -> dict:
    """Drops any highlight that does not name a repo we actually fetched; falls back to a
    deterministic summary of the real repos (or an explicit 'no data' note per GITHUB-001)."""
    repos = gh_data.get("repos", [])
    names = [r["name"].lower() for r in repos if r.get("name")]
    kept = [h for h in packet.get("github_highlights", []) if any(n in h.lower() for n in names)]
    if not kept and repos:
        kept = [
            f"{r['name']} ({r.get('language') or 'n/a'}, {r.get('stars', 0)} stars): "
            f"{r.get('description') or 'no description'}"
            for r in repos[:3]
        ]
    if not repos:
        kept = ["No public GitHub data available (not a negative signal per GITHUB-001)."]
    return {**packet, "github_highlights": kept}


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
        rubric_chunks = retrieve_rubric_for_candidate(
            state["job_id"], state["jd_structured"], cand["resume_text"],
            thread_id=config.get("configurable", {}).get("thread_id"),
        )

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
            - The 4 mandatory pillars are: (1) 4+ yrs backend, (2) ONE primary backend stack,
              (3) a relational DB, (4) ONE message broker.
            - OR-groups: Java OR Python (FastAPI) OR Go each FULLY satisfy pillar 2; Kafka OR RabbitMQ
              OR IBM MQ (or a managed equivalent like SQS/PubSub) each FULLY satisfy pillar 4.
              NEVER list "no Java" (or any unchosen alternative) as a gap or deduct for it.
            - Do NOT penalize missing public GitHub profiles (GITHUB-001) or career breaks (COMPLIANCE-002).
            - 90-100 (strong_yes): ALL 4 pillars PLUS 2+ L5 depth signals (module ownership, 3rd-party
              integration with retries/idempotency, observability, automated testing). Score 92-97 when
              these are clearly present.
            - 75-89 (yes): ALL 4 pillars with minor gaps in secondary areas.
            - 50-74 (maybe): Partial match. Use this band (never below 50) when the candidate is a real
              backend/platform engineer missing ONE or TWO pillars: e.g., 2-3.5 yrs experience,
              Node.js/MongoDB without relational DB or broker, DevOps/SRE or data engineering with
              limited app coding.
            - KEYWORD-STUFFING CAP: if skills are mostly listed without concrete production achievements,
              ownership, or metrics, score 50-68 (maybe) even if every keyword matches.
            - 0-49 (no): Only for disqualifiers: frontend-only, manual QA, non-backend analyst, or
              <1 yr total experience. Score these 10-45 to reflect transferable skills (e.g., a frontend
              dev with some Node.js ~25-40, a fresh grad with backend internships ~25-45). Use 0-9 only
              when there is no software engineering experience at all.
            - Recommendation MUST match the score band above.

            PILLAR ASSESSMENT: Fill `pillar_assessment` strictly from the experience bullets
            (not the skills list). A skills list without matching work evidence does not count.
            Your score is then checked against these facts by the RUBRIC-BE-006 policy engine.

            STRICT CITATION RULE:
            - Copy the exact `chunk_id` UUID string verbatim from `[chunk_id=...]` below.
            - Each `quote` MUST be copied word-for-word from the text of THAT SAME chunk (the text right
              after its own [chunk_id=...] label). Never pair a chunk_id with text from another chunk.
              Copy one exact sentence or bullet; do not paraphrase, shorten lists or merge sentences.
            - Quotes may ONLY come from the COMPANY RUBRIC chunks below. NEVER quote these instructions
              (e.g. the CALIBRATION RULES above are guidance for you, not citable company policy).
            - Cite 3-5 chunks: ALWAYS the scoring-guidelines chunk (RUBRIC-BE-006), plus every chunk
              whose Policy ID you applied (experience threshold, stack, database, messaging,
              reliability, GitHub, career-gap/compliance, culture).
            - Complete `strengths`, `gaps`, `citations`, `pillar_assessment` and `scoring_rationale`
              BEFORE setting `score`.

            JOB REQUIREMENTS: {state['jd_structured']}
            COMPANY RUBRIC:\n{rubric_context}
            CANDIDATE: ID={cand['candidate_id']} | Name={cand['name']} | Email={cand['email']}
            RESUME: {cand['resume_text']}"""
        )


        ev_dict = calibrate_score(result.model_dump())
        ev_dict["citations"], ev_dict["citation_audit"] = ground_citations(ev_dict["citations"], rubric_chunks)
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
            - Questions: tailored to the role and the resume.
            - github_highlights: ONLY facts present in GitHub Data below. Every highlight MUST name the
              exact repository it refers to. Never infer highlights from the resume. If GitHub Data has
              no repos, return an empty list.
            Candidate ID: {cand['candidate_id']}
            Role: {state['jd_structured']}
            Resume: {cand['resume_text']}
            GitHub Data: {gh_data}"""
        )
        packets.append(ground_github_highlights(packet.model_dump(), gh_data))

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
            Sign the email as: {settings.recruiter_name}, {settings.company_name}
            Do NOT use any bracketed placeholders such as [Your Name] or [Company].
            Set status to 'draft'."""
        )
        invites.append(strip_placeholders(invite.model_dump()))

    return {"scheduled_invites": invites}


# NODE 5: Execution Agent (Runs after 4b)
async def execute_invites_node(state: HireFlowState, config: RunnableConfig) -> dict:
    """Dispatches the drafted invites via Google Calendar + Gmail.
    `configurable.mock_invites` (set per resume request, e.g. by the UI toggle) overrides the
    server default MOCK_GOOGLE_WORKSPACE. A failed send marks that invite 'failed' without
    crashing the workflow."""
    mock = config.get("configurable", {}).get("mock_invites")
    sent_invites, errors = [], []
    for inv in state["scheduled_invites"]:
        inv_copy = dict(inv)
        try:
            res = await send_interview_invite(
                email=inv["email"],
                subject=inv["email_subject"],
                body=inv["email_body"],
                slot_iso=inv["proposed_slot_iso"],
                mock=mock,
            )
            inv_copy["status"] = res["status"]
            inv_copy["delivery"] = "mock" if res.get("mock") else "live"
            for key in ("meet_link", "calendar_link", "reason"):
                if res.get(key):
                    inv_copy[key] = res[key]
        except Exception as e:
            logger.warning("[execute_invites] Sending to %s failed: %s", inv["email"], e)
            inv_copy["status"], inv_copy["delivery"] = "failed", "live"
            errors.append(f"Invite to {inv['email']} failed: {e}")
        sent_invites.append(inv_copy)
    return {"scheduled_invites": sent_invites, "errors": errors}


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
