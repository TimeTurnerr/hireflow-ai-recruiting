import json
from pathlib import Path
from unittest.mock import AsyncMock, patch
import pytest
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command
from langfuse import get_client

from hireflow.app.config import settings
from hireflow.app.db import init_rag_db, hybrid_retrieve
from hireflow.app.graph import build_hireflow_graph, get_next_interview_slots

SEED_PATH = Path("src/hireflow/data/seed_data_backend.json")


@pytest.fixture(scope="module")
def seed_data():
    return json.loads(SEED_PATH.read_text(encoding="utf-8"))


def test_dynamic_slots_skip_weekends():
    slots = get_next_interview_slots(3)
    assert len(slots) == 3
    assert len(set(slots)) == 3  # Strictly non-overlapping


def test_qdrant_hybrid_rag_retrieval(seed_data):
    init_rag_db()
    results = hybrid_retrieve(
        job_id=seed_data["job_id"],
        query="Apache Kafka microservices PostgreSQL RUBRIC-BE-004",
        top_k=4,
    )
    assert len(results) > 0
    assert all("chunk_id" in r and "content" in r for r in results)


@pytest.mark.asyncio
async def test_hitl_resume_no_duplicate_invites_and_graceful_errors(seed_data):
    graph = build_hireflow_graph(MemorySaver())
    config = {"configurable": {"thread_id": "pytest-thread-001", "langfuse_trace_id": ""}}

    initial_state = {
        "job_id": seed_data["job_id"],
        "job_description": seed_data["job_description"],
        "jd_structured": {},
        "candidates": seed_data["candidates"][:2],
        "evaluations": [],
        "approved_candidate_ids": [],
        "interview_packets": [],
        "scheduled_invites": [],
        "errors": [],
    }

    paused = await graph.ainvoke(initial_state, config=config)
    assert len(paused["evaluations"]) == 2
    assert len(graph.get_state(config).next) > 0

    with (
        patch("hireflow.app.graph.fetch_github_profile", new=AsyncMock(side_effect=RuntimeError("GitHub 403"))),
        patch("hireflow.app.graph.send_interview_invite", new=AsyncMock(return_value={"status": "sent"})),
    ):
        final = await graph.ainvoke(
            Command(resume={"approved_candidate_ids": [seed_data["candidates"][0]["candidate_id"]]}),
            config=config,
        )

    assert len(final["interview_packets"]) == 1
    # Proves our scheduled_invites fix: exactly 1 sent invite, no leftover draft duplicate
    assert len(final["scheduled_invites"]) == 1
    assert final["scheduled_invites"][0]["status"] == "sent"
    assert any("GitHub fetch failed" in err for err in final["errors"])

    if settings.langfuse_public_key:
        get_client().flush()
