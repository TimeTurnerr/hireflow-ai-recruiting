import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.types import Command
from langfuse import get_client
from langfuse.langchain import CallbackHandler

from hireflow.app.config import settings
from hireflow.app.db import INLINE_RUBRIC_SOURCE, init_rag_db, ingest_rubric
from hireflow.app.graph import build_hireflow_graph
from hireflow.app.state import CandidateInput

# Structured logging format: Timestamp | Level | Module | Message
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("hireflow.api")

graph_app = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Runs ONCE when FastAPI boots up (before accepting requests) and cleans up on shutdown:
    1. Ensures Qdrant collection & payload index exist.
    2. Opens an async Postgres pool and creates LangGraph's `checkpoints` tables.
    3. Compiles the StateGraph with Postgres durability enabled.
    """
    global graph_app
    init_rag_db()
    async with AsyncPostgresSaver.from_conn_string(settings.database_url) as checkpointer:
        await checkpointer.setup()  # Creates checkpoints, checkpoint_blobs, checkpoint_writes
        graph_app = build_hireflow_graph(checkpointer)
        logger.info("HireFlow API ready.")
        yield  # Server handles requests here; pool closes cleanly after shutdown


app = FastAPI(title="HireFlow AI Recruiting API", lifespan=lifespan)


class StartWorkflowRequest(BaseModel):
    thread_id: str
    job_id: str
    job_description: str
    rubric_chunks: list[str] = []
    candidates: list[CandidateInput]


class ResumeWorkflowRequest(BaseModel):
    thread_id: str
    approved_candidate_ids: list[str]
    # None = server default (MOCK_GOOGLE_WORKSPACE); True/False = per-run override (UI toggle)
    mock_invites: bool | None = None


def get_config(thread_id: str, mock_invites: bool | None = None) -> dict:
    """
    Builds the LangGraph runtime config:
    - thread_id: tells AsyncPostgresSaver which checkpoint row to load/save.
    - langfuse_trace_id: deterministic 32-char hex ID derived from thread_id so
      both /start, /resume, and LLM-as-a-Judge scores link to the SAME Langfuse trace.
    """
    if not settings.langfuse_public_key:
        return {"configurable": {"thread_id": thread_id, "mock_invites": mock_invites}, "callbacks": []}

    langfuse = get_client()
    trace_id = langfuse.create_trace_id(seed=thread_id)
    return {
        "configurable": {"thread_id": thread_id, "langfuse_trace_id": trace_id, "mock_invites": mock_invites},
        # Pin the LangChain root trace to the same deterministic ID the judge scores use
        "callbacks": [CallbackHandler(trace_context={"trace_id": trace_id})],
        "metadata": {"langfuse_session_id": thread_id},
    }


@app.post("/workflows/start")
async def start_workflow(req: StartWorkflowRequest):
    """Runs parse_jd -> screen_candidates -> PAUSES at hitl_shortlist."""
    if req.rubric_chunks:
        # Scoped to this thread: never leaks into other runs, re-sends overwrite in place
        ingest_rubric(req.job_id, INLINE_RUBRIC_SOURCE, req.rubric_chunks, thread_id=req.thread_id)

    initial_state = {
        "job_id": req.job_id,
        "job_description": req.job_description,
        "jd_structured": {},
        "candidates": [c.model_dump() for c in req.candidates],
        "evaluations": [],
        "approved_candidate_ids": [],
        "interview_packets": [],
        "scheduled_invites": [],
        "errors": [],
    }
    result = await graph_app.ainvoke(initial_state, config=get_config(req.thread_id))
    if settings.langfuse_public_key:
        get_client().flush()  # Export spans closed at the HITL pause before responding

    return {
        "status": "interrupted_for_approval",
        "thread_id": req.thread_id,
        "evaluations": result.get("evaluations", []),
    }


@app.post("/workflows/resume")
async def resume_workflow(req: ResumeWorkflowRequest):
    """Loads Postgres checkpoint by thread_id and resumes parallel prep + scheduling."""
    result = await graph_app.ainvoke(
        Command(resume={"approved_candidate_ids": req.approved_candidate_ids}),
        config=get_config(req.thread_id, mock_invites=req.mock_invites),
    )
    if settings.langfuse_public_key:
        get_client().flush()

    return {
        "status": "completed",
        "thread_id": req.thread_id,
        "interview_packets": result.get("interview_packets", []),
        "scheduled_invites": result.get("scheduled_invites", []),
        "errors": result.get("errors", []),
    }


@app.get("/workflows/{thread_id}")
async def get_workflow_state(thread_id: str):
    """
    Inspects the persisted PostgreSQL checkpoint directly.
    Great for demos: restart the server, call this endpoint, and prove the state survived.
    """
    snapshot = await graph_app.aget_state({"configurable": {"thread_id": thread_id}})
    if not snapshot or not snapshot.values:
        raise HTTPException(status_code=404, detail=f"No checkpoint found for {thread_id}")

    next_nodes = list(snapshot.next)  # Non-empty means paused waiting for human resume
    return {
        "thread_id": thread_id,
        "status": "interrupted_for_approval" if next_nodes else "completed",
        "next_nodes": next_nodes,
        "evaluations": snapshot.values.get("evaluations", []),
        "approved_candidate_ids": snapshot.values.get("approved_candidate_ids", []),
        "interview_packets": snapshot.values.get("interview_packets", []),
        "scheduled_invites": snapshot.values.get("scheduled_invites", []),
        "errors": snapshot.values.get("errors", []),
    }
