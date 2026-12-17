import operator
from typing import Annotated, Literal, Optional
from typing_extensions import TypedDict
from pydantic import BaseModel, Field


class Citation(BaseModel):
    """Forces the LLM to prove WHERE a hiring decision came from."""
    chunk_id: str = Field(
        description="Exact UUID string copied verbatim from [chunk_id=...]. Never put policy names here."
    )
    # chunk_id: str      # Exact Qdrant Point UUID retrieved during RAG
    source_name: str   # e.g., "engineering_hiring_rubric_backend.md"
    quote: str         # Verbatim text snippet from that chunk


class CandidateInput(BaseModel):
    """Schema for incoming candidate data from FastAPI / Streamlit."""
    candidate_id: str
    name: str
    email: str
    github_username: Optional[str] = None
    resume_text: str


class CandidateEvaluation(BaseModel):
    """Structured output enforced on the Resume Screening Agent."""
    candidate_id: str
    name: str
    email: str
    strengths: list[str]
    gaps: list[str]
    citations: list[Citation]

    scoring_rationale: str = Field(
        description=(
            "1-2 sentences mapping strengths/gaps directly to RUBRIC-BE-006 bands "
            "before picking the final score."
        )
    )

    # Field(ge=0, le=100) guarantees the LLM can never output a score like 150 or -5
    # score: int = Field(ge=0, le=100)
    score: int = Field(
        ge=0,
        le=100,
        description="Integer score from 0 to 100 (NOT 0-10). 90-100=strong_yes, 75-89=yes, 50-74=maybe, 0-49=no.",
    )
    # Literal restricts the LLM to ONLY these 4 exact strings
    recommendation: Literal["strong_yes", "yes", "maybe", "no"]


class InterviewPacket(BaseModel):
    """Structured output enforced on the Interview Prep Agent."""
    candidate_id: str
    technical_questions: list[str]
    github_highlights: list[str]


class ScheduledInvite(BaseModel):
    """Structured output enforced on the Scheduling Agent."""
    candidate_id: str
    email: str
    proposed_slot_iso: str
    email_subject: str
    email_body: str
    status: Literal["draft", "sent", "failed"] = "draft"


class HireFlowState(TypedDict):
    """
    The shared 'memory' object passed between every node in the LangGraph workflow.
    Whenever a node returns a dict (e.g., {"evaluations": [...]}), LangGraph merges it here.
    """
    job_id: str
    job_description: str
    jd_structured: dict
    candidates: list[dict]
    evaluations: list[dict]
    approved_candidate_ids: list[str]

    # CRITICAL CONCEPT (Reducers):
    # Annotated[list[dict], operator.add] tells LangGraph:
    # "When a node returns a list for this key, APPEND it to the existing list
    # instead of overwriting it."
    interview_packets: Annotated[list[dict], operator.add]

    # Node 4b writes drafts -> Node 5 overwrites them with status="sent" (no duplicates).
    scheduled_invites: list[dict]

    # KEEP operator.add here: both prep_interviews and execute_invites can append errors
    errors: Annotated[list[str], operator.add]
